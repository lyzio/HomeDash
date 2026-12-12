"""Spotpris, nedräkning, egen JSON, RSS och solens tider."""
import io, pathlib, re, sys, tempfile
from datetime import date, timedelta
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent))
import store
tmp = pathlib.Path(tempfile.mkdtemp())
store.DATA, store.CONFIG = tmp, tmp / "config.json"
import requests, extras, render, sources, app as A
from PIL import Image

today = sources.now().date()
spot = [{"SEK_per_kWh": 0.5 + h / 100, "time_start": f"{today}T{h:02d}:{q:02d}:00+01:00"}
        for h in range(24) for q in (0, 15, 30, 45)]
mine = {"a": {"temp": 21.5, "name": "Bastun", "on": True}, "list": [1, 2]}
rss = """<?xml version="1.0"?><rss version="2.0"><channel><title>Testnytt</title>
<item><title>F&#246;rsta rubriken &amp; mer</title></item><item><title><![CDATA[<b>Andra</b> rubriken som är rätt lång och därför behöver två rader på skärmen]]></title></item>
<item><title>&lt;script&gt;alert(1)&lt;/script&gt;Tredje</title></item></channel></rss>""".encode()
atom = b'<feed xmlns="http://www.w3.org/2005/Atom"><title>Atomflodet</title><entry><title>En post</title></entry></feed>'

class R:
    def __init__(s, data): s.data, s.content = data, data if isinstance(data, bytes) else b""
    def raise_for_status(s): pass
    def json(s): return s.data
def get(url, **kw):
    if "elprisetjustnu" in url:
        assert url.endswith(f"/{today:%Y/%m-%d}_SE3.json"), url
        return R(spot)
    if "mine" in url: return R(mine)
    if "feed" in url: return R(rss)
    raise requests.ConnectionError
requests.get = get

assert extras.parse_feed(rss)["titles"][0] == "Första rubriken & mer"
assert "<" not in " ".join(extras.parse_feed(rss)["titles"])
assert extras.parse_feed(atom) == {"name": "Atomflodet", "titles": ["En post"]}
for bad in (b'<!DOCTYPE x [<!ENTITY a "b">]><rss/>', b"<html></html>", b"inte xml"):
    try:
        extras.parse_feed(bad)
        raise AssertionError(bad)
    except (ValueError, SyntaxError):
        pass

# Solen: rimliga tider i Stockholm, midnattssol och polarnatt i Kiruna
def minutes(t): return int(t[:2]) * 60 + int(t[3:])
for day, up, down in ((date(2026, 12, 12), "08:33", "14:47"), (date(2026, 6, 21), "03:31", "22:08"),
                      (date(2026, 3, 20), "05:50", "18:03")):
    got = extras.sun(day, 59.33, 18.07)
    assert abs(minutes(got[0]) - minutes(up)) <= 4 and abs(minutes(got[1]) - minutes(down)) <= 4, (day, got)
assert extras.sun(date(2026, 6, 21), 67.86, 20.23) is None and extras.sun(date(2026, 12, 21), 67.86, 20.23) is None

c = A.app.test_client()
def token(path): return re.search(r'name="csrf" value="(\w+)"', c.get(path).text).group(1)
t = token("/login")
c.post("/login", data={"csrf": t, "pin": "1234", "pin2": "1234"})
def save(**fields):
    return c.post("/admin/spara", data={"csrf": t, **fields}, follow_redirects=True).text

# Utan inställningar: varje ruta säger vad som saknas
save(box1="spot", box2="countdown", box3="json", box4="rss")
page = c.get("/").text
for text in ("Inget elområde valt", "Inget datum inlagt", "Ingen JSON-länk inlagd", "Inget RSS-flöde inlagt"):
    assert text in page, text
assert c.get("/bild.png").status_code == 200

target = today + timedelta(days=12)
save(spot_area="SE3", countdown_name="Julafton", countdown_date=str(target), json_url="https://mine.example/x",
     rss_url="https://feed.example/rss")
admin = c.get("/admin").text
assert "a.temp = 21.5" in admin and "list.0 = 1" in admin
save(json_path="a.temp", json_sub="a.name", json_unit="°", json_title="Bastun nu")
page = c.get("/").text
hour = sources.now().hour
for text in (f"{50 + hour} öre", "Lägst 50 öre kl 00", "Högst 73 öre kl 23", "Julafton", "dagar kvar",
             "Bastun nu", "21,5 °", "Bastun", "Testnytt", "Första rubriken &amp; mer", "Elpriset just nu.se"):
    assert text in page, text
assert "<script>alert" not in page
assert "måste börja med" in save(json_url="file:///etc/passwd", rss_url="https://feed.example/rss")
assert store.load()["json_url"] == "https://mine.example/x"
for keys in (("spot", "countdown", "json", "rss"), ("rss", "spot"), ("countdown", "json", "rss"),
             ("price", "weather", "spot", "rss", "countdown")):
    save(**{f"box{n}": (keys[n - 1] if n <= len(keys) else "") for n in range(1, 6)})
    for screen, (_, allowed) in render.SCREENS.items():
        for size in render.SIZES:
            r = c.get(f"/bild.png?skarm={screen}&storlek={size}")
            assert r.status_code == 200
            used = {col for _, col in Image.open(io.BytesIO(r.data)).getcolors(100)}
            assert used <= {render.RGB[x] for x in allowed + ["white"]}, (keys, screen, used)
print("EXTRA RUTOR OK")
