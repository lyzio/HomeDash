"""Dagens händelser från iCal-länkar (Google) och CalDAV (Soverin)."""
import xml.etree.ElementTree as ET
from datetime import date, datetime, timedelta, timezone
from urllib.parse import urljoin, urlsplit

import icalendar
import recurring_ical_events
import requests

import sources

NS = {"d": "DAV:", "c": "urn:ietf:params:xml:ns:caldav"}
HEAD = '<?xml version="1.0" encoding="utf-8"?>'
XMLNS = 'xmlns:d="DAV:" xmlns:c="urn:ietf:params:xml:ns:caldav"'


def fetch_ics(url):
    response = requests.get(url, timeout=15)
    response.raise_for_status()
    icalendar.Calendar.from_ical(response.text)  # ValueError om det inte är en kalender
    return [response.text]


def same_site(a, b):
    """Lösenordet får bara skickas över https till samma domän som angavs."""
    first, second = urlsplit(a), urlsplit(b)
    return (second.scheme == "https"
            and first.hostname.split(".")[-2:] == second.hostname.split(".")[-2:])


def dav(method, url, user, password, body, depth):
    for _ in range(5):
        response = requests.request(
            method, url, data=(HEAD + body).encode(), auth=(user, password), timeout=15,
            headers={"Depth": depth, "Content-Type": "application/xml; charset=utf-8"},
            allow_redirects=False)
        if response.status_code in (301, 302, 307, 308):
            target = urljoin(url, response.headers.get("Location", ""))
            if not same_site(url, target):
                raise ValueError("Oväntad omdirigering")
            url = target
            continue
        response.raise_for_status()
        return ET.fromstring(response.content), url
    raise ValueError("För många omdirigeringar")


def find_href(root, base, path):
    node = root.find(f".//{path}/d:href", NS)
    if node is None or not node.text:
        return None
    target = urljoin(base, node.text.strip())
    if not same_site(base, target):
        raise ValueError("Oväntad adress från servern")
    return target


def discover(url, user, password):
    """Hittar kontots kalendrar: [{name, url, show}]."""
    body = f"<d:propfind {XMLNS}><d:prop><d:current-user-principal/></d:prop></d:propfind>"
    try:
        root, base = dav("PROPFIND", url, user, password, body, "0")
    except (requests.HTTPError, SyntaxError):
        root, base = dav("PROPFIND", urljoin(url, "/.well-known/caldav"), user, password, body, "0")
    principal = find_href(root, base, "d:current-user-principal")
    if not principal:
        raise ValueError("Servern angav inget konto")
    body = f"<d:propfind {XMLNS}><d:prop><c:calendar-home-set/></d:prop></d:propfind>"
    root, base = dav("PROPFIND", principal, user, password, body, "0")
    home = find_href(root, base, "c:calendar-home-set")
    if not home:
        raise ValueError("Servern angav ingen kalendermapp")
    body = (f"<d:propfind {XMLNS}><d:prop><d:displayname/><d:resourcetype/>"
            "<c:supported-calendar-component-set/></d:prop></d:propfind>")
    root, base = dav("PROPFIND", home, user, password, body, "1")
    found = []
    for response in root.findall("d:response", NS):
        if response.find(".//d:resourcetype/c:calendar", NS) is None:
            continue
        kinds = [c.get("name") for c in response.findall(".//c:comp", NS)]
        if kinds and "VEVENT" not in kinds:
            continue
        target = urljoin(base, response.findtext("d:href", "", NS).strip())
        if same_site(base, target):
            name = response.findtext(".//d:displayname", "", NS).strip()
            found.append({"name": name or "Kalender", "url": target, "show": True})
    return found


def merge(old, found):
    """Lägger till nya kalendrar sist. Redan kända behåller sitt val, inget tas bort.
    Returnerar (ny lista, antal nya)."""
    known = {part["url"] for part in old}
    new = [part for part in found if part["url"] not in known]
    return old + new, len(new)


