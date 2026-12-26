import QtQuick

// A small picture of one control: four dots for the buttons on the right, of which the lit
// one is meant, a cross for the arrows, a stick, or a key cap with its name.
Item {
    id: glyph
    property string control: "face_down"
    property real size: 28
    readonly property var gem: Look.gems[control]
    readonly property bool isArrow: control.startsWith("dpad")
    readonly property bool isStick: control === "ls" || control === "rs"
    readonly property string cap: ({ l1: "L1", r1: "R1", l2: "L2", r2: "R2", l3: "L3", r3: "R3", mid_left: "SELECT", mid_right: "START" })[control] || ""
    width: cap ? key.width : size; height: size

    Repeater {
        model: glyph.gem ? [["face_up", 0, -1], ["face_right", 1, 0], ["face_down", 0, 1], ["face_left", -1, 0]] : []
        Rectangle {
            required property var modelData
            readonly property bool on: modelData[0] === glyph.control
            width: glyph.size * (on ? 0.46 : 0.25); height: width; radius: width / 2; antialiasing: true
            x: glyph.size / 2 + modelData[1] * glyph.size * 0.31 - width / 2
            y: glyph.size / 2 + modelData[2] * glyph.size * 0.31 - height / 2
            color: "transparent"; border { width: on ? 0 : Math.max(1, glyph.size * 0.045); color: "#8b92b8" }
            Rectangle {
                visible: parent.on; anchors.fill: parent; radius: width / 2; antialiasing: true
                gradient: Gradient { GradientStop { position: 0; color: glyph.gem[0] } GradientStop { position: 1; color: glyph.gem[1] } }
            }
        }
    }
    Repeater {  // the cross, and the arm that is meant; "dpad" means all of it
        model: glyph.isArrow ? [[0.94, 0.34], [0.34, 0.94]] : []
        Rectangle {
            required property var modelData
            anchors.centerIn: parent; width: glyph.size * modelData[0]; height: glyph.size * modelData[1]; radius: glyph.size * 0.09; antialiasing: true
            color: glyph.control === "dpad" ? "#d5d9ec" : "#555c88"
        }
    }
    Rectangle {
        readonly property var way: ({ dpad_up: [0, -1], dpad_right: [1, 0], dpad_down: [0, 1], dpad_left: [-1, 0] })[glyph.control]
        visible: !!way; width: glyph.size * 0.34; height: width; radius: glyph.size * 0.09; color: "white"; antialiasing: true
        x: glyph.size / 2 + (way ? way[0] : 0) * glyph.size * 0.30 - width / 2; y: glyph.size / 2 + (way ? way[1] : 0) * glyph.size * 0.30 - height / 2
    }
    Rectangle {
        visible: glyph.isStick
        width: glyph.size * 0.92; height: width; radius: width / 2; anchors.centerIn: parent; antialiasing: true
        color: "#1affffff"; border { width: Math.max(1.4, glyph.size * 0.065); color: "#aeb5d6" }
        Rectangle {
            width: parent.width * 0.54; height: width; radius: width / 2; anchors.centerIn: parent; antialiasing: true
            gradient: Gradient { GradientStop { position: 0; color: Look.gems.face_left[0] } GradientStop { position: 1; color: Look.gems.face_left[1] } }
        }
    }
    Cap { id: key; visible: glyph.cap !== ""; text: glyph.cap; size: glyph.size * 0.92; letters: glyph.control.startsWith("mid") ? 0.42 : 0.52; anchors.verticalCenter: parent.verticalCenter }
}
