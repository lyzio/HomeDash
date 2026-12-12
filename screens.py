"""Skärmprofiler och när e-ink-skärmen ska ritas om.

En ny skärm läggs till med en rad i PROFILES och en funktion i show.py.
"""
import hashlib
import os
import subprocess
import sys
import time
from pathlib import Path

import render
import sources
import store

HERE = Path(__file__).resolve().parent
# Bara så ofta får skärmen ritas om. Waveshare rekommenderar minst 180 sekunder.
PROFILES = {
    "inky73": {"name": 'Inky Impression 7.3" (sex färger)', "palette": "inky6", "min_seconds": 300},
    "waveshare75b": {"name": 'Waveshare 7.5" B (röd/svart/vit)', "palette": "bwr",
                     "min_seconds": 300},
    "waveshare73e": {"name": 'Waveshare 7.3" E (sex färger)', "palette": "inky6",
                     "min_seconds": 300},
    "waveshare75": {"name": 'Waveshare 7.5" (svart/vit)', "palette": "bw", "min_seconds": 300},
}


def palette(config):
    """Vilka färger som gäller: den anslutna skärmens, annars det valda."""
    profile = PROFILES.get(config["display"])
    return profile["palette"] if profile else config["screen"]


def size(config):
    """Bildens storlek: de anslutna skärmarna är alla 800x480, annars det valda."""
    if config["display"] in PROFILES:
        return render.SIZE
    return render.SIZES.get(config["size"], render.SIZE)


def state():
    return store.read_json(store.DATA / "screen_state.json", {})


def force():
    """Rita om vid nästa tillfälle, även om inget har ändrats."""
    store.write_json(store.DATA / "screen_force", {})


def send(display, path):
    """Körs i en egen process, så att en hängande drivrutin inte stoppar webbsidan."""
    env = {**os.environ, "PYTHONPATH": str(HERE / "vendor"), "LG_WD": str(store.DATA)}
    result = subprocess.run([sys.executable, str(HERE / "show.py"), display, str(path)],
                            cwd=store.DATA, env=env, capture_output=True, text=True, timeout=180)
    if result.returncode:
        lines = result.stderr.strip().splitlines()
        raise RuntimeError(lines[-1] if lines else "okänt fel")


def tick(config):
    display = config["display"]
    profile = PROFILES.get(display)
    if not profile:
        return
    last = state()
    forced = (store.DATA / "screen_force").exists()
    data = render.gather(config)
    extra = render.extra_data(config)
    screen = profile["palette"]
    # utan klockslag, annars skulle skärmen blinka om varje minut
    picture = render.draw_dashboard(config, screen, *data, clock=None, extra=extra)
    signature = hashlib.sha256(picture.tobytes()).hexdigest()
    age = time.time() - last.get("time", 0)
    if not forced and last.get("display") == display:
        if age < profile["min_seconds"] or (last.get("signature") == signature and age < 86400):
            return
    (store.DATA / "screen_force").unlink(missing_ok=True)
    path = store.DATA / "screen.png"
    stamp = f"Uppd. {sources.now():%H:%M}"
    render.draw_dashboard(config, screen, *data, clock=stamp, extra=extra).save(path)
    result = {"display": display, "time": time.time(), "signature": signature, "error": ""}
    try:
        send(display, path)
    except (OSError, RuntimeError, subprocess.TimeoutExpired) as error:
        result.update(signature="", error="Skärmen svarade inte" if isinstance(
            error, subprocess.TimeoutExpired) else str(error)[:200])
    store.write_json(store.DATA / "screen_state.json", result)
