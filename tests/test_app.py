import io, json, pathlib, re, sys, tempfile
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent))
import store
from datetime import timedelta, timezone
tmp = pathlib.Path(tempfile.mkdtemp())
store.DATA, store.CONFIG = tmp, tmp / "config.json"
import requests, sources, render, training, calendars, app as A

now = sources.now()
def stamp(h): return (now + timedelta(hours=h)).replace(minute=0).astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
fake = {
 "elpris": {"best": {"today": {"kr": 4.423, "name": "Testladdaren"}}},
 "smhi": {"timeSeries": [{"time": stamp(h), "intervalParametersStartTime": stamp(h-1),
          "data": {"air_temperature": -4.4 - h, "wind_speed": 3.9, "precipitation_amount_mean": 0.1, "symbol_code": 26}} for h in range(1, 5)]},
 "brand": {"colors": [{"role": "primary", "hex": "#F53B57"}], "fonts": []},
 "github": {"tag_name": "v9.9.9"},
 "geo": {"results": [{"name": "Testby", "latitude": 59.0, "longitude": 18.0, "country": "Sverige"}]},
}
class R:
    def __init__(s, d): s.d = d
    def raise_for_status(s): pass
    def json(s): return s.d
def get(url, **kw):
    return R(fake[next(k for k in ("elpris", "smhi", "brand", "geo", "github") if (k if k != "geo" else "geocoding") in url)])
requests.get = get
import updates
(tmp / "VERSION").write_text("0.1.0")
updates.VERSION = tmp / "VERSION"

c = A.app.test_client()
def token(path): return re.search(r'name="csrf" value="(\w+)"', c.get(path).text).group(1)
assert c.get("/").status_code == 200
assert c.get("/admin").status_code == 302
assert c.post("/login", data={"pin": "1234", "pin2": "1234"}).status_code == 400
t = token("/login")
assert c.post("/login", data={"csrf": t, "pin": "1234", "pin2": "1234"}).status_code == 302
assert "Testby" in c.get("/admin?ort=test").text
c.post("/admin/ort", data={"csrf": t, "name": "Testby", "lat": "59", "lon": "18"})
c.post("/admin/spara", data={"csrf": t, "charge_url": "https://elpris.example/data", "theme_url": "", "screen": "inky6", "inky6_pris": "green", "bwr_pris": "red"})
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
c.post("/admin/spara", data={"csrf": t, "charge_url": "https://elpris.example/data", "theme_url": "", "price_title": "Imorgon", "price_path": "best.tomorrow.kr", "name_path": "best.tomorrow.name"})
page = c.get("/").text
assert "Imorgon" in page and "1,50 kr" in page and "Annan" in page

# Nätet nere: senast hämtade data ska visas med tidpunkt
def offline(*args, **kw): raise requests.ConnectionError
requests.get = offline
for f in tmp.glob("cache_*.json"):
    entry = json.loads(f.read_text()); entry["time"] -= 2 * 86400; f.write_text(json.dumps(entry))
page = c.get("/").text
assert "1,50 kr" in page and "Snöfall" in page and page.count("Senast hämtat") >= 2, page
assert c.get("/bild.png").status_code == 200
# Träning, kalendrar och uppdatering
today = now.strftime("%Y%m%d")
yesterday = (now - timedelta(days=1)).strftime("%Y%m%d")
def ics(*events): return "BEGIN:VCALENDAR\r\nVERSION:2.0\r\n" + "".join(f"BEGIN:VEVENT\r\nUID:{n}\r\n{e}\r\nEND:VEVENT\r\n" for n, e in enumerate(events)) + "END:VCALENDAR\r\n"
week_ago = (now - timedelta(days=7)).strftime("%Y%m%d")
google = ics(f"DTSTART;TZID=Europe/Stockholm:{week_ago}T180000\r\nRRULE:FREQ=WEEKLY\r\nSUMMARY:Veckoträning",
             f"DTSTART;VALUE=DATE:{today}\r\nSUMMARY:Heldagsgrej",
             f"DTSTART;VALUE=DATE:{yesterday}\r\nDTEND;VALUE=DATE:{today}\r\nSUMMARY:Igårgrej")
