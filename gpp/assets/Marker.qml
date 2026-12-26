import QtQuick

// What points at the 3D model: a ring and arrowheads on the button to press, a burst when
// one has been learnt, and a label on one that was pressed.
Item {
    id: marker
    function learnt(x, y) {
        burst.x = Qt.binding(() => x - burst.width / 2)
        burst.y = Qt.binding(() => y - burst.height / 2)
        burstRun.restart()
    }

    Item {
        id: target
        objectName: "target"
        x: ui.targetX; y: ui.targetY
        opacity: ui.targetOn ? 1 : 0
        Behavior on opacity { NumberAnimation { duration: 200 } }
        Repeater {
            model: 2
            Rectangle {
                id: ring
                required property int index
                property real t: 0
                anchors.centerIn: parent
                width: ui.targetSize * (0.9 + 0.9 * t); height: width; radius: width / 2
                color: "transparent"; antialiasing: true
                border { width: 4 * Look.u * (1 - t * 0.6); color: Look.gold }
                opacity: (1 - t) * 0.9
                SequentialAnimation on t {
                    loops: Animation.Infinite; running: ui.awake && target.opacity > 0
                    PauseAnimation { duration: ring.index * 550 }
                    NumberAnimation { from: 0; to: 1; duration: 1100; easing.type: Easing.OutCubic }
                    PauseAnimation { duration: (1 - ring.index) * 550 }
                }
            }
        }
        Item {  // no arrowheads: any direction; "in" comes from above and points at the button; "right" and "down" lead away from the stick
            id: way
            visible: ui.hint !== "any"
            readonly property real size: 30 * Look.u
            readonly property bool inward: ui.hint === "in"
            rotation: ui.hint === "right" ? 0 : 90
            Repeater {
                model: 3
                Item {
                    id: head
                    required property int index
                    x: (way.inward ? -ui.targetSize * 0.62 - way.size * 2.1 : ui.targetSize * 0.62) + index * way.size * 0.62
                    y: -way.size / 2; width: way.size; height: way.size
                    opacity: 0.25
                    SequentialAnimation on opacity {
                        loops: Animation.Infinite; running: ui.awake && target.opacity > 0
                        PauseAnimation { duration: head.index * 140 }
                        NumberAnimation { to: 1; duration: 180 }
                        NumberAnimation { to: 0.25; duration: 420 }
                        PauseAnimation { duration: 420 - head.index * 140 }
                    }
                    Repeater {
                        model: [-1, 1]
                        Rectangle {
                            required property int modelData
                            width: way.size * 0.74; height: way.size * 0.22; radius: height / 2
                            x: way.size * 0.5 - width / 2; y: way.size * (0.5 + modelData * 0.2) - height / 2
                            rotation: modelData * -45; color: Look.gold; antialiasing: true
                        }
                    }
                }
            }
        }
    }
    Rectangle {
        id: burst
        property real t: 1
        width: 40 * Look.u + 150 * Look.u * t; height: width; radius: width / 2
        color: "transparent"; antialiasing: true
        border { width: 8 * Look.u * (1 - t); color: Look.mint }
        opacity: t < 1 ? 1 - t * t : 0
        NumberAnimation on t { id: burstRun; running: false; from: 0; to: 1; duration: 520; easing.type: Easing.OutCubic }
    }

    Item {
        id: bubble
        property string label: ui.bubble
        property bool on: label !== ""
        readonly property bool under: ui.bubbleUnder
        onLabelChanged: if (label !== "") said.text = label
        x: ui.bubbleX; y: ui.bubbleY
        scale: on ? 1 : 0.4
        opacity: on ? 1 : 0
        visible: opacity > 0.01
        Behavior on scale { NumberAnimation { duration: 340; easing { type: Easing.OutBack; overshoot: 2.2 } } }
        Behavior on opacity { NumberAnimation { duration: 140 } }
        Rectangle { x: -8 * Look.u; y: (bubble.under ? 7 : -23) * Look.u; width: 16 * Look.u; height: width; radius: 3 * Look.u; rotation: 45; color: "#f4f5fc"; antialiasing: true }
        Rectangle {
            readonly property real edge: 12 * Look.u  // stays inside the window
            x: Math.max(edge - bubble.x, Math.min(marker.width - edge - bubble.x - width, -width / 2))
            y: bubble.under ? 14 * Look.u : -height - 14 * Look.u
            width: said.implicitWidth + 34 * Look.u; height: 42 * Look.u; radius: 14 * Look.u; color: "#f4f5fc"; antialiasing: true
            Words { id: said; anchors.centerIn: parent; color: "#1b1d30"; size: 17.5 }
        }
    }
}
