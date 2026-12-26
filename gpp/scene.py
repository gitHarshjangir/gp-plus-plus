"""Draws the 3D controller in its studio, and the glass panes that words stand on.
Knows OpenGL (through moderngl), knows nothing of Qt."""

from __future__ import annotations

import math
from dataclasses import dataclass, field
from pathlib import Path
from typing import NamedTuple

import moderngl
import numpy as np

from .shaders import BACK_FS, BLUR_FS, DEPTH_FS, HALO_FS, HALO_VS, PANE_FS, PANE_VS, SCREEN_VS, SOLID_FS, SOLID_VS

ASSETS = Path(__file__).resolve().parent / "assets"


# What a part has besides its material; shaders.py draws it.
KINDS = {"plain": 0, "shell": 1, "gem": 2, "cap": 3, "arrows": 4}


class Stuff(NamedTuple):
    """What a part is made of."""

    color: tuple
    rough: float         # 0 a mirror .. 1 chalk
    coat: float = 0.0    # how much clear lacquer is on it
    metal: float = 0.0
    kind: str = "plain"


BODY = Stuff((0.0195, 0.0200, 0.0240), 0.46, 0.0, kind="shell")
GLOSS = Stuff((0.0070, 0.0072, 0.0085), 0.30, 0.55)
ARROWS = GLOSS._replace(rough=0.26, kind="arrows")
RUBBER = Stuff((0.0120, 0.0122, 0.0135), 0.60, kind="cap")
PIANO = Stuff((0.0050, 0.0050, 0.0060), 0.14)
GOLD_RING = Stuff((0.98, 0.70, 0.36), 0.17, metal=1.0)
SATIN = Stuff((0.0085, 0.0087, 0.0100), 0.52, 0.12)
LENS = Stuff((0.20, 0.012, 0.016), 0.2, 1.0)
GEMS = {  # the same colour always means the same job
    "face_up": Stuff((0.004, 0.46, 0.20), 0.30, 1.0, kind="gem"),
    "face_right": Stuff((0.80, 0.020, 0.030), 0.30, 1.0, kind="gem"),
    "face_left": Stuff((0.015, 0.14, 0.95), 0.30, 1.0, kind="gem"),
    "face_down": Stuff((0.98, 0.42, 0.006), 0.30, 1.0, kind="gem"),
}
GLOW = {
    "face_up": (0.10, 1.0, 0.50),
    "face_right": (1.0, 0.16, 0.12),
    "face_left": (0.18, 0.46, 1.0),
    "face_down": (1.0, 0.62, 0.05),
    "lamp": (1.0, 0.05, 0.03),
    "analog": (1.0, 0.45, 0.05),
}
GLOW_OTHER = (0.13, 0.36, 1.0)
GOLD = (1.0, 0.60, 0.16)    # of the pane that is chosen, which lights the room
BAR = (1.0, 0.50, 0.10)     # the two thin lights on the front
INK = (0.95, 0.68, 0.36)    # the name on the front, printed in metal
STEP = 1.02                 # from the middle of the four buttons to each of them
DPAD = {"dpad_up": (0, 1), "dpad_right": (1, 0), "dpad_down": (0, -1), "dpad_left": (-1, 0)}

# Every part flies in from "away" (cm) and lands at its own moment (0..1).
FLY = {
    "back": ((0, 0, -15), 0.00), "front": ((0, 0, 15), 0.08),
    "l2": ((-6, 13, -5), 0.30), "r2": ((6, 13, -5), 0.34),
    "l1": ((-5, 12, 3), 0.38), "r1": ((5, 12, 3), 0.42),
    "ls": ((-9, -5, 15), 0.46), "rs": ((9, -5, 15), 0.50),
    "dpad": ((-13, 3, 14), 0.54), "touchpad": ((0, 9, 14), 0.54),
    "mid_left": ((-3, 5, 16), 0.58), "mid_right": ((3, 5, 16), 0.60),
    "analog": ((0, -6, 16), 0.60), "lamp": ((0, 6, 17), 0.62),
    "face_up": ((3, 11, 14), 0.62), "face_right": ((13, 3, 14), 0.65),
    "face_down": ((3, -9, 14), 0.68), "face_left": ((-3, 3, 19), 0.71),
}
LANDING = 0.29  # share of the intro one part needs to fly in


