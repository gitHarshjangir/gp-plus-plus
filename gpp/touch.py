"""Opens and closes the touch keyboard of Windows, until GP++ has its own."""

from __future__ import annotations

import ctypes
import os
from ctypes import wintypes as w

HOST = "{4CE576FA-83DC-4F88-951C-9D0782B4E376}"    # UIHostNoLaunch: only there while its program runs
TOGGLE = "{37C994E7-432B-4834-A2F7-DCE1F13B834B}"  # ITipInvocation, with one function: Toggle(window)
PROGRAM = r"%CommonProgramFiles%\microsoft shared\ink\TabTip.exe"

ole32 = ctypes.OleDLL("ole32")


class GUID(ctypes.Structure):
    _fields_ = [("a", w.DWORD), ("b", w.WORD), ("c", w.WORD), ("d", ctypes.c_ubyte * 8)]

    def __init__(self, words):
        super().__init__()
        ole32.CLSIDFromString(words, ctypes.byref(self))


def _method(thing, number, *types):
    """A function of a COM object, by its place in the object's table."""
    table = ctypes.cast(ctypes.cast(thing, ctypes.POINTER(ctypes.c_void_p))[0], ctypes.POINTER(ctypes.c_void_p))
    return ctypes.WINFUNCTYPE(ctypes.HRESULT, ctypes.c_void_p, *types)(table[number])


def toggle():
    """Opens the keyboard, or closes it. Raises OSError when Windows refuses.
    Only for the main thread, where Qt has prepared COM."""
    thing = ctypes.c_void_p()
    try:
        ole32.CoCreateInstance(ctypes.byref(GUID(HOST)), None, 0x1 | 0x4 | 0x10, ctypes.byref(GUID(TOGGLE)),
                               ctypes.byref(thing))
    except OSError:
        os.startfile(os.path.expandvars(PROGRAM))  # it opens the keyboard by itself
        return
    try:
        _method(thing, 3, w.HWND)(thing, ctypes.windll.user32.GetDesktopWindow())
    finally:
        ctypes.WINFUNCTYPE(w.ULONG, ctypes.c_void_p)(
            ctypes.cast(ctypes.cast(thing, ctypes.POINTER(ctypes.c_void_p))[0], ctypes.POINTER(ctypes.c_void_p))[2])(thing)
