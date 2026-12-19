# Chat-section document scans now persist to user history

## Summary

A document scanned through the chat section's "Upload & Analyse Files" panel, before any chat message had been sent, produced analysis output in the UI but no rows in `conversations`/`messages`, so the history section never listed it. The cause was split across both sides: the upload panel only sent a `conversation_id` when the chat UI already had one, and `POST /api/upload-file` skipped its persistence block entirely when that field was absent. The chat UI creates conversations lazily on the first message send, so a first-handed scan always hit the skip. The fix moves conversation creation into the upload endpoint itself: every successful scan either appends to the supplied conversation or creates a new one owned by `get_user_id()`, mirroring the auto-create convention already used by `POST /api/conversations/<cid>/messages`, and returns the conversation id so the panel can adopt it and refresh the history sidebar. All eight document types the panel accepts flow through this one endpoint, so coverage is structural rather than per-type. A runtime check against a throwaway SQLite database demonstrates the exact reported state (signed-up user, scan with no conversation id) end to end, including ownership attribution and guest isolation.

Watch for: the endpoint still echoes a `conversation_id` in responses even when it deliberately skipped the history save, and the workspace is not a git repository, so this change exists only as working-tree files and cannot be committed or diffed against a base.

**Verdict**: APPROVED

## High-level view

The backend fix replaces the "save only when a conversation_id was supplied" gate with "always save on success", creating a conversation owned by the requesting user when none was supplied. This matches the pattern `add_message` already uses, so history rows written by scans are indistinguishable from rows written by normal chat, and the user-scoped history listing picks them up with no changes to the listing endpoints.

Ownership handling on the backend now has two postures: auto-create under the requesting user when the conversation row is missing (same as chat), and skip-with-warning when the row belongs to a different user. That second posture diverges from `add_message`, which returns 403; here the scan still succeeds, only the history write is dropped, and the foreign conversation id is still returned to the caller.

The frontend change is a small adoption handshake. The panel accumulates a `conversation_id` across a multi-file batch, so the second through fifth files of a batch land in the conversation the first file created, and `ChatInterface` adopts that conversation as the active one, writes the user-scoped localStorage pointer, and reloads the history sidebar. Guests are unaffected in kind: unauthenticated scans now create `user_id='guest'` conversations, the same convention guest chat messages already use, with the existing migration path on signup.

Verification is strong where it matters: a Flask test-client run against a temp database reproduces the reported bug state and asserts the scan appears in the user's history with both message rows and correct ownership. The untested paths are the supplied-conversation branch of the new code and the frontend batch/adoption loop, which is covered only by a successful type-checked build.

<details>
<summary>Issues (5)</summary>

