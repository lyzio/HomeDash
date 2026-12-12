"""Inställningar och cache som JSON-filer bredvid programmet."""
import json
import os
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
    "theme": "T-0003",
    "place": None,
    "screen": "inky6",
    "intervals_key": "",
    "form_mode": "percent",
    "calendars": [],
    "colors": {
        "inky6": {"rubriker": "blue", "pris": "green", "vader": "black", "transition": "yellow",
                  "fresh": "blue", "grey": "black", "optimal": "green", "risk": "red"},
        "bwr": {"rubriker": "red", "pris": "black", "vader": "black", "transition": "black",
                "fresh": "black", "grey": "black", "optimal": "black", "risk": "red"},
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
    tmp = path.with_suffix(".tmp")
    fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "w", encoding="utf-8") as f:
        json.dump(value, f, ensure_ascii=False, indent=2)
    os.replace(tmp, path)


def load():
    with LOCK:
        config = json.loads(json.dumps(DEFAULTS))
        saved = read_json(CONFIG, {})
        colors = saved.pop("colors", {})
        config.update(saved)
        for screen, parts in colors.items():
            config["colors"].setdefault(screen, {}).update(parts)
        return config


def save(config):
    with LOCK:
        write_json(CONFIG, config)
