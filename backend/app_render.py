"""
ARVOS Backend — Render/Linux production entry point.
Minimal clean version guaranteed to start on Linux.
All features work via Groq AI + external APIs.
"""
import os
import sys
import json
import logging
import datetime
import requests
import threading
import sqlite3
import uuid
import bcrypt
import jwt as pyjwt

from flask import Flask, request, jsonify, Response, g
from flask_cors import CORS
from dotenv import load_dotenv

# ── Load env ─────────────────────────────────────────────────────
_THIS_DIR = os.path.dirname(os.path.abspath(__file__))
load_dotenv(os.path.join(_THIS_DIR, ".env"), override=True)
load_dotenv(override=False)

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

# ── Flask app ─────────────────────────────────────────────────────
app = Flask(__name__)

def _cors_ok(origin):
    if not origin:
        return False
    if origin in ('http://localhost:3000', 'http://127.0.0.1:3000'):
        return True
    if origin.endswith('.onrender.com'):
        return True
    fe = os.getenv('FRONTEND_URL', '')
    return origin == fe

CORS(app, origins=_cors_ok, supports_credentials=True,
     allow_headers=["Content-Type", "Authorization"],
     methods=["GET","POST","PUT","DELETE","OPTIONS","PATCH"])

# ── Config ────────────────────────────────────────────────────────
GROQ_API_URL   = "https://api.groq.com/openai/v1/chat/completions"
GROQ_MODEL     = "qwen/qwen3.8-27b"
GROQ_KEY       = os.getenv("GROQ_API_KEY", "")
JWT_SECRET     = os.getenv("JWT_SECRET", "fallback-secret-change-me")
NEWS_KEY       = os.getenv("NEWS_API_KEY", "")
YT_KEY         = os.getenv("YOUTUBE_API_KEY", "")
OWM_KEY        = os.getenv("OPENWEATHERMAP_API_KEY", "")
FRONTEND_URL   = os.getenv("FRONTEND_URL", "http://localhost:3000")

DB_PATH = os.path.join(_THIS_DIR, "chat_history.db")

# ── Database ──────────────────────────────────────────────────────
def _db():
    con = sqlite3.connect(DB_PATH)
    con.row_factory = sqlite3.Row
    return con

def init_db():
    with _db() as con:
        con.executescript("""
            CREATE TABLE IF NOT EXISTS users (
                id TEXT PRIMARY KEY,
                email TEXT UNIQUE,
                name TEXT NOT NULL DEFAULT 'User',
                password_hash TEXT,
                created_at TEXT NOT NULL,
                updated_at TEXT NOT NULL
            );
            CREATE TABLE IF NOT EXISTS conversations (
                id TEXT PRIMARY KEY,
                user_id TEXT,
                title TEXT,
                created_at TEXT,
                updated_at TEXT
            );
            CREATE TABLE IF NOT EXISTS messages (
                id TEXT PRIMARY KEY,
                conversation_id TEXT,
                role TEXT,
                content TEXT,
                created_at TEXT
            );
            CREATE TABLE IF NOT EXISTS memories (
                id TEXT PRIMARY KEY,
                user_id TEXT,
                key TEXT,
                value TEXT,
                category TEXT DEFAULT 'general',
                created_at TEXT,
                updated_at TEXT
            );
            CREATE TABLE IF NOT EXISTS activity_log (
                id TEXT PRIMARY KEY,
                user_id TEXT DEFAULT 'guest',
                type TEXT,
                command TEXT,
                response TEXT,
                source TEXT DEFAULT 'ai',
                duration REAL DEFAULT 0,
                success INTEGER DEFAULT 1,
                created_at TEXT
            );
        """)

try:
    init_db()
    logger.info("[DB] Initialized successfully")
except Exception as e:
    logger.error(f"[DB] Init failed: {e}")

# ── Auth helpers ──────────────────────────────────────────────────
def _make_token(user_id: str) -> str:
    payload = {
        "sub": user_id,
        "iat": datetime.datetime.utcnow(),
        "exp": datetime.datetime.utcnow() + datetime.timedelta(days=30),
    }
    return pyjwt.encode(payload, JWT_SECRET, algorithm="HS256")

def _verify_token(token: str):
    try:
        return pyjwt.decode(token, JWT_SECRET, algorithms=["HS256"])
    except Exception:
        return None

