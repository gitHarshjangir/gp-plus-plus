"""Controller input: raw readings, learning which button is which, saved mapping.

Nothing in this file needs a real controller or a window; hid.py reads those.
"""

from __future__ import annotations

import json
import math
import os
import re
from dataclasses import dataclass, field
from pathlib import Path

# What the setup asks for, in this order. The sticks come first because a cheap
# USB pad only has them while its Analog light is on; that way a dark light is
# noticed at the very first step.
GROUPS = [
    ("ls", ["ls_x", "ls_y", "l3"]),
    ("rs", ["rs_x", "rs_y", "r3"]),
    ("face", ["face_up", "face_right", "face_down", "face_left"]),
    ("dpad", ["dpad_up", "dpad_right", "dpad_down", "dpad_left"]),
    ("front", ["l1", "r1", "l2", "r2"]),
    ("mid", ["mid_left", "mid_right"]),
]
STEPS = [step for _, steps in GROUPS for step in steps]
STICKS = ["ls_x", "ls_y", "rs_x", "rs_y"]  # learnt with two pushes: right, then down
# (axis, sign) of each arrow on an arrow pad; the same on every controller
COMPASS = {"dpad_up": (1, 1), "dpad_right": (0, 1), "dpad_down": (1, -1), "dpad_left": (0, -1)}
ARROWS = list(COMPASS)
TRIGGERS = ["l2", "r2"]
BUTTONS = [step for step in STEPS if step not in STICKS]
STICK_PARTS = {"ls_x": ["ls_x", "ls_y", "l3"], "rs_x": ["rs_x", "rs_y", "r3"]}

# Xbox-style pads always report the same way, so they need no setup.
XINPUT = {c: {"kind": "button", "index": i} for i, c in enumerate(
    ("face_down", "face_right", "face_left", "face_up", "l1", "r1", "mid_left", "mid_right", "l3", "r3"))}
XINPUT |= {c: {"kind": "hat", "index": 0, "axis": a, "sign": s} for c, (a, s) in COMPASS.items()}
XINPUT |= {c: {"kind": "axis", "index": i, "released": 0.0, "pressed": 1.0}
           for i, c in enumerate(STICKS + TRIGGERS)}

# Where the sticks of known controllers rest while their Analog light is off.
# 0079:0006 then sends 7f 7f 80 80, and 80 80 80 80 with the light on (seen 2026-12-25).
DARK = {"hid-0079-0006": (-0.0039, -0.0039, 0.0039, 0.0039)}

TRAVEL = 0.6      # how far an axis must move to count as a press
HOME = 0.25       # an axis this close to its resting place has been let go
MEMORY = 10.0     # seconds it takes to forget where something used to rest
DEAD_ZONE = 0.12


@dataclass(frozen=True)
class Raw:
    """One reading of a controller, before we know which button is which.

    soft: axes seen between the middle and the end since the last reading.
    hard: axes that jumped from the middle to the very end in one go. A stick
    cannot do that; it is how arrow buttons look when they pose as a stick.
    roles: for each axis the stick direction it normally is ("ls_x"), or "".
    seen: False until the controller has reported anything at all.
    """

    buttons: tuple = ()
    axes: tuple = ()
    hats: tuple = ()
    soft: frozenset = frozenset()
    hard: frozenset = frozenset()
    roles: tuple = ()
    seen: bool = True


def motion(before, after):
    """(soft, hard) axes between two reports that directly follow each other."""
    soft = {i for i, v in enumerate(after) if 0.25 < abs(v) < 0.9}
    hard = {i for i, (a, b) in enumerate(zip(before, after)) if abs(a) < 0.1 and abs(b) > 0.97}
    return soft, hard


def shifted(before, now):
    """Nobody touches the sticks, yet they rest a hair away from where they did:
    that is what switching the Analog light on looks like."""
    moves = [abs(a - b) for a, b in zip(before, now)]
    return any(m > 0.002 for m in moves) and all(m < 0.2 for m in moves)


