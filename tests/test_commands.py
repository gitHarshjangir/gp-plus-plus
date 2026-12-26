import json
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from gpp import commands as C
from gpp import text as T
from gpp.apps import Here, Profiles
from gpp.doer import do
from gpp.ear import Fit, loops, unloop
from gpp.programs import Program

PROGRAMS = [Program("Google Chrome", "Chrome", r"C:\chrome.exe"), Program("Claude", "Claude_x!Claude", ""),
            Program("Notepad", "Notepad!App", ""), Program("Paint", "Paint!App", ""),
            Program("Visual Studio Code", "Code", r"C:\Code.exe"), Program("Terminal", "Terminal!App", ""),
            Program("Python 3.14 (64-bit)", "py", r"C:\python.exe"), Program("Microsoft Edge", "MSEdge", r"C:\msedge.exe")]


class Base(unittest.TestCase):
    def setUp(self):
        self.folder = tempfile.TemporaryDirectory()
        self.addCleanup(self.folder.cleanup)
        self.mine = C.Mine(self.folder.name)
        self.catalog = C.Catalog(self.mine)
        self.catalog.programs = PROGRAMS

    def means(self, heard, *fits):
        """The id of what is understood; fits are (phrase, total, each)."""
        return self.understood(heard, *fits)[0]

    def understood(self, heard, *fits):
        order, sure, best = C.understand(heard, [Fit(*f) for f in fits], self.catalog.phrases(), self.catalog)
        return (order.id if order else None), sure, best


class SoundTest(unittest.TestCase):
    def test_spellings_of_the_same_word(self):
        for a, b in (("kholo", "kolo"), ("badhao", "badao"), ("dhoondho", "dundo"), ("nayi", "naee"), ("chrome", "krom"),
                     ("YouTube kholo", "you tube kolo"), ("awaaz", "avaz"), ("pichhla", "pichla")):
            self.assertGreater(C.alike(a, b), 0.86, (a, b, C.sound(a), C.sound(b)))
        for a, b in (("chrome kholo", "tab band karo"), ("copy karo", "nayi chat"), ("volume badhao", "volume kam karo")):
            self.assertLess(C.alike(a, b), 0.8, (a, b))

    def test_names_people_say(self):
        self.assertIn("chrome", C.spoken("Google Chrome"))
        self.assertEqual(C.spoken("Python 3.14 (64-bit)"), ["python"])
        self.assertEqual(C.spoken("Notepad"), ["notepad"])


class UnderstandTest(Base):
    def test_what_the_model_really_wrote(self):
        """Taken from real runs of the speech model."""
        for heard, fits, id_ in (
                ("chrome phoolo", [("chrome kholo", -10.4, -2.1), ("agla tab", -29.0, -6)], "open:Google Chrome"),
                ("youtube kolo", [("youtube kholo", -9.3, -1.9)], "open:YouTube"),
                ("naya tab", [("naya tab", -10.9, -2.7), ("nayi chat", -13.8, -3.4)], "tab.new"),
                ("notepad open karo", [("notepad open karo", -5.5, -0.9)], "open:Notepad"),
                ("window ban karo", [("window band karo", -1.1, -0.2)], "window.close"),
                ("volume bajao", [("volume badhao", -3.9, -0.8), ("copy karo", -24.9, -6)], "volume.up"),
                ("nahi chat kholo", [("nayi chat kholo", -9.4, -1.6)], "chat.new")):
            self.assertEqual(self.means(heard, *fits), id_, heard)

    def test_other_talk_does_nothing(self):
        for heard, fits in (
                ("is function mein bug hai isko fix karo aur test bhi likho", [("naya tab", -27.7, -6.9), ("nayi chat", -28.8, -7.2)]),
                ("please create a new react component for the settings page", [("paste karo", -31.2, -7.8), ("save karo", -31.3, -7.8)]),
                ("", []), ("hmm", [("mute karo", -22.0, -5.5)]),
                ("bahut accha", [("bada dikhao", -42.8, -7.1)]), ("bahuk aksar", [("sabse upar jao", -38.3, -5.5)]),
                ("mera phone kahan hai", [("yeh tab band karo", -41.5, -5.9)]), ("hello hello", [("select all", -28.9, -9.6)])):
            self.assertIsNone(self.means(heard, *fits), heard)

    def test_the_list_knows_better_than_the_letters(self):
        """The model wrote nonsense, but the right phrase fitted the sound best."""
        for heard, fits, id_ in (
                ("plant kolo", [("klod kholo", -22.8, -4.6)], "open:Claude"),
                ("chunat kholo", [("klod kholo", -21.6, -4.3)], "open:Claude")):
            self.assertEqual(self.means(heard, *fits), id_, heard)

    def test_wrong_guesses_from_a_noisy_room_do_nothing(self):
        for heard, fits, best in (
                ("drum kundle", [("zoom karo", -20.0, -5.0)], "zoom karo"),
                ("nahayog char", [("nayi chat", -22.0, -5.5)], "nayi chat"),
                ("notepad program", [("notepad band karo", -19.0, -3.8)], "notepad band karo"),   # closing needs more
                ("troncholo", [("chrome kholo", -23.0, -5.8), ("chrome open karo", -26.3, -5.3)], "chrome kholo")):
            id_, _, closest = self.understood(heard, *fits)
            self.assertEqual((id_, closest), (None, best), heard)

    def test_two_that_fit_equally_well_do_nothing(self):
        id_, _, best = self.understood("na ja chan", ("nayi chat", -14.8, -3.7), ("naya tab", -15.2, -3.8))
        self.assertIsNone(id_)
        self.assertIn(best, ("nayi chat", "naya tab"))

    def test_closing_needs_to_be_sure(self):
        self.assertIsNone(self.means("rom kan kro", ("chrome band karo", -24.0, -4.9)))
        self.assertEqual(self.means("chrome band karo", ("chrome band karo", -2.0, -0.4)), "close:Google Chrome")

    def test_works_by_the_letters_alone(self):
        self.assertEqual(self.means("chrome kolo"), "open:Google Chrome")
        self.assertEqual(self.means("Clod kholo."), "open:Claude")
        self.assertIsNone(self.means("aaj mausam kaisa hai"))

    def test_searching(self):
        for heard, id_, query in (("google par react hooks search karo", "search:google", "react hooks"),
                                  ("Google pe best laptop dhundo", "search:google", "best laptop"),
                                  ("youtube par arijit singh ke gaane chalao", "search:youtube", "arijit singh ke gaane"),
                                  ("python tutorial google karo", "search:google", "python tutorial")):
            order, sure, _ = C.understand(heard, [], {}, self.catalog)
            self.assertEqual((order.id, order.title), (id_, query))
            self.assertTrue(order.what.endswith(query.replace(" ", "+")))
        self.assertIsNone(self.catalog.search("google kholo"))
        self.assertIsNone(self.catalog.search("search karo"))


