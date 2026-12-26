"""Turns what the hands do on the controller into mouse and keyboard actions.

Pure logic: it is told the state of the controller and the time, and calls
move, wheel, button and key on whatever it is given (send.py for the real PC).

One rule above all: whatever is pressed gets released, also when the pause
button, a lost controller or a closing app comes in between.
"""

from __future__ import annotations

import math
from dataclasses import dataclass

from .menu import Ring, Rows
from .pad import BUTTONS

# layer 1: a button alone, layer 2: with L2 held.
#   mouse   a mouse button, held as long as the finger holds it (so dragging works)
#   hold    a key, held as long as the finger holds it
#   repeat  a key that goes on by itself when held, as on a keyboard
#   keys    a shortcut, pressed once
#   switch  a step in the list of open apps
#   ask     something only the app can do; it is told by name
#   talk    the microphone listens as long as the finger holds it
#   menu    opens the round menu or a list, which then has the stick and the buttons
#   careful nothing is sent; the app looks at the screen first and then decides
LAYOUT = {
    1: {
        "face_down": ("mouse", "mouse_left"), "face_left": ("hold", "enter"), "face_right": ("hold", "esc"),
        "face_up": ("menu", "ring"),
        "dpad_up": ("repeat", "up"), "dpad_right": ("repeat", "right"),
        "dpad_down": ("repeat", "down"), "dpad_left": ("repeat", "left"),
        "l1": ("switch", -1), "r1": ("switch", 1), "r2": ("talk", "write"), "mid_left": ("ask", "keyboard"),
        "l3": ("double", "mouse_left"), "r3": ("mouse", "mouse_middle"),
    },
    2: {
        "face_down": ("mouse", "mouse_right"), "face_left": ("keys", "shift enter"),
        "face_right": ("repeat", "backspace"), "face_up": ("menu", "prompts"),
        "dpad_up": ("keys", "ctrl c"), "dpad_down": ("keys", "ctrl v"),
        "dpad_left": ("keys", "ctrl z"), "dpad_right": ("keys", "ctrl y"),
        "l1": ("keys", "ctrl shift tab"), "r1": ("keys", "ctrl tab"), "r2": ("talk", "command"),
        "mid_left": ("keys", "ctrl a"), "r3": ("keys", "mute"),
    },
}
# Instead of the above in programs that ask for permission, and wherever it is not known
# yet what is in front: some of them take the Enter key for a yes.
CAREFUL = {(1, "face_left"): ("careful",)}
# Shortcuts whose effect is easy to miss are announced on screen.
ANNOUNCED = {"ctrl c", "ctrl v", "ctrl z", "ctrl y", "ctrl a", "mute"}
# What a button means while a menu is open.
ANSWERS = {"face_down": "ok", "face_left": "pin", "face_right": "back", "face_up": "close"}

SPEEDS = {"slow": 0.62, "normal": 1.0, "fast": 1.55}

DEAD = 0.12          # a stick this close to the middle is not being pushed
MOUSE = 1050.0       # pixels a second with the stick all the way out
CURVE = 1.9          # how gentle the start is
BOOST = 2.1          # how much faster it gets when it stays all the way out
BOOST_WAIT, BOOST_TIME = 0.22, 0.6
FINE = 0.27          # with L2
WHEEL = 2400.0       # wheel units a second; one notch of a mouse wheel is 120
WHEEL_STEP = 10      # sent in small pieces, so pages glide
VOLUME = 14.0        # steps a second
REPEAT_WAIT, REPEAT = 0.40, 0.034
SWITCH_WAIT, SWITCH = 0.50, 0.32
SWITCH_STAY = 0.65   # the list of apps closes this long after the last step
SETTLE = 0.15        # or this long after a decision: Windows needs it to follow a step around the end
DOUBLE = 0.02        # between the four parts of a double click; some programs miss it without
PAUSE_HOLD = 1.0     # seconds on the pause button
TAP = 0.5            # shorter than this it was only a tap
TOGETHER = 0.7       # L2 so soon after R2 was meant to come at the same time
APPROVE = 0.5        # seconds on the Enter button to say yes to a question on the screen
NO_ANSWER = 3.0      # a menu closes when the app does not say in time what comes after a choice
ON, OFF = 0.5, 0.35  # a trigger has to come back further than it went, so it cannot tremble


