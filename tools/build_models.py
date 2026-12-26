"""Builds the 3D controller into gpp/assets/models.npz.

Its body, arrows and shoulder buttons are described as distance fields, so that they
blend like moulded plastic, and turned into triangles with surface nets. Everything
round (sticks, buttons, rings) is turned on a lathe. Measures are those of a real
controller, in centimetres: x right, y towards the shoulder buttons, z out of the face.
For every point it also works out how much of the room it can see, and which way; that
makes gaps and corners dark, as they are in real life.

    .venv\\Scripts\\python.exe tools\\build_models.py [part ...]

With part names, only those are built again.
"""

import sys
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import numpy as np

OUT = Path(__file__).resolve().parent.parent / "gpp" / "assets" / "models.npz"

CLUSTER = np.array([5.05, 1.12])   # middle of the four buttons, and of the arrows on the other side
STICK = np.array([2.88, -1.32])
LAYOUT = {
    # left stick, arrows
    "sym": (STICK * [-1, 1], CLUSTER * [-1, 1]),
    "asym": (CLUSTER * [-1, 1], STICK * [-1, 1]),
}
STEP = 1.02          # from the middle of the four buttons to each of them
WELL = 1.36          # radius of the hole a stick moves in
RIM = 1.34           # how high its edge is
FLOOR = 0.42         # how deep it is: where the stick turns


# ---------- distance fields ----------
def smin(a, b, k):
    h = np.clip(0.5 + 0.5 * (b - a) / k, 0, 1)
    return b + (a - b) * h - k * h * (1 - h)


def smax(a, b, k):
    return -smin(-a, -b, k)


def length(*v):
    return np.sqrt(sum(x * x for x in v))


def rbox(p, c, half, r):
    q = np.abs(p - np.asarray(c, float)) - (np.asarray(half, float) - r)
    return length(*np.maximum(q, 0).T) + np.minimum(q.max(axis=1), 0) - r


def box2(x, y, half, r):
    a, b = np.abs(x) - (half[0] - r), np.abs(y) - (half[1] - r)
    return length(np.maximum(a, 0), np.maximum(b, 0)) + np.minimum(np.maximum(a, b), 0) - r


def ball(p, c, r):
    return length(*(p - np.asarray(c, float)).T) - r


def curve(points, t):
    """A smooth path through the plane from the first point to the last, pulled towards the middle one."""
    a, b, c = (np.asarray(q, float) for q in points)
    return (1 - t) ** 2 * a + 2 * t * (1 - t) * b + t ** 2 * c


def along(x, y, points, radii):
    """Distance to such a path, which has a radius of its own at each of the three points."""
    knots = np.linspace(0, 1, 9)
    ends = np.array([curve(points, t) for t in knots])
    best, at = np.full_like(x, 9e9), np.zeros_like(x)
    for i, (a, b) in enumerate(zip(ends[:-1], ends[1:])):
        way = b - a
        s = np.clip(((x - a[0]) * way[0] + (y - a[1]) * way[1]) / (way @ way), 0, 1)
        d = (x - a[0] - s * way[0]) ** 2 + (y - a[1] - s * way[1]) ** 2
        near = d < best
        best, at = np.where(near, d, best), np.where(near, knots[i] + s / 8, at)
    a, b, c = (np.asarray(q, float) for q in points)
    for _ in range(3):  # from the nearest place on the short straight pieces to that on the curve itself
        s = 1 - at
        px, py = (s * s * a[i] + 2 * at * s * b[i] + at * at * c[i] - q for i, q in ((0, x), (1, y)))
        vx, vy = (2 * s * (b[i] - a[i]) + 2 * at * (c[i] - b[i]) for i in (0, 1))
        at = np.clip(at - (px * vx + py * vy) / np.maximum(vx * vx + vy * vy, 1e-6), 0, 1)
    s = 1 - at
    px, py = (s * s * a[i] + 2 * at * s * b[i] + at * at * c[i] - q for i, q in ((0, x), (1, y)))
    return length(px, py) - (s * s * radii[0] + 2 * at * s * radii[1] + at * at * radii[2])


HANDLE = [(5.55, 0.9), (6.95, -2.3), (5.78, -5.65)], (2.12, 1.42, 1.24)


def once(f):
    """For a grid of points, where many lie above each other: works f(x, y) out once for each column."""
    def quick(x, y):
        if len(x) < 2:
            return f(x, y)
        new = np.concatenate([[True], (x[1:] != x[:-1]) | (y[1:] != y[:-1])])
        return f(x, y) if new.mean() > 0.5 else f(x[new], y[new])[np.cumsum(new) - 1]
    return quick


