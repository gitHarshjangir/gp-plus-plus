import tempfile
import time
import types
import unittest
from pathlib import Path
from unittest import mock

from gpp import text as T
from gpp.apps import Here, Profiles
from gpp.commands import Catalog, Mine
from gpp.control import CAREFUL
from gpp.eyes import Question
from gpp.front import TRIES, Front
from gpp.menu import Ring, Rows
from gpp.pad import STEPS as CONTROLS
from gpp.practice import Practice
from gpp.uia import Button

PROFILES = Profiles()
GPP, WINDOW, OTHER = 11, 22, 33


def button(name, x=100, y=700, on=True, seen=True, kind=50000):
    return Button(name, kind, (x, y, x + 90, y + 30), on, seen, "btn", None)


ASK = Question(button("Allow once"), button("Deny", 300))


class Overlay:
    """Remembers what would be on the screen."""

    def __init__(self):
        self.drawn, self.said, self.shown, self.asked, self.framed = None, [], {}, "", None

    def ring(self, title, entries, menu, about, keys, boxes):
        self.drawn, self.keys, self.boxes = ("ring", title, entries, menu), dict(keys), boxes

    def rows(self, title, about, rows, menu, keys):
        self.drawn, self.keys, self.about = ("rows", title, rows, menu), dict(keys), about

    def point(self, menu, hit):
        self.drawn, self.hit = ("point", "", (), menu), hit

    def close_menu(self):
        self.drawn = None

    def frame(self, box):
        self.framed = box

    def jobs(self, name, jobs):
        self.hints = name, jobs

    def say(self, kind, words, seconds=1.0):
        self.said.append(words)

    def ask(self, yes, no):
        self.asked, self.refuse = yes, no

    def put(self, **values):
        self.shown |= values


class Eyes:
    """Writes down what it is asked for; the test gives the answers."""

    def __init__(self):
        self.watched, self.reads, self.checks, self.answers, self.presses = None, [], [], [], []

    def watch(self, window, names):
        self.watched = window, names

    def read(self, window):
        self.reads.append(window)

    def check(self, ticket, window, names):
        self.checks.append((ticket, window, names))

    def answer(self, window, b):
        self.answers.append((window, b.name))

    def press(self, window, thing, name):
        self.presses.append((window, thing.name if isinstance(thing, Button) else thing))


class App:
    """As much of the app as Front needs."""

    def __init__(self, folder):
        self.page, self.log, self.told = "home", lambda *words: None, types.SimpleNamespace(emit=lambda what: None)
        self.overlay, self.orders, self.keys = Overlay(), [], []
        self.driver = types.SimpleNamespace(window=GPP, status="on", rules=None, control=types.SimpleNamespace(menu=None), show=self.show)
        mine, self.written, self.made = Mine(folder), [], 0
        self.speech = types.SimpleNamespace(catalog=Catalog(mine), mine=mine, carry_out=self.orders.append,
                                            write=lambda parts, window: self.written.append((parts[0][1], window)))
        self.sender = types.SimpleNamespace(shortcut=self.keys.append)
        self.heard = []
        self.sounds = types.SimpleNamespace(play=lambda name, *more: self.heard.append(name))
        self.store = types.SimpleNamespace(path=Path(folder) / "controllers.json")

    def make_prompt(self):
        self.made += 1

    def show(self, menu):
        self.driver.control.menu = menu


class Base(unittest.TestCase):
    program = "any", "Notepad"
    area = (0, 0, 1000, 800)

    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.app, self.eyes, self.window = App(folder.name), Eyes(), WINDOW
        self.mouse = 0, 0
        self.later = []
        self.front = Front(self.app, self.eyes, lambda: self.window, lambda window: (self.area, 1.0), lambda: self.mouse,
                           lambda seconds, work: self.later.append(work))
        self.is_in_front(*self.program)

    def is_in_front(self, profile, name):
        self.front.now = lambda: Here(self.window, name, PROFILES[profile])
        self.front.told("here", self.front.now())

    def open(self, what="ring"):
        """What Control does when the button is pressed."""
        self.app.show(Ring(what) if what == "ring" else Rows(what, 0))
        self.front.menu("open", what)

    def choose(self, i, answer="ok"):
        menu = self.app.driver.control.menu
        menu.chosen, menu.answered = i, 1.0
        self.front.menu(answer, menu.name, i)

    @property
    def entries(self):
        return self.app.overlay.drawn[2]

    @property
    def names(self):
        return [entry.name for entry in self.entries]

    def closed(self):
        return self.app.overlay.drawn is None and self.app.driver.control.menu is None

    def orders(self):
        return [(order.id, order.what) for order in self.app.orders]


