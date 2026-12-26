import json
import random
import tempfile
import unittest
from pathlib import Path

from gpp.fakepad import FakePad
from gpp.pad import (ARROWS, BUTTONS, DARK, STEPS, STICKS, XINPUT, Mode, Raw, Rest, Setup, Store, looks_like,
                     motion, read)


class Runner:
    """Feeds a Setup from a FakePad at 60 readings a second."""

    def __init__(self, pad, steps=STEPS, known=None):
        self.pad, self.rest, self.t = pad, Rest(), 0.0
        self.setup = Setup(steps, known)

    def wait(self, seconds=0.3):
        learnt = None
        for _ in range(int(seconds * 60) + 1):
            raw = self.pad.read()
            self.rest.feed(raw, self.t)
            learnt = self.setup.feed(raw, self.rest) or learnt
            self.t += 1 / 60
        return learnt

    def press(self, control, amount=1.0, hold=0.1):
        self.wait(0.05)
        for part in (0.2, 0.6, 1.0):
            self.pad.set(control, amount * part)
            self.wait(0.03)
        learnt = self.wait(hold)
        for part in (0.5, 0.0):
            self.pad.set(control, amount * part)
            learnt = self.wait(0.03) or learnt
        return learnt or self.wait(0.2)

    def go_to(self, step):
        self.setup.jump(step)
        self.wait(0.1)