@once
def outline(x, y):
    """The controller as one sees it from the front."""
    x = np.abs(x)
    d = box2(x, y - (0.98 + 0.012 * x * x - 0.0002 * x ** 4), (7.15, 2.3), 2.0)
    d = smin(d, along(x, y, *HANDLE), 0.55)
    d = smin(d, length(x - STICK[0], y - STICK[1]) - 1.86, 0.55)
    return smin(d, box2(x, y + 0.85, (2.7, 1.45), 0.5), 0.5)


def step(t):
    t = np.clip(t, 0, 1)
    return t * t * (3 - 2 * t)


def bend(x, y):
    """The handles lean away from the face. The middle with the sticks does not."""
    middle = (1 - step((np.abs(x) - 3.7) / 1.7)) * (1 - step((-y - 2.6) / 1.8))
    return -0.105 * np.maximum(0.0, -0.2 - y) ** 1.5 * (1 - middle)


SEAM = -0.10         # where the front and the back meet
ROUND = 0.92         # radius of the edge all around
SLOPE = 0.42         # width of the slope around a flat place on it


def blank(p, places=()):
    """The controller body before anything is cut into it. places: (middle, radius, height) of round
    parts that are let into the front. The front is curved, and a flat part on it would sink in at one
    side and float at the other: so there it is made flat, with a gentle slope all around."""
    x, y, z = p.T
    side, lean = outline(x, y), bend(x, y)
    grip = np.clip((-y - 0.4) / 2.6, 0, 1) * np.clip((np.abs(x) - 3.6) / 1.6, 0, 1)
    top = 1.22 + 0.10 * np.clip(-side / 2.0, 0, 1) - 0.05 * np.maximum(0, y - 2.0) ** 2
    low = 1.28 + 0.62 * grip
    face = lean + top - ROUND + np.sqrt(ROUND ** 2 - np.clip(side + ROUND, 0, ROUND) ** 2)
    flat = face
    for (cx, cy), radius, high in places:
        flat = flat + (high - flat) * step(1 - (length(x - cx, y - cy) - radius) / SLOPE)
    z = z - lean - np.where(z > lean + SEAM, flat - face, 0)
    a, b = side + ROUND, np.where(z > 0, z - top, -z - low) + ROUND
    return length(np.maximum(a, 0), np.maximum(b, 0)) + np.minimum(np.maximum(a, b), 0) - ROUND


def top_z(x, y):
    """Height of the uncut face at (x, y)."""
    z = np.linspace(3, -1, 801)
    inside = blank(np.column_stack([np.full_like(z, x), np.full_like(z, y), z])) < 0
    return float(z[inside.argmax()])


def hole(p, xy, radius, floor):
    return np.maximum(length(p[:, 0] - xy[0], p[:, 1] - xy[1]) - radius, floor - p[:, 2])


def shoulder(p):
    """Where L1 and R1 are."""
    q = p.copy()
    q[:, 0] = np.abs(q[:, 0])
    lean = q[:, 1] + 0.09 * (q[:, 0] - 5.0) ** 2 * np.sign(q[:, 0] - 5.0).clip(0, 1)
    return rbox(np.column_stack([q[:, 0], lean, q[:, 2]]), (5.0, 4.05, 0.28), (2.25, 1.12, 0.62), 0.3)


def around(way):
    """The middle of one of the four buttons."""
    return CLUSTER + np.array(way) * STEP


BUTTONS = [around(way) for way in ((0, 1), (1, 0), (0, -1), (-1, 0))]


def places_of(layout):
    ls, arrows = LAYOUT[layout]
    found = [(ls, WELL + 0.11, RIM), (STICK, WELL + 0.11, RIM)]
    return found + [(arrows, 1.42, RIM - 0.04)] if layout == "asym" else found


def blank_with(layout):
    """The body with nothing but the holes of the sticks."""
    def f(p):
        d = blank(p, places_of(layout))
        for xy in (LAYOUT[layout][0], STICK):
            d = np.maximum(d, -hole(p, xy, WELL, FLOOR - 0.5))
        return d
    return f


def shell(layout, holes=True):
    places = places_of(layout) + [(xy, 0.70, top_z(*CLUSTER)) for xy in BUTTONS]

    def f(p):
        d = blank(p, places)
        if holes:  # the rims of them are parts of their own
            for xy in BUTTONS:
                d = smax(d, -hole(p, xy, 0.60, 0.6), 0.03)
            for xy in (LAYOUT[layout][0], STICK):
                d = smax(d, -hole(p, xy, WELL + 0.02, FLOOR - 0.5), 0.04)
        return d

    return f


OVERLAP = 0.09   # the gap between front and back is too fine for these shapes: gpp/shaders.py draws it


