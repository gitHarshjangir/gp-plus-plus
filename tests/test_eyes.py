import time
import unittest
from unittest import mock

from gpp import uia
from gpp.apps import Profiles
from gpp.eyes import Eyes, Question, find, mark_of, place_of, point_at, question
from gpp.fakeapp import FakeProgram
from gpp.uia import Button

PROFILES = Profiles()
AREA = (0, 0, 1000, 800)


def button(name, x=100, y=700, on=True, seen=True, sort="btn", wide=90, high=30, kind=50000, element=None):
    return Button(name, kind, (x, y, x + wide, y + high), on, seen, sort, element)


class WindowsTest(unittest.TestCase):
    """Real buttons in a real window, which is outside the screen."""

    @classmethod
    def setUpClass(cls):
        cls.program = FakeProgram([("Allow once", 20, 20, 120, 34), ("Deny", 160, 20, 120, 34), ("", 300, 20, 34, 34),
                                   ("Purana", 360, 20, 90, 34)])
        cls.program.switch("Purana", False)

    @classmethod
    def tearDownClass(cls):
        cls.program.close()

    def buttons(self):
        return [b for b in uia.buttons(self.program.handle) if b.box[1] > 60 + 25 and b.box[0] < -4000 + 480]  # without its title bar

    def test_finds_them_in_their_order(self):
        found = self.buttons()
        self.assertEqual([(b.name, b.on) for b in found], [("Allow once", True), ("Deny", True), ("", True), ("Purana", False)])
        self.assertEqual([b.box[2] - b.box[0] for b in found], [120, 120, 34, 90])
        self.assertTrue(found[0].box[0] < found[1].box[0] < found[2].box[0])

    def test_presses_exactly_that_one(self):
        self.program.take()
        for b in self.buttons()[:2]:
            self.assertTrue(uia.press(b))
        time.sleep(0.05)
        self.assertEqual(self.program.take()[0], ["Allow once", "Deny"])

    def test_knows_the_same_one_again(self):
        first, second = self.buttons(), self.buttons()
        self.assertTrue(uia.same(first[0], second[0]))
        self.assertFalse(uia.same(first[0], second[1]))

    def test_a_window_that_is_gone_has_none(self):
        self.assertEqual(uia.buttons(0x7FFFFFF), [])


class QuestionTest(unittest.TestCase):
    """Is a program asking for permission? Names as the programs of December 2026 have them."""

    def ask(self, profile, *names, **more):
        found = question([button(n, 100 + 100 * i, **more) for i, n in enumerate(names)], *PROFILES[profile].approve)
        return found and (found.yes.name, found.no.name)

    def test_real_questions(self):
        for profile, names, answer in (
                ("claude", ("Deny", "Always allow", "Allow once"), ("Allow once", "Deny")),
                ("claude", ("Deny Esc", "Allow once Ctrl+Shift+Enter"), ("Allow once", "Deny")),
                ("claude", ("Keep planning", "Approve"), ("Approve", "Keep planning")),
                ("claude", ("1. Allow once", "2. Always allow", "3. Deny"), ("Allow once", "Deny")),
                ("claude", ("Decline", "Allow"), ("Allow", "Decline")),
                ("chatgpt", ("Deny", "Always allow", "Always allow options", "Allow once"), ("Allow once", "Deny")),
                ("chatgpt", ("Deny", "Always allow", "Allow this conversation"), ("Allow this conversation", "Deny")),
                ("antigravity", ("Deny", "AllowAlt+\u23ce"), ("Allow", "Deny")),
                ("antigravity", ("Always Allow", "Deny", "Allow Once"), ("Allow Once", "Deny")),
                ("antigravity", ("Deny", "Confirm Browser Interaction"), ("Confirm Browser Interaction", "Deny"))):
            self.assertEqual(self.ask(profile, *names), answer, (profile, names))

    def test_no_question(self):
        for names in (("New", "Search", "Send"), ("Allow once",), ("Deny",), ("Deny", "Always allow"), ("Deny", "Approved"),
                      ("Deny", "Allow once a week"), ("Deny", "Allowed sites"), ("Reject all", "Accept all")):
            for profile in ("claude", "chatgpt", "antigravity"):
                self.assertIsNone(self.ask(profile, *names), names)
        self.assertIsNone(self.ask("claude", "Deny", "Allow once", on=False))

    def test_other_programs_never_ask(self):
        self.assertIsNone(self.ask("any", "Allow once", "Deny"))
        self.assertIsNone(self.ask("browser", "Allow once", "Deny"))

    def test_both_answers_belong_together(self):
        buttons = [button("Allow", y=40), button("Deny", y=700)]
        self.assertIsNone(question(buttons, *PROFILES["claude"].approve))

    def test_the_lowest_of_several_and_never_one_out_of_sight(self):
        two = [button("Allow once", y=200), button("Deny", 300, 200), button("Allow once", y=600), button("Deny", 300, 600)]
        self.assertEqual(question(two, *PROFILES["claude"].approve).yes.box[1], 600)
        hidden = [b._replace(seen=False) for b in two[2:]]
        self.assertEqual(question(two[:2] + hidden, *PROFILES["claude"].approve).yes.box[1], 200)
        self.assertFalse(question(hidden, *PROFILES["claude"].approve).seen)


