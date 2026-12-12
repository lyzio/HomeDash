"""Gubbens regler, meningar och sidor. Språkmodellen är utbytt mot en liten låtsasserver."""
import io, os, pathlib, re, socket, sys, tempfile, textwrap
from datetime import date, datetime, timedelta

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent))
tmp = pathlib.Path(tempfile.mkdtemp())
llm = tmp / "llm"
llm.mkdir()
with socket.socket() as s:
    s.bind(("127.0.0.1", 0))
    os.environ["HOMEDASH_LLM_PORT"] = str(s.getsockname()[1])
os.environ["HOMEDASH_LLM"] = str(llm)
import store
store.DATA, store.CONFIG = tmp / "data", tmp / "data" / "config.json"
import figure, pet, petview, render, sources, voice, app as A


def at(day, hour=12):
    return datetime(day.year, day.month, day.day, hour, tzinfo=sources.TZ)


def run(state, day, trained={}):
    return pet.advance(state, at(day), trained)


def full(*mondays):
    return {m: 90 for m in mondays}


def weeks(first, count):
    return [first + timedelta(weeks=n) for n in range(count)]


# Ägget: lagt lördag 12/12, kläcks måndag 21/12
born = date(2026, 12, 12)
assert pet.hatch_day(born) == date(2026, 12, 21) and pet.hatch_day(date(2026, 12, 14)) == date(2026, 12, 21)
s = run(pet.egg(born), date(2026, 12, 20))
assert pet.stage(s) == 0 and pet.mood(s) == "egg" and pet.days_to_next(s, date(2026, 12, 12 + 8)) == 1
s = run(s, date(2026, 12, 21))
assert pet.stage(s) == 1 and pet.mood(s) == "happy" and pet.days_to_next(s, date(2026, 12, 21)) == 28

# Fyra veckor per stadie, fullvuxen efter 16 klarade veckor
start = date(2027, 1, 11)  # kläcks
base = pet.egg(date(2027, 1, 4))
s = run(dict(base), start + timedelta(weeks=4), full(*weeks(start, 4)))
assert pet.stage(s) == 2 and s["growth"] == 4
s = run(dict(base), start + timedelta(weeks=16), full(*weeks(start, 16)))
assert pet.stage(s) == 5 and pet.days_to_next(s, start + timedelta(weeks=16)) is None

# Missad vecka: sur, och allt förskjuts två veckor
ok = full(*weeks(start, 8))
del ok[start + timedelta(weeks=1)]
s = run(dict(base), start + timedelta(weeks=2), ok)
assert pet.mood(s) == "sour" and s["growth"] == 1
s = run(s, start + timedelta(weeks=3), ok)
assert pet.mood(s) == "happy" and s["growth"] == 1
s = run(s, start + timedelta(weeks=6), ok)
assert pet.stage(s) == 2 and s["growth"] == 4   # utan missen efter 4 veckor, nu efter 6

# Två missade veckor i rad: död när den andra tar slut
s = run(dict(base), start + timedelta(weeks=2, days=-1))
assert pet.mood(s) == "sour"
s = run(s, start + timedelta(weeks=2))
assert pet.mood(s) == "dead" and pet.days_to_next(s, start) is None
assert run(s, date(2029, 3, 1))["dead"]        # ligger kvar tills den återupplivas

# Matning: en fjärdedel, högst en per dag, fyra dagar räcker
s = run(dict(base), start)
s["feeds"] = [str(start + timedelta(days=n)) for n in range(4)]
assert not pet.can_feed(s, start) and pet.can_feed(s, start + timedelta(days=4))
assert pet.week_minutes(s, start, {}) == 90
assert pet.mood(run(s, start + timedelta(weeks=1))) == "happy"
# Träning räknas i minuter tillsammans med matningar
s = run(dict(base), start)
s["feeds"] = [str(start)]
assert pet.week_minutes(s, start, {start + timedelta(days=6): 67.5}) == 90

