"""What GP++ shows over other programs: a small bar at the top, the list of what
every button does, the round menu and lists, and a frame around the button that is
meant. All of it lets clicks through and never takes the focus."""

from __future__ import annotations

import math
import time

from PySide6.QtCore import QObject, QPoint, QRectF, Qt, QTimer, QUrl
from PySide6.QtGui import QColor, QCursor, QGuiApplication, QPainter, QPen, QRasterWindow, QSurfaceFormat
from PySide6.QtQml import QQmlPropertyMap
from PySide6.QtQuick import QQuickView

from . import text as T
from .scene import ASSETS
from .send import put_on_top

COLUMNS = [["ls", "l3", "dpad_up", "dpad_right", "dpad_down", "dpad_left"],
           ["rs", "r3", "face_up", "face_right", "face_down", "face_left"],
           ["l1", "r1", "l2", "r2", "mid_left", "mid_right"]]
PILL, HINTS, RING, ROWS = (900, 70), (970, 368), (500, 540), (590, 556)  # with room for their shadows
RING_MOUSE = 250, 298   # the point of the round menu that lies on the mouse: just below the words in its middle


W = Qt.WindowType
FLAGS = W.Tool | W.FramelessWindowHint | W.WindowStaysOnTopHint | W.WindowTransparentForInput | W.WindowDoesNotAcceptFocus


class Frame(QRasterWindow):
    """A golden edge around something in another program, with some light around it."""

    EDGE = 9

    def __init__(self):
        super().__init__()
        fmt = QSurfaceFormat.defaultFormat()
        fmt.setAlphaBufferSize(8)
        self.setFormat(fmt)
        self.setFlags(FLAGS)
        self.box = None

    def around(self, box):
        """box: left, top, right, bottom in real pixels, or None for no frame."""
        if box != self.box:
            self.box = box
            if box is None:
                self.hide()
            else:
                e = round(self.EDGE * self.devicePixelRatio())
                self.show()
                put_on_top(int(self.winId()), box[0] - e, box[1] - e, box[2] - box[0] + 2 * e, box[3] - box[1] + 2 * e)
                self.update()

    def paintEvent(self, _):
        p = QPainter(self)
        p.setCompositionMode(QPainter.CompositionMode.CompositionMode_Source)
        p.fillRect(0, 0, self.width(), self.height(), QColor(0, 0, 0, 0))
        p.setCompositionMode(QPainter.CompositionMode.CompositionMode_SourceOver)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        for wide, color in ((15.0, "#16ffb838"), (10.0, "#30ffb838"), (5.6, "#90171827"), (2.8, "#ffb838")):
            p.setPen(QPen(QColor(color), wide))
            p.drawRoundedRect(QRectF(7.5, 7.5, self.width() - 15, self.height() - 15), 9, 9)


