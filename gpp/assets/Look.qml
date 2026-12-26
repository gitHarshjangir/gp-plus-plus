pragma Singleton
import QtQuick

// Colours, letters and measures, the same on every page and over other programs.
QtObject {
    property real u: 1                             // one unit; Main.qml fits it to its window

    readonly property color text: "#f6f7fd"
    readonly property color soft: "#b3b9d4"        // explanations
    readonly property color faint: "#7f86ab"
    readonly property color line: "#1cffffff"      // hair lines on glass
    readonly property color night: "#11121e"       // glass over other programs
    readonly property color gold: "#ffb838"        // whatever is chosen, or meant
    readonly property color goldTop: "#ffd976"
    readonly property color goldLow: "#f9a31d"
    readonly property color ink: "#2b1b03"         // letters on gold
    readonly property color inkSoft: "#66430a"
    readonly property color mint: "#4be3a0"
    readonly property color coral: "#ff6f69"
    readonly property color sky: "#74a8ff"
    // The four buttons on the right, on the model and in every picture of them.
    readonly property var gems: ({ face_up: ["#4fe0a0", "#14936a"], face_right: ["#ff8078", "#d32f3a"], face_down: ["#ffd976", "#f39a14"], face_left: ["#7db2ff", "#2f63ea"] })

    readonly property var there: Qt.fontFamilies()
    readonly property string title: pick("Segoe UI Variable Display Semibold", "Segoe UI Semibold")
    readonly property string strong: pick("Segoe UI Variable Text Semibold", "Segoe UI Semibold")
    readonly property string plain: pick("Segoe UI Variable Text", "Segoe UI")
    readonly property string icons: pick("Segoe Fluent Icons", "Segoe MDL2 Assets")
    function pick(name, other) { return there.includes(name) ? name : other }
}
