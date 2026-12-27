"""Turns speech into text on this PC, without the internet: whisper.cpp with a
model that writes Hinglish in Roman letters.

Two ways to listen:
  write()   anything that was said, as text
  choose()  which phrase of a list was said. The model may then only answer with
            one of them, which is far more reliable for short commands.
"""

from __future__ import annotations

import ctypes
import math
import mmap
import os
import struct
import sys
import threading
from contextlib import contextmanager
from pathlib import Path
from typing import NamedTuple

import numpy as np

from .mic import RATE

MODEL = "hinglish-small-q8.bin"
MARK = b"GP++ ear"  # stands before a model that lies inside GP++.exe; its length follows
SHORT, WRITING, FULL = 256, 384, 1500  # how much room the model gets; 50 for each second. More is slower.
BEAMS = 5
THREADS = min(8, os.cpu_count() or 4)


class Heard(NamedTuple):
    text: str
    sure: float  # 0..1


class Fit(NamedTuple):
    phrase: str
    total: float  # how well the sound fits it: 0 is perfect, less is worse
    each: float   # the same for one piece of a word


def folder():
    """Where models lie as files of their own: next to GP++.exe."""
    if os.environ.get("GPP_VOICE"):
        return Path(os.environ["GPP_VOICE"])
    if getattr(sys, "frozen", False):
        return Path(sys.executable).parent / "voice"
    return Path(__file__).resolve().parent.parent / "dist" / "voice"


def program_end(file):
    """Where the program ends in an open EXE. Windows never looks at what lies behind it."""
    file.seek(0x3C)
    start = int.from_bytes(file.read(4), "little")
    file.seek(start)
    sign, _, sections, _, _, _, more, _ = struct.unpack("<4sHHIIIHH", file.read(24))
    if sign != b"PE\0\0":
        raise ValueError("not a program")
    file.seek(start + 24 + more)
    table = file.read(40 * sections)
    return max(sum(struct.unpack_from("<II", table, 40 * n + 16)) for n in range(sections))  # length and place of each


def inside(program):
    """The model that tools/put_inside.py has put into GP++.exe, as (where it begins, its length), or None."""
    try:
        with open(program, "rb") as file:
            file.seek(end := program_end(file))
            mark, length = struct.unpack("<8sQ", file.read(16))
    except (OSError, ValueError, struct.error):
        return None
    return (end + 16, length) if mark == MARK else None


_hurries, _hurry_lock = [0], threading.Lock()


@contextmanager
def hurry():
    """Someone waits for the answer, so for this second GP++ comes before
    programs that keep the processor busy in the background."""
    k32 = ctypes.WinDLL("kernel32")
    k32.GetCurrentProcess.restype = ctypes.c_void_p

    def step(by):
        with _hurry_lock:
            _hurries[0] += by
            k32.SetPriorityClass(ctypes.c_void_p(k32.GetCurrentProcess()), 0x8000 if _hurries[0] else 0x20)
    step(1)
    try:
        yield
    finally:
        step(-1)


def loops(words):
    """The model sometimes gets stuck and says one thing over and over."""
    words = words.split()
    if any(len(w) > 32 for w in words):
        return True
    for size in (1, 2, 3):
        for i in range(len(words) - 4 * size + 1):
            part = words[i:i + size]
            if all(words[i + n * size:i + (n + 1) * size] == part for n in range(1, 4)):
                return True
    return False


def unloop(words):
    """What is left when the repeating is cut away."""
    out = []
    for word in words.split():
        out.append(word[:32])
        for size in (1, 2, 3):
            if out[-size:] == out[-2 * size:-size]:
                del out[-size:]
                break
    return " ".join(out)


class Book:
    """Phrases as a tree of the model's word pieces, so that they can be tried together."""

    def __init__(self):
        self.tree = {}
        self.size = 0

    def add(self, pieces, end, phrase):
        node = self.tree
        for piece in pieces:
            node = node.setdefault(piece, {})
        if end not in node:
            node[end] = phrase
            self.size += 1


