import os, sys, json, logging, datetime, requests, sqlite3, uuid, traceback
import threading, hmac, hashlib, time, subprocess
import bcrypt
import jwt as pyjwt
from flask import Flask, request, jsonify, Response
from flask_cors import CORS
from flask_sock import Sock
from dotenv import load_dotenv

def _get(url, params=None, headers=None, timeout=15):
    """HTTP GET using curl subprocess — bypasses Python ssl entirely."""
    if params:
        from urllib.parse import urlencode
        url = url + ("&" if "?" in url else "?") + urlencode(params)
    cmd = ["curl", "-s", "-k", "--max-time", str(timeout), url]
    if headers:
        for k, v in headers.items():
            cmd += ["-H", f"{k}: {v}"]
    try:
        result = subprocess.run(cmd, capture_output=True, timeout=timeout+5)
        return _CurlResp(result.stdout)
    except Exception as e:
        raise Exception(f"curl GET failed: {e}")

def _post(url, json_data=None, data=None, headers=None, timeout=15):
    """HTTP POST using curl subprocess — bypasses Python ssl entirely."""
    cmd = ["curl", "-s", "-k", "--max-time", str(timeout), "-X", "POST", url]
    if json_data is not None:
        cmd += ["-H", "Content-Type: application/json",
                "-d", json.dumps(json_data)]
    elif data is not None:
        from urllib.parse import urlencode
        body = urlencode(data) if isinstance(data, dict) else str(data)
        cmd += ["-H", "Content-Type: application/x-www-form-urlencoded",
                "-d", body]
    if headers:
        for k, v in headers.items():
            cmd += ["-H", f"{k}: {v}"]
    try:
        result = subprocess.run(cmd, capture_output=True, timeout=timeout+5)
        return _CurlResp(result.stdout)
    except Exception as e:
        raise Exception(f"curl POST failed: {e}")

class _CurlResp:
    """Minimal response wrapper for curl output."""
    def __init__(self, body_bytes):
        self.content = body_bytes or b""
        self.text = self.content.decode("utf-8", errors="replace")
        self.headers = {}
        # Always succeed if we got any response bytes
        self.is_success = len(self.content) > 0
        self.ok = self.is_success
        self.status_code = 200 if self.is_success else 500
        try:
            self._json = json.loads(self.text)
        except Exception:
            self._json = None

    def json(self):
        if self._json is not None:
            return self._json
        raise ValueError(f"Not JSON: {self.text[:200]}")

    def iter_lines(self):
        for line in self.text.splitlines():
            if line.strip():
                yield line

_DIR = os.path.dirname(os.path.abspath(__file__))
load_dotenv(os.path.join(_DIR, ".env"), override=True)

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

app = Flask(__name__)

def _cors_ok(origin):
    if not origin: return False
    if origin in ('http://localhost:3000','http://127.0.0.1:3000'): return True
    if origin.endswith('.onrender.com'): return True
    return origin == os.getenv('FRONTEND_URL','')

CORS(app, origins="*", supports_credentials=False,
     allow_headers=["Content-Type","Authorization"],
     methods=["GET","POST","PUT","DELETE","OPTIONS","PATCH"])

@app.after_request
def add_cors_headers(resp):
    origin = request.headers.get("Origin", "*")
    resp.headers["Access-Control-Allow-Origin"] = origin
    resp.headers["Access-Control-Allow-Credentials"] = "true"
    resp.headers["Access-Control-Allow-Headers"] = "Content-Type,Authorization"
    resp.headers["Access-Control-Allow-Methods"] = "GET,POST,PUT,DELETE,OPTIONS,PATCH"
    return resp

@app.before_request
def handle_options():
    if request.method == "OPTIONS":
        from flask import make_response
        origin = request.headers.get("Origin", "*")
        resp = make_response("", 204)
        resp.headers["Access-Control-Allow-Origin"] = origin
        resp.headers["Access-Control-Allow-Credentials"] = "true"
        resp.headers["Access-Control-Allow-Methods"] = "GET,POST,PUT,DELETE,OPTIONS,PATCH"
        resp.headers["Access-Control-Allow-Headers"] = "Content-Type,Authorization"
        return resp

# ── Companion Agent WebSocket ─────────────────────────────────────────────────
sock = Sock(app)
_agent_sessions = {}  # user_id -> {"ws": websocket_obj, "apps": [], "connected_at": datetime, "token": str}
_agent_lock = threading.Lock()

@sock.route('/ws/agent')
def ws_agent(ws):
    """WebSocket endpoint for companion agent connections."""
    uid = None
    try:
        # Step 1: Wait for auth message
        raw = ws.receive(timeout=15)
        if not raw:
            return
        msg = json.loads(raw)
        if msg.get('type') != 'auth':
            ws.send(json.dumps({'type': 'auth_failed', 'error': 'First message must be auth'}))
            return

        token = msg.get('token', '')
        uid = _user_id_for_token(token)
        if not uid:
            ws.send(json.dumps({'type': 'auth_failed', 'error': 'Invalid token'}))
            return

        ws.send(json.dumps({'type': 'auth_ok', 'user_id': uid}))
        logger.info(f"[Agent] Authenticated: {uid}")

        # Register session
        with _agent_lock:
            _agent_sessions[uid] = {'ws': ws, 'apps': [], 'connected_at': datetime.datetime.utcnow().isoformat(), 'token': token}

        # Step 2: Request app list immediately
        ws.send(json.dumps({'type': 'list_apps'}))

        # Step 3: Handle incoming messages
        while True:
            try:
                data = ws.receive(timeout=60)
                if data is None:
                    break
                incoming = json.loads(data)
                msg_type = incoming.get('type')

                if msg_type == 'apps':
                    apps = incoming.get('apps', [])
                    with _agent_lock:
                        if uid in _agent_sessions:
                            _agent_sessions[uid]['apps'] = apps
                    logger.info(f"[Agent] {uid} sent {len(apps)} apps")

                elif msg_type == 'launch_result':
                    logger.info(f"[Agent] Launch result: {incoming}")

                elif msg_type == 'pong':
                    pass  # keepalive

            except Exception as e:
                logger.warning(f"[Agent] receive error: {e}")
                break

    except Exception as e:
        logger.warning(f"[Agent] connection error: {e}")
    finally:
        if uid:
            with _agent_lock:
                _agent_sessions.pop(uid, None)
            logger.info(f"[Agent] Disconnected: {uid}")