class CatalogTest(Base):
    def test_every_phrase_leads_somewhere(self):
        ids = {id_ for group in self.catalog.words["groups"] for id_, *_ in group["commands"]}
        doable = set(C.KEYS) | C.OWN | {id_ for p in Profiles().values() for id_ in p.keys if id_.startswith("chat.")}
        self.assertEqual(ids - doable, set())
        self.assertEqual(doable - ids, set())
        phrases = self.catalog.phrases()
        self.assertEqual(phrases["chrome kholo"].what, PROGRAMS[0])
        self.assertEqual(phrases["cloud code kholo"].id, "open:Claude")
        self.assertEqual(phrases["gmail kholo"].kind, "site")
        self.assertNotIn("gmail band karo", phrases)  # a website has no window of its own

    def test_no_phrase_means_two_things(self):
        seen = {}
        for group in self.catalog.words["groups"]:
            for id_, _, say in group["commands"]:
                for phrase in say:
                    self.assertEqual(seen.setdefault(C.sound(phrase), id_), id_, phrase)

    def test_every_shortcut_can_be_pressed(self):
        from gpp.send import KEYS
        for keys in [*C.KEYS.values(), *(k for p in Profiles().values() for k in p.keys.values())]:
            for key in keys.split("*")[0].split():
                self.assertIn(key, KEYS, keys)

    def test_own_commands(self):
        self.mine.add("  Standup   Likho ", "text", "Kal maine login page banaya.")
        self.mine.add("portfolio kholo", "site", "example.com")
        self.mine.add("mera editor kholo", "open", "Visual Studio Code")
        again = C.Catalog(C.Mine(self.folder.name))
        again.programs = PROGRAMS
        phrases = again.phrases()
        self.assertEqual((phrases["standup likho"].kind, phrases["standup likho"].what), ("text", "Kal maine login page banaya."))
        self.assertEqual(phrases["portfolio kholo"].what, "https://example.com")
        self.assertEqual(phrases["mera editor kholo"].what, PROGRAMS[4])
        self.mine.add("stand up likho", "text", "Naya text")  # sounds the same: replaces it
        self.assertEqual([m["what"] for m in self.mine.mine if "stand" in m["say"]], ["Naya text"])
        self.mine.remove("portfolio kholo")
        self.assertNotIn("portfolio kholo", self.catalog.phrases())

    def test_switching_off(self):
        self.assertIn("naya tab", self.catalog.phrases())
        self.mine.switch("tab.new")
        self.mine.switch("open:Claude")
        self.assertNotIn("naya tab", C.Catalog(C.Mine(self.folder.name)).phrases())
        self.assertNotIn("claude kholo", self.catalog.phrases())
        self.mine.switch("tab.new")
        self.assertIn("naya tab", self.catalog.phrases())

    def test_shown_in_one_language_understood_in_all(self):
        self.addCleanup(T.use, T.chosen)
        for language, title, short in (("english", "Open a new tab", "New tab"), ("hinglish", "Naya tab kholna", "Naya tab")):
            T.use(language)
            phrases = self.catalog.phrases()
            for said in ("new tab", "open a new tab", "naya tab"):
                self.assertEqual((phrases[said].id, phrases[said].title), ("tab.new", title), said)
            for said in ("open chrome", "launch chrome", "chrome kholo"):
                self.assertEqual(phrases[said].what, PROGRAMS[0], said)
            self.assertEqual((phrases["close notepad"].id, phrases["notepad band karo"].id), ("close:Notepad",) * 2)
            self.assertEqual((self.catalog.short("tab.new"), self.catalog.order("tab.new", {}).title), (short, title))

    def test_searching_in_english(self):
        for heard, id_, query in (("search google for react hooks", "search:google", "react hooks"), ("search for cheap laptops", "search:google", "cheap laptops"),
                                  ("play lofi music on youtube", "search:youtube", "lofi music")):
            order = self.catalog.search(heard)
            self.assertEqual((order.id, order.title), (id_, query))
        for heard in ("open google chrome", "google chrome kholo", "search chats", "search this page", "play music"):  # these are something else
            self.assertIsNone(self.catalog.search(heard), heard)

    def test_names_are_written_properly(self):
        self.assertEqual(self.catalog.tidy("cloud code mein api ka  bug fix karke kamit karo"),
                         "Claude Code mein API ka bug fix karke commit karo")
        self.assertEqual(self.catalog.tidy("reaction dekho"), "reaction dekho")

    def test_a_damaged_file_is_not_the_end(self):
        for broken in ("", "[]", '{"mine": [{"say": "x"}, 5, {"say":"a","kind":"rm","what":"b"}], "off": [1]}'):
            Path(self.folder.name, "commands.json").write_text(broken, encoding="utf-8")
            mine = C.Mine(self.folder.name)
            self.assertEqual((mine.mine, mine.off), ([], set()))

    def test_finding_a_program_by_its_sound(self):
        self.assertEqual(self.catalog.closest("krom"), "Google Chrome")
        self.assertEqual(self.catalog.closest("vs code"), "Visual Studio Code")
        self.assertIsNone(self.catalog.closest("bilkul kuch aur"))


