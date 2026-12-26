"""The programs of this PC: which there are, starting them, and finding their windows."""

from __future__ import annotations

import ctypes
import os
import re
import webbrowser
from ctypes import wintypes as w
from typing import NamedTuple

from .send import CloseHandle, GetForegroundWindow, GetWindowThreadProcessId, OpenProcess, user32
from .touch import GUID, _method, ole32

P = ctypes.c_void_p
shell32 = ctypes.WinDLL("shell32")
dwmapi = ctypes.WinDLL("dwmapi")
k32 = ctypes.WinDLL("kernel32")


class Program(NamedTuple):
    name: str
    id: str        # what Windows calls it, in shell:AppsFolder
    target: str    # its .exe, if it has one


class _Key(ctypes.Structure):
    _fields_ = [("group", GUID), ("number", w.DWORD)]


class _Value(ctypes.Structure):
    _fields_ = [("kind", w.WORD), ("a", w.WORD), ("b", w.WORD), ("c", w.WORD), ("text", P), ("more", P)]


def _key(group, number):
    key = _Key()
    key.group, key.number = GUID(group), number
    return key


def _release(thing):
    if thing:
        table = ctypes.cast(ctypes.cast(thing, ctypes.POINTER(P))[0], ctypes.POINTER(P))
        ctypes.WINFUNCTYPE(w.ULONG, P)(table[2])(thing)


def _string(thing, method, kind, arg):
    """Calls a COM function that takes one argument and hands back a text."""
    out = P()
    try:
        _method(thing, method, kind, P)(thing, arg, ctypes.byref(out))
    except OSError:
        return ""
    words = ctypes.wstring_at(out) if out else ""
    ole32.CoTaskMemFree(out)
    return words


ole32.CoTaskMemFree.argtypes, ole32.CoTaskMemFree.restype = (P,), None
# Things in the start menu that nobody wants to open by voice.
JUNK = re.compile(r"uninstall|readme|read me|release notes|website|documentation|\bhelp\b|manual|licen[cs]e|"
                  r"what's new|changelog|sample|module docs", re.I)


def installed():
    """Every program of the start menu. Takes up to a second; for a thread of its own."""
    ole32.CoInitializeEx.restype = ctypes.c_long
    ctypes.WinDLL("ole32").CoInitializeEx(None, 2)
    folder, items, found = P(), P(), {}
    make = shell32.SHCreateItemFromParsingName
    make.argtypes, make.restype = (w.LPCWSTR, P, P, P), ctypes.HRESULT
    link = _key("{B9B4B3FC-2B51-4A42-B5D8-324146AFCF25}", 2)
    try:
        make("shell:AppsFolder", None, ctypes.byref(GUID("{43826D1E-E718-42EE-BC55-A1E261C37BFE}")), ctypes.byref(folder))
        _method(folder, 3, P, P, P, P)(folder, None, ctypes.byref(GUID("{94F60519-2850-4924-AA5A-D15E84868039}")),
                                       ctypes.byref(GUID("{70629033-E363-4A28-A567-0DB78006E6D7}")), ctypes.byref(items))
        while True:
            item, n = P(), w.ULONG()
            _method(items, 3, w.ULONG, P, P)(items, 1, ctypes.byref(item), ctypes.byref(n))
            if not n.value:
                break
            name, id_ = _string(item, 5, w.DWORD, 0), _string(item, 5, w.DWORD, 0x80018001)
            more, target = P(), ""
            try:
                _method(item, 0, P, P)(item, ctypes.byref(GUID("{7E9FB0D3-919F-4307-AB2E-9B1860310C93}")), ctypes.byref(more))
                target = _string(more, 17, P, ctypes.byref(link))
            except OSError:
                pass
            _release(more)
            _release(item)
            if name and id_ and not JUNK.search(name) and not re.match(r"https?:", target or id_) \
                    and not (target and target.lower().endswith((".url", ".txt", ".chm", ".html", ".htm", ".pdf", ".rtf"))):
                found.setdefault(name.lower(), Program(name, id_, target))
    finally:
        _release(items)
        _release(folder)
    return sorted(found.values(), key=lambda p: p.name.lower())


