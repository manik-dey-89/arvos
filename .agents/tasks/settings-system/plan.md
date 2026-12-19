# Implementation Plan — AARIEES Settings System

Goal: turn the Settings page from local-only `useState` into a real, persisted,
app-wide settings system with working themes, voice, notifications, privacy
routing, API management, and Import/Export/Reset. Preserve all existing UI
styling, layout, and features. No new frameworks. No git in this repo.

## Verified facts from the audit (ground every item in these)

- Stack: Next.js 14 app router + React 18 + TS (strict) + Tailwind 3.3 in
  `frontend/`; Flask + SQLite (`chat_history.db`) in `backend/main.py` (4467
  lines). No Electron anywhere. Build = `cd frontend && npm.cmd run build`
  (runs TS type-check). Lint = `cd frontend && npm.cmd run lint`. Backend syntax
  check = `& ".\.venv\Scripts\python.exe" -m py_compile backend\main.py`.
- `frontend/src/components/SettingsPanel.tsx`: settings live in a single local
  `useState`. `updateSetting` only `setSettings` + `addNotification(...)`.
  Nothing persists, nothing propagates. `accentColor` renders via
  `bg-${color}-500` (Tailwind JIT cannot generate interpolated classes → broken).
  `voiceStyle` options are `polite/casual/formal` — but the real voice page uses
  `polite/friendly/casual/professional/excited/calm`. Export/Import/Reset only
  touch local state.
- `frontend/src/app/layout.tsx`: server layout, wraps children in `AuthProvider`,
  sets `<html className="dark">` + a fixed dark gradient div
  `bg-gradient-to-br from-slate-900 via-purple-900 to-slate-900`. `Toaster`
  from `react-hot-toast`.
- `frontend/src/app/page.tsx`: `Home()` defines
  `addNotification = (m) => toast.success(m)` and passes it to Chat, Voice,
  Dashboard, Emergency. `VoiceAssistantPage` keeps its own local
  `volume/speed/voiceStyle` state and syncs them into an engine ref `E` via
  `useEffect`; `speak()` uses `u.rate = style.rate * e.speed`, `u.volume`,
  `u.pitch`, `u.voice`. `callAPI` POSTs to `${API_URL}/api/chat/stream` and
  always calls `speak(full)`. `toggleMic` starts `SpeechRecognition`+VAD with no
  enable gate. Settings lives as a Dashboard section (`DashboardPage` →
  `<SettingsPanel addNotification={...}/>`).
- `frontend/src/components/ChatInterface.tsx`: sends to
  `${API}/api/conversations/${cid}/messages` (not `/api/chat/stream`), uses
  `authHeaders()` with `aariees_token`. Already receives `addNotification` as a
  prop → notifications gate for free once `Home.addNotification` is gated.
- `backend/main.py`: `init_chat_db()` creates tables at import (called L3135);
  `_db()` (L3137) returns a `sqlite3` conn with `row_factory=Row`, used as
  `with _db() as con:`. `call_ollama_stream(messages)` (L308) hardcodes
  `model:"phi3:mini"` and `http://localhost:11434/api/chat`, used by
  `/api/chat/stream` (L402), `/api/chat` (L450), and
  `/api/conversations/<cid>/messages` `add_message` (L3465). `get_user_id()`
  (L739) returns user id from the Bearer token or `'guest'`. `log_activity()`
  (L3141) writes `activity_log`; `log_conversation()` (top of file) writes
  `chat_log.txt`. No `/api/settings` route, no settings table.
- `frontend/src/lib/api.ts`: `export const API_URL = process.env.NEXT_PUBLIC_API_URL || 'http://localhost:5000'`.
- `frontend/tailwind.config.js`: `darkMode: 'class'`, content globs cover
  `src/components`, `src/app`, `src/pages`.

## Canonical settings schema (single source of truth: store + backend + export)

`frontend/src/lib/settings.ts` defines `DEFAULT_SETTINGS` and the TS type. The
backend `DEFAULT_SETTINGS` dict in `main.py` mirrors it. Export/Import/Reset
all use this shape.

