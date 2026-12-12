"""De extra rutorna: spotpris, nedräkning, egen JSON och RSS. Dessutom solens tider."""
import re
import xml.etree.ElementTree as ElementTree
from datetime import date, datetime, timedelta, timezone
from html import unescape
from math import acos, asin, cos, degrees, pi, radians, sin

import requests

import sources

SPOT = "https://www.elprisetjustnu.se/api/v1/prices/{day:%Y/%m-%d}_{area}.json"
AREAS = {"SE1": "SE1 Luleå", "SE2": "SE2 Sundsvall", "SE3": "SE3 Stockholm", "SE4": "SE4 Malmö"}
ATOM = "{http://www.w3.org/2005/Atom}"


def spot(config):
    """Priset denna timme och dagens lägsta och högsta timme, öre/kWh utan moms."""
    area = config["spot_area"]
    if area not in AREAS:
        return {"error": "Inget elområde valt"}
    now = sources.now()
    url = SPOT.format(day=now, area=area)
    data, fetched, fresh = sources.cached("spot", url, lambda: sources.get_json(url), 3600)
    if data is None:
        return {"error": "Kunde inte hämta spotpriset", "area": area}
    try:
        hours = {}  # kvartspriserna slås ihop till timmar, så att e-ink inte ritas om i onödan
        for row in data:
            start = sources.parse_time(row["time_start"])
            hours.setdefault(start.hour, []).append(float(row["SEK_per_kWh"]) * 100)
        hours = {hour: sum(values) / len(values) for hour, values in hours.items()}
        low, high = min(hours, key=hours.get), max(hours, key=hours.get)
        return {"area": area, "now": hours[now.hour], "low": hours[low], "low_at": f"{low:02d}",
                "high": hours[high], "high_at": f"{high:02d}",
                "stale": sources.stamp(fetched, fresh)}
    except (AttributeError, KeyError, TypeError, ValueError):
        return {"error": "Oväntat svar om spotpriset", "area": area}


def countdown(config):
    try:
        target = date.fromisoformat(config["countdown_date"])
    except ValueError:
        return {"title": "Nedräkning", "error": "Inget datum inlagt"}
    days = (target - sources.now().date()).days
    title = config["countdown_name"] or "Nedräkning"
    if days > 0:
        big, text = str(days), "dag kvar" if days == 1 else "dagar kvar"
    elif days == 0:
        big, text = "Idag!", ""
    else:
        big, text = str(-days), "dag sedan" if days == -1 else "dagar sedan"
    return {"title": title, "big": big, "text": text, "date": f"{target.day}/{target.month} {target.year}"}


def show_value(value):
    if isinstance(value, bool):
        return "ja" if value else "nej"
    if isinstance(value, float):
        return f"{value:.2f}".rstrip("0").rstrip(".").replace(".", ",")
    return "–" if value is None else str(value)[:80]


def json_data(config):
    url = config["json_url"]
    return sources.cached("json", url, lambda: sources.get_json(url), 600) if url else (None, None, False)


def custom(config):
    title = config["json_title"] or "Egen JSON"
    if not config["json_url"]:
        return {"title": title, "error": "Ingen JSON-länk inlagd"}
    data, fetched, fresh = json_data(config)
    if data is None:
        return {"title": title, "error": "Kunde inte hämta JSON"}
    values = dict(sources.leaves(data))
    if config["json_path"] not in values:
        return {"title": title, "error": "Välj ett fält i Admin"}
    return {"title": title, "big": show_value(values[config["json_path"]]),
            "unit": config["json_unit"],
            "text": show_value(values[config["json_sub"]]) if config["json_sub"] in values else "",
            "stale": sources.stamp(fetched, fresh)}


def clean(text):
    return " ".join(unescape(re.sub(r"<[^>]*>", "", text or "")).split())[:200]


def parse_feed(content):
    """(flödets namn, rubriker) ur RSS eller Atom."""
    if len(content) > 2_000_000 or b"<!ENTITY" in content:
        raise ValueError("flödet går inte att läsa")
    root = ElementTree.fromstring(content)  # ParseError är ett SyntaxError
    if root.tag == ATOM + "feed":
        name = root.findtext(ATOM + "title")
        titles = [e.findtext(ATOM + "title") for e in root.iter(ATOM + "entry")]
    else:
        channel = next((e for e in root.iter() if e.tag.split("}")[-1] == "channel"), None)
        if channel is None:
            raise ValueError("inget RSS-flöde")
        name = next((e.text for e in channel if e.tag.split("}")[-1] == "title"), "")
        titles = [next((e.text for e in item if e.tag.split("}")[-1] == "title"), "")
                  for item in root.iter() if item.tag.split("}")[-1] == "item"]
    return {"name": clean(name), "titles": [t for t in map(clean, titles) if t][:15]}


def fetch_feed(url):
    response = requests.get(url, timeout=8, headers={"User-Agent": "HomeDash"})
    response.raise_for_status()
    return parse_feed(response.content)


def rss(config):
    url, title = config["rss_url"], config["rss_title"]
    if not url:
        return {"title": title or "Nyheter", "error": "Inget RSS-flöde inlagt"}
    data, fetched, fresh = sources.cached("rss", url, lambda: fetch_feed(url), 900)
    if data is None:
        return {"title": title or "Nyheter", "error": "Kunde inte läsa flödet"}
    return {"title": title or data["name"] or "Nyheter", "items": data["titles"],
            "stale": sources.stamp(fetched, fresh)}


def sun(day, lat, lon):
    """(upp, ned) som klockslag i svensk tid, eller None vid midnattssol och polarnatt."""
    n = (day - date(2000, 1, 1)).days
    mean = n - lon / 360
    anomaly = radians((357.5291 + 0.98560028 * mean) % 360)
    centre = 1.9148 * sin(anomaly) + 0.02 * sin(2 * anomaly) + 0.0003 * sin(3 * anomaly)
    ecliptic = radians((degrees(anomaly) + centre + 180 + 102.9372) % 360)
    transit = mean + 0.0053 * sin(anomaly) - 0.0069 * sin(2 * ecliptic)  # dagar från 1/1 2000 kl 12 UTC
    declination = asin(sin(ecliptic) * sin(radians(23.4397)))
    cosine = ((sin(radians(-0.833)) - sin(radians(lat)) * sin(declination))
              / (cos(radians(lat)) * cos(declination)))
    if not -1 <= cosine <= 1:
        return None
    half = acos(cosine) / (2 * pi)
    noon = datetime(2000, 1, 1, 12, tzinfo=timezone.utc)
    return tuple(f"{(noon + timedelta(days=transit + sign * half)).astimezone(sources.TZ):%H:%M}"
                 for sign in (-1, 1))


MAKERS = {"spot": spot, "countdown": countdown, "json": custom, "rss": rss}


def gather(config, shown):
    """Data till de extra rutor som visas."""
    return {key: make(config) for key, make in MAKERS.items() if key in shown}