def front(layout):
    body = shell(layout)

    def f(p):
        return np.maximum(body(p), SEAM - OVERLAP - p[:, 2] + bend(p[:, 0], p[:, 1]))
    f.face = shell(layout, holes=False)  # the edges of the holes are hidden, and would only spoil the light around them
    return f


def screw(p, x, y):
    return np.maximum(length(p[:, 0] - x, p[:, 1] - y) - 0.24, p[:, 2] - bend(x, np.array([y]))[0] + 0.95)


def back(p):
    return np.maximum(back.face(p), p[:, 2] - bend(p[:, 0], p[:, 1]) - SEAM - OVERLAP)


def rear(p):
    d = shell("sym", holes=False)(p)
    for x, y in ((3.1, 1.6), (-3.1, 1.6), (5.9, -4.2), (-5.9, -4.2)):
        d = smax(d, -screw(p, x, y), 0.06)
    return d


back.face = rear


def bumper(side):
    """It stands a millimetre proud of the body, which goes on below it: no edge of an opening can show."""
    def f(p):
        d = smax(blank(p) - 0.10, shoulder(p), 0.14)
        return np.maximum(d, -side * p[:, 0])
    return f


def trigger(side):
    """Seen from the side it is a slice of a circle, hollow where the finger lies, with a lip at the end."""
    def f(p):
        x, y, z = p[:, 0] * side - 5.02, p[:, 1], p[:, 2]
        cy, cz = 2.30, -1.95
        turn = np.degrees(np.arctan2(z - cz, y - cy))          # 90 is towards the shoulder button, -40 is the lip
        out = 2.02 + 0.16 * np.exp(-((turn + 34) / 13) ** 2) - 0.15 * np.exp(-((turn - 8) / 26) ** 2) * (1 - (x / 1.9) ** 2).clip(0, 1)
        out = out - 0.16 * (np.abs(x + 0.15) / 1.5) ** 3 - 0.10 * np.clip(x, 0, 2)   # arched, and lower towards the side of the hand
        slice_ = np.maximum(length(y - cy, z - cz) - out, np.maximum(3.02 - y, -(z + 3.35)))
        wide = 1.50 - 0.20 * np.clip((y - 3.0) / 1.3, 0, 1)
        r = 0.36
        a, b = np.abs(x) - wide + r, slice_ + r
        return length(np.maximum(a, 0), np.maximum(b, 0)) + np.minimum(np.maximum(a, b), 0) - r
    return f


def dpad(p):
    x, y, z = p.T
    arm = np.minimum(box2(x, y, (1.30, 0.455), 0.13), box2(x, y, (0.455, 1.30), 0.13))
    r = length(x, y)
    high = 0.36 - 0.13 * np.exp(-(r / 0.55) ** 2) + 0.035 * np.clip(r - 0.6, 0, 1)  # hollow in the middle, rising to the ends
    a, b = arm + 0.10, np.abs(z + 0.1) - (high + 0.1) + 0.10
    return length(np.maximum(a, 0), np.maximum(b, 0)) + np.minimum(np.maximum(a, b), 0) - 0.10


def pill(p):
    return rbox(p, (0, 0, 0), (0.42, 0.17, 0.16), 0.15)


def touchpad(p):
    slab = rbox(p, (0, 1.95, 1.0), (1.78, 1.02, 0.5), 0.2)
    return smax(slab, blank(p) - 0.035, 0.04)