class HereTest(Base):
    def test_the_bar_says_what_is_in_front(self):
        self.front.told("here", Here(WINDOW, "Claude", PROFILES["claude"]))
        self.assertEqual(self.app.overlay.shown["app"], "Claude")
        self.front.told("here", Here(GPP, "python", PROFILES["any"]))
        self.assertEqual(self.app.overlay.shown["app"], "GP++")

    def test_the_list_of_all_buttons_says_what_they_do_there(self):
        usual = T.DO[1]["face_left"]
        for profile, name, different in (("any", "Notepad", set()), ("claude", "Claude", {"face_left", "face_right"}),
                                         ("youtube", "YouTube", {"face_left", "dpad_left", "dpad_right", "dpad_up", "dpad_down"})):
            self.front.told("here", Here(WINDOW, name, PROFILES[profile]))
            shown, jobs = self.app.overlay.hints
            self.assertEqual((shown, {c for c in jobs[1] if jobs[1][c] != T.DO[1][c]}, jobs[2]), (name, different, T.DO[2]))
        self.assertEqual(T.DO[1]["face_left"], usual)

    def test_every_program_that_changes_a_button_says_so(self):
        for p in PROFILES.values():
            self.front.told("here", Here(WINDOW, "x", p))
            changed = self.app.driver.rules.actions != {}
            self.assertEqual(self.app.overlay.hints[1][1]["face_left"] != T.DO[1]["face_left"], changed, p.id)


class LanguageTest(Base):
    def test_everything_open_changes_with_it(self):
        self.addCleanup(T.use, T.chosen)
        self.is_in_front("claude", "Claude")
        self.assertEqual(self.app.overlay.hints[1][1]["face_up"], "Round menu")
        T.use("hinglish")
        self.front.renamed()
        self.assertEqual((self.app.overlay.hints[1][1]["face_up"], self.app.overlay.shown["app"]), ("Gol menu", "Claude"))
        self.open()
        self.assertEqual((self.names[0], self.app.overlay.keys["ls"]), ("Nayi chat", "Chuno"))

    def test_before_anything_was_in_front(self):
        front = Front(self.app, self.eyes)
        front.renamed()
        self.assertIsNone(front.here)


class RingTest(Base):
    def test_opens_with_the_entries_of_the_program(self):
        self.open()
        kind, title, _, menu = self.app.overlay.drawn
        self.assertEqual((kind, title), ("ring", "Notepad"))
        self.assertIs(menu, self.app.driver.control.menu)  # the stick may have chosen something already
        self.assertEqual(self.names, ["New tab", "Search", "Save", "Close", "Prompts", "PC menu", "All buttons", "Undo"])
        self.assertTrue(all(e.there and not e.own for e in self.entries))

    def test_a_choice_is_carried_out_and_closes_it(self):
        self.open()
        self.choose(0)
        self.assertEqual((self.orders(), self.closed()), ([("tab.new", "ctrl t")], True))

    def test_every_program_has_its_own(self):
        for program, i, order in ((("claude", "Claude"), 0, ("chat.new", "ctrl n")), (("chatgpt", "ChatGPT"), 0, ("chat.new", "ctrl shift o")),
                                  (("youtube", "YouTube"), 7, ("video.captions", "c")), (("explorer", "File Explorer"), 1, ("folder.rename", "f2"))):
            self.setUp()
            self.is_in_front(*program)
            self.open()
            self.choose(i)
            self.assertEqual(self.orders(), [order])

    def test_the_click_without_a_choice_changes_nothing(self):
        self.open()
        self.choose(None)
        self.assertFalse(self.closed())
        self.assertIsNone(self.app.driver.control.menu.answered)  # it goes on listening
        self.assertEqual(self.orders(), [])

    def test_esc_and_the_upper_button_close_it(self):
        for answer in ("back", "close"):
            self.open()
            self.choose(2, answer)
            self.assertTrue(self.closed())
        self.assertEqual(self.orders(), [])

    def test_when_the_controller_closed_it_the_picture_goes_too(self):
        self.open()
        self.app.show(None)
        self.front.menu("gone")
        self.assertTrue(self.closed())

    def test_the_menu_of_windows_and_back(self):
        self.open()
        self.choose(5)
        self.assertEqual((self.app.overlay.drawn[1], self.names[2]), (T.PC_MENU, "Right half"))
        self.assertEqual((self.app.driver.control.menu.name, self.app.overlay.keys["face_right"]), ("pc", T.BACK))
        self.choose(None, "back")
        self.assertEqual(self.app.overlay.keys["face_right"], T.CLOSE)
        self.assertEqual(self.names[0], "New tab")
        self.choose(5)
        self.choose(2)
        self.assertEqual((self.orders(), self.closed()), ([("window.right", "win right")], True))

    def test_the_upper_button_closes_all_of_it(self):
        self.open()
        self.choose(5)
        self.choose(None, "close")
        self.assertTrue(self.closed())

    def test_another_program_in_front_closes_it(self):
        """What is chosen must not land in a window that has just come up."""
        self.open()
        self.window = OTHER
        self.is_in_front("claude", "Claude")
        self.assertTrue(self.closed())

    def test_on_the_desktop_it_is_the_menu_of_windows(self):
        self.is_in_front("desktop", "Desktop")
        self.open()
        self.assertEqual(self.names[0], "Start menu")
        self.choose(None, "back")
        self.assertTrue(self.closed())