# Veckan avgörs inte förrän träningen hämtats efter att den tagit slut
s = run(dict(base), start)
pet.advance(s, at(start + timedelta(weeks=1)), {}, at(start + timedelta(days=6)))
assert pet.mood(s) == "happy" and s["week"] == str(start)
pet.advance(s, at(start + timedelta(weeks=1)), full(start), at(start + timedelta(weeks=1)))
assert s["growth"] == 1

# Vacation mode: ingen svält och ingen tillväxt
s = run(dict(base), start)
s.update(vacation=True, vacation_week=True)
s = run(s, start + timedelta(weeks=10))
assert pet.mood(s) == "vacation" and s["growth"] == 0 and not s["sick"]
s.update(vacation=False, vacation_week=True)    # av igen: påbörjad vecka räknas inte mot den
s = run(s, start + timedelta(weeks=11))
assert pet.mood(s) == "happy" and s["growth"] == 0

# Nyår: fullvuxen dör av ålder och ett nytt ägg läggs, andra lever vidare
grown = run(dict(base), start + timedelta(weeks=16), full(*weeks(start, 16)))
everything = full(*weeks(start, 80))
s = run(dict(grown), date(2028, 1, 1), everything)
assert pet.mood(s) == "egg" and s["generation"] == 2 and s["born"] == "2028-01-01"
s = run(s, pet.hatch_day(date(2028, 1, 1)), everything)
assert pet.stage(s) == 1
autumn = date(2027, 9, 6)          # blir fullvuxen först efter nyår
young = run(pet.egg(autumn), date(2028, 1, 3), full(*weeks(pet.hatch_day(autumn), 30)))
assert young["generation"] == 1 and young["year"] == 2028 and pet.stage(young) == 5, young

# Meningarna sållas
assert voice.tidy('"Brr, I love the sunny days!"') == "Brr, I love the sunny days!"
assert voice.tidy("Sunny day, I’ll make you warm.", "Sunny day, I'll keep you company!") is None
assert voice.tidy("Today, I am feeling a bit gloomy with a rainy and 4 degrees forecast, but I am") is None
assert voice.tidy("One. Two three.") is None and voice.tidy("Rain again. Oh well.") == "Rain again."
for mood in voice.SPARE:
    for topic in voice.SPARE[mood]:
        for text in voice.SPARE[mood][topic]:
            assert len(text) <= 80, text
# Formråden: ett per zon i Intervals, och reservmeningen följer zonen
import training
assert set(voice.ADVICE) == set(render.ZONES)
for value, expected in ((0, "train"), (-40, "chill")):
    key = training.zone(value)[0]
    fact = f"Fitness 38, fatigue 44, form {value} (x). {voice.ADVICE[key][0]}"
    assert voice.spare("happy", "form", date(2026, 12, 12), fact) in voice.ADVICE[key][1]
assert "Maybe time to chill?" in voice.ADVICE["risk"][1]
real = training.summary
training.summary = lambda c: {"form": {"fitness": 38.0, "fatigue": 60.0, "label": "-58 %", "key": "risk", "zone": "High risk"}}
got = voice.facts(dict(store.DEFAULTS), {"hatched": False, "dead": False, "vacation": False}, {}, [])
assert got["form"].startswith("Fitness 38, fatigue 60, form -58 % (High risk).") and "resting" in got["form"], got
training.summary = real
for _, texts in [*voice.ADVICE.values(), voice.TRAINED_TODAY]:
    assert all(len(x) <= 80 for x in texts)

# Alla stadier och humör går att rita, på båda skärmarna bara i skärmens färger
from PIL import Image, ImageDraw
for stage in range(6):
    for mood in ("happy", "sour", "dead"):
        assert "<svg" in figure.svg(stage, mood)
        image = Image.new("RGB", (240, 240), (255, 255, 255))
        d = ImageDraw.Draw(image)
        d.fontmode = "1"
        figure.paint(d, 120, 210, 145, stage, mood, render.RGB)
        box = Image.eval(image.convert("L"), lambda v: 255 - v).getbbox()
        assert box[0] > 0 and box[1] > 0 and box[2] < 240 and box[3] < 240, (stage, mood, box)