# ---------- surface nets ----------
def mesh(f, low, high, cell):
    low, high = np.asarray(low, float), np.asarray(high, float)
    n = np.ceil((high - low) / cell).astype(int) + 1
    axes = [low[i] + np.arange(n[i]) * cell for i in range(3)]
    v = np.empty(n)
    for start in range(0, n[0], 24):  # in slices, for the memory
        some = np.stack(np.meshgrid(axes[0][start:start + 24], axes[1], axes[2], indexing="ij"), axis=-1)
        v[start:start + 24] = f(some.reshape(-1, 3)).reshape(some.shape[:3])
    inside = v < 0
    corner = [(i, j, k) for i in (0, 1) for j in (0, 1) for k in (0, 1)]

    def cut(a, c):
        return a[tuple(slice(o, m - 1 + o) for o, m in zip(c, a.shape))]

    count = sum(cut(inside, c).astype(int) for c in corner)
    cells = (count > 0) & (count < 8)
    ids = np.full(cells.shape, -1)
    ids[cells] = np.arange(cells.sum())

    total, hits = np.zeros((cells.sum(), 3)), np.zeros(cells.sum())
    for a in corner:
        for ax in range(3):
            if a[ax]:
                continue
            b = tuple(1 if i == ax else a[i] for i in range(3))
            va, vb = cut(v, a)[cells], cut(v, b)[cells]
            cross = (va < 0) != (vb < 0)
            t = np.where(cross, va / np.where(cross, va - vb, 1), 0)
            pos = np.tile(np.array(a, float), (len(t), 1))
            pos[:, ax] = t
            total += pos * cross[:, None]
            hits += cross
    points = low + (np.argwhere(cells) + total / hits[:, None]) * cell

    quads = []
    for ax in range(3):
        u, w = (ax + 1) % 3, (ax + 2) % 3
        sl_a = [slice(None)] * 3
        sl_b = [slice(None)] * 3
        sl_a[ax], sl_b[ax] = slice(0, -1), slice(1, None)
        a, b = inside[tuple(sl_a)], inside[tuple(sl_b)]
        e = np.argwhere(a != b)
        e = e[(e[:, u] > 0) & (e[:, w] > 0) & (e[:, u] < n[u] - 1) & (e[:, w] < n[w] - 1)]
        out = a[tuple(e.T)]

        def at(du, dw):
            c = e.copy()
            c[:, u] -= du
            c[:, w] -= dw
            return ids[tuple(c.T)]

        q = np.column_stack([at(1, 1), at(0, 1), at(0, 0), at(1, 0)])
        q[~out] = q[~out][:, ::-1]
        quads.append(q)
    quads = np.vstack(quads)
    return *onto(f, points, cell), np.vstack([quads[:, [0, 1, 2]], quads[:, [0, 2, 3]]])


def onto(f, points, cell):
    """Slides points that are close to a surface exactly onto it, and says which way it faces there."""
    def gradient(f, p, h):
        g = np.empty_like(p)
        for i in range(3):
            step = np.zeros(3)
            step[i] = h
            g[:, i] = f(p + step) - f(p - step)
        steep = np.maximum(np.linalg.norm(g, axis=1, keepdims=True), 1e-9)
        return g / steep, steep[:, 0] / (2 * h)

    for _ in range(3):
        way, steep = gradient(f, points, cell * 0.12)
        points = points - way * np.clip(f(points) / np.maximum(steep, 0.5), -cell / 2, cell / 2)[:, None]
    normals = gradient(f, points, cell * 0.3)[0]
    face = getattr(f, "face", None)
    if face:
        on = np.abs(face(points)) < 0.02
        normals[on] = gradient(face, points[on], cell * 0.3)[0]
    return points, normals


# ---------- the lathe ----------
def arc(cx, cz, r, start, end, n=7):
    """Points on a part of a circle, in (radius, height); angles in degrees, 0 is outwards, 90 is up."""
    t = np.radians(np.linspace(start, end, n))
    return [(cx + r * np.cos(a), cz + r * np.sin(a)) for a in t]


def lathe(profile, around=96):
    """Turns a line around the z axis. profile: (radius, height) from the outside below to the middle on top."""
    line = np.array(profile, float)
    along_ = np.gradient(line, axis=0)
    out = np.column_stack([along_[:, 1], -along_[:, 0]])
    out /= np.maximum(np.linalg.norm(out, axis=1, keepdims=True), 1e-9)
    a = np.linspace(0, 2 * np.pi, around, endpoint=False)
    c, s = np.cos(a), np.sin(a)
    points = np.stack([line[:, 0, None] * c, line[:, 0, None] * s, np.repeat(line[:, 1, None], around, 1)], -1).reshape(-1, 3)
    normals = np.stack([out[:, 0, None] * c, out[:, 0, None] * s, np.repeat(out[:, 1, None], around, 1)], -1).reshape(-1, 3)
    i, j = np.meshgrid(np.arange(len(line) - 1), np.arange(around), indexing="ij")
    k = (j + 1) % around
    p, q, r, t = i * around + j, i * around + k, (i + 1) * around + k, (i + 1) * around + j
    tris = np.concatenate([np.stack([p, q, r], -1).reshape(-1, 3), np.stack([p, r, t], -1).reshape(-1, 3)])
    return points, normals, tris


def button():
    """A clear dome, a centimetre across."""
    dome = [(r, 0.30 + 0.115 * (1 - (r / 0.47) ** 2)) for r in np.linspace(0.47, 0, 7)]
    return lathe([(0.535, -0.5), (0.535, 0.0), (0.535, 0.2), *arc(0.455, 0.22, 0.08, 0, 72, 5), *dome], 56)


def stick():
    """The cap: a flat rim with grip, and a hollow for the thumb. The neck goes down to the ball it turns on."""
    hollow = [(r, 1.70 - 0.105 * (1 - (r / 0.66) ** 2)) for r in np.linspace(0.66, 0, 7)]
    neck = [(0.50, 0.70), (0.45, 0.95), (0.45, 1.18), *arc(0.60, 1.18, 0.15, 180, 90, 6)[1:], (0.78, 1.33)]
    rim = [*arc(0.84, 1.42, 0.09, -90, 0, 6), (0.93, 1.52), (0.93, 1.60), *arc(0.84, 1.61, 0.09, 0, 90, 7), (0.76, 1.70), (0.70, 1.702)]
    return lathe([*neck, *rim, *hollow], 84)