```
{
  // General
  voiceEnabled: true,
  autoVoiceResponse: true,
  // Voice
  voiceStyle: 'polite',        // polite|friendly|casual|professional|excited|calm
  voiceRate: 175,              // slider 50-300; voice page derives speed = voiceRate/175
  voiceVolume: 0.9,            // 0-1, feeds speechSynthesis volume
  voiceRecognition: true,       // gates mic / SpeechRecognition
  // Appearance
  theme: 'dark',               // light|dark|auto
  accentColor: 'purple',       // purple|blue|green|red|orange
  fontSize: 'medium',           // small|medium|large
  compactMode: false,
  // Notifications
  notificationsEnabled: true,
  soundAlerts: true,
  desktopNotifications: false,
  // Privacy & Security
  localProcessing: true,        // true = local Ollama, false = cloud endpoint
  dataCollection: false,        // gates analytics logging
  // System (persisted preference; OS action requires Electron/desktop)
  autoStart: false,
  systemTray: true,
  minimizeToTray: true,
  // API Settings
  llmApiEndpoint: '',           // cloud LLM endpoint (OpenAI-compatible)
  llmApiKey: '',                // cloud LLM key
  llmModel: 'phi3:mini',        // model name (local + cloud)
  youtubeApiKey: '',
  spotifyClientId: '',
  weatherApiKey: '',
  newsApiKey: ''
}
```

