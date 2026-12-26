"""Listens while a button is held, and says what it heard.

Several threads share the work, so that neither the mouse nor the window ever
waits: one per recording holds the microphone open, a quick listener understands
at once, and a careful one listens again and corrects it a few seconds later.
What was said is never written to disk."""

from __future__ import annotations

import queue
import threading
import time

import numpy as np

from .ear import Ear
from .mic import RATE, Mic, MicError
from .scribe import Scribe
from .typist import trust

TAIL = 0.18        # people let go of the button a moment too early
PAUSE = 0.55       # a pause this long ends a sentence
SENTENCE = 2.0     # but only after this much speech
LONGEST = 26.0     # the model hears at most 30 seconds at once
COMMAND_MAX = 8.0
MARGIN = 0.25      # silence left on both sides
TOO_LATE = 15.0    # a correction after so many seconds would only surprise


class Cutter:
    """Cuts speech at its pauses, so that the first sentences are understood
    while the next ones are still being said."""

    def __init__(self, sentences=True):
        self.sentences = sentences
        self.floor = 0.01      # how loud the room is without speech
        self._fresh([])

    def _fresh(self, pieces):
        self.pieces, self.speech = pieces, [False] * len(pieces)
        self.voiced = self.quiet = 0.0

    def feed(self, piece):
        """Returns a finished sentence, or None."""
        loud, time_ = float(np.sqrt(np.mean(piece * piece))), len(piece) / RATE
        self.floor = min(loud, self.floor * (1 + 0.25 * time_) + 1e-6) if loud < self.floor else self.floor * (1 + 0.25 * time_)
        speaks = loud > max(0.0012, 3.0 * self.floor)
        self.pieces.append(piece)
        self.speech.append(speaks)
        self.voiced += time_ if speaks else 0.0
        self.quiet = 0.0 if speaks else self.quiet + time_
        length = sum(map(len, self.pieces)) / RATE
        if self.sentences and (self.voiced > SENTENCE and self.quiet > PAUSE or length > LONGEST - 5 and self.quiet > 0.15
                               or length > LONGEST):
            return self.end()
        return None

    def end(self):
        """Everything since the last cut without the silence around it, or None if nobody spoke."""
        spoken = [i for i, on in enumerate(self.speech) if on]
        pieces, voiced = self.pieces, self.voiced
        self._fresh([])
        if voiced < 0.12:
            return None
        spare = max(1, round(MARGIN * RATE / max(1, len(pieces[0]))))
        return np.concatenate(pieces[max(0, spoken[0] - spare):spoken[-1] + spare + 1])


class Session:
    """One time the button was held."""

    def __init__(self, what):
        self.what = what            # write or command
        self.cutter = Cutter(sentences=what == "write")
        self.stop = threading.Event()
        self.cancelled = False
        self.texts = []             # one for each sentence
        self.lock = threading.Lock()
        self.taken = False          # the texts were handed out; later changes are told one by one
        self.sound = None           # of a command, to listen to it again
        self.sent = 0               # sentences that went to the worker
        self.released = None


