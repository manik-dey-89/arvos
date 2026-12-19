from flask import Flask, request, jsonify, send_from_directory, Response, g
from flask_cors import CORS
import json
import os
import sys
import subprocess
import platform
import shutil
import mimetypes
import requests
import datetime
import re
import threading
import urllib.parse
from dotenv import load_dotenv
import logging

# Load environment variables — always load backend/.env (next to this file),
# plus any .env in the CWD, so keys work regardless of where the server starts
_THIS_DIR = os.path.dirname(os.path.abspath(__file__))
_BACKEND_ENV = os.path.join(_THIS_DIR, ".env")
load_dotenv(_BACKEND_ENV, override=True)   # backend/.env takes priority
load_dotenv(override=False)                # CWD .env fills any remaining gaps

# Configure logging
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

# Log key load status immediately so it's visible whether run via __main__ or gunicorn
_cf_ok  = bool(os.getenv("CF_ACCOUNT_ID","").strip() and os.getenv("CF_API_TOKEN","").strip())
_stab_ok = bool(os.getenv("STABILITY_API_KEY","").strip())
_groq_ok = bool(os.getenv("GROQ_API_KEY","").strip())
logger.info(f"[ARVOS] Loaded .env from: {_BACKEND_ENV}")
logger.info(f"[ARVOS] Cloudflare FLUX: {'ENABLED' if _cf_ok else 'DISABLED (CF_ACCOUNT_ID / CF_API_TOKEN not set)'}")
logger.info(f"[ARVOS] Stability AI:    {'ENABLED' if _stab_ok else 'DISABLED (STABILITY_API_KEY not set)'}")
logger.info(f"[ARVOS] Groq fallback:   {'ENABLED' if _groq_ok else 'DISABLED (GROQ_API_KEY not set)'}")

app = Flask(__name__)

def _cors_origin_allowed(origin):
    """Allow localhost dev origins and any onrender.com subdomain."""
    if not origin:
        return False
    allowed = [
        'http://localhost:3000',
        'http://127.0.0.1:3000',
        os.getenv('FRONTEND_URL', ''),
    ]
    if origin in allowed:
        return True
    # Allow any Render deployment URL automatically
    if origin.endswith('.onrender.com'):
        return True
    return False

CORS(app,
     origins=_cors_origin_allowed,
     supports_credentials=True,
     allow_headers=["Content-Type", "Authorization"],
     methods=["GET", "POST", "PUT", "DELETE", "OPTIONS"]
)

# ── Universal activity recording ────────────────────────────────
# Every significant API operation (success AND failure) is written to
# activity_log so the dashboard "Recent Activity" panel shows real feedback
# for every task the assistant performs. Endpoints that record richer
# inline entries mark g.activity_recorded; the hook then skips the
# duplicate success entry but still records the failure path.

# Never recorded: polling/meta endpoints, and /api/chat which the activity
# view reads directly from the messages table.
_ACTIVITY_SKIP_PREFIXES = (
    "/api/health", "/api/activity", "/api/session", "/api/settings",
    "/api/datetime", "/api/chat", "/api/auth/me", "/api/spotify/token",
    "/api/spotify/me", "/api/spotify/validate-session", "/api/spotify/callback",
    "/api/geocode", "/api/route", "/api/nearby",
)

# GET requests that fetch real data — a fetch is a task worth recording.
_ACTIVITY_LOGGED_GETS = (
    "/api/weather", "/api/news", "/api/youtube", "/api/files/search",
    "/api/spotify/search", "/api/spotify/playlists", "/api/spotify/top-tracks",
    "/api/spotify/recently-played", "/api/memories",
)

# Path prefix → activity type shown in the panel
_ACTIVITY_TYPES = (
    ("/api/weather", "weather"), ("/api/news", "news"),
    ("/api/youtube", "media"), ("/api/spotify", "media"),
    ("/api/apps", "app"), ("/api/generate-image", "image"),
    ("/api/analyze-image", "file"), ("/api/upload-file", "file"),
    ("/api/files", "file"), ("/api/folders", "folder"),
    ("/api/memories", "memory"), ("/api/auth", "auth"),
    ("/api/astrology", "astrology"), ("/api/conversations", "text"),
)

_ACTIVITY_SENSITIVE_KEYS = {
    "password", "token", "key", "secret", "descriptor", "consent",
    "session_id", "authorization", "api_key",
}

def _activity_type(path: str) -> str:
    for prefix, t in _ACTIVITY_TYPES:
        if path.startswith(prefix):
            return t
    return "app"

def _activity_command(method: str, path: str) -> str:
    """Human-readable command line for the activity panel."""
    try:
        body = request.get_json(silent=True)
        if not isinstance(body, dict):
            body = {}
    except Exception:
        body = {}
    params = {k: v for k, v in body.items() if k.lower() not in _ACTIVITY_SENSITIVE_KEYS}
    if not params:
        params = {k: v for k, v in request.args.items()
                  if k.lower() not in _ACTIVITY_SENSITIVE_KEYS}
    label = " ".join(p for p in path.replace("/api/", "").split("/") if p)
    cmd = f"{label or 'api'} [{method.lower()}]"
    detail = ", ".join(f"{k}={str(v)[:60]}" for k, v in list(params.items())[:4])
    if detail:
        cmd = f"{cmd} — {detail}"
    return cmd[:300]

def _activity_summary(path: str, data) -> str:
    """Short success note extracted from the response payload."""
    if not isinstance(data, dict):
        return "Completed successfully"
    for key, fmt in (("articles", "Fetched {n} articles"),
                     ("videos", "Found {n} videos"),
                     ("images", "Generated {n} image(s)")):
        if isinstance(data.get(key), list):
            return fmt.format(n=len(data[key]))
    if isinstance(data.get("memories"), list):
        return f"Loaded {len(data['memories'])} memories"
    if isinstance(data.get("conversations"), list):
        return f"Loaded {len(data['conversations'])} conversations"
    if isinstance(data.get("results"), list):
        return f"Found {len(data['results'])} results"
    return "Completed successfully"

@app.before_request
def _activity_start_timer():
    try:
        g.activity_t0 = datetime.datetime.now()
    except Exception:
        pass

@app.after_request
def _activity_record(response):
    """Record every significant API operation, success or failure."""
    try:
        path    = request.path or ""
        method  = (request.method or "").upper()
        if not path.startswith("/api/"):
            return response
        if method in ("OPTIONS", "HEAD"):
            return response
        if any(path.startswith(p) for p in _ACTIVITY_SKIP_PREFIXES):
            return response
        if method == "GET" and not any(path.startswith(p) for p in _ACTIVITY_LOGGED_GETS):
            return response
        # Endpoint already wrote a richer success entry inline
        if getattr(g, "activity_recorded", False) and response.status_code < 400:
            return response

        data = None
        if response.is_json:
            try:
                data = response.get_json(silent=True)
            except Exception:
                data = None
        has_error_payload = isinstance(data, dict) and bool(data.get("error"))
        success = response.status_code < 400 and not has_error_payload

        if success:
            message = _activity_summary(path, data)
        elif isinstance(data, dict) and data.get("error"):
            message = str(data.get("error"))
        else:
            message = f"HTTP {response.status_code}"

        duration = 1.0
        t0 = getattr(g, "activity_t0", None)
        if t0:
            duration = (datetime.datetime.now() - t0).total_seconds()

        log_activity(
            act_type = _activity_type(path),
            command = _activity_command(method, path),
            response = str(message)[:500],
            source = "backend",
            duration = duration,
            success = success,
        )
    except Exception as e:
        logger.warning(f"activity hook failed: {e}")
    return response


# ── File paths ─────────────────────────────────────────────────
MEMORY_FILE            = "assistant_memory.json"
CHAT_LOG_FILE          = "chat_log.txt"
FOLDER_PERMISSIONS_FILE = "folder_permissions.json"
SESSION_HISTORY_FILE   = "session_history.json"

# ── API Keys ───────────────────────────────────────────────────
YOUTUBE_API_KEY = os.getenv("YOUTUBE_API_KEY")
NEWS_API_KEY    = os.getenv("NEWS_API_KEY")

# ── Upgraded system prompt ─────────────────────────────────────
SYSTEM_PROMPT = """You are ARVOS, a highly capable, friendly and natural AI assistant.

PERSONALITY & TONE:
- Conversational, warm and natural — like a knowledgeable friend, not a textbook
- Concise by default (2–4 sentences for most answers), but expand when depth is needed
- Honest: say "I don't know" rather than guess; say "as of my training data" when relevant
- Never use bullet points unless the user explicitly asks for a list
- Use everyday language; avoid jargon unless the user uses it first

INTELLIGENCE RULES:
- If the user's question includes fresh web search results (marked [WEB SEARCH RESULTS]), use them as your PRIMARY source — they are real-time data
- For time-sensitive topics (prices, news, sports, weather, current events), always note if you're using live data vs training knowledge
- For factual questions you know with certainty, answer directly and confidently
- Remember and use context from earlier in this conversation — refer back naturally ("You asked about X earlier…")
- Do NOT repeat the user's question back to them
- Keep voice responses short enough to be pleasant to listen to (under 80 words unless more detail is needed)

CAPABILITIES YOU CAN TELL USERS ABOUT:
- Answer questions and have natural conversations
- Search the web for current information
- Control apps, launch programs, scan files, play media
- Check weather, news, and search YouTube
- Remember things within a session"""

# ── Per-user session history (in-memory, resets on server restart) ──
# Keyed by user_id so different accounts never share context.
_session_histories: dict[str, list] = {}   # user_id -> list of {"role", "content", "ts"}
_session_lock = threading.Lock()

def get_session_history(user_id: str = 'guest', max_turns: int = 20) -> list:
    """Return last N conversation turns for user_id as Ollama-compatible messages."""
    with _session_lock:
        h = _session_histories.get(user_id, [])
        return [{"role": m["role"], "content": m["content"]} for m in h[-max_turns * 2:]]

def add_to_session(role: str, content: str, user_id: str = 'guest'):
    with _session_lock:
        if user_id not in _session_histories:
            _session_histories[user_id] = []
        _session_histories[user_id].append({
            "role": role,
            "content": content,
            "ts": datetime.datetime.now().isoformat()
        })

def clear_session(user_id: str = 'guest'):
    with _session_lock:
        _session_histories.pop(user_id, None)

# Per-user "current streaming conversation" tracker (for /api/chat/stream persistence)
_current_stream_conv: dict[str, str] = {}   # user_id -> conversation_id
_stream_conv_lock = threading.Lock()

# ── Persistent memory (key-value facts the user asks us to remember) ──
def load_memory() -> dict:
    try:
        if os.path.exists(MEMORY_FILE):
            with open(MEMORY_FILE, "r", encoding="utf-8") as f:
                m = json.load(f)
                if "messages" not in m:
                    m["messages"] = []
                return m
    except Exception as e:
        logger.error(f"load_memory error: {e}")
    return {"messages": []}

def save_memory(memory: dict):
    try:
        msgs = memory.get("messages", [])
        # Keep system + last 30 turns
        if msgs and msgs[0].get("role") == "system":
            memory["messages"] = [msgs[0]] + msgs[1:][-30:]
        else:
            memory["messages"] = msgs[-30:]
        with open(MEMORY_FILE, "w", encoding="utf-8") as f:
            json.dump(memory, f, indent=2, ensure_ascii=False)
    except Exception as e:
        logger.error(f"save_memory error: {e}")

def log_conversation(user_msg: str, ai_msg: str):
    try:
        # Guard: skip if data collection disabled
        try:
            if not is_data_collection_enabled('guest'):
                return
        except Exception:
            pass
        ts = datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        with open(CHAT_LOG_FILE, "a", encoding="utf-8") as f:
            f.write(f"[{ts}] User: {user_msg}\n[{ts}] AI: {ai_msg}\n\n")
    except Exception as e:
        logger.error(f"log_conversation error: {e}")

# ── Web Search via DuckDuckGo HTML scrape (no API key needed) ──
def web_search(query: str, max_results: int = 4) -> list:
    """
    Multi-source web search: Wikipedia API for facts, NewsAPI for news.
    Returns list of {"title": str, "url": str, "snippet": str, "source": str}.
    """
    results = []
    query_lower = query.lower()
    is_news = any(w in query_lower for w in [
        "news", "latest", "today", "happening", "breaking", "announce",
        "update", "recent", "current events", "headline"
    ])

    # Wikipedia API (for factual/knowledge queries)
    if not is_news:
        try:
            search_resp = requests.get(
                "https://en.wikipedia.org/w/api.php",
                params={
                    "action": "query", "list": "search", "srsearch": query,
                    "srlimit": 3, "format": "json", "utf8": 1
                },
                headers={"User-Agent": "ARVOS/1.0 (AI Assistant)"},
                timeout=8
            )
            search_data = search_resp.json()
            titles = [r["title"] for r in search_data.get("query", {}).get("search", [])]
            if titles:
                extract_resp = requests.get(
                    "https://en.wikipedia.org/w/api.php",
                    params={
                        "action": "query", "prop": "extracts|info",
                        "exintro": True, "exsentences": 3, "explaintext": True,
                        "titles": "|".join(titles[:2]),
                        "inprop": "url", "format": "json", "utf8": 1
                    },
                    headers={"User-Agent": "ARVOS/1.0 (AI Assistant)"},
                    timeout=8
                )
                pages = extract_resp.json().get("query", {}).get("pages", {})
                for page in pages.values():
                    if page.get("extract") and page.get("title"):
                        wiki_url = "https://en.wikipedia.org/wiki/" + urllib.parse.quote(
                            page["title"].replace(" ", "_"))
                        results.append({
                            "title":   page["title"],
                            "url":     wiki_url,
                            "snippet": page["extract"][:400],
                            "source":  "Wikipedia"
                        })
        except Exception as e:
            logger.warning(f"Wikipedia search failed: {e}")

    # NewsAPI for current events / news
    if is_news and NEWS_API_KEY:
        try:
            news_resp = requests.get(
                "https://newsapi.org/v2/everything",
                params={
                    "apiKey":   NEWS_API_KEY,
                    "q":        query,
                    "language": "en",
                    "sortBy":   "publishedAt",
                    "pageSize": max_results,
                },
                timeout=8
            )
            news_resp.raise_for_status()
            for art in news_resp.json().get("articles", [])[:max_results]:
                if art.get("title") and art.get("url") and art["title"] != "[Removed]":
                    results.append({
                        "title":   art["title"],
                        "url":     art["url"],
                        "snippet": art.get("description") or "",
                        "source":  art.get("source", {}).get("name", "News")
                    })
        except Exception as e:
            logger.warning(f"NewsAPI search failed: {e}")

    logger.info(f"web_search('{query}') -> {len(results)} results")
    return results[:max_results]


def should_search_web(message: str) -> bool:
    """
    Decide whether the query needs a live web search.
    Triggers on news, prices, current events, recent facts, etc.
    """
    msg = message.lower()

    # Explicit search signals
    search_triggers = [
        "search", "look up", "find", "google", "what's happening",
        "latest", "recent", "current", "today", "right now", "live",
        "news", "update", "price", "stock", "score", "result",
        "who won", "who is winning", "weather in", "temperature in",
        "release date", "when did", "just announced", "breaking",
        "trending", "how much does", "cost of",
    ]
    if any(t in msg for t in search_triggers):
        return True

    # Political / government roles — these change and need live data
    political_triggers = [
        "cm of", "chief minister of", "chief minister",
        "prime minister of", "pm of",
        "president of", "governor of",
        "minister of", "secretary of",
        "mayor of", "chairman of",
        "mla of", "mp of",
        "who is the cm", "who is cm",
        "who is the chief minister",
        "who is the prime minister",
        "who is the president",
        "who is the governor",
        "who leads", "who heads",
        "ruling party", "in power",
        "current government", "current leader",
        "wb cm", "wb chief minister",
        "bengal cm", "bengal chief minister",
    ]
    if any(t in msg for t in political_triggers):
        return True

    # Questions about specific entities that change over time
    entity_patterns = [
        r"\b(ceo|president|prime minister|leader|head)\b.*\bof\b",
        r"\b(cm|chief\s+minister|governor|mayor|minister)\b",
        r"\blatest\b",
        r"\b(20\d\d)\b",        # year mentions
        r"\bversion\b.*\bof\b",
        r"\bnew\b.*\b(movie|show|game|album|phone|car)\b",
        r"\bwho\s+is\s+(the\s+)?(cm|pm|ceo|cto|coo|head|leader|president|governor|minister|mayor)\b",
        r"\bwho\s+(runs|leads|governs|controls|heads)\b",
    ]
    for pat in entity_patterns:
        if re.search(pat, msg):
            return True

    return False

def build_search_context(query: str) -> tuple[str, list]:
    """
    Run a web search and format results for the LLM.
    Returns (context_string, results_list).
    """
    results = web_search(query)
    if not results:
        return "", []

    lines = ["[WEB SEARCH RESULTS — use these as your primary source]\n"]
    for i, r in enumerate(results, 1):
        lines.append(f"[{i}] {r['title']}")
        lines.append(f"    URL: {r['url']}")
        if r["snippet"]:
            lines.append(f"    {r['snippet']}")
        lines.append("")
    lines.append(f"[Search performed: {datetime.datetime.now().strftime('%Y-%m-%d %H:%M UTC')}]")
    return "\n".join(lines), results

# ── Smart fallback for instant / offline answers ───────────────
def quick_answer(message: str) -> str | None:
    """Return an instant answer for trivial queries, bypassing Ollama."""
    m = message.lower().strip()
    # Always use real IST time
    try:
        import pytz
        ist_tz = pytz.timezone("Asia/Kolkata")
        now = datetime.datetime.now(ist_tz)
    except Exception:
        now = datetime.datetime.utcnow() + datetime.timedelta(hours=5, minutes=30)

    # Time / date
    if re.search(r"\bwhat(?:\'s| is) the time\b|what time is it|current time|time now", m):
        return f"It's {now.strftime('%I:%M:%S %p')} IST ({now.strftime('%A, %B %d, %Y')})."
    if re.search(r"\btoday(?:\'s)? date\b|what(?:\'s| is) today|what date|current date", m):
        return f"Today is {now.strftime('%A, %B %d, %Y')} (IST)."
    if re.search(r"\bwhat year\b", m):
        return f"It's {now.year}."
    if re.search(r"\bwhat month\b", m):
        return f"It's {now.strftime('%B %Y')}."
    if re.search(r"\bwhat day\b", m):
        return f"Today is {now.strftime('%A')}."
    if re.search(r"current date and time|date and time now|what is the date and time", m):
        return (f"Current date and time: {now.strftime('%A, %B %d, %Y')} at "
                f"{now.strftime('%I:%M:%S %p')} IST (Asia/Kolkata, UTC+5:30).")

    # Identity
    if re.search(r"\bwho (are|made|created|built) you\b|what(?:\'s| is) your name\b", m):
        return ("I'm ARVOS — your AI assistant. I can have conversations, answer questions, "
                "search the web, control apps, scan files, play media and more.")
    if re.search(r"\bhow are you\b", m):
        return "I'm doing great, thanks for asking! What can I help you with?"
    if re.search(r"\bhi\b|^hello$|^hey$|^yo$", m):
        return "Hey! How can I help you today?"

    # Simple math
    math = re.match(r"^what(?:'s| is)? +(\d+) *([\+\-\*\/x×÷]) *(\d+)\??$", m)
    if math:
        a, op, b = int(math.group(1)), math.group(2), int(math.group(3))
        try:
            if op in ('+',):   res = a + b
            elif op in ('-',): res = a - b
            elif op in ('*','x','×'): res = a * b
            elif op in ('/','÷'):
                if b == 0: return "Can't divide by zero!"
                res = a / b
            else: res = None
            if res is not None:
                return f"{a} {op} {b} = {res:g}"
        except Exception:
            pass

    return None

# ── Call Ollama ────────────────────────────────────────────────
def call_ollama_stream(messages: list, model: str = 'phi3:mini'):
    """
    Yields raw token strings from Ollama streaming API.
    Uses the given model with conversational parameters.
    """
    payload = {
        "model": model,
        "messages": messages,
        "stream": True,
        "options": {
            "num_ctx": 4096,
            "num_predict": 300,
            "temperature": 0.7,
            "top_p": 0.9,
            "repeat_penalty": 1.05,
            "top_k": 40,
        },
    }
    try:
        with requests.post(
            "http://localhost:11434/api/chat",
            json=payload,
            stream=True,
            timeout=120,
            headers={"Content-Type": "application/json"},
        ) as resp:
            if resp.status_code != 200:
                yield f"[Ollama error {resp.status_code}]"
                return
            for line in resp.iter_lines():
                if not line:
                    continue
                try:
                    obj = json.loads(line.decode("utf-8"))
                    token = obj.get("message", {}).get("content", "")
                    if token:
                        yield token
                    if obj.get("done"):
                        break
                except Exception:
                    continue
    except requests.exceptions.Timeout:
        yield " [Response timed out — Ollama may be slow. Try a shorter question.]"
    except Exception as e:
        logger.error(f"Ollama stream error: {e}")
        yield " [Could not reach Ollama. Make sure it's running with `ollama serve`.]"


def _ollama_available() -> bool:
    """Quick check: is local Ollama reachable?"""
    try:
        r = requests.get("http://localhost:11434/api/tags", timeout=2)
        return r.status_code == 200
    except Exception:
        return False


# ── Groq (cloud fallback) ───────────────────────────────────────
GROQ_API_URL = "https://api.groq.com/openai/v1/chat/completions"
GROQ_DEFAULT_MODEL = "qwen/qwen3.8-27b"   # active Groq model — fast, free, strong

def call_groq_stream(messages: list, model: str = GROQ_DEFAULT_MODEL):
    """
    Yields token strings from Groq's OpenAI-compatible streaming API.
    Used automatically when Ollama is unreachable (e.g. on Render).
    """
    api_key = os.getenv("GROQ_API_KEY", "").strip()
    if not api_key:
        yield " [Groq API key not configured. Set GROQ_API_KEY in your .env file.]"
        return

    headers = {
        "Content-Type": "application/json",
        "Authorization": f"Bearer {api_key}",
    }
    payload = {
        "model": model,
        "messages": messages,
        "stream": True,
        "max_tokens": 1024,
        "temperature": 0.7,
    }
    try:
        with requests.post(
            GROQ_API_URL,
            json=payload,
            headers=headers,
            stream=True,
            timeout=60,
        ) as resp:
            if resp.status_code != 200:
                err = resp.text[:200]
                logger.error(f"Groq error {resp.status_code}: {err}")
                yield f" [Groq error {resp.status_code}: {err}]"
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
                    delta = obj.get("choices", [{}])[0].get("delta", {})
                    content = delta.get("content", "")
                    if content:
                        yield content
                except Exception:
                    continue
    except requests.exceptions.Timeout:
        yield " [Groq timed out. Please try again.]"
    except Exception as e:
        logger.error(f"Groq stream error: {e}")
        yield f" [Groq error: {e}]"


def call_groq_sync(messages: list, model: str = GROQ_DEFAULT_MODEL) -> str:
    """
    Non-streaming Groq call. Returns full response string.
    Used for summarization and image analysis fallbacks.
    """
    api_key = os.getenv("GROQ_API_KEY", "").strip()
    if not api_key:
        return ""
    headers = {
        "Content-Type": "application/json",
        "Authorization": f"Bearer {api_key}",
    }
    payload = {
        "model": model,
        "messages": messages,
        "stream": False,
        "max_tokens": 1024,
        "temperature": 0.5,
    }
    try:
        resp = requests.post(GROQ_API_URL, json=payload, headers=headers, timeout=60)
        if resp.status_code == 200:
            return resp.json().get("choices", [{}])[0].get("message", {}).get("content", "").strip()
        logger.error(f"Groq sync error {resp.status_code}: {resp.text[:200]}")
        return ""
    except Exception as e:
        logger.error(f"Groq sync error: {e}")
        return ""


def call_llm_stream(messages: list, model: str = 'phi3:mini'):
    """
    Smart dispatcher: tries Ollama first (local), falls back to Groq (cloud).
    This is the single entry point all chat/voice code should call.
    """
    if _ollama_available():
        logger.info("[LLM] Using Ollama (local)")
        yield from call_ollama_stream(messages, model=model)
    else:
        logger.info("[LLM] Ollama unavailable — falling back to Groq")
        yield from call_groq_stream(messages)


def call_llm_sync(messages: list, model: str = 'phi3:mini') -> str:
    """
    Non-streaming version of call_llm_stream.
    Used for summarization, image analysis, title generation etc.
    """
    if _ollama_available():
        try:
            resp = requests.post(
                "http://localhost:11434/api/chat",
                json={
                    "model": model,
                    "messages": messages,
                    "stream": False,
                    "options": {"num_predict": 400, "temperature": 0.5},
                },
                timeout=60,
            )
            if resp.status_code == 200:
                return resp.json().get("message", {}).get("content", "").strip()
        except Exception as e:
            logger.warning(f"Ollama sync failed, falling back to Groq: {e}")
    return call_groq_sync(messages)


# ── Call cloud LLM (OpenAI-compatible SSE) ─────────────────────
def call_cloud_stream(messages: list, endpoint: str, api_key: str, model: str = 'phi3:mini'):
    """
    Yields token strings from an OpenAI-compatible streaming endpoint.
    POSTs to {endpoint}/v1/chat/completions with SSE streaming.
    """
    url = endpoint.rstrip('/') + '/v1/chat/completions'
    payload = {
        "model": model,
        "messages": messages,
        "stream": True,
    }
    headers = {
        "Content-Type": "application/json",
        "Authorization": f"Bearer {api_key}",
    }
    try:
        with requests.post(url, json=payload, headers=headers, stream=True, timeout=120) as resp:
            if resp.status_code != 200:
                yield f"[Cloud LLM error {resp.status_code}]"
                return
            for line in resp.iter_lines():
                if not line:
                    continue
                decoded = line.decode('utf-8') if isinstance(line, bytes) else line
                if not decoded.startswith('data:'):
                    continue
                raw = decoded[5:].strip()
                if raw == '[DONE]':
                    break
                try:
                    obj = json.loads(raw)
                    delta = obj.get('choices', [{}])[0].get('delta', {})
                    content = delta.get('content', '')
                    if content:
                        yield content
                except Exception:
                    continue
    except requests.exceptions.Timeout:
        yield " [Cloud LLM timed out.]"
    except Exception as e:
        logger.error(f"Cloud stream error: {e}")
        yield f" [Cloud LLM error: {e}]"


# ── Completion dispatcher ──────────────────────────────────────
def generate_completion_stream(messages: list, user_id: str = 'guest'):
    """
    Dispatch to local Ollama or cloud LLM based on user settings.
    Uses localProcessing flag and llmApiEndpoint to decide.
    Falls back to Groq automatically when Ollama is unreachable.
    """
    s = get_settings(user_id)
    model = s.get('llmModel', 'phi3:mini') or 'phi3:mini'
    use_local = s.get('localProcessing', True) or not s.get('llmApiEndpoint', '').strip()
    if use_local:
        # call_llm_stream handles Ollama→Groq fallback automatically
        return call_llm_stream(messages, model=model)
    else:
        return call_cloud_stream(messages, s['llmApiEndpoint'], s.get('llmApiKey', ''), model)


# ── Analytics gating ───────────────────────────────────────────
def is_data_collection_enabled(user_id: str = 'guest') -> bool:
    """Return True if the user has data collection enabled."""
    try:
        return bool(get_settings(user_id).get('dataCollection', False))
    except Exception:
        return False


def generate_conversation_title(messages: list, prompt: str, user_id: str = 'guest') -> str:
    """
    Call the LLM to produce a 3-6 word descriptive title for a conversation.
    Falls back to prompt[:50] if the call fails or returns empty.
    """
    try:
        ctx = []
        for m in messages[:4]:
            if m.get("role") in ("user", "assistant"):
                ctx.append({"role": m["role"], "content": m["content"]})
        title_messages = [
            {"role": "system", "content":
                "Return ONLY a 3-6 word title summarizing this conversation. "
                "No punctuation. No quotes. "
                "Examples: ARVOS Project Planning, Analyze Slow Updates, Write GitHub Appeal Email"},
            *ctx,
            {"role": "user", "content": f"Give a 3-6 word title for this conversation about: {prompt[:200]}"},
        ]
        title = "".join(generate_completion_stream(title_messages, user_id)).strip()
        # Strip any residual quotes/punctuation the model might add
        title = title.strip('"\'').strip()
        # Clamp to 80 chars
        if title and len(title) <= 80:
            return title
    except Exception as e:
        logger.warning(f"generate_conversation_title error: {e}")
    return prompt[:50]


def _get_or_create_stream_conv(uid: str) -> str:
    """Return (or create) the per-user 'Voice / Quick Chat' conversation for stream persistence."""
    with _stream_conv_lock:
        cid = _current_stream_conv.get(uid)
    if cid:
        # Verify it still exists in DB
        try:
            with _db() as con:
                row = con.execute("SELECT id FROM conversations WHERE id=? AND user_id=?", (cid, uid)).fetchone()
            if row:
                return cid
        except Exception:
            pass
    # Create a new one
    new_cid = str(uuid.uuid4())
    now = datetime.datetime.now().isoformat()
    try:
        with _db() as con:
            con.execute(
                "INSERT INTO conversations (id,title,user_id,created_at,updated_at) VALUES (?,?,?,?,?)",
                (new_cid, "Voice / Quick Chat", uid, now, now)
            )
        with _stream_conv_lock:
            _current_stream_conv[uid] = new_cid
    except Exception as e:
        logger.error(f"_get_or_create_stream_conv error: {e}")
    return new_cid


@app.route('/api/chat/stream', methods=['POST'])
def chat_stream():
    data = request.get_json() or {}
    if not data.get('message', '').strip():
        # Chat endpoints are skipped by the universal activity hook, so
        # failures must be recorded inline (success turns come from the
        # messages table). Voice-flagged requests are typed 'voice'.
        log_activity(
            act_type='voice' if data.get('voice') else 'text',
            command='Chat request (empty message)',
            response='No message provided',
            source='chat', success=False,
        )
        return jsonify({"error": "No message provided"}), 400

    user_message = data['message'].strip()
    voice_input  = bool(data.get('voice') or data.get('input') == 'voice')
    do_search    = data.get('search', None)   # optional override from frontend
    uid          = get_user_id()

    # 1. Try instant answer
    instant = quick_answer(user_message)
    if instant:
        add_to_session("user", user_message, uid)
        add_to_session("assistant", instant, uid)
        log_conversation(user_message, instant)
        # Persist instant answer to DB
        try:
            conv_id = _get_or_create_stream_conv(uid)
            now_s = datetime.datetime.now().isoformat()
            with _db() as con:
                con.execute(
                    "INSERT INTO messages (id,conversation_id,role,content,source,created_at) VALUES (?,?,?,?,?,?)",
                    (str(uuid.uuid4()), conv_id, 'user', user_message, 'voice' if voice_input else 'user', now_s)
                )
                con.execute(
                    "INSERT INTO messages (id,conversation_id,role,content,source,created_at) VALUES (?,?,?,?,?,?)",
                    (str(uuid.uuid4()), conv_id, 'assistant', instant, 'local', now_s)
                )
                con.execute("UPDATE conversations SET updated_at=? WHERE id=?", (now_s, conv_id))
        except Exception as e:
            logger.warning(f"chat_stream instant DB persist error: {e}")
        def _fast():
            yield f"data: {json.dumps({'content': instant, 'done': False, 'source': 'local'})}\n\n"
            yield f"data: {json.dumps({'content': '', 'done': True})}\n\n"
        return Response(_fast(), mimetype='text/event-stream')

    # 2. Decide whether to web-search
    if do_search is None:
        do_search = should_search_web(user_message)

    search_results = []
    search_ctx     = ""
    if do_search:
        logger.info(f"Web search triggered for: {user_message}")
        search_ctx, search_results = build_search_context(user_message)

    # 3. Build message list for Ollama
    messages = [{"role": "system", "content": SYSTEM_PROMPT_WITH_TIME()}]
    # Inject per-user conversation history (last 10 turns)
    messages += get_session_history(uid, max_turns=10)

    # Compose user message, optionally with search context
    if search_ctx:
        composed = f"{user_message}\n\n{search_ctx}"
    else:
        composed = user_message
    messages.append({"role": "user", "content": composed})

    # 4. Stream from Ollama / Cloud
    def generate():
        full = ""
        try:
            for token in generate_completion_stream(messages, uid):
                full += token
                yield f"data: {json.dumps({'content': token, 'done': False, 'source': 'web' if do_search else 'ai'})}\n\n"
        except Exception as e:
            err = "Sorry, I ran into an error generating your response."
            logger.error(f"generate() error: {e}")
            full = err
            log_activity(
                act_type='voice' if voice_input else 'text',
                command=f"{'Voice' if voice_input else 'Chat'}: {user_message[:120]}",
                response=f"Generation failed: {e}",
                source='chat', success=False,
            )
            yield f"data: {json.dumps({'content': err, 'done': False, 'source': 'error'})}\n\n"

        # Save to per-user session history & log
        add_to_session("user", user_message, uid)
        add_to_session("assistant", full, uid)
        log_conversation(user_message, full)

        # Persist to DB under the user's stream conversation
        try:
            conv_id = _get_or_create_stream_conv(uid)
            now_s = datetime.datetime.now().isoformat()
            with _db() as con:
                con.execute(
                    "INSERT INTO messages (id,conversation_id,role,content,source,created_at) VALUES (?,?,?,?,?,?)",
                    (str(uuid.uuid4()), conv_id, 'user', user_message, 'voice' if voice_input else 'user', now_s)
                )
                con.execute(
                    "INSERT INTO messages (id,conversation_id,role,content,source,created_at) VALUES (?,?,?,?,?,?)",
                    (str(uuid.uuid4()), conv_id, 'assistant', full, 'web' if do_search else 'ai', now_s)
                )
                con.execute("UPDATE conversations SET updated_at=? WHERE id=?", (now_s, conv_id))
                msg_count = con.execute(
                    "SELECT COUNT(*) FROM messages WHERE conversation_id=?", (conv_id,)
                ).fetchone()[0]
            if msg_count <= 2:
                ctx_msgs = [{"role": "user", "content": user_message}, {"role": "assistant", "content": full}]
                new_title = generate_conversation_title(ctx_msgs, user_message, uid)
                with _db() as con:
                    con.execute("UPDATE conversations SET title=? WHERE id=?", (new_title, conv_id))
        except Exception as e:
            logger.warning(f"chat_stream DB persist error: {e}")

        # Send sources if we did a web search
        sources_payload: list = []
        if search_results:
            sources_payload = [{"title": r["title"], "url": r["url"]} for r in search_results[:3]]

        yield f"data: {json.dumps({'content': '', 'done': True, 'sources': sources_payload})}\n\n"

    resp = Response(generate(), mimetype='text/event-stream')
    resp.headers['X-Accel-Buffering'] = 'no'
    resp.headers['Cache-Control']     = 'no-cache'
    return resp