class Overlay(QObject):
    def __init__(self, cursor, fingers, film, level, sounds):
        """cursor() is where the mouse is, in real pixels. fingers() is how far
        the pause button is through its second, whether everything is paused,
        whether L2 is held, and how far the Enter button is on its way to a yes.
        film() says whether something fills the screen, level() how loud the
        microphone hears someone, 0..1. sounds: a sound.Sounds."""
        super().__init__()
        self.cursor, self.fingers, self.film, self.level, self.sounds = cursor, fingers, film, level, sounds
        self.rising = None           # the sound while a button is held for something
        self.map, self.shown = QQmlPropertyMap(self), {}
        self.put(visible=False, app="", kind="on", words="", no="", faint=False, film=False, layer=False, hold=0.0, holdWords="",
                 mic="", level=0.0, hints=False, titles=[], columns=[],
                 menu="", menuTitle="", menuAbout="", menuKeys=[], ring=[], rows=[], chosen=-1, goal=-1,
                 leanX=0.0, leanY=0.0)
        self.jobs("GP++", T.DO)
        self.pill = self._view("Pill.qml", PILL)
        self.hints = self._view("Hints.qml", HINTS)
        self.rings = self._view("Ring.qml", RING)
        self.lists = self._view("Rows.qml", ROWS)
        self.framed = Frame()
        self.menu = None             # the menu.Panel that is open: what is chosen in it
        self.boxes = ()              # where the things in it are in the program, if they are there
        self.hit = None              # while a button is shown with the mouse: which one lies at (x, y)
        self.state = ("on", "")      # what to go back to after a short message
        self.no = ""                 # while a program asks: its button for a no
        self.until = 0.0             # when the short message ends
        self.hints_until = 0.0
        self.clock = QTimer(self)
        self.clock.setInterval(60)
        self.clock.timeout.connect(self.tick)

    def _view(self, file, size):
        view, fmt = QQuickView(), QSurfaceFormat.defaultFormat()
        fmt.setAlphaBufferSize(8)
        fmt.setSwapInterval(0)  # GP++'s own window sets the pace
        view.setFormat(fmt)
        view.setColor(QColor(0, 0, 0, 0))
        view.setResizeMode(QQuickView.ResizeMode.SizeRootObjectToView)
        view.setFlags(FLAGS)
        view.rootContext().setContextProperty("over", self.map)
        view.setSource(QUrl.fromLocalFile(str(ASSETS / file)))
        if view.errors():
            raise RuntimeError("\n".join(e.toString() for e in view.errors()))
        view.resize(*size)
        return view

    def put(self, **values):
        for key, value in values.items():
            if key not in self.shown or self.shown[key] != value:
                self.shown[key] = value
                self.map.insert(key, value)

    def _place(self):
        room = QGuiApplication.primaryScreen().availableGeometry()
        self.pill.setPosition(room.x() + (room.width() - PILL[0]) // 2, room.y())
        self.hints.setPosition(room.x() + (room.width() - HINTS[0]) // 2, room.y() + room.height() - HINTS[1] + 6)

    # ---------- what the app calls ----------
    def jobs(self, name, do):
        """What every button does in the program in front; do: {layer: {control: words}}."""
        self.put(titles=[[T.HINTS[0].format(name=name), T.HINTS[1]], list(T.HINTS_L2)],
                 columns=[[[c, do[1][c], do[2][c]] for c in column] for column in COLUMNS])

    def open(self):
        self._place()
        self.pill.show()
        self.put(visible=True)
        self.clock.start()

    def close(self):
        self.close_menu()
        self.frame(None)
        self.put(visible=False, hints=False, words="", hold=0.0, mic="")
        self.state, self.until = ("on", ""), 0.0
        self.clock.stop()
        self.pill.hide()
        self.hints.hide()

    def stay(self, kind, words):
        """Shown until something else is: a pause, a lost controller."""
        self.pill.raise_()
        self.state, self.until = (kind, words), 0.0
        self._show(kind, words)

    def _show(self, kind, words):
        self.put(kind=kind, words=words, no=self.no if kind in ("ask", "point") and (kind, words) == self.state else "")

    def ask(self, yes, no):
        """The program in front asks for permission: says how to answer, until yes is empty.
        Both are the names on its buttons."""
        self.no = no
        if not yes and self.state[0] == "ask":
            self.stay("on", "")
        elif yes and self.state != (state := ("ask", T.ASKS.format(name=yes))):
            self.stay(*state)
        self._pace()

    def frame(self, box):
        self.framed.around(box)

    def say(self, kind, words, seconds=1.1):
        """Shown for a moment, then back to what was there."""
        self.pill.raise_()
        self.until = time.perf_counter() + seconds
        self._show(kind, words)

    def listen(self, state, words=""):
        """state: opening, listening, thinking, or "" when that is over. Meanwhile
        nothing else is shown."""
        if state:
            self.pill.raise_()
            self.until = 0.0
            self.put(mic=state, words=words)
        elif self.shown["mic"]:
            self.put(mic="", level=0.0)
            self._show(*self.state)
        self._pace()

    def _pace(self):
        self.clock.setInterval(16 if self.menu else 33 if self.shown["mic"] or self.state[0] == "ask" else 60)

    def ring(self, title, entries, menu, about, keys, boxes):
        """Opens the round menu at the mouse, or changes what is in it. entries: eight of
        front.Entry; menu says which one is chosen; keys: [[control, what it does], ...];
        boxes: where each is in the program, or None."""
        self.put(menuTitle=title, menuAbout=about, menuKeys=keys, ring=[list(e[1:]) for e in entries])
        self._open("ring", menu, boxes)

    def rows(self, title, about, rows, menu, keys):
        """The same for a list; rows: front.Row."""
        self.put(menuTitle=title, menuAbout=about, menuKeys=keys, rows=[[r.name, r.note, r.own, r.there] for r in rows])
        self._open("rows", menu, [r.box for r in rows])

    def point(self, menu, hit):
        """The person shows a button with the mouse; hit(x, y) is the box of the one that lies there."""
        self._open("", menu, ())
        self.hit, self.no = hit, T.NEVER_MIND
        self.stay("point", T.POINT)

    def close_menu(self):
        if self.menu:
            self._open("", None, ())

    def _open(self, kind, menu, boxes):
        """kind: ring, rows, or "" for no picture. A picture that was open before makes room for the new one."""
        self.menu, self.boxes, self.hit = menu, boxes, None
        if self.state[0] == "point":
            self.stay("on", "")
        if menu:
            self._follow()
        else:
            self.frame(None)
        if kind and self.shown["menu"] != kind:
            view = self._place_menu(kind)
            view.show()
            view.raise_()
        if kind != self.shown["menu"]:
            if kind or self.shown["menu"] and not menu:
                self.sounds.play("menu" if kind else "shut")
            self.put(menu=kind)
            QTimer.singleShot(180, self._put_away)
        self._pace()

    def _put_away(self):
        """Pictures that have faded out."""
        for name, view in (("ring", self.rings), ("rows", self.lists)):
            if self.shown["menu"] != name:
                view.hide()

    def _place_menu(self, kind):
        """The round menu opens at the mouse, a list on that side of the screen where the mouse is not."""
        mouse = QCursor.pos()
        room = (QGuiApplication.screenAt(mouse) or QGuiApplication.primaryScreen()).availableGeometry()
        if kind == "ring":
            view, x, y = self.rings, mouse.x() - RING_MOUSE[0], mouse.y() - RING_MOUSE[1]
        else:
            view, y = self.lists, room.top() + (room.height() - ROWS[1]) // 2
            x = room.right() - ROWS[0] if mouse.x() < room.center().x() else room.left()
        view.setPosition(max(room.left(), min(room.right() - view.width(), x)), max(room.top(), min(room.bottom() - view.height(), y)))
        return view

    def _follow(self):
        """Shows where the stick is and what it has chosen."""
        x, y = self.menu.lean
        chosen = -1 if self.menu.chosen is None else self.menu.chosen
        if chosen >= 0 and chosen != self.shown["chosen"] and self.shown["menu"]:
            if self.shown["menu"] == "ring":  # every place has its own note, and is heard where it is
                self.sounds.play(f"note{chosen}", 0.7 * math.sin(chosen * math.pi / 4))
            else:
                self.sounds.play("step", tone=2 * (self.shown["chosen"] > chosen) - 1)
        self.put(chosen=chosen, leanX=round(x, 2), leanY=round(y, 2))
        box = self.hit(*self.cursor()) if self.hit else self.boxes[chosen] if 0 <= chosen < len(self.boxes) else None
        if box and box != self.framed.box and self.shown["menu"] == "rows":
            self._make_room(box)
        self.frame(box)

    def _make_room(self, box):
        """The list goes to the other side when it would hide the button that is meant."""
        view, r = self.lists, self.lists.devicePixelRatio()
        if view.geometry().contains(QPoint(round((box[0] + box[2]) / 2 / r), round((box[1] + box[3]) / 2 / r))):
            room = view.screen().availableGeometry()
            left = view.geometry().center().x() < room.center().x()
            view.setPosition(room.right() - view.width() if left else room.left(), view.y())

    def toggle_hints(self):
        self.sounds.play("shut" if self.shown["hints"] else "menu")
        if self.shown["hints"]:
            self.hints_until = 0.0
        else:
            self._place()
            self.hints.show()
            self.hints_until = time.perf_counter() + 12
            self.put(hints=True)

    def hide_hints(self):
        self.hints_until = 0.0

    def tick(self):
        now = time.perf_counter()
        if self.menu:
            self._follow()
        if self.until and now > self.until:
            self.until = 0.0
            self._show(*self.state)
        if self.shown["mic"]:
            self.put(level=round(self.level(), 2))
        hold, paused, layer, approving = self.fingers()
        if (approving or hold > 0.2) and self.rising is None:
            self.rising = self.sounds.play("hold", loud=1.0 if approving else 0.6) or 0
        elif not approving and hold <= 0.2 and self.rising is not None:
            self.sounds.fade(self.rising or None, 0.12)
            self.rising = None
        if approving:
            self.put(layer=layer, hold=approving, holdWords=self.state[1])
        else:
            self.put(layer=layer, hold=hold if hold > 0.2 else 0.0, holdWords=T.GOING_ON if paused else T.PAUSING)
        if self.shown["hints"]:
            if layer:
                self.hints_until = max(self.hints_until, now + 5)  # they are reading the other side
            if now > self.hints_until:
                self.put(hints=False)
                QTimer.singleShot(300, lambda: self.shown["hints"] or self.hints.hide())
        # The bar gives way when the mouse comes near, unless it has something important to say.
        x, y = self.cursor()
        r = self.pill.devicePixelRatio()
        near = y < (self.pill.y() + 46) * r and abs(x / r - self.pill.x() - PILL[0] / 2) < 180
        self.put(film=self.film(), faint=near and self.shown["kind"] in ("on", "did")
                 and not self.shown["hold"] and not self.shown["mic"])

    def shut(self):
        """Before the app ends."""
        self.close()
        for view in (self.pill, self.hints, self.rings, self.lists):
            view.setSource(QUrl())
            view.close()
        self.framed.close()
