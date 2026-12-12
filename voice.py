"""Vad gubben säger. En liten språkmodell skriver, färdiga meningar är reserv.

Modellen startas bara när det finns något nytt att säga och stängs sedan av,
så att minnet blir fritt.
"""
import hashlib
import json
import os
import random
import re
import subprocess
import time
from datetime import timedelta
from pathlib import Path

import requests

import calendars
import pet
import sources
import store
import training

LLM = Path(os.environ.get("HOMEDASH_LLM") or "/opt/homedash-llm")
PORT = int(os.environ.get("HOMEDASH_LLM_PORT", "8091"))
FILE = "pet_lines.json"
TOPICS = ("weather", "calendar", "training", "form", "price")
ROTATE_HOURS = 2       # så länge visas samma mening
MIN_GAP = 1800         # sekunder mellan att modellen startas

WEATHER = [
    "", "clear sky", "mostly clear", "changing clouds", "partly cloudy", "cloudy", "overcast",
    "fog", "light rain showers", "rain showers", "heavy rain showers", "thunder showers",
    "light sleet showers", "sleet showers", "heavy sleet showers", "light snow showers",
    "snow showers", "heavy snow showers", "light rain", "rain", "heavy rain", "thunder",
    "light sleet", "sleet", "heavy sleet", "light snow", "snow", "heavy snow",
]

# Exemplet visar längden. Det handlar om något annat än frågan, så att det inte härmas.
EXAMPLES = {
    "weather": "That meeting sounds fun, can I hide in your pocket?",
    "calendar": "My little wings love a sunny morning!",
    "training": "Cheap power today, time to charge my tiny sandals!",
    "price": "You ran so fast, my hat almost flew off!",
    "form": "Rainy day, let us stay in and read!",
}

# Rådet för varje formzon i Intervals: till modellen, och färdiga meningar som reserv
ADVICE = {
    "transition": ("Your owner has rested for long. Suggest getting back to training.",
                   ["Long rest! Time to get moving again?", "I almost forgot what your shoes look like."]),
    "fresh": ("Your owner is well rested. Suggest a hard workout or a race.",
              ["You are fresh. Go and do something fun!", "Rested legs! Today could be a fast day."]),
    "grey": ("Your owner has not trained much. Suggest that it is time to train.",
             ["Maybe time to train? You have been slacking.", "Grey zone. My sandals are getting bored."]),
    "optimal": ("Your owner is training well. Give praise.",
                ["Great training! Keep it up.", "Just the right load. I am proud of you."]),
    "risk": ("Your owner has trained too hard. Suggest resting.",
             ["Maybe time to chill?", "Too much! Even messengers need a break."]),
}
TRAINED_TODAY = ("Your owner trained today. Give praise.",
                 ["You trained today. Nice work!", "Good session! Now eat something."])

SPARE = {
    "happy": {
        "weather": ["Whatever the sky does, my wings are ready!", "I checked outside. Yep, weather!",
                    "Dress well, I only have one tiny dress.", "A fine day for a little flight."],
        "calendar": ["I peeked at your calendar. Just saying.", "Plans! Can I come along?",
                     "Don't be late, I am watching the clock.", "Busy or lazy, I am with you."],
        "training": ["Every minute of training makes me stronger!", "Shall we move a little today?",
                     "My sandals want to run with you.", "Sweat for me, please!"],
        "price": ["Plug it in when it is cheap!", "I carry messages, and this one is about power.",
                  "Smart charging, happy Hermes.", "Save a coin, buy me a hat."],
    },
    "sour": {
        "weather": ["Even the weather is better than my week.", "Grey outside, grumpy inside.",
                    "Nice day. Wasted on me.", "My wings are too tired for this weather."],
        "calendar": ["So you have time for that, hmm?", "No training on your list, I see.",
                     "Plans for everyone except me.", "Fine. Go. I will just sit here."],
        "training": ["Last week you forgot me.", "I am weak. Somebody skipped training.",
                     "Those sandals are collecting dust.", "Feed me. Or run. Preferably both."],
        "price": ["Cheap power, but no energy for Hermes.", "You charge the car. What about me?",
                  "Even the electricity gets fed.", "Kronor saved, pet neglected."],
    },
}

# Meningar och exempel ovan nämner Hermes saker. Övriga gubbar får egna i deras ställe.
DESCRIPTIONS = {"viking": "a viking", "coffee": "a woman who loves coffee",
                "artist": "a woman who paints"}