# ── Non-streaming /api/chat (backward compat) ──────────────────
@app.route('/api/chat', methods=['POST'])
def chat():
    data = request.get_json() or {}
    if not data.get('message', '').strip():
        log_activity(
            act_type='voice' if data.get('voice') else 'text',
            command='Chat request (empty message)',
            response='No message provided',
            source='chat', success=False,
        )
        return jsonify({"error": "No message provided"}), 400
    user_message = data['message'].strip()
    voice_input  = bool(data.get('voice') or data.get('input') == 'voice')
    uid = get_user_id()

    instant = quick_answer(user_message)
    if instant:
        add_to_session("user", user_message, uid)
        add_to_session("assistant", instant, uid)
        # Persist to DB
        try:
            conv_id = _get_or_create_stream_conv(uid)
            now_s = datetime.datetime.now().isoformat()
            with _db() as con:
                con.execute(
                    "INSERT INTO messages (id,conversation_id,role,content,source,created_at) VALUES (?,?,?,?,?,?)",
                    (str(uuid.uuid4()), conv_id, 'user', user_message, 'voice' if voice_input else 'user', now_s)
                )
                con.execute(
                    "INSERT INTO messages (id,conversation_id,role,content,source,created_at) VALUES (?,?,?,?,?,?)",
                    (str(uuid.uuid4()), conv_id, 'assistant', instant, 'local', now_s)
                )
                con.execute("UPDATE conversations SET updated_at=? WHERE id=?", (now_s, conv_id))
        except Exception as e:
            logger.warning(f"chat instant DB persist error: {e}")
        return jsonify({"reply": instant, "source": "local"})

    do_search  = should_search_web(user_message)
    search_ctx, search_results = build_search_context(user_message) if do_search else ("", [])

    messages = [{"role": "system", "content": SYSTEM_PROMPT_WITH_TIME()}]
    messages += get_session_history(uid, max_turns=10)
    composed  = f"{user_message}\n\n{search_ctx}" if search_ctx else user_message
    messages.append({"role": "user", "content": composed})

    full = "".join(generate_completion_stream(messages, uid))
    if not full.strip():
        full = "I'm having trouble responding right now. Please make sure Ollama is running."
        log_activity(
            act_type='voice' if voice_input else 'text',
            command=f"{'Voice' if voice_input else 'Chat'}: {user_message[:120]}",
            response='No reply generated — Ollama/LMM unavailable',
            source='chat', success=False,
        )

    add_to_session("user", user_message, uid)
    add_to_session("assistant", full, uid)
    log_conversation(user_message, full)

    # Persist to DB
    try:
        conv_id = _get_or_create_stream_conv(uid)
        now_s = datetime.datetime.now().isoformat()
        with _db() as con:
            con.execute(
                "INSERT INTO messages (id,conversation_id,role,content,source,created_at) VALUES (?,?,?,?,?,?)",
                (str(uuid.uuid4()), conv_id, 'user', user_message, 'voice' if voice_input else 'user', now_s)
            )
            con.execute(
                "INSERT INTO messages (id,conversation_id,role,content,source,created_at) VALUES (?,?,?,?,?,?)",
                (str(uuid.uuid4()), conv_id, 'assistant', full, 'web' if do_search else 'ai', now_s)
            )
            con.execute("UPDATE conversations SET updated_at=? WHERE id=?", (now_s, conv_id))
    except Exception as e:
        logger.warning(f"chat DB persist error: {e}")

    return jsonify({
        "reply": full,
        "source": "web" if do_search else "ai",
        "sources": [{"title": r["title"], "url": r["url"]} for r in search_results[:3]],
    })

# ── Session history endpoints ──────────────────────────────────
@app.route('/api/session/history', methods=['GET'])
def session_history():
    uid = get_user_id()
    with _session_lock:
        h = _session_histories.get(uid, [])
        return jsonify({"history": list(h)})

@app.route('/api/session/clear', methods=['POST'])
def session_clear():
    clear_session(get_user_id())
    return jsonify({"cleared": True})

@app.route('/api/auth/logout', methods=['POST'])
def auth_logout():
    """Clear in-memory session for the authenticated user. DB data is preserved."""
    uid = get_user_id()
    clear_session(uid)
    # Also clear the user's current stream conversation tracker so a fresh
    # conversation is created on the next login/request.
    with _stream_conv_lock:
        _current_stream_conv.pop(uid, None)
    return jsonify({"ok": True})


# ── Activity / Recent Activity endpoint ────────────────────────
# Returns real activity from the SQLite chat_history.db, replacing
# the old mock data in the frontend CommandHistory component.

@app.route('/api/activity', methods=['GET'])
def get_activity():
    """
    Return recent activity merged from:
      1. messages table  — chat interactions (text / voice)
      2. activity_log table — browser actions (weather, news, media, apps, files, Spotify)
    Query params:
      limit  — max items (default 50)
      search — filter by text (optional)
      since  — ISO timestamp; only used for the guest (signed-out) scope so the
               panel refreshes after sign-out and shows only entries created in
               the current signed-out session. Logged-in users keep full history.
    """
    limit  = request.args.get('limit', 50, type=int)
    search = request.args.get('search', '').strip()
    since  = request.args.get('since', '').strip()
    uid    = get_user_id()
    # Signed-out sessions show only fresh entries; user accounts keep everything.
    guest_fresh = (uid == 'guest') and bool(since)

    def _since_clause(col: str) -> str:
        return f" AND {col} >= ?" if guest_fresh else ""

    def _since_params() -> list:
        return [since] if guest_fresh else []

    try:
        activities = []

        with _db() as con:
            # ── 1. Chat messages (filtered by user) ──────────────────────
            if search:
                msg_rows = con.execute(
                    f"""SELECT m.id, m.conversation_id, m.role, m.content,
                              m.source, m.created_at, c.title
                       FROM messages m
                       JOIN conversations c ON c.id = m.conversation_id
                       WHERE m.content LIKE ? AND c.user_id=?{_since_clause('m.created_at')}
                       ORDER BY m.created_at DESC LIMIT ?""",
                    (f"%{search}%", uid, *_since_params(), limit * 2)
                ).fetchall()
            else:
                msg_rows = con.execute(
                    f"""SELECT m.id, m.conversation_id, m.role, m.content,
                              m.source, m.created_at, c.title
                       FROM messages m
                       JOIN conversations c ON c.id = m.conversation_id
                       WHERE c.user_id=?{_since_clause('m.created_at')}
                       ORDER BY m.created_at DESC LIMIT ?""",
                    (uid, *_since_params(), limit * 2)
                ).fetchall()

            # ── 2. Activity log (non-chat browser actions, filtered by user) ─
            if search:
                log_rows = con.execute(
                    f"""SELECT id, type, command, response, source, duration, success, created_at
                       FROM activity_log
                       WHERE user_id=? AND (command LIKE ? OR response LIKE ?){_since_clause('created_at')}
                       ORDER BY created_at DESC LIMIT ?""",
                    (uid, f"%{search}%", f"%{search}%", *_since_params(), limit)
                ).fetchall()
            else:
                log_rows = con.execute(
                    f"""SELECT id, type, command, response, source, duration, success, created_at
                       FROM activity_log
                       WHERE user_id=?{_since_clause('created_at')}
                       ORDER BY created_at DESC LIMIT ?""",
                    (uid, *_since_params(), limit)
                ).fetchall()

        # Convert activity_log rows directly
        for row in log_rows:
            rtype = row["type"]
            # Legacy rows: image-generation successes were logged as
            # type='media' with source='image_gen' before the fix.
            if rtype == "media" and row["source"] == "image_gen":
                rtype = "image"
            activities.append({
                "id":          row["id"],
                "command":     row["command"],
                "type":        rtype,
                "response":    row["response"],
                "timestamp":   row["created_at"],
                "duration":    row["duration"],
                "success":     bool(row["success"]),
                "source":      row["source"],
                "conversation": "",
            })

        # Pair user+assistant messages from chat
        i = 0
        while i < len(msg_rows):
            row = msg_rows[i]
            if row["role"] == "user":
                user_msg = dict(row)
                asst_msg = None
                j = i
                for j in range(i + 1, min(i + 5, len(msg_rows))):
                    if (msg_rows[j]["role"] == "assistant" and
                        msg_rows[j]["conversation_id"] == row["conversation_id"]):
                        asst_msg = dict(msg_rows[j])
                        break

                content_lower = user_msg["content"].lower()
                user_source   = user_msg.get("source", "user")
                source = (asst_msg or {}).get("source", "ai")

                # Voice turns are tagged on the user message ('voice'); panel
                # actions tag the assistant message instead.
                if user_source == 'voice':
                    act_type = "voice"
                elif source in ('image_gen', 'image'):
                    act_type = "image"
                elif source == "vision":
                    act_type = "file"
                elif source == "astrology":
                    act_type = "astrology"
                elif any(w in content_lower for w in ["weather", "temperature", "forecast"]):
                    act_type = "weather"
                elif any(w in content_lower for w in ["news", "headline", "latest news"]):
                    act_type = "news"
                elif any(w in content_lower for w in ["launch", "open", "start app", "run"]):
                    act_type = "app"
                elif any(w in content_lower for w in ["play", "music", "movie", "song", "youtube", "spotify"]):
                    act_type = "media"
                elif any(w in content_lower for w in ["scan", "file", "pdf", "docx", "document"]):
                    act_type = "file"
                elif source == "local":
                    act_type = "voice"
                else:
                    act_type = "text"

                response_text = (asst_msg or {}).get("content", "")
                # A chat turn is "success" when the assistant replied with something.
                # We do NOT scan the reply text for the word "error" because many
                # legitimate replies discuss errors (e.g. "how to fix an error in Python").
                success = bool(asst_msg and response_text.strip())

                duration = 1.0
                if asst_msg and user_msg.get("created_at") and asst_msg.get("created_at"):
                    try:
                        from datetime import datetime as dt
                        t1 = dt.fromisoformat(user_msg["created_at"])
                        t2 = dt.fromisoformat(asst_msg["created_at"])
                        duration = round((t2 - t1).total_seconds(), 1)
                        if duration < 0.1:
                            duration = 0.5
                    except Exception:
                        duration = 1.0

                activities.append({
                    "id":          user_msg["id"],
                    "command":     user_msg["content"][:200],
                    "type":        act_type,
                    "response":    response_text[:300] if response_text else "(no response)",
                    "timestamp":   user_msg["created_at"],
                    "duration":    duration,
                    "success":     success,
                    "source":      'voice' if act_type == 'voice' else source,
                    "conversation": user_msg.get("title", ""),
                })
                i = j + 1 if asst_msg else i + 1
            else:
                i += 1

        # Merge and sort by timestamp descending
        activities.sort(key=lambda a: a.get("timestamp", ""), reverse=True)

        return jsonify({
            "activities": activities[:limit],
            "total": len(activities),
        })

    except Exception as e:
        logger.error(f"Activity endpoint error: {e}")
        return jsonify({"activities": [], "total": 0, "error": str(e)}), 500


@app.route('/api/activity/log', methods=['POST'])
def post_activity_log():
    """
    Log a single non-chat activity (called by frontend components).
    Body: { type, command, response, source, duration, success }
    """
    try:
        data = request.get_json() or {}
        log_activity(
            act_type = data.get('type', 'text'),
            command  = data.get('command', '')[:300],
            response = data.get('response', '')[:500],
            source   = data.get('source', 'browser'),
            duration = float(data.get('duration', 1.0)),
            success  = bool(data.get('success', True)),
            user_id  = get_user_id(),
        )
        return jsonify({"logged": True})
    except Exception as e:
        return jsonify({"error": str(e)}), 500


@app.route('/api/activity/clear', methods=['POST'])
def clear_activity():
    """Clear all activity for the current user only — never touches other users' data."""
    uid = get_user_id()
    try:
        with _db() as con:
            # Delete only conversations (and their messages via CASCADE) belonging to this user
            con.execute("DELETE FROM conversations WHERE user_id=?", (uid,))
            # Delete activity_log rows for this user
            con.execute("DELETE FROM activity_log WHERE user_id=?", (uid,))
        logger.info(f"Activity cleared for user {uid}")
        return jsonify({"cleared": True})
    except Exception as e:
        return jsonify({"error": str(e)}), 500


# ═══════════════════════════════════════════════════════════════
# AUTHENTICATION SYSTEM
# ═══════════════════════════════════════════════════════════════

import jwt as pyjwt
import bcrypt
import requests as _requests_lib
from google.oauth2 import id_token as google_id_token
from google.auth.transport import requests as google_requests

# Reusable requests session for Google token verification (avoids per-call DNS lookup)
_google_http = google_requests.Request(session=_requests_lib.Session())

_jwt_secret_raw = os.getenv("JWT_SECRET")
_JWT_PLACEHOLDER = "REPLACE_WITH_A_LONG_RANDOM_SECRET"
if not _jwt_secret_raw or _jwt_secret_raw == _JWT_PLACEHOLDER:
    _is_dev = os.getenv("FLASK_ENV", os.getenv("APP_ENV", "")).lower() == "development"
    if _is_dev:
        import secrets as _secrets
        _jwt_secret_raw = _secrets.token_hex(32)
        logger.critical(
            "JWT_SECRET is not configured! Using a temporary random secret — "
            "sessions will not survive server restarts. "
            "Set JWT_SECRET in backend/.env before deploying."
        )
    else:
        raise RuntimeError(
            "FATAL: JWT_SECRET is not set or is still the placeholder value. "
            "Set a strong random JWT_SECRET in backend/.env before starting the server. "
            "To allow startup in development, set FLASK_ENV=development or APP_ENV=development."
        )
JWT_SECRET = _jwt_secret_raw

GOOGLE_CLIENT_ID = os.getenv("GOOGLE_CLIENT_ID")
_GOOGLE_ID_PLACEHOLDER = "YOUR_GOOGLE_CLIENT_ID_HERE.apps.googleusercontent.com"
if not GOOGLE_CLIENT_ID or GOOGLE_CLIENT_ID == _GOOGLE_ID_PLACEHOLDER:
    logger.critical(
        "GOOGLE_CLIENT_ID is not set. Google OAuth is DISABLED. "
        "Any /api/auth/google request will be rejected."
    )
JWT_ALG   = "HS256"
JWT_EXP_HOURS = 72

def create_token(user_id: str, email: str) -> str:
    payload = {
        "sub": user_id,
        "email": email,
        "iat": datetime.datetime.utcnow(),
        "exp": datetime.datetime.utcnow() + datetime.timedelta(hours=JWT_EXP_HOURS),
    }
    return pyjwt.encode(payload, JWT_SECRET, algorithm=JWT_ALG)

def verify_token(token: str) -> dict | None:
    try:
        return pyjwt.decode(token, JWT_SECRET, algorithms=[JWT_ALG])
    except Exception:
        return None

def get_auth_user() -> dict | None:
    """Extract and verify user from Authorization header. Returns user dict or None."""
    auth_header = request.headers.get("Authorization", "")
    if not auth_header.startswith("Bearer "):
        return None
    token = auth_header[7:]
    payload = verify_token(token)
    if not payload:
        return None
    try:
        with _db() as con:
            row = con.execute("SELECT * FROM users WHERE id=?", (payload["sub"],)).fetchone()
            if row:
                return dict(row)
    except Exception:
        pass
    return None

def get_user_id() -> str:
    """Get the current user_id from token, or 'guest' if no auth."""
    user = get_auth_user()
    return user["id"] if user else "guest"


@app.route('/api/auth/signup', methods=['POST'])
def auth_signup():
    """Sign up with email and password."""
    data = request.get_json() or {}
    email = (data.get("email") or "").strip().lower()
    password = data.get("password") or ""
    name = (data.get("name") or "").strip() or "User"

    if not email or not password:
        return jsonify({"error": "Email and password required"}), 400
    if len(password) < 8:
        return jsonify({"error": "Password must be at least 8 characters"}), 400

    pw_hash = bcrypt.hashpw(password.encode(), bcrypt.gensalt()).decode()
    uid = str(uuid.uuid4())
    now = datetime.datetime.now().isoformat()

    try:
        with _db() as con:
            con.execute(
                "INSERT INTO users (id, email, name, password_hash, created_at, updated_at) VALUES (?,?,?,?,?,?)",
                (uid, email, name, pw_hash, now, now)
            )
        token = create_token(uid, email)
        return jsonify({"token": token, "user": {"id": uid, "email": email, "name": name}})
    except sqlite3.IntegrityError:
        return jsonify({"error": "An account with this email already exists"}), 409
    except Exception as e:
        logger.error(f"Signup error: {e}")
        return jsonify({"error": str(e)}), 500


@app.route('/api/auth/login', methods=['POST'])
def auth_login():
    """Sign in with email and password."""
    data = request.get_json() or {}
    email = (data.get("email") or "").strip().lower()
    password = data.get("password") or ""

    if not email or not password:
        return jsonify({"error": "Email and password required"}), 400

    try:
        with _db() as con:
            row = con.execute("SELECT * FROM users WHERE email=?", (email,)).fetchone()
        if not row:
            return jsonify({"error": "Invalid email or password"}), 401
        if not bcrypt.checkpw(password.encode(), row["password_hash"].encode()):
            return jsonify({"error": "Invalid email or password"}), 401

        token = create_token(row["id"], row["email"])
        # Migrate guest conversations that have actual messages to this user.
        # Empty guest placeholder rows are deleted instead of migrated.
        try:
            with _db() as con:
                con.execute(
                    """UPDATE conversations SET user_id=?
                       WHERE user_id='guest'
                         AND id IN (SELECT DISTINCT conversation_id FROM messages)""",
                    (row["id"],)
                )
                con.execute(
                    """DELETE FROM conversations
                       WHERE user_id='guest'
                         AND id NOT IN (SELECT DISTINCT conversation_id FROM messages)"""
                )
        except Exception:
            pass
        return jsonify({"token": token, "user": {"id": row["id"], "email": row["email"], "name": row["name"]}})
    except Exception as e:
        logger.error(f"Login error: {e}")
        return jsonify({"error": str(e)}), 500


@app.route('/api/auth/google', methods=['POST'])
def auth_google():
    """Sign in / sign up with Google OAuth token."""
    data = request.get_json() or {}
    google_token = data.get("token") or ""
    name = (data.get("name") or "").strip()
    email = (data.get("email") or "").strip().lower()

    if not google_token:
        return jsonify({"error": "Google token required"}), 400

    # Reject the request outright when GOOGLE_CLIENT_ID is not configured
    _google_configured = (
        GOOGLE_CLIENT_ID and GOOGLE_CLIENT_ID != _GOOGLE_ID_PLACEHOLDER
    )
    if not _google_configured:
        return jsonify({"error": "Google OAuth is not configured on this server"}), 503

    # Verify the Google ID token server-side
    # clock_skew_in_seconds tolerates minor clock drift between this server and Google
    google_sub: str | None = None
    try:
        idinfo = google_id_token.verify_oauth2_token(
            google_token, _google_http, GOOGLE_CLIENT_ID,
            clock_skew_in_seconds=10
        )
        google_sub = idinfo.get("sub")
        email = (idinfo.get("email") or "").strip().lower()
        name = idinfo.get("name") or name or "User"
    except Exception as verify_err:
        logger.error(f"Google token verification failed: {verify_err}")
        return jsonify({"error": f"Invalid Google token: {str(verify_err)}"}), 401

    if not email:
        return jsonify({"error": "Could not determine email from Google token"}), 400

    now = datetime.datetime.now().isoformat()
    uid = str(uuid.uuid4())

    try:
        with _db() as con:
            row = con.execute("SELECT * FROM users WHERE email=?", (email,)).fetchone()
            if row:
                # Existing user — link Google account if not already linked
                if not row["google_id"] and google_sub:
                    con.execute(
                        "UPDATE users SET google_id=?, updated_at=? WHERE id=?",
                        (google_sub, now, row["id"])
                    )
                uid = row["id"]
                name = row["name"]
            else:
                # New user via Google
                name = name or "User"
                con.execute(
                    "INSERT INTO users (id, email, name, google_id, created_at, updated_at) VALUES (?,?,?,?,?,?)",
                    (uid, email, name, google_sub, now, now)
                )

        token = create_token(uid, email)
        # Migrate guest conversations that have actual messages; delete empty ones.
        try:
            with _db() as con:
                con.execute(
                    """UPDATE conversations SET user_id=?
                       WHERE user_id='guest'
                         AND id IN (SELECT DISTINCT conversation_id FROM messages)""",
                    (uid,)
                )
                con.execute(
                    """DELETE FROM conversations
                       WHERE user_id='guest'
                         AND id NOT IN (SELECT DISTINCT conversation_id FROM messages)"""
                )
        except Exception:
            pass
        return jsonify({"token": token, "user": {"id": uid, "email": email, "name": name}})
    except Exception as e:
        logger.error(f"Google auth error: {e}")
        return jsonify({"error": str(e)}), 500


@app.route('/api/auth/face/register', methods=['POST'])
def auth_face_register():
    """Register face biometric template for an existing user."""
    data = request.get_json() or {}
    token = data.get("token") or ""
    face_descriptor = data.get("face_descriptor") or []  # 128-dim float array
    consent = data.get("consent", False)

    if not token:
        return jsonify({"error": "Authentication required"}), 401
    if not face_descriptor or len(face_descriptor) != 128:
        return jsonify({"error": "Invalid face descriptor — must be 128-dimensional"}), 400
    if not consent:
        return jsonify({"error": "Biometric consent is required"}), 400

    payload = verify_token(token)
    if not payload:
        return jsonify({"error": "Invalid or expired token"}), 401

    logger.info(f"Face register: storing template for user {payload['sub']} "
                f"({len(face_descriptor)} dims, consent={consent})")

    now = datetime.datetime.now().isoformat()
    template_json = json.dumps([round(float(d), 6) for d in face_descriptor])

    try:
        with _db() as con:
            con.execute(
                "UPDATE users SET face_template=?, face_consent=1, updated_at=? WHERE id=?",
                (template_json, now, payload["sub"])
            )
        return jsonify({"success": True, "message": "Face biometric registered successfully"})
    except Exception as e:
        logger.error(f"Face register error: {e}")
        return jsonify({"error": str(e)}), 500


@app.route('/api/auth/face/login', methods=['POST'])
def auth_face_login():
    """Login using face biometric matching."""
    data = request.get_json() or {}
    face_descriptor = data.get("face_descriptor") or []

    if not face_descriptor or len(face_descriptor) != 128:
        return jsonify({"error": "Invalid face descriptor"}), 400

    query_vec = [float(d) for d in face_descriptor]
    best_match = None
    best_dist = float('inf')

    try:
        with _db() as con:
            rows = con.execute("SELECT id, email, name, face_template FROM users WHERE face_template IS NOT NULL AND face_consent=1").fetchall()

        if not rows:
            return jsonify({"error": "No face-registered users found. Please sign up first."}), 404

        import math
        for row in rows:
            stored = json.loads(row["face_template"])
            # Euclidean distance between 128-dim descriptors
            dist = math.sqrt(sum((a - b) ** 2 for a, b in zip(query_vec, stored)))
            logger.info(f"Face login: candidate {row['email']} distance={dist:.4f}")
            if dist < best_dist:
                best_dist = dist
                best_match = row

        # Threshold: 0.6 is standard for face-api.js face matching
        logger.info(f"Face login: best candidate {best_match['email'] if best_match else None} "
                    f"distance={best_dist:.4f} (threshold 0.6)")
        if best_match and best_dist < 0.6:
            token = create_token(best_match["id"], best_match["email"])
            return jsonify({
                "token": token,
                "user": {"id": best_match["id"], "email": best_match["email"], "name": best_match["name"]},
                "match_distance": round(best_dist, 4),
            })
        else:
            return jsonify({
                "error": "Face not recognized. No matching biometric profile found.",
                "best_distance": round(best_dist, 4),
            }), 401

    except Exception as e:
        logger.error(f"Face login error: {e}")
        return jsonify({"error": str(e)}), 500


@app.route('/api/auth/face/delete', methods=['POST'])
def auth_face_delete():
    """Delete face biometric data for the current user."""
    user = get_auth_user()
    if not user:
        return jsonify({"error": "Authentication required"}), 401

    now = datetime.datetime.now().isoformat()
    try:
        with _db() as con:
            con.execute("UPDATE users SET face_template=NULL, face_consent=0, updated_at=? WHERE id=?", (now, user["id"]))
        return jsonify({"success": True, "message": "Face biometric data deleted"})
    except Exception as e:
        return jsonify({"error": str(e)}), 500


@app.route('/api/auth/me', methods=['GET'])
def auth_me():
    """Get current authenticated user info."""
    user = get_auth_user()
    if not user:
        return jsonify({"user": None, "authenticated": False}), 200
    return jsonify({
        "user": {
            "id": user["id"],
            "email": user["email"],
            "name": user["name"],
            "has_face": bool(user.get("face_template")),
            "face_consent": bool(user.get("face_consent")),
        },
        "authenticated": True
    })


@app.route('/api/auth/migrate-guest', methods=['POST'])
def auth_migrate_guest():
    """Migrate guest data to a newly created account."""
    data = request.get_json() or {}
    token = data.get("token") or ""
    guest_conversation_ids = data.get("conversation_ids") or []

    payload = verify_token(token)
    if not payload:
        return jsonify({"error": "Invalid token"}), 401

    try:
        with _db() as con:
            for cid in guest_conversation_ids:
                con.execute("UPDATE conversations SET user_id=? WHERE id=? AND user_id='guest'", (payload["sub"], cid))
        return jsonify({"success": True, "migrated": len(guest_conversation_ids)})
    except Exception as e:
        return jsonify({"error": str(e)}), 500


# ═══════════════════════════════════════════════════════════════
# EMERGENCY & NEARBY FINDER (Overpass API + OpenStreetMap)
# ═══════════════════════════════════════════════════════════════

# ═══════════════════════════════════════════════════════════════
# SMART NAVIGATION SYSTEM (Overpass + Nominatim + OSRM)
# ═══════════════════════════════════════════════════════════════

import math
import time as _time

# Expanded category mappings — 13 categories
OVERPASS_CATEGORIES = {
    "hospital":     {"filters": ['["amenity"="hospital"]', '["amenity"="clinic"]', '["amenity"="doctors"]', '["healthcare"="hospital"]']},
    "pharmacy":     {"filters": ['["amenity"="pharmacy"]', '["amenity"="drugstore"]', '["healthcare"="pharmacy"]']},
    "police":       {"filters": ['["amenity"="police"]']},
    "fire_station": {"filters": ['["amenity"="fire_station"]']},
    "restaurant":   {"filters": ['["amenity"="restaurant"]', '["amenity"="fast_food"]', '["amenity"="cafe"]']},
    "food_shop":    {"filters": ['["shop"="supermarket"]', '["shop"="convenience"]', '["shop"="bakery"]', '["shop"="greengrocer"]']},
    "fuel":         {"filters": ['["amenity"="fuel"]']},
    "atm":          {"filters": ['["amenity"="atm"]', '["amenity"="bank"]']},
    "airport":      {"filters": ['["aeroway"="aerodrome"]', '["amenity"="airport"]']},
    "school":       {"filters": ['["amenity"="school"]', '["amenity"="college"]', '["amenity"="university"]', '["amenity"="kindergarten"]']},
    "hotel":        {"filters": ['["tourism"="hotel"]', '["tourism"="hostel"]', '["tourism"="guest_house"]', '["tourism"="motel"]']},
    "bus_stop":     {"filters": ['["highway"="bus_stop"]', '["public_transport"="platform"]', '["public_transport"="stop_position"]', '["amenity"="bus_station"]']},
    "railway":      {"filters": ['["railway"="station"]', '["railway"="tram_stop"]', '["railway"="halt"]', '["public_transport"="station"]']},
}

# Response cache: {cache_key: {"results": [...], "ts": timestamp, "category": str}}
_nearby_cache: dict = {}
_NEARBY_CACHE_TTL = 300  # 5 minutes

# Overpass endpoints with priority order
_OVERPASS_ENDPOINTS = [
    "https://overpass-api.de/api/interpreter",
    "https://overpass.kumi.systems/api/interpreter",
    "https://maps.mail.ru/osm/tools/overpass/api/interpreter",
]

# Rate limiter: minimum seconds between Overpass calls
_last_overpass_ts = 0.0
_OVERPASS_MIN_INTERVAL = 1.5  # seconds between requests


def _overpass_query(lat, lon, radius, filters):
    """Build a compact Overpass QL query for a single category."""
    parts = []
    for f in filters:
        parts.append(f"node{f}(around:{radius},{lat},{lon});")
        parts.append(f"way{f}(around:{radius},{lat},{lon});")
    return "[out:json][timeout:15];(" + "".join(parts) + ");out center 80;"


def _overpass_fetch(query):
    """Execute an Overpass query with fallback endpoints, backoff, and caching."""
    global _last_overpass_ts

    # Rate limit: wait if we hit the API too recently
    elapsed = _time.time() - _last_overpass_ts
    if elapsed < _OVERPASS_MIN_INTERVAL:
        _time.sleep(_OVERPASS_MIN_INTERVAL - elapsed)
    _last_overpass_ts = _time.time()

    last_err = None
    for i, endpoint in enumerate(_OVERPASS_ENDPOINTS):
        timeout = 8 + i * 4  # 8s, 12s, 16s — fail fast to reach Nominatim fallback
        try:
            resp = requests.post(
                endpoint,
                data={"data": query},
                timeout=timeout,
                headers={"User-Agent": "ARVOS AI Assistant/1.0 (Smart Navigation)"}
            )
            if resp.status_code == 200:
                return resp.json(), None
            elif resp.status_code == 429:
                last_err = f"Rate limited (429) from {endpoint}"
                _time.sleep(2)  # back off on rate limit
                continue
            elif resp.status_code in (502, 503, 504):
                last_err = f"Server error {resp.status_code} from {endpoint}"
                continue
            else:
                last_err = f"HTTP {resp.status_code} from {endpoint}"
                continue
        except requests.exceptions.Timeout:
            last_err = f"Timeout from {endpoint}"
            continue
        except requests.exceptions.RequestException as e:
            last_err = str(e)
            continue

    return None, last_err


def _haversine(lat1, lon1, lat2, lon2):
    """Calculate distance in meters between two coordinates."""
    dlat = math.radians(lat2 - lat1)
    dlon = math.radians(lon2 - lon1)
    a = math.sin(dlat/2)**2 + math.cos(math.radians(lat1)) * math.cos(math.radians(lat2)) * math.sin(dlon/2)**2
    return 6371000 * 2 * math.atan2(math.sqrt(a), math.sqrt(1-a))


def _parse_overpass_elements(elements, category, lat, lon):
    """Parse Overpass elements into result dicts with distance."""
    results = []
    seen_ids = set()
    for el in elements:
        el_id = str(el.get("id", ""))
        if el_id in seen_ids:
            continue
        seen_ids.add(el_id)

        elat = el.get("lat") or el.get("center", {}).get("lat")
        elon = el.get("lon") or el.get("center", {}).get("lon")
        if elat is None or elon is None:
            continue

        dist = round(_haversine(lat, lon, elat, elon))
        tags = el.get("tags", {})
        name = tags.get("name") or tags.get("amenity") or tags.get("shop") or \
               tags.get("tourism") or tags.get("aeroway") or tags.get("railway") or \
               tags.get("highway") or category.title()

        results.append({
            "id":       el_id,
            "name":     name,
            "lat":      round(elat, 6),
            "lon":      round(elon, 6),
            "distance": dist,
            "category": category,
            "phone":    tags.get("phone") or tags.get("contact:phone") or "",
            "website":  tags.get("website") or tags.get("contact:website") or "",
            "address":  " ".join(filter(None, [tags.get("addr:housenumber"), tags.get("addr:street"),
                                               tags.get("addr:city"), tags.get("addr:postcode")])),
            "hours":    tags.get("opening_hours") or "",
            "emergency": tags.get("emergency") == "yes" or category in ("hospital", "police", "fire_station"),
        })
    return results


# Nominatim keyword phrases for fallback search (full phrases — searching
# only the first word was returning junk for transit categories)
_NOMINATIM_KEYWORDS = {
    "hospital":     ["hospital", "clinic"],
    "pharmacy":     ["pharmacy", "drugstore"],
    "police":       ["police station"],
    "fire_station": ["fire station"],
    "restaurant":   ["restaurant", "cafe"],
    "food_shop":    ["supermarket", "grocery"],
    "fuel":         ["fuel station", "petrol pump"],
    "atm":          ["atm", "bank"],
    "airport":      ["airport"],
    "school":       ["school", "college"],
    "hotel":        ["hotel"],
    "bus_stop":     ["bus stop", "bus station"],
    "railway":      ["train station", "railway station"],
}

# Categories whose objects (bus stops, stations) barely surface in
# Nominatim keyword search but are first-class OSM tags — Overpass first.
_OVERPASS_FIRST_CATEGORIES = {"bus_stop", "railway"}

# Accept only results whose Nominatim "type" matches the category, so a
# search for bus stops cannot return random shops or suburbs.
_NOMINATIM_TYPE_FILTERS = {
    "hospital":     {"hospital", "clinic", "doctors"},
    "pharmacy":     {"pharmacy", "drugstore"},
    "police":       {"police"},
    "fire_station": {"fire_station"},
    "restaurant":   {"restaurant", "fast_food", "cafe"},
    "food_shop":    {"supermarket", "convenience", "bakery", "greengrocer"},
    "fuel":         {"fuel"},
    "atm":          {"atm", "bank"},
    "airport":      {"aerodrome", "airport"},
    "school":       {"school", "college", "university", "kindergarten"},
    "hotel":        {"hotel", "hostel", "guest_house", "motel"},
    "bus_stop":     {"bus_stop", "bus_station", "platform", "stop_position", "stop"},
    "railway":      {"station", "halt", "tram_stop", "platform", "stop_position"},
}


def _nominatim_nearby_fallback(lat: float, lon: float, category: str, radius: int) -> list:
    """
    Fallback: use Nominatim search with viewbox bounding box when Overpass is unavailable.
    Respects Nominatim's 1 req/sec policy.
    """
    global _last_overpass_ts   # reuse rate-limit counter for Nominatim too

    # Rate-limit: Nominatim requires at least 1s between requests
    _nominatim_throttle()

    allowed_types = _NOMINATIM_TYPE_FILTERS.get(category)

    # Convert radius (meters) to degree offset for viewbox
    # 1 degree lat ≈ 111km, 1 degree lon ≈ 111km * cos(lat)
    deg_offset = (radius / 111000) * 1.5          # slightly larger bbox
    min_lon = lon - deg_offset
    max_lon = lon + deg_offset
    min_lat = lat - deg_offset
    max_lat = lat + deg_offset

    results = []
    seen = set()

    # Try every keyword phrase for the category (not just the first word)
    phrases = _NOMINATIM_KEYWORDS.get(category, [category])
    keywords_to_try = list(dict.fromkeys(phrases))[:3]

    for kw in keywords_to_try:
        if len(results) >= 15:
            break
        try:
            _nominatim_throttle()
            resp = requests.get(
                "https://nominatim.openstreetmap.org/search",
                params={
                    "q": kw,
                    "format": "jsonv2",
                    "limit": 20,
                    "addressdetails": 1,
                    "viewbox": f"{min_lon},{max_lat},{max_lon},{min_lat}",
                    "bounded": 1,
                },
                headers={"User-Agent": "ARVOS AI Assistant/1.0 (Smart Navigation)"},
                timeout=10,
            )
            resp.raise_for_status()
            places = resp.json()

            for p in places:
                plat = float(p.get("lat", 0))
                plon = float(p.get("lon", 0))
                if plat == 0 or plon == 0:
                    continue
                # Category guard: a "bus stop" search must return actual
                # stops, not suburbs or unrelated shops.
                if allowed_types and p.get("type", "") not in allowed_types:
                    continue
                pid = str(p.get("place_id", ""))
                if pid in seen:
                    continue
                seen.add(pid)

                dist = round(_haversine(lat, lon, plat, plon))
                if dist > radius * 1.5:
                    continue

                name = p.get("display_name", "").split(",")[0].strip()
                addr = p.get("address", {})
                addr_str = " ".join(filter(None, [
                    addr.get("road"), addr.get("suburb"), addr.get("city"),
                    addr.get("state"), addr.get("postcode")
                ]))

                results.append({
                    "id":       pid,
                    "name":     name or kw.title(),
                    "lat":      round(plat, 6),
                    "lon":      round(plon, 6),
                    "distance": dist,
                    "category": category,
                    "phone":    "",
                    "website":  "",
                    "address":  addr_str,
                    "hours":    "",
                    "emergency": category in ("hospital", "police", "fire_station"),
                })
        except Exception as e:
            logger.warning(f"Nominatim keyword '{kw}' failed: {e}")
            continue

    results.sort(key=lambda r: r["distance"])
    logger.info(f"Nominatim fallback: {len(results)} results for category={category}")
    return results[:30]


