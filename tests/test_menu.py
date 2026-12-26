import math
import unittest

from gpp.menu import IDLE, PAGE, Point, Ring, Rows

NOBODY = {}


def toward(degrees, push=1.0):
    """A stick pushed that way; 0 is up, 90 is right."""
    return push * math.sin(math.radians(degrees)), push * math.cos(math.radians(degrees))


class RingTest(unittest.TestCase):
    def setUp(self):
        self.ring = Ring("ring")

    def point(self, *stick):
        self.ring.step(stick, [], NOBODY, 0.0)
        return self.ring.chosen

    def test_every_direction_has_its_entry(self):
        self.assertIsNone(self.ring.chosen)
        for i in range(8):
            for off in (-20, 0, 20):
                self.ring.chosen = None
                self.assertEqual(self.point(*toward(i * 45 + off)), i, (i, off))

    def test_stays_chosen_when_the_stick_is_let_go(self):
        self.point(*toward(90))
        self.assertEqual(self.point(0.0, 0.0), 2)
        self.assertEqual(self.point(*toward(270, 0.3)), 2)  # a cheap stick swings a little to the other side

    def test_does_not_flicker_between_two(self):
        self.point(*toward(90))
        self.assertEqual(self.point(*toward(90 + 25)), 2)
        self.assertEqual(self.point(*toward(90 + 32)), 3)
        self.assertEqual(self.point(*toward(90 + 20)), 3)

    def test_arrows_go_that_way_round(self):
        def press(*arrows):
            for arrow in arrows:
                self.ring.step((0.0, 0.0), ["dpad_" + arrow], NOBODY, 0.0)
            return self.ring.chosen
        self.assertEqual(press("up"), 0)              # the first one goes straight there
        self.assertEqual(press("right"), 1)
        self.assertEqual(press("right"), 2)
        self.assertEqual(press("down", "down"), 4)
        self.assertEqual(press("up"), 0)              # straight across
        self.assertEqual(press("left", "left", "left"), 6)
        self.assertEqual(press("up"), 7)

    def test_how_the_stick_leans_is_shown(self):
        self.point(0.3, -0.2)
        self.assertEqual(self.ring.lean, (0.3, -0.2))


class RowsTest(unittest.TestCase):
    def setUp(self):
        self.rows, self.now = Rows("buttons", 30), 50.0

    def hold(self, stick=(0.0, 0.0), down=(), seconds=0.01):
        """Moves the time on in small steps, as the drive thread does."""
        for _ in range(max(1, round(seconds / 0.005))):
            self.now += 0.005
            self.rows.step(stick, [], dict.fromkeys(down, True), self.now)
        return self.rows.chosen

    def test_one_push_is_one_step(self):
        self.assertEqual(self.hold((0.0, -1.0), seconds=0.15), 1)
        self.assertEqual(self.hold(), 1)
        self.assertEqual(self.hold((0.0, 0.8), seconds=0.1), 0)
        self.assertEqual(self.hold(), 0)
        self.assertEqual(self.hold(down=["dpad_down"], seconds=0.2), 1)

    def test_held_it_walks_and_a_full_push_is_faster(self):
        gentle = self.hold((0.0, -0.6), seconds=1.2)
        self.setUp()
        full = self.hold((0.0, -1.0), seconds=1.2)
        self.assertTrue(4 <= gentle < full <= 20, (gentle, full))

    def test_stops_at_both_ends(self):
        self.assertEqual(self.hold((0.0, 1.0), seconds=1.0), 0)
        self.assertEqual(self.hold((0.0, -1.0), seconds=9.0), 29)

    def test_l1_and_r1_turn_the_page(self):
        self.rows.step((0.0, 0.0), ["r1"], NOBODY, self.now)
        self.assertEqual(self.rows.chosen, PAGE)
        for _ in range(9):
            self.rows.step((0.0, 0.0), ["r1"], NOBODY, self.now)
        self.assertEqual(self.rows.chosen, 29)
        self.rows.step((0.0, 0.0), ["l1"], NOBODY, self.now)
        self.assertEqual(self.rows.chosen, 29 - PAGE)

    def test_sideways_means_nothing(self):
        self.assertEqual(self.hold((1.0, -0.3), ["dpad_left"], seconds=1.0), 0)

    def test_an_empty_list_has_nothing_to_choose(self):
        self.rows = Rows("buttons", 0)
        self.assertIsNone(self.hold((0.0, -1.0), seconds=0.5))
        self.rows.count = 3  # they have arrived
        self.assertEqual(self.hold(), 0)


class IdleTest(unittest.TestCase):
    def test_closes_by_itself_when_nobody_uses_it(self):
        for panel in (Ring("ring"), Rows("buttons", 9), Point("point")):
            panel.step((0.0, 0.0), [], NOBODY, 100.0)
            self.assertFalse(panel.idle(100.0 + IDLE - 1))
            self.assertTrue(panel.idle(100.0 + IDLE + 1))
            panel.step((1.0, 0.0), [], NOBODY, 110.0)
            self.assertFalse(panel.idle(101.0 + IDLE))
            panel.step((0.0, 0.0), [], {"r2": True}, 120.0)   # someone speaks a name for a long time
            self.assertFalse(panel.idle(111.0 + IDLE))


if __name__ == "__main__":
    unittest.main()
