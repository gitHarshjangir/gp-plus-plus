"""Spoken commands: which there are, which one was meant, and what it does.

Their words are in assets/languages, so another language needs a file and no code.
They are shown in the language the person chose, and understood in every one, as
people mix them. What the person adds or switches off is kept in commands.json next
to the other settings.
"""

from __future__ import annotations

import json
import re
from difflib import SequenceMatcher
from functools import lru_cache
from pathlib import Path
from typing import NamedTuple
from urllib.parse import quote_plus

from . import text as T
from .pad import save_json

# id: a shortcut for the program in front, or something that needs more than keys
KEYS = {
    "tab.new": "ctrl t", "tab.close": "ctrl w", "tab.again": "ctrl shift t", "tab.next": "ctrl tab",
    "tab.previous": "ctrl shift tab", "page.refresh": "f5", "page.back": "alt left", "page.forward": "alt right",
    "page.top": "ctrl home", "page.bottom": "ctrl end", "page.find": "ctrl f", "page.bigger": "ctrl plus",
    "page.smaller": "ctrl minus", "page.normal": "ctrl 0", "page.full": "f11",
    "window.left": "win left", "window.right": "win right", "window.last": "alt tab", "window.all": "win tab",
    "window.desktop": "win d", "window.new": "ctrl n",
    "text.copy": "ctrl c", "text.paste": "ctrl v", "text.cut": "ctrl x", "text.undo": "ctrl z", "text.redo": "ctrl y",
    "text.all": "ctrl a", "text.save": "ctrl s", "text.line": "shift enter", "text.history": "win v",
    "volume.up": "volume_up*5", "volume.down": "volume_down*5", "volume.mute": "mute",
    "media.play": "media_play", "media.next": "media_next", "media.previous": "media_previous",
    "pc.screenshot": "win shift s", "pc.start": "win",
}
OWN = {"window.close", "window.small", "window.big", "pc.lock", "gpp.keyboard", "gpp.hints", "gpp.show"}

SITES = {name: "https://" + address for name, address in {
    "YouTube": "www.youtube.com", "Google": "www.google.com", "Gmail": "mail.google.com", "ChatGPT": "chatgpt.com",
    "Claude": "claude.ai", "Gemini": "gemini.google.com", "GitHub": "github.com", "WhatsApp": "web.whatsapp.com",
    "Instagram": "www.instagram.com", "Facebook": "www.facebook.com", "LinkedIn": "www.linkedin.com",
    "Twitter": "x.com", "Reddit": "www.reddit.com", "Wikipedia": "www.wikipedia.org", "Google Drive": "drive.google.com",
    "Google Docs": "docs.google.com", "Google Sheets": "sheets.google.com", "Google Maps": "maps.google.com",
    "Google Translate": "translate.google.com", "Google Colab": "colab.research.google.com", "Amazon": "www.amazon.in",
    "Flipkart": "www.flipkart.com", "Netflix": "www.netflix.com", "Hotstar": "www.hotstar.com",
    "Stack Overflow": "stackoverflow.com", "Hugging Face": "huggingface.co", "Vercel": "vercel.com",
    "Supabase": "supabase.com", "Figma": "www.figma.com", "Canva": "www.canva.com", "Notion": "www.notion.so",
}.items()}
SEARCH = {"google": "https://www.google.com/search?q=", "youtube": "https://www.youtube.com/results?search_query="}

# Points a phrase needs: to be done, to be done when it closes something, and to
# win although another one sounds almost the same (GAP is how much better it must be then).
ENOUGH, CLOSES, CLEAR, GAP = 0.9, 1.25, 1.4, 1.2


class Order(NamedTuple):
    id: str        # for example "tab.new", "open:Claude" or "mine:standup likho"
    title: str     # shown while it is done
    kind: str      # keys, ai, own, open, close, site, search or text
    what: object = None


# ---------- how words sound ----------
_SOUNDS = [(r"[^a-z0-9 ]", ""), (r"yi", "i"), (r"\bchr", "kr"), (r"chh?", "C"), (r"sh", "s"), (r"th", "t"), (r"dh", "d"), (r"kh", "k"),
           (r"gh", "g"), (r"ph", "f"), (r"bh", "b"), (r"jh", "j"), (r"ck|q|c", "k"), (r"x", "ks"), (r"z", "j"),
           (r"w", "v"), (r"aa", "a"), (r"ee|ii|y\b", "i"), (r"oo|uu", "u"), (r"ay|ai|ei", "e"), (r"au|ow|ou", "o"),
           (r"(.)\1+", r"\1"), (r"h\b", "")]