@dataclass
class Held:
    """A button that is down and what has to be undone when it comes up."""

    kind: str
    what: object = None
    next: float = math.inf  # when it repeats
    since: float = 0.0


def curve(x, y):
    """(direction x, direction y, 0..1): a stick reading without its dead middle."""
    size = math.hypot(x, y)
    if size <= DEAD:
        return 0.0, 0.0, 0.0
    return x / size, y / size, min(1.0, (size - DEAD) / (1.0 - DEAD))


class Control:
    def __init__(self, out, say):
        """say(what, ...) is told about things that are shown on screen."""
        self.out, self.say = out, say
        self.speed = 1.0
        self.paused = False
        self.holding = 0.0       # how far the pause button is through its second
        self.layer = 1           # 2 while L2 is held
        self.pointing = False    # the mouse was used after the arrows
        self.now = None
        self.was = None          # control -> is it down; None: start by looking only
        self.held = {}           # control -> Held
        self.keys = []           # everything we have pressed and not released, in order
        self.full_since = None   # since when the mouse stick has been all the way out
        self.scrolling = None    # "x" or "y" while the scroll stick is out
        self.rest = 0.0          # wheel units not sent yet
        self.volume = 0.0
        self.apps_until = None   # when the list of open apps closes
        self.apps_at = 0         # how many steps it is from where it was opened
        self.clicks = []         # what is left of a double click: button, is it down
        self.next_click = 0.0
        self.pause_since = None
        self.acted = 0.0         # when a button last did something, other than talking
        self.menu = None         # what is open and has the stick and the buttons: a menu.Panel
        self.still = False       # the stick has to come to rest before it counts again
        self.special = {}        # (layer, control) -> action: what differs in the program in front
        self.offered = None      # since when a question is shown that Enter can say yes to
        self.approving = 0.0     # how far the Enter button is through its half second

    # ---------- pressing and releasing ----------
    def _key(self, name, down):
        self._set(self.out.key, name, down)

    def _button(self, name, down):
        self._set(self.out.button, name, down)

    def _set(self, send, name, down):
        if down:
            self.keys.append((send, name))
        elif (send, name) in self.keys:
            self.keys.remove((send, name))
        send(name, down)

    def _tap(self, name):
        self._key(name, True)
        self._key(name, False)

    def _shortcut(self, names):
        names = names.split()
        for name in names:
            self._key(name, True)
        for name in reversed(names):
            self._key(name, False)

    def _drop(self):
        """Nothing that a button has pressed or started goes on."""
        for send, name in reversed(self.keys):
            send(name, False)
        self.keys, self.clicks = [], []
        for held in self.held.values():
            if held.kind == "talk":
                self.say("talk", held.what, "cancel")
        self.held = {}

    def let_go(self):
        """Releases everything. What the fingers still hold counts only after it was let go."""
        self._drop()
        if self.menu:
            self.menu = None
            self.say("menu", "gone")
        self.was = self.now = self.apps_until = self.pause_since = self.full_since = self.scrolling = None
        self.rest = self.volume = self.holding = self.approving = 0.0
        self.layer = 1

    # ---------- one look at the controller ----------
    def step(self, state, now, scope="all"):
        """scope: "all" for the whole PC, "practice" for the practice page, "page"
        for pages of GP++ with lists and text fields, and "own" for its other
        pages, whose tiles read the buttons themselves."""
        p = state.pressed
        if self.was is None:
            self.was = {c: p.get(c, 0.0) > OFF for c in BUTTONS}
            self.now = now
            return
        dt, self.now = min(0.03, max(0.0, now - self.now)), now  # after a hiccup, do not jump
        pressed, released = [], []
        for c in BUTTONS:
            down = p.get(c, 0.0) > (OFF if self.was[c] else ON)
            if down != self.was[c]:
                (pressed if down else released).append(c)
                self.was[c] = down

        if self._pause_button(pressed, released, now) or self.paused:
            return
        layer = self.layer = 2 if self.was["l2"] else 1
        if self.menu:
            self._in_menu(state, pressed, released, layer, dt, now)
            return
        talk = self.held.get("r2")
        if "l2" in pressed and talk and talk.what == "write" and now - talk.since < TOGETHER:
            talk.what = "command"
            self.say("talk", "command", "switch")
        for c in released:
            self._release(c, now)
        for c in pressed:
            if not self.menu and self._allowed(c, layer, scope):
                self._press(c, layer, now)
        if self.menu:
            return
        self._repeat(now)
        self._approve(now)
        if self.clicks and now >= self.next_click:
            self._button(*self.clicks.pop(0))
            self.next_click = now + DOUBLE
        if self.apps_until is not None and now >= self.apps_until:
            self._close_apps()
        self._mouse(state.ls, layer, dt, now)
        self._scroll(state.rs, layer, dt)

    def _allowed(self, c, layer, scope):
        if c in ("l2", "mid_right"):
            return False
        if scope == "all":
            return True
        if c == "r2":
            return True
        if scope == "practice":
            return c in ("face_down", "face_up") or layer == 1 and (c in ("face_left", "l3") or c.startswith("dpad"))
        if scope == "page":
            return c not in ("l1", "r1", "r3", "face_up")
        if c.startswith("dpad"):
            self.pointing = False
        return c in ("l1", "r1") or c == "face_down" and self.pointing

    # ---------- buttons ----------
    def _press(self, c, layer, now):
        action = self.special.get((layer, c)) or LAYOUT[layer].get(c)
        if (layer, c) == (1, "face_right") and self.offered is not None:
            action = ("refuse",)
        if action is None:
            return
        kind, *what = action
        what = what[0] if what else None
        if self.apps_until is not None and kind != "switch":  # the list of apps is open
            if c in ("dpad_left", "dpad_right"):
                self._next_app(1 if c == "dpad_right" else -1, now)
            elif c == "face_right":
                # Not with Esc: Alt+Esc is a shortcut of its own that sends the window to the back.
                for _ in range(abs(self.apps_at)):
                    self._shortcut("shift tab" if self.apps_at > 0 else "tab")
                self.apps_at, self.apps_until = 0, now + SETTLE
            elif c == "face_down":
                self.apps_until = min(self.apps_until, now + SETTLE)
            return
        held = Held(kind, what, since=now)
        self.acted = self.acted if kind in ("talk", "menu") else now
        if kind == "mouse":
            self._button(what, True)
        elif kind == "double":
            self.clicks += [(what, down) for down in (True, False, True, False)]
        elif kind == "hold":
            self._key(what, True)
        elif kind == "repeat":
            self._key(what, True)
            held.next = now + REPEAT_WAIT
        elif kind == "keys":
            self._shortcut(what)
            if what in ANNOUNCED:
                self.say("did", c, layer)
        elif kind == "switch":
            self._next_app(what, now)
            held.next = now + SWITCH_WAIT
        elif kind == "ask":
            self.say(what)
        elif kind == "talk":
            self.say("talk", what, "down")
        elif kind == "menu":
            self._drop()
            self.show(Ring(what) if what == "ring" else Rows(what, 0))
            self.say("menu", "open", what)
        elif kind == "careful":
            self.say("enter", "down")
        elif kind == "refuse":
            self.say("enter", "no")
        self.held[c] = held

    def _release(self, c, now):
        held = self.held.pop(c, None)
        if held is None:
            return
        if held.kind == "mouse":
            self._button(held.what, False)
        elif held.kind in ("hold", "repeat"):
            self._key(held.what, False)
        elif held.kind == "talk":
            self.say("talk", held.what, "tap" if now - held.since < TAP else "up")
        elif held.kind == "careful":
            self.say("enter", "up")

    def _repeat(self, now):
        for held in self.held.values():
            if now < held.next:
                continue
            if held.kind == "repeat":
                self._key(held.what, False)
                self._key(held.what, True)
                held.next = max(held.next + REPEAT, now)
            else:
                self._next_app(held.what, now)
                held.next = now + SWITCH

    def _approve(self, now):
        """Yes is only said by holding Enter, and only as long as the question is shown."""
        held, self.approving = self.held.get("face_left"), 0.0
        if held and held.kind == "careful" and self.offered is not None:
            self.approving = min(1.0, max(0.0, now - max(held.since, self.offered)) / APPROVE)
            if self.approving >= 1.0:
                held.kind, self.approving = "used", 0.0
                self.say("enter", "held")

    def _next_app(self, way, now):
        """Windows' own list of apps stays open as long as Alt is held."""
        if self.apps_until is None:
            self._key("alt", True)
            self.apps_at = 0
        self.apps_at += way
        self._shortcut("tab" if way > 0 else "shift tab")
        self.apps_until = now + SWITCH_STAY

    def _close_apps(self):
        self._key("alt", False)
        self.apps_until = None

    def _pause_button(self, pressed, released, now):
        """True when it has just been held long enough to pause or to go on."""
        if "mid_right" in pressed:
            self.pause_since = now
        since = self.pause_since
        if since is not None:
            self.holding = min(1.0, (now - since) / PAUSE_HOLD)
            if self.holding >= 1.0:
                self.paused = not self.paused
                self.let_go()
                self.say("paused" if self.paused else "going")
                return True
        if "mid_right" in released:
            if since is not None and not self.paused and now - since < TAP:
                self.say("hints")
            self.pause_since, self.holding = None, 0.0
        return False

    # ---------- menus ----------
    def show(self, menu):
        """Opens a menu, or goes back to normal with None."""
        self.menu, self.still = menu, True

    def _in_menu(self, state, pressed, released, layer, dt, now):
        """The menu has everything except the pause button. An answer is given only
        once; then the app says what comes next, with show()."""
        menu, stick = self.menu, state.ls
        for c in released:
            self._release(c, now)
        if menu.answered is None:
            if menu.moves:
                self._mouse(stick, layer, dt, now)
                self._scroll(state.rs, layer, dt)
            elif self.still and curve(*stick)[2]:
                stick = (0.0, 0.0)
            else:
                self.still = False
            menu.step(stick, pressed, self.was, now)
            if menu.talks and "r2" in pressed:
                self._press("r2", 1, now)
            answer = next((ANSWERS[c] for c in pressed if c in ANSWERS), None)
            if answer:
                menu.answered = now
                self.say("menu", answer, menu.name, menu.chosen)
        elif now - menu.answered > NO_ANSWER:
            menu.used = -math.inf
        if menu.idle(now):
            self._drop()
            self.show(None)
            self.say("menu", "gone")

    # ---------- sticks ----------
    def _mouse(self, stick, layer, dt, now):
        x, y, push = curve(*stick)
        self.still = self.still and push > 0.0
        if not push or self.still or self.was["l3"] or self.clicks:  # pressing a stick in tilts it, which is not meant
            self.full_since = None
            return
        self.pointing = True
        speed = MOUSE * self.speed * push ** CURVE
        if layer == 2:
            speed *= FINE
            self.full_since = None
        elif push < 0.93:
            self.full_since = None
        else:
            self.full_since = self.full_since or now
            far = (now - self.full_since - BOOST_WAIT) / BOOST_TIME
            speed *= 1.0 + (BOOST - 1.0) * min(1.0, max(0.0, far))
        self.out.move(x * speed * dt, -y * speed * dt)

    def _scroll(self, stick, layer, dt):
        x, y, push = curve(*stick)
        if not push or self.was["r3"]:
            self.scrolling, self.rest, self.volume = None, 0.0, 0.0
            return
        if layer == 2:
            before = self.volume
            self.volume += abs(y) * push ** 1.5 * VOLUME * dt
            if before == 0.0 or int(self.volume) != int(before):
                if abs(y) > 0.5:
                    self._tap("volume_up" if y > 0 else "volume_down")
            return
        if self.scrolling is None:
            self.scrolling = "x" if abs(x) > abs(y) * 1.3 else "y"
        along = x if self.scrolling == "x" else y
        self.rest += along * push ** 1.8 * WHEEL * dt
        if abs(self.rest) >= WHEEL_STEP:
            amount = int(self.rest)
            self.rest -= amount
            self.out.wheel(amount, self.scrolling == "x")
