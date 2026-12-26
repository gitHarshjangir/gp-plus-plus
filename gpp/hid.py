"""Reads real controllers straight from Windows: XInput for Xbox pads, HID for the rest.

DirectInput is avoided on purpose. It loads the controller maker's vibration
driver into our process, and a common old one (EZFRD64.DLL, used by many cheap
USB gamepads) crashes 64-bit programs. HID also keeps working while another
window is in front, which GP++ needs later.
"""

from __future__ import annotations

import ctypes
import re
import threading
import time
from ctypes import wintypes as w

from .pad import Pad, Raw, motion

INVALID = ctypes.c_void_p(-1).value
GENERIC_READ, SHARE_ALL, OPEN_EXISTING, OVERLAPPED = 0x80000000, 3, 3, 0x40000000
IO_PENDING = 997
HID_OK = 0x00110000


class GUID(ctypes.Structure):
    _fields_ = [("a", w.DWORD), ("b", w.WORD), ("c", w.WORD), ("d", ctypes.c_ubyte * 8)]


class Attributes(ctypes.Structure):
    _fields_ = [("size", w.ULONG), ("vid", w.USHORT), ("pid", w.USHORT), ("version", w.USHORT)]


class Caps(ctypes.Structure):
    _fields_ = [("usage", w.USHORT), ("page", w.USHORT), ("input_len", w.USHORT),
                ("output_len", w.USHORT), ("feature_len", w.USHORT), ("_r", w.USHORT * 17),
                ("links", w.USHORT), ("buttons", w.USHORT), ("values", w.USHORT),
                ("indices", w.USHORT), ("_rest", w.USHORT * 6)]


_COMMON = [("page", w.USHORT), ("report", ctypes.c_ubyte), ("alias", ctypes.c_ubyte),
           ("_bits", w.USHORT), ("link", w.USHORT), ("link_usage", w.USHORT),
           ("link_page", w.USHORT), ("is_range", ctypes.c_ubyte), ("_sr", ctypes.c_ubyte),
           ("_dr", ctypes.c_ubyte), ("absolute", ctypes.c_ubyte)]
_RANGE = [("usage", w.USHORT), ("usage_max", w.USHORT), ("_s", w.USHORT * 4),
          ("index", w.USHORT), ("index_max", w.USHORT)]


class ButtonCaps(ctypes.Structure):
    _fields_ = _COMMON + [("count", w.USHORT), ("_r2", w.USHORT), ("_r", w.ULONG * 9)] + _RANGE


class ValueCaps(ctypes.Structure):
    _fields_ = _COMMON + [("has_null", ctypes.c_ubyte), ("_r1", ctypes.c_ubyte), ("bits", w.USHORT),
                          ("count", w.USHORT), ("_r2", w.USHORT * 5), ("_ux", w.ULONG), ("_u", w.ULONG),
                          ("low", w.LONG), ("high", w.LONG), ("_pl", w.LONG), ("_ph", w.LONG)] + _RANGE


class Data(ctypes.Structure):
    _fields_ = [("index", w.USHORT), ("_r", w.USHORT), ("value", w.ULONG)]


class Overlap(ctypes.Structure):
    _fields_ = [("a", ctypes.c_void_p), ("b", ctypes.c_void_p), ("offset", ctypes.c_ulonglong),
                ("event", w.HANDLE)]


class XState(ctypes.Structure):
    _fields_ = [("packet", w.DWORD), ("buttons", w.WORD), ("lt", ctypes.c_ubyte), ("rt", ctypes.c_ubyte),
                ("lx", w.SHORT), ("ly", w.SHORT), ("rx", w.SHORT), ("ry", w.SHORT)]


assert ctypes.sizeof(ButtonCaps) == ctypes.sizeof(ValueCaps) == 72 and ctypes.sizeof(Caps) == 64

k32 = ctypes.WinDLL("kernel32", use_last_error=True)
hid = ctypes.WinDLL("hid")
cfg = ctypes.WinDLL("cfgmgr32")
P, U = ctypes.c_void_p, ctypes.c_ulong


def _declare(dll, name, result, *args):
    f = getattr(dll, name)
    f.restype, f.argtypes = result, args
    return f


