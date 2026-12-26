"""Windows' accessibility system (UI Automation), called without extra packages:
finds the buttons of other programs and presses them. Each call can take a while,
with a program that hangs up to seconds, so all of it is for threads of its own."""

from __future__ import annotations

import ctypes
import re
import sys
import threading
import unicodedata
from ctypes import wintypes as w
from typing import NamedTuple

from .touch import GUID, _method, ole32

P = ctypes.c_void_p
# What can be asked about a thing on the screen
BOX, KIND, NAME, ENABLED, ID, SORT, HELP, HIDDEN, FRAMEWORK, OPENS, READ_ONLY = \
    30001, 30003, 30005, 30010, 30011, 30012, 30013, 30022, 30024, 30028, 30046
CHECK, COMBO, EDIT, LINK, TEXT, DOCUMENT = 50002, 50003, 50004, 50005, 50020, 50030
# Button, split button, tab, menu entry, round tick
PRESSABLE = (50000, 50031, 50019, 50011, 50013, CHECK, COMBO, LINK)
WAYS = (("{fb377fbe-8ea6-46d5-9c73-6499642d3059}", 10000, 3),   # Invoke
        ("{828055ad-355b-4435-86d5-3b51c14a9b1b}", 10018, 4))   # what a click does in older programs
PATIENCE = 2000   # milliseconds a program gets to answer
SMALLEST = 8      # pixels; web pages hide buttons for screen readers as single pixels


class _Variant(ctypes.Structure):
    _fields_ = [("kind", w.WORD), ("a", w.WORD), ("b", w.WORD), ("c", w.WORD), ("value", ctypes.c_longlong), ("more", P)]


class Thing:
    """A COM object, given back when nobody needs it any more."""

    def __init__(self, pointer):
        self.pointer = self._as_parameter_ = pointer  # the second name lets it be an argument itself

    def __bool__(self):
        return bool(self.pointer)

    def __del__(self):
        if self.pointer and not sys.is_finalizing():
            table = ctypes.cast(ctypes.cast(self.pointer, ctypes.POINTER(P))[0], ctypes.POINTER(P))
            ctypes.WINFUNCTYPE(w.ULONG, P)(table[2])(self.pointer)

    def do(self, number, types=(), *args):
        """Calls a function of the object by its number."""
        _method(self.pointer, number, *types)(self.pointer, *args)

    def get(self, number, types=(), *args):
        """The same for one that hands back another object."""
        out = P()
        self.do(number, (*types, P), *args, ctypes.byref(out))
        return Thing(out)

    def ask(self, what, cached=False):
        """The answer to one of the questions above, or None."""
        v = _Variant()
        try:
            self.do(12 if cached else 10, (ctypes.c_int, P), what, ctypes.byref(v))
        except OSError:
            return None
        answer = None
        if v.kind == 3:
            answer = ctypes.c_int(v.value & 0xFFFFFFFF).value
        elif v.kind == 11:
            answer = bool(v.value & 0xFFFF)
        elif v.kind == 8:
            answer = ctypes.wstring_at(v.value) if v.value else ""
        elif v.kind == 0x2005 and v.value:  # four numbers: left, top, width, height
            numbers = P.from_address(v.value + 16).value
            answer = tuple((ctypes.c_double * 4).from_address(numbers))
        ctypes.windll.oleaut32.VariantClear(ctypes.byref(v))
        return answer


class Button(NamedTuple):
    """Something in a window that can be pressed."""

    name: str
    kind: int
    box: tuple      # left, top, right, bottom in real pixels
    on: bool        # the program accepts a press now
    seen: bool      # it is not scrolled away
    sort: str       # what the program calls buttons that look like this one
    element: Thing
    opens: bool = False  # a menu; web pages often do that only for a real click


_here = threading.local()


