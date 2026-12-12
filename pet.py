"""Gubben: reglerna.

En vecka går måndag till söndag. Baren fylls med träningsminuter och manuella matningar.
Full bar vid veckans slut är en klarad vecka. En missad vecka gör den sur veckan efter,
och två missade veckor i rad gör att den dör.
"""
from datetime import date, datetime, timedelta

import figure
import sources
import store
import training

GOAL = 90             # träningsminuter i veckan
FEED = GOAL / 4       # en manuell matning, högst en per dag
WEEKS_PER_STAGE = 4
LAST_STAGE = 5
FILE = "pet.json"


def monday(day):
    return day - timedelta(days=day.weekday())


def hatch_day(born):
    """Ägget ligger minst en vecka och kläcks en måndag."""
    day = born + timedelta(days=7)
    return day + timedelta(days=(7 - day.weekday()) % 7)


def who(state):
    return state.get("figure", "hermes")


def chosen(state):
    """Gubben som nästa ägg får."""
    return state.get("next") or who(state)


def egg(today, generation=1, vacation=False, kind="hermes"):
    return {"born": str(today), "year": today.year, "hatched": False, "week": str(monday(today)),
            "growth": 0, "sick": False, "dead": False, "vacation": vacation,
            "vacation_week": vacation, "feeds": [], "generation": generation,
            "figure": kind, "next": None}


def stage(state):
    if not state["hatched"]:
        return 0
    return min(LAST_STAGE, 1 + state["growth"] // WEEKS_PER_STAGE)


def mood(state):
    if state["dead"]:
        return "dead"
    if state["vacation"]:
        return "vacation"
    if not state["hatched"]:
        return "egg"
    return "sour" if state["sick"] else "happy"


def week_minutes(state, start, trained):
    """Träningen plus matningarna under veckan som börjar den här måndagen."""
    days = [start + timedelta(days=n) for n in range(7)]
    return (sum(trained.get(d, 0) for d in days)
            + FEED * sum(str(d) in state["feeds"] for d in days))


def advance(state, now, trained, known_until=None):
    """Räknar fram gubben till nu. known_until: när träningen senast hämtades (None = ingen nyckel).

    En vecka avgörs först när träningen har hämtats efter att veckan tagit slut.
    """
    today = now.date()
    while True:
        new_year = date(state["year"] + 1, 1, 1)
        start = date.fromisoformat(state["week"])
        end = start + timedelta(days=7)
        if today >= new_year and (not state["hatched"] or end > new_year):
            # fullvuxen vid nyår dör av ålder, och ett nytt ägg läggs
            if stage(state) == LAST_STAGE and not state["dead"] and not state["vacation"]:
                state.update(egg(new_year, state["generation"] + 1, kind=chosen(state)))
            state["year"] = new_year.year
            continue
        if not state["hatched"]:
            hatch = hatch_day(date.fromisoformat(state["born"]))
            if today < hatch:
                return state
            state.update(hatched=True, week=str(hatch), vacation_week=state["vacation"])
            continue
        if end > today or (known_until is not None and known_until.date() < end):
            return state
        passed = week_minutes(state, start, trained) >= GOAL
        paused = state["vacation"] or (state["vacation_week"] and not passed)
        if not state["dead"] and not paused:
            if passed and state["sick"]:
                state["sick"] = False          # veckan går åt till att bli frisk
            elif passed:
                state["growth"] += 1
            elif state["sick"]:
                state["dead"] = True
            else:
                state["sick"] = True
        state.update(week=str(end), vacation_week=state["vacation"])


def days_to_next(state, today):
    """Dagar till nästa stadie om alla veckor klaras, eller None."""
    if state["dead"] or state["vacation"] or stage(state) == LAST_STAGE:
        return None
    if not state["hatched"]:
        return max((hatch_day(date.fromisoformat(state["born"])) - today).days, 0)
    weeks = WEEKS_PER_STAGE - state["growth"] % WEEKS_PER_STAGE + int(state["sick"])
    change = date.fromisoformat(state["week"]) + timedelta(weeks=weeks)
    return max((change - today).days, 0)


def can_feed(state, today):
    return mood(state) in ("happy", "sour") and str(today) not in state["feeds"]


def activities(config):
    """(minuter per dag, när det hämtades, passen) från Intervals."""
    key = config["intervals_key"]
    if not key:
        return {}, None, []
    data, fetched, _ = sources.cached("training", key, lambda: training.fetch(key), 900)
    trained, passes = {}, []
    try:
        for activity in data["activities"]:
            day = date.fromisoformat(str(activity.get("start_date_local", ""))[:10])
            minutes = (activity.get("moving_time") or 0) / 60
            if minutes > 0:
                trained[day] = trained.get(day, 0) + minutes
                passes.append((day, round(minutes)))
    except (AttributeError, KeyError, TypeError, ValueError):
        return {}, datetime.min.replace(tzinfo=sources.TZ), []
    known = datetime.fromtimestamp(fetched, sources.TZ) if fetched else None
    return trained, known or datetime.min.replace(tzinfo=sources.TZ), passes


def load():
    return store.read_json(store.DATA / FILE)


def save(state):
    store.write_json(store.DATA / FILE, state)


def current(config):
    """Gubben just nu som (läge, minuter per dag, pass). läge är None innan ägget lagts."""
    if load() is None:
        return None, {}, []
    trained, known, passes = activities(config)  # hämtas utanför låset
    with store.LOCK:
        state = load()
        before = dict(state)
        advance(state, sources.now(), trained, known)
        if state != before:
            save(state)
    return state, trained, passes


def act(config, action, kind=None):
    """Knapparna på /pet. Returnerar ett meddelande."""
    current(config)  # räkna ikapp först, så att knappen gäller rätt vecka
    today = sources.now().date()
    with store.LOCK:
        state = load()
        if kind not in figure.FIGURES:
            kind = None
        if action == "start" and state is None:
            save(egg(today, kind=kind or "hermes"))
            return "Ägget är lagt."
        if state is None:
            return "Det finns inget ägg än."
        if action == "mata":
            if not can_feed(state, today):
                return "Det går inte att mata just nu (högst en gång om dagen)."
            old = str(today - timedelta(days=60))
            state["feeds"] = [d for d in state["feeds"] if d > old] + [str(today)]
            message = "Mums! Matad."
        elif action == "semester":
            state["vacation"] = not state["vacation"]
            state["vacation_week"] = True
            message = "Vacation mode är på." if state["vacation"] else "Vacation mode är av."
        elif action == "byt" and kind:
            name = figure.FIGURES[kind][0]
            if not state["hatched"] and not state["dead"]:
                state.update(figure=kind, next=None)   # ägget är inte kläckt än
                message = f"Ägget är nu: {name}."
            elif kind == who(state):
                state["next"] = None
                message = f"{name} stannar kvar."
            else:
                state["next"] = kind
                message = f"{name} kommer vid nästa kläckning."
        elif action == "liv" and state["dead"]:
            state = egg(today, state["generation"] + 1, state["vacation"], chosen(state))
            message = "Ett nytt ägg är lagt."
        else:
            return "Det gick inte."
        save(state)
    return message