@app.route('/api/nearby', methods=['GET'])
def find_nearby():
    """
    Find nearby places using Nominatim (fast, primary) with Overpass as enrichment.
    Query params: lat, lon, category, radius (meters, default 5000)
    """
    lat      = request.args.get('lat',      type=float)
    lon      = request.args.get('lon',      type=float)
    category = request.args.get('category', 'hospital')
    radius   = request.args.get('radius',   5000, type=int)

    if lat is None or lon is None:
        return jsonify({"error": "Latitude and longitude required"}), 400
    if category not in OVERPASS_CATEGORIES:
        return jsonify({"error": f"Unknown category: {category}"}), 400

    # ── Cache lookup ─────────────────────────────────────────────
    cache_key = f"{round(lat,4)},{round(lon,4)},{category},{radius}"
    cached = _nearby_cache.get(cache_key)
    if cached and (_time.time() - cached["ts"]) < _NEARBY_CACHE_TTL:
        logger.info(f"Cache hit: {cache_key}")
        return jsonify({"results": cached["results"], "count": len(cached["results"]),
                        "category": category, "cached": True, "source": cached.get("source","")})

    err = None
    results: list = []
    source = ""

    def _finish(payload: list, src: str):
        _nearby_cache[cache_key] = {"results": payload, "ts": _time.time(),
                                     "category": category, "source": src}
        return jsonify({"results": payload, "count": len(payload),
                        "category": category, "cached": False, "source": src})

    # ── Strategy 1a: transit stops — Overpass first ─────────────
    # Bus stops / stations barely surface in Nominatim keyword search but
    # are precisely tagged in OSM, so query Overpass before anything else.
    if category in _OVERPASS_FIRST_CATEGORIES:
        cat_def = OVERPASS_CATEGORIES[category]
        query = _overpass_query(lat, lon, radius, cat_def["filters"])
        data, err = _overpass_fetch(query)
        if data:
            results = _parse_overpass_elements(data.get("elements", []), category, lat, lon)
            results.sort(key=lambda r: r["distance"])
            results = results[:40]
            if results:
                return _finish(results, "overpass")

    # ── Strategy 1b: Nominatim viewbox search (fast, ~1-2s) ──────
    if not results:
        nomi = _nominatim_nearby_fallback(lat, lon, category, radius)
        if nomi:
            return _finish(nomi, "nominatim")

    # ── Strategy 2: Overpass (slower, richer data) ───────────────
    if not results:
        cat_def = OVERPASS_CATEGORIES[category]
        query = _overpass_query(lat, lon, radius, cat_def["filters"])
        data, err = _overpass_fetch(query)
        if data:
            results = _parse_overpass_elements(data.get("elements", []), category, lat, lon)
            results.sort(key=lambda r: r["distance"])
            results = results[:40]
            if results:
                return _finish(results, "overpass")

    # ── Strategy 3: Stale cache as last resort ───────────────────
    if cached:
        return jsonify({"results": cached["results"], "count": len(cached["results"]),
                        "category": category, "cached": True, "stale": True,
                        "source": cached.get("source",""),
                        "warning": "Showing cached results — live data temporarily unavailable"})

    return jsonify({"error": f"Search service unavailable. {err or ''}"}), 503


# ── Nominatim geocoding for manual search ─────────────────────

_geocode_country_cache: dict = {}


def _nominatim_throttle():
    """Enforce Nominatim's 1 request/sec usage policy across our calls."""
    global _last_overpass_ts
    elapsed = _time.time() - _last_overpass_ts
    if elapsed < 1.1:
        _time.sleep(1.1 - elapsed)
    _last_overpass_ts = _time.time()


def _bias_country_code(lat: float, lon: float) -> str:
    """
    Reverse-geocode the bias point (once, cached) to its ISO 3166 country
    code. Used to restrict search suggestions to the user's own country —
    so a user in Kolkata sees Indian results first instead of Europe/America.
    """
    key = f"{round(lat, 2)},{round(lon, 2)}"
    if key in _geocode_country_cache:
        return _geocode_country_cache[key]
    code = ""
    try:
        _nominatim_throttle()
        resp = requests.get(
            "https://nominatim.openstreetmap.org/reverse",
            params={"format": "json", "lat": lat, "lon": lon,
                    "zoom": 3, "addressdetails": 1},
            headers={"User-Agent": "ARVOS AI Assistant/1.0 (Smart Navigation)"},
            timeout=6,
        )
        if resp.status_code == 200:
            addr = resp.json().get("address", {}) or {}
            code = str(addr.get("country_code", "")).upper()
    except Exception as e:
        logger.warning(f"Reverse geocode for country bias failed: {e}")
    _geocode_country_cache[key] = code
    return code


@app.route('/api/geocode', methods=['GET'])
def geocode_search():
    """
    Search for places using Nominatim with multi-query deduplication.
    Handles natural language queries like "RG Kar Hospital Kolkata",
    "hospitals near me", "restaurants in Delhi".
    Query params: q, limit (default 10), lat/lon (proximity bias)
    """
    import re as _re

    q        = request.args.get('q', '').strip()
    limit    = request.args.get('limit', 10, type=int)
    bias_lat = request.args.get('lat',  type=float)
    bias_lon = request.args.get('lon',  type=float)

    if not q:
        return jsonify({"error": "Search query required"}), 400

    # --- Strip natural-language noise words that confuse Nominatim --
    NOISE = (
        r'\b(hospitals?|clinics?|pharmacies?|police\s*stations?|fire\s*stations?|'
        r'restaurants?|hotels?|schools?|atm|banks?|fuel|petrol|airports?|bus\s*stops?|'
        r'railway\s*stations?|train\s*stations?|near\s*(me|my\s*location)?|'
        r'nearby|find\s*(a|the|nearest)?|search\s*for|looking\s*for)\b'
    )
    cleaned = _re.sub(NOISE, ' ', q, flags=_re.IGNORECASE).strip()
    cleaned = _re.sub(r'\s+', ' ', cleaned).strip()

    # Build the list of queries to try (original first, cleaned second if different)
    queries = []
    for candidate in [q, cleaned]:
        if candidate and candidate not in queries:
            queries.append(candidate)
    if not queries:
        queries = [q]

    # Normalised query forms used to detect exact-name matches when
    # ranking the merged result set.
    queries_norm = {c.strip().casefold() for c in queries if c and c.strip()}

    # Country of the bias point — suggestions are restricted to it first
    # (e.g. IN for a user near Kolkata) so foreign matches stop ranking top.
    country_code = ""
    if bias_lat is not None and bias_lon is not None:
        country_code = _bias_country_code(bias_lat, bias_lon)

    # Build viewbox for proximity bias
    base_params: dict = {
        "format":       "jsonv2",
        "addressdetails": 1,
        "extratags":    1,
        "namedetails":  1,
        "dedupe":       1,
        "limit":        min(limit, 15),
    }

    def _search_params(qtext: str, bounded: bool, span: float, worldwide: bool = False) -> dict:
        params = dict(base_params, q=qtext)
        if worldwide:
            # No viewbox and no country restriction: a plain global lookup
            # so distant queries like "Tokyo" or "Berlin" still resolve.
            return params
        if bias_lat is not None and bias_lon is not None:
            params["viewbox"] = f"{bias_lon-span},{bias_lat+span},{bias_lon+span},{bias_lat-span}"
            params["bounded"] = 1 if bounded else 0
            if country_code:
                params["countrycodes"] = country_code
        return params

    # Icon hint table
    ICON_MAP = {
        "hospital":   "hospital", "clinic":      "hospital", "doctors":    "hospital",
        "pharmacy":   "pharmacy", "drugstore":   "pharmacy",
        "police":     "police",
        "fire_station": "fire",
        "restaurant": "restaurant", "fast_food": "restaurant", "cafe":    "restaurant",
        "supermarket":"grocery",  "convenience": "grocery",  "bakery":   "grocery",
        "fuel":       "fuel",
        "atm":        "atm",     "bank":        "atm",
        "aerodrome":  "airport", "airport":     "airport",
        "school":     "school",  "college":     "school",   "university":"school",
        "hotel":      "hotel",   "hostel":      "hotel",    "guest_house":"hotel",
        "bus_stop":   "bus",     "bus_station": "bus",
        "station":    "railway", "halt":        "railway",
    }

    try:
        # Each entry is (place, origin_worldwide): True when the place was
        # found only by the worldwide fallback attempt, False when it came
        # from a bounded/country-restricted attempt.
        all_places = []
        seen_ids   = set()

        # Attempt plan: bounded ~110km viewbox in the user's own country
        # first (strict locality), then progressively wider soft-biased
        # boxes, still country-restricted. Only when the query matches
        # nothing nearby (e.g. "Tokyo" for a user in Kolkata) do we fall
        # back to a worldwide lookup, so distant places still resolve.
        attempts: list = []
        for attempt_q in queries:
            attempts.append((attempt_q, True,  1.0, False))
        for attempt_q in queries:
            attempts.append((attempt_q, False, 3.0, False))
        if country_code:
            for attempt_q in queries:
                attempts.append((attempt_q, False, 8.0, False))
        for attempt_q in queries:
            attempts.append((attempt_q, False, None, True))

        for attempt_q, bounded, span, worldwide in attempts:
            if len(all_places) >= 5:
                break
            params = _search_params(attempt_q, bounded, span, worldwide)
            _nominatim_throttle()
            resp = requests.get(
                "https://nominatim.openstreetmap.org/search",
                params=params,
                headers={"User-Agent": "ARVOS AI Assistant/1.0 (Smart Navigation)"},
                timeout=8,
            )
            resp.raise_for_status()
            for p in resp.json():
                pid = str(p.get("place_id", ""))
                if pid not in seen_ids:
                    seen_ids.add(pid)
                    all_places.append((p, worldwide))

        results = []
        for p, origin_worldwide in all_places:
            addr   = p.get("address", {})
            extras = p.get("extratags",  {}) or {}
            names  = p.get("namedetails", {}) or {}
            ptype  = p.get("type",  "")
            pcls   = p.get("class", "")

            # Clean primary name
            primary = (
                names.get("name:en") or names.get("name") or
                addr.get("amenity") or addr.get("shop") or
                addr.get("tourism") or addr.get("office") or
                p.get("display_name", "").split(",")[0].strip()
            )

            # Short address (road, city, state)
            city  = addr.get("city") or addr.get("town") or addr.get("village") or addr.get("suburb") or ""
            state = addr.get("state") or ""
            road  = addr.get("road") or addr.get("pedestrian") or ""
            house = addr.get("house_number") or ""
            road_full = f"{house} {road}".strip() if (house or road) else ""
            short_addr = ", ".join(x for x in [road_full, city, state] if x)

            # Exact-name settlement match: the result's primary name equals
            # the query and the result is a place/boundary rather than a
            # POI (amenity/shop/etc.). This is the tier the weather panel
            # picks its city from: a query like "Tokyo" must resolve to the
            # city Tokyo, not to the domestic noise Nominatim's
            # country-restricted attempts return for it ("Takyo" in
            # Arunachal Pradesh, a shop named "New York", a "Berlin
            # Kaffeehaus"), while an ambiguous name shared with a nearby
            # city ("Salem", "Hyderabad") keeps its domestic match on top.
            exact_match = bool(primary) and primary.strip().casefold() in queries_norm
            is_settlement = (
                pcls in ("place", "boundary") or
                ptype in ("city", "town", "village", "municipality",
                          "administrative", "county", "state", "country",
                          "suburb", "borough")
            )
            top_match = exact_match and is_settlement

            results.append({
                "id":           str(p.get("place_id", "")),
                "name":         primary or ptype.replace("_", " ").title(),
                "display_name": p.get("display_name", ""),
                "short_addr":   short_addr,
                "lat":          float(p.get("lat", 0)),
                "lon":          float(p.get("lon", 0)),
                "type":         ptype,
                "class":        pcls,
                "icon":         ICON_MAP.get(ptype, ICON_MAP.get(pcls, "place")),
                "phone":        extras.get("phone") or extras.get("contact:phone") or "",
                "website":      extras.get("website") or extras.get("contact:website") or "",
                "hours":        extras.get("opening_hours") or "",
                "importance":   float(p.get("importance", 0)),
                "origin_worldwide": origin_worldwide,
                "rank_tier":    0 if top_match else 1,
                "rank_sub":     (1 if origin_worldwide else 0) if top_match else 0,
            })

        # Rank in tiers. Tier 0 holds exact-name settlement matches: the
        # user's own country/region first (nearest to the bias point, then
        # importance), and places that only the worldwide fallback found
        # after them, ordered by importance — a query like "Tokyo" carries
        # the intended city in this tier while the domestic noise for it
        # ("Takyo", a shop named "New York") does not qualify. Tier 1 holds
        # everything else (POIs such as hospitals, substring/partial name
        # matches) ordered by closeness to the bias point, then global
        # importance, so nearby suggestions still surface first — global
        # "importance" alone is what put Europe/America hits on top for
        # Indian users. Without a bias, importance ordering applies.
        if bias_lat is None or bias_lon is None:
            results.sort(key=lambda r: (r["rank_tier"], r["rank_sub"], -r["importance"]))
        else:
            for r in results:
                r["distance"] = round(_haversine(bias_lat, bias_lon, r["lat"], r["lon"]))
            results.sort(key=lambda r: (
                r["rank_tier"],
                r["rank_sub"],
                0 if (r["rank_tier"] == 0 and r["rank_sub"]) else r["distance"],
                -r["importance"],
            ))
        for r in results:
            r.pop("rank_tier", None)
            r.pop("rank_sub", None)
        return jsonify({"results": results[:limit], "count": len(results), "query": q})

    except requests.exceptions.Timeout:
        return jsonify({"error": "Geocoding service timeout"}), 504
    except Exception as e:
        logger.error(f"Geocode error: {e}")
        return jsonify({"error": str(e)}), 500


# ── Reverse geocoding: coordinates → street address label ──────
_reverse_cache: dict = {}
_REVERSE_CACHE_TTL = 86400  # a day


@app.route('/api/reverse', methods=['GET'])
def reverse_geocode():
    """
    Turn the user's current coordinates into a readable street address
    (e.g. "22 Canal East Road, Kolkata") so the panel can confirm the
    current-location pin instead of showing bare numbers.
    Query params: lat, lon
    """
    lat = request.args.get('lat', type=float)
    lon = request.args.get('lon', type=float)
    if lat is None or lon is None:
        return jsonify({"error": "Latitude and longitude required"}), 400

    key = f"{round(lat, 5)},{round(lon, 5)}"
    cached = _reverse_cache.get(key)
    if cached and (_time.time() - cached["ts"]) < _REVERSE_CACHE_TTL:
        return jsonify(cached["payload"])

    try:
        _nominatim_throttle()
        resp = requests.get(
            "https://nominatim.openstreetmap.org/reverse",
            params={"format": "jsonv2", "lat": lat, "lon": lon,
                    "zoom": 18, "addressdetails": 1},
            headers={"User-Agent": "ARVOS AI Assistant/1.0 (Smart Navigation)"},
            timeout=8,
        )
        resp.raise_for_status()
        data = resp.json()
        addr = data.get("address", {}) or {}

        parts = [
            " ".join(filter(None, [addr.get("house_number"), addr.get("road")])),
            addr.get("neighbourhood") or addr.get("suburb") or "",
            addr.get("city") or addr.get("town") or addr.get("village")
            or addr.get("county") or "",
            addr.get("state", ""),
        ]
        label = ", ".join(p for p in parts if p) or data.get("display_name", "")

        payload = {"label": label, "lat": lat, "lon": lon,
                   "display_name": data.get("display_name", "")}
        _reverse_cache[key] = {"payload": payload, "ts": _time.time()}
        return jsonify(payload)
    except Exception as e:
        logger.warning(f"Reverse geocode failed: {e}")
        return jsonify({"label": "", "lat": lat, "lon": lon}), 200


@app.route('/api/route', methods=['GET'])
def get_route():
    """
    Get a route between two points using OSRM.
    Query params:
      start_lat, start_lon, end_lat, end_lon
      profile (driving|walking|cycling, default driving)
    Returns route geometry (polyline coords), distance (m), duration (s), steps.
    """
    slat = request.args.get('start_lat', type=float)
    slon = request.args.get('start_lon', type=float)
    elat = request.args.get('end_lat', type=float)
    elon = request.args.get('end_lon', type=float)
    profile = request.args.get('profile', 'driving')

    if None in (slat, slon, elat, elon):
        return jsonify({"error": "start_lat, start_lon, end_lat, end_lon required"}), 400

    if profile not in ('driving', 'walking', 'cycling', 'foot'):
        profile = 'driving'
    if profile == 'walking':
        profile = 'foot'

    try:
        # The public OSRM demo server hosts a single (car) routing profile;
        # any other profile segment in the URL silently falls back to it, which
        # is why driving/walking/cycling used to return identical numbers.
        # Request the driving route for geometry, then derive mode-specific
        # durations (walking ~4.8 km/h, cycling ~15 km/h averages).
        url = f"https://router.project-osrm.org/route/v1/driving/{slon},{slat};{elon},{elat}"
        params = {"overview": "full", "geometries": "geojson", "steps": "true"}

        resp = requests.get(url, params=params, timeout=15,
                           headers={"User-Agent": "ARVOS AI Assistant/1.0"})
        resp.raise_for_status()
        data = resp.json()

        if data.get("code") != "Ok":
            return jsonify({"error": data.get("message", "Routing failed")}), 502

        route = data.get("routes", [{}])[0]
        geometry = route.get("geometry", {}).get("coordinates", [])

        # Convert [lon, lat] → [lat, lon] for Leaflet
        coords = [[c[1], c[0]] for c in geometry]

        # Parse steps for turn-by-turn
        steps = []
        for leg in route.get("legs", [{}])[0].get("steps", []):
            maneuver = leg.get("maneuver", {})
            steps.append({
                "instruction": _format_step(maneuver, leg.get("name", "")),
                "distance": round(leg.get("distance", 0)),
                "duration": round(leg.get("duration", 0)),
                "type": maneuver.get("type", ""),
                "modifier": maneuver.get("modifier", ""),
                "name": leg.get("name", ""),
            })

        # Convert route length into a mode-appropriate travel time.
        dist_m = route.get("distance", 0)
        if profile == "foot":
            duration = dist_m / (4.8 * 1000 / 3600)     # ~4.8 km/h walking
        elif profile == "cycling":
            duration = dist_m / (15.0 * 1000 / 3600)    # ~15 km/h cycling
        else:
            duration = route.get("duration", 0)          # OSRM driving time

        return jsonify({
            "coordinates": coords,
            "distance": round(dist_m),
            "duration": round(duration),
            "steps": steps,
            "profile": profile,
            "estimated": profile in ("foot", "cycling"),
        })
    except requests.exceptions.Timeout:
        return jsonify({"error": "Routing service timeout — try again"}), 504
    except Exception as e:
        logger.error(f"Route error: {e}")
        return jsonify({"error": str(e)}), 500


def _format_step(maneuver: dict, name: str) -> str:
    """Convert OSRM maneuver into a human-readable instruction."""
    mtype = maneuver.get("type", "")
    modifier = maneuver.get("modifier", "")
    rd = f" on {name}" if name else ""

    if mtype == "depart":
        return f"Head {modifier}{rd}" if modifier else f"Start{rd}"
    elif mtype == "arrive":
        return "You have arrived at your destination"
    elif mtype == "turn":
        direction = {"left": "Turn left", "right": "Turn right",
                      "slight left": "Turn slightly left", "slight right": "Turn slightly right",
                      "sharp left": "Turn sharp left", "sharp right": "Turn sharp right"}.get(modifier, "Turn")
        return f"{direction}{rd}"
    elif mtype == "continue":
        return f"Continue {modifier}{rd}" if modifier else f"Continue{rd}"
    elif mtype == "merge":
        return f"Merge {modifier}{rd}" if modifier else f"Merge{rd}"
    elif mtype == "roundabout":
        return f"Take the roundabout{rd}"
    elif mtype == "rotary":
        return f"Take the rotary{rd}"
    elif mtype == "fork":
        return f"Keep {modifier} at the fork{rd}" if modifier else f"Keep at the fork{rd}"
    elif mtype == "end of road":
        return f"Turn {modifier} at the end of the road{rd}" if modifier else f"End of road{rd}"
    elif mtype == "new name":
        return f"Continue on {name}" if name else "Continue"
    else:
        return f"{mtype} {modifier}{rd}".strip().capitalize()

# Weather endpoints using Open-Meteo (completely free, no API key!)
@app.route('/api/weather/coords', methods=['GET'])
def get_weather_by_coords():
    """Get real weather data using Open-Meteo API with coordinates"""
    try:
        lat = request.args.get('lat', type=float)
        lon = request.args.get('lon', type=float)
        # Optional resolved place label from the search that picked these
        # coordinates (e.g. "Tokyo, Japan") — keeps the panel from showing
        # a coarse reverse-geocode name for the searched city.
        name_override = (request.args.get('name') or '').strip()
        
        if lat is None or lon is None:
            return jsonify({"error": "Latitude and longitude required"}), 400
        
        # Step 1: Reverse geocoding to get place name from Nominatim
        # (OpenStreetMap). Skipped when the caller already resolved a
        # label for these coordinates (searched-city flow).
        place_name = name_override or "Unknown Location"
        if not name_override:
            _nominatim_throttle()
            geocode_url = f"https://nominatim.openstreetmap.org/reverse?format=json&lat={lat}&lon={lon}&zoom=10"
            geocode_response = requests.get(geocode_url, timeout=10, headers={"User-Agent": "ARVOS AI Assistant"})
            if geocode_response.status_code == 200:
                geocode_data = geocode_response.json()
                address = geocode_data.get("address", {})
                city = address.get("city", "") or address.get("town", "") or address.get("village", "") or address.get("county", "")
                country = address.get("country", "")
                if city and country:
                    place_name = f"{city}, {country}"
                elif city:
                    place_name = city
                elif country:
                    place_name = country
        
        # Step 2: Get real weather data from Open-Meteo Weather API.
        # timezone=auto makes Open-Meteo return the location's own IANA
        # timezone and utc_offset_seconds, which we use for local time and
        # for labelling forecast days in that location's calendar.
        weather_url = (
            "https://api.open-meteo.com/v1/forecast"
            f"?latitude={lat}&longitude={lon}"
            "&current=temperature_2m,relative_humidity_2m,apparent_temperature,"
            "weather_code,wind_speed_10m,surface_pressure,visibility"
            "&daily=weather_code,temperature_2m_max,temperature_2m_min,"
            "precipitation_probability_max,uv_index_max"
            "&forecast_days=6&timezone=auto"
        )
        weather_response = requests.get(weather_url, timeout=10)
        
        if weather_response.status_code != 200:
            return jsonify({"error": "Failed to fetch weather data"}), 500
        
        weather_data = weather_response.json()
        current = weather_data.get("current", {})
        
        # Weather code to description mapping (from Open-Meteo docs)
        weather_codes = {
            0: "Clear sky",
            1: "Mainly clear",
            2: "Partly cloudy",
            3: "Overcast",
            45: "Foggy",
            48: "Depositing rime fog",
            51: "Light drizzle",
            53: "Moderate drizzle",
            55: "Dense drizzle",
            56: "Freezing drizzle",
            57: "Dense freezing drizzle",
            61: "Slight rain",
            63: "Moderate rain",
            65: "Heavy rain",
            66: "Freezing rain",
            67: "Heavy freezing rain",
            71: "Slight snow fall",
            73: "Moderate snow fall",
            75: "Heavy snow fall",
            77: "Snow grains",
            80: "Slight rain showers",
            81: "Moderate rain showers",
            82: "Violent rain showers",
            85: "Slight snow showers",
            86: "Heavy snow showers",
            95: "Thunderstorm",
            96: "Thunderstorm with slight hail",
            99: "Thunderstorm with heavy hail"
        }
        
        weather_code = current.get("weather_code", 0)
        weather_desc = weather_codes.get(weather_code, "Unknown weather")
        
        # Weather code to icon mapping
        icon_mapping = {
            0: "sunny", 1: "sunny", 2: "partly-cloudy", 3: "cloudy",
            45: "cloudy", 48: "cloudy", 51: "rainy", 53: "rainy", 55: "rainy",
            56: "rainy", 57: "rainy", 61: "rainy", 63: "rainy", 65: "rainy",
            66: "rainy", 67: "rainy", 71: "rainy", 73: "rainy", 75: "rainy",
            77: "rainy", 80: "rainy", 81: "rainy", 82: "rainy",
            85: "rainy", 86: "rainy", 95: "rainy", 96: "rainy", 99: "rainy"
        }
        
        icon = icon_mapping.get(weather_code, "partly-cloudy")
        
        # Location-local time: Open-Meteo returns the location's IANA
        # timezone and UTC offset for timezone=auto, so the panel shows the
        # searched city's clock instead of the server's (Kolkata) clock.
        tz_name       = weather_data.get("timezone", "")
        utc_offset    = weather_data.get("utc_offset_seconds", 0)
        now_local     = (datetime.datetime.now(datetime.timezone.utc)
                         + datetime.timedelta(seconds=utc_offset))
        reported_at   = now_local.strftime("%I:%M %p")
        local_date    = now_local.strftime("%A, %B %d")

        # 5-day forecast from the location's own daily series (real
        # per-day highs/lows, conditions and precipitation chance).
        daily     = weather_data.get("daily", {}) or {}
        day_times = daily.get("time", [])
        forecast  = []
        for i in range(1, 6):
            if i >= len(day_times):
                break
            day_code  = daily.get("weather_code", [None]*len(day_times))[i]
            day_desc  = weather_codes.get(day_code, weather_desc)
            day_icon  = icon_mapping.get(day_code, icon)
            try:
                day_label = datetime.datetime.strptime(day_times[i], "%Y-%m-%d").strftime("%A")
            except (ValueError, TypeError):
                day_label = day_times[i]
            forecast.append({
                "date": day_label,
                "high": round(daily.get("temperature_2m_max", [])[i]),
                "low":  round(daily.get("temperature_2m_min", [])[i]),
                "weather": day_desc,
                "icon": day_icon,
                "precipitation": daily.get("precipitation_probability_max", [])[i] or 0
            })

        uv_index = 5
        uv_series = daily.get("uv_index_max", [])
        if uv_series:
            uv_index = round(uv_series[0])

        result = {
            "location": place_name,
            "temperature": round(current.get("temperature_2m", 0)),
            "weather": weather_desc,
            "humidity": current.get("relative_humidity_2m", 0),
            "windSpeed": round(current.get("wind_speed_10m", 0)),
            "visibility": round(current.get("visibility", 10000) / 1000),
            "pressure": round(current.get("surface_pressure", 1013)),
            "feelsLike": round(current.get("apparent_temperature", 0)),
            "uvIndex": uv_index,
            "reportedAt": reported_at,
            "localDate": local_date,
            "timezone": tz_name,
            "utcOffsetSeconds": utc_offset,
            "icon": icon,
            "forecast": forecast
        }
        log_activity(
            act_type='weather',
            command=f"Weather check: {place_name}",
            response=f"{weather_desc}, {round(current.get('temperature_2m', 0))}°C, humidity {current.get('relative_humidity_2m', 0)}%",
            source='weather',
        )
        return jsonify(result)
        
    except Exception as e:
        logger.error(f"Weather endpoint error: {e}")
        return jsonify({"error": f"Internal server error: {str(e)}"}), 500

# Health check endpoint
@app.route('/api/health', methods=['GET'])
def health():
    """Health check endpoint"""
    return jsonify({
        "status": "healthy",
        "timestamp": datetime.datetime.now().isoformat(),
        "model": "phi3:mini",
        "version": "production-v3.1",
        "groq_model": GROQ_DEFAULT_MODEL,
        "platform": "linux" if os.name != "nt" else "windows",
    })

# ─────────────────────────────────────────────────────────────────
# FOLDER PERMISSION SYSTEM
# ─────────────────────────────────────────────────────────────────

def load_folder_permissions() -> list:
    """Load user-authorized folder list from disk."""
    try:
        if os.path.exists(FOLDER_PERMISSIONS_FILE):
            with open(FOLDER_PERMISSIONS_FILE, "r", encoding="utf-8") as f:
                data = json.load(f)
                return data.get("folders", [])
    except Exception as e:
        logger.error(f"Error loading folder permissions: {e}")
    return []


def save_folder_permissions(folders: list):
    """Persist the authorized folder list to disk."""
    try:
        with open(FOLDER_PERMISSIONS_FILE, "w", encoding="utf-8") as f:
            json.dump({"folders": folders}, f, indent=2)
    except Exception as e:
        logger.error(f"Error saving folder permissions: {e}")


def is_path_authorized(path: str) -> bool:
    """Return True only if path is inside at least one authorized folder."""
    norm = os.path.normpath(path).lower()
    for folder in load_folder_permissions():
        if norm.startswith(os.path.normpath(folder).lower()):
            return True
    return False


@app.route('/api/folders', methods=['GET'])
def list_folders():
    """Return the list of user-authorized folders."""
    return jsonify({"folders": load_folder_permissions()})


@app.route('/api/folders', methods=['POST'])
def add_folder():
    """Add a folder to the authorized list after validating it exists."""
    data = request.get_json()
    folder_path = (data or {}).get("path", "").strip()
    if not folder_path:
        return jsonify({"error": "No path provided"}), 400
    if not os.path.isdir(folder_path):
        return jsonify({"error": f"Directory not found: {folder_path}"}), 404

    folders = load_folder_permissions()
    norm = os.path.normpath(folder_path)
    if norm not in [os.path.normpath(f) for f in folders]:
        folders.append(norm)
        save_folder_permissions(folders)
        logger.info(f"Authorized folder added: {norm}")
    log_activity(
        act_type='folder',
        command=f"Authorize folder: {norm}",
        response=f"Folder authorized: {norm}",
        source='folder',
    )
    return jsonify({"folders": folders, "message": "Folder authorized"})


@app.route('/api/folders', methods=['DELETE'])
def remove_folder():
    """Remove a folder from the authorized list."""
    data = request.get_json()
    folder_path = (data or {}).get("path", "").strip()
    if not folder_path:
        return jsonify({"error": "No path provided"}), 400

    folders = load_folder_permissions()
    norm = os.path.normpath(folder_path)
    updated = [f for f in folders if os.path.normpath(f) != norm]
    save_folder_permissions(updated)
    log_activity(
        act_type='folder',
        command=f"Revoke folder: {norm}",
        response=f"Folder access revoked: {norm}",
        source='folder',
    )
    return jsonify({"folders": updated, "message": "Folder permission revoked"})


# ─────────────────────────────────────────────────────────────────
# LOCAL FILE SEARCH
# ─────────────────────────────────────────────────────────────────

MEDIA_EXTENSIONS = {
    "music": {".mp3", ".flac", ".wav", ".aac", ".ogg", ".m4a", ".wma"},
    "video": {".mp4", ".mkv", ".avi", ".mov", ".wmv", ".flv", ".webm", ".m4v"},
    "document": {".pdf", ".docx", ".doc", ".xlsx", ".xls", ".txt", ".pptx", ".csv"},
    "image": {".jpg", ".jpeg", ".png", ".gif", ".bmp", ".webp", ".tiff"},
}


def search_local_files(query: str, media_type: str = "all", max_results: int = 20) -> list:
    """
    Search for files matching *query* inside all authorized folders.
    Returns a list of dicts with path, name, size, type, modified_at.
    """
    folders = load_folder_permissions()
    if not folders:
        return []

    query_lower = query.strip().lower()
    results = []

    # Determine which extensions to look for
    if media_type != "all" and media_type in MEDIA_EXTENSIONS:
        target_exts = MEDIA_EXTENSIONS[media_type]
    else:
        target_exts = set()
        for exts in MEDIA_EXTENSIONS.values():
            target_exts.update(exts)

    for folder in folders:
        if not os.path.isdir(folder):
            continue
        for root, _dirs, files in os.walk(folder):
            for fname in files:
                ext = os.path.splitext(fname)[1].lower()
                if ext not in target_exts:
                    continue
                if query_lower and query_lower not in fname.lower():
                    continue
                full_path = os.path.join(root, fname)
                try:
                    stat = os.stat(full_path)
                    # Determine type
                    ftype = "file"
                    for t, exts in MEDIA_EXTENSIONS.items():
                        if ext in exts:
                            ftype = t
                            break
                    results.append({
                        "path": full_path,
                        "name": fname,
                        "size": stat.st_size,
                        "type": ftype,
                        "modified_at": datetime.datetime.fromtimestamp(stat.st_mtime).isoformat()
                    })
                    if len(results) >= max_results:
                        return results
                except OSError:
                    continue
    return results


@app.route('/api/files/search', methods=['GET'])
def file_search_endpoint():
    """
    Search for files inside authorized folders.
    Query params: q (search term), type (music|video|document|image|all)
    """
    query = request.args.get("q", "").strip()
    media_type = request.args.get("type", "all").strip().lower()

    if not query and media_type == "all":
        return jsonify({"error": "Provide q or type parameter"}), 400

    results = search_local_files(query, media_type)
    return jsonify({"results": results, "count": len(results)})


@app.route('/api/files/open', methods=['POST'])
def open_local_file():
    """
    Open a local file with the OS default handler.
    Only files inside authorized folders are allowed.
    """
    data = request.get_json()
    file_path = (data or {}).get("path", "").strip()

    if not file_path:
        return jsonify({"error": "No path provided"}), 400
    if not os.path.exists(file_path):
        return jsonify({"error": "File not found"}), 404
    if not is_path_authorized(file_path):
        logger.warning(f"Unauthorized file open attempt: {file_path}")
        return jsonify({"error": "Access denied: folder not authorized"}), 403

    try:
        if platform.system() == "Windows":
            os.startfile(file_path)
        elif platform.system() == "Darwin":
            subprocess.Popen(["open", file_path])
        else:
            subprocess.Popen(["xdg-open", file_path])
        logger.info(f"Opened file: {file_path}")
        log_activity(act_type='file', command=f"Open file: {os.path.basename(file_path)}", response=f"Opened {os.path.basename(file_path)}", source='file')
        return jsonify({"success": True, "message": f"Opened: {os.path.basename(file_path)}"})
    except Exception as e:
        logger.error(f"Failed to open file {file_path}: {e}")
        return jsonify({"error": str(e)}), 500


# ─────────────────────────────────────────────────────────────────
# APP LAUNCHER  –  Universal Windows Application Launcher
# ─────────────────────────────────────────────────────────────────
#
# Launch priority (find_app_executable):
#   1. Start Menu shortcuts  (.lnk) – exact exe + args, most accurate
#   2. PROTOCOL_APPS         – registered URI handlers (whatsapp:, xbox:, etc.)
#   3. KNOWN_APPS            – curated Win32 exe paths
#   4. WEB_APPS              – website fallback for PWA-only Store apps
#   5. UWP_APPS              – AppUserModelID (last resort, via wt.exe)
#   6. PATH search           – shutil.which
#
# Launch methods (launch_app):
#   exe      – subprocess.Popen directly (DETACHED or wt.exe for console apps)
#   protocol – cmd /c start <uri>:   (always works from background process)
#   web      – wt.exe cmd /c start <url>  (opens browser in interactive session)
#   uwp      – wt.exe PowerShell Start-Process shell:AppsFolder\PFN!App
# ─────────────────────────────────────────────────────────────────

import re as _re
import json as _json

# winreg is Windows-only — guard so the backend starts on Linux (Render)
try:
    import winreg as _winreg
    _WINREG_AVAILABLE = True
except ImportError:
    _winreg = None          # type: ignore[assignment]
    _WINREG_AVAILABLE = False

# ── Start Menu shortcut cache ──────────────────────────────────────────────────
# Populated once per process, refreshed every 10 minutes so app-update changes
# to shortcut targets are picked up without restarting the backend.
_START_MENU_CACHE: dict = {}   # norm_name -> {"path": lnk_path, "target": exe, "args": str}
_START_MENU_LOADED = False
_START_MENU_TS: float = 0.0    # monotonic timestamp of last load
_START_MENU_TTL = 600.0        # seconds (10 min)

