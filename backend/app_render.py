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
        self.content = body_bytes
        self.text = body_bytes.decode("utf-8", errors="replace") if body_bytes else ""
        try:
            self._json = json.loads(self.text)
            self.status_code = 200
            self.is_success = True
            self.ok = True
        except Exception:
            self._json = None
            self.status_code = 500
            self.is_success = False
            self.ok = False
        self.headers = {}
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
            json={"model": model, "messages": messages, "stream": False, "max_tokens": 1024},
            headers=headers, timeout=60)
        if r.status_code == 429 and model == GROQ_MODEL:
            # Too large — retry with truncated messages and fallback model
            return _groq_sync(_truncate_messages(messages), model="allam-2-7b")
        if r.is_success:
            return r.json()["choices"][0]["message"]["content"].strip()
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
    uid = _uid()
    if uid == "guest": return jsonify({"error":"Not authenticated"}), 401
    try:
        with _db() as con:
            row = con.execute("SELECT id,email,name FROM users WHERE id=?",(uid,)).fetchone()
        if not row: return jsonify({"error":"Not found"}), 404
        return jsonify({"user":dict(row)})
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
    return jsonify({"conversations":[dict(r) for r in rows]})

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

@app.route("/api/conversations/<cid>")
def get_conv(cid):
    with _db() as con:
        msgs = con.execute(
            "SELECT * FROM messages WHERE conversation_id=? ORDER BY created_at",(cid,)).fetchall()
    # Filter out any rows missing required fields to prevent frontend TypeError
    valid = [dict(m) for m in msgs if m and m["role"] and m["content"] is not None]
    return jsonify({"messages": valid})

