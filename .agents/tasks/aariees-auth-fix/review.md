# Authentication system fix for AARIEES AI Assistant

This change wires up all three authentication paths — email/password, Google OAuth via the GSI popup flow, and face-recognition biometrics — from scratch. It adds a full backend auth layer in `main.py` (JWT issuance, bcrypt hashing, Google token verification, face descriptor matching) and a new `AuthContext` + `AuthModal` on the frontend. Supporting config lands in `backend/.env` and `frontend/.env.local`, with `google-auth>=2.23.0` added to `requirements.txt`.

Watch for: **(1) confirmed** — `google_id` column stores a 200-char truncation of the raw ID-token JWT, not the stable Google `sub` claim, so the UNIQUE constraint will spuriously fire for repeat logins after token rotation; **(2) confirmed** — fifteen frontend components still hardcode `http://localhost:5000` and are unaffected by `NEXT_PUBLIC_API_URL`; **(3) confirmed** — the Google One-Tap fallback silently drops the loading state without rendering a usable button; **(4) confirmed** — `JWT_SECRET` placeholder is never validated to have been replaced before it reaches production, only before server restart.

**Verdict**: NEEDS_CHANGES

---

## High-level view

The backend auth routes are structurally sound: signup enforces 8-char passwords and returns bcrypt hashes; login validates them symmetrically; Google token verification calls `verify_oauth2_token` when `GOOGLE_CLIENT_ID` is a real value and explicitly logs a warning when it isn't. JWT creation and verification use PyJWT correctly. The database schema includes `google_id UNIQUE`, `face_template`, and `face_consent` columns.

The frontend Google flow correctly checks for the placeholder value before attempting GSI, dynamically loads the script, calls `google.accounts.id.initialize`, and invokes `.prompt()`. However, when One-Tap is suppressed (which happens frequently on Chrome due to cooldown rules), the fallback comment reads "render a full popup button as fallback" but then does nothing — `setLoading(false)` is called and control returns to the user with an unresponsive button and no error message.

`NEXT_PUBLIC_API_URL` was wired into `AuthModal.tsx` and `AuthContext.tsx`, which is the right place for auth traffic. It was not carried through to the other fifteen components that also call the backend — `page.tsx`, `ChatHistory`, `ChatInterface`, `VoiceAssistant`, and ten others all still hardcode `http://localhost:5000`. This is an incomplete implementation of the stated requirement.

The face-api.js model URL is now `https://cdn.jsdelivr.net/npm/face-api.js@0.22.2/weights`, matching the installed package. The `google_id` column holds a truncated raw ID token rather than the Google `sub` claim, which will cause duplicate-account errors on any login after the token rotates.

---

<details>
<summary>Issues (5)</summary>

1. **google_id stores raw token, not sub claim** — `auth_google()` saves `google_token[:200]` into the `google_id UNIQUE` column. Google ID tokens rotate on every sign-in; a returning user's second login will generate a new token, hit the UNIQUE constraint, and fail with a 500 error. Store `idinfo["sub"]` (available after `verify_oauth2_token`) or the user's stable Google email as the deduplication key instead.

2. **Google One-Tap fallback is silent** — when `notification.isNotDisplayed() || notification.isSkippedMoment()` fires (common after the 2-hour One-Tap cooldown), the code calls `setLoading(false)` and exits. No button is rendered, no error is shown. The user sees the "Continue with Google" button return to its idle state with no explanation. Add a `renderButton` call or a visible message directing the user to retry.

3. **NEXT_PUBLIC_API_URL not applied to 15 components** — `page.tsx`, `ChatHistory`, `ChatInterface`, `VoiceAssistant`, `VoiceAssistantSimple`, `VoiceAssistantInstant`, `VoiceAssistantNoTimeout`, `VoiceAssistantDebug`, `OptimizedVoiceAssistant`, `ChatHistory`, `AstrologyMode`, `AppLauncher`, `FileUploadPanel`, `FileScanner`, `EmergencyFinder`, `FolderPermissions`, `MediaControls`, `NewsWidget`, `WeatherWidget`, `SpotifyPlayer`, and `ImageGeneratorPanel` still hardcode `http://localhost:5000`. The env var requirement is only partially fulfilled.

4. **JWT_SECRET placeholder not validated at startup** — the guard only triggers when `JWT_SECRET` is unset or still the placeholder string, but it silently generates an ephemeral secret and continues. Sessions issued before server restart are invalidated silently. Add a startup assertion that refuses to start in non-development environments when the placeholder is detected, or at minimum log the warning at CRITICAL level and document it prominently in the README.

