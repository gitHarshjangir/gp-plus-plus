"""Looks at the buttons of the program in front, on a thread of its own: which there
are, and whether the program is asking for permission. Presses only what it is told to."""

from __future__ import annotations

import math
import queue
import re
import threading
import time
import types
from typing import NamedTuple

from . import uia
from .focus import writing
from .uia import Button

# Words that programs write behind the name of a button: its shortcut.
KEYS = {"ctrl", "control", "shift", "alt", "option", "cmd", "command", "meta", "win", "enter", "return", "esc", "escape", "tab", "space"}
NEAR = 70    # pixels (at normal size) a button without a name may have moved
SETTLE = 0.6  # seconds a program gets to take an answered question away


class Question(NamedTuple):
    """A program asks for permission; both answers are on its buttons."""

    yes: Button
    no: Button

    @property
    def seen(self):
        return self.yes.seen and self.no.seen


def words_on(name, label):
    """What a button says without its number and its shortcut, if that is the label: "1. Allow once
    Ctrl+Enter" is "Allow once". "Allow once a week" is something else, and gives ""."""
    name = re.sub(r"^\d+[.)]?\s+", "", name)
    if not name.lower().startswith(label.lower()):
        return ""
    rest = re.sub("[\u2318\u2325\u21e7\u2303\u21b5\u23ce\u238b\u21a9]", " ", name[len(label):].lower())
    words = re.findall(r"[^\s+()\[\]\u00b7-]+", rest)
    glued = rest[:1].isalnum()  # "Approved" is not "Approve" with the shortcut D
    return name[:len(label)] if all(w in KEYS or len(w) == 1 and not (glued and n == 0) for n, w in enumerate(words)) else ""


def called(name, label):
    """Is that how the button is called? Numbers do not matter: "Inbox 3"."""
    return _plain(name) == _plain(label) or bool(words_on(name, label))


def question(buttons, yes, no):
    """The question that is open, or None. yes: names for allowing just this once, the narrowest
    first; no: names for refusing. Only both together are a question, close to each other."""
    refusing = [b._replace(name=words) for b in buttons if b.on for label in no if (words := words_on(b.name, label))]
    for label in yes if refusing else ():
        found = []
        for b in buttons:
            if b.on and (words := words_on(b.name, label)):
                other = min(refusing, key=lambda r: abs(r.box[1] - b.box[1]))
                if abs(other.box[1] - b.box[1]) < 4 * (b.box[3] - b.box[1] + other.box[3] - other.box[1]):
                    found.append(Question(b._replace(name=words), other))
        if found:
            return max(found, key=lambda q: (q.seen, q.yes.box[1]))
    return None


# ---------- remembering a button ----------
def place_of(point, area, scale):
    """Where a point is in a window, so that it can be found when the window has another
    size: as far from the nearest edge, or in the middle just as far across."""
    out = []
    for at, start, end in ((point[0], area[0], area[2]), (point[1], area[1], area[3])):
        across = (at - start) / max(1, end - start)
        out += ["start", round((at - start) / scale, 1)] if across < 0.4 else ["end", round((end - at) / scale, 1)] if across > 0.6 \
            else ["across", round(across, 4)]
    return out


def _spot(place, area, scale):
    return tuple(start + value * scale if side == "start" else end - value * scale if side == "end" else start + value * (end - start)
                 for side, value, start, end in ((*place[:2], area[0], area[2]), (*place[2:], area[1], area[3])))


def point_at(place, area, scale):
    """The point again, or None when the window is too small for it."""
    x, y = (round(v) for v in _spot(place, area, scale))
    return (x, y) if area[0] <= x < area[2] and area[1] <= y < area[3] else None


def middle(button):
    left, top, right, bottom = button.box
    return (left + right) // 2, (top + bottom) // 2


def mark_of(thing, area, scale):
    """All that is needed to find a button again; for a program that does not
    show its buttons, thing is only the point (x, y)."""
    if isinstance(thing, Button):
        return {"called": thing.name, "kind": thing.kind, "sort": thing.sort, "place": place_of(middle(thing), area, scale)}
    return {"called": "", "kind": 0, "sort": "", "place": place_of(thing, area, scale)}


def _plain(name):
    """Without numbers, because "Inbox 3" is "Inbox 4" tomorrow."""
    return " ".join(re.sub(r"[\d\W_]+", " ", name.lower()).split()) or name


def find(mark, buttons, area, scale):
    """The Button a mark means, or the point (x, y), or None when it is not there now."""
    if not mark["kind"]:
        return point_at(mark["place"], area, scale)
    x, y = _spot(mark["place"], area, scale)

    def far(b):
        return math.dist(middle(b), (x, y))
    alike = [b for b in buttons if b.kind == mark["kind"] and _plain(b.name) == _plain(mark["called"])
             and (b.name or b.sort == mark["sort"] and far(b) < NEAR * scale)]
    return min(alike, key=far, default=None)


