"""The sounds of GP++, and the sound engine of Windows that plays them.

XAudio2 is part of Windows and mixes any number of sounds on a thread of its own, so each
one is heard about a hundredth of a second after it was asked for, whatever the window is
doing. The sounds themselves are made by tools/build_sounds.py."""

from __future__ import annotations

import ctypes
import math
import threading
import time
from ctypes import wintypes as w
from pathlib import Path

import numpy as np

FILE = Path(__file__).resolve().parent / "assets" / "sounds.npz"
RATE = 48000
VOICES = 14                                         # sounds at the same time
LOUD = {"full": 0.85, "soft": 0.34, "off": 0.0}
GAP = {"move": 0.045, "note": 0.035, "step": 0.050}  # seconds: the same one is not heard more often
REST = 12.0                                         # after so many seconds of silence the loudspeaker is let go


def load():
    """name -> samples: 16 bits, left and right."""
    with np.load(FILE) as data:
        return {name: data[name] for name in data.files}


class Sounds:
    def __init__(self, level="full", engine=None, clock=time.perf_counter):
        """level: full, soft or off. The engine opens on a thread of its own, as a
        loudspeaker can take half a second."""
        self.level, self.engine, self.clock = level, engine or XAudio(), clock
        self.samples, self.ways = {}, {}
        self.last, self.heard, self.asleep = {}, 0.0, False   # which one of several was played last; when; the engine rests
        self.ready = threading.Event()
        threading.Thread(target=self._open, name="sounds", daemon=True).start()

    def _open(self):
        try:
            samples = load()
            self.engine.open()
            self.engine.volume(LOUD.get(self.level, 1.0))
            for name in samples:
                self.ways.setdefault(name.rstrip("0123456789"), []).append(name)
            self.samples = samples
        except OSError:  # no loudspeaker: everything else goes on
            self.engine = None
        self.heard = self.clock()
        self.ready.set()

    def choose(self, level):
        self.level = level
        if self.engine and self.ready.is_set():
            self.engine.volume(LOUD[level])

    def play(self, name, pan=0.0, tone=0.0, loud=1.0, since=0.0):
        """pan: -1 left .. 1 right, tone: half steps higher, since: begin so many seconds later in it.
        Returns a ticket for fade(), or None when nothing is heard."""
        if self.level == "off" or not self.engine or not self.samples:
            return None
        kind, now = name.rstrip("0123456789"), self.clock()
        if name not in self.samples:   # there are several of it: never the same twice in a row
            ways = self.ways[name]
            name = ways[(ways.index(self.last[kind][0]) + 1) % len(ways)] if kind in self.last else ways[0]
        if kind in self.last and now - self.last[kind][1] < GAP.get(kind, 0.0):
            return None
        self.last[kind], self.heard = (name, now), now
        samples = self.samples[name]
        if since > 0.0:
            samples = samples[round(since * RATE):].copy()
            n = min(len(samples), RATE // 50)
            samples[:n] = samples[:n] * np.linspace(0, 1, n)[:, None]
        try:
            if self.asleep:
                self.engine.wake()
                self.asleep = False
            return self.engine.play(samples, loud * min(1.0, 1 - 0.62 * pan), loud * min(1.0, 1 + 0.62 * pan), 2 ** (tone / 12))
        except OSError:
            self.engine = None
            return None

    def fade(self, ticket, seconds=0.25):
        """Lets a sound end early."""
        if ticket is not None and self.engine:
            self.engine.fade(ticket, seconds)

    def watch(self):
        """Called all the time: an open loudspeaker would keep the PC from sleeping."""
        if self.engine and self.samples and not self.asleep and self.clock() - self.heard > REST:
            self.asleep = True
            self.engine.rest()

    def close(self):
        self.ready.wait(2.0)
        if self.engine:
            self.engine.close()
            self.engine = None


# ---------- XAudio2 ----------
class _Format(ctypes.Structure):
    _pack_ = 1
    _layout_ = "ms"
    _fields_ = [("tag", w.WORD), ("channels", w.WORD), ("rate", w.DWORD), ("bytes", w.DWORD), ("align", w.WORD), ("bits", w.WORD), ("extra", w.WORD)]


class _Buffer(ctypes.Structure):
    _pack_ = 1
    _layout_ = "ms"
    _fields_ = [("flags", w.UINT), ("size", w.UINT), ("data", ctypes.c_void_p), ("begin", w.UINT), ("length", w.UINT),
                ("loop_begin", w.UINT), ("loop_length", w.UINT), ("loops", w.UINT), ("context", ctypes.c_void_p)]


class _State(ctypes.Structure):
    _pack_ = 1
    _layout_ = "ms"
    _fields_ = [("current", ctypes.c_void_p), ("queued", w.UINT), ("played", ctypes.c_uint64)]


P, F, U, OK = ctypes.c_void_p, ctypes.c_float, w.UINT, ctypes.HRESULT
END_OF_STREAM, SOUND_EFFECTS = 0x40, 5


def _call(thing, number, result, *types):
    """A function of the engine or of a voice, by its place in the thing's table."""
    table = ctypes.cast(ctypes.cast(thing, ctypes.POINTER(P))[0], ctypes.POINTER(P))
    return ctypes.WINFUNCTYPE(result, P, *types)(table[number])


class XAudio:
    """Raises OSError when Windows has no loudspeaker or it is gone."""

    def __init__(self):
        self.engine, self.master, self.voices = P(), P(), []
        self.tickets = 0
        self.lock = threading.RLock()

    def open(self):
        ctypes.WinDLL("ole32").CoInitializeEx(None, 0)
        create = ctypes.WinDLL("XAudio2_9.dll").XAudio2Create
        create.restype, create.argtypes = OK, (ctypes.POINTER(P), U, U)
        create(ctypes.byref(self.engine), 0, 1)
        _call(self.engine, 7, OK, ctypes.POINTER(P), U, U, U, w.LPCWSTR, P, ctypes.c_int)(
            self.engine, ctypes.byref(self.master), 2, RATE, 0, None, None, SOUND_EFFECTS)
        look = _Format(1, 2, RATE, RATE * 4, 4, 16, 0)
        for _ in range(VOICES):
            voice = P()
            _call(self.engine, 5, OK, ctypes.POINTER(P), ctypes.POINTER(_Format), U, F, P, P, P)(
                self.engine, ctypes.byref(voice), ctypes.byref(look), 0, 4.0, None, None, None)
            self.voices.append([voice, 0, None])   # the voice, the ticket of its sound, and that sound: it must not go away

    def volume(self, much):
        _call(self.master, 12, OK, F, U)(self.master, much, 0)

    def play(self, samples, left, right, pitch):
        with self.lock:
            one = next((v for v in self.voices if not self._busy(v[0])), None) or min(self.voices, key=lambda v: v[1])
            voice = one[0]
            _call(voice, 20, OK, U, U)(voice, 0, 0)          # stop
            _call(voice, 22, OK)(voice)                      # and forget what it still had
            _call(voice, 12, OK, F, U)(voice, 1.0, 0)
            _call(voice, 14, OK, U, ctypes.POINTER(F), U)(voice, 2, (F * 2)(left, right), 0)
            _call(voice, 26, OK, F, U)(voice, pitch, 0)
            self.tickets += 1
            one[1:] = self.tickets, samples
            buffer = _Buffer(END_OF_STREAM, samples.nbytes, samples.ctypes.data)
            _call(voice, 21, OK, ctypes.POINTER(_Buffer), P)(voice, ctypes.byref(buffer), None)
            _call(voice, 19, OK, U, U)(voice, 0, 0)
            return self.tickets

    def playing(self, ticket):
        return any(self._busy(voice) for voice, number, _ in self.voices if number == ticket)

    @staticmethod
    def _busy(voice):
        state = _State()
        _call(voice, 25, None, ctypes.POINTER(_State), U)(voice, ctypes.byref(state), 0x100)  # without counting samples
        return state.queued > 0

    def fade(self, ticket, seconds):
        def work():
            for i in range(1, 25):
                time.sleep(seconds / 24)
                with self.lock:
                    one = next((v for v in self.voices if v[1] == ticket), None)
                    if one is None:   # the voice plays something else by now
                        return
                    _call(one[0], 12, OK, F, U)(one[0], math.cos(i / 24 * math.pi / 2) ** 2, 0)
                    if i == 24:
                        _call(one[0], 20, OK, U, U)(one[0], 0, 0)
                        _call(one[0], 22, OK)(one[0])
        threading.Thread(target=work, name="fade", daemon=True).start()

    def rest(self):
        _call(self.engine, 9, None)(self.engine)

    def wake(self):
        _call(self.engine, 8, OK)(self.engine)

    def close(self):
        with self.lock:
            for voice, *_ in self.voices:
                _call(voice, 18, None)(voice)
            self.voices = []
            if self.master:
                _call(self.master, 18, None)(self.master)
            if self.engine:
                _call(self.engine, 2, ctypes.c_ulong)(self.engine)
            self.master, self.engine = P(), P()