class PlaceTest(unittest.TestCase):
    """Buttons are remembered, and found again when the window has another size."""

    def test_near_an_edge_it_moves_with_that_edge(self):
        for point, moved in (((950, 20), (1350, 20)), ((30, 780), (30, 580)), ((500, 400), (700, 300))):
            place = place_of(point, AREA, 1.0)
            self.assertEqual(point_at(place, AREA, 1.0), point)
            self.assertEqual(point_at(place, (0, 0, 1400, 600), 1.0), moved)

    def test_another_screen_with_larger_things(self):
        place = place_of((950, 20), AREA, 1.0)
        self.assertEqual(point_at(place, (100, 100, 2100, 1700), 2.0), (2000, 140))

    def test_not_outside_of_the_window(self):
        self.assertIsNone(point_at(place_of((390, 20), AREA, 1.0), (0, 0, 300, 300), 1.0))

    def test_by_its_name(self):
        mark = mark_of(button("Inbox 3", 40, 100), AREA, 1.0)
        again = [button("Outbox 3", 40, 100), button("Inbox 12", 40, 260)]
        self.assertIs(find(mark, again, AREA, 1.0), again[1])
        self.assertIsNone(find(mark, again[:1], AREA, 1.0))
        self.assertIsNone(find(mark, [again[1]._replace(kind=50019)], AREA, 1.0))

    def test_several_with_the_same_name(self):
        """There is a Copy button below every answer."""
        copies = [button("Copy", 40, y) for y in (100, 300, 700)]
        self.assertIs(find(mark_of(copies[2], AREA, 1.0), copies, AREA, 1.0), copies[2])

    def test_without_a_name_the_place_decides(self):
        icons = [button("", x, 10, sort="icon", wide=30) for x in (800, 840, 880)] + [button("", 845, 10, sort="other", wide=30)]
        mark = mark_of(icons[1], AREA, 1.0)
        wider = (0, 0, 1200, 800)
        moved = [b._replace(box=(b.box[0] + 200, 10, b.box[2] + 200, 40)) for b in icons]
        self.assertIs(find(mark, moved, wider, 1.0), moved[1])
        self.assertIsNone(find(mark, [button("", 100, 600, sort="icon", wide=30)], wider, 1.0))  # somewhere else entirely

    def test_a_program_that_shows_no_buttons_at_all(self):
        mark = mark_of((950, 20), AREA, 1.0)
        self.assertEqual(find(mark, [], (0, 0, 1400, 600), 1.0), (1350, 20))


class Screen:
    """What Eyes would see: buttons that a test can change."""

    def __init__(self):
        self.now, self.pressed, self.text, self.slow = [], [], False, 0.0

    def buttons(self, window):
        time.sleep(self.slow)
        if self.now is None:
            raise OSError("no answer")
        return list(self.now)

    def press(self, b):
        self.pressed.append(b.name)
        return b.name != "Stur"

    def same(self, a, b):
        return a.element == b.element

    def writing(self):
        return self.text