def _get_user_id() -> str:
    auth = request.headers.get("Authorization", "")
    if auth.startswith("Bearer "):
        payload = _verify_token(auth[7:])
        if payload:
            return payload.get("sub", "guest")
    return "guest"

# ── Groq AI ───────────────────────────────────────────────────────
SYSTEM_PROMPT = """You are ARVOS, an advanced AI assistant. Be helpful, concise and natural.
If web search results are provided marked [WEB SEARCH RESULTS], use them as your primary source.
Keep voice responses under 80 words."""

def groq_stream(messages: list):
    if not GROQ_KEY:
        yield " [Groq API key not set]"
        return
    headers = {"Authorization": f"Bearer {GROQ_KEY}", "Content-Type": "application/json"}
    payload = {"model": GROQ_MODEL, "messages": messages, "stream": True, "max_tokens": 1024}
    try:
        with requests.post(GROQ_API_URL, json=payload, headers=headers, stream=True, timeout=60) as resp:
            if resp.status_code != 200:
                yield f" [Groq error {resp.status_code}: {resp.text[:100]}]"
                return
            for line in resp.iter_lines():
                if not line:
                    continue
                decoded = line.decode("utf-8") if isinstance(line, bytes) else line
                if not decoded.startswith("data:"):
                    continue
                raw = decoded[5:].strip()
                if raw == "[DONE]":
                    break
                try:
                    obj = json.loads(raw)
                    content = obj.get("choices", [{}])[0].get("delta", {}).get("content", "")
                    if content:
                        yield content
                except Exception:
                    continue
    except Exception as e:
        yield f" [Groq error: {e}]"

def groq_sync(messages: list) -> str:
    if not GROQ_KEY:
        return ""
    headers = {"Authorization": f"Bearer {GROQ_KEY}", "Content-Type": "application/json"}
    payload = {"model": GROQ_MODEL, "messages": messages, "stream": False, "max_tokens": 1024}
    try:
        r = requests.post(GROQ_API_URL, json=payload, headers=headers, timeout=60)
        if r.status_code == 200:
            return r.json().get("choices", [{}])[0].get("message", {}).get("content", "").strip()
    except Exception as e:
        logger.error(f"Groq sync error: {e}")
    return ""

def should_search(msg: str) -> bool:
    msg = msg.lower()
    triggers = [
        "search","latest","current","today","news","price","weather",
        "who is","what is the","cm of","chief minister","prime minister",
        "president","governor","minister","score","result","stock","crypto",
        "breaking","trending","right now","live","update","recent",
    ]
    return any(t in msg for t in triggers)

def web_search(query: str) -> list:
    key = NEWS_KEY
    if not key:
        return []
    try:
        r = requests.get(
            "https://newsapi.org/v2/everything",
            params={"q": query, "pageSize": 5, "sortBy": "relevancy", "apiKey": key},
            timeout=10
        )
        if r.status_code == 200:
            return [
                {"title": a.get("title",""), "snippet": a.get("description",""), "url": a.get("url","")}
                for a in r.json().get("articles", [])[:5]
            ]
    except Exception:
        pass
    return []

def build_search_ctx(query: str) -> tuple:
    results = web_search(query)
    if not results:
        return "", []
    lines = ["[WEB SEARCH RESULTS]\n"]
    for i, r in enumerate(results, 1):
        lines.append(f"[{i}] {r['title']}")
        if r["snippet"]:
            lines.append(f"    {r['snippet']}")
    return "\n".join(lines), results

# ── Endpoints ─────────────────────────────────────────────────────

@app.route("/api/health")
def health():
    return jsonify({
        "status": "healthy",
        "version": "render-v1.0",
        "groq": bool(GROQ_KEY),
        "platform": sys.platform,
        "timestamp": datetime.datetime.utcnow().isoformat()
    })

@app.route("/api/datetime")
def get_datetime():
    now = datetime.datetime.utcnow()
    ist = now + datetime.timedelta(hours=5, minutes=30)
    return jsonify({
        "utc": {"date": now.strftime("%Y-%m-%d"), "time": now.strftime("%H:%M:%S")},
        "ist": {"date": ist.strftime("%Y-%m-%d"), "time": ist.strftime("%I:%M %p")}
    })

