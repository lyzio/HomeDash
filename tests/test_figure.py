"""Gubbarna: alla går att rita, och ett byte gäller från nästa kläckning."""
import os
import sys
import tempfile
from datetime import date, datetime

os.environ["HOMEDASH_DATA"] = tempfile.mkdtemp()
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from PIL import Image, ImageDraw  # noqa: E402

import figure  # noqa: E402
import pet  # noqa: E402
import store  # noqa: E402
import voice  # noqa: E402

rgb = {name: (0, 0, 0) for name in ("black", "white", "red", "yellow")}
draw = ImageDraw.Draw(Image.new("RGB", (200, 200)))
for who in figure.FIGURES:
    for stage in range(6):
        for mood in ("happy", "sour", "dead"):
            figure.paint(draw, 100, 180, 140, stage, mood, rgb, who)
            assert "<svg" in figure.svg(stage, mood, who)

config = store.load()
pet.act(config, "start", "viking")
assert pet.load()["figure"] == "viking"
pet.act(config, "byt", "artist")       # ägget är inte kläckt: byts direkt
assert pet.load()["figure"] == "artist" and pet.load()["next"] is None
pet.act(config, "byt", "okänd")
assert pet.load()["figure"] == "artist"

state = dict(pet.load(), hatched=True)
pet.save(state)
pet.act(config, "byt", "coffee")       # mitt under: först till nästa kläckning
assert pet.load()["figure"] == "artist" and pet.load()["next"] == "coffee"
pet.act(config, "byt", "artist")       # ångra
assert pet.load()["next"] is None

pet.act(config, "byt", "coffee")
pet.save(dict(pet.load(), dead=True))
pet.act(config, "liv")
assert pet.load()["figure"] == "coffee" and pet.load()["next"] is None

old = pet.egg(date(2025, 1, 6))        # ålderdom vid nyår ger den valda
old.update(hatched=True, growth=99, week="2025-12-29", next="viking")
pet.advance(old, datetime(2026, 1, 2), {})
assert old["figure"] == "viking" and not old["hatched"], old

assert pet.who({}) == "hermes"         # sparad gubbe från förr
assert voice.spare("happy", "price", "x", who="viking")
print("GUBBAR OK")
