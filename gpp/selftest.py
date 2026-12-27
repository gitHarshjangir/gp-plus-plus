"""Runs the whole app with a pretend controller and checks what the screen shows.

    GP++.exe --self-test FOLDER [setup | practice | drive | voice]

Pictures are taken from the real screen, not from inside the app: version 0.1.0
looked right inside and black outside. The window stays on top meanwhile, so do
not lock the screen. In two places the pretend controller moves the real mouse and
presses real keys: on the practice page, and in a small window of this test. Nothing
is sent while another window is in front, and the test ends when someone else moves
the mouse. Writes FOLDER/result.json; exit code 0 means all is well.
"""

import json
import math
import threading
import time
import traceback
import wave
from pathlib import Path
from types import SimpleNamespace

import numpy as np
from PySide6.QtCore import QCoreApplication, QEvent, QObject, Qt, QTimer
from PySide6.QtGui import QColor, QPainter, QRasterWindow

from . import text as T
from .app import PART, App
from .fakeapp import FakeProgram
from .fakepad import FakeHub, FakePad
from . import doer
from .hid import PadHub
from .mic import PIECE, RATE
from .pad import BUTTONS, STEPS, STICKS, Store
from .practice import COMBOS
from .practice import STEPS as TASKS
from .programs import bring, look_at
from .send import GetForegroundWindow, client_area, cursor


def wait(milliseconds):
    """Lets the app run for a while."""
    end = time.perf_counter() + milliseconds / 1000
    while time.perf_counter() < end:
        QCoreApplication.processEvents()
        time.sleep(0.001)


def run(qt, folder, part="all"):
    """part: "setup" for the setup and the pages around it, "practice" and "drive" for
    the mouse and the keys, "voice" for speech; that needs tests/voice in the current folder."""
    folder = Path(folder)
    folder.mkdir(parents=True, exist_ok=True)
    result = {"checks": {}, "error": None}
    try:
        real = PadHub()
        result["real_controllers"] = [p.name for p in real.poll()]
        real.close()
        Script(folder, result).run(part)
    except Exception:
        result["error"] = traceback.format_exc()
    result["ok"] = result["error"] is None and all(result["checks"].values())
    (folder / "result.json").write_text(json.dumps(result, indent=1), encoding="utf-8")
    QTimer.singleShot(0, qt.quit)
    qt.exec()
    return 0 if result["ok"] else 1


# What GP++ 0.1.0 saved for the first real user, wrong right stick included.
FIRST_USER = {"name": "USB Joystick", "look": "generic", "bindings": {
    **{c: {"kind": "button", "index": i} for i, c in enumerate(
        ("face_up", "face_right", "face_down", "face_left", "l1", "r1", "l2", "r2", "mid_left", "mid_right"))},
    "dpad_up": {"kind": "hat", "index": 0, "axis": 1, "sign": 1},
    "dpad_right": {"kind": "hat", "index": 0, "axis": 0, "sign": 1},
    "dpad_down": {"kind": "hat", "index": 0, "axis": 1, "sign": -1},
    "dpad_left": {"kind": "hat", "index": 0, "axis": 0, "sign": -1},
    "ls_x": {"kind": "axis", "index": 0, "released": 0.004, "pressed": 1.0},
    "ls_y": {"kind": "axis", "index": 1, "released": 0.004, "pressed": 1.0},
    "rs_x": {"kind": "axis", "index": 2, "released": 1.0, "pressed": 0.247},
    "rs_y": {"kind": "axis", "index": 3, "released": 0.004, "pressed": 1.0}}}


class Recording:
    """A microphone that hears a file, at the speed of real speech."""

    file = "write"

    def __init__(self):
        with wave.open(f"tests/voice/{self.file}.wav") as f:
            self.sound = np.frombuffer(f.readframes(f.getnframes()), "<i2").astype("f4") / 32768
        self.level, self.alive, self.pieces = 0.0, False, []

    def open(self):
        self.running = True
        threading.Thread(target=self.play, daemon=True).start()

    def play(self):
        start = time.perf_counter()
        for n, i in enumerate(range(0, len(self.sound), PIECE), 1):
            while time.perf_counter() - start < n * PIECE / RATE:
                time.sleep(0.004)
            if not self.running:
                return
            piece = self.sound[i:i + PIECE]
            self.alive, self.level = True, min(1.0, float(np.sqrt(np.mean(piece * piece))) * 8)
            self.pieces.append(piece)

    def close(self):
        self.running = False


