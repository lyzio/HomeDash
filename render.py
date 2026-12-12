"""Ritar dashboarden som en 800x480-bild i skärmens färger."""
import hashlib
import io
import re

import requests
from PIL import Image, ImageDraw, ImageFont

import calendars
import extras
import figure
import colors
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


SECTIONS = {"price": "Laddpris", "weather": "Väder", "training": "Träning",
            "calendar": "Kalender", "pet": "Gubben", "spot": "Spotpris", "countdown": "Nedräkning",
            "json": "Egen JSON", "rss": "RSS-nyheter"}


def boxes(config, has_pet):
    """Valda rutor i ordning. Hermes hoppas över tills ägget är lagt."""
    return [key for key in config["layout"] if key in SECTIONS and (key != "pet" or has_pet)]


def places(count, height):
    """Rutornas (x, y, bredd, botten) och avdelarstrecken för ett antal rutor."""
    half = (height - SIZE[1]) // 2
    end = height - 12            # nederkanten för höga rutor
    middle = 260 + half          # strecket mellan övre och nedre rutor
    upper, lower = (72, middle), (268 + half, end)
    left, right = (24, 360), (424, 352)

    def box(column, rows):
        return (column[0], rows[0], column[1], rows[1])

    tall = (72, end)
    split = [((400, 74), (400, end))]
    if count == 1:
        return [box((24, 752), tall)], []
    if count == 2:
        return [box(left, tall), box(right, tall)], split
    if count == 3:
        return ([box(left, tall), box(right, upper), box(right, lower)],
                split + [((400, middle), (776, middle))])
    if count == 4:
        return ([box(left, upper), box(right, upper), box(left, lower), box(right, lower)],
                split + [((24, middle), (776, middle))])
    a, b, c = (20, 250), (296, 240), (562, 220)
    return ([box(a, upper), box(b, upper), box(a, lower), box(b, lower), box(c, tall)],
            [((282, 74), (282, end)), ((548, 74), (548, end)), ((24, middle), (536, middle))])