soverin = ics(f"DTSTART;TZID=Europe/Stockholm:{(now + timedelta(days=1)).strftime('%Y%m%d')}T110000\r\nDTEND;TZID=Europe/Stockholm:{(now + timedelta(days=1)).strftime('%Y%m%d')}T120000\r\nSUMMARY:Morgondagsmöte",
              f"DTSTART;TZID=Europe/Stockholm:{today}T090000\r\nDTEND;TZID=Europe/Stockholm:{today}T100000\r\nSUMMARY:Tandläkare")

class T:
    def __init__(s, text="", code=207): s.text, s.content, s.status_code, s.headers = text, text.encode(), code, {}
    def raise_for_status(s): pass
    def json(s): return s.data

def get2(url, **kw):
    if url.endswith("/wellness"):
        assert kw["auth"] == ("API_KEY", "nyckel123")
        return R([{"id": str(now.date()), "ctl": 50.0, "atl": 60.0}])
    if url.endswith("/activities"):
        return R([{"name": "Distanspass", "type": "Ride", "start_date_local": str(now.date()) + "T07:00:00", "moving_time": 5400, "distance": 42000, "icu_training_load": 80}])
    if "github" in url: return R({"tag_name": "v9.9.9"})
    if url.endswith(".ics"): return T(google, 200)
    return get(url, **kw)

def dav(method, url, **kw):
    body = kw["data"].decode()
    start = '<d:multistatus xmlns:d="DAV:" xmlns:c="urn:ietf:params:xml:ns:caldav">'
    if "current-user-principal" in body:
        inner = "<d:response><d:propstat><d:prop><d:current-user-principal><d:href>/p/</d:href></d:current-user-principal></d:prop></d:propstat></d:response>"
    elif "calendar-home-set" in body:
        inner = "<d:response><d:propstat><d:prop><c:calendar-home-set><d:href>/h/</d:href></c:calendar-home-set></d:prop></d:propstat></d:response>"
    elif "displayname" in body:
        inner = "<d:response><d:href>/h/jobb/</d:href><d:propstat><d:prop><d:displayname>Jobb</d:displayname><d:resourcetype><c:calendar/></d:resourcetype></d:prop></d:propstat></d:response>"
    else:
        assert method == "REPORT"
        inner = f"<d:response><d:propstat><d:prop><c:calendar-data>{soverin}</c:calendar-data></d:prop></d:propstat></d:response>"
    return T(start + inner + "</d:multistatus>")

requests.get, requests.request = get2, dav
sources._retry_after.clear()
for f in tmp.glob("cache_*.json"): f.unlink()
c.post("/admin/spara", data={"csrf": t, "charge_url": "https://elpris.example/data", "theme_url": "https://brand.example/t", "intervals_key": "nyckel123", "form_mode": "percent"})
c.post("/admin/kalender", data={"csrf": t, "kind": "ics", "name": "Google", "url": "https://cal.example/hemlig.ics", "color_ink": "blue"})
c.post("/admin/kalender", data={"csrf": t, "kind": "caldav", "name": "Soverin", "url": "https://caldav.example.net", "user": "u", "password": "hemligt-losen", "color_ink": "red"})
# Sök kalendrar igen: nya läggs till, valda behåller sitt val, inget tas bort
ident = next(x["id"] for x in store.load()["calendars"] if x["kind"] == "caldav")
cfg = store.load(); cfg["calendars"][1]["parts"][0]["show"] = False; store.save(cfg)
assert calendars.merge([{"url": "a", "show": False}], [{"url": "a", "show": True}, {"url": "b", "show": True}]) == (
    [{"url": "a", "show": False}, {"url": "b", "show": True}], 1)