class DoTest(unittest.TestCase):
    """Commands for an AI program depend on which one is in front."""

    def ask(self, id_, profile, name):
        sent = []
        sender = type("Sender", (), {"shortcut": lambda self, keys: sent.append(keys)})()
        return do(C.Order(id_, "Model badalna", "ai"), sender, [], None, Here(7, name, Profiles()[profile])), sent

    def test_each_has_its_own_shortcut(self):
        for profile, name, keys in (("claude", "Claude", "ctrl shift i"), ("antigravity", "Antigravity", "ctrl slash")):
            self.assertEqual(self.ask("chat.model", profile, name), ((True, "Model badalna"), [keys]))

    def test_a_letter_is_not_a_shortcut_inside_a_text_box(self):
        """F fills the screen on YouTube, but in its search box it is only an f."""
        for writing, keys, answer in ((False, "f", True), (True, "f", False), (True, "shift comma", False), (True, "ctrl t", True),
                                      (True, "f5", True), (True, "win", True)):
            sent = []
            sender = type("Sender", (), {"shortcut": lambda self, keys: sent.append(keys)})()
            with mock.patch("gpp.doer.writing", lambda: writing):
                done = do(C.Order("video.full", "Poori screen", "keys", keys), sender, [], None, None)
            self.assertEqual((done[0], sent), (answer, [keys] if answer else []), keys)

    def test_says_why_not(self):
        self.assertEqual(self.ask("chat.model", "chatgpt", "ChatGPT"), ((False, T.NOT_THERE.format(app="ChatGPT")), []))
        self.assertEqual(self.ask("chat.effort", "chatgpt-web", "ChatGPT"), ((False, T.NOT_THERE.format(app="ChatGPT")), []))
        self.assertEqual(self.ask("chat.new", "any", "Notepad"), ((False, T.NO_AI), []))


class LoopTest(unittest.TestCase):
    def test_stuck_model(self):
        for stuck in ("color color color color color", "nat ch kh kh kh kh", "a b a b a b a b", "panopanopanopanopanopanopanopanopano"):
            self.assertTrue(loops(stuck), stuck)
        for fine in ("login page ka button blue karo", "haan haan theek hai", "bahut bahut bahut achha"):
            self.assertFalse(loops(fine), fine)
        self.assertEqual(unloop("page of color color color color"), "page of color")
        self.assertEqual(unloop("theek hai a b a b a b"), "theek hai a b")


if __name__ == "__main__":
    unittest.main()