class SetupTest(unittest.TestCase):
    def check_reading(self, bindings, pad):
        """Every control moves itself and nothing else."""
        bindings = json.loads(json.dumps(bindings))
        for control in BUTTONS:
            pad.set(control, 1.0)
            state = read(bindings, pad.read())
            self.assertEqual({c for c, v in state.pressed.items() if v > 0.5}, {control})
            self.assertEqual((state.ls, state.rs), ((0.0, 0.0), (0.0, 0.0)))
            pad.set(control, 0.0)
        for control, attr, want in (("ls_x", "ls", (1, 0)), ("ls_y", "ls", (0, -1)),
                                    ("rs_x", "rs", (1, 0)), ("rs_y", "rs", (0, -1))):
            for sign in (1, -1):
                pad.set(control, float(sign))
                got = getattr(read(bindings, pad.read()), attr)
                self.assertAlmostEqual(got[0], want[0] * sign, places=1)
                self.assertAlmostEqual(got[1], want[1] * sign, places=1)
            pad.set(control, 0.0)

    def test_every_control_can_be_set(self):
        self.assertEqual(len(STEPS), 20)
        for style in ("xinput", "dinput"):
            with self.subTest(style):
                run = Runner(FakePad(style))
                for step in STEPS:
                    self.assertEqual(run.setup.step, step)
                    self.assertEqual(run.press(step), step)
                self.assertTrue(run.setup.done)
                self.assertEqual(sorted(run.setup.bindings), sorted(STEPS))
                self.check_reading(run.setup.bindings, run.pad)

    # ---------- the Analog light ----------
    def test_light_off_is_noticed_at_the_first_step(self):
        run = Runner(FakePad("dinput", analog=False))
        self.assertIsNone(run.press("ls_x"))
        self.assertEqual((run.setup.problem, run.setup.relit), (("digital",), 0))
        self.assertIsNone(run.wait(1.0))
        self.assertEqual(run.setup.problem, ("digital",))
        run.pad.set_light(True)
        self.assertIsNone(run.wait(0.1))  # the sticks now rest a touch elsewhere: seen at once
        self.assertEqual((run.setup.problem, run.setup.relit), (None, 1))
        for step in STEPS:
            self.assertEqual(run.press(step), step)
        self.check_reading(run.setup.bindings, run.pad)

    def test_light_on_without_any_visible_sign(self):
        pad = FakePad("dinput", analog=False)
        run = Runner(pad)
        run.press("ls_x")
        self.assertIsNone(run.press("dpad_up"))  # still dark
        self.assertEqual(run.setup.problem, ("digital",))
        middle = list(pad.middle)
        pad.set_light(True)
        pad.axes, pad.middle = list(middle), middle
        self.assertIsNone(run.wait(0.5))
        self.assertEqual(run.setup.problem, ("digital",))
        self.assertEqual(run.press("ls_x"), "ls_x")

    def test_light_going_off_halfway(self):
        run = Runner(FakePad("dinput"))
        while run.setup.step != "dpad_right":
            run.press(run.setup.step)
        run.pad.set_light(False)
        self.assertIsNone(run.press("dpad_right"))
        self.assertEqual(run.setup.problem, ("digital",))
        run.pad.set_light(True)
        while not run.setup.done:
            step = run.setup.step
            self.assertEqual(run.press(step), step)
        self.check_reading(run.setup.bindings, run.pad)

    def test_right_stick_pressing_buttons_means_light_off(self):
        run = Runner(FakePad("dinput", analog=False), ["rs_x"])
        self.assertIsNone(run.press("rs_x"))
        self.assertEqual(run.setup.problem, ("digital",))

    def test_running_app_notices_the_light(self):
        run = Runner(FakePad("dinput"))
        for step in STEPS:
            run.press(step)
        bindings, pad, mode = run.setup.bindings, run.pad, Mode()

        def push(control, amount=1.0):
            pad.set(control, amount)
            mode.feed(pad.read(), bindings)
            pad.set(control, 0.0)
            return mode.feed(pad.read(), bindings)

        self.assertFalse(any(push(c) for c in STEPS))
        pad.set_light(False)
        self.assertFalse(push("dpad_up"))
        self.assertTrue(push("dpad_left"))
        self.assertTrue(push("face_up"))
        pad.set_light(True)
        self.assertFalse(push("dpad_up"))
        pad.set_light(False)
        push("dpad_up"), push("ls_x")
        self.assertTrue(mode.off)
        pad.set_light(True)
        self.assertFalse(push("ls_x"))
        self.assertTrue(mode.on)

    def test_running_app_knows_the_light_from_last_time(self):
        run = Runner(FakePad("dinput"))
        for step in STEPS:
            run.press(step)
        bindings, pad, mode = run.setup.bindings, run.pad, Mode()
        pad.set_light(False)
        for control in ("dpad_up", "dpad_left"):
            pad.set(control, 1.0)
            mode.feed(pad.read(), bindings)
            pad.set(control, 0.0)
            mode.feed(pad.read(), bindings)
        self.assertTrue(mode.off)
        self.assertEqual(mode.dark, (-0.004, -0.004, 0.004, 0.004))
        pad.set_light(True)
        self.assertFalse(mode.feed(pad.read(), bindings))  # noticed without touching anything else
        self.assertTrue(mode.on)

        again = Mode(json.loads(json.dumps(mode.dark)))   # plugged in the next day
        self.assertFalse(again.feed(pad.read(), bindings))
        self.assertFalse(again.off or again.on)
        pad.set_light(False)
        self.assertTrue(Mode(mode.dark).feed(pad.read(), bindings))
        silent = Raw((False,) * 12, (0.0,) * 4, ((0, 0),), seen=False)
        self.assertFalse(Mode((0.0,) * 4).feed(silent, bindings))

    def test_known_pad_with_its_light_off_is_recognised_by_sight(self):
        run = Runner(FakePad("dinput"))
        for step in STEPS:
            run.press(step)

        def rest(*report):  # the axis bytes as the real pad sends them
            return Raw((False,) * 12, tuple(2 * b / 255 - 1 for b in report), ((0, 0),))
        mode = Mode(DARK["hid-0079-0006"])
        self.assertFalse(mode.feed(rest(0x80, 0x80, 0x80, 0x80), run.setup.bindings))
        self.assertTrue(mode.feed(rest(0x7F, 0x7F, 0x80, 0x80), run.setup.bindings))
        self.assertFalse(mode.sure)
        self.assertFalse(mode.feed(rest(0x80, 0x80, 0x80, 0x80), run.setup.bindings))
        self.assertTrue(mode.on)
        self.assertFalse(mode.feed(rest(0x7F, 0x7F, 0x80, 0x80), run.setup.bindings))  # a trembling stick

    def test_pad_without_a_hat_may_have_arrows_on_axes(self):
        class Old(FakePad):  # like an old 8-button pad: arrows only, no sticks
            def read(self, who="app"):
                raw = super().read(who)
                return Raw(raw.buttons, raw.axes, (), raw.soft, raw.hard, raw.roles)
        run = Runner(Old("dinput", analog=False))
        run.setup.skip()  # no left stick: L3 goes with it
        run.setup.skip()
        self.assertEqual(run.setup.step, "face_up")
        self.assertEqual(run.setup.skipped, {"ls_x", "ls_y", "l3", "rs_x", "rs_y", "r3"})
        while not run.setup.done:
            step = run.setup.step
            self.assertEqual(run.press(step), step)

    # ---------- mistakes are explained, not learnt ----------
    def explain(self, step, wrong, problem, amount=1.0):
        run = Runner(FakePad("dinput"))
        while run.setup.step != step:
            run.press(run.setup.step)
        self.assertIsNone(run.press(wrong, amount), (step, wrong))
        self.assertEqual(run.setup.problem, problem)
        self.assertNotIn(step, run.setup.bindings)
        self.assertEqual(run.press(step), step)
        self.assertIsNone(run.setup.problem)

    def test_mistakes(self):
        for step, wrong, problem in (
                ("ls_x", "face_up", ("push",)), ("ls_x", "dpad_right", ("push",)),
                ("ls_x", "ls_y", ("direction",)), ("ls_x", "rs_x", ("stick", "rs_x")), ("rs_x", "rs_y", ("direction",)),
                ("ls_y", "ls_x", ("direction",)), ("rs_x", "ls_x", ("stick", "ls_x")),
                ("rs_y", "rs_x", ("direction",)), ("rs_x", "face_up", ("push",)),
                ("l3", "ls_x", ("inward",)), ("r3", "l3", ("used", "l3")),
                ("face_up", "dpad_up", ("button",)), ("face_up", "ls_y", ("button",)),
                ("face_right", "face_up", ("used", "face_up")),
                ("dpad_up", "face_up", ("arrow",)), ("dpad_up", "ls_y", ("arrow",)),
                ("dpad_right", "dpad_up", ("other arrow", "dpad_up")), ("dpad_up", "dpad_left", ("other arrow", "dpad_left")),
                ("l1", "dpad_up", ("button",)), ("l2", "ls_x", ("button",)), ("r2", "l2", ("used", "l2"))):
            with self.subTest(step=step, wrong=wrong):
                self.explain(step, wrong, problem)

    def test_stick_pushed_the_wrong_way(self):
        self.explain("ls_x", "ls_x", ("way",), amount=-1.0)
        run = Runner(FakePad("dinput"))  # a stick that really is reversed: the second time counts
        run.press("ls_x", -1.0)
        self.assertEqual(run.press("ls_x", -1.0), "ls_x")
        self.assertEqual(run.setup.bindings["ls_x"]["pressed"], -1.0)

    def test_insisting_moves_a_button_and_asks_for_the_other_again(self):
        run = Runner(FakePad("dinput"))
        while run.setup.step != "l1":
            run.press(run.setup.step)
        self.assertEqual(run.press("l2"), "l1")     # pressed the wrong one, nobody can tell yet
        self.assertEqual(run.press("r1"), "r1")
        self.assertIsNone(run.press("l2"))
        self.assertEqual(run.setup.problem, ("used", "l1"))
        self.assertEqual(run.press("l2"), "l2")     # pressing it again says "yes, this one"
        asked = []
        while not run.setup.done:
            asked.append(run.setup.step)
            self.assertEqual(run.press(run.setup.step), asked[-1])
        self.assertEqual(asked, ["r2", "mid_left", "mid_right", "l1"])
        self.check_reading(run.setup.bindings, run.pad)

    def test_random_mistakes_never_block_the_setup(self):
        for seed in range(60):
            rnd = random.Random(seed)
            run = Runner(FakePad("dinput", analog=rnd.random() < 0.5))
            for step in STEPS:
                for _ in range(rnd.randrange(3)):
                    known = [c for c in STEPS if c in run.setup.bindings] + STICKS + ARROWS
                    wrong = rnd.choice([c for c in known if c != step])
                    if rnd.random() < 0.15:
                        run.pad.set_light(not run.pad.analog)
                    if not run.pad.analog and wrong in ("rs_x", "rs_y") and "face_left" not in known:
                        continue  # presses a button nobody has met yet: looks like the right answer
                    problem = run.setup.problem
                    # Pressing the same wrong button twice in a row means "yes, this one".
                    if not (problem and problem[0] in ("used", "arrow", "other arrow", "stick", "direction", "way")):
                        self.assertIsNone(run.press(wrong), (seed, step, wrong))
                if not run.pad.analog:
                    run.pad.set_light(True)
                run.wait(0.1)
                self.assertEqual(run.press(step), step, (seed, step, run.setup.problem))
            self.assertTrue(run.setup.done)
            self.check_reading(run.setup.bindings, run.pad)

    # ---------- moving around ----------
    def test_skip_back_keep_and_pick(self):
        run = Runner(FakePad("dinput"))
        s = run.setup
        run.press("ls_x")
        s.back()
        self.assertEqual((s.step, "ls_x" in s.bindings), ("ls_x", True))
        s.keep()
        self.assertEqual(s.step, "ls_y")
        s.jump("l1")
        self.assertEqual(run.press("l1"), "l1")
        self.assertEqual(s.step, "r1")
        s.jump("mid_right")
        self.assertEqual(run.press("mid_right"), "mid_right")
        self.assertEqual(s.step, "ls_y")  # around to what is still open
        s.skip()
        self.assertEqual((s.step, s.skipped), ("l3", {"ls_y"}))
        s.back()
        self.assertEqual(run.press("ls_y"), "ls_y")  # changed their mind
        self.assertEqual((s.step, s.skipped), ("l3", set()))
        s.skip()
        s.skip()
        self.assertEqual((s.step, s.skipped), ("face_up", {"l3", "rs_x", "rs_y", "r3"}))

    def test_setting_one_control_again(self):
        full = Runner(FakePad("dinput"))
        for step in STEPS:
            full.press(step)
        old = full.setup.bindings
        run = Runner(full.pad, ["l1"], old)
        self.assertIsNone(run.press("r1"))
        self.assertEqual(run.setup.problem, ("used", "r1"))
        self.assertEqual(run.press("r1"), "l1")
        self.assertEqual(run.setup.step, "r1")
        self.assertIsNone(run.press("l2"))
        self.assertEqual(run.press("l1"), "r1")
        self.assertTrue(run.setup.done)
        new = run.setup.merged(old)
        self.assertEqual((new["l1"]["index"], new["r1"]["index"], new["l2"]), (5, 4, old["l2"]))

    def test_stick_takes_its_axis_back_from_arrows(self):
        arrows = {c: {"kind": "axis", "index": i, "released": 0.0, "pressed": s} for c, i, s in (
            ("dpad_up", 1, -1.0), ("dpad_right", 0, 1.0), ("dpad_down", 1, 1.0), ("dpad_left", 0, -1.0))}
        run = Runner(FakePad("dinput"), ["ls_x", "ls_y"], arrows)
        self.assertEqual(run.press("ls_x"), "ls_x")
        self.assertEqual(run.press("ls_y"), "ls_y")
        asked = []
        while not run.setup.done:
            asked.append(run.setup.step)
            run.press(run.setup.step)
        self.assertEqual(sorted(asked), sorted(ARROWS))
        self.assertTrue(all(run.setup.bindings[a]["kind"] == "hat" for a in ARROWS))

    def test_stopping_halfway_keeps_what_was_done(self):
        old = {"l1": {"kind": "button", "index": 0}, "l2": {"kind": "button", "index": 6},
               "r3": {"kind": "button", "index": 11},
               "dpad_up": {"kind": "axis", "index": 0, "released": 0.0, "pressed": 1.0}}
        run = Runner(FakePad("dinput"))
        while run.setup.step != "face_right":
            if run.setup.step == "r3":
                run.setup.skip()
            else:
                run.press(run.setup.step)
        new = run.setup.merged(old)
        self.assertEqual(sorted(new), sorted(["ls_x", "ls_y", "l3", "rs_x", "rs_y", "face_up", "l2"]))
        self.assertEqual(new["face_up"]["index"], 0)  # was wrongly l1 before

    # ---------- timing ----------
    def test_holding_long_is_learnt_only_when_let_go(self):
        for step in ("ls_x", "face_up", "dpad_up"):
            run = Runner(FakePad("dinput"), [step])
            run.wait(0.5)
            for v in (0.3, 0.7, 1.0):
                run.pad.set(step, v)
                run.wait(0.02)
            self.assertIsNone(run.wait(1.5))
            run.pad.set(step, 0.0)
            self.assertEqual(run.wait(0.1), step)

    def test_held_from_before_is_ignored(self):
        for control in ("face_up", "ls_x", "dpad_left"):
            run = Runner(FakePad("dinput"), ["face_up"])
            run.pad.set(control, 1.0)
            self.assertIsNone(run.wait(0.8))
            run.pad.set(control, 0.0)
            self.assertIsNone(run.wait(0.3))
            self.assertIsNone(run.setup.problem)
            self.assertEqual(run.press("face_up"), "face_up")

    def test_button_that_is_always_on(self):
        run = Runner(FakePad("dinput"), ["face_up", "face_right"])
        run.pad.buttons[7] = True
        run.wait(4.0)
        self.assertEqual(run.press("face_up"), "face_up")
        self.assertEqual(run.press("face_right"), "face_right")
        self.assertEqual(run.setup.bindings["face_up"]["index"], 0)

    def test_next_press_right_after_a_release(self):
        run = Runner(FakePad("dinput"), ["face_up", "face_right"])
        run.press("face_up")
        run.pad.set("face_right", 1.0)  # already down at the very next reading
        self.assertIsNone(run.wait(0.05))
        run.pad.set("face_right", 0.0)
        self.assertEqual(run.wait(0.05), "face_right")

    def test_stick_drift_does_not_count(self):
        run = Runner(FakePad("dinput"))
        for v in (0.05, -0.09, 0.12, 0.24, 0.5, 0.0):
            run.pad.set("ls_x", v)
            self.assertIsNone(run.wait(0.3))
        self.assertIsNone(run.setup.problem)

    def test_pressing_a_stick_in_while_it_is_pushed(self):
        run = Runner(FakePad("dinput"), ["l3", "rs_x"])
        run.wait(0.5)
        run.pad.set("ls_x", 0.8)
        run.pad.set("l3", 1.0)
        run.wait(0.1)
        run.pad.set("l3", 0.0)
        self.assertEqual(run.wait(0.2), "l3")
        run.pad.set("ls_x", 0.0)  # the thumb lets go a little later
        self.assertIsNone(run.wait(0.3))
        self.assertIsNone(run.setup.problem)
        self.assertEqual(run.press("rs_x"), "rs_x")

    def slide(self, run, *hats):
        """The thumb rolls over the arrow pad."""
        learnt = None
        for hat in (*hats, (0, 0)):
            run.pad.hat = hat
            learnt = run.wait(0.05) or learnt
        return learnt

    def test_arrows_pressed_a_little_sideways(self):
        for hats, result in ((((1, 1),), "dpad_up"), (((1, 1), (0, 1)), "dpad_up"), (((0, 1), (-1, 1)), "dpad_up"),
                             (((1, 1), (1, 0)), None), (((1, 0), (1, 1)), None), (((1, -1),), None)):
            with self.subTest(hats):
                run = Runner(FakePad("dinput"), ["dpad_up"])
                run.wait(0.3)
                self.assertEqual(self.slide(run, *hats), result)
                if result:
                    self.assertEqual(run.setup.bindings["dpad_up"]["sign"], 1)
                    self.assertEqual(run.setup.bindings["dpad_up"]["axis"], 1)
                else:
                    self.assertEqual(run.setup.problem[0], "other arrow")

    def test_sticks_pushed_a_little_sideways(self):
        for step, other in (("ls_x", "ls_y"), ("ls_y", "ls_x"), ("rs_x", "rs_y"), ("rs_y", "rs_x")):
            run = Runner(FakePad("dinput"), [step])
            run.wait(0.3)
            run.pad.set(step, 0.8)
            run.pad.set(other, -0.95)
            run.wait(0.2)
            run.pad.set(step, 0.0)
            run.pad.set(other, 0.0)
            self.assertEqual(run.wait(0.2), step)
            self.assertEqual(run.setup.bindings[step]["pressed"], 0.8)

    def test_what_the_real_pad_sent_with_its_light_off(self):
        """USB pad 0079:0006 on 2026-12-25: 7f to ff in one report, arrows silent."""
        def axes(x):
            return tuple(2 * b / 255 - 1 for b in (x, 0x7F, 0x80, 0x80))
        rest, setup, t, last = Rest(), Setup(), 0.0, axes(0x7F)
        for x in [0x7F] * 40 + [0xFF] * 14 + [0x7F] * 20:
            soft, hard = motion(last, axes(x))
            last = axes(x)
            raw = Raw((False,) * 12, last, ((0, 0),), frozenset(soft), frozenset(hard), ("ls_x", "ls_y", "rs_x", "rs_y"))
            rest.feed(raw, t)
            self.assertIsNone(setup.feed(raw, rest))
            t += 0.02
        self.assertEqual(setup.problem, ("digital",))

    def test_triggers_that_rest_at_the_far_end(self):
        pad = FakePad("xinput")
        pad.trigger_rest = -1.0
        pad.set_light(True)
        run = Runner(pad)
        for step in STEPS:
            self.assertEqual(run.press(step), step)
        self.assertEqual(run.setup.bindings["l2"]["released"], -1.0)
        self.check_reading(run.setup.bindings, pad)

    def test_trigger_is_not_a_stick(self):
        pad = FakePad("xinput")
        pad.trigger_rest = -1.0
        pad.set_light(True)
        run = Runner(pad)
        self.assertIsNone(run.press("l2"))
        self.assertEqual(run.setup.problem, ("push",))
        self.assertEqual(run.press("ls_x"), "ls_x")

    def test_odd_controller_may_insist(self):
        run = Runner(FakePad("dinput"))  # one that calls its left stick "right"
        self.assertIsNone(run.press("rs_x"))
        self.assertEqual(run.press("rs_x"), "ls_x")
        self.assertIsNone(run.press("rs_x"))
        self.assertEqual(run.setup.problem, ("direction",))
        self.assertIsNone(run.press("rs_x"))  # but one direction cannot be both

    def test_nothing_is_learnt_before_the_first_report(self):
        run = Runner(FakePad("dinput"))
        for _ in range(60):
            silent = Raw((False,) * 12, (0.0,) * 4, ((0, 0),), seen=False)
            run.rest.feed(silent, run.t)
            self.assertIsNone(run.setup.feed(silent, run.rest))
        self.assertEqual(run.press("ls_x"), "ls_x")