5. **Auth bypass when GOOGLE_CLIENT_ID is unconfigured** — without a configured `GOOGLE_CLIENT_ID`, `auth_google()` accepts any `token` string and uses the caller-supplied `email` as the identity. Any client can send `{"token": "anything", "email": "victim@example.com"}` and receive a valid session JWT. Surface this at startup (not just on the first Google auth request) so operators know the system is in an insecure state before any user hits the endpoint.

</details>

---

<details>
<summary>Details</summary>

## Google `google_id` stores a rotating credential, not a stable identifier

`auth_google()` stores `google_token[:200]` — a truncated raw ID-token JWT — in the `google_id UNIQUE` column. Google ID tokens rotate on every sign-in. The existing-user branch finds the row by email and issues `UPDATE users SET google_id=?`, so the first repeat login overwrites the stored token. But on the next login, the NEW token value will again conflict with any existing entry during the brief window between the SELECT and the UPDATE, and any sign-in attempt before the row is updated will produce an `IntegrityError` surfaced as a 500. The correct value is `idinfo["sub"]`, a stable opaque string that Google guarantees never changes. It is only available on the verified path; the fallback (no `GOOGLE_CLIENT_ID`) should write `NULL` rather than the token.

## Google One-Tap fallback leaves the UI stuck

The `handleGoogleLogin` callback in `AuthModal.tsx` calls `googleAccounts.prompt()` with a notification handler. Chrome suppresses One-Tap after a dismissal and enforces a cooldown; `isNotDisplayed()` or `isSkippedMoment()` will fire in those cases. The notification handler calls `setLoading(false)` and returns. No fallback button is rendered using `googleAccounts.renderButton()`, and no error message is set. From the user's perspective: they click "Continue with Google", a brief spinner appears, and the button returns to its idle state — with no indication of what happened or what to do next.

## `NEXT_PUBLIC_API_URL` scope

Of the ~20 frontend files that call the backend, only `AuthModal.tsx` and `AuthContext.tsx` consume `NEXT_PUBLIC_API_URL`. Every voice assistant variant, the main chat page, the chat history, astrology, emergency finder, file scanner, folder permissions, media controls, news widget, weather widget, Spotify player, app launcher, file upload, command history, and image generator still hardcode `http://localhost:5000`. This means changing the backend port or deploying to any non-localhost URL requires editing ~18 files.

## Unauthenticated Google path is an auth bypass

When `GOOGLE_CLIENT_ID` is not configured, `auth_google()` accepts a `token` and an `email` supplied directly in the POST body. No verification of the token occurs. Any client can send `{"token": "anything", "email": "victim@example.com"}` and receive a valid JWT session for that email. This is guarded only by a warning log. The backend `.env` placeholder and instructions are clear that configuration is required, but the system is fully operational without it. For a local development setup this is acceptable, but the warning should be surfaced more loudly (e.g. at startup, not just on the first Google auth request).

## Test coverage

There are no automated tests for any of the new auth endpoints or the frontend auth flows. The stated build result is recorded in the commit message; no new test files are added in this change. The critical paths with no coverage include: Google token verification failure (should return 401), duplicate email signup (should return 409), face descriptor dimension mismatch (should return 400), and JWT expiry handling on the `/api/auth/me` route.

</details>

---

<details>
<summary>File map</summary>

- `backend/main.py` — added full auth subsystem: `auth_signup`, `auth_login`, `auth_google`, `auth_face_register`, `auth_face_login`, `auth_face_delete`, `auth_me`, `auth_migrate_guest`; replaced `CORS(app)` with explicit origin config; added JWT, bcrypt, and google-auth imports
- `backend/requirements.txt` — added `google-auth>=2.23.0`; existing entries unchanged
- `backend/.env` — added `JWT_SECRET`, `GOOGLE_CLIENT_ID`, and `FRONTEND_URL` placeholders with setup instructions
- `frontend/.env.local` — added `NEXT_PUBLIC_GOOGLE_CLIENT_ID` and `NEXT_PUBLIC_API_URL` placeholders with setup instructions
- `frontend/src/contexts/AuthContext.tsx` — new file; full auth context with login, signup, Google, face, and logout
- `frontend/src/components/AuthModal.tsx` — new file; email/password form, Google GSI popup flow, face capture with liveness check and biometric consent

Full diff: not available (no git history in this workspace).

</details>