def fetch_caldav(entry):
    """Hämtar två veckor framåt, så att dagarna finns kvar om nätet går ner."""
    start = sources.now().replace(hour=0, minute=0, second=0, microsecond=0)
    fmt = "%Y%m%dT%H%M%SZ"
    span = (f'start="{start.astimezone(timezone.utc):{fmt}}" '
            f'end="{(start + timedelta(days=14)).astimezone(timezone.utc):{fmt}}"')
    body = (f"<c:calendar-query {XMLNS}><d:prop><c:calendar-data/></d:prop><c:filter>"
            '<c:comp-filter name="VCALENDAR"><c:comp-filter name="VEVENT">'
            f"<c:time-range {span}/></c:comp-filter></c:comp-filter></c:filter>"
            "</c:calendar-query>")
    texts = []
    for part in entry["parts"]:
        if part["show"]:
            root, _ = dav("REPORT", part["url"], entry["user"], entry["password"], body, "1")
            texts += [n.text for n in root.findall(".//c:calendar-data", NS) if n.text]
    return texts


def local(value):
    if value.tzinfo is None:  # tid utan tidszon gäller lokal tid
        return value.replace(tzinfo=sources.TZ)
    return value.astimezone(sources.TZ)


def events_on(text, start):
    """Händelser det dygn som börjar vid start."""
    end = start + timedelta(days=1)
    calendar = icalendar.Calendar.from_ical(text)
    for event in recurring_ical_events.of(calendar).between(start, end):
        if str(event.get("STATUS", "")).upper() == "CANCELLED":
            continue
        begins = event["DTSTART"].dt
        title = str(event.get("SUMMARY", "Utan titel"))
        ends = event["DTEND"].dt if "DTEND" in event else None
        if not isinstance(begins, datetime):
            last = ends if isinstance(ends, date) else begins + timedelta(days=1)
            if begins <= start.date() < max(last, begins + timedelta(days=1)):
                yield {"sort": (0, ""), "time": "Heldag", "title": title, "end": None}
            continue
        begins = local(begins)
        ends = local(ends) if ends else begins + (event["DURATION"].dt if "DURATION" in event
                                                  else timedelta())
        if begins < end and (ends > start or begins >= start):
            label = f"{begins:%H:%M}" if begins >= start else "pågår"
            yield {"sort": (1, begins.isoformat()), "time": label, "title": title,
                   "end": ends}


def today(config):
    if not config["calendars"]:
        return {"error": "Ingen kalender inlagd"}
    moment = sources.now()
    start = moment.replace(hour=0, minute=0, second=0, microsecond=0)
    days = {"events": start, "tomorrow": start + timedelta(days=1)}
    result, notes = {"events": [], "tomorrow": []}, []
    for entry in config["calendars"]:
        if entry["kind"] == "ics":
            key, fetch = entry["url"], lambda e=entry: fetch_ics(e["url"])
        else:
            shown = [p["url"] for p in entry["parts"] if p["show"]]
            key = " ".join([entry["user"], *shown])
            fetch = lambda e=entry: fetch_caldav(e)
        texts, fetched, fresh = sources.cached(f"cal_{entry['id']}", key, fetch, 600)
        if texts is None:
            notes.append(f"{entry['name']}: kunde inte hämtas")
            continue
        old = sources.stamp(fetched, fresh)
        if old:
            notes.append(f"{entry['name']}: {old.lower()}")
        for text in texts:
            try:
                for name, day in days.items():
                    for event in events_on(text, day):
                        ends = event.pop("end")
                        if ends and ends <= moment:
                            continue  # det som redan varit visas inte
                        event["until"] = int(ends.timestamp()) if ends else None
                        result[name].append(
                            {**event, "calendar": entry["name"], "colors": entry["colors"]})
            except (KeyError, TypeError, ValueError):
                notes.append(f"{entry['name']}: en händelse kunde inte läsas")
    for events in result.values():
        events.sort(key=lambda e: e["sort"])
    result["note"] = ". ".join(dict.fromkeys(notes))
    return result
