"""What GP++ does for the program in front: it shows its name, has a round menu with
what people do there most, a list of all its buttons and one of saved prompts, and
answers when the program asks for permission."""

from __future__ import annotations

import itertools
import threading
import time
from typing import NamedTuple

from . import text as T
from .apps import ICONS, Own, Watcher
from .control import CAREFUL
from .drive import Rules
from .eyes import Eyes, called, find, mark_of
from .menu import Point, Ring, Rows
from .send import GetForegroundWindow, area_of, cursor
from .uia import LINK, Button

NAME_LENGTH = 28   # letters of a name that somebody has spoken
AGAIN, TRIES = 0.6, 10   # seconds between two looks at a page that is still loading, and how often
TOO_LATE = 1.5     # seconds after which an Enter would only surprise
GOALS = {"menu": (2, 7), "prompts": (1,)}  # what has to be chosen on the practice page, one time after the other


class Entry(NamedTuple):
    """One of the eight in the round menu."""

    id: str
    name: str
    about: str
    icon: str
    there: bool = True   # it can be used now
    own: bool = False    # the person put it there


class Row(NamedTuple):
    """One line of a list."""

    name: str
    note: str = ""       # smaller, on the right
    slot: int | None = None  # its place in the round menu, if the person has put it there
    there: bool = True
    thing: object = None # what it stands for
    box: tuple | None = None  # where that is on the screen

    @property
    def own(self):
        return self.slot is not None