def draw_pet(draw, pet, screen, font, place, ink=None):
    """Hermes: stående i en hög ruta, i övrigt anpassad efter rutans form."""
    x, y, width, bottom = place
    height = bottom - y
    allowed = SCREENS[screen][1]
    rgb = {name: RGB[name] if name in allowed else RGB["white"] for name in RGB}
    black, white = RGB["black"], RGB["white"]
    mood = "happy" if pet["mood"] in ("vacation", "egg") else pet["mood"]

    def centred(centre, top, content, size, most, fill):
        while size > 11 and draw.textlength(content, font=font("body", size)) > most:
            size -= 1
        f = font("body", size)
        at = (centre - draw.textlength(content, font=f) / 2, top)
        if fill == white:  # vit text behöver en mörk platta för att synas
            left, upper, right, lower = draw.textbbox(at, content, font=f)
            draw.rectangle((left - 4, upper - 3, right + 4, lower + 3), fill=black)
        draw.text(at, content, font=f, fill=fill)

    def bubble(area_box, size, rows_max):
        left, top, right, low = area_box
        most = right - left - 20
        rows = wrap(draw, pet["line"], font("body", size), most)
        while size > 11 and (len(rows) > rows_max or any(
                draw.textlength(r, font=font("body", size)) > most for r in rows)):
            size -= 1
            rows = wrap(draw, pet["line"], font("body", size), most)
        draw.rounded_rectangle(area_box, radius=14, outline=black, width=3)
        start = (top + low) // 2 - len(rows[:rows_max]) * (size + 7) // 2
        for n, row in enumerate(rows[:rows_max]):
            centred((left + right) // 2, start + n * (size + 7), row, size, most, ink("pet.line"))

    def bar(left, top, right, low):
        draw.rectangle((left, top, right, low), outline=black, width=2)
        if pet["share"] > 0:
            fill = rgb["green"] if "green" in allowed else black
            end = left + 2 + round((right - left - 4) * pet["share"])
            draw.rectangle((left + 2, top + 2, end, low - 2), fill=fill)

    if height >= 350:              # hög ruta
        extra = height - 396
        centre = x + width // 2
        if pet["line"]:
            down = y - 2 + max(extra, 0) // 6
            bubble((centre - 110, down, centre + 110, down + 106), 21, 3)
            draw.polygon([(centre - 20, down + 104), (centre, down + 126), (centre + 18, down + 104)],
                         fill=white)
            draw.line([(centre - 20, down + 105), (centre, down + 126), (centre + 18, down + 105)],
                      fill=black, width=3)
        base = y + 318 + extra * 3 // 4
        figure.paint(draw, centre, base, 145 + extra // 3, pet["stage"], mood, rgb, pet["figure"])
        draw.line((centre - 70, base + 4, centre + 70, base + 4), fill=black, width=3)
        centred(centre, base + 18, pet["status"], 17, 220, ink("pet.status"))
        bar(centre - 80, base + 50, centre + 80, base + 68)
    elif width >= 300:             # låg och bred: gubben till vänster
        base = bottom - 12
        figure.paint(draw, x + 76, base, 118, pet["stage"], mood, rgb, pet["figure"])
        left, right = x + 160, x + width
        if pet["line"]:
            bubble((left, y + 6, right, y + 112), 19, 4)
        centred((left + right) // 2, bottom - 58, pet["status"], 16, right - left, ink("pet.status"))
        bar(left + 10, bottom - 28, right - 10, bottom - 12)
    else:                          # liten ruta: allt ovanpå vartannat
        centre = x + width // 2
        if pet["line"]:
            bubble((x, y, x + width, y + 56), 15, 2)
        figure.paint(draw, centre, bottom - 36, 72, pet["stage"], mood, rgb, pet["figure"])
        centred(centre, bottom - 31, pet["status"], 14, width, ink("pet.status"))
        bar(x + 40, bottom - 12, x + width - 40, bottom - 2)


def draw_dashboard(config, screen, price, weather, training, agenda, theme, pet=None, clock="nu",
                   size=SIZE, extra=None):
    image = Image.new("RGB", size, RGB["white"])
    draw = ImageDraw.Draw(image)
    draw.fontmode = "1"  # ingen kantutjämning, e-ink har bara rena färger
    files = {role: font_file(theme[role], role) for role in FALLBACK}
    allowed = SCREENS[screen][1]
    chosen = config["colors"].get(screen, {})
    color = {p: RGB[chosen[p]] if chosen.get(p) in allowed else RGB["black"] for p in PARTS}
    black = RGB["black"]
    own = config["ink"].get(screen, {})

    def ink(field):
        """Eget val för värdet, annars det gemensamma, annars svart."""
        if own.get(field) in allowed:
            return RGB[own[field]]
        return color.get(colors.FIELDS[field], black)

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

    def side_by_side(x, y, pieces, size, width, gap=18):
        """Flera värden på samma rad, i var sin färg."""
        f = font("body", size)
        while size > 14 and sum(draw.textlength(c, font=f) for c, _ in pieces) + gap * (len(pieces) - 1) > width:
            size -= 1
            f = font("body", size)
        for content, fill in pieces:
            room = draw.textlength(content, font=f)
            text(x, y, content, "body", size, fill, room + 1)
            x += room + gap

    def draw_price(x, y, width, bottom):
        pad = max(0, min(60, (bottom - y - 188) // 3))
        text(x, y, price["title"], "heading", 20, ink("price.title"), width)
        if "error" in price:
            text(x, y + 48 + pad, price["error"], "body", 20, black, width)
            return
        text(x, y + 32 + pad, f"{number(price['kr'], 2)} kr", "heading", 64, ink("price.value"), width)
        text(x, y + 116 + pad, price["name"], "body", 24, ink("price.name"), width)
        if price["stale"]:
            text(x, y + 160 + pad, price["stale"], "body", 16, black, width)

    def draw_weather(x, y, width, bottom):
        pad = max(0, min(60, (bottom - y - 188) // 3))
        title = f"Vädret i {weather['place']}" if weather.get("place") else "Vädret"
        text(x, y, title, "heading", 20, ink("weather.title"), width)
        if "error" in weather:
            text(x, y + 48 + pad, weather["error"], "body", 20, black, width)
            return
        narrow = width < 300
        beside, room = (104, width - 104) if narrow else (166, width - 166)
        text(x, y + 32 + pad, f"{number(weather['temp'])}°", "heading", 64, ink("weather.temp"),
             96 if narrow else 150)
        rows = [(f"{number(weather['low'])}° till {number(weather['high'])}°", "weather.range"),
                (f"{number(weather['wind'])} m/s", "weather.wind"),
                (f"{number(weather['rain'], 1)} mm", "weather.rain")]
        for n, (row, field) in enumerate(rows):
            text(x + beside, y + 40 + pad + 30 * n, row, "body", 20, ink(field), room)
        text(x, y + 124 + pad, weather["text"], "body", 24, ink("weather.text"), width)
        if weather.get("sun"):
            up, down = weather["sun"]
            text(x, y + 153 + pad, f"Sol upp {up}  ned {down}", "body", 16, ink("weather.sun"), width)
        if weather["stale"]:
            text(x, y + 172 + pad, weather["stale"], "body", 14, black, width)

    def draw_training(x, y, width, bottom):
        text(x, y, "Träning", "heading", 20, ink("training.title"), width)
        if "error" in training:
            text(x, y + 36, training["error"], "body", 20, black, width)
            return
        last = training["last"]
        if last:
            details = last["details"]
            if width < 300:  # smal ruta: kortare datum, så att resten får plats
                details = re.sub(r"^\d{4}-(\d\d)-(\d\d)", r"\2/\1", details)
            text(x, y + 28, last["name"], "body", 22, ink("training.last"), width)
            text(x, y + 56, details, "body", 18, ink("training.details"), width)
        else:
            text(x, y + 28, training["note"], "body", 18, black, width)
        form = training["form"]
        if form:
            side_by_side(x, y + 88, [(f"Fitness {number(form['fitness'])}", ink("training.fitness")),
                                     (f"Fatigue {number(form['fatigue'])}", ink("training.fatigue"))], 20, width)
            text(x, y + 116, f"Form {form['label']}", "body", 20, ink("training.form"), width)
            low = bottom - (14 if training["stale"] else 2)  # längst ner i rutan
            box = (x, low - 40, x + width - 8, low)
            middle = (box[0] + box[2]) // 2
            name = chosen.get(form["key"])
            if name not in surfaces(screen):
                name = "black"
            area(draw, box, name)
            if name in PATTERNS:  # vit platta så att namnet går att läsa på mönstret
                draw.rectangle((middle - 90, low - 36, middle + 90, low - 4), fill=RGB["white"])
            on_zone = black if name in PATTERNS or name in ("white", "yellow", "green") else RGB["white"]
            zone = font("heading", 24)
            draw.text((middle - draw.textlength(form["zone"], font=zone) / 2, low - 34),
                      form["zone"], font=zone, fill=on_zone)
        if training["stale"]:
            text(x, bottom - 10, training["stale"], "body", 14, black, width)

    def draw_calendar(x, y, width, bottom):
        text(x, y, "Idag", "heading", 20, ink("calendar.title"), width)
        if "error" in agenda:
            text(x, y + 36, agenda["error"], "body", 20, black, width)
            return
        today, tomorrow = agenda["events"], agenda["tomorrow"]
        slots = (bottom - y - (48 if agenda["note"] else 36)) // 30  # rader som ryms
        rows = list(today[:slots])
        if len(today) > slots:
            rows = today[:slots - 1] + [f"+ {len(today) - slots + 1} till idag"]
        if not today:
            rows = ["Inget mer idag"]
        room = slots - len(rows)
        if tomorrow and room >= 2:
            rows += ["Imorgon"] + tomorrow[:room - 1]
        line = y + 30
        for row in rows:
            if isinstance(row, str):
                heading = row == "Imorgon"
                text(x, line, row, "heading" if heading else "body", 18,
                     ink("calendar.title") if heading else ink("calendar.event"), width)
            else:
                chosen_color = row["colors"].get(screen)
                area(draw, (x, line + 3, x + 10, line + 23),
                     chosen_color if chosen_color in surfaces(screen) else "black")
                text(x + 16, line, row["time"], "heading", 18, ink("calendar.time"), 70)
                text(x + 86, line, row["title"], "body", 20, ink("calendar.event"), width - 86)
            line += 30
        if agenda["note"]:
            text(x, bottom - 10, agenda["note"], "body", 14, black, width)

    def draw_value(x, y, width, bottom, kind, box, big, under):
        """Gemensam form: rubrik, ett stort värde och några rader under."""
        pad = max(0, min(60, (bottom - y - 188) // 3))
        text(x, y, box["title"], "heading", 20, ink(f"{kind}.title"), width)
        if "error" in box:
            text(x, y + 48 + pad, box["error"], "body", 20, black, width)
            return
        fill = ink(f"{kind}.{'now' if kind == 'spot' else 'big'}")
        size = 64
        while size > 24 and draw.textlength(big, font=font("heading", size)) > width:
            size -= 2
        text(x, y + 32 + pad + (64 - size) // 2, big, "heading", size, fill, width)
        for n, (line, small, field) in enumerate(under):
            if line:
                text(x, y + 112 + pad + 27 * n, line, "body", small, ink(field) if field else black, width)

    def draw_spot(x, y, width, bottom):
        data = extra["spot"]
        box = {"title": f"Spotpris {data.get('area', '')}".strip()}
        if "error" in data:
            box["error"] = data["error"]
            draw_value(x, y, width, bottom, "spot", box, "", [])
            return
        draw_value(x, y, width, bottom, "spot", box, f"{number(data['now'])} öre", [
            (f"Lägst {number(data['low'])} öre kl {data['low_at']}", 20, "spot.low"),
            (f"Högst {number(data['high'])} öre kl {data['high_at']}", 20, "spot.high"),
            (data["stale"] or "Utan moms. elprisetjustnu.se", 14, None)])

    def draw_countdown(x, y, width, bottom):
        data = extra["countdown"]
        under = [] if "error" in data else [(data["text"], 24, "countdown.text"),
                                            (data["date"], 18, "countdown.date")]
        draw_value(x, y, width, bottom, "countdown", data, data.get("big", ""), under)

    def draw_json(x, y, width, bottom):
        data = extra["json"]
        if "error" in data:
            draw_value(x, y, width, bottom, "json", data, "", [])
            return
        big = f"{data['big']} {data['unit']}".strip()
        draw_value(x, y, width, bottom, "json", data, big,
                   [(data["text"], 24, "json.text"), (data["stale"], 16, None)])

    def draw_rss(x, y, width, bottom):
        data = extra["rss"]
        text(x, y, data["title"], "heading", 20, ink("rss.title"), width)
        if "error" in data:
            text(x, y + 36, data["error"], "body", 20, black, width)
            return
        line, f = y + 32, font("body", 17)
        floor = bottom - (18 if data["stale"] else 0)
        for title in data["items"]:
            rows = wrap(draw, title, f, width)
            if len(rows) > 2:
                rows = [rows[0], rows[1] + "…"]
            if line + 21 * len(rows) > floor:
                break
            for row in rows:
                text(x, line, row, "body", 17, ink("rss.items"), width)
                line += 21
            line += 8
        if data["stale"]:
            text(x, bottom - 14, data["stale"], "body", 14, black, width)

    moment = sources.now()
    text(24, 14, date_text(moment), "heading", 32, ink("header.date"), 560)
    if clock:
        label = f"kl {moment:%H:%M}" if clock == "nu" else clock
        text(620, 20, label, "body", 22, ink("header.clock"), 160)
    draw.line((24, 62, 776, 62), fill=black, width=3)
    shown = boxes(config, bool(pet))
    spots, lines = places(len(shown), size[1])
    for start, stop in lines:
        draw.line((*start, *stop), fill=black, width=2)
    painters = {"spot": draw_spot, "countdown": draw_countdown, "json": draw_json, "rss": draw_rss,
                "price": draw_price, "weather": draw_weather, "training": draw_training,
                "calendar": draw_calendar,
                "pet": lambda *place: draw_pet(draw, pet, screen, font, place, ink)}
    for key, spot in zip(shown, spots):
        painters[key](*spot)
    return image


def extra_data(config):
    return extras.gather(config, config["layout"])


def gather(config):
    """All data till bilden, i den ordning draw_dashboard vill ha den."""
    return (sources.price(config), sources.weather(config), training.summary(config),
            calendars.today(config), sources.theme(config), petview.view(config))


def png(config, screen, size=SIZE):
    image = draw_dashboard(config, screen, *gather(config), size=size, extra=extra_data(config))
    buffer = io.BytesIO()
    image.save(buffer, "PNG")
    buffer.seek(0)
    return buffer