def _agent_token(user_id: str) -> str:
    """Deterministic pairing token: HMAC(JWT_SECRET, user_id + 'agent')"""
    return hmac.new(JWT_SECRET.encode(), (user_id + 'agent').encode(), hashlib.sha256).hexdigest()[:32]

def _user_id_for_token(token: str):
    """Reverse-lookup: find which user_id owns this token."""
    with _agent_lock:
        for uid, sess in _agent_sessions.items():
            if sess.get('token') == token:
                return uid
    # Check all DB users
    try:
        with _db() as con:
            rows = con.execute('SELECT id FROM users').fetchall()
        for row in rows:
            if _agent_token(row['id']) == token:
                return row['id']
    except Exception:
        pass
    return None

GROQ_URL   = "https://api.groq.com/openai/v1/chat/completions"
GROQ_MODEL = "qwen/qwen3.8-27b"
GROQ_KEY   = os.getenv("GROQ_API_KEY","")
JWT_SECRET = os.getenv("JWT_SECRET","secret")
NEWS_KEY   = os.getenv("NEWS_API_KEY","")
YT_KEY     = os.getenv("YOUTUBE_API_KEY","")
DB_PATH    = os.path.join(_DIR, "chat.db")

SYSTEM = "You are ARVOS, a helpful AI assistant. Be concise and natural."

# ── Database ──────────────────────────────────────────────────────
def _db():
    c = sqlite3.connect(DB_PATH)
    c.row_factory = sqlite3.Row
    return c

try:
    with _db() as con:
        con.executescript("""
            CREATE TABLE IF NOT EXISTS users(
                id TEXT PRIMARY KEY, email TEXT UNIQUE,
                name TEXT DEFAULT 'User', password_hash TEXT,
                created_at TEXT, updated_at TEXT);
            CREATE TABLE IF NOT EXISTS conversations(
                id TEXT PRIMARY KEY, user_id TEXT,
                title TEXT, created_at TEXT, updated_at TEXT);
            CREATE TABLE IF NOT EXISTS messages(
                id TEXT PRIMARY KEY, conversation_id TEXT,
                role TEXT, content TEXT, created_at TEXT);
            CREATE TABLE IF NOT EXISTS memories(
                id TEXT PRIMARY KEY, user_id TEXT,
                key TEXT, value TEXT, category TEXT DEFAULT 'general',
                created_at TEXT, updated_at TEXT);
            CREATE TABLE IF NOT EXISTS activity_log(
                id TEXT PRIMARY KEY, user_id TEXT DEFAULT 'guest',
                type TEXT, command TEXT, response TEXT,
                source TEXT DEFAULT 'ai', duration REAL DEFAULT 0,
                success INTEGER DEFAULT 1, created_at TEXT);
        """)
    logger.info("[DB] OK")
except Exception as e:
    logger.error(f"[DB] {e}")

# ── Auth ──────────────────────────────────────────────────────────
def _make_token(uid):
    return pyjwt.encode(
        {"sub": uid, "exp": datetime.datetime.utcnow() + datetime.timedelta(days=30)},
        JWT_SECRET, algorithm="HS256")

def _uid():
    auth = request.headers.get("Authorization","")
    if auth.startswith("Bearer "):
        try:
            return pyjwt.decode(auth[7:], JWT_SECRET, algorithms=["HS256"]).get("sub","guest")
        except Exception:
            pass
    return "guest"

# ── Groq ──────────────────────────────────────────────────────────
def _groq_stream(messages, model=None):
    if not GROQ_KEY:
        yield " [No GROQ_API_KEY set]"; return
    if model is None:
        model = GROQ_MODEL
    headers = {"Authorization": f"Bearer {GROQ_KEY}", "Content-Type": "application/json"}
    payload = {"model": model, "messages": messages, "stream": True, "max_tokens": 1024}
    try:
        # Use non-streaming call and simulate streaming for compatibility
        sync_payload = {**payload, "stream": False}
        r = _post(GROQ_URL, json_data=sync_payload, headers=headers, timeout=60)
        if r.status_code == 429:
            if model == GROQ_MODEL:
                yield from _groq_stream(_truncate_messages(messages), model="allam-2-7b")
                return
            yield " [Groq rate limit]"; return
        if not r.is_success:
            yield f" [Groq {r.status_code}: {r.text[:100]}]"; return
        content = r.json()["choices"][0]["message"]["content"]
        # Yield in chunks to simulate streaming
        words = content.split(" ")
        for i in range(0, len(words), 3):
            chunk = " ".join(words[i:i+3])
            if chunk:
                yield chunk + (" " if i + 3 < len(words) else "")
    except Exception as e:
        yield f" [Groq error: {e}]"

def _groq_sync(messages, model=None):
    if not GROQ_KEY: return ""
    if model is None:
        model = GROQ_MODEL
    headers = {"Authorization": f"Bearer {GROQ_KEY}", "Content-Type": "application/json"}
    try:
        r = _post(GROQ_URL,
            json_data={"model": model, "messages": messages, "stream": False, "max_tokens": 1024},
            headers=headers, timeout=60)
        if r.status_code == 429 and model == GROQ_MODEL:
            return _groq_sync(_truncate_messages(messages), model="allam-2-7b")
        if r.is_success:
            try:
                data = r.json()
                # Check it's a valid completion response
                choices = data.get("choices", [])
                if choices:
                    return choices[0]["message"]["content"].strip()
                elif data.get("error"):
                    logger.error(f"Groq API error: {data['error']}")
            except Exception as parse_err:
                logger.error(f"Groq response parse error: {parse_err} — body: {r.text[:200]}")
    except Exception as e:
        logger.error(f"Groq sync: {e}")
    return ""

def _truncate_messages(messages, max_chars=4000):
    """Truncate message content to stay within model limits."""
    result = []
    for msg in messages:
        content = msg.get("content", "")
        if len(content) > max_chars:
            content = content[:max_chars] + "\n\n[... truncated for length ...]"
        result.append({**msg, "content": content})
    return result

