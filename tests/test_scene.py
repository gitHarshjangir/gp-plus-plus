import unittest

import moderngl
import numpy as np
from PySide6.QtGui import QGuiApplication

from gpp.decals import atlas
from gpp.scene import ASSETS, GEMS, Pane, Scene, View

SIZE = W, H = 900, 480


class SceneTest(unittest.TestCase):
    """Draws real pictures, without a window, and looks at them."""

    @classmethod
    def setUpClass(cls):
        cls.app = QGuiApplication.instance() or QGuiApplication(["test"])
        try:
            cls.ctx = moderngl.create_standalone_context(require=330)
        except Exception as error:
            raise unittest.SkipTest(f"no graphics here: {error}") from None
        cls.scene = Scene(cls.ctx, atlas())
        cls.target = cls.ctx.framebuffer(cls.ctx.texture(SIZE, 4))

    def draw(self, view=None, panes=(), scale=1.0, ratio=1.0):
        self.view = view or View(distance=32)
        self.scene.draw_scaled(self.target, SIZE, self.view, scale, panes, ratio)
        return np.frombuffer(self.target.read(components=3), "u1").reshape(H, W, 3)[::-1].astype(int)

    def place(self, control):
        x, y, _ = self.scene.project(control, self.view, W / H)
        return round((x + 1) / 2 * W), round((1 - y) / 2 * H)

    def test_the_four_buttons_have_their_colours(self):
        for scale in (1.0, 0.6):
            picture, seen = self.draw(scale=scale), {}
            for control in GEMS:
                x, y = self.place(control)
                spot = picture[y - 9:y + 10, x - 9:x + 10].reshape(-1, 3)
                seen[control] = spot[np.argmax(spot.max(axis=1) - spot.min(axis=1))]  # where the printed mark is not
            r, g, b = zip(*(seen[c] for c in ("face_up", "face_right", "face_left", "face_down")))
            self.assertGreater(g[0], max(r[0], b[0]) + 40)
            self.assertGreater(r[1], max(g[1], b[1]) + 60)
            self.assertGreater(b[2], max(r[2], g[2]) + 60)
            self.assertGreater(min(r[3], g[3]), b[3] + 60)

    def test_what_is_asked_for_glows(self):
        dark = self.draw()
        x, y = self.place("ls")
        lit = self.draw(View(distance=32, glow={"ls": 1.0}))
        area = np.s_[y - 20:y + 20, x - 20:x + 20]
        self.assertGreater(lit[area][..., 2].mean(), dark[area][..., 2].mean() + 50)

    def test_the_parts_come_together(self):
        """The buttons are the last to come: before that there is only a dark hole."""
        half, done = (self.draw(View(distance=32, built=built)) for built in (0.6, 1.0))
        for control in GEMS:
            x, y = self.place(control)
            spot = np.s_[y - 6:y + 7, x - 6:x + 7]
            self.assertLess(half[spot].mean(), 40, control)
            self.assertGreater(done[spot].max(axis=2).mean(), 110, control)

    def test_round_parts_lie_flat_on_the_body(self):
        """The body is curved. A flat ring on it would sink in at one side and float at the other, and look like a toy."""
        with np.load(ASSETS / "models.npz") as data:
            for layout in ("sym", "asym"):
                points = data[f"front_{layout}.v"]
                spots = {name: (data[f"at.{name}"], 1.40, 1.50) for name in ("rim", "rim_" + layout)}
                spots |= {name: (self.scene.spot(name, "generic"), 0.63, 0.72) for name in GEMS}
                for name, (at, inner, outer) in spots.items():
                    away = np.hypot(points[:, 0] - at[0], points[:, 1] - at[1])
                    around = points[(away > inner) & (away < outer) & (points[:, 2] > at[2] - 0.6)]
                    self.assertGreater(len(around), 5, (layout, name))
                    self.assertLess(np.abs(around[:, 2] - at[2]).max(), 0.05, (layout, name))

    def test_the_chosen_pane_is_gold_and_lights_the_room(self):
        pane = Pane(60, 300, 220, 110, 20)
        glass, gold = self.draw(panes=[pane]), self.draw(panes=[pane._replace(gold=1.0)])
        r, g, b = gold[355, 170]
        self.assertTrue(r > 220 and 130 < g < 220 and b < 130, (r, g, b))
        self.assertLess(glass[355, 170].max(), 90)
        near = np.s_[265:285, 100:240]
        self.assertGreater(gold[near][..., 0].mean(), glass[near][..., 0].mean() + 25)
        self.assertGreater(gold[near][..., 0].mean(), gold[near][..., 2].mean() + 20)  # warm light

    def test_glass_blurs_what_is_behind_it(self):
        clear = self.draw()
        x, y = self.place("face_down")
        glass = self.draw(panes=[Pane(x - 70, y - 40, 140, 80, 14)])
        area = np.s_[y - 25:y + 25, x - 50:x + 50]
        self.assertLess(glass[area].std(), clear[area].std() * 0.45)
        self.assertGreater(glass[area].std(), 1.0)  # but it is not a black hole

    def test_panes_lie_where_they_are_told(self):
        """Also on a screen where everything is larger."""
        for ratio in (1.0, 1.5):
            picture = self.draw(View(distance=80, shift=(0.9, 0.9)), [Pane(100 / ratio, 200 / ratio, 300 / ratio, 100 / ratio, 10 / ratio, gold=1.0)], ratio=ratio)
            for x, y, inside in ((104, 250, True), (396, 250, True), (96, 250, False), (404, 250, False), (250, 204, True), (250, 196, False), (250, 296, True), (250, 304, False)):
                self.assertEqual(picture[y, x, 0] > 200, inside, (ratio, x, y, picture[y, x]))

    def test_a_pane_that_fades_out(self):
        full, half = (self.draw(View(distance=80), [Pane(100, 200, 300, 100, 10, opacity, 1.0)])[250, 250, 0] for opacity in (1.0, 0.5))
        self.assertLess(half, full * 0.75)

    def test_a_click_sends_a_wave_through_it(self):
        still, moving = (self.draw(panes=[Pane(60, 300, 220, 110, 20, touch=(20.0, 20.0, t))]).sum(axis=2) for t in (1.0, 0.3))
        self.assertGreater(moving[325, 85], still[325, 85] + 60)   # near the finger
        self.assertLess(abs(moving[400, 270] - still[400, 270]), 6)  # it has not come so far yet


if __name__ == "__main__":
    unittest.main()
