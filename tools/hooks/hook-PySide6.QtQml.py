"""Replaces PyInstaller's own hook, which collects every interface module Qt has
and spends minutes on it. The interface only needs QtQuick and QtQuick.Effects."""

from pathlib import Path

import PySide6
from PyInstaller.utils.hooks.qt import add_qt6_dependencies

QML = Path(PySide6.__file__).parent / "qml"

hiddenimports, binaries, datas = add_qt6_dependencies(__file__)
for file in [*QML.glob("QtQuick/*"), *QML.glob("QtQuick/Effects/*"), *QML.glob("QtQml/*"), *QML.glob("QtQml/Models/*"),
             *QML.glob("QtQml/WorkerScript/*"), *QML.glob("*.qmltypes")]:
    if file.is_file() and file.suffix not in (".lib", ".prl", ".pdb"):
        dest = str(Path("PySide6/qml") / file.parent.relative_to(QML))
        (binaries if file.suffix == ".dll" else datas).append((str(file), dest))