class PressTest(Base):
    """Entries that press a button of the program itself."""

    program = "claude", "Claude"
    THERE = [button("Scheduled"), button("Your library", seen=False), button("Talk to Claude"), button("Mute"), button("New")]

    def test_only_what_is_on_the_screen_can_be_chosen(self):
        self.open()
        self.assertEqual(self.eyes.reads, [WINDOW])
        self.front.told("buttons", WINDOW, self.THERE)
        self.assertEqual([e.there for e in self.entries], [True, True, True, False, True, True, True, True])
        self.assertEqual([i for i, box in enumerate(self.app.overlay.boxes) if box], [2, 7])  # these can be shown in the program
        self.choose(3)
        self.assertFalse(self.closed())
        self.assertIsNone(self.app.driver.control.menu.answered)
        self.choose(2)
        self.assertEqual((self.eyes.presses, self.closed(), self.orders()), ([(WINDOW, "Scheduled")], True, []))

    def test_the_first_name_that_is_there_wins(self):
        """In a call the same place is for the microphone."""
        self.open()
        self.front.told("buttons", WINDOW, self.THERE)
        self.choose(7)
        self.assertEqual(self.eyes.presses, [(WINDOW, "Mute")])

    def test_quicker_than_the_program_answers(self):
        for i, pressed, said in ((2, [(WINDOW, "Scheduled")], []), (3, [], [T.NOT_ON_SCREEN])):
            self.setUp()
            self.open()
            self.choose(i)
            self.assertEqual((self.eyes.presses, self.closed()), ([], True))
            self.front.told("buttons", WINDOW, self.THERE)
            self.assertEqual((self.eyes.presses, self.app.overlay.said), (pressed, said))

    def test_buttons_of_another_window_are_not_mixed_in(self):
        self.open()
        self.front.told("buttons", OTHER, self.THERE)
        self.choose(2)
        self.assertEqual(self.eyes.presses, [])

    def test_a_press_that_did_not_work_is_said(self):
        self.front.told("pressed", "Scheduled", True)
        self.front.told("pressed", "Scheduled", False)
        self.assertEqual(self.app.overlay.said, ["Scheduled", T.NOT_PRESSED.format(name="Scheduled")])


class ListBase(Base):
    THERE = [button("Close", 960, 5)._replace(sort="WinCaptionButton"), button("New", 20, 60), button("Model", 700, 760, kind=50003), button("", 900, 60),
             button("Off", 20, 90, on=False), button("Away", 20, 900, seen=False), button("Help", 20, 300, kind=50005)]

    def list_(self, there=THERE):
        self.open()
        self.choose(6)
        self.front.told("buttons", WINDOW, there)

    @property
    def rows(self):
        return [row.name for row in self.app.overlay.drawn[2]]


