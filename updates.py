"""Versionskontroll och uppdateringsknappen.

Webbsidan körs utan rättigheter. Den lägger bara en fil, och en separat systemd-tjänst
installerar då senaste releasen.
"""
from pathlib import Path

import sources
import store

LATEST = "https://api.github.com/repos/lyzio/HomeDash/releases/latest"
VERSION = Path(__file__).resolve().parent / "VERSION"
STATUS = Path("/run/homedash-update/status")


def read(path):
    try:
        return path.read_text(encoding="utf-8").strip()
    except OSError:
        return ""


def status():
    installed = read(VERSION)
    data = sources.cached("release", LATEST, lambda: sources.get_json(LATEST), 300)[0]
    latest = str(data.get("tag_name", "")).lstrip("v") if isinstance(data, dict) else ""
    return {
        "installed": installed,
        "latest": latest,
        "available": bool(installed and latest and installed != latest),
        "pending": (store.DATA / "update-request").exists(),
        "message": read(STATUS),
    }


def request_update():
    store.write_json(store.DATA / "update-request", {})
