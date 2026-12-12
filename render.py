"""Ritar dashboarden som en 800x480-bild i skärmens färger."""
import hashlib
import io

import requests
from PIL import Image, ImageDraw, ImageFont

import calendars
import sources
import store
import training

SIZE = (800, 480)
RGB = {
    "black": (0, 0, 0), "white": (255, 255, 255), "red": (255, 0, 0),
    "yellow": (255, 255, 0), "green": (0, 255, 0), "blue": (0, 0, 255),
}
SCREENS = {
    "inky6": ("Sex färger (Inky)", ["black", "white", "red", "yellow", "green", "blue"]),
    "bwr": ("Röd/svart/vit", ["black", "white", "red"]),
}
COLOR_NAMES = {"orange": "Orange (röd + gul)", "purple": "Lila (röd + blå)", "turquoise": "Turkos (blå + grön)",
               "lightblue": "Ljusblå (blå + vit)", "pink": "Rosa (röd + vit)", "white": "Vit", "pattern": "Rutmönster (grått)", "black": "Svart", "red": "Röd", "yellow": "Gul", "green": "Grön", "blue": "Blå"}
# Blandningar: två färger i rutmönster. Bara för ytor, liten text blir grynig.
MIXES = {
    "pattern": ("black", "white"), "orange": ("red", "yellow"), "purple": ("red", "blue"),
    "turquoise": ("blue", "green"), "lightblue": ("blue", "white"), "pink": ("red", "white"),
}
ZONES = ("transition", "fresh", "grey", "optimal", "risk")


def mixes(screen):
    """Blandningar som går att göra med skärmens färger."""
    return [name for name, pair in MIXES.items() if set(pair) <= set(SCREENS[screen][1])]


def surfaces(screen):
    return SCREENS[screen][1] + mixes(screen)


def area(draw, box, name):
    """Fyller en yta med en ren färg eller en blandning, med svart ram."""
    left, top, right, bottom = box
    if name in MIXES:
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


def draw_dashboard(config, screen, price, weather, training, agenda, theme, clock="nu"):
    image = Image.new("RGB", SIZE, RGB["white"])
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
    draw.line((400, 74, 400, 468), fill=black, width=2)
    draw.line((24, 260, 776, 260), fill=black, width=2)

    # Laddpriset
    text(24, 72, price["title"], "heading", 20, color["rubriker"], 360)
    if "error" in price:
        text(24, 120, price["error"], "body", 20, black, 360)
    else:
        text(24, 104, f"{number(price['kr'], 2)} kr", "heading", 64, color["pris"], 360)
        text(24, 188, price["name"], "body", 24, black, 360)
        if price["stale"]:
            text(24, 232, price["stale"], "body", 16, black, 360)

    # Vädret
    title = f"Vädret i {weather['place']}" if weather.get("place") else "Vädret"
    text(424, 72, title, "heading", 20, color["rubriker"], 352)
    if "error" in weather:
        text(424, 120, weather["error"], "body", 20, black, 352)
    else:
        text(424, 104, f"{number(weather['temp'])}°", "heading", 64, color["vader"], 150)
        text(590, 112, f"{number(weather['low'])}° till {number(weather['high'])}°", "body", 20, black, 186)
        text(590, 142, f"{number(weather['wind'])} m/s", "body", 20, black, 186)
        text(590, 172, f"{number(weather['rain'], 1)} mm", "body", 20, black, 186)
        text(424, 196, weather["text"], "body", 24, black, 352)
        if weather["stale"]:
            text(424, 232, weather["stale"], "body", 16, black, 352)

    # Träningen
    text(24, 268, "Träning", "heading", 20, color["rubriker"], 360)
    if "error" in training:
        text(24, 304, training["error"], "body", 20, black, 360)
    else:
        last = training["last"]
        if last:
            text(24, 296, last["name"], "body", 22, black, 360)
            text(24, 324, last["details"], "body", 18, black, 360)
        else:
            text(24, 296, training["note"], "body", 18, black, 360)
        form = training["form"]
        if form:
            text(24, 356, f"Fitness {number(form['fitness'])}   Fatigue {number(form['fatigue'])}",
                 "body", 20, black, 360)
            text(24, 384, f"Form {form['label']}", "body", 20, black, 360)
            box = (24, 414, 376, 454)
            name = chosen.get(form["key"])
            if name not in surfaces(screen):
                name = "black"
            area(draw, box, name)
            if name in MIXES:  # vit platta så att namnet går att läsa på mönstret
                draw.rectangle((110, 418, 290, 450), fill=RGB["white"])
            ink = black if name in MIXES or name in ("white", "yellow", "green") else RGB["white"]
            zone = font("heading", 24)
            draw.text((200 - draw.textlength(form["zone"], font=zone) / 2, 420), form["zone"],
                      font=zone, fill=ink)
        if training["stale"]:
            text(24, 458, training["stale"], "body", 14, black, 360)

    # Kalendern
    text(424, 268, "Idag", "heading", 20, color["rubriker"], 352)
    if "error" in agenda:
        text(424, 304, agenda["error"], "body", 20, black, 352)
    else:
        today, tomorrow = agenda["events"], agenda["tomorrow"]
        slots = 5  # rader som ryms i rutan
        rows = list(today[:slots])
        if len(today) > slots:
            rows = today[:slots - 1] + [f"+ {len(today) - slots + 1} till idag"]
        if not today:
            rows = ["Inget mer idag"]
        room = slots - len(rows)
        if tomorrow and room >= 2:
            rows += ["Imorgon"] + tomorrow[:room - 1]
        y = 298
        for row in rows:
            if isinstance(row, str):
                kind = "heading" if row == "Imorgon" else "body"
                text(424, y, row, kind, 18, color["rubriker"] if row == "Imorgon" else black, 352)
            else:
                chosen_color = row["colors"].get(screen)
                area(draw, (424, y + 3, 434, y + 23),
                     chosen_color if chosen_color in surfaces(screen) else "black")
                text(440, y, row["time"], "heading", 18, black, 70)
                text(516, y, row["title"], "body", 20, black, 260)
            y += 30
        if agenda["note"]:
            text(424, 458, agenda["note"], "body", 14, black, 352)
    return image


def gather(config):
    """All data till bilden, i den ordning draw_dashboard vill ha den."""
    return (sources.price(config), sources.weather(config), training.summary(config),
            calendars.today(config), sources.theme(config))


def png(config, screen):
    image = draw_dashboard(config, screen, *gather(config))
    buffer = io.BytesIO()
    image.save(buffer, "PNG")
    buffer.seek(0)
    return buffer
