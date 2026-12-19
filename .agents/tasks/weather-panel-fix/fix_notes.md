# Fix notes — geocode ranking refinement (review blocker)

Workspace has no git metadata (`git status`: not a repository), so verification
evidence is recorded here and in `geo_verify.txt` / `weather_verify.txt`
(regenerated after this change); reproduction script:
`.agents/tasks/weather-panel-fix/verify_step.py`.

## Blocker addressed
`/api/geocode` in `backend/main.py` ranked the whole merged result list by pure
global importance whenever any worldwide-fallback hit was present, discarding
the regional bias. Results are now tagged with their attempt origin
(`origin_worldwide`), and origin is a ranking input rather than a switch.

## Deviation from the reviewer's literal correction, with reason
Sorting solely as "country-restricted tier first, worldwide tier after" was
implemented first and then verified live; it fixed ambiguous domestic names but
re-broke the reported bug for distant cities, because Nominatim's
country-restricted attempts also return weak domestic noise whose ranking tier
is domestic:

- `Tokyo` → top result `Takyo, Hiya, Sangram SDO, Arunachal Pradesh, India`
  (ranked above the real `東京都, 日本`)
- `New York` → top result a shop named "New York" in Khetwadi, Mumbai
- `Berlin` → top result `Berlin Kaffeehaus`, Siliguri (cafe), ahead of
  `Berlin, Deutschland`

That output is recorded in the first run of `verify_step.py`; it is exactly the
wrong-location behaviour the user reported, so the tier definition was refined
rather than shipped.

## Final ranking (backend/main.py, geocode endpoint)
Each result is classified during result construction:

- `exact_match` — the result's primary name equals the (casefolded, stripped)
  query text.
- `is_settlement` — Nominatim class `place`/`boundary`, or a settlement-level
  type (`city`, `town`, `village`, `municipality`, `administrative`, `county`,
  `state`, `country`, `suburb`, `borough`).

Tier 0 = `exact_match and is_settlement`; tier 1 = everything else. With a bias
point, sorting key is `(tier, origin_subtier, distance_slot, -importance)`,
where tier 0 domestic hits order by distance then importance, tier 0 worldwide
hits order by importance (so `Tokyo`/`New York`/`Berlin`/`Washington` resolve to
the intended city), and tier 1 (POIs, substring matches such as the Mumbai
"New York" shop, the Siliguri cafe, or "Takyo") orders by distance then
importance, preserving the emergency/map panel's distance-first behaviour.
Without a bias point, ordering is `(tier, subtier, -importance)`. The helper
rank fields are popped before the JSON payload is returned; `origin_worldwide`
is retained for observability.

Also fixed in the same endpoint's sibling weather route: the forecast day-label
`except (ValueError, TypeError)` branch referenced an undefined `days[i]`
(latent `NameError` → whole-payload 500); it now falls back to `day_times[i]`.

## Verification performed (single backend run after the change, then stopped)
- `py_compile backend/main.py` — clean.
- Frontend `npm run build` completed; `frontend/.next/BUILD_ID` (17:22) is newer
  than `WeatherWidget.tsx` (17:15); no frontend files were changed in this step.
- Geocode with Kolkata bias (`lat=22.5726&lon=88.3639`), top result per query:
  `Tokyo` → 東京都, 日本 (35.6769/139.7639); `New York` → New York, United States
  (40.7127/-74.0060); `Berlin` → Berlin, Deutschland (52.5174/13.3951);
  `Washington` → Washington, District of Columbia; `Salem` → Salem, Tamil Nadu;
  `Hyderabad` → Hyderabad, Telangana; `Kolkata` → Kolkata, West Bengal
  (distance 5 m from the bias point). Full lists in `geo_verify.txt`.
- POI path shared with the emergency panel (`q=hospitals near me`, same bias)
  returns tier-1 POIs in ascending distance order (1157.2 → 1158.3 km), i.e.
  distance-first ordering is preserved.
- Weather (`/api/weather/coords`) at the same instant, Kolkata-area baseline vs
  searched cities (full rows in `weather_verify.txt`):
  - Kolkata area: tz Asia/Kolkata, 05:25 PM, 20 °C, distinct forecast.
  - New York: tz America/New_York, 06:55 AM, 0 °C, distinct forecast.
  - Tokyo: tz Asia/Tokyo, 08:55 PM, 5 °C, distinct forecast (incl. snow days).
  - Berlin: tz Europe/Berlin, 12:55 PM, 8 °C, distinct forecast.
  - Salem, Tamil Nadu: tz Asia/Kolkata, 29 °C — regional-bias city resolves
    to the Indian Salem and reports its own weather.