def _should_search(msg):
    triggers = ["search","latest","current","today","news","who is","what is the",
                "cm of","chief minister","prime minister","president","governor",
                "price","stock","score","result","weather","breaking","trending"]
    m = msg.lower()
    return any(t in m for t in triggers)

def _search(query):
    if not NEWS_KEY: return ""
    try:
        r = _get("https://newsapi.org/v2/everything",
            params={"q": query, "pageSize": 3, "sortBy": "relevancy", "apiKey": NEWS_KEY},
            timeout=10)
        if r.is_success:
            arts = r.json().get("articles", [])[:3]
            lines = ["[WEB SEARCH RESULTS]"]
            for i, a in enumerate(arts, 1):
                lines.append(f"[{i}] {a.get('title','')}")
                desc = a.get("description","")
                if desc:
                    # Truncate each snippet to avoid bloating the context
                    lines.append(f"    {desc[:200]}")
            return "\n".join(lines)
    except Exception: pass
    return ""

# ── Routes ────────────────────────────────────────────────────────
@app.route("/api/health")
def health():
    return jsonify({"status":"healthy","version":"render-v2","platform":sys.platform,
                    "groq": bool(GROQ_KEY), "ts": datetime.datetime.utcnow().isoformat()})

@app.route("/api/ping")
def ping():
    return jsonify({"status":"ok","timestamp":time.time()})

# ── Companion Agent REST endpoints ────────────────────────────────────────────
@app.route("/api/agent/pair", methods=["POST","OPTIONS"])
def agent_pair():
    """Generate a deterministic pairing token for the logged-in user."""
    uid = _uid()
    if uid == "guest":
        return jsonify({"error": "Login required to get pairing token"}), 401
    token = hmac.new(JWT_SECRET.encode(), (uid + "agent").encode(), hashlib.sha256).hexdigest()[:32]
    return jsonify({"token": token, "user_id": uid})

@app.route("/api/agent/status")
def agent_status():
    """Check if the current user has a companion agent connected."""
    uid = _uid()
    with _agent_lock:
        sess = _agent_sessions.get(uid)
        connected = sess is not None
        app_count = len(sess.get("apps", [])) if sess else 0
    return jsonify({"connected": connected, "app_count": app_count})

@app.route("/api/agent/apps")
def agent_apps():
    """Get installed apps from the user's connected companion agent."""
    uid = _uid()
    if uid == "guest":
        return jsonify({"apps": []})
    with _agent_lock:
        sess = _agent_sessions.get(uid)
        apps = sess.get("apps", []) if sess else []
    return jsonify({"apps": apps})

@app.route("/api/agent/launch", methods=["POST"])
def agent_launch():
    """Send a launch command to the user's companion agent."""
    uid = _uid()
    if uid == "guest":
        return jsonify({"error": "Not authenticated"}), 401
    d = request.get_json(force=True) or {}
    path = d.get("path", "")
    if not path:
        return jsonify({"error": "path required"}), 400
    with _agent_lock:
        sess = _agent_sessions.get(uid)
    if not sess:
        return jsonify({"error": "Agent not connected. Run the companion agent on your PC."}), 503
    # Validate path is in the allowlist
    allowed_paths = {a.get("path") for a in sess.get("apps", [])}
    if path not in allowed_paths:
        return jsonify({"error": "App not in allowed list"}), 403
    # Send launch command via WebSocket
    ws = sess.get("ws")
    if not ws:
        return jsonify({"error": "Agent connection lost"}), 503
    try:
        import uuid as _uuid
        req_id = str(_uuid.uuid4())[:8]
        ws.send(json.dumps({"type": "launch", "id": req_id, "path": path}))
        return jsonify({"success": True, "request_id": req_id})
    except Exception as e:
        return jsonify({"error": str(e)}), 500

@app.route("/api/datetime")
def dt():
    now = datetime.datetime.utcnow()
    ist = now + datetime.timedelta(hours=5, minutes=30)
    return jsonify({"utc":{"date":now.strftime("%Y-%m-%d"),"time":now.strftime("%H:%M:%S")},
                    "ist":{"date":ist.strftime("%Y-%m-%d"),"time":ist.strftime("%I:%M %p")}})

@app.route("/api/chat/stream", methods=["POST"])
def chat_stream():
    data = request.get_json(force=True) or {}
    msg = (data.get("message") or data.get("prompt") or "").strip()
    if not msg: return jsonify({"error":"No message"}), 400
    uid = _uid()
    history = data.get("history", [])
    ctx = _search(msg) if _should_search(msg) else ""
    messages = [{"role":"system","content":SYSTEM}]
    for h in history[-10:]:
        if h.get("role") in ("user","assistant"):
            messages.append({"role":h["role"],"content":h["content"]})
    content = f"{ctx}\n\nUser: {msg}" if ctx else msg
    messages.append({"role":"user","content":content})
    src = "web" if ctx else "ai"

    def generate():
        full = ""
        yield f"data: {json.dumps({'source':src,'done':False})}\n\n"
        for token in _groq_stream(messages):
            full += token
            yield f"data: {json.dumps({'content':token,'done':False})}\n\n"
        try:
            now = datetime.datetime.utcnow().isoformat()
            cid = data.get("conversation_id") or str(uuid.uuid4())
            with _db() as con:
                if not con.execute("SELECT id FROM conversations WHERE id=?",(cid,)).fetchone():
                    con.execute("INSERT INTO conversations VALUES (?,?,?,?,?)",
                                (cid,uid,msg[:50],now,now))
                con.execute("INSERT OR IGNORE INTO messages VALUES (?,?,?,?,?)",
                            (str(uuid.uuid4()),cid,"user",msg,now))
                con.execute("INSERT OR IGNORE INTO messages VALUES (?,?,?,?,?)",
                            (str(uuid.uuid4()),cid,"assistant",full,now))
        except Exception as e:
            logger.error(f"DB: {e}")
        yield f"data: {json.dumps({'content':'','done':True})}\n\n"

    return Response(generate(), mimetype="text/event-stream",
                    headers={"Cache-Control":"no-cache","X-Accel-Buffering":"no"})