def skirt():
    """The ball under the cap, which closes the hole whichever way the stick leans."""
    return lathe([(1.30 * np.cos(a), -0.28 + 1.30 * np.sin(a)) for a in np.radians(np.linspace(-8, 90, 13))], 56)


def ring():
    """Polished metal around the hole of a stick."""
    r = WELL + 0.07
    return lathe([(r + 0.085 * np.cos(a), 0.012 + 0.075 * np.sin(a)) for a in np.radians(np.linspace(-40, 205, 11))], 84)


def sleeve():
    """The wall of that hole."""
    return lathe([(WELL + 0.02, 0.03), (WELL, 0.0), (WELL, -0.5), (WELL, -1.6)], 64)


def socket():
    """The dark rim that a button sits in."""
    return lathe([(0.705, -0.03), (0.700, 0.004), *arc(0.660, 0.006, 0.036, 20, 90, 5), (0.615, 0.040), *arc(0.605, 0.008, 0.032, 95, 178, 5), (0.572, -0.08), (0.572, -0.5)], 48)


def mode_button():
    return lathe([(0.27, -0.2), (0.27, 0.08), *arc(0.21, 0.09, 0.06, 0, 80, 5), (0.15, 0.158), (0.0, 0.162)], 32)


def lamp():
    return lathe([(0.10 * np.cos(a), 0.075 * np.sin(a)) for a in np.radians(np.linspace(-10, 90, 9))], 28)


BODY = ((-8.7, -7.3, -3.9), (8.7, 4.2, 2.0))
SHOULDER = (2.4, 2.6, -0.7), (7.7, 4.6, 1.3)
TRIGGER = (3.4, 1.4, -4.0), (6.7, 5.6, 0.2)


def mirrored(low, high):
    return (-high[0], *low[1:]), (-low[0], *high[1:])


NETS = {
    "front_sym": (front("sym"), *BODY, 0.098),
    "front_asym": (front("asym"), *BODY, 0.098),
    "back": (back, *BODY, 0.135),
    "l1": (bumper(-1), *mirrored(*SHOULDER), 0.075),
    "r1": (bumper(1), *SHOULDER, 0.075),
    "l2": (trigger(-1), *mirrored(*TRIGGER), 0.085),
    "r2": (trigger(1), *TRIGGER, 0.085),
    "dpad": (dpad, (-1.5, -1.5, -0.7), (1.5, 1.5, 0.6), 0.058),
    "pill": (pill, (-0.55, -0.3, -0.3), (0.55, 0.3, 0.3), 0.034),
    "touchpad": (touchpad, (-2, 0.8, 0.3), (2, 3.1, 1.6), 0.075),
}
TURNED = {"face": button, "socket": socket, "stick": stick, "skirt": skirt, "ring": ring, "sleeve": sleeve, "mode": mode_button, "lamp": lamp}
# How many triangles are left of those. Fewer are quicker to draw, as long as they are not smaller than a pixel.
GOALS = {"front_sym": 28000, "front_asym": 28000, "back": 10000, "l1": 1800, "r1": 1800, "l2": 2200, "r2": 2200, "pill": 700, "touchpad": 2200}
# Coarse ones that only throw shadows; the other parts are small enough themselves.
COARSE = {"shade_sym": (blank_with("sym"), *BODY, 0.24), "shade_asym": (blank_with("asym"), *BODY, 0.24)}