@app.route("/api/conversations/<cid>/messages", methods=["POST"])
def add_conv_message(cid):
    """Save a message to an existing conversation (used by image gen etc.)"""
    uid = _uid()
    d = request.get_json(force=True) or {}
    msg = (d.get("message") or d.get("content") or "").strip()
    image_data = d.get("image_data","")
    source = d.get("source","user")
    now = datetime.datetime.utcnow().isoformat()
    try:
        with _db() as con:
            # Ensure conversation exists
            if not con.execute("SELECT id FROM conversations WHERE id=?",(cid,)).fetchone():
                con.execute("INSERT INTO conversations VALUES (?,?,?,?,?)",
                            (cid, uid, msg[:50] or "Conversation", now, now))
            mid = str(uuid.uuid4())
            content = msg
            if image_data:
                content = f"[image]{image_data}"
            con.execute("INSERT OR IGNORE INTO messages VALUES (?,?,?,?,?)",
                        (mid, cid, source, content, now))
        return jsonify({"id": mid, "success": True})
    except Exception as e:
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
            if img_resp.is_success and img_resp.headers.get("content-type","").startswith("image"):
                b64 = base64.b64encode(img_resp.content).decode()
                mime = img_resp.headers.get("content-type","image/jpeg").split(";")[0]
                data_url = f"data:{mime};base64,{b64}"
                images.append({
                    "url":    url,
                    "b64":    data_url,
                    "prompt": full_prompt,
                    "width":  width,
                    "height": height,
                })
            else:
                # Fallback: return URL only (image will be blank in chat but visible in panel)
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
        rad = min(int(float(radius)), 10000)  # cap at 10km

        # Map frontend category names to OSM amenity/shop tags
        cat_map = {
            "hospital":    'amenity~"hospital|clinic|doctors"',
            "pharmacy":    'amenity="pharmacy"',
            "police":      'amenity="police"',
            "fire_station":'amenity="fire_station"',
            "restaurant":  'amenity~"restaurant|cafe|fast_food"',
            "grocery":     'shop~"supermarket|grocery|convenience"',
            "fuel":        'amenity="fuel"',
            "bank":        'amenity~"bank|atm"',
            "airport":     'aeroway~"aerodrome|airport"',
            "school":      'amenity~"school|university|college"',
            "hotel":       'tourism~"hotel|motel|hostel|guest_house"',
            "bus_stop":    'highway="bus_stop"',
            "railway":     'railway~"station|halt"',
        }

        osm_filter = cat_map.get(cat, f'amenity="{cat}"')

        # Overpass API query — finds real POIs around the coordinates
        query = f"""
[out:json][timeout:15];
(
  node[{osm_filter}](around:{rad},{la},{lo});
  way[{osm_filter}](around:{rad},{la},{lo});
);
out center 20;
"""
        # Try multiple Overpass endpoints for reliability
        overpass_endpoints = [
            "https://overpass-api.de/api/interpreter",
            "https://lz4.overpass-api.de/api/interpreter",
            "https://z.overpass-api.de/api/interpreter",
        ]
        resp = None
        for endpoint in overpass_endpoints:
            try:
                # Use curl directly with --data-urlencode to handle special chars
                result = subprocess.run(
                    ["curl", "-s", "-k", "--max-time", "20",
                     "-X", "POST", endpoint,
                     "--data-urlencode", f"data={query}"],
                    capture_output=True, timeout=25
                )
                if result.returncode == 0 and result.stdout:
                    try:
                        parsed = json.loads(result.stdout.decode("utf-8", errors="replace"))
                        resp = parsed
                        break
                    except Exception:
                        continue
            except Exception:
                continue

        if not resp or not isinstance(resp, dict):
            # Final fallback: Nominatim simple search
            nr = _get(
                "https://nominatim.openstreetmap.org/search",
                params={"q": cat, "format": "json", "limit": 15,
                        "viewbox": f"{lo-0.05},{la+0.05},{lo+0.05},{la-0.05}",
                        "bounded": 1},
                timeout=10,
                headers={"User-Agent": "ARVOS/1.0"})
            if nr.is_success:
                nom_results = []
                for x in nr.json()[:15]:
                    r_lat, r_lon = float(x["lat"]), float(x["lon"])
                    dlat = (r_lat - la) * 111000
                    dlon = (r_lon - lo) * 111000 * 0.85
                    dist = int((dlat**2 + dlon**2) ** 0.5)
                    nom_results.append({
                        "name": x.get("display_name","").split(",")[0],
                        "lat": r_lat, "lon": r_lon,
                        "address": x.get("display_name",""),
                        "phone": "", "website": "", "distance": dist, "tags": {}
                    })
                nom_results.sort(key=lambda x: x["distance"])
                return jsonify({"results": nom_results, "source": "nominatim", "count": len(nom_results)})
            return jsonify({"error": "Location service unavailable"}), 500

        elements = resp.get("elements", [])
        results = []
        for el in elements[:20]:
            tags = el.get("tags", {})
            name = tags.get("name") or tags.get("name:en") or cat.title()
            # Get coordinates — nodes have lat/lon directly, ways have center
            if el.get("type") == "node":
                r_lat, r_lon = el.get("lat", la), el.get("lon", lo)
            else:
                center = el.get("center", {})
                r_lat, r_lon = center.get("lat", la), center.get("lon", lo)

            # Calculate rough distance in meters
            dlat = (r_lat - la) * 111000
            dlon = (r_lon - lo) * 111000 * 0.85
            dist = int((dlat**2 + dlon**2) ** 0.5)

            results.append({
                "name":    name,
                "lat":     r_lat,
                "lon":     r_lon,
                "address": tags.get("addr:full") or tags.get("addr:street", ""),
                "phone":   tags.get("phone") or tags.get("contact:phone", ""),
                "website": tags.get("website") or tags.get("contact:website", ""),
                "distance": dist,
                "tags":    {k: v for k, v in tags.items() if k in ("opening_hours","operator","brand")},
            })

        # Sort by distance
        results.sort(key=lambda x: x["distance"])

        return jsonify({"results": results, "source": "overpass", "count": len(results)})

    except Exception as e:
        logger.error(f"Nearby error: {e}", exc_info=True)
        return jsonify({"error": str(e)}), 500

@app.route("/api/apps/launch", methods=["POST"])
def launch(): return jsonify({"error":"Not available on cloud"}), 501

@app.route("/api/apps/discover", methods=["POST"])
def discover(): return jsonify({"found":False})

