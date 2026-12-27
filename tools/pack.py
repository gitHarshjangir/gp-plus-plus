"""Packs what people download, into build/release:

    gp-plus-plus-<version>.zip   GP++.exe with the small speech model in it, and the licences of everything inside
    gp-plus-plus-voice.zip       both speech models as files, and theirs; only with "voice" behind the command

    .venv\\Scripts\\python.exe tools\\pack.py

Run tools/build_exe.py first. dist/voice has to hold the models (see THIRD-PARTY.md).
"""

import hashlib
import sys
import zipfile
from importlib.metadata import distribution
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from gpp import __version__
from gpp.ear import inside

OUT, DIST = ROOT / "build" / "release", ROOT / "dist"
PACKAGES = ("PySide6_Essentials", "shiboken6", "moderngl", "glcontext", "numpy", "pywhispercpp", "ctranslate2", "pyinstaller")

START = """GP++ {version}

Plug in a controller and double-click GP++.exe. To speak, hold R2. Nothing else is needed.

Windows says "Windows protected your PC", because the program is not signed: choose More info, then Run anyway.

Optional, for about half as many wrong words: the large speech model (1 GB). It is under "Get it" on the page below.

Everything else: https://github.com/gitHarshjangir/gp-plus-plus
"""


def licences():
    """(name in the zip, text) for everything that is inside GP++.exe."""
    yield "GP++.txt", (ROOT / "LICENSE").read_bytes()
    yield "THIRD-PARTY.md", (ROOT / "THIRD-PARTY.md").read_bytes()
    yield "Python.txt", (Path(sys.base_prefix) / "LICENSE.txt").read_bytes()
    for text in ("LGPL-3.0.txt", "GPL-3.0.txt"):
        yield f"Qt and PySide6, {text}", (ROOT / "licenses" / text).read_bytes()
    yield "Speech model, Apache-2.0.txt", (ROOT / "licenses" / "Apache-2.0.txt").read_bytes()
    for name in PACKAGES:
        for file in distribution(name).files or ():
            if file.parent.name.endswith(".dist-info") and file.name.upper().startswith(("LICENSE", "COPYING")) \
                    or "licenses" in file.parts and ".dist-info" in file.parts[0]:
                inner = "/".join(file.parts[file.parts.index("licenses") + 1:]) if "licenses" in file.parts else file.name
                yield f"{name}/{inner}", file.locate().read_bytes()


def pack(name, entries, how):
    target = OUT / name
    with zipfile.ZipFile(target, "w", how) as z:
        for inside, content in entries:
            if isinstance(content, Path):
                z.write(content, inside)
            else:
                z.writestr(inside, content)
    digest = hashlib.sha256()
    with target.open("rb") as f:
        while piece := f.read(1 << 22):
            digest.update(piece)
    print(f"{name}  {target.stat().st_size / 1e6:.1f} MB  SHA-256 {digest.hexdigest()}", flush=True)
    return target


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    exe = DIST / "GP++.exe"
    assert inside(exe), "GP++.exe has no speech model in it"
    pack(f"gp-plus-plus-{__version__}.zip", [("GP++.exe", exe), ("READ ME FIRST.txt", START.format(version=__version__)),
                                             *((f"licenses/{name}", text) for name, text in licences())], zipfile.ZIP_DEFLATED)
    if "voice" not in sys.argv[1:]:
        return
    voice = sorted(p for p in (DIST / "voice").rglob("*") if p.is_file())
    pack("gp-plus-plus-voice.zip", [*((p.relative_to(DIST).as_posix(), p) for p in voice),
                                    ("voice/licenses/THIRD-PARTY.md", (ROOT / "THIRD-PARTY.md").read_bytes()),
                                    ("voice/licenses/Apache-2.0.txt", (ROOT / "licenses" / "Apache-2.0.txt").read_bytes())], zipfile.ZIP_STORED)


if __name__ == "__main__":
    main()