def thinned(points, light, tris, goal):
    """The same shape with fewer, larger triangles: again and again the ends of the edges that matter
    least are put together. An edge matters when the surface bends there, or when its light changes."""
    points, light, stuck = points.copy(), light.copy(), np.zeros(len(points), bool)
    size = np.ptp(points, axis=0).max()
    while len(tris) > goal:
        a, b, c = points[tris].transpose(1, 0, 2)
        n = np.cross(b - a, c - a)
        area = np.linalg.norm(n, axis=1)
        n /= np.maximum(area, 1e-12)[:, None]
        plane = np.column_stack([n, -(n * a).sum(1)])
        q = np.einsum("i,ij,ik->ijk", area, plane, plane).reshape(-1, 16)
        sums = np.stack([np.bincount(tris.ravel(), np.repeat(q[:, i], 3), len(points)) for i in range(16)], 1).reshape(-1, 4, 4)
        edges = np.sort(np.concatenate([tris[:, [0, 1]], tris[:, [1, 2]], tris[:, [2, 0]]]), axis=1)
        edges, times = np.unique(edges[:, 0] * len(points) + edges[:, 1], return_counts=True)
        edges = np.column_stack([edges // len(points), edges % len(points)])
        open_ = np.zeros(len(points), bool)
        open_[edges[times == 1].ravel()] = True   # the border of an open part stays where it is
        u, v = edges.T
        both, far = sums[u] + sums[v], np.linalg.norm(points[u] - points[v], axis=1)
        middle = (points[u] + points[v]) / 2
        with_ = np.stack([np.column_stack([w, np.ones(len(w))]) for w in (points[u], points[v], middle)])
        bends = np.einsum("wei,eij,wej->we", with_, both, with_)
        best = bends.argmin(0)
        cost = bends.min(0) + 2e-3 * (np.abs(light[u] - light[v]).sum(1) * far) ** 2 + 1e-7 * far ** 2 * size
        cost[open_[u] | open_[v] | stuck[u] & stuck[v]] = np.inf
        rank = np.empty(len(edges))
        rank[np.argsort(cost, kind="stable")] = np.arange(len(edges))
        rank[~np.isfinite(cost)] = np.inf
        least = np.full(len(points), np.inf)
        for _ in range(2):  # an edge may go when none in its neighbourhood matters less
            low = np.minimum(rank if _ == 0 else np.minimum(least[u], least[v]), np.inf)
            next_ = np.full(len(points), np.inf)
            np.minimum.at(next_, u, low)
            np.minimum.at(next_, v, low)
            least = next_
        go = (rank <= least[u]) & (rank <= least[v]) & (rank < 0.35 * len(edges))
        go &= rank < np.sort(rank[go])[min(go.sum(), max(1, (len(tris) - goal) // 2 + 1)) - 1] + 1 if go.any() else go
        if not go.any():
            break
        u, v, best = u[go], v[go], best[go]
        moved, bright, to = points.copy(), light.copy(), np.arange(len(points))
        moved[u] = np.where((best == 0)[:, None], points[u], np.where((best == 1)[:, None], points[v], middle[go]))
        bright[u] = np.where((best == 0)[:, None], light[u], np.where((best == 1)[:, None], light[v], (light[u] + light[v]) / 2))
        to[v] = u
        after = to[tris]
        a, b, c = moved[after].transpose(1, 0, 2)
        turned = np.cross(b - a, c - a)
        alive = (after[:, 0] != after[:, 1]) & (after[:, 1] != after[:, 2]) & (after[:, 2] != after[:, 0])
        bad = alive & ((turned * n).sum(1) < 0.2 * np.linalg.norm(turned, axis=1))  # it would fold over
        keep = np.zeros(len(points), bool)
        keep[after[bad].ravel()] = True
        back_ = keep[u]
        to[v[back_]] = v[back_]
        moved[u[back_]], bright[u[back_]] = points[u[back_]], light[u[back_]]
        stuck[u[back_]] = stuck[v[back_]] = True
        after = to[tris]
        alive = (after[:, 0] != after[:, 1]) & (after[:, 1] != after[:, 2]) & (after[:, 2] != after[:, 0])
        points, light, tris = moved, bright, after[alive]
        used = np.unique(tris)
        new = np.zeros(len(points), int)
        new[used] = np.arange(len(used))
        points, light, stuck, tris = points[used], light[used], stuck[used], new[tris]
    return points, light, tris


def tidy(tris, points, *more):
    """Neighbours one after the other: the graphics chip remembers the last few points it has worked out."""
    size = 4.5 * np.median(np.linalg.norm(points[tris[:, 0]] - points[tris[:, 1]], axis=1))
    middle = points[tris].mean(1)
    patch, fine = np.floor(middle / size).astype(int), np.floor(middle / size * 4).astype(int)
    tris = tris[np.lexsort((*fine.T, *patch.T))]
    _, first, new = np.unique(tris.ravel(), return_index=True, return_inverse=True)
    used = tris.ravel()[np.sort(first)]
    return np.argsort(np.argsort(first))[new].reshape(-1, 3), *(one[used] for one in (points, *more))


def build(name):
    return name, mesh(*({**NETS, **COARSE}[name])) if name not in TURNED else TURNED[name]()


def finished(name, points, normals, light, tris):
    """As few triangles as the shape needs, in a good order."""
    if name in GOALS:
        f, *_, cell = NETS[name]
        points, light, tris = thinned(points, np.hstack([light, normals * 0.7]), tris, GOALS[name])
        points, normals = onto(f, points, cell)
        light = light[:, :4]
        light[:, :3] /= np.maximum(np.linalg.norm(light[:, :3], axis=1, keepdims=True), 1e-6)
    return tidy(tris, points, normals, light)


# ---------- what each point can see ----------
CELL = 0.09   # of the grid that stands for the whole controller


def places(spots, layout):
    """Where each part is that has a place of its own: name -> [(mesh, place)]."""
    x, y, z = spots["mid"]
    stick_, arrows = spots["ls_" + layout], spots["dpad_" + layout]
    return [("dpad", arrows), ("stick", stick_), ("stick", spots["rs"]), ("skirt", stick_), ("skirt", spots["rs"]), ("pill", (x, y, z)), ("pill", (-x, y, z)),
            *(("face", np.add(spots["face"], (dx * STEP, dy * STEP, 0))) for dx, dy in ((0, 1), (1, 0), (0, -1), (-1, 0)))]


def solid(spots, layout):
    """The whole controller on a grid: distance to it, everywhere around. And the same without the two
    buttons in the middle: with a touchpad they are somewhere else."""
    low, high = np.array(BODY[0]) - 1.5, np.array(BODY[1]) + (1.5, 1.8, 2.2)
    n = np.ceil((high - low) / CELL).astype(int)
    axes = [low[i] + np.arange(n[i]) * CELL for i in range(3)]
    grid = np.stack(np.meshgrid(*axes, indexing="ij"), -1).reshape(-1, 3)
    d = np.full(len(grid), 9.0)
    body = shell(layout)

    def beside(f, low_, high_, p):
        """Far away from a part it is enough to know how far its box is, which is much quicker."""
        far = length(*np.maximum(np.maximum(np.array(low_) - p, p - np.array(high_)), 0).T)
        far[far < 1.5] = f(p[far < 1.5])
        return far
    for start in range(0, len(grid), 400_000):
        p = grid[start:start + 400_000]
        d[start:start + 400_000] = np.min([body(p), beside(bumper(1), *SHOULDER, p), beside(bumper(-1), *mirrored(*SHOULDER), p),
                                           beside(trigger(1), *TRIGGER, p), beside(trigger(-1), *mirrored(*TRIGGER), p)], axis=0)

    def rounded(p, at, r, low_, high_):
        q = p - np.asarray(at, float)
        a, b = length(q[:, 0], q[:, 1]) - r, np.abs(q[:, 2] - (low_ + high_) / 2) - (high_ - low_) / 2
        return length(np.maximum(a, 0), np.maximum(b, 0)) + np.minimum(np.maximum(a, b), 0)
    plain = d
    for name, at in sorted(places(spots, layout), key=lambda one: one[0] == "pill"):  # those come last
        if name == "pill" and plain is d:
            plain = d.copy()
        near = np.where(np.abs(grid - np.asarray(at, float)).max(axis=1) < 3.0)[0]
        p = grid[near]
        d[near] = np.minimum(d[near], {
            "dpad": lambda: dpad(p - np.asarray(at, float)), "pill": lambda: pill(p - np.asarray(at, float)), "face": lambda: rounded(p, at, 0.535, -0.5, 0.38),
            "stick": lambda: np.minimum(rounded(p, at, 0.93, 1.36, 1.68), rounded(p, at, 0.47, 0.6, 1.4)),
            "skirt": lambda: ball(p, np.add(at, (0, 0, -0.28)), 1.30)}[name]())
    return [(low, one.reshape(n).astype("f4")) for one in (d, plain)]


def look_up(field, p):
    low, d = field
    q = (p - low) / CELL
    i = np.clip(q.astype(int), 0, np.array(d.shape) - 2)
    f = np.clip(q - i, 0, 1).astype("f4")
    i, j, k = i.T
    a, b, c = f.T
    return ((d[i, j, k] * (1 - a) + d[i + 1, j, k] * a) * (1 - b) + (d[i, j + 1, k] * (1 - a) + d[i + 1, j + 1, k] * a) * b) * (1 - c) \
        + ((d[i, j, k + 1] * (1 - a) + d[i + 1, j, k + 1] * a) * (1 - b) + (d[i, j + 1, k + 1] * (1 - a) + d[i + 1, j + 1, k + 1] * a) * b) * c


RAYS, FAR = 72, 5.0


def seen(field, points, normals):
    """(which way most of the light comes from, how much there is: 0..1) for each point."""
    n = np.arange(RAYS) + 0.5
    up, turn = np.sqrt(1 - n / RAYS), np.pi * (1 + 5 ** 0.5) * n  # more rays towards the normal, as light counts more there
    side = np.sqrt(1 - up * up)
    rays = np.column_stack([side * np.cos(turn), side * np.sin(turn), up])
    helper = np.where(np.abs(normals[:, 2:3]) < 0.9, [[0.0, 0.0, 1.0]], [[1.0, 0.0, 0.0]])
    t = np.cross(helper, normals)
    t /= np.linalg.norm(t, axis=1, keepdims=True)
    b = np.cross(normals, t)
    way, free = np.zeros_like(points), np.zeros(len(points))
    for x, y, z in rays:
        ray = t * x + b * y + normals * z
        far, light = np.full(len(points), 0.10), np.ones(len(points), "f4")
        going = np.arange(len(points))
        for _ in range(26):
            d = look_up(field, points[going] + ray[going] * far[going, None])
            light[going] = np.minimum(light[going], np.clip(d * 9.0 / far[going], 0, 1))  # almost touching dims it, too
            far[going] += np.maximum(d, 0.05)
            going = going[(far[going] < FAR) & (light[going] > 0.02)]
            if not len(going):
                break
        way += ray * light[:, None]
        free += light
    size = np.linalg.norm(way, axis=1, keepdims=True)
    return np.where(size > 1e-3, way / np.maximum(size, 1e-3), normals), free / RAYS


def light_of(name, points, normals, spots, field):
    """The same for a part in its place, as four numbers for each point."""
    layout = "asym" if name == "front_asym" else "sym"
    at = dict(places(spots, layout)).get(name)
    at = {"mode": spots["analog"], "lamp": spots["lamp"], "ring": spots["rim"], "sleeve": spots["rim"], "socket": np.add(spots["face"], (-STEP, 0, 0))}.get(
        name, at if at is not None else (0, 0, 0))
    lift = {"ring": 0.03, "socket": 0.03}.get(name, 0.0)
    way, free = seen(field, points + np.asarray(at, float) + normals * lift, normals)
    return np.column_stack([way, free]).astype("f4")


def main():
    all_ = [*NETS, *TURNED, *COARSE]
    wanted = sys.argv[1:] or all_
    data = {k: v for k, v in np.load(OUT).items() if k.split(".")[0] in all_} if sys.argv[1:] else {}
    stick_z = FLOOR
    spots = {"face": [*CLUSTER, top_z(*CLUSTER)], "rs": [*STICK, stick_z], "rim": [*STICK, RIM]}
    for name, (ls, dp) in LAYOUT.items():
        spots["ls_" + name] = [*ls, stick_z]
        spots["dpad_" + name] = [*dp, RIM - 0.04 if name == "asym" else top_z(*dp)]
        spots["rim_" + name] = [*ls, RIM]
    for name, (x, y) in {"mid": (1.05, 1.0), "mid_ps": (2.66, 2.5), "logo": (0, 2.15), "analog": (0, -0.75), "lamp": (0, -0.05),
                         "analog_ps": (0, -1.1), "lamp_ps": (0, -0.42)}.items():
        spots[name] = [x, y, top_z(x, y)]
    with ProcessPoolExecutor(5) as pool:
        parts = dict(pool.map(build, wanted))
        (sym, padless), (asym, _) = pool.map(solid, [spots] * 2, ("sym", "asym"))
        fields = {"front_asym": asym, "touchpad": padless}
        jobs = [(name, i) for name in parts if name not in COARSE for i in range(0, len(parts[name][0]), 6000)]
        some = pool.map(light_of, [n for n, _ in jobs], [parts[n][0][i:i + 6000] for n, i in jobs], [parts[n][1][i:i + 6000] for n, i in jobs],
                        [spots] * len(jobs), [fields.get(n, sym) for n, _ in jobs])
        light = {}
        for (name, _), one in zip(jobs, some):
            light.setdefault(name, []).append(one)
        names = list(light)
        done = pool.map(finished, names, [parts[n][0] for n in names], [parts[n][1] for n in names], [np.vstack(light[n]).astype(float) for n in names],
                        [parts[n][2] for n in names])
        for name, (tris, points, normals, seen_) in zip(names, done):
            assert tris.max() < len(points) and np.isfinite(normals).all(), name
            data[name + ".v"], data[name + ".a"], data[name + ".i"] = np.hstack([points, normals]).astype("f4"), seen_.astype("f4"), tris.astype("u4")
            print(f"{name:12} {len(points):7} points {len(tris):7} triangles", flush=True)
    for name in COARSE:
        if name in parts:
            tris, points = tidy(parts[name][2], parts[name][0])
            data[name + ".v"], data[name + ".i"] = points.astype("f4"), tris.astype("u4")
    for name, xyz in spots.items():
        data["at." + name] = np.array(xyz, "f4")
    OUT.parent.mkdir(parents=True, exist_ok=True)
    np.savez_compressed(OUT, **data)
    print(OUT.name, OUT.stat().st_size // 1024, "KB")


if __name__ == "__main__":
    main()