class ListTest(ListBase):
    """"All buttons": everything that can be pressed in the program."""

    def test_shows_what_can_be_pressed_now(self):
        self.open()
        self.choose(6)
        self.assertEqual((self.app.overlay.drawn[0], self.app.overlay.about, self.rows), ("rows", T.READING, []))
        self.assertEqual(self.eyes.reads, [WINDOW])
        self.front.told("buttons", WINDOW, self.THERE)
        self.assertEqual(self.rows, ["New", "Model", T.NO_NAME, "Help", "Close", T.SHOW_IT])  # those of the window itself come last
        self.assertEqual(self.app.driver.control.menu.count, 6)
        self.assertEqual([row.box for row in self.app.overlay.drawn[2]][:2], [self.THERE[1].box, self.THERE[2].box])

    def test_a_line_that_is_gone_when_the_click_arrives(self):
        """The list has just become shorter; the controller did not know that yet."""
        self.list_()
        for answer in ("ok", "pin"):
            self.choose(6, answer)
            self.assertFalse(self.closed())
            self.assertIsNone(self.app.driver.control.menu.answered)

    def test_the_window_changed_its_size_while_the_list_was_open(self):
        self.list_(there=[])
        self.front.own.pin("Notepad", 2, {"name": "Send", "called": "", "kind": 0, "sort": "", "place": ["end", 100.0, "start", 40.0]})
        self.front.own.show("Notepad", self.front.own.pins("Notepad")[2])
        self.list_(there=[])
        self.assertTrue(self.app.overlay.drawn[2][0].own)
        self.area = (0, 0, 50, 50)
        self.choose(0, "pin")
        self.assertEqual(self.front.own.pins("Notepad"), {})

    def test_a_page_that_is_still_loading_is_read_again(self):
        """The window is there but its page is not yet: only the buttons of the window itself can be seen."""
        self.list_(there=self.THERE[:1])
        self.assertEqual((self.rows, self.app.overlay.about, len(self.later)), ([], T.READING, 1))
        self.later.pop()()
        self.assertEqual(self.eyes.reads, [WINDOW, WINDOW])
        self.front.told("buttons", WINDOW, self.THERE)
        self.assertEqual((self.rows[0], self.later), ("New", []))

    def test_but_not_for_ever_and_not_when_nobody_looks_any_more(self):
        self.list_(there=self.THERE[:1])
        for _ in range(TRIES - 1):
            self.front.told("buttons", WINDOW, self.THERE[:1])
        self.assertEqual(self.rows, [])
        self.front.told("buttons", WINDOW, self.THERE[:1])
        self.assertEqual((self.rows, len(self.later)), (["Close", T.SHOW_IT], TRIES))
        self.list_(there=self.THERE[:1])
        self.later.clear()
        self.choose(None, "close")
        self.front.told("buttons", WINDOW, self.THERE[:1])
        self.assertEqual(self.later, [])

    def test_the_click_presses_it(self):
        self.list_()
        self.choose(1)
        self.assertEqual((self.eyes.presses, self.closed()), ([(WINDOW, "Model")], True))

    def test_esc_goes_back_to_the_round_menu(self):
        self.list_()
        self.choose(0, "back")
        self.assertEqual((self.app.overlay.drawn[0], self.app.driver.control.menu.name), ("ring", "ring"))

    def test_links_are_left_out_in_a_browser(self):
        for profile in ("browser", "youtube", "chatgpt-web"):
            self.is_in_front(profile, "Google Chrome")
            self.list_()
            self.assertNotIn("Help", self.rows)

    def test_a_program_that_shows_nothing(self):
        self.list_(there=[])
        self.assertEqual((self.rows, self.app.overlay.about), ([T.SHOW_IT], T.NOTHING_THERE))

    def test_putting_one_into_the_round_menu(self):
        self.list_()
        self.choose(1, "pin")
        self.assertEqual((self.app.overlay.drawn[0], self.app.overlay.drawn[1], self.app.driver.control.menu.name), ("ring", T.WHERE, "place"))
        self.choose(6)                 # the way to the list itself has to stay
        self.assertFalse(self.closed())
        self.choose(2)
        self.assertTrue(self.closed())
        self.assertEqual(self.app.overlay.said, [T.PINNED.format(name="Model")])
        self.open()
        self.assertEqual((self.names[2], self.entries[2].own, self.names[1]), ("Model", True, "Search"))
        self.front.told("buttons", WINDOW, self.THERE)
        self.choose(2)
        self.assertEqual(self.eyes.presses, [(WINDOW, "Model")])

    def test_it_is_only_in_the_menu_of_that_program_and_stays_there(self):
        self.list_()
        self.choose(0, "pin")
        self.choose(1)
        self.front = Front(self.app, self.eyes, lambda: self.window, lambda window: (self.area, 1.0), lambda: self.mouse)  # started again
        self.is_in_front("any", "Notepad")
        self.open()
        self.assertEqual(self.names[1], "New")
        self.is_in_front("any", "Paint")
        self.open()
        self.assertEqual(self.names[1], "Search")

    def test_taking_it_out_again(self):
        for where in ("list", "ring"):
            self.list_()
            self.choose(0, "pin")
            self.choose(1)
            if where == "list":
                self.list_()
                self.assertEqual([row.own for row in self.app.overlay.drawn[2]][:2], [True, False])
                self.choose(0, "pin")
            else:
                self.open()
                self.assertIn("face_left", self.app.overlay.keys)
                self.choose(1, "pin")
            self.assertEqual(self.app.overlay.said[-1], T.UNPINNED.format(name="New"))
            self.open()
            self.assertEqual(self.names[1], "Search", where)

    def test_enter_in_the_round_menu_does_nothing_to_the_usual_entries(self):
        self.open()
        self.choose(1, "pin")
        self.assertEqual((self.closed(), self.names[1]), (False, "Search"))
        self.assertIsNone(self.app.driver.control.menu.answered)


