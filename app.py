"""Dashboard del 1: webbsida och adminsida."""
import os
import json
import re
import secrets
import threading
import time
from functools import wraps

import requests
from flask import (Flask, abort, flash, redirect, render_template, request, send_file,
                   session, url_for)
from werkzeug.security import check_password_hash, generate_password_hash

import calendars
import colors
import extras
import petview
import pet
import render
import screens
import sources
import store
import training
import updates
import voice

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


WEB_MARKS = {"red": "#ff6b6b", "yellow": "#ffd23f", "green": "#4cd97b", "blue": "#5aa9ff",
             "white": "#ffffff", "black": "#8d9aa5", "pattern": "#b8c0c8", "orange": "#ff9d42",
             "purple": "#b57bff", "turquoise": "#3fd0c9", "lightblue": "#a9d4ff", "pink": "#ff9ec4"}


@app.get("/")
def index():
    config = store.load()
    pet_now = petview.view(config)
    return render_template("index.html", shown=render.boxes(config, bool(pet_now)),
                           extra=render.extra_data(config), date=render.date_text(sources.now()),
                           marks=WEB_MARKS, price=sources.price(config),
                           weather=sources.weather(config), screen=screens.palette(config),
                           training=training.summary(config), agenda=calendars.today(config),
                           number=render.number, pet=pet_now,
                           c=colors.text(config), zone=colors.zone(config), web=colors.WEB)


@app.get("/pet")
def pet_page():
    return render_template("pet.html", pet=petview.view(store.load()),
                           choices=petview.choices())


@app.post("/pet/<action>")
def pet_action(action):
    if action not in ("start", "mata", "semester", "liv", "byt"):
        abort(404)
    flash(pet.act(store.load(), action, request.form.get("figure")))
    screens.force()
    return redirect(url_for("pet_page"))


