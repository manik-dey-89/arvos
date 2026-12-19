"""Runtime check: a document scan posted from the chat section (no active
conversation yet) must be persisted to the history database for the signed-up,
logged-in user.

Runs entirely against a throwaway SQLite database: the process chdirs into a
fresh temp directory before importing backend/main.py, so CHAT_DB
("chat_history.db", resolved relative to the CWD) is created there and the
real backend/chat_history.db is never touched.
"""

import io
import os
import sys
import tempfile

_HERE = os.path.dirname(os.path.abspath(__file__))
_ROOT = os.path.abspath(os.path.join(_HERE, "..", "..", ".."))
_BACKEND = os.path.join(_ROOT, "backend")

os.chdir(tempfile.mkdtemp(prefix="arvos_verify_"))
sys.path.insert(0, _BACKEND)
import main  # noqa: E402  (imports create the temp chat_history.db)

client = main.app.test_client()

# 1. Sign up (the bug is reported for the signed-up / logged-in state)
r = client.post("/api/auth/signup", json={
    "email": "verify-chatscan@example.com",
    "password": "verify-pass-123",
    "name": "Verifier",
})
assert r.status_code == 200, r.get_data(as_text=True)
auth = r.get_json()
token, uid = auth["token"], auth["user"]["id"]
headers = {"Authorization": f"Bearer {token}"}

# 2. Scan a document from the chat section BEFORE any chat message was sent:
#    the frontend has no active conversation, so no conversation_id is sent.
r = client.post("/api/upload-file", data={
    "file": (io.BytesIO(b"Quarterly revenue was 100 units and costs stayed low."), "notes.txt", "text/plain"),
}, headers=headers, content_type="multipart/form-data")
assert r.status_code == 200, r.get_data(as_text=True)
body = r.get_json()
cid = body.get("conversation_id")
print("upload-file:", r.status_code, "| files:", body.get("count"),
      "| conversation_id:", cid)
assert cid, "scan did not create/return a history conversation"

# 3. The history section (GET /api/conversations, user-scoped) must list it
r = client.get("/api/conversations", headers=headers)
convs = r.get_json()["conversations"]
print("history conversations for user:", [(c["title"], c["msg_count"]) for c in convs])
match = [c for c in convs if c["id"] == cid]
assert match, "scan conversation missing from history listing"
assert match[0]["msg_count"] >= 2, "scan messages missing from history listing"

# 4. The saved exchange contains the user file message and the AI analysis
r = client.get(f"/api/conversations/{cid}", headers=headers)
assert r.status_code == 200, r.get_data(as_text=True)
msgs = r.get_json()["messages"]
print("saved messages:", [(m["role"], m["source"], m["content"][:60]) for m in msgs])
roles = [m["role"] for m in msgs]
assert "user" in roles and "assistant" in roles, "scan exchange incomplete"

# 5. Attribution: the conversation row is owned by the logged-in user only
with main._db() as con:
    owner = con.execute("SELECT user_id FROM conversations WHERE id=?", (cid,)).fetchone()["user_id"]
print("conversation owner:", owner)
assert owner == uid, "scan history attributed to the wrong user"

# 6. Regression guard: a guest (unauthenticated) history list must not see it
guest_convs = client.get("/api/conversations").get_json()["conversations"]
assert all(c["id"] != cid for c in guest_convs), "guest history leaked the user scan"

print("OK: chat-section document scan persisted to history for the authenticated user")
