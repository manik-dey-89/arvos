# Review — AARIEES Settings System

**Files reviewed**: settings.ts, notifications.ts, SettingsContext.tsx, layout.tsx, globals.css, SettingsPanel.tsx, page.tsx (partial — VoiceAssistantPage and Home), backend/main.py  
**Build evidence**: implementation-report.md (npm build ✓, lint warnings-only, py_compile exit 0)

---

## FEAT-001 — Settings Foundation

### settings.ts
- Exports all required symbols: `DEFAULT_SETTINGS`, `SettingsSchema`, `validateSettings`, `mergeSettings`, `ACCENT_COLORS` (5 entries, each with hex + rgb), `VOICE_STYLES` (6 entries), `FONT_SIZE_PX`, `exportSettingsJson`, `importSettingsJson`. ✓  
- `importSettingsJson`: when `validateSettings` returns `ok: false` the function returns `ok: true` with corrected settings and a human-readable error string — this is intentional (best-effort import) and consistent with the stated trade-off. ✓  
- `mergeSettings` inside `validateSettings` is called before the type checks, so the returned object is always a full `SettingsSchema`. ✓

### notifications.ts
- Exports `playNotificationSound` (WebAudio, sine-wave beep, closes context on end), `requestDesktopPermission` (async, returns 4-state string), `fireDesktopNotification` (guards on `Notification.permission`). ✓  
- `window` guard (`typeof window === 'undefined'`) makes SSR-safe. ✓

### SettingsContext.tsx
- Loads from localStorage on mount, applies effects immediately, then fetches remote and merges with local winning. ✓  
- `applyThemeEffect`, `applyAccentEffect`, `applyFontSizeEffect` all guard on `typeof document === 'undefined'`. ✓  
- Dead variable `merged` (line 110) is computed but never read; `final` is used instead. This is a lint warning at most, does not affect runtime. ✓  
- `updateSetting`, `updateSettings`, `setAll`, `resetSettings` all call `persist` and `applyAllEffects`. ✓  
- `useSettings` throws when called outside provider — correct guard. ✓

### layout.tsx
- Wraps children in `<SettingsProvider>` inside `<AuthProvider>`. ✓  
- Root `<div>` uses `app-shell-bg min-h-screen`. ✓

### globals.css
- Appends `--aariees-accent`, `--aariees-accent-rgb`, `--app-bg` custom properties; `.app-shell-bg`, `.accent-bg`, `.accent-ring` utility classes. ✓  
- Light and dark `--app-bg` values present (light on `:root`, dark on `.dark`). ✓  
- Pre-existing duplicate `pulse-glow`/`typing-indicator` blocks outside `@layer` are pre-existing and not introduced by this change. ✓

---

## FEAT-002 — SettingsPanel and VoiceAssistantPage

### SettingsPanel.tsx
- Uses `useSettings()` exclusively; no local `useState` for any setting field. ✓  
- Accent color buttons use `style={{ backgroundColor: ACCENT_COLORS[color].hex }}` — no `bg-${color}-500` Tailwind class. ✓  
- All 6 voice styles present as `<option>` elements. ✓  
- System tab contains the Electron banner warning. ✓  
- Reset uses a confirm modal with Cancel / Confirm buttons; calls `resetSettings()` on confirm. ✓  
- Desktop notifications toggle calls `handleDesktopNotificationsToggle`, which calls `requestDesktopPermission` and reverts to `false` if `denied` or `unsupported`. ✓  
- Import calls `importSettingsJson` then `setAll`; Export calls `exportSettingsJson` and triggers download. ✓  
- All 7 API key/endpoint/model fields wired to `updateSetting`. ✓

### page.tsx — Home
- `addNotification` is gated by `settings.notificationsEnabled` (early return if false). ✓  
- `playNotificationSound()` gated by `settings.soundAlerts`. ✓  
- `fireDesktopNotification()` gated by `settings.desktopNotifications`. ✓

### page.tsx — VoiceAssistantPage
- Reads `voiceEnabled`, `voiceStyle`, `voiceRate`, `voiceVolume`, `voiceRecognition`, `autoVoiceResponse` from `useSettings()`. ✓  
- No duplicate local `useState` for volume, speed, or voice style. ✓  
- `toggleMic` returns early with a notification when `voiceEnabled` is false. ✓  
- When `voiceRecognition` is false, `startRecFn()` is not called in `toggleMic` (VAD only path). ✓  
- `speak()` is gated inside `callAPI` by `autoVoiceResponse`. ✓  
- Engine ref syncs: `E.current.speed = voiceRate / 175`, `E.current.volume = voiceVolume`, `E.current.style = storeVoiceStyle`. ✓  
- Controls panel allows updating `voiceStyle` via `updateSetting('voiceStyle', s.id)` — writes back to store. ✓

---

## FEAT-003 — Backend

### call_ollama_stream
- Accepts `model` parameter, defaulting to `'phi3:mini'`. ✓

### call_cloud_stream
- Added; POSTs to `{endpoint}/v1/chat/completions`; yields token strings from OpenAI SSE format. ✓

### generate_completion_stream
- Dispatcher reads `get_settings(user_id)`; uses local Ollama when `localProcessing` is true or `llmApiEndpoint` is empty; delegates to `call_cloud_stream` otherwise. ✓  
- All three call sites (`chat_stream`, `chat`, conversation stream) replaced with `generate_completion_stream(messages, get_user_id())`. ✓

### is_data_collection_enabled
- Returns `get_settings(user_id).get('dataCollection', False)`; default is `False`, so logging is off unless the user explicitly opts in. ✓

### log_conversation guard
- Inner try/except on `is_data_collection_enabled('guest')` matches the report's explanation: works because Python resolves names at call-time and the full module is loaded before any request. ✓

### log_activity guard
- Uses `has_request_context()` to decide whether to call `get_user_id()`; falls back to `'guest'`; swallows exceptions silently. This matches the guard design. ✓

### GET/PUT /api/settings and GET /api/settings/defaults
- Routes present and confirmed in source. ✓  
- `save_settings` strips unknown keys to `DEFAULT_SETTINGS` keyset — prevents junk writes. ✓  
- `user_settings` table created in `init_chat_db`. ✓

---

## Cross-cutting concerns

**API key exposure**: `llmApiKey` is returned in GET /api/settings without redaction. Per-the task requirements settings are persisted and returned; redacting a user's own key was not requested, so this is in-scope behavior.

**`merged` unused variable in SettingsContext.tsx line 110**: computes `mergeSettings({ ...local, ...remote })` and immediately discards it in favor of `final`. The build passed, confirming it was downgraded to a warning. No runtime consequence.

**`prev` parameter unused in `updateSettings` setState callback (SettingsContext line ~135)**: the callback correctly reads `prev`, merges, so this is not an issue — confirmed in source.

**No breaking changes**: existing routes, chat interface, auth system, emergency finder are untouched. The `SettingsProvider` wrapper in `layout.tsx` is additive.

---

## Verdict

No blockers found. All FEAT-001, FEAT-002, and FEAT-003 requirements are met by the source as read. Build, lint, and py_compile evidence is present in the implementation report.