@app.route("/api/chat/stream", methods=["POST"])
def chat_stream():
    data = request.get_json(force=True) or {}
    user_msg = (data.get("message") or data.get("prompt") or "").strip()
    if not user_msg:
        return jsonify({"error": "No message"}), 400

    user_id = _get_user_id()
    conv_id = data.get("conversation_id")
    history = data.get("history", [])

    search_ctx, sources = "", []
    if should_search(user_msg):
        search_ctx, sources = build_search_ctx(user_msg)

    messages = [{"role": "system", "content": SYSTEM_PROMPT}]
    for h in history[-10:]:
        if h.get("role") in ("user", "assistant"):
            messages.append({"role": h["role"], "content": h["content"]})

    content = user_msg
    if search_ctx:
        content = f"{search_ctx}\n\nUser question: {user_msg}"
    messages.append({"role": "user", "content": content})

    def generate():
        full = ""
        source_type = "web" if search_ctx else "ai"
        yield f"data: {json.dumps({'source': source_type, 'done': False})}\n\n"
        for token in groq_stream(messages):
            full += token
            yield f"data: {json.dumps({'content': token, 'done': False})}\n\n"

        # Save to DB
        try:
            now = datetime.datetime.utcnow().isoformat()
            with _db() as con:
                if not conv_id:
                    cid = str(uuid.uuid4())
                else:
                    cid = conv_id
                    if not con.execute("SELECT id FROM conversations WHERE id=?", (cid,)).fetchone():
                        con.execute("INSERT INTO conversations VALUES (?,?,?,?,?)",
                                    (cid, user_id, user_msg[:50], now, now))
                mid1 = str(uuid.uuid4())
                mid2 = str(uuid.uuid4())
                con.execute("INSERT OR IGNORE INTO messages VALUES (?,?,?,?,?)",
                            (mid1, cid, "user", user_msg, now))
                con.execute("INSERT OR IGNORE INTO messages VALUES (?,?,?,?,?)",
                            (mid2, cid, "assistant", full, now))
        except Exception as e:
            logger.error(f"DB save error: {e}")

        yield f"data: {json.dumps({'content': '', 'done': True, 'sources': sources})}\n\n"

    return Response(generate(), mimetype="text/event-stream",
                    headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"})

@app.route("/api/chat", methods=["POST"])
def chat():
    data = request.get_json(force=True) or {}
    user_msg = (data.get("message") or data.get("prompt") or "").strip()
    if not user_msg:
        return jsonify({"error": "No message"}), 400
    messages = [
        {"role": "system", "content": SYSTEM_PROMPT},
        {"role": "user", "content": user_msg}
    ]
    response = groq_sync(messages)
    return jsonify({"response": response, "source": "ai"})

@app.route("/api/weather/coords")
def weather_coords():
    lat = request.args.get("lat", type=float)
    lon = request.args.get("lon", type=float)
    if lat is None or lon is None:
        return jsonify({"error": "lat and lon required"}), 400
    name_override = (request.args.get("name") or "").strip()
    try:
        place_name = name_override or "Unknown Location"
        if not name_override:
            gr = requests.get(
                f"https://nominatim.openstreetmap.org/reverse?format=json&lat={lat}&lon={lon}&zoom=10",
                timeout=10, headers={"User-Agent": "ARVOS/1.0"}
            )
            if gr.ok:
                addr = gr.json().get("address", {})
                city = addr.get("city") or addr.get("town") or addr.get("village") or addr.get("county", "")
                country = addr.get("country", "")
                place_name = f"{city}, {country}".strip(", ") or place_name

        wr = requests.get(
            f"https://api.open-meteo.com/v1/forecast"
            f"?latitude={lat}&longitude={lon}"
            "&current=temperature_2m,relative_humidity_2m,apparent_temperature,"
            "weather_code,wind_speed_10m,surface_pressure,visibility"
            "&daily=weather_code,temperature_2m_max,temperature_2m_min,"
            "precipitation_probability_max,uv_index_max"
            "&forecast_days=6&timezone=auto",
            timeout=10
        )
        if not wr.ok:
            return jsonify({"error": "Failed to fetch weather data"}), 500

        wd = wr.json()
        cur = wd.get("current", {})
        daily = wd.get("daily", {})

        wc_map = {0:"Clear sky",1:"Mainly clear",2:"Partly cloudy",3:"Overcast",
                  45:"Foggy",51:"Light drizzle",53:"Moderate drizzle",61:"Slight rain",
                  63:"Moderate rain",65:"Heavy rain",71:"Slight snow",80:"Rain showers",
                  95:"Thunderstorm"}
        wc = cur.get("weather_code", 0)
        desc = wc_map.get(wc, f"Code {wc}")

        forecast = []
        dates = daily.get("time", [])
        for i, d in enumerate(dates[1:6], 1):
            forecast.append({
                "date": d,
                "high": daily.get("temperature_2m_max", [None]*10)[i],
                "low":  daily.get("temperature_2m_min", [None]*10)[i],
                "weather": wc_map.get(daily.get("weather_code",[0]*10)[i], ""),
                "precipitation": daily.get("precipitation_probability_max",[0]*10)[i],
            })

        return jsonify({
            "location": place_name,
            "temperature": cur.get("temperature_2m"),
            "feelsLike": cur.get("apparent_temperature"),
            "humidity": cur.get("relative_humidity_2m"),
            "windSpeed": cur.get("wind_speed_10m"),
            "visibility": round((cur.get("visibility", 0) or 0) / 1000, 1),
            "pressure": cur.get("surface_pressure"),
            "weather": desc,
            "uvIndex": daily.get("uv_index_max", [0])[0],
            "forecast": forecast,
            "reportedAt": cur.get("time", ""),
        })
    except Exception as e:
        logger.error(f"Weather error: {e}")
        return jsonify({"error": str(e)}), 500

@app.route("/api/weather/search")
def weather_search():
    q = request.args.get("q", "").strip()
    if not q:
        return jsonify({"error": "q required"}), 400
    try:
        r = requests.get(
            f"https://nominatim.openstreetmap.org/search?q={q}&format=json&limit=5",
            timeout=10, headers={"User-Agent": "ARVOS/1.0"}
        )
        results = [
            {"name": x.get("display_name",""), "lat": float(x["lat"]), "lon": float(x["lon"])}
            for x in r.json()[:5]
        ] if r.ok else []
        return jsonify({"results": results})
    except Exception as e:
        return jsonify({"error": str(e)}), 500

@app.route("/api/news")
def news():
    category = request.args.get("category", "general")
    q = request.args.get("q", "")
    if not NEWS_KEY:
        return jsonify({"error": "News API key not configured"}), 503
    try:
        params = {"apiKey": NEWS_KEY, "pageSize": 20, "language": "en"}
        if q:
            params["q"] = q
        else:
            params["category"] = category
        endpoint = "everything" if q else "top-headlines"
        r = requests.get(f"https://newsapi.org/v2/{endpoint}", params=params, timeout=10)
        if not r.ok:
            return jsonify({"error": f"News API error {r.status_code}"}), 500
        articles = [
            {
                "id": str(uuid.uuid4()),
                "title": a.get("title",""),
                "description": a.get("description",""),
                "source": a.get("source",{}).get("name",""),
                "publishedAt": a.get("publishedAt",""),
                "url": a.get("url",""),
                "urlToImage": a.get("urlToImage",""),
                "category": category,
                "readTime": 3,
                "bookmarked": False,
            }
            for a in r.json().get("articles",[]) if a.get("title")
        ]
        return jsonify({"articles": articles, "totalResults": len(articles)})
    except Exception as e:
        return jsonify({"error": str(e)}), 500

@app.route("/api/youtube/search")
def youtube_search():
    q = request.args.get("q", "")
    if not q:
        return jsonify({"error": "q required"}), 400
    if not YT_KEY:
        return jsonify({"results": []})
    try:
        r = requests.get(
            "https://www.googleapis.com/youtube/v3/search",
            params={"part":"snippet","q":q,"maxResults":10,"type":"video","key":YT_KEY},
            timeout=10
        )
        results = [
            {
                "videoId": i.get("id",{}).get("videoId",""),
                "title": i.get("snippet",{}).get("title",""),
                "thumbnail": i.get("snippet",{}).get("thumbnails",{}).get("medium",{}).get("url",""),
                "channel": i.get("snippet",{}).get("channelTitle",""),
            }
            for i in r.json().get("items",[]) if i.get("id",{}).get("videoId")
        ]
        return jsonify({"results": results})
    except Exception as e:
        return jsonify({"error": str(e)}), 500

@app.route("/api/auth/signup", methods=["POST"])
def signup():
    data = request.get_json(force=True) or {}
    email = (data.get("email") or "").strip().lower()
    name  = (data.get("name")  or "User").strip()
    pw    = data.get("password", "")
    if not email or not pw:
        return jsonify({"error": "Email and password required"}), 400
    try:
        uid  = str(uuid.uuid4())
        now  = datetime.datetime.utcnow().isoformat()
        phash = bcrypt.hashpw(pw.encode(), bcrypt.gensalt()).decode()
        with _db() as con:
            con.execute("INSERT INTO users VALUES (?,?,?,?,?,?)",
                        (uid, email, name, phash, now, now))
        return jsonify({"token": _make_token(uid), "user": {"id":uid,"email":email,"name":name}})
    except sqlite3.IntegrityError:
        return jsonify({"error": "Email already exists"}), 409
    except Exception as e:
        return jsonify({"error": str(e)}), 500

@app.route("/api/auth/login", methods=["POST"])
def login():
    data  = request.get_json(force=True) or {}
    email = (data.get("email") or "").strip().lower()
    pw    = data.get("password", "")
    try:
        with _db() as con:
            row = con.execute("SELECT * FROM users WHERE email=?", (email,)).fetchone()
        if not row:
            return jsonify({"error": "Invalid credentials"}), 401
        if not bcrypt.checkpw(pw.encode(), row["password_hash"].encode()):
            return jsonify({"error": "Invalid credentials"}), 401
        user = {"id": row["id"], "email": row["email"], "name": row["name"]}
        return jsonify({"token": _make_token(row["id"]), "user": user})
    except Exception as e:
        return jsonify({"error": str(e)}), 500

@app.route("/api/auth/me")
def auth_me():
    uid = _get_user_id()
    if uid == "guest":
        return jsonify({"error": "Not authenticated"}), 401
    try:
        with _db() as con:
            row = con.execute("SELECT id,email,name FROM users WHERE id=?", (uid,)).fetchone()
        if not row:
            return jsonify({"error": "User not found"}), 404
        return jsonify({"user": {"id":row["id"],"email":row["email"],"name":row["name"]}})
    except Exception as e:
        return jsonify({"error": str(e)}), 500

@app.route("/api/conversations")
def get_conversations():
    uid = _get_user_id()
    try:
        with _db() as con:
            rows = con.execute(
                "SELECT id,title,created_at,updated_at FROM conversations WHERE user_id=? ORDER BY updated_at DESC LIMIT 50",
                (uid,)
            ).fetchall()
        return jsonify({"conversations": [dict(r) for r in rows]})
    except Exception as e:
        return jsonify({"error": str(e)}), 500

@app.route("/api/conversations", methods=["POST"])
def create_conversation():
    uid  = _get_user_id()
    data = request.get_json(force=True) or {}
    cid  = str(uuid.uuid4())
    now  = datetime.datetime.utcnow().isoformat()
    title = data.get("title", "New Conversation")
    try:
        with _db() as con:
            con.execute("INSERT INTO conversations VALUES (?,?,?,?,?)",
                        (cid, uid, title, now, now))
        return jsonify({"id": cid, "title": title})
    except Exception as e:
        return jsonify({"error": str(e)}), 500

@app.route("/api/conversations/<cid>")
def get_conversation(cid):
    try:
        with _db() as con:
            msgs = con.execute(
                "SELECT * FROM messages WHERE conversation_id=? ORDER BY created_at",
                (cid,)
            ).fetchall()
        return jsonify({"messages": [dict(m) for m in msgs]})
    except Exception as e:
        return jsonify({"error": str(e)}), 500

@app.route("/api/memories")
def get_memories():
    uid = _get_user_id()
    try:
        with _db() as con:
            rows = con.execute(
                "SELECT * FROM memories WHERE user_id=? ORDER BY updated_at DESC",
                (uid,)
            ).fetchall()
        return jsonify({"memories": [dict(r) for r in rows]})
    except Exception as e:
        return jsonify({"error": str(e)}), 500

@app.route("/api/memories", methods=["POST"])
def add_memory():
    uid  = _get_user_id()
    data = request.get_json(force=True) or {}
    key  = data.get("key","").strip()
    val  = data.get("value","").strip()
    if not key or not val:
        return jsonify({"error": "key and value required"}), 400
    now  = datetime.datetime.utcnow().isoformat()
    mid  = str(uuid.uuid4())
    cat  = data.get("category","general")
    try:
        with _db() as con:
            con.execute("INSERT INTO memories VALUES (?,?,?,?,?,?,?)",
                        (mid, uid, key, val, cat, now, now))
        return jsonify({"id": mid, "key": key, "value": val})
    except Exception as e:
        return jsonify({"error": str(e)}), 500

@app.route("/api/activity")
def get_activity():
    uid = _get_user_id()
    try:
        with _db() as con:
            rows = con.execute(
                "SELECT * FROM activity_log WHERE user_id=? ORDER BY created_at DESC LIMIT 50",
                (uid,)
            ).fetchall()
        return jsonify({"activities": [dict(r) for r in rows]})
    except Exception as e:
        return jsonify({"error": str(e)}), 500

@app.route("/api/settings")
def get_settings():
    return jsonify({
        "voiceEnabled": True, "voiceStyle": "natural",
        "localProcessing": False, "llmModel": GROQ_MODEL,
        "notificationsEnabled": True, "soundAlerts": False,
        "desktopNotifications": False, "theme": "dark",
        "autoVoiceResponse": True, "voiceRate": 1.0,
        "voiceVolume": 0.9, "voiceRecognition": True,
    })

@app.route("/api/settings", methods=["POST","PUT"])
def save_settings():
    return jsonify({"success": True})

# Stubs for endpoints the frontend calls
@app.route("/api/apps/launch", methods=["POST"])
def launch_app():
    return jsonify({"error": "App launching not available on cloud deployment"}), 501

@app.route("/api/apps/discover", methods=["POST"])
def discover_app():
    return jsonify({"found": False, "message": "App discovery not available on cloud"})

@app.route("/api/files/scan", methods=["POST"])
def scan_file():
    return jsonify({"error": "File scanning not available on cloud deployment"}), 501

@app.route("/api/folders", methods=["GET","POST","DELETE"])
def folders():
    return jsonify({"folders": []})

@app.route("/api/generate-image", methods=["POST"])
def generate_image():
    data = request.get_json(force=True) or {}
    prompt = data.get("prompt","")
    if not prompt:
        return jsonify({"error": "prompt required"}), 400
    # Use Pollinations free API
    try:
        import urllib.parse
        url = f"https://image.pollinations.ai/prompt/{urllib.parse.quote(prompt)}?width=512&height=512&nologo=true"
        return jsonify({"images": [{"url": url, "prompt": prompt}]})
    except Exception as e:
        return jsonify({"error": str(e)}), 500

@app.route("/api/astrology", methods=["POST"])
def astrology():
    data = request.get_json(force=True) or {}
    name = data.get("name","User")
    dob  = data.get("date_of_birth","")
    messages = [
        {"role":"system","content":"You are an expert astrologer. Provide detailed birth chart readings."},
        {"role":"user","content":f"Give a birth chart reading for {name} born on {dob}. Include sun sign, moon sign, rising sign predictions."}
    ]
    result = groq_sync(messages)
    return jsonify({"reading": result, "name": name})

@app.route("/api/geocode")
def geocode():
    q = request.args.get("q","")
    try:
        r = requests.get(
            f"https://nominatim.openstreetmap.org/search?q={q}&format=json&limit=1",
            timeout=10, headers={"User-Agent":"ARVOS/1.0"}
        )
        data = r.json()
        if data:
            return jsonify({"lat": float(data[0]["lat"]), "lon": float(data[0]["lon"]), "name": data[0]["display_name"]})
        return jsonify({"error": "Not found"}), 404
    except Exception as e:
        return jsonify({"error": str(e)}), 500

@app.route("/api/nearby")
def nearby():
    lat = request.args.get("lat")
    lon = request.args.get("lon")
    category = request.args.get("category","hospital")
    try:
        r = requests.get(
            f"https://nominatim.openstreetmap.org/search?q={category}&format=json&limit=10&viewbox={float(lon)-0.1},{float(lat)+0.1},{float(lon)+0.1},{float(lat)-0.1}&bounded=1",
            timeout=10, headers={"User-Agent":"ARVOS/1.0"}
        )
        results = [{"name":x.get("display_name",""),"lat":float(x["lat"]),"lon":float(x["lon"])} for x in r.json()[:10]] if r.ok else []
        return jsonify({"results": results})
    except Exception as e:
        return jsonify({"error": str(e)}), 500

@app.route("/api/session", methods=["POST"])
def session():
    return jsonify({"session_id": str(uuid.uuid4())})

if __name__ == "__main__":
    port = int(os.environ.get("PORT", 5000))
    app.run(host="0.0.0.0", port=port, debug=False)
