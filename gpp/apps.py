"""Which program is in front, and what GP++ does differently there.

Each program has a file in assets/apps, which only says what differs; programs
without one get any.json. The words for all of it are in the file of the language."""

from __future__ import annotations

import ctypes
import json
import re
import threading
from pathlib import Path
from typing import NamedTuple

from .commands import SITES
from .pad import save_json
from .programs import belongs, look_at

FOLDER = Path(__file__).resolve().parent / "assets" / "apps"
ALIASES = {"google search": "Google"}  # what a title says instead of the website's name
# Windows shows these while it goes from one program to another; they are not in front themselves.
PASSING = {"XamlExplorerHostIslandWindow", "MultitaskingViewFrame", "TaskSwitcherWnd", "ForegroundStaging"}

# Entries of the round menu that open something else, and the pictures of all of them
# (letters of the font Segoe MDL2 Assets, which is part of Windows).
PANELS = {"prompts", "pc", "all"}
ICONS = {
    "chat.new": "\ue710", "chat.model": "\ue964", "chat.effort": "\ue9e9", "chat.search": "\ue721", "chat.diff": "\ue943",
    "chat.terminal": "\ue756", "claude.schedule": "\ue787", "claude.library": "\ue8f1", "claude.call": "\ue717",
    "antigravity.proceed": "\ue73e", "video.full": "\ue740", "video.next": "\ue893", "video.faster": "\uec4a",
    "video.slower": "\uec48", "video.find": "\ue721", "video.captions": "\ue7f0", "folder.new": "\ue8f4",
    "folder.rename": "\ue8ac", "folder.up": "\ue74a", "tab.new": "\ue710", "tab.close": "\ue711", "page.find": "\ue721",
    "page.refresh": "\ue72c", "page.back": "\ue72b", "text.save": "\ue74e", "text.undo": "\ue7a7", "window.close": "\ue711",
    "window.big": "\ue922", "window.small": "\ue921", "window.left": "\ue90c", "window.right": "\ue90d",
    "window.desktop": "\ue7f4", "pc.start": "\ue80f", "pc.screenshot": "\ue722", "pc.lock": "\ue72e",
    "prompts": "\ue8bd", "pc": "\ue977", "all": "\ue71d", "own": "\ue718",
}


class Profile(NamedTuple):
    id: str            # the name of its file
    name: str = ""
    ids: tuple = ()    # how to know it: Windows' names for the program, its .exe, the sort of its
    exe: tuple = ()    # windows, and for a website the name in the title of the browser
    kinds: tuple = ()
    sites: tuple = ()
    keys: dict = {}    # its own shortcuts: id of a command -> keys
    menu: tuple = ()   # the eight entries of its round menu, clockwise from the top
    press: dict = {}   # those that press one of its buttons: id -> names the button can have
    approve: tuple = ((), ())  # names of the buttons with which it asks for permission: for just this once, and for no
    enter: str = ""    # what the Enter button does there outside of text boxes: id of a command


class Here(NamedTuple):
    """What is in front."""

    window: int
    name: str
    profile: Profile

    @property
    def key(self):
        """What the person adds is kept under this name."""
        return self.name if self.profile.id in ("any", "browser") else self.profile.id


class Profiles(dict):
    """id -> Profile, for all files."""

    def __init__(self, folder=FOLDER):
        super().__init__()
        for file in sorted(Path(folder).glob("*.json")):
            data = json.loads(file.read_text(encoding="utf-8"))
            data.pop("from", None)  # only a note: who says so
            self[file.stem] = Profile(file.stem, **{k: tuple(v) if isinstance(v, list) else v for k, v in data.items()})
        for id_, profile in self.items():
            if not profile.menu:
                self[id_] = profile._replace(menu=self["any"].menu)
        self.sites = {name.lower(): name for name in [*SITES, *(s for p in self.values() for s in p.sites)]} | ALIASES


def site_of(title, known):
    """The website a browser shows: "(3) Lo-fi beats - YouTube - Google Chrome" is YouTube.
    known: its name in small letters -> its name."""
    for part in reversed(re.split(r"\s+[-–—|·]\s+", title.replace("\u200b", ""))):
        part = re.sub(r"^\(\d+\+?\)\s*| and \d+ more pages?$", "", part)
        if part.strip().lower() in known:
            return known[part.strip().lower()]
    return ""


