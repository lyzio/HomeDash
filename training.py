"""Senaste passet och formen från Intervals.icu."""
from datetime import timedelta

import sources

API = "https://intervals.icu/api/v1/athlete/0/"  # 0 = den som äger nyckeln


def zone(value):
    """Formzonerna i Intervals: (nyckel, namn)."""
    if value > 20:
        return "transition", "Transition"
    if value > 5:
        return "fresh", "Fresh"
    if value >= -10:
        return "grey", "Grey zone"
    if value >= -30:
        return "optimal", "Optimal"
    return "risk", "High risk"


def fetch(key):
    today = sources.now().date()
    auth = ("API_KEY", key)
    newest = str(today + timedelta(days=1))
    return {
        "wellness": sources.get_json(API + "wellness", auth=auth, params={
            "oldest": str(today - timedelta(days=7)), "newest": str(today)}),
        "activities": sources.get_json(API + "activities", auth=auth, params={
            "oldest": str(today - timedelta(days=90)), "newest": newest}),
    }


def describe(activity):
    parts = [str(activity.get("start_date_local", ""))[:10]]
    if activity.get("moving_time"):
        hours, minutes = divmod(round(activity["moving_time"] / 60), 60)
        parts.append(f"{hours} h {minutes} min" if hours else f"{minutes} min")
    if activity.get("distance"):
        parts.append(f"{activity['distance'] / 1000:.1f} km".replace(".", ","))
    if activity.get("icu_training_load") is not None:
        parts.append(f"load {round(activity['icu_training_load'])}")
    return ", ".join(parts)


def summary(config):
    key = config["intervals_key"]
    if not key:
        return {"error": "Ingen API-nyckel inlagd"}
    data, fetched, fresh = sources.cached("training", key, lambda: fetch(key), 900)
    if data is None:
        return {"error": "Kunde inte hämta från Intervals"}
    try:
        named = [a for a in data["activities"] if a.get("name") or a.get("type")]
        named.sort(key=lambda a: str(a.get("start_date_local", "")), reverse=True)
        last = None
        if named:
            last = {"name": str(named[0].get("name") or named[0]["type"]),
                    "details": describe(named[0])}
        # Pass som kommer via Strava lämnas ut tomma i Intervals API
        note = ("Passen syns inte via API:et (Strava)" if data["activities"] else
                "Inga pass senaste 90 dagarna")
        days = [d for d in data["wellness"]
                if d.get("ctl") is not None and d.get("atl") is not None]
        form = None
        if days:
            day = max(days, key=lambda d: str(d.get("id")))
            fitness, fatigue = float(day["ctl"]), float(day["atl"])
            value = fitness - fatigue
            percent = config["form_mode"] == "percent"
            if percent:
                value = value / fitness * 100 if fitness > 0 else None
            if value is not None:
                zone_key, name = zone(round(value))
                label = f"{round(value):+d}{' %' if percent else ''}"
                form = {"fitness": fitness, "fatigue": fatigue, "label": label,
                        "key": zone_key, "zone": name}
    except (AttributeError, KeyError, TypeError, ValueError):
        return {"error": "Oväntat svar från Intervals"}
    return {"last": last, "note": note, "form": form, "stale": sources.stamp(fetched, fresh)}