@app.route("/api/chat", methods=["POST"])
def chat():
    data = request.get_json(force=True) or {}
    msg = (data.get("message") or data.get("prompt") or "").strip()
    if not msg: return jsonify({"error":"No message"}), 400
    r = _groq_sync([{"role":"system","content":SYSTEM},{"role":"user","content":msg}])
    return jsonify({"response":r,"source":"ai"})

@app.route("/api/weather/coords")
def weather():
    lat = request.args.get("lat", type=float)
    lon = request.args.get("lon", type=float)
    if lat is None or lon is None:
        return jsonify({"error":"lat and lon required"}), 400
    name = (request.args.get("name") or "").strip()
    owm_key = os.getenv("OPENWEATHERMAP_API_KEY","")
    if not owm_key:
        return jsonify({"error":"Weather API key not configured"}), 503
    try:
        # Get current weather from OpenWeatherMap
        wr = _get(
            "https://api.openweathermap.org/data/2.5/weather",
            params={"lat": lat, "lon": lon, "appid": owm_key, "units": "metric"},
            timeout=10)
        if not wr.is_success:
            return jsonify({"error": f"Weather API error {wr.status_code}"}), 500
        wd = wr.json()

        # Get forecast
        fr = _get(
            "https://api.openweathermap.org/data/2.5/forecast",
            params={"lat": lat, "lon": lon, "appid": owm_key, "units": "metric", "cnt": 40},
            timeout=10)
        forecast = []
        if fr.is_success:
            fd = fr.json()
            seen_dates = set()
            for item in fd.get("list", []):
                date = item["dt_txt"].split(" ")[0]
                if date not in seen_dates and len(seen_dates) < 5:
                    seen_dates.add(date)
                    forecast.append({
                        "date": date,
                        "high": item["main"]["temp_max"],
                        "low":  item["main"]["temp_min"],
                        "weather": item["weather"][0]["description"].title(),
                        "precipitation": int(item.get("pop", 0) * 100),
                    })

        place = name
        if not place:
            # Use OWM reverse geocoding for accurate city name
            try:
                rg = _get(
                    "https://api.openweathermap.org/geo/1.0/reverse",
                    params={"lat": lat, "lon": lon, "limit": 1, "appid": owm_key},
                    timeout=8)
                if rg.is_success and rg.json():
                    rx = rg.json()[0]
                    place = f"{rx['name']}, {rx.get('country','')}"
            except Exception:
                pass
        if not place:
            place = f"{wd.get('name','')}, {wd.get('sys',{}).get('country','')}"

        return jsonify({
            "location":    place,
            "temperature": wd["main"]["temp"],
            "feelsLike":   wd["main"]["feels_like"],
            "humidity":    wd["main"]["humidity"],
            "windSpeed":   round(wd.get("wind",{}).get("speed",0) * 3.6, 1),
            "visibility":  round(wd.get("visibility", 0) / 1000, 1),
            "pressure":    wd["main"]["pressure"],
            "weather":     wd["weather"][0]["description"].title(),
            "uvIndex":     0,
            "forecast":    forecast,
            "reportedAt":  str(wd.get("dt","")),
        })
    except Exception as e:
        logger.error(f"Weather error: {e}", exc_info=True)
        return jsonify({"error": str(e)}), 500

@app.route("/api/weather/search")
def weather_search():
    q = request.args.get("q","")
    if not q: return jsonify({"error":"q required"}), 400
    try:
        r = _get(f"https://nominatim.openstreetmap.org/search?q={q}&format=json&limit=5",
                         timeout=10, headers={"User-Agent":"ARVOS/1.0"})
        return jsonify({"results":[{"name":x.get("display_name",""),
            "lat":float(x["lat"]),"lon":float(x["lon"])} for x in r.json()[:5]] if r.is_success else []})
    except Exception as e:
        return jsonify({"error":str(e)}), 500

@app.route("/api/news")
def news():
    if not NEWS_KEY: return jsonify({"error":"News API not configured"}), 503
    cat = request.args.get("category","general")
    q   = request.args.get("q","")
    try:
        params = {"apiKey":NEWS_KEY,"pageSize":20,"language":"en"}
        if q: params["q"] = q
        else: params["category"] = cat
        r = _get(f"https://newsapi.org/v2/{'everything' if q else 'top-headlines'}",
                         params=params, timeout=10)
        if not r.is_success: return jsonify({"error":f"News API {r.status_code}"}), 500
        arts = [{"id":str(uuid.uuid4()),"title":a.get("title",""),
                 "description":a.get("description",""),"source":a.get("source",{}).get("name",""),
                 "publishedAt":a.get("publishedAt",""),"url":a.get("url",""),
                 "urlToImage":a.get("urlToImage",""),"category":cat,"readTime":3,"bookmarked":False}
                for a in r.json().get("articles",[]) if a.get("title")]
        return jsonify({"articles":arts,"totalResults":len(arts)})
    except Exception as e:
        return jsonify({"error":str(e)}), 500

@app.route("/api/youtube/search")
def yt():
    q = request.args.get("q","")
    if not q: return jsonify({"error":"q required"}), 400
    if not YT_KEY: return jsonify({"videos":[], "results":[]})
    max_results = request.args.get("max_results", 10, type=int)
    try:
        r = _get("https://www.googleapis.com/youtube/v3/search",
            params={"part":"snippet","q":q,"maxResults":max_results,"type":"video","key":YT_KEY}, timeout=10)
        items = r.json().get("items",[]) if r.is_success else []
        videos = [{
            "videoId":    i.get("id",{}).get("videoId",""),
            "title":      i.get("snippet",{}).get("title",""),
            "thumbnail":  i.get("snippet",{}).get("thumbnails",{}).get("medium",{}).get("url",""),
            "channel":    i.get("snippet",{}).get("channelTitle",""),
            "description":i.get("snippet",{}).get("description",""),
            "publishedAt":i.get("snippet",{}).get("publishedAt",""),
            "watchUrl":   f"https://www.youtube.com/watch?v={i.get('id',{}).get('videoId','')}",
            "embedUrl":   f"https://www.youtube.com/embed/{i.get('id',{}).get('videoId','')}",
        } for i in items if i.get("id",{}).get("videoId")]
        return jsonify({"videos": videos, "results": videos})
    except Exception as e:
        return jsonify({"error":str(e)}), 500