Reconciliations (decisions, not options):
- `voiceRate` 50-300 (default 175) maps to the voice page's `speed` multiplier as
  `speed = voiceRate / 175` → 175 = 1.0× (matches the page's current default).
- `voiceStyle` options unified to the page's real `voiceStyles` set; drop
  `formal` (not implemented), keep `professional` as its equivalent.
- Accent names → hex/rgb: purple #a855f7 (168,85,247), blue #3b82f6
  (59,130,246), green #22c55e (34,197,94), red #ef4444 (239,68,68), orange
  #f97316 (249,115,22).

---

# Implementation Plan

- [ ] 1. FEAT-001 — Foundation: settings store/context, default schema, and
      persistence (localStorage + backend `/api/settings` + `user_settings`
      table), plus import/export/reset helpers with schema validation.
      Files created: `frontend/src/lib/settings.ts` (DEFAULT_SETTINGS, types,
      `validateSettings`, `mergeSettings`, ACCENT/THEME/FONT/VOICE maps,
      `exportSettingsJson`, `importSettingsJson`),
      `frontend/src/lib/notifications.ts` (`playNotificationSound()` via WebAudio,
      `requestDesktopPermission()`, `fireDesktopNotification(msg)`),
      `frontend/src/contexts/SettingsContext.tsx` (`SettingsProvider` +
      `useSettings()`; loads from localStorage `aariees_settings` then GETs
      `/api/settings`; `updateSetting`/`updateSettings`/`setAll`/
      `resetSettings`; writes localStorage + best-effort PUT `/api/settings`;
      effects apply theme (`dark` class on `document.documentElement`),
      accent (`--aariees-accent`/`--aariees-accent-rgb`), and font-size
      (`document.documentElement.style.fontSize`) instantly).
      Files modified: `frontend/src/app/layout.tsx` (wrap children in
      `<SettingsProvider>` inside `<AuthProvider>`; change the fixed gradient
      div to `className="app-shell-bg min-h-screen"`; keep `className="dark"`
      on `<html>` as the SSR default),
      `frontend/src/app/globals.css` (add `--aariees-accent`,
      `--aariees-accent-rgb`, light/dark `--app-bg`, `.app-shell-bg`,
      `.accent-bg`, `.accent-ring` utilities — additive only),
      `backend/main.py` (in `init_chat_db` add
      `user_settings(user_id TEXT PRIMARY KEY, settings_json TEXT NOT NULL DEFAULT '{}', updated_at TEXT NOT NULL)`;
      add `DEFAULT_SETTINGS` dict; add `get_settings(user_id='guest')` /
      `save_settings(user_id, settings)`; add routes `GET /api/settings`,
      `PUT /api/settings` (validates + upserts, scoped by `get_user_id()`),
      `GET /api/settings/defaults` — placed after `/api/datetime`, before the
      Spotify block).
      Verify: `cd frontend && npm.cmd run build` succeeds with no new TS
      errors; `& ".\.venv\Scripts\python.exe" -m py_compile backend\main.py`
      exits 0.

- [ ] 2. FEAT-002 — Frontend wiring: make every SettingsPanel control drive the
      store and apply for real; wire the voice page and app notifications to the
      store.
      Files modified:
      `frontend/src/components/SettingsPanel.tsx` — replace local `useState`
      with `useSettings()`; every toggle/dropdown/slider calls
      `updateSetting`; General tab `voiceEnabled`/`autoVoiceResponse`; Voice tab
      `voiceStyle` (options = real set), `voiceRate`, `voiceVolume`,
      `voiceRecognition`; Appearance tab `theme`/`accentColor` (buttons use
      inline style `backgroundColor: rgb(var(--aariees-accent-rgb))` instead of
      broken `bg-${color}-500`)/`fontSize`; Notifications tab
      `notificationsEnabled`/`soundAlerts`/`desktopNotifications` (turning ON
      calls `requestDesktopPermission()`; revert + toast if denied); Privacy
      tab `localProcessing`/`dataCollection`; System tab
      `autoStart`/`systemTray`/`minimizeToTray` with a visible
      "Requires Electron/desktop app to take effect" banner; API tab real
      editable `llmApiEndpoint`/`llmApiKey`/`llmModel` +
      `youtubeApiKey`/`spotifyClientId`/`weatherApiKey`/`newsApiKey` (empty by
      default, password inputs); Management buttons: Import (file →
      `importSettingsJson` → `setAll`), Export (`exportSettingsJson`), Reset All
      (custom confirm modal via framer-motion/AnimatePresence; on confirm
      `resetSettings()`).
      `frontend/src/app/page.tsx` — `Home()`: make `addNotification` a
      `useCallback` that returns early when `!notificationsEnabled`, else
      `toast.success(msg)` + (`soundAlerts` ? `playNotificationSound()` : null)
      + (`desktopNotifications` && permission granted ?
      `fireDesktopNotification(msg)` : null). `VoiceAssistantPage`: read
      `voiceEnabled`, `voiceStyle`, `voiceRate`, `voiceVolume`,
      `voiceRecognition`, `autoVoiceResponse` from `useSettings()`; remove the
      local `volume`/`speed`/`voiceStyle` `useState` (source them from the
      store; keep the existing `useEffect`s that sync `E.current`); Controls
      panel sliders bind to store (`voiceVolume` 0-1, `voiceRate` 50-300,
      `voiceStyle` buttons → `updateSetting`); `toggleMic` returns early with a
      toast when `!voiceEnabled`, and the recognition start path skips mic when
      `!voiceRecognition`; `callAPI` only calls `speak(...)` when
      `autoVoiceResponse`, otherwise goes straight to idle/listening.
      Verify: `cd frontend && npm.cmd run build` succeeds; `npm.cmd run lint`
      introduces no new errors.

- [ ] 3. FEAT-003 — Backend inference routing + analytics gating: route local vs
      cloud and model selection from settings; gate usage logging behind
      `dataCollection`.
      Files modified: `backend/main.py` — refactor `call_ollama_stream(messages)`
      to `call_ollama_stream(messages, model='phi3:mini')` (use the passed
      model in the payload); add
      `call_cloud_stream(messages, endpoint, api_key, model)` (OpenAI-compatible
      `/v1/chat/completions` SSE → yield `delta.content`); add
      `generate_completion_stream(messages, user_id='guest')` dispatcher that
      reads `get_settings(user_id)`, uses `llmModel` (default `phi3:mini`), and
      calls `call_ollama_stream` when `localProcessing` is true OR cloud is
      unconfigured, else `call_cloud_stream`; replace the three call sites
      (`/api/chat/stream` L402, `/api/chat` L450, `add_message` L3465) with
      `generate_completion_stream(messages, get_user_id())`; add
      `is_data_collection_enabled(user_id='guest')` and guard
      `log_activity()` and `log_conversation()` to return early when false
      (wrap in try/except so a missing request context never breaks a route).
      Leave vision (`analyze_image_with_ollama`) and `summarize_with_ollama` on
      local Ollama. Do not alter other routes.
      Verify: `& ".\.venv\Scripts\python.exe" -m py_compile backend\main.py`
      exits 0; optional one-shot smoke: start backend, `curl
      http://localhost:5000/api/settings` returns `{"settings":{...}}`, then
      stop it (no repeated launches).

- [ ] 4. Convergence — final verification (single pass): run
      `cd frontend && npm.cmd run build` and `npm.cmd run lint`, and
      `py_compile backend/main.py`; fix only cross-file seams and type/lint
      regressions caused by FEAT-1/2/3; confirm no settings-related console
      errors and that theme/voice/notification/import-export/reset behave per
      the brief. Do not start the dev server repeatedly.

## Digest (blocks to change; coder opens a file only to edit it)

- `frontend/src/lib/settings.ts` (NEW): exports `DEFAULT_SETTINGS`,
  `SettingsSchema` type, `validateSettings(obj): {ok, settings, errors}`,
  `mergeSettings(partial)`, `ACCENT_COLORS`, `VOICE_STYLES`, `FONT_SIZE_PX`,
  `exportSettingsJson(settings)`, `importSettingsJson(raw): {ok, settings,
  error}`.
  Test: `npm.cmd run build` type-checks consumers.
- `frontend/src/lib/notifications.ts` (NEW): `playNotificationSound()` (WebAudio
  oscillator), `requestDesktopPermission(): Promise<'granted'|'denied'|'default'|'unsupported'>`,
  `fireDesktopNotification(title, body)`.
  Test: build type-checks; runtime used by `Home.addNotification`.
- `frontend/src/contexts/SettingsContext.tsx` (NEW): `SettingsProvider` +
  `useSettings()` returning `{settings, updateSetting, updateSettings, setAll,
  resetSettings}`; localStorage key `aariees_settings`; syncs to
  `${API_URL}/api/settings`; applies theme/accent/font effects.
  Test: build; consumers (`SettingsPanel`, `page.tsx`) compile.
- `frontend/src/app/layout.tsx` (EDIT): import `SettingsProvider`; wrap
  children `<AuthProvider><SettingsProvider>{children}</SettingsProvider></AuthProvider>`;
  change the gradient wrapper div className to `app-shell-bg min-h-screen`.
  Test: `npm.cmd run build`.
- `frontend/src/app/globals.css` (EDIT, additive): add accent vars + `.app-shell-bg`
  (light `--app-bg` soft light gradient; `.dark --app-bg` =
  `linear-gradient(to bottom right,#0f172a,#4c1d95 40%,#0f172a)` to match the
  existing dark look exactly) + `.accent-bg`/`.accent-ring` utilities.
  Test: build; dark mode visually unchanged.
- `frontend/src/components/SettingsPanel.tsx` (EDIT): delete local `settings`
  state + `updateSetting`/`resetSettings`/`exportSettings`/`importSettings`;
  use `useSettings()`; fix accent buttons; add System "requires Electron"
  banner; add Reset confirm modal; desktop-notification permission on enable.
  Test: build + lint.
- `frontend/src/app/page.tsx` (EDIT): `Home.addNotification` gated by store;
  `VoiceAssistantPage` reads voice settings from `useSettings()`, removes
  duplicated local state, gates `toggleMic`/`speak` by `voiceEnabled`/
  `voiceRecognition`/`autoVoiceResponse`.
  Test: build + lint.
- `backend/main.py` (EDIT): `init_chat_db` + `user_settings` table;
  `DEFAULT_SETTINGS`/`get_settings`/`save_settings`; `GET|PUT /api/settings`,
  `GET /api/settings/defaults`; `call_ollama_stream(messages, model)`;
  `call_cloud_stream`; `generate_completion_stream`; 3 call-site replacements;
  `is_data_collection_enabled` + guards in `log_activity`/`log_conversation`.
  Test: `py_compile`; `/api/settings` smoke.

What passes today (baseline): `cd frontend && npm.cmd run build` is the
verification gate (strict TS). Backend changes verified by `py_compile`. No test
framework exists; there are no unit tests to run.