@app.route("/api/files/scan", methods=["POST"])
def scan():
    if "file" not in request.files:
        return jsonify({"error": "No file uploaded"}), 400
    f = request.files["file"]
    filename = f.filename or "file"
    ext = filename.rsplit(".", 1)[-1].lower() if "." in filename else ""
    question = (request.form.get("question") or "").strip()

    try:
        content = ""
        mime = ""

        if ext in ("txt", "csv", "md", "py", "js", "ts", "json", "xml", "html", "css"):
            raw_bytes = f.read()
            content = raw_bytes.decode("utf-8", errors="ignore")
            mime = "text/plain"

        elif ext == "pdf":
            try:
                import io
                raw = f.read()
                try:
                    import PyPDF2
                    reader = PyPDF2.PdfReader(io.BytesIO(raw))
                    content = "\n".join(
                        page.extract_text() or "" for page in reader.pages
                    )
                except ImportError:
                    content = raw.decode("utf-8", errors="ignore")[:5000]
            except Exception as e:
                content = f"Could not extract PDF text: {e}"
            mime = "application/pdf"

        elif ext in ("docx",):
            try:
                import io
                from docx import Document
                doc = Document(io.BytesIO(f.read()))
                content = "\n".join(p.text for p in doc.paragraphs if p.text.strip())
                mime = "application/vnd.openxmlformats-officedocument.wordprocessingml.document"
            except ImportError:
                content = "DOCX parsing requires python-docx"
            except Exception as e:
                content = f"Could not extract DOCX: {e}"

        elif ext in ("jpg", "jpeg", "png", "gif", "webp", "bmp"):
            import base64
            img_b64 = base64.b64encode(f.read()).decode()
            mime = f"image/{ext}"
            prompt = question or "Describe this image in detail."
            summary = _groq_sync([
                {"role": "system", "content": "You are an image analysis assistant."},
                {"role": "user", "content": f"An image file named '{filename}' was uploaded. {prompt} Provide a helpful description based on the filename and any context clues."}
            ])
            words = summary.split()
            return jsonify({
                "filename":       filename,
                "extracted_text": f"[Image file: {filename}]",
                "content":        f"[Image file: {filename}]",
                "summary":        summary,
                "mime_type":      mime,
                "type":           ext,
                "char_count":     len(summary),
                "word_count":     len(words),
                "size":           len(img_b64),
                "metadata":       {"type": "image", "format": ext},
                "success":        True,
            })
        else:
            # Try to read as text anyway
            try:
                content = f.read().decode("utf-8", errors="ignore")
                mime = "text/plain"
            except Exception:
                return jsonify({"error": f"Unsupported file type: .{ext}"}), 400

        if not content.strip():
            return jsonify({"error": "Could not extract text from file — file may be empty or encrypted"}), 400

        # Truncate for Groq context limit
        truncated = content[:6000] if len(content) > 6000 else content

        # Build prompt
        if question:
            prompt_text = f"File: {filename}\n\nContent:\n{truncated}\n\nQuestion: {question}"
        else:
            prompt_text = (
                f"Analyze this document from '{filename}'.\n"
                f"Provide:\n1) Brief overview (2-3 sentences)\n"
                f"2) Key points (max 5 bullets)\n"
                f"3) Any important data or findings\n\n"
                f"Content:\n{truncated}"
            )

        summary = _groq_sync([
            {"role": "system", "content": "You are a document analysis assistant. Be concise and accurate."},
            {"role": "user",   "content": prompt_text}
        ])

        words = truncated.split()
        return jsonify({
            "filename":       filename,
            "extracted_text": truncated,
            "content":        truncated,
            "summary":        summary or "Could not generate summary.",
            "mime_type":      mime,
            "type":           ext,
            "char_count":     len(truncated),
            "word_count":     len(words),
            "size":           len(content),
            "metadata":       {"extension": ext, "total_chars": len(content)},
            "success":        True,
        })

    except Exception as e:
        logger.error(f"File scan error: {e}", exc_info=True)
        return jsonify({"error": str(e)}), 500

@app.route("/api/folders", methods=["GET","POST","DELETE"])
def folders(): return jsonify({"folders":[]})

@app.route("/api/session", methods=["POST","GET"])
def session(): return jsonify({"session_id":str(uuid.uuid4())})

@app.route("/api/spotify/auth-url")
def sp_auth(): return jsonify({"url":"","error":"Spotify not configured on cloud"})

@app.route("/api/spotify/<path:p>", methods=["GET","POST","PUT"])
def sp_stub(p): return jsonify({"error":"Spotify not configured on cloud"}), 503

# ── Companion Agent Routes ────────────────────────────────────────────────────

@app.route('/api/agent/status')
def agent_status():
    uid = _uid()
    with _agent_lock:
        sess = _agent_sessions.get(uid)
    if sess:
        return jsonify({
            'connected': True,
            'connected_at': sess['connected_at'].isoformat() if sess.get('connected_at') else None,
            'app_count': len(sess.get('apps', [])),
        })
    return jsonify({'connected': False})

@app.route('/api/agent/pair', methods=['POST'])
def agent_pair():
    uid = _uid()
    if uid == 'guest':
        return jsonify({'error': 'Authentication required'}), 401
    token = _agent_token(uid)
    server_url = request.host_url.replace('http://', 'wss://').replace('https://', 'wss://').rstrip('/')
    return jsonify({'token': token, 'server': server_url + '/ws/agent', 'user_id': uid})

