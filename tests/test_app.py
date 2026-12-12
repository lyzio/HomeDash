import io, json, pathlib, re, sys, tempfile
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent))
import store
from datetime import timedelta, timezone
tmp = pathlib.Path(tempfile.mkdtemp())
store.DATA, store.CONFIG = tmp, tmp / "config.json"
import requests, sources, render, app as A

now = sources.now()
def stamp(h): return (now + timedelta(hours=h)).replace(minute=0).astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
fake = {
 "elpris": {"best": {"today": {"kr": 4.423, "name": "Testladdaren"}}},
 "smhi": {"timeSeries": [{"time": stamp(h), "intervalParametersStartTime": stamp(h-1),
          "data": {"air_temperature": -4.4 - h, "wind_speed": 3.9, "precipitation_amount_mean": 0.1, "symbol_code": 26}} for h in range(1, 5)]},
 "brand": {"colors": [{"role": "primary", "hex": "#F53B57"}], "fonts": []},
 "geo": {"results": [{"name": "Testby", "latitude": 59.0, "longitude": 18.0, "country": "Sverige"}]},
}
class R:
    def __init__(s, d): s.d = d
    def raise_for_status(s): pass
    def json(s): return s.d
def get(url, **kw):
    return R(fake[next(k for k in ("elpris", "smhi", "brand", "geo") if (k if k != "geo" else "geocoding") in url)])
requests.get = get

c = A.app.test_client()
def token(path): return re.search(r'name="csrf" value="(\w+)"', c.get(path).text).group(1)
assert c.get("/").status_code == 200
assert c.get("/admin").status_code == 302
assert c.post("/login", data={"pin": "1234", "pin2": "1234"}).status_code == 400
t = token("/login")
assert c.post("/login", data={"csrf": t, "pin": "1234", "pin2": "1234"}).status_code == 302
assert "Testby" in c.get("/admin?ort=test").text
c.post("/admin/ort", data={"csrf": t, "name": "Testby", "lat": "59", "lon": "18"})
c.post("/admin/spara", data={"csrf": t, "charge_url": "https://elpris.example/data", "theme": "t-0003", "screen": "inky6", "inky6_pris": "green", "bwr_pris": "red"})
page = c.get("/").text
assert "4,42 kr" in page and "Snöfall" in page and "Testby" in page, page
for screen, allowed in render.SCREENS.items():
    r = c.get("/bild.png?skarm=" + screen); assert r.status_code == 200
    pathlib.Path(tmp / f"{screen}.png").write_bytes(r.data)
    from PIL import Image
    used = {col for _, col in Image.open(io.BytesIO(r.data)).getcolors(100)}
    assert used <= {render.RGB[x] for x in allowed[1] + ["white"]}, used
admin = c.get("/admin").text
assert "best.today.kr = 4.423" in admin and "best.today.name = Testladdaren" in admin
fake["elpris"]["best"]["tomorrow"] = {"kr": 1.5, "name": "Annan"}
for f in tmp.glob("cache_price.json"): f.unlink()
c.post("/admin/spara", data={"csrf": t, "charge_url": "https://elpris.example/data", "theme": "T-0003", "price_title": "Imorgon", "price_path": "best.tomorrow.kr", "name_path": "best.tomorrow.name"})
page = c.get("/").text
assert "Imorgon" in page and "1,50 kr" in page and "Annan" in page

# Nätet nere: senast hämtade data ska visas med tidpunkt
def offline(url, **kw): raise requests.ConnectionError
requests.get = offline
for f in tmp.glob("cache_*.json"):
    entry = json.loads(f.read_text()); entry["time"] -= 2 * 86400; f.write_text(json.dumps(entry))
page = c.get("/").text
assert "1,50 kr" in page and "Snöfall" in page and page.count("Senast hämtat") >= 2, page
assert c.get("/bild.png").status_code == 200
c.post("/logout", data={"csrf": t}); t = token("/login")
for _ in range(5): c.post("/login", data={"csrf": t, "pin": "0000"})
assert "För många" in c.post("/login", data={"csrf": t, "pin": "1234"}).text
print("ALLA TESTER OK")
