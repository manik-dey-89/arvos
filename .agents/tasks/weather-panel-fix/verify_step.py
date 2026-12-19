"""Ad-hoc verification for the weather-panel geocode ranking fix."""
import json
import urllib.parse
import urllib.request

BASE = "http://127.0.0.1:5000"
BIAS = {"lat": 22.5726, "lon": 88.3639}  # user near Kolkata, India


def get(path, params):
    url = f"{BASE}{path}?{urllib.parse.urlencode(params)}"
    with urllib.request.urlopen(url, timeout=60) as r:
        return json.loads(r.read().decode())


geo_lines = []
for q in ["Kolkata", "Hyderabad", "Salem", "Tokyo", "New York", "Berlin", "Washington"]:
    data = get("/api/geocode", {"q": q, "limit": 5, **BIAS})
    geo_lines.append(f"query={q!r} count={data.get('count')}")
    for r in data.get("results", []):
        geo_lines.append(
            "  {name} | {disp} | lat={lat} lon={lon} | origin_worldwide={ow} distance={dist}".format(
                name=r["name"],
                disp=r["display_name"][:90],
                lat=r["lat"], lon=r["lon"],
                ow=r.get("origin_worldwide"),
                dist=r.get("distance"),
            )
        )
open("geo_verify.txt", "w", encoding="utf-8").write("\n".join(geo_lines) + "\n")

wx_lines = []
CITY_COORDS = [
    ("Kolkata (user current area)", 22.5726, 88.3639),
    ("New York", 40.7127, -74.0060),
    ("Tokyo", 35.6768, 139.7638),
    ("Berlin", 52.5173, 13.3951),
    ("Salem, Tamil Nadu (ambiguous-bias check)", 11.6643, 78.1460),
]
for label, lat, lon in CITY_COORDS:
    d = get("/api/weather/coords", {"lat": lat, "lon": lon})
    wx_lines.append(
        f"{label}: location={d['location']!r} tz={d.get('timezone')} "
        f"time={d['reportedAt']} date={d.get('localDate')} temp={d['temperature']}C "
        f"weather={d['weather']}"
    )
    for f in d.get("forecast", []):
        wx_lines.append(f"    forecast {f['date']} high={f['high']} low={f['low']} {f['weather']} precip={f['precipitation']}%")
open("weather_verify.txt", "w", encoding="utf-8").write("\n".join(wx_lines) + "\n")
print("\n".join(geo_lines))
print()
print("\n".join(wx_lines))
