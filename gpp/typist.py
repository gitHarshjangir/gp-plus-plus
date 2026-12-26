"""Writes into other programs, and can still correct what it wrote last."""

from __future__ import annotations

import queue
import threading
import time

from .commands import alike, sound

KEEP = 120.0    # seconds after which a text is not touched any more


def words_of(text):
    return [key for key in (sound(word) for word in text.split()) if key]


def trust(better, quick):
    """Is the careful listener's text good enough to replace the quick one's?"""
    if not better or words_of(better) == words_of(quick):
        return False
    same, long, short = alike(better, quick), len(better.split()), len(quick.split())
    if not quick:
        return long >= 2
    if min(long, short) <= 2:  # very short sounds are not its strength
        return same > 0.85
    return same > 0.4 and 0.5 < long / short < 2.0


def change(old, new):
    """(how many letters to delete at the end, what to write then). Capitals alone are left as they are."""
    same = 0
    for a, b in zip(old, new):
        if a.lower() != b.lower():
            break
        same += 1
    return len(old) - same, new[same:]


class Typist:
    def __init__(self, sender, front, can_write, disturbed, told):
        """front() is the window in front; disturbed(since) says whether anything
        else was typed or clicked; told(what, words): done, noplace or removed."""
        self.sender, self.front, self.can_write = sender, front, can_write
        self.disturbed, self.told = disturbed, told
        self.window, self.at = 0, 0.0
        self.parts = []          # [key, text] that stand one after the other before the cursor
        self.jobs = queue.Queue()
        threading.Thread(target=self._work, name="typist", daemon=True).start()

    def write(self, parts, window):
        """parts: [(key, text)], where key is what better() will call it by."""
        self.jobs.put((self._write, parts, window))

    def better(self, key, text):
        self.jobs.put((self._better, key, text))

    def take_back(self, otherwise):
        """Deletes what was written last; calls otherwise() when that is not possible."""
        self.jobs.put((self._take_back, otherwise))

    def _work(self):
        while True:
            job, *args = self.jobs.get()
            job(*args)

    # ---------- on its own thread ----------
    def _still(self):
        """Nothing else has happened there since."""
        return self.parts and self.window == self.front() and time.perf_counter() - self.at < KEEP \
            and not self.disturbed(self.at)

    def _write(self, parts, window):
        text = " ".join(t for _, t in parts if t)
        if not self.can_write():
            self.told("noplace", text)
            return
        if not self._still() or self.window != window:
            self.window, self.parts = window, []
        new = [[key, t + " "] for key, t in parts if t]  # so that the next sentence can follow
        self.sender.text("".join(t for _, t in new))
        self.parts += new
        self.at = time.perf_counter()
        self.told("done", text)

    def _better(self, key, text):
        part = next((p for p in self.parts if p[0] == key), None)
        if part is None or not self._still():
            return
        old = "".join(t for _, t in self.parts)
        part[1] = text + " "
        delete, put = change(old, "".join(t for _, t in self.parts))
        self.sender.erase(delete)
        self.sender.text(put)
        self.at = time.perf_counter()
        self.told("done", text)

    def _take_back(self, otherwise):
        if not self._still():
            otherwise()
            return
        session = self.parts[-1][0][0]
        last = [p for p in self.parts if p[0][0] == session]
        self.parts = [p for p in self.parts if p[0][0] != session]
        self.sender.erase(sum(len(t) for _, t in last))
        self.at = time.perf_counter()
        self.told("removed", "")
