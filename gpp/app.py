"""The GP++ window: what is on screen, what the controller does, how the camera moves.

The 3D model and the glass are drawn by scene.py underneath; the words above them are
in assets/Main.qml. This file decides and hands both of them their values.
"""

from __future__ import annotations

import ctypes
import math
import os
import sys
import time
import traceback

os.environ.setdefault("QSG_RENDER_LOOP", "basic")  # draw on the main thread, next to moderngl

import moderngl
from PySide6.QtCore import Property, QObject, QRectF, QSize, Qt, QTimer, QUrl, Signal, Slot
from PySide6.QtGui import (QColor, QGuiApplication, QIcon, QImage, QLinearGradient, QPainter, QPainterPath, QPen, QPixmap,
                           QSurfaceFormat)
from PySide6.QtQml import QQmlPropertyMap
from PySide6.QtQuick import QQuickItem, QQuickView, QQuickWindow, QSGRendererInterface

from . import __version__, touch
from . import text as T
from .control import SPEEDS
from .decals import atlas
from .drive import Driver, Target
from .front import Front
from .hid import PadHub
from .overlay import Overlay
from .pad import DARK, GROUPS, STEPS, STICK_PARTS, STICKS, XINPUT, Mode, Rest, Settings, Setup, Store, looks_like, read
from .practice import COMBOS, Practice
from .programs import bring, windows
from .programs import close as close_window
from .scene import ASSETS, Pane, Scene, View
from .sound import LOUD, Sounds
from .speech import Speech
from .send import (GetForegroundWindow, Sender, SetCursorPos, client_area, cursor, fullscreen, out_of_reach,
                   stay_quick)

BUILD = 2.7        # seconds for the parts to come together
POWER_ON = 0.9     # then the lights run over the buttons
STAY = 0.8         # and GP++ stays for a moment
PATIENCE = 8.0     # seconds without any press before the setup offers help
FAREWELL = 3.6     # how long "it drives now" is shown before the window goes down
HOME = {"drive": (0, 0, 2, 2), "practice": (2, 0, 1, 1), "voice": (3, 0, 1, 1), "overview": (4, 0, 1, 1),
        "speed": (2, 1, 1, 1), "sound": (3, 1, 1, 1), "language": (4, 1, 1, 1)}  # its tiles: column, row, columns wide, rows high
# What is heard when one of these is chosen (see go), and the notes of what has been set, higher and higher.
HEARD = {"skipintro": "press", "drive": "start", "stop": "stop", "practice": "open", "voice": "open", "overview": "open", "setup": "open", "missing": "open",
         "test": "open", "again": "open", "add": "open", "next": "open", "previous": "back", "back": "back", "leave": "back", "skip": "press", "keep": "press",
         "pick": "press", "language": "on", "speed": "on", "look": "on", "sound": "on", "tab": "move", "kind": "move"}
TUNE = (-5, -3, 0, 2, 4, 7, 9, 12)

# The parts of the model that can light up. Pushing a stick and pressing it in
# are separate controls, but one part.
SHOWN = [s for s in STEPS if s not in STICKS and s not in ("l3", "r3")] + ["ls", "rs", "analog", "lamp"]
PART = {s: s for s in SHOWN} | {"ls_x": "ls", "ls_y": "ls", "l3": "ls", "rs_x": "rs", "rs_y": "rs", "r3": "rs"}
WAVE = ["dpad_left", "dpad_down", "dpad_up", "dpad_right", "l2", "l1", "ls", "mid_left", "analog", "lamp",
        "mid_right", "rs", "r1", "r2", "face_left", "face_up", "face_down", "face_right"]
WAYS = "left", "right", "up", "down", "ok", "back"  # what the controller can say to the tiles
SPREAD = math.tan(math.radians(15))  # half of what the camera sees, per unit of distance


def approach(now, goal, dt, speed):
    return goal + (now - goal) * math.exp(-dt * speed)


class Spring:
    """A value that moves to its goal with a little life in it."""

    def __init__(self, value, speed=7.0, damping=0.86):
        self.value, self.rate, self.speed, self.damping = value, 0.0, speed, damping

    def step(self, goal, dt):
        for _ in range(4):
            h = dt / 4
            self.rate += (self.speed ** 2 * (goal - self.value) - 2 * self.damping * self.speed * self.rate) * h
            self.value += self.rate * h
        return self.value


class Log:
    """What the controller and the setup did, to find out later why something
    went wrong. Holds controller input only, and stays small."""

    def __init__(self, path):
        self.path = path
        try:
            if path.stat().st_size > 300_000:
                path.write_bytes(path.read_bytes()[-100_000:])
        except OSError:
            pass

    def __call__(self, *words):
        try:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            with self.path.open("a", encoding="utf-8") as f:
                print(time.strftime("%Y-%m-%d %H:%M:%S"), *words, file=f)
        except OSError:
            pass


class Actions(QObject):
    """What Main.qml can call, and the signals it listens to."""

    nav = Signal(str)             # left, right, up, down, ok, back
    choose = Signal(str, int)     # page, and the tile on it to start from
    learnt = Signal(float, float)
    wrong = Signal()
    over_changed = Signal()

    def __init__(self, app):
        super().__init__()
        self.app, self._over = app, False

    def set_over(self, over):
        if over != self._over:
            self._over = over
            self.over_changed.emit()

    over = Property(bool, lambda self: self._over, notify=over_changed)

    @Slot(str)
    def go(self, name):
        self.app.go(name)

    @Slot(str, float, float)
    def play(self, what, x, y):
        self.app.played(what, x, y)

    @Slot(str, float, float)
    def sound(self, name, pan, tone):
        self.app.sounds.play(name, pan, tone)

    @Slot(QQuickItem, bool)
    def pane(self, item, there):
        """A sheet of glass has come, or goes."""
        (self.app.panes.append if there else self.app.panes.remove)(item)

    @Slot(str, str)
    def draft(self, field, words):
        """The person writes their own command."""
        self.app.speech.draft[field] = words

    @Slot(float, float)
    def press(self, x, y):
        self.app.mouse_press(x, y)

    @Slot(float, float, bool)
    def move(self, x, y, pressed):
        self.app.mouse_move(x, y, pressed)

    @Slot(float, float)
    def release(self, x, y):
        self.app.mouse_release(x, y)