@lru_cache(20000)
def sound(words):
    """Roman Hindi has no fixed spelling; words that sound alike become the same."""
    words = words.lower()
    for look, put in _SOUNDS:
        words = re.sub(look, put, words)
    return " ".join(words.split())


def alike(a, b):
    """0..1, how much two phrases sound the same. Where a word ends does not matter much."""
    a, b = sound(a).replace(" ", ""), sound(b).replace(" ", "")
    return SequenceMatcher(None, a, b, autojunk=False).ratio() if a and b else 0.0


def spoken(name):
    """How people say the name of a program: "Google Chrome" is also "chrome"."""
    name = re.sub(r"\(.*?\)|[™®©]|\b\d+(\.\d+)+\b", " ", name)
    name = " ".join(re.sub(r"[^\w+. -]", " ", name).lower().replace("-", " ").split())
    ways = [name]
    short = re.sub(r"^(google|microsoft|windows|adobe|mozilla|lenovo) (?=\w{3})", "", name)
    if short not in ("tools", "backup", "docs", "sheets"):
        ways.append(short)
    return [way for way in dict.fromkeys(ways) if way]


# ---------- what the person added ----------
class Mine:
    """Commands the person made, and those they switched off."""

    KINDS = ("text", "open", "site")

    def __init__(self, folder):
        self.path = Path(folder) / "commands.json"
        self.mine, self.off = [], set()
        try:
            data = json.loads(self.path.read_text(encoding="utf-8"))
            self.off = {x for x in data.get("off", []) if isinstance(x, str)}
            self.mine = [m for m in data.get("mine", []) if isinstance(m, dict) and m.get("kind") in self.KINDS
                         and all(isinstance(m.get(k), str) and m[k].strip() for k in ("say", "what"))]
        except (OSError, ValueError, AttributeError):
            pass

    def save(self):
        save_json(self.path, {"off": sorted(self.off), "mine": self.mine})

    def add(self, say, kind, what):
        say, key = " ".join(say.lower().split()), sound(say).replace(" ", "")
        self.mine = [m for m in self.mine if sound(m["say"]).replace(" ", "") != key] + [{"say": say, "kind": kind, "what": what.strip()}]
        self.save()

    def remove(self, say):
        self.mine = [m for m in self.mine if m["say"] != say]
        self.save()

    def switch(self, id_):
        self.off ^= {id_}
        self.save()


