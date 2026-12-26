import re
import time
import unittest
from pathlib import Path

import numpy as np

from gpp import sound as S
from gpp.app import HEARD

CODE = Path(S.__file__).resolve().parent


class Engine:
    """Stands for the sound engine of Windows and writes down what it is asked for."""

    def __init__(self, broken=False):
        self.asked, self.awake, self.broken, self.loud, self.closed = [], 0, broken, None, False

    def open(self):
        if self.broken:
            raise OSError("no loudspeaker")

    def volume(self, much):
        self.loud = much

    def play(self, samples, left, right, pitch):
        self.asked.append((samples, round(left, 3), round(right, 3), round(pitch, 3)))
        return len(self.asked)

    def fade(self, ticket, seconds):
        self.asked.append(("fade", ticket, seconds))

    def rest(self):
        self.awake -= 1

    def wake(self):
        self.awake += 1

    def close(self):
        self.closed = True


class Base(unittest.TestCase):
    def setUp(self):
        self.engine, self.time = Engine(), 100.0
        self.sounds = S.Sounds("full", self.engine, lambda: self.time)
        self.sounds.ready.wait(5)

    def played(self):
        """The names of what was played since the last time."""
        names = {id(samples): name for name, samples in self.sounds.samples.items()}
        out = [names.get(id(one[0]), one) for one in self.engine.asked]
        self.engine.asked.clear()
        return out


class SamplesTest(unittest.TestCase):
    """The sounds themselves, as numbers."""

    @classmethod
    def setUpClass(cls):
        cls.samples = S.load()

    def test_every_sound_the_program_asks_for_is_there(self):
        asked = set()
        for file in CODE.glob("*.py"):
            asked |= set(re.findall(r'\bsounds\.play\("(\w+)"', file.read_text(encoding="utf-8")))
        for file in (CODE / "assets").glob("*.qml"):
            asked |= set(re.findall(r'\bact\.sound\("(\w+)"', file.read_text(encoding="utf-8")))
        asked |= set(HEARD.values())
        self.assertGreater(len(asked), 10)
        known = {re.sub(r"\d$", "", name) for name in self.samples}
        self.assertEqual(asked - known, set())

    def test_they_begin_and_end_in_silence(self):
        """Otherwise one would hear a click at both ends."""
        for name, s in self.samples.items():
            top = np.abs(s.astype(int)).max()
            self.assertLess(np.abs(s[:3].astype(int)).max(), top * 0.03 + 3, name)
            self.assertLess(np.abs(s[-3:].astype(int)).max(), top * 0.01 + 3, name)

    def test_none_is_too_loud_or_out_of_shape(self):
        for name, s in self.samples.items():
            self.assertEqual((s.ndim, s.shape[1], s.dtype), (2, 2, np.dtype("<i2")), name)
            self.assertLess(np.abs(s.astype(int)).max(), 32767 * 0.85, name)
            self.assertGreater(np.abs(s.astype(int)).max(), 1500, name)
            self.assertLess(abs(s.astype(float).mean()), 30, name)

    def test_what_is_heard_often_is_short_and_soft(self):
        def loud(name):
            return np.sqrt((self.samples[name].astype(float)[:4800] ** 2).mean())
        for name in ("move0", "move1", "move2", "step", "note0"):
            self.assertLess(len(self.samples[name]), S.RATE * 0.7, name)
            self.assertLess(loud(name), loud("press"), name)

    def test_no_jump_inside(self):
        """A tick in the middle of a tone would sound broken: no step is much larger than those around it."""
        for name in ("done", "start", "yes", "good", "hold"):
            step = np.abs(np.diff(self.samples[name][:, 0].astype(int)))
            usual = np.convolve(step, np.ones(64) / 64, "same")
            self.assertLess((step - 14 * usual - 60).max(), 0, name)


