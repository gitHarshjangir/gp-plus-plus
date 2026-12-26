"""Makes every sound of GP++ and puts them into gpp/assets/sounds.npz.

Nothing is recorded or taken from anywhere: each sound is built from the way real things
ring. A felt tip on glass for moving, a deep soft key for pressing, small golden bars for
what has worked. All notes are from one chord (D, with E and B), so that whatever sounds
together fits together, and all of it stands in the same small room.

    .venv\\Scripts\\python.exe tools\\build_sounds.py
"""

from pathlib import Path

import numpy as np

OUT = Path(__file__).resolve().parent.parent / "gpp" / "assets" / "sounds.npz"
RATE = 48000
D, E, FS, A, B = 293.665, 329.628, 369.994, 440.0, 493.883   # the notes above middle C


# ---------- what sound is made of ----------
def time_(seconds):
    return np.arange(round(seconds * RATE)) / RATE


def stereo(sound, pan=0.0, wide=0.0):
    """pan: -1 left .. 1 right. wide: the two sides differ by this many milliseconds."""
    angle = (pan + 1) * np.pi / 4
    left, right = sound * np.cos(angle) * 1.414, sound * np.sin(angle) * 1.414
    if wide:
        right = np.concatenate([np.zeros(round(abs(wide) * RATE / 1000)), right])[:len(sound)]
    return np.stack([left, right], 1)


def soft(sound, start, end=0.0):
    """Begins and ends without a click; both in seconds."""
    sound, n, m = sound.copy(), max(1, round(start * RATE)), round(end * RATE)
    shape = (np.newaxis,) * (sound.ndim - 1)
    sound[:n] *= (0.5 - 0.5 * np.cos(np.pi * np.arange(n) / n))[(slice(None), *shape)]
    if m:
        sound[-m:] *= (0.5 + 0.5 * np.cos(np.pi * np.arange(m) / m))[(slice(None), *shape)]
    return sound


def ringing(parts, seconds, start=0.0012):
    """Something that is struck: parts are (pitch in Hz, how loud, seconds until it has faded to a third)."""
    t = time_(seconds)
    return soft(sum(loud * np.exp(-t / fades) * np.sin(2 * np.pi * pitch * t + 0.7 * i) for i, (pitch, loud, fades) in enumerate(parts)), start)


def falling(high, low, quick, fades, seconds):
    """A deep push: its pitch falls from high to low."""
    t = time_(seconds)
    pitch = low + (high - low) * np.exp(-t / quick)
    return soft(np.exp(-t / fades) * np.sin(2 * np.pi * np.cumsum(pitch) / RATE), 0.0012)


def hiss(seconds, low, high, dice):
    """Noise between two pitches, with soft edges."""
    n = round(seconds * RATE)
    f = np.fft.rfftfreq(n, 1 / RATE)
    x = np.log2(np.maximum(f, 1))
    keep = 1 / (1 + np.exp(-(x - np.log2(low)) * 7)) / (1 + np.exp((x - np.log2(high)) * 7))
    out = np.fft.irfft(np.fft.rfft(dice.normal(size=n)) * keep, n)
    return out / np.abs(out).max()


def air(seconds, path, loud, dice, width=0.55):
    """A breath of air whose pitch moves. path(t) is that pitch, loud(t) how strong it is, t from 0 to 1."""
    n = round(seconds * RATE)
    t, out = np.linspace(0, 1, n), np.zeros((n, 2))
    middle = np.log2(path(t))
    for band in np.arange(6.6, 13.6, 0.22):
        weight = np.exp(-((middle - band) / width) ** 2)
        for side in (0, 1):
            out[:, side] += hiss(seconds, 2 ** (band - 0.13), 2 ** (band + 0.13), dice) * weight
    return out / np.abs(out).max() * loud(t)[:, None]


def bar(pitch, seconds=0.9, bright=1.0, long=1.0):
    """A small golden bar, struck softly: warm below, a little glass on top. The two sides are a hair apart in pitch."""
    long *= (D / pitch) ** 0.35
    parts = [(1.0, 1.0, 0.34 * long), (2.0, 0.16, 0.20 * long), (3.99, 0.15 * bright, 0.075 * long), (6.3, 0.035 * bright, 0.05), (9.9, 0.030 * bright, 0.022)]
    sides = [ringing([(pitch * m * d, l, f) for m, l, f in parts if pitch * m < 15000], seconds, 0.0016) for d in (0.9993, 1.0007)]
    return np.stack(sides, 1)


