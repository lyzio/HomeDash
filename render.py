"""Ritar dashboarden som en 800x480-bild i skärmens färger."""
import hashlib
import io
import re

import requests
from PIL import Image, ImageDraw, ImageFont

import calendars
import figure
import petview
import sources
import store
import training

SIZE = (800, 480)
SIZES = {"800x480": SIZE, "800x600": (800, 600)}
RGB = {
    "black": (0, 0, 0), "white": (255, 255, 255), "red": (255, 0, 0),
    "yellow": (255, 255, 0), "green": (0, 255, 0), "blue": (0, 0, 255),
}
SCREENS = {
    "inky6": ("Sex färger", ["black", "white", "red", "yellow", "green", "blue"]),
    "bwr": ("Röd/svart/vit", ["black", "white", "red"]),
    "bw": ("Svart/vit", ["black", "white"]),
}
COLOR_NAMES = {"light": "Ljusgrå (glesa prickar)", "dark": "Mörkgrå (täta prickar)", "orange": "Orange (röd + gul)", "purple": "Lila (röd + blå)", "turquoise": "Turkos (blå + grön)",
               "lightblue": "Ljusblå (blå + vit)", "pink": "Rosa (röd + vit)", "white": "Vit", "pattern": "Rutmönster (grått)", "black": "Svart", "red": "Röd", "yellow": "Gul", "green": "Grön", "blue": "Blå"}
# Blandningar: två färger i rutmönster. Bara för ytor, liten text blir grynig.
MIXES = {
    "pattern": ("black", "white"), "orange": ("red", "yellow"), "purple": ("red", "blue"),
    "turquoise": ("blue", "green"), "lightblue": ("blue", "white"), "pink": ("red", "white"),
}
# Fler gråtoner för svartvita skärmar: (prickarnas färg, bakgrunden)
SHADES = {"light": ("black", "white"), "dark": ("white", "black")}
PATTERNS = set(MIXES) | set(SHADES)
ZONES = ("transition", "fresh", "grey", "optimal", "risk")


def mixes(screen):
    """Blandningar som går att göra med skärmens färger."""
    names = [name for name, pair in MIXES.items() if set(pair) <= set(SCREENS[screen][1])]
    return names + list(SHADES) if screen == "bw" else names


def surfaces(screen):
    return SCREENS[screen][1] + mixes(screen)


def area(draw, box, name):
    """Fyller en yta med en ren färg eller en blandning, med svart ram."""
    left, top, right, bottom = box
    if name in SHADES:
        dot, ground = (RGB[c] for c in SHADES[name])
        draw.rectangle(box, fill=ground, outline=RGB["black"])
        for x in range(left + 1, right - 1, 4):
            for y in range(top + 1, bottom - 1, 4):
                draw.rectangle((x, y, x + 1, y + 1), fill=dot)
    elif name in MIXES:
        first, second = (RGB[c] for c in MIXES[name])
        for x in range(left, right + 1, 2):
            for y in range(top, bottom + 1, 2):
                fill = first if (x - left + y - top) % 4 == 0 else second
                draw.rectangle((x, y, min(x + 1, right), min(y + 1, bottom)), fill=fill)
        draw.rectangle(box, outline=RGB["black"])
    else:
        draw.rectangle(box, fill=RGB[name], outline=RGB["black"])


PARTS = {
    "rubriker": "Rubriker", "pris": "Laddpriset", "vader": "Vädret",
    "transition": "Formzon Transition", "fresh": "Formzon Fresh", "grey": "Formzon Grey zone",
    "optimal": "Formzon Optimal", "risk": "Formzon High risk",
}
FALLBACK = {
    "heading": "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
    "body": "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
}


def font_file(url, role):
    """Temats typsnitt som TTF (Fontsource har samma filnamn som woff2)."""
    if url and url.startswith("https://cdn.jsdelivr.net/fontsource/") and url.endswith(".woff2"):
        url = url[: -len(".woff2")] + ".ttf"
        path = store.DATA / "fonts" / (hashlib.sha1(url.encode()).hexdigest() + ".ttf")
        if not path.exists():
            try:
                response = requests.get(url, timeout=8)
                response.raise_for_status()
                path.parent.mkdir(parents=True, exist_ok=True)
                tmp = path.with_suffix(".tmp")
                tmp.write_bytes(response.content)
                ImageFont.truetype(str(tmp), 20)  # kontrollera att filen går att läsa
                tmp.replace(path)
            except (requests.RequestException, OSError):
                return FALLBACK[role]
        return str(path)
    return FALLBACK[role]


def number(value, decimals=0):
    if value is None:
        return "–"
    text = f"{value:.{decimals}f}".replace(".", ",")
    return "0" if text == "-0" else text


def date_text(moment):
    days = ["Måndag", "Tisdag", "Onsdag", "Torsdag", "Fredag", "Lördag", "Söndag"]
    months = ["januari", "februari", "mars", "april", "maj", "juni", "juli", "augusti",
              "september", "oktober", "november", "december"]
    return f"{days[moment.weekday()]} {moment.day} {months[moment.month - 1]}"