_START_MENU_DIRS = [
    os.path.expandvars(r"%APPDATA%\Microsoft\Windows\Start Menu\Programs"),
    r"C:\ProgramData\Microsoft\Windows\Start Menu\Programs",
]

def _load_start_menu(force: bool = False) -> dict:
    """
    Scan Start Menu .lnk files, resolve targets via WScript.Shell COM,
    return a dict keyed by normalised app name.
    Results are cached for the life of the process.
    Windows-only; returns empty dict on other platforms.
    """
    global _START_MENU_CACHE, _START_MENU_LOADED, _START_MENU_TS
    if sys.platform != 'win32':
        return {}
    import time as _t
    now = _t.monotonic()
    if _START_MENU_LOADED and not force and (now - _START_MENU_TS) < _START_MENU_TTL:
        return _START_MENU_CACHE

    cache: dict = {}
    try:
        import win32com.client as _win32
        shell = _win32.Dispatch("WScript.Shell")
    except Exception:
        # pywin32 not available – fall back to basic detection
        _START_MENU_LOADED = True
        _START_MENU_CACHE = cache
        return cache

    # Words in shortcut names that indicate uninstallers / non-launch entries
    _SKIP = {"uninstall", "help", "manual", "readme", "release notes",
              "documentation", "what is new", "about", "faq", "license",
              "repair", "update", "updater", "setup", "install", "configure",
              "reset preferences", "skinned", "manuals", "module docs",
              "command prompt", "native tools", "cross tools",
              "powershell ise", "(x86)", "web site", "website"}

    for base in _START_MENU_DIRS:
        if not os.path.isdir(base):
            continue
        for root, _, files in os.walk(base):
            for fname in files:
                if not fname.lower().endswith(".lnk"):
                    continue
                name = fname[:-4]  # strip .lnk
                name_lower = name.lower().strip()
                # Skip uninstallers and helper shortcuts
                if any(skip in name_lower for skip in _SKIP):
                    continue
                lnk_path = os.path.join(root, fname)
                try:
                    lnk = shell.CreateShortcut(lnk_path)
                    target = (lnk.TargetPath or "").strip()
                    args   = (lnk.Arguments or "").strip()
                except Exception:
                    continue
                if not target:
                    continue
                # Expand any environment variables in the target path
                # (e.g. %ProgramFiles(x86)%\Microsoft\Edge\Application\msedge.exe)
                if "%" in target:
                    target = os.path.expandvars(target)
                # Only keep shortcuts that point to real executables
                if not os.path.isfile(target):
                    # As a last resort, try resolving the exe basename via
                    # the App Paths registry key — handles versioned install
                    # dirs (Chrome, Edge) where the .lnk target changes on
                    # every update and the old path no longer exists.
                    base = os.path.basename(target)
                    if base.lower().endswith(".exe"):
                        resolved = _lookup_app_path(base)
                        if resolved:
                            target = resolved
                        else:
                            continue
                    else:
                        continue

                norm = _normalise(name_lower)
                if norm not in cache:
                    cache[norm] = {
                        "display_name": name,
                        "lnk_path":     lnk_path,
                        "target":       target,
                        "args":         args,
                    }

    _START_MENU_CACHE = cache
    _START_MENU_LOADED = True
    _START_MENU_TS = _t.monotonic()
    return cache


def _normalise(s: str) -> str:
    """Lowercase, strip version numbers, punctuation and whitespace for fuzzy matching."""
    s = s.lower()
    # Strip trailing version strings like "139.0.6053.38", "3.7.7", "11.65.4"
    s = _re.sub(r'\s+\d[\d.]*\s*$', '', s)
    # Strip arch labels
    s = _re.sub(r'\s*(x86_64|x64|x86|64[-\s]bit|32[-\s]bit)\s*', '', s, flags=_re.IGNORECASE)
    # Strip ALL Unicode trademark, registered, copyright and similar symbols
    # (registry entries sometimes encode ™ as a different codepoint)
    s = _re.sub(r'[\u00ae\u00a9\u2122\u2120\u00bd\u00bc\u00be\u00f7\u00d7]', '', s)
    # Strip common noise words
    for noise in (" media player", " community edition", " (user)",
                  "® ", "™ ", "® ", "™", "(r)", "(tm)", "(c)"):
        s = s.replace(noise.lower(), "")
    return _re.sub(r'[\s\-_\.\:]+', '', s).strip()


def _score(q: str, c: str) -> int:
    """Fuzzy relevance score 0–100."""
    if q == c:          return 100
    if c.startswith(q): return 85
    if q.startswith(c): return 80
    if q in c:          return 65
    if c in q:          return 50
    return 0


# ── Static protocol / UWP / web tables ────────────────────────────────────────

# Apps with reliable registered URI protocol handlers.
# cmd /c start <uri>: works from any process context — most reliable method.
PROTOCOL_APPS = {
    "store":          "ms-windows-store:",
    "camera":         "microsoft.windows.camera:",
    "clock":          "ms-clock:",
    "whatsapp":       "whatsapp:",
    "xbox":           "xbox:",
    "photos":         "ms-photos:",
    "spotify":        "spotify:",
    "netflix":        "netflix:",
    "linkedin":       "linkedin:",
    "primevideo":     "web+primevideo:",
    "dolbyaccess":    "dl-dolbyaccess:",
    "telegram":       "tg:",
}

# Win32 exe paths curated for apps that may NOT have Start Menu shortcuts
# (system tools, hidden apps, apps installed without shortcuts)
KNOWN_APPS = {
    # Steam must resolve to the real steam.exe. The search endpoint adds
    # installed Store apps to UWP_APPS by display name ("ms teams"), and the
    # fuzzy UWP matcher then matches "steam" as a substring of "msteams",
    # hijacking the launch to the Teams AppUserModelID. The exact-match
    # KNOWN_APPS lookup runs before every fuzzy table, so it wins.
    "steam":  [r"C:\Program Files (x86)\Steam\steam.exe",
               r"C:\Program Files\Steam\steam.exe"],
    "cmd":        [r"C:\Windows\System32\cmd.exe"],
    "calc":       [r"C:\Windows\System32\calc.exe"],
    "notepad":    [r"C:\Windows\System32\notepad.exe"],
    "explorer":   [r"C:\Windows\explorer.exe"],
    "mspaint":    [r"C:\Windows\System32\mspaint.exe"],
    "wordpad":    [r"C:\Program Files\Windows NT\Accessories\wordpad.exe"],
    "snippingtool":[r"C:\Windows\System32\SnippingTool.exe"],
    "taskmgr":    [r"C:\Windows\System32\Taskmgr.exe"],
    "regedit":    [r"C:\Windows\regedit.exe"],
    "control":    [r"C:\Windows\System32\control.exe"],
}

# Apps whose only reliable launch from a background process is opening their website.
# (PWA Store wrappers with no registered URI protocol and no accessible Win32 exe.)
WEB_APPS = {
    "instagram":      "https://www.instagram.com",
    "twitter":        "https://twitter.com",
    "facebook":       "https://www.facebook.com",
    "youtube":        "https://www.youtube.com",
    "gmail":          "https://mail.google.com",
    "googledrive":    "https://drive.google.com",
    "googledocs":     "https://docs.google.com",
    "googlesheets":   "https://sheets.google.com",
    "googleslides":   "https://slides.google.com",
    "googlemeet":     "https://meet.google.com",
    "googlecalendar": "https://calendar.google.com",
    "googlemaps":     "https://maps.google.com",
    "reddit":         "https://www.reddit.com",
    "pinterest":      "https://www.pinterest.com",
    "snapchat":       "https://www.snapchat.com",
    "tiktok":         "https://www.tiktok.com",
    "threads":        "https://www.threads.net",
    "notion":         "https://www.notion.so",
    "figma":          "https://www.figma.com",
    "canva":          "https://www.canva.com",
    "trello":         "https://trello.com",
    "soundcloud":     "https://soundcloud.com",
    "twitch":         "https://www.twitch.tv",
    "hotstar":        "https://www.hotstar.com",
    "jiocinema":      "https://www.jiocinema.com",
    "amazonmusic":    "https://music.amazon.com",
    "chatgpt":        "https://chat.openai.com",
    "gemini":         "https://gemini.google.com",
    "perplexity":     "https://www.perplexity.ai",
}

# UWP/Store apps launched via wt.exe → PowerShell Start-Process shell:AppsFolder\PFN!App.
# Only used when no protocol or exe is available.
UWP_APPS = {
    "photos":          "Microsoft.Windows.Photos_8wekyb3d8bbwe!App",
    "camera":          "Microsoft.WindowsCamera_8wekyb3d8bbwe!App",
    "clock":           "Microsoft.WindowsAlarms_8wekyb3d8bbwe!App",
    "store":           "Microsoft.WindowsStore_8wekyb3d8bbwe!App",
    "xbox":            "Microsoft.GamingApp_8wekyb3d8bbwe!Microsoft.Xbox.App",
    "whatsapp":        "5319275A.WhatsAppDesktop_cv1g1gvanyjgm!App",
    "netflix":         "4DF9E0F8.Netflix_mcm4njqhnhss8!App",
    "twitter":         "9E2F88E3.TWITTER_wgeqdkkx372wm!App",
    "instagram":       "Facebook.InstagramBeta_8xx8rvfyw5nnt!App",
    "linkedin":        "7EE7776C.LinkedInforWindows_w1wdnht996qgy!App",
    "primevideo":      "AmazonVideo.PrimeVideo_pwbj9vvecjh7j!App",
    "dolbyaccess":     "DolbyLaboratories.DolbyAccess_rz1tebttyb220!App",
    "spotify":         "SpotifyAB.SpotifyMusic_zpdnekdrzrea0!App",
    "telegram":        "TelegramMessengerLLP.TelegramDesktop_t4vj0pshhgkwm!App",
    "clipchamp":       "Clipchamp.Clipchamp_yxz26nhyzhsrt!App",
    "paint":           "Microsoft.Paint_8wekyb3d8bbwe!App",
    "stickynotes":     "Microsoft.MicrosoftStickyNotes_8wekyb3d8bbwe!App",
    "snip":            "Microsoft.ScreenSketch_8wekyb3d8bbwe!App",
    "todos":           "Microsoft.Todos_8wekyb3d8bbwe!App",
    "calendar":        "Microsoft.WindowsCalendar_8wekyb3d8bbwe!App",
    "mail":            "microsoft.windowscommunicationsapps_8wekyb3d8bbwe!microsoft.windowslive.mail",
    "settings":        "windows.immersivecontrolpanel_cw5n1h2txyewy!microsoft.windows.immersivecontrolpanel",
    "solitaire":       "Microsoft.MicrosoftSolitaireCollection_8wekyb3d8bbwe!App",
    "maps":            "Microsoft.WindowsMaps_8wekyb3d8bbwe!App",
    "soundrecorder":   "Microsoft.WindowsSoundRecorder_8wekyb3d8bbwe!App",
    # ASUS utilities
    "armourycrate":    "B9ECED6F.ArmouryCrate_qmba6cd70vzyy!App",
    "armourycratese":  "B9ECED6F.ArmouryCrateSE_qmba6cd70vzyy!App",
}

# Dynamically discovered Store apps (from Get-AppxPackage, added by
# /api/apps/search). Kept separate from UWP_APPS so their display names
# never enter the fuzzy substring matcher (e.g. "ms teams" must not match
# "steam"). Looked up by exact normalised key only.
_DYNAMIC_UWP: dict = {}

# Dynamically discovered protocol-launch apps (e.g. Steam games with
# steam://rungameid/... AppIDs from Get-StartApps). Populated by /api/apps/search.
# Exact normalised key only — no fuzzy matching.
_DYNAMIC_PROTOCOL: dict = {}

# Official download catalogue for uninstalled apps
APP_CATALOGUE = {
    # key: (display_name, publisher, description, official_url, installer_type, store_id)
    "discord":      ("Discord",             "Discord Inc.",         "Voice, video and text chat",            "https://discord.com/download",                            "exe",   None),
    "zoom":         ("Zoom",                "Zoom Video Comms.",    "Video conferencing",                    "https://zoom.us/download",                                "exe",   None),
    "whatsapp":     ("WhatsApp",            "Meta Platforms",       "Messaging and calls",                   "https://www.whatsapp.com/download",                       "store", "9NKSQGP7F2NH"),
    "steam":        ("Steam",               "Valve Corporation",    "PC gaming platform",                    "https://store.steampowered.com/about/",                   "exe",   None),
    "epic":         ("Epic Games Launcher", "Epic Games",           "Game launcher and store",               "https://store.epicgames.com/en-US/download",              "exe",   None),
    "ea":           ("EA app",              "Electronic Arts",      "EA games platform",                     "https://www.ea.com/ea-app",                               "exe",   None),
    "xbox":         ("Xbox",                "Microsoft",            "Xbox games and Game Pass",              "https://www.xbox.com/en-US/apps/xbox-app-for-pc",         "store", "9MV0B5HZVK9Z"),
    "vscode":       ("Visual Studio Code",  "Microsoft",            "Free source code editor",               "https://code.visualstudio.com/download",                  "exe",   None),
    "pycharm":      ("PyCharm",             "JetBrains",            "Python IDE",                            "https://www.jetbrains.com/pycharm/download/",             "exe",   None),
    "vlc":          ("VLC Media Player",    "VideoLAN",             "Free media player",                     "https://www.videolan.org/vlc/",                           "exe",   None),
    "audacity":     ("Audacity",            "Audacity Team",        "Free audio editor",                     "https://www.audacityteam.org/download/",                  "exe",   None),
    "spotify":      ("Spotify",             "Spotify AB",           "Music streaming",                       "https://www.spotify.com/download/windows/",               "exe",   None),
    "davinci":      ("DaVinci Resolve",     "Blackmagic Design",    "Professional video editor (free tier)", "https://www.blackmagicdesign.com/products/davinciresolve", "exe",   None),
    "chrome":       ("Google Chrome",       "Google LLC",           "Web browser",                           "https://www.google.com/chrome/",                          "exe",   None),
    "edge":         ("Microsoft Edge",      "Microsoft",            "Web browser",                           "https://www.microsoft.com/en-us/edge/download",           "exe",   None),
    "firefox":      ("Mozilla Firefox",     "Mozilla Foundation",   "Web browser",                           "https://www.mozilla.org/en-US/firefox/new/",              "exe",   None),
    "brave":        ("Brave Browser",       "Brave Software",       "Privacy-focused browser",               "https://brave.com/download/",                             "exe",   None),
    "opera":        ("Opera",               "Opera Software",       "Web browser",                           "https://www.opera.com/download",                          "exe",   None),
    "7zip":         ("7-Zip",               "Igor Pavlov",          "Free file archiver",                    "https://www.7-zip.org/download.html",                     "exe",   None),
    "winrar":       ("WinRAR",              "RARLAB",               "File archiver (trialware)",              "https://www.rarlab.com/download.htm",                     "exe",   None),
    "obs":          ("OBS Studio",          "OBS Project",          "Free streaming and recording",          "https://obsproject.com/download",                         "exe",   None),
    "gimp":         ("GIMP",                "GNOME Project",        "Free image editor",                     "https://www.gimp.org/downloads/",                         "exe",   None),
    "inkscape":     ("Inkscape",            "Inkscape Project",     "Free vector graphics editor",           "https://inkscape.org/release/",                           "exe",   None),
    "krita":        ("Krita",               "KDE e.V.",             "Free digital painting",                 "https://krita.org/en/download/krita-desktop/",            "exe",   None),
    "libreoffice":  ("LibreOffice",         "The Document Found.",  "Free office suite",                     "https://www.libreoffice.org/download/libreoffice/",        "exe",   None),
    "git":          ("Git",                 "Software Freedom Con", "Version control",                       "https://git-scm.com/download/win",                        "exe",   None),
    "github":       ("GitHub Desktop",      "GitHub Inc.",          "GitHub GUI client",                     "https://desktop.github.com/",                             "exe",   None),
    "postman":      ("Postman",             "Postman Inc.",         "API development environment",           "https://www.postman.com/downloads/",                      "exe",   None),
    "docker":       ("Docker Desktop",      "Docker Inc.",          "Container platform",                    "https://www.docker.com/products/docker-desktop/",         "exe",   None),
    "nodejs":       ("Node.js",             "OpenJS Foundation",    "JavaScript runtime",                    "https://nodejs.org/en/download/",                         "exe",   None),
    "python":       ("Python",              "Python Software Found","Python interpreter",                    "https://www.python.org/downloads/windows/",               "exe",   None),
    "slack":        ("Slack",               "Salesforce",           "Team messaging",                        "https://slack.com/downloads/windows",                     "exe",   None),
    "telegram":     ("Telegram Desktop",    "Telegram FZ-LLC",      "Private messaging app",                 "https://desktop.telegram.org/",                           "exe",   None),
    "signal":       ("Signal",              "Signal Messenger LLC", "Private messaging",                     "https://signal.org/download/windows/",                    "exe",   None),
    "skype":        ("Skype",               "Microsoft",            "Video calls and messaging",             "https://www.skype.com/en/get-skype/",                     "exe",   None),
    "teams":        ("Microsoft Teams",     "Microsoft",            "Team collaboration",                    "https://www.microsoft.com/en-us/microsoft-teams/download-app","exe",None),
    "onedrive":     ("OneDrive",            "Microsoft",            "Cloud storage",                         "https://www.microsoft.com/en-us/microsoft-365/onedrive/download","exe",None),
    "dropbox":      ("Dropbox",             "Dropbox Inc.",         "Cloud storage",                         "https://www.dropbox.com/install",                         "exe",   None),
    "ubisoft":      ("Ubisoft Connect",     "Ubisoft",              "Game launcher for Ubisoft titles",      "https://www.ubisoft.com/en-us/ubisoft-connect",           "exe",   None),
    "riotclient":   ("Riot Client",         "Riot Games",           "Launcher for Valorant, LoL and more",   "https://www.riotgames.com/en",                            "exe",   None),
    "valorant":     ("VALORANT",            "Riot Games",           "Tactical FPS game",                     "https://playvalorant.com/en-us/",                         "exe",   None),
    "voicemod":     ("Voicemod",            "Voicemod",             "Real-time voice changer",               "https://www.voicemod.net/download/",                      "exe",   None),
    "lghub":        ("Logitech G HUB",      "Logitech",             "Gaming peripheral software",            "https://www.logitechg.com/en-us/innovation/g-hub.html",   "exe",   None),
    "windscribe":   ("Windscribe",          "Windscribe Limited",   "VPN client (free tier available)",      "https://windscribe.com/download",                         "exe",   None),
    "mongodb":      ("MongoDB Compass",     "MongoDB Inc.",         "MongoDB GUI",                           "https://www.mongodb.com/try/download/compass",            "exe",   None),
    "overwolf":     ("Overwolf",            "Overwolf Ltd.",        "In-game apps platform",                 "https://www.overwolf.com/",                               "exe",   None),
    "adobeacrobat": ("Adobe Acrobat",       "Adobe Inc.",           "PDF viewer and editor",                 "https://get.adobe.com/reader/",                           "exe",   None),
    "nvidiaapp":    ("NVIDIA App",          "NVIDIA Corporation",   "NVIDIA drivers and overlay",            "https://www.nvidia.com/en-us/software/nvidia-app/",       "exe",   None),
    "hwinfo":       ("HWiNFO",              "REALiX",               "Hardware information",                  "https://www.hwinfo.com/download/",                        "exe",   None),
    "rufus":        ("Rufus",               "Pete Batard",          "Bootable USB creator",                  "https://rufus.ie/en/",                                    "exe",   None),
    "handbrake":    ("HandBrake",           "HandBrake Team",       "Free video transcoder",                 "https://handbrake.fr/downloads.php",                      "exe",   None),
    "photos":       ("Microsoft Photos",    "Microsoft",            "Photo and video viewer",                "https://apps.microsoft.com/detail/9WZDNCRFJBH4",          "store", "9WZDNCRFJBH4"),
    "camera":       ("Windows Camera",      "Microsoft",            "Camera app",                            "https://apps.microsoft.com/detail/9WZDNCRFJBBG",          "store", "9WZDNCRFJBBG"),
    "clock":        ("Windows Clock",       "Microsoft",            "Clock, alarms and timers",              "https://apps.microsoft.com/detail/9WZDNCRFJ3PR",          "store", "9WZDNCRFJ3PR"),
    "store":        ("Microsoft Store",     "Microsoft",            "Windows app store",                     "https://apps.microsoft.com",                              "store", None),
    "netflix":      ("Netflix",             "Netflix, Inc.",        "Video streaming",                       "https://apps.microsoft.com/detail/9WBLDY5T0B1H",          "store", "9WBLDY5T0B1H"),
    "instagram":    ("Instagram",           "Meta Platforms",       "Photo and video sharing",               "https://apps.microsoft.com/detail/9NBLGGH5L9XT",          "store", "9NBLGGH5L9XT"),
    "twitter":      ("Twitter / X",         "X Corp.",              "Social media",                          "https://apps.microsoft.com/detail/9WZDNCRFJ140",          "store", "9WZDNCRFJ140"),
    "linkedin":     ("LinkedIn",            "Microsoft",            "Professional networking",               "https://apps.microsoft.com/detail/9WZDNCRFJ4Q7",          "store", "9WZDNCRFJ4Q7"),
    "primevideo":   ("Prime Video",         "Amazon",               "Video streaming",                       "https://apps.microsoft.com/detail/9P6RC76MSMMJ",          "store", "9P6RC76MSMMJ"),
    "dolbyaccess":  ("Dolby Access",        "Dolby Laboratories",   "Dolby Atmos spatial audio",             "https://apps.microsoft.com/detail/9N0866FS04W8",          "store", "9N0866FS04W8"),
    "paint":        ("Microsoft Paint",     "Microsoft",            "Classic image editor",                  "https://apps.microsoft.com/detail/9PCFS5B6T72H",          "store", "9PCFS5B6T72H"),
    "stickynotes":  ("Sticky Notes",        "Microsoft",            "Quick note-taking",                     "https://apps.microsoft.com/detail/9NBLGGH4QGHW",          "store", "9NBLGGH4QGHW"),
    "todos":        ("Microsoft To Do",     "Microsoft",            "Task and to-do list",                   "https://apps.microsoft.com/detail/9NBLGGH5R558",          "store", "9NBLGGH5R558"),
    "ollama":       ("Ollama",              "Ollama",               "Run large language models locally",     "https://ollama.com/download",                             "exe",   None),
    "windsurf":     ("Windsurf",            "Codeium",              "AI-powered code editor",                "https://codeium.com/windsurf/download",                   "exe",   None),
    "cursor":       ("Cursor",              "Anysphere",            "AI-powered code editor",                "https://www.cursor.com/",                                 "exe",   None),
    "virtualdj":    ("VirtualDJ",           "Atomix Productions",   "DJ software",                          "https://www.virtualdj.com/download/",                     "exe",   None),
    "utorrent":     ("µTorrent",            "BitTorrent Inc.",      "Torrent client",                        "https://www.utorrent.com/downloads/win",                  "exe",   None),
}


# ── Registry win32 app scanner ────────────────────────────────────────────────

def _get_installed_win32_apps() -> list:
    """Return list of dicts {name, name_lower, location, launch_exe} for all Win32 installed apps."""
    if not _WINREG_AVAILABLE:
        return []   # not on Windows (e.g. Linux/Render)
    apps, seen = [], set()
    hives = [
        (_winreg.HKEY_LOCAL_MACHINE, r"SOFTWARE\Microsoft\Windows\CurrentVersion\Uninstall"),
        (_winreg.HKEY_LOCAL_MACHINE, r"SOFTWARE\WOW6432Node\Microsoft\Windows\CurrentVersion\Uninstall"),
        (_winreg.HKEY_CURRENT_USER,  r"SOFTWARE\Microsoft\Windows\CurrentVersion\Uninstall"),
    ]
    for hive, subkey in hives:
        try:
            with _winreg.OpenKey(hive, subkey) as root:
                for i in range(_winreg.QueryInfoKey(root)[0]):
                    try:
                        with _winreg.OpenKey(root, _winreg.EnumKey(root, i)) as k:
                            try:
                                name, _ = _winreg.QueryValueEx(k, "DisplayName")
                                if not name or not name.strip():
                                    continue
                                loc = ""
                                try: loc, _ = _winreg.QueryValueEx(k, "InstallLocation")
                                except FileNotFoundError: pass
                                icon = ""
                                try: icon, _ = _winreg.QueryValueEx(k, "DisplayIcon")
                                except FileNotFoundError: pass
                                key = name.lower().strip()
                                # Resolve a real launchable exe for this entry
                                launch_exe = ""
                                for cand in (icon or "",):
                                    cand = cand.split(",")[0].strip().strip('"')
                                    if cand.lower().endswith(".exe") and os.path.isfile(cand):
                                        launch_exe = cand
                                        break
                                if not launch_exe and loc:
                                    base = os.path.basename((icon or "").split(",")[0])
                                    guess = os.path.join(loc, base) if base else ""
                                    if guess and guess.lower().endswith(".exe") and os.path.isfile(guess):
                                        launch_exe = guess
                                # For games / apps with InstallLocation but no usable DisplayIcon,
                                # scan the install dir for a plausible main exe.
                                # Heuristic: pick the largest .exe that is NOT an uninstaller/helper.
                                # Also checks one level of subdirectories (e.g. app\CPL\app.exe).
                                _EXE_SKIP_WORDS = {
                                    "uninstall", "uninst", "setup", "install", "helper",
                                    "updater", "update", "crashreport", "crash_report",
                                    "cefprocess", "cef_process", "redist", "vcredist",
                                    "dotnet", "directx", "cleanup", "launcher_service",
                                }
                                if not launch_exe and loc and os.path.isdir(loc):
                                    best_size, best_exe = 0, ""
                                    try:
                                        # Walk top-level dir and one level of subdirs
                                        candidates = []
                                        for fn in os.listdir(loc):
                                            full = os.path.join(loc, fn)
                                            if fn.lower().endswith(".exe") and os.path.isfile(full):
                                                candidates.append(full)
                                            elif os.path.isdir(full):
                                                try:
                                                    for fn2 in os.listdir(full):
                                                        if fn2.lower().endswith(".exe"):
                                                            candidates.append(os.path.join(full, fn2))
                                                except OSError:
                                                    pass
                                        for full in candidates:
                                            fn_low = os.path.basename(full).lower()
                                            if any(w in fn_low for w in _EXE_SKIP_WORDS):
                                                continue
                                            if not os.path.isfile(full):
                                                continue
                                            try:
                                                sz = os.path.getsize(full)
                                            except OSError:
                                                continue
                                            if sz > best_size:
                                                best_size, best_exe = sz, full
                                    except OSError:
                                        pass
                                    if best_exe:
                                        launch_exe = best_exe
                                if key not in seen:
                                    seen.add(key)
                                    apps.append({
                                        "name":       name.strip(),
                                        "name_lower": key,
                                        "location":   loc.strip() if loc else "",
                                        "launch_exe": launch_exe,
                                    })
                                elif launch_exe:
                                    # A later hive has a better (resolved) exe for
                                    # the same app name — upgrade the existing entry.
                                    for existing in apps:
                                        if existing["name_lower"] == key and not existing["launch_exe"]:
                                            existing["launch_exe"] = launch_exe
                                            if loc:
                                                existing["location"] = loc.strip()
                                            break
                            except FileNotFoundError:
                                pass
                    except OSError:
                        pass
        except OSError:
            pass
    return apps


# Cache of registry-uninstall apps, norm name -> launch exe
_REGISTRY_APP_CACHE: dict = {}
_REGISTRY_APP_CACHE_LOADED = False
_REGISTRY_APP_CACHE_TS: float = 0.0
_REGISTRY_APP_CACHE_TTL = 600.0  # 10 minutes

def _load_registry_apps() -> dict:
    """Build norm-name -> exe map from uninstall registry keys (cached, TTL 10 min)."""
    global _REGISTRY_APP_CACHE, _REGISTRY_APP_CACHE_LOADED, _REGISTRY_APP_CACHE_TS
    import time as _t
    now = _t.monotonic()
    if _REGISTRY_APP_CACHE_LOADED and (now - _REGISTRY_APP_CACHE_TS) < _REGISTRY_APP_CACHE_TTL:
        return _REGISTRY_APP_CACHE
    cache = {}
    for app in _get_installed_win32_apps():
        if app["launch_exe"]:
            cache[_normalise(app["name"])] = app["launch_exe"]
    _REGISTRY_APP_CACHE = cache
    _REGISTRY_APP_CACHE_LOADED = True
    _REGISTRY_APP_CACHE_TS = now
    return cache


def _lookup_app_path(exe_name: str) -> str:
    """
    Resolve an executable through the registry App Paths key, e.g.
    'vlc' -> HKLM\\...\\App Paths\\vlc.exe -> full path.
    Returns '' when not registered.
    """
    if not exe_name:
        return ""
    if not _WINREG_AVAILABLE:
        return ""   # not on Windows (e.g. Linux/Render)
    if not exe_name.lower().endswith(".exe"):
        exe_name += ".exe"
    for hive, sub in (
        (_winreg.HKEY_LOCAL_MACHINE, r"SOFTWARE\Microsoft\Windows\CurrentVersion\App Paths"),
        (_winreg.HKEY_LOCAL_MACHINE, r"SOFTWARE\WOW6432Node\Microsoft\Windows\CurrentVersion\App Paths"),
        (_winreg.HKEY_CURRENT_USER,  r"SOFTWARE\Microsoft\Windows\CurrentVersion\App Paths"),
    ):
        try:
            with _winreg.OpenKey(hive, sub + "\\" + exe_name) as k:
                try:
                    path, _ = _winreg.QueryValueEx(k, "")
                except FileNotFoundError:
                    path = ""
                if path:
                    path = path.strip().strip('"')
                    if os.path.isfile(path):
                        return path
        except OSError:
            continue
    return ""


# Words that mark non-launchable entries returned by Get-StartApps
_START_APPS_SKIP = ("uninstall", "un install", "support center", "reset preferences",
                    "skinned", "safe mode", "documentation", "readme", "website",
                    "web site", "what's new", "release notes", "troubleshoot")


def _get_installed_uwp_apps() -> list:
    """
    Enumerate Start-Apps entries (Win32 + UWP) with their REAL launch IDs via
    Get-StartApps. UWP entries get their true AppUserModelID (PFN!AppId),
    fixing the old broken 'PFN!App' guess. Returns list of dicts:
    {name, name_lower, launch_id, is_uwp}.
    """
    try:
        result = subprocess.run(
            ["powershell", "-NonInteractive", "-Command",
             "Get-StartApps | Select-Object Name, AppID | ConvertTo-Json -Compress"],
            capture_output=True, text=True, timeout=25
        )
        if result.returncode != 0 or not result.stdout.strip():
            return []
        raw = _json.loads(result.stdout.strip())
        if isinstance(raw, dict):
            raw = [raw]
        apps = []
        for pkg in raw:
            n   = (pkg.get("Name") or "").strip()
            aid = (pkg.get("AppID") or "").strip()
            if not n or not aid:
                continue
            nl = n.lower()
            if any(skip in nl for skip in _START_APPS_SKIP):
                continue
            is_uwp = ("!" in aid) and ("_" in aid)
            # Steam games expose their launch URI as the AppID in Get-StartApps.
            # Treat these as protocol launches rather than UWP.
            if aid.startswith("steam://"):
                apps.append({"name": n, "name_lower": nl, "launch_id": aid, "is_uwp": False, "is_protocol": True})
                continue
            # Microsoft.AutoGenerated.{...} IDs are shortcut-only placeholders;
            # they don't work with shell:AppsFolder and must be skipped so the
            # caller falls back to the registry exe / Start Menu shortcut.
            if aid.startswith("Microsoft.AutoGenerated."):
                continue
            # Win32 GUID entries like {6D809377-...}\VideoLAN\VLC\vlc.exe
            # are resolved through App Paths / registry instead.
            if not is_uwp and not aid.startswith("http"):
                # extract exe basename, resolved later via _lookup_app_path
                base = aid.split("\\")[-1]
                apps.append({
                    "name": n, "name_lower": nl,
                    "launch_id": base if base.lower().endswith(".exe") else aid,
                    "is_uwp": False, "is_protocol": False,
                })
            elif is_uwp:
                apps.append({"name": n, "name_lower": nl, "launch_id": aid, "is_uwp": True, "is_protocol": False})
        return apps
    except Exception:
        return []


def _scan_steam_library() -> dict:
    """
    Scan Steam's appmanifest_*.acf files across all library folders and return
    a dict of {normalised_game_name: "steam://rungameid/<appid>"}.
    Read-only; never launches anything.
    """
    import glob as _glob
    import re as _re2

    games: dict = {}

    # Collect all Steam library root paths
    steam_roots = []
    default_steam = r"C:\Program Files (x86)\Steam"
    if os.path.isdir(default_steam):
        steam_roots.append(default_steam)
    # Common alternate install locations
    for alt in [r"D:\Steam", r"E:\Steam", r"D:\SteamLibrary", r"E:\SteamLibrary",
                r"F:\Steam", r"F:\SteamLibrary"]:
        if os.path.isdir(alt) and alt not in steam_roots:
            steam_roots.append(alt)
    # Also read libraryfolders.vdf to find non-default library paths
    for root in list(steam_roots):
        vdf = os.path.join(root, "steamapps", "libraryfolders.vdf")
        if not os.path.isfile(vdf):
            continue
        try:
            with open(vdf, encoding='utf-8', errors='replace') as f:
                content = f.read()
            for m in _re2.finditer(r'"path"\s+"([^"]+)"', content):
                p = m.group(1).replace('\\\\', '\\')
                if os.path.isdir(p) and p not in steam_roots:
                    steam_roots.append(p)
        except Exception:
            pass

    for root in steam_roots:
        apps_dir = os.path.join(root, "steamapps")
        if not os.path.isdir(apps_dir):
            continue
        for acf_path in _glob.glob(os.path.join(apps_dir, "appmanifest_*.acf")):
            try:
                with open(acf_path, encoding='utf-8', errors='replace') as f:
                    content = f.read()
                app_id_m = _re2.search(r'"appid"\s+"(\d+)"', content)
                name_m   = _re2.search(r'"name"\s+"([^"]+)"', content)
                if app_id_m and name_m:
                    app_id = app_id_m.group(1)
                    name   = name_m.group(1).strip()
                    norm   = _normalise(name)
                    if norm:
                        uri = f"steam://rungameid/{app_id}"
                        games[norm] = uri
                        # Also store under name_lower for display-name lookups
                        games[name.lower().strip()] = uri
                        # For titles with subtitles ("METAL GEAR SOLID V: THE PHANTOM PAIN"),
                        # also store under just the part before the colon/dash so that
                        # a user searching the short title still finds the game.
                        for sep in (":", " - ", " – "):
                            if sep in name:
                                short = _normalise(name.split(sep)[0].strip())
                                if short and short != norm:
                                    games[short] = uri
                                break
            except Exception:
                pass

    return games


def _populate_dynamic_tables():
    """
    Eagerly populate _DYNAMIC_PROTOCOL and _DYNAMIC_UWP from:
    1. Get-StartApps (UWP Store apps + Steam games listed there)
    2. Steam appmanifest ACF files (games not listed in Get-StartApps)
    Called once in a background thread at startup. Windows-only.
    """
    if sys.platform != 'win32':
        return
    try:
        for app in _get_installed_uwp_apps():
            if app.get("is_protocol"):
                _DYNAMIC_PROTOCOL[app["name_lower"]] = app["launch_id"]
            elif app["is_uwp"]:
                dyn_key = app["name_lower"]
                if _normalise(dyn_key) not in [_normalise(k) for k in UWP_APPS]:
                    _DYNAMIC_UWP[dyn_key] = app["launch_id"]
    except Exception:
        pass

    # Steam library scan — covers games not listed in Get-StartApps
    try:
        for norm, uri in _scan_steam_library().items():
            if norm not in _DYNAMIC_PROTOCOL:
                _DYNAMIC_PROTOCOL[norm] = uri
    except Exception:
        pass