def room(seconds=0.55, bright=0.5, seed=3):
    """How a small room with soft walls answers a clap."""
    dice, t = np.random.default_rng(seed), time_(seconds)
    out = np.zeros((len(t), 2))
    for low, high, share in ((180, 500, 1.0), (500, 1400, 0.95), (1400, 3600, 0.70), (3600, 9000, 0.70 * bright)):
        for side in (0, 1):
            out[:, side] += hiss(seconds, low, high, dice) * np.exp(-t * 6.9 / (seconds * share)) * share
    out *= (1 - np.exp(-t / 0.012))[:, None]           # it takes a moment to fill
    for i in range(7):                                  # the first echoes from the nearest walls
        at, side = round((0.006 + 0.0043 * i + 0.002 * dice.random()) * RATE), i % 2
        out[at, side] += 0.9 * 0.72 ** i
        out[at + 9, 1 - side] += 0.45 * 0.72 ** i
    return out / np.sqrt((out ** 2).sum(0).mean())


ROOM, HALL = room(), room(1.9, 0.55, 5)


def placed(dry, where=ROOM, much=0.12):
    """In that room."""
    n = len(dry) + len(where)
    size = 1 << (n - 1).bit_length()
    wet = np.stack([np.fft.irfft(np.fft.rfft(dry[:, i], size) * np.fft.rfft(where[:, i], size), size)[:n] for i in (0, 1)], 1)
    wet[:len(dry)] = wet[:len(dry)] * much + dry
    wet[len(dry):] *= much
    return wet


def mixed(*layers):
    """layers: (seconds from the start, sound)"""
    out = np.zeros((max(round(at * RATE) + len(s) for at, s in layers), 2))
    for at, s in layers:
        i = round(at * RATE)
        out[i:i + len(s)] += s if s.ndim == 2 else s[:, None]
    return out


# ---------- the building blocks of GP++ ----------
def felt(pitch, dice, hard=0.5):
    """A felt tip on glass: short, round, hardly any pitch."""
    glass = ringing([(pitch, 1.0, 0.020), (pitch * 2.32, 0.42 * hard, 0.011), (pitch * 4.25, 0.20 * hard, 0.006)], 0.16, 0.0011)
    tip = soft(hiss(0.16, 1800, 5200, dice) * np.exp(-time_(0.16) / 0.0021), 0.0004) * 0.24 * hard
    return glass + tip + falling(pitch * 0.5, pitch * 0.30, 0.012, 0.016, 0.16) * 0.55


def key(deep, dice, tick=1.0):
    """A deep, soft key of something expensive: the push, the wood around it, and the tip of the finger."""
    push = falling(deep * 2.1, deep, 0.012, 0.040, 0.30)
    wood = ringing([(deep * 3.9, 0.30, 0.020), (deep * 8.2, 0.15, 0.010), (deep * 14.7, 0.07, 0.0055)], 0.30, 0.0009)
    tip = soft(hiss(0.30, 2400, 6800, dice) * np.exp(-time_(0.30) / 0.0016), 0.0003) * 0.20 * tick
    return np.tanh((push + wood + tip) * 1.25) / 1.1


