"""Renders stills of the 3D controller and the glass, to check them without opening the app.

    .venv\\Scripts\\python.exe tools\\preview.py out.png
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import moderngl
from PySide6.QtGui import QGuiApplication, QImage, QPainter

from gpp.decals import atlas
from gpp.scene import Pane, Scene, View

W, H = 760, 520
SHOTS = [
    View(pitch=-0.3, glow={"lamp": 1.0}),
    View(pitch=-0.25, yaw=0.15, glow={"analog": 1.0}, press={"analog": 1.0}),
    View(pitch=-0.4, yaw=-0.2, glow={"ls": 1.0, "lamp": 1.0}, press={"ls": 1.0}),
    View(pitch=-0.35, yaw=-0.45, built=0.62, distance=34),
    View(pitch=-0.3, look="xbox"),
    View(pitch=-0.3, look="ps", light=True, glow={"lamp": 0.8, "analog": 0.5}),
]


def main():
    app = QGuiApplication(["preview"])
    ctx = moderngl.create_standalone_context()
    print(ctx.info["GL_RENDERER"], ctx.version_code)
    scene = Scene(ctx, atlas())
    flat = ctx.framebuffer(ctx.texture((W, H), 4))
    panes = [Pane(30, 390, 340, 100, 24, gold=1.0), Pane(390, 390, 340, 100, 24)]
    sheet = QImage(W * 2, H * 3, QImage.Format.Format_RGB32)
    p = QPainter(sheet)
    for n, view in enumerate(SHOTS):
        scene.draw_scaled(flat, (W, H), view, 1.0, panes if n % 2 else ())
        pixels = flat.read(components=4)
        shot = QImage(pixels, W, H, W * 4, QImage.Format.Format_RGBX8888).flipped()
        p.drawImage((n % 2) * W, (n // 2) * H, shot)
    p.end()
    sheet.save(sys.argv[1])
    del app


main()
