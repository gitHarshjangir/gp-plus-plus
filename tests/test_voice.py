import threading
import time
import unittest
from unittest import mock

import numpy as np

from gpp.ear import Fit, Heard
from gpp.mic import PIECE, RATE, MicError
from gpp.voice import Cutter, Voice


def tone(seconds, loud=0.1):
    n = int(seconds * RATE)
    return (np.sin(np.arange(n) * 0.2) * loud * 1.41).astype("f4")


def room(seconds, loud=0.0008):
    return (np.random.default_rng(1).normal(0, loud, int(seconds * RATE))).astype("f4")


def pieces(*parts):
    sound = np.concatenate(parts)
    return [sound[i:i + PIECE] for i in range(0, len(sound) - PIECE + 1, PIECE)]


class CutterTest(unittest.TestCase):
    def cut(self, *parts, sentences=True):
        c = Cutter(sentences)
        out = [s for p in pieces(*parts) if (s := c.feed(p)) is not None]
        return [round(len(s) / RATE, 1) for s in out], (lambda e: None if e is None else round(len(e) / RATE, 1))(c.end())

    def test_one_short_sentence_without_its_silence(self):
        done, rest = self.cut(room(1.5), tone(1.0), room(1.5))
        self.assertEqual(done, [])
        self.assertTrue(1.2 < rest < 1.7, rest)

    def test_long_speech_is_cut_at_the_pauses(self):
        done, rest = self.cut(room(0.3), tone(3), room(0.8), tone(4), room(0.8), tone(1), room(0.2))
        self.assertEqual(len(done), 2)
        self.assertTrue(3 < done[0] < 4 and 4 < done[1] < 5 and 1 < rest < 1.8, (done, rest))

    def test_a_short_pause_does_not_cut(self):
        done, rest = self.cut(tone(3), room(0.3), tone(2))
        self.assertEqual((done, rest), ([], 5.3))

    def test_never_longer_than_the_model_can_hear(self):
        done, _ = self.cut(room(0.5), tone(70))
        self.assertTrue(done and max(done) < 28, done)

    def test_silence_is_nothing(self):
        self.assertEqual(self.cut(room(3)), ([], None))
        self.assertEqual(self.cut(np.zeros(RATE, "f4")), ([], None))

    def test_quiet_and_noisy_microphones(self):
        self.assertIsNotNone(self.cut(room(1, 0.0001), tone(1, 0.004), room(1, 0.0001))[1])
        done, rest = self.cut(room(2, 0.012), tone(1.5, 0.15), room(1, 0.012))
        self.assertTrue(rest and rest < 2.4, rest)

    def test_a_command_stays_whole(self):
        done, rest = self.cut(tone(2.5), room(0.9), tone(1), sentences=False)
        self.assertEqual((done, rest), ([], 4.4))


class FakeMic:
    sound, fails, delay = [], None, 0.0

    def __init__(self):
        self.level, self.alive, self.pieces, self.closed = 0.5, False, [], False

    def open(self):
        if self.fails:
            raise MicError(self.fails)
        self.running = True
        threading.Thread(target=self.play, daemon=True).start()

    def play(self):
        for p in list(self.sound):
            if not self.running:
                return
            self.pieces.append(p)
            self.alive = self.alive or bool(np.any(p))
            time.sleep(0.0005)

    def close(self):
        self.running, self.closed = False, True


class FakeEar:
    def __init__(self, there=True, slow=0.0):
        self.there, self.ready, self.slow, self.heard, self.booked = there, False, slow, [], []

    def load(self):
        self.ready = True

    def book(self, phrases):
        self.booked.append(list(phrases))
        return list(phrases)

    def write(self, sound):
        time.sleep(self.slow)
        self.heard.append(len(sound) / RATE)
        return Heard(f"part{len(self.heard)}", 0.9)

    def choose(self, sound, book):
        time.sleep(self.slow)
        return Heard("chrome kolo", 0.8), [Fit(book[0], -2.0, -0.5)]

    def close(self):
        self.ready = False


class FakeScribe:
    def __init__(self, there=False, slow=0.0, says="better"):
        self.there, self.slow, self.says, self.model = there, slow, says, None

    def load(self):
        self.model = True

    def write(self, sound, urgent=False):
        time.sleep(self.slow)
        if self.says is None:
            raise RuntimeError("boom")
        return self.says

    def close(self):
        self.model = None


