"""Sends mouse and keyboard input to Windows, and looks at which window is in front."""

from __future__ import annotations

import ctypes
import math
import time
from ctypes import wintypes as w

ULONG_PTR = ctypes.c_size_t
TAG = 0x47502B2B  # "GP++" on everything we send, so that it can be told from a real keyboard


class MouseInput(ctypes.Structure):
    _fields_ = [("dx", w.LONG), ("dy", w.LONG), ("data", w.DWORD), ("flags", w.DWORD),
                ("time", w.DWORD), ("extra", ULONG_PTR)]


class KeyInput(ctypes.Structure):
    _fields_ = [("vk", w.WORD), ("scan", w.WORD), ("flags", w.DWORD), ("time", w.DWORD), ("extra", ULONG_PTR)]


class _Monitor(ctypes.Structure):
    _fields_ = [("size", w.DWORD), ("all", w.RECT), ("work", w.RECT), ("flags", w.DWORD)]


class _Either(ctypes.Union):
    _fields_ = [("mouse", MouseInput), ("key", KeyInput)]


class Input(ctypes.Structure):
    _fields_ = [("type", w.DWORD), ("u", _Either)]


assert ctypes.sizeof(Input) == 40, "Windows would refuse this"

user32 = ctypes.WinDLL("user32", use_last_error=True)
k32 = ctypes.WinDLL("kernel32", use_last_error=True)
adv = ctypes.WinDLL("advapi32", use_last_error=True)


def _declare(dll, name, result, *args):
    f = getattr(dll, name)
    f.restype, f.argtypes = result, args
    return f


P = ctypes.c_void_p
SendInput = _declare(user32, "SendInput", w.UINT, w.UINT, P, ctypes.c_int)
GetCursorPos = _declare(user32, "GetCursorPos", w.BOOL, P)
SetCursorPos = _declare(user32, "SetCursorPos", w.BOOL, ctypes.c_int, ctypes.c_int)
GetClientRect = _declare(user32, "GetClientRect", w.BOOL, w.HWND, P)
ClientToScreen = _declare(user32, "ClientToScreen", w.BOOL, w.HWND, P)
GetSystemMetrics = _declare(user32, "GetSystemMetrics", ctypes.c_int, ctypes.c_int)
MapVirtualKey = _declare(user32, "MapVirtualKeyW", w.UINT, w.UINT, w.UINT)
GetForegroundWindow = _declare(user32, "GetForegroundWindow", w.HWND)
GetWindowThreadProcessId = _declare(user32, "GetWindowThreadProcessId", w.DWORD, w.HWND, P)
GetWindowRect = _declare(user32, "GetWindowRect", w.BOOL, w.HWND, P)
MonitorFromWindow = _declare(user32, "MonitorFromWindow", P, w.HWND, w.DWORD)
GetMonitorInfo = _declare(user32, "GetMonitorInfoW", w.BOOL, P, P)
OpenProcess = _declare(k32, "OpenProcess", w.HANDLE, w.DWORD, w.BOOL, w.DWORD)
GetCurrentProcess = _declare(k32, "GetCurrentProcess", w.HANDLE)
CloseHandle = _declare(k32, "CloseHandle", w.BOOL, w.HANDLE)
OpenProcessToken = _declare(adv, "OpenProcessToken", w.BOOL, w.HANDLE, w.DWORD, P)
GetTokenInformation = _declare(adv, "GetTokenInformation", w.BOOL, w.HANDLE, ctypes.c_int, P, w.DWORD, P)
GetSidSubAuthorityCount = _declare(adv, "GetSidSubAuthorityCount", ctypes.POINTER(ctypes.c_ubyte), P)
GetSidSubAuthority = _declare(adv, "GetSidSubAuthority", ctypes.POINTER(w.DWORD), P, w.DWORD)

MOVE, ABSOLUTE, WHOLE_DESK, WHEEL, SIDE_WHEEL = 0x0001, 0x8000, 0x4000, 0x0800, 0x1000
BUTTONS = {"mouse_left": (0x0002, 0x0004), "mouse_right": (0x0008, 0x0010), "mouse_middle": (0x0020, 0x0040)}
EXTENDED, KEY_UP = 0x0001, 0x0002