def perspective(fov, aspect, near, far):
    f = 1 / math.tan(math.radians(fov) / 2)
    m = np.zeros((4, 4), "f4")
    m[0, 0], m[1, 1] = f / aspect, f
    m[2, 2], m[2, 3] = (far + near) / (near - far), 2 * far * near / (near - far)
    m[3, 2] = -1
    return m


def look_at(eye, target, up=(0, 1, 0)):
    eye, target = np.asarray(eye, "f4"), np.asarray(target, "f4")
    z = (eye - target) / np.linalg.norm(eye - target)
    x = np.cross(up, z)
    x /= np.linalg.norm(x)
    m = np.eye(4, dtype="f4")
    m[:3, :3] = np.stack([x, np.cross(z, x), z])
    m[:3, 3] = -m[:3, :3] @ eye
    return m


def ortho(half, near, far):
    m = np.eye(4, dtype="f4")
    m[0, 0] = m[1, 1] = 1 / half
    m[2, 2], m[2, 3] = -2 / (far - near), -(far + near) / (far - near)
    return m


def move(x, y, z):
    m = np.eye(4, dtype="f4")
    m[:3, 3] = (x, y, z)
    return m


def turn(axis, angle):
    c, s = math.cos(angle), math.sin(angle)
    m = np.eye(4, dtype="f4")
    a, b = [(1, 2), (2, 0), (0, 1)][axis]
    m[a, a] = m[b, b] = c
    m[a, b], m[b, a] = -s, s
    return m


def ease(t):
    """Fast start, soft landing with a very small overshoot."""
    t = min(1.0, max(0.0, t)) - 1
    return 1 + 1.9 * t ** 3 + 0.9 * t ** 2


class Pane(NamedTuple):
    """A sheet of smoked glass, in pixels of the window. gold: 0 glass .. 1 the chosen one."""

    x: float
    y: float
    width: float
    height: float
    radius: float
    opacity: float = 1.0
    gold: float = 0.0
    dark: float = 0.5     # how strongly it is tinted
    lift: float = 1.0     # how much shadow it throws
    touch: tuple = (0.0, 0.0, 1.0)  # where in it a wave of light started, and how far that has spread


@dataclass
class View:
    """Everything the picture depends on."""

    look: str = "generic"                      # generic, xbox or ps
    light: bool = False                        # the real one has an Analog button and a light
    built: float = 1.0                         # 0 parts apart .. 1 assembled
    yaw: float = 0.0
    pitch: float = 0.0
    distance: float = 27.0
    shift: tuple = (0.0, 0.0)                  # model centre on screen, -1..1
    glow: dict = field(default_factory=dict)   # control -> 0..1
    press: dict = field(default_factory=dict)  # control -> 0..1
    ls: tuple = (0.0, 0.0)
    rs: tuple = (0.0, 0.0)
    time: float = 0.0                          # the colours of the room drift very slowly

    @property
    def analog(self):
        """The model shows the Analog button and its light."""
        return self.look == "generic" or self.look == "ps" and self.light


