import math
import unittest

from gpp import text as T
from gpp.control import CAREFUL, LAYOUT, SPEEDS, Control
from gpp.menu import Point, Ring, Rows
from gpp.pad import BUTTONS, PadState


class Out:
    """Writes down what would have been sent to Windows."""

    def __init__(self):
        self.log, self.x, self.y, self.wheel_y, self.wheel_x, self.held = [], 0.0, 0.0, 0, 0, []

    def move(self, dx, dy):
        self.x += dx
        self.y += dy

    def wheel(self, amount, sideways=False):
        if sideways:
            self.wheel_x += amount
        else:
            self.wheel_y += amount

    def _set(self, name, down):
        self.log.append(("+" if down else "-") + name)
        if down:
            self.held.append(name)
        else:
            self.held.remove(name)

    def button(self, name, down):
        self._set(name, down)

    def key(self, name, down):
        self._set(name, down)


class Hand:
    """Someone holding the controller; 200 looks a second."""

    def __init__(self, scope="all", speed=1.0):
        self.out, self.said = Out(), []
        self.control = Control(self.out, lambda *what: self.said.append(what))
        self.control.speed = speed
        self.now, self.scope = 100.0, scope
        self.down, self.ls, self.rs = set(), (0.0, 0.0), (0.0, 0.0)
        self.wait(0.05)

    def wait(self, seconds):
        for _ in range(max(1, round(seconds * 200))):
            self.now += 0.005
            state = PadState({c: float(c in self.down) for c in BUTTONS}, self.ls, self.rs)
            self.control.step(state, self.now, self.scope)
        return self

    def press(self, *controls):
        self.down |= set(controls)
        return self.wait(0.02)

    def release(self, *controls):
        self.down -= set(controls)
        return self.wait(0.02)

    def tap(self, *controls):
        self.press(*controls)
        return self.release(*controls)

    def take(self):
        log, self.out.log = self.out.log, []
        return " ".join(log)


class MouseTest(unittest.TestCase):
    def push(self, x, y=0.0, seconds=1.0, **more):
        hand = Hand(**more)
        hand.ls = (x, y)
        hand.wait(seconds)
        return hand.out

    def test_direction(self):
        for x, y in ((1, 0), (-1, 0), (0, 1), (0, -1), (0.7, 0.7)):
            out = self.push(x, y, 0.3)
            far, size = math.hypot(out.x, out.y), math.hypot(x, y)
            self.assertGreater(far, 20)
            self.assertAlmostEqual((out.x * x - out.y * y) / far / size, 1.0, places=6)

    def test_a_little_is_slow_and_all_the_way_is_fast(self):
        slow, half, full = (self.push(v, seconds=0.2).x / 0.2 for v in (0.25, 0.6, 1.0))
        self.assertLess(slow, 60)               # pixels a second: enough to hit a tiny button
        self.assertTrue(150 < half < 500, half)
        self.assertTrue(800 < full < 1400, full)

    def test_holding_it_all_the_way_speeds_up(self):
        first, second = Hand(), None
        first.ls = (1.0, 0.0)
        first.wait(0.2)
        early = first.out.x
        first.wait(1.0)
        before = first.out.x
        first.wait(0.2)
        second = first.out.x - before
        self.assertGreater(second, early * 1.7)
        self.assertLess(self.push(1.0, seconds=1.0).x, 2600)

    def test_nothing_moves_at_rest(self):
        for x, y in ((0.0, 0.0), (0.1, 0.05), (-0.11, 0.0)):
            out = self.push(x, y)
            self.assertEqual((out.x, out.y), (0.0, 0.0))

    def test_l2_makes_it_slow(self):
        fine = Hand()
        fine.press("l2")
        fine.ls = (1.0, 0.0)
        fine.wait(1.0)
        self.assertTrue(120 < fine.out.x < 420, fine.out.x)

    def test_speed_setting(self):
        slow, normal, fast = (self.push(0.7, seconds=0.2, speed=SPEEDS[s]).x for s in ("slow", "normal", "fast"))
        self.assertLess(slow, normal * 0.8)
        self.assertGreater(fast, normal * 1.3)

    def test_late_frames_do_not_make_it_jump(self):
        hand = Hand()
        hand.ls = (1.0, 0.0)
        hand.wait(0.05)
        before = hand.out.x
        hand.now += 2.0  # the PC was busy
        hand.wait(0.005)
        self.assertLess(hand.out.x - before, 80)