class PlayTest(Base):
    def test_moving_never_sounds_quite_the_same(self):
        for _ in range(12):
            self.time += 0.5
            self.sounds.play("move")
        names = self.played()
        self.assertEqual(set(names), {"move0", "move1", "move2"})
        self.assertTrue(all(a != b for a, b in zip(names, names[1:])))

    def test_it_comes_from_where_it_happens(self):
        self.sounds.play("press", pan=-1.0)
        self.sounds.play("press", pan=1.0)
        self.sounds.play("press")
        (_, l1, r1, _), (_, l2, r2, _), (_, l3, r3, _) = self.engine.asked
        self.assertGreater(l1, r1 + 0.3)
        self.assertGreater(r2, l2 + 0.3)
        self.assertEqual(l3, r3)
        self.assertGreater(r1, 0.2)   # never only in one ear

    def test_pitch(self):
        self.sounds.play("press", tone=12)
        self.assertAlmostEqual(self.engine.asked[0][3], 2.0, 2)

    def test_too_many_at_once_are_left_out(self):
        """The mouse can run over many tiles in no time."""
        for _ in range(10):
            self.time += 0.004
            self.sounds.play("move")
        self.assertLessEqual(len(self.played()), 2)
        self.sounds.play("press")   # something else is still heard at once
        self.assertEqual(self.played(), ["press"])

    def test_off_and_soft(self):
        self.assertEqual(self.engine.loud, S.LOUD["full"])
        self.sounds.choose("soft")
        self.assertEqual(self.engine.loud, S.LOUD["soft"])
        self.assertLess(S.LOUD["soft"], S.LOUD["full"])
        self.sounds.choose("off")
        self.sounds.play("press")
        self.assertEqual(self.played(), [])

    def test_an_unknown_sound_is_an_error_in_tests_only(self):
        with self.assertRaises(KeyError):
            self.sounds.play("no such thing")

    def test_stopping_one(self):
        ticket = self.sounds.play("intro")
        self.sounds.fade(ticket)
        self.assertEqual(self.engine.asked[-1][:2], ("fade", ticket))
        self.sounds.fade(None)   # it was never played

    def test_the_loudspeaker_rests_when_nothing_is_played(self):
        """An open one keeps the PC awake."""
        self.sounds.play("press")
        self.sounds.watch()
        self.assertEqual(self.engine.awake, 0)
        self.time += S.REST + 1
        self.sounds.watch()
        self.sounds.watch()
        self.assertEqual(self.engine.awake, -1)
        self.sounds.play("press")
        self.assertEqual((self.engine.awake, self.played()[-1]), (0, "press"))

    def test_without_a_loudspeaker_everything_else_goes_on(self):
        sounds = S.Sounds("full", Engine(broken=True), lambda: 0.0)
        sounds.ready.wait(5)
        self.assertIsNone(sounds.play("press"))
        sounds.watch()
        sounds.choose("soft")
        sounds.close()

    def test_an_engine_that_breaks_later(self):
        def broken(*_):
            raise OSError("unplugged")
        self.engine.play = broken
        self.assertIsNone(self.sounds.play("press"))
        self.assertIsNone(self.sounds.play("press"))


class WindowsTest(unittest.TestCase):
    def test_the_real_engine_opens_and_closes(self):
        """Without a sound: at volume zero."""
        engine = S.XAudio()
        try:
            engine.open()
        except OSError as error:
            self.skipTest(f"no loudspeaker here: {error}")
        engine.volume(0.0)
        samples = S.load()["press"]
        tickets = [engine.play(samples, 1.0, 0.5, 1.2) for _ in range(S.VOICES + 4)]   # more than fit at once
        self.assertEqual(len(set(tickets)), S.VOICES + 4)
        self.assertTrue(engine.playing(tickets[-1]))
        self.assertFalse(engine.playing(tickets[0]))   # had to make room
        end = time.perf_counter() + 3
        while engine.playing(tickets[-1]) and time.perf_counter() < end:
            time.sleep(0.01)
        self.assertFalse(engine.playing(tickets[-1]))  # so the loudspeaker really took it
        engine.play(samples, 1.0, 1.0, 1.0)
        engine.fade(tickets[-1], 0.05)
        engine.fade(tickets[0], 0.05)   # long gone
        engine.rest()
        engine.wake()
        engine.close()


if __name__ == "__main__":
    unittest.main()