CreateFile = _declare(k32, "CreateFileW", P, w.LPCWSTR, U, U, P, U, U, P)
CloseHandle = _declare(k32, "CloseHandle", w.BOOL, P)
CreateEvent = _declare(k32, "CreateEventW", P, P, w.BOOL, w.BOOL, w.LPCWSTR)
ReadFile = _declare(k32, "ReadFile", w.BOOL, P, P, U, P, P)
Wait = _declare(k32, "WaitForSingleObject", U, P, U)
Overlapped = _declare(k32, "GetOverlappedResult", w.BOOL, P, P, P, w.BOOL)
CancelIo = _declare(k32, "CancelIoEx", w.BOOL, P, P)
GetGuid = _declare(hid, "HidD_GetHidGuid", None, P)
GetAttributes = _declare(hid, "HidD_GetAttributes", ctypes.c_ubyte, P, P)
GetProduct = _declare(hid, "HidD_GetProductString", ctypes.c_ubyte, P, P, U)
GetPrepared = _declare(hid, "HidD_GetPreparsedData", ctypes.c_ubyte, P, P)
FreePrepared = _declare(hid, "HidD_FreePreparsedData", ctypes.c_ubyte, P)
GetCaps = _declare(hid, "HidP_GetCaps", ctypes.c_long, P, P)
GetButtonCaps = _declare(hid, "HidP_GetButtonCaps", ctypes.c_long, ctypes.c_int, P, P, P)
GetValueCaps = _declare(hid, "HidP_GetValueCaps", ctypes.c_long, ctypes.c_int, P, P, P)
GetData = _declare(hid, "HidP_GetData", ctypes.c_long, ctypes.c_int, P, P, P, P, U)
ListSize = _declare(cfg, "CM_Get_Device_Interface_List_SizeW", U, P, P, w.LPCWSTR, U)
ListAll = _declare(cfg, "CM_Get_Device_Interface_ListW", U, P, w.LPCWSTR, P, U, U)

# Which stick direction an axis is, going by the name the controller gives it.
ROLES = {(1, 0x30): "ls_x", (1, 0x31): "ls_y", (1, 0x32): "rs_x", (1, 0x33): "rs_x",
         (1, 0x34): "rs_y", (1, 0x35): "rs_y"}
COMPASS = [(0, 1), (1, 1), (1, 0), (1, -1), (0, -1), (-1, -1), (-1, 0), (-1, 1)]


def hid_paths():
    """Every HID device that is connected right now."""
    guid, size = GUID(), U()
    GetGuid(ctypes.byref(guid))
    for _ in range(3):  # the list can grow between asking its size and reading it
        if ListSize(ctypes.byref(size), ctypes.byref(guid), None, 0) or not size.value:
            return []
        text = ctypes.create_unicode_buffer(size.value)
        if ListAll(ctypes.byref(guid), None, text, size.value, 0) == 0:
            return [p for p in text[:].split("\0") if p]
    return []


def scale(raw, low, high, bits):
    """A reading as -1..1. Some devices declare their maximum as a negative number."""
    if high <= low:
        low, high = 0, (1 << bits) - 1
    if low < 0 and raw >= 1 << (bits - 1):
        raw -= 1 << bits
    return max(-1.0, min(1.0, 2 * (raw - low) / (high - low) - 1))