class ScrollTest(unittest.TestCase):
    def test_scroll(self):
        hand = Hand()
        hand.rs = (0.0, -1.0)
        hand.wait(0.5)
        self.assertLess(hand.out.wheel_y, -400)
        self.assertEqual(hand.out.wheel_x, 0)
        gentle = Hand()
        gentle.rs = (0.0, 0.35)
        gentle.wait(0.5)
        self.assertTrue(10 < gentle.out.wheel_y < 300, gentle.out.wheel_y)

    def test_stays_on_the_way_it_started(self):
        hand = Hand()
        hand.rs = (0.0, -1.0)
        hand.wait(0.1)
        hand.rs = (0.9, -0.6)
        hand.wait(0.3)
        self.assertEqual(hand.out.wheel_x, 0)
        hand.rs = (0.0, 0.0)
        hand.wait(0.1)
        hand.rs = (0.9, -0.3)
        hand.wait(0.3)
        self.assertGreater(hand.out.wheel_x, 100)

    def test_l2_changes_the_volume_instead(self):
        hand = Hand()
        hand.press("l2")
        hand.rs = (0.0, 1.0)
        hand.wait(1.0)
        ups = hand.take().split()
        self.assertEqual(set(ups), {"+volume_up", "-volume_up"})
        self.assertTrue(8 <= ups.count("+volume_up") <= 25, ups.count("+volume_up"))
        self.assertEqual(hand.out.wheel_y, 0)
        hand.rs = (0.0, -1.0)
        hand.wait(0.1)
        self.assertIn("+volume_down", hand.take())