class ShowTest(ListBase):
    """A button that only has a picture is shown once with the mouse, and remembered."""

    def show(self, x, y, there=ListBase.THERE):
        self.list_(there)
        self.choose(len(self.rows) - 1)
        self.assertEqual((self.app.overlay.drawn[0], self.app.driver.control.menu.moves), ("point", True))
        self.mouse = x, y
        self.choose(None)

    def test_named_from_the_list(self):
        self.show(930, 70)
        self.assertEqual((self.app.overlay.drawn[1], self.rows[0]), (T.WHAT_NAME, T.BUTTON_NUMBER.format(1)))
        self.assertTrue(self.app.driver.control.menu.talks)
        self.choose(self.rows.index("Settings"))
        self.assertEqual((self.rows[0], self.app.overlay.drawn[1]), ("Settings", "Notepad"))  # back in the list, first
        self.choose(0)
        self.assertEqual(self.eyes.presses, [(WINDOW, "")])

    def test_it_is_not_in_the_list_twice(self):
        self.list_()
        self.assertEqual(self.rows.count(T.NO_NAME), 1)
        self.show(930, 70)
        self.choose(0)
        self.assertEqual((self.rows.count(T.BUTTON_NUMBER.format(1)), self.rows.count(T.NO_NAME)), (1, 0))

    def test_one_without_a_name_gets_one_before_it_goes_into_the_menu(self):
        self.list_()
        self.choose(self.rows.index(T.NO_NAME), "pin")
        self.assertEqual(self.app.overlay.drawn[1], T.WHAT_NAME)
        self.choose(self.rows.index("Send"))
        self.assertEqual((self.rows[0], self.app.driver.control.menu.chosen), ("Send", 0))
        self.choose(0, "pin")
        self.choose(0)
        self.open()
        self.assertEqual(self.names[0], "Send")

    def test_named_by_voice(self):
        self.assertFalse(self.front.listens)
        self.show(930, 70)
        self.assertTrue(self.front.listens)
        self.front.named("screenshot  bhejo.")
        self.assertEqual((self.rows[0], self.app.driver.control.menu.chosen), ("Screenshot bhejo", 0))
        self.choose(0)
        self.assertEqual((self.rows[0], self.front.listens), ("Screenshot bhejo", False))

    def test_the_frame_shows_which_one_is_meant(self):
        self.list_()
        self.choose(len(self.rows) - 1)
        self.assertEqual(self.app.overlay.hit(930, 70), self.THERE[3].box)
        self.assertIsNone(self.app.overlay.hit(500, 500))

    def test_a_program_without_any_buttons_remembers_the_place(self):
        self.show(900, 40, there=[])
        self.choose(0)
        self.area = (0, 0, 1400, 600)   # the window has another size now
        self.list_(there=[])
        self.assertEqual(self.rows, [T.BUTTON_NUMBER.format(1), T.SHOW_IT])
        self.assertEqual(self.app.overlay.drawn[2][0].box, (1280, 20, 1320, 60))
        self.choose(0)
        self.assertEqual(self.eyes.presses, [(WINDOW, (1300, 40))])

    def test_one_that_has_a_name_does_not_need_another(self):
        self.show(710, 770)
        self.assertEqual((self.app.overlay.drawn[1], self.app.driver.control.menu.chosen), ("Notepad", 1))
        self.assertEqual(self.app.overlay.said, [T.HAS_NAME.format(name="Model")])

    def test_esc_leaves_it(self):
        self.show(930, 70)
        self.choose(0, "back")
        self.assertEqual((self.app.overlay.drawn[1], self.rows[0]), ("Notepad", "New"))

    def test_forgetting_it(self):
        self.show(930, 70)
        self.choose(0)
        self.assertEqual(self.rows[0], T.BUTTON_NUMBER.format(1))
        self.choose(0, "pin")           # first into the round menu
        self.choose(3)
        self.open()
        self.assertEqual(self.names[3], T.BUTTON_NUMBER.format(1))
        self.choose(3, "pin")           # and out of it
        self.list_()
        self.assertEqual(self.rows[0], T.BUTTON_NUMBER.format(1))


