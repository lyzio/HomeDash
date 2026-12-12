"""Färg per värde. Webben och e-ink väljs var för sig, och utan val ser det ut som vanligt."""
from markupsafe import Markup

# (nyckel, namn i admin, vilket gemensamt e-ink-val som gäller utan eget val)
GROUPS = {
    "header": ("Överst", [("date", "Datum", "rubriker"), ("clock", "Klocka", None)]),
    "price": ("Laddpris", [("title", "Rubrik", "rubriker"), ("value", "Pris", "pris"), ("name", "Namn", None)]),
    "weather": ("Väder", [("title", "Rubrik", "rubriker"), ("temp", "Temperatur", "vader"),
                          ("range", "Lägst och högst", None), ("wind", "Vind", None), ("rain", "Regn", None),
                          ("text", "Himlen", None), ("sun", "Solens tider", None)]),
    "training": ("Träning", [("title", "Rubrik", "rubriker"), ("last", "Senaste passet, namn", None),
                             ("details", "Senaste passet, detaljer", None), ("fitness", "Fitness", None),
                             ("fatigue", "Fatigue", None), ("form", "Form", None)]),
    "calendar": ("Kalender", [("title", "Rubrik", "rubriker"), ("time", "Tid", None), ("event", "Händelse", None)]),
    "pet": ("Gubben", [("line", "Pratbubblan", None), ("status", "Texten under", None)]),
    "spot": ("Spotpris", [("title", "Rubrik", "rubriker"), ("now", "Priset nu", "pris"),
                          ("low", "Lägst", None), ("high", "Högst", None)]),
    "countdown": ("Nedräkning", [("title", "Rubrik", "rubriker"), ("big", "Dagar kvar", None),
                                 ("text", "Text", None), ("date", "Datum", None)]),
    "json": ("Egen JSON", [("title", "Rubrik", "rubriker"), ("big", "Stora värdet", "pris"),
                           ("text", "Raden under", None)]),
    "rss": ("RSS-nyheter", [("title", "Rubrik", "rubriker"), ("items", "Nyheter", None)]),
}
FIELDS = {f"{box}.{key}": part for box, (_, rows) in GROUPS.items() for key, _, part in rows}

WEB = {"black": "#000000", "white": "#ffffff", "red": "#ff6b6b", "yellow": "#ffd23f", "green": "#4cd97b",
       "blue": "#5aa9ff", "orange": "#ff9d42", "purple": "#b57bff", "turquoise": "#3fd0c9",
       "lightblue": "#a9d4ff", "pink": "#ff9ec4"}
DARK = ("black", "blue", "purple")  # behöver vit text ovanpå


def text(config):
    """För mallen: style-attributet för ett värde på webben, eller inget."""
    def style(field):
        value = WEB.get(config["web"].get(field))
        return Markup(f' style="color:{value}"') if value else ""
    return style


def zone(config):
    def style(key):
        name = config["web"].get(f"zone.{key}")
        if name not in WEB:
            return ""
        ink = "#fff" if name in DARK else "#000"
        return Markup(f' style="background:{WEB[name]};color:{ink}"')
    return style
