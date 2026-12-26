"""Lets the controller drive the PC, on a thread of its own, so that the mouse
stays smooth whatever GP++'s window is doing."""

from __future__ import annotations

import threading
import time
from dataclasses import dataclass, field
from typing import NamedTuple

from .control import CAREFUL, DEAD, Control
from .pad import Mode, read
from .send import go_first


NOWHERE = 0.5  # seconds without any window in front before that means something


@dataclass(frozen=True)
class Target:
    """The controller to listen to. id changes when it is plugged in again."""

    guid: str
    id: int
    bindings: dict = field(hash=False)
    dark: tuple | None = None


class Rules(NamedTuple):
    """What is special in one window, and since when a question is offered there."""

    window: int
    actions: dict
    offered: float | None


class Driver:
    """status is one of
    off      nobody asked for it
    held     asked for, but a page of GP++ needs the buttons right now
    gone     the controller is not there
    light    its Analog light is off, so its sticks and arrows would do nonsense
    away     no window can be reached, for example on the lock screen, or a page
             that needs GP++ in front is not
    paused   the person paused it
    on       it drives
    """

    def __init__(self, hub, out, tell, front, out_of_reach):
        """tell(what, ...) is called from the thread. front() is the window in
        front, out_of_reach(window) says whether Windows keeps us out of it."""
        self.hub, self.tell = hub, tell
        self.front, self.out_of_reach = front, out_of_reach
        self.control = Control(out, tell)
        self.mode = "off"        # off, on, or practice and page: only inside GP++'s own window
        self.hold = False        # a page of GP++ needs the buttons
        self.target = None
        self.window = 0          # GP++'s own window
        self.rules = None        # of the program that was recognised last; None: nobody looks at programs
        self.status = "off"
        self.light, self.light_of = Mode(), None
        self.looked, self.scope, self.where = 0.0, "all", None
        self.nowhere = None      # since when there has been no window in front
        self.moved = 0.0         # when anything on the controller was last used
        self.stopping = False
        self.error = None
        self.lock = threading.Lock()  # one turn at a time, also when someone stops us from outside
        self.thread = None

    # ---------- called by the app ----------
    def start(self):
        self.thread = threading.Thread(target=self._run, name="drive", daemon=True)
        self.thread.start()

    def choose(self, mode):
        with self.lock:
            if mode != self.mode:
                self.control.let_go()
                self.control.paused = False
                self.mode, self.where = mode, None

    def show(self, menu):
        """Opens a menu.Panel for the stick and the buttons, or closes it with None."""
        with self.lock:
            self.control.show(menu)

    def stop(self):
        """Ends the thread; nothing stays pressed."""
        self.stopping = True
        if self.thread and self.thread is not threading.current_thread():
            self.thread.join(1.0)
        self.control.let_go()

    # ---------- the thread ----------
    def _run(self):
        go_first()
        try:
            while not self.stopping:
                with self.lock:
                    pause = self.turn(time.perf_counter())
                time.sleep(pause)
        except Exception as error:  # never leave a key or a mouse button down
            self.error = error
            self.tell("failed", repr(error))
        finally:
            self.control.let_go()

    def turn(self, now):
        """One look at the controller; returns how long to sleep after it."""
        target = self.target
        if self.mode == "off" or target is None:
            return self._rest("off", 0.03)
        if self.hold:
            return self._rest("held", 0.03)
        raw = self.hub.look(target.guid, target.id)
        if raw is None or not raw.seen:
            return self._rest("gone", 0.03)
        if self.light_of != (target.guid, target.id):
            self.light, self.light_of = Mode(target.dark), (target.guid, target.id)
        if self.light.feed(raw, target.bindings):
            return self._rest("light", 0.01)
        if now - self.looked > 0.05:
            self.looked = now
            self._look_around(now)
        if not self.where or self.mode in ("practice", "page") and self.where != self.window:
            return self._rest("away", 0.05)

        self._apply_rules()
        state = read(target.bindings, raw)
        self.control.step(state, now, self.scope)
        self._be("paused" if self.control.paused else "on")
        if any(v > 0.3 for v in state.pressed.values()) or max(map(abs, state.ls + state.rs)) > DEAD:
            self.moved = now
        return 0.004 if now - self.moved < 2.0 else 0.012

    def _look_around(self, now):
        window = self.front()
        if window:
            self.nowhere = None
        elif self.where:  # while one window gives way to another there is none for a moment
            self.nowhere = self.nowhere or now
            if now - self.nowhere < NOWHERE:
                return
        if window != self.where:
            self.where = window
            if window and window != self.window and self.mode == "on" and self.out_of_reach(window):
                self.tell("admin")
        self.scope = self.mode if self.mode != "on" else "own" if window == self.window else "all"

    def _apply_rules(self):
        rules, control = self.rules, self.control
        if rules and rules.window == self.where:
            control.special, control.offered = rules.actions, rules.offered
        else:  # the rules of another window do not count here, and a new one is not known yet
            control.special, control.offered = CAREFUL if rules and self.where != self.window else {}, None

    def _rest(self, status, pause):
        if self.status in ("on", "paused"):
            self.control.let_go()
        self._be(status)
        return pause

    def _be(self, status):
        if status != self.status:
            self.status = status
            self.tell("status", status)