1. **Foreign conversation_id echoed after ownership skip** — when a supplied conversation belongs to another user, the endpoint skips the save but still returns that id as `conversation_id`; return `None` on that path so a client can never adopt a conversation it does not own.
2. **conversation_id echoed when nothing was saved** — if every file in a batch errored (or the ownership skip fired), the response still carries the input conversation id as if it had been persisted; null it out when `save_items` ends up empty.
3. **Scan adoption can displace an existing chat conversation** — the panel captures `conversationId` at upload time; if a chat message creates a conversation while the panel is open with a null id, the scan creates a second conversation and overwrites the localStorage pointer. Both conversations remain in history, so this is a UX wrinkle, not data loss.
4. **Untested branches of the new save path** — the runtime check covers only the no-conversation-id first scan; add checks for a scan appended to an existing same-user conversation and for the cross-user skip so both halves of the new conditional are exercised.
5. **No git repository** — the workspace has no `.git`, so this fix exists only as uncommitted files and cannot be committed, diffed, or bisected; initialize a repo (or commit into the project's real repo location) so the change is preserved.

</details>

<details>
<summary>Details</summary>

### Conversation ownership moves into the upload endpoint

The persistence block in `upload_file_endpoint` no longer depends on the client knowing a conversation id. It resolves the owner once via `get_user_id()`, keeps only the per-file results that analysed without error, and either appends to the supplied conversation or mints a `uuid` conversation row titled with the first filename, writing a user row plus an assistant row whose `source` is the file type — the same row shape `add_message` writes. Because every accepted document type funnels through this single block, coverage of "any type of document scanning" is structural: all eight panel types (`pdf`, `doc`, `ppt`, `xls`, `txt`, `image`, `audio`, `video`) persist identically, with no per-type branching to miss.

One asymmetry is worth naming. When the supplied conversation row exists but belongs to another user, the endpoint logs a warning, empties `save_items`, and returns HTTP 200 with analysis results. `add_message` treats the same situation as a hard 403. The soft posture is defensible for a scan endpoint, since the analysis itself is legitimate work, but the response then reports `conversation_id` as the foreign id, and `FileUploadPanel` adopts any truthy `conversation_id` it receives when it has no local one. That would leave the chat UI pinned to a conversation it cannot read or write, surfacing as persistent "Failed to get response" errors on the next chat send. The realistic trigger requires a crafted request rather than normal UI flow, since `activeConvId` only ever holds conversations the frontend itself created or loaded, but returning `None` on the skip path closes it outright. The same nulling applies when every file in a batch errored and `save_items` is empty from the start.

### Frontend adoption handshake

`FileUploadPanel` seeds a local `activeConv` from the incoming `conversationId` prop; after the first successful response carries a fresh `conversation_id`, the remaining requests in the batch are switched onto it and the id is reported upward through the new `onConversationCreated` callback. `ChatInterface` handles that callback exactly as a first chat send would: adopt the conversation, write the user-scoped `arvos_conv_<user|guest>` localStorage key, reload the history sidebar. Follow-up chat messages therefore land in the same conversation as the scan they answer.

The stale-capture wrinkle: `uploadAll` reads `conversationId` once, when the batch starts. If the user sends a chat message while the upload panel is open and before pressing Analyse, that send creates conversation A, but the panel still holds `null` and the scan creates conversation B, then adopts B and overwrites the localStorage pointer. Conversation A keeps its messages and stays listed in history, so nothing is lost; the cost is a split exchange across two history entries. Anchoring the panel to the live conversation state (or having the callback only fire when no conversation was created since the panel opened) would remove the split.

### Guest scans and signup migration

Unauthenticated scans are a deliberate behavior change: `get_user_id()` resolves to `guest`, so a guest scan now creates a `user_id='guest'` conversation where it previously persisted nothing. That is the convention guest chat and guest image saves already follow, and signup migration (`/api/auth/migrate-guest` and the login-time queries that reassign `user_id='guest'` rows) is built around those rows, deleting empty placeholders and reassigning message-bearing ones. Since the upload path always inserts at least two message rows per saved file, guest scan conversations migrate rather than get cleaned away.

### Verification evidence

The recorded runtime check exercises the precise reported failure rather than a proxy: it signs up a fresh user, posts a txt document to `/api/upload-file` with a bearer token and no `conversation_id`, asserts a conversation id comes back, finds that conversation in `GET /api/conversations` with at least two messages, reads the saved exchange through `GET /api/conversations/<cid>` checking both roles and the file-type source, reads `conversations.user_id` directly from SQLite to confirm attribution to the signed-up user, and asserts a guest listing cannot see it. The script chdirs into a temp directory before importing the backend, so the real `chat_history.db` is untouched. The gaps are real but secondary: the supplied-conversation branch and the cross-user skip have no runtime assertions, and the frontend adoption loop is covered only by a successful type-checked build. They are listed as issues; none of them weakens the demonstration of the code path the bug report describes.

### Scope and unrelated changes

The change is scoped to one backend endpoint, one panel component, and one wiring callback in the chat interface; no auth, settings, schema, or unrelated modules were touched. The one scope caveat is environmental, not code: the workspace is not a git repository, so the "diff from base" this review was asked to judge could not be produced — the scope was reconstructed from the task's context record and direct reads of the touched files — and because nothing is committed, the fix is one careless revert away from disappearing.

</details>

<details>
<summary>Files changed</summary>

- `backend/main.py` — `upload_file_endpoint` now persists every successful scan, auto-creates a user-owned conversation when no id was supplied, enforces an ownership check on supplied ids, and returns the conversation id.
- `frontend/src/components/FileUploadPanel.tsx` — optional `onConversationCreated` prop; batch uploads track and forward the backend-created conversation id.
- `frontend/src/components/ChatInterface.tsx` — wires `onConversationCreated` to adopt the scan conversation, persist the user-scoped pointer, and reload the history sidebar.
- `.agents/tasks/chat-scan-history-fix/verify_chat_scan_history.py` — throwaway-database runtime check covering signup, first scan, history listing, message contents, ownership, and guest isolation.

Full diff unavailable (workspace is not a git repository); scope reconstructed from the task context record and file reads.
</details>