@app.get("/bild.png")
def image():
    config = store.load()
    screen = request.args.get("skarm", screens.palette(config))
    wanted = request.args.get("storlek")
    size = render.SIZES.get(wanted) if wanted else screens.size(config)
    if screen not in render.SCREENS or not size:
        abort(404)
    response = send_file(render.png(config, screen, size), mimetype="image/png")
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
                           fields=fields, update=updates.status(),
                           preview=request.args.get("skarm") if request.args.get("skarm")
                           in render.SCREENS else screens.palette(config),
                           profiles=screens.PROFILES, screen_state=screens.state(),
                           size=screens.size(config), sizes=render.SIZES, sections=render.SECTIONS, areas=extras.AREAS,
                           json_fields=list(sources.leaves(extras.json_data(config)[0]))
                           if extras.json_data(config)[0] is not None else [],
                           screens=render.SCREENS, parts=render.PARTS, groups=colors.GROUPS, web_colors=colors.WEB,
                           zone_keys=render.ZONES, palette=screens.palette(config),
                           names=render.COLOR_NAMES,
                           mixes={k: render.mixes(k) for k in render.SCREENS},
                           zones=render.ZONES)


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
    theme_url = request.form.get("theme_url", "").strip()
    display = request.form.get("display")
    screen = request.form.get("screen")
    with store.LOCK:
        config = store.load()
        if url and not re.match(r"https?://", url):
            flash("Laddlänken måste börja med http:// eller https://")
        else:
            config["charge_url"] = url
        if theme_url and not theme_url.startswith("https://"):
            flash("Brandlänken måste börja med https://")
        else:
            config["theme_url"] = theme_url
        if display is not None and (display == "" or display in screens.PROFILES):
            if display != config["display"]:
                screens.force()
            config["display"] = display
        title = request.form.get("price_title", "").strip()[:60]
        config["price_title"] = title or store.DEFAULTS["price_title"]
        for field in ("price_path", "name_path"):
            chosen = request.form.get(field, "")[:200]
            if chosen:
                config[field] = chosen
        key = request.form.get("intervals_key", "").strip()
        if request.form.get("remove_key"):
            config["intervals_key"] = ""
        elif key:
            config["intervals_key"] = key[:200]
        if request.form.get("form_mode") in ("percent", "absolute"):
            config["form_mode"] = request.form["form_mode"]
        if screen in render.SCREENS:
            config["screen"] = screen
        if request.form.get("spot_area", "-") in ["", *extras.AREAS]:
            config["spot_area"] = request.form["spot_area"]
        for field, limit in (("countdown_name", 40), ("json_title", 40), ("rss_title", 40),
                             ("json_unit", 10)):
            if field in request.form:
                config[field] = request.form[field].strip()[:limit]
        if "countdown_date" in request.form:
            wanted = request.form["countdown_date"]
            if wanted == "" or re.fullmatch(r"\d{4}-\d\d-\d\d", wanted):
                config["countdown_date"] = wanted
        for field in ("json_url", "rss_url"):
            if field in request.form:
                wanted = request.form[field].strip()
                if wanted and not re.match(r"https?://", wanted):
                    flash("Länken måste börja med http:// eller https://")
                else:
                    config[field] = wanted
        for field in ("json_path", "json_sub"):
            if field in request.form:
                config[field] = request.form[field][:200]
        if "box1" in request.form:
            picked = [request.form.get(f"box{n}") for n in range(1, 6)]
            picked = list(dict.fromkeys(k for k in picked if k in render.SECTIONS))  # utan dubbletter
            if len(picked) < 2:
                flash("Välj minst två olika rutor.")
            elif picked != config["layout"]:
                config["layout"] = picked
                screens.force()
        if request.form.get("size") in render.SIZES:
            config["size"] = request.form["size"]
        for key, (_, allowed) in render.SCREENS.items():
            for part in render.PARTS:
                chosen = request.form.get(f"{key}_{part}")
                if chosen in (render.surfaces(key) if part in render.ZONES else allowed):
                    config["colors"].setdefault(key, {})[part] = chosen
        before = json.dumps(config["ink"], sort_keys=True)
        for field in colors.FIELDS:
            pick(config["web"], field, request.form.get(f"web:{field}"), colors.WEB)
            for key, (_, allowed) in render.SCREENS.items():
                pick(config["ink"].setdefault(key, {}), field, request.form.get(f"ink:{key}:{field}"), allowed)
        for part in render.ZONES:
            pick(config["web"], f"zone.{part}", request.form.get(f"web:zone.{part}"), colors.WEB)
        if json.dumps(config["ink"], sort_keys=True) != before:
            screens.force()
        store.save(config)
    flash("Sparat.")
    return redirect(url_for("admin"))


def pick(target, field, chosen, allowed):
    """Sparar ett färgval. Tomt betyder standard; fält som inte skickats rörs inte."""
    if chosen == "":
        target.pop(field, None)
    elif chosen in allowed:
        target[field] = chosen


def calendar_colors(form, config, old=None):
    """Kalenderns markör. Andra skärmtypers val ligger kvar."""
    result = dict(old or {key: "black" for key in render.SCREENS})
    screen = screens.palette(config)
    pick(result, screen, form.get("color_ink"), render.surfaces(screen))
    pick(result, "web", form.get("color_web"), colors.WEB)
    return result


@app.post("/admin/kalender")
@logged_in
def add_calendar():
    kind = request.form.get("kind")
    name = request.form.get("name", "").strip()[:30]
    url = request.form.get("url", "").strip()
    if url.startswith("webcal://"):
        url = "https://" + url[len("webcal://"):]
    entry = {"id": secrets.token_hex(4), "kind": kind, "name": name or "Kalender", "url": url,
             "colors": calendar_colors(request.form, store.load())}
    if kind not in ("ics", "caldav") or not url.startswith("https://"):
        flash("Kalenderns adress måste börja med https://")
        return redirect(url_for("admin"))
    try:
        if kind == "caldav":
            entry["user"] = request.form.get("user", "").strip()
            entry["password"] = request.form.get("password", "")
            entry["parts"] = calendars.discover(url, entry["user"], entry["password"])
            if not entry["parts"]:
                raise ValueError("Inga kalendrar hittades")
        else:
            calendars.fetch_ics(url)
    except (requests.RequestException, ValueError, SyntaxError) as error:
        # visa inte hela felet, det kan innehålla den hemliga länken
        code = getattr(getattr(error, "response", None), "status_code", None)
        reason = f"servern svarade {code}" if code else "fel adress, inloggning eller format"
        flash(f"Kunde inte läsa kalendern: {reason}.")
        return redirect(url_for("admin"))
    with store.LOCK:
        config = store.load()
        config["calendars"].append(entry)
        store.save(config)
    flash(f"{entry['name']} är tillagd.")
    return redirect(url_for("admin"))