class ButtonTest(unittest.TestCase):
    def test_click_and_drag(self):
        hand = Hand()
        hand.press("face_down")
        self.assertEqual(hand.take(), "+mouse_left")
        hand.ls = (1.0, 0.0)
        hand.wait(0.5)
        self.assertEqual((hand.take(), hand.out.held), ("", ["mouse_left"]))
        self.assertGreater(hand.out.x, 200)
        hand.release("face_down")
        self.assertEqual((hand.take(), hand.out.held), ("-mouse_left", []))

    def test_simple_buttons(self):
        for control, sent in (("face_left", "+enter -enter"), ("face_right", "+esc -esc"),
                              ("dpad_up", "+up -up"), ("dpad_right", "+right -right"),
                              ("dpad_down", "+down -down"), ("dpad_left", "+left -left"),
                              ("r3", "+mouse_middle -mouse_middle")):
            self.assertEqual(Hand().tap(control).take(), sent, control)

    def test_second_jobs(self):
        for control, sent in (("face_down", "+mouse_right -mouse_right"),
                              ("face_left", "+shift +enter -enter -shift"),
                              ("face_right", "+backspace -backspace"),
                              ("dpad_up", "+ctrl +c -c -ctrl"), ("dpad_down", "+ctrl +v -v -ctrl"),
                              ("dpad_left", "+ctrl +z -z -ctrl"), ("dpad_right", "+ctrl +y -y -ctrl"),
                              ("l1", "+ctrl +shift +tab -tab -shift -ctrl"), ("r1", "+ctrl +tab -tab -ctrl"),
                              ("mid_left", "+ctrl +a -a -ctrl"), ("r3", "+mute -mute")):
            hand = Hand().press("l2")
            self.assertEqual(hand.take(), "")
            self.assertEqual(hand.tap(control).take(), sent, control)

    def test_l2_let_go_first_still_releases_the_right_thing(self):
        hand = Hand().press("l2").press("face_down")
        hand.release("l2")
        self.assertEqual(hand.out.held, ["mouse_right"])
        hand.release("face_down")
        self.assertEqual((hand.take(), hand.out.held), ("+mouse_right -mouse_right", []))
        hand.press("face_down").press("l2").release("face_down")
        self.assertEqual(hand.take(), "+mouse_left -mouse_left")

    def test_arrows_and_backspace_repeat_but_enter_does_not(self):
        for setup, control, name in (((), "dpad_down", "down"), (("l2",), "face_right", "backspace")):
            hand = Hand().press(*setup) if setup else Hand()
            hand.press(control).wait(0.3)
            self.assertEqual(hand.take(), f"+{name}")
            hand.wait(0.7)
            self.assertTrue(12 <= hand.take().split().count(f"-{name}") + 1 <= 30)
            hand.release(control)
            self.assertEqual(hand.out.held, [])
        for control in ("face_left", "face_right"):
            hand = Hand().press(control).wait(2.0)
            self.assertEqual(len(hand.take().split()), 1)

    def test_double_click_leaves_time_between_its_parts(self):
        hand, times = Hand(), []
        send = hand.out.button
        hand.out.button = lambda name, down: (times.append(hand.now), send(name, down))
        hand.tap("l3").wait(0.2)
        self.assertEqual(hand.take(), "+mouse_left -mouse_left +mouse_left -mouse_left")
        gaps = [b - a for a, b in zip(times, times[1:])]
        self.assertTrue(all(0.019 < g < 0.035 for g in gaps), gaps)
        hand.tap("l3").press("mid_right").wait(0.01).control.let_go()  # cut off in the middle
        self.assertEqual(hand.out.held, [])

    def test_pressing_a_stick_in_does_not_move_anything(self):
        hand = Hand().press("l3", "r3")
        hand.ls, hand.rs = (0.6, 0.3), (0.0, -0.7)
        hand.wait(0.3)
        self.assertEqual((hand.out.x, hand.out.y, hand.out.wheel_y), (0.0, 0.0, 0))
        hand.release("l3", "r3").wait(0.3)
        self.assertGreater(hand.out.x, 10)
        self.assertLess(hand.out.wheel_y, 0)

    def test_talking_lasts_as_long_as_the_finger(self):
        hand = Hand().press("r2").wait(1.0)
        self.assertEqual(hand.said, [("talk", "write", "down")])
        hand.release("r2")
        self.assertEqual(hand.said[1:], [("talk", "write", "up")])
        hand = Hand().press("l2").press("r2").wait(0.8).release("l2").wait(0.3).release("r2")
        self.assertEqual(hand.said, [("talk", "command", "down"), ("talk", "command", "up")])
        hand = Hand().tap("r2")
        self.assertEqual(hand.said, [("talk", "write", "down"), ("talk", "write", "tap")])
        self.assertEqual(hand.take(), "")

    def test_r2_a_moment_before_l2_is_still_a_command(self):
        """Nobody presses two buttons in the very same moment."""
        hand = Hand().press("r2").wait(0.3).press("l2").wait(0.8).release("r2", "l2")
        self.assertEqual(hand.said, [("talk", "write", "down"), ("talk", "command", "switch"), ("talk", "command", "up")])
        hand = Hand().press("r2").wait(1.5).press("l2").wait(0.3).release("l2").release("r2")  # much later it means the slow mouse
        self.assertEqual(hand.said, [("talk", "write", "down"), ("talk", "write", "up")])

    def test_letting_go_of_everything_ends_the_talking(self):
        hand = Hand().press("r2").wait(1.0)
        hand.control.let_go()
        self.assertEqual(hand.said[-1], ("talk", "write", "cancel"))
        hand.wait(0.2).release("r2")
        self.assertEqual(len(hand.said), 2)

    def test_the_screen_keyboard_is_asked_for_by_name(self):
        hand = Hand().tap("mid_left")
        self.assertEqual((hand.take(), hand.said), ("", [("keyboard",)]))

    def test_every_button_has_a_name_for_its_job(self):
        for layer in (1, 2):
            for control, action in LAYOUT[layer].items():
                self.assertIn(control, BUTTONS)
                self.assertTrue(T.DO[layer].get(control), (layer, control))
        self.assertEqual(set(BUTTONS) - set(LAYOUT[1]), {"l2", "mid_right"})

    def test_copy_and_friends_are_announced(self):
        hand = Hand().press("l2").tap("dpad_up").tap("face_down")
        self.assertEqual(hand.said, [("did", "dpad_up", 2)])


