import threading
import time
import unittest

from gpp.drive import Driver, Rules, Target
from gpp.control import CAREFUL
from gpp.fakepad import FakeHub, FakePad
from gpp.pad import DARK, STEPS, Setup, Rest
from tests.test_control import Out

GPP, NOTEPAD, TASKMGR = 11, 22, 33


def learnt(pad):
    """Bindings for a FakePad, made by the real setup."""
    setup, rest, t = Setup(), Rest(), 0.0
    for step in STEPS:
        for amount in (0.0, 0.0, 1.0, 1.0, 0.0, 0.0):
            pad.set(step, amount)
            raw = pad.read()
            rest.feed(raw, t)
            setup.feed(raw, rest)
            t += 0.02
    assert setup.done
    return setup.bindings


class DriverTest(unittest.TestCase):
    def setUp(self):
        self.pad = FakePad("dinput")
        self.bindings = learnt(self.pad)
        self.hub, self.out, self.told = FakeHub(self.pad), Out(), []
        self.front, self.now = NOTEPAD, 50.0
        self.driver = Driver(self.hub, self.out, lambda *what: self.told.append(what),
                             lambda: self.front, lambda window: window == TASKMGR)
        self.driver.window = GPP
        self.driver.target = Target(self.pad.guid, 1, self.bindings)
        self.driver.choose("on")
        self.wait()

    def wait(self, seconds=0.1):
        end = self.now + seconds
        while self.now < end:
            self.now += max(0.004, self.driver.turn(self.now))

    def do(self, control, amount=1.0, seconds=0.1):
        self.pad.set(control, amount)
        self.wait(seconds)

    def take(self):
        log, self.out.log = self.out.log, []
        return " ".join(log)

    def test_drives(self):
        self.assertEqual(self.told, [("status", "on")])
        self.do("ls_x", 1.0, 0.3)
        self.do("ls_x", 0.0)
        self.assertGreater(self.out.x, 150)
        self.do("face_down")
        self.do("face_down", 0.0)
        self.assertEqual(self.take(), "+mouse_left -mouse_left")

    def test_off_and_held_do_nothing(self):
        for change, status in ((lambda: self.driver.choose("off"), "off"), (lambda: setattr(self.driver, "hold", True), "held")):
            self.setUp()
            self.do("face_down")
            change()
            self.wait()
            self.assertEqual((self.out.held, self.driver.status), ([], status))
            self.do("face_down", 0.0)
            self.take()
            self.do("dpad_up")
            self.do("ls_x")
            self.assertEqual((self.take(), self.out.x), ("", 0.0))
            self.do("ls_x", 0.0)
            self.driver.hold = False
            self.driver.choose("on")
            self.wait()
            self.assertEqual(self.take(), "")  # the arrow was held from before
            self.do("dpad_up", 0.0)
            self.do("dpad_up")
            self.assertEqual(self.take(), "+up")

    def test_unplugging_lets_go(self):
        self.do("face_down")
        self.do("dpad_left")
        self.assertEqual(sorted(self.out.held), ["left", "mouse_left"])
        self.hub.pad = None
        self.wait()
        self.assertEqual((self.out.held, self.driver.status), ([], "gone"))
        self.take()
        self.pad.set("dpad_left", 0.0)
        self.hub.pad = self.pad  # the button is still down when it comes back
        self.wait()
        self.assertEqual((self.take(), self.driver.status), ("", "on"))

    def test_light_going_off_stops_it(self):
        self.pad.set_light(False)
        self.do("dpad_right", 1.0, 0.02)
        self.do("dpad_right", 0.0, 0.02)
        self.do("dpad_right", 1.0, 0.02)
        self.assertEqual(self.driver.status, "light")
        moved = self.out.x
        self.wait(1.0)
        self.assertEqual(self.out.x, moved)
        self.do("dpad_right", 0.0)
        self.pad.set_light(True)
        self.wait()
        self.assertEqual(self.driver.status, "on")

    def test_known_pad_with_its_light_off_never_moves_anything(self):
        pad = FakePad("dinput", analog=False)
        pad.guid = "hid-0079-0006"
        self.hub.pad = self.pad = pad
        self.driver.target = Target(pad.guid, 7, self.bindings, DARK[pad.guid])
        self.wait()
        self.assertEqual(self.driver.status, "light")
        for control in ("dpad_right", "rs_y", "face_up"):
            self.do(control)
            self.do(control, 0.0)
        self.assertEqual((self.take(), self.out.x, self.out.y), ("", 0.0, 0.0))
        pad.set_light(True)
        self.wait()
        self.assertEqual(self.driver.status, "on")
        pad.set_light(False)          # plugged in again: off once more
        self.driver.target = Target(pad.guid, 8, self.bindings, DARK[pad.guid])
        self.wait()
        self.assertEqual(self.driver.status, "light")

    def test_which_window_is_in_front(self):
        self.front = GPP
        self.wait()
        self.do("dpad_up")
        self.do("dpad_up", 0.0)
        self.assertEqual(self.take(), "")
        self.front = TASKMGR
        self.wait()
        self.assertEqual(self.told[-1], ("admin",))
        self.front = NOTEPAD
        self.wait()
        self.do("dpad_up")
        self.assertEqual(self.take(), "+up")
        self.front = None  # only for a moment, between two windows
        self.wait(0.3)
        self.assertEqual((self.out.held, self.driver.status), (["up"], "on"))
        self.front = NOTEPAD
        self.wait()
        self.front = None  # the lock screen
        self.wait(0.7)
        self.assertEqual((self.out.held, self.driver.status), ([], "away"))
        self.front = NOTEPAD
        self.wait()
        self.assertEqual(self.driver.status, "on")

    def test_what_a_program_changes_counts_only_in_its_own_window(self):
        def enter():
            self.told.clear()
            self.do("face_left")
            self.do("face_left", 0.0)
            return self.take(), [t[1] for t in self.told if t[0] == "enter"]
        self.assertEqual(enter(), ("+enter -enter", []))         # nobody looks at programs
        self.driver.rules = Rules(NOTEPAD, {}, None)
        self.assertEqual(enter(), ("+enter -enter", []))
        self.driver.rules = Rules(NOTEPAD, CAREFUL, None)
        self.assertEqual(enter(), ("", ["down", "up"]))
        self.driver.rules = Rules(99, {}, None)                  # it is not known yet what is in front
        self.assertEqual(enter(), ("", ["down", "up"]))
        self.front = GPP                                         # but we know ourselves
        self.wait()
        self.assertEqual(self.driver.control.special, {})

    def test_a_question_is_forgotten_with_its_window(self):
        self.driver.rules = Rules(NOTEPAD, CAREFUL, self.now)
        self.wait()
        self.assertIsNotNone(self.driver.control.offered)
        self.do("face_left", 1.0, 0.3)
        self.front = TASKMGR
        self.wait(0.6)
        self.assertIsNone(self.driver.control.offered)
        self.assertNotIn(("enter", "held"), self.told)

    def test_unplugging_closes_a_menu(self):
        self.do("face_up")
        self.do("face_up", 0.0)
        self.assertEqual(self.driver.control.menu.name, "ring")
        self.hub.pad = None
        self.wait()
        self.assertIsNone(self.driver.control.menu)
        self.assertIn(("menu", "gone"), self.told)

    def test_practice_keeps_to_itself(self):
        self.driver.choose("practice")
        self.front = GPP
        self.wait()
        for control in ("face_down", "r1", "dpad_up", "mid_left"):
            self.do(control)
            self.do(control, 0.0)
        self.assertEqual(self.take(), "+mouse_left -mouse_left +up -up")
        self.do("face_down")
        self.front = NOTEPAD   # never outside the practice page
        self.wait()
        self.assertEqual((self.out.held, self.driver.status), ([], "away"))
        self.do("face_down", 0.0)
        self.take()
        self.do("dpad_up")
        self.do("dpad_up", 0.0)
        self.assertEqual(self.take(), "")

    def test_pause_is_reported_and_forgotten(self):
        self.do("mid_right", 1.0, 1.2)
        self.do("mid_right", 0.0)
        self.assertEqual(self.driver.status, "paused")
        self.driver.choose("off")
        self.driver.choose("on")
        self.wait()
        self.assertEqual(self.driver.status, "on")

    def test_real_thread_is_quick_and_stops_clean(self):
        out, told = Out(), []
        driver = Driver(self.hub, out, lambda *what: told.append(what), lambda: NOTEPAD, lambda _: False)
        driver.target = Target(self.pad.guid, 1, self.bindings)
        turns, turn = [], driver.turn

        def counted(now):
            turns.append(now)
            return turn(now)
        driver.turn = counted
        driver.choose("on")
        driver.start()
        time.sleep(0.1)
        self.pad.set("ls_x", 1.0)
        self.pad.set("face_down", 1.0)
        turns.clear()
        time.sleep(0.5)
        rate = len(turns) / 0.5
        driver.stop()
        self.assertFalse(driver.thread.is_alive())
        self.assertEqual(out.held, [])
        self.assertGreater(rate, 90)
        self.assertGreater(out.x, 200)

    def test_an_error_lets_go_and_is_told(self):
        class Broken(Out):
            def move(self, dx, dy):
                raise OSError("no mouse")
        out, told = Broken(), []
        driver = Driver(self.hub, out, lambda *what: told.append(what), lambda: NOTEPAD, lambda _: False)
        driver.target = Target(self.pad.guid, 1, self.bindings)
        driver.choose("on")
        driver.start()
        time.sleep(0.1)
        self.pad.set("face_down", 1.0)
        time.sleep(0.1)
        self.assertEqual(out.held, ["mouse_left"])
        self.pad.set("ls_x", 1.0)
        driver.thread.join(1.0)
        self.assertEqual(out.held, [])
        self.assertEqual(told[-1][0], "failed")

    def test_choosing_from_another_thread_is_safe(self):
        self.driver.start()
        stop = time.perf_counter() + 0.4

        def flip():
            while time.perf_counter() < stop:
                for mode in ("off", "on", "practice"):
                    self.driver.choose(mode)
        others = [threading.Thread(target=flip) for _ in range(3)]
        for t in others:
            t.start()
        while time.perf_counter() < stop:
            self.pad.set("face_down", 1.0)
            time.sleep(0.003)
            self.pad.set("face_down", 0.0)
            time.sleep(0.003)
        for t in others:
            t.join()
        self.driver.stop()
        self.assertIsNone(self.driver.error)
        self.assertEqual(self.out.held, [])


if __name__ == "__main__":
    unittest.main()