class Ear:
    def __init__(self, path=None, program=None):
        """The model is a file in the folder "voice" or, without one, the part of GP++.exe that holds it."""
        if path is None and getattr(sys, "frozen", False):
            program = sys.executable
        self.path = Path(path) if path else folder() / MODEL
        self.program, self.inside = program, inside(program) if program else None
        self.ctx = None
        self.lock = threading.Lock()  # one thing at a time

    @property
    def there(self):
        return self.path.is_file() or self.inside is not None

    @property
    def ready(self):
        return self.ctx is not None

    def load(self):
        """Takes about a second. Raises OSError when the model is not there or damaged."""
        with self.lock:
            if self.ctx is not None:
                return
            if not self.there:
                raise FileNotFoundError(self.path)
            import _pywhispercpp as pw
            self.pw = pw
            wish = pw.whisper_context_default_params()
            wish.use_gpu, wish.flash_attn = False, True
            ctx = self._open(pw, wish)
            if ctx is None:
                raise OSError("the voice model is damaged")
            self.end = pw.whisper_token_eot(ctx)
            self.start = [pw.whisper_token_sot(ctx), pw.whisper_token_lang(ctx, pw.whisper_lang_id("en")),
                          pw.whisper_token_transcribe(ctx), pw.whisper_token_not(ctx)]
            self.lib = self._library(ctx)
            self.ctx = ctx

    def _open(self, pw, wish):
        ctx = pw.whisper_init_from_file_with_params(str(self.path), wish) if self.path.is_file() else None
        if ctx is not None or not self.inside:
            return ctx
        begin, length = self.inside
        with open(self.program, "rb") as file, mmap.mmap(file.fileno(), 0, access=mmap.ACCESS_READ) as whole:
            if len(whole) < begin + length:
                return None
            model = np.frombuffer(whole, "u1", length, begin)
            wrap = ctypes.pythonapi.PyCapsule_New
            wrap.restype, wrap.argtypes = ctypes.py_object, (ctypes.c_void_p, ctypes.c_char_p, ctypes.c_void_p)
            ctx = pw.whisper_init_from_buffer_with_params(wrap(model.ctypes.data, None, None), length, wish)
            del model  # the file can only be closed when nobody looks at it any more
            return ctx

    def _library(self, ctx):
        """The Python package has no way to read the model's opinion of each next
        piece, so that part goes to its DLL directly. None if that fails."""
        name = next((p for base in (Path(self.pw.__file__).parent, Path(getattr(sys, "_MEIPASS", ".")))
                     for p in base.glob("whisper-*.dll")), None)
        if name is None:
            return None
        dll, P = ctypes.CDLL(str(name)), ctypes.c_void_p
        self.raw = P.from_address(P.from_address(id(ctx) + 16).value).value  # inside the package's object
        for f, result, args in (("whisper_n_vocab", ctypes.c_int, (P,)),
                                ("whisper_tokenize", ctypes.c_int, (P, ctypes.c_char_p, P, ctypes.c_int)),
                                ("whisper_decode", ctypes.c_int, (P, P, ctypes.c_int, ctypes.c_int, ctypes.c_int)),
                                ("whisper_get_logits", ctypes.POINTER(ctypes.c_float), (P,))):
            getattr(dll, f).restype, getattr(dll, f).argtypes = result, args
        self.vocab = self.pw.whisper_n_vocab(ctx)
        return dll if dll.whisper_n_vocab(self.raw) == self.vocab else None

    def close(self):
        with self.lock:
            if self.ctx is not None:
                self.pw.whisper_free(self.ctx)
                self.ctx = None

    # ---------- anything ----------
    def _listen(self, sound, room):
        pw, seconds = self.pw, len(sound) / RATE
        p = pw.whisper_full_default_params(pw.whisper_sampling_strategy.WHISPER_SAMPLING_GREEDY)
        p.language, p.n_threads, p.audio_ctx = "en", THREADS, min(FULL, room)  # "en" is what the model was taught with
        p.no_context = p.single_segment = p.no_timestamps = True
        p.print_progress = p.print_timestamps = p.print_realtime = False
        p.temperature_inc = 0.0
        p.max_tokens = int(12 + seconds * 8)
        if pw.whisper_full(self.ctx, p, sound, len(sound)):
            return Heard("", 0.0)
        text, chances = b"", []
        for s in range(pw.whisper_full_n_segments(self.ctx)):
            text += pw.whisper_full_get_segment_text(self.ctx, s)
            chances += [pw.whisper_full_get_token_p(self.ctx, s, i) for i in range(pw.whisper_full_n_tokens(self.ctx, s))]
        sure = math.exp(sum(math.log(max(c, 1e-9)) for c in chances) / len(chances)) if chances else 0.0
        return Heard(text.decode("utf-8", "replace").strip(), sure)

    def write(self, sound):
        """The whole text of up to 28 seconds of speech."""
        if len(sound) < RATE // 5:
            return Heard("", 0.0)
        sound, need = _even(sound), int(len(sound) / RATE * 50)
        with self.lock, hurry():
            for room in (max(WRITING, need + 96), max(WRITING, need) + 384, FULL):
                heard = self._listen(sound, room)
                if not loops(heard.text):
                    return heard
            return Heard(unloop(heard.text), heard.sure / 2)

    # ---------- one of a list ----------
    def book(self, phrases):
        """Prepares phrases for choose()."""
        book = Book()
        with self.lock:
            room = (ctypes.c_int * 64)()
            for phrase in phrases:
                n = self.lib.whisper_tokenize(self.raw, (" " + phrase).encode("utf-8"), room, 64) if self.lib else 0
                if n > 0:
                    book.add(room[:n], self.end, phrase)
        return book

    def choose(self, sound, book):
        """(what it sounded like, [Fit, ...] with the best one first)."""
        if len(sound) < RATE // 5:
            return Heard("", 0.0), []
        sound, need = _even(sound), int(len(sound) / RATE * 50)
        with self.lock, hurry():
            heard = self._listen(sound, max(SHORT, need + 64))
            if loops(heard.text):
                heard = Heard(unloop(heard.text), heard.sure / 2)
            return heard, self._search(book) if self.lib and book.size else []

    def _opinion(self, pieces):
        """The logarithm of the chance of every piece that could come next."""
        t = (ctypes.c_int * (len(self.start) + len(pieces)))(*self.start, *pieces)
        if self.lib.whisper_decode(self.raw, t, len(t), 0, THREADS):
            return None
        rows = np.ctypeslib.as_array(self.lib.whisper_get_logits(self.raw), (self.vocab * len(t),))
        last = rows[-self.vocab:].astype("f8")
        last -= last.max()
        return last - math.log(np.exp(last).sum())

    def _search(self, book):
        """Follows the few best branches of the tree at the same time."""
        paths, found = [(0.0, (), book.tree)], []
        while paths:
            longer = []
            for total, pieces, node in paths:
                chance = self._opinion(pieces)
                if chance is None:
                    return []
                for piece, below in node.items():
                    if piece == self.end:
                        whole = total + chance[piece]
                        found.append(Fit(below, float(whole), float(whole / (len(pieces) + 1))))
                    else:
                        longer.append((total + chance[piece], (*pieces, piece), below))
            longer.sort(key=lambda path: -path[0] / len(path[1]))
            paths = longer[:BEAMS]
            if found and paths and max(p[0] for p in paths) < max(f.total for f in found) - 6:
                break  # nothing that is still open can win
        return sorted(found, key=lambda f: -f.total)


def _even(sound):
    """Quiet microphones are lifted to the loudness the model knows."""
    top = float(np.quantile(np.abs(sound), 0.995)) if len(sound) else 0.0
    return np.clip(sound * min(20.0, 0.5 / top), -1, 1).astype("f4") if top > 0.0005 else sound