@app.route('/api/agent/apps')
def agent_apps():
    uid = _uid()
    if uid == 'guest':
        return jsonify({'error': 'Authentication required'}), 401
    with _agent_lock:
        sess = _agent_sessions.get(uid)
    if not sess:
        return jsonify({'error': 'Agent not connected'}), 503
    # Request fresh app list
    ws = sess.get('ws')
    try:
        ws.send(json.dumps({'type': 'list_apps'}))
    except Exception:
        pass
    # Wait up to 10s for apps to populate
    for _ in range(20):
        time.sleep(0.5)
        with _agent_lock:
            s = _agent_sessions.get(uid)
        if s and s.get('apps'):
            return jsonify({'apps': s['apps'], 'count': len(s['apps'])})
    with _agent_lock:
        s = _agent_sessions.get(uid)
    return jsonify({'apps': s.get('apps', []) if s else [], 'count': 0})

@app.route('/api/agent/launch', methods=['POST'])
def agent_launch():
    uid = _uid()
    if uid == 'guest':
        return jsonify({'error': 'Authentication required'}), 401
    d = request.get_json(force=True) or {}
    path = d.get('path', '')
    app_name = d.get('name', '')
    if not path:
        return jsonify({'error': 'path required'}), 400
    with _agent_lock:
        sess = _agent_sessions.get(uid)
    if not sess:
        return jsonify({'error': 'Agent not connected'}), 503
    req_id = str(uuid.uuid4())
    result_holder = {}
    result_event = threading.Event()
    with _agent_lock:
        if uid in _agent_sessions:
            if '_pending' not in _agent_sessions[uid]:
                _agent_sessions[uid]['_pending'] = {}
            _agent_sessions[uid]['_pending'][req_id] = {'event': result_event, 'result': result_holder}
    try:
        sess['ws'].send(json.dumps({'type': 'launch', 'id': req_id, 'path': path}))
    except Exception as e:
        return jsonify({'error': f'Send failed: {e}'}), 500
    result_event.wait(timeout=10)
    if result_holder.get('success') is True:
        return jsonify({'success': True, 'name': app_name})
    return jsonify({'success': False, 'error': result_holder.get('error', 'Timeout or unknown error')}), 500

@sock.route('/ws/agent')
def ws_agent(ws):
    # Step 1: wait for auth message
    try:
        raw = ws.receive(timeout=15)
    except Exception:
        return
    if not raw:
        return
    try:
        msg = json.loads(raw)
    except Exception:
        return
    if msg.get('type') != 'auth':
        ws.send(json.dumps({'type': 'auth_fail', 'error': 'First message must be auth'}))
        return
    token = msg.get('token', '')
    uid = _user_id_for_token(token)
    if not uid:
        ws.send(json.dumps({'type': 'auth_fail', 'error': 'Invalid token'}))
        return
    ws.send(json.dumps({'type': 'auth_ok', 'user_id': uid}))
    # Register session
    with _agent_lock:
        _agent_sessions[uid] = {
            'ws': ws,
            'apps': [],
            'connected_at': datetime.datetime.utcnow(),
            'token': token,
            '_pending': {},
        }
    logger.info(f'[Agent] Connected: user={uid}')
    try:
        while True:
            try:
                raw = ws.receive(timeout=60)
            except Exception:
                break
            if raw is None:
                break
            try:
                msg = json.loads(raw)
            except Exception:
                continue
            mtype = msg.get('type')
            if mtype == 'apps':
                with _agent_lock:
                    if uid in _agent_sessions:
                        _agent_sessions[uid]['apps'] = msg.get('apps', [])
            elif mtype == 'launch_result':
                req_id = msg.get('id')
                with _agent_lock:
                    pending = _agent_sessions.get(uid, {}).get('_pending', {})
                    if req_id in pending:
                        pending[req_id]['result']['success'] = msg.get('success', False)
                        pending[req_id]['result']['error'] = msg.get('error', '')
                        pending[req_id]['event'].set()
            elif mtype == 'pong':
                pass
    finally:
        with _agent_lock:
            _agent_sessions.pop(uid, None)
        logger.info(f'[Agent] Disconnected: user={uid}')

if __name__ == "__main__":
    port = int(os.environ.get("PORT", 5000))
    app.run(host="0.0.0.0", port=port, debug=False)