def recognise(window, programs, profiles):
    """window: a programs.Window. programs: those of the start menu, for their names."""
    exe = Path(window.path)
    profile = next((p for p in profiles.values() if window.id and window.id in p.ids
                    or exe.name.lower() in p.exe and (not p.kinds or window.kind in p.kinds)), profiles["any"])
    name = profile.name or next((p.name for p in programs if belongs(window, p)), exe.stem)
    if profile.id == "browser" and (site := site_of(window.title, profiles.sites)):
        name, profile = site, next((p for p in profiles.values() if site in p.sites), profile)
    return Here(window.handle, name, profile)


class Own:
    """What the person has added, for each program: buttons of it in the round menu, and
    buttons that only have a picture, with the name the person gave them. A button is
    kept as eyes.mark_of says, together with that name."""

    def __init__(self, folder):
        self.path = Path(folder) / "apps.json"
        self.apps = {}
        try:
            for key, app in json.loads(self.path.read_text(encoding="utf-8")).items():
                self.apps[key] = {"menu": {int(slot): mark for slot, mark in app["menu"].items() if slot in "01234567" and _sound(mark)},
                                  "shown": [mark for mark in app["shown"] if _sound(mark)]}
        except (OSError, ValueError, AttributeError, KeyError, TypeError):
            pass

    def _of(self, key):
        return self.apps.get(key) or {"menu": {}, "shown": []}

    def pins(self, key):
        """{place in the round menu: button}"""
        return self._of(key)["menu"]

    def shown(self, key):
        return self._of(key)["shown"]

    def pin(self, key, slot, mark):
        menu = {s: m for s, m in self.pins(key).items() if m != mark} | {slot: mark}
        self._save(key, menu, self.shown(key))

    def unpin(self, key, slot):
        self._save(key, {s: m for s, m in self.pins(key).items() if s != slot}, self.shown(key))

    def show(self, key, mark):
        self._save(key, self.pins(key), [m for m in self.shown(key) if m["name"] != mark["name"]] + [mark])

    def _save(self, key, menu, shown):
        self.apps[key] = {"menu": menu, "shown": shown}
        try:
            save_json(self.path, self.apps)
        except OSError:  # it still counts until GP++ is closed
            pass


def _sound(mark):
    """Does this really describe a button? The file may have been changed by hand."""
    return isinstance(mark, dict) and all(isinstance(mark.get(k), str) for k in ("name", "called", "sort")) and type(mark.get("kind")) is int \
        and isinstance(place := mark.get("place"), list) and len(place) == 4 \
        and all(isinstance(place[i], str) and isinstance(place[i + 1], (int, float)) for i in (0, 2))


class Watcher:
    """Looks all the time which program is in front, on a thread of its own."""

    def __init__(self, front, look=look_at, tell=print, every=0.12):
        """front() is the window in front, look(window) says what it is;
        tell("here", Here) is called from the thread when that has changed."""
        self.front, self.look, self.tell, self.every = front, look, tell, every
        self.profiles = Profiles()
        self.programs = []        # filled in when they are known
        self.stopping = threading.Event()
        self.thread = None

    def start(self):
        self.thread = threading.Thread(target=self._run, name="front", daemon=True)
        self.thread.start()

    def stop(self):
        self.stopping.set()

    def now(self, window):
        """For those who cannot wait for the next look."""
        return recognise(self.look(window), self.programs, self.profiles)

    def _next(self, last):
        window = self.front()
        if not window:  # as between two windows, for a moment
            return last
        seen = self.look(window)
        return last if seen.kind in PASSING else recognise(seen, self.programs, self.profiles)

    def _run(self):
        ctypes.WinDLL("ole32").CoInitializeEx(None, 0)
        last = None
        while not self.stopping.wait(self.every):
            try:
                here = self._next(last)
            except Exception:  # most likely it has just been closed; this thread has to go on in any case
                continue
            if here != last:
                last = here
                self.tell("here", here)
