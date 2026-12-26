import re
import unittest
from pathlib import Path

from gpp import text as T
from gpp.apps import ICONS, Profiles
from gpp.commands import KEYS, OWN
from gpp.pad import GROUPS, STEPS
from gpp.practice import COMBOS
from gpp.practice import STEPS as TASKS

CODE = Path(T.__file__).resolve().parent
ENGLISH = T.LANGUAGES["english"]


def flat(words, path=""):
    """{where a sentence is in the file: the sentence}"""
    if isinstance(words, str):
        return {path: words}
    pairs = words.items() if isinstance(words, dict) else enumerate(words)
    return {k: v for key, value in pairs for k, v in flat(value, f"{path}/{key}").items()}


class Base(unittest.TestCase):
    def setUp(self):
        self.addCleanup(T.use, T.chosen)

    def every_language(self):
        for language in T.LANGUAGES:
            with self.subTest(language=language):
                T.use(language)
                yield T.LANGUAGES[language]


class LanguagesTest(Base):
    def test_english_comes_first_and_hinglish_is_there(self):
        self.assertEqual((T.DEFAULT, T.chosen), ("english", "english"))
        self.assertEqual({id_: data["name"] for id_, data in T.LANGUAGES.items()}, {"english": "English", "hinglish": "Hinglish"})

    def test_words_change_with_the_language(self):
        T.use("hinglish")
        self.assertEqual((T.chosen, T.BACK), ("hinglish", "Wapas"))
        T.use("english")
        self.assertEqual(T.BACK, "Back")

    def test_an_unknown_language_is_english(self):
        T.use("klingon")
        self.assertEqual((T.chosen, T.BACK), ("english", "Back"))

    def test_an_unknown_word_is_an_error(self):
        with self.assertRaises(AttributeError):
            T.NO_SUCH_WORD

    def test_every_language_says_everything(self):
        wanted = flat(ENGLISH["words"])
        for language in self.every_language():
            words = flat(language["words"])
            self.assertEqual(set(words), set(wanted))
            self.assertEqual([k for k, v in words.items() if not v.strip() and wanted[k].strip()], [])

    def test_the_same_things_are_filled_in(self):
        """{name} in one language is {name} in the other."""
        wanted = {k: sorted(re.findall(r"\{\w*\}", v)) for k, v in flat(ENGLISH["words"]).items()}
        for language in self.every_language():
            for k, v in flat(language["words"]).items():
                self.assertEqual(sorted(re.findall(r"\{\w*\}", v)), wanted[k], (k, v))

    def test_every_word_the_program_asks_for_is_there(self):
        names, screen = set(), set()
        for file in CODE.glob("*.py"):
            names |= set(re.findall(r"\bT\.([A-Z][A-Z0-9_]+)\b", file.read_text(encoding="utf-8")))
        for file in (CODE / "assets").glob("*.qml"):
            screen |= set(re.findall(r"\bui\.say\.(\w+)", file.read_text(encoding="utf-8")))
        names -= {"LANGUAGES", "PRINTED"}
        self.assertGreater(len(names), 100)
        self.assertEqual(names - set(ENGLISH["words"]), set())
        self.assertEqual(set(ENGLISH["words"]["SCREEN"]), screen)

    def test_no_word_hides_behind_something_else(self):
        """text.py itself must not use the name of a word."""
        self.assertEqual([name for name in ENGLISH["words"] if name in vars(T)], [])

    def test_no_word_is_left_over(self):
        code = "".join(file.read_text(encoding="utf-8") for file in CODE.glob("*.py"))
        self.assertEqual([name for name in ENGLISH["words"] if not re.search(rf"\b(T\.)?{name}\b", code)], [])

    def test_no_words_are_written_into_the_interface_itself(self):
        """They would stay the same in every language."""
        allowed = {"GP", "npm test"}
        for file in (CODE / "assets").glob("*.qml"):
            for line in file.read_text(encoding="utf-8").splitlines():
                for words in re.findall(r'(?<!color )\btext: "([^"\\]+)"', line.split("//")[0]):
                    self.assertIn(words, allowed, (file.name, line.strip()))