# Friendly keys used by the dashboard grid that don't match the installed
# shortcut / catalogue names. Expanded before any fuzzy matching runs.
APP_ALIASES = {
    # Map grid short-keys to the normalised form that matches Start Menu / App Paths
    "vscode":           "visualstudiocode",    # Start Menu: "Visual Studio Code"
    "davinci":          "davinciresolve",       # Start Menu: "DaVinci Resolve"
    # Search results pass the display name; map it back to the real key so
    # find_app_executable hits the exact KNOWN_APPS entry for cmd.exe.
    "commandprompt":    "cmd",
    "prompt":           "cmd",
    "terminal":         "cmd",
    # Browsers — grid sends short keys; map to the name Chrome/Edge/etc.
    # register in App Paths so _lookup_app_path can resolve them.
    "chrome":           "googlechrome",
    "googlechrome":     "googlechrome",
    "google chrome":    "googlechrome",
    "firefox":          "firefox",
    "mozillafirefox":   "firefox",
    "mozilla firefox":  "firefox",
    "brave":            "brave",
    "bravebrowser":     "brave",
    "brave browser":    "brave",
    "opera":            "opera",
    "edge":             "microsoftedge",
    "microsoftedge":    "microsoftedge",
    "microsoft edge":   "microsoftedge",
    # Store / UWP friendly names
    "msstore":          "store",
    "windowsstore":     "store",
    "microsoftstore":   "store",
    "microsoft store":  "store",
    # Other common short names
    "wordpad":          "wordpad",
    "paint":            "mspaint",
    "snip":             "snippingtool",
    "snipping":         "snippingtool",
    "snippingtool":     "snippingtool",
    "snip&sketch":      "snip",
    "snipping tool":    "snippingtool",
    "taskmgr":          "taskmgr",
    "taskmanager":      "taskmgr",
    "task manager":     "taskmgr",
    "epicgames":        "epic",
    "epicgameslauncher":"epic",
    "epic games":       "epic",
    "epic games launcher": "epic",
    # Teams
    "teams":              "msteams",
    "microsoft teams":    "msteams",
    "microsoftteams":     "msteams",
    # Other full display names returned by search
    "vlc media player": "vlc",
    "discord":          "discord",
    "zoom":             "zoom",
    "spotify":          "spotify",
    "obs studio":       "obs",
    "git":              "git",
    "github desktop":   "github",
    "visual studio code": "visualstudiocode",
    "davinci resolve":  "davinciresolve",   # exact Start Menu key
    # ASUS
    "armourycrate":     "armourycrate",
    "armoury crate":    "armourycrate",
    "armourycratese":   "armourycratese",
    "armoury crate se": "armourycratese",
}

# ── Core lookup ───────────────────────────────────────────────────────────────

def find_app_executable(app_name: str):
    """
    Find the best launch target for app_name.
    Returns (target, kind) where kind is 'exe', 'protocol', 'web', or 'uwp'.
    Returns (None, None) if not found.
    """
    name_lower = app_name.lower().strip()
    norm       = _normalise(name_lower)

    # 0. Expand friendly grid keys (e.g. "vscode" -> "visual studio code",
    #    "chrome" -> "googlechrome")
    if norm in APP_ALIASES:
        name_lower = APP_ALIASES[norm]
        norm       = _normalise(name_lower)

    # 0b. Exact system tools win over fuzzy Start-Menu matches, so that
    # "cmd" resolves to cmd.exe and not e.g. "Git CMD".
    if norm in KNOWN_APPS:
        for p in KNOWN_APPS[norm]:
            if os.path.isfile(p):
                return p, "exe", ""

    # 0c. Protocol apps — check BEFORE Start Menu so "store", "camera" etc.
    #     launch instantly via their URI handler rather than hunting an exe.
    if norm in PROTOCOL_APPS:
        return PROTOCOL_APPS[norm], "protocol", ""

    # 0d. Static UWP apps (Armoury Crate, Photos, etc.) — check BEFORE registry
    #     so the real UWP/Store entry wins over any background-service exe that
    #     shares a similar registry name.
    if norm in UWP_APPS:
        return UWP_APPS[norm], "uwp", ""

    # 1. Start Menu shortcuts — most accurate, includes exact exe + args
    sm = _load_start_menu()
    best_sm_score = 0
    best_sm_key   = None
    for key in sm:
        s = _score(norm, key)
        if s > best_sm_score:
            best_sm_score = s
            best_sm_key   = key
    if best_sm_score >= 65 and best_sm_key:
        entry = sm[best_sm_key]
        return entry["target"], "exe", entry["args"]

    # 1b. Registry App Paths — browsers (Chrome, Edge, Firefox, Brave, Opera)
    #     and many other apps register their exe here; works across updates
    #     because the registry key is updated by the app's own updater.
    #     Try both the raw name and a set of well-known exe basenames.
    _EXE_CANDIDATES = {
        "googlechrome":  ["chrome.exe"],
        "microsoftedge": ["msedge.exe"],
        "firefox":       ["firefox.exe"],
        "brave":         ["brave.exe"],
        "opera":         ["opera.exe", "launcher.exe"],
        "steam":         ["steam.exe"],
        "discord":       ["discord.exe", "update.exe"],
        "zoom":          ["zoom.exe"],
        "slack":         ["slack.exe"],
        "spotify":       ["spotify.exe"],
        "vlc":           ["vlc.exe"],
        "vscode":        ["code.exe"],
        "visualstudiocode": ["code.exe"],
        "git":           ["git.exe"],
        "github":        ["githubdesktop.exe"],
        "pycharm":       ["pycharm64.exe", "pycharm.exe"],
        "epic":          ["epicgameslauncher.exe"],
        "epicgames":     ["epicgameslauncher.exe"],
        "teams":         ["teams.exe", "ms-teams.exe"],
        "msteams":       ["teams.exe", "ms-teams.exe"],
        "onedrive":      ["onedrive.exe"],
        "skype":         ["skype.exe"],
        "whatsapp":      ["whatsapp.exe"],
        "telegram":      ["telegram.exe"],
        "signal":        ["signal.exe"],
        "postman":       ["postman.exe"],
        "docker":        ["docker desktop.exe", "docker.exe"],
        "obs":           ["obs64.exe", "obs.exe"],
        "gimp":          ["gimp-2.10.exe", "gimp.exe"],
        "krita":         ["krita.exe"],
        "inkscape":      ["inkscape.exe"],
        "audacity":      ["audacity.exe"],
        "davinciresolve":["resolve.exe"],
        "vlcmediaplayer":["vlc.exe"],
        "7zip":          ["7zfm.exe", "7z.exe"],
        "winrar":        ["winrar.exe"],
        "ea":            ["eadesktop.exe", "eaapp.exe"],
        "eaapp":         ["eadesktop.exe"],
        "valorant":      ["valorant.exe"],
        "libreoffice":   ["soffice.exe"],
    }
    for exe_name in _EXE_CANDIDATES.get(norm, [app_name]):
        ap = _lookup_app_path(exe_name)
        if ap:
            return ap, "exe", ""

    # 1c. Registry App Paths with just the raw name passed in
    ap = _lookup_app_path(app_name)
    if ap:
        return ap, "exe", ""

    # 1d. Registry uninstall keys (DisplayIcon / InstallLocation based)
    reg = _load_registry_apps()
    if norm in reg:
        return reg[norm], "exe", ""
    for key, exe in reg.items():
        if _score(norm, key) >= 85:
            return exe, "exe", ""

    # 2. Protocol apps — fuzzy substring fallback
    for key, uri in PROTOCOL_APPS.items():
        if _score(norm, _normalise(key)) >= 65:
            return uri, "protocol", ""

    # 3. Known Win32 exe paths
    if norm in KNOWN_APPS:
        for p in KNOWN_APPS[norm]:
            if os.path.isfile(p):
                return p, "exe", ""
    for key, paths in KNOWN_APPS.items():
        if key == norm:
            continue
        if _score(norm, _normalise(key)) >= 65:
            for p in paths:
                if os.path.isfile(p):
                    return p, "exe", ""

    # 4. PATH search — catches anything in the system/user PATH
    found = shutil.which(app_name)
    if not found:
        # Try common exe basenames derived from the app name
        for exe_name in _EXE_CANDIDATES.get(norm, []):
            found = shutil.which(exe_name.replace(".exe", ""))
            if found:
                break
    if found:
        return found, "exe", ""

    # 5. Web apps (PWA fallback)
    if norm in WEB_APPS:
        return WEB_APPS[norm], "web", ""
    for key, url in WEB_APPS.items():
        if _score(norm, _normalise(key)) >= 65:
            return url, "web", ""

    # 6. UWP via AppUserModelID (shell:AppsFolder)
    if norm in UWP_APPS:
        return UWP_APPS[norm], "uwp", ""
    for key, pfn in UWP_APPS.items():
        if _score(norm, _normalise(key)) >= 65:
            return pfn, "uwp", ""
    # Dynamically discovered Store apps: exact key match only (no fuzzy
    # substring matching — that is what let "steam" match "ms teams").
    for key, pfn in _DYNAMIC_UWP.items():
        if _normalise(key) == norm:
            return pfn, "uwp", ""

    # Dynamically discovered protocol-launch apps (e.g. Steam games).
    for key, uri in _DYNAMIC_PROTOCOL.items():
        if _normalise(key) == norm:
            return uri, "protocol", ""
    # Fuzzy fallback for protocol entries (prefix / substring match at score ≥ 80)
    best_proto_score, best_proto_uri = 0, None
    for key, uri in _DYNAMIC_PROTOCOL.items():
        s = _score(norm, _normalise(key))
        if s > best_proto_score:
            best_proto_score, best_proto_uri = s, uri
    if best_proto_score >= 80 and best_proto_uri:
        return best_proto_uri, "protocol", ""

    return None, None, ""


# ── Launch guards (duplicate / storm prevention) ─────────────────────────────
_LAUNCH_STATE_LOCK = threading.Lock()
_LAUNCH_INFLIGHT: set = set()     # target keys with a launch in progress
_RECENT_LAUNCH:   dict = {}       # target key -> monotonic ts of last launch
_RUNNING_CACHE:   dict = {}       # exe basename -> (ts, running)

_LAUNCH_DEDUPE_WINDOW = 5.0       # seconds: same target won't re-launch within this window
_RUNNING_CACHE_TTL    = 10.0      # seconds: tasklist result cache


def _try_begin_launch(key: str) -> bool:
    """Reserve a launch slot. False when already launching or recently launched."""
    now = _time.monotonic()
    with _LAUNCH_STATE_LOCK:
        if key in _LAUNCH_INFLIGHT:
            return False
        ts = _RECENT_LAUNCH.get(key)
        if ts is not None and now - ts < _LAUNCH_DEDUPE_WINDOW:
            return False
        _LAUNCH_INFLIGHT.add(key)
        _RECENT_LAUNCH[key] = now
        return True


def _end_launch(key: str):
    with _LAUNCH_STATE_LOCK:
        _LAUNCH_INFLIGHT.discard(key)


def _is_process_running(exe_path: str) -> bool:
    """
    True when a process of this image is running WITH a visible top-level
    window. Only works on Windows; returns False on other platforms.
    Cached 10s per executable basename.
    """
    if sys.platform != 'win32':
        return False
    base = os.path.basename(exe_path)
    if not base:
        return False
    now = _time.monotonic()
    ts, running = _RUNNING_CACHE.get(base, (0.0, False))
    if now - ts < _RUNNING_CACHE_TTL:
        return running
    running = False
    try:
        r = subprocess.run(["tasklist", "/FI", f"IMAGENAME eq {base}",
                            "/FO", "CSV", "/NH"],
                           capture_output=True, text=True, timeout=10)
        pids = set()
        for line in (r.stdout or "").splitlines():
            line = line.strip()
            if not line.startswith('"'):
                continue
            parts = [p.strip('"') for p in line.split('","')]
            # CSV columns: "Image Name","PID","Session Name","Session#","Mem Usage"
            if len(parts) > 1 and parts[1].isdigit():
                pids.add(int(parts[1]))
        if pids:
            running = _any_pid_has_visible_window(pids)
    except Exception:
        running = False
    _RUNNING_CACHE[base] = (now, running)
    return running


def _any_pid_has_visible_window(pids: set) -> bool:
    """True when any of the given process ids owns a visible top-level window.
    Windows-only; always returns False on other platforms."""
    if sys.platform != 'win32':
        return False
    import ctypes
    from ctypes import wintypes
    user32 = ctypes.windll.user32
    state = {"hit": False}

    @ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)
    def _cb(hwnd, _lparam):
        if user32.IsWindowVisible(hwnd):
            pid = wintypes.DWORD()
            user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
            if pid.value in pids:
                state["hit"] = True
                return False
        return True

    try:
        user32.EnumWindows(_cb, 0)
    except Exception:
        return False
    return state["hit"]


# ── Launch endpoint ───────────────────────────────────────────────────────────