OWN = {
    "Whatever the sky does, my wings are ready!":
        {"viking": "Whatever the sky does, my helmet is on!",
         "coffee": "Whatever the sky does, coffee helps.",
         "artist": "Whatever the sky does, I could paint it."},
    "A fine day for a little flight.":
        {"viking": "A fine day for a little voyage.", "coffee": "A fine day for a coffee outside.",
         "artist": "A fine day for a little sketch."},
    "My sandals want to run with you.":
        {"viking": "My shield wants to march with you.", "coffee": "Coffee first, then we run!",
         "artist": "Move a little, I will draw you."},
    "I carry messages, and this one is about power.":
        {"viking": "News from afar, and it is about power.", "coffee": "Coffee needs power too, you know.",
         "artist": "Let me paint you a power price."},
    "Smart charging, happy Hermes.":
        {"viking": "Smart charging, happy viking.", "coffee": "Smart charging, more coffee money.",
         "artist": "Smart charging, happy artist."},
    "Save a coin, buy me a hat.":
        {"viking": "Save a coin, buy me a longship.", "coffee": "Save a coin, buy me some beans.",
         "artist": "Save a coin, buy me new paint."},
    "My wings are too tired for this weather.":
        {"viking": "Too tired to sail in this weather.", "coffee": "Too little coffee for this weather.",
         "artist": "Too tired to paint this weather."},
    "Those sandals are collecting dust.":
        {"viking": "That shield is collecting dust.", "coffee": "Your shoes are colder than my coffee.",
         "artist": "I could paint the dust on your shoes."},
    "Grey zone. My sandals are getting bored.":
        {"viking": "Grey zone. My shield is getting bored.", "coffee": "Grey zone. Even my coffee went cold.",
         "artist": "Grey zone. Add some colour, go train."},
    "Too much! Even messengers need a break.":
        {"viking": "Too much! Even vikings need a break.", "coffee": "Too much! Have a coffee break.",
         "artist": "Too much! Even artists need a break."},
}
OWN_EXAMPLES = {
    "calendar": {"viking": "My little helmet loves a sunny morning!",
                 "coffee": "My tiny cup loves a sunny morning!",
                 "artist": "My little brush loves a sunny morning!"},
    "training": {"viking": "Cheap power today, time to charge my tiny ship!",
                 "coffee": "Cheap power today, time to brew a tiny cup!",
                 "artist": "Cheap power today, time to light my tiny studio!"},
    "price": {"viking": "You ran so fast, my helmet almost flew off!",
              "coffee": "You ran so fast, my coffee almost spilled!",
              "artist": "You ran so fast, my beret almost flew off!"},
}


def own(text, who):
    return OWN.get(text, {}).get(who, text)


def example(topic, who):
    return OWN_EXAMPLES.get(topic, {}).get(who, EXAMPLES[topic])


def facts(config, state, trained, passes):
    """Det gubben får veta, ett ämne i taget: {ämne: mening på engelska}."""
    result = {}
    weather = sources.weather(config)
    if "error" not in weather:
        symbols = sources.SYMBOLS
        text = weather["text"]
        sky = WEATHER[symbols.index(text)] if text in symbols else ""
        if sky and weather["temp"] is not None:
            result["weather"] = f"Today's weather: {sky}, {round(weather['temp'])} degrees."
    agenda = calendars.today(config)
    if "error" not in agenda:
        events = [f"{e['title']} at {e['time']}" for e in agenda["events"][:2]]
        result["calendar"] = ("In the calendar today: " + ", ".join(events) + "." if events
                              else "Nothing more in the calendar today.")
    today = sources.now().date()
    done = [minutes for day, minutes in passes if day == today]
    if done:
        result["training"] = f"Your owner just trained for {sum(done)} minutes today."
    elif mood_is_known(state):
        total = round(pet.week_minutes(state, pet.monday(today), trained))
        result["training"] = f"Your owner has trained {total} of {pet.GOAL} minutes this week."
    summary = training.summary(config)
    form = summary.get("form")
    if form:
        advice = TRAINED_TODAY if done and form["key"] == "grey" else ADVICE[form["key"]]
        result["form"] = (f"Fitness {round(form['fitness'])}, fatigue {round(form['fatigue'])}, "
                          f"form {form['label']} ({form['zone']}). {advice[0]}")
    price = sources.price(config)
    if "error" not in price:
        result["price"] = f"The best charging price today is {price['kr']:.2f} kronor."
    return result


def mood_is_known(state):
    return pet.mood(state) in ("happy", "sour")


def tidy(text, example=""):
    """Första meningen, om den duger. Annars None."""
    line = text.strip().split("\n")[0].strip().strip('"“” ')
    match = re.match(r".+?[.!?](?=\s|$)", line)
    line = match.group(0) if match else ""
    line = re.sub(r"[^\x20-\x7e’åäöÅÄÖé]", "", line).strip()
    words = line.split()
    if not 2 <= len(words) <= 16 or len(line) > 80:
        return None
    if example and line.lower().startswith(example.lower()[:12]):
        return None
    return line