def connect():
    """The way in; every thread has its own."""
    if not hasattr(_here, "ui"):
        ctypes.WinDLL("ole32").CoInitializeEx(None, 0)
        out = P()
        ole32.CoCreateInstance(ctypes.byref(GUID("{e22ad333-b25f-460c-83d0-0581107395c9}")), None, 1,
                               ctypes.byref(GUID("{34723aff-0c9d-49d0-9896-7ab52df8cd8a}")), ctypes.byref(out))
        ui = Thing(out)
        ui.do(59, (w.BOOL,), False)  # a press must not take the focus from the text box
        ui.do(61, (w.DWORD,), PATIENCE)
        ui.do(63, (w.DWORD,), PATIENCE)
        _here.request = ui.get(20)   # what is fetched together with every thing that is found
        for what in (BOX, KIND, NAME, ENABLED, ID, SORT, HELP, HIDDEN, OPENS):
            _here.request.do(3, (ctypes.c_int,), what)
        kinds = [_is(ui, KIND, kind) for kind in PRESSABLE]
        _here.pressable = ui.get(30, (P, ctypes.c_int), (P * len(kinds))(*(k.pointer for k in kinds)), len(kinds))
        _here.text = _is(ui, KIND, TEXT)
        _here.ui = ui
    return _here.ui


def _is(ui, what, number):
    return ui.get(23, (ctypes.c_int, _Variant), what, _Variant(kind=3, value=number))


def tidy(name):
    """On one line, and without the letters of picture fonts."""
    return " ".join("".join(" " if unicodedata.category(c) in ("Co", "Cc", "Cf", "Zl", "Zp") else c for c in name or "").split())


def _name(element):
    """What a person would call it: its name, the text on it, its explanation, or what the programmer called it."""
    name = tidy(element.ask(NAME, True))
    if not name:
        text = element.get(7, (ctypes.c_int, P, P), 4, _here.text, _here.request)
        name = tidy(text.ask(NAME, True)) if text else ""
    if not name:
        name = tidy(element.ask(HELP, True))
    if not name and re.fullmatch(r"[A-Za-z]{4,30}", id_ := element.ask(ID, True) or ""):
        name = " ".join(re.findall(r"[A-Z]?[a-z]+|[A-Z]+", re.sub(r"(Button|Btn)$", "", id_)))
    return name


def buttons(window):
    """All of a window, in its own order. Raises OSError when the program does not answer."""
    ui = connect()
    try:
        root = ui.get(6, (w.HWND,), window)
    except OSError:  # the window is gone
        return []
    found, count = root.get(8, (ctypes.c_int, P, P), 4, _here.pressable, _here.request), ctypes.c_int()
    found.do(3, (P,), ctypes.byref(count))
    out = []
    for i in range(count.value):
        e = found.get(4, (ctypes.c_int,), i)
        left, top, wide, high = e.ask(BOX, True) or (0, 0, 0, 0)
        if wide >= SMALLEST and high >= SMALLEST:
            box = round(left), round(top), round(left + wide), round(top + high)
            out.append(Button(_name(e), e.ask(KIND, True), box, bool(e.ask(ENABLED, True)), not e.ask(HIDDEN, True),
                              e.ask(SORT, True) or "", e, bool(e.ask(OPENS, True))))
    return out


def press(button):
    """Presses it without the mouse, as programs offer it to people who cannot use one. True if it was taken."""
    connect()
    for interface, number, method in WAYS:
        try:
            way = button.element.get(14, (ctypes.c_int, P), number, ctypes.byref(GUID(interface)))
            if way:
                way.do(method)
                return True
        except OSError:
            pass
    return False


def same(a, b):
    """Is it the same button, and not only one with the same name?"""
    yes = w.BOOL()
    try:
        connect().do(3, (P, P, P), a.element, b.element, ctypes.byref(yes))
    except OSError:
        return False
    return bool(yes)


def focused():
    """What has the focus, or None."""
    try:
        return connect().get(8) or None
    except OSError:
        return None