class Front:
    def __init__(self, app, eyes=None, front=GetForegroundWindow, area=area_of, mouse=cursor,
                 later=lambda seconds, work: threading.Timer(seconds, work).start()):
        """app: the App, for its bar, its keys and its settings. front() is the window in
        front, area(window) its inside in pixels and how much larger than usual everything
        is there, mouse() the place of the mouse."""
        self.app, self.front, self.area, self.mouse, self.later = app, front, area, mouse, later

        def tell(*what):
            app.told.emit(("front", *what))
        self.watcher = Watcher(front, tell=tell)
        self.eyes = eyes or Eyes(tell, click=self._click)
        self.own = Own(app.store.path.parent)
        self.here = None
        self.trail = []        # what is open, after what it was opened from: Esc goes back
        self.entries = ()      # of the round menu that is open
        self.rows = ()         # of the list that is open
        self.buttons = None    # of the program in front, as soon as they have been read for the menu
        self.reading = False   # that has been asked for
        self.tries = 0         # how often a page was still loading then
        self.waiting = None    # an entry that was chosen before that
        self.mark = None       # a button on its way into the round menu, or to its name
        self.start_at = None   # the name in the list to begin with
        self.goal = -1         # on the practice page: what has to be chosen
        self.question = None   # what the program in front asks
        self.offered = None    # since when Enter can say yes to it
        self.finger = False    # Enter is held
        self.tickets, self.numbers = {}, itertools.count()  # presses of Enter that wait for a look at the screen

    def start(self):
        self.watcher.start()
        self.eyes.start()

    def stop(self):
        self.watcher.stop()
        self.eyes.stop()

    def now(self):
        """What is in front in this very moment."""
        return self.watcher.now(self.front())

    def _click(self, window, x, y):
        return self.front() == window and self.app.sender.click(x, y)

    def refresh(self):
        """Gives the threads their orders for the program in front."""
        if self.here is None:
            return
        window, _, profile = self.here
        on, practising = self.app.driver.status == "on", self.app.page == "practice"
        asks = any(profile.approve) and not practising
        if not on:
            self.question = self.offered = None
        self.eyes.watch(window if asks and on else 0, profile.approve)
        self.app.driver.rules = Rules(self.app.driver.window if practising else window,
                                      CAREFUL if asks or profile.enter or practising and self.offered else {}, self.offered)
        self.app.overlay.ask(*(("", "") if not self.offered else T.PRACTICE_ASK if practising else (b.name for b in self.question)))

    def renamed(self):
        """The person has chosen another language."""
        if self.here:
            self.told("here", self.here)

    def told(self, kind, *more):
        """News from the threads that look at other programs."""
        if kind == "here":
            before, self.here = self.here, more[0]
            if before is None or before.window != self.here.window or before.profile != self.here.profile:
                self.question = self.offered = None
                self.app.overlay.frame(None)
                if self.trail:  # what is chosen must not land in a window that has just come up
                    self.close()
            name = "GP++" if self.here.window == self.app.driver.window else self.here.name
            self.app.overlay.put(app=name)
            self.app.overlay.jobs(name, self._jobs())
            self.refresh()
        elif kind == "question" and self.here and more[0] == self.here.window:
            self._asks(more[1])
        elif kind == "ignored" and self.here and more[0] == self.here.window:
            self.app.overlay.frame(more[1].box)
            self.app.overlay.say("warn", T.STILL_ASKS.format(name=more[1].name), 5.0)
        elif kind == "checked":
            self._checked(*more)
        elif kind == "buttons" and self.here and more[0] == self.here.window and (self.trail or self.waiting):
            if more[1] and self.tries < TRIES and all("CaptionButton" in b.sort for b in more[1]):
                self.tries += 1  # the page inside the window is not there yet
                self.later(AGAIN, lambda: self.eyes.read(more[0]))
                return
            self.buttons, self.reading = more[1], False
            if self.waiting:
                self._press(self.waiting)
            elif self.trail and self.trail[-1] in ("ring", "buttons"):
                getattr(self, "_show_" + self.trail[-1])()
        elif kind == "broke":
            self.app.log("looking at the screen:", *more)
        elif kind in ("answered", "pressed"):
            name, done = more
            words = T.NOT_PRESSED if not done else T.ANSWERED if kind == "answered" else "{name}"
            self.app.overlay.say("did" if done else "warn", words.format(name=name), 1.6 if done else 3.5)

    def _jobs(self):
        """What every button does in this program: {layer: {control: words}}."""
        profile = self.here.profile
        special = T.DO_THERE.get(profile.id) or (T.DO_ASKING if any(profile.approve) else {})
        return {1: T.DO[1] | special, 2: T.DO[2]}

    # ---------- the Enter button where a program may ask for permission ----------
    def _asks(self, question):
        """A question is offered only while its buttons are really on the screen."""
        self.question, before = question, self.offered
        self.offered = None if not question or not question.seen else self.offered or time.perf_counter()
        if self.offered and not before:
            self.app.sounds.play("asks")
        if question is None:
            self.app.overlay.frame(None)
        self.refresh()

    def enter(self, phase):
        """phase: down, up, held for half a second, or no when Esc was pressed instead."""
        if self.app.page == "practice":
            if phase in ("up", "held"):
                self.app.practised("hit" if phase == "held" else "tap")
        elif phase == "down":
            self.finger = True
            here = self.here if self.here and self.here.window == self.front() else self.now()
            ticket = next(self.numbers)
            self.tickets[ticket] = here, time.perf_counter()
            self.eyes.check(ticket, here.window, here.profile.approve)
        elif phase == "up":
            self.finger = False
            self.app.overlay.frame(None)
            if self.offered:
                self._only_hold()
        elif self.offered:
            self.app.log("question:", self.here.profile.id, "yes" if phase == "held" else "no")
            self.app.sounds.play("yes" if phase == "held" else "back")
            self.app.overlay.frame(None)
            self.eyes.answer(self.here.window, self.question.yes if phase == "held" else self.question.no)
            self._asks(None)

    def _only_hold(self):
        self.app.sounds.play("wrong")
        self.app.overlay.say("ask", T.ONLY_HOLD.format(name=self.question.yes.name), 3.0)

    def _checked(self, ticket, question, writing):
        """Somebody has looked at the screen after Enter was pressed: now it is clear what that means."""
        here, since = self.tickets.pop(ticket)
        if self.front() != here.window:
            return
        if time.perf_counter() - since > TOO_LATE:
            self.app.overlay.say("warn", T.SLOW_PROGRAM, 3.0)
            return
        if self.here and self.here.window == here.window:
            self._asks(question)
        if question is None:
            keys = here.profile.keys.get(here.profile.enter)
            self.app.sender.shortcut(keys if keys and not writing else "enter")
        elif not question.seen:
            self.app.overlay.say("warn", T.SCROLL_TO_IT, 4.0)
        elif self.finger:
            self.app.overlay.frame(question.yes.box)  # this is what will be pressed
        else:
            self._only_hold()

    # ---------- menus ----------
    def menu(self, what, name="", chosen=None):
        """News from the controller. what: open, ok, pin, back, close, or gone when it has closed the menu itself."""
        if self.app.page == "practice":
            self._practise_menu(what, name, chosen)
        elif what == "open":
            if self.app.driver.control.menu:  # not closed again meanwhile
                self.here, self.trail = self.now(), []
                self.buttons, self.reading, self.waiting, self.tries = None, False, None, 0
                if name == "ring" and (self.here.profile.press or self.own.pins(self.here.key)):
                    self._read()
                self.go(name)
        elif what in ("ok", "pin"):
            do = getattr(self, f"_{what}_{name}", None)
            things = self.entries if name in ("ring", "pc", "place") else self.rows  # may just have become fewer
            if do is None or name != "point" and (chosen is None or chosen >= len(things)) or do(chosen) is False:
                self._listen_again()
        elif what == "back" and len(self.trail) > 1:
            self.back()
        else:
            self.close()

    def go(self, name):
        self.trail.append(name)
        getattr(self, "_show_" + name)()

    def back(self):
        self.trail.pop()
        self.go(self.trail.pop())

    def _read(self):
        if not self.reading:
            self.reading = True
            self.eyes.read(self.here.window)

    def close(self):
        self.trail = []
        self.app.overlay.close_menu()
        self.app.overlay.put(goal=-1)
        self.app.driver.show(None)

    # ---------- the practice page: nothing really happens there ----------
    def practise(self):
        """Called all the time there: gives the page what it can see of the menus, and offers a yes where that is practised."""
        p, menu = self.app.practice, self.app.driver.control.menu
        p.look(bool(menu), bool(menu) and menu.chosen == self.goal)
        asking = p.step == "approve" and p.won is None and self.app.driver.status == "on"
        if asking != bool(self.offered):
            self.offered = time.perf_counter() if asking else None
            self.refresh()

    def leave_practice(self):
        self.offered = None
        self.close()
        self.refresh()

    def _practise_menu(self, what, name, chosen):
        p = self.app.practice
        if what == "open" and (p.step, name) in (("menu", "ring"), ("prompts", "prompts")) and p.won is None:
            self.goal, self.trail = GOALS[p.step][min(p.count, len(GOALS[p.step]) - 1)], [name]
            self.app.overlay.put(goal=self.goal)
            if name == "ring":
                self._ring(name, T.PRACTICE_GROUP, T.PRACTICE_CHOOSE, [self._entry(id_, {}) for id_ in self.watcher.profiles["any"].menu])
            else:
                self._list(name, T.PROMPTS, T.PRACTICE_CHOOSE, [Row(name_, text) for name_, text in T.PRACTICE_PROMPTS], [["face_down", T.WRITE_IT]])
        elif what == "ok" and chosen == self.goal:
            self.close()
            self.app.practised("hit")
        elif what in ("ok", "pin"):
            self._listen_again()
            if what == "ok" and chosen is not None:
                self.app.practised("wrong")
        else:
            self.close()

    def _hand_over(self, menu):
        """The stick and the buttons are for this menu now. The one that a button has just
        opened stays, as the stick may have chosen something in it already."""
        now = self.app.driver.control.menu
        if now and now.name == menu.name and now.answered is None:
            return now
        self.app.driver.show(menu)
        return menu

    def _listen_again(self):
        if self.app.driver.control.menu:
            self.app.driver.control.menu.answered = None

    # ---------- the round menu ----------
    def _entry(self, id_, press):
        words = self.app.speech.catalog
        there = self.buttons is None or id_ not in press or self._find(press[id_]) is not None
        return Entry(id_, words.short(id_), words.about(id_) if there else T.NOT_ON_SCREEN, ICONS[id_], there)

    def _find(self, names):
        """The button of the program that is called so and can be pressed now; the first name comes first."""
        return next((b for name in names for b in self.buttons or () if b.on and b.seen and called(b.name, name)), None)

    def _where(self, mark):
        """What a remembered button is now: a Button, a point (x, y), or None when it is not there."""
        return find(mark, self.buttons or (), *self.area(self.here.window))

    def _press(self, wanted):
        """wanted: names of a button, or one that is remembered."""
        self.waiting = None
        thing = self._where(wanted) if isinstance(wanted, dict) else self._find(wanted)
        if thing:
            self.eyes.press(self.here.window, thing, wanted["name"] if isinstance(wanted, dict) else thing.name)
        else:
            self.app.overlay.say("warn", T.NOT_ON_SCREEN, 3.0)

    def _ring(self, name, title, about, entries, boxes=()):
        self.entries = entries
        keys = [["ls", T.CHOOSE], ["face_down", T.DO_IT], ["face_right", T.BACK if len(self.trail) > 1 else T.CLOSE]]
        if name == "ring" and any(e.own for e in entries):
            keys.insert(2, ["face_left", T.TAKE_OUT])
        self.app.overlay.ring(title, entries, self._hand_over(Ring(name)), about, keys, boxes)

    def _entries(self):
        """The eight of the program in front, and where those that are its buttons are."""
        profile, pins = self.here.profile, self.own.pins(self.here.key)
        entries = [self._entry(id_, profile.press) for id_ in profile.menu]
        found = [self._find(profile.press.get(id_, ())) for id_ in profile.menu]
        for slot, mark in pins.items():
            found[slot] = thing = self._where(mark)
            there = thing is not None or self.buttons is None
            entries[slot] = Entry("own", mark["name"], T.OWN_ABOUT if there else T.NOT_ON_SCREEN, ICONS["own"], there, True)
        return entries, [_box(thing) for thing in found]

    def _show_ring(self):
        self._ring("ring", self.here.name, T.RING_ABOUT, *self._entries())

    def _show_pc(self):
        self._ring("pc", T.PC_MENU, T.RING_ABOUT, [self._entry(id_, {}) for id_ in self.watcher.profiles["pc"].menu])

    def _ok_ring(self, chosen):
        entry = self.entries[chosen]
        if not entry.there:
            return False
        self.app.log("menu:", self.here.profile.id, entry.id)
        if entry.id in ("pc", "all", "prompts"):
            self.go("buttons" if entry.id == "all" else entry.id)
            return None
        wanted = self.own.pins(self.here.key).get(chosen) if entry.own else self.here.profile.press.get(entry.id)
        self.close()
        if wanted and self.buttons is None:
            self.waiting = wanted
        elif wanted:
            self._press(wanted)
        else:
            self.app.speech.carry_out(self.app.speech.catalog.order(entry.id, self.here.profile.keys))
        return None

    _ok_pc = _ok_ring

    def _pin_ring(self, chosen):
        if not self.entries[chosen].own:
            return False
        self._unpin(chosen)
        self._show_ring()
        return False  # it stays open

    def _unpin(self, slot):
        mark = self.own.pins(self.here.key).get(slot)
        if mark:
            self.app.overlay.say("did", T.UNPINNED.format(name=mark["name"]), 2.0)
            self.own.unpin(self.here.key, slot)

    # ---------- lists ----------
    def _list(self, name, title, about, rows, keys, talks=False):
        """Opens a list, or changes what is in it."""
        self.rows = rows
        at = next((i for i, row in enumerate(rows) if row.name == self.start_at), None)
        menu = self._hand_over(Rows(name, len(rows), at or 0, talks))
        menu.count, menu.chosen = len(rows), menu.chosen if at is None else at
        self.start_at = None
        self.app.overlay.rows(title, about, rows, menu, [["ls", T.CHOOSE], *keys, ["face_right", T.BACK if len(self.trail) > 1 else T.CLOSE]])

    def _show_buttons(self):
        """Everything that can be pressed in the program now: first what the person has named, last what belongs to the window."""
        keys = [["face_down", T.PRESS_IT], ["face_left", T.PIN_IT]]
        if self.buttons is None:
            self._read()
            self._list("buttons", self.here.name, T.READING, [], keys)
            return
        pins = {slot: self._where(mark) for slot, mark in self.own.pins(self.here.key).items()}

        def slot(thing):
            return next((s for s, pinned in pins.items() if pinned is not None and pinned == thing), None)
        page = self.here.profile.id == "browser" or self.here.profile.sites  # with hundreds of links, which the mouse reaches better
        named = [(mark, self._where(mark)) for mark in self.own.shown(self.here.key)]
        rows = [Row(mark["name"], T.NAMED_BY_YOU, slot(thing), thing is not None, mark, _box(thing)) for mark, thing in named]
        there = [b for b in self.buttons if b.on and b.seen and not (page and b.kind == LINK) and all(b is not thing for _, thing in named)]
        there.sort(key=lambda b: "CaptionButton" in b.sort)
        rows += [Row(b.name or T.NO_NAME, T.OPENS_MENU if b.opens else "", slot(b), True, b, b.box) for b in there]
        self._list("buttons", self.here.name, T.LIST_ABOUT if there else T.NOTHING_THERE, [*rows, Row(T.SHOW_IT)], keys)

    def _mark(self, row):
        """The button of a line, as it is remembered."""
        return row.thing if isinstance(row.thing, dict) else mark_of(row.thing, *self.area(self.here.window)) | {"name": row.name}

    def _ok_buttons(self, chosen):
        row = self.rows[chosen]
        if row.thing is None:
            self.go("point")
        elif not row.there:
            return False
        else:
            self.close()
            self._press(self._mark(row)) if isinstance(row.thing, dict) else self.eyes.press(self.here.window, row.thing, row.name)

    def _pin_buttons(self, chosen):
        row = self.rows[chosen]
        if row.thing is None or not row.there:
            return False
        if row.own:
            self._unpin(row.slot)
            self._show_buttons()
            return False
        self.mark = self._mark(row)
        self.go("place" if row.name != T.NO_NAME else "names")

    def _show_place(self):
        """The round menu again, now to choose a place in it. The way to the list itself has to stay."""
        entries, _ = self._entries()
        self._ring("place", T.WHERE, T.WHERE_ABOUT.format(name=self.mark["name"]),
                   [e._replace(there=e.id != "all", about=T.KEEP_LIST if e.id == "all" else T.INSTEAD) for e in entries])

    def _ok_place(self, chosen):
        if not self.entries[chosen].there:
            return False
        self.own.pin(self.here.key, chosen, self.mark)
        self.close()
        self.app.overlay.say("did", T.PINNED.format(name=self.mark["name"]), 2.4)

    # ---------- a button that only has a picture ----------
    def _button_at(self, x, y):
        """The smallest button there."""
        return min((b for b in self.buttons or () if b.seen and b.box[0] <= x < b.box[2] and b.box[1] <= y < b.box[3]),
                   key=lambda b: (b.box[2] - b.box[0]) * (b.box[3] - b.box[1]), default=None)

    def _show_point(self):
        menu = self._hand_over(Point("point"))
        self.app.overlay.point(menu, lambda x, y: _box(self._button_at(x, y)))

    def _ok_point(self, _):
        x, y = self.mouse()
        button = self._button_at(x, y)
        self.mark = mark_of(button or (x, y), *self.area(self.here.window))
        if button and button.name:
            self.app.overlay.say("did", T.HAS_NAME.format(name=button.name), 3.0)
            self.start_at = button.name
            self.back()
        else:
            self.trail.pop()
            self.go("names")

    @property
    def listens(self):
        """What is said now is the name of a button."""
        return self.trail[-1:] == ["names"]

    def named(self, words):
        words = " ".join(words.split()).strip(" .,!?")[:NAME_LENGTH]
        self.start_at = words[:1].upper() + words[1:]
        self._show_names(self.start_at)

    def _show_names(self, spoken=""):
        count = sum(mark["name"].startswith(T.BUTTON_NUMBER.format("")) for mark in self.own.shown(self.here.key))
        names = dict.fromkeys(name for name in (spoken, T.BUTTON_NUMBER.format(count + 1), *T.PICTURE_NAMES) if name)
        self._list("names", T.WHAT_NAME, T.NAME_HOW, [Row(name) for name in names], [["face_down", T.TAKE_NAME]], talks=True)

    def _ok_names(self, chosen):
        self.start_at = self.rows[chosen].name
        self.own.show(self.here.key, self.mark | {"name": self.start_at})
        self.back()

    # ---------- saved prompts ----------
    def _show_prompts(self):
        texts = [m for m in self.app.speech.mine.mine if m["kind"] == "text"]
        self._list("prompts", T.PROMPTS, T.PROMPTS_ABOUT if texts else T.NO_PROMPTS,
                   [*(Row(m["say"], " ".join(m["what"].split()), thing=m["what"]) for m in texts), Row(T.NEW_PROMPT)],
                   [["face_down", T.WRITE_IT]])

    def _ok_prompts(self, chosen):
        text = self.rows[chosen].thing
        self.close()
        if text is None:
            self.app.make_prompt()
        else:
            self.app.speech.write([((time.perf_counter(), 0), text)], self.here.window)


def _box(thing):
    """Where a button is; around a place in a program that does not show its buttons."""
    if thing is None or isinstance(thing, Button):
        return thing and thing.box
    x, y = thing
    return x - 20, y - 20, x + 20, y + 20