# ---------- all of them ----------
class Catalog:
    def __init__(self, mine):
        self.mine = mine
        self.programs = []

    @property
    def words(self):
        """Of the language the person chose."""
        return T.LANGUAGES[T.chosen]["commands"]

    @property
    def spoken(self):
        """Of all languages, that one first."""
        return [self.words, *(language["commands"] for id_, language in T.LANGUAGES.items() if id_ != T.chosen)]

    @property
    def titles(self):
        return {id_: title for group in self.words["groups"] for id_, title, _ in group["commands"]}

    # ---------- for the round menu ----------
    def short(self, id_):
        return self.words["short"][id_]

    def about(self, id_):
        return self.words["about"].get(id_) or self.titles[id_]

    def order(self, id_, keys):
        """keys: the shortcuts of the program in front; they come before the usual ones."""
        return Order(id_, self.titles.get(id_) or self.short(id_), "own" if id_ in OWN else "keys", keys.get(id_) or KEYS.get(id_, id_))

    # ---------- for the voice ----------
    def open_names(self):
        """{name: Program or address}: what can be opened. A program wins over a website of the same name."""
        return SITES | {p.name: p for p in self.programs}

    def ways(self, name):
        return list(dict.fromkeys(spoken(name) + [way for words in self.spoken for way in words["names"].get(name, [])]))

    def phrases(self):
        """{phrase: Order}, everything that can be said right now. The person's own come first."""
        found, titles = {}, self.titles

        def put(phrase, order):
            found.setdefault(phrase, order)
        for m in self.mine.mine:
            put(m["say"], self._own(m))
        for id_, _, say in (command for words in self.spoken for group in words["groups"] for command in group["commands"]):
            if id_ not in self.mine.off:
                kind = "ai" if id_.startswith("chat.") else "own" if id_ in OWN else "keys"
                for phrase in say:
                    put(phrase, Order(id_, titles[id_], kind, KEYS.get(id_, id_)))
        opens, closes = ([frame for words in self.spoken for frame in words[what]] for what in ("open", "close"))
        taken = set()
        for name, thing in sorted(self.open_names().items(), key=lambda item: len(item[0])):
            for way in self.ways(name):
                if way in taken:  # "Terminal" and "Terminal Preview": the shorter name wins
                    continue
                taken.add(way)
                if f"open:{name}" not in self.mine.off:
                    site = isinstance(thing, str)
                    for frame in opens:
                        put(frame.format(way), Order(f"open:{name}", name, "site" if site else "open", thing))
                    for frame in closes if not site else ():
                        put(frame.format(way), Order(f"close:{name}", name, "close", thing))
        return found

    def _own(self, m):
        kind, what = m["kind"], m["what"]
        if kind == "open":
            kind, what = next((("site" if isinstance(t, str) else "open", t) for n, t in self.open_names().items()
                               if n == m["what"]), ("site", m["what"]))
        elif kind == "site" and "://" not in what:
            what = "https://" + what
        return Order("mine:" + m["say"], m["say"], kind, what)

    def search(self, heard):
        """ "google par react hooks search karo": the part in the middle is free."""
        said = heard.lower().split()
        keys = [sound(word) for word in said]
        for place, frame in ((place, frame) for words in self.spoken for place, frames in words["search"].items() for frame in frames):
            before, after = ([sound(x) for x in part.split()] for part in frame.split("{}"))
            n = len(said) - len(before) - len(after)
            if n > 0 and all(alike(a, b) > 0.74 for a, b in zip(keys[:len(before)] + keys[len(said) - len(after):], before + after)):
                query = " ".join(said[len(before):len(said) - len(after)])
                return Order("search:" + place, query, "search", SEARCH[place] + quote_plus(query))
        return None

    def tidy(self, words):
        """Names the way they are written: "cloud code" becomes "Claude Code"."""
        for look, put in (pair for language in self.spoken for pair in language["writing"].items()):
            words = re.sub(rf"\b{re.escape(look)}\b", put, words, flags=re.I)
        return " ".join(words.split())

    def closest(self, words):
        """The installed program or known website whose name sounds most like this, or None."""
        best = max(((alike(words, way), name) for name in self.open_names() for way in self.ways(name)), default=(0, None))
        return best[1] if best[0] > 0.7 else None


def understand(heard, fits, phrases, catalog):
    """(Order or None, how sure 0..1, the phrase that came closest).

    heard is what the model wrote freely, fits how well the sound matches the
    phrases of the list. The list decides which one it is; whether it was a
    command at all, both decide together. Measured with recordings: 19 of 20 clear
    commands reach 0.9 points, other talk 0.67 at most; in a noisy room 12 of 20
    do, and nothing wrong does."""
    if heard and (search := catalog.search(heard)):
        return search, 1.0, heard
    best = {}  # order id: (total, points, phrase)
    for fit in fits:
        id_ = phrases[fit.phrase].id
        if id_ not in best or fit.total > best[id_][0]:
            best[id_] = fit.total, alike(heard, fit.phrase) + (fit.each + 8) / 8, fit.phrase
    ranked = sorted(best.values(), reverse=True)
    total, points, phrase = ranked[0] if ranked else (0.0, 0.0, "")
    if heard and points < CLEAR:  # without the list, or when it went astray: the letters alone
        same, other = max(((alike(heard, p), p) for p in phrases), default=(0.0, ""))
        if same > 0.9:
            return phrases[other], same, other
        if not ranked:
            return None, same / 2, other if same > 0.6 else ""
    if not ranked:
        return None, 0.0, ""
    order = phrases[phrase]
    closes = order.kind == "close" or order.id in ("window.close", "tab.close", "pc.lock")
    clear = points > CLEAR or len(ranked) < 2 or total - ranked[1][0] > GAP
    sure = max(0.0, min(1.0, points / 2))
    if points < (CLOSES if closes else ENOUGH) or not clear:
        return None, sure, phrase if points > 0.7 else ""
    return order, sure, phrase