class SwitchTest(unittest.TestCase):
    def test_one_step(self):
        hand = Hand().tap("r1")
        self.assertEqual(hand.take(), "+alt +tab -tab")
        hand.wait(0.4)
        self.assertEqual(hand.take(), "")
        hand.wait(0.4)
        self.assertEqual((hand.take(), hand.out.held), ("-alt", []))

    def test_several_steps_and_back(self):
        hand = Hand().tap("r1").wait(0.3).tap("r1").wait(0.3).tap("l1").wait(0.5)
        self.assertEqual(hand.take(), "+alt +tab -tab +tab -tab +shift +tab -tab -shift")
        hand.wait(0.3)
        self.assertEqual(hand.take(), "-alt")

    def test_holding_walks_on(self):
        hand = Hand().press("r1").wait(1.5)
        self.assertGreaterEqual(hand.take().split().count("+tab"), 3)
        hand.release("r1").wait(1.0)
        self.assertEqual(hand.out.held, [])

    def test_click_takes_it_and_esc_leaves_it(self):
        hand = Hand().tap("r1").tap("face_down").wait(0.2)
        self.assertEqual(hand.take(), "+alt +tab -tab -alt")  # the click is used up by choosing
        hand = Hand().tap("r1").tap("r1").tap("face_right")  # never Alt+Esc, which is another shortcut
        self.assertEqual(hand.take(), "+alt +tab -tab +tab -tab" + 2 * " +shift +tab -tab -shift")
        self.assertEqual(hand.wait(0.2).take(), "-alt")
        self.assertEqual(hand.tap("face_right").take(), "+esc -esc")
        hand = Hand().tap("l1").tap("face_right").wait(0.2)
        self.assertEqual(hand.take(), "+alt +shift +tab -tab -shift +tab -tab -alt")
        hand = Hand().tap("r1").tap("face_left")  # any other button would mean Alt and something
        self.assertEqual((hand.take(), hand.out.held), ("+alt +tab -tab", ["alt"]))

    def test_arrows_move_in_the_list(self):
        hand = Hand().tap("r1").wait(0.5).tap("dpad_right").wait(0.5)
        self.assertEqual(hand.take(), "+alt +tab -tab +tab -tab")
        hand.wait(0.3)
        self.assertEqual(hand.take(), "-alt")