class EyesTest(unittest.TestCase):
    ASK = [button("Allow once", element=1), button("Deny", 300, element=2)]
    NAMES = PROFILES["claude"].approve

    def setUp(self):
        self.screen, self.told = Screen(), []
        self.clicked = []
        self.eyes = Eyes(lambda *what: self.told.append(what), self.screen, lambda *at: self.clicked.append(at) or True, every=0.02)
        self.eyes.start()
        self.addCleanup(self.eyes.stop)

    def until(self, kind, count=1):
        end = time.perf_counter() + 2
        while time.perf_counter() < end:
            got = [t[1:] for t in self.told if t[0] == kind]
            if len(got) >= count:
                return got[-1]
            time.sleep(0.003)
        self.fail(f"no {kind} in {self.told}")

    def test_reads_when_asked(self):
        self.screen.now = [button("New"), button("Search")]
        self.eyes.read(7)
        window, found = self.until("buttons")
        self.assertEqual((window, [b.name for b in found]), (7, ["New", "Search"]))

    def test_tells_when_a_question_comes_and_goes(self):
        self.eyes.watch(7, self.NAMES)
        time.sleep(0.1)
        self.assertEqual(self.told, [])
        self.screen.now = self.ASK
        self.assertEqual(self.until("question")[1], Question(*self.ASK))
        time.sleep(0.1)
        self.assertEqual(len(self.told), 1)
        self.screen.now = []
        self.assertIsNone(self.until("question", 2)[1])

    def test_another_question_in_the_same_place_is_told_too(self):
        self.screen.now = self.ASK
        self.eyes.watch(7, self.NAMES)
        self.until("question")
        self.screen.now = [b._replace(element=b.element + 10) for b in self.ASK]
        self.assertEqual(self.until("question", 2)[1].yes.element, 11)

    def test_does_not_look_when_nobody_wants_it(self):
        self.screen.now = self.ASK
        self.eyes.watch(7, self.NAMES)
        self.until("question")
        self.eyes.watch(0, ())
        self.told.clear()
        self.screen.now = []
        time.sleep(0.1)
        self.assertEqual(self.told, [])

    def test_a_fresh_look_before_enter(self):
        for now, text in ((self.ASK, False), ([], True), ([], False)):
            self.screen.now, self.screen.text = now, text
            self.told.clear()
            self.eyes.check("ticket", 7, self.NAMES)
            self.assertEqual(self.until("checked"), ("ticket", Question(*now) if now else None, text))

    def test_a_program_that_cannot_be_read_does_not_ask(self):
        self.screen.now = None
        self.eyes.check("ticket", 7, self.NAMES)
        self.assertEqual(self.until("checked"), ("ticket", None, False))
        self.eyes.read(7)
        self.assertEqual(self.until("buttons"), (7, []))

    def test_a_program_that_wants_a_real_click(self):
        """Claude takes some answers only from the mouse. Then the question is still there afterwards."""
        self.screen.now = self.ASK
        self.eyes.watch(7, self.NAMES)
        self.until("question")
        with mock.patch("gpp.eyes.SETTLE", 0.03):
            self.eyes.answer(7, self.ASK[0])
            self.assertEqual(self.until("ignored"), (7, self.ASK[0]))
            time.sleep(0.1)
            self.assertEqual(len([t for t in self.told if t[0] == "ignored"]), 1)
            self.told.clear()
            self.eyes.answer(7, self.ASK[0])
            self.until("answered")
            self.screen.now = []
            time.sleep(0.15)
        self.assertEqual([t for t in self.told if t[0] == "ignored"], [])

    def test_an_error_never_swallows_an_enter(self):
        """Something in here breaks: Enter must go on working, and so must the thread."""
        self.screen.same = None
        self.screen.now = self.ASK
        self.eyes.last = Question(*self.ASK)
        self.eyes.check("first", 7, self.NAMES)
        self.assertEqual(self.until("checked"), ("first", None, False))
        self.assertEqual(self.until("broke")[0][:9], "TypeError")
        del self.screen.same
        self.eyes.check("second", 7, self.NAMES)
        self.assertEqual(self.until("checked", 2)[0], "second")

    def test_presses_without_the_mouse_where_that_works(self):
        for name, opens, clicked in (("Share", False, []), ("Model", True, [(7, 145, 515)]), ("Stur", False, [(7, 145, 515)])):
            self.told.clear()
            self.clicked.clear()
            b = button(name, element=1)._replace(opens=opens)
            self.screen.now = [b._replace(box=(100, 500, 190, 530))]  # the page has moved since
            self.eyes.press(7, b, name)
            self.assertEqual((self.until("pressed"), self.clicked), ((name, True), clicked))

    def test_a_place_is_clicked(self):
        self.eyes.press(7, (30, 40), "Bhejo")
        self.assertEqual((self.until("pressed"), self.clicked), (("Bhejo", True), [(7, 30, 40)]))

    def test_a_button_that_is_gone_is_not_clicked(self):
        self.eyes.press(7, button("Share", element=1), "Share")
        self.assertEqual((self.until("pressed"), self.clicked, self.screen.pressed), (("Share", False), [], []))

    def test_presses_the_answer_only_if_it_is_still_the_same_question(self):
        self.screen.now = self.ASK
        self.eyes.answer(7, self.ASK[0])
        self.assertEqual(self.until("answered"), ("Allow once", True))
        self.assertEqual(self.screen.pressed, ["Allow once"])
        self.screen.now = [b._replace(element=b.element + 10) for b in self.ASK]  # another one took its place
        self.eyes.answer(7, self.ASK[0])
        self.assertEqual(self.until("answered", 2), ("Allow once", False))
        self.screen.now = [self.ASK[0]._replace(on=False), self.ASK[1]]
        self.eyes.answer(7, self.ASK[0])
        self.until("answered", 3)
        self.assertEqual(self.screen.pressed, ["Allow once"])


if __name__ == "__main__":
    unittest.main()