class VoiceTest(unittest.TestCase):
    def make(self, *parts, ear=None, fails=None, scribe=None):
        self.told, FakeMic.sound, FakeMic.fails = [], pieces(*parts) if parts else [], fails
        self.ear = ear or FakeEar()
        self.voice = Voice(lambda *what: self.told.append(what), self.ear, FakeMic, scribe or FakeScribe())
        self.addCleanup(self.voice.shut)
        return self.voice

    def until(self, kind, seconds=3):
        end = time.time() + seconds
        while time.time() < end:
            for t in self.told:
                if t[0] == kind:
                    return t
            time.sleep(0.005)
        self.fail(f"no {kind} in {self.told}")

    def text(self):
        return " ".join(self.voice.take(self.until("written")[1]))

    def states(self):
        return [t[1] for t in self.told if t[0] == "state"]

    def test_write(self):
        v = self.make(room(0.3), tone(1), room(0.4))
        v.press("write")
        time.sleep(0.25)
        v.release()
        self.assertEqual(self.text(), "part1")
        self.assertEqual(self.states(), ["opening", "listening", "thinking", "idle"])
        self.assertTrue(self.ear.ready)

    def test_long_speech_arrives_in_parts(self):
        v = self.make(room(0.2), tone(3), room(0.8), tone(3), room(0.8), tone(1), room(0.3))
        v.press("write")
        time.sleep(0.6)
        self.assertEqual(self.until("partial")[1], "part1")
        v.release()
        self.assertEqual(self.text(), "part1 part2 part3")

    @mock.patch("gpp.voice.trust", lambda better, quick: True)
    def test_the_careful_listener_corrects_afterwards(self):
        v = self.make(room(0.3), tone(1), room(0.4), scribe=FakeScribe(True, 0.2, "part12"))
        v.press("write")
        time.sleep(0.25)
        v.release()
        self.assertEqual(self.text(), "part1")
        _, session, number, text = self.until("better")
        self.assertEqual((number, text), (0, "part12"))

    @mock.patch("gpp.voice.trust", lambda better, quick: True)
    def test_what_is_corrected_in_time_is_written_right_away(self):
        v = self.make(room(0.2), tone(3), room(0.8), tone(1), room(0.3), scribe=FakeScribe(True, 0.0, "part11"))
        v.press("write")
        time.sleep(0.8)
        v.release()
        self.until("written")
        time.sleep(0.1)
        self.assertEqual(self.text().split()[0], "part11")
        self.assertEqual([t for t in self.told if t[0] == "better" and t[2] == 0], [])

    def test_a_broken_careful_listener_is_left_out(self):
        v = self.make(tone(1), scribe=FakeScribe(True, 0.0, None))
        for _ in range(2):
            v.press("write")
            time.sleep(0.12)
            v.release()
            time.sleep(0.4)
        self.assertEqual([t[1] for t in self.told if t[0] == "problem"], ["careful"])
        self.assertEqual(len([t for t in self.told if t[0] == "written"]), 2)

    def test_listening_to_a_command_again(self):
        v = self.make(tone(1), scribe=FakeScribe(True, 0.0, "chrome kholo"))
        v.learn(["chrome kholo"])
        v.press("command")
        time.sleep(0.2)
        v.release()
        session = self.until("ordered")[4]
        self.assertTrue(v.recheck(session))
        self.assertEqual(self.until("again")[1], "chrome kholo")
        v.careful = False
        self.assertFalse(v.recheck(session))

    def test_letting_go_late(self):
        """The sentence is already being understood when the button comes up after a pause."""
        v = self.make(room(0.2), tone(3), room(1.2), ear=FakeEar(slow=0.9))
        v.press("write")
        time.sleep(0.35)
        v.release()
        self.assertEqual(self.text(), "part1")
        self.assertEqual([t for t in self.told if t[0] == "problem"], [])

    def test_command(self):
        v = self.make(tone(1), room(0.3))
        v.learn(["chrome kholo", "naya tab"])
        v.press("command")
        time.sleep(0.2)
        v.release()
        _, heard, fits, seconds, _ = self.until("ordered")
        self.assertEqual((heard.text, fits[0].phrase), ("chrome kolo", "chrome kholo"))
        self.assertLess(seconds, 1.0)
        self.assertEqual(self.ear.booked, [["chrome kholo", "naya tab"]])

    def test_writing_can_still_become_a_command(self):
        v = self.make(tone(3), room(0.9))
        v.learn(["naya tab"])
        v.press("write")
        time.sleep(0.05)
        v.switch("command")
        time.sleep(0.3)
        v.release()
        self.assertEqual(self.until("ordered")[2][0].phrase, "naya tab")
        self.assertEqual([t for t in self.told if t[0] in ("partial", "written")], [])

    def test_nothing_said(self):
        for sound, held, kind in ((room(1), 0.7, "silent"), (room(1), 0.1, "early"),
                                  (np.zeros(RATE, "f4"), 0.1, "early"),       # a headset that is still waking up
                                  (np.zeros(RATE, "f4"), 1.6, "blocked")):    # the microphone is off in Windows
            v = self.make(sound)
            v.press("write")
            time.sleep(held)
            v.release()
            self.assertEqual(self.until("problem")[1], kind)
            self.assertEqual(self.ear.heard, [])

    def test_problems_are_told(self):
        v = self.make(ear=FakeEar(there=False))
        v.press("write")
        self.assertEqual(self.told, [("problem", "model")])
        for code, kind in ((2, "none"), (4, "busy"), (32, "other")):
            v = self.make(fails=code)
            v.press("write")
            self.assertEqual(self.until("problem")[1], kind)
            self.assertEqual(v.state, "idle")

    def test_cancel_forgets_everything(self):
        v = self.make(tone(1), ear=FakeEar(slow=0.2))
        v.press("write")
        time.sleep(0.1)
        v.cancel()
        time.sleep(0.4)
        self.assertEqual([t for t in self.told if t[0] != "state"], [])
        self.assertEqual(v.state, "idle")

    def test_talking_again_at_once(self):
        v = self.make(tone(1), ear=FakeEar(slow=0.15))
        for _ in range(3):
            v.press("write")
            time.sleep(0.12)
            v.release()
        time.sleep(1.0)
        self.assertEqual([v.take(t[1]) for t in self.told if t[0] == "written"], [["part1"], ["part2"], ["part3"]])
        self.assertEqual(v.state, "idle")

    def test_an_error_inside_does_not_end_it(self):
        class Broken(FakeEar):
            def write(self, sound):
                if not self.heard:
                    self.heard.append(0)
                    raise RuntimeError("boom")
                return super().write(sound)
        v = self.make(tone(1), ear=Broken())
        for _ in range(2):
            v.press("write")
            time.sleep(0.12)
            v.release()
            time.sleep(0.35)
        self.assertEqual(self.until("problem")[1], "other")
        self.assertEqual(self.text(), "part2")


if __name__ == "__main__":
    unittest.main()
