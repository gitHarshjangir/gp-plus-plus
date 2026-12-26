"""Carries out spoken commands."""

from __future__ import annotations

import ctypes
from ctypes import wintypes as w

from . import programs as P
from . import text as T
from .focus import writing
from .send import GetForegroundWindow, user32


def letter(keys):
    """A shortcut that would only be written in a text box."""
    *others, last = keys.partition("*")[0].split()
    return set(others) <= {"shift"} and (len(last) == 1 or last in ("comma", "period", "slash"))


def do(order, sender, programs, ask, here):
    """Does it and returns (did it work, words for the screen). ask(name) hands
    over what only the app itself can do, here is the program in front. Writing
    text is Speech.write."""
    kind, front = order.kind, GetForegroundWindow()
    if kind == "keys":
        if letter(order.what) and writing():
            return False, T.IN_TEXT
        sender.shortcut(order.what)
    elif kind == "ai":
        keys = here.profile.keys
        if "chat.new" not in keys:
            return False, T.NO_AI
        if order.id not in keys:
            return False, T.NOT_THERE.format(app=here.name)
        sender.shortcut(keys[order.id])
    elif kind == "open":
        back = P.start(order.what) == "back"
        return True, (T.BROUGHT if back else T.OPENING).format(name=order.title)
    elif kind == "close":
        window = P.window_of(order.what)
        if window is None:
            return False, T.NOT_OPEN.format(name=order.title)
        P.close(window.handle)
        return True, T.CLOSING.format(name=order.title)
    elif kind == "site":
        P.visit(order.what)
        return True, T.OPENING.format(name=order.title)
    elif kind == "search":
        P.visit(order.what)
        return True, T.SEARCHING.format(query=order.title)
    elif order.id == "window.close":
        P.close(front)
    elif order.id == "window.small":
        user32.ShowWindow(w.HWND(front), 6)
    elif order.id == "window.big":
        user32.ShowWindow(w.HWND(front), 9 if user32.IsZoomed(w.HWND(front)) else 3)
    elif order.id == "pc.lock":
        user32.LockWorkStation()
    else:
        ask(order.id)
    return True, order.title