class Probe(QRasterWindow):
    """Stands for any other program and writes down what reaches it."""

    def __init__(self):
        super().__init__()
        self.got, self.typed = [], ""
        self.setTitle("GP++ self-test")
        self.setFlag(Qt.WindowType.WindowStaysOnTopHint)
        room = self.screen().availableGeometry()
        self.setGeometry(room.x() + room.width() // 2 - 260, room.y() + 150, 520, 260)

    def paintEvent(self, _):
        p = QPainter(self)
        p.fillRect(0, 0, self.width(), self.height(), QColor("#e8eaf2"))
        p.drawText(24, 40, "GP++ self-test: some other program")

    def event(self, e):
        t, button = e.type(), {Qt.MouseButton.LeftButton: "left", Qt.MouseButton.RightButton: "right",
                               Qt.MouseButton.MiddleButton: "middle"}
        if t in (QEvent.Type.MouseButtonPress, QEvent.Type.MouseButtonDblClick):
            self.got.append(button[e.button()] + (" twice" if t == QEvent.Type.MouseButtonDblClick else ""))
        elif t == QEvent.Type.Wheel:
            x, y = e.angleDelta().x(), e.angleDelta().y()
            self.got.append("wheel " + ("up" if y > 0 else "down" if y else "left" if x > 0 else "right"))
        elif t in (QEvent.Type.KeyPress, QEvent.Type.KeyRelease) and not e.isAutoRepeat():
            try:
                key = Qt.Key(e.key()).name[4:]
            except ValueError:
                key = "?"
            if t == QEvent.Type.KeyPress and e.text() and not e.modifiers() & Qt.KeyboardModifier.ControlModifier:
                self.typed = self.typed[:-1] if key == "Backspace" else self.typed + e.text()
            if key not in ("Control", "Shift", "Alt"):
                m, up = e.modifiers(), t == QEvent.Type.KeyRelease
                with_ = [n for n, f in (("Ctrl", Qt.KeyboardModifier.ControlModifier),
                                        ("Shift", Qt.KeyboardModifier.ShiftModifier)) if m & f]
                self.got.append(("-" if up else "") + "+".join(with_ + [key]))
        return super().event(e)

    def take(self):
        got, self.got = self.got, []
        return got


class Script:
    def __init__(self, folder, result):
        self.folder, self.result, self.checks = folder, result, result["checks"]
        self.hub = FakeHub()
        settings = folder / "settings"
        for old in ("controllers.json", "settings.json", "commands.json", "apps.json", "log.txt"):
            (settings / old).unlink(missing_ok=True)
        settings.mkdir(parents=True, exist_ok=True)
        (settings / "settings.json").write_text('{"sound": "off"}', encoding="utf-8")  # a test is not to be heard
        self.app = App(self.hub, Store(settings))
        self.heard = []       # what would have been heard
        self.app.sounds.play = lambda name, *more, **how: self.heard.append(name)
        self.app.window.setFlag(Qt.WindowType.WindowStaysOnTopHint)
        self.app.eager = True
        self.windows = set()  # those that may get real input
        self.app.sender.guard = lambda: GetForegroundWindow() in self.windows

    # ---------- helpers ----------
    def until(self, test, seconds=5):
        end = time.perf_counter() + seconds
        while not test() and time.perf_counter() < end:
            wait(5)
        return bool(test())

    def steps(self, n):
        goal = self.app.ticks + n
        self.until(lambda: self.app.ticks >= goal)

    def screen(self, name=None):
        g = self.app.window.geometry()
        picture = self.app.window.screen().grabWindow(0, g.x(), g.y(), g.width(), g.height())
        if name:
            picture.save(str(self.folder / f"{name}.png"))
        return picture.toImage()

    def model_on_screen(self, name):
        """The red, green and blue buttons are where the 3D says they are."""
        image, r = self.screen(name), self.app.window.devicePixelRatio()
        seen = {}
        for control, channel in (("face_right", 0), ("face_up", 1), ("face_left", 2)):
            x, y = self.app.on_screen(control)
            around = [i / 4 * 0.36 * self.app.reach for i in range(-4, 5)]
            spots = [image.pixelColor(int((x + a) * r), int((y + b) * r)).getRgb()[:3] for a in around for b in around]
            c = seen[control] = max(spots, key=lambda c: max(c) - min(c))  # beside the printed mark and the reflections
            if c[channel] != max(c) or max(c) - min(c) < 50:
                self.result.setdefault("wrong_colours", {})[name] = seen
                return False
        return True

    def press(self, control, amount=1.0):
        self.hub.pad.set(control, amount)
        self.steps(2)
        self.hub.pad.set(control, 0.0)
        self.steps(2)

    def check(self, name, ok):
        self.checks[name] = bool(ok)

    # ---------- with the real mouse ----------
    def mouse(self, window):
        """Where the real mouse is, inside a window."""
        put = self.app.sender.put
        x, y = cursor()
        if put and math.hypot(x - put[-1][0], y - put[-1][1]) > 40 and self.steering:
            raise RuntimeError("someone else moved the mouse")
        self.steering = bool(put)
        left, top, *_ = client_area(int(window.winId())) or (0, 0)
        r = window.devicePixelRatio()
        return (x - left) / r, (y - top) / r

    def steer_to(self, goal, window=None, close=5.0, seconds=6):
        """Pushes the pretend stick until the real mouse is there, as a person would."""
        self.steps(3)  # the screen shows the new goal first
        pad, end, self.steering = self.hub.pad, time.perf_counter() + seconds, False
        while time.perf_counter() < end:
            (x, y), (gx, gy) = self.mouse(window or self.app.window), goal()
            far = math.hypot(gx - x, gy - y)
            if far < close:
                break
            push = min(1.0, 0.27 + far / 260)
            pad.set("ls_x", (gx - x) / far * push)
            pad.set("ls_y", (gy - y) / far * push)
            wait(8)
        pad.set("ls_x", 0.0)
        pad.set("ls_y", 0.0)
        wait(40)
        return far < close * 2

    def say_it(self, layer=None, seconds=None):
        """Holds the button while the recording plays."""
        pad, app = self.hub.pad, self.app
        if GetForegroundWindow() not in self.windows:
            raise RuntimeError("another window came to the front; somebody uses the PC")
        app.speech.voice.mic_kind = Recording
        if layer:
            pad.set(layer, 1.0)
            wait(60)
        pad.set("r2", 1.0)
        length = len(Recording().sound) / RATE
        self.until(lambda: app.speech.voice.state == "listening", 2)
        wait(int((seconds or length + 0.1) * 1000))
        pad.set("r2", 0.0)
        wait(60)
        if layer:
            pad.set(layer, 0.0)

    def in_front(self, window):
        self.windows = {int(window.winId())}
        window.requestActivate()
        if not self.until(lambda: GetForegroundWindow() in self.windows, 0.5):  # Windows guards the front
            bring(int(window.winId()))
        return self.until(lambda: GetForegroundWindow() in self.windows, 3)

    def whole_screen(self, name):
        self.app.window.screen().grabWindow(0).save(str(self.folder / f"{name}.png"))

    # ---------- the run ----------
    def run(self, part):
        if part in ("practice", "drive", "voice"):
            self.quick_start()
        else:
            self.intro()
            self.setup_with_the_light_off()
        spoken = ["speak", "order"]
        if part in ("all", "practice"):
            self.practice([task for task in TASKS if task not in spoken])
        if part == "voice":
            self.practice(spoken)
        if part == "drive":
            self.app.settings["practiced"] = True
        if part in ("all", "drive"):
            self.driving()
        if part in ("all", "voice"):
            self.talking()
        if part in ("all", "setup"):
            self.home()
            self.fix_one_button()
            self.check_page()
            self.stop_halfway()
            self.first_user()
            self.other_controllers()
        self.app.window.hide()
        self.app.close()

    def quick_start(self):
        app, self.hub.pad = self.app, FakePad("dinput")
        app.show()
        self.until(lambda: app.scene, 15)
        app.scale = 0.62
        app.go("skipintro")
        self.until(lambda: app.page == "found", 2)
        app.go("setup")
        self.steps(4)  # nobody presses in the very same moment
        for step in STEPS:
            assert self.until(lambda: app.page == "setup" and app.setup.step == step, 2), f"no setup at {step}"
            self.press(step)
        assert self.until(lambda: app.page == "done", 2), f"setup stopped at {app.setup.step}"

    def intro(self):
        app = self.app
        app.show()
        assert self.until(lambda: app.scene or app.failed, 15), "3D did not start"
        if app.failed:
            raise RuntimeError(app.failed)
        self.result["graphics"] = app.ctx.info["GL_RENDERER"]
        for i, at in enumerate((1.4, 3.6), 1):
            self.until(lambda: app.clock > at)
            self.screen(f"1-intro-{i}")
        self.check("the loudspeaker is open and takes sounds", self.loudspeaker_works())
        self.check("intro ends on its own", self.until(lambda: app.page == "connect"))
        first, start = app.frames, time.perf_counter()
        wait(1500)
        self.result["fps"] = round((app.frames - first) / (time.perf_counter() - start), 1)
        self.result["resolution"] = app.scale
        self.result["screen_hz"] = round(app.window.screen().refreshRate())
        app.scale = 0.62  # the rest is about what is shown, not how finely
        self.check("3D is on the real screen", self.model_on_screen("2-connect"))
        app.window.showMaximized()
        wait(750)
        self.check("3D is on the real screen, maximized", self.model_on_screen("2-connect-maximized"))
        app.window.showNormal()
        wait(300)

    def loudspeaker_works(self):
        """Plays a sound at no volume at all, and sees that it comes to an end."""
        sounds = self.app.sounds
        if not sounds.ready.wait(5) or not sounds.engine:
            return False
        sounds.engine.volume(0.0)
        ticket = sounds.engine.play(sounds.samples["press"], 1.0, 1.0, 1.0)
        return sounds.engine.playing(ticket) and self.until(lambda: not sounds.engine.playing(ticket), 3)

    def guide_is_complete(self, step):
        """Every step says what to do, where it is and what it is for, and points at it."""
        ui, ask = self.app.shown, T.STEPS[step]
        ring = self.app.window.rootObject().findChild(QObject, "target")
        x = self.app.on_screen(PART[step])[0]
        return ui["ask"] == ask[0] and ui["how"] == ask[1] and ui["prints"] == T.PRINTED.get(step, []) and ui["job"] == T.JOBS[step] \
            and ui["count"] == f"{STEPS.index(step) + 1} / {len(STEPS)}" and ui["current"] == STEPS.index(step) \
            and ring.property("opacity") > 0.9 and abs(ring.property("x") - x) < 14 \
            and ui["hint"] == ("in" if step not in STICKS else "right" if step.endswith("x") else "down")

    def setup_with_the_light_off(self):
        """The way it went wrong for the first real user: Analog light off."""
        app, hub = self.app, self.hub
        hub.pad = FakePad("dinput", analog=False)
        self.check("controller is found", self.until(lambda: app.page == "found"))
        wait(500)
        self.screen("3-found")
        self.press("face_down")
        self.check("any button starts the setup", self.until(lambda: app.page == "setup"))
        wait(750)
        self.screen("4-setup-ls_x")
        self.press("ls_x")
        self.check("dark Analog light is noticed at step 1", self.until(lambda: app.light_needed, 2)
                   and app.shown["ask"] == T.LIGHT and app.setup.step == "ls_x")
        wait(750)
        self.screen("4-setup-light")
        ring = app.window.rootObject().findChild(QObject, "target")
        self.check("the Analog button is pointed at", ring.property("opacity") > 0.9
                   and abs(ring.property("x") - app.on_screen("analog")[0]) < 14)
        hub.pad.set_light(True)
        self.check("switching the light on is noticed at once", self.until(lambda: not app.light_needed, 1)
                   and app.shown["ask"] == T.STEPS["ls_x"][0] and app.shown["good"] == T.LIGHT_ON_SHORT)
        wait(500)
        self.screen("4-setup-light-on")

        guided, pictures = [], {"ls_y", "l3", "face_up", "dpad_right", "l1", "l2", "mid_left"}
        for step in STEPS:
            if not self.until(lambda: app.page != "setup" or app.setup.step == step, 3) or app.page != "setup":
                break
            if step != "ls_x":
                self.until(lambda: self.guide_is_complete(step), 2)
                guided.append(self.guide_is_complete(step))
            if step in pictures:
                wait(550)
                self.screen(f"4-setup-{step}")
            if step == "face_up":
                self.press("dpad_up")
                self.check("a wrong press is explained", app.setup.problem == ("button",) and app.shown["noteBad"]
                           and app.setup.step == step)
                wait(500)
                self.screen("4-setup-wrong")
            if step == "face_down":
                self.press("face_up")
                self.check("a used button is explained", app.setup.problem == ("used", "face_up"))
                wait(500)
                self.screen("4-setup-used")
            if step == "dpad_down":
                pad, hub.pad = hub.pad, None
                self.check("unplugging keeps the setup open",
                           self.until(lambda: not app.present) and app.page == "setup")
                hub.pad = pad
                self.until(lambda: app.present)
                self.steps(3)
            if step == "l3":
                app.active -= 60  # as if nothing had happened for a while
                self.steps(3)
                self.check("waiting long brings help", app.shown["note"] == T.nothing_happens(step))
                app.active = app.now
            if step == "rs_x":  # held still for a while, as people do
                hub.pad.set(step, 1.0)
                wait(700)
                self.check("a held stick waits", app.setup.step == step)
            self.press(step)
        self.result["guided"] = guided
        self.check("the setup can be heard: what is set, what was wrong, and the end", {"plug", "good", "wrong", "on"} <= set(self.heard)
                   and self.heard.count("good") == 20 and self.until(lambda: self.heard[-1] == "done", 1))
        self.check("all 19 other steps have a full instruction", len(guided) == 19 and all(guided))
        assert app.page == "done", f"setup stopped at {app.setup.step}, {app.setup.problem}"
        self.check("all 20 controls are set", sorted(app.bindings) == sorted(STEPS) and not app.missing)
        self.check("they are saved", sorted(app.store.load("fake-dinput")["bindings"]) == sorted(STEPS))
        wait(500)
        self.screen("5-done")

    def practice(self, tasks):
        """Tasks of the practice page, done with the real mouse, real keys and recorded speech."""
        app, pad, window, over = self.app, self.hub.pad, self.app.window, self.app.overlay
        self.check("after the setup, practice is proposed", self.until(lambda: app.page == "home")
                   and window.rootObject().findChild(QObject, "homeTiles").property("chosen") == 1)
        wait(700)
        self.screen("5-home-first")
        if not self.in_front(window):
            raise RuntimeError("another window is in front; the practice needs the real mouse")
        self.press("face_down")
        self.until(lambda: app.page == "practice", 1)
        app.practice.steps = list(tasks)
        self.steps(3)
        play, seen = window.rootObject().findChild(QObject, "play"), []
        p = app.practice

        def aim():
            point = play.property("aim")
            return point.x(), point.y()

        def goes_on(count):
            return self.until(lambda: p.count > count or p.won is not None, 2)

        for task in tasks:
            self.until(lambda: p.step == task and p.won is None, 3)
            wait(420)
            ui, n = app.shown, p.at + 1
            seen.append([ui["ask"], ui["how"], ui["combo"]] == [*T.PRACTICE[task], COMBOS[task]] and ui["count"] == f"{n} / {len(tasks)}"
                        and ui["targetOn"])
            wait(330)
            self.screen(f"p{n:02d}-{task}")
            for turn in range(p.need):
                if task in ("move", "click"):
                    self.steer_to(aim)
                    if task == "click":
                        self.press("face_down")
                elif task == "slow":
                    self.steer_to(aim, close=60.0)
                    pad.set("l2", 1.0)
                    if turn == 0:  # the mistake everyone makes: L2 still held makes it a right click
                        self.steer_to(aim, close=3.0, seconds=9)
                        self.press("face_down")
                        self.check("practice explains a mistake", self.until(lambda: p.problem == "right", 1)
                                   and self.until(lambda: app.shown["note"] == T.practice_problem("slow", "right"), 1))
                        wait(450)
                        self.screen("p03-slow-mistake")
                    self.steer_to(aim, close=3.0, seconds=9)
                    pad.set("l2", 0.0)
                    wait(60)
                    self.press("face_down")
                elif task == "drag":
                    self.steer_to(aim)
                    pad.set("face_down", 1.0)
                    self.until(lambda: p.grabbed, 1)
                    self.steer_to(aim)
                    pad.set("face_down", 0.0)
                elif task == "right":
                    self.steer_to(aim)
                    pad.set("l2", 1.0)
                    wait(60)
                    self.press("face_down")
                    pad.set("l2", 0.0)
                elif task == "double":
                    self.steer_to(aim)
                    self.press("l3")
                elif task == "scroll":
                    middle, end = play.property("aim").y(), time.perf_counter() + 6
                    box = window.height() - (78 + 144) * window.rootObject().property("u")
                    while p.won is None and time.perf_counter() < end:
                        off = aim()[1] - box
                        push = min(1.0, max(0.3, abs(off) / 260)) if abs(off) > 12 else 0.0
                        pad.set("rs_y", math.copysign(push, off))
                        wait(8)
                    pad.set("rs_y", 0.0)
                    self.result["scrolled"] = round(middle - aim()[1])
                elif task == "keys":
                    for _ in range(8):
                        before, way = p.count, p.wanted(1)
                        self.press(way)
                        self.steps(3)
                        if p.count > before or p.won is not None:
                            break
                elif task == "approve":
                    self.press("face_left")
                    self.check("practice explains that a tap is not enough", self.until(lambda: p.problem == "tap", 1) and p.won is None)
                    wait(450)
                    self.whole_screen(f"p{n:02d}-approve-tap")
                    pad.set("face_left", 1.0)
                    wait(350)
                    self.whole_screen(f"p{n:02d}-approve-hold")
                    self.until(lambda: p.won is not None, 1)
                    pad.set("face_left", 0.0)
                elif task in ("menu", "prompts"):
                    pad.set("l2", float(task == "prompts"))
                    wait(60)
                    self.press("face_up")
                    pad.set("l2", 0.0)
                    self.until(lambda: over.shown["menu"] != "", 1)
                    if task == "menu":  # with the stick, as a person would
                        angle = math.radians(over.shown["goal"] * 45)
                        pad.set("ls_x", 0.9 * math.sin(angle))
                        pad.set("ls_y", -0.9 * math.cos(angle))
                        wait(60)
                        self.until(lambda: over.shown["chosen"] == over.shown["goal"], 1)
                        pad.set("ls_x", 0.0)
                        pad.set("ls_y", 0.0)
                    else:
                        self.press("dpad_down")
                    wait(400)
                    if turn == 0:
                        self.whole_screen(f"p{n:02d}-{task}-open")
                    self.press("face_down")
                elif task in ("speak", "order"):
                    Recording.file = "write" if task == "speak" else "chrome"
                    self.say_it("l2" if task == "order" else None)
                    self.until(lambda: p.won is not None, 6)
                    wait(300)
                    self.screen(f"p{n:02d}-{task}-heard")
                elif task == "hints":
                    self.press("mid_right")
                    if turn == 0:
                        wait(700)
                        self.whole_screen("p09-hints-open")
                        self.check("the list of buttons opens", app.overlay.hints.isVisible())
                elif task == "pause":
                    pad.set("mid_right", 1.0)
                    wait(600)
                    if turn == 0:
                        self.screen("p10-pause-half")
                    self.until(lambda: p.count > turn, 1.5)
                    pad.set("mid_right", 0.0)
                    if turn == 0:
                        at = cursor()
                        pad.set("ls_x", 1.0)
                        wait(250)
                        pad.set("ls_x", 0.0)
                        self.check("paused means that nothing moves", cursor() == at)
                        self.whole_screen("p10-pause-stopped")
                goes_on(turn)
            self.result.setdefault("practice", {})[task] = p.won is not None or p.step != task or p.done
        self.check("every practice step has its full instruction", len(seen) == len(tasks) and all(seen))
        self.check("all practice tasks work with the real mouse and keys", all(self.result["practice"].values()))
        self.check("practice ends with praise and is remembered", self.until(lambda: app.page == "done", 2)
                   and app.settings["practiced"] and app.shown is not None)
        wait(500)
        self.screen("p11-done")
        self.windows = set()

    def driving(self):
        """The controller works in another program, and always lets go."""
        app, pad, window = self.app, self.hub.pad, self.app.window
        self.until(lambda: app.page == "home", 4)
        wait(300)
        self.check("then driving the PC is proposed", window.rootObject().findChild(QObject, "homeTiles").property("chosen") == 0)
        probe = Probe()  # lies right behind GP++, so Windows puts it in front when GP++ goes down
        probe.show()
        wait(300)
        self.in_front(window)
        self.press("face_down")
        self.check("driving starts", self.until(lambda: app.page == "driving" and app.driver.status == "on", 1))
        wait(700)
        self.screen("d1-started")
        down = Qt.WindowState.WindowMinimized
        self.check("GP++ goes out of the way", self.until(lambda: window.windowStates() & down, 5) and app.page == "home")
        if not self.in_front(probe):
            raise RuntimeError("another window is in front; driving cannot be tested")
        wait(300)
        for control in ("face_up", "dpad_down", "dpad_left", "face_down", "face_right", "face_right"):  # before the mouse was ever moved
            self.press(control)
        self.check("what is pressed in another program does nothing in GP++", app.wish == "on" and app.page == "home" and probe.take() == [])
        self.check("the mouse reaches another program", self.steer_to(lambda: (300, 150), probe))

        plain = {"face_down": ["left"], "r3": ["middle"], "l3": ["left", "left", "left twice"], "face_left": ["Return", "-Return"],
                 "face_right": ["Escape", "-Escape"], "dpad_up": ["Up", "-Up"], "dpad_right": ["Right", "-Right"],
                 "dpad_down": ["Down", "-Down"], "dpad_left": ["Left", "-Left"]}
        with_l2 = {"face_down": ["right"], "face_left": ["Shift+Return", "-Shift+Return"],
                   "face_right": ["Backspace", "-Backspace"], "dpad_up": ["Ctrl+C", "-Ctrl+C"],
                   "dpad_down": ["Ctrl+V", "-Ctrl+V"], "dpad_left": ["Ctrl+Z", "-Ctrl+Z"],
                   "dpad_right": ["Ctrl+Y", "-Ctrl+Y"], "mid_left": ["Ctrl+A", "-Ctrl+A"],
                   "r1": ["Ctrl+Tab", "-Ctrl+Tab"], "l1": ["Ctrl+Shift+Backtab", "-Ctrl+Shift+Backtab"]}
        wrong = {}
        for layer, expected in ((1, plain), (2, with_l2)):
            pad.set("l2", float(layer == 2))
            wait(60)
            for control, events in expected.items():
                if (layer, control) == (1, "l3"):
                    wait(600)  # not taken together with the click before
                probe.take()
                pad.set(control, 1.0)
                wait(50)
                pad.set(control, 0.0)
                self.until(lambda: len(probe.got) >= len(events), 0.6)
                wait(30)
                got = probe.take()
                if got != events:
                    wrong[f"{layer} {control}"] = got
            if layer == 2:
                pad.set("dpad_up", 1.0)
                wait(450)
                self.whole_screen("d2-copy")
                self.check("Copy is said on screen", app.overlay.shown["words"] == "Copy")
                pad.set("dpad_up", 0.0)
        pad.set("l2", 0.0)
        self.result["wrong_inputs"] = wrong
        self.check("every click and key arrives in another program", not wrong)

        waits = []
        for i in range(12):  # how long from the finger to the other program
            probe.take()
            wait(40 + 7 * i)
            start = time.perf_counter()
            pad.set("dpad_up", 1.0)
            self.until(lambda: probe.got, 0.5)
            waits.append((time.perf_counter() - start) * 1000)
            pad.set("dpad_up", 0.0)
            wait(30)
        self.result["button_ms"] = [round(sorted(waits)[6], 1), round(max(waits), 1)]  # usual, worst
        self.check("a press arrives within 50 ms", sorted(waits)[-2] < 50)

        wheel = {}
        for stick, way in (("rs_y", 1.0), ("rs_y", -1.0), ("rs_x", 1.0), ("rs_x", -1.0)):
            probe.take()
            pad.set(stick, way)
            wait(260)
            pad.set(stick, 0.0)
            wait(60)
            got = probe.take()
            wheel[f"{stick} {way:+.0f}"] = [len(got), sorted(set(got))]
        self.result["wheel"] = wheel
        self.check("scrolling goes the right way", [w[1] for w in wheel.values()]
                   == [["wheel down"], ["wheel up"], ["wheel right"], ["wheel left"]])

        self.round_menu(probe)
        probe.hide()
        self.permission()
        self.lists()
        probe.show()
        self.in_front(probe)
        probe.take()
        pad.set("dpad_down", 1.0)
        self.until(lambda: "Down" in probe.got, 1)
        self.hub.pad = None
        self.check("unplugging lets go of a held key", self.until(lambda: probe.got[-1:] == ["-Down"], 1)
                   and self.until(lambda: app.overlay.shown["words"] == T.GONE, 1))
        wait(400)
        self.whole_screen("d3-gone")
        pad.set("dpad_down", 0.0)
        self.hub.pad = pad
        self.check("plugged in again, it goes on", self.until(lambda: app.driver.status == "on", 2))
        pad.set_light(False)
        for _ in range(2):
            self.press("dpad_right")
        self.check("without the Analog light it stops", self.until(lambda: app.driver.status == "light", 1))
        wait(500)
        self.whole_screen("d4-light")
        pad.set_light(True)
        self.press("dpad_up")
        self.check("and goes on with it", self.until(lambda: app.driver.status == "on", 1))
        probe.close()

        window.showNormal()
        self.check("GP++ comes back", self.in_front(window) and self.until(lambda: app.shown["title"] == T.RUNNING[0], 1))
        wait(700)
        self.screen("d5-home-running")
        tiles = window.rootObject().findChild(QObject, "homeTiles")
        self.check("its tiles can be clicked with the driven mouse",
                   self.steer_to(lambda: (tiles.property("x") + 60, tiles.property("y") + 40)))
        self.press("face_down")
        self.check("and driving can be stopped there", self.until(lambda: app.wish == "off" and app.driver.status == "off", 1)
                   and app.page == "home" and not app.overlay.pill.isVisible())
        self.check("nothing stays pressed", not app.driver.control.keys)
        self.result["refused_inputs"] = app.sender.refused
        self.windows = set()

    def round_menu(self, probe):
        """It opens, has the stick for itself, does one thing and gives everything back."""
        app, pad, over = self.app, self.hub.pad, self.app.overlay
        self.check("the bar says which program is in front", self.until(lambda: over.shown["app"] == app.front.now().name != "", 1))
        probe.take()
        at, start = cursor(), time.perf_counter()
        pad.set("face_up", 1.0)
        self.until(lambda: over.shown["menu"] == "ring", 1)
        self.check("everything in it can be used", all(e[3] is True and e[4] is False for e in over.shown["ring"]))
        self.result["menu_ms"] = round((time.perf_counter() - start) * 1000)
        pad.set("face_up", 0.0)
        self.check("the round menu opens within 0.2 s", self.result["menu_ms"] < 200 and over.rings.isVisible())
        pad.set("ls_x", 1.0)
        self.check("the stick chooses in it", self.until(lambda: over.shown["chosen"] == 2, 1))
        wait(500)
        self.whole_screen("d5-ring")
        self.press("face_down")
        self.check("a choice reaches the program", self.until(lambda: probe.got == ["Ctrl+S", "-Ctrl+S"], 1) and over.shown["menu"] == "")
        self.check("and the mouse stays where it was", cursor() == at)
        pad.set("ls_x", 0.0)
        wait(60)
        probe.take()
        self.press("face_up")
        for arrow in ("dpad_down", "dpad_left"):  # to the menu of Windows
            self.press(arrow)
        self.press("face_down")
        self.check("the menu of Windows opens from it", self.until(lambda: over.shown["menuTitle"] == T.PC_MENU, 1))
        wait(500)
        self.whole_screen("d5-ring-pc")
        self.press("face_right")
        self.check("Esc goes back", self.until(lambda: over.shown["menuTitle"] != T.PC_MENU, 1) and over.shown["menu"] == "ring")
        self.press("face_right")
        self.check("and then closes it, and nothing was sent", self.until(lambda: over.shown["menu"] == "", 1) and probe.take() == [])
        self.check("the round menu can be heard", {"menu", "note2", "note4", "shut"} <= set(self.heard))
        self.press("face_up")
        self.hub.pad = None
        self.check("unplugging closes the menu", self.until(lambda: over.shown["menu"] == "" and app.driver.control.menu is None, 1))
        self.hub.pad = pad
        self.until(lambda: app.driver.status == "on", 2)

    def pretend(self, buttons, name):
        """A program with real buttons that GP++ takes for another one, by its file name."""
        app = self.app
        fake = FakeProgram(buttons, "GP++ self-test", (300, 420, 1000, 420), front=True)
        app.front.watcher.look = lambda window: look_at(window)._replace(**{"path": f"C:\\{name}.exe"} if window == fake.handle else {})
        self.windows = {fake.handle}
        bring(fake.handle)
        if not self.until(lambda: GetForegroundWindow() == fake.handle, 3):
            raise RuntimeError("another window is in front; pressing buttons cannot be tested")
        fake.focus()
        self.check(f"it is taken for {name}", self.until(lambda: app.overlay.shown["app"] == name, 2))
        return fake

    def permission(self):
        """A program asks for permission. Only holding the Enter button says yes."""
        app, pad, over = self.app, self.hub.pad, self.app.overlay
        ask = ("Allow once", "Deny")
        fake = self.pretend([("Allow once", 520, 60, 190, 50), ("Deny", 300, 60, 190, 50), ("Scheduled", 40, 60, 190, 50)], "Claude")
        for name in ask:
            fake.show(name, False)
        wait(300)
        waits = []
        for _ in range(5):
            fake.take()
            start = time.perf_counter()
            pad.set("face_left", 1.0)
            self.until(lambda: fake.keys, 1)
            waits.append((time.perf_counter() - start) * 1000)
            pad.set("face_left", 0.0)
            wait(60)
        self.result["looked_enter_ms"] = [round(v) for v in waits]
        self.check("Enter still arrives where programs may ask", fake.keys == [13] and sorted(waits)[2] < 250)

        for name in ask:
            fake.show(name)
        self.check("a question is noticed by itself", self.until(lambda: over.shown["kind"] == "ask", 3) and over.shown["no"] == "Deny")
        wait(500)
        self.whole_screen("d6-question")
        fake.take()
        self.press("face_left")
        wait(500)
        self.whole_screen("d6-question-tap")
        self.check("a tap answers nothing and says why", fake.take() == ([], []) and over.shown["words"] == T.ONLY_HOLD.format(name="Allow once"))
        start = time.perf_counter()
        pad.set("face_left", 1.0)
        wait(230)
        picture = self.app.window.screen().grabWindow(0)
        pad.set("face_left", 0.0)
        self.result["let_go_ms"] = round((time.perf_counter() - start) * 1000)
        picture.save(str(self.folder / "d6-question-hold.png"))  # only now: on a busy PC that takes longer than the half second
        wait(500)
        self.check("let go too early, nothing happens", fake.take() == ([], []))
        start = time.perf_counter()
        pad.set("face_left", 1.0)
        pressed = self.until(lambda: fake.pressed, 2)
        self.result["approve_ms"] = round((time.perf_counter() - start) * 1000)
        for name in ask:
            fake.show(name, False)
        wait(700)
        pad.set("face_left", 0.0)
        self.check("holding Enter presses the button for a yes, once", pressed and fake.take() == (["Allow once"], [])
                   and 500 <= self.result["approve_ms"] < 1100)
        self.check("then the bar is back to normal", self.until(lambda: over.shown["kind"] == "on", 4))
        self.check("a question, holding and a yes can be heard", {"asks", "hold", "yes"} <= set(self.heard))

        for name in ask:
            fake.show(name)
        self.until(lambda: over.shown["kind"] == "ask", 3)
        self.press("face_right")
        self.check("Esc presses the button for a no", self.until(lambda: fake.pressed == ["Deny"], 1) and fake.take()[1] == [])
        for name in ask:
            fake.show(name, False)
        self.until(lambda: app.front.question is None and over.shown["kind"] != "ask", 4)
        fake.focus()  # it was on the button that is gone now
        self.press("face_right")
        self.check("and without a question Esc is Esc", self.until(lambda: fake.keys == [27], 1))

        fake.take()
        self.press("face_up")
        pad.set("ls_x", 1.0)
        self.until(lambda: app.front.buttons is not None and over.shown["chosen"] == 2, 2)
        pad.set("ls_x", 0.0)
        wait(350)
        self.whole_screen("d6-menu-button")
        self.check("what is not on the screen is grey in the menu", [e[3] for e in over.shown["ring"]] == [True, True, True, False, True, True, True, False])
        self.press("face_down")
        self.check("the menu presses a button of the program", self.until(lambda: fake.pressed == ["Scheduled"], 2))
        fake.close()
        self.windows = set()

    def lists(self):
        """All buttons of a program, one of them put into the round menu, one that only has a picture, and saved prompts."""
        app, pad, over = self.app, self.hub.pad, self.app.overlay
        fake = self.pretend([("New", 40, 60, 190, 50), ("", 260, 60, 50, 50), ("Send", 340, 60, 190, 50)], "Editor")

        def open_list():
            self.press("face_up")
            self.press("dpad_left")
            self.press("face_down")
            return self.until(lambda: over.shown["menu"] == "rows" and len(over.shown["rows"]) > 2, 3)
        self.check("the list of all buttons opens", open_list())
        names = [row[0] for row in over.shown["rows"]]
        self.result["list"] = names
        self.check("with every button of the program", names[:3] == ["New", T.NO_NAME, "Send"] and names[-1] == T.SHOW_IT)
        self.press("dpad_down")
        self.press("dpad_down")
        self.until(lambda: over.shown["chosen"] == 2, 1)
        wait(400)
        self.whole_screen("d7-list")
        self.check("a frame shows which button is meant", over.framed.isVisible() and over.framed.box == app.front.rows[2].box)
        self.press("face_down")
        self.check("the click presses it", self.until(lambda: fake.pressed == ["Send"], 2) and over.shown["menu"] == "")

        open_list()
        self.press("face_left")   # Enter: into the round menu
        self.check("a place in the round menu is asked for", self.until(lambda: over.shown["menuTitle"] == T.WHERE, 1))
        self.press("dpad_up")
        wait(350)
        self.whole_screen("d7-place")
        self.press("face_down")
        wait(300)
        fake.take()
        self.press("face_up")
        self.until(lambda: app.front.buttons is not None, 2)
        self.press("dpad_up")
        wait(350)
        self.whole_screen("d7-own")
        self.check("then it is in there", over.shown["ring"][0][0] == "New" and over.shown["ring"][0][4] is True)
        self.press("face_down")
        self.check("and works from there", self.until(lambda: fake.pressed == ["New"], 2))

        fake.take()
        open_list()
        self.press("dpad_up")
        for _ in range(4):
            self.press("r1")   # to the last line
        self.press("face_down")
        self.check("a button can be shown with the mouse", self.until(lambda: over.shown["kind"] == "point", 1))
        left, top = client_area(fake.handle)[:2]
        r = app.window.devicePixelRatio()
        window = SimpleNamespace(winId=lambda: fake.handle, devicePixelRatio=lambda: r)
        self.steer_to(lambda: (285 / r, 85 / r), window)
        wait(200)
        self.whole_screen("d7-point")
        self.check("the frame is on the one below the mouse", over.framed.box == (left + 260, top + 60, left + 310, top + 110))
        self.press("face_down")
        self.check("it is not pressed then, but asked for its name", self.until(lambda: over.shown["menuTitle"] == T.WHAT_NAME, 1)
                   and fake.take() == ([], []))
        wait(350)
        self.whole_screen("d7-name")
        self.press("face_down")
        self.check("and is the first in the list from now on", self.until(lambda: over.shown["rows"][0][0] == T.BUTTON_NUMBER.format(1), 1))
        self.press("face_down")
        self.check("where it can be pressed", self.until(lambda: fake.pressed == [""], 2))

        app.speech.mine.add("review it", "text", "Review this code.")
        fake.take()
        fake.focus(box=True)
        pad.set("l2", 1.0)
        wait(60)
        self.press("face_up")
        pad.set("l2", 0.0)
        self.check("the saved prompts open", self.until(lambda: over.shown["menuTitle"] == T.PROMPTS, 1))
        wait(350)
        self.whole_screen("d8-prompts")
        self.press("face_down")
        self.check("the chosen one is written, not sent", self.until(lambda: fake.text() == "Review this code. ", 3) and fake.take() == ([], []))
        wait(200)
        self.whole_screen("d8-written")
        fake.close()
        self.windows = set()

    def talking(self):
        """Speech from recordings, through the real model, into another program."""
        app, pad, window, s = self.app, self.hub.pad, self.app.window, self.app.speech
        self.until(lambda: app.page == "home", 4)
        self.check("the speech model is there", s.there)
        self.result["model"] = "in the folder voice" if s.voice.ear.path.is_file() else "inside GP++.exe"
        opened, real = [], doer.P.start
        doer.P.start = lambda program: opened.append(program.name) or "new"  # nothing is really opened
        app.go("voice")
        self.check("the voice page lists the programs", self.until(lambda: len(s.catalog.programs) > 5, 9)
                   and self.until(lambda: len(app.shown["rows"]) > 30, 1))
        wait(700)
        self.screen("v1-page")
        if not self.in_front(window):
            raise RuntimeError("another window is in front; voice cannot be tested")
        Recording.file = "write"
        self.say_it()
        line = "login page ka button blue color mein change karo"
        self.check("the page shows what was said", self.until(lambda: app.shown["heard"] == line, 8))
        self.press("dpad_down")
        self.press("face_left")
        self.check("a command can be switched off with the arrows and Enter", self.until(lambda: len(s.mine.off) == 1, 1))
        off = next(iter(s.mine.off), "")
        self.screen("v2-tried")
        app.go("change " + off)
        app.go("add")
        wait(500)
        fields = [window.rootObject().findChild(QObject, n) for n in ("sayField", "whatField")]
        self.say_it()
        self.check("speech fills a field", self.until(lambda: fields[0].property("text").strip() == line, 8))
        fields[1].setProperty("text", "This is my saved prompt.")
        wait(200)
        self.screen("v3-make")
        app.go("save")
        self.check("an own command is saved", app.page == "voice" and s.phrases.get(line) and s.phrases[line].kind == "text")
        app.go("back")
        self.steps(2)

        probe = Probe()
        probe.show()
        wait(300)
        self.in_front(window)
        app.go("drive")
        down = Qt.WindowState.WindowMinimized
        self.until(lambda: window.windowStates() & down, 6)
        if not self.in_front(probe):
            raise RuntimeError("another window is in front; voice cannot be tested")
        app.speech.voice.mic_kind = Recording
        pad.set("r2", 1.0)
        self.until(lambda: s.voice.state == "listening", 2)
        wait(1500)
        self.whole_screen("v4-listening")
        self.check("the bar shows that it listens", app.overlay.shown["mic"] == "listening")
        wait(2700)
        self.result["still_in_front"] = GetForegroundWindow() in self.windows
        pad.set("r2", 0.0)
        start = time.perf_counter()
        self.check("speech is typed into another program", self.until(lambda: probe.typed == line + " ", 9))
        self.result["typed"], self.result["typed_after_s"] = probe.typed, round(time.perf_counter() - start, 2)
        wait(250)
        self.whole_screen("v5-typed")
        self.press("r2")
        self.check("a tap takes it back", self.until(lambda: probe.typed == "", 3))

        self.say_it()
        wait(60)
        self.windows = set()
        window.showNormal()  # another window comes in between
        self.in_front(window)
        self.check("nothing is typed into the wrong window", self.until(lambda: [t for _, t in s.waiting] == [line], 9)
                   and probe.typed == "")
        window.showMinimized()
        self.in_front(probe)
        self.press("r2")
        self.check("a tap writes it in the right one", self.until(lambda: probe.typed == line + " ", 3))

        self.press("r2")
        self.until(lambda: probe.typed == "", 3)
        if s.voice.scribe.path.exists():  # GP++.exe alone does not have the large model
            self.check("the careful model is there", s.voice.scribe.there)
            Recording.file = "noisy"  # the same sentence in a noisy room
            self.say_it()
            self.until(lambda: probe.typed != "", 9)
            start, first = time.perf_counter(), probe.typed
            self.check("a wrong word corrects itself", self.until(
                lambda: probe.typed.lower().replace(".", "") == line + " ", 15) and first.strip() != line)
            self.result["corrected"] = [first, probe.typed, round(time.perf_counter() - start, 1)]
            self.whole_screen("v7-corrected")

        for file, wanted in (("tab", "Ctrl+T"), ("other", None), ("chrome", None)):
            Recording.file = file
            probe.take()
            self.say_it("l2")
            if wanted:
                self.check("a spoken command reaches the program", self.until(lambda: wanted in probe.got, 8))
            elif file == "other":
                self.until(lambda: app.overlay.shown["kind"] == "warn", 16)
                self.check("other talk does nothing", probe.take() == [] and not opened)
                self.whole_screen("v6-not-understood")
            else:
                self.check("a spoken command opens a program", self.until(lambda: opened == ["Google Chrome"], 8))
        self.name_by_voice(probe)
        self.result["refused_inputs"] = app.sender.refused
        doer.P.start = real
        self.check("no spoken word is in the log", "login" not in app.log.path.read_text(encoding="utf-8").split("programs can")[-1])
        probe.close()
        app.go("stop")
        window.showNormal()
        self.in_front(window)
        app.go("stop")
        self.steps(3)
        self.windows = set()

    def name_by_voice(self, probe):
        """A button without a name is shown with the mouse, and then its name is spoken."""
        app, over = self.app, self.app.overlay
        self.in_front(probe)
        self.press("face_up")
        self.press("dpad_left")
        self.press("face_down")
        self.until(lambda: app.front.buttons is not None and over.shown["menu"] == "rows", 3)
        self.press("dpad_up")
        for _ in range(3):
            self.press("r1")
        self.press("face_down")   # show one
        self.until(lambda: over.shown["kind"] == "point", 1)
        self.steer_to(lambda: (120, 150), probe)
        self.press("face_down")
        self.check("a name is asked for", self.until(lambda: app.front.listens, 1))
        Recording.file = "tab"
        self.say_it()
        self.check("it can be spoken", self.until(lambda: over.shown["rows"][0][0].lower().startswith("naya tab"), 8) and probe.typed.count("tab") == 0)
        self.whole_screen("v8-name")
        self.press("face_down")
        self.check("and is kept", self.until(lambda: [m["name"].lower() for m in app.front.own.shown(app.front.here.key)] == ["naya tab"], 1))
        self.press("face_right")
        self.press("face_right")
        self.until(lambda: over.shown["menu"] == "", 1)

    def home(self):
        app = self.app
        self.check("home opens", self.until(lambda: app.page == "home"))
        wait(750)
        self.screen("6-home")
        look = app.view.look
        words, saved = app.shown["title"], app.store.path.parent / "settings.json"
        app.go("language")
        self.check("another language changes every word at once", self.until(lambda: app.shown["title"] != words and app.shown["say"] == T.SCREEN, 1)
                   and T.chosen == "hinglish" and app.shown["homeTiles"][0][1] == T.TILES["drive"][0] and '"hinglish"' in saved.read_text(encoding="utf-8"))
        wait(400)
        self.screen("6-home-hinglish")
        app.go("language")
        self.check("and back", self.until(lambda: app.shown["title"] == words, 1))
        self.check("glass lies under every tile", len(app.glass()) == len(app.shown["homeTiles"]) + 1 and app.glass()[-1].gold == 1)
        levels = []
        for _ in range(3):
            app.go("sound")
            levels.append(app.settings["sound"])
        self.check("the sound can be made softer and switched off", levels == ["full", "soft", "off"])
        app.act.choose.emit("home", 1)  # which one it starts with depends on whether the practice is done
        self.heard.clear()
        for way in ("dpad_left", "dpad_right", "dpad_right", "dpad_right"):  # from the second to the first, then to the setup
            self.press(way)
        self.press("face_down")
        self.check("every step and every choice is heard", self.until(lambda: self.heard == ["move"] * 4 + ["open"], 1))
        self.check("setup overview opens", self.until(lambda: app.page == "overview", 1))
        wait(750)
        self.screen("7-overview")
        self.press("dpad_right")
        self.press("dpad_right")
        self.press("face_down")
        self.check("tiles work from the controller", self.until(lambda: app.view.look != look, 1))
        app.go("look")
        app.go("look")

    def fix_one_button(self):
        app = self.app
        x, y = app.on_screen("l1")
        app.mouse_press(x, y)
        app.mouse_release(x, y)
        self.check("clicking a button asks for just that one",
                   app.page == "setup" and app.setup.steps == ["l1"] and app.shown is not None)
        wait(750)
        self.screen("7-one-button")
        self.press("l1")
        self.check("then it is back at the overview", self.until(lambda: app.page == "overview", 1)
                   and sorted(app.bindings) == sorted(STEPS))
        app.go("back")
        self.steps(2)

    def check_page(self):
        app, pad = self.app, self.hub.pad
        app.go("test")
        wait(750)
        self.screen("8-check-start")
        wrong = []

        def lit():
            return {c for c, g in app.view.glow.items() if g > 0.6 and c not in ("lamp", PART[app.wanted() or "l1"])}

        for control in BUTTONS:
            pad.set(control, 1.0)
            if not self.until(lambda: app.view.glow[PART[control]] > 0.6 and lit() <= {PART[control]}, 2) \
                    or not self.until(lambda: control in app.tested, 1):
                wrong.append([control, sorted(lit())])
            if control == "r2":
                wait(600)
                self.screen("8-check-r2")
            pad.set(control, 0.0)
            self.steps(3)
        self.result["wrong_lights"] = wrong
        self.check("every button lights the right one", not wrong)
        for stick in STICKS:
            self.press(stick)
        self.check("all 20 are ticked off", self.until(lambda: app.wanted() is None, 1))
        wait(700)
        self.screen("8-check-all")

        app.go("again")
        pad.set_light(False)
        self.press("dpad_up")
        self.press("dpad_left")
        self.check("light going off later is noticed", self.until(lambda: app.light_needed, 1))
        wait(750)
        self.screen("8-check-light")
        pad.set_light(True)
        self.check("and coming back on", self.until(lambda: not app.light_needed, 1))
        self.press("mid_right")
        self.check("a short press stays on the check page", app.page == "test")
        pad.set("mid_right", 1.0)
        self.check("holding the button returns home", self.until(lambda: app.page == "home", 2))
        pad.set("mid_right", 0.0)
        self.steps(4)

    def stop_halfway(self):
        """Closing the setup keeps what was done; skipped controls are not asked for again."""
        app = self.app
        app.go("setup")
        self.steps(4)  # nobody presses in the very same moment
        for step in STEPS[:2]:
            self.press(step)
        app.go("skip")   # no L3
        app.go("pick 5")
        app.go("skip")   # no R3
        app.go("back")
        self.steps(3)
        self.check("stopping halfway keeps the rest", app.page == "home" and len(app.bindings) == 18
                   and app.skipped == {"l3", "r3"} and not app.missing and app.shown["note"] != "")
        app.bindings.pop("l2")
        self.steps(3)
        wait(700)
        self.screen("9-home-missing")
        app.go("overview")
        wait(750)
        self.screen("9-overview-missing")
        app.go("missing")
        self.check("only the missing one is asked for", app.setup.steps == ["l2"])
        self.steps(3)
        self.press("l2")
        self.check("and then all is set", self.until(lambda: app.page == "done", 1) and not app.missing)

    def first_user(self):
        """Their saved file, their controller, its light off: the first minute from the start."""
        app = self.app
        self.hub.pad = None
        self.until(lambda: app.page == "connect")
        data = json.loads(app.store.path.read_text(encoding="utf-8"))
        data["hid-0079-0006"] = FIRST_USER
        app.store.path.write_text(json.dumps(data), encoding="utf-8")
        pad = FakePad("dinput", "USB Joystick", analog=False)
        pad.guid = "hid-0079-0006"
        self.hub.pad = pad
        self.check("first user: the light is mentioned right away", self.until(
            lambda: app.page == "home" and app.shown["note"] == T.LIGHT_MAYBE, 2)
            and app.shown["title"] == T.missing_title(2))
        wait(750)
        self.screen("9-first-user-home")
        self.press("face_down")
        self.until(lambda: app.page == "overview", 1)
        self.press("face_down")
        self.check("first user: setting the rest asks for the light first", self.until(
            lambda: app.page == "setup" and app.shown["ask"] == T.LIGHT, 1) and app.setup.steps == ["l3", "r3"])
        self.steps(3)
        self.press("l3")
        wait(400)
        self.screen("9-first-user-light")
        pad.set_light(True)
        self.check("first user: then for L3", self.until(lambda: app.shown["ask"] == T.STEPS["l3"][0], 1))
        self.press("l3")
        self.press("r3")
        self.check("first user: all 20 are set", self.until(lambda: app.page == "done", 1) and len(app.bindings) == 20)
        saved = app.store.load("hid-0079-0006")
        self.check("first user: the old mistake is repaired on disk", len(saved["bindings"]) == 20
                   and json.loads(app.store.path.read_text(encoding="utf-8"))["hid-0079-0006"]["bindings"]["rs_x"]
                   == {"kind": "axis", "index": 2, "released": 0.0, "pressed": 1.0})

    def other_controllers(self):
        app = self.app
        self.hub.pad = None
        self.check("unplugging is noticed", self.until(lambda: app.page == "connect"))
        self.hub.pad = FakePad("dinput")
        self.check("saved setup is used again", self.until(lambda: app.page == "home") and len(app.bindings) == 18)
        self.hub.pad = None
        self.until(lambda: app.page == "connect")
        self.hub.pad = FakePad("dinput", analog=False)
        self.check("plugged in again, the dark light is seen without a press",
                   self.until(lambda: app.page == "home" and app.light_needed, 2))
        wait(700)
        self.screen("9-home-light")
        self.hub.pad.set_light(True)
        self.check("and home says when it is on", self.until(lambda: app.shown["note"] == T.LIGHT_ON, 1))
        pad = FakePad("xinput")
        pad.guid = "xinput"
        self.hub.pad = pad
        self.check("an Xbox pad needs no setup", self.until(lambda: app.pad.guid == "xinput" and app.page == "home")
                   and not app.missing)
        app.window.resize(app.window.minimumSize())
        app.go("overview")
        app.go("setup")
        app.go("pick 14")
        wait(750)
        self.screen("9-small-window")
        self.check("3D is on the real screen, small window", self.app.reach > 10)