def sounds():
    dice = np.random.default_rng(11)
    s = {}
    # Moving. Three that differ a little, as no two real taps are the same.
    for i, pitch in enumerate((980.0, 1010.0, 962.0)):
        s[f"move{i}"] = placed(stereo(felt(pitch, dice), 0, 0.35), much=0.07), -25
    for i in range(8):   # around the round menu every place has its own note
        note = (D, E, FS, A, B, 2 * D, 2 * E, 2 * FS)[i] * 2
        s[f"note{i}"] = placed(mixed((0, bar(note, 0.5, 0.7, 0.42) * 0.62), (0, stereo(felt(note, dice, 0.7)) * 0.5)), much=0.10), -25
    s["step"] = placed(stereo(felt(1320.0, dice, 0.35), 0, 0.3), much=0.05), -29

    # Pressing, opening, going back.
    s["press"] = placed(stereo(key(92.0, dice), 0, 0.25), much=0.07), -19
    s["release"] = placed(stereo(key(128.0, dice, 0.7) * 0.8, 0, 0.25), much=0.05), -27
    rise, sink = (lambda t: 500 * 9 ** t), (lambda t: 3800 * 0.14 ** t)
    hump = (lambda t: np.sin(np.pi * t ** 0.65) ** 2)
    s["open"] = placed(mixed((0, stereo(key(98.0, dice), 0, 0.25)), (0.0, air(0.36, rise, hump, dice) * 0.13), (0.045, bar(D, 0.7, 0.55, 0.6) * 0.17), (0.095, bar(A, 0.7, 0.55, 0.6) * 0.15)), much=0.12), -19
    s["back"] = placed(mixed((0, stereo(key(78.0, dice, 0.6), 0, 0.25)), (0.0, air(0.32, sink, hump, dice) * 0.11), (0.03, bar(A, 0.5, 0.4, 0.5) * 0.12), (0.085, bar(D, 0.6, 0.4, 0.5) * 0.14)), much=0.10), -21
    s["menu"] = placed(mixed((0, air(0.42, lambda t: 380 * 14 ** t, hump, dice) * 0.20), (0, stereo(falling(150, 74, 0.05, 0.10, 0.4)) * 0.42),
                             (0.02, bar(D, 0.8, 0.6, 0.7) * 0.20), (0.055, bar(A, 0.8, 0.6, 0.7) * 0.18), (0.090, bar(2 * E, 0.8, 0.6, 0.7) * 0.15)), much=0.18), -20
    s["shut"] = placed(mixed((0, air(0.34, lambda t: 4200 * 0.10 ** t, hump, dice) * 0.16), (0, bar(2 * E, 0.5, 0.5, 0.45) * 0.12), (0.035, bar(A, 0.5, 0.5, 0.45) * 0.13),
                             (0.07, bar(D, 0.6, 0.5, 0.5) * 0.15), (0.05, stereo(falling(120, 70, 0.03, 0.05, 0.3)) * 0.30)), much=0.13), -23
    s["on"] = placed(mixed((0, stereo(key(110.0, dice, 0.8)) * 0.75), (0.012, bar(A, 0.6, 0.8, 0.55) * 0.24), (0.075, bar(2 * D, 0.7, 0.8, 0.6) * 0.26)), much=0.12), -21
    s["off"] = placed(mixed((0, stereo(key(92.0, dice, 0.6)) * 0.75), (0.012, bar(A, 0.6, 0.5, 0.5) * 0.24), (0.075, bar(D, 0.7, 0.4, 0.55) * 0.26)), much=0.10), -22

    # What came of it.
    s["good"] = placed(mixed((0, bar(2 * D, 1.0, 1.0) * 0.55), (0.0, stereo(key(98.0, dice, 0.4)) * 0.30), (0.07, bar(2 * A, 1.1, 0.8, 0.8) * 0.34)), HALL, 0.10), -20
    s["wrong"] = placed(mixed((0, stereo(ringing([(146.8, 1.0, 0.055), (311.1, 0.40, 0.035), (523.0, 0.14, 0.018)], 0.35, 0.002), -0.15)),
                              (0.115, stereo(ringing([(138.6, 1.0, 0.075), (293.7, 0.36, 0.045), (494.0, 0.12, 0.02)], 0.4, 0.002), 0.15) * 0.9)), much=0.09), -20
    s["done"] = placed(mixed(*((0.085 * i, bar(n, 1.9, 0.9, 1.5) * l) for i, (n, l) in enumerate(((D, 0.42), (FS, 0.38), (A, 0.38), (2 * D, 0.40), (2 * E, 0.24), (2 * A, 0.20)))),
                             (0, stereo(falling(147, 73.4, 0.03, 0.42, 1.6)) * 0.42), (0.42, swell((D / 2, A / 2, D, FS, A), 2.0) * 0.20)), HALL, 0.20), -19

    # Driving the PC, the microphone, questions.
    s["start"] = placed(mixed((0, air(0.95, lambda t: 240 * 26 ** t, lambda t: np.sin(np.pi * t ** 1.5) ** 2, dice) * 0.20), (0, swell((D / 4, D / 2, A / 2), 1.3) * 0.40),
                              (0.20, bar(D, 1.2, 0.8, 1.2) * 0.26), (0.33, bar(A, 1.2, 0.8, 1.2) * 0.26), (0.46, bar(2 * D, 1.4, 0.9, 1.3) * 0.30), (0.46, stereo(falling(160, 73.4, 0.03, 0.20, 0.9)) * 0.42)), HALL, 0.17), -19
    s["stop"] = placed(mixed((0, bar(2 * D, 0.9, 0.6) * 0.24), (0.11, bar(A, 0.9, 0.6) * 0.26), (0.22, bar(D, 1.1, 0.5, 1.1) * 0.32), (0.22, stereo(falling(120, 60, 0.05, 0.16, 0.7)) * 0.40),
                             (0, air(0.6, lambda t: 3000 * 0.07 ** t, hump, dice) * 0.10)), HALL, 0.13), -21
    s["mic"] = placed(mixed((0, bar(A, 0.35, 0.35, 0.30) * 0.5), (0.055, bar(2 * E, 0.4, 0.35, 0.32) * 0.5)), much=0.06), -27
    s["heard"] = placed(mixed((0, bar(2 * E, 0.35, 0.3, 0.28) * 0.5), (0.055, bar(A, 0.4, 0.3, 0.30) * 0.5)), much=0.06), -28
    s["asks"] = placed(mixed((0, bar(A, 1.0, 0.7, 0.9) * 0.45), (0.14, bar(2 * E, 1.2, 0.7, 0.9) * 0.42)), HALL, 0.13), -23
    s["yes"] = placed(mixed((0, stereo(key(98.0, dice)) * 0.8), (0.01, bar(D, 1.2, 0.9, 1.1) * 0.30), (0.035, bar(FS, 1.2, 0.9, 1.1) * 0.24), (0.060, bar(A, 1.2, 0.9, 1.1) * 0.26), (0.10, bar(2 * D, 1.4, 1.0, 1.1) * 0.30)), HALL, 0.13), -18
    t = time_(0.62)
    rising = np.cumsum(D / 2 * 2 ** (t / 0.5 * 7 / 12)) / RATE * 2 * np.pi
    s["hold"] = stereo(soft((np.sin(rising) + 0.35 * np.sin(2 * rising) + 0.12 * np.sin(3 * rising)) * np.clip(t / 0.5, 0, 1) ** 1.3, 0.02, 0.10), 0, 0.4), -27
    s["plug"] = placed(mixed((0, stereo(key(105.0, dice)) * 0.9), (0.09, stereo(key(140.0, dice, 0.8)) * 0.6), (0.10, bar(D, 0.9, 0.7, 0.9) * 0.24), (0.17, bar(A, 1.0, 0.7, 0.9) * 0.26)), much=0.14), -20
    s["unplug"] = placed(mixed((0, stereo(key(140.0, dice, 0.8)) * 0.6), (0.07, stereo(key(88.0, dice, 0.6)) * 0.9), (0.06, bar(A, 0.8, 0.5, 0.8) * 0.22), (0.14, bar(D, 0.9, 0.4, 0.8) * 0.24)), much=0.12), -21
    s["intro"] = opening(dice), -17
    return s