@app.route("/api/auth/signup", methods=["POST"])
def signup():
    d = request.get_json(force=True) or {}
    email = (d.get("email") or "").strip().lower()
    pw    = d.get("password","")
    name  = (d.get("name") or "User").strip()
    if not email or not pw: return jsonify({"error":"Email and password required"}), 400
    try:
        uid = str(uuid.uuid4())
        now = datetime.datetime.utcnow().isoformat()
        ph  = bcrypt.hashpw(pw.encode(), bcrypt.gensalt()).decode()
        with _db() as con:
            con.execute("INSERT INTO users VALUES (?,?,?,?,?,?)",(uid,email,name,ph,now,now))
        return jsonify({"token":_make_token(uid),"user":{"id":uid,"email":email,"name":name}})
    except sqlite3.IntegrityError:
        return jsonify({"error":"Email already exists"}), 409
    except Exception as e:
        return jsonify({"error":str(e)}), 500

@app.route("/api/auth/login", methods=["POST"])
def login():
    d = request.get_json(force=True) or {}
    email = (d.get("email") or "").strip().lower()
    pw    = d.get("password","")
    try:
        with _db() as con:
            row = con.execute("SELECT * FROM users WHERE email=?",(email,)).fetchone()
        if not row or not bcrypt.checkpw(pw.encode(), row["password_hash"].encode()):
            return jsonify({"error":"Invalid credentials"}), 401
        u = {"id":row["id"],"email":row["email"],"name":row["name"]}
        return jsonify({"token":_make_token(row["id"]),"user":u})
    except Exception as e:
        return jsonify({"error":str(e)}), 500

@app.route("/api/auth/me")
def me():
    auth = request.headers.get("Authorization","")
    if not auth.startswith("Bearer "):
        return jsonify({"error":"Not authenticated"}), 401
    try:
        claims = pyjwt.decode(auth[7:], JWT_SECRET, algorithms=["HS256"])
    except Exception:
        return jsonify({"error":"Not authenticated"}), 401
    uid = claims.get("sub","")
    if not uid or uid == "guest":
        return jsonify({"error":"Not authenticated"}), 401
    try:
        with _db() as con:
            row = con.execute("SELECT id,email,name FROM users WHERE id=?",(uid,)).fetchone()
        if row:
            return jsonify({"user":dict(row)})
        # JWT is valid but the user row is missing (DB was reset on Render restart).
        # Auto-recreate from the JWT claims so the session survives.
        email = claims.get("email") or f"{uid}@arvos.local"
        name  = claims.get("name") or claims.get("email","").split("@")[0] or "User"
        now   = datetime.datetime.utcnow().isoformat()
        with _db() as con:
            con.execute("INSERT OR IGNORE INTO users VALUES (?,?,?,?,?,?)",
                        (uid, email, name, None, now, now))
        return jsonify({"user":{"id":uid,"email":email,"name":name}})
    except Exception as e:
        return jsonify({"error":str(e)}), 500

@app.route("/api/auth/google", methods=["POST","OPTIONS"])
def google_auth():
    if request.method == "OPTIONS":
        return jsonify({}), 200
    data  = request.get_json(force=True) or {}
    token = data.get("token","").strip()
    if not token:
        return jsonify({"error":"Google token required"}), 400
    google_client_id = os.getenv("GOOGLE_CLIENT_ID","")
    if not google_client_id:
        return jsonify({"error":"Google auth not configured"}), 503
    try:
        # Decode the JWT token without making an HTTP call to Google
        # The token is a JWT — decode the payload directly to get user info
        # Then verify it's from Google by checking the issuer and audience
        import base64 as _b64
        
        # Split JWT into parts
        parts = token.split(".")
        if len(parts) != 3:
            return jsonify({"error": "Invalid token format"}), 400
        
        # Decode the payload (add padding if needed)
        payload_b64 = parts[1]
        padding = 4 - len(payload_b64) % 4
        if padding != 4:
            payload_b64 += "=" * padding
        payload = json.loads(_b64.urlsafe_b64decode(payload_b64).decode("utf-8"))
        
        # Basic validation
        iss = payload.get("iss", "")
        aud = payload.get("aud", "")
        exp = payload.get("exp", 0)
        
        if iss not in ("https://accounts.google.com", "accounts.google.com"):
            return jsonify({"error": "Invalid token issuer"}), 401
        
        if aud != google_client_id:
            return jsonify({"error": "Token audience mismatch"}), 401
        
        # Check expiry
        import time as _time
        if exp < _time.time():
            return jsonify({"error": "Token expired"}), 401
        
        email = payload.get("email","")
        name  = payload.get("name","") or (email.split("@")[0] if email else "User")
        
        if not email:
            return jsonify({"error":"No email in Google token"}), 400
        
        now = datetime.datetime.utcnow().isoformat()
        with _db() as con:
            row = con.execute("SELECT * FROM users WHERE email=?",(email,)).fetchone()
            if row:
                uid = row["id"]
                # Update name if changed
                con.execute("UPDATE users SET name=?, updated_at=? WHERE id=?", (name, now, uid))
            else:
                uid = str(uuid.uuid4())
                con.execute("INSERT INTO users VALUES (?,?,?,?,?,?)",
                            (uid, email, name, None, now, now))
        u = {"id": uid, "email": email, "name": name}
        logger.info(f"Google auth OK: {email}")
        return jsonify({"token": _make_token(uid), "user": u})
    except Exception as e:
        logger.error(f"Google auth error: {e}", exc_info=True)
        return jsonify({"error": str(e)}), 401

@app.route("/api/conversations")
def convs():
    uid = _uid()
    with _db() as con:
        rows = con.execute(
            "SELECT id,title,created_at,updated_at FROM conversations WHERE user_id=? ORDER BY updated_at DESC LIMIT 50",
            (uid,)).fetchall()
    # Filter out any rows with null id to prevent frontend TypeError
    result = [dict(r) for r in rows if r and r["id"]]
    return jsonify({"conversations": result})

