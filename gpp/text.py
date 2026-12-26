"""Every word GP++ shows, in the language the person chose.

A language is one file in assets/languages: the name it gives itself, the words of the
interface, and the spoken commands. text.TAGLINE is the TAGLINE of the chosen one. What
is here besides only knows how sentences are put together."""

from __future__ import annotations

import json
import re
from pathlib import Path

DEFAULT = "english"  # until somebody chooses another one

# What may be printed on a button; that is the same everywhere.
PRINTED = {
    "l3": ["L3", "LS"], "r3": ["R3", "RS"], "analog": ["ANALOG", "MODE"],
    "face_up": ["1", "Y", "△"], "face_right": ["2", "B", "○"], "face_down": ["3", "A", "✕"], "face_left": ["4", "X", "□"],
    "dpad_up": ["▲"], "dpad_right": ["▶"], "dpad_down": ["▼"], "dpad_left": ["◀"],
    "l1": ["L1", "LB"], "r1": ["R1", "RB"], "l2": ["L2", "LT"], "r2": ["R2", "RT"],
    "mid_left": ["SELECT", "BACK", "SHARE"], "mid_right": ["START", "MENU", "OPTIONS"],
}


def _read(file):
    data = json.loads(file.read_text(encoding="utf-8"))
    data["words"]["DO"] = {int(layer): jobs for layer, jobs in data["words"]["DO"].items()}
    return data


LANGUAGES = {file.stem: _read(file) for file in sorted((Path(__file__).resolve().parent / "assets" / "languages").glob("*.json"))}
chosen = DEFAULT


def use(language):
    """Everything is said in this language from now on."""
    global chosen
    chosen = language if language in LANGUAGES else DEFAULT


def __getattr__(name):
    try:
        return LANGUAGES[chosen]["words"][name]
    except KeyError:
        raise AttributeError(f"no language has the words {name}") from None


def _w(name):
    return LANGUAGES[chosen]["words"][name]


def _small(words):
    """Goes on in the middle of a sentence; names like L3 stay as they are."""
    return words if words[1:2].isdigit() else words[:1].lower() + words[1:]


# ---------- the pages ----------
def missing_title(count):
    one, many = _w("MISSING_TITLE")
    return one if count == 1 else many.format(count=count)


def done(count, skipped):
    title, words, more = _w("DONE")
    return title, words.format(count=count) + (more.format(skipped=skipped) if skipped else "")


def overview(count, total, names):
    if not names:
        return _w("OVERVIEW_ALL").format(total=total)
    few = ", ".join(names[:4])
    return _w("OVERVIEW").format(count=count, total=total, names=_w("OVERVIEW_MORE").format(names=few) if len(names) > 4 else few)


def light_then(step):
    return _w("LIGHT_THEN").format(step=_small(_w("STEPS")[step][0]))


def learnt(step):
    return _w("LEARNT").format(name=_w("NAMES")[step])


def test_saw(step):
    return _w("TEST_SAW").format(name=_w("NAMES")[step])


# ---------- what went wrong ----------
def problem(step, why):
    """why: what kind of mistake it was, and for some the control that was used instead."""
    kind, other = (*why, "")[:2]
    words, names, sides = _w("PROBLEMS"), _w("NAMES"), _w("SIDES")
    said = words.get(kind, words["button"]).format(
        way=_w("WAY").get(step[-1], ""), name=_small(names[step]), other=_small(names.get(other, "")),
        moved=sides.get(other[:1], ""), wanted=sides["r" if other[:1] == "l" else "l"])
    return re.sub(r"(^|[.?!] )(\w)", lambda start: start[0].upper(), said)


def nothing_happens(step):
    return _w("NOTHING_HAPPENS")["stick" if step[-1] in "xy" else "press" if step in ("l3", "r3") else "other"]


def practice_problem(step, what):
    things = _w("THINGS")
    return _w("PRACTICE_PROBLEMS")[what].format(thing=things.get(step, things["other"]))
