# PyInstaller recipe for GP++.exe; run it through tools/build_exe.py.
import re
from pathlib import Path

from PyInstaller.utils.hooks import collect_dynamic_libs

ROOT = Path(SPECPATH).parent
BUILD = ROOT / "build"

a = Analysis(
    [str(ROOT / "gpp" / "__main__.py")],
    pathex=[str(ROOT)],
    datas=[(str(ROOT / "gpp" / "assets"), "gpp/assets")],
    hiddenimports=["glcontext", "_moderngl", "_pywhispercpp", "ctranslate2"],
    binaries=[b for b in collect_dynamic_libs("ctranslate2") if "cudnn" not in b[0]],  # that one is for Nvidia cards
    hookspath=[str(ROOT / "tools" / "hooks")],
    excludes=["tkinter", "unittest", "numpy.f2py", "numpy.testing", "PySide6.QtWidgets",
              "PySide6.QtOpenGLWidgets"],
)

# The interface needs QtQuick and the shadows of QtQuick.Effects; Qt's other modules stay out.
KEEP_QML = re.compile(r"PySide6/qml/(QtQuick/[^/]+|QtQuick/Effects/.*|QtQml/.*|builtins\.qmltypes|jsroot\.qmltypes)$")
DROP = re.compile(
    r"PySide6/(opengl32sw\.dll|translations/|Qt6(QuickControls2|QuickTemplates2|QuickDialogs2|QuickLayouts|"
    r"QuickShapes|QuickTimeline|QuickParticles|QuickTest|QuickVectorImage|Labs|Widgets|Sql|Svg|Pdf|"
    r"VirtualKeyboard|Quick3D|OpenGLWidgets)|plugins/(imageformats|iconengines|sqldrivers|qmltooling|styles|"
    r"generic|platforminputcontexts|networkinformation|tls)/)")


def wanted(entry):
    name = entry[0].replace("\\", "/")
    if name.startswith("PySide6/qml/"):
        return bool(KEEP_QML.match(name))
    return not DROP.match(name)


a.binaries = [e for e in a.binaries if wanted(e)]
a.datas = [e for e in a.datas if wanted(e)]

pyz = PYZ(a.pure)
splash = Splash(str(BUILD / "splash.png"), binaries=a.binaries, datas=a.datas, text_pos=None,
                minify_script=True, always_on_top=False)
exe = EXE(pyz, a.scripts, a.binaries, a.datas, splash, splash.binaries, name="GP++", console=False,
          icon=str(BUILD / "gpp.ico"), version=str(BUILD / "version.txt"), upx=False)
