"""Ritar dashboarden som en 800x480-bild i skärmens färger."""
import hashlib
import io

import requests
from PIL import Image, ImageDraw, ImageFont

import sources
import store

SIZE = (800, 480)
RGB = {
    "black": (0, 0, 0), "white": (255, 255, 255), "red": (255, 0, 0),
    "yellow": (255, 255, 0), "green": (0, 255, 0), "blue": (0, 0, 255),
}
SCREENS = {
    "inky6": ("Sex färger (Inky)", ["black", "red", "yellow", "green", "blue"]),
    "bwr": ("Röd/svart/vit", ["black", "red"]),
}
COLOR_NAMES = {"black": "Svart", "red": "Röd", "yellow": "Gul", "green": "Grön", "blue": "Blå"}
PARTS = {"rubriker": "Rubriker", "pris": "Laddpriset", "vader": "Vädret"}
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


def draw_dashboard(config, screen, price, weather, theme):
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
        draw.text((x, y), content, font=f, fill=fill)

    moment = sources.now()
    days = ["Måndag", "Tisdag", "Onsdag", "Torsdag", "Fredag", "Lördag", "Söndag"]
    months = ["januari", "februari", "mars", "april", "maj", "juni", "juli", "augusti",
              "september", "oktober", "november", "december"]
    date = f"{days[moment.weekday()]} {moment.day} {months[moment.month - 1]}"
    text(32, 24, date, "heading", 36, color["rubriker"], 540)
    text(650, 32, f"kl {moment:%H:%M}", "body", 26, black, 130)
    draw.line((32, 84, 768, 84), fill=black, width=3)
    draw.line((400, 110, 400, 450), fill=black, width=2)

    text(32, 110, "Billigaste laddningen idag", "heading", 24, color["rubriker"], 345)
    if "error" in price:
        text(32, 170, price["error"], "body", 24, black, 345)
    else:
        text(32, 165, f"{number(price['kr'], 2)} kr", "heading", 84, color["pris"], 345)
        text(32, 290, price["name"], "body", 28, black, 345)
        if not price["fresh"]:
            text(32, 420, "Ej uppdaterat", "body", 20, black, 345)

    title = f"Vädret i {weather['place']}" if weather.get("place") else "Vädret"
    text(432, 110, title, "heading", 24, color["rubriker"], 336)
    if "error" in weather:
        text(432, 170, weather["error"], "body", 24, black, 336)
    else:
        text(432, 165, f"{number(weather['temp'])}°", "heading", 84, color["vader"], 336)
        text(432, 290, weather["text"], "body", 28, black, 336)
        text(432, 335, f"Resten av dagen {number(weather['low'])}° till {number(weather['high'])}°",
             "body", 22, black, 336)
        text(432, 370, f"Vind {number(weather['wind'])} m/s, nederbörd {number(weather['rain'], 1)} mm",
             "body", 22, black, 336)
        if not weather["fresh"]:
            text(432, 420, "Ej uppdaterat", "body", 20, black, 336)
    return image


def png(config, screen):
    image = draw_dashboard(config, screen, sources.price(config), sources.weather(config),
                           sources.theme(config))
    buffer = io.BytesIO()
    image.save(buffer, "PNG")
    buffer.seek(0)
    return buffer