assert "Sök kalendrar igen" in c.get("/admin").text
c.post(f"/admin/kalender/{ident}/sok", data={"csrf": t})
parts = [x for x in store.load()["calendars"] if x["id"] == ident][0]["parts"]
assert len(parts) == 1 and parts[0]["show"] is False, parts
assert c.post(f"/admin/kalender/{ident}/sok", data={"csrf": "fel"}).status_code in (400, 403)
cfg = store.load(); cfg["calendars"][1]["parts"][0]["show"] = True; store.save(cfg)
page = c.get("/").text
# Fasta klockslag, så att testet inte beror på när det körs
real_now = sources.now
sources.now = lambda: real_now().replace(hour=8, minute=0)
page = c.get("/").text
for word in ("Distanspass", "1 h 30 min", "42,0 km", "-20 %", "Optimal", "Tandläkare", "Veckoträning", "Heldagsgrej", "Morgondagsmöte", "Imorgon"):
    assert word in page, word
assert "Igårgrej" not in page
sources.now = lambda: real_now().replace(hour=12, minute=0)
later = c.get("/").text
assert "Tandläkare" not in later and "Heldagsgrej" in later
sources.now = lambda: real_now().replace(hour=8, minute=0)
admin = c.get("/admin").text
assert "/bild.png" in admin and "/bild.png" not in page
pathlib.Path(tempfile.gettempdir(), "admin.html").write_text(admin)
from html.parser import HTMLParser
class Fields(HTMLParser):
    names = set()
    def handle_starttag(s, tag, attrs):
        a = dict(attrs)
        if a.get("form") == "settings" and a.get("name"): s.names.add(a["name"])
Fields().feed(admin)
assert {"charge_url", "theme_url", "display", "price_title", "price_path", "name_path", "intervals_key", "form_mode", "screen", "inky6_pris", "bwr_risk"} <= Fields.names, Fields.names
pathlib.Path(tempfile.gettempdir(), "homedash.html").write_text(page)
for secret in ("nyckel123", "hemlig.ics", "hemligt-losen"):
    assert secret not in admin, secret
assert "Jobb" in admin and "9.9.9" in admin
for screen in render.SCREENS:
    r = c.get("/bild.png?skarm=" + screen); assert r.status_code == 200
    (tmp / f"{screen}.png").write_bytes(r.data)
    pathlib.Path(f"{tempfile.gettempdir()}/homedash-{screen}.png").write_bytes(r.data)
# Alla färger ska gå att välja: rena för allt, blandningar för ytorna
assert "orange" in render.mixes("inky6") and render.mixes("bwr") == ["pattern", "pink"]
ident = store.load()["calendars"][0]["id"]
for screen, (_, allowed) in render.SCREENS.items():
    for colour in render.surfaces(screen):
        data = {"csrf": t, "charge_url": "https://elpris.example/data", "theme_url": "", "screen": screen}
        data.update({f"{screen}_{part}": colour for part in render.PARTS})
        c.post("/admin/spara", data=data)
        saved = store.load()["colors"][screen]
        assert all(saved[z] == colour for z in render.ZONES), saved
        assert (saved["pris"] == colour) == (colour in allowed) or colour in render.MIXES, saved
        assert saved["pris"] in allowed, saved
        c.post(f"/admin/kalender/{ident}", data={"csrf": t, "color_ink": colour})
        assert store.load()["calendars"][0]["colors"][screen] == colour
        for key in ("grey", "optimal"):
            sample = {"last": None, "note": "-", "stale": None,
                      "form": {"fitness": 50.0, "fatigue": 50.0, "label": "0", "key": key, "zone": "Zon"}}
            image = render.draw_dashboard(store.load(), screen, sources.price(store.load()), sources.weather(store.load()),
                                          sample, calendars.today(store.load()), sources.theme(store.load()))
            used = {col for _, col in image.getcolors(100)}
            assert used <= {render.RGB[x] for x in allowed}, used
            if colour == "orange":
                image.save(pathlib.Path(tempfile.gettempdir(), "homedash-orange.png"))