def swell(notes, seconds):
    """A warm chord that comes and goes."""
    t, out = time_(seconds), np.zeros((round(seconds * RATE), 2))
    for i, pitch in enumerate(notes):
        for side in (0, 1):
            for off in (-1.4, 0.3, 1.7):   # a few players, none exactly in tune
                f = pitch * 2 ** ((off + side * 0.5) / 1200 * 2.5)
                wave = sum(np.sin(2 * np.pi * f * h * t + i + 2.1 * h + off) / h ** 2.1 for h in range(1, 7) if f * h < 6000)
                out[:, side] += wave / 3
    shape = np.sin(np.pi * np.clip(t / seconds, 0, 1) ** 0.62) ** 1.6
    return out / np.abs(out).max() * shape[:, None]


# When the parts of the controller arrive in the opening picture (scene.FLY, app.BUILD): seconds, where, how large.
BUILD = 2.7
LANDS = [(0.37, 0.0, 1.5), (0.59, -0.55, 0.9), (0.63, 0.55, 0.9), (0.67, -0.5, 0.8), (0.71, 0.5, 0.8), (0.75, -0.3, 1.1), (0.79, 0.3, 1.1),
         (0.83, -0.65, 0.9), (0.87, -0.1, 0.5), (0.89, 0.1, 0.5), (0.91, 0.65, 0.6), (0.94, 0.75, 0.6), (0.97, 0.65, 0.6), (1.0, 0.55, 0.7)]