@app.post("/admin/kalender/<ident>")
@logged_in
def change_calendar(ident):
    with store.LOCK:
        config = store.load()
        entry = next((c for c in config["calendars"] if c["id"] == ident), None)
        if entry is None:
            abort(404)
        if request.form.get("remove"):
            config["calendars"].remove(entry)
            (store.DATA / f"cache_cal_{entry['id']}.json").unlink(missing_ok=True)
        else:
            entry["colors"] = calendar_colors(request.form, config, entry.get("colors"))
            for number, part in enumerate(entry.get("parts", [])):
                part["show"] = bool(request.form.get(f"show_{number}"))
        store.save(config)
    flash("Sparat.")
    return redirect(url_for("admin"))


@app.post("/admin/kalender/<ident>/sok")
@logged_in
def find_calendars(ident):
    config = store.load()
    entry = next((c for c in config["calendars"] if c["id"] == ident and c["kind"] == "caldav"), None)
    if entry is None:
        abort(404)
    try:
        found = calendars.discover(entry["url"], entry["user"], entry["password"])
    except (requests.RequestException, ValueError, SyntaxError) as error:
        code = getattr(getattr(error, "response", None), "status_code", None)
        flash(f"Kunde inte söka: {'servern svarade ' + str(code) if code else 'fel adress eller inloggning'}.")
        return redirect(url_for("admin"))
    with store.LOCK:
        config = store.load()
        entry = next((c for c in config["calendars"] if c["id"] == ident), None)
        if entry is None:
            abort(404)
        entry["parts"], added = calendars.merge(entry.get("parts", []), found)
        store.save(config)
    flash(f"{added} ny kalender lades till." if added == 1 else
          f"{added} nya kalendrar lades till." if added else "Inga nya kalendrar hittades.")
    return redirect(url_for("admin"))


@app.post("/admin/rita")
@logged_in
def redraw():
    screens.force()
    flash("Skärmen ritas om inom någon minut.")
    return redirect(url_for("admin"))


@app.post("/admin/uppdatera")
@logged_in
def update():
    updates.request_update()
    flash("Uppdateringen är startad. Det kan ta några minuter. Ladda om sidan sedan.")
    return redirect(url_for("admin"))


def refresh():
    """Hämtar allt som hunnit bli gammalt, så att det finns sparat även om ingen tittar."""
    config = store.load()
    for source in (sources.price, sources.weather, sources.theme, training.summary,
                   calendars.today, pet.current, render.extra_data):
        try:
            source(config)
        except Exception:  # en trasig källa får inte stoppa de andra
            app.logger.exception("Kunde inte hämta i bakgrunden")


def refresh_forever():
    while True:
        refresh()
        time.sleep(60)  # hur ofta varje källa verkligen hämtas styrs av dess cache


def voice_forever():
    while True:
        try:
            voice.refresh(store.load())
        except Exception:
            app.logger.exception("Gubben kunde inte skriva")
        time.sleep(300)


def draw_forever():
    while True:
        try:
            screens.tick(store.load())
        except Exception:
            app.logger.exception("Kunde inte rita skärmen")
        time.sleep(60)


if __name__ == "__main__":
    threading.Thread(target=refresh_forever, daemon=True).start()
    threading.Thread(target=draw_forever, daemon=True).start()
    threading.Thread(target=voice_forever, daemon=True).start()
    app.run(host="0.0.0.0", port=int(os.environ.get("HOMEDASH_PORT", "8080")), threaded=True)
