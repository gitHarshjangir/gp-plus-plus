"""What is open over another program, as far as the stick and the buttons go: the
round menu, a list, or showing a button with the mouse. Pure logic: front.py says
what is in them and does what was chosen, overlay.py draws them."""

from __future__ import annotations

import math

OUT = 0.5              # a stick pushed further than this means it
KEEP = 28.0            # degrees to both sides that belong to the chosen entry; the others have 22.5
IDLE = 15.0            # seconds without any use after which it closes by itself
PAGE = 8               # rows that L1 and R1 jump over
FIRST = 0.34           # seconds until a held stick walks on
SLOW, QUICK = 5.0, 14.0  # rows a second then
ARROWS = {"dpad_up": 0, "dpad_right": 2, "dpad_down": 4, "dpad_left": 6}


class Panel:
    moves = False      # the sticks still move the mouse and the page

    def __init__(self, name, chosen=None, talks=False):
        """talks: R2 listens as usual."""
        self.name, self.chosen, self.talks = name, chosen, talks
        self.lean = (0.0, 0.0)  # how the stick is pushed
        self.used = None        # when that or a button was used last
        self.answered = None    # when an answer was given; the app then says what comes next

    def step(self, stick, pressed, down, now):
        """down: control -> is it held down."""
        self.lean = stick
        if self.used is None or pressed or any(down.values()) or math.hypot(*stick) > OUT:
            self.used = now
        self.turn(stick, pressed, down, now)

    def turn(self, stick, pressed, down, now):
        pass

    def idle(self, now):
        return self.used is not None and now - self.used > IDLE


class Point(Panel):
    """The person shows a button with the mouse; the click is for us."""

    moves = True


class Ring(Panel):
    """Eight entries around the middle, clockwise from the top. What was pointed
    at stays chosen when the stick is let go."""

    def turn(self, stick, pressed, down, now):
        if math.hypot(*stick) > OUT:
            angle = math.degrees(math.atan2(*stick)) % 360  # 0 is up, 90 is right
            if self.chosen is None or abs((angle - self.chosen * 45 + 180) % 360 - 180) > KEEP:
                self.chosen = round(angle / 45) % 8
        for c in pressed:
            if c in ARROWS:
                self.chosen = self._toward(ARROWS[c])

    def _toward(self, goal):
        """An arrow goes one step that way round, or straight across."""
        if self.chosen is None:
            return goal
        far = (goal - self.chosen + 4) % 8 - 4
        return goal if far == -4 else (self.chosen + (far > 0) - (far < 0)) % 8


class Rows(Panel):
    """A list. The further the stick is pushed, the faster it walks."""

    def __init__(self, name, count, chosen=0, talks=False):
        super().__init__(name, chosen, talks)
        self.count = count
        self.way, self.next = 0, 0.0

    def turn(self, stick, pressed, down, now):
        if not self.count:
            self.chosen = None
            return
        push = abs(stick[1])
        way = (stick[1] < 0) - (stick[1] > 0) if push > OUT else 0
        if not way:
            push, way = 0.8, bool(down.get("dpad_down")) - bool(down.get("dpad_up"))
        by = PAGE * (("r1" in pressed) - ("l1" in pressed))
        if way and (way != self.way or now >= self.next):
            by += way
            self.next = now + (FIRST if way != self.way else 1 / (SLOW + (QUICK - SLOW) * (push - OUT) / (1 - OUT)))
        self.way = way
        self.chosen = max(0, min(self.count - 1, (self.chosen or 0) + by))
