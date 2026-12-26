"""Pretend controllers, so everything can be tested without a real one."""

from __future__ import annotations

from .pad import Pad, Raw

HAT = {"dpad_up": (0, 1), "dpad_right": (1, 0), "dpad_down": (0, -1), "dpad_left": (-1, 0)}
XBOX = dict(face_down=0, face_right=1, face_left=2, face_up=3, l1=4, r1=5, mid_left=6, mid_right=7, l3=8, r3=9)
USB = dict(face_up=0, face_right=1, face_down=2, face_left=3, l1=4, r1=5, l2=6, r2=7,
           mid_left=8, mid_right=9, l3=10, r3=11)


class FakePad:
    """style "xinput": an Xbox pad; its triggers are axes that rest at trigger_rest.
    style "dinput": a cheap USB pad (0079:0006). With its Analog light off
    (analog = False) the arrow buttons and the left stick both jump axes 0 and 1
    to the end, the right stick presses the face buttons, and L3 and R3 are dead."""

    def __init__(self, style="xinput", name=None, analog=True):
        self.style = style
        self.name = name or ("Xbox 360 Controller" if style == "xinput" else "USB Gamepad")
        self.guid = "fake-" + style
        self.trigger_rest = 0.0
        self.buttons_of = XBOX if style == "xinput" else USB
        self.axis_of = {"ls_x": 0, "ls_y": 1, "rs_x": 2, "rs_y": 3}
        self.trigger_of = {"l2": 4, "r2": 5} if style == "xinput" else {}
        self.roles = tuple(self.axis_of) + ("",) * len(self.trigger_of)
        self.set_light(analog)

    def set_light(self, analog):
        """What the Analog button on the controller does."""
        self.analog = analog
        middle = [0.004] * 4 if analog else [-0.004, -0.004, 0.004, 0.004]
        self.axes = middle + [self.trigger_rest] * len(self.trigger_of)
        self.middle = list(self.axes)
        self.buttons = [False] * 12
        self.hat = (0, 0)
        self.news = {who: (set(), set(), set()) for who in ("app", "drive")}  # taps, soft, hard

    def _note(self, kind, i):
        for news in self.news.values():
            news[kind].add(i)

    def _button(self, i, on):
        self.buttons[i] = on
        if on:
            self._note(0, i)

    def _jump(self, axis, sign, on):
        if on and self.axes[axis] == self.middle[axis]:
            self._note(2, axis)
        self.axes[axis] = float(sign) if on else self.middle[axis]

    def set(self, control, amount):
        """Moves a control: 0 is let go, 1 is fully pressed; sticks also take -1."""
        on = abs(amount) > 0.5
        sign = 1 if amount > 0 else -1
        if not self.analog and control in HAT:
            x, y = HAT[control]
            self._jump(0 if x else 1, x or -y, on)
        elif not self.analog and control in ("ls_x", "ls_y"):
            self._jump(self.axis_of[control], sign, on)
        elif not self.analog and control in ("rs_x", "rs_y"):
            pair = ("face_left", "face_right") if control == "rs_x" else ("face_up", "face_down")
            for name in pair:
                self._button(self.buttons_of[name], on and name == pair[sign > 0])
        elif not self.analog and control in ("l3", "r3"):
            pass
        elif control in HAT:
            self.hat = HAT[control] if on else (0, 0)
        elif control in self.buttons_of:
            self._button(self.buttons_of[control], on)
        elif control in self.trigger_of:
            i = self.trigger_of[control]
            self.axes[i] = self.trigger_rest + (1.0 - self.trigger_rest) * amount
            self._note(1, i)
        else:
            i = self.axis_of[control]
            self.axes[i] = amount or self.middle[i]
            if abs(amount) > 0.25:
                self._note(1, i)  # a real stick always passes through the positions between

    def read(self, who="app"):
        """What the app sees; a tap between two readings still shows up once."""
        taps, soft, hard = self.news[who]
        self.news[who] = (set(), set(), set())
        return Raw(tuple(on or i in taps for i, on in enumerate(self.buttons)), tuple(self.axes),
                   (self.hat,), frozenset(soft), frozenset(hard), self.roles)


class FakeHub:
    def __init__(self, pad=None):
        self.pad = pad

    def poll(self):
        p = self.pad
        return [Pad(1, p.name, p.guid, p.read())] if p else []

    def look(self, guid, id_):
        p = self.pad
        return p.read("drive") if p and p.guid == guid else None

    def close(self):
        pass