assert "Orange (röd + gul)" in c.get("/admin").text
# Färg per värde: webb och e-ink var för sig, tomt val är standard
before = store.load()["calendars"][0]["colors"]
c.post(f"/admin/kalender/{ident}", data={"csrf": t, "color_ink": "black", "color_web": "pink"})
after = store.load()["calendars"][0]["colors"]
assert after["web"] == "pink" and after["bwr"] == before["bwr"], after
c.post(f"/admin/kalender/{ident}", data={"csrf": t, "color_ink": "black", "color_web": ""})
assert "web" not in store.load()["calendars"][0]["colors"]
base = {"csrf": t, "charge_url": "https://elpris.example/data", "screen": "inky6"}
plain = c.get("/bild.png?skarm=inky6").data
c.post("/admin/spara", data={**base, "web:training.fitness": "green", "web:zone.optimal": "purple",
                             "ink:inky6:training.fitness": "green", "ink:bwr:price.value": "green",
                             "web:price.value": "<script>"})
saved = store.load()
assert saved["web"] == {"training.fitness": "green", "zone.optimal": "purple"}, saved["web"]
assert saved["ink"]["inky6"] == {"training.fitness": "green"} and saved["ink"]["bwr"] == {}, saved["ink"]
assert "color:#4cd97b" in c.get("/").text
assert c.get("/bild.png?skarm=inky6").data != plain
c.post("/admin/spara", data={**base, "web:training.fitness": "", "web:zone.optimal": "",
                             "ink:inky6:training.fitness": ""})
assert store.load()["web"] == {} and store.load()["ink"]["inky6"] == {}
assert c.get("/bild.png?skarm=inky6").data == plain
# 800x600 och svartvitt
from PIL import Image
for screen, (_, allowed) in render.SCREENS.items():
    image = Image.open(io.BytesIO(c.get(f"/bild.png?skarm={screen}&storlek=800x600").data))
    assert image.size == (800, 600) and {col for _, col in image.getcolors(100)} <= {render.RGB[x] for x in allowed + ["white"]}
assert c.get("/bild.png?storlek=9999x9999").status_code == 404
assert render.mixes("bw") == ["pattern", "light", "dark"]
c.post("/admin/spara", data={"csrf": t, "charge_url": "https://elpris.example/data", "screen": "bw", "size": "800x600"})
assert Image.open(io.BytesIO(c.get("/bild.png").data)).size == (800, 600)
c.post("/admin/spara", data={"csrf": t, "charge_url": "https://elpris.example/data", "screen": "inky6", "size": "800x480"})
# Ansluten skärm: ritas när något ändrats, men inte i onödan
import screens, show
sent = []
screens.send = lambda display, path: sent.append((display, path.stat().st_size))
c.post("/admin/spara", data={"csrf": t, "charge_url": "https://elpris.example/data", "display": "waveshare75b"})
assert screens.palette(store.load()) == "bwr"
screens.tick(store.load()); screens.tick(store.load())
assert len(sent) == 1, sent
state = screens.state(); state["time"] -= 400; store.write_json(tmp / "screen_state.json", state)
screens.tick(store.load()); assert len(sent) == 1  # inget ändrat
state["signature"] = "gammal"; store.write_json(tmp / "screen_state.json", state)
screens.tick(store.load()); assert len(sent) == 2
def broken(display, path): raise RuntimeError("Ingen skärm hittades")
screens.send = broken
c.post("/admin/rita", data={"csrf": t}); screens.tick(store.load())
assert "Ingen skärm hittades" in c.get("/admin").text
from PIL import Image
sample = Image.new("RGB", (3, 1), (255, 255, 255)); sample.putpixel((0, 0), (0, 0, 0)); sample.putpixel((1, 0), (255, 0, 0))
black, red = show.red_black(sample)
assert [black.getpixel((x, 0)) for x in range(3)] == [0, 255, 255] and [red.getpixel((x, 0)) for x in range(3)] == [255, 0, 255]
c.post("/admin/spara", data={"csrf": t, "charge_url": "https://elpris.example/data", "display": ""})
# Gammalt temanummer blir en länk
old = store.load(); raw = json.loads(store.CONFIG.read_text()); raw.pop("theme_url"); raw["theme"] = "T-0007"
store.CONFIG.write_text(json.dumps(raw))
assert store.load()["theme_url"].endswith("/teman/T-0007")
store.save(old)
c.post("/admin/uppdatera", data={"csrf": t})
assert (tmp / "update-request").exists()
assert training.zone(-31)[0] == "risk" and training.zone(21)[0] == "transition" and training.zone(0)[0] == "grey"
assert not calendars.same_site("https://caldav.example.net", "https://ond.example.org")
assert not calendars.same_site("https://caldav.example.net", "http://caldav.example.net")

