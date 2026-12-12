"""Hämtar laddpris, väder och tema. Sparar senaste svaret om en källa ligger nere."""
import hashlib
import re
import time
from datetime import datetime
from zoneinfo import ZoneInfo

import requests

import store

TZ = ZoneInfo("Europe/Stockholm")
SMHI = ("https://opendata-download-metfcst.smhi.se/api/category/snow1g/version/1/"
        "geotype/point/lon/{lon:.4f}/lat/{lat:.4f}/data.json")
GEOCODE = "https://geocoding-api.open-meteo.com/v1/search"

SYMBOLS = [
    "", "Klart", "Mest klart", "Växlande molnighet", "Halvklart", "Molnigt", "Mulet",
    "Dimma", "Lätta regnskurar", "Regnskurar", "Kraftiga regnskurar", "Åskskurar",
    "Lätta byar av snöblandat regn", "Byar av snöblandat regn",
    "Kraftiga byar av snöblandat regn", "Lätta snöbyar", "Snöbyar", "Kraftiga snöbyar",
    "Lätt regn", "Regn", "Kraftigt regn", "Åska", "Lätt snöblandat regn",
    "Snöblandat regn", "Kraftigt snöblandat regn", "Lätt snöfall", "Snöfall",
    "Ymnigt snöfall",
]

_retry_after = {}


def now():
    return datetime.now(TZ)


def get_json(url, **kwargs):
    response = requests.get(url, timeout=8, **kwargs)
    response.raise_for_status()
    return response.json()


def cached(name, key, fetch, max_age):
    """Ger (data, hämtad_tid, färsk). data är None om inget någonsin hämtats."""
    path = store.DATA / f"cache_{name}.json"
    key = hashlib.sha256(key.encode()).hexdigest()  # nycklar kan innehålla hemliga länkar
    entry = store.read_json(path)
    if entry and entry.get("key") != key:
        entry = None
    if entry and time.time() - entry["time"] < max_age:
        return entry["data"], entry["time"], True
    if time.time() >= _retry_after.get(key, 0):
        try:
            entry = {"key": key, "time": time.time(), "data": fetch()}
            store.write_json(path, entry)
            return entry["data"], entry["time"], True
        except (requests.RequestException, ValueError, SyntaxError):
            _retry_after[key] = time.time() + 60
    if entry:
        return entry["data"], entry["time"], False
    return None, None, False


def stamp(fetched, fresh):
    """Text som visar hur gammal datan är, eller None om den är färsk."""
    then = datetime.fromtimestamp(fetched, TZ)
    if fresh and then.date() == now().date():
        return None
    return f"Senast hämtat {then.day}/{then.month} kl {then:%H:%M}"


def price_data(config):
    url = config["charge_url"]
    return cached("price", url, lambda: get_json(url), 600) if url else (None, None, False)


def leaves(data, path=""):
    """Alla enskilda värden i JSON-svaret som (sökväg, värde)."""
    if isinstance(data, dict):
        items = data.items()
    elif isinstance(data, list):
        items = enumerate(data)
    else:
        yield path, data
        return
    for key, child in items:
        yield from leaves(child, f"{path}.{key}" if path else str(key))


def price(config):
    title = config["price_title"]
    if not config["charge_url"]:
        return {"title": title, "error": "Ingen laddlänk inlagd"}
    data, fetched, fresh = price_data(config)
    if data is None:
        return {"title": title, "error": "Kunde inte hämta laddpriset"}
    values = dict(leaves(data))
    try:
        kr = float(values[config["price_path"]])
        name = str(values[config["name_path"]])
    except (KeyError, TypeError, ValueError):
        return {"title": title, "error": "Valt fält saknas i svaret"}
    return {"title": title, "kr": kr, "name": name, "stale": stamp(fetched, fresh)}


def parse_time(text):
    return datetime.fromisoformat(text.replace("Z", "+00:00")).astimezone(TZ)


def value(data, key):
    v = data.get(key)
    return None if v is None or v == 9999 else v


def summarise_weather(data, moment):
    hours = []
    for step in data["timeSeries"]:
        t = parse_time(step["time"])
        if t.date() == moment.date() and t >= moment.replace(minute=0, second=0, microsecond=0):
            hours.append((t, step))
    if not hours:
        nearest = min(data["timeSeries"], key=lambda s: abs(parse_time(s["time"]) - moment))
        hours = [(parse_time(nearest["time"]), nearest)]
    first = hours[0][1]["data"]
    temps = [value(s["data"], "air_temperature") for _, s in hours]
    temps = [t for t in temps if t is not None]
    rain = 0.0
    for t, step in hours:
        start = step.get("intervalParametersStartTime")
        length = (t - parse_time(start)).total_seconds() / 3600 if start else 1
        rain += (value(step["data"], "precipitation_amount_mean") or 0) * length
    code = int(value(first, "symbol_code") or 0)
    return {
        "temp": value(first, "air_temperature"),
        "low": min(temps) if temps else None,
        "high": max(temps) if temps else None,
        "wind": value(first, "wind_speed"),
        "rain": rain,
        "text": SYMBOLS[code] if 0 < code < len(SYMBOLS) else "Okänt väder",
    }


def weather(config):
    place = config["place"]
    if not place:
        return {"error": "Ingen ort vald"}
    url = SMHI.format(lon=place["lon"], lat=place["lat"])
    data, fetched, fresh = cached("weather", url, lambda: get_json(url), 1800)
    if data is None:
        return {"error": "Kunde inte hämta vädret", "place": place["name"]}
    try:
        result = summarise_weather(data, now())
    except (KeyError, TypeError, ValueError, IndexError):
        return {"error": "Oväntat svar från SMHI", "place": place["name"]}
    import extras  # här, eftersom extras använder den här modulen
    result.update(place=place["name"], stale=stamp(fetched, fresh),
                  sun=extras.sun(now().date(), place["lat"], place["lon"]))
    return result


def search_places(query):
    response = requests.get(GEOCODE, params={"name": query, "count": 8, "language": "sv"},
                            timeout=8)
    response.raise_for_status()
    return [
        {
            "name": r["name"],
            "area": ", ".join(x for x in (r.get("admin1"), r.get("country")) if x),
            "lat": r["latitude"],
            "lon": r["longitude"],
        }
        for r in response.json().get("results", [])
    ]


def theme(config):
    """Temat förenklat till färger och typsnitt, med reservvärden."""
    result = {
        "bg": "#1E272E", "text": "#D2DAE2", "primary": "#F53B57", "panel": "#26323A",
        "heading": None, "body": None,
    }
    url = config["theme_url"]
    if not url:
        return result
    data, _, _ = cached("theme", url, lambda: get_json(url), 3600)
    if not isinstance(data, dict):
        return result
    keys = {"background": "bg", "text": "text", "primary": "primary", "Panel": "panel"}
    for color in data.get("colors") or []:
        key = keys.get(color.get("role")) or keys.get(color.get("label"))
        if key and re.fullmatch(r"#[0-9A-Fa-f]{6}", str(color.get("hex"))):
            result[key] = color["hex"]
    for font in data.get("fonts") or []:
        role, font_url = font.get("role"), str(font.get("url"))
        if role in ("heading", "body") and re.fullmatch(r"https://[\w./@-]+", font_url):
            result[role] = font_url
    return result
