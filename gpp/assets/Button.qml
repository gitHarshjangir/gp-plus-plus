import QtQuick

// A capsule to click. When it is pressed, light spreads from there.
Item {
    id: button
    property string text
    property string icon
    property bool main: false        // the gold one
    property bool framed: false      // with a gold edge
    property bool ready: true
    property real size: 16
    signal clicked
    implicitWidth: row.width + 34 * Look.u; implicitHeight: 40 * Look.u
    opacity: ready ? 1 : 0.42
    scale: area.pressed ? 0.955 : 1
    Behavior on scale { SpringAnimation { spring: 6; damping: 0.35 } }

    Gold { visible: button.main; anchors.fill: parent; radius: height / 2 }
    Rectangle {
        visible: !button.main; anchors.fill: parent; radius: height / 2; antialiasing: true
        color: area.containsMouse ? "#26ffffff" : "#14ffffff"; border { width: button.framed ? 1.5 : 1; color: button.framed ? Look.gold : "#26ffffff" }
        Behavior on color { ColorAnimation { duration: 160 } }
    }
    Rectangle {
        property real t: 1
        x: area.mouseX * (1 - t); width: parent.width * t; height: Math.min(parent.height, width); radius: height / 2; antialiasing: true
        anchors.verticalCenter: parent.verticalCenter; color: "white"; opacity: 0.34 * (1 - t)
        NumberAnimation on t { id: wave; running: false; from: 0; to: 1; duration: 460; easing.type: Easing.OutCubic }
    }
    Row {
        id: row
        anchors.centerIn: parent; spacing: 9 * Look.u
        Icon { visible: button.icon !== ""; text: button.icon; size: button.size; color: name.color; anchors.verticalCenter: parent.verticalCenter }
        Words { id: name; text: button.text; size: button.size; color: button.main ? Look.ink : Look.text; anchors.verticalCenter: parent.verticalCenter }
    }
    MouseArea { id: area; anchors.fill: parent; hoverEnabled: true; cursorShape: Qt.PointingHandCursor; onPressed: wave.restart(); onClicked: button.clicked() }
}