# Sidorna: inget ägg, lägg, mata, vacation, återuppliva
c = A.app.test_client()
assert "Här bor ingen än" in c.get("/pet").text and 'class="pet"' not in c.get("/").text
t = re.search(r'name="csrf" value="(\w+)"', c.get("/pet").text).group(1)
assert c.post("/pet/start").status_code == 400
c.post("/pet/start", data={"csrf": t})
assert 'class="pet"' in c.get("/").text and "till nästa stadie" in c.get("/pet").text
state = pet.load()
state.update(hatched=True, week=str(pet.monday(sources.now().date())))
pet.save(state)
c.post("/pet/mata", data={"csrf": t})
assert petview.view(store.load())["share"] == 0.25 and not petview.view(store.load())["can_feed"]
assert "högst en gång om dagen" in c.post("/pet/mata", data={"csrf": t}, follow_redirects=True).text
c.post("/pet/semester", data={"csrf": t})
assert petview.view(store.load())["status"] == "Vacation mode"
c.post("/pet/semester", data={"csrf": t})
state = pet.load()
state["dead"] = True
pet.save(state)
assert "Återuppliva" in c.get("/pet").text
c.post("/pet/liv", data={"csrf": t})
assert pet.load()["generation"] == 2 and pet.mood(pet.load()) == "egg"

# Modellen: en låtsas-llama startas, frågas och stängs av
state = pet.load()
state.update(hatched=True, week=str(pet.monday(sources.now().date())))
pet.save(state)
assert voice.line(pet.load()) in sum(voice.SPARE["happy"].values(), [])
(llm / "model.gguf").write_text("x")
(llm / "llama").write_text("#!" + sys.executable + "\n" + textwrap.dedent('''
    import json, sys
    from http.server import BaseHTTPRequestHandler, HTTPServer
    port = int(sys.argv[sys.argv.index("--port") + 1])
    class H(BaseHTTPRequestHandler):
        def log_message(self, *a): pass
        def send(self, body):
            data = json.dumps(body).encode()
            self.send_response(200); self.send_header("Content-Length", str(len(data))); self.end_headers()
            self.wfile.write(data)
        def do_GET(self): self.send({"status": "ok"})
        def do_POST(self):
            self.rfile.read(int(self.headers["Content-Length"]))
            self.send({"choices": [{"message": {"content": "Hello from the little model!"}}]})
    HTTPServer(("127.0.0.1", port), H).serve_forever()
'''))
(llm / "llama").chmod(0o755)
voice.refresh(store.load())
lines = store.read_json(store.DATA / voice.FILE)["lines"]
assert lines and all(e["model"] and e["text"] == "Hello from the little model!" for e in lines.values()), lines
assert "Hello from the little model!" in [voice.line(pet.load())] + [e["text"] for e in lines.values()]
with socket.socket() as s:
    assert s.connect_ex(("127.0.0.1", voice.PORT)) != 0, "modellen stängdes inte av"
# En trasig modell ger ett fel i loggen, och reservmeningen visas
(llm / "llama").write_text("#!/bin/sh\nexit 1\n")
(store.DATA / voice.FILE).unlink()
try:
    voice.refresh(store.load())
    raise AssertionError("borde ha gett fel")
except RuntimeError:
    pass
assert voice.line(pet.load())

# E-ink med gubben håller sig till skärmens färger
for screen, (_, allowed) in render.SCREENS.items():
    r = c.get("/bild.png?skarm=" + screen)
    assert r.status_code == 200
    used = {col for _, col in Image.open(io.BytesIO(r.data)).getcolors(100)}
    assert used <= {render.RGB[x] for x in allowed + ["white"]}, (screen, used)
print("GUBBEN OK")