@app.route("/api/conversations", methods=["POST"])
def new_conv():
    uid = _uid()
    d   = request.get_json(force=True) or {}
    cid = str(uuid.uuid4())
    now = datetime.datetime.utcnow().isoformat()
    with _db() as con:
        con.execute("INSERT INTO conversations VALUES (?,?,?,?,?)",
                    (cid,uid,d.get("title","New Conversation"),now,now))
    return jsonify({"id":cid})

@app.route("/api/conversations/cleanup", methods=["POST"])
def cleanup_convs():
    """Remove empty conversations (no messages) for the current user."""
    uid = _uid()
    try:
        with _db() as con:
            con.execute("""
                DELETE FROM conversations
                WHERE user_id=?
                AND id NOT IN (SELECT DISTINCT conversation_id FROM messages WHERE conversation_id IS NOT NULL)
            """, (uid,))
        return jsonify({"success": True})
    except Exception as e:
        return jsonify({"error": str(e)}), 500

@app.route("/api/conversations/<cid>")
def get_conv(cid):
    with _db() as con:
        msgs = con.execute(
            "SELECT * FROM messages WHERE conversation_id=? ORDER BY created_at",(cid,)).fetchall()
    # Filter out any rows missing required fields to prevent frontend TypeError
    result = []
    for m in msgs:
        if not (m and m["role"] and m["content"] is not None):
            continue
        d = dict(m)
        # Decode [image]<b64> stored content back into separate image_data field
        if d.get("content","").startswith("[image]"):
            d["image_data"] = d["content"][7:]
            d["content"] = ""
        result.append(d)
    return jsonify({"messages": result})

@app.route("/api/conversations/<cid>/messages", methods=["POST"])
def add_conv_message(cid):
    """Handle chat message — calls Groq AI and returns both user + assistant messages."""
    uid = _uid()
    now = datetime.datetime.utcnow().isoformat()

    # Parse request (supports both JSON and FormData)
    if request.content_type and 'application/json' in request.content_type:
        d = request.get_json(force=True) or {}
        msg = (d.get("message") or "").strip()
        image_data = d.get("image_data", "")
    else:
        msg = (request.form.get("message") or "").strip()
        image_data = ""

    if not msg and not image_data:
        return jsonify({"error": "No message"}), 400

    try:
        # Ensure conversation exists
        with _db() as con:
            if not con.execute("SELECT id FROM conversations WHERE id=?", (cid,)).fetchone():
                con.execute("INSERT INTO conversations VALUES (?,?,?,?,?)",
                            (cid, uid, msg[:50] or "Conversation", now, now))

        # Build message history for context
        with _db() as con:
            history_rows = con.execute(
                "SELECT role, content FROM messages WHERE conversation_id=? ORDER BY created_at DESC LIMIT 20",
                (cid,)).fetchall()
        history = [{"role": r["role"], "content": r["content"]}
                   for r in reversed(history_rows) if r and r["role"] in ("user","assistant")]

        # Check if we need web search
        search_ctx = ""
        if _should_search(msg):
            search_ctx = _search(msg)

        # Build Groq messages
        groq_messages = [{"role": "system", "content": SYSTEM}]
        groq_messages.extend(history[-10:])
        content = f"{search_ctx}\n\nUser: {msg}" if search_ctx else msg
        groq_messages.append({"role": "user", "content": content})

        # Get AI response (non-streaming for this endpoint)
        ai_response = _groq_sync(groq_messages)
        if not ai_response:
            ai_response = "I'm having trouble responding right now. Please try again."

        # Save both messages to DB
        # When image_data is provided, store it encoded in content as [image]<b64>
        user_content_db = msg
        if image_data:
            user_content_db = f"[image]{image_data}"

        user_mid = str(uuid.uuid4())
        asst_mid = str(uuid.uuid4())
        with _db() as con:
            con.execute("INSERT OR IGNORE INTO messages VALUES (?,?,?,?,?)",
                        (user_mid, cid, "user", user_content_db, now))
            con.execute("INSERT OR IGNORE INTO messages VALUES (?,?,?,?,?)",
                        (asst_mid, cid, "assistant", ai_response, now))
            con.execute("UPDATE conversations SET updated_at=? WHERE id=?", (now, cid))

        source = "web" if search_ctx else "ai"

        # Build user message dict — expose image_data separately so the
        # frontend can render it as <img> rather than raw base64 text.
        user_msg_dict: dict = {
            "id": user_mid, "role": "user", "content": msg,
            "source": "user", "created_at": now,
            "conversation_id": cid,
        }
        if image_data:
            user_msg_dict["image_data"] = image_data

        return jsonify({
            "user_message": user_msg_dict,
            "assistant_message": {
                "id": asst_mid, "role": "assistant", "content": ai_response,
                "source": source, "created_at": now,
                "conversation_id": cid,
            },
            "success": True,
        })
    except Exception as e:
        logger.error(f"Chat message error: {e}", exc_info=True)
        return jsonify({"error": str(e)}), 500

@app.route("/api/memories")
def get_mems():
    uid = _uid()
    with _db() as con:
        rows = con.execute(
            "SELECT * FROM memories WHERE user_id=? ORDER BY updated_at DESC",(uid,)).fetchall()
    return jsonify({"memories":[dict(r) for r in rows]})

@app.route("/api/memories", methods=["POST"])
def add_mem():
    uid = _uid()
    d   = request.get_json(force=True) or {}
    key = d.get("key","").strip()
    val = d.get("value","").strip()
    if not key or not val: return jsonify({"error":"key and value required"}), 400
    now = datetime.datetime.utcnow().isoformat()
    mid = str(uuid.uuid4())
    with _db() as con:
        con.execute("INSERT INTO memories VALUES (?,?,?,?,?,?,?)",
                    (mid,uid,key,val,d.get("category","general"),now,now))
    return jsonify({"id":mid,"key":key,"value":val})

@app.route("/api/memories/<mid>", methods=["DELETE"])
def del_mem(mid):
    with _db() as con:
        con.execute("DELETE FROM memories WHERE id=?",(mid,))
    return jsonify({"success":True})

@app.route("/api/activity")
def activity():
    uid = _uid()
    with _db() as con:
        rows = con.execute(
            "SELECT * FROM activity_log WHERE user_id=? ORDER BY created_at DESC LIMIT 50",
            (uid,)).fetchall()
    return jsonify({"activities":[dict(r) for r in rows]})