class Rest:
    """How the controller looks when nobody touches it: whatever it has shown
    for most of the last seconds. So drifting sticks, triggers that rest at the
    far end and buttons that are stuck are all told apart from real presses."""

    def __init__(self):
        self.now, self.channels, self.sizes = 0.0, [], None

    def feed(self, raw, now):
        if not raw.seen:
            return
        sizes = len(raw.buttons), len(raw.hats), len(raw.axes)
        values = [*raw.buttons, *raw.hats, *raw.axes]
        if sizes != self.sizes:  # a new controller: start from a sensible guess
            self.sizes, self.now = sizes, now
            guess = [False] * sizes[0] + [(0, 0)] * sizes[1] \
                + [v if abs(v) < 0.3 or v < -0.9 else 0.0 for v in raw.axes]
            self.channels = [{self._place(v): [3.0, v]} for v in guess]
        dt = min(0.25, max(0.0, now - self.now))
        self.now = now
        keep = math.exp(-dt / MEMORY)
        for channel, value in zip(self.channels, values):
            for spot in channel.values():
                spot[0] *= keep
            spot = channel.setdefault(self._place(value), [0.0, value])
            spot[0] += dt
            spot[1] = value

    @staticmethod
    def _place(value):
        return round(value * 8) if isinstance(value, float) else value

    def _usual(self, channel):
        return max(self.channels[channel].values(), key=lambda spot: spot[0])[1]

    def held(self, raw):
        """Numbers of the buttons that are really pressed."""
        return [i for i, on in enumerate(raw.buttons) if on and not self._usual(i)]

    def hat(self, raw):
        """(number, (x, y)) of an arrow pad that is pressed, or None."""
        for i, h in enumerate(raw.hats):
            if any(h) and h != self._usual(self.sizes[0] + i):
                return i, h
        return None

    def axis(self, i):
        return self._usual(self.sizes[0] + self.sizes[1] + i)

    def calm(self, raw):
        """Nothing is being touched."""
        return self.ready(raw) and not self.held(raw) and not self.hat(raw) \
            and all(abs(v - self.axis(i)) <= HOME for i, v in enumerate(raw.axes))

    def ready(self, raw):
        return raw.seen and self.sizes == (len(raw.buttons), len(raw.hats), len(raw.axes))


def binding_key(b):
    """Identity of a physical input, so one input is not used twice."""
    if b["kind"] == "button":
        return ("button", b["index"])
    if b["kind"] == "hat":
        return ("hat", b["index"], b["axis"], b["sign"])
    return ("axis", b["index"], 1 if b["pressed"] > b["released"] else -1)


class Capture:
    """Watches one press and release and says which physical input it was.

    It starts listening once everything has been let go, and decides on
    release, so holding a button longer changes nothing. step is what is being
    asked for: a thumb that rolls a little sideways still gives that.
    """

    def __init__(self, step=None):
        self.step = step
        self.armed = self.pressing = False
        self.button = None
        self.hats = []     # (number, (x, y)) in the order they were seen
        self.far = {}      # axis -> (how far from rest, reading there)
        self.soft = set()

    def feed(self, raw, rest):
        """None while waiting, else (binding, soft); soft is True when an axis
        moved smoothly, as only a real stick or trigger does."""
        if not rest.ready(raw):
            return None
        held, hat = rest.held(raw), rest.hat(raw)
        away = [abs(v - rest.axis(i)) for i, v in enumerate(raw.axes)]
        out = any(a > HOME for a in away)
        if not self.armed:
            self.armed = not (held or hat or out)
            return None

        self.soft |= raw.soft
        if held and self.button is None:
            self.button = {"kind": "button", "index": held[0]}
        if hat and hat not in self.hats:
            self.hats.append(hat)
        for i, a in enumerate(away):
            if a > self.far.get(i, (0.0,))[0]:
                self.far[i] = (a, raw.axes[i])
        self.pressing = bool(held or hat) or any(a > TRAVEL for a in away)

        if held or hat:
            return None
        if self.button or self.hats:  # a button wins; a trigger may report as both
            return self.button or self._arrow(), False
        i = self._axis(raw.roles)
        if out or i is None:
            return None
        return {"kind": "axis", "index": i, "released": round(rest.axis(i), 3),
                "pressed": round(self.far[i][1], 3)}, i in self.soft

    def _arrow(self):
        """The arrow that was meant: a straight one if there was any, the one
        asked for before others, else the matching half of a diagonal."""
        straight = [(i, 0 if x else 1, x or y) for i, (x, y) in self.hats if not (x and y)]
        halves = [(i, axis, xy[axis]) for i, xy in self.hats for axis in (1, 0) if xy[axis]]
        choices = straight or halves
        i, axis, sign = next((c for c in choices if c[1:] == COMPASS.get(self.step)), choices[0])
        return {"kind": "hat", "index": i, "axis": axis, "sign": sign}

    def _axis(self, roles):
        """The axis that was meant: the one that moved most, or the one asked
        for if it moved nearly as much."""
        most = max(self.far, key=lambda k: self.far[k][0], default=None)
        if most is None or self.far[most][0] < TRAVEL:
            return None
        asked = roles.index(self.step) if self.step in roles else most
        near = max(TRAVEL, 0.7 * self.far[most][0])
        return asked if self.far.get(asked, (0.0,))[0] >= near else most