class CompleteTest(Base):
    """Each control, each task and each command has its words."""

    def test_controls(self):
        for _ in self.every_language():
            self.assertEqual(set(T.STEPS), set(STEPS))
            self.assertEqual(set(T.PRINTED), {s for s in STEPS if s[:2] not in ("ls", "rs")} | {"analog"})
            for steps in (T.NAMES, T.JOBS):
                self.assertEqual(set(steps), set(STEPS) | {"ls", "rs"})
            self.assertEqual(set(T.GROUPS), {g for g, _ in GROUPS})
            self.assertEqual(set(T.STRIP), {g for g, _ in GROUPS})
            self.assertEqual(set(T.DO), {1, 2})

    def test_practice(self):
        self.assertEqual(set(COMBOS), set(TASKS))
        for _ in self.every_language():
            self.assertEqual(set(T.PRACTICE), set(TASKS))

    def test_commands(self):
        ids = [c[0] for g in ENGLISH["commands"]["groups"] for c in g["commands"]]
        menus = {id_ for p in Profiles().values() for id_ in p.menu}
        for language in self.every_language():
            commands = language["commands"]
            self.assertEqual([c[0] for g in commands["groups"] for c in g["commands"]], ids)
            self.assertEqual(set(commands["short"]) >= menus, True)
            self.assertEqual({id_ for id_ in menus if id_ not in commands["about"] and id_ not in ids}, set())
            self.assertEqual(set(commands["search"]), {"google", "youtube"})
            for id_ in commands["short"]:
                self.assertIn(id_, ICONS)
        for id_ in ids:
            self.assertTrue(id_ in KEYS or id_ in OWN or id_.startswith("chat."), id_)

    def test_what_is_said_can_be_written_by_the_listener(self):
        """Its model writes Roman letters only, and one single word is easily misheard."""
        for language in self.every_language():
            commands = language["commands"]
            for group in commands["groups"]:
                for id_, title, say in group["commands"]:
                    self.assertTrue(title and say, id_)
                    for phrase in say:
                        self.assertRegex(phrase, r"^[a-z ]+$", id_)
            for frame in commands["open"] + commands["close"] + [f for fs in commands["search"].values() for f in fs]:
                self.assertRegex(frame, r"^[a-z ]*\{\}[a-z ]*$")
        self.assertEqual([phrase for g in ENGLISH["commands"]["groups"] for c in g["commands"] for phrase in c[2] if " " not in phrase], [])

    def test_a_phrase_means_the_same_in_every_language(self):
        meaning = {}
        for language in self.every_language():
            for group in language["commands"]["groups"]:
                for id_, _, say in group["commands"]:
                    for phrase in say:
                        self.assertEqual(meaning.setdefault(phrase, id_), id_, phrase)


class SentenceTest(Base):
    def test_one_and_many(self):
        self.assertEqual(T.missing_title(1), "1 button is not set yet")
        self.assertEqual(T.missing_title(3), "3 buttons are not set yet")
        self.assertEqual(T.done(20, 0), ("All set", "20 buttons are ready."))
        self.assertEqual(T.done(18, 2), ("All set", "18 buttons are ready. 2 are not on your controller."))

    def test_the_overview_names_what_is_missing(self):
        self.assertEqual(T.overview(20, 20, []), "All 20 buttons are set. To change one, click it on the model.")
        self.assertEqual(T.overview(18, 20, ["L3", "R3"]), "18 of 20 are set. Still to do: L3, R3.")
        self.assertEqual(T.overview(14, 20, list("abcdef")), "14 of 20 are set. Still to do: a, b, c, d and more.")

    def test_what_went_wrong(self):
        for step, why, words in (
                ("ls_x", ("direction",), "That was the wrong direction. Push it to the right."),
                ("rs_y", ("stick", "ls_y"), "That was the left stick. Take the right one. Pull it down, towards you."),
                ("ls_y", ("way",), "That seems to have gone the other way. Once more: pull it down, towards you."),
                ("dpad_up", ("other arrow", "dpad_left"), "That was the left arrow. Press the up arrow."),
                ("l1", ("used", "r1"), "This one is already set as R1. If it really belongs here, press it once more."),
                ("face_up", ("button",), "Not that one. Press the one that glows on the model."),
                ("face_up", ("something new",), "Not that one. Press the one that glows on the model.")):
            self.assertEqual(T.problem(step, why), words)
        T.use("hinglish")
        self.assertEqual(T.problem("ls_x", ("direction",)), "Disha galat thi. Use right mein dhakelo.")
        self.assertEqual(T.problem("rs_x", ("stick", "ls_x")), "Woh left joystick thi. Right wali lo. Use right mein dhakelo.")

    def test_the_light_and_then_the_step(self):
        self.assertEqual(T.light_then("ls_x"), "Is the light on? Then push the left stick to the right.")
        self.assertEqual(T.light_then("l1"), "Is the light on? Then press L1.")

    def test_help_when_nothing_happens(self):
        for step, kind in (("ls_x", "stick"), ("rs_y", "stick"), ("r3", "press"), ("l2", "other")):
            self.assertEqual(T.nothing_happens(step), T.NOTHING_HAPPENS[kind])

    def test_mistakes_in_practice(self):
        self.assertEqual(T.practice_problem("drag", "missed"), "The mouse is not on the ball yet. Take it there with the stick first.")
        self.assertEqual(T.practice_problem("click", "missed"), "The mouse is not on the circle yet. Take it there with the stick first.")
        self.assertEqual(T.practice_problem("slow", "right"), T.PRACTICE_PROBLEMS["right"])

    def test_no_sentence_is_left_unfinished(self):
        for _ in self.every_language():
            said = [T.missing_title(2), *T.done(18, 2), T.overview(3, 20, ["L1"]), T.light_then("rs_x"), T.learnt("l1"), T.test_saw("dpad_up")]
            said += [T.problem(s, w) for s in ("ls_x", "rs_y", "dpad_up", "l1")
                     for w in (("push",), ("direction",), ("stick", "rs_x"), ("way",), ("inward",), ("arrow",), ("other arrow", "dpad_up"), ("used", "l2"), ("button",))
                     if w[0] not in ("direction", "stick", "way") or s in ("ls_x", "rs_y")]
            for words in said:
                self.assertNotRegex(words, r"[{}]|\.\.")
                self.assertRegex(words, r"^\S.*\S$")


if __name__ == "__main__":
    unittest.main()