class App(QObject):
    told = Signal(object)  # from the drive thread
    latest = None          # for the crash handler

    def __init__(self, hub, store, voice=None):
        """voice: only for tests."""
        super().__init__()
        App.latest = self
        self.hub, self.store = hub, store
        self.settings = Settings(store.path.parent)
        T.use(self.settings["language"])
        self.log = Log(store.path.parent / "log.txt")
        self.sounds, self.opening = Sounds(self.settings["sound"]), None  # opening: the sound of the first seconds
        self.log("--- GP++", __version__, "started")
        self.page = "intro"          # intro, connect, found, home, overview, setup, done, test, practice, driving,
        #                              voice, make
        self.now = self.last = self.since = time.perf_counter()
        self.clock = 0.0             # seconds of animation; stands still while the PC is busy
        self.scene = self.ctx = self.failed = None
        self.panes = []              # the sheets of glass in Main.qml
        self.scale = 1.0             # 3D resolution, lowered when this PC cannot keep up
        self.pace = (0, self.now)
        self.frames = self.ticks = 0
        self.eager = False           # draw at full speed also while another window is in front
        self.drawn = 0.0

        self.view = View(built=0.0, yaw=-1.2)
        self.cam = {"yaw": Spring(-1.3), "pitch": Spring(0.35), "x": Spring(0.0), "y": Spring(0.2),
                    "distance": Spring(60.0, 6.0, 1.0)}
        self.spin, self.spun, self.drag = [0.0, 0.0], 0.0, None

        self.pad, self.present, self.old_raw = None, False, {}
        self.rest, self.mode = Rest(), Mode()
        self.bindings, self.skipped = {}, set()
        self.setup, self.before, self.back_to = None, {}, "home"
        self.active = 0.0            # when the person last did something useful in the setup
        self.good = ("", 0.0)        # praise, and until when to show it
        self.flash = {}              # part -> time it was lit by us
        self.held = {}               # nav direction -> time of its next repeat
        self.tested, self.used, self.saw = set(), set(), None
        self.bubble, self.bubbled = None, 0.0
        self.warning, self.leaving = None, 0.0  # warning: (words, is it bad, until when)
        self.finished = ("", "")     # what the "done" page says
        self.practice = None

        self.wish = "off"            # "on" when the person wants the controller to drive the PC
        self.sender = Sender()
        self.driver = Driver(hub, self.sender, lambda *what: self.told.emit(what), GetForegroundWindow, out_of_reach)
        self.failures = []           # when the drive thread broke down
        self.steered = "off"         # what the drive thread said last
        self.told.connect(self.on_told, Qt.ConnectionType.QueuedConnection)
        self.speech = Speech(self, voice)
        self.overlay = Overlay(cursor, self.fingers, lambda: fullscreen(GetForegroundWindow()),
                               lambda: self.speech.voice.level, self.sounds)
        self.front = Front(self)

        self.ui, self.shown = QQmlPropertyMap(self), {}
        self.act = Actions(self)
        self.put(page="intro", title="", sub="", brand=False, pad="", homeTiles=[], setupTiles=[],
                 combo=[], play="", playCount=0, playNeed=0, playHold=0.0,
                 mic="", micLevel=0.0, heard="", means="", heardGood=False,
                 tabs=[], tab=0, tabAbout="", rows=[], draftKind="text", draftOk=False, draftHint="", careful=False, carefulWords=[],
                 group="", count="", ask="", how="", prints=[], job="", note="", noteBad=False, good="", links=[],
                 strip="t" * len(STEPS), current=-1,
                 targetX=0.0, targetY=0.0, targetSize=60.0, targetOn=False, hint="in",
                 awake=True, bubble="", bubbleX=0.0, bubbleY=0.0, bubbleUnder=False)
        self.put_words()

        self.window = w = QQuickView()
        w.setTitle("GP++")
        w.setColor(QColor("#0c0d16"))
        w.setResizeMode(QQuickView.ResizeMode.SizeRootObjectToView)
        w.rootContext().setContextProperty("ui", self.ui)
        w.rootContext().setContextProperty("act", self.act)
        w.beforeRenderPassRecording.connect(self.draw, Qt.ConnectionType.DirectConnection)
        w.frameSwapped.connect(self.tick)
        w.sceneGraphError.connect(lambda _, message: self.fail(message))
        w.setSource(QUrl.fromLocalFile(str(ASSETS / "Main.qml")))
        if w.errors():
            raise RuntimeError("\n".join(e.toString() for e in w.errors()))
        room = w.screen().availableGeometry()
        w.setMinimumSize(QSize(min(820, room.width()), min(520, room.height() - 40)))
        size = QSize(min(1320, int(room.width() * 0.9)), min(820, int(room.height() * 0.86)))
        w.setGeometry(room.x() + (room.width() - size.width()) // 2,
                      room.y() + (room.height() - size.height()) // 2 + 14, size.width(), size.height())

        # Frames drive the app; this takes over while the window is hidden.
        self.idle = QTimer(self)
        self.idle.timeout.connect(self.tick_if_idle)
        self.idle.start(40)

    def show(self, maximized=False):
        (self.window.showMaximized if maximized else self.window.show)()
        dark_title_bar(int(self.window.winId()))
        self.driver.window = int(self.window.winId())
        self.set_speed()
        self.driver.start()
        self.front.start()

    def close(self, *_):
        self.driver.stop()
        self.front.stop()
        self.speech.voice.shut()
        self.sounds.close()
        self.idle.stop()
        self.overlay.shut()
        if self.page == "setup":
            self.stop_setup()
        self.hub.close()
        self.window.frameSwapped.disconnect(self.tick)
        self.window.setSource(QUrl())  # the interface goes before the values it shows
        self.log("closed")

    def fail(self, error):
        if not self.failed:
            self.failed = error
            self.log("no 3D:", error)
            QTimer.singleShot(0, lambda: (message(T.NO_GL.format(error=error)), QGuiApplication.exit(1)))

    def put(self, **values):
        for key, value in values.items():
            if key not in self.shown or self.shown[key] != value:
                self.shown[key] = value
                self.ui.insert(key, value)

    def put_words(self):
        """Everything that only changes with the language."""
        first, groups = 0, []
        for name, steps in GROUPS:
            groups.append([T.STRIP[name], first, len(steps)])
            first += len(steps)
        yes, no = T.PRACTICE_ASK
        self.put(say=T.SCREEN, tagline=T.TAGLINE, noPad=T.NO_PAD, basics=[list(one) for one in T.BASICS.items()],
                 groups=groups, names=[T.NAMES[s] for s in STEPS], playAsk=[no, yes], playPrompt=T.PRACTICE_PROMPTS[1][1],
                 rowsEmpty=T.MINE_EMPTY, tryWords=T.TRY, addWords=T.ADD, removeWords=T.REMOVE,
                 makeSay=T.MAKE_SAY, makeThen=T.MAKE_THEN, makeKinds=[[kind, *words] for kind, words in T.MAKE_KINDS.items()],
                 makeWhat=T.MAKE_WHAT, makeHow=T.MAKE_HOW, saveWords=T.SAVE)

    def change_language(self):
        """The next one, everywhere at once."""
        all_ = list(T.LANGUAGES)
        T.use(all_[(all_.index(T.chosen) + 1) % len(all_)])
        self.log("language:", T.chosen)
        self.keep("language", T.chosen)
        self.put_words()
        self.front.renamed()
        self.speech.refresh()

    # ---------- drawing ----------
    def glass(self):
        """The panes that can be seen in this very picture, the lower ones first."""
        seen = []
        for item in self.panes:
            if not item.isVisible():
                continue
            opacity, above = 1.0, item
            while above:
                opacity *= above.opacity()
                above = above.parentItem()
            if opacity > 0.01:
                width, get = item.width(), item.property
                r, touched = item.mapRectToScene(QRectF(0, 0, width, item.height())), get("touched")
                size = r.width() / max(1.0, width)
                seen.append((get("level"), Pane(r.x(), r.y(), r.width(), r.height(), get("radius") * size, opacity, get("gold"), get("dark"), get("lift"),
                                                (touched.x() * size, touched.y() * size, get("wave")))))
        return [pane for _, pane in sorted(seen, key=lambda one: one[0])]

    def pixel_size(self):
        r = self.window.devicePixelRatio()
        return max(1, round(self.window.width() * r)), max(1, round(self.window.height() * r))

    def draw(self):
        if self.failed:
            return
        self.window.beginExternalCommands()
        try:
            if self.scene is None:
                self.ctx = moderngl.create_context(require=330)
                self.scene = Scene(self.ctx, atlas())
            self.view.time = self.clock
            self.scene.draw_scaled(self.ctx.detect_framebuffer(), self.pixel_size(), self.view, self.scale, self.glass(), self.window.devicePixelRatio())
            self.frames += 1
            if self.frames == 3:
                close_splash()
        except Exception as error:  # no usable graphics driver: say so instead of a black window
            self.fail(error)
        finally:
            self.window.endExternalCommands()

    def keep_smooth(self):
        """Lowers the 3D resolution a step when frames come slower than the screen shows them."""
        frames, since = self.pace
        if self.now - since > 1.0:
            wanted = min(60.0, self.window.screen().refreshRate() or 60.0) * 0.8
            if frames / (self.now - since) < wanted and self.scale > 0.62 \
                    and self.window.isActive() and self.clock > 2.0:
                self.scale = round(self.scale - 0.08, 2)
            self.pace = (0, self.now)
        else:
            self.pace = (frames + 1, since)

    # ---------- one step of time ----------
    def tick_if_idle(self):
        if time.perf_counter() - self.last > 0.1:
            self.tick()

    def tick(self):
        self.ticks += 1
        self.now = time.perf_counter()
        dt = min(0.05, self.now - self.last)
        self.last = self.now
        if self.scene:
            self.clock += dt
            if self.opening is None and self.sounds.ready.is_set():
                self.opening = self.sounds.play("intro", since=self.clock) or 0
        self.sounds.watch()
        self.keep_smooth()
        pressed_now = self.read_pads()
        raw = self.pad.raw if self.pad and self.present else None
        state = None
        if raw:
            self.rest.feed(raw, self.now)
            self.watch_light(raw)
            state = read(self.bindings, raw) if self.bindings else None

        if self.page == "intro":
            if self.scene and (self.clock > BUILD + POWER_ON + STAY or (pressed_now and self.clock > 0.3)):
                self.leave_intro()
        elif self.page == "connect" and self.pad:
            self.turn_to("home" if self.bindings else "found")
        elif self.page == "found" and pressed_now:
            self.start_setup()
        elif self.page == "setup" and raw:
            self.listen(raw)
        elif self.page == "done" and self.now - self.since > 2.6:
            self.turn_to("home")
        elif self.page in ("home", "overview") and state:
            self.navigate(state)
        elif self.page == "test" and state:
            self.check(state, dt)
        elif self.page == "practice":
            self.front.practise()
            if self.practice.tick(self.now) and self.practice.done:
                self.finish_practice()
        elif self.page == "driving" and self.now - self.since > FAREWELL:
            self.turn_to("home")
            self.window.showMinimized()
        self.steer()
        self.speech.watch(self.now)

        self.animate(dt, state)
        self.describe()
        # Behind other windows a few pictures a second are enough; the PC is needed elsewhere.
        busy = self.eager or self.window.isActive() or self.page == "intro"
        self.put(awake=busy)
        if self.window.isVisible() and (busy or self.now - self.drawn > 0.1):
            self.drawn = self.now
            self.window.update()

    def watch_light(self, raw):
        """Tells the person when the controller's Analog light goes off or on."""
        off, dark = self.mode.off, self.mode.dark
        self.mode.feed(raw, self.bindings)
        if self.mode.off != off:
            self.log("analog light seems", "off" if self.mode.off else "on", "| axes", raw.axes)
            if off and self.page != "setup":
                self.say(T.LIGHT_ON)
                self.flash["lamp"] = self.now
        if self.mode.dark != dark and self.mode.dark and self.page != "setup":
            self.save()

    def say(self, words, bad=False, seconds=5.0):
        """Shows a note for a while."""
        self.warning = (words, bad, self.now + seconds)
        if bad:
            self.sounds.play("wrong")

    def read_pads(self):
        """Keeps self.pad current. True when any button has just been pressed."""
        pads = {p.id: p for p in self.hub.poll()}
        hit = None
        for p in pads.values():
            before = self.old_raw.get(p.id)
            if before and any(a and not b for a, b in zip(p.raw.buttons, before.buttons)):
                hit = p
        self.old_raw = {i: p.raw for i, p in pads.items()}

        chosen = pads.get(self.pad.id) if self.pad else None
        if hit and self.page in ("intro", "connect", "found", "home"):
            chosen = hit  # the controller being pressed is the one in your hands
        if chosen is None and pads:
            same = [p for p in pads.values() if self.pad and p.guid == self.pad.guid]
            if self.page != "setup" or same or not self.pad:
                chosen = (same or list(pads.values()))[0]
        if self.pad and self.present != (chosen is not None):
            self.log("controller", "is back" if chosen else "is gone")
            self.sounds.play("plug" if chosen else "unplug")
        self.present = chosen is not None
        if chosen and (self.pad is None or chosen.guid != self.pad.guid):
            self.meet(chosen)
        elif chosen:
            if chosen.id != self.pad.id:  # plugged in again: its Analog light may be off now
                self.rest, self.mode = Rest(), Mode(self.mode.dark)
            self.pad = chosen
        elif self.pad and self.page != "setup":
            self.pad, self.bindings, self.skipped = None, {}, set()
            if self.page != "intro":
                self.turn_to("connect")
        return hit is not None

    def meet(self, pad):
        """A controller of another kind than before: fetch what we know about it."""
        if self.page != "intro":
            self.sounds.play("plug")
        saved = self.store.load(pad.guid) or {}
        self.bindings = saved.get("bindings") or (dict(XINPUT) if pad.guid == "xinput" else {})
        self.skipped = set(saved.get("skipped", ())) - set(self.bindings)
        self.view.look = saved.get("look") or looks_like(pad.name)
        self.pad, self.rest, self.mode = pad, Rest(), Mode(saved.get("dark") or DARK.get(pad.guid))
        self.log("controller", pad.name, pad.guid, pad.about, "| set:", len(self.bindings), "| missing:", self.missing)
        if self.page in ("home", "found", "test", "overview"):
            self.turn_to("home" if self.bindings else "found")

    @property
    def missing(self):
        """Controls that still have to be set; those the controller does not have are fine."""
        return [s for s in STEPS if s not in self.bindings and s not in self.skipped]

    def navigate(self, state):
        """Lets the controller move through the tiles, repeating while held."""
        # While the controller drives the PC, its stick moves the mouse here too, and
        # the button clicks what the mouse is on, until an arrow is used again.
        driving = self.driver.status == "on"
        if driving and self.driver.scope != "own":  # the buttons are for another program now
            self.held = dict.fromkeys(WAYS, math.inf)
            return
        p, (x, y) = state.pressed, (0.0, 0.0) if driving else state.ls
        now = {"left": p.get("dpad_left", 0) > 0.5 or x < -0.55, "right": p.get("dpad_right", 0) > 0.5 or x > 0.55,
               "up": p.get("dpad_up", 0) > 0.5 or y > 0.55, "down": p.get("dpad_down", 0) > 0.5 or y < -0.55,
               "ok": p.get("face_down", 0) > 0.5 and not (driving and self.driver.control.pointing),
               "back": p.get("face_right", 0) > 0.5}
        for way, on in now.items():
            if not on:
                self.held.pop(way, None)
            elif way not in self.held:
                self.held[way] = self.now + 0.4
                self.act.nav.emit(way)
            elif way in ("left", "right", "up", "down") and self.now >= self.held[way]:
                self.held[way] = self.now + 0.16
                self.act.nav.emit(way)

    # ---------- setup ----------
    def start_setup(self, steps=None, back_to="home"):
        """steps: only these controls; without it, everything from the start."""
        if not (self.pad and self.present):
            return
        self.before = dict(self.bindings)
        self.setup = Setup(steps or STEPS, self.bindings if steps else None)
        self.spin, self.back_to = [0.0, 0.0], back_to
        self.log("setup starts:", "everything" if steps is None else steps)
        if self.mode.off or not self.mode.on and self.mode.looks_dark(self.pad.raw):
            self.setup.problem = ("digital",)  # ask for the light first
        self.turn_to("setup")
        self.active = self.now

    def listen(self, raw):
        """Feeds the setup and reacts to what it says."""
        s = self.setup
        step, refused, relit = s.step, s.refused, s.relit
        learnt = s.feed(raw, self.rest)
        self.mode.dark = s.dark or self.mode.dark
        if learnt:
            part = PART[learnt]
            self.flash[part] = self.active = self.now
            self.good = (T.learnt(learnt), self.now + 1.9)
            self.act.learnt.emit(*self.on_screen(part))
            group = next(i for i, (_, steps) in enumerate(GROUPS) if learnt in steps)
            self.sounds.play("good", self.pan(part), TUNE[group + GROUPS[group][1].index(learnt)])
            self.log("set", learnt, s.bindings[learnt])
        elif s.refused != refused:
            self.active = self.now
            self.act.wrong.emit()
            self.sounds.play("wrong")
            self.log("at", step, "not accepted:", *s.problem, "| rest", [round(self.rest.axis(i), 2) for i in range(len(raw.axes))])
        elif s.relit != relit:
            self.active = self.flash["lamp"] = self.now
            self.good = (T.LIGHT_ON_SHORT, self.now + 2.6)
            self.act.learnt.emit(*self.on_screen("analog"))
            self.sounds.play("on")
            self.log("analog light came on")
        if s.pressing:
            self.active = self.now
        if s.done:
            self.finish_setup()

    def finish_setup(self):
        s, everything = self.setup, set(self.setup.steps) >= set(STEPS)
        self.keep_result()
        self.log("setup finished:", len(self.bindings), "set, not there:", sorted(self.skipped))
        if everything or self.back_to == "home":
            self.finished = T.done(len(self.bindings), len(self.skipped))
            self.turn_to("done")
        else:
            if s.learnt:
                self.good = (T.learnt(s.learnt[-1]), self.now + 2.2)
            self.turn_to(self.back_to)

    def stop_setup(self):
        """Leaves halfway; whatever was set so far is kept."""
        done = len(self.setup.learnt)
        if done or self.setup.skipped:
            self.keep_result()
        self.log("setup stopped at", self.setup.step, "with", done, "set")
        self.turn_to("connect" if not self.present else self.back_to if self.bindings else "found")
        if done:
            self.say(T.STOPPED.format(count=done))

    def keep_result(self):
        s = self.setup
        self.bindings = s.merged(self.before)
        self.skipped = (self.skipped | s.skipped) - set(self.bindings)
        self.save()

    def save(self):
        try:
            self.store.save(self.pad.guid, self.pad.name, self.view.look, self.bindings, self.skipped, self.mode.dark)
        except OSError as error:
            self.say(T.SAVE_FAILED.format(error=error), bad=True, seconds=60)
            self.log("could not save:", error)

    # ---------- check page ----------
    def check(self, state, dt):
        """Ticks off every control that has been used."""
        p = state.pressed
        used = {c for c, amount in p.items() if amount > 0.6}
        for name, (x, y) in (("ls", state.ls), ("rs", state.rs)):
            used |= {name + "_x"} if abs(x) > 0.6 else set()
            used |= {name + "_y"} if abs(y) > 0.6 else set()
        new = used - self.used
        self.used = used
        if new:
            c = min(new, key=STEPS.index)
            wanted = self.wanted()
            self.saw = c if wanted and wanted not in new else None
            self.bubble, self.bubbled = PART[c] if c in STICKS else c, self.now
            if new & set(self.bindings) - self.tested:
                self.act.learnt.emit(*self.on_screen(PART[c]))
            self.tested |= new
            self.sounds.play("press" if self.wanted() or not wanted else "done", self.pan(PART[c]), STEPS.index(c) % 5)
            if wanted and wanted not in new:
                self.log("check: asked for", wanted, "saw", sorted(new))
        # Adds up frame by frame, so a hiccup of the PC is not taken for a long press.
        self.leaving = self.leaving + dt if p.get("mid_right", 0) > 0.5 else 0.0
        if self.leaving > 0.9:
            self.go("back")

    def wanted(self):
        """The next control the check page asks for."""
        return next((s for s in STEPS if s in self.bindings and s not in self.tested), None)

    # ---------- driving the PC ----------
    def steer(self):
        """Gives the drive thread its orders for the page that is open now."""
        d = self.driver
        mode = "practice" if self.page == "practice" else "page" if self.page in ("voice", "make") else self.wish
        if self.pad and self.present and self.bindings:  # a lost one stays: it may come back
            dark = self.mode.dark
            target = Target(self.pad.guid, self.pad.id, dict(self.bindings), tuple(dark) if dark else None)
            if target != d.target:
                d.target = target
        d.hold = self.page in ("setup", "test")
        if mode in ("practice", "page"):  # the mouse stays inside the window, so no click can land elsewhere
            self.sender.fence = client_area(d.window)
        if mode != d.mode:
            self.log("drive:", mode)
            d.choose(mode)
            (self.overlay.close if mode == "off" else self.overlay.open)()
            if mode != "off":
                self.speech.scan()
                self.speech.voice.prepare()
        if mode not in ("practice", "page"):
            self.sender.fence = None

    def fingers(self):
        c = self.driver.control
        return c.holding, c.paused, c.layer == 2, c.approving

    def set_speed(self):
        screen = QGuiApplication.primaryScreen()
        wide = screen.size().width() * screen.devicePixelRatio()
        self.driver.control.speed = SPEEDS[self.settings["speed"]] * wide / 1920

    def on_told(self, what):
        """News from the drive thread."""
        kind, *more = what
        o = self.overlay
        if kind == "status":
            self.log("driving:", more[0])
            if more[0] in ("paused", "light") or more[0] == "on" and self.steered in ("paused", "light"):
                self.sounds.play({"paused": "off", "light": "wrong"}.get(more[0], "on"))
            self.steered = more[0]
            if more[0] != "on":
                o.hide_hints()
            words = {"paused": ("warn", T.PAUSED), "gone": ("bad", T.GONE), "light": ("bad", T.LIGHT_GONE),
                     "on": ("on", "")}
            o.stay(*words.get(more[0], ("warn", "")))
            self.front.refresh()
            if more[0] == "on" and self.driver.mode == "on":
                o.say("on", T.ON, 2.4)
        elif kind == "did":
            o.say("did", T.DO[more[1]][more[0]])
            self.sounds.play("release")
        elif kind == "menu":
            self.front.menu(*more)
        elif kind == "enter":
            self.front.enter(*more)
        elif kind == "admin":
            o.say("warn", T.ADMIN, 5.0)
            self.sounds.play("wrong")
        elif kind == "hints":
            o.toggle_hints()
        elif kind == "talk":
            self.speech.talk(*more)
        elif kind == "voice":
            self.speech.told(*more)
        elif kind == "front":
            self.front.told(*more)
        elif kind == "show":
            self.come_back()
        elif kind == "keyboard":
            try:
                touch.toggle()
            except OSError as error:
                self.log("no touch keyboard:", error)
                o.say("warn", T.NO_KEYBOARD, 3.0)
        elif kind == "failed":
            self.log("driving failed:", more[0])
            self.failures = [t for t in self.failures if self.now - t < 60] + [self.now]
            if len(self.failures) < 4:
                self.driver.start()
            else:
                self.wish = "off"
                self.turn_to("home")
                self.say(T.BROKEN.format(error=more[0]), bad=True, seconds=60)
        if self.page == "practice" and self.practice.driver_saw(kind, self.now):
            self.act.learnt.emit(*self.on_screen("mid_right"))
            self.sounds.play("good", 0.1, TUNE[1 + self.practice.count])

    def come_back(self):
        """GP++'s own window, in front of all others."""
        self.window.showNormal()
        bring(int(self.window.winId()))

    def make_prompt(self):
        """From the list of saved prompts to the page where one is made."""
        self.come_back()
        if self.page in ("home", "driving"):
            self.turn_to("home")
            self.go("voice")
        if self.page == "voice":
            self.speech.draft["kind"] = "text"
            self.go("add")

    # ---------- practice ----------
    def start_practice(self):
        self.practice = Practice(self.bindings, self.speech.there)
        if self.practice.done:
            return
        self.turn_to("practice")
        room = client_area(self.driver.window)
        if room:  # start where the playground is
            SetCursorPos(round(room[0] * 0.5 + room[2] * 0.5), round(room[1] * 0.3 + room[3] * 0.7))

    def played(self, what, x, y):
        """Something happened on the playground."""
        if self.page != "practice":
            return
        if self.practised(what, x, y):
            self.log("practice:", self.practice.step, self.practice.count, "/", self.practice.need)

    def practised(self, what, x=None, y=None):
        """Something was tried: on the playground at (x, y), or in a menu, with the Enter button or by voice.
        True when it was right."""
        if self.page != "practice":
            return False
        p, before = self.practice, self.practice.problem
        if not p.saw(what, self.now):
            if p.problem and p.problem != before:
                self.sounds.play("wrong")
            return False
        if x is None:
            x, y = self.on_screen({"approve": "face_left", "speak": "r2", "order": "r2"}.get(p.step, "face_down"))
        self.act.learnt.emit(x, y)
        self.sounds.play("good", 0.8 * (2 * x / max(1, self.window.width()) - 1), TUNE[min(7, 1 + p.count)])
        return True

    def spoken(self, good):
        """Something was said on a page that only shows it."""
        if self.page == "practice" and self.practice.step in ("speak", "order"):
            what = "write" if self.practice.step == "speak" else "command"
            self.practised("hit" if good and self.speech.what == what else "unclear")

    def finish_practice(self):
        self.log("practice finished")
        self.keep("practiced", True)
        self.finished = T.PRACTICED
        self.turn_to("done")

    def keep(self, name, value):
        try:
            self.settings[name] = value
        except OSError as error:  # it still counts until GP++ is closed
            self.log("could not save the settings:", error)

    # ---------- moving between pages ----------
    def turn_to(self, page):
        if page != self.page:
            self.log("page", page)
        if page == "home" and self.page not in ("home", "overview", "practice", "test", "voice", "make"):
            next_ = "overview" if self.missing else "drive" if self.settings["practiced"] else "practice"
            self.act.choose.emit("home", list(HOME).index(next_))
        if page == "overview" and self.page == "home":
            self.act.choose.emit("overview", 0)
        if page == "done":
            self.sounds.play("done")
        before, self.page, self.since = self.page, page, self.now
        if before == "practice" != page:
            self.front.leave_practice()
        self.bubble = self.warning = self.saw = None
        self.used, self.leaving = set(), 0.0
        # A button that is still down belongs to the page before.
        self.held = dict.fromkeys(WAYS, math.inf)

    def leave_intro(self):
        if self.opening and self.clock < BUILD + POWER_ON:
            self.sounds.fade(self.opening, 0.4)
        self.view.built = 1.0
        self.turn_to("connect" if not self.pad else "home" if self.bindings else "found")

    def go(self, name):
        """Everything a tile, a link, a key or the controller can ask for."""
        name, _, which = name.partition(" ")
        s, heard = self.setup, HEARD.get(name)
        if name == "skipintro" and self.page == "intro":
            self.leave_intro()
        elif name == "drive" and self.page == "home":
            self.wish = "on"
            self.turn_to("driving")
        elif name == "stop" and self.page == "home":
            self.wish = "off"
        elif name == "practice" and self.page == "home":
            self.start_practice()
        elif name == "voice" and self.page in ("home", "make"):
            self.speech.heard = ("", "", "")
            self.turn_to("voice")
        elif self.page == "voice" and name == "careful":
            self.speech.switch_careful()
            heard = "on" if self.speech.voice.careful else "off"
        elif self.page == "voice" and name in ("tab", "change", "add"):
            if name == "tab":
                self.speech.tab = max(0, min(len(self.speech.tabs) - 1, int(which)))
            elif name == "change":
                heard = "on" if self.speech.change(which) else "off"
            else:
                self.turn_to("make")
        elif self.page == "make" and name == "kind":
            self.speech.draft["kind"] = which
        elif self.page == "make" and name == "save":
            say, words = self.speech.draft["say"].strip(), T.SAVED_PROMPT if self.speech.draft["kind"] == "text" else T.SAVED
            heard = "wrong"
            if self.speech.save_draft():
                heard = "good"
                self.turn_to("voice")
                self.say(words.format(say=say))
        elif name == "back" and self.page == "make":
            self.turn_to("voice")
        elif name == "speed" and self.page in ("home", "practice"):
            speeds = list(SPEEDS)
            self.keep("speed", speeds[(speeds.index(self.settings["speed"]) + 1) % len(speeds)])
            self.set_speed()
        elif self.page == "practice" and name in ("next", "previous"):
            (self.practice.skip if name == "next" else self.practice.back)()
            if self.practice.done:
                self.finish_practice()
        elif name == "language" and self.page == "home":
            self.change_language()
        elif name == "sound" and self.page == "home":
            levels = list(LOUD)
            self.keep("sound", levels[(levels.index(self.settings["sound"]) + 1) % len(levels)])
            self.sounds.choose(self.settings["sound"])
        elif name == "overview" and self.page == "home":
            self.turn_to("overview")
        elif name == "setup" and self.page in ("found", "home", "overview"):
            self.start_setup()
        elif name == "missing" and self.missing:
            self.start_setup(self.missing)
        elif name == "test" and self.page in ("home", "overview") or name == "again" and self.page == "test":
            self.tested = set()
            self.turn_to("test")
        elif name == "look" and self.page in ("home", "overview"):
            looks = list(T.LOOKS)
            self.view.look = looks[(looks.index(self.view.look) + 1) % len(looks)]
            self.cam["yaw"].rate += 9.0  # a quick twirl shows off the new look
            if self.pad and self.bindings:
                self.save()
        elif name == "pick":
            self.pick([STEPS[int(which)]])
        elif self.page == "setup" and name in ("skip", "previous", "keep"):
            self.log(name, s.step)
            {"skip": s.skip, "previous": s.back, "keep": s.keep}[name]()
            self.active = self.now
            if s.done:
                self.finish_setup()
        elif name == "back" and self.page == "setup":
            self.stop_setup()
        elif name in ("back", "leave") and self.page in ("test", "overview", "practice", "voice"):
            self.turn_to("connect" if not self.present else "home" if self.bindings else "found")
        else:
            return
        if heard and self.page != "done":  # that page has a sound of its own
            self.sounds.play(heard)

    def pick(self, steps):
        """Someone clicked a control: ask for just that one."""
        if self.page == "setup":
            self.setup.jump(steps[0])
            self.active = self.now
        elif self.page in ("overview", "test"):
            self.start_setup(steps, self.page)

    # ---------- picture ----------
    def frame(self, width, height, x, y):
        """Camera distance and offset so the model fills a share of the window."""
        aspect = self.window.width() / max(1, self.window.height())
        distance = max(12.0 / (2 * SPREAD * height), 16.8 / (2 * SPREAD * aspect * width))
        return distance, x, y

    def on_screen(self, control):
        """Where a control is in the window, and how large it looks."""
        w, h = self.window.width(), max(1, self.window.height())
        # Plain floats: Main.qml silently ignores numpy's own number types.
        x, y, depth = map(float, self.scene.project(control, self.view, w / h) if self.scene else (0, 0, 30))
        self.reach = h / (2 * SPREAD * depth)  # pixels per centimetre there
        return (x + 1) / 2 * w, (1 - y) / 2 * h

    def pan(self, control):
        """-1..1: how far to the left or right a control is heard."""
        return max(-0.8, min(0.8, float(self.scene.spot(control, self.view.look)[0]) / 6)) if self.scene else 0.0

    @property
    def light_needed(self):
        """The setup or the running app has noticed that the Analog light is off."""
        if self.page == "setup":
            return self.setup.problem == ("digital",)
        return self.mode.off and self.present and self.page in ("home", "overview", "test", "practice", "voice", "make")

    def asked(self):
        """The control the person should press now, or None."""
        if self.light_needed and self.page in ("setup", "test", "practice"):
            return "analog"
        if self.page == "setup":
            return self.setup.step if self.present else None
        if self.page == "practice":
            return self.practice.wanted(self.driver.control.layer)
        return self.wanted() if self.page == "test" else None

    def animate(self, dt, state):
        v, t = self.view, self.clock
        glow, press = {c: 0.0 for c in SHOWN}, {c: 0.0 for c in SHOWN}
        ls = rs = (0.0, 0.0)
        yaw, pitch = 0.22 * math.sin(t * 0.7) - 0.42, -0.26 + 0.04 * math.sin(t * 0.9)
        place = self.frame(0.44, 0.62, 0.45, 0.10)
        page = self.page
        if page not in ("intro", "connect"):  # the lamp says what we know about the real one
            alive = self.setup.analog if page == "setup" else self.mode.on
            glow["lamp"] = 0.0 if self.light_needed else 0.8 if alive else 0.15

        if page == "intro":
            v.built = min(1.0, t / BUILD) if self.scene else 0.0
            place = self.frame(0.62, 0.56, 0.0, 0.24)
            k = 1 - (1 - v.built) ** 3
            yaw, pitch = -1.3 * (1 - k), 0.35 - 0.6 * k
            place = (place[0] * (1.7 - 0.7 * k), *place[1:])
            for i, c in enumerate(WAVE):
                x = (t - BUILD) / POWER_ON * (len(WAVE) + 4) - i
                glow[c] = max(0.0, 1 - abs(x - 1.5) / 2.4) if x > -1 else 0.0
        elif page == "found":
            beat = max(0.0, math.sin(t * 3.4))
            for c in ("face_up", "face_right", "face_down", "face_left"):
                glow[c] = 0.75 * beat
        elif page in ("home", "overview"):  # leave room for the tiles
            place = self.frame(0.47, 0.59, 0.43, 0.27) if page == "home" else self.frame(0.46, 0.60, 0.46, 0.22)
        elif page == "done":
            age = self.now - self.since
            for i, c in enumerate(WAVE):
                glow[c] = max(0.0, 1 - abs(age * 22 - i - 2) / 3)
        elif page in ("setup", "test"):
            place = self.frame(0.47, 0.60, 0.47, 0.13)
            yaw, pitch = -0.10 + 0.05 * math.sin(t * 0.7), -0.20
        elif page == "practice":
            place = self.frame(0.43, 0.49, 0.46, 0.33)
            yaw, pitch = -0.10 + 0.05 * math.sin(t * 0.7), \
                0.42 if self.practice.step in ("slow", "right", "prompts", "speak", "order") else -0.12
        elif page in ("voice", "make"):  # small, below the words on the left; it shows L2 and R2
            place = self.frame(0.24, 0.27, -0.66, -0.66)
            yaw, pitch = 0.10 + 0.05 * math.sin(t * 0.7), 0.42

        if state and page in ("home", "overview", "test", "practice", "voice", "make"):
            for c, amount in state.pressed.items():
                if amount > 0.08:
                    glow[PART[c]] = press[PART[c]] = amount
            ls, rs = state.ls, state.rs
            for c, (x, y) in (("ls", ls), ("rs", rs)):
                glow[c] = max(glow[c], min(1.0, math.hypot(x, y)))
        front = page == "test" and any(glow[c] > 0.4 for c in ("l1", "r1", "l2", "r2"))

        step = self.asked()
        if step:
            part = PART[step]
            down = page == "setup" and self.setup.pressing and step != "analog"
            quiet = page == "test" and any(g > 0.4 for c, g in glow.items() if c != "lamp") \
                or page == "practice" and glow[part] > 0.4
            if not quiet:  # show what to do on the model
                glow[part] = 1.0 if down else 0.45 + 0.4 * math.sin(t * 5.5)
                press[part] = 1.0 if down else 0.0
                if step in STICKS or step in ("ls", "rs"):
                    push = 1.0 if down else max(0.0, math.sin(t * 3.2)) ** 0.5
                    tilt = (push, 0.0) if step.endswith("x") else (0.0, -push)
                    if step == "ls":  # any direction
                        tilt = 0.9 * math.cos(t * 2.6), 0.9 * math.sin(t * 2.6)
                    ls, rs = (tilt, rs) if part == "ls" else (ls, tilt)
                    press[part] = 0.0
                elif not down:
                    press[part] = max(0.0, math.sin(t * 3.2)) ** 2 * 0.9
            side = -1 if part[0] == "l" or part.startswith("dpad") else 1
            if page == "practice":
                pass  # one view for the whole step, as more than one control is in play
            elif part in ("l1", "r1"):
                yaw, pitch = -0.24 * side, 0.55
            elif part in ("l2", "r2"):
                yaw, pitch = -0.32 * side, 0.95
            elif part != "analog":
                yaw -= 0.16 * side
        if front:  # turn the buttons that were just pressed into view
            yaw, pitch = -0.05, 0.75

        for c, at in list(self.flash.items()):
            age = self.now - at
            if age > 0.55:
                del self.flash[c]
            else:
                glow[c] = max(glow[c], 1 - age / 0.55)
                press[c] = max(press[c], 1.0 if age < 0.12 else 0.0)

        v.light = bool(self.mode.dark)
        if not v.analog:
            glow["analog"] = glow["lamp"] = 0.0  # this model does not have them

        if self.drag is None and self.now - self.spun > 1.6:
            self.spin = [approach(s, 0.0, dt, 2.2) for s in self.spin]
        cam = self.cam
        v.yaw = cam["yaw"].step(yaw + self.spin[0], dt)
        v.pitch = cam["pitch"].step(pitch + self.spin[1], dt)
        v.distance = cam["distance"].step(place[0], dt)
        v.shift = (cam["x"].step(place[1], dt), cam["y"].step(place[2], dt))
        for c in SHOWN:
            v.glow[c] = approach(v.glow.get(c, 0), glow[c], dt, 34 if glow[c] > v.glow.get(c, 0) else 9)
            v.press[c] = approach(v.press.get(c, 0), press[c], dt, 36)
        v.ls = tuple(approach(a, b, dt, 26) for a, b in zip(v.ls, ls))
        v.rs = tuple(approach(a, b, dt, 26) for a, b in zip(v.rs, rs))

    # ---------- words ----------
    @staticmethod
    def tile(name, place, **values):
        """place: column, row, columns wide, rows high."""
        title, sub = T.TILES[name]
        return [name, title.format(**values), sub.format(**values), *place]

    def describe(self):
        """Hands Main.qml everything it shows."""
        page = self.page
        put = dict(page=page, note="", noteBad=False, brand=self.clock > BUILD - 0.35,
                   good=self.good[0] if self.now < self.good[1] else "",
                   pad=self.pad.name if self.pad and self.present else "", current=-1)
        if self.warning and self.now < self.warning[2]:
            put["note"], put["noteBad"], _ = self.warning
        elif self.light_needed and page != "setup":
            put.update(note=T.LIGHT_OFF if self.mode.sure else T.LIGHT_MAYBE, noteBad=True)

        missing, total = self.missing, len(STEPS) - len(self.skipped)
        if page == "connect":
            put["title"], put["sub"] = T.CONNECT
        elif page == "found":
            put["title"], put["sub"] = T.FOUND
        elif page == "home":
            put["title"], put["sub"] = (T.missing_title(len(missing)), T.MISSING) if missing \
                else T.RUNNING if self.wish == "on" else T.READY if self.settings["practiced"] else (T.READY[0], T.FIRST)
            values = dict(count=total - len(missing), total=total, look=T.LOOKS[self.view.look],
                          speed=T.SPEEDS[self.settings["speed"]], tasks=len(Practice(self.bindings, self.speech.there).steps),
                          language=T.LANGUAGES[T.chosen]["name"], sound=T.SOUNDS[self.settings["sound"]])
            put["homeTiles"] = [self.tile("stop" if n == "drive" and self.wish == "on" else n, place, **values)
                                for n, place in HOME.items()]
        elif page == "driving":
            put["title"], put["sub"] = T.STARTED
        elif page == "overview":
            names = [T.NAMES[s] for s in missing]
            put["title"], put["sub"] = T.SETUP, T.overview(total - len(missing), total, names)
            put["setupTiles"] = [self.tile(n, (i, 0, 1, 1), left=len(missing), names=", ".join(names), steps=len(STEPS),
                                           look=T.LOOKS[self.view.look])
                                 for i, n in enumerate((["missing"] if missing else []) + ["test", "setup", "look", "back"])]
            put["strip"] = self.strip(self.bindings, self.skipped)
        elif page == "done":
            put["title"], put["sub"] = self.finished
            put["strip"] = "" if self.finished is T.PRACTICED else self.strip(self.bindings, self.skipped)
        elif page == "practice":
            put.update(self.describe_practice())
        elif page in ("voice", "make"):
            put.update(self.describe_voice())
        if page in ("voice", "make", "practice"):
            s = self.speech
            put.update(mic=s.heard[0], heard=s.heard[1], means=s.heard[2], heardGood=s.good,
                       micLevel=round(s.voice.level, 2))
        elif page == "setup":
            put.update(self.describe_setup())
        elif page == "test":
            put.update(self.describe_test())
        put.update(self.point_at(self.asked()))
        put.update(self.name_pressed())
        self.put(**put)

    @staticmethod
    def strip(done, skipped):
        return "".join("d" if s in done else "s" if s in skipped else "t" for s in STEPS)

    def instruction(self, step):
        """The group, the instruction and what is printed on it."""
        group = next(T.GROUPS[g] for g, steps in GROUPS if step in steps)
        ask, how = T.STEPS[step]
        return dict(group=group, ask=ask, how=how, prints=T.PRINTED.get(step, []), job=T.JOBS[step], current=STEPS.index(step))

    def describe_setup(self):
        s = self.setup
        step = s.step
        put = self.instruction(step)
        put["count"] = f"{STEPS.index(step) + 1} / {len(STEPS)}"
        put["strip"] = self.strip(s.bindings, s.skipped)
        put["links"] = ([["previous", T.LINKS["previous"]]] if s.steps.index(step) else []) \
            + [[n, T.LINKS[n]] for n in ("keep" if step in s.learnt else "skip", "back")]
        if not self.present:
            put.update(ask=T.LOST[0], how=T.LOST[1], prints=[], job="", links=[["back", T.LINKS["back"]]])
        elif self.light_needed:
            put.update(ask=T.LIGHT, how=T.LIGHT_HOW, prints=T.PRINTED["analog"], job="", note=T.light_then(step), noteBad=False)
        elif s.problem:
            put.update(note=T.problem(step, s.problem), noteBad=True)
        elif self.now - self.active > PATIENCE:
            put.update(note=T.nothing_happens(step), noteBad=False)
        elif PART[step] in ("ls", "rs") and not (s.analog or self.mode.on) and self.pad.guid != "xinput":
            put.update(note=T.CHECK_LIGHT, noteBad=False)
        return put

    def describe_test(self):
        step, total = self.wanted(), len(self.bindings)
        done = self.tested & set(self.bindings)
        links = [["leave", T.LINKS["leave"]]]
        put = dict(strip=self.strip(done, set(STEPS) - set(self.bindings)))
        if self.light_needed:
            put.update(group=T.TEST, ask=T.LIGHT, how=T.LIGHT_HOW, prints=T.PRINTED["analog"], job="", note="", current=-1)
        elif step:
            put.update(self.instruction(step))
            put["group"] = T.TEST_GROUP.format(group=put["group"])
            if self.saw and self.now - self.bubbled < 6:
                put.update(note=T.test_saw(self.saw))
        else:
            title, how = T.TESTED
            put.update(group=T.TEST, ask=title.format(total=total), how=how, prints=[], job="")
            links = [["again", T.LINKS["again"]]] + links
        return put | dict(count=f"{len(done)} / {total}", links=links)

    def describe_voice(self):
        s = self.speech
        if self.page == "make":
            ok, hint = s.meaning()
            return dict(title=T.MAKE[0], sub=T.MAKE[1], draftKind=s.draft["kind"], draftOk=ok, draftHint=hint)
        put = dict(title=T.VOICE, tabs=s.tabs, tab=s.tab, tabAbout=s.about(), rows=s.rows(),
                   careful=s.voice.careful, carefulWords=list(T.CAREFUL) if s.voice.scribe.there else [])
        if not s.there:
            put.update(note=T.MIC_PROBLEMS["model"], noteBad=True)
        return put

    def describe_practice(self):
        p, control = self.practice, self.driver.control
        ask, how = T.PRACTICE[p.step]
        put = dict(group=T.PRACTICE_GROUP, count=f"{p.at + 1} / {len(p.steps)}", ask=ask, how=how, combo=COMBOS[p.step],
                   prints=[], job="", play=p.step, playCount=p.count, playNeed=p.need, playHold=control.approving or control.holding,
                   links=([["previous", T.LINKS["previous"]]] if p.at else []) + [
                       ["next", T.LINKS["next"]], ["speed", T.LINKS["speed"].format(speed=T.SPEEDS[self.settings["speed"]])],
                       ["back", T.LINKS["back"]]])
        tip = p.tip(control.layer)
        if self.light_needed:
            put.update(ask=T.LIGHT, how=T.LIGHT_HOW, combo=[], note="")
        elif control.paused and p.step != "pause":
            put.update(note=T.PAUSED, noteBad=True)
        elif self.driver.status == "away":
            put.update(note=T.LOOK_AWAY, noteBad=True)
        elif tip == "hints again":  # the list covers the place where notes appear
            put.update(how=T.PRACTICE_TIPS[tip])
        elif p.problem:
            put.update(note=T.practice_problem(p.step, p.problem), noteBad=True)
        elif tip:
            put.update(note=T.PRACTICE_TIPS[tip], noteBad=False)
        return put

    def point_at(self, step):
        """The ring and the arrowheads around the control to press."""
        analog_missing = step == "analog" and not self.view.analog
        if not step or analog_missing or self.now - self.since < 0.45:  # let the camera arrive first
            return dict(targetOn=False)
        x, y = self.on_screen(PART[step])
        wide = {"ls": 2.6, "rs": 2.6, "l1": 2.6, "r1": 2.6, "l2": 2.4, "r2": 2.4}.get(PART[step], 1.5)
        way = {"ls": "any", "rs": "down"}.get(step) or ("in" if step not in STICKS else "right" if step.endswith("x") else "down")
        busy = self.page == "setup" and self.setup.pressing \
            or self.page == "test" and self.now - self.bubbled < 0.9 and step != "analog"
        return dict(targetX=x, targetY=y, targetSize=self.reach * wide, targetOn=not busy, hint=way)

    def name_pressed(self):
        """The label on a control that was just pressed or clicked."""
        c = self.bubble
        if not c or self.now - self.bubbled > 1.3 or self.light_needed:
            return dict(bubble="")
        part = PART[c]
        x, y = self.on_screen(part)
        under = part in ("face_down", "dpad_down")  # do not cover the other three buttons
        away = self.reach * (1.0 if part in ("ls", "rs") else 0.7)
        return dict(bubble=f"{T.NAMES[c]}: {T.JOBS[c]}", bubbleX=x, bubbleY=y + away if under else y - away,
                    bubbleUnder=under)

    # ---------- mouse ----------
    def control_at(self, x, y):
        best, close = None, 0.0
        for c in SHOWN[:-2] if self.scene else ():
            cx, cy = self.on_screen(c)
            size = {"ls": 1.1, "rs": 1.1, "l1": 1.0, "r1": 1.0, "l2": 0.9, "r2": 0.9}.get(c, 0.62)
            near = 1 - math.hypot(cx - x, cy - y) / (size * self.reach)
            if near > close:
                best, close = c, near
        return best

    def mouse_press(self, x, y):
        if self.page == "intro":
            self.leave_intro()
        else:
            self.drag = (x, y, list(self.spin), False)

    def mouse_move(self, x, y, pressed):
        if self.drag and pressed:
            sx, sy, spin, moved = self.drag
            if moved or abs(x - sx) + abs(y - sy) > 5:
                self.drag = (sx, sy, spin, True)
                self.spin = [spin[0] + (x - sx) * 0.009, max(-1.2, min(1.5, spin[1] + (y - sy) * 0.009))]
                self.spun = self.now
        elif self.page != "intro":
            self.act.set_over(self.control_at(x, y) is not None)

    def mouse_release(self, x, y):
        if self.drag and not self.drag[3] and self.page != "intro":
            c = self.control_at(x, y)
            if c and self.page in ("setup", "overview", "test"):
                self.pick(STICK_PARTS.get(c + "_x", [c]))
            elif c:
                self.bubble, self.bubbled, self.flash[c] = c, self.now, self.now
            if c:
                self.sounds.play("press", self.pan(c))
        self.drag = None


class Bell:
    """Only one GP++ may drive the PC. The same version, opened again, calls the
    first one to the front; another version closes the one that is running."""

    def __init__(self, title="GP++", program="gp++", version=__version__):
        """title and program are what the running one's window is known by."""
        k32 = ctypes.WinDLL("kernel32", use_last_error=True)
        k32.CreateEventW.restype = ctypes.c_void_p
        k32.CreateEventW.argtypes = ctypes.c_void_p, ctypes.c_int, ctypes.c_int, ctypes.c_wchar_p
        k32.WaitForSingleObject.argtypes = ctypes.c_void_p, ctypes.c_uint
        k32.SetEvent.argtypes = k32.CloseHandle.argtypes = (ctypes.c_void_p,)
        self.k32, self.title = k32, title
        self.event, running = self._event(" come to the front")
        self.version, same = self._event(f" {version} is running")
        self.rung = running and same
        self.blocked = False
        if self.rung:
            ctypes.windll.user32.AllowSetForegroundWindow(-1)
            k32.SetEvent(self.event)
        elif running:
            for one in windows():
                if one.title == title and os.path.basename(one.path).lower().startswith(program):
                    close_window(one.handle)  # like a click on its X: it lets go of all keys first
            end = time.perf_counter() + 8
            while running and time.perf_counter() < end:
                time.sleep(0.2)
                k32.CloseHandle(self.event)
                self.event, running = self._event(" come to the front")
            self.blocked = running

    def _event(self, name):
        """(the event, was it there before)"""
        event = self.k32.CreateEventW(None, False, False, self.title + name)
        return event, ctypes.get_last_error() == 183

    def answer(self, app):
        def look():
            if self.k32.WaitForSingleObject(self.event, 0) == 0:
                app.window.showNormal()
                app.window.raise_()
                app.window.requestActivate()
        self.timer = QTimer(app)
        self.timer.timeout.connect(look)
        self.timer.start(250)


def close_splash():
    """The picture GP++.exe shows while it unpacks itself; absent when run from code."""
    try:
        import pyi_splash
        pyi_splash.close()
    except (ImportError, RuntimeError, OSError):
        pass


def message(words):
    close_splash()
    ctypes.windll.user32.MessageBoxW(None, str(words), "GP++", 0x10)


def dark_title_bar(window):
    """Paints the title bar in the colour of the app (Windows 11; harmless elsewhere)."""
    for what, value in ((20, 1), (35, 0x00301C17), (36, 0x00FFFFFF)):
        v = ctypes.c_int(value)
        ctypes.windll.dwmapi.DwmSetWindowAttribute(ctypes.c_void_p(window), what, ctypes.byref(v), 4)


def make_icon(size=256):
    """The app icon: the golden plus of the GP++ name, on dark glass."""
    def shade(top, low):
        g = QLinearGradient(0, 0, 0, 256)
        g.setColorAt(0.12, QColor(top))
        g.setColorAt(0.88, QColor(low))
        return g
    image = QImage(QSize(size, size), QImage.Format.Format_ARGB32)
    image.fill(0)
    p = QPainter(image)
    p.setRenderHint(QPainter.RenderHint.Antialiasing)
    p.scale(size / 256, size / 256)
    p.setPen(QPen(shade("#6d7296", "#2b2d44"), 4))
    p.setBrush(shade("#34375a", "#12131f"))
    p.drawRoundedRect(QRectF(8, 8, 240, 240), 62, 62)
    plus = QPainterPath()
    plus.addRoundedRect(QRectF(95, 46, 66, 164), 17, 17)
    across = QPainterPath()
    across.addRoundedRect(QRectF(46, 95, 164, 66), 17, 17)
    p.setPen(Qt.PenStyle.NoPen)
    p.setBrush(shade("#ffe08a", "#f59a16"))
    p.drawPath(plus.united(across))
    p.setBrush(QColor(20, 14, 4, 60))
    p.drawEllipse(QRectF(108, 108, 40, 40))
    p.end()
    return image


def main():
    store = Store()
    testing = "--self-test" in sys.argv

    def crash(kind, error, trace):
        if App.latest:
            App.latest.driver.stop()  # no key and no mouse button stays down
        path = store.path.parent / "error.txt"
        try:
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text("".join(traceback.format_exception(kind, error, trace)), encoding="utf-8")
        except OSError:
            path = error
        if testing:
            traceback.print_exception(kind, error, trace)
        else:
            message(T.CRASH.format(path=path))
        os._exit(1)

    sys.excepthook = crash
    stay_quick()
    sys.setswitchinterval(0.001)  # the drive thread must not wait long for a picture to be drawn

    QQuickWindow.setGraphicsApi(QSGRendererInterface.GraphicsApi.OpenGL)
    fmt = QSurfaceFormat()
    fmt.setVersion(3, 3)
    fmt.setProfile(QSurfaceFormat.OpenGLContextProfile.CoreProfile)
    fmt.setDepthBufferSize(24)
    QSurfaceFormat.setDefaultFormat(fmt)
    qt = QGuiApplication(sys.argv)
    qt.setApplicationName("GP++")
    qt.setWindowIcon(QIcon(QPixmap.fromImage(make_icon())))
    if testing:
        from .selftest import run
        return run(qt, *sys.argv[sys.argv.index("--self-test") + 1:][:2])
    bell = Bell()
    if bell.rung:  # GP++ is running already and comes to the front now
        close_splash()
        return 0
    if bell.blocked:
        message(T.OLD_ONE)
        return 1
    app = App(PadHub(), store)
    # The bar on top of the screen is a window as well, so Qt would not end by itself.
    app.window.visibleChanged.connect(lambda shown: shown or qt.quit())
    bell.answer(app)
    app.show()
    code = qt.exec()
    app.close()
    return code
