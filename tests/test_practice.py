import json
import tempfile
import unittest
from pathlib import Path

from gpp import text as T
from gpp.pad import STEPS as CONTROLS
from gpp.pad import Settings
from gpp.practice import CHEER, COMBOS, REMIND, STEPS, Practice

ALL = dict.fromkeys(CONTROLS, {})


class PracticeTest(unittest.TestCase):
    def at(self, step):
        p = Practice(ALL)
        p.at = p.steps.index(step)
        return p

    def test_all_the_way(self):
        p, now, seen = Practice(ALL), 0.0, []
        while not p.done:
            seen.append(p.step)
            self.assertIsNotNone(p.wanted(1))
            for _ in range(p.need):
                now += 1
                if p.step in ("hints", "pause"):
                    what = "hints" if p.step == "hints" else ("paused", "going")[p.count]
                    self.assertTrue(p.driver_saw(what, now))
                else:
                    self.assertTrue(p.saw("hit", now))
            self.assertIsNone(p.wanted(1))
            self.assertFalse(p.saw("hit", now))  # nothing more to win here
            self.assertFalse(p.tick(now + CHEER / 2))
            now += CHEER + 0.01
            self.assertTrue(p.tick(now))
        self.assertEqual(seen, list(STEPS))

    def test_controls_that_are_not_there_are_not_asked_for(self):
        have = {c: {} for c in CONTROLS if c not in ("l3", "l2")}
        self.assertEqual(Practice(have).steps, ["move", "click", "drag", "scroll", "keys", "approve", "menu", "speak", "hints", "pause"])
        self.assertNotIn("order", Practice(ALL, voice=False).steps)
        self.assertTrue(Practice({}).done)

    def test_shows_what_to_use_at_every_moment(self):
        p = self.at("slow")
        self.assertEqual((p.wanted(1), p.wanted(2)), ("ls", "ls"))
        p.saw("close", 0)
        self.assertEqual((p.wanted(1), p.wanted(2), p.tip(1)), ("l2", "ls", "now slowly"))
        p.saw("inside", 0)
        self.assertEqual((p.wanted(2), p.tip(2), p.tip(1)), ("face_down", "let L2 go", None))
        p = self.at("right")
        self.assertEqual(p.wanted(1), "ls")
        p.saw("inside", 0)
        self.assertEqual((p.wanted(1), p.wanted(2)), ("l2", "face_down"))
        p = self.at("drag")
        p.saw("inside", 0)
        self.assertEqual(p.wanted(1), "face_down")
        p.saw("grabbed", 0)
        self.assertEqual((p.wanted(1), p.tip(1)), ("ls", "keep holding"))
        p.saw("dropped", 0)
        self.assertEqual((p.problem, p.wanted(1)), ("dropped", "face_down"))
        p = self.at("double")
        p.saw("inside", 0)
        self.assertEqual(p.wanted(1), "l3")
        p = self.at("keys")
        p.saw("toward dpad_down", 0)
        self.assertEqual(p.wanted(1), "dpad_down")

    def test_the_way_through_a_menu(self):
        p = self.at("menu")
        self.assertEqual(p.wanted(1), "face_up")
        p.look(True, False)
        self.assertEqual(p.wanted(1), "ls")
        p.look(True, True)
        self.assertEqual(p.wanted(1), "face_down")
        p.saw("wrong", 0)
        self.assertEqual(p.problem, "wrong")
        p.saw("hit", 0)
        p.look(False, False)
        self.assertEqual((p.count, p.wanted(1)), (1, "face_up"))
        p = self.at("prompts")
        self.assertEqual((p.wanted(1), p.wanted(2)), ("l2", "face_up"))
        p.look(True, False)
        self.assertEqual((p.wanted(1), p.wanted(2)), ("ls", "ls"))
        p.look(True, True)
        self.assertEqual(p.wanted(1), "face_down")

    def test_holding_enter(self):
        p = self.at("approve")
        self.assertEqual(p.wanted(1), "face_left")
        p.saw("tap", 0)
        self.assertEqual((p.problem, p.count), ("tap", 0))
        self.assertTrue(p.saw("hit", 1))

    def test_mistakes_are_explained_for_a_while(self):
        p = self.at("click")
        p.saw("missed", 1.0)
        p.tick(1.0 + REMIND / 2)
        self.assertEqual(p.problem, "missed")
        p.tick(1.1 + REMIND)
        self.assertIsNone(p.problem)
        p.saw("missed", 9.0)
        p.saw("hit", 9.1)
        self.assertIsNone(p.problem)

    def test_pausing_elsewhere_does_not_count(self):
        p = self.at("click")
        self.assertFalse(p.driver_saw("paused", 0))
        p = self.at("pause")
        self.assertFalse(p.driver_saw("going", 0))
        self.assertFalse(p.driver_saw("hints", 0))
        self.assertTrue(p.driver_saw("paused", 0))
        self.assertEqual(p.count, 1)

    def test_skip_and_back(self):
        p = Practice(ALL)
        p.saw("hit", 0)
        p.skip()
        self.assertEqual((p.step, p.count), ("click", 0))
        p.back()
        p.back()
        self.assertEqual(p.step, "move")
        for _ in STEPS:
            p.skip()
        self.assertTrue(p.done)

    def test_every_step_and_every_word_has_a_text(self):
        for step in STEPS:
            ask, how = T.PRACTICE[step]
            self.assertTrue(ask and how and COMBOS[step])
            self.assertLessEqual(set(COMBOS[step]) - {"ls", "rs"}, set(STEPS[step][0]))  # only what the step needs anyway
        words = {("click", "missed"), ("slow", "missed"), ("slow", "right"), ("drag", "missed"), ("drag", "dropped"),
                 ("right", "missed"), ("right", "left"), ("double", "missed"), ("double", "single"), ("keys", "enter"),
                 ("order", "unclear"), ("approve", "tap"), ("menu", "wrong"), ("prompts", "wrong")}
        for step, what in words:
            self.assertTrue(T.practice_problem(step, what))
        for tip in ("let L2 go", "now slowly", "now press", "hold L2", "keep holding", "hints again", "pause again"):
            self.assertIn(tip, T.PRACTICE_TIPS)


class SettingsTest(unittest.TestCase):
    def test_kept_and_forgiving(self):
        with tempfile.TemporaryDirectory() as folder:
            s = Settings(folder)
            self.assertEqual((s["speed"], s["practiced"], s["language"]), ("normal", False, "english"))
            s["speed"] = "fast"
            self.assertEqual(Settings(folder)["speed"], "fast")
            for broken in ("", "[1]", '{"speed": 7, "practiced": true, "old": 1}'):
                Path(folder, "settings.json").write_text(broken, encoding="utf-8")
                self.assertEqual(Settings(folder)["speed"], "normal")
            self.assertTrue(Settings(folder)["practiced"])
            s = Settings(folder)
            s["speed"] = "slow"
            self.assertEqual(json.loads(Path(folder, "settings.json").read_text(encoding="utf-8")),
                             {"speed": "slow", "practiced": True, "careful": True, "language": "english", "sound": "full"})


if __name__ == "__main__":
    unittest.main()