class Scene:
    def __init__(self, ctx, decals=None):
        """decals: (width, height, bytes, {name: (u0, v0, u1, v1)}), one byte per pixel."""
        self.ctx = ctx
        self.solid = ctx.program(vertex_shader=SOLID_VS, fragment_shader=SOLID_FS)
        self.depth = ctx.program(vertex_shader=SOLID_VS, fragment_shader=DEPTH_FS)
        quad = ctx.buffer(np.array([-1, -1, 1, -1, -1, 1, 1, 1], "f4"))

        def sheet(vertex, fragment):
            program = ctx.program(vertex_shader=vertex, fragment_shader=fragment)
            return program, ctx.vertex_array(program, [(quad, "2f", "in_pos")])
        self.back, self.back_quad = sheet(SCREEN_VS, BACK_FS)
        self.blur, self.blur_quad = sheet(SCREEN_VS, BLUR_FS)
        self.halo, self.halo_quad = sheet(HALO_VS, HALO_FS)
        self.pane, self.pane_quad = sheet(PANE_VS, PANE_FS)
        self.canvas = self.soft = None

        studio = np.load(ASSETS / "studio.npz")
        light = studio["mirror"]
        self.studio = ctx.texture3d(light.shape[2::-1], 3, light.tobytes(), dtype="f2", alignment=1)
        self.studio.filter = moderngl.LINEAR, moderngl.LINEAR
        self.studio.repeat_x = self.studio.repeat_y = self.studio.repeat_z = False
        self.solid["u_matt"].write(studio["matt"].astype("f4").tobytes())
        self.key = studio["key"]
        size = studio["grain"].shape[0]
        self.grain = ctx.texture((size, size), 2, studio["grain"].tobytes(), alignment=1)
        self.grain.build_mipmaps()
        self.grain.filter = moderngl.LINEAR_MIPMAP_LINEAR, moderngl.LINEAR
        self.grain.anisotropy = 4.0

        data = np.load(ASSETS / "models.npz")
        self.at = {k[3:]: data[k] for k in data.files if k.startswith("at.")}
        self.meshes, self.shadows = {}, {}
        for name in {k[:-2] for k in data.files if k.endswith(".v")}:
            if name.startswith("shade"):  # a rough body that only throws shadows
                points, corners = (ctx.buffer(data[name + end].tobytes()) for end in (".v", ".i"))
                self.shadows[name] = ctx.vertex_array(self.depth, [(points, "3f", "in_pos")], corners)
                continue
            points, seen, corners = (ctx.buffer(data[name + end].tobytes()) for end in (".v", ".a", ".i"))
            self.meshes[name] = ctx.vertex_array(
                self.solid, [(points, "3f 3f", "in_pos", "in_normal"), (seen, "4f", "in_seen")], corners)
            self.shadows[name] = ctx.vertex_array(self.depth, [(points, "3f 12x", "in_pos")], corners)

        self.shadow_map = ctx.depth_texture((1536, 1536))
        self.shadow_map.compare_func = "<="
        self.shadow_map.repeat_x = self.shadow_map.repeat_y = False
        self.shadow_fbo = ctx.framebuffer(depth_attachment=self.shadow_map)
        self.decal_uv = {}
        if decals:
            w, h, pixels, self.decal_uv = decals
            self.decal = ctx.texture((w, h), 1, pixels, alignment=1)
            self.decal.build_mipmaps()
            self.decal.anisotropy = 8.0

    # ---------- where things are ----------
    def spot(self, control, look):
        """Resting place of a control, in the controller's own coordinates."""
        layout = "asym" if look == "xbox" else "sym"
        if control.startswith("face_"):
            step = {"up": (0, 1), "right": (1, 0), "down": (0, -1), "left": (-1, 0)}[control[5:]]
            return self.at["face"] + np.array([step[0] * STEP, step[1] * STEP, 0], "f4")
        if control.startswith("dpad"):
            dx, dy = DPAD.get(control, (0, 0))
            return self.at["dpad_" + layout] + np.array([dx * 0.95, dy * 0.95, 0], "f4")
        if control.startswith("ls"):
            return self.at["ls_" + layout]
        if control.startswith("rs"):
            return self.at["rs"]
        if control in ("analog", "lamp"):
            return self.at[control + ("_ps" if look == "ps" else "")]
        if control.startswith("mid"):
            x, y, z = self.at["mid_ps" if look == "ps" else "mid"]
            return np.array([-x if control == "mid_left" else x, y, z + 0.02], "f4")
        side = -1 if control[0] == "l" else 1
        return np.array([side * 5.0, 3.32, 0.55] if control[1] == "1" else [side * 5.02, 4.15, -1.5], "f4")

    def body_matrix(self, view):
        return turn(0, view.pitch) @ turn(1, view.yaw) @ move(0, 1.1, 0)

    def camera(self, view, aspect):
        eye = np.array([0, 0, view.distance], "f4")
        lens = perspective(30, aspect, 4, 90)
        lens[0, 2], lens[1, 2] = -view.shift[0], -view.shift[1]
        return eye, lens @ look_at(eye, (0, 0, 0))

    def project(self, control, view, aspect):
        """Screen position of a control as (x, y) in -1..1, and its depth."""
        lift = 1.55 if control[:2] in ("ls", "rs") else 0.3
        p = np.append(self.spot(control, view.look) + (0, 0, lift), 1)
        _, vp = self.camera(view, aspect)
        q = vp @ (self.body_matrix(view) @ p)
        return q[0] / q[3], q[1] / q[3], q[3]

    # ---------- the parts to draw ----------
    def parts(self, view):
        """Yields (mesh, matrix, stuff, control, decal)."""
        layout = "asym" if view.look == "xbox" else "sym"
        p = view.press

        def fly(name):
            away, start = FLY[name]
            left = 1 - ease((view.built - start) / LANDING)
            m = move(*(np.array(away) * left))
            return m @ turn(2, left * 0.9) @ turn(1, left * 1.2) if left else m

        def hold(name):
            return p.get(name, 0.0)

        logo = ("logo", (*self.at["logo"][:2], 1.12, 0.35), INK)
        yield "back", fly("back"), BODY, None, None
        yield "front_" + layout, fly("front"), BODY, None, logo if view.look != "ps" else None
        for name in ("rim_" + layout, "rim"):
            yield "ring", fly("front") @ move(*self.at[name]), GOLD_RING, None, None
            yield "sleeve", fly("front") @ move(*self.at[name]), PIANO, None, None
        for name in GEMS:
            yield "socket", fly("front") @ move(*self.spot(name, view.look)), PIANO, None, None
        for side in "lr":
            yield side + "2", fly(side + "2") @ move(0, -0.12 * hold(side + "2"), 0.22 * hold(side + "2")), SATIN, side + "2", None
            yield side + "1", fly(side + "1") @ move(0, -0.07 * hold(side + "1"), 0), GLOSS, side + "1", None
        if view.look == "ps":
            yield "touchpad", fly("touchpad"), SATIN, None, logo
        if view.analog:  # the Analog button of cheap USB pads, and its light
            x, y, z = self.spot("analog", view.look)
            yield "mode", fly("analog") @ move(x, y, z - 0.08 * hold("analog")), GLOSS, "analog", None
            x, y, z = self.spot("lamp", view.look)
            yield "lamp", fly("lamp") @ move(x, y, z), LENS, "lamp", None
        for name in ("mid_left", "mid_right"):
            x, y, z = self.spot(name, view.look)
            tall = turn(2, math.pi / 2) if view.look == "ps" else np.eye(4, dtype="f4")
            yield "pill", fly(name) @ move(x, y, z - 0.08 * hold(name)) @ tall, GLOSS, name, None

        x, y, z = self.spot("dpad", view.look)
        tilt_x = hold("dpad_down") - hold("dpad_up")
        tilt_y = hold("dpad_right") - hold("dpad_left")
        any_dpad = max(hold(d) for d in DPAD)
        yield "dpad", fly("dpad") @ move(x, y, z - 0.05 * any_dpad) @ turn(0, tilt_x * 0.09) @ turn(1, tilt_y * 0.09), ARROWS, "dpad", None
        for name, gem in GEMS.items():
            x, y, z = self.spot(name, view.look)
            yield "face", fly(name) @ move(x, y, z - 0.16 * hold(name)), gem, name, \
                (view.look + "_" + name[5:], (0, 0, 0.36, 0.36), (0.92, 0.92, 0.95))
        for name, (sx, sy) in (("ls", view.ls), ("rs", view.rs)):
            x, y, z = self.spot(name, view.look)
            place = fly(name) @ move(x, y, z - 0.14 * hold(name)) @ turn(0, -sy * 0.36) @ turn(1, sx * 0.36)
            yield "skirt", place, PIANO, None, None
            yield "stick", place, RUBBER, name, None

    # ---------- drawing ----------
    def draw_scaled(self, target, size, view, scale, panes=(), ratio=1.0):
        """Draws the model at a lower resolution and stretches it, for slow graphics; the room
        and the panes are always sharp. ratio: pixels for one unit of a pane."""
        ctx, small = self.ctx, (max(1, round(size[0] * scale)), max(1, round(size[1] * scale)))
        if self.canvas is None or self.canvas[0] != small:
            for thing in self.canvas[1:] if self.canvas else ():
                thing.release()
            color, depth = ctx.renderbuffer(small, 4, samples=4), ctx.depth_renderbuffer(small, samples=4)
            image = ctx.texture(small, 4)
            image.repeat_x = image.repeat_y = False
            self.canvas = (small, ctx.framebuffer(color, depth), ctx.framebuffer(image), image, color, depth)
        _, smooth, flat, image, *_ = self.canvas
        lamp = self._lamp(size, panes, ratio)
        self.draw(smooth, small, view, lamp)
        ctx.copy_framebuffer(flat, smooth)
        ctx.disable(moderngl.DEPTH_TEST | moderngl.CULL_FACE | moderngl.BLEND)
        if panes:
            self._soften(image, size, view, lamp)
        target.use()
        ctx.viewport = (0, 0, *size)
        self._room(image, size, view, lamp)
        if panes:
            self._panes(size, panes, ratio)

    @staticmethod
    def _lamp(size, panes, ratio):
        """The chosen pane is a light in the room: where it is (-1..1), and how bright."""
        for p in panes:
            if p.gold > 0.01:
                return ((p.x + p.width / 2) * ratio / size[0] * 2 - 1, 1 - (p.y + p.height / 2) * ratio / size[1] * 2, p.gold * p.opacity)
        return 0.0, -1.0, 0.0

    def _room(self, image, size, view, lamp):
        """The studio behind the model, and the model in it."""
        b = self.back
        image.use(0)
        b["u_image"] = 0
        b["u_center"], b["u_aspect"], b["u_time"], b["u_lamp"] = view.shift, size[0] / max(1, size[1]), view.time, lamp
        b["u_scale"], b["u_floor"] = 27.0 / view.distance, ease((view.built - 0.05) / 0.5)
        self.back_quad.render(moderngl.TRIANGLE_STRIP)

    def _soften(self, image, size, view, lamp):
        """What the glass shows: the same picture, small and blurred."""
        ctx, small = self.ctx, (max(8, size[0] // 8), max(8, size[1] // 8))
        if self.soft is None or self.soft[0] != small:
            for thing in self.soft[1:] if self.soft else ():
                thing.release()
            pair = [ctx.texture(small, 4) for _ in range(2)]
            for t in pair:
                t.repeat_x = t.repeat_y = False
            self.soft = (small, *(ctx.framebuffer(t) for t in pair), *pair)
        _, one, two, first, second = self.soft
        ctx.viewport = (0, 0, *small)
        image.build_mipmaps(max_level=3)
        image.filter = moderngl.LINEAR_MIPMAP_LINEAR, moderngl.LINEAR
        one.use()
        self._room(image, size, view, lamp)
        for source, into, way in ((first, two, (1.0, 0.0)), (second, one, (0.0, 1.0))):
            into.use()
            source.use(0)
            self.blur["u_image"] = 0
            self.blur["u_step"] = way[0] / small[0], way[1] / small[1]
            self.blur_quad.render(moderngl.TRIANGLE_STRIP)

    def _panes(self, size, panes, ratio):
        ctx, u = self.ctx, self.pane
        ctx.enable(moderngl.BLEND)
        ctx.blend_func = moderngl.ONE, moderngl.ONE_MINUS_SRC_ALPHA
        self.soft[3].use(0)
        u["u_behind"], u["u_screen"], u["u_unit"] = 0, size, ratio
        for p in panes:
            u["u_box"] = p.x * ratio, p.y * ratio, p.width * ratio, p.height * ratio
            u["u_radius"], u["u_opacity"], u["u_gold"] = min(p.radius, p.width / 2, p.height / 2) * ratio, p.opacity, p.gold
            u["u_dark"], u["u_lift"], u["u_touch"] = p.dark, p.lift, (p.touch[0] * ratio, p.touch[1] * ratio, p.touch[2])
            self.pane_quad.render(moderngl.TRIANGLE_STRIP)
        ctx.disable(moderngl.BLEND)

    def draw(self, target, size, view, lamp=(0.0, 0.0, 0.0)):
        """Only the model, on a transparent ground."""
        ctx = self.ctx
        aspect = size[0] / max(1, size[1])
        body = self.body_matrix(view)
        eye, vp = self.camera(view, aspect)
        light = ortho(11, 5, 60) @ look_at(self.key * 30, (0, 0, 0))
        parts = [(mesh, body @ m, *rest) for mesh, m, *rest in self.parts(view)]

        ctx.disable(moderngl.BLEND)
        ctx.enable(moderngl.DEPTH_TEST | moderngl.CULL_FACE)
        ctx.front_face, ctx.cull_face = "ccw", "back"
        self.shadow_fbo.use()
        self.shadow_fbo.clear(depth=1.0)
        self.depth["u_vp"].write(light.T.tobytes())
        for mesh, m, *_ in parts:
            mesh = mesh.replace("front", "shade")
            if mesh not in ("back", "sleeve", "socket", "skirt"):  # hidden in the shadow of others
                self.depth["u_model"].write(m.T.tobytes())
                self.shadows[mesh].render()

        target.use()
        ctx.viewport = (0, 0, *size)
        target.clear(0.0, 0.0, 0.0, 0.0, depth=1.0)

        glows = [(c, a) for c, a in view.glow.items() if a > 0.01][:19]
        spots, colors = np.zeros((20, 4), "f4"), np.zeros((20, 3), "f4")
        for i, (c, a) in enumerate(glows):
            p = self.spot(c, view.look) + np.array([0, 0, 2.0 if c in ("ls", "rs") else 0.7], "f4")
            spots[i] = [*(body @ np.append(p, 1))[:3], a]
            colors[i] = GLOW.get(c, GLOW_OTHER)
        n = len(glows)
        if lamp[2] > 0.01:  # the chosen pane, a little in front of the model
            half = view.distance * math.tan(math.radians(15))
            spots[n] = [(lamp[0] - view.shift[0]) * half * aspect, (lamp[1] - view.shift[1]) * half, 5.0, lamp[2] * 9.0]
            colors[n] = GOLD
            n += 1
        u = self.solid
        u["u_vp"].write(vp.T.tobytes())
        u["u_light"].write(light.T.tobytes())
        u["u_eye"].write(eye.tobytes())
        u["u_key"].write(self.key.tobytes())
        u["u_spots"] = n
        u["u_spot_pos"].write(spots.tobytes())
        u["u_spot_color"].write(colors.tobytes())
        u["u_shadow"], u["u_decal"], u["u_studio"], u["u_grain"] = 0, 1, 2, 3
        u["u_bar"] = tuple(c * ease(view.built * 1.2 - 0.2) for c in BAR)
        self.shadow_map.use(0)
        self.studio.use(2)
        self.grain.use(3)
        if self.decal_uv:
            self.decal.use(1)
        # Front parts first: what they hide is then skipped cheaply.
        for mesh, m, stuff, control, decal in reversed(parts):
            u["u_model"].write(m.astype("f4").T.tobytes())
            u["u_base"], u["u_rough"], u["u_coat"], u["u_metal"], u["u_kind"] = (*stuff[:4], KINDS[stuff.kind])
            u["u_glow"] = GLOW.get(control, GLOW_OTHER)
            u["u_glow_amount"] = view.glow.get(control, 0.0) if control else 0.0
            u["u_arms"] = tuple(view.glow.get(d, 0.0) for d in DPAD)
            if decal and decal[0] in self.decal_uv:
                u["u_decal_box"], u["u_decal_ink"] = decal[1], decal[2]
                u["u_decal_uv"] = self.decal_uv[decal[0]]
            else:
                u["u_decal_box"] = (0, 0, 0, 0)
            self.meshes[mesh].render()

        if glows:
            ctx.enable(moderngl.BLEND)
            ctx.blend_func = moderngl.ONE, moderngl.ONE_MINUS_SRC_ALPHA
            ctx.disable(moderngl.DEPTH_TEST | moderngl.CULL_FACE)
            h = self.halo
            h["u_vp"].write(vp.T.tobytes())
            h["u_right"], h["u_up"] = (1, 0, 0), (0, 1, 0)
            for i, (c, a) in enumerate(glows):
                h["u_at"] = tuple(float(x) for x in spots[i][:3])
                h["u_color"] = GLOW.get(c, GLOW_OTHER)
                h["u_amount"] = float(a)
                h["u_size"] = 1.3 if c == "lamp" else 3.0 if c.startswith(("face", "dpad", "mid", "ana")) else 3.8
                self.halo_quad.render(moderngl.TRIANGLE_STRIP)
            ctx.disable(moderngl.BLEND)