class Setup:
    """Asks for controls one at a time and never gets stuck: a mistake is
    explained, and every step can be skipped, repeated or picked directly.

    steps: what to ask for. known: bindings of the other controls, so that a
    button that already has a job is noticed.
    """

    def __init__(self, steps=STEPS, known=None):
        self.steps = list(steps)
        self.bindings = dict(known or {})
        self.learnt, self.skipped = [], set()
        self.step = self.steps[0]
        # Why the last press was not accepted: ("push",), ("digital",), ("direction",),
        # ("stick", which), ("way",), ("inward",), ("button",), ("arrow",),
        # ("other arrow", which) or ("used", by)
        self.problem = None
        self.refused = 0         # how many presses were not accepted
        self.analog = False      # the sticks are known to be alive
        self.dark = None         # where the sticks rest while the Analog light is off
        self.relit = 0           # how often the light was seen coming on
        self._last = self._warned = None
        self.capture = Capture(self.step)

    # ---------- where we are ----------
    @property
    def left(self):
        return [s for s in self.steps if s not in self.learnt and s not in self.skipped]

    @property
    def done(self):
        return not self.left

    @property
    def pressing(self):
        return not self.done and self.capture.pressing

    def jump(self, step):
        """Asks for this step now; what it was set to stays until it is replaced."""
        if step not in self.steps:
            self.steps.append(step)
        self.step = step
        self.problem = self._last = self._warned = None
        self.capture = Capture(step)

    def _next(self):
        left = self.left
        if left:
            after = self.steps[self.steps.index(self.step) + 1:]
            self.jump(next((s for s in after if s in left), left[0]))

    def back(self):
        at = self.steps.index(self.step)
        if at:
            self.jump(self.steps[at - 1])

    def keep(self):
        """Leaves a step that was already set as it is."""
        self._next()

    def skip(self):
        """The controller does not have this; without a stick there is no pressing it either."""
        for step in STICK_PARTS.get(self.step, [self.step]):
            if step in self.steps:
                self._forget(step)
                self.skipped.add(step)
        self._next()

    def _forget(self, step):
        self.bindings.pop(step, None)
        if step in self.learnt:
            self.learnt.remove(step)

    def _ask_again(self, step):
        self._forget(step)
        self.skipped.discard(step)
        if step not in self.steps:
            self.steps.append(step)

    # ---------- listening ----------
    def feed(self, raw, rest):
        """Returns the control that was just learnt, or None."""
        if self.done:
            return None
        if self.problem == ("digital",) and rest.calm(raw):
            if self.dark is None:
                self.dark = raw.axes
            elif shifted(self.dark, raw.axes):
                self.problem, self.analog = None, True
                self.relit += 1
        found = self.capture.feed(raw, rest)
        if not found:
            return None
        binding, soft = found
        if soft or binding["kind"] == "hat":
            self.analog = True
        self.problem = self._judge(binding, soft, raw)
        learnt = None
        if self.problem is None:
            learnt = self.step
            self.bindings[learnt] = binding
            if learnt not in self.learnt:
                self.learnt.append(learnt)
            self.skipped.discard(learnt)
            self._next()
        else:
            self.refused += 1
            if self.problem == ("digital",):
                self.dark = None
            self.capture = Capture(self.step)
        self.capture.feed(raw, rest)  # everything was just let go: listen from this very moment
        return learnt

    def _judge(self, b, soft, raw):
        """None when this press fits the step, else why not. Doing the same thing
        again right away means "yes, really this one" wherever that can be true."""
        step, kind, has_hat = self.step, b["kind"], bool(raw.hats)
        again, self._last = self._last == binding_key(b), binding_key(b)

        if step in STICKS:
            if kind != "axis":
                # With the light off the right stick presses the face buttons.
                dark = kind == "button" and step.startswith("rs") and not self.analog
                return ("digital",) if dark else ("push",)
            if abs(b["released"]) > 0.5:
                return ("push",)  # a trigger; sticks rest in the middle
            if not soft:
                return ("digital",)
            owner = self._owner(b, whole=True)
            role = raw.roles[b["index"]] if b["index"] < len(raw.roles) else ""
            taken = owner if owner in STICKS else role if role != step and not again else ""
            if taken:
                return ("direction",) if taken[:2] == step[:2] else ("stick", taken)
            if b["pressed"] < b["released"] and self._warned != step:
                self._warned = step
                return ("way",)
            while owner:  # learnt from this stick by mistake, or with the light off
                self._ask_again(owner)
                owner = self._owner(b, whole=True)
            return None

        if kind == "axis":
            if step in ARROWS and has_hat:
                return ("arrow",) if soft else ("digital",)
            if step not in ARROWS + TRIGGERS:
                return ("inward",) if step in ("l3", "r3") else ("button",)
            if self._owner(b, whole=True) in STICKS:
                return ("arrow",) if step in ARROWS else ("button",)
        if kind == "hat" and step not in ARROWS:
            return ("button",)
        if kind == "hat" and (b["axis"], b["sign"]) != COMPASS[step] and not again:
            return ("other arrow", next(a for a in ARROWS if COMPASS[a] == (b["axis"], b["sign"])))
        owner = self._owner(b)
        if kind == "button" and step in ARROWS and has_hat and (owner or not again):
            return ("arrow",)
        if owner and not again:
            return ("used", owner)
        if owner:  # pressed twice: they mean it, so the other one is asked for again
            self._ask_again(owner)
        return None

    def _owner(self, b, whole=False):
        """Who already uses this input; whole looks at the axis in both directions."""
        for control, other in self.bindings.items():
            if control == self.step:
                continue
            if binding_key(other) == binding_key(b) or whole and other["kind"] == "axis" \
                    and other["index"] == b["index"]:
                return control
        return None

    def merged(self, old):
        """The old setup with everything from this run put on top."""
        new = {s: self.bindings[s] for s in self.learnt}
        keys = {binding_key(b) for b in new.values()}
        axes = {b["index"] for s, b in new.items() if s in STICKS}
        kept = {c: b for c, b in old.items() if c not in new and c not in self.skipped
                and binding_key(b) not in keys and not (b["kind"] == "axis" and b["index"] in axes)}
        return kept | new