def wrap(draw, content, f, width):
    rows = [""]
    for word in content.split():
        candidate = f"{rows[-1]} {word}".strip()
        if rows[-1] and draw.textlength(candidate, font=f) > width:
            rows.append(word)
        else:
            rows[-1] = candidate
    return rows


def draw_pet(draw, pet, screen, font, extra=0):
    """Spalten till höger: pratbubbla, gubben, dagar till nästa stadie och baren."""
    allowed = SCREENS[screen][1]
    rgb = {name: RGB[name] if name in allowed else RGB["white"] for name in RGB}
    black, centre = RGB["black"], 672

    def centred(y, content, f):
        draw.text((centre - draw.textlength(content, font=f) / 2, y), content, font=f, fill=black)

    if pet["line"]:
        size = 21
        rows = wrap(draw, pet["line"], font("body", size), 200)
        while size > 14 and (len(rows) > 3 or any(
                draw.textlength(r, font=font("body", size)) > 204 for r in rows)):
            size -= 1
            rows = wrap(draw, pet["line"], font("body", size), 200)
        down = extra // 6
        draw.rounded_rectangle((562, 70 + down, 782, 176 + down), radius=16, outline=black, width=3)
        draw.polygon([(652, 174 + down), (672, 196 + down), (690, 174 + down)], fill=RGB["white"])
        draw.line([(652, 175 + down), (672, 196 + down), (690, 175 + down)], fill=black, width=3)
        top = 123 + down - len(rows) * (size + 7) // 2
        for n, row in enumerate(rows[:3]):
            centred(top + n * (size + 7), row, font("body", size))
    mood = "happy" if pet["mood"] in ("vacation", "egg") else pet["mood"]
    base = 390 + extra * 3 // 4
    figure.paint(draw, centre, base, 145 + extra // 3, pet["stage"], mood, rgb)
    draw.line((602, base + 4, 742, base + 4), fill=black, width=3)
    size = 17
    while size > 12 and draw.textlength(pet["status"], font=font("body", size)) > 220:
        size -= 1
    centred(base + 18, pet["status"], font("body", size))
    draw.rectangle((592, base + 50, 752, base + 68), outline=black, width=2)
    if pet["share"] > 0:
        fill = rgb["green"] if "green" in allowed else black
        draw.rectangle((594, base + 52, 594 + round(156 * pet["share"]), base + 66), fill=fill)


def draw_dashboard(config, screen, price, weather, training, agenda, theme, pet=None, clock="nu", size=SIZE):
    image = Image.new("RGB", size, RGB["white"])
    extra = size[1] - SIZE[1]        # en högre skärm ger mer plats
    half, pad = extra // 2, extra // 6  # nedre halvan flyttas ner, övre innehållet lite
    draw = ImageDraw.Draw(image)
    draw.fontmode = "1"  # ingen kantutjämning, e-ink har bara rena färger
    files = {role: font_file(theme[role], role) for role in FALLBACK}
    allowed = SCREENS[screen][1]
    chosen = config["colors"].get(screen, {})
    color = {p: RGB[chosen[p]] if chosen.get(p) in allowed else RGB["black"] for p in PARTS}
    black = RGB["black"]

    def font(role, size):
        return ImageFont.truetype(files[role], size)

    def text(x, y, content, role, size, fill, width):
        f = font(role, size)
        while size > 16 and draw.textlength(content, font=f) > width:
            size -= 2
            f = font(role, size)
        while len(content) > 1 and draw.textlength(content, font=f) > width:
            content = content[:-2] + "…"
        if fill == RGB["white"]:  # vit text behöver en mörk platta för att synas
            left, top, right, bottom = draw.textbbox((x, y), content, font=f)
            draw.rectangle((left - 4, top - 3, right + 4, bottom + 3), fill=RGB["black"])
        draw.text((x, y), content, font=f, fill=fill)

    moment = sources.now()
    date = date_text(moment)
    text(24, 14, date, "heading", 32, color["rubriker"], 560)
    if clock:
        label = f"kl {moment:%H:%M}" if clock == "nu" else clock
        text(620, 20, label, "body", 22, black, 160)
    draw.line((24, 62, 776, 62), fill=black, width=3)
    # utan gubbe två breda spalter, med gubbe två smalare och en tredje åt honom
    left, wide, right, narrow, split = (20, 250, 296, 240, 282) if pet else (24, 360, 424, 352, 400)
    draw.line((split, 74, split, 468 + extra), fill=black, width=2)
    draw.line((24, 260 + half, 536 if pet else 776, 260 + half), fill=black, width=2)
    if pet:
        draw.line((548, 74, 548, 468 + extra), fill=black, width=2)
        draw_pet(draw, pet, screen, font, extra)

    # Laddpriset
    text(left, 72, price["title"], "heading", 20, color["rubriker"], wide)
    if "error" in price:
        text(left, 120 + pad, price["error"], "body", 20, black, wide)
    else:
        text(left, 104 + pad, f"{number(price['kr'], 2)} kr", "heading", 64, color["pris"], wide)
        text(left, 188 + pad, price["name"], "body", 24, black, wide)
        if price["stale"]:
            text(left, 232 + pad, price["stale"], "body", 16, black, wide)

    # Vädret
    title = f"Vädret i {weather['place']}" if weather.get("place") else "Vädret"
    text(right, 72, title, "heading", 20, color["rubriker"], narrow)
    if "error" in weather:
        text(right, 120 + pad, weather["error"], "body", 20, black, narrow)
    else:
        text(right, 104 + pad, f"{number(weather['temp'])}°", "heading", 64, color["vader"], 96 if pet else 150)
        text(right + (104 if pet else 166), 112 + pad, f"{number(weather['low'])}° till {number(weather['high'])}°", "body", 20, black, 136 if pet else 186)
        text(right + (104 if pet else 166), 142 + pad, f"{number(weather['wind'])} m/s", "body", 20, black, 136 if pet else 186)
        text(right + (104 if pet else 166), 172 + pad, f"{number(weather['rain'], 1)} mm", "body", 20, black, 136 if pet else 186)
        text(right, 196 + pad, weather["text"], "body", 24, black, narrow)
        if weather["stale"]:
            text(right, 232 + pad, weather["stale"], "body", 16, black, narrow)

    # Träningen
    text(left, 268 + half, "Träning", "heading", 20, color["rubriker"], wide)
    if "error" in training:
        text(left, 304 + half, training["error"], "body", 20, black, wide)
    else:
        last = training["last"]
        if last:
            text(left, 296 + half, last["name"], "body", 22, black, wide)
            details = last["details"]
            if pet:  # smalare spalt: kortare datum, så att resten får plats
                details = re.sub(r"^\d{4}-(\d\d)-(\d\d)", r"\2/\1", details)
            text(left, 324 + half, details, "body", 18, black, wide)
        else:
            text(left, 296 + half, training["note"], "body", 18, black, wide)
        form = training["form"]
        if form:
            text(left, 356 + half, f"Fitness {number(form['fitness'])}   Fatigue {number(form['fatigue'])}",
                 "body", 20, black, wide)
            text(left, 384 + half, f"Form {form['label']}", "body", 20, black, wide)
            bottom = (454 if training["stale"] else 466) + extra  # längst ner i rutan
            box = (left, bottom - 40, left + wide - 8, bottom)
            middle = (box[0] + box[2]) // 2
            name = chosen.get(form["key"])
            if name not in surfaces(screen):
                name = "black"
            area(draw, box, name)
            if name in PATTERNS:  # vit platta så att namnet går att läsa på mönstret
                draw.rectangle((middle - 90, bottom - 36, middle + 90, bottom - 4), fill=RGB["white"])
            ink = black if name in PATTERNS or name in ("white", "yellow", "green") else RGB["white"]
            zone = font("heading", 24)
            draw.text((middle - draw.textlength(form["zone"], font=zone) / 2, bottom - 34), form["zone"],
                      font=zone, fill=ink)
        if training["stale"]:
            text(left, 458 + extra, training["stale"], "body", 14, black, wide)

    # Kalendern
    text(right, 268 + half, "Idag", "heading", 20, color["rubriker"], narrow)
    if "error" in agenda:
        text(right, 304 + half, agenda["error"], "body", 20, black, narrow)
    else:
        today, tomorrow = agenda["events"], agenda["tomorrow"]
        slots = 5 + half // 30  # rader som ryms i rutan
        rows = list(today[:slots])
        if len(today) > slots:
            rows = today[:slots - 1] + [f"+ {len(today) - slots + 1} till idag"]
        if not today:
            rows = ["Inget mer idag"]
        room = slots - len(rows)
        if tomorrow and room >= 2:
            rows += ["Imorgon"] + tomorrow[:room - 1]
        y = 298 + half
        for row in rows:
            if isinstance(row, str):
                kind = "heading" if row == "Imorgon" else "body"
                text(right, y, row, kind, 18, color["rubriker"] if row == "Imorgon" else black, narrow)
            else:
                chosen_color = row["colors"].get(screen)
                area(draw, (right, y + 3, right + 10, y + 23),
                     chosen_color if chosen_color in surfaces(screen) else "black")
                text(right + 16, y, row["time"], "heading", 18, black, 70)
                text(right + 86, y, row["title"], "body", 20, black, narrow - 86)
            y += 30
        if agenda["note"]:
            text(right, 458 + extra, agenda["note"], "body", 14, black, narrow)
    return image


def gather(config):
    """All data till bilden, i den ordning draw_dashboard vill ha den."""
    return (sources.price(config), sources.weather(config), training.summary(config),
            calendars.today(config), sources.theme(config), petview.view(config))


def png(config, screen, size=SIZE):
    image = draw_dashboard(config, screen, *gather(config), size=size)
    buffer = io.BytesIO()
    image.save(buffer, "PNG")
    buffer.seek(0)
    return buffer