class OtherTest(unittest.TestCase):
    def test_motion(self):
        self.assertEqual(motion((0.0, 0.0, 0.0), (0.5, 1.0, 0.05)), ({0}, {1}))
        self.assertEqual(motion((0.4, -0.004), (1.0, -1.0)), (set(), {1}))

    def test_reading_survives_a_smaller_controller(self):
        state = read({"l2": {"kind": "button", "index": 30},
                      "ls_x": {"kind": "axis", "index": 9, "released": 0, "pressed": 1}}, Raw())
        self.assertEqual(state.pressed["l2"], 0.0)
        self.assertEqual(state.ls, (0.0, 0.0))

    def test_names(self):
        self.assertEqual(looks_like("Xbox 360 Controller"), "xbox")
        self.assertEqual(looks_like("DualSense Wireless Controller"), "ps")
        self.assertEqual(looks_like("Wireless Controller"), "ps")
        self.assertEqual(looks_like("USB Gamepad"), "generic")

    def test_wrongly_saved_stick_is_repaired(self):
        with tempfile.TemporaryDirectory() as folder:
            store = Store(folder)
            good = {"kind": "axis", "index": 3, "released": 0.004, "pressed": 1.0}
            trigger = {"kind": "axis", "index": 4, "released": -1.0, "pressed": 1.0}
            store.save("a", "Pad", "generic", {
                "rs_x": {"kind": "axis", "index": 2, "released": 1.0, "pressed": 0.247},
                "rs_y": good, "l2": trigger})
            b = store.load("a")["bindings"]
            self.assertEqual(b["rs_x"], {"kind": "axis", "index": 2, "released": 0.0, "pressed": 1.0})
            self.assertEqual((b["rs_y"], b["l2"]), (good, trigger))

    def test_xinput_needs_no_setup(self):
        self.assertEqual(sorted(XINPUT), sorted(STEPS))
        SetupTest().check_reading(XINPUT, FakePad("xinput"))

    def test_store(self):
        with tempfile.TemporaryDirectory() as folder:
            store = Store(Path(folder) / "new")
            self.assertIsNone(store.load("a"))
            b = {"l1": {"kind": "button", "index": 4}}
            store.save("a", "Pad", "generic", b, ["l3", "r3"], (0.5, 0.0))
            store.save("b", "Other", "xbox", b)
            self.assertEqual((store.load("a")["bindings"], store.load("a")["skipped"]), (b, ["l3", "r3"]))
            self.assertEqual((store.load("a")["dark"], store.load("b")["dark"]), ([0.5, 0.0], None))
            data = json.loads(store.path.read_text(encoding="utf-8"))
            del data["b"]["skipped"], data["b"]["dark"]  # as saved by 0.2.0
            store.path.write_text(json.dumps(data), encoding="utf-8")
            self.assertEqual((store.load("b")["skipped"], store.load("b")["dark"]), ([], None))
            store.path.write_text("{broken", encoding="utf-8")
            self.assertIsNone(store.load("a"))


if __name__ == "__main__":
    unittest.main()