@dataclass
class PadState:
    pressed: dict = field(default_factory=dict)  # control -> 0..1
    ls: tuple = (0.0, 0.0)                       # x right, y up
    rs: tuple = (0.0, 0.0)


def _amount(b, raw):
    try:
        if b["kind"] == "button":
            return 1.0 if raw.buttons[b["index"]] else 0.0
        if b["kind"] == "hat":
            return 1.0 if raw.hats[b["index"]][b["axis"]] == b["sign"] else 0.0
        return (raw.axes[b["index"]] - b["released"]) / (b["pressed"] - b["released"])
    except IndexError:
        return 0.0


def read(bindings, raw):
    """Turns a raw reading into named controls using the learnt bindings."""
    state = PadState()
    for control in BUTTONS:
        if control in bindings:
            state.pressed[control] = min(1.0, max(0.0, _amount(bindings[control], raw)))

    def stick(name):
        x, y = (max(-1.0, min(1.0, _amount(bindings[a], raw))) if a in bindings else 0.0
                for a in (name + "_x", name + "_y"))
        return (0.0, 0.0) if (x * x + y * y) ** 0.5 < DEAD_ZONE else (x, -y)

    state.ls, state.rs = stick("ls"), stick("rs")
    return state


class Mode:
    """Notices while the app runs that the controller's Analog light has gone
    out: the arrow buttons then arrive as a stick that jumps to its end.

    dark: where the sticks rest while the light is off, if that is known from
    an earlier time; then it is enough to look.
    """

    def __init__(self, dark=None):
        self.off = self.on = False  # both False: not known yet
        self.sure = False           # off was seen in how it moves, not just in how it rests
        self.jumps = 0
        self.dark = tuple(dark) if dark else None

    def looks_dark(self, raw):
        """The sticks rest exactly where they do without the light."""
        return bool(self.dark) and raw.seen and len(raw.axes) == len(self.dark) \
            and all(abs(a - b) < 0.002 for a, b in zip(self.dark, raw.axes))

    def feed(self, raw, bindings):
        sticks = {bindings[s]["index"] for s in STICKS if bindings.get(s, {}).get("kind") == "axis"}
        arrows = any(bindings.get(a, {}).get("kind") == "hat" for a in ARROWS)
        if not raw.seen or max(sticks, default=0) >= len(raw.axes):
            return self.off
        if raw.soft & sticks or any(any(h) for h in raw.hats):
            self.on, self.off, self.jumps = True, False, 0
        elif sticks and arrows and raw.hard & sticks:
            self.jumps += 1
            if self.jumps >= 2:
                self.on, self.off, self.sure, self.dark = False, True, True, None
        elif sticks and arrows and all(abs(raw.axes[i]) < HOME for i in sticks):  # let go
            if self.off and self.dark is None:
                self.dark = tuple(round(v, 4) for v in raw.axes)
            elif self.off and shifted(self.dark, raw.axes):
                self.on, self.off, self.jumps = True, False, 0
            elif not self.on and not self.off and self.looks_dark(raw):
                self.off, self.sure = True, False
        return self.off