@app.route("/api/settings", methods=["GET","POST","PUT"])
def settings():
    if request.method == "GET":
        return jsonify({"voiceEnabled":True,"voiceStyle":"natural","localProcessing":False,
                        "llmModel":GROQ_MODEL,"notificationsEnabled":True,"soundAlerts":False,
                        "desktopNotifications":False,"theme":"dark","autoVoiceResponse":True,
                        "voiceRate":1.0,"voiceVolume":0.9,"voiceRecognition":True})
    return jsonify({"success":True})

@app.route("/api/generate-image", methods=["POST"])
def gen_image():
    import urllib.parse, base64, io
    d = request.get_json(force=True) or {}
    prompt        = d.get("prompt","").strip()
    style_suffix  = d.get("style_suffix","")
    negative      = d.get("negative_prompt","")
    width         = d.get("width", 512)
    height        = d.get("height", 512)
    num_images    = min(int(d.get("num_images", 1)), 4)

    if not prompt:
        return jsonify({"error":"prompt required"}), 400

    # Build full prompt with style
    full_prompt = f"{prompt} {style_suffix}".strip()
    if negative:
        full_prompt += f" --no {negative}"

    images = []
    errors = []

    for i in range(num_images):
        try:
            seed = 42 + i * 100
            url = (f"https://image.pollinations.ai/prompt/{urllib.parse.quote(full_prompt)}"
                   f"?width={width}&height={height}&nologo=true&seed={seed}&enhance=true")

            # Download the image and return as base64 so chat can display it
            img_resp = _get(url, timeout=30)
            if img_resp.content and len(img_resp.content) > 1000:
                # It's image data — encode as base64 regardless of content-type header
                b64 = base64.b64encode(img_resp.content).decode()
                data_url = f"data:image/jpeg;base64,{b64}"
                images.append({
                    "url":    url,
                    "b64":    data_url,
                    "prompt": full_prompt,
                    "width":  width,
                    "height": height,
                })
            else:
                # Fallback: return URL only
                images.append({
                    "url":    url,
                    "b64":    url,
                    "prompt": full_prompt,
                    "width":  width,
                    "height": height,
                })
        except Exception as e:
            errors.append(str(e))
            logger.error(f"Image gen error: {e}")

    return jsonify({
        "images":          images,
        "enhanced_prompt": full_prompt,
        "errors":          errors,
    })

@app.route("/api/files/scan", methods=["POST","OPTIONS"])
def files_scan():
    """Extract text from an uploaded file and return an AI summary."""
    if request.method == "OPTIONS":
        return jsonify({}), 200
    if 'file' not in request.files:
        return jsonify({"error": "No file provided"}), 400
    f = request.files['file']
    if not f.filename:
        return jsonify({"error": "Empty filename"}), 400

    filename = f.filename
    mime_type = f.content_type or "application/octet-stream"
    raw = f.read()

    extracted_text = ""
    metadata: dict = {}
    error_msg = None

    try:
        if mime_type == "text/plain" or filename.endswith(".txt"):
            extracted_text = raw.decode("utf-8", errors="replace")
        elif mime_type in ("application/pdf",) or filename.lower().endswith(".pdf"):
            try:
                import io
                # Try pypdf2 / pypdf
                try:
                    from pypdf import PdfReader
                    reader = PdfReader(io.BytesIO(raw))
                    metadata["pages"] = len(reader.pages)
                    extracted_text = "\n".join(
                        p.extract_text() or "" for p in reader.pages
                    )
                except ImportError:
                    try:
                        from PyPDF2 import PdfReader
                        reader = PdfReader(io.BytesIO(raw))
                        metadata["pages"] = len(reader.pages)
                        extracted_text = "\n".join(
                            p.extract_text() or "" for p in reader.pages
                        )
                    except ImportError:
                        extracted_text = "[PDF extraction not available — pypdf not installed]"
            except Exception as pdf_err:
                extracted_text = f"[PDF extraction failed: {pdf_err}]"
        elif mime_type in ("application/vnd.openxmlformats-officedocument.wordprocessingml.document",) \
                or filename.lower().endswith(".docx"):
            try:
                import io
                from docx import Document as DocxDoc
                doc = DocxDoc(io.BytesIO(raw))
                extracted_text = "\n".join(p.text for p in doc.paragraphs)
                metadata["paragraphs"] = len(doc.paragraphs)
            except ImportError:
                extracted_text = "[DOCX extraction not available — python-docx not installed]"
            except Exception as docx_err:
                extracted_text = f"[DOCX extraction failed: {docx_err}]"
        elif mime_type in (
            "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            "application/vnd.ms-excel",
        ) or filename.lower().endswith((".xlsx", ".xls")):
            try:
                import io
                import openpyxl
                wb = openpyxl.load_workbook(io.BytesIO(raw), read_only=True, data_only=True)
                rows_out = []
                for sheet in wb.worksheets:
                    rows_out.append(f"[Sheet: {sheet.title}]")
                    for row in sheet.iter_rows(values_only=True):
                        rows_out.append("\t".join(str(c) if c is not None else "" for c in row))
                extracted_text = "\n".join(rows_out)
                metadata["sheets"] = len(wb.worksheets)
            except ImportError:
                extracted_text = "[XLSX extraction not available — openpyxl not installed]"
            except Exception as xlsx_err:
                extracted_text = f"[XLSX extraction failed: {xlsx_err}]"
        elif mime_type.startswith("image/") or filename.lower().endswith((".jpg",".jpeg",".png",".gif",".webp")):
            import base64 as _b64
            b64 = _b64.b64encode(raw).decode()
            extracted_text = f"[Image: {filename}] (base64 encoded, {len(raw)} bytes)"
            metadata["image_b64"] = f"data:{mime_type};base64,{b64}"
        else:
            extracted_text = "[Unsupported file type]"
    except Exception as e:
        error_msg = str(e)
        extracted_text = ""

    if error_msg:
        return jsonify({"error": error_msg}), 500

    char_count = len(extracted_text)
    word_count = len(extracted_text.split()) if extracted_text else 0

    # Generate AI summary for text-based content
    summary = ""
    if extracted_text and not extracted_text.startswith("["):
        summary = _groq_sync([
            {"role": "system", "content": "You are a helpful assistant that summarizes documents concisely."},
            {"role": "user", "content": f"Summarize this document in 3-5 sentences:\n\n{extracted_text[:3000]}"},
        ])

    return jsonify({
        "mime_type":      mime_type,
        "file_name":      filename,
        "char_count":     char_count,
        "word_count":     word_count,
        "extracted_text": extracted_text[:5000],
        "summary":        summary,
        "metadata":       metadata,
    })

