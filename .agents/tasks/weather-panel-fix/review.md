# Review — Weather panel: searched location must drive time/weather display (pass 2)

Reviewed artifacts (this checkout has no VCS metadata — `git status` reports "not a git repository"; the coder's recorded evidence was read from workspace files instead):
- `backend/main.py` — `/api/geocode` ranking (lines 1881–2095), `/api/weather/coords` (lines 2273–2441), activity skip/log lists (lines 45–63)
- `frontend/src/components/WeatherWidget.tsx` (whole file, unchanged since the prior pass — mtime 17:15:00)
- Read for consequence only: `frontend/src/components/EmergencyFinder.tsx` (`/api/geocode` consumer, line 245; `arvos_home_location` writer), `backend/main.py` imports/globals (`_haversine` line 1581, `_last_overpass_ts` line 1526, throttle line 1846)

Recorded verification evidence (read, not re-run):
- `geo_verify.txt` (17:25:11) and `weather_verify.txt` (17:25:17) both postdate the changed `backend/main.py` (17:24:12), and were produced by `.agents/tasks/weather-panel-fix/verify_step.py` against the running backend. Weather rows for the same instant: Kolkata area `tz=Asia/Kolkata 05:25 PM 20 °C`, New York `America/New_York 06:55 AM 0 °C`, Tokyo `Asia/Tokyo 08:55 PM 5 °C` (with snow days), Berlin `Europe/Berlin 12:55 PM 8 °C`, Salem (Tamil Nadu) `Asia/Kolkata 29 °C` — four distinct zones, times, temperatures and forecast series, plus the ambiguous domestic case.
- `py_compile backend/main.py` exits 0 (spot-checked, exit code 0). Frontend build artifact `frontend/.next/BUILD_ID` (17:22:31) postdates `WeatherWidget.tsx` (17:15:00); no frontend file changed in this pass.

## Prior blocker — resolved
Pass 1 blocked because `/api/geocode` ranked the whole merged result set by pure global importance whenever any worldwide-fallback hit was present, discarding the regional bias for mixed result sets. The fix keeps result origin as a ranking input instead of a switch (`backend/main.py`):
- Each place is carried with its attempt origin (`all_places` entries are `(place, origin_worldwide)`, lines 1966–2008) and results expose `origin_worldwide` (line 2064).
- Each result is classified into `rank_tier` 0/1 by `exact_match` (primary name equals a normalized query form, line 2041) and `is_settlement` (place/boundary class or settlement type, lines 2042–2047); `rank_sub` marks worldwide-origin tier-0 hits (line 2066).
- Sorting (lines 2078–2087) uses key `(tier, sub, distance_slot, -importance)`: tier-0 domestic settlements by distance, tier-0 worldwide settlements by importance, tier-1 POIs/partial matches by distance then importance; the no-bias branch orders by `(tier, sub, -importance)`. Helper fields `rank_tier`/`rank_sub` are popped before the payload is returned (lines 2088–2090).

This addresses the triggering path from pass 1: mixed queries keep the domestic exact-name settlement on top, while distant queries with only domestic noise ("Takyo", a Mumbai shop named "New York", the Siliguri "Berlin Kaffeehaus") still resolve to the intended city because that noise fails the exact-name-settlement test. The recorded run confirms it end to end: `Tokyo` → 東京都 (35.6769/139.7639) ranked above Takyo, Arunachal Pradesh; `New York` → New York, United States above the Khetwadi shop; `Berlin` → Berlin, Deutschland above the Siliguri cafe; `Washington` → Washington, District of Columbia; `Salem`, `Hyderabad` and `Kolkata` resolve to the Indian places first with ascending distance ordering. The refinement over the literal pass-1 correction is justified and recorded in `fix_notes.md`: a hard "domestic tier first" ordering re-broke distant-city resolution because Nominatim's country-restricted attempts return weak domestic noise that would outrank the intended foreign city; classifying by exact-name settlement match preserves both requirements at once.

The pass-1 non-blocking latent fault is also fixed: the forecast day-label `except (ValueError, TypeError)` branch now falls back to `day_times[i]` (line 2399), removing the undefined `days[i]` reference that could have 500'd the whole weather payload.

## Requirement checks (re-verified against current code and recorded evidence)
- Searched location drives the fetch: `loadWeatherBySearch` resolves the query through `GET /api/geocode` with the user's position only as bias, then calls `loadWeatherByCoords(top.lat, top.lon, display_name)` → `GET /api/weather/coords?lat&lon&name`. No cache keyed to the user's position; each search re-fetches. Pass.
- Timezone-correct local time: `/api/weather/coords` requests Open-Meteo with `&timezone=auto` (line 2318), derives `now_local` from the returned `utc_offset_seconds` (lines 2379–2383) and returns `reportedAt`/`localDate`/`timezone`; the frontend renders those strings with no local `Date` formatting. Recorded runs show distinct zones/times. Pass.
- Searched location's temperature/forecast: same Open-Meteo call's `current` and `daily` series for the searched coordinates build the payload and five forecast rows. Pass.
- Search resolves the intended city: exact-name settlement tier plus worldwide fallback; `geo_verify.txt` confirms Tokyo/New York/Berlin/Washington. Pass.
- Regional bias first: tier/sub ordering keeps domestic exact-name settlements ahead of worldwide hits and tier-1 POIs distance-first; Salem/Hyderabad/Kolkata evidence confirms. Pass (prior blocker resolved).
- Real current position kept separate from the viewed location: `userLocation`/`userLocationRef` only bias searches and restore the current-location view; rendered data comes from `currentWeather`/`forecast` set per fetch. Pass.
- No silent fallback to the current location: search failures surface "No place found for …" notifications and log a failed activity; nothing substitutes the user's coordinates. Pass.
- UI labels accurate: "Weather Forecast", "5-Day Forecast" (five rows from `range(1, 6)`), "Current Location", "Local time {reportedAt} · {timezone}". Pass.
- Scope and dependencies: only the geocode ranking/weather path changed in this pass; both use existing `requests`/Nominatim/Open-Meteo calls, no new packages. The shared `/api/geocode` change also feeds the emergency/map panel, and its POI behaviour is preserved (tier-1, distance-first) — confirmed by the recorded `hospitals near me` ordering cited in `fix_notes.md`. Pass.
- Current-location default view: mount effect prefers the persisted `arvos_home_location` pin, else `navigator.geolocation`; the Kolkata baseline row in `weather_verify.txt` shows the default view returning real local data. Pass.
- Required verification recorded: build/run plus weather searches for New York, Tokyo and Berlin (and the ambiguous Salem case) with differing local time/timezone/temperature/forecast, in `weather_verify.txt`/`geo_verify.txt` with the reproduction script. Pass.

## Findings
None blocking. One cosmetic note only, carried from pass 1 and unchanged in effect: searched-city headings use the geocoder's full `display_name`, so labels can be long Nominatim strings (e.g. the localized Tokyo display name). No action required.

## Verdict
**APPROVED** — the prior blocker is fixed and verified, the latent day-label fault is removed, and all approved requirements are met by the code plus the recorded evidence.
