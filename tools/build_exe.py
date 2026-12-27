"""Builds dist/GP++.exe, one file that needs nothing installed.

    .venv\\Scripts\\python.exe tools\\build_exe.py

The small speech model from dist/voice goes into it, so that it understands speech by itself.
"""

import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from PySide6.QtCore import QRectF
from PySide6.QtGui import QColor, QGuiApplication, QImage, QLinearGradient, QPainter, QRadialGradient

from gpp import __version__
from gpp.app import make_icon
from gpp.decals import draw_name
from gpp.ear import MODEL
from tools.put_inside import put_inside

BUILD = ROOT / "build"

VERSION = """
VSVersionInfo(
  ffi=FixedFileInfo(filevers=({v}), prodvers=({v}), mask=0x3f, flags=0, OS=0x40004, fileType=1, subtype=0, date=(0, 0)),
  kids=[StringFileInfo([StringTable('040904B0', [
    StringStruct('ProductName', 'GP++'), StringStruct('FileDescription', 'GP++'),
    StringStruct('FileVersion', '{s}'), StringStruct('ProductVersion', '{s}'),
    StringStruct('OriginalFilename', 'GP++.exe')])]),
    VarFileInfo([VarStruct('Translation', [1033, 1200])])])
"""


def splash(path):
    """Shown at once while the EXE unpacks itself. Without words, as the language is not known yet."""
    wide, high = 560, 300
    image = QImage(wide, high, QImage.Format.Format_RGB32)
    p = QPainter(image)
    p.setRenderHints(QPainter.RenderHint.Antialiasing | QPainter.RenderHint.TextAntialiasing)
    ground = QLinearGradient(0, 0, 0, high)
    ground.setColorAt(0, QColor("#171929"))
    ground.setColorAt(1, QColor("#0b0c14"))
    p.fillRect(0, 0, wide, high, ground)
    for x, y, size, color in ((400, 70, 330, "#5a3d30a0"), (60, 300, 260, "#38ffa51d"), (40, 0, 240, "#30157080")):
        light = QRadialGradient(x, y, size)
        light.setColorAt(0, QColor(color))
        light.setColorAt(1, QColor(color[:1] + "00" + color[3:]))
        p.fillRect(0, 0, wide, high, light)
    draw_name(p, QRectF(0, 110, wide, 74), "white", "#ffb838")
    p.end()
    assert image.save(str(path)), "splash could not be written"


def put_in_place(new):
    """Moves the EXE to dist. One that is open cannot be replaced, but it can be
    renamed, so an older GP++ may stay open meanwhile."""
    place = ROOT / "dist"
    place.mkdir(exist_ok=True)
    for old in place.glob("GP++ old*.exe"):
        try:
            old.unlink()
        except PermissionError:
            pass  # still open
    target = place / "GP++.exe"
    if target.exists():
        for n in range(1, 100):
            aside = place / f"GP++ old{'' if n == 1 else ' ' + str(n)}.exe"
            if not aside.exists():
                target.rename(aside)
                break
    new.replace(target)
    for old in place.glob("GP++ old*.exe"):
        try:
            old.unlink()
        except PermissionError:
            print(old.name, "is still open; it can be deleted once it is closed")
    return target


def build():
    """Makes the EXE in build/out and leaves the one in dist alone."""
    BUILD.mkdir(exist_ok=True)
    app = QGuiApplication(["build"])
    assert make_icon().save(str(BUILD / "gpp.ico")), "icon could not be written"
    splash(BUILD / "splash.png")
    del app
    numbers = ", ".join((__version__.split(".") + ["0"] * 4)[:4])
    (BUILD / "version.txt").write_text(VERSION.format(v=numbers, s=__version__), encoding="utf-8")
    subprocess.run([sys.executable, "-m", "PyInstaller", str(ROOT / "tools" / "gpp.spec"), "--noconfirm",
                    "--log-level", "WARN", "--distpath", str(BUILD / "out"), "--workpath", str(BUILD)], check=True)
    exe, model = BUILD / "out" / "GP++.exe", ROOT / "dist" / "voice" / MODEL
    if model.is_file():
        put_inside(exe, model)
    else:
        print(model, "is not there, so this EXE only understands speech with a folder \"voice\" next to it")
    return exe


def main():
    exe = put_in_place(build())
    print(exe, round(exe.stat().st_size / 1e6, 1), "MB")


if __name__ == "__main__":
    main()