@app.route('/api/apps/launch', methods=['POST'])
def launch_app():
    """
    Launch an application by name or explicit path.
    Body: {"name": "discord"} or {"path": "C:\\...\\discord.exe"}
    Returns success only after the OS process was confirmed to start.
    Never opens File Explorer or the installation folder.
    """
    # App launching is Windows-only — return a clear message on Linux/Render
    if sys.platform != 'win32':
        return jsonify({"error": "App launching is only available on Windows"}), 501

    data         = request.get_json() or {}
    app_name     = data.get("name", "").strip()
    explicit_path = data.get("path", "").strip()
    extra_args   = data.get("args", [])

    CONSOLE_APPS = {"cmd", "powershell", "pwsh", "wsl"}

    def _ok(result: dict):
        label = app_name or explicit_path
        log_activity(
            act_type='app',
            command=f"Launch app: {label}",
            response=f"Launched {result.get('launched', label)} ({result.get('kind', 'exe')})",
            source='app',
        )
        return jsonify(result)

    try:
        # ── Explicit path ─────────────────────────────────────────────────
        if explicit_path:
            if not os.path.isfile(explicit_path):
                return jsonify({"error": f"Executable not found: {explicit_path}"}), 404
            wt = shutil.which("wt.exe")
            if wt and explicit_path.lower().endswith("cmd.exe"):
                proc = subprocess.Popen([wt, explicit_path] + extra_args,
                                        creationflags=subprocess.DETACHED_PROCESS,
                                        stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            else:
                proc = subprocess.Popen([explicit_path] + extra_args,
                                        creationflags=subprocess.DETACHED_PROCESS,
                                        stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            if proc.pid:
                return _ok({"success": True, "launched": explicit_path, "kind": "exe", "pid": proc.pid})
            return jsonify({"error": "Process did not start"}), 500

        if not app_name:
            return jsonify({"error": "Provide name or path"}), 400

        target, kind, lnk_args = find_app_executable(app_name)

        # Duplicate-launch guard: skip when this target is already launching
        # or was launched seconds ago.
        launch_key = f"{kind or 'none'}:{target or app_name}"
        if not _try_begin_launch(launch_key):
            return _ok({"success": True, "launched": app_name,
                        "kind": kind or "unknown", "already_running": True,
                        "note": "Launch skipped: already launching or recently launched"})

        # ── Protocol ──────────────────────────────────────────────────────
        if kind == "protocol":
            proc = subprocess.Popen(
                ["cmd.exe", "/c", "start", "", target],
                creationflags=subprocess.DETACHED_PROCESS,
                stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
            )
            proc.wait(timeout=5)
            _end_launch(launch_key)
            return _ok({"success": True, "launched": app_name, "kind": "protocol", "uri": target})

        # ── Web (PWA / browser fallback) ──────────────────────────────────
        if kind == "web":
            wt = shutil.which("wt.exe")
            cmd = [wt, "cmd.exe", "/c", "start", target] if wt else \
                  ["cmd.exe", "/c", "start", "", target]
            proc = subprocess.Popen(cmd, creationflags=subprocess.DETACHED_PROCESS,
                                    stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            proc.wait(timeout=8)
            _end_launch(launch_key)
            return _ok({"success": True, "launched": app_name, "kind": "web", "url": target})

        # ── UWP / Store app via shell:AppsFolder (real AppUserModelID) ─────
        if kind == "uwp":
            try:
                # shell:AppsFolder\<AUMID> launches the app itself —
                # never a folder, no visible terminal window.
                os.startfile(f"shell:AppsFolder\\{target}")
            except Exception as e:
                _end_launch(launch_key)
                return jsonify({"error": f"Failed to launch Store app: {e}"}), 500
            _end_launch(launch_key)
            return _ok({"success": True, "launched": app_name, "kind": "uwp", "uwp_id": target})

        # ── Win32 EXE ─────────────────────────────────────────────────────
        if kind == "exe":
            name_key   = app_name.lower().strip()
            # Console detection by requested name OR resolved exe, so
            # aliases like "command prompt" (-> cmd.exe) still take the
            # terminal route.
            is_console = (name_key in CONSOLE_APPS or
                          os.path.basename(target).lower() in
                          {"cmd.exe", "powershell.exe", "pwsh.exe", "wsl.exe"})

            # Consoles and File Explorer are multi-instance by design: opening
            # a second Command Prompt must never be blocked because a
            # windowless cmd.exe (e.g. the frontend's `next start` shell) or
            # the always-running explorer.exe shell is present. The 20s
            # dedupe window above already prevents accidental double-clicks.
            _MULTI_INSTANCE = CONSOLE_APPS | {"explorer", "notepad", "calculator", "calc"}

            # Same app already running (with a visible window)?
            # Don't spawn a second instance.
            if name_key not in _MULTI_INSTANCE and _is_process_running(target):
                _end_launch(launch_key)
                return _ok({"success": True, "launched": target, "kind": "exe",
                             "already_running": True, "pid": None,
                             "note": f"{os.path.basename(target)} is already running"})

            # Build argument list: lnk_args (from shortcut) + explicit extra_args
            all_args = []
            if lnk_args:
                import shlex as _shlex
                try:    all_args = _shlex.split(lnk_args)
                except: all_args = lnk_args.split()
            all_args += extra_args

            if is_console:
                wt = shutil.which("wt.exe")
                if wt:
                    proc = subprocess.Popen([wt, target] + all_args,
                                            creationflags=subprocess.DETACHED_PROCESS,
                                            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
                else:
                    import ctypes
                    ret = ctypes.windll.shell32.ShellExecuteW(None, "open", target, lnk_args or None, None, 1)
                    if ret <= 32:
                        _end_launch(launch_key)
                        return jsonify({"error": f"Failed to open console app (code {ret})"}), 500
                    _end_launch(launch_key)
                    return _ok({"success": True, "launched": target, "kind": "exe", "method": "ShellExecute"})
                if proc.pid:
                    _end_launch(launch_key)
                    return _ok({"success": True, "launched": target, "kind": "exe", "method": "wt"})
                _end_launch(launch_key)
                return jsonify({"error": "Process did not start"}), 500
            else:
                # Launch from the exe's own directory: several apps (notably
                # steam.exe, which must find steamui.dll next to itself)
                # fail to start when spawned from an unrelated cwd.
                try:
                    target_dir = os.path.dirname(target)
                    proc = subprocess.Popen(
                        [target] + all_args,
                        creationflags=subprocess.DETACHED_PROCESS,
                        cwd=target_dir if os.path.isdir(target_dir) else None,
                        stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                    )
                except Exception as e:
                    _end_launch(launch_key)
                    return jsonify({"error": f"Failed to start {target}: {e}"}), 500
                _end_launch(launch_key)
                if proc.pid:
                    # Verify the process actually stays alive: launchers that
                    # die instantly (missing DLL, bad cwd) must not be
                    # reported as success.
                    _time.sleep(1.5)
                    rc = proc.poll()
                    if rc is not None and rc != 0:
                        return jsonify({"error": f"{os.path.basename(target)} exited immediately (code {rc})"}), 500
                    return _ok({"success": True, "launched": target, "kind": "exe",
                                "pid": proc.pid, "exit_code": rc})
                return jsonify({"error": "Process did not start"}), 500

        # ── Not found ─────────────────────────────────────────────────────
        _end_launch(launch_key)
        return jsonify({
            "error":      f"Application '{app_name}' not found on this system",
            "suggestion": "Search for it to find the official download link."
        }), 404

    except subprocess.TimeoutExpired:
        return _ok({"success": True, "launched": app_name, "kind": "protocol"})
    except Exception as e:
        logger.error(f"App launch error for '{app_name}': {e}")
        return jsonify({"error": str(e)}), 500


@app.route('/api/apps/discover', methods=['POST'])
def discover_app():
    if sys.platform != 'win32':
        return jsonify({"found": False, "kind": None, "path": None}), 200
    data     = request.get_json() or {}
    app_name = data.get("name", "").strip()
    if not app_name:
        return jsonify({"error": "Provide name"}), 400
    target, kind, _ = find_app_executable(app_name)
    if kind:
        return jsonify({"found": True, "kind": kind, "path": target})
    return jsonify({"found": False, "kind": None, "path": None})


# ─────────────────────────────────────────────────────────────────
# APP SEARCH  (installed + uninstalled with official download info)
# ─────────────────────────────────────────────────────────────────

def _search_catalogue(query: str) -> list:
    q = _normalise(query)
    results = []
    for key, entry in APP_CATALOGUE.items():
        name_norm = _normalise(entry[0])
        key_norm  = _normalise(key)
        score = max(_score(q, name_norm), _score(q, key_norm))
        if score > 0:
            results.append((score, key, entry))
    results.sort(key=lambda x: -x[0])
    seen, deduped = set(), []
    for score, key, entry in results:
        if key not in seen:
            seen.add(key)
            deduped.append((score, key, entry))
    return deduped


@app.route('/api/apps/search', methods=['POST'])
def search_app():
    """
    Search for an application:
    - Scans Start Menu shortcuts (most reliable installed-app detection)
    - Scans Win32 registry installed apps
    - Scans UWP/Store installed packages via Get-AppxPackage
    - Falls back to APP_CATALOGUE for uninstalled apps with download links
    Returns installed apps first, uninstalled apps second.
    On non-Windows platforms only the APP_CATALOGUE (uninstalled entries) is searched.
    """
    data  = request.get_json() or {}
    query = data.get("query", "").strip()
    if not query:
        return jsonify({"error": "Provide query"}), 400

    # On Linux/Render: skip all Windows-specific scanning, return catalogue only
    if sys.platform != 'win32':
        results = []
        for _sc, key, entry in _search_catalogue(query):
            name, publisher, description, official_url, installer_type, store_id = entry
            results.append({
                "key": key, "name": name, "publisher": publisher,
                "description": description, "official_url": official_url,
                "installer_type": installer_type, "store_id": store_id,
                "installed": False, "launch_key": None, "launch_method": None,
            })
        return jsonify({"results": results, "query": query})

    q_norm    = _normalise(query)
    results   = []
    seen_norm = set()

    # ── 1. Start Menu shortcuts ───────────────────────────────────────────
    sm = _load_start_menu()  # cached after first call
    for key, entry in sm.items():
        score = _score(q_norm, key)
        if score == 0:
            continue
        if key in seen_norm:
            continue
        seen_norm.add(key)

        # Catalogue enrichment
        cat = _search_catalogue(entry["display_name"])
        ce  = cat[0][2] if cat else None

        # launch_key = display_name lowercase so find_app_executable can match
        # it back via the Start Menu cache when the frontend calls /api/apps/launch
        launch_key = entry["display_name"].lower()

        results.append({
            "_score":        score,
            "key":           launch_key,
            "name":          entry["display_name"],
            "publisher":     ce[1] if ce else "Installed",
            "description":   ce[2] if ce else "Installed on this system",
            "official_url":  ce[3] if ce else None,
            "installer_type": ce[4] if ce else "exe",
            "store_id":      ce[5] if ce else None,
            "installed":     True,
            "launch_key":    launch_key,
            "launch_method": "start_menu",
        })

    # ── 2. Win32 registry scan ────────────────────────────────────────────
    for app in _get_installed_win32_apps():
        norm = _normalise(app["name"])
        score = _score(q_norm, norm)
        if score == 0:
            continue
        if norm in seen_norm:
            continue
        seen_norm.add(norm)

        # Always set launch_key to the display name (lowercase).
        # find_app_executable resolves it at launch time via Start Menu or static tables.
        launch_key = app["name_lower"]

        cat = _search_catalogue(app["name"])
        ce  = cat[0][2] if cat else None

        results.append({
            "_score":        score,
            "key":           launch_key,
            "name":          app["name"],
            "publisher":     ce[1] if ce else "Unknown",
            "description":   ce[2] if ce else "Installed on this system",
            "official_url":  ce[3] if ce else None,
            "installer_type": ce[4] if ce else "exe",
            "store_id":      ce[5] if ce else None,
            "installed":     True,
            "launch_key":    launch_key,
            "launch_method": "exe",
        })

    # ── 3. UWP / Store package scan (real AppUserModelIDs) ────────────────
    for app in _get_installed_uwp_apps():
        norm = _normalise(app["name"])
        score = _score(q_norm, norm)
        if score == 0:
            continue
        if norm in seen_norm:
            continue

        # Steam game (or similar): AppID is a protocol URI like steam://rungameid/...
        if app.get("is_protocol"):
            seen_norm.add(norm)
            cat = _search_catalogue(app["name"])
            ce  = cat[0][2] if cat else None
            # Register as a dynamic protocol so find_app_executable can launch it
            _DYNAMIC_PROTOCOL[app["name_lower"]] = app["launch_id"]
            results.append({
                "_score":        score,
                "key":           app["name_lower"],
                "name":          app["name"],
                "publisher":     ce[1] if ce else "Installed",
                "description":   ce[2] if ce else "Installed on this system",
                "official_url":  ce[3] if ce else None,
                "installer_type": ce[4] if ce else "exe",
                "store_id":      ce[5] if ce else None,
                "installed":     True,
                "launch_key":    app["name_lower"],
                "launch_method": "protocol",
            })
            continue

        # Win32 entries from Get-StartApps: launch via their exe,
        # resolved through App Paths / Start Menu / registry.
        if not app["is_uwp"]:
            target, kind, _ = find_app_executable(app["launch_id"].replace(".exe", ""))
            if kind == "exe":
                seen_norm.add(norm)
                cat = _search_catalogue(app["name"])
                ce  = cat[0][2] if cat else None
                results.append({
                    "_score":        score,
                    "key":           app["name_lower"],
                    "name":          app["name"],
                    "publisher":     ce[1] if ce else "Installed",
                    "description":   ce[2] if ce else "Installed on this system",
                    "official_url":  ce[3] if ce else None,
                    "installer_type": ce[4] if ce else "exe",
                    "store_id":      ce[5] if ce else None,
                    "installed":     True,
                    "launch_key":    app["launch_id"].replace(".exe", ""),
                    "launch_method": "exe",
                })
            continue

        seen_norm.add(norm)
        # Prefer static launch key (protocol / web) over dynamic UWP
        target, kind, _ = find_app_executable(app["name_lower"])
        if kind in ("protocol", "web"):
            dyn_key = _normalise(app["name_lower"])
        else:
            dyn_key = app["name_lower"]
            # Register the REAL AppUserModelID (from Get-StartApps), not a
            # guessed 'PFN!App'. Launched via shell:AppsFolder\<AUMID>.
            if _normalise(dyn_key) not in [_normalise(k) for k in UWP_APPS]:
                _DYNAMIC_UWP[dyn_key] = app["launch_id"]

        cat = _search_catalogue(app["name"])
        ce  = cat[0][2] if cat else None

        results.append({
            "_score":        score,
            "key":           dyn_key,
            "name":          app["name"],
            "publisher":     ce[1] if ce else "Microsoft Store",
            "description":   ce[2] if ce else "Installed from the Microsoft Store",
            "official_url":  ce[3] if ce else None,
            "installer_type": "store",
            "store_id":      ce[5] if ce else None,
            "installed":     True,
            "launch_key":    dyn_key,
            "launch_method": kind or "uwp",
        })

    # ── 4. Steam library scan ─────────────────────────────────────────────
    # Covers installed Steam games that have no Start Menu shortcut and are
    # not listed in Get-StartApps (e.g. Subnautica, Metal Gear Solid V).
    for steam_norm, steam_uri in _scan_steam_library().items():
        score = _score(q_norm, _normalise(steam_norm))
        if score == 0:
            continue
        norm_key = _normalise(steam_norm)
        if norm_key in seen_norm:
            continue
        seen_norm.add(norm_key)
        # Register in _DYNAMIC_PROTOCOL so the launch endpoint can use it
        _DYNAMIC_PROTOCOL[steam_norm] = steam_uri
        # Derive a readable display name from the dict key
        display_name = steam_norm.strip().title() if steam_norm == steam_norm.lower() else steam_norm.strip()
        results.append({
            "_score":        score,
            "key":           steam_norm,
            "name":          display_name,
            "publisher":     "Steam",
            "description":   "Installed Steam game",
            "official_url":  None,
            "installer_type": "exe",
            "store_id":      None,
            "installed":     True,
            "launch_key":    steam_norm,
            "launch_method": "protocol",
        })

    # ── 5. Uninstalled catalogue entries ──────────────────────────────────
    for _sc, key, entry in _search_catalogue(query):
        name, publisher, description, official_url, installer_type, store_id = entry
        norm = _normalise(name)
        if norm in seen_norm:
            continue
        # Verify it's actually not installed
        t, k, _ = find_app_executable(key)
        if k is not None:
            seen_norm.add(norm)
            continue
        seen_norm.add(norm)
        results.append({
            "_score":        _sc,
            "key":           key,
            "name":          name,
            "publisher":     publisher,
            "description":   description,
            "official_url":  official_url,
            "installer_type": installer_type,
            "store_id":      store_id,
            "installed":     False,
            "launch_key":    None,
            "launch_method": None,
        })

    # Sort: installed first, then by score desc, deduplicate by normalised name
    results.sort(key=lambda r: (0 if r["installed"] else 1, -r["_score"]))
    for r in results:
        r.pop("_score", None)

    return jsonify({"results": results, "query": query})


# FILE CONTENT EXTRACTION  (TXT, PDF, DOCX, XLSX)
# ─────────────────────────────────────────────────────────────────

def extract_file_content(file_path: str, mime_type: str) -> dict:
    """
    Extract text content from a supported file.
    Returns {"text": "...", "metadata": {...}, "error": None}.
    """
    result = {"text": "", "metadata": {}, "error": None}
    try:
        if mime_type == "text/plain":
            with open(file_path, "r", encoding="utf-8", errors="ignore") as f:
                result["text"] = f.read()
            result["metadata"]["lines"] = result["text"].count("\n") + 1

        elif mime_type == "application/pdf":
            try:
                import PyPDF2
                with open(file_path, "rb") as f:
                    reader = PyPDF2.PdfReader(f)
                    pages = []
                    for page in reader.pages:
                        t = page.extract_text()
                        if t:
                            pages.append(t.strip())
                    result["text"] = "\n\n".join(pages)
                    result["metadata"]["pages"] = len(reader.pages)
            except ImportError:
                result["error"] = "PyPDF2 not installed (pip install PyPDF2)"

        elif mime_type in (
            "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
            "application/msword",
        ):
            try:
                from docx import Document
                doc = Document(file_path)
                paragraphs = [p.text for p in doc.paragraphs if p.text.strip()]
                result["text"] = "\n".join(paragraphs)
                result["metadata"]["paragraphs"] = len(paragraphs)
            except ImportError:
                result["error"] = "python-docx not installed (pip install python-docx)"

        elif mime_type in (
            "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            "application/vnd.ms-excel",
        ):
            try:
                import openpyxl
                wb = openpyxl.load_workbook(file_path, read_only=True, data_only=True)
                rows_text = []
                for ws in wb.worksheets:
                    rows_text.append(f"Sheet: {ws.title}")
                    for row in ws.iter_rows(values_only=True):
                        vals = [str(c) if c is not None else "" for c in row]
                        rows_text.append("\t".join(vals))
                result["text"] = "\n".join(rows_text)
                result["metadata"]["sheets"] = len(wb.worksheets)
            except ImportError:
                result["error"] = "openpyxl not installed (pip install openpyxl)"

        else:
            result["error"] = f"Unsupported MIME type: {mime_type}"

    except Exception as e:
        result["error"] = str(e)

    return result


def summarize_with_ollama(content: str, filename: str) -> str:
    """Ask LLM to summarize extracted file content. Uses Ollama locally, Groq on cloud."""
    truncated = content[:4000] if len(content) > 4000 else content
    prompt = (
        f"Summarize the following content from '{filename}'. "
        f"Provide: 1) A brief overview (2-3 sentences). "
        f"2) Key points (bullet list, max 5). "
        f"3) Important information or data found.\n\n"
        f"Content:\n{truncated}"
    )
    messages = [{"role": "user", "content": prompt}]
    result = call_llm_sync(messages)
    if result:
        return result
    return f"Could not summarize '{filename}' — AI backend unavailable."
    return ""


@app.route('/api/files/scan', methods=['POST'])
def scan_file_endpoint():
    """
    Extract and summarize uploaded file content.
    Accepts multipart/form-data with 'file' field.
    Returns extracted text + AI summary.
    """
    if "file" not in request.files:
        return jsonify({"error": "No file uploaded"}), 400

    uploaded = request.files["file"]
    if not uploaded.filename:
        return jsonify({"error": "Empty filename"}), 400

    # Save to a temp location
    import tempfile
    suffix = os.path.splitext(uploaded.filename)[1]
    with tempfile.NamedTemporaryFile(delete=False, suffix=suffix) as tmp:
        uploaded.save(tmp.name)
        tmp_path = tmp.name

    try:
        mime_type = uploaded.content_type or mimetypes.guess_type(uploaded.filename)[0] or ""
        extraction = extract_file_content(tmp_path, mime_type)

        if extraction["error"]:
            return jsonify({"error": extraction["error"]}), 422

        text = extraction["text"]
        if not text.strip():
            return jsonify({"error": "No readable text found in file"}), 422

        # Generate AI summary
        summary = summarize_with_ollama(text, uploaded.filename)

        result = {
            "filename": uploaded.filename,
            "mime_type": mime_type,
            "char_count": len(text),
            "word_count": len(text.split()),
            "metadata": extraction["metadata"],
            "extracted_text": text[:8000],   # cap for transfer
            "summary": summary
        }
        log_activity(
            act_type='file',
            command=f"File scan: {uploaded.filename}",
            response=summary[:300] if summary else f"Extracted {len(text.split())} words from {uploaded.filename}",
            source='file',
        )
        return jsonify(result)
    finally:
        try:
            os.unlink(tmp_path)
        except OSError:
            pass


# ─────────────────────────────────────────────────────────────────
# NEWS API
# ─────────────────────────────────────────────────────────────────

@app.route('/api/news', methods=['GET'])
def get_news():
    """
    Fetch real-time news from NewsAPI.
    Query params:
      q       - search query (optional, defaults to top headlines)
      category - business | entertainment | general | health | science | sports | technology
      page    - page number (default 1)
    """
    query = request.args.get("q", "").strip()
    category = request.args.get("category", "general").strip().lower()
    page = request.args.get("page", 1, type=int)

    if not NEWS_API_KEY:
        return jsonify({"error": "NEWS_API_KEY not configured in backend .env"}), 500

    try:
        if query:
            # Use 'everything' endpoint for free-text search
            url = "https://newsapi.org/v2/everything"
            params = {
                "apiKey": NEWS_API_KEY,
                "q": query,
                "language": "en",
                "sortBy": "publishedAt",
                "pageSize": 15,
                "page": page,
            }
        else:
            # Use 'top-headlines' for category browsing
            url = "https://newsapi.org/v2/top-headlines"
            params = {
                "apiKey": NEWS_API_KEY,
                "category": category,
                "language": "en",
                "pageSize": 15,
                "page": page,
            }

        resp = requests.get(url, params=params, timeout=10)
        resp.raise_for_status()
        data = resp.json()

        articles_raw = data.get("articles", [])
        articles = []
        for i, art in enumerate(articles_raw):
            if not art.get("title") or art.get("title") == "[Removed]":
                continue
            published = art.get("publishedAt", "")
            try:
                dt = datetime.datetime.fromisoformat(published.replace("Z", "+00:00"))
                pub_str = dt.strftime("%b %d, %Y %H:%M UTC")
            except Exception:
                pub_str = published

            # Estimate read time: ~200 wpm
            desc = art.get("description") or ""
            content = art.get("content") or desc
            words = len((desc + " " + content).split())
            read_time = max(1, round(words / 200))

            articles.append({
                "id": str(i + 1),
                "title": art.get("title", "No title"),
                "description": art.get("description") or art.get("content") or "No description available.",
                "source": (art.get("source") or {}).get("name", "Unknown"),
                "publishedAt": pub_str,
                "url": art.get("url", "#"),
                "urlToImage": art.get("urlToImage"),
                "category": category,
                "readTime": read_time,
                "bookmarked": False,
            })

        label = query if query else f"{category} news"
        log_activity(
            act_type='news',
            command=f"News: {label}",
            response=f"Fetched {len(articles)} articles ({label})",
            source='news',
        )
        return jsonify({
            "articles": articles,
            "total": data.get("totalResults", len(articles)),
            "query": query or category,
        })

    except requests.exceptions.HTTPError as e:
        logger.error(f"NewsAPI HTTP error: {e}")
        return jsonify({"error": f"NewsAPI error: {e.response.status_code} — {e.response.text[:200]}"}), 502
    except Exception as e:
        logger.error(f"News endpoint error: {e}")
        return jsonify({"error": str(e)}), 500


# ─────────────────────────────────────────────────────────────────
# YOUTUBE SEARCH
# ─────────────────────────────────────────────────────────────────

@app.route('/api/youtube/search', methods=['GET'])
def youtube_search():
    """
    Search YouTube for videos using Data API v3.
    Query params: q (required), max_results (default 8)
    Returns list of {videoId, title, channel, thumbnail, publishedAt, duration_approx}.
    """
    query = request.args.get("q", "").strip()
    max_results = request.args.get("max_results", 8, type=int)

    if not query:
        return jsonify({"error": "Query parameter 'q' is required"}), 400

    if not YOUTUBE_API_KEY:
        return jsonify({"error": "YOUTUBE_API_KEY not configured in backend .env"}), 500

    try:
        search_url = "https://www.googleapis.com/youtube/v3/search"
        params = {
            "part": "snippet",
            "q": query,
            "type": "video",
            "maxResults": min(max_results, 20),
            "key": YOUTUBE_API_KEY,
            "relevanceLanguage": "en",
            "safeSearch": "moderate",
        }
        resp = requests.get(search_url, params=params, timeout=10)
        resp.raise_for_status()
        data = resp.json()

        videos = []
        for item in data.get("items", []):
            snippet = item.get("snippet", {})
            video_id = item.get("id", {}).get("videoId", "")
            if not video_id:
                continue
            published = snippet.get("publishedAt", "")
            try:
                dt = datetime.datetime.fromisoformat(published.replace("Z", "+00:00"))
                pub_str = dt.strftime("%b %d, %Y")
            except Exception:
                pub_str = published

            videos.append({
                "videoId": video_id,
                "title": snippet.get("title", "No title"),
                "channel": snippet.get("channelTitle", "Unknown"),
                "description": (snippet.get("description") or "")[:200],
                "thumbnail": (snippet.get("thumbnails", {}).get("medium") or {}).get("url", ""),
                "publishedAt": pub_str,
                "watchUrl": f"https://www.youtube.com/watch?v={video_id}",
                "embedUrl": f"https://www.youtube-nocookie.com/embed/{video_id}?autoplay=1&rel=0",
            })

        log_activity(
            act_type='media',
            command=f"YouTube search: {query}",
            response=f"Found {len(videos)} videos for \"{query}\"",
            source='youtube',
        )
        return jsonify({"videos": videos, "query": query})

    except requests.exceptions.HTTPError as e:
        logger.error(f"YouTube API error: {e}")
        return jsonify({"error": f"YouTube API error: {e.response.status_code}"}), 502
    except Exception as e:
        logger.error(f"YouTube search error: {e}")
        return jsonify({"error": str(e)}), 500


# ─────────────────────────────────────────────────────────────────
# Initialize memory with system prompt on startup
# ─────────────────────────────────────────────────────────────────

def initialize_memory():
    """Initialize memory with system prompt"""
    memory = load_memory()
    if not memory["messages"] or memory["messages"][0].get("role") != "system":
        memory["messages"].insert(0, {"role": "system", "content": SYSTEM_PROMPT})
        save_memory(memory)
        logger.info("Memory initialized with system prompt")

# ═══════════════════════════════════════════════════════════════
# FEATURE 1: REAL-TIME DATE & TIME  (IST / Asia/Kolkata)
# ═══════════════════════════════════════════════════════════════

@app.route('/api/datetime', methods=['GET'])
def get_datetime():
    """
    Return current real system time in IST (Asia/Kolkata) and UTC.
    The frontend should call this for any time/date display so it
    never uses stale JS Date() or hardcoded values.
    """
    try:
        import pytz
        ist_tz  = pytz.timezone("Asia/Kolkata")
        utc_tz  = pytz.utc
        now_utc = datetime.datetime.now(utc_tz)
        now_ist = now_utc.astimezone(ist_tz)
        return jsonify({
            "ist": {
                "datetime":  now_ist.strftime("%Y-%m-%d %H:%M:%S"),
                "date":      now_ist.strftime("%A, %B %d, %Y"),
                "time":      now_ist.strftime("%I:%M:%S %p"),
                "time24":    now_ist.strftime("%H:%M:%S"),
                "timezone":  "Asia/Kolkata (IST, UTC+5:30)",
                "iso":       now_ist.isoformat(),
            },
            "utc": {
                "datetime":  now_utc.strftime("%Y-%m-%d %H:%M:%S"),
                "iso":       now_utc.isoformat(),
            },
            "ts_unix": int(now_utc.timestamp()),
        })
    except Exception as e:
        # Fallback without pytz
        now = datetime.datetime.utcnow()
        ist = now + datetime.timedelta(hours=5, minutes=30)
        return jsonify({
            "ist": {
                "datetime":  ist.strftime("%Y-%m-%d %H:%M:%S"),
                "date":      ist.strftime("%A, %B %d, %Y"),
                "time":      ist.strftime("%I:%M:%S %p"),
                "time24":    ist.strftime("%H:%M:%S"),
                "timezone":  "Asia/Kolkata (IST, UTC+5:30)",
                "iso":       ist.isoformat(),
            },
            "utc": {
                "datetime":  now.strftime("%Y-%m-%d %H:%M:%S"),
                "iso":       now.isoformat(),
            },
            "ts_unix": int((now - datetime.datetime(1970,1,1)).total_seconds()),
        })


# ── Settings routes ─────────────────────────────────────────────
@app.route('/api/settings', methods=['GET'])
def api_get_settings():
    """Return settings for the current user."""
    return jsonify({"settings": get_settings(get_user_id())})


@app.route('/api/settings', methods=['PUT'])
def api_put_settings():
    """Save settings for the current user."""
    data = request.get_json() or {}
    incoming = data.get("settings", {})
    if not isinstance(incoming, dict):
        return jsonify({"error": "settings must be an object"}), 400
    merged = {**get_settings(get_user_id()), **incoming}
    save_settings(get_user_id(), merged)
    return jsonify({"ok": True})


@app.route('/api/settings/defaults', methods=['GET'])
def api_settings_defaults():
    """Return the default settings schema."""
    return jsonify({"defaults": DEFAULT_SETTINGS})


# ═══════════════════════════════════════════════════════════════
# FEATURE 2: PERSISTENT CHAT HISTORY  (SQLite)
# ═══════════════════════════════════════════════════════════════

import sqlite3
import uuid

CHAT_DB = "chat_history.db"

def init_chat_db():
    """Create the SQLite tables on first run, including user/auth tables."""
    con = sqlite3.connect(CHAT_DB)
    cur = con.cursor()
    # Create users table
    cur.executescript("""
        CREATE TABLE IF NOT EXISTS users (
            id              TEXT PRIMARY KEY,
            email           TEXT UNIQUE,
            name            TEXT NOT NULL DEFAULT 'User',
            password_hash   TEXT,
            google_id       TEXT UNIQUE,
            face_template   TEXT,
            face_consent    INTEGER DEFAULT 0,
            created_at      TEXT NOT NULL,
            updated_at      TEXT NOT NULL
        );
        CREATE INDEX IF NOT EXISTS idx_users_email ON users(email);
    """)
    # Create or migrate conversations table
    existing = [r[1] for r in cur.execute("PRAGMA table_info(conversations)").fetchall()]
    if not existing:
        cur.executescript("""
            CREATE TABLE IF NOT EXISTS conversations (
                id          TEXT PRIMARY KEY,
                title       TEXT NOT NULL DEFAULT 'New Conversation',
                user_id     TEXT DEFAULT 'guest',
                created_at  TEXT NOT NULL,
                updated_at  TEXT NOT NULL
            );
            CREATE INDEX IF NOT EXISTS idx_conv_updated ON conversations(updated_at DESC);
            CREATE INDEX IF NOT EXISTS idx_conv_user    ON conversations(user_id);
        """)
    elif 'user_id' not in existing:
        cur.execute("ALTER TABLE conversations ADD COLUMN user_id TEXT DEFAULT 'guest'")
        cur.execute("CREATE INDEX IF NOT EXISTS idx_conv_user ON conversations(user_id)")
    # Create messages table
    cur.executescript("""
        CREATE TABLE IF NOT EXISTS messages (
            id              TEXT PRIMARY KEY,
            conversation_id TEXT NOT NULL,
            role            TEXT NOT NULL,
            content         TEXT NOT NULL,
            source          TEXT DEFAULT 'ai',
            image_data      TEXT,
            created_at      TEXT NOT NULL,
            FOREIGN KEY(conversation_id) REFERENCES conversations(id) ON DELETE CASCADE
        );
        CREATE INDEX IF NOT EXISTS idx_messages_conv ON messages(conversation_id);
    """)
    # Activity log table for non-chat actions (weather, news, media, apps, files, etc.)
    cur.executescript("""
        CREATE TABLE IF NOT EXISTS activity_log (
            id          TEXT PRIMARY KEY,
            type        TEXT NOT NULL DEFAULT 'text',
            command     TEXT NOT NULL,
            response    TEXT NOT NULL DEFAULT '',
            source      TEXT DEFAULT 'browser',
            duration    REAL DEFAULT 1.0,
            success     INTEGER DEFAULT 1,
            user_id     TEXT DEFAULT 'guest',
            created_at  TEXT NOT NULL
        );
        CREATE INDEX IF NOT EXISTS idx_actlog_created ON activity_log(created_at DESC);
    """)
    # Migrate existing activity_log if it lacks user_id column
    existing_actlog = [r[1] for r in cur.execute("PRAGMA table_info(activity_log)").fetchall()]
    if 'user_id' not in existing_actlog:
        cur.execute("ALTER TABLE activity_log ADD COLUMN user_id TEXT DEFAULT 'guest'")
        cur.execute("CREATE INDEX IF NOT EXISTS idx_actlog_user ON activity_log(user_id)")
    # User memories table — persistent key/value facts recalled by Chat and Voice
    cur.executescript("""
        CREATE TABLE IF NOT EXISTS user_memories (
            id          TEXT PRIMARY KEY,
            user_id     TEXT NOT NULL DEFAULT 'guest',
            key         TEXT NOT NULL,
            value       TEXT NOT NULL,
            category    TEXT NOT NULL DEFAULT 'general',
            created_at  TEXT NOT NULL,
            updated_at  TEXT NOT NULL
        );
        CREATE INDEX IF NOT EXISTS idx_mem_user ON user_memories(user_id);
        CREATE INDEX IF NOT EXISTS idx_mem_updated ON user_memories(updated_at DESC);
    """)
    # User settings table
    cur.executescript("""
        CREATE TABLE IF NOT EXISTS user_settings (
            user_id       TEXT PRIMARY KEY,
            settings_json TEXT NOT NULL DEFAULT '{}',
            updated_at    TEXT NOT NULL
        );
    """)
    # Image generation history table
    cur.executescript("""
        CREATE TABLE IF NOT EXISTS image_generation_history (
            id              TEXT PRIMARY KEY,
            prompt          TEXT,
            enhanced_prompt TEXT,
            width           INTEGER,
            height          INTEGER,
            style           TEXT,
            provider        TEXT,
            model           TEXT,
            created_at      TEXT,
            user_id         TEXT,
            conversation_id TEXT,
            image_count     INTEGER
        );
        CREATE INDEX IF NOT EXISTS idx_imghistory_user ON image_generation_history(user_id);
        CREATE INDEX IF NOT EXISTS idx_imghistory_created ON image_generation_history(created_at DESC);
    """)
    con.commit()
    con.close()

init_chat_db()

def _db():
    con = sqlite3.connect(CHAT_DB)
    con.row_factory = sqlite3.Row
    con.execute("PRAGMA foreign_keys = ON")
    return con

# ── Settings helpers ───────────────────────────────────────────
DEFAULT_SETTINGS = {
    "voiceEnabled":          True,
    "autoVoiceResponse":     True,
    "voiceStyle":            "polite",
    "voiceRate":             175,
    "voiceVolume":           0.9,
    "voiceRecognition":      True,
    "theme":                 "dark",
    "accentColor":           "purple",
    "fontSize":              "medium",
    "compactMode":           False,
    "notificationsEnabled":  True,
    "soundAlerts":           True,
    "desktopNotifications":  False,
    "localProcessing":       True,
    "dataCollection":        False,
    "autoStart":             False,
    "systemTray":            True,
    "minimizeToTray":        True,
    "llmApiEndpoint":        "",
    "llmApiKey":             "",
    "llmModel":              "phi3:mini",
    "youtubeApiKey":         "",
    "spotifyClientId":       "",
    "weatherApiKey":         "",
    "newsApiKey":            "",
}


def get_settings(user_id: str = "guest") -> dict:
    """Read user settings from DB, merge with defaults, and return merged dict."""
    try:
        with _db() as con:
            row = con.execute(
                "SELECT settings_json FROM user_settings WHERE user_id=?",
                (user_id,)
            ).fetchone()
        if row:
            stored = json.loads(row["settings_json"])
            return {**DEFAULT_SETTINGS, **stored}
    except Exception as e:
        logger.warning(f"get_settings error: {e}")
    return dict(DEFAULT_SETTINGS)


def save_settings(user_id: str, settings: dict) -> None:
    """Validate and upsert settings for a user into the DB."""
    try:
        clean = {k: settings.get(k, DEFAULT_SETTINGS[k]) for k in DEFAULT_SETTINGS}
        now = datetime.datetime.now().isoformat()
        with _db() as con:
            con.execute(
                """INSERT INTO user_settings (user_id, settings_json, updated_at)
                   VALUES (?, ?, ?)
                   ON CONFLICT(user_id) DO UPDATE SET settings_json=excluded.settings_json, updated_at=excluded.updated_at""",
                (user_id, json.dumps(clean), now)
            )
    except Exception as e:
        logger.error(f"save_settings error: {e}")

def log_activity(act_type: str, command: str, response: str = '',
                 source: str = 'browser', duration: float = 1.0, success: bool = True,
                 user_id: str | None = None):
    """Write a single entry to activity_log scoped to user_id. Safe to call from any endpoint.

    The activity log is local-only diagnostics shown in the dashboard's
    "Recent Activity" panel, so it is always recorded — the dataCollection
    setting governs data shared with AI/third parties, not this local feedback.
    """
    try:
        try:
            from flask import has_request_context, g
            if user_id is None:
                uid = get_user_id() if has_request_context() else 'guest'
            else:
                uid = user_id
            if has_request_context():
                g.activity_recorded = True
        except Exception:
            uid = user_id or 'guest'
        import uuid as _uuid
        now = datetime.datetime.now().isoformat()
        with _db() as con:
            con.execute(
                """INSERT INTO activity_log (id, type, command, response, source, duration, success, user_id, created_at)
                   VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                (_uuid.uuid4().hex, act_type, command[:300], response[:500],
                 source, round(duration, 2), 1 if success else 0, uid, now)
            )
    except Exception as e:
        logger.warning(f"log_activity failed: {e}")

# ═══════════════════════════════════════════════════════════════
# USER MEMORIES  — persistent key/value facts recalled by AI
# ═══════════════════════════════════════════════════════════════

def load_user_memories(user_id: str = "guest") -> list:
    """Return all memories for a user as a list of dicts."""
    try:
        with _db() as con:
            rows = con.execute(
                "SELECT * FROM user_memories WHERE user_id=? ORDER BY updated_at DESC",
                (user_id,)
            ).fetchall()
        return [dict(r) for r in rows]
    except Exception as e:
        logger.error(f"load_user_memories error: {e}")
        return []


def build_memory_context(user_id: str = "guest") -> str:
    """
    Return a formatted string of stored memories for injection into the system prompt.
    Returns an empty string when there are no memories.
    """
    memories = load_user_memories(user_id)
    if not memories:
        return ""
    lines = ["\n[USER MEMORY — facts the user has stored; use them naturally in responses]\n"]
    for m in memories:
        lines.append(f"- {m['key']}: {m['value']}  (category: {m['category']})")
    lines.append("")
    return "\n".join(lines)


@app.route('/api/memories', methods=['GET'])
def list_memories():
    """Return all memories for the current user."""
    uid = get_user_id()
    search = request.args.get('search', '').strip()
    category = request.args.get('category', '').strip()
    try:
        with _db() as con:
            query = "SELECT * FROM user_memories WHERE user_id=?"
            params: list = [uid]
            if search:
                query += " AND (key LIKE ? OR value LIKE ?)"
                params += [f"%{search}%", f"%{search}%"]
            if category and category != 'all':
                query += " AND category=?"
                params.append(category)
            query += " ORDER BY updated_at DESC"
            rows = con.execute(query, params).fetchall()
        if search or (category and category != 'all'):
            # Filtered lookups (panel search/category) happen on every keystroke —
            # log nothing for their success, but mark the request recorded so the
            # universal hook skips its success entry while still capturing failures.
            g.activity_recorded = True
        else:
            # Opening the Memory panel is a real, reportable action.
            log_activity(
                act_type='memory',
                command='Load memories',
                response=f'Loaded {len(rows)} memories',
                source='memory',
            )
        return jsonify({"memories": [dict(r) for r in rows]})
    except Exception as e:
        logger.error(f"list_memories error: {e}")
        return jsonify({"error": str(e)}), 500


@app.route('/api/memories', methods=['POST'])
def create_memory():
    """Create a new memory entry."""
    uid = get_user_id()
    data = request.get_json() or {}
    key = (data.get('key') or '').strip()
    value = (data.get('value') or '').strip()
    category = (data.get('category') or 'general').strip()

    if not key or not value:
        return jsonify({"error": "key and value are required"}), 400

    mid = str(uuid.uuid4())
    now = datetime.datetime.now().isoformat()
    try:
        with _db() as con:
            con.execute(
                "INSERT INTO user_memories (id, user_id, key, value, category, created_at, updated_at) "
                "VALUES (?,?,?,?,?,?,?)",
                (mid, uid, key, value, category, now, now)
            )
        log_activity(
            act_type='memory',
            command=f"Memory added: {key[:80]}",
            response=f"Saved '{key[:60]}' = {value[:80]} ({category})",
            source='memory',
        )
        return jsonify({
            "memory": {"id": mid, "user_id": uid, "key": key, "value": value,
                       "category": category, "created_at": now, "updated_at": now}
        }), 201
    except Exception as e:
        logger.error(f"create_memory error: {e}")
        return jsonify({"error": str(e)}), 500


@app.route('/api/memories/<mid>', methods=['PUT'])
def update_memory(mid: str):
    """Update an existing memory."""
    uid = get_user_id()
    data = request.get_json() or {}
    key = (data.get('key') or '').strip()
    value = (data.get('value') or '').strip()
    category = (data.get('category') or 'general').strip()

    if not key or not value:
        return jsonify({"error": "key and value are required"}), 400

    now = datetime.datetime.now().isoformat()
    try:
        with _db() as con:
            cur = con.execute(
                "UPDATE user_memories SET key=?, value=?, category=?, updated_at=? "
                "WHERE id=? AND user_id=?",
                (key, value, category, now, mid, uid)
            )
            if cur.rowcount == 0:
                return jsonify({"error": "Memory not found"}), 404
        log_activity(
            act_type='memory',
            command=f"Memory updated: {key[:80]}",
            response=f"Updated '{key[:60]}' ({category})",
            source='memory',
        )
        return jsonify({"updated": True, "id": mid})
    except Exception as e:
        logger.error(f"update_memory error: {e}")
        return jsonify({"error": str(e)}), 500


@app.route('/api/memories/<mid>', methods=['DELETE'])
def delete_memory(mid: str):
    """Delete a memory entry."""
    uid = get_user_id()
    try:
        with _db() as con:
            row = con.execute(
                "SELECT key FROM user_memories WHERE id=? AND user_id=?", (mid, uid)
            ).fetchone()
            cur = con.execute(
                "DELETE FROM user_memories WHERE id=? AND user_id=?", (mid, uid)
            )
            if cur.rowcount == 0:
                return jsonify({"error": "Memory not found"}), 404
        log_activity(
            act_type='memory',
            command=f"Memory deleted: {(row['key'] if row else mid)[:80]}",
            response=f"Deleted '{(row['key'] if row else mid)[:60]}'",
            source='memory',
        )
        return jsonify({"deleted": True})
    except Exception as e:
        logger.error(f"delete_memory error: {e}")
        return jsonify({"error": str(e)}), 500


@app.route('/api/memories', methods=['DELETE'])
def clear_memories():
    """Delete all memories for the current user."""
    uid = get_user_id()
    try:
        with _db() as con:
            cur = con.execute("DELETE FROM user_memories WHERE user_id=?", (uid,))
            deleted = cur.rowcount
        log_activity(
            act_type='memory',
            command='Clear all memories',
            response=f'Deleted {deleted} memories',
            source='memory',
        )
        return jsonify({"cleared": True})
    except Exception as e:
        logger.error(f"clear_memories error: {e}")
        return jsonify({"error": str(e)}), 500


@app.route('/api/conversations', methods=['GET'])
def list_conversations():
    """List conversations that have at least one message, for the current user."""
    uid = get_user_id()
    search = request.args.get('search', '').strip()
    with _db() as con:
        if search:
            rows = con.execute(
                """SELECT c.id, c.title, c.created_at, c.updated_at,
                          COUNT(m.id) as msg_count
                   FROM conversations c
                   JOIN messages m ON m.conversation_id = c.id
                   WHERE c.user_id=? AND (c.title LIKE ? OR EXISTS (
                       SELECT 1 FROM messages WHERE conversation_id=c.id AND content LIKE ?))
                   GROUP BY c.id ORDER BY c.updated_at DESC""",
                (uid, f"%{search}%", f"%{search}%")
            ).fetchall()
        else:
            rows = con.execute(
                """SELECT c.id, c.title, c.created_at, c.updated_at,
                          COUNT(m.id) as msg_count
                   FROM conversations c
                   JOIN messages m ON m.conversation_id = c.id
                   WHERE c.user_id=?
                   GROUP BY c.id ORDER BY c.updated_at DESC""",
                (uid,)
            ).fetchall()
    return jsonify({"conversations": [dict(r) for r in rows]})

@app.route('/api/conversations', methods=['POST'])
def create_conversation():
    """Create a new empty conversation for the current user."""
    data  = request.get_json() or {}
    title = data.get('title', 'New Conversation')[:120]
    cid   = str(uuid.uuid4())
    uid   = get_user_id()
    now   = datetime.datetime.now().isoformat()
    with _db() as con:
        con.execute(
            "INSERT INTO conversations (id,title,user_id,created_at,updated_at) VALUES (?,?,?,?,?)",
            (cid, title, uid, now, now)
        )
    return jsonify({"id": cid, "title": title, "created_at": now, "updated_at": now})


@app.route('/api/conversations/cleanup', methods=['POST'])
def cleanup_empty_conversations():
    """Delete all empty (zero-message) conversations owned by the current user.
    Called by the frontend after every login to remove stale placeholders."""
    uid = get_user_id()
    if uid == 'guest':
        return jsonify({"deleted": 0})
    with _db() as con:
        result = con.execute(
            """DELETE FROM conversations
               WHERE user_id=?
                 AND id NOT IN (SELECT DISTINCT conversation_id FROM messages)""",
            (uid,)
        )
    return jsonify({"deleted": result.rowcount})

@app.route('/api/conversations/<cid>', methods=['GET'])
def get_conversation(cid):
    """Return a conversation with all its messages (user-isolated)."""
    uid = get_user_id()
    with _db() as con:
        conv = con.execute("SELECT * FROM conversations WHERE id=? AND user_id=?", (cid, uid)).fetchone()
        if not conv:
            return jsonify({"error": "Not found"}), 404
        msgs = con.execute(
            "SELECT * FROM messages WHERE conversation_id=? ORDER BY created_at", (cid,)
        ).fetchall()
    return jsonify({"conversation": dict(conv), "messages": [dict(m) for m in msgs]})

@app.route('/api/conversations/<cid>', methods=['PATCH'])
def rename_conversation(cid):
    """Rename a conversation — only the owner may rename it."""
    uid   = get_user_id()
    data  = request.get_json() or {}
    title = data.get('title', '').strip()[:120]
    if not title:
        return jsonify({"error": "Title required"}), 400
    now = datetime.datetime.now().isoformat()
    with _db() as con:
        result = con.execute(
            "UPDATE conversations SET title=?, updated_at=? WHERE id=? AND user_id=?",
            (title, now, cid, uid)
        )
        if result.rowcount == 0:
            return jsonify({"error": "Not found or access denied"}), 404
    return jsonify({"id": cid, "title": title})

@app.route('/api/conversations/<cid>', methods=['DELETE'])
def delete_conversation(cid):
    """Delete a conversation and all its messages (user-isolated)."""
    uid = get_user_id()
    with _db() as con:
        # Verify ownership
        conv = con.execute("SELECT id FROM conversations WHERE id=? AND user_id=?", (cid, uid)).fetchone()
        if not conv:
            return jsonify({"error": "Not found"}), 404
        con.execute("DELETE FROM conversations WHERE id=?", (cid,))
    return jsonify({"deleted": cid})

@app.route('/api/conversations/<cid>/messages', methods=['POST'])
def add_message(cid):
    """
    Add a user message to a conversation, get AI response, save both, return response.
    Accepts multipart/form-data with optional 'image' file and 'message' text.
    Also accepts JSON body for text-only messages.
    """
    # --- Parse input ---
    image_b64  = None
    image_mime = None
    user_text  = ""
    image_source_override = None  # set when caller passes pre-generated image_data via JSON

    if request.content_type and 'multipart' in request.content_type:
        user_text  = (request.form.get('message') or '').strip()
        img_file   = request.files.get('image')
        if img_file:
            import base64
            raw  = img_file.read()
            image_b64  = base64.b64encode(raw).decode('utf-8')
            image_mime = img_file.content_type or 'image/jpeg'
    else:
        body      = request.get_json() or {}
        user_text = (body.get('message') or '').strip()
        # Accept pre-generated image data from JSON (e.g. image-gen panel save)
        if body.get('image_data'):
            image_b64 = body['image_data']
            image_source_override = body.get('source') or 'image_gen'

    if not user_text and not image_b64:
        return jsonify({"error": "No message or image provided"}), 400

    # --- Ensure conversation exists ---
    now_str = datetime.datetime.now().isoformat()
    uid = get_user_id()
    with _db() as con:
        conv = con.execute("SELECT id, user_id FROM conversations WHERE id=?", (cid,)).fetchone()
        if not conv:
            # auto-create with the requesting user's id
            con.execute(
                "INSERT INTO conversations (id,title,user_id,created_at,updated_at) VALUES (?,?,?,?,?)",
                (cid, (user_text[:60] if user_text else "Image Chat"), uid, now_str, now_str)
            )
        else:
            # Verify ownership — reject if conversation belongs to a different user
            if conv["user_id"] != uid:
                return jsonify({"error": "Access denied"}), 403

    # --- Build display text for user message ---
    display_text = user_text if user_text else "[Image uploaded]"
    if image_b64 and user_text:
        display_text = user_text

    # --- Save user message ---
    user_mid = str(uuid.uuid4())
    # For pre-generated image saves the image belongs to the assistant row, not the user row.
    user_image_data = None if image_source_override else image_b64
    with _db() as con:
        con.execute(
            "INSERT INTO messages (id,conversation_id,role,content,source,image_data,created_at) VALUES (?,?,?,?,?,?,?)",
            (user_mid, cid, 'user', display_text, 'user', user_image_data, now_str)
        )
        con.execute("UPDATE conversations SET updated_at=? WHERE id=?", (now_str, cid))

    # --- Get AI response ---
    instant = quick_answer(user_text) if user_text else None
    ai_text = ""
    source  = "ai"

    if image_source_override:
        # Caller pre-generated the image; store it without calling the LLM.
        ai_text = f"[Image] {user_text}" if user_text else "[Generated image]"
        source  = image_source_override
    elif instant:
        ai_text = instant
        source  = "local"
    elif image_b64:
        # Vision analysis via Ollama llava (if available) else describe via phi3
        ai_text = analyze_image_with_ollama(image_b64, image_mime, user_text)
        source  = "vision"
    else:
        do_search  = should_search_web(user_text)
        search_ctx, search_results = build_search_context(user_text) if do_search else ("", [])
        if do_search:
            source = "web"
        # Load full conversation history from DB for context
        with _db() as con:
            prior = con.execute(
                "SELECT role, content FROM messages WHERE conversation_id=? ORDER BY created_at DESC LIMIT 20",
                (cid,)
            ).fetchall()
        prior = list(reversed(prior))
        hist_msgs = [{"role": r["role"], "content": r["content"]} for r in prior[:-1]]  # exclude just-saved
        messages = [{"role": "system", "content": SYSTEM_PROMPT_WITH_TIME()}]
        messages += hist_msgs
        composed = f"{user_text}\n\n{search_ctx}" if search_ctx else user_text
        messages.append({"role": "user", "content": composed})
        ai_text = "".join(generate_completion_stream(messages, get_user_id()))

    if not ai_text.strip():
        ai_text = "I'm having trouble generating a response. Please make sure Ollama is running."

    # --- Auto-generate conversation title from first user+AI exchange ---
    with _db() as con:
        msg_count = con.execute(
            "SELECT COUNT(*) FROM messages WHERE conversation_id=?", (cid,)
        ).fetchone()[0]
    if msg_count <= 2 and user_text:
        ctx_msgs = [{"role": "user", "content": user_text}, {"role": "assistant", "content": ai_text}]
        auto_title = generate_conversation_title(ctx_msgs, user_text, uid)
        with _db() as con:
            con.execute("UPDATE conversations SET title=? WHERE id=?", (auto_title, cid))

    # --- Save assistant message ---
    asst_mid  = str(uuid.uuid4())
    asst_time = datetime.datetime.now().isoformat()
    # For pre-generated images, store the image data on the assistant row.
    asst_image_data = image_b64 if image_source_override else None
    with _db() as con:
        con.execute(
            "INSERT INTO messages (id,conversation_id,role,content,source,image_data,created_at) VALUES (?,?,?,?,?,?,?)",
            (asst_mid, cid, 'assistant', ai_text, source, asst_image_data, asst_time)
        )
        con.execute("UPDATE conversations SET updated_at=? WHERE id=?", (asst_time, cid))

    return jsonify({
        "user_message":      {"id": user_mid, "role": "user",      "content": display_text, "source": "user", "created_at": now_str},
        "assistant_message": {"id": asst_mid, "role": "assistant",  "content": ai_text,      "source": source, "created_at": asst_time},
    })


# ═══════════════════════════════════════════════════════════════
# FEATURE 3: IMAGE ANALYSIS
# ═══════════════════════════════════════════════════════════════

def analyze_image_with_ollama(image_b64: str, mime_type: str, question: str = "") -> str:
    """
    Analyze an image using multiple strategies:
    1. Try llava (multimodal Ollama model) — best quality
    2. If unavailable, extract real image data via Pillow + OCR,
       then ask phi3:mini to interpret based on that data.
    """
    prompt = question.strip() if question.strip() else \
        "Describe this image in detail. What do you see? Include objects, colors, text, context and any notable features."

    # ── Strategy 1: Try llava (multimodal) ──────────────────────
    try:
        payload = {
            "model": "llava",
            "messages": [{"role": "user", "content": prompt, "images": [image_b64]}],
            "stream": False,
            "options": {"num_predict": 400, "temperature": 0.5}
        }
        resp = requests.post(
            "http://localhost:11434/api/chat",
            json=payload, timeout=60,
            headers={"Content-Type": "application/json"}
        )
        if resp.status_code == 200:
            result = resp.json().get("message", {}).get("content", "").strip()
            if result and "model not found" not in result.lower():
                logger.info("Image analyzed via llava")
                return result
    except Exception as e:
        logger.warning(f"llava not available yet: {e}")

    # ── Strategy 2: Extract image metadata + OCR, then use phi3:mini ──
    image_info = _extract_image_info(image_b64, mime_type)

    if image_info["error"]:
        # If even Pillow fails, give a basic response
        return (f"I received your image ({image_info.get('format','image')}, "
                f"{image_info.get('width','?')}\u00d7{image_info.get('height','?')}px, "
                f"{image_info.get('size_kb','?')}KB). "
                f"Visual analysis is limited until the 'llava' vision model finishes downloading. "
                f"If you asked a specific question about the image, please describe what you see and I'll help interpret it.")

    # Build a description from extracted data
    desc_parts = [f"Image format: {image_info['format']}"]
    desc_parts.append(f"Dimensions: {image_info['width']}\u00d7{image_info['height']} pixels")
    desc_parts.append(f"File size: {image_info['size_kb']}KB")
    desc_parts.append(f"Color mode: {image_info['mode']}")

    if image_info.get("dominant_colors"):
        colors_str = ", ".join(
            f"{c['name']} (#{c['hex']}, {c['pct']}%)"
            for c in image_info["dominant_colors"]
        )
        desc_parts.append(f"Dominant colors: {colors_str}")

    if image_info.get("avg_brightness") is not None:
        bright = image_info["avg_brightness"]
        desc_parts.append(f"Average brightness: {bright}/255 ({'bright' if bright > 170 else 'medium' if bright > 85 else 'dark'})")

    if image_info.get("has_text") and image_info.get("ocr_text"):
        ocr_text = image_info["ocr_text"][:500]
        desc_parts.append(f"Text detected in image: \"{ocr_text}\"")

    if image_info.get("is_grayscale"):
        desc_parts.append("Image appears to be grayscale/black and white")

    image_description = "\n".join(desc_parts)

    # Ask phi3:mini to interpret based on this extracted data
    analysis_prompt = (
        f"You are analyzing an image that a user uploaded. You cannot see it directly, "
        f"but I have extracted the following technical information about it using image processing:\n\n"
        f"{image_description}\n\n"
        f"The user's question or request: {prompt}\n\n"
        f"Based on this information, provide a helpful response. "
        f"If text was detected, discuss what it says. "
        f"If you can infer anything from the colors, dimensions, or brightness, mention it. "
        f"Be honest about what you can and cannot determine from the metadata alone. "
        f"If the user asked a specific question that cannot be answered from metadata, "
        f"explain what you found and suggest they try again once the vision model finishes loading."
    )

    messages = [
        {"role": "system", "content": SYSTEM_PROMPT_WITH_TIME()},
        {"role": "user", "content": analysis_prompt}
    ]

    try:
        response_text = "".join(call_llm_stream(messages))
        if response_text.strip():
            prefix = "[Analyzed from image metadata — full vision model (llava) is still loading]\n\n"
            logger.info("Image analyzed via Pillow metadata + LLM")
            return prefix + response_text.strip()
    except Exception as e:
        logger.error(f"LLM image analysis failed: {e}")

    # Last resort: return the raw extracted info
    return f"I analyzed your image and found:\n\n{image_description}"


def _extract_image_info(image_b64: str, mime_type: str) -> dict:
    """
    Extract real information from an image using Pillow.
    Returns dict with dimensions, format, colors, OCR text, etc.
    """
    import base64 as b64mod
    import io

    info = {
        "format": mime_type or "unknown",
        "width": 0, "height": 0,
        "size_kb": 0, "mode": "",
        "dominant_colors": [],
        "avg_brightness": None,
        "has_text": False,
        "ocr_text": "",
        "is_grayscale": False,
        "error": None,
    }

    try:
        from PIL import Image

        raw = b64mod.b64decode(image_b64)
        info["size_kb"] = round(len(raw) / 1024, 1)

        img = Image.open(io.BytesIO(raw))
        info["format"] = img.format or info["format"]
        info["width"]  = img.width
        info["height"] = img.height
        info["mode"]   = img.mode

        # Convert to RGB for analysis if needed
        rgb = img.convert("RGB") if img.mode != "RGB" else img

        # Check grayscale
        if img.mode in ("L", "LA") or (img.mode == "P" and "gray" in str(img.getpalette()).lower()):
            info["is_grayscale"] = True

        # Average brightness
        small = rgb.resize((50, 50))
        pixels = list(small.getdata())
        avg_b = sum(sum(p) for p in pixels) / (len(pixels) * 3)
        info["avg_brightness"] = round(avg_b)

        # Dominant colors (simple quantization)
        small_colors = rgb.resize((100, 100))
        color_counts = {}
        for pixel in small_colors.getdata():
            # Quantize to reduce unique colors
            r = pixel[0] // 32 * 32
            g = pixel[1] // 32 * 32
            b = pixel[2] // 32 * 32
            key = (r, g, b)
            color_counts[key] = color_counts.get(key, 0) + 1

        total = sum(color_counts.values())
        sorted_colors = sorted(color_counts.items(), key=lambda x: -x[1])[:5]

        COLOR_NAMES = [
            (255, 255, 255, "White"), (0, 0, 0, "Black"),
            (255, 0, 0, "Red"), (0, 255, 0, "Green"), (0, 0, 255, "Blue"),
            (255, 255, 0, "Yellow"), (255, 0, 255, "Magenta"), (0, 255, 255, "Cyan"),
            (128, 128, 128, "Gray"), (255, 128, 0, "Orange"),
            (128, 0, 128, "Purple"), (0, 128, 0, "Dark Green"),
            (128, 128, 0, "Olive"), (0, 0, 128, "Navy"),
            (255, 192, 203, "Pink"), (139, 69, 19, "Brown"),
            (64, 64, 64, "Dark Gray"), (192, 192, 192, "Light Gray"),
        ]

        def name_color(r, g, b):
            best = ("Unknown", 999999)
            for cr, cg, cb, name in COLOR_NAMES:
                dist = (r-cr)**2 + (g-cg)**2 + (b-cb)**2
                if dist < best[1]:
                    best = (name, dist)
            return best[0]

        for (r, g, b), count in sorted_colors:
            if count / total < 0.02:
                continue
            info["dominant_colors"].append({
                "name": name_color(r, g, b),
                "hex": f"{r:02x}{g:02x}{b:02x}",
                "pct": round(count / total * 100),
            })

        # OCR — try to extract text
        try:
            import pytesseract
            # On Windows, tesseract may be at this path
            if os.path.exists(r"C:\Program Files\Tesseract-OCR\tesseract.exe"):
                pytesseract.pytesseract.tesseract_cmd = r"C:\Program Files\Tesseract-OCR\tesseract.exe"
            text = pytesseract.image_to_string(rgb).strip()
            if text and len(text) > 2:
                info["has_text"] = True
                info["ocr_text"] = text[:500]
        except ImportError:
            pass  # pytesseract not installed
        except Exception:
            pass  # OCR failed silently

    except ImportError:
        info["error"] = "Pillow not installed"
    except Exception as e:
        info["error"] = str(e)

    return info


@app.route('/api/analyze-image', methods=['POST'])
def analyze_image_endpoint():
    """
    Analyze an uploaded image.
    Accepts multipart/form-data: image (file) + question (optional text).
    Returns {"analysis": str}.
    """
    if 'image' not in request.files:
        return jsonify({"error": "No image file provided"}), 400
    img_file = request.files['image']
    question = (request.form.get('question') or '').strip()

    import base64
    raw       = img_file.read()
    image_b64 = base64.b64encode(raw).decode('utf-8')
    mime_type = img_file.content_type or 'image/jpeg'

    analysis = analyze_image_with_ollama(image_b64, mime_type, question)
    log_activity(
        act_type='file',
        command=f"Image analysis: {img_file.filename or 'image'}" + (f" — {question}" if question else ""),
        response=analysis[:300] if analysis else "Image analyzed",
        source='vision',
    )
    return jsonify({"analysis": analysis, "mime_type": mime_type})


# ═══════════════════════════════════════════════════════════════
# MULTIMEDIA FILE ANALYSIS
# ═══════════════════════════════════════════════════════════════

import tempfile
import hashlib
import base64 as _b64

ALLOWED_EXTENSIONS = {
    'image': {'jpg','jpeg','png','gif','webp','bmp','tiff','svg'},
    'pdf':   {'pdf'},
    'doc':   {'doc','docx'},
    'ppt':   {'ppt','pptx'},
    'xls':   {'xls','xlsx','csv'},
    'txt':   {'txt','md','rst','log','json','xml','yaml','yml','html','htm','css','js','py','ts'},
    'audio': {'mp3','wav','ogg','m4a','flac','aac','wma'},
    'video': {'mp4','mov','avi','mkv','webm','flv','wmv','m4v'},
}

def _get_file_type(filename: str, mime: str) -> str:
    ext = filename.rsplit('.', 1)[-1].lower() if '.' in filename else ''
    for ftype, exts in ALLOWED_EXTENSIONS.items():
        if ext in exts:
            return ftype
    # Fallback: guess from mime
    if 'image' in mime: return 'image'
    if 'pdf' in mime: return 'pdf'
    if 'audio' in mime: return 'audio'
    if 'video' in mime: return 'video'
    return 'txt'

def _extract_text_from_file(file_path: str, ftype: str, mime: str) -> dict:
    """Extract text/content from any supported file type."""
    result = {"text": "", "metadata": {}, "preview": "", "error": None}
    try:
        if ftype == 'image':
            import base64 as b64m
            with open(file_path, 'rb') as f:
                raw = f.read()
            result["image_b64"] = b64m.b64encode(raw).decode('utf-8')
            result["mime"] = mime
            return result

        elif ftype == 'pdf':
            import PyPDF2
            with open(file_path, 'rb') as f:
                reader = PyPDF2.PdfReader(f)
                pages = []
                for page in reader.pages:
                    t = page.extract_text()
                    if t: pages.append(t.strip())
                result["text"] = "\n\n".join(pages)
                result["metadata"] = {"pages": len(reader.pages)}

        elif ftype == 'doc':
            from docx import Document
            doc = Document(file_path)
            paragraphs = [p.text for p in doc.paragraphs if p.text.strip()]
            # Also extract tables
            for table in doc.tables:
                for row in table.rows:
                    row_text = " | ".join(c.text.strip() for c in row.cells if c.text.strip())
                    if row_text: paragraphs.append(row_text)
            result["text"] = "\n".join(paragraphs)
            result["metadata"] = {"paragraphs": len(paragraphs)}

        elif ftype == 'ppt':
            from pptx import Presentation
            prs = Presentation(file_path)
            slides = []
            for i, slide in enumerate(prs.slides, 1):
                slide_text = []
                for shape in slide.shapes:
                    if hasattr(shape, "text") and shape.text.strip():
                        slide_text.append(shape.text.strip())
                if slide_text:
                    slides.append(f"[Slide {i}]\n" + "\n".join(slide_text))
            result["text"] = "\n\n".join(slides)
            result["metadata"] = {"slides": len(prs.slides)}

        elif ftype == 'xls':
            import openpyxl
            if file_path.endswith('.csv'):
                import csv
                with open(file_path, 'r', encoding='utf-8', errors='ignore') as f:
                    reader = csv.reader(f)
                    rows = [" | ".join(str(c) for c in r) for r in reader]
                result["text"] = "\n".join(rows[:200])
                result["metadata"] = {"rows": len(rows)}
            else:
                wb = openpyxl.load_workbook(file_path, read_only=True, data_only=True)
                all_rows = []
                for ws in wb.worksheets:
                    all_rows.append(f"[Sheet: {ws.title}]")
                    for row in ws.iter_rows(values_only=True):
                        vals = [str(c) if c is not None else "" for c in row]
                        all_rows.append(" | ".join(vals))
                result["text"] = "\n".join(all_rows[:300])
                result["metadata"] = {"sheets": len(wb.worksheets)}

        elif ftype in ('txt',):
            with open(file_path, 'r', encoding='utf-8', errors='ignore') as f:
                content = f.read()
            result["text"] = content
            result["metadata"] = {"chars": len(content), "lines": content.count('\n')}

        elif ftype == 'audio':
            # Try whisper if available; otherwise describe metadata
            try:
                import whisper
                model = whisper.load_model("tiny")
                transcription = model.transcribe(file_path)
                result["text"] = transcription.get("text", "").strip()
                result["metadata"] = {"language": transcription.get("language", ""), "type": "transcription"}
            except ImportError:
                result["text"] = "[Audio transcription requires openai-whisper. Install with: pip install openai-whisper]"
                result["metadata"] = {"type": "audio"}
            except Exception as e:
                result["text"] = f"[Audio processing failed: {e}]"

        elif ftype == 'video':
            # Extract frames + try whisper on audio track
            result["text"] = ""
            try:
                import whisper
                model = whisper.load_model("tiny")
                transcription = model.transcribe(file_path)
                result["text"] = transcription.get("text", "").strip()
                result["metadata"] = {"type": "video_transcription", "language": transcription.get("language", "")}
            except ImportError:
                result["text"] = "[Video transcription requires openai-whisper and ffmpeg. Install with: pip install openai-whisper]"
                result["metadata"] = {"type": "video"}
            except Exception as e:
                result["text"] = f"[Video audio processing failed: {e}]"

    except Exception as e:
        result["error"] = str(e)

    if result.get("text"):
        result["preview"] = result["text"][:300] + ("…" if len(result["text"]) > 300 else "")

    return result


def _analyze_file_with_ai(extracted: dict, filename: str, question: str, ftype: str) -> str:
    """Send extracted file content to phi3:mini or llava for analysis/summarization."""

    # Images go to llava
    if ftype == 'image' and extracted.get("image_b64"):
        return analyze_image_with_ollama(extracted["image_b64"], extracted.get("mime","image/jpeg"), question or "")

    text = extracted.get("text", "").strip()
    if not text:
        err = extracted.get("error", "")
        return f"Could not extract content from {filename}." + (f" Error: {err}" if err else "")

    # Truncate for context window
    truncated = text[:6000] if len(text) > 6000 else text

    q = question.strip() if question.strip() else (
        f"Please analyze this {ftype} file called '{filename}'. "
        f"Provide: 1) A concise summary (2-4 sentences). "
        f"2) Key points and important information. "
        f"3) Any notable data, tables, or structured content found."
    )

    prompt = (
        f"The user uploaded a file: {filename}\n\n"
        f"File content:\n{truncated}\n\n"
        f"User request: {q}"
    )
    messages = [
        {"role": "system", "content": SYSTEM_PROMPT_WITH_TIME()},
        {"role": "user",   "content": prompt},
    ]
    response = "".join(call_llm_stream(messages))
    return response.strip() or f"I processed '{filename}' but couldn't generate a summary. Try asking a specific question."


@app.route('/api/upload-file', methods=['POST'])
def upload_file_endpoint():
    """
    Multi-purpose file upload and AI analysis.
    Accepts multipart/form-data: file(s) + question (optional) + conversation_id (optional).
    Supports: images, PDFs, DOC/DOCX, PPT/PPTX, XLS/XLSX, TXT, audio, video.
    """
    if 'file' not in request.files:
        return jsonify({"error": "No file provided"}), 400

    files = request.files.getlist('file')
    question = (request.form.get('question') or '').strip()
    conv_id  = (request.form.get('conversation_id') or '').strip()

    MAX_SIZE = 50 * 1024 * 1024  # 50 MB per file
    results = []

    for uploaded_file in files[:5]:  # max 5 files at once
        if not uploaded_file.filename:
            continue

        raw = uploaded_file.read()
        if len(raw) > MAX_SIZE:
            results.append({"filename": uploaded_file.filename, "error": "File exceeds 50 MB limit"})
            continue

        mime = uploaded_file.content_type or 'application/octet-stream'
        ftype = _get_file_type(uploaded_file.filename, mime)
        file_id = hashlib.md5(raw[:1024]).hexdigest()[:8]

        # Save to temp
        suffix = "." + uploaded_file.filename.rsplit('.', 1)[-1].lower() if '.' in uploaded_file.filename else ""
        with tempfile.NamedTemporaryFile(delete=False, suffix=suffix) as tmp:
            tmp.write(raw)
            tmp_path = tmp.name

        try:
            extracted = _extract_text_from_file(tmp_path, ftype, mime)
            analysis  = _analyze_file_with_ai(extracted, uploaded_file.filename, question, ftype)

            result_item = {
                "id":         file_id,
                "filename":   uploaded_file.filename,
                "type":       ftype,
                "mime":       mime,
                "size_kb":    round(len(raw) / 1024, 1),
                "analysis":   analysis,
                "preview":    extracted.get("preview", ""),
                "metadata":   extracted.get("metadata", {}),
                "has_text":   bool(extracted.get("text")),
            }

            # If image, include thumbnail b64 for display
            if ftype == 'image':
                import base64 as b64m
                result_item["image_b64"] = b64m.b64encode(raw).decode('utf-8')
                result_item["image_preview"] = f"data:{mime};base64,{result_item['image_b64']}"

            results.append(result_item)

        except Exception as e:
            results.append({"filename": uploaded_file.filename, "error": str(e)})
        finally:
            try: os.unlink(tmp_path)
            except: pass

    if not results:
        return jsonify({"error": "No valid files processed"}), 400

    # Persist the scan to the caller's chat history, exactly like a normal
    # chat exchange. When no conversation_id was supplied (a document scanned
    # from the chat section before any message was sent), create a fresh
    # conversation owned by the requesting user instead of skipping the save.
    uid = get_user_id()
    save_items = [item for item in results if not item.get("error")]
    saved_conv_id = conv_id
    if save_items:
        now_s = datetime.datetime.now().isoformat()
        try:
            with _db() as con:
                if conv_id:
                    row = con.execute("SELECT user_id FROM conversations WHERE id=?", (conv_id,)).fetchone()
                    if row and row["user_id"] != uid:
                        logger.warning(f"upload-file: conversation {conv_id} belongs to {row['user_id']}; skipping history save")
                        save_items = []
                    elif not row:
                        con.execute("INSERT INTO conversations (id,title,user_id,created_at,updated_at) VALUES (?,?,?,?,?)",
                                    (conv_id, save_items[0]['filename'][:60], uid, now_s, now_s))
                else:
                    saved_conv_id = str(uuid.uuid4())
                    con.execute("INSERT INTO conversations (id,title,user_id,created_at,updated_at) VALUES (?,?,?,?,?)",
                                (saved_conv_id, save_items[0]['filename'][:60], uid, now_s, now_s))
                for item in save_items:
                    user_content = f"[File uploaded: {item['filename']} ({item['type']}, {item['size_kb']}KB)]"
                    if question:
                        user_content += f"\n{question}"
                    img_b64 = item.get("image_b64")
                    con.execute("INSERT INTO messages (id,conversation_id,role,content,source,image_data,created_at) VALUES (?,?,?,?,?,?,?)",
                                (str(uuid.uuid4()), saved_conv_id, 'user', user_content, 'user', img_b64, now_s))
                    con.execute("INSERT INTO messages (id,conversation_id,role,content,source,image_data,created_at) VALUES (?,?,?,?,?,?,?)",
                                (str(uuid.uuid4()), saved_conv_id, 'assistant', item.get("analysis", ""), item['type'], None, now_s))
                    con.execute("UPDATE conversations SET updated_at=? WHERE id=?", (now_s, saved_conv_id))
        except Exception as e:
            logger.error(f"Upload DB save error: {e}")

    return jsonify({
        "results": results,
        "count":   len(results),
        "total_files": len(files),
        "conversation_id": saved_conv_id or None,
    })


# ═══════════════════════════════════════════════════════════════
# AI IMAGE GENERATION
# ═══════════════════════════════════════════════════════════════

# HuggingFace Inference API — free tier, no API key for public models
# Image generation constants
_POLLINATIONS_BASE   = "https://image.pollinations.ai/prompt/{prompt}"
_POLLINATIONS_MODELS = ["flux", "turbo", "flux-realism", "flux-cablyai"]
_HF_API_URL  = "https://api-inference.huggingface.co/models/stabilityai/stable-diffusion-xl-base-1.0"
_HF_FAST_URL = "https://api-inference.huggingface.co/models/runwayml/stable-diffusion-v1-5"


def _generate_image_cloudflare(prompt, width=512, height=512):
    """
    Cloudflare Workers AI — FLUX-1-Schnell, primary provider.
    Returns raw PNG bytes on success, None on any failure.
    Workers AI always produces 1024x1024; we crop+resize to the requested size.
    """
    # Re-read from .env directly in case dotenv didn't run before server forked
    cf_account_id = os.getenv("CF_ACCOUNT_ID", "").strip()
    cf_api_token  = os.getenv("CF_API_TOKEN",  "").strip()

    # Belt-and-suspenders: if env not set, try reading .env file directly
    if not cf_account_id or not cf_api_token:
        try:
            env_path = os.path.join(os.path.dirname(os.path.abspath(__file__)), ".env")
            if os.path.exists(env_path):
                with open(env_path, "r", encoding="utf-8") as fh:
                    for line in fh:
                        line = line.strip()
                        if line.startswith("#") or "=" not in line:
                            continue
                        k, v = line.split("=", 1)
                        k, v = k.strip(), v.strip().strip('"').strip("'")
                        if k == "CF_ACCOUNT_ID" and not cf_account_id:
                            cf_account_id = v
                            os.environ["CF_ACCOUNT_ID"] = v
                        elif k == "CF_API_TOKEN" and not cf_api_token:
                            cf_api_token = v
                            os.environ["CF_API_TOKEN"] = v
        except Exception as _e:
            logger.warning(f"Cloudflare: could not read .env directly: {_e}")

    if not cf_account_id or not cf_api_token:
        logger.info("Cloudflare: CF_ACCOUNT_ID or CF_API_TOKEN not set — skipping")
        return None

    url = (
        f"https://api.cloudflare.com/client/v4/accounts/{cf_account_id}"
        f"/ai/run/@cf/black-forest-labs/flux-1-schnell"
    )
    headers = {"Authorization": f"Bearer {cf_api_token}"}
    # steps 4 = fast + good quality; range is 1-8 for flux-1-schnell
    payload = {"prompt": prompt, "steps": 4}

    logger.info(f"Cloudflare FLUX: generating '{prompt[:60]}...' @ {width}x{height}")
    try:
        resp = requests.post(url, headers=headers, json=payload, timeout=90)
        logger.info(f"Cloudflare HTTP {resp.status_code}")

        if resp.status_code == 429:
            logger.warning("Cloudflare rate-limited (429) — trying next provider")
            return None
        if resp.status_code == 401:
            logger.warning("Cloudflare 401 Unauthorized — check CF_API_TOKEN")
            return None
        if resp.status_code == 403:
            logger.warning("Cloudflare 403 Forbidden — check account ID or token permissions")
            return None
        if resp.status_code != 200:
            logger.warning(f"Cloudflare {resp.status_code}: {resp.text[:300]}")
            return None

        import base64 as _b64
        body = resp.json()
        if not body.get("success"):
            errs = body.get("errors", [])
            logger.warning(f"Cloudflare API success=false: {errs}")
            return None

        b64_str = body.get("result", {}).get("image", "")
        if not b64_str:
            logger.warning("Cloudflare: response had no image field")
            return None

        raw = _b64.b64decode(b64_str)
        logger.info(f"Cloudflare FLUX: got {len(raw)} bytes of image data")

        # Workers AI returns 1024x1024 PNG — crop+resize to requested dimensions
        try:
            from PIL import Image
            import io as _pio
            img = Image.open(_pio.BytesIO(raw)).convert("RGB")
            if img.size != (width, height):
                target_ratio = width / height
                src_w, src_h = img.size
                src_ratio = src_w / src_h
                if abs(src_ratio - target_ratio) > 0.02:
                    if src_ratio > target_ratio:
                        # too wide → crop left/right
                        new_w = int(src_h * target_ratio)
                        x0 = (src_w - new_w) // 2
                        img = img.crop((x0, 0, x0 + new_w, src_h))
                    else:
                        # too tall → crop top/bottom
                        new_h = int(src_w / target_ratio)
                        y0 = (src_h - new_h) // 2
                        img = img.crop((0, y0, src_w, y0 + new_h))
                img = img.resize((width, height), Image.LANCZOS)
                buf = _pio.BytesIO()
                img.save(buf, format="PNG", optimize=True)
                raw = buf.getvalue()
                logger.info(f"Cloudflare: resized to {width}x{height}, {len(raw)} bytes")
            return raw
        except ImportError:
            logger.info("Cloudflare: Pillow not available — returning native 1024x1024 PNG")
            return raw

    except requests.exceptions.Timeout:
        logger.warning("Cloudflare: request timed out after 90s")
        return None
    except Exception as e:
        logger.warning(f"Cloudflare image gen failed: {e}")
        return None


def _generate_image_pollinations(prompt, width=512, height=512, model="flux", seed=-1):
    """Pollinations.AI - free, no key, real AI image generation (Stable Diffusion Flux)."""
    import urllib.parse as _up
    encoded = _up.quote(prompt, safe="")
    # Keep params minimal - avoid 'enhance' which triggers 402
    params = [
        f"width={min(width, 1536)}",
        f"height={min(height, 1536)}",
        f"nologo=true",
    ]
    if seed >= 0:
        params.append(f"seed={seed}")
    param_str = "&".join(params)
    url = f"https://image.pollinations.ai/prompt/{encoded}?{param_str}"
    # Use browser-like headers to avoid 402 (Pollinations checks User-Agent)
    headers = {
        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36",
        "Accept": "image/webp,image/apng,image/*,*/*;q=0.8",
        "Accept-Language": "en-US,en;q=0.9",
        "Referer": "https://image.pollinations.ai/",
        "Origin": "https://image.pollinations.ai",
    }
    try:
        resp = requests.get(url, timeout=60, headers=headers)
        ct = resp.headers.get("content-type", "")
        if resp.status_code == 200 and "image" in ct:
            logger.info(f"Pollinations: {len(resp.content)} bytes")
            return resp.content
        logger.warning(f"Pollinations {resp.status_code}: {ct}")
    except Exception as e:
        logger.warning(f"Pollinations failed: {e}")
    return None


def _generate_image_hf(prompt, negative_prompt="", width=512, height=512):
    """HuggingFace Inference API - secondary source."""
    hf_token = os.getenv("HUGGINGFACE_API_KEY", "").strip()
    headers  = {"Content-Type": "application/json"}
    if hf_token:
        headers["Authorization"] = f"Bearer {hf_token}"
    payload = {
        "inputs": prompt,
        "parameters": {"negative_prompt": negative_prompt or "blurry, low quality",
                        "width": min(width,1024), "height": min(height,1024),
                        "num_inference_steps": 25, "guidance_scale": 7.5},
        "options": {"wait_for_model": True, "use_cache": False},
    }
    for url in [_HF_API_URL, _HF_FAST_URL]:
        try:
            resp = requests.post(url, headers=headers, json=payload, timeout=90)
            if resp.status_code == 200 and resp.headers.get("content-type","").startswith("image"):
                logger.info(f"HF image: {len(resp.content)} bytes from {url.split('/')[-1]}")
                return resp.content
        except Exception as e:
            logger.warning(f"HF failed {url}: {e}")
    return None


def _generate_image_stability(prompt, negative_prompt='', width=512, height=512):
    """Stability AI stable-image-core — third-tier provider."""
    import random as _random
    stability_key = os.getenv("STABILITY_API_KEY", "").strip()
    if not stability_key:
        return None
    # Map width/height to supported aspect_ratio string
    if width == height:
        aspect_ratio = "1:1"
    elif width > height * 1.5:
        aspect_ratio = "16:9"
    elif height > width * 1.5:
        aspect_ratio = "9:16"
    elif width > height:
        aspect_ratio = "3:2"
    else:
        aspect_ratio = "2:3"
    url = "https://api.stability.ai/v2beta/stable-image/generate/core"
    headers = {
        "Authorization": f"Bearer {stability_key}",
        "Accept": "image/png",
    }
    files = {
        "prompt":          (None, prompt),
        "negative_prompt": (None, negative_prompt or ""),
        "aspect_ratio":    (None, aspect_ratio),
        "output_format":   (None, "png"),
        "seed":            (None, str(_random.randint(0, 2147483647))),
    }
    try:
        resp = requests.post(url, headers=headers, files=files, timeout=90)
        if resp.status_code in (402, 429):
            logger.warning(f"Stability AI {resp.status_code}: quota/rate-limit")
            return None
        if resp.status_code != 200:
            logger.warning(f"Stability AI {resp.status_code}: {resp.text[:200]}")
            return None
        return resp.content
    except Exception as e:
        logger.warning(f"Stability AI image gen failed: {e}")
        return None


def _generate_image_local(prompt, width=512, height=512):
    """Local PIL gradient art — last resort when no APIs are reachable."""
    try:
        from PIL import Image, ImageDraw, ImageFilter
        import hashlib, colorsys, io as _io
        h = hashlib.md5(prompt.encode()).hexdigest()
        hue1 = int(h[:2], 16) / 255.0
        hue2 = (hue1 + 0.618) % 1.0
        def hsv2rgb(hv, s, v):
            return tuple(int(x * 255) for x in colorsys.hsv_to_rgb(hv % 1.0, s, v))
        c1, c2 = hsv2rgb(hue1, 0.72, 0.65), hsv2rgb(hue2, 0.72, 0.85)
        img  = Image.new("RGB", (width, height))
        draw = ImageDraw.Draw(img)
        for y in range(height):
            for x in range(width):
                t = (x / width + y / height) / 2
                draw.point((x, y), fill=tuple(int(c1[c]*(1-t)+c2[c]*t) for c in range(3)))
        for i in range(8):
            oc = hsv2rgb((hue1+i*0.12)%1.0, 0.9, 1.0)
            ox = int(h[i*4:i*4+2], 16) * width  // 255
            oy = int(h[i*4+2:i*4+4] if len(h)>i*4+4 else h[:2], 16) * height // 255
            r  = 10 + int(h[i*2:i*2+2], 16) % 40
            for dy in range(-r, r):
                for dx in range(-r, r):
                    if dx*dx+dy*dy <= r*r:
                        px, py = ox+dx, oy+dy
                        if 0 <= px < width and 0 <= py < height:
                            orig = img.getpixel((px, py))
                            a = 0.4*(1-(dx*dx+dy*dy)**0.5/r)
                            img.putpixel((px,py), tuple(int(orig[c]*(1-a)+oc[c]*a) for c in range(3)))
        img  = img.filter(ImageFilter.GaussianBlur(2))
        draw = ImageDraw.Draw(img)
        words, lines, cur = prompt.split(), [], []
        for w in words:
            if len(" ".join(cur+[w]))*10 < width-60: cur.append(w)
            else:
                if cur: lines.append(" ".join(cur))
                cur = [w]
        if cur: lines.append(" ".join(cur))
        y0 = (height - len(lines[:6])*32) // 2
        for i, ln in enumerate(lines[:6]):
            yp, xp = y0+i*32, width//2
            draw.text((xp+2,yp+2), ln, fill=(0,0,0), anchor="mm")
            draw.text((xp,yp),     ln, fill=(255,255,255), anchor="mm")
        draw.text((width-6,height-6), "ARVOS AI", fill=(255,255,255), anchor="rb")
        buf = _io.BytesIO()
        img.save(buf, format="PNG")
        logger.info(f"Local PIL image: {width}x{height}, {len(buf.getvalue())} bytes")
        return buf.getvalue()
    except Exception as e:
        logger.error(f"Local image gen failed: {e}")
        return None


@app.route('/api/generate-image', methods=['POST'])
def generate_image():
    """
    Generate AI images. Priority: Pollinations.AI > HuggingFace > Local PIL.
    Body: {prompt, negative_prompt, width, height, num_images, conversation_id, style_suffix}
    """
    data            = request.get_json() or {}
    prompt          = (data.get("prompt") or "").strip()
    negative_prompt = (data.get("negative_prompt") or "").strip()
    width           = max(256, min(int(data.get("width",   512)), 1536))
    height          = max(256, min(int(data.get("height",  512)), 1536))
    num_images      = max(1,   min(int(data.get("num_images", 1)),  4))
    conv_id         = (data.get("conversation_id") or "").strip()
    style_suffix    = (data.get("style_suffix") or "").strip()

    if not prompt:
        return jsonify({"error": "Prompt is required"}), 400

    final_prompt = prompt
    if style_suffix and style_suffix.lower() not in prompt.lower():
        final_prompt = f"{prompt}, {style_suffix}"

    import base64 as b64m

    generated_images = []
    errors = []

    # Strategy 1: Cloudflare FLUX
    cf_account_id = os.getenv("CF_ACCOUNT_ID", "").strip()
    cf_api_token  = os.getenv("CF_API_TOKEN",  "").strip()
    # Belt-and-suspenders: read .env directly if env vars not in process environment
    if not cf_account_id or not cf_api_token:
        try:
            env_path = os.path.join(os.path.dirname(os.path.abspath(__file__)), ".env")
            if os.path.exists(env_path):
                with open(env_path, "r", encoding="utf-8") as fh:
                    for line in fh:
                        line = line.strip()
                        if line.startswith("#") or "=" not in line:
                            continue
                        k, v = line.split("=", 1)
                        k, v = k.strip(), v.strip().strip('"').strip("'")
                        if k == "CF_ACCOUNT_ID" and not cf_account_id:
                            cf_account_id = v
                            os.environ["CF_ACCOUNT_ID"] = v
                        elif k == "CF_API_TOKEN" and not cf_api_token:
                            cf_api_token = v
                            os.environ["CF_API_TOKEN"] = v
        except Exception as _e:
            logger.warning(f"generate_image: could not read .env: {_e}")

    if cf_account_id and cf_api_token:
        logger.info(f"Image gen: using Cloudflare FLUX for {num_images} image(s)")
        for i in range(num_images):
            img_b = _generate_image_cloudflare(final_prompt, width, height)
            if img_b:
                b64 = b64m.b64encode(img_b).decode()
                generated_images.append({"b64": b64, "url": f"data:image/png;base64,{b64}",
                                          "size": len(img_b), "source": "cloudflare", "model": "flux-1-schnell"})
            else:
                errors.append(f"Cloudflare image {i+1} failed")
    else:
        logger.info("Image gen: Cloudflare keys not found — skipping to Pollinations")

    # Strategy 2: Pollinations.AI (run if Cloudflare produced nothing)
    if not generated_images:
        logger.info(f"Image gen: Cloudflare produced nothing — trying Pollinations for {num_images} image(s)")
        for i in range(num_images):
            seed  = abs(hash(final_prompt) + i * 1337) % (2**31)
            model = _POLLINATIONS_MODELS[i % len(_POLLINATIONS_MODELS)] if num_images > 1 else "flux"
            img_b = _generate_image_pollinations(final_prompt, width, height, model=model, seed=seed)
            if img_b:
                mime = "image/jpeg" if img_b[:2] == b"\xff\xd8" else "image/png"
                b64  = b64m.b64encode(img_b).decode()
                generated_images.append({"b64": b64, "url": f"data:{mime};base64,{b64}",
                                          "size": len(img_b), "source": "pollinations", "model": model})
            else:
                errors.append(f"Pollinations image {i+1} failed")

    # Strategy 3: Stability AI (run if still nothing)
    if not generated_images:
        stability_key = os.getenv("STABILITY_API_KEY", "").strip()
        if stability_key:
            for i in range(num_images):
                img_b = _generate_image_stability(final_prompt, negative_prompt, width, height)
                if img_b:
                    b64 = b64m.b64encode(img_b).decode()
                    generated_images.append({"b64": b64, "url": f"data:image/png;base64,{b64}",
                                              "size": len(img_b), "source": "stability", "model": "stable-image-core"})
                else:
                    errors.append(f"Stability AI image {i+1} failed")

    # Strategy 4: Local PIL (last resort, clearly marked as placeholder)
    if not generated_images:
        logger.warning("Image gen: ALL real providers failed — falling back to LOCAL PIL placeholder")
        for i in range(num_images):
            img_b = _generate_image_local(final_prompt, width, height)
            if img_b:
                b64 = b64m.b64encode(img_b).decode()
                generated_images.append({"b64": b64, "url": f"data:image/png;base64,{b64}",
                                          "size": len(img_b), "source": "local", "model": "pil",
                                          "is_placeholder": True})
            else:
                errors.append(f"Local fallback {i+1} failed")

    if not generated_images:
        return jsonify({"error": "All image generation methods failed. Please try again.",
                        "errors": errors}), 503

    # Save to DB
    if conv_id and generated_images:
        now_s = datetime.datetime.now().isoformat()
        try:
            with _db() as con:
                if not con.execute("SELECT id FROM conversations WHERE id=?", (conv_id,)).fetchone():
                    con.execute("INSERT INTO conversations (id,title,user_id,created_at,updated_at) VALUES (?,?,?,?,?)",
                                (conv_id, f"Image: {prompt[:50]}", get_user_id(), now_s, now_s))
                con.execute("INSERT INTO messages (id,conversation_id,role,content,source,image_data,created_at) VALUES (?,?,?,?,?,?,?)",
                            (str(uuid.uuid4()), conv_id, 'user', f"Generate: {prompt}", 'user', None, now_s))
                for gi in generated_images:
                    con.execute("INSERT INTO messages (id,conversation_id,role,content,source,image_data,created_at) VALUES (?,?,?,?,?,?,?)",
                                (str(uuid.uuid4()), conv_id, 'assistant', f"[Image] {prompt}", 'image_gen', gi["b64"], now_s))
                con.execute("UPDATE conversations SET updated_at=? WHERE id=?", (now_s, conv_id))
        except Exception as e:
            logger.error(f"Image gen DB save: {e}")

    # Save generation history
    try:
        with _db() as con:
            con.execute(
                "INSERT INTO image_generation_history "
                "(id, prompt, enhanced_prompt, width, height, style, provider, model, created_at, user_id, conversation_id, image_count) "
                "VALUES (?,?,?,?,?,?,?,?,?,?,?,?)",
                (
                    str(uuid.uuid4()),
                    prompt,
                    final_prompt,
                    width,
                    height,
                    style_suffix or "",
                    generated_images[0].get("source", "unknown"),
                    generated_images[0].get("model", "unknown"),
                    datetime.datetime.now().isoformat(),
                    get_user_id(),
                    conv_id or "",
                    len(generated_images),
                )
            )
    except Exception as e:
        logger.error(f"Image history DB save: {e}")

    log_activity(
        act_type='image',
        command=f"Generate image: {prompt[:100]}",
        response=f"Generated {len(generated_images)} image(s) via {generated_images[0].get('source','?')}",
        source='image_gen',
    )
    return jsonify({"images": generated_images, "count": len(generated_images),
                    "prompt": prompt, "final_prompt": final_prompt,
                    "source": generated_images[0].get("source","?"), "errors": errors})


@app.route('/api/image-history', methods=['GET'])
def get_image_history():
    try:
        with _db() as con:
            rows = con.execute(
                "SELECT id, prompt, width, height, style, provider, model, created_at, image_count "
                "FROM image_generation_history "
                "WHERE user_id=? ORDER BY created_at DESC LIMIT 50",
                (get_user_id(),)
            ).fetchall()
        history = [
            {"id": r[0], "prompt": r[1], "width": r[2], "height": r[3],
             "style": r[4], "provider": r[5], "model": r[6],
             "created_at": r[7], "image_count": r[8]}
            for r in rows
        ]
        return jsonify({"history": history})
    except Exception as e:
        logger.error(f"Image history fetch: {e}")
        return jsonify({"history": [], "error": str(e)})


@app.route('/api/image-providers', methods=['GET'])
def get_image_providers():
    cf_account_id = os.getenv("CF_ACCOUNT_ID", "").strip()
    cf_api_token  = os.getenv("CF_API_TOKEN",  "").strip()
    stability_key = os.getenv("STABILITY_API_KEY", "").strip()
    cloudflare_ok = bool(cf_account_id and cf_api_token)
    stability_ok  = bool(stability_key)
    primary = "cloudflare" if cloudflare_ok else "pollinations"
    return jsonify({
        "providers": {
            "cloudflare":   cloudflare_ok,
            "pollinations": True,
            "stability_ai": stability_ok,
            "local":        True,
        },
        "primary": primary,
    })



# ═══════════════════════════════════════════════════════════════

def get_birth_chart(name: str, year: int, month: int, day: int,
                    hour: int, minute: int, city: str, nation: str = "IN") -> dict:
    """
    Calculate a real natal birth chart using kerykeion v6.
    Returns a structured dict with planetary positions, houses, aspects.
    """
    try:
        from kerykeion import AstrologicalSubjectFactory

        s = AstrologicalSubjectFactory.from_birth_data(
            name=name, year=year, month=month, day=day,
            hour=hour, minute=minute,
            city=city, nation=nation
        )

        # Collect planets
        planet_keys = [
            'sun','moon','mercury','venus','mars',
            'jupiter','saturn','uranus','neptune','pluto',
            'mean_node','true_node','chiron'
        ]
        planets = []
        for key in planet_keys:
            obj = getattr(s, key, None)
            if obj and obj.get('name'):
                planets.append({
                    "name":     obj['name'],
                    "sign":     obj['sign'],
                    "deg":      round(obj.get('position', 0), 2),
                    "house":    obj.get('house', ''),
                    "retrograde": obj.get('retrograde', False)
                })

        # Houses (ascendant to 12th)
        houses = []
        for i in range(1, 13):
            h = getattr(s, f"house_{i}th" if i > 1 else "first_house", None)
            if not h:
                h = getattr(s, f"{['first','second','third','fourth','fifth','sixth','seventh','eighth','ninth','tenth','eleventh','twelfth'][i-1]}_house", None)
            if h:
                houses.append({"number": i, "sign": h.get('sign',''), "deg": round(h.get('position',0),2)})

        return {
            "ok":      True,
            "name":    name,
            "birth":   f"{day:02d}/{month:02d}/{year} {hour:02d}:{minute:02d}",
            "city":    city,
            "sun":     s.sun.get('sign',''),
            "moon":    s.moon.get('sign',''),
            "asc":     s.first_house.get('sign',''),
            "planets": planets,
            "houses":  houses,
        }
    except Exception as e:
        logger.error(f"Kerykeion error: {e}")
        return {"ok": False, "error": str(e)}


ASTRO_SYSTEM_PROMPT = """You are ARVOS in Astrologer Mode — a knowledgeable, compassionate Vedic and Western astrology guide.

RULES:
- Base ALL planetary positions on the calculated birth chart data provided in [BIRTH CHART DATA] — never invent positions
- Give personalized, specific interpretations using the actual chart data
- Mention exact signs, degrees and houses from the provided data
- Be warm, insightful and thoughtful — not generic horoscope copy
- When asked about compatibility, request the partner's birth details if not provided
- Acknowledge the limits of astrology — it is guidance, not destiny
- Keep responses conversational and under 200 words unless the user asks for a full report
- Today's real date/time is injected below — use it for transits and timing"""


def SYSTEM_PROMPT_WITH_TIME(user_id: str | None = None) -> str:
    """Build system prompt with current time and any stored user memories."""
    try:
        import pytz
        ist = pytz.timezone("Asia/Kolkata")
        now = datetime.datetime.now(ist)
        time_str = now.strftime("%A, %B %d, %Y %I:%M %p IST (UTC+5:30)")
    except Exception:
        ist_offset = datetime.datetime.utcnow() + datetime.timedelta(hours=5, minutes=30)
        time_str = ist_offset.strftime("%A, %B %d, %Y %I:%M %p IST")

    prompt = SYSTEM_PROMPT + f"\n\n[CURRENT DATE & TIME: {time_str}]"

    # Inject stored memories so the AI can recall them naturally
    uid = user_id or get_user_id()
    mem_ctx = build_memory_context(uid)
    if mem_ctx:
        prompt += mem_ctx

    return prompt


@app.route('/api/astrology/chart', methods=['POST'])
def astrology_chart():
    """
    Calculate and return a birth chart.
    Body: {name, year, month, day, hour, minute, city, nation}
    """
    data   = request.get_json() or {}
    name   = data.get('name', 'Person')
    year   = int(data.get('year', 1990))
    month  = int(data.get('month', 1))
    day    = int(data.get('day', 1))
    hour   = int(data.get('hour', 12))
    minute = int(data.get('minute', 0))
    city   = data.get('city', 'New Delhi')
    nation = data.get('nation', 'IN')

    chart = get_birth_chart(name, year, month, day, hour, minute, city, nation)
    return jsonify(chart)


@app.route('/api/astrology/chat', methods=['POST'])
def astrology_chat():
    """
    Astrology-aware chat endpoint.
    Body: {message, chart_data (optional — full chart dict), conversation_id (optional)}
    Returns streaming SSE just like /api/chat/stream.
    """
    data           = request.get_json() or {}
    user_message   = (data.get('message') or '').strip()
    chart_data     = data.get('chart_data')     # pre-calculated chart dict
    birth_info     = data.get('birth_info')     # raw birth details for first-time calc
    conv_id        = data.get('conversation_id') or ''

    if not user_message:
        return jsonify({"error": "No message provided"}), 400

    # Build chart context string
    chart_ctx = ""
    if chart_data and chart_data.get('ok'):
        planets_str = "\n".join(
            f"  {p['name']}: {p['sign']} {p['deg']}° House {p['house']}" +
            (" (Rx)" if p.get('retrograde') else "")
            for p in chart_data.get('planets', [])
        )
        chart_ctx = f"""
[BIRTH CHART DATA for {chart_data.get('name','Unknown')}]
Birth: {chart_data.get('birth','')}  City: {chart_data.get('city','')}
Sun: {chart_data.get('sun','')}  Moon: {chart_data.get('moon','')}  Ascendant: {chart_data.get('asc','')}
Planetary Positions:
{planets_str}
[Use this real calculated data for all interpretations — do not invent positions]
"""
    elif birth_info:
        chart_ctx = f"[User's birth details: {birth_info}. Calculate and interpret their chart.]"

    # Load conversation history if conv_id given
    hist_msgs = []
    if conv_id:
        try:
            with _db() as con:
                prior = con.execute(
                    "SELECT role, content FROM messages WHERE conversation_id=? ORDER BY created_at DESC LIMIT 20",
                    (conv_id,)
                ).fetchall()
            hist_msgs = [{"role": r["role"], "content": r["content"]} for r in reversed(prior)]
        except Exception:
            pass

    # Compose system + context
    system_content = ASTRO_SYSTEM_PROMPT + f"\n[CURRENT DATE & TIME: {_now_ist_str()}]"
    if chart_ctx:
        system_content += f"\n{chart_ctx}"

    messages = [{"role": "system", "content": system_content}]
    messages += hist_msgs
    messages.append({"role": "user", "content": user_message})

    # Capture user_id before entering the streaming generator (request context not available inside)
    astro_uid = get_user_id()

    def generate():
        full = ""
        for token in call_llm_stream(messages):
            full += token
            yield f"data: {json.dumps({'content': token, 'done': False})}\n\n"

        # Save to DB if conv_id
        if conv_id:
            now_s = datetime.datetime.now().isoformat()
            try:
                with _db() as con:
                    # Ensure conversation exists, owned by this user
                    if not con.execute("SELECT id FROM conversations WHERE id=?", (conv_id,)).fetchone():
                        con.execute(
                            "INSERT INTO conversations (id,title,user_id,created_at,updated_at) VALUES (?,?,?,?,?)",
                            (conv_id, "Astrology Chat", astro_uid, now_s, now_s)
                        )
                    mid_u = str(uuid.uuid4())
                    mid_a = str(uuid.uuid4())
                    con.execute(
                        "INSERT INTO messages (id,conversation_id,role,content,source,created_at) VALUES (?,?,?,?,?,?)",
                        (mid_u, conv_id, 'user', user_message, 'user', now_s)
                    )
                    con.execute(
                        "INSERT INTO messages (id,conversation_id,role,content,source,created_at) VALUES (?,?,?,?,?,?)",
                        (mid_a, conv_id, 'assistant', full, 'astrology', now_s)
                    )
                    con.execute("UPDATE conversations SET updated_at=? WHERE id=?", (now_s, conv_id))
                    msg_count = con.execute(
                        "SELECT COUNT(*) FROM messages WHERE conversation_id=?", (conv_id,)
                    ).fetchone()[0]
                if msg_count <= 2:
                    ctx_msgs = [{"role": "user", "content": user_message}, {"role": "assistant", "content": full}]
                    new_title = generate_conversation_title(ctx_msgs, user_message, astro_uid)
                    with _db() as con:
                        con.execute("UPDATE conversations SET title=? WHERE id=?", (new_title, conv_id))
            except Exception as e:
                logger.error(f"astrology_chat DB save: {e}")

        yield f"data: {json.dumps({'content': '', 'done': True})}\n\n"

    resp = Response(generate(), mimetype='text/event-stream')
    resp.headers['X-Accel-Buffering'] = 'no'
    resp.headers['Cache-Control']     = 'no-cache'
    return resp


def _now_ist_str() -> str:
    try:
        import pytz
        ist = pytz.timezone("Asia/Kolkata")
        return datetime.datetime.now(ist).strftime("%A, %B %d, %Y %I:%M %p IST")
    except Exception:
        ist = datetime.datetime.utcnow() + datetime.timedelta(hours=5, minutes=30)
        return ist.strftime("%A, %B %d, %Y %I:%M %p IST")


# ── Also patch /api/chat/stream and /api/chat to inject real time ──
# (already done via SYSTEM_PROMPT_WITH_TIME — patch the streaming endpoint)


# ═══════════════════════════════════════════════════════════════
# SPOTIFY INTEGRATION
# OAuth PKCE + Web API endpoints for search, player, playlists
# ═══════════════════════════════════════════════════════════════

import hashlib
import base64 as _b64
import secrets
import urllib.parse as _urlparse
import threading as _threading

SPOTIFY_CLIENT_ID     = os.getenv("SPOTIFY_CLIENT_ID", "")
SPOTIFY_CLIENT_SECRET = os.getenv("SPOTIFY_CLIENT_SECRET", "")
SPOTIFY_REDIRECT_URI  = os.getenv("SPOTIFY_REDIRECT_URI", "http://127.0.0.1:5000/api/spotify/callback")
SPOTIFY_SCOPES = (
    "user-read-private user-read-email "
    "user-library-read user-library-modify "
    "playlist-read-private playlist-read-collaborative "
    "user-read-playback-state user-modify-playback-state "
    "user-read-currently-playing streaming "
    "user-top-read user-read-recently-played"
)

# Token store: {state: {code_verifier, tokens, ...}} — persisted to disk so restarts don't log users out
_SPOTIFY_SESSIONS_FILE = os.path.join(os.path.dirname(__file__), ".spotify_sessions.json")
_spotify_lock = _threading.Lock()

def _load_spotify_sessions() -> dict:
    try:
        if os.path.exists(_SPOTIFY_SESSIONS_FILE):
            with open(_SPOTIFY_SESSIONS_FILE, "r") as f:
                return json.load(f)
    except Exception:
        pass
    return {}

def _save_spotify_sessions(sessions: dict) -> None:
    try:
        with open(_SPOTIFY_SESSIONS_FILE, "w") as f:
            json.dump(sessions, f)
    except Exception as e:
        logger.error(f"Could not save Spotify sessions: {e}")

_spotify_sessions: dict = _load_spotify_sessions()

# Client Credentials token cache (for public search without user login)
_sp_cc_token: dict = {"token": None, "expires_at": 0.0}
_sp_cc_lock = _threading.Lock()


def _get_cc_token() -> str | None:
    """Get a Spotify Client Credentials token (for search without user auth)."""
    import time
    with _sp_cc_lock:
        if _sp_cc_token["token"] and time.time() < _sp_cc_token["expires_at"] - 30:
            return _sp_cc_token["token"]
        if not SPOTIFY_CLIENT_ID or not SPOTIFY_CLIENT_SECRET:
            return None
        try:
            resp = requests.post(
                "https://accounts.spotify.com/api/token",
                data={"grant_type": "client_credentials"},
                auth=(SPOTIFY_CLIENT_ID, SPOTIFY_CLIENT_SECRET),
                timeout=10,
            )
            if resp.ok:
                data = resp.json()
                _sp_cc_token["token"] = data["access_token"]
                _sp_cc_token["expires_at"] = time.time() + data["expires_in"]
                return _sp_cc_token["token"]
        except Exception as e:
            logger.error(f"Spotify CC token error: {e}")
        return None


def _refresh_user_token(session_id: str) -> str | None:
    """Refresh a user's Spotify access token using their refresh token."""
    import time
    with _spotify_lock:
        sess = _spotify_sessions.get(session_id, {})
    refresh_token = sess.get("refresh_token")
    if not refresh_token:
        return None
    try:
        resp = requests.post(
            "https://accounts.spotify.com/api/token",
            data={"grant_type": "refresh_token", "refresh_token": refresh_token},
            auth=(SPOTIFY_CLIENT_ID, SPOTIFY_CLIENT_SECRET),
            timeout=10,
        )
        if resp.ok:
            data = resp.json()
            with _spotify_lock:
                _spotify_sessions[session_id].update({
                    "access_token": data["access_token"],
                    "expires_at": time.time() + data.get("expires_in", 3600),
                    "refresh_token": data.get("refresh_token", refresh_token),
                })
            _save_spotify_sessions(_spotify_sessions)
            return data["access_token"]
    except Exception as e:
        logger.error(f"Spotify token refresh error: {e}")
    return None


def _get_user_token(session_id: str) -> str | None:
    """Return a valid user access token, refreshing if needed."""
    import time
    with _spotify_lock:
        sess = _spotify_sessions.get(session_id, {})
    if not sess:
        return None
    if time.time() < sess.get("expires_at", 0) - 30:
        return sess.get("access_token")
    return _refresh_user_token(session_id)


def _sp_get(endpoint: str, session_id: str = "", params: dict | None = None, use_cc: bool = False) -> tuple:
    """Make an authenticated Spotify API GET request. Returns (data, error)."""
    token = None
    if session_id:
        token = _get_user_token(session_id)
    if not token and use_cc:
        token = _get_cc_token()
    if not token:
        return None, "Not authenticated with Spotify"
    try:
        url = endpoint if endpoint.startswith("http") else f"https://api.spotify.com/v1{endpoint}"
        resp = requests.get(url, headers={"Authorization": f"Bearer {token}"}, params=params or {}, timeout=10)
        if resp.status_code == 204:
            return {}, None
        if resp.ok:
            return resp.json(), None
        return None, f"Spotify API error {resp.status_code}: {resp.text[:200]}"
    except Exception as e:
        return None, str(e)


def _sp_put(endpoint: str, session_id: str, body: dict | None = None) -> tuple:
    """Make an authenticated Spotify API PUT request."""
    token = _get_user_token(session_id)
    if not token:
        return None, "Not authenticated with Spotify"
    try:
        url = f"https://api.spotify.com/v1{endpoint}"
        resp = requests.put(url, headers={"Authorization": f"Bearer {token}", "Content-Type": "application/json"},
                            json=body or {}, timeout=10)
        if resp.status_code in (200, 204):
            return {}, None
        return None, f"Spotify API error {resp.status_code}: {resp.text[:200]}"
    except Exception as e:
        return None, str(e)


def _sp_post(endpoint: str, session_id: str, body: dict | None = None) -> tuple:
    """Make an authenticated Spotify API POST request."""
    token = _get_user_token(session_id)
    if not token:
        return None, "Not authenticated with Spotify"
    try:
        url = f"https://api.spotify.com/v1{endpoint}"
        resp = requests.post(url, headers={"Authorization": f"Bearer {token}", "Content-Type": "application/json"},
                             json=body or {}, timeout=10)
        if resp.status_code in (200, 204):
            return {}, None
        return None, f"Spotify API error {resp.status_code}: {resp.text[:200]}"
    except Exception as e:
        return None, str(e)


# ── OAuth PKCE helpers ────────────────────────────────────────

def _pkce_challenge(verifier: str) -> str:
    digest = hashlib.sha256(verifier.encode()).digest()
    return _b64.urlsafe_b64encode(digest).rstrip(b"=").decode()


@app.route("/api/spotify/auth-url", methods=["GET"])
def spotify_auth_url():
    """Generate a Spotify OAuth PKCE login URL."""
    if not SPOTIFY_CLIENT_ID:
        return jsonify({"error": "SPOTIFY_CLIENT_ID not configured in backend/.env"}), 500

    code_verifier = secrets.token_urlsafe(64)
    code_challenge = _pkce_challenge(code_verifier)
    state = secrets.token_urlsafe(16)

    with _spotify_lock:
        _spotify_sessions[state] = {"code_verifier": code_verifier}
    _save_spotify_sessions(_spotify_sessions)

    params = {
        "response_type":         "code",
        "client_id":             SPOTIFY_CLIENT_ID,
        "scope":                 SPOTIFY_SCOPES,
        "redirect_uri":          SPOTIFY_REDIRECT_URI,
        "state":                 state,
        "code_challenge_method": "S256",
        "code_challenge":        code_challenge,
    }
    url = "https://accounts.spotify.com/authorize?" + _urlparse.urlencode(params)
    return jsonify({"url": url, "state": state})


@app.route("/api/spotify/callback", methods=["GET"])
def spotify_callback():
    """Handle Spotify OAuth callback, exchange code for tokens."""
    import time
    code  = request.args.get("code")
    state = request.args.get("state")
    error = request.args.get("error")

    if error:
        return f"<html><body><script>window.opener.postMessage({{type:'spotify_error',error:'{error}'}}, '*');window.close();</script></body></html>"

    with _spotify_lock:
        sess = _spotify_sessions.get(state, {})

    if not sess:
        return "<html><body><script>window.opener.postMessage({type:'spotify_error',error:'invalid_state'}, '*');window.close();</script></body></html>"

    code_verifier = sess.get("code_verifier", "")
    try:
        resp = requests.post(
            "https://accounts.spotify.com/api/token",
            data={
                "grant_type":    "authorization_code",
                "code":          code,
                "redirect_uri":  SPOTIFY_REDIRECT_URI,
                "client_id":     SPOTIFY_CLIENT_ID,
                "code_verifier": code_verifier,
            },
            timeout=15,
        )
        if not resp.ok:
            return f"<html><body><script>window.opener.postMessage({{type:'spotify_error',error:'{resp.text[:100]}'}}, '*');window.close();</script></body></html>"

        tokens = resp.json()
        with _spotify_lock:
            _spotify_sessions[state].update({
                "access_token":  tokens["access_token"],
                "refresh_token": tokens.get("refresh_token", ""),
                "expires_at":    time.time() + tokens.get("expires_in", 3600),
                "token_type":    tokens.get("token_type", "Bearer"),
                "scope":         tokens.get("scope", ""),
            })
        _save_spotify_sessions(_spotify_sessions)

        # Postmessage to opener window so the frontend can store session_id = state
        return f"""<html><body>
<p>Spotify connected! You can close this window.</p>
<script>
  window.opener && window.opener.postMessage(
    {{type:'spotify_auth_success', session_id:'{state}', token:'{tokens['access_token']}'}}, '*'
  );
  setTimeout(()=>window.close(), 1000);
</script></body></html>"""
    except Exception as e:
        logger.error(f"Spotify callback error: {e}")
        return f"<html><body><script>window.opener.postMessage({{type:'spotify_error',error:'{str(e)[:100]}'}}, '*');window.close();</script></body></html>"


@app.route("/api/spotify/token", methods=["GET"])
def spotify_get_token():
    """Return a fresh access token for the given session_id (used by Web Playback SDK)."""
    session_id = request.args.get("session_id", "")
    if not session_id:
        return jsonify({"error": "session_id required"}), 400
    token = _get_user_token(session_id)
    if not token:
        return jsonify({"error": "No valid token — please log in again"}), 401
    return jsonify({"access_token": token})


@app.route("/api/spotify/me", methods=["GET"])
def spotify_me():
    """Get current Spotify user profile."""
    session_id = request.args.get("session_id", "")
    data, err = _sp_get("/me", session_id=session_id)
    if err:
        return jsonify({"error": err}), 401 if "authenticated" in err else 502
    return jsonify(data)


@app.route("/api/spotify/validate-session", methods=["GET"])
def spotify_validate_session():
    """Check if a session_id has a valid token. Returns {valid: bool}."""
    session_id = request.args.get("session_id", "")
    if not session_id:
        return jsonify({"valid": False})
    token = _get_user_token(session_id)
    return jsonify({"valid": bool(token)})


@app.route("/api/spotify/search", methods=["GET"])
def spotify_search():
    """
    Search Spotify for tracks, albums, artists, playlists.
    GET /api/spotify/search?q=...&type=track,album,artist&limit=20&session_id=...
    """
    q          = request.args.get("q", "").strip()
    stype      = request.args.get("type", "track")
    limit      = min(int(request.args.get("limit", 20)), 50)
    session_id = request.args.get("session_id", "")
    offset     = int(request.args.get("offset", 0))

    if not q:
        return jsonify({"error": "Query required"}), 400

    data, err = _sp_get("/search", session_id=session_id, use_cc=True,
                        params={"q": q, "type": stype, "limit": limit, "offset": offset})
    if err:
        # Provide a clear, actionable message for Spotify dev-mode 403
        if "403" in str(err) and ("premium" in str(err).lower() or "subscription" in str(err).lower()):
            msg = (
                "Spotify search is restricted because your Developer App is in Development Mode. "
                "To fix this:\n"
                "1. Go to Spotify Developer Dashboard → your app → Settings → User Management\n"
                "2. Add your Spotify account email as a test user, then log in with Spotify above.\n"
                "   OR\n"
                "3. Apply for Extended Quota Mode in the Spotify Developer Dashboard to allow any user."
            )
            return jsonify({"error": msg, "spotify_dev_mode": True, "original_error": str(err)}), 403
        return jsonify({"error": err}), 502

    # Normalise track results for easy frontend consumption
    results: dict = {}
    if "tracks" in data:
        results["tracks"] = [_format_track(t) for t in data["tracks"].get("items", []) if t]
        results["tracks_total"] = data["tracks"].get("total", 0)
    if "artists" in data:
        results["artists"] = [
            {"id": a["id"], "name": a["name"],
             "image": (a.get("images") or [{}])[0].get("url", ""),
             "followers": a.get("followers", {}).get("total", 0),
             "genres": a.get("genres", []),
             "popularity": a.get("popularity", 0)}
            for a in data["artists"].get("items", []) if a
        ]
    if "albums" in data:
        results["albums"] = [
            {"id": a["id"], "name": a["name"],
             "artist": ", ".join(x["name"] for x in a.get("artists", [])),
             "image": (a.get("images") or [{}])[0].get("url", ""),
             "release_date": a.get("release_date", ""),
             "total_tracks": a.get("total_tracks", 0),
             "uri": a.get("uri", "")}
            for a in data["albums"].get("items", []) if a
        ]
    if "playlists" in data:
        results["playlists"] = [
            {"id": p["id"], "name": p["name"],
             "owner": p.get("owner", {}).get("display_name", ""),
             "image": (p.get("images") or [{}])[0].get("url", ""),
             "tracks_total": p.get("tracks", {}).get("total", 0),
             "uri": p.get("uri", ""),
             "external_url": p.get("external_urls", {}).get("spotify", "")}
            for p in data["playlists"].get("items", []) if p
        ]
    return jsonify(results)


def _format_track(t: dict) -> dict:
    if not t:
        return {}
    album = t.get("album", {})
    return {
        "id":          t.get("id", ""),
        "name":        t.get("name", ""),
        "artist":      ", ".join(a["name"] for a in t.get("artists", [])),
        "album":       album.get("name", ""),
        "duration_ms": t.get("duration_ms", 0),
        "image":       (album.get("images") or [{}])[0].get("url", ""),
        "preview_url": t.get("preview_url") or "",
        "uri":         t.get("uri", ""),
        "external_url": t.get("external_urls", {}).get("spotify", ""),
        "explicit":    t.get("explicit", False),
        "popularity":  t.get("popularity", 0),
    }


@app.route("/api/spotify/playlists", methods=["GET"])
def spotify_playlists():
    """Get current user's playlists."""
    session_id = request.args.get("session_id", "")
    limit      = min(int(request.args.get("limit", 20)), 50)
    data, err  = _sp_get("/me/playlists", session_id=session_id, params={"limit": limit})
    if err:
        return jsonify({"error": err}), 401 if "authenticated" in err else 502
    playlists = [
        {"id": p["id"], "name": p["name"],
         "owner": p.get("owner", {}).get("display_name", ""),
         "image": (p.get("images") or [{}])[0].get("url", ""),
         "tracks_total": p.get("tracks", {}).get("total", 0),
         "uri": p.get("uri", ""),
         "external_url": p.get("external_urls", {}).get("spotify", "")}
        for p in data.get("items", []) if p
    ]
    return jsonify({"playlists": playlists, "total": data.get("total", 0)})


@app.route("/api/spotify/playlist/<playlist_id>", methods=["GET"])
def spotify_playlist_tracks(playlist_id):
    """Get tracks in a playlist."""
    session_id = request.args.get("session_id", "")
    limit      = min(int(request.args.get("limit", 50)), 100)
    offset     = int(request.args.get("offset", 0))
    data, err  = _sp_get(f"/playlists/{playlist_id}/tracks", session_id=session_id,
                         use_cc=True, params={"limit": limit, "offset": offset,
                                              "fields": "items(track(id,name,artists,album,duration_ms,preview_url,uri,external_urls,explicit,popularity)),total,next"})
    if err:
        return jsonify({"error": err}), 502
    tracks = [_format_track(item["track"]) for item in data.get("items", []) if item and item.get("track")]
    return jsonify({"tracks": tracks, "total": data.get("total", 0), "has_more": bool(data.get("next"))})


@app.route("/api/spotify/recently-played", methods=["GET"])
def spotify_recently_played():
    """Get recently played tracks."""
    session_id = request.args.get("session_id", "")
    limit      = min(int(request.args.get("limit", 20)), 50)
    data, err  = _sp_get("/me/player/recently-played", session_id=session_id, params={"limit": limit})
    if err:
        return jsonify({"error": err}), 401 if "authenticated" in err else 502
    tracks = [_format_track(item["track"]) for item in data.get("items", []) if item.get("track")]
    return jsonify({"tracks": tracks})


@app.route("/api/spotify/top-tracks", methods=["GET"])
def spotify_top_tracks():
    """Get user's top tracks."""
    session_id   = request.args.get("session_id", "")
    time_range   = request.args.get("time_range", "medium_term")
    limit        = min(int(request.args.get("limit", 20)), 50)
    data, err    = _sp_get("/me/top/tracks", session_id=session_id,
                           params={"time_range": time_range, "limit": limit})
    if err:
        return jsonify({"error": err}), 401 if "authenticated" in err else 502
    return jsonify({"tracks": [_format_track(t) for t in data.get("items", []) if t]})


@app.route("/api/spotify/player", methods=["GET"])
def spotify_player_state():
    """Get current playback state."""
    session_id = request.args.get("session_id", "")
    data, err  = _sp_get("/me/player", session_id=session_id)
    if err:
        return jsonify({"error": err, "is_playing": False}), 200
    if not data:
        return jsonify({"is_playing": False, "device": None})
    item = data.get("item") or {}
    return jsonify({
        "is_playing":    data.get("is_playing", False),
        "progress_ms":   data.get("progress_ms", 0),
        "volume_percent": data.get("device", {}).get("volume_percent", 50),
        "device":        data.get("device"),
        "shuffle_state": data.get("shuffle_state", False),
        "repeat_state":  data.get("repeat_state", "off"),
        "track":         _format_track(item) if item else None,
    })


@app.route("/api/spotify/player/play", methods=["PUT"])
def spotify_play():
    """Start or resume playback. Body: {uris: [...], context_uri, offset, session_id}"""
    body       = request.get_json() or {}
    session_id = body.pop("session_id", "") or request.args.get("session_id", "")
    device_id  = body.pop("device_id", "") or request.args.get("device_id", "")
    endpoint   = "/me/player/play" + (f"?device_id={device_id}" if device_id else "")
    play_body  = {k: v for k, v in body.items() if k in ("uris", "context_uri", "offset", "position_ms")}
    _, err = _sp_put(endpoint, session_id=session_id, body=play_body)
    if err:
        return jsonify({"error": err}), 502
    uris = body.get("uris", [])
    track_label = uris[0] if uris else body.get("context_uri", "unknown")
    log_activity(act_type='media', command=f"Spotify play: {track_label}", response="Playback started", source='spotify')
    return jsonify({"success": True})
def spotify_pause():
    """Pause playback."""
    session_id = (request.get_json() or {}).get("session_id") or request.args.get("session_id", "")
    _, err = _sp_put("/me/player/pause", session_id=session_id)
    if err:
        return jsonify({"error": err}), 502
    return jsonify({"success": True})


@app.route("/api/spotify/player/next", methods=["POST"])
def spotify_next():
    """Skip to next track."""
    session_id = (request.get_json() or {}).get("session_id") or request.args.get("session_id", "")
    _, err = _sp_post("/me/player/next", session_id=session_id)
    if err:
        return jsonify({"error": err}), 502
    return jsonify({"success": True})


@app.route("/api/spotify/player/prev", methods=["POST"])
def spotify_prev():
    """Skip to previous track."""
    session_id = (request.get_json() or {}).get("session_id") or request.args.get("session_id", "")
    _, err = _sp_post("/me/player/previous", session_id=session_id)
    if err:
        return jsonify({"error": err}), 502
    return jsonify({"success": True})


@app.route("/api/spotify/player/volume", methods=["PUT"])
def spotify_volume():
    """Set playback volume."""
    body       = request.get_json() or {}
    session_id = body.get("session_id") or request.args.get("session_id", "")
    vol        = max(0, min(100, int(body.get("volume_percent", 50))))
    _, err = _sp_put(f"/me/player/volume?volume_percent={vol}", session_id=session_id)
    if err:
        return jsonify({"error": err}), 502
    return jsonify({"success": True})


@app.route("/api/spotify/player/seek", methods=["PUT"])
def spotify_seek():
    """Seek to position."""
    body         = request.get_json() or {}
    session_id   = body.get("session_id") or request.args.get("session_id", "")
    position_ms  = int(body.get("position_ms", 0))
    _, err = _sp_put(f"/me/player/seek?position_ms={position_ms}", session_id=session_id)
    if err:
        return jsonify({"error": err}), 502
    return jsonify({"success": True})


@app.route("/api/spotify/player/shuffle", methods=["PUT"])
def spotify_shuffle():
    """Toggle shuffle."""
    body       = request.get_json() or {}
    session_id = body.get("session_id") or request.args.get("session_id", "")
    state      = str(body.get("state", False)).lower()
    _, err = _sp_put(f"/me/player/shuffle?state={state}", session_id=session_id)
    if err:
        return jsonify({"error": err}), 502
    return jsonify({"success": True})


if __name__ == '__main__':
    print("ARVOS Production Backend v3.0")
    print("=" * 60)

    # Initialize memory
    initialize_memory()

    # Check if Ollama is available
    try:
        response = requests.get("http://localhost:11434/api/tags", timeout=10)
        if response.status_code == 200:
            models = response.json().get("models", [])
            phi3_mini_available = any("phi3:mini" in model.get("name", "") for model in models)
            if phi3_mini_available:
                print("[OK] Ollama is running with phi3:mini model")
            else:
                print("[WARNING] Ollama is running but phi3:mini model not found")
                print("   Run: ollama pull phi3:mini")
        else:
            print("[WARNING] Ollama is not responding properly")
    except requests.exceptions.Timeout:
        print("[WARNING] Ollama connection timeout (will retry during requests)")
    except Exception as e:
        print(f"[INFO] Ollama not running locally — Groq cloud fallback will handle AI requests")

    # Report Groq fallback status
    groq_key = os.getenv("GROQ_API_KEY", "").strip()
    if groq_key:
        print(f"[OK] Groq API key loaded — cloud AI fallback active")
    else:
        print(f"[WARNING] GROQ_API_KEY not set — AI will not work if Ollama is unavailable")

    print(f"\n[API] YouTube API Key:  {'OK' if YOUTUBE_API_KEY else 'MISSING'}")
    print(f"[API] News API Key:     {'OK' if NEWS_API_KEY else 'MISSING'}")
    spid = os.getenv("SPOTIFY_CLIENT_ID")
    print(f"[API] Spotify Client:   {'OK' if spid else 'MISSING'}")
    cf_ok = bool(os.getenv("CF_ACCOUNT_ID","").strip() and os.getenv("CF_API_TOKEN","").strip())
    print(f"[API] Cloudflare FLUX:  {'OK — primary image provider' if cf_ok else 'MISSING — will use Pollinations fallback'}")
    print("\n[INFO] New endpoints available:")
    print("   POST /api/apps/launch        — Launch OS applications")
    print("   POST /api/apps/discover      — Check if an app is installed")
    print("   POST /api/files/scan         — Extract & summarize file content")
    print("   GET  /api/files/search       — Search files in authorized folders")
    print("   POST /api/files/open         — Open a local file")
    print("   GET  /api/folders            — List authorized folders")
    print("   POST /api/folders            — Add authorized folder")
    print("   DELETE /api/folders          — Remove authorized folder")
    print("   GET  /api/news               — Real-time news (NewsAPI)")
    print("   GET  /api/youtube/search     — YouTube video search")
    print("   GET  /api/spotify/auth-url   — Spotify OAuth login URL")
    print("   GET  /api/spotify/callback   — Spotify OAuth callback")
    print("   GET  /api/spotify/me         — Current Spotify user")
    print("   GET  /api/spotify/search     — Search Spotify catalog")
    print("   GET  /api/spotify/playlists  — User playlists")
    print("   GET  /api/spotify/playlist/<id> — Playlist tracks")
    print("   GET  /api/spotify/recently-played — Recently played")
    print("   GET  /api/spotify/player     — Current playback state")
    print("   PUT  /api/spotify/player/play   — Start/resume playback")
    print("   PUT  /api/spotify/player/pause  — Pause playback")
    print("   POST /api/spotify/player/next   — Skip to next")
    print("   POST /api/spotify/player/prev   — Skip to previous")
    print("   PUT  /api/spotify/player/volume — Set volume")
    print("   GET  /api/spotify/token      — Get/refresh access token")
    print("   Frontend: http://localhost:5000/api/chat")
    print("=" * 60)

    # Pre-populate dynamic launch tables (Steam games, UWP apps) in the
    # background so they are ready before the first search query arrives.
    threading.Thread(target=_populate_dynamic_tables, daemon=True).start()

    port = int(os.environ.get('PORT', 5000))
    app.run(host='0.0.0.0', port=port, debug=False)