class MenuTest(unittest.TestCase):
    """While something of GP++ is open, the stick and the buttons are for it alone."""

    def test_the_upper_button_opens_the_round_menu(self):
        hand = Hand().tap("face_up")
        self.assertEqual((hand.take(), hand.said, hand.control.menu.name), ("", [("menu", "open", "ring")], "ring"))
        hand = Hand().press("l2").tap("face_up")
        self.assertEqual((hand.said, hand.control.menu.name), ([("menu", "open", "prompts")], "prompts"))

    def test_nothing_reaches_the_program_meanwhile(self):
        hand = Hand().tap("face_up")
        hand.ls, hand.rs = (1.0, 0.0), (0.0, -1.0)
        hand.wait(0.3)
        for control in ("dpad_down", "l1", "r1", "r2", "r3", "l3", "mid_left"):
            hand.tap(control)
        self.assertEqual((hand.take(), hand.out.x, hand.out.wheel_y), ("", 0.0, 0))
        self.assertEqual(hand.said, [("menu", "open", "ring")])

    def test_what_was_held_is_let_go_first(self):
        hand = Hand().press("face_down", "dpad_up").press("face_up")
        self.assertEqual(hand.out.held, [])
        hand.release("face_down", "dpad_up", "face_up")
        self.assertEqual(hand.out.held, [])

    def test_the_four_answers(self):
        for control, answer in (("face_down", "ok"), ("face_left", "pin"), ("face_right", "back"), ("face_up", "close")):
            hand = Hand().tap("face_up")
            hand.ls = (1.0, 0.0)
            hand.wait(0.05).tap(control)
            self.assertEqual((hand.take(), hand.said[1:]), ("", [("menu", answer, "ring", 2)]), control)

    def test_waits_after_an_answer_until_it_is_told_what_comes_next(self):
        hand = Hand().tap("face_up").press("dpad_right").tap("face_down").tap("face_down").tap("face_right")
        self.assertEqual(hand.said[1:], [("menu", "ok", "ring", 2)])
        hand.control.show(Rows("buttons", 5))
        hand.tap("dpad_down").tap("face_down")
        self.assertEqual(hand.said[2:], [("menu", "ok", "buttons", 1)])
        hand.control.show(None)
        self.assertEqual(hand.tap("face_down").take(), "+mouse_left -mouse_left")

    def test_nobody_answers(self):
        """Should the window thread hang, the controller must not hang with it."""
        hand = Hand().tap("face_up").tap("face_right").wait(3.5)
        self.assertEqual((hand.control.menu, hand.said[-1]), (None, ("menu", "gone")))

    def test_the_stick_rests_before_it_moves_the_mouse_again(self):
        """People choose and confirm while still pushing the stick."""
        hand = Hand().tap("face_up")
        hand.ls = (0.0, 1.0)
        hand.wait(0.1).tap("face_down").control.show(None)
        hand.wait(0.5)
        self.assertEqual(hand.out.y, 0.0)
        hand.ls = (0.0, 0.0)
        hand.wait(0.05)
        hand.ls = (0.0, 1.0)
        self.assertLess(hand.wait(0.1).out.y, -5)

    def test_closes_by_itself(self):
        hand = Hand().tap("face_up").wait(20)
        self.assertEqual((hand.control.menu, hand.said[-1]), (None, ("menu", "gone")))

    def test_pausing_and_letting_go_close_it(self):
        hand = Hand().tap("face_up").press("mid_right").wait(1.1)
        self.assertEqual((hand.control.menu, hand.said[1:]), (None, [("menu", "gone"), ("paused",)]))
        hand = Hand().tap("face_up")
        hand.control.let_go()
        self.assertEqual((hand.control.menu, hand.said[-1]), (None, ("menu", "gone")))

    def test_pointing_at_a_button_moves_the_mouse_but_does_not_click(self):
        hand = Hand()
        hand.control.show(Point("point"))
        hand.wait(0.02).ls = (1.0, 0.0)
        hand.rs = (0.0, -1.0)  # it may have to be scrolled into view
        hand.wait(0.2).tap("face_down")
        self.assertGreater(hand.out.x, 20)
        self.assertLess(hand.out.wheel_y, -50)
        self.assertEqual((hand.take(), hand.said), ("", [("menu", "ok", "point", None)]))

    def test_a_name_can_be_spoken_only_where_one_is_asked_for(self):
        hand = Hand()
        hand.control.show(Rows("names", 3, talks=True))
        hand.press("r2").wait(0.8).release("r2")
        self.assertEqual(hand.said, [("talk", "write", "down"), ("talk", "write", "up")])
        hand.control.show(None)
        self.assertEqual(hand.said[-1], ("talk", "write", "up"))


