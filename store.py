"""Inställningar och cache som JSON-filer bredvid programmet."""
import json
import os
import tempfile
import threading
from pathlib import Path

BASE = Path(__file__).resolve().parent
DATA = Path(os.environ.get("HOMEDASH_DATA") or BASE / "data")
CONFIG = DATA / "config.json"
LOCK = threading.RLock()

DEFAULTS = {
    "pin_hash": "",
    "secret": "",
    "charge_url": "",
    "price_title": "Billigaste laddningen idag",
    "price_path": "best.today.kr",
    "name_path": "best.today.name",
    "theme_url": "",
    "display": "",
    "place": None,
    "screen": "inky6",
    "size": "800x480",
    "spot_area": "",
    "countdown_name": "",
    "countdown_date": "",
    "json_url": "",
    "json_title": "",
    "json_path": "",
    "json_unit": "",
    "json_sub": "",
    "rss_url": "",
    "rss_title": "",
    "layout": ["price", "weather", "training", "calendar", "pet"],
    "intervals_key": "",
    "form_mode": "percent",
    "calendars": [],
    "web": {},   # färg per värde på webben
    "ink": {},   # och på e-ink, per skärmtyp
    "colors": {
        "inky6": {"rubriker": "blue", "pris": "green", "vader": "black", "transition": "yellow",
                  "fresh": "blue", "grey": "pattern", "optimal": "green", "risk": "red"},
        "bwr": {"rubriker": "red", "pris": "black", "vader": "black", "transition": "black",
                "fresh": "black", "grey": "pattern", "optimal": "black", "risk": "red"},
        "bw": {"rubriker": "black", "pris": "black", "vader": "black", "transition": "white",
               "fresh": "light", "grey": "pattern", "optimal": "dark", "risk": "black"},
    },
}


def read_json(path, default=None):
    try:
        return json.loads(Path(path).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return default


def write_json(path, value):
    path = Path(path)
    path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=path.parent, suffix=".tmp")  # skapas med 0600
    with os.fdopen(fd, "w", encoding="utf-8") as f:
        json.dump(value, f, ensure_ascii=False, indent=2)
    os.replace(tmp, path)


def load():
    with LOCK:
        config = json.loads(json.dumps(DEFAULTS))
        saved = read_json(CONFIG, {})
        colors = saved.pop("colors", {})
        # tidigare sparades bara temanumret, så gör om det till en hel länk
        if "theme_url" not in saved and saved.get("theme"):
            saved["theme_url"] = "https://brand.lyzio.net/api/teman/" + saved["theme"]
        config.update(saved)
        for screen, parts in colors.items():
            config["colors"].setdefault(screen, {}).update(parts)
        return config


def save(config):
    with LOCK:
        write_json(CONFIG, config)