# Bakgrundshämtningen sparar allt utan att någon sida öppnas
for f in tmp.glob("cache_*.json"): f.unlink()
c.post("/admin/spara", data={"csrf": t, "charge_url": "https://elpris.example/data", "theme_url": "https://brand.example/t"})
for f in tmp.glob("cache_*.json"): f.unlink()
A.refresh()
names = {f.name.split("_")[1].split(".")[0] for f in tmp.glob("cache_*.json")}
assert {"price", "weather", "theme", "training", "cal"} <= names, names

# Nätet nere: kalender och träning finns kvar
requests.get, requests.request = offline, offline
sources._retry_after.clear()
for f in tmp.glob("cache_*.json"):
    entry = json.loads(f.read_text()); entry["time"] -= 3600; f.write_text(json.dumps(entry))
page = c.get("/").text
assert "Distanspass" in page and "Tandläkare" in page and "Veckoträning" in page
c.post("/logout", data={"csrf": t}); t = token("/login")
for _ in range(5): c.post("/login", data={"csrf": t, "pin": "0000"})
assert "För många" in c.post("/login", data={"csrf": t, "pin": "1234"}).text
print("ALLA TESTER OK")

# Valbara rutor: två till fem, på webben och e-ink
import app, pet
requests.get = get2
c.post("/logout", data={"csrf": t})
app.failures.update(count=0, until=0)
t = token("/login")
c.post("/login", data={"csrf": t, "pin": "1234"})
state = pet.egg(sources.now().date()); state.update(hatched=True, growth=20); pet.save(state)
def choose(*keys):
    data = {"csrf": t, "charge_url": "https://elpris.example/data"}
    data.update({f"box{n}": k for n, k in enumerate(list(keys) + [""] * (5 - len(keys)), 1)})
    return c.post("/admin/spara", data=data, follow_redirects=True).text
everything = list(render.SECTIONS)
from PIL import Image
for count in range(2, 6):
    for keys in (everything[:count], everything[::-1][:count]):
        choose(*keys)
        page = c.get("/").text
        assert f'class="n{count}"' in page and page.count("<section") == count, (keys, page)
        for screen, (_, allowed) in render.SCREENS.items():
            for size in render.SIZES:
                image = Image.open(io.BytesIO(c.get(f"/bild.png?skarm={screen}&storlek={size}").data))
                assert {col for _, col in image.getcolors(100)} <= {render.RGB[x] for x in allowed + ["white"]}
assert "Välj minst två" in choose("price", "price") and len(store.load()["layout"]) == 5
choose(*everything)
(tmp / "pet.json").unlink()
assert 'class="n4"' in c.get("/").text      # utan ägg visas de fyra andra
print("RUTOR OK")