def spare(mood, topic, day, fact="", who="hermes"):
    if topic == "form":  # rådet följer zonen, oavsett humör
        choices = next(lines for advice, lines in [*ADVICE.values(), TRAINED_TODAY]
                       if fact.endswith(advice))
    else:
        choices = SPARE["sour" if mood == "sour" else "happy"][topic]
    return own(random.Random(f"{day}{topic}{mood}").choice(choices), who)


def saved(today):
    data = store.read_json(store.DATA / FILE) or {}
    return data if data.get("date") == str(today) else {"date": str(today), "lines": {}, "run": 0}


def line(state):
    """Meningen som visas nu. Dagens meningar turas om."""
    if not mood_is_known(state):
        return ""
    now = sources.now()
    lines = saved(now.date())["lines"]
    topic = TOPICS[(now.toordinal() * 24 + now.hour) // ROTATE_HOURS % len(TOPICS)]
    entry = lines.get(topic)
    if topic == "form" and not entry:  # ingen form känd (än)
        topic, entry = "training", lines.get("training")
    if entry and entry["mood"] == pet.mood(state) and entry.get("figure", "hermes") == pet.who(state):
        return entry["text"]
    return spare(pet.mood(state), topic, now.date(), who=pet.who(state))


def installed():
    return (LLM / "llama").is_file() and (LLM / "model.gguf").is_file()


def ask_model(prompts):
    """Startar llama, ställer frågorna och stänger av. Ger {ämne: svar}."""
    url = f"http://127.0.0.1:{PORT}"
    server = subprocess.Popen(
        [str(LLM / "llama"), "serve", "-m", str(LLM / "model.gguf"), "--host", "127.0.0.1",
         "--port", str(PORT), "-c", "1024", "-t", "4"],
        stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
        env={**os.environ, "HOME": str(store.DATA)})
    try:
        deadline = time.time() + 120
        while True:
            if server.poll() is not None or time.time() > deadline:
                raise RuntimeError("llama startade inte")
            try:
                if requests.get(url + "/health", timeout=2).ok:
                    break
            except requests.RequestException:
                pass
            time.sleep(1)
        answers = {}
        for topic, (system, question) in prompts.items():
            response = requests.post(url + "/v1/chat/completions", timeout=120, json={
                "max_tokens": 40, "temperature": 0.7,
                "messages": [{"role": "system", "content": system},
                             {"role": "user", "content": question}]})
            response.raise_for_status()
            answers[topic] = response.json()["choices"][0]["message"]["content"]
        return answers
    finally:
        server.terminate()
        try:
            server.wait(timeout=20)
        except subprocess.TimeoutExpired:
            server.kill()
            server.wait()


def refresh(config):
    """Skriver nya meningar för det som ändrats sedan sist."""
    state, trained, passes = pet.current(config)
    if state is None or not mood_is_known(state):
        return
    now = sources.now()
    data = saved(now.date())
    mood = pet.mood(state)
    who = pet.who(state)
    new = {}
    for topic, fact in facts(config, state, trained, passes).items():
        # siffror som ändras hela tiden ska inte starta modellen: bara himlen respektive rådet
        stable = (fact.rsplit(",", 1)[0] if topic == "weather" else
                  fact.split("). ", 1)[-1] if topic == "form" else fact)
        key = hashlib.sha256(f"{mood}|{who}|{stable}".encode()).hexdigest()
        if data["lines"].get(topic, {}).get("key") != key:
            new[topic] = (key, fact)
    if not new or time.time() - data["run"] < MIN_GAP:
        return
    answers = {}
    if installed():
        data["run"] = time.time()
        temper = "grumpy, hungry" if mood == "sour" else "cheerful"
        kind = (f"Hermes, a tiny {temper} pet" if who == "hermes"
                else f"a tiny {temper} pet, {DESCRIPTIONS[who]}")
        prompts = {topic: (f"You are {kind}. You say one short sentence, "
                           f"at most 12 words. Example: {example(topic, who)}",
                           f"{fact} What do you say?") for topic, (_, fact) in new.items()}
        try:
            answers = ask_model(prompts)
        except (OSError, RuntimeError, requests.RequestException, KeyError, ValueError):
            store.write_json(store.DATA / FILE, data)
            raise
    for topic, (key, fact) in new.items():
        text = tidy(answers.get(topic, ""), example(topic, who))
        data["lines"][topic] = {"key": key, "mood": mood, "figure": who, "model": bool(text),
                                "text": text or spare(mood, topic, now.date(), fact, who)}
    if not installed():
        for entry in data["lines"].values():
            entry["key"] = ""  # så att modellen får skriva om när den väl är på plats
    store.write_json(store.DATA / FILE, data)