def save_json(path, data):
    """Writes a settings file completely or not at all."""
    path.parent.mkdir(parents=True, exist_ok=True)
    temp = path.with_suffix(".tmp")
    temp.write_text(json.dumps(data, indent=1, ensure_ascii=False), encoding="utf-8")
    temp.replace(path)


def looks_like(name):
    """Which 3D model fits this controller name best."""
    if re.search(r"xbox|x-box|xinput|360", name, re.I):
        return "xbox"
    if re.search(r"playstation|dualshock|dualsense|sony|\bps[345]\b|^wireless controller$", name, re.I):
        return "ps"
    return "generic"


def repaired(bindings):
    """GP++ 0.1.0 could save a stick that was held still as if it had been let
    go: "released" then holds the pushed position. Sticks rest in the middle."""
    fixed = dict(bindings)
    for control in STICKS:
        b = fixed.get(control)
        if b and b.get("kind") == "axis" and abs(b["released"]) > 0.5:
            fixed[control] = dict(b, released=0.0, pressed=b["released"])
    return fixed


class Store:
    """Saved setups, one per controller type, in a small JSON file."""

    def __init__(self, folder=None):
        folder = folder or os.environ.get("GPP_HOME") \
            or Path(os.environ.get("APPDATA", Path.home())) / "GP++"
        self.path = Path(folder) / "controllers.json"

    def _all(self):
        try:
            data = json.loads(self.path.read_text(encoding="utf-8"))
            return data if isinstance(data, dict) else {}
        except (OSError, ValueError):
            return {}

    def load(self, guid):
        saved = self._all().get(guid)
        if not (isinstance(saved, dict) and saved.get("bindings")):
            return None
        return {"skipped": [], "dark": None, **saved, "bindings": repaired(saved["bindings"])}

    def save(self, guid, name, look, bindings, skipped=(), dark=None):
        """skipped: controls this controller does not have. dark: see Mode."""
        data = self._all()
        data[guid] = {"name": name, "look": look, "bindings": bindings, "skipped": sorted(skipped),
                      "dark": list(dark) if dark else None}
        save_json(self.path, data)


class Settings:
    """What the person chose for GP++ itself, kept next to the setups."""

    def __init__(self, folder):
        self.path = Path(folder) / "settings.json"
        self.values = {"speed": "normal", "practiced": False, "careful": True, "language": "english", "sound": "full"}
        try:
            saved = json.loads(self.path.read_text(encoding="utf-8"))
            self.values |= {k: v for k, v in saved.items() if type(v) is type(self.values.get(k))}
        except (OSError, ValueError, AttributeError):
            pass

    def __getitem__(self, name):
        return self.values[name]

    def __setitem__(self, name, value):
        self.values[name] = value
        save_json(self.path, self.values)


@dataclass
class Pad:
    id: int
    name: str
    guid: str
    raw: Raw
    about: str = ""
