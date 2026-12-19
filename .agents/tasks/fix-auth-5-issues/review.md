# Review: Fix Auth 5 Issues

## Evidence basis

No git repository exists in this workspace, so the diff was obtained by reading the current source files directly. The prior review (`aariees-auth-fix/review.json`) recorded CHANGES_REQUESTED with five blockers. Each is checked below against the current code. The commit message with `py_compile` and `npm run build` results was required but could not be found — there is no git history and no separate build-evidence file.

---

## Fix 1 — `google_id` stores stable `sub` claim

**Requirement:** `auth_google()` must store `idinfo["sub"]` in `google_id`. Unverified fallback path must write NULL.

**Finding:** `main.py` (auth_google, lines around `google_sub = idinfo.get("sub")`):

```python
idinfo = google_id_token.verify_oauth2_token(
    google_token, google_requests.Request(), GOOGLE_CLIENT_ID
)
google_sub = idinfo.get("sub")
```

The INSERT and UPDATE both use `google_sub`. When `GOOGLE_CLIENT_ID` is not configured, the endpoint returns 503 before any DB write, so no non-NULL token value is written. The requirement that the unverified fallback writes NULL is satisfied by rejection before the DB path.

**Status: PASS**

---

## Fix 2 — One-Tap stuck UI

**Requirement:** `notification.isNotDisplayed() || notification.isSkippedMoment()` branch must set a visible message.

**Finding:** `AuthModal.tsx` (handleGoogleLogin prompt callback):

```typescript
googleAccounts.prompt((notification: any) => {
  if (notification.isNotDisplayed() || notification.isSkippedMoment()) {
    setError('Google sign-in is temporarily unavailable. Please try again or use email sign-in.')
    setLoading(false)
  }
})
```

The error state is set and rendered via the existing error banner. This is the required visible message.

**Status: PASS**

---

## Fix 3 — `API_URL` constant in `frontend/src/lib/api.ts`; all required files import it

**Requirement:** `frontend/src/lib/api.ts` must exist and export `API_URL`. All 20 listed files must import and use it.

**`api.ts` content:**
```typescript
export const API_URL = process.env.NEXT_PUBLIC_API_URL || 'http://localhost:5000';
```

**Files checked against the required list:**

| File | Imports API_URL | Notes |
|---|---|---|
| `page.tsx` | ✓ `import { API_URL } from '@/lib/api'` | |
| `ChatHistory.tsx` | ✓ `import { API_URL as API } from '@/lib/api'` | |
| `ChatInterface.tsx` | ✓ `import { API_URL as API } from '@/lib/api'` | |
| `VoiceAssistant.tsx` | ✓ `import { API_URL } from '@/lib/api'` | |
| `VoiceAssistantSimple.tsx` | ✓ `import { API_URL } from '@/lib/api'` | |
| `VoiceAssistantInstant.tsx` | ✓ `import { API_URL } from '@/lib/api'` | |
| `VoiceAssistantNoTimeout.tsx` | ✓ `import { API_URL } from '@/lib/api'` | |
| `VoiceAssistantDebug.tsx` | ✓ `import { API_URL } from '@/lib/api'` | |
| `OptimizedVoiceAssistant.tsx` | ✓ `import { API_URL } from '@/lib/api'` | |
| `AstrologyMode.tsx` | ✓ `import { API_URL as API } from '@/lib/api'` | |
| `AppLauncher.tsx` | ✓ `import { API_URL as API_BASE } from '@/lib/api'` | |
| `FileUploadPanel.tsx` | ✓ `import { API_URL as API } from '@/lib/api'` | |
| `FileScanner.tsx` | ✓ `import { API_URL as API_BASE } from '@/lib/api'` | |
| `EmergencyFinder.tsx` | ✓ `import { API_URL as API } from '@/lib/api'` | |
| `FolderPermissions.tsx` | ✓ `import { API_URL as API_BASE } from '@/lib/api'` | |
| `MediaControls.tsx` | ✓ `import { API_URL as API_BASE } from '@/lib/api'` | |
| `NewsWidget.tsx` | ✓ `import { API_URL as API_BASE } from '@/lib/api'` | |
| `WeatherWidget.tsx` | ✓ `import { API_URL } from '@/lib/api'` | |
| `SpotifyPlayer.tsx` | ✓ `import { API_URL as API } from '@/lib/api'` | |
| `ImageGeneratorPanel.tsx` | ✓ `import { API_URL as API } from '@/lib/api'` | |
| `VoiceAssistantBulletproof.tsx` | N/A — file makes no backend API calls; uses local simple-response map only | |

No hardcoded `http://localhost:5000` remains in any of the required files. `AuthModal.tsx` and `AuthContext.tsx` still use `process.env.NEXT_PUBLIC_API_URL || 'http://localhost:5000'` inline, but those files are not in the Fix 3 required list.

**Status: PASS**

---

## Fix 4 — JWT_SECRET validation at startup

**Requirement:** Non-development mode must refuse to start; development mode must log CRITICAL.

**Finding:** `main.py` startup section:

```python
_jwt_secret_raw = os.getenv("JWT_SECRET")
_JWT_PLACEHOLDER = "REPLACE_WITH_A_LONG_RANDOM_SECRET"
if not _jwt_secret_raw or _jwt_secret_raw == _JWT_PLACEHOLDER:
    _is_dev = os.getenv("FLASK_ENV", os.getenv("APP_ENV", "")).lower() == "development"
    if _is_dev:
        import secrets as _secrets
        _jwt_secret_raw = _secrets.token_hex(32)
        logger.critical(
            "JWT_SECRET is not configured! Using a temporary random secret — "
            "sessions will not survive server restarts. ..."
        )
    else:
        raise RuntimeError(
            "FATAL: JWT_SECRET is not set or is still the placeholder value. ..."
        )
```

Non-development raises `RuntimeError` (refuses startup). Development logs at CRITICAL and uses a temporary secret.

**Status: PASS**

---

## Fix 5 — Google OAuth disabled when unconfigured

**Requirement:** Startup must log CRITICAL if `GOOGLE_CLIENT_ID` is not set. `auth_google()` must return 503 when not configured.

**Finding — startup log:**

```python
if not GOOGLE_CLIENT_ID or GOOGLE_CLIENT_ID == _GOOGLE_ID_PLACEHOLDER:
    logger.critical(
        "GOOGLE_CLIENT_ID is not set. Google OAuth is DISABLED. "
        "Any /api/auth/google request will be rejected."
    )
```

**Finding — 503 guard in `auth_google()`:**

```python
_google_configured = (
    GOOGLE_CLIENT_ID and GOOGLE_CLIENT_ID != _GOOGLE_ID_PLACEHOLDER
)
if not _google_configured:
    return jsonify({"error": "Google OAuth is not configured on this server"}), 503
```

Both requirements are met.

**Status: PASS**

---

## Build evidence

**Requirement:** Commit message must record that both `py_compile` and `npm run build` passed.

**Finding:** No git repository exists in this workspace (`fatal: not a git repository`). There is no commit, no commit message, and no separate build-evidence file. The required verification evidence is absent.

**Status: BLOCKER — build evidence missing**

---

## Verdict

One blocker remains: the required build/test evidence (commit message recording `py_compile` and `npm run build` passed) does not exist. All five code fixes are correctly implemented.
