# Task: chat-scan-history-fix

Bug: any document scanned directly from the chat section (while signed up and
logged in) never appeared in the history section's database records, while all
other history entries saved correctly.

## Base commit

None — the workspace is not a git repository. `git -C '<root>' rev-parse HEAD`
returns `fatal: not a git repository`, and no `.git` exists at the root, in
`backend/`, `frontend/`, or the nested `ARVOS_AI_Assistant_MARK_I/` directory.
The work therefore could not be committed; the changed files are listed below
so the next step can diff or commit them.

## Root cause

The chat section scans documents through the "Upload & Analyse Files" panel
(`frontend/src/components/FileUploadPanel.tsx`), which POSTs to
`POST /api/upload-file` (`backend/main.py`, `upload_file_endpoint`). That
endpoint persisted user/assistant message rows **only when the request
carried a `conversation_id` form field**:

```python
conv_id = (request.form.get('conversation_id') or '').strip()
...
# If conversation_id given, save to DB
if conv_id:
    ...
```

The chat UI (`frontend/src/components/ChatInterface.tsx`) creates
conversations lazily — a conversation row is created only on the first chat
message send — so `activeConvId` is `null` when a logged-in user scans a
document "first handed" from the chat section. `FileUploadPanel` received
`conversationId={activeConvId}` (`null`), appended no `conversation_id`, and
the endpoint's persistence block was skipped entirely: the scan produced
analysis output in the UI but zero rows in `conversations`/`messages`, which
is what the history section reads (`GET /api/conversations`, scoped by
`user_id`). Other entry points worked because they always have a
conversation id (normal chat sends via `POST /api/conversations/<cid>/messages`,
which also auto-creates the conversation row with `get_user_id()`), and the
image-generation panel creates its conversation before saving.

## Changes

- `backend/main.py` (`upload_file_endpoint`, around the former
  "# If conversation_id given, save to DB" block):
  - Persistence now runs for **every** successful scan, not only when a
    `conversation_id` was supplied. With no `conversation_id`, the endpoint
    creates a new conversation owned by `get_user_id()` (mirroring
    `add_message`'s auto-create pattern), inserts the user file message and
    the AI analysis message, and returns `conversation_id` in the JSON
    response so the frontend can adopt it.
  - With a supplied `conversation_id`, the previous behaviour is kept
    (auto-create the row under the requesting user if missing), plus an
    ownership check: if the conversation exists but belongs to a different
    user, the history save is skipped with a warning instead of writing
    cross-user rows.
- `frontend/src/components/FileUploadPanel.tsx`:
  - New optional prop `onConversationCreated?: (convId: string) => void`.
  - `uploadAll` tracks the conversation across a multi-file batch, sends
    `conversation_id` once the backend returns one, and notifies the parent
    through `onConversationCreated`.
- `frontend/src/components/ChatInterface.tsx`:
  - The `FileUploadPanel` usage passes `onConversationCreated`, which adopts
    the backend-created conversation (`setActiveConvId`, user-scoped
    localStorage key) and reloads the history sidebar
    (`historyRef.current?.reload()`), so the scan shows in history
    immediately and any follow-up chat message lands in the same
    conversation.

No auth flow, configuration, or unrelated code was touched.

## Verification (all run once, single-run mode)

- `python -m py_compile backend/main.py` → exit 0.
- Runtime check
  `.agents/tasks/chat-scan-history-fix/verify_chat_scan_history.py`
  (Flask test client; chdirs into a fresh temp dir before importing
  `backend/main.py`, so the throwaway `chat_history.db` is created there and
  the real `backend/chat_history.db` is untouched):
  - `POST /api/auth/signup` → 200, token + user id.
  - `POST /api/upload-file` with a txt document and the bearer token, **no**
    `conversation_id` (exactly the chat-section first-scan state) → 200,
    `count: 1`, `conversation_id: 3fffcc48-...`.
  - `GET /api/conversations` with the token → the new conversation
    (`notes.txt`, `msg_count: 2`) is listed.
  - `GET /api/conversations/<cid>` → saved messages include the user file
    message (`[File uploaded: notes.txt (txt, 0.1KB)]`) and the assistant
    analysis (`source: txt`).
  - Direct DB read → `conversations.user_id` equals the signed-up user's id.
  - Unauthenticated `GET /api/conversations` does not list the conversation
    (guest isolation preserved).
  - Script exit 0, final line
    `OK: chat-section document scan persisted to history for the authenticated user`.
- `cd frontend && npm run build` → first run failed with a TS error in the new
  `FileUploadPanel` code (`string | null` passed where `string` is expected);
  fixed by passing `data.conversation_id` directly. Re-run: `✓ Compiled
  successfully`, lint/type check passed, 4/4 static pages generated, exit 0
  (only pre-existing warnings elsewhere in the codebase).

## Notes

- `backend/.agents/review.json` (verdict `CHANGES_REQUESTED`, pointing at a
  stale `AARIEES_...` path) and `.agents/tasks/chat-history-bugs/review.json`
  (verdict `APPROVED`) belong to the earlier chat-history task, not this one;
  `.agents/tasks/chat-scan-history-fix/review.json` did not exist, so this
  task was implemented from scratch. Both earlier blockers are already fixed
  in the current code: `add_message` rejects any ownership mismatch
  (`conv["user_id"] != uid`), and `ChatInterface.tsx` contains exactly one
  mount/user-change effect with a user-scoped conversation key.
