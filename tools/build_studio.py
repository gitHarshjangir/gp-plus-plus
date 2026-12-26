"""Builds the light of the photo studio into gpp/assets/studio.npz.

Things look real by what mirrors in them. This is a dark room with large soft lamps, as
product photographers use them. It is worked out here once, sharp for polished things and
softer and softer for rough ones, so that the app only has to look it up.

    .venv\\Scripts\\python.exe tools\\build_studio.py
"""

from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import numpy as np

OUT = Path(__file__).resolve().parent.parent / "gpp" / "assets" / "studio.npz"
SIZE = 128                                   # of each picture, with a border of one pixel
ROUGH = (0.0, 0.12, 0.25, 0.42, 0.65, 1.0)   # one picture for each
KEY = (-0.40, 1.05, 0.50)                    # the main lamp; it also throws the shadow

# where, half its size across and up in degrees, how soft its edge is, colour, strength
LAMPS = {
    "key": (KEY, (30, 17), 0.10, (1.0, 0.975, 0.94), 11.0),
    "top": ((0.10, 0.93, -0.32), (58, 5.5), 0.05, (1.0, 0.98, 0.96), 9.0),
    "left": ((-0.96, 0.18, -0.22), (6.5, 46), 0.06, (0.50, 0.60, 1.0), 13.0),
    "right": ((0.95, 0.10, -0.28), (7.5, 46), 0.06, (1.0, 0.66, 0.34), 13.0),
    "front": ((0.42, 0.10, 0.90), (13, 34), 0.12, (0.80, 0.86, 1.0), 0.75),
    "below": ((0.0, -0.95, 0.30), (50, 40), 0.40, (0.52, 0.38, 0.90), 0.16),
}


def unit(v):
    v = np.asarray(v, float)
    return v / np.linalg.norm(v, axis=-1, keepdims=True)


def step(a, b, x):
    t = np.clip((x - a) / (b - a), 0, 1)
    return t * t * (3 - 2 * t)


def room(d, without=()):
    """The light that comes from each direction."""
    up = d[..., 1:2]
    c = np.array([0.010, 0.010, 0.018]) + np.array([0.050, 0.052, 0.095]) * step(-0.5, 1.0, up)
    c = c + np.array([0.030, 0.022, 0.060]) * np.exp(-(up / 0.22) ** 2)
    for name, (at, half, soft, color, much) in LAMPS.items():
        if name in without:
            continue
        at = unit(at)
        across = unit(np.cross((0, 1, 0) if abs(at[1]) < 0.9 else (0, 0, -1), at))
        ahead = np.maximum(d @ at, 1e-4)
        u, v = d @ across / ahead, d @ np.cross(at, across) / ahead
        w, h = np.tan(np.radians(half))
        inside = step(1 + soft, 1 - soft, np.abs(u) / w) * step(1 + soft, 1 - soft, np.abs(v) / h) * (d @ at > 0)
        middle = 0.62 + 0.38 * np.exp(-1.4 * ((u / w) ** 2 + (v / h) ** 2))  # a real softbox is brighter in the middle
        c = c + (inside * middle)[..., None] * np.array(color) * much
    return c


def folded(size, fine=1):
    """The direction each pixel stands for: the sphere folded into a square, its middle towards the camera.
    The border repeats what lies on the other side of the edge."""
    inside = size - 2
    s = ((np.arange(size * fine) + 0.5) / fine - 1) / inside * 2 - 1
    x, y = np.meshgrid(s, s)
    for _ in range(2):  # beyond the edge: the same picture, turned around the middle of that edge
        out = np.abs(x) > 1
        x, y = np.where(out, np.sign(x) * 2 - x, x), np.where(out, -y, y)
        out = np.abs(y) > 1
        x, y = np.where(out, -x, x), np.where(out, np.sign(y) * 2 - y, y)
    z = 1 - np.abs(x) - np.abs(y)
    fold = np.maximum(-z, 0)
    return unit(np.stack([x - np.where(x >= 0, fold, -fold), y - np.where(y >= 0, fold, -fold), z], -1))


def directions(high, wide):
    """Directions evenly around, and how much of the sphere each of them stands for."""
    v, u = (np.arange(high) + 0.5) / high * np.pi, ((np.arange(wide) + 0.5) / wide - 0.5) * 2 * np.pi
    s = np.sin(v)[:, None]
    d = np.stack([s * np.sin(u), np.repeat(np.cos(v)[:, None], wide, 1), s * np.cos(u)], -1)
    return d, np.repeat(s * (np.pi / high) * (2 * np.pi / wide), wide, 1)


def softened(rough):
    """What something this rough mirrors."""
    out = folded(SIZE)
    if rough == 0.0:
        return room(folded(SIZE, 3)).reshape(SIZE, 3, SIZE, 3, 3).mean((1, 3))
    d, area = directions(*((120, 240) if rough < 0.2 else (72, 144)))
    light, d, area, out = (a.astype("f4") for a in (room(d).reshape(-1, 3), d.reshape(-1, 3), area.reshape(-1), out))
    a2, done = max(rough, 0.03) ** 4, []
    for some in np.array_split(out.reshape(-1, 3), 48):
        cos = some @ d.T
        half2 = (1 + cos) / 2                       # the square of the cosine to the middle between both
        lobe = np.where(cos > 0, cos / (half2 * (a2 - 1) + 1) ** 2, 0) * area
        done.append(lobe @ light / lobe.sum(1, keepdims=True))
    return np.concatenate(done).reshape(SIZE, SIZE, 3)


def waves(without):
    """The light a matt thing gets from everywhere, as nine numbers for each colour."""
    d, area = directions(180, 360)
    x, y, z = np.moveaxis(d, -1, 0)
    base = np.stack([0.282095 + 0 * x, 0.488603 * y, 0.488603 * z, 0.488603 * x, 1.092548 * x * y, 1.092548 * y * z,
                     0.315392 * (3 * z * z - 1), 1.092548 * x * z, 0.546274 * (x * x - y * y)])
    much = np.array([1.0, 2 / 3, 2 / 3, 2 / 3, 0.25, 0.25, 0.25, 0.25, 0.25])
    return np.einsum("kij,ijc,ij->kc", base, room(d, without), area) * much[:, None]


def grain(size=256):
    """The fine skin of moulded plastic: which way its surface leans, as a tile without edges."""
    dice = np.random.default_rng(7)
    f = np.fft.fftfreq(size) * size
    r = np.hypot(*np.meshgrid(f, f))
    height = np.fft.ifft2(np.fft.fft2(dice.normal(size=(size, size))) * np.exp(-((r - 26) / 13) ** 2)).real
    height /= height.std()
    lean = np.stack([np.roll(height, -1, 1) - np.roll(height, 1, 1), np.roll(height, -1, 0) - np.roll(height, 1, 0)], -1)
    return np.clip(lean / np.abs(lean).max() * 127 + 128, 0, 255).astype("u1")


def main():
    with ProcessPoolExecutor(5) as pool:
        pictures = np.stack(list(pool.map(softened, ROUGH))).astype("f2")
    data = dict(mirror=pictures, matt=waves(("key",)).astype("f4"), key=unit(KEY).astype("f4"), grain=grain())
    np.savez_compressed(OUT, **data)
    print(OUT.name, OUT.stat().st_size // 1024, "KB", pictures.shape, "brightest", round(float(pictures.max()), 1))


if __name__ == "__main__":
    main()
