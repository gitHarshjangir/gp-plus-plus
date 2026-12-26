"""What happens with what was said: it is written where the cursor is, done as a
command, or only shown, depending on the page that is open."""

from __future__ import annotations

import threading
import time

from . import text as T
from .commands import SITES, Catalog, Mine, understand
from .doer import do
from .focus import can_write
from .programs import installed
from .send import GetForegroundWindow, last_input, now_ms, out_of_reach
from .typist import Typist
from .voice import Voice


class Speech:
    def __init__(self, app, voice=None):
        """app: the App, for its bar, its keys, its log and the page that is open."""
        self.app = app
        self.mine = Mine(app.store.path.parent)
        self.catalog = Catalog(self.mine)
        self.voice = voice or Voice(lambda *what: app.told.emit(("voice", *what)))
        self.phrases = {}
        self.scanned = False
        self.what, self.front = "write", 0
        self.typist = Typist(app.sender, GetForegroundWindow, can_write, self.disturbed,
                             lambda *what: app.told.emit(("voice", *what)))
        self.touched = 0.0        # when a real key or mouse was used last
        self.waiting = []         # written nowhere, because the window had changed
        self.showing = None       # the session whose words a page shows
        self.unclear = None       # a command the careful listener hears again
        self.heard = ("", "", "") # for the pages: state, text, what it means
        self.good = False
        self.typing, self.shown_parts = [], {}
        self.voice.careful = app.settings["careful"]
        self.tab = 0
        self.draft = {"say": "", "kind": "text", "what": ""}

    @property
    def there(self):
        return self.voice.ear.there

    # ---------- has anybody else typed? ----------
    def watch(self, now):
        """Called all the time: notices a real keyboard or mouse. Input of ours
        carries the time we sent it."""
        behind = (last_input() - self.app.sender.sent_at) & 0xFFFFFFFF
        if 40 < behind < 0x80000000:
            self.touched = now - ((now_ms() - last_input()) & 0xFFFFFFFF) / 1000

    def disturbed(self, since):
        return max(self.touched, self.app.driver.control.acted) > since

    # ---------- getting ready ----------
    def scan(self):
        """Looks once which programs there are; that takes a second or two."""
        if not self.scanned:
            self.scanned = True
            self.refresh()

            def look():
                try:
                    found = installed()
                except OSError as error:
                    self.app.log("programs could not be listed:", error)
                    return
                self.app.told.emit(("voice", "programs", found))
            threading.Thread(target=look, name="programs", daemon=True).start()

    def refresh(self):
        self.phrases = self.catalog.phrases()
        self.voice.learn(self.phrases)

    # ---------- the button ----------
    def talk(self, what, phase):
        o = self.app.overlay
        if phase == "down":
            self.what = what
            self.heard, self.good = ("", "", ""), False
            self.voice.press(what)
        elif phase == "switch":
            self.what = what
            self.voice.switch(what)
            if self.voice.state == "listening":
                o.listen("listening", T.TALK[what])
        elif phase == "up":
            self.front = GetForegroundWindow()
            self.voice.release()
        else:
            self.voice.cancel()
            o.listen("")
            if phase == "tap" and self.app.front.listens:
                o.say("warn", T.NAME_HOW, 3.0)
            elif phase == "tap" and what == "write":
                self.take_back()
            elif phase == "tap":
                o.say("did", T.SAY_LIKE.format(*T.EXAMPLES), 3.5)

    def take_back(self):
        """A tap: removes what was written last, or writes what had no place."""
        if self.waiting:
            parts, self.waiting = self.waiting, []
            self.write(parts, GetForegroundWindow())
        else:
            self.typist.take_back(lambda: self.app.told.emit(("voice", "nothing")))

    # ---------- news from the voice ----------
    def told(self, kind, *more):
        o, page = self.app.overlay, self.app.page
        if kind == "state":
            state = more[0]
            words = {"opening": T.MIC_OPENS, "listening": T.TALK[self.what], "thinking": T.THINKING}.get(state, "")
            if state in ("opening", "thinking"):  # not while it listens: it would hear itself
                self.app.sounds.play("mic" if state == "opening" else "heard")
            o.listen("" if state == "idle" else state, words)
            self.heard = ("" if state == "idle" else state, *self.heard[1:])
        elif kind == "partial":
            o.listen(self.voice.state if self.voice.state != "idle" else "", self.catalog.tidy(more[0]))
            self.heard = (self.heard[0], self.catalog.tidy(more[0]), "")
        elif kind == "written":
            session, seconds = more
            parts = [((id(session), n), self.catalog.tidy(t)) for n, t in enumerate(self.voice.take(session)) if t]
            self.app.log(f"voice: {sum(len(t.split()) for _, t in parts)} words, ready after {seconds:.1f} s")  # never the words
            self.written(session, parts, page)
        elif kind == "better":
            session, number, text = more
            self.app.log("voice: a sentence was corrected")
            if session is self.showing:
                self.shown_parts[(id(session), number)] = self.catalog.tidy(text)
                self.heard = (self.heard[0], " ".join(self.shown_parts.values()), self.heard[2])
            else:
                self.waiting = [(key, self.catalog.tidy(text) if key == (id(session), number) else t) for key, t in self.waiting]
                self.typist.better((id(session), number), self.catalog.tidy(text))
        elif kind == "ordered":
            self.ordered(*more, page)
        elif kind == "again":
            self.heard_again(*more, page)
        elif kind == "problem":
            self.app.log("voice problem:", *more)
            if more[0] == "careful":  # the quick listener goes on alone
                return
            words = T.MIC_PROBLEMS[more[0]]
            self.app.sounds.play("wrong")
            o.listen("")
            o.say("warn" if more[0] == "silent" else "bad", words, 4.0)
            self.heard, self.good = ("", "", words), False
        elif kind == "programs":
            self.catalog.programs = self.app.front.watcher.programs = more[0]
            self.app.log(len(more[0]), "programs can be opened by voice")
            self.refresh()
        elif kind == "done":   # from the typist: the text; from a command: did it work, and words
            ok, words = more if len(more) == 2 else (True, more[0])
            o.say("did" if ok else "warn", words, 2.2 if ok else 4.5)
            if len(more) == 2:
                self.app.sounds.play("release" if ok else "wrong")
        elif kind == "noplace":
            self.waiting = self.typing
            o.say("warn", T.NO_PLACE, 4.5)
        elif kind == "removed":
            o.say("did", T.REMOVED, 1.6)
        elif kind == "nothing":
            o.say("did", T.NOTHING_TO_REMOVE, 2.4)

    def written(self, session, parts, page):
        self.showing = None
        if not parts:
            self.told("problem", "silent")
        elif self.app.front.listens:
            self.app.front.named(" ".join(t for _, t in parts))
        elif page in ("voice", "practice"):
            self.showing, self.shown_parts = session, dict(parts)
            self.heard, self.good = ("", " ".join(t for _, t in parts), ""), True
            self.app.spoken(True)
        else:
            self.write(parts, self.front)

    def write(self, parts, window):
        """parts: [(key, sentence)]"""
        o = self.app.overlay
        if out_of_reach(window):
            o.say("warn", T.ADMIN, 5.0)
        elif window != GetForegroundWindow():  # it must not land somewhere else
            self.waiting = parts
            o.say("warn", T.MOVED, 6.0)
        else:
            self.typing = parts
            self.typist.write(parts, window)

    def ordered(self, heard, fits, seconds, session, page):
        self.showing = None
        order, sure, closest = understand(heard.text, fits, self.phrases, self.catalog)
        self.note(order, sure, seconds, fits)
        # Free words, as in a search, and anything unclear go to the careful listener.
        if (order is None or order.kind == "search") and self.voice.recheck(session):
            self.unclear = order, heard, fits, closest
            self.app.overlay.listen("thinking", T.AGAIN)
            self.heard = ("thinking", heard.text, "")
            return
        self.decide(order, heard.text, closest, page)

    def heard_again(self, text, seconds, page):
        first, heard, fits, closest = self.unclear or (None, None, [], "")
        self.unclear = None
        if heard is None:
            return
        order, sure, closest2 = understand(text, fits, self.phrases, self.catalog) if text else (None, 0.0, "")
        self.note(order or first, sure, seconds, [])
        if self.voice.state == "idle":
            self.app.overlay.listen("")
        self.decide(order or first, text or heard.text, closest2 or closest, page)

    def note(self, order, sure, seconds, fits):
        name = "none" if order is None else order.id.split(":")[0] if order.id.startswith(("mine", "search")) else order.id
        self.app.log(f"command: {name}, sure {sure:.2f}, ready after {seconds:.1f} s |",
                     *(f"{f.total:.0f}/{f.each:.1f}" for f in fits[:3]))

    def decide(self, order, heard, closest, page):
        words = T.MAYBE.format(phrase=closest) if closest else T.NOT_UNDERSTOOD.format(heard=heard)
        if page in ("voice", "practice", "make"):
            self.heard = ("", heard, T.WOULD.format(what=self.meant(order)) if order else words)
            self.good = order is not None
            self.app.spoken(self.good)
            if page == "make":  # that page has no place for it
                self.app.overlay.say("did" if self.good else "warn", self.heard[2], 3.0)
        elif order is None:
            self.app.overlay.say("warn", words, 3.5)
            self.app.sounds.play("wrong")
        elif GetForegroundWindow() == self.app.driver.window and order.kind not in ("open", "site", "search", "close") \
                and not order.id.startswith(("volume", "media", "gpp", "window.last", "window.desktop", "window.all", "pc.")):
            self.app.overlay.say("warn", T.NOT_HERE, 3.2)
        else:
            self.carry_out(order)

    @staticmethod
    def meant(order):
        """In words, for the pages that only show it."""
        look = {"open": T.WILL_OPEN, "site": T.WILL_OPEN, "close": T.WILL_CLOSE, "search": T.WILL_SEARCH}.get(order.kind, "{}")
        return look.format(order.title)

    def carry_out(self, order):
        """On a thread of its own: starting a program can take a moment."""
        self.app.driver.control.acted = time.perf_counter()  # what was written before is not corrected any more
        if order.kind == "text":
            self.write([((id(order), 0), order.what)], GetForegroundWindow())
            return

        def work():
            try:
                ok, words = do(order, self.app.sender, self.catalog.programs, lambda id_: self.app.told.emit((id_[4:],)),
                               self.app.front.now())
            except OSError as error:
                self.app.log("command failed:", order.id.split(":")[0], error)
                ok, words = False, T.FAILED.format(what=order.title)
            self.app.told.emit(("voice", "done", ok, words))
        self.app.overlay.say("did", order.title, 2.0)
        threading.Thread(target=work, name="command", daemon=True).start()

    # ---------- the page with all commands ----------
    @property
    def tabs(self):
        return [T.APPS_TAB[0]] + [g["title"] for g in self.catalog.words["groups"]] + [T.MINE_TAB[0]]

    def rows(self):
        """[id, what to say, what it does, is it on, is it the person's own] for the open tab."""
        words, off = self.catalog.words, self.mine.off
        if self.tab == 0:
            return [[f"open:{name}", words["open"][0].format(name), T.WEBSITE if isinstance(thing, str) else T.PROGRAM,
                     f"open:{name}" not in off, False]
                    for name, thing in sorted(self.catalog.open_names().items(), key=self._order)]
        if self.tab <= len(words["groups"]):
            return [[id_, say[0], title, id_ not in off, False] for id_, title, say in words["groups"][self.tab - 1]["commands"]]
        return [["mine:" + m["say"], m["say"], T.MINE_KINDS[m["kind"]].format(" ".join(m["what"].split())), True, True]
                for m in self.mine.mine]

    def _order(self, item):
        """Programs first, and of those the ones people talk about."""
        name, thing = item
        return isinstance(thing, str), name not in self.catalog.words["names"] and name not in SITES, name.lower()

    def switch_careful(self):
        self.voice.careful = not self.voice.careful
        self.app.keep("careful", self.voice.careful)
        self.voice.prepare()

    def about(self):
        groups = self.catalog.words["groups"]
        return T.APPS_TAB[1] if self.tab == 0 else T.MINE_TAB[1] if self.tab > len(groups) else groups[self.tab - 1]["about"]

    def change(self, id_):
        """A tick was set or taken away, or an own command removed. True when it can be said now."""
        if id_.startswith("mine:"):
            self.mine.remove(id_[5:])
        else:
            self.mine.switch(id_)
        self.refresh()
        return not id_.startswith("mine:") and id_ not in self.mine.off

    # ---------- making one ----------
    def meaning(self):
        """(can it be saved, a hint) for the draft."""
        d = self.draft
        say, what = d["say"].strip(), d["what"].strip()
        if not say:
            return False, T.DRAFT_SAY
        if len(say.split()) < 2:
            return False, T.DRAFT_SHORT
        if not what:
            return False, T.DRAFT_WHAT[d["kind"]]
        if d["kind"] == "open":
            name = self.catalog.closest(what)
            return (True, T.DRAFT_OPENS.format(name=name)) if name else (False, T.DRAFT_NO_PROGRAM.format(name=what))
        if d["kind"] == "site":
            address = self.address(what)
            return ("." in address, T.DRAFT_OPENS.format(name=address) if "." in address else T.DRAFT_WHAT["site"])
        return True, T.DRAFT_TEXT

    @staticmethod
    def address(words):
        """ "you tube dot com" as an address."""
        return words.lower().replace(" dot ", ".").replace(" slash ", "/").replace(" ", "")

    def save_draft(self):
        ok, _ = self.meaning()
        if not ok:
            return False
        d = self.draft
        what = self.catalog.closest(d["what"]) if d["kind"] == "open" else self.address(d["what"]) if d["kind"] == "site" else d["what"]
        self.mine.add(d["say"], d["kind"], what)
        self.draft = {"say": "", "kind": "text", "what": ""}
        self.tab = len(self.tabs) - 1
        self.refresh()
        return True
