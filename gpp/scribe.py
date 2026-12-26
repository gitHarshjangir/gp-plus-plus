"""The careful listener: a larger model that makes about half the mistakes, but
needs a few seconds. It corrects what ear.py wrote first.

Measured on 12 noisy recordings: ear.py 26 wrong words in 100, this one 14."""

from __future__ import annotations

import json
import math
import os
import re
import threading
from contextlib import nullcontext
from pathlib import Path

import numpy as np

from .ear import _even, folder, hurry, loops
from .mic import RATE

BANDS, SIZE, HOP = 128, 400, 160
SPARE = 500      # frames of silence after the speech (100 a second); with less it says things twice
SHORTEST = 1000
LONGEST = 3000
THREADS = max(2, min(6, (os.cpu_count() or 4) - 2))


def once(text):
    """Too little silence at the end makes the model say its sentence again; keeps the first time."""
    while True:
        words = text.split()
        keys = [re.sub(r"[^a-z0-9]", "", w.lower()) for w in words]
        for i in range(2, len(words) - 1):
            rest = len(words) - i
            again = keys[i - rest:i] == keys[i:] if rest == 2 and i >= 2 else \
                rest > 2 and any(keys[j:j + rest] == keys[i:] for j in range(i - 1))
            if again:
                text = " ".join(words[:i])
                break
        else:
            return text


def mel_bank():
    """The filters Whisper was taught with (Slaney's mel scale)."""
    step, knee, log = 200 / 3, 1000.0, math.log(6.4) / 27
    top = knee / step + math.log(RATE / 2 / knee) / log
    marks = np.linspace(0.0, top, BANDS + 2)
    hz = np.where(marks < knee / step, marks * step, knee * np.exp(log * (marks - knee / step)))
    ramps, gap = hz[:, None] - np.linspace(0, RATE / 2, SIZE // 2 + 1)[None, :], np.diff(hz)
    bank = np.maximum(0, np.minimum(-ramps[:-2] / gap[:-1, None], ramps[2:] / gap[1:, None]))
    return (bank * (2 / (hz[2:] - hz[:-2]))[:, None]).astype("f4")


class Scribe:
    def __init__(self, path=None):
        self.path = Path(path) if path else folder() / "big"
        self.model = None
        self.lock = threading.Lock()

    @property
    def there(self):
        return (self.path / "model.bin").is_file() and (self.path / "vocabulary.json").is_file()

    def load(self):
        """Takes about two seconds and 1 GB of memory."""
        with self.lock:
            if self.model is not None:
                return
            os.environ["CT2_USE_MKL"] = "0"  # its other routines are a third faster on this kind of processor
            import ctranslate2
            self.pack = ctranslate2.StorageView.from_array
            model = ctranslate2.models.Whisper(str(self.path), device="cpu", compute_type="int8", intra_threads=THREADS)
            self.pieces = json.loads((self.path / "vocabulary.json").read_text(encoding="utf-8"))
            number = {piece: i for i, piece in enumerate(self.pieces)}
            self.start = [number[f"<|{name}|>"] for name in ("startoftranscript", "en", "transcribe", "notimestamps")]
            self.special = number["<|endoftext|>"]
            # The vocabulary stores each byte as one visible letter.
            plain = [*range(33, 127), *range(161, 173), *range(174, 256)]
            self.bytes = {chr(b): b for b in plain} | {chr(256 + n): b for n, b in
                                                       enumerate(b for b in range(256) if b not in plain)}
            self.bank, self.window = mel_bank(), np.hanning(SIZE + 1)[:-1].astype("f4")
            self.model = model

    def close(self):
        with self.lock:
            self.model = None

    def _picture(self, sound, frames):
        """The sound as the model wants to see it."""
        sound = np.pad(sound, (0, max(0, frames * HOP - len(sound))))[:frames * HOP]
        sound = np.pad(sound, SIZE // 2, mode="reflect")
        cuts = np.lib.stride_tricks.sliding_window_view(sound, SIZE)[::HOP][:frames] * self.window
        power = np.abs(np.fft.rfft(cuts, axis=1)).astype("f4") ** 2
        mel = np.log10(np.maximum(self.bank @ power.T, 1e-10))
        return ((np.maximum(mel, mel.max() - 8) + 4) / 4).astype("f4")

    def _listen(self, sound, frames):
        view = self.pack(np.ascontiguousarray(self._picture(sound, frames)[None]))
        best = self.model.generate(view, [self.start], beam_size=5, max_length=int(14 + len(sound) / RATE * 9),
                                   return_no_speech_prob=True)[0]
        if best.no_speech_prob > 0.6:
            return ""
        raw = bytes(self.bytes[letter] for i in best.sequences_ids[0] if i < self.special for letter in self.pieces[i])
        return raw.decode("utf-8", "replace").strip()

    def write(self, sound, urgent=False):
        """The text of up to 25 seconds of speech; "" when it heard none.
        urgent: somebody waits for it."""
        if len(sound) < RATE // 3:
            return ""
        sound, need = _even(sound), len(sound) // HOP
        with self.lock, hurry() if urgent else nullcontext():
            if self.model is None:
                return ""
            for frames in (max(SHORTEST, need + SPARE), LONGEST):
                text = once(self._listen(sound, min(LONGEST, frames) // 2 * 2))
                if not loops(text):
                    return text
        return ""