def opening(dice):
    """The first four seconds: the parts fly in and click into place, then it wakes up."""
    layers = [(0.0, swell((D / 8, D / 4), 3.0) * 0.55), (0.25, air(2.5, lambda t: 170 * 24 ** (t ** 1.7), lambda t: t ** 2.2 * (1 - t ** 14), dice, 0.8) * 0.20)]
    for i, (at, pan, large) in enumerate(LANDS):
        layers.append((at * BUILD - 0.012, stereo(key(128.0 / large ** 0.75, dice, 1.1) * 0.36 * large ** 0.6, pan)))
        note = (D / 2, A / 2, D, E, FS, A, B, 2 * D, 2 * E, 2 * FS, 2 * A, 2 * B, 4 * D, 4 * E)[i]
        layers.append((at * BUILD, bar(note, 0.9, 0.6, 0.7) * np.array([1 - 0.6 * pan, 1 + 0.6 * pan]) * 0.085))
    layers += [(BUILD, stereo(falling(190, 36.7 * 1.5, 0.045, 0.50, 2.4)) * 0.85), (BUILD, stereo(key(73.4, dice, 1.2)) * 0.55),
               (BUILD - 0.06, swell((D / 2, A / 2, D, FS, A, 2 * E), 3.0) * 0.52), (BUILD, bar(D, 2.4, 0.9, 1.8) * 0.26), (BUILD + 0.02, bar(2 * D, 2.4, 1.0, 1.7) * 0.24)]
    for i in range(14):   # the lights that run over the buttons
        note = (2 * D, 2 * E, 2 * FS, 2 * A, 2 * B)[i % 5] * (1 + i // 5) / (1 if i < 10 else 1.5)
        layers.append((BUILD + 0.14 + 0.058 * i, bar(note, 0.8, 0.8, 0.6) * np.array([1.3 - i / 13, 0.3 + i / 13]) * 0.055))
    return placed(mixed(*layers), HALL, 0.16)


# ---------- how loud ----------
def loudness(sound):
    """As the ear hears it: deep sounds count less, bright ones more; the loudest tenth of a second."""
    f = np.fft.rfftfreq(len(sound), 1 / RATE)
    weight = (f / 110) ** 2 / (1 + (f / 110) ** 2) * (1 + 0.58 * f ** 2 / (f ** 2 + 1700 ** 2)) / (1 + (f / 14000) ** 4)
    heard = np.stack([np.fft.irfft(np.fft.rfft(sound[:, i]) * weight, len(sound)) for i in (0, 1)], 1)
    power, n = np.convolve((heard ** 2).mean(1), np.ones(4800) / 4800, "same"), len(sound)
    return 10 * np.log10(power[:n].max() + 1e-12)


def main():
    data, dice = {}, np.random.default_rng(1)
    for name, (sound, wanted) in sounds().items():
        sound = sound - sound.mean(0)
        end = np.where(np.abs(sound).max(1) > np.abs(sound).max() * 0.0012)[0][-1] + 1    # nothing can be heard after that
        sound = soft(sound[:end], 0.0005, min(0.08, end / RATE / 3))
        sound *= 10 ** ((wanted - loudness(sound)) / 20)
        peak = np.abs(sound).max()
        if peak > 0.80:
            sound = np.tanh(sound / peak * 1.1) / np.tanh(1.1) * 0.80
        noise = dice.random(sound.shape) - dice.random(sound.shape)
        data[name] = np.clip(np.round(sound * 32767 + noise * 0.5), -32768, 32767).astype("<i2")
        print(f"{name:9} {len(sound) / RATE:5.2f} s   loud {loudness(sound):6.1f}   top {20 * np.log10(np.abs(sound).max()):6.1f} dB")
    np.savez_compressed(OUT, **data)
    print(OUT.name, OUT.stat().st_size // 1024, "KB")


if __name__ == "__main__":
    main()