# name: (virtual key, is it one of the "extended" keys)
KEYS = {
    "enter": (0x0D, False), "esc": (0x1B, False), "backspace": (0x08, False), "tab": (0x09, False),
    "shift": (0xA0, False), "ctrl": (0xA2, False), "alt": (0xA4, False), "win": (0x5B, True),
    "up": (0x26, True), "down": (0x28, True), "left": (0x25, True), "right": (0x27, True),
    "volume_up": (0xAF, True), "volume_down": (0xAE, True), "mute": (0xAD, True),
    "media_next": (0xB0, True), "media_previous": (0xB1, True), "media_play": (0xB3, True),
    "home": (0x24, True), "end": (0x23, True), "f2": (0x71, False), "f5": (0x74, False), "f11": (0x7A, False),
    "plus": (0xBB, False), "comma": (0xBC, False), "minus": (0xBD, False), "period": (0xBE, False), "slash": (0xBF, False), "backtick": (0xC0, False),
} | {c: (ord(c.upper()), False) for c in "abcdefghijklmnopqrstuvwxyz0123456789"}


class _LastInput(ctypes.Structure):
    _fields_ = [("size", w.UINT), ("time", w.DWORD)]


def put_on_top(window, x, y, wide, high):
    """Shows one of our windows above all others without giving it the focus; real pixels."""
    user32.SetWindowPos(w.HWND(window), w.HWND(-1), x, y, wide, high, 0x0010 | 0x0040)


def now_ms():
    """Windows' own clock for input."""
    return k32.GetTickCount() & 0xFFFFFFFF


def last_input():
    """When a key or a mouse, real or ours, was used last."""
    info = _LastInput(ctypes.sizeof(_LastInput))
    user32.GetLastInputInfo(ctypes.byref(info))
    return info.time


def cursor():
    p = w.POINT()
    GetCursorPos(ctypes.byref(p))
    return p.x, p.y


def desk():
    """(left, top, width, height) of all screens together, in real pixels."""
    return tuple(GetSystemMetrics(i) for i in (76, 77, 78, 79))


def client_area(window):
    """(left, top, right, bottom) of the inside of a window, in pixels, or None."""
    r, p = w.RECT(), w.POINT()
    if not (GetClientRect(window, ctypes.byref(r)) and ClientToScreen(window, ctypes.byref(p))) or not r.right:
        return None
    return p.x, p.y, p.x + r.right, p.y + r.bottom


def area_of(window):
    """The inside of a window, and how much larger than usual Windows shows everything there."""
    return client_area(window) or (0, 0, 1, 1), (user32.GetDpiForWindow(w.HWND(window)) or 96) / 96


class Sender:
    """What Control calls to move the real mouse and press real keys."""

    def __init__(self):
        self.at = None        # where we put the mouse, with the fractions Windows does not keep
        self.put = ()         # the last two pixels we put it on
        self.fence = None     # (left, top, right, bottom) in pixels: the mouse stays inside
        self.guard = None     # tests set this: nothing is sent unless it returns True
        self.refused = 0
        self.sent_at = 0      # when we sent something last, by now_ms()

    def _send(self, *inputs):
        if self.guard and not self.guard():
            self.refused += 1
            return False
        block = (Input * len(inputs))(*inputs)
        ok = SendInput(len(inputs), block, ctypes.sizeof(Input)) == len(inputs)
        self.sent_at = now_ms()
        return ok

    def _mouse(self, flags, dx=0, dy=0, data=0):
        return self._send(Input(0, _Either(mouse=MouseInput(dx, dy, data & 0xFFFFFFFF, flags, 0, TAG))))

    def move(self, dx, dy):
        x, y = cursor()
        # Windows may need a moment, so the pixel before the last one is ours as well.
        if self.at and any(abs(px - x) < 2 and abs(py - y) < 2 for px, py in self.put):
            fx, fy = self.at
        else:  # someone else moved it: go on from there
            fx, fy = x + 0.5, y + 0.5
        left, top, wide, high = desk()
        l, t, r, b = self.fence or (left, top, left + wide, top + high)
        fx = min(r - 0.01, max(float(l), fx + dx))
        fy = min(b - 0.01, max(float(t), fy + dy))
        self.at = fx, fy
        px, py = math.floor(fx), math.floor(fy)
        self.put = (*self.put[-1:], (px, py))
        if (px, py) != (x, y):
            self._place(px, py)

    def _place(self, x, y):
        """Windows counts 0..65535 across all screens; the middle of a pixel is safe from rounding."""
        left, top, wide, high = desk()
        return self._mouse(MOVE | ABSOLUTE | WHOLE_DESK, int((x - left + 0.5) * 65536 / wide), int((y - top + 0.5) * 65536 / high))

    def click(self, x, y):
        """Puts the mouse there and clicks. Pages need a moment to notice where it is."""
        if not self._place(x, y):
            return False
        time.sleep(0.03)
        self.button("mouse_left", True)
        time.sleep(0.03)
        self.button("mouse_left", False)
        return True

    def wheel(self, amount, sideways=False):
        self._mouse(SIDE_WHEEL if sideways else WHEEL, data=amount)

    def button(self, name, down):
        if GetSystemMetrics(23) and name != "mouse_middle":  # buttons are swapped for a left hand
            name = "mouse_right" if name == "mouse_left" else "mouse_left"
        self._mouse(BUTTONS[name][0 if down else 1])

    def shortcut(self, keys):
        """ "ctrl shift t", or "volume_up*5" for five times. """
        keys, _, times = keys.partition("*")
        keys = keys.split()
        for _ in range(int(times or 1)):
            for name in keys:
                self.key(name, True)
            for name in reversed(keys):
                self.key(name, False)

    def text(self, words):
        """Types any text, whatever keyboard layout is set. A new line inside it
        is Shift+Enter, so that a chat does not send it halfway."""
        for n, line in enumerate(words.replace("\r", "").split("\n")):
            if n:
                self.shortcut("shift enter")
            units = line.encode("utf-16-le")
            units = [units[i] | units[i + 1] << 8 for i in range(0, len(units), 2)]
            for i in range(0, len(units), 16):  # in small groups; some programs lose letters otherwise
                self._send(*(Input(1, _Either(key=KeyInput(0, unit, 0x0004 | up, 0, TAG)))
                             for unit in units[i:i + 16] for up in (0, KEY_UP)))
                time.sleep(0.006)

    def erase(self, letters):
        for i in range(letters):
            self.shortcut("backspace")
            if i % 8 == 7:
                time.sleep(0.004)

    def key(self, name, down):
        vk, extended = KEYS[name]
        flags = (EXTENDED if extended else 0) | (0 if down else KEY_UP)
        self._send(Input(1, _Either(key=KeyInput(vk, MapVirtualKey(vk, 0), flags, 0, TAG))))