class CarefulTest(unittest.TestCase):
    """The Enter button in a program that may be asking for permission. Some of them
    take the Enter key for a yes, so it is never sent before somebody has looked."""

    def hand(self, offered=False):
        hand = Hand()
        hand.control.special = CAREFUL
        hand.control.offered = hand.now if offered else None
        return hand

    def test_a_press_is_only_told(self):
        hand = self.hand().tap("face_left")
        self.assertEqual((hand.take(), hand.said), ("", [("enter", "down"), ("enter", "up")]))

    def test_a_tap_answers_nothing(self):
        hand = self.hand(offered=True).press("face_left").wait(0.4)
        self.assertTrue(0.7 < hand.control.approving < 1.0)
        hand.release("face_left")
        self.assertEqual((hand.take(), hand.said, hand.control.approving), ("", [("enter", "down"), ("enter", "up")], 0.0))

    def test_half_a_second_is_a_yes(self):
        hand = self.hand(offered=True).press("face_left").wait(0.51)
        self.assertEqual((hand.said, hand.control.approving), ([("enter", "down"), ("enter", "held")], 0.0))
        hand.wait(3.0).release("face_left")   # only one, however long it is held, and no more news
        self.assertEqual((hand.take(), len(hand.said)), ("", 2))

    def test_the_time_begins_when_the_question_was_shown(self):
        """It came up while someone was already pressing Enter for something else."""
        hand = self.hand().press("face_left").wait(0.6)
        hand.control.offered = hand.now
        self.assertEqual(hand.wait(0.4).said, [("enter", "down")])
        self.assertEqual(hand.wait(0.15).said[1:], [("enter", "held")])

    def test_without_a_question_holding_means_nothing(self):
        hand = self.hand().press("face_left").wait(2.0)
        self.assertEqual((hand.said, hand.control.approving), ([("enter", "down")], 0.0))

    def test_esc_is_a_no_while_there_is_a_question(self):
        hand = self.hand(offered=True).tap("face_right")
        self.assertEqual((hand.take(), hand.said), ("", [("enter", "no")]))
        self.assertEqual(self.hand().tap("face_right").take(), "+esc -esc")

    def test_everything_else_stays_as_it_is(self):
        hand = self.hand(offered=True).tap("face_down").press("l2").tap("face_left").tap("face_right")
        self.assertEqual(hand.take(), "+mouse_left -mouse_left +shift +enter -enter -shift +backspace -backspace")


class PauseTest(unittest.TestCase):
    def test_hold_to_pause_and_again_to_go_on(self):
        hand = Hand().press("mid_right").wait(0.8)
        self.assertFalse(hand.control.paused)
        self.assertTrue(0.6 < hand.control.holding < 1.0)
        hand.wait(0.3)
        self.assertTrue(hand.control.paused)
        hand.wait(2.0)
        self.assertTrue(hand.control.paused)  # one long press is one change
        hand.release("mid_right")
        hand.ls, hand.rs = (1.0, 0.0), (0.0, 1.0)
        hand.tap("face_down").tap("dpad_up").wait(0.5)
        self.assertEqual((hand.take(), hand.out.x, hand.out.wheel_y), ("", 0.0, 0))
        hand.ls = hand.rs = (0.0, 0.0)
        hand.press("mid_right").wait(1.1)
        self.assertFalse(hand.control.paused)
        hand.release("mid_right")
        self.assertEqual(hand.said, [("paused",), ("going",)])
        self.assertEqual(hand.tap("face_down").take(), "+mouse_left -mouse_left")

    def test_short_press_shows_the_hints(self):
        hand = Hand().tap("mid_right")
        self.assertEqual((hand.said, hand.control.paused), ([("hints",)], False))
        hand.press("mid_right").wait(1.1).release("mid_right").tap("mid_right")
        self.assertEqual(hand.said, [("hints",), ("paused",)])  # nothing else works while paused
        hand = Hand().press("mid_right").wait(0.7).release("mid_right")
        self.assertEqual((hand.said, hand.control.paused), ([], False))  # changed their mind halfway

    def test_pausing_lets_go_of_everything(self):
        hand = Hand().press("face_down", "dpad_up").tap("r1")
        self.assertEqual(sorted(hand.out.held), ["alt", "mouse_left", "up"])
        hand.press("mid_right").wait(1.1)
        self.assertEqual(hand.out.held, [])
        hand.release("mid_right", "face_down", "dpad_up")
        self.assertEqual(hand.out.held, [])