class Voice:
    def __init__(self, tell, ear=None, mic=Mic, scribe=None):
        """tell(what, ...) is called from other threads:
        state opening | listening | thinking | idle
        partial TEXT               while someone still speaks
        written SESSION SECONDS    the button is up and all of it is understood; see take()
        better SESSION NUMBER TEXT the careful listener has corrected a sentence
        ordered HEARD FITS SECONDS SESSION
        again TEXT SECONDS         the answer to recheck()
        problem KIND          model, none, busy, other, blocked, early or silent"""
        self.tell, self.ear, self.mic_kind = tell, ear or Ear(), mic
        self.scribe = scribe or Scribe()
        self.careful = True    # use the careful listener
        self.jobs, self.later = queue.Queue(), queue.Queue()
        self.session = None
        self.mic = None
        self.book = None
        self.state = "idle"
        self.worker = threading.Thread(target=self._work, name="voice", daemon=True)
        self.worker.start()
        self.second = threading.Thread(target=self._think_again, name="careful", daemon=True)
        self.second.start()

    # ---------- called by the app ----------
    @property
    def level(self):
        mic = self.mic
        return mic.level if mic and self.state == "listening" else 0.0

    def prepare(self):
        """Loads the model before it is needed for the first time."""
        if self.ear.there and not self.ear.ready:
            self.jobs.put(("load",))
        if self.careful and self.scribe.there and self.scribe.model is None:
            self.later.put(("load",))

    def learn(self, phrases):
        """The phrases a command can be."""
        self.jobs.put(("book", list(phrases)))

    def press(self, what):
        self.cancel()
        if not self.ear.there:
            self.tell("problem", "model")
            return
        self.prepare()
        self.session = Session(what)
        threading.Thread(target=self._record, args=(self.session,), name="recording", daemon=True).start()

    def switch(self, what):
        """L2 came a moment after R2: it is a command after all."""
        if self.session:
            self.session.what = what
            self.session.cutter.sentences = what == "write"

    def release(self):
        session, self.session = self.session, None
        if session:
            session.released = time.perf_counter()
            session.stop.set()

    def cancel(self):
        """Forgets what is being said."""
        session, self.session = self.session, None
        if session:
            session.cancelled = True
            session.stop.set()
            self._be("idle")

    def take(self, session):
        """The sentences of a session. Corrections after this are told as "better"."""
        with session.lock:
            session.taken = True
            return list(session.texts)

    def recheck(self, session):
        """Lets the careful listener hear a command again; False if there is none."""
        if not (self.careful and self.scribe.there) or session.sound is None:
            return False
        self.later.put(("again", session, session.sound))
        return True

    def shut(self):
        self.cancel()
        self.jobs.put(None)
        self.later.put(None)
        self.worker.join(4.0)
        self.second.join(6.0)
        if not self.worker.is_alive():
            self.ear.close()
        if not self.second.is_alive():
            self.scribe.close()

    # ---------- inside ----------
    def _be(self, state):
        if state != self.state:
            self.state = state
            self.tell("state", state)

    def _record(self, session):
        """Holds the microphone open as long as the button is held."""
        cutter, mic = session.cutter, self.mic_kind()
        self._be("opening")
        try:
            mic.open()
        except MicError as error:
            self._be("idle")
            self.tell("problem", error.kind)
            return
        self.mic, done, start = mic, 0, time.perf_counter()
        while not session.stop.wait(0.03):
            if mic.alive and self.state == "opening":
                self._be("listening")
            done = self._cut(session, cutter, mic, done)
            if session.what == "command" and time.perf_counter() - start > COMMAND_MAX:
                break
        if not session.cancelled:
            time.sleep(TAIL)
        alive = mic.alive
        mic.close()
        if self.mic is mic:
            self.mic = None
        if session.cancelled:
            return
        self._cut(session, cutter, mic, done)
        last = cutter.end()
        if last is None and not session.sent:
            self._be("idle")
            held = time.perf_counter() - start
            self.tell("problem", "silent" if alive and held > 0.6 else "early" if held < 1.6 else "blocked")
            return
        self._be("thinking")
        self.jobs.put(("hear", session, last, True))

    def _cut(self, session, cutter, mic, done):
        """Gives the pieces that arrived since the last time to the cutter."""
        pieces = mic.pieces
        while done < len(pieces):
            sentence = cutter.feed(pieces[done])
            done += 1
            if sentence is not None:
                session.sent += 1
                self.jobs.put(("hear", session, sentence, False))
        return done

    def _work(self):
        while (job := self.jobs.get()) is not None:
            try:
                kind, *more = job
                if kind == "load":
                    self.ear.load()
                    if self.book is None and self.phrases:
                        self.book = self.ear.book(self.phrases)
                elif kind == "book":
                    self.phrases = more[0]
                    self.book = self.ear.book(self.phrases) if self.ear.ready else None
                else:
                    self._hear(*more)
            except Exception as error:  # a damaged model must not take the mouse with it
                self._be("idle")
                self.tell("problem", "model" if isinstance(error, OSError) else "other", repr(error))

    phrases = ()

    def _hear(self, session, sound, last):
        if session.cancelled:
            return
        self.ear.load()
        if session.what == "command":
            if self.book is None:
                self.book = self.ear.book(self.phrases)
            heard, fits = self.ear.choose(sound, self.book)
            session.sound = sound
        elif sound is not None:
            text = self.ear.write(sound).text
            with session.lock:
                number = len(session.texts)
                session.texts.append(text)
            if self.careful and self.scribe.there:
                self.later.put(("better", session, number, sound, text))
        if session.cancelled:
            return
        if not last:
            self.tell("partial", " ".join(t for t in session.texts if t))
            return
        if self.session is None:  # nobody has begun to talk again meanwhile
            self._be("idle")
        seconds = time.perf_counter() - (session.released or time.perf_counter())
        if session.what == "command":
            self.tell("ordered", heard, fits, seconds, session)
        else:
            self.tell("written", session, seconds)

    def _think_again(self):
        """The careful listener's thread."""
        while (job := self.later.get()) is not None:
            kind, *more = job
            try:
                self.scribe.load()
                if kind == "again":
                    session, sound = more
                    text = self.scribe.write(sound, urgent=True)
                    self.tell("again", text, time.perf_counter() - (session.released or time.perf_counter()))
                elif kind == "better":
                    self._better(*more)
            except Exception as error:  # the quick listener goes on without it
                self.careful = False
                self.tell("problem", "careful", repr(error))
                if kind == "again":
                    self.tell("again", "", 0.0)

    def _better(self, session, number, sound, quick):
        def late():
            return session.cancelled or session.released and time.perf_counter() - session.released > TOO_LATE
        if late():
            return
        text = self.scribe.write(sound)
        if late() or not trust(text, quick):
            return
        with session.lock:
            session.texts[number] = text
            taken = session.taken
        if taken:
            self.tell("better", session, number, text)
