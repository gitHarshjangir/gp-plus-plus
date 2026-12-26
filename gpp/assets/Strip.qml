import QtQuick

// All controls in one line: green is set, gold is being asked for.
Item {
    id: strip
    property int hovered: -1
    readonly property real gap: 20 * Look.u
    readonly property real cell: (width - gap * (ui.groups.length - 1)) / ui.names.length
    height: 58 * Look.u
    function groupOf(n) {
        for (let i = ui.groups.length - 1; i >= 0; i--) if (n >= ui.groups[i][1]) return i
        return 0
    }
    Row {
        spacing: strip.gap
        Repeater {
            model: ui.groups
            Item {
                id: group
                required property var modelData  // [name, number of its first control, how many]
                readonly property bool current: ui.current >= modelData[1] && ui.current < modelData[1] + modelData[2]
                width: strip.cell * modelData[2]; height: strip.height
                Row {
                    Repeater {
                        model: group.modelData[2]
                        Item {
                            id: cell
                            required property int index
                            readonly property int number: group.modelData[1] + index
                            readonly property string mark: ui.strip.charAt(number)
                            readonly property bool now: ui.current === number
                            width: strip.cell; height: 28 * Look.u
                            Rectangle {
                                x: 2.5 * Look.u; width: parent.width - 5 * Look.u; anchors.verticalCenter: parent.verticalCenter; antialiasing: true
                                height: (cell.now || over.containsMouse ? 12 : 6) * Look.u; radius: height / 2
                                color: cell.now ? Look.gold : cell.mark === "d" ? Look.mint : cell.mark === "s" ? "transparent" : "#30ffffff"
                                border { width: cell.mark === "s" && !cell.now ? 1.5 : 0; color: "#5a6189" }
                                Behavior on height { NumberAnimation { duration: 160 } }
                                Behavior on color { ColorAnimation { duration: 260 } }
                                SequentialAnimation on opacity {
                                    running: ui.awake && cell.now; loops: Animation.Infinite; alwaysRunToEnd: true
                                    NumberAnimation { to: 0.55; duration: 480; easing.type: Easing.InOutQuad }
                                    NumberAnimation { to: 1; duration: 480; easing.type: Easing.InOutQuad }
                                }
                            }
                            MouseArea {
                                id: over
                                anchors.fill: parent; hoverEnabled: true; cursorShape: Qt.PointingHandCursor
                                onContainsMouseChanged: strip.hovered = containsMouse ? cell.number : strip.hovered === cell.number ? -1 : strip.hovered
                                onClicked: act.go("pick " + cell.number)
                            }
                        }
                    }
                }
                Words { x: 3 * Look.u; y: 30 * Look.u; width: parent.width; text: group.modelData[0]; elide: Text.ElideRight; plain: !group.current; size: 14
                        color: group.current ? Look.text : Look.faint }
            }
        }
    }
    Rectangle {  // name of the control under the mouse
        readonly property int n: strip.hovered
        visible: n >= 0; antialiasing: true
        x: Math.max(0, Math.min(strip.width - width, strip.cell * (n + 0.5) + strip.gap * strip.groupOf(n) - width / 2))
        y: -38 * Look.u; width: name.implicitWidth + 26 * Look.u; height: 34 * Look.u; radius: 11 * Look.u; color: "#f4f5fc"
        Words { id: name; anchors.centerIn: parent; text: parent.n >= 0 ? ui.names[parent.n] : ""; color: "#1b1d30"; size: 15 }
    }
}