# ---------- windows ----------
class Window(NamedTuple):
    handle: int
    title: str
    path: str      # the .exe it belongs to
    id: str        # Windows' name for the program, if it says so
    kind: str = "" # Windows' name for windows of this sort


def process_of(window):
    """(its .exe, Windows' name for it if it came from the store)"""
    pid = w.DWORD()
    GetWindowThreadProcessId(window, ctypes.byref(pid))
    process = OpenProcess(0x1000, False, pid.value)
    if not process:
        return "", ""
    path, n = ctypes.create_unicode_buffer(600), w.DWORD(600)
    k32.QueryFullProcessImageNameW(w.HANDLE(process), 0, path, ctypes.byref(n))
    id_, n = ctypes.create_unicode_buffer(200), w.UINT(200)
    if k32.GetApplicationUserModelId(w.HANDLE(process), ctypes.byref(n), id_):
        id_.value = ""
    CloseHandle(process)
    return path.value, id_.value


def id_of(window):
    store, value = P(), _Value()
    get = shell32.SHGetPropertyStoreForWindow
    get.argtypes, get.restype = (w.HWND, P, P), ctypes.HRESULT
    try:
        get(window, ctypes.byref(GUID("{886D8EEB-8CF2-4446-8D02-CDBA1DBDCF99}")), ctypes.byref(store))
        key = _key("{9F4C2855-9F79-4B39-A8D0-E1D42DE1D5F3}", 5)
        _method(store, 5, P, P)(store, ctypes.byref(key), ctypes.byref(value))
        words = ctypes.wstring_at(value.text) if value.kind == 31 and value.text else ""
        ole32.PropVariantClear(ctypes.byref(value))
        return words
    except OSError:
        return ""
    finally:
        _release(store)


def title_of(window):
    words = ctypes.create_unicode_buffer(300)
    user32.GetWindowTextW(w.HWND(window), words, 300)
    return words.value


def kind_of(window):
    words = ctypes.create_unicode_buffer(60)
    user32.GetClassNameW(w.HWND(window), words, 60)
    return words.value


def look_at(window):
    path, id_ = process_of(window)
    return Window(window, title_of(window), path, id_of(window) or id_, kind_of(window))


def windows():
    """The windows a person sees in the taskbar, the front one first."""
    found = []

    @ctypes.WINFUNCTYPE(w.BOOL, w.HWND, w.LPARAM)
    def each(window, _):
        if user32.IsWindowVisible(w.HWND(window)) and not user32.GetWindow(w.HWND(window), 4) \
                and not user32.GetWindowLongW(w.HWND(window), -20) & 0x80:
            hidden = w.DWORD()
            dwmapi.DwmGetWindowAttribute(w.HWND(window), 14, ctypes.byref(hidden), 4)
            if title_of(window) and not hidden.value:
                found.append(look_at(window))
        return True
    user32.EnumWindows(each, 0)
    return found


def belongs(window, program):
    if program.id == "Microsoft.Windows.Explorer":
        return window.kind == "CabinetWClass"
    if window.id.lower() == program.id.lower():
        return True
    # A web app such as YouTube runs in chrome.exe as well, but says that it is another program.
    other = "_crx_" in window.id or "!" in window.id
    return not other and program.target.lower().endswith(".exe") and window.path.lower() == program.target.lower()


def window_of(program):
    """The program's front window, or None."""
    return next((one for one in windows() if belongs(one, program)), None)


def bring(window):
    """Puts a window in front. Windows allows that only to the program that was
    used last; a key that does nothing counts as using us."""
    if user32.IsIconic(w.HWND(window)):
        user32.ShowWindow(w.HWND(window), 9)
    user32.keybd_event(0xE8, 0, 0, 0)
    user32.keybd_event(0xE8, 0, 2, 0)
    user32.SetForegroundWindow(w.HWND(window))
    return GetForegroundWindow() == window


def start(program):
    """Opens a program, or brings its window back if it is open already."""
    window = window_of(program)
    if window:
        bring(window.handle)
        return "back"
    os.startfile(rf"shell:AppsFolder\{program.id}")
    return "new"


def close(window):
    """The same as a click on its X, so a program can still ask about unsaved work."""
    user32.PostMessageW(w.HWND(window), 0x0010, 0, 0)


def visit(address):
    webbrowser.open(address)
