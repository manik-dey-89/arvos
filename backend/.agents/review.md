# Review — Account-wise Data Persistence & Chat History Synchronization

**Files reviewed**: `backend/main.py`, `frontend/src/contexts/AuthContext.tsx`, `frontend/src/components/ChatInterface.tsx`, `frontend/src/components/ChatHistory.tsx`, `frontend/src/app/page.tsx`

**Build evidence**: `py_compile backend/main.py` → exit 0. `cd frontend && npm run build` → `✓ Compiled successfully`, `✓ Linting and checking validity of types`, build output shows all 4 static pages generated; exit code 0 (warnings only, no errors).

---

## Required behaviour checks

| # | Requirement | Status | Evidence |
|---|-------------|--------|----------|
| 1 | Every chat/voice/conversation record linked to authenticated user ID | ✅ | Every `INSERT INTO conversations` passes `uid = get_user_id()`. `INSERT INTO messages` goes through `conversation_id` FK, and the conversation already carries `user_id`. `INSERT INTO activity_log` passes `uid` explicitly. |
| 2 | All read/write/delete operations filter by authenticated user ID | ✅ | `list_conversations`, `get_conversation`, `rename_conversation`, `delete_conversation`, `get_activity`, `list_memories`, `update_memory`, `delete_memory` all use `WHERE user_id=?` or `WHERE id=? AND user_id=?`. |
| 3 | On login, correct user's full history automatically restored | ✅ | `ChatHistory.tsx` re-fetches on `user` change via `useEffect([load, user])`. `ChatInterface.tsx` `prevUserIdRef` effect detects the user transition and calls `createNewConversation()`, which immediately loads the user's first conversation. The backend `GET /api/conversations` filters by `uid`. |
| 4 | On logout, DB records preserved; only in-memory/session state cleared | ✅ | `AuthContext.logout` calls `POST /api/auth/logout` then clears `localStorage`. `/api/auth/logout` calls `clear_session(uid)` and pops `_current_stream_conv[uid]` — zero DB deletes. |
| 5 | After browser refresh or restart, history reloaded from DB | ✅ | `AuthContext` restores JWT from `localStorage`, verifies with `/api/auth/me`, then sets `user`. `ChatInterface.tsx` on mount reads `LS_CONV_KEY` and calls `loadConversation`, which fetches from DB with auth header. |
| 6 | Different account sees only its own data | ✅ | All backend queries scope by `uid`. `ChatInterface.tsx` user-change effect clears `LS_CONV_KEY` and resets state on account switch. |
| 7 | Same account restored completely on re-login | ✅ | Backend preserves all rows; re-login issues new JWT; conversation list fetched again; `LS_CONV_KEY` restoration via backend GET. |
| 8 | Guest sessions cannot read/overwrite authenticated users' data | ✅ | `get_user_id()` returns `'guest'` for unauthenticated requests. All queries scope to `user_id`. A guest can only access `user_id='guest'` rows. |
| 9 | Authorization check on every chat/voice endpoint | ✅ for user-to-user; ⚠️ guest-to-auth boundary — see Finding 1 |

---

## Findings

### BLOCKER — `add_message` ownership check allows any authenticated user to write into guest-owned conversations

**File**: `backend/main.py` line 3742  
**Code**:
```python
if conv["user_id"] != uid and conv["user_id"] != 'guest':
    return jsonify({"error": "Access denied"}), 403
```

**Consequence**: Any authenticated user can POST messages into any conversation whose `user_id` is `'guest'`. After insertion, the conversation remains `user_id='guest'` and is therefore readable by every future request that uses the guest identity (`get_user_id()` returning `'guest'`). This violates requirement 8: a guest session can read messages that an authenticated user placed into a `'guest'`-labelled conversation, and two authenticated users could both inject into the same `'guest'` conversation.

The intent is to support the `auth_migrate_guest` endpoint, which re-assigns `user_id` after the fact. Until migration happens, however, authenticated users share a common guest conversation pool — data from account A is readable from account B if either used a guest session and left a conversation un-migrated.

**Correction**: Change the guard to reject any ownership mismatch strictly:
```python
if conv["user_id"] != uid:
    return jsonify({"error": "Access denied"}), 403
```
Guest-created conversations should be migrated at login time (the existing `/api/auth/migrate-guest` endpoint), not implicitly shared.

---

### BLOCKER — Duplicate mount `useEffect` creates two empty conversations on every fresh load

**File**: `frontend/src/components/ChatInterface.tsx` lines 111–122  
**Code**: The identical `useEffect` with `[]` dependency array appears twice back-to-back:
```tsx
// ── Restore last conversation from localStorage ────────────
useEffect(() => {
  const saved = localStorage.getItem(LS_CONV_KEY)
  if (saved) loadConversation(saved)
  else createNewConversation()
}, [])

// ── Restore last conversation from localStorage ────────────
useEffect(() => {
  const saved = localStorage.getItem(LS_CONV_KEY)
  if (saved) loadConversation(saved)
  else createNewConversation()
}, [])
```

**Consequence**: On every fresh render where `LS_CONV_KEY` is absent (new user, after logout, first visit), both effects fire concurrently. Two `POST /api/conversations` requests are issued simultaneously. Both create a new empty "New Conversation" in the DB. The second `setActiveConvId` and `localStorage.setItem` overwrite the first, so the first created conversation is an orphan — it persists in the DB, appears in the sidebar, and can never be automatically recovered. Over repeated logins, the user accumulates phantom empty conversations. This is a correctness regression introduced by this change (copy-paste error).

**Correction**: Remove the duplicate `useEffect` block (delete one of the two identical blocks, lines 118–123).

---

## Non-blocking observations (not blockers)

- `LS_CONV_KEY = 'aariees_active_conv'` is not user-scoped. If user A's conversation ID remains in localStorage when user B logs in, the initial `loadConversation` call will hit `GET /api/conversations/{id}?` which returns 404 (backend scopes by `uid`) and falls back to `createNewConversation`. No data is exposed; it is a redundant round-trip. Making the key user-scoped (e.g. `aariees_active_conv_${user.id}`) would eliminate the unnecessary 404.

- `log_activity` is gated behind `is_data_collection_enabled` and silently skips when the user has data collection disabled. This is consistent with the original design and correct.

- Both `py_compile` (exit 0) and `npm run build` (compiled successfully, no TS errors) pass.

---

## Verdict

**CHANGES_REQUESTED** — two blockers remain:
1. `add_message` ownership bypass for `'guest'` conversations allows cross-user data injection.
2. Duplicate mount `useEffect` creates orphan conversations on every fresh load.