class PromptTest(Base):
    def setUp(self):
        super().setUp()
        self.app.speech.mine.add("review karo", "text", "Is code ko review karo.\nSirf bugs batao.")
        self.app.speech.mine.add("mera editor", "open", "Notepad")
        self.app.speech.mine.add("standup likho", "text", "Kal kya kiya")

    @property
    def rows(self):
        return [(row.name, row.note) for row in self.app.overlay.drawn[2]]

    def test_lists_the_texts_and_writes_the_chosen_one(self):
        self.open("prompts")
        self.assertEqual(self.rows, [("review karo", "Is code ko review karo. Sirf bugs batao."), ("standup likho", "Kal kya kiya"), (T.NEW_PROMPT, "")])
        self.assertEqual(self.app.driver.control.menu.count, 3)
        self.choose(0)
        self.assertEqual((self.app.written, self.closed(), self.app.keys), ([("Is code ko review karo.\nSirf bugs batao.", WINDOW)], True, []))

    def test_from_the_round_menu_and_back(self):
        self.open()
        self.choose(4)
        self.assertEqual(self.app.driver.control.menu.name, "prompts")
        self.choose(0, "back")
        self.assertEqual(self.app.driver.control.menu.name, "ring")
        self.open("prompts")
        self.choose(0, "back")
        self.assertTrue(self.closed())

    def test_making_the_first_one(self):
        for say in ("review karo", "standup likho"):
            self.app.speech.mine.remove(say)
        self.open("prompts")
        self.assertEqual((self.rows, self.app.overlay.about), ([(T.NEW_PROMPT, "")], T.NO_PROMPTS))
        self.choose(0)
        self.assertEqual((self.app.made, self.closed()), (1, True))

    def test_enter_means_nothing_here(self):
        self.open("prompts")
        self.choose(0, "pin")
        self.assertEqual((self.app.written, self.closed()), ([], False))
        self.assertIsNone(self.app.driver.control.menu.answered)