def compass(raw, low, high):
    """A hat reading as (x, y). Anything outside its range means nothing is pressed."""
    step, count = raw - low, high - low + 1
    if not 0 <= step < count or count not in (4, 8):
        return (0, 0)
    return COMPASS[step * (8 // count)]


class Layout:
    """What the controller says about its own buttons, axes and hats."""

    def __init__(self, prepared):
        self.prepared = prepared
        self.caps = Caps()
        if GetCaps(prepared, ctypes.byref(self.caps)) != HID_OK:
            raise OSError("this HID device cannot be described")
        self.buttons, self.values = [], []
        for call, kind, count in ((GetButtonCaps, ButtonCaps, self.caps.buttons),
                                  (GetValueCaps, ValueCaps, self.caps.values)):
            if not count:
                continue
            found, n = (kind * count)(), w.USHORT(count)
            if call(0, found, ctypes.byref(n), prepared) != HID_OK:
                continue
            for c in found[:n.value]:
                last = c.index_max if c.is_range else c.index
                for i in range(c.index, last + 1):
                    usage = c.usage + i - c.index
                    if kind is ButtonCaps:
                        if c.page == 9:
                            self.buttons.append((usage, i, c.report))
                    elif c.count == 1 and c.absolute:
                        axis = c.page == 1 and 0x30 <= usage <= 0x38 or c.page == 2 and usage in (0xC4, 0xC5)
                        if axis or c.page == 1 and usage == 0x39:
                            self.values.append((c.page, usage, i, c.report, c.low, c.high, c.bits))
        self.buttons.sort()
        self.axes = sorted((v for v in self.values if v[1] != 0x39), key=lambda v: v[:3])
        self.hats = [v for v in self.values if v[1] == 0x39]
        self.roles = tuple(ROLES.get(v[:2], "") for v in self.axes)

    @property
    def is_controller(self):
        return self.caps.page == 1 and self.caps.usage in (4, 5) and bool(self.buttons or self.axes)

    def parse(self, report, before):
        """Turns one report into a Raw. Parts sent in other reports keep their value."""
        n = U(self.caps.indices)
        items = (Data * max(1, n.value))()
        status = GetData(0, items, ctypes.byref(n), self.prepared, report, len(report))
        if status != HID_OK:
            return before
        got = {d.index: d.value for d in items[:n.value]}
        id_ = report.raw[0]
        buttons = tuple(i in got if r == id_ else old
                        for (_, i, r), old in zip(self.buttons, before.buttons))
        axes = tuple(scale(got[i], lo, hi, bits) if i in got else old
                     for (_, _, i, _, lo, hi, bits), old in zip(self.axes, before.axes))
        hats = tuple(compass(got[i], lo, hi) if i in got else ((0, 0) if r == id_ else old)
                     for (_, _, i, r, lo, hi, _), old in zip(self.hats, before.hats))
        return Raw(buttons, axes, hats, roles=self.roles)

    def empty(self):
        return Raw((False,) * len(self.buttons), (0.0,) * len(self.axes), ((0, 0),) * len(self.hats),
                   roles=self.roles, seen=False)


class HidPad:
    """One connected controller, read on its own thread."""

    def __init__(self, path):
        self.alive, self.prepared = False, None
        self.handle = CreateFile(path, GENERIC_READ, SHARE_ALL, None, OPEN_EXISTING, OVERLAPPED, None)
        if self.handle == INVALID:
            raise OSError("cannot open")
        try:
            prepared = P()
            if not GetPrepared(self.handle, ctypes.byref(prepared)):
                raise OSError("no description")
            self.prepared = prepared
            self.layout = Layout(prepared)
            if not self.layout.is_controller:
                raise OSError("not a game controller")
            about = Attributes(ctypes.sizeof(Attributes))
            GetAttributes(self.handle, ctypes.byref(about))
            text = ctypes.create_unicode_buffer(127)
            GetProduct(self.handle, text, ctypes.sizeof(text))
            self.name = re.sub(r"\s+", " ", text.value).strip() or "Controller"
            self.guid = f"hid-{about.vid:04x}-{about.pid:04x}"
            self.about = f"{len(self.layout.buttons)} buttons, {len(self.layout.axes)} axes, " \
                         f"{len(self.layout.hats)} hats, axes are {self.layout.roles}"
        except OSError:
            self._free()
            raise
        self.raw = self.layout.empty()
        # What happened since the last read(), separately for the window and for the drive thread.
        self.news = {who: (set(), set(), set()) for who in ("app", "drive")}
        self.lock = threading.Lock()
        self.alive = True
        self.thread = threading.Thread(target=self._run, daemon=True)
        self.thread.start()

    def _free(self):
        if self.prepared:
            FreePrepared(self.prepared)
        CloseHandle(self.handle)

    def _run(self):
        report = ctypes.create_string_buffer(self.layout.caps.input_len)
        over, got = Overlap(), U()
        over.event = CreateEvent(None, True, False, None)
        while self.alive:
            if not ReadFile(self.handle, report, len(report), None, ctypes.byref(over)) \
                    and ctypes.get_last_error() != IO_PENDING:
                break  # unplugged
            while self.alive and Wait(over.event, 200) != 0:
                pass
            if not self.alive:
                CancelIo(self.handle, ctypes.byref(over))
                Overlapped(self.handle, ctypes.byref(over), ctypes.byref(got), True)
                break
            if not Overlapped(self.handle, ctypes.byref(over), ctypes.byref(got), False):
                break
            new = self.layout.parse(report, self.raw)
            soft, hard = motion(self.raw.axes, new.axes) if self.raw.seen else (set(), set())
            on = {i for i, down in enumerate(new.buttons) if down}
            with self.lock:
                for news in self.news.values():
                    for known, more in zip(news, (on, soft, hard)):
                        known |= more
                self.raw = new
        self.alive = False
        CloseHandle(over.event)
        self._free()

    def read(self, who="app"):
        """The latest state; a tap shorter than one frame still shows up once."""
        with self.lock:
            raw, (taps, soft, hard) = self.raw, self.news[who]
            self.news[who] = (set(), set(), set())
        return Raw(tuple(on or i in taps for i, on in enumerate(raw.buttons)), raw.axes, raw.hats,
                   frozenset(soft), frozenset(hard), raw.roles, raw.seen)

    def close(self):
        self.alive = False
        self.thread.join(1)


XBUTTONS = [0x1000, 0x2000, 0x4000, 0x8000, 0x0100, 0x0200, 0x0020, 0x0010, 0x0040, 0x0080]


def xinput_raw(s):
    b = s.buttons
    hat = (bool(b & 8) - bool(b & 4), bool(b & 1) - bool(b & 2))
    sticks = (s.lx, -s.ly, s.rx, -s.ry)
    return Raw(tuple(bool(b & m) for m in XBUTTONS),
               tuple(max(-1.0, min(1.0, v / 32767)) for v in sticks) + (s.lt / 255, s.rt / 255), (hat,),
               soft=frozenset(range(6)), roles=("ls_x", "ls_y", "rs_x", "rs_y", "", ""))


class PadHub:
    """All connected controllers."""

    def __init__(self):
        try:
            self.xinput = _declare(ctypes.WinDLL("xinput1_4"), "XInputGetState", U, U, P)
        except OSError:
            self.xinput = None
        self.xslots = ()
        self.pads, self.ignored = {}, set()
        self.ids = 10  # 0..3 are the XInput slots
        self.running, self.lock = True, threading.Lock()
        self.scan()
        self.thread = threading.Thread(target=self._watch, daemon=True)
        self.thread.start()

    def _watch(self):
        while self.running:
            time.sleep(0.5)
            if self.running:
                self.scan()

    def scan(self):
        if self.xinput:  # asking about empty slots is slow, so only this thread does it
            state = XState()
            self.xslots = tuple(i for i in range(4) if self.xinput(i, ctypes.byref(state)) == 0)
        paths = set(hid_paths())
        with self.lock:
            for path, (_, pad) in list(self.pads.items()):
                if not pad.alive or path not in paths:
                    pad.alive = False
                    del self.pads[path]
            self.ignored &= paths
            new = paths - self.ignored - set(self.pads)
        for path in new:
            if "ig_" in path.lower():  # the HID twin of an XInput pad
                self.ignored.add(path)
                continue
            try:
                pad = HidPad(path)
            except OSError:
                self.ignored.add(path)
                continue
            with self.lock:
                self.ids += 1
                self.pads[path] = (self.ids, pad)

    def poll(self):
        found = []
        for i in self.xslots:
            state = XState()
            if self.xinput(i, ctypes.byref(state)) == 0:
                found.append(Pad(i, "Xbox controller", "xinput", xinput_raw(state), "XInput"))
        with self.lock:
            found += [Pad(id_, p.name, p.guid, p.read(), p.about) for id_, p in self.pads.values() if p.alive]
        return found

    def look(self, guid, id_):
        """For the drive thread: the state of one controller, or None. After it
        was plugged in again it has another id, but it is still the one."""
        if guid == "xinput":
            state = XState()
            for i in sorted(self.xslots, key=lambda i: i != id_):
                if self.xinput(i, ctypes.byref(state)) == 0:
                    return xinput_raw(state)
            return None
        with self.lock:
            pads = [(i != id_, i, p) for i, p in self.pads.values() if p.alive and p.guid == guid]
        return min(pads, key=lambda found: found[:2])[2].read("drive") if pads else None

    def close(self):
        self.running = False
        with self.lock:
            pads, self.pads = list(self.pads.values()), {}
        for _, pad in pads:
            pad.close()
