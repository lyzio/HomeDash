"""Det som visas av gubben på dashboarden, e-ink-skärmen och /pet."""
import figure
import pet
import sources
import voice


def view(config):
    """None innan något ägg har lagts."""
    state, trained, _ = pet.current(config)
    if state is None:
        return None
    today = sources.now().date()
    mood = pet.mood(state)
    stage = pet.stage(state)
    minutes = pet.week_minutes(state, pet.monday(today), trained)
    days = pet.days_to_next(state, today)
    if mood == "dead":
        status = "Återuppliva på /pet"
    elif mood == "vacation":
        status = "Vacation mode"
    elif days is None:
        status = "Fullvuxen"
    else:
        status = f"{days} {'dag' if days == 1 else 'dagar'} till nästa stadie"
    kind = pet.who(state)
    mood_shown = "happy" if mood in ("vacation", "egg") else mood
    return {"figure": kind, "name": figure.FIGURES[kind][0], "next": pet.chosen(state),
            "next_name": figure.FIGURES[pet.chosen(state)][0], "stage": stage, "mood": mood, "status": status, "line": voice.line(state),
            "share": min(minutes / pet.GOAL, 1), "minutes": round(minutes), "goal": pet.GOAL,
            "can_feed": pet.can_feed(state, today), "vacation": state["vacation"],
            "svg": figure.svg(stage, mood_shown, kind)}


def choices():
    """Gubbarna att välja mellan, som fullvuxna."""
    return [(key, name, figure.svg(5, "happy", key)) for key, (name, _) in figure.FIGURES.items()]