# ---------- the thread ----------
class Eyes:
    def __init__(self, tell, see=None, click=None, every=1.0):
        """click(window, x, y) clicks with the mouse and says whether it could. tell(what, ...)
        is called from the thread:
        buttons WINDOW [Button, ...]       the answer to read()
        question WINDOW QUESTION           a question of the watched window has come, or None: it is gone
        checked TICKET QUESTION WRITING    the answer to check()
        answered NAME DONE                 the answer to answer()
        ignored WINDOW BUTTON              the question is still there although this button was pressed
        pressed NAME DONE                  the answer to press()
        broke WORDS                        something in here did not work as it should
        every: seconds between two looks for a question."""
        self.tell, self.click, self.every = tell, click, every
        self.see = see or types.SimpleNamespace(buttons=uia.buttons, press=uia.press, same=uia.same, writing=writing)
        self.jobs = queue.Queue()
        self.window, self.names = 0, ()   # whose questions to look for
        self.last = None                  # the question that was told
        self.pressed = None               # the button of it that was pressed a moment ago
        self.next = 0.0
        self.thread = None

    def start(self):
        self.thread = threading.Thread(target=self._run, name="eyes", daemon=True)
        self.thread.start()

    def stop(self):
        self.jobs.put(None)

    # ---------- called by the app ----------
    def watch(self, window, names):
        """Looks again and again whether this window asks something; 0 for none."""
        self.jobs.put((self._watch, window, names))

    def read(self, window):
        self.jobs.put((self._read, window))

    def check(self, ticket, window, names):
        """A fresh look: does it ask something right now, and is the cursor in a text box?"""
        self.jobs.put((self._check, ticket, window, names))

    def answer(self, window, button):
        """Presses one of the two answers, if that very button is still there."""
        self.jobs.put((self._answer, window, button))

    def press(self, window, thing, name):
        """thing: a Button, or the point (x, y) of one that the program does not show."""
        self.jobs.put((self._press, window, thing, name))

    # ---------- on the thread ----------
    def _run(self):
        while True:
            try:
                job = self.jobs.get(timeout=max(0.0, self.next - time.perf_counter()) if self.window and any(self.names) else None)
            except queue.Empty:
                self._do(self._look, self.window, self.names)
                continue
            if job is None:
                return
            self._do(*job)

    def _do(self, work, *args):
        """This thread must not end: without it, Enter would never be sent again."""
        try:
            work(*args)
        except Exception as error:
            self.last, self.next = None, time.perf_counter() + self.every
            self.tell("broke", repr(error))

    def _buttons(self, window):
        try:
            return self.see.buttons(window)
        except OSError:  # it hangs, or has just been closed
            return []

    def _look(self, window, names):
        start = time.perf_counter()
        now = question(self._buttons(window), *names) if any(names) else None
        took = time.perf_counter() - start
        self.next = start + took + max(self.every, 10 * took)  # a large page is not slowed down by our looking
        old, self.last = self.last, now
        if (now is None) != (old is None) or now and not (now.seen == old.seen and self.see.same(now.yes, old.yes)):
            self.tell("question", window, now)
        pressed, self.pressed = self.pressed, None
        still = next((b for b in now or () if pressed and self.see.same(b, pressed)), None)
        if still:
            self.tell("ignored", window, still)
        return now

    def _watch(self, window, names):
        if (window, names) != (self.window, self.names):
            self.window, self.names, self.last, self.next = window, names, None, 0.0

    def _read(self, window):
        self.tell("buttons", window, self._buttons(window))

    def _check(self, ticket, window, names):
        found, writes = None, False
        try:
            found, writes = self._look(window, names), self.see.writing()
        finally:
            self.tell("checked", ticket, found, writes)

    def _again(self, window, button):
        """The same button as it is now, if it can be pressed."""
        now = next((b for b in self._buttons(window) if self.see.same(b, button)), None)
        return now if now and now.on and now.seen else None

    def _answer(self, window, button):
        now = self._again(window, button)
        done = bool(now and self.see.press(now))
        self.tell("answered", button.name, done)
        self.last, self.pressed, self.next = None, button if done else None, time.perf_counter() + SETTLE

    def _press(self, window, thing, name):
        """Without the mouse if possible. On a thread of its own, as a program may only
        answer when the window that the button opens has been closed again."""
        now = self._again(window, thing) if isinstance(thing, Button) else None

        def work():
            if now:
                done = not now.opens and self.see.press(now) or self.click(window, *middle(now))
            else:
                done = not isinstance(thing, Button) and self.click(window, *thing)
            self.tell("pressed", name, bool(done))
        threading.Thread(target=work, name="press", daemon=True).start()
