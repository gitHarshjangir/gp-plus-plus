"""A pretend program with real Windows buttons and a text box, so that finding and
pressing buttons can be tested without any other program."""

from __future__ import annotations

import ctypes
import threading
from ctypes import wintypes as w

user32 = ctypes.WinDLL("user32")
k32 = ctypes.WinDLL("kernel32")
RESULT = ctypes.c_ssize_t
PROC = ctypes.WINFUNCTYPE(RESULT, w.HWND, w.UINT, w.WPARAM, w.LPARAM)
user32.DefWindowProcW.restype, user32.DefWindowProcW.argtypes = RESULT, (w.HWND, w.UINT, w.WPARAM, w.LPARAM)
user32.CreateWindowExW.restype = w.HWND
user32.CreateWindowExW.argtypes = (w.DWORD, w.LPCWSTR, w.LPCWSTR, w.DWORD, *[ctypes.c_int] * 4, w.HWND, w.HMENU, w.HINSTANCE, w.LPVOID)
user32.SendMessageW.restype, user32.SendMessageW.argtypes = RESULT, (w.HWND, w.UINT, w.WPARAM, ctypes.c_void_p)
k32.GetModuleHandleW.restype = w.HMODULE


class _Class(ctypes.Structure):
    _fields_ = [("style", w.UINT), ("proc", PROC), ("a", ctypes.c_int), ("b", ctypes.c_int), ("instance", w.HINSTANCE),
                ("icon", w.HANDLE), ("cursor", w.HANDLE), ("back", w.HANDLE), ("menu", w.LPCWSTR), ("name", w.LPCWSTR)]


class FakeProgram:
    def __init__(self, buttons, title="GP++ nakli program", place=(-4000, 60, 620, 300), front=False):
        """buttons: [(name, x, y, wide, high), ...]. place: left, top, width and height; normally outside
        the screen. front: it may come to the front and take the keys."""
        self.buttons, self.title, self.place, self.front = buttons, title, place, front
        self.pressed, self.keys = [], []   # names of buttons, and virtual keys that reached the window itself
        self.handle, self.box, self.children = 0, 0, []
        ready = threading.Event()
        self.thread = threading.Thread(target=self._run, args=(ready,), daemon=True)
        self.thread.start()
        ready.wait(5)

    def _run(self, ready):
        self.proc = PROC(self._message)  # must live as long as the window
        name, me = f"GPPFake{id(self)}", k32.GetModuleHandleW(None)
        user32.RegisterClassW(ctypes.byref(_Class(proc=self.proc, instance=me, cursor=user32.LoadCursorW(None, 32512), back=16, name=name)))
        x, y, wide, high = self.place
        self.handle = user32.CreateWindowExW(0 if self.front else 0x08000080, name, self.title, 0x00CF0000, x, y, wide, high, None, None, me, None)
        for i, (words, *at) in enumerate(self.buttons):
            self.children.append(user32.CreateWindowExW(0, "BUTTON", words, 0x50010000, *at, self.handle, 100 + i, me, None))
        self.box = user32.CreateWindowExW(0, "EDIT", "", 0x50810084, 20, high - 100, wide - 60, 44, self.handle, 99, me, None)
        user32.ShowWindow(self.handle, 5 if self.front else 4)
        ready.set()
        message = w.MSG()
        while user32.GetMessageW(ctypes.byref(message), None, 0, 0) > 0:
            user32.TranslateMessage(ctypes.byref(message))
            user32.DispatchMessageW(ctypes.byref(message))

    def _message(self, window, message, wide, long):
        if message == 0x0111 and wide >> 16 == 0 and wide & 0xFFFF >= 100:
            self.pressed.append(self.buttons[(wide & 0xFFFF) - 100][0])
        elif message == 0x0100 and not long >> 30 & 1:
            self.keys.append(wide)
        elif message == 0x0002:
            user32.PostQuitMessage(0)
        return user32.DefWindowProcW(window, message, wide, long)

    def take(self):
        pressed, keys = self.pressed, self.keys
        self.pressed, self.keys = [], []
        return pressed, keys

    def text(self):
        words = ctypes.create_unicode_buffer(2000)
        user32.SendMessageW(self.box, 0x000D, 2000, words)
        return words.value

    def show(self, name, on=True):
        """Shows or hides a button."""
        for child, (words, *_) in zip(self.children, self.buttons):
            if words == name:
                user32.ShowWindow(child, 5 if on else 0)

    def switch(self, name, on):
        for child, (words, *_) in zip(self.children, self.buttons):
            if words == name:
                user32.EnableWindow(child, on)

    def focus(self, box=False):
        """Lets the keys go to the text box, or to the window itself."""
        me, there = k32.GetCurrentThreadId(), user32.GetWindowThreadProcessId(self.handle, None)
        user32.AttachThreadInput(me, there, True)
        user32.SetFocus(self.box if box else self.handle)
        user32.AttachThreadInput(me, there, False)

    def close(self):
        user32.PostMessageW(self.handle, 0x0010, 0, 0)
        self.thread.join(3)
