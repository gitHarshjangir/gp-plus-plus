import QtQuick

// A sheet of glass that words stand on. shaders.py draws it, with the blurred room behind
// it; here it only has its place.
Item {
    property real radius: 24 * Look.u
    property real gold: 0        // 1: the chosen one, which lights the room
    property real dark: 0.5      // how strongly it is tinted
    property real lift: 1        // how much shadow it throws
    property int level: 0        // higher ones lie on lower ones
    property point touched       // where a wave of light starts,
    property real wave: 1        // and how far it has spread
    function touch(x, y) { touched = Qt.point(x, y); spread.restart() }
    NumberAnimation on wave { id: spread; running: false; from: 0; to: 1; duration: 520; easing.type: Easing.OutCubic }
    Component.onCompleted: act.pane(this, true)
    Component.onDestruction: act.pane(this, false)
}