class EnterTest(Base):
    """Enter in a program that may be asking for permission."""

    program = "claude", "Claude"

    def enter(self, question=None, writing=True):
        self.front.enter("down")
        self.front.told("checked", self.eyes.checks[-1][0], question, writing)

    def test_looks_only_at_programs_that_ask(self):
        self.assertEqual(self.eyes.watched, (WINDOW, PROFILES["claude"].approve))
        self.assertEqual(self.app.driver.rules, (WINDOW, CAREFUL, None))
        self.is_in_front("any", "Notepad")
        self.assertEqual((self.eyes.watched[0], self.app.driver.rules), (0, (WINDOW, {}, None)))

    def test_does_not_look_while_the_controller_is_paused(self):
        self.app.driver.status = "paused"
        self.front.refresh()
        self.assertEqual(self.eyes.watched[0], 0)
        self.app.driver.status = "on"
        self.front.refresh()
        self.assertEqual(self.eyes.watched[0], WINDOW)

    def test_a_pause_is_not_covered_by_a_question(self):
        self.front.told("question", WINDOW, ASK)
        self.app.driver.status = "paused"
        self.front.refresh()
        self.assertEqual((self.app.overlay.asked, self.app.driver.rules.offered), ("", None))
        self.front.told("question", WINDOW, ASK)   # a look that was still on its way
        self.assertEqual(self.app.overlay.asked, "")

    def test_an_enter_that_comes_too_late_is_not_sent(self):
        """The program did not answer for seconds; meanwhile the person has long gone on."""
        self.front.enter("down")
        with mock.patch("gpp.front.time.perf_counter", lambda: time.monotonic() + 1e6):
            self.front.told("checked", self.eyes.checks[-1][0], None, True)
        self.assertEqual((self.app.keys, self.app.overlay.said), ([], [T.SLOW_PROGRAM]))

    def test_enter_is_sent_when_nobody_asks(self):
        self.enter()
        self.front.enter("up")
        self.assertEqual((self.app.keys, self.app.overlay.said), (["enter"], []))

    def test_a_question_is_offered_as_long_as_it_is_there(self):
        self.front.told("question", WINDOW, ASK)
        self.assertEqual((self.app.overlay.asked, self.app.overlay.refuse), ("Allow once", "Deny"))
        self.assertIsNotNone(self.app.driver.rules.offered)
        self.front.told("question", WINDOW, ASK)   # still the same
        self.assertEqual(self.app.heard, ["asks"])  # one notices it without looking, and only once
        self.front.told("question", WINDOW, None)
        self.assertEqual((self.app.overlay.asked, self.app.driver.rules.offered), ("", None))

    def test_a_tap_sends_nothing_then_and_says_why(self):
        self.enter(ASK)  # it had just come up; nobody had seen it yet
        self.assertIsNotNone(self.app.driver.rules.offered)
        self.front.enter("up")
        self.assertEqual((self.app.keys, self.eyes.answers, self.app.overlay.framed), ([], [], None))
        self.assertEqual(self.app.overlay.said, [T.ONLY_HOLD.format(name="Allow once")])
        self.assertEqual(self.app.heard, ["asks", "wrong"])

    def test_a_tap_that_was_quicker_than_the_look_is_explained_too(self):
        self.front.enter("down")
        self.front.enter("up")
        self.front.told("checked", self.eyes.checks[-1][0], ASK, False)
        self.assertEqual((self.app.keys, self.app.overlay.said), ([], [T.ONLY_HOLD.format(name="Allow once")]))

    def test_holding_says_yes_to_exactly_this_question(self):
        self.front.told("question", WINDOW, ASK)
        self.enter(ASK)
        self.assertEqual(self.app.overlay.framed, ASK.yes.box)  # it is shown what will be pressed
        self.front.enter("held")
        self.assertEqual((self.eyes.answers, self.app.keys, self.app.overlay.framed), ([(WINDOW, "Allow once")], [], None))
        self.assertEqual(self.app.heard, ["asks", "yes"])
        self.assertEqual((self.app.overlay.asked, self.app.driver.rules.offered), ("", None))
        self.front.told("answered", "Allow once", True)
        self.assertEqual(self.app.overlay.said, [T.ANSWERED.format(name="Allow once")])

    def test_esc_says_no(self):
        self.front.told("question", WINDOW, ASK)
        self.front.enter("no")
        self.assertEqual((self.eyes.answers, self.app.heard), ([(WINDOW, "Deny")], ["asks", "back"]))

    def test_a_program_that_wants_a_real_click(self):
        self.front.told("ignored", WINDOW, ASK.yes)
        self.assertEqual((self.app.overlay.said, self.app.overlay.framed), ([T.STILL_ASKS.format(name="Allow once")], ASK.yes.box))
        self.front.told("question", WINDOW, None)
        self.assertIsNone(self.app.overlay.framed)

    def test_when_the_button_was_gone_it_says_so(self):
        self.front.told("question", WINDOW, ASK)
        self.front.enter("held")
        self.front.told("answered", "Allow once", False)
        self.assertEqual(self.app.overlay.said, [T.NOT_PRESSED.format(name="Allow once")])

    def test_a_question_that_is_scrolled_away_cannot_be_answered_blindly(self):
        hidden = Question(*(b._replace(seen=False) for b in ASK))
        self.front.told("question", WINDOW, hidden)
        self.assertEqual((self.app.overlay.asked, self.app.driver.rules.offered), ("", None))
        self.enter(hidden)
        self.front.enter("held")
        self.assertEqual((self.app.keys, self.eyes.answers, self.app.overlay.said), ([], [], [T.SCROLL_TO_IT]))

    def test_another_window_came_in_between(self):
        self.front.enter("down")
        self.window = OTHER
        self.front.told("checked", self.eyes.checks[-1][0], None, True)
        self.assertEqual(self.app.keys, [])
        self.front.told("question", WINDOW, ASK)   # still about the window before
        self.is_in_front("any", "Notepad")
        self.assertEqual((self.app.overlay.asked, self.app.driver.rules.offered), ("", None))

    def test_before_it_is_known_what_is_in_front(self):
        self.front.here, self.window = None, OTHER
        self.front.enter("down")
        self.assertEqual(self.eyes.checks[-1][1:], (OTHER, PROFILES["claude"].approve))

    def test_two_quick_taps_are_two(self):
        self.front.enter("down")
        self.front.enter("down")
        for ticket, *_ in self.eyes.checks:
            self.front.told("checked", ticket, None, True)
        self.assertEqual(self.app.keys, ["enter", "enter"])

    def test_on_youtube_it_stops_the_video_but_not_while_writing(self):
        self.is_in_front("youtube", "YouTube")
        self.assertEqual(self.app.driver.rules.actions, CAREFUL)
        self.enter(writing=False)
        self.enter(writing=True)
        self.assertEqual(self.app.keys, ["k", "enter"])


