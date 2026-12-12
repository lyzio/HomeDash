"""Dashboard del 1: webbsida och adminsida."""
import re
import secrets
import time
from functools import wraps

import requests
from flask import (Flask, abort, flash, redirect, render_template, request, send_file,
                   session, url_for)
from werkzeug.security import check_password_hash, generate_password_hash

import render
import sources
import store

MAX_TRIES, LOCK_SECONDS = 5, 300
failures = {"count": 0, "until": 0.0}

app = Flask(__name__)
with store.LOCK:
    _config = store.load()
    if not _config["secret"]:
        _config["secret"] = secrets.token_hex(32)
        store.save(_config)
app.secret_key = _config["secret"]
app.config.update(SESSION_COOKIE_SAMESITE="Lax", MAX_CONTENT_LENGTH=64 * 1024)


@app.context_processor
def common():
    session.setdefault("csrf", secrets.token_hex(16))
    return {"theme": sources.theme(store.load()), "csrf": session["csrf"]}


@app.before_request
def check_csrf():
    if request.method == "POST":
        sent = request.form.get("csrf", "")
        if not session.get("csrf") or not secrets.compare_digest(sent.encode(),
                                                                session["csrf"].encode()):
            abort(400)


def logged_in(view):
    @wraps(view)
    def wrapper(*args, **kwargs):
        if not session.get("admin"):
            return redirect(url_for("login"))
        return view(*args, **kwargs)
    return wrapper


@app.get("/")
def index():
    config = store.load()
    screen = request.args.get("skarm", config["screen"])
    if screen not in render.SCREENS:
        screen = config["screen"]
    return render_template("index.html", price=sources.price(config),
                           weather=sources.weather(config), screen=screen,
                           screens=render.SCREENS, number=render.number)


@app.get("/bild.png")
def image():
    config = store.load()
    screen = request.args.get("skarm", config["screen"])
    if screen not in render.SCREENS:
        abort(404)
    response = send_file(render.png(config, screen), mimetype="image/png")
    response.headers["Cache-Control"] = "no-store"
    return response


@app.route("/login", methods=["GET", "POST"])
def login():
    config = store.load()
    first = not config["pin_hash"]
    if request.method == "POST":
        pin = request.form.get("pin", "")
        if first:
            if not re.fullmatch(r"[0-9]{4,8}", pin) or pin != request.form.get("pin2"):
                flash("Ange samma pinkod två gånger, 4–8 siffror.")
            else:
                with store.LOCK:
                    config = store.load()
                    if not config["pin_hash"]:
                        config["pin_hash"] = generate_password_hash(pin)
                        store.save(config)
                        session["admin"] = True
                return redirect(url_for("admin"))
        elif time.time() < failures["until"]:
            flash("För många försök. Vänta några minuter.")
        elif check_password_hash(config["pin_hash"], pin):
            failures["count"] = 0
            session["admin"] = True
            return redirect(url_for("admin"))
        else:
            failures["count"] += 1
            if failures["count"] >= MAX_TRIES:
                failures.update(count=0, until=time.time() + LOCK_SECONDS)
            flash("Fel pinkod.")
    return render_template("login.html", first=first)


@app.post("/logout")
def logout():
    session.clear()
    return redirect(url_for("index"))


@app.get("/admin")
@logged_in
def admin():
    query = request.args.get("ort", "").strip()
    places = None
    if query:
        try:
            places = sources.search_places(query)
        except (requests.RequestException, ValueError, KeyError):
            flash("Ortsökningen svarade inte. Försök igen.")
    config = store.load()
    data = sources.price_data(config)[0]
    values = list(sources.leaves(data)) if data is not None else []
    fields = {
        "price_path": [(p, v) for p, v in values if type(v) in (int, float)],
        "name_path": [(p, v) for p, v in values if isinstance(v, str)],
    }
    return render_template("admin.html", config=config, places=places, query=query,
                           fields=fields,
                           screens=render.SCREENS, parts=render.PARTS,
                           names=render.COLOR_NAMES)


@app.post("/admin/ort")
@logged_in
def save_place():
    try:
        lat, lon = float(request.form["lat"]), float(request.form["lon"])
        name = request.form["name"].strip()[:60]
        if not (name and -90 <= lat <= 90 and -180 <= lon <= 180):
            raise ValueError
    except (KeyError, ValueError):
        abort(400)
    with store.LOCK:
        config = store.load()
        config["place"] = {"name": name, "lat": lat, "lon": lon}
        store.save(config)
    flash(f"Orten är nu {name}.")
    return redirect(url_for("admin"))


@app.post("/admin/spara")
@logged_in
def save_settings():
    url = request.form.get("charge_url", "").strip()
    theme = request.form.get("theme", "").strip().upper()
    screen = request.form.get("screen")
    with store.LOCK:
        config = store.load()
        if url and not re.match(r"https?://", url):
            flash("Laddlänken måste börja med http:// eller https://")
        else:
            config["charge_url"] = url
        if re.fullmatch(r"T-[0-9]{4}", theme):
            config["theme"] = theme
        else:
            flash("Temanumret ska se ut som T-0003.")
        title = request.form.get("price_title", "").strip()[:60]
        config["price_title"] = title or store.DEFAULTS["price_title"]
        for field in ("price_path", "name_path"):
            chosen = request.form.get(field, "")[:200]
            if chosen:
                config[field] = chosen
        if screen in render.SCREENS:
            config["screen"] = screen
        for key, (_, allowed) in render.SCREENS.items():
            for part in render.PARTS:
                chosen = request.form.get(f"{key}_{part}")
                if chosen in allowed:
                    config["colors"].setdefault(key, {})[part] = chosen
        store.save(config)
    flash("Sparat.")
    return redirect(url_for("admin"))


if __name__ == "__main__":
    app.run(host="0.0.0.0", port=8080, threaded=True)