class SafetyTest(unittest.TestCase):
    def test_let_go(self):
        hand = Hand().press("face_down", "dpad_left", "face_left").tap("l1")
        hand.control.let_go()
        self.assertEqual(hand.out.held, [])
        hand.control.let_go()
        hand.take()
        hand.wait(0.5)  # still held by the fingers: nothing starts again by itself
        self.assertEqual(hand.take(), "")
        hand.release("face_down", "dpad_left", "face_left")
        self.assertEqual(hand.take(), "")
        self.assertEqual(hand.tap("face_down").take(), "+mouse_left -mouse_left")

    def test_held_from_before_does_nothing(self):
        out = Out()
        control = Control(out, lambda *_: None)
        held = PadState({c: float(c == "face_down") for c in BUTTONS})
        for i in range(50):
            control.step(held, i / 200, "all")
        control.step(PadState({c: 0.0 for c in BUTTONS}), 1.0, "all")
        self.assertEqual(out.log, [])

    def test_a_trembling_trigger_is_one_press(self):
        out = Out()
        control = Control(out, lambda *_: None)
        for i, v in enumerate((0.0, 0.0, 0.55, 0.45, 0.52, 0.42, 0.9, 0.2, 0.0)):
            control.step(PadState({c: v if c == "face_down" else 0.0 for c in BUTTONS}), i / 200, "all")
        self.assertEqual(out.log, ["+mouse_left", "-mouse_left"])


class ScopeTest(unittest.TestCase):
    """What the controller may do while GP++ itself is in front."""

    def test_own_window_leaves_the_buttons_to_the_app(self):
        hand = Hand("own")
        for control in ("dpad_up", "face_left", "face_right", "face_up", "mid_left", "l3", "r3"):
            hand.tap(control)
        self.assertEqual((hand.take(), hand.said), ("", []))
        hand.tap("r2")  # a spoken command works from everywhere
        self.assertEqual([s[0] for s in hand.said], ["talk", "talk"])
        self.assertEqual(hand.tap("face_down").take(), "")   # opens the chosen tile, which the app does
        hand.ls = (1.0, 0.0)
        hand.wait(0.1)
        hand.ls = (0.0, 0.0)
        self.assertGreater(hand.out.x, 10)
        self.assertEqual(hand.tap("face_down").take(), "+mouse_left -mouse_left")  # the mouse was used last
        hand.tap("dpad_right")
        self.assertEqual(hand.tap("face_down").take(), "")
        self.assertEqual(hand.tap("r1").take(), "+alt +tab -tab")

    def test_practice(self):
        hand = Hand("practice")
        self.assertEqual(hand.tap("face_down").tap("dpad_up").tap("face_left").take(),
                         "+mouse_left -mouse_left +up -up +enter -enter")
        for control in ("l1", "r1", "mid_left", "face_right", "r3"):
            self.assertEqual(hand.tap(control).take(), "", control)
        self.assertEqual(hand.tap("l3").wait(0.1).take().count("+mouse_left"), 2)
        hand.press("l2")
        self.assertEqual(hand.tap("face_down").take(), "+mouse_right -mouse_right")
        for control in ("dpad_up", "dpad_down", "face_left", "l1", "mid_left"):
            self.assertEqual(hand.tap(control).take(), "", control)
        self.assertEqual(hand.said, [])
        hand.tap("face_up").control.show(None)  # both menus can be tried there
        hand.release("l2").tap("face_up").control.show(None)
        self.assertEqual(hand.said, [("menu", "open", "prompts"), ("menu", "open", "ring")])
        hand.press("mid_right").wait(1.1)
        self.assertTrue(hand.control.paused)

    def test_a_page_with_lists_and_text_fields(self):
        hand = Hand("page")
        self.assertEqual(hand.tap("face_right").tap("dpad_down").tap("face_left").tap("face_down").take(),
                         "+esc -esc +down -down +enter -enter +mouse_left -mouse_left")
        for control in ("l1", "r1", "face_up", "r3"):
            self.assertEqual(hand.tap(control).take(), "", control)
        hand.press("l2").tap("face_right")
        self.assertEqual(hand.take(), "+backspace -backspace")

    def test_changing_window_while_holding(self):
        hand = Hand("own")
        hand.ls = (1.0, 0.0)
        hand.wait(0.05)
        hand.ls = (0.0, 0.0)
        hand.press("face_down")
        hand.scope = "all"  # the click brought another window to the front
        hand.release("face_down")
        self.assertEqual((hand.take(), hand.out.held), ("+mouse_left -mouse_left", []))


if __name__ == "__main__":
    unittest.main()