class PracticeTest(Base):
    """On the practice page the new buttons can be tried without anything really happening."""

    def setUp(self):
        super().setUp()
        self.window = GPP
        self.is_in_front("any", "python")
        self.app.page, self.hits = "practice", []
        self.app.practised = lambda what: self.hits.append(what)

    def at(self, step):
        self.app.practice = Practice(dict.fromkeys(CONTROLS, {}))
        self.app.practice.at = self.app.practice.steps.index(step)
        self.front.practise()
        return self.app.practice

    def test_the_round_menu_does_nothing_but_count(self):
        p = self.at("menu")
        self.open()
        goal = self.app.overlay.shown["goal"]
        self.assertEqual((len(self.entries), self.app.overlay.drawn[1]), (8, T.PRACTICE_GROUP))
        self.app.driver.control.menu.chosen = goal
        self.front.practise()
        self.assertEqual((p.open, p.inside), (True, True))
        self.choose((goal + 1) % 8)
        self.assertEqual((self.hits, self.closed()), (["wrong"], False))
        self.choose(goal)
        self.assertEqual((self.hits, self.closed(), self.orders(), self.app.keys), (["wrong", "hit"], True, [], []))
        self.assertEqual(self.app.overlay.shown["goal"], -1)  # no mark is left for the real menu
        p.count = 1
        self.open()
        self.assertNotEqual(self.app.overlay.shown["goal"], goal)  # the second time another one
        self.choose(None, "back")
        self.assertTrue(self.closed())
        self.assertEqual(self.app.overlay.shown["goal"], -1)

    def test_the_saved_prompts(self):
        self.at("prompts")
        self.open("prompts")
        self.assertEqual([row.name for row in self.app.overlay.drawn[2]], [name for name, _ in T.PRACTICE_PROMPTS])
        self.choose(self.app.overlay.shown["goal"])
        self.assertEqual((self.hits, self.closed(), self.app.written), (["hit"], True, []))

    def test_menus_open_only_where_they_are_practised(self):
        for step, what in (("move", "ring"), ("menu", "prompts"), ("prompts", "ring")):
            self.at(step)
            self.open(what)
            self.assertTrue(self.closed(), (step, what))

    def test_saying_yes(self):
        self.at("approve")
        self.assertEqual(self.app.driver.rules[:2], (GPP, CAREFUL))
        self.assertIsNotNone(self.app.driver.rules.offered)
        self.assertEqual(self.app.overlay.asked, T.PRACTICE_ASK[0])
        self.front.enter("down")
        self.front.enter("up")
        self.front.enter("down")
        self.front.enter("held")
        self.assertEqual((self.hits, self.eyes.checks, self.eyes.answers), (["tap", "hit"], [], []))

    def test_and_afterwards_enter_is_enter_again(self):
        self.at("approve")
        self.at("menu")
        self.assertEqual((self.app.driver.rules, self.app.overlay.asked), ((GPP, {}, None), ""))
        self.at("approve")
        self.app.page = "home"
        self.front.leave_practice()
        self.assertEqual((self.app.driver.rules, self.app.overlay.asked), ((GPP, {}, None), ""))


if __name__ == "__main__":
    unittest.main()