class _Throttling(ctypes.Structure):
    _fields_ = [("version", w.ULONG), ("what", w.ULONG), ("on", w.ULONG)]


def stay_quick():
    """Windows 11 slows down programs whose window is minimized, and while the
    controller drives the PC, GP++'s own window is exactly that."""
    ask = _Throttling(1, 0x1 | 0x4, 0)  # neither a slower processor nor coarser timers
    k32.SetProcessInformation(w.HANDLE(GetCurrentProcess()), 4, ctypes.byref(ask), ctypes.sizeof(ask))


def go_first():
    """For the drive thread: its few microseconds come before programs that keep the PC busy."""
    k32.SetThreadPriority(w.HANDLE(k32.GetCurrentThread()), 2)


# ---------- the window in front ----------
def fullscreen(window):
    """A film or a game fills the whole screen."""
    name = ctypes.create_unicode_buffer(40)
    user32.GetClassNameW(w.HWND(window), name, 40)
    if not window or name.value in ("Progman", "WorkerW"):  # the desktop is not a film
        return False
    info = _Monitor(ctypes.sizeof(_Monitor))
    r = w.RECT()
    if not (GetMonitorInfo(MonitorFromWindow(window, 2), ctypes.byref(info)) and GetWindowRect(window, ctypes.byref(r))):
        return False
    m = info.all
    return r.left <= m.left and r.top <= m.top and r.right >= m.right and r.bottom >= m.bottom


def _trust(process):
    """Windows' integrity level of a process: 0x2000 for normal programs, 0x3000 for admin ones."""
    token = w.HANDLE()
    if not OpenProcessToken(process, 0x0008, ctypes.byref(token)):
        return 0x3000  # it may not even be asked, which says enough
    try:
        size = w.DWORD()
        GetTokenInformation(token, 25, None, 0, ctypes.byref(size))
        block = ctypes.create_string_buffer(max(16, size.value))
        if not GetTokenInformation(token, 25, block, len(block), ctypes.byref(size)):
            return 0x2000
        sid = ctypes.cast(block, ctypes.POINTER(P))[0]
        return GetSidSubAuthority(sid, GetSidSubAuthorityCount(sid)[0] - 1)[0]
    finally:
        CloseHandle(token)


_own = None
_known = {}


def out_of_reach(window):
    """True when Windows does not let us click or type there: the program runs
    as administrator and we do not."""
    global _own
    if _own is None:
        _own = _trust(GetCurrentProcess())
    pid = w.DWORD()
    GetWindowThreadProcessId(window, ctypes.byref(pid))
    if pid.value not in _known:
        process = OpenProcess(0x1000, False, pid.value)
        if not process:
            return ctypes.get_last_error() == 5
        if len(_known) > 500:
            _known.clear()
        _known[pid.value] = _trust(process)
        CloseHandle(process)
    return _known[pid.value] > _own
