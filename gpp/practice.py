"""The practice page: what is asked for, what counts as done, and which control
to show next. Play.qml draws it and tells what the mouse and the keys did."""

from __future__ import annotations

# step: (controls it needs, how often it has to succeed)
STEPS = {
    "move": (["ls_x", "ls_y"], 3),
    "click": (["ls_x", "ls_y", "face_down"], 3),
    "slow": (["ls_x", "ls_y", "l2", "face_down"], 2),
    "drag": (["ls_x", "ls_y", "face_down"], 1),
    "right": (["ls_x", "ls_y", "l2", "face_down"], 1),
    "double": (["ls_x", "ls_y", "l3"], 1),
    "scroll": (["rs_y"], 1),
    "keys": (["dpad_up", "dpad_right", "dpad_down", "dpad_left", "face_left"], 2),
    "approve": (["face_left"], 1),  # hold Enter to say yes
    "menu": (["ls_x", "ls_y", "face_up", "face_down"], 2),
    "prompts": (["ls_x", "ls_y", "l2", "face_up", "face_down"], 1),
    "speak": (["r2"], 1),          # say something, see it written
    "order": (["l2", "r2"], 1),    # say a command
    "hints": (["mid_right"], 2),   # open the list, close it
    "pause": (["mid_right"], 2),   # stop, go on
}
# The controls each of them shows, in the order they are used.
COMBOS = {
    "move": ["ls"], "click": ["ls", "face_down"], "slow": ["l2", "ls"], "drag": ["face_down", "ls"], "right": ["l2", "face_down"],
    "double": ["l3"], "scroll": ["rs"], "keys": ["dpad_right", "face_left"], "approve": ["face_left"],
    "menu": ["face_up", "ls", "face_down"], "prompts": ["l2", "face_up"], "speak": ["r2"], "order": ["l2", "r2"],
    "hints": ["mid_right"], "pause": ["mid_right"],
}
CHEER = 0.9   # seconds a finished step stays on screen
REMIND = 5.0  # seconds a mistake is explained


class Practice:
    def __init__(self, bindings, voice=True):
        """voice: the speech model is there."""
        self.steps = [s for s, (needs, _) in STEPS.items() if all(c in bindings for c in needs)
                      and (voice or s not in ("speak", "order"))]
        self.at = 0
        self.done = not self.steps
        self._fresh()

    def _fresh(self):
        self.count = 0
        self.close = self.inside = self.grabbed = False  # the mouse is near the goal, on it, the ball is held
        self.open = False                   # a menu is; then inside says whether the right thing is chosen in it
        self.toward = "dpad_right"          # the key that leads to the amber tile
        self.problem, self.until = None, 0.0
        self.won = None                     # when the step was finished

    @property
    def step(self):
        return self.steps[self.at] if self.steps else None

    @property
    def need(self):
        return STEPS[self.step][1]

    def saw(self, what, now):
        """what: hit, close, far, inside, outside, grabbed, toward X, or a mistake:
        missed, right, left, dropped, single, enter, unclear, tap, wrong. Returns True on a success."""
        if self.done or self.won is not None:
            return False
        what, _, which = what.partition(" ")
        if what == "hit":
            self.count += 1
            self.problem = None
            self.close = self.inside = self.grabbed = False
            if self.count >= self.need:
                self.won = now
            return True
        if what in ("inside", "outside"):
            self.inside = what == "inside"
        elif what in ("close", "far"):
            self.close = what == "close"
        elif what == "grabbed":
            self.grabbed, self.problem = True, None
        elif what == "toward":
            self.toward = which
        else:
            self.grabbed = False
            self.problem, self.until = what, now + REMIND
        return False

    def look(self, open_, right):
        """How the menu is that belongs to a step: is it open, and is the right thing chosen?"""
        if self.step in ("menu", "prompts"):
            self.open, self.inside = open_, right

    def driver_saw(self, what, now):
        """The pause button is seen by the drive thread, not by the page."""
        wanted = {("hints", 0): "hints", ("hints", 1): "hints", ("pause", 0): "paused", ("pause", 1): "going"}
        return what == wanted.get((self.step, self.count)) and self.saw("hit", now)

    def tick(self, now):
        """True when it has just moved on to another step or has ended."""
        if self.problem and now > self.until:
            self.problem = None
        if self.won is None or now - self.won < CHEER:
            return False
        self.skip()
        return True

    def skip(self):
        if self.at + 1 >= len(self.steps):
            self.done = True
        else:
            self.at += 1
            self._fresh()

    def back(self):
        self.at = max(0, self.at - 1)
        self._fresh()

    def wanted(self, layer):
        """The control to use now. layer is 2 while L2 is held."""
        step = self.step
        if self.won is not None or step is None:
            return None
        if step in ("scroll", "hints", "pause"):
            return "rs" if step == "scroll" else "mid_right"
        if step == "keys":
            return self.toward
        if step in ("speak", "order"):
            return "l2" if step == "order" and layer == 1 else "r2"
        if step == "approve":
            return "face_left"
        if step in ("menu", "prompts") and not self.open:
            return "l2" if step == "prompts" and layer == 1 else "face_up"
        if step == "slow" and self.close and not self.inside and layer == 1:
            return "l2"
        if step == "move" or self.grabbed or not self.inside:
            return "ls"
        if step == "right":
            return "face_down" if layer == 2 else "l2"
        return "l3" if step == "double" else "face_down"

    def tip(self, layer):
        """A word for this very moment, or None."""
        if self.won is not None:
            return None
        if self.step == "slow" and self.inside and layer == 2:
            return "let L2 go"
        if self.step == "slow" and self.close and not self.inside and layer == 1:
            return "now slowly"
        if self.step == "right" and self.inside:
            return "now press" if layer == 2 else "hold L2"
        if self.step == "drag" and self.grabbed:
            return "keep holding"
        if self.step in ("hints", "pause") and self.count == 1:
            return self.step + " again"
        return None
