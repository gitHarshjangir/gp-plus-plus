"""The microphone, through Windows' own sound functions. It is open only while
someone holds the button to talk; nothing is written to disk."""

from __future__ import annotations

import ctypes
import threading
from ctypes import wintypes as w

import numpy as np

RATE = 16000    # samples a second, what the speech model expects
PIECE = 640     # samples in one buffer: 40 ms
BUFFERS = 10
ANY = 0xFFFFFFFF  # the microphone that is chosen in Windows

winmm = ctypes.WinDLL("winmm")
k32 = ctypes.WinDLL("kernel32")
k32.CreateEventW.restype = w.HANDLE
k32.WaitForSingleObject.argtypes = w.HANDLE, w.DWORD
k32.SetEvent.argtypes = k32.CloseHandle.argtypes = (w.HANDLE,)


class MicError(Exception):
    """kind: "none" no microphone, "busy" another program has it to itself, "other"."""

    def __init__(self, code):
        super().__init__(f"waveIn error {code}")
        self.kind = {2: "none", 6: "none", 4: "busy"}.get(code, "other")


class _Format(ctypes.Structure):
    _pack_ = 1
    _layout_ = "ms"
    _fields_ = [("tag", w.WORD), ("channels", w.WORD), ("rate", w.DWORD), ("bytes", w.DWORD),
                ("align", w.WORD), ("bits", w.WORD), ("extra", w.WORD)]


class _Buffer(ctypes.Structure):
    _fields_ = [("data", ctypes.c_void_p), ("size", w.DWORD), ("recorded", w.DWORD), ("user", ctypes.c_size_t),
                ("flags", w.DWORD), ("loops", w.DWORD), ("next", ctypes.c_void_p), ("reserved", ctypes.c_size_t)]


DONE = 0x1
HEADER = ctypes.sizeof(_Buffer)


class Mic:
    def __init__(self, on_piece=None):
        """on_piece(samples) is called from the microphone's own thread."""
        self.on_piece = on_piece
        self.level = 0.0       # how loud it is now, 0..1, for the picture
        self.alive = False     # real sound arrives; a Bluetooth headset needs a moment
        self.pieces = []
        self.thread = None

    def open(self):
        """Starts listening. Raises MicError."""
        self.level, self.alive, self.pieces = 0.0, False, []
        self.event = k32.CreateEventW(None, False, False, None)
        self.handle = w.HANDLE()
        form = _Format(1, 1, RATE, RATE * 2, 2, 16, 0)
        code = winmm.waveInOpen(ctypes.byref(self.handle), ANY, ctypes.byref(form), w.HANDLE(self.event), None, 0x50000)
        if code:
            k32.CloseHandle(self.event)
            raise MicError(code)
        self.memory = [ctypes.create_string_buffer(PIECE * 2) for _ in range(BUFFERS)]
        self.buffers = [_Buffer(ctypes.addressof(m), PIECE * 2) for m in self.memory]
        for b in self.buffers:
            winmm.waveInPrepareHeader(self.handle, ctypes.byref(b), HEADER)
            winmm.waveInAddBuffer(self.handle, ctypes.byref(b), HEADER)
        self.running, self.turn = True, 0
        self.thread = threading.Thread(target=self._run, name="mic", daemon=True)
        winmm.waveInStart(self.handle)
        self.thread.start()

    def _take(self, again):
        """Collects the buffers that are full, in their order."""
        while self.buffers[self.turn].flags & DONE:
            b = self.buffers[self.turn]
            sound = np.frombuffer(self.memory[self.turn], "<i2", b.recorded // 2).astype("f4") / 32768
            if len(sound):
                self._piece(sound)
            if again:
                b.flags &= ~DONE
                winmm.waveInAddBuffer(self.handle, ctypes.byref(b), HEADER)
            else:
                b.flags = 0
            self.turn = (self.turn + 1) % BUFFERS

    def _piece(self, sound):
        loud = float(np.sqrt(np.mean(sound * sound)))
        self.alive = self.alive or bool(np.any(sound))
        # Speech lies between about 0.003 and 0.2; the ear hears that as even steps.
        self.level = max(0.0, min(1.0, (np.log10(loud + 1e-6) + 2.6) / 1.9)) if self.alive else 0.0
        self.pieces.append(sound)
        if self.on_piece:
            self.on_piece(sound)

    def _run(self):
        while self.running:
            k32.WaitForSingleObject(self.event, 200)
            if self.running:
                self._take(again=True)

    def close(self):
        """Stops listening; returns everything that was heard."""
        if self.thread is None:
            return np.zeros(0, "f4")
        self.running = False
        k32.SetEvent(self.event)
        self.thread.join(1.0)
        self.thread = None
        winmm.waveInReset(self.handle)  # hands back the last, half full buffer as well
        self._take(again=False)
        for b in self.buffers:
            winmm.waveInUnprepareHeader(self.handle, ctypes.byref(b), HEADER)
        winmm.waveInClose(self.handle)
        k32.CloseHandle(self.event)
        self.level = 0.0
        return np.concatenate(self.pieces) if self.pieces else np.zeros(0, "f4")