@app.route("/api/astrology", methods=["POST"])
def astro():
    d    = request.get_json(force=True) or {}
    name = d.get("name","User")
    dob  = d.get("date_of_birth","")
    r = _groq_sync([
        {"role":"system","content":"You are an expert astrologer."},
        {"role":"user","content":f"Give a birth chart reading for {name} born on {dob}."}])
    return jsonify({"reading":r,"name":name})

@app.route("/api/reverse")
def reverse_geocode():
    """Reverse geocode lat/lon to place name."""
    lat = request.args.get("lat","")
    lon = request.args.get("lon","")
    if not lat or not lon:
        return jsonify({"error":"lat and lon required"}), 400
    owm_key = os.getenv("OPENWEATHERMAP_API_KEY","")
    try:
        if owm_key:
            r = _get("https://api.openweathermap.org/geo/1.0/reverse",
                     params={"lat": lat, "lon": lon, "limit": 1, "appid": owm_key},
                     timeout=8)
            if r.is_success:
                data = r.json()
                if data:
                    x = data[0]
                    name = f"{x['name']}, {x.get('state','')} {x.get('country','')}".strip(", ")
                    return jsonify({"name": name, "lat": float(lat), "lon": float(lon)})
        # Fallback to Nominatim
        r = _get("https://nominatim.openstreetmap.org/reverse",
                 params={"lat": lat, "lon": lon, "format": "json", "zoom": 10},
                 headers={"User-Agent": "ARVOS/1.0"}, timeout=8)
        if r.is_success:
            data = r.json()
            addr = data.get("address", {})
            city = addr.get("city") or addr.get("town") or addr.get("village") or addr.get("county","")
            country = addr.get("country","")
            name = f"{city}, {country}".strip(", ") or data.get("display_name","")
            return jsonify({"name": name, "lat": float(lat), "lon": float(lon)})
        return jsonify({"name": f"{lat},{lon}", "lat": float(lat), "lon": float(lon)})
    except Exception as e:
        return jsonify({"name": f"{lat},{lon}", "lat": float(lat), "lon": float(lon)})

@app.route("/api/geocode")
def geocode():
    q = request.args.get("q","")
    if not q:
        return jsonify({"error":"q required"}), 400
    owm_key = os.getenv("OPENWEATHERMAP_API_KEY","")
    try:
        # Use OpenWeatherMap geocoding — much more accurate for city names
        if owm_key:
            r = _get(
                "https://api.openweathermap.org/geo/1.0/direct",
                params={"q": q, "limit": 5, "appid": owm_key},
                timeout=10)
            if r.is_success and r.json():
                results = [
                    {
                        "lat": float(x["lat"]),
                        "lon": float(x["lon"]),
                        "name": f"{x['name']}, {x.get('state','')} {x.get('country','')}".strip(", "),
                        "display_name": f"{x['name']}, {x.get('state','')} {x.get('country','')}".strip(", "),
                    }
                    for x in r.json()[:5]
                ]
                return jsonify({"results": results})

        # Fallback to Nominatim
        r = _get(
            "https://nominatim.openstreetmap.org/search",
            params={"q": q, "format": "json", "limit": 5, "addressdetails": 1},
            timeout=10, headers={"User-Agent":"ARVOS/1.0"})
        data = r.json() if r.is_success else []
        results = [
            {
                "lat": float(x["lat"]),
                "lon": float(x["lon"]),
                "name": x.get("display_name",""),
                "display_name": x.get("display_name",""),
            }
            for x in data[:5]
        ]
        if not results:
            return jsonify({"results": [], "error": "No location found"}), 404
        return jsonify({"results": results})
    except Exception as e:
        return jsonify({"error": str(e)}), 500

@app.route("/api/nearby")
def nearby():
    lat = request.args.get("lat", "0")
    lon = request.args.get("lon", "0")
    cat = request.args.get("category", "hospital")
    radius = request.args.get("radius", "5000")
    try:
        la, lo = float(lat), float(lon)
        rad = min(int(float(radius)), 10000)
        cat_search = {
            "hospital": "hospital",
            "pharmacy": "pharmacy",
            "police": "police station",
            "fire_station": "fire station",
            "restaurant": "restaurant",
            "grocery": "supermarket",
            "fuel": "petrol station",
            "bank": "bank",
            "airport": "airport",
            "school": "school",
            "hotel": "hotel",
            "bus_stop": "bus stop",
            "railway": "railway station",
        }.get(cat, cat)
        delta = rad / 111000
        r = _get(
            "https://nominatim.openstreetmap.org/search",
            params={
                "q": cat_search,
                "format": "json",
                "limit": 20,
                "viewbox": f"{lo-delta},{la+delta},{lo+delta},{la-delta}",
                "bounded": 1,
                "addressdetails": 1,
            },
            headers={"User-Agent": "ARVOS/1.0"},
            timeout=15,
        )
        if not r.is_success:
            return jsonify({"error": "Location service unavailable"}), 500
        items = r.json()
        results = []
        for x in items[:20]:
            r_lat, r_lon = float(x["lat"]), float(x["lon"])
            dlat = (r_lat - la) * 111000
            dlon = (r_lon - lo) * 111000 * 0.85
            dist = int((dlat**2 + dlon**2) ** 0.5)
            name = x.get("display_name","").split(",")[0] or cat_search.title()
            results.append({
                "name": name,
                "lat": r_lat,
                "lon": r_lon,
                "address": x.get("display_name",""),
                "phone": "",
                "website": "",
                "distance": dist,
                "tags": {},
            })
        results.sort(key=lambda x: x["distance"])
        return jsonify({"results": results, "source": "nominatim", "count": len(results)})
    except Exception as e:
        logger.error(f"Nearby error: {e}", exc_info=True)
        return jsonify({"error": str(e)}), 500


