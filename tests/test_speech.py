import tempfile
import types
import unittest
from pathlib import Path

from gpp import text as T
from gpp.speech import Speech


class Overlay:
    def __init__(self):
        self.said = []

    def say(self, kind, words, seconds=1.0):
        self.said.append(words)

    def listen(self, state, words=""):
        pass


class Voice:
    """Hears whatever the test says."""

    ear = types.SimpleNamespace(there=True)
    state, careful, level = "idle", False, 0.0

    def __getattr__(self, name):
        return lambda *_: None

    def take(self, session):
        return session


class SpeechTest(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.names = []
        self.app = types.SimpleNamespace(
            store=types.SimpleNamespace(path=Path(folder.name) / "controllers.json"), overlay=Overlay(), page="home", log=lambda *_: None,
            told=types.SimpleNamespace(emit=lambda _: None), settings={"careful": False}, sender=None,
            driver=types.SimpleNamespace(control=types.SimpleNamespace(acted=0.0)),
            front=types.SimpleNamespace(listens=False, named=self.names.append))
        self.speech = Speech(self.app, Voice())
        self.taken_back, self.written = [], []
        self.speech.typist = types.SimpleNamespace(take_back=self.taken_back.append)
        self.speech.write = lambda parts, window: self.written.append([t for _, t in parts])

    def test_what_is_said_is_written(self):
        self.speech.told("written", ["login page banao"], 1.0)
        self.assertEqual((self.written, self.names), ([["login page banao"]], []))

    def test_unless_a_name_for_a_button_is_asked_for(self):
        self.app.front.listens = True
        self.speech.told("written", ["naya", "button"], 1.0)
        self.assertEqual((self.written, self.names), ([], ["naya button"]))

    def test_a_tap_takes_back_what_was_written(self):
        self.speech.talk("write", "tap")
        self.assertEqual(len(self.taken_back), 1)

    def test_but_not_while_a_name_is_asked_for(self):
        self.app.front.listens = True
        self.speech.talk("write", "tap")
        self.assertEqual((self.taken_back, self.app.overlay.said), ([], [T.NAME_HOW]))


if __name__ == "__main__":
    unittest.main()
