import QtQuick

// On or off.
Rectangle {
    id: track
    property bool on: false
    width: 42 * Look.u; height: 24 * Look.u; radius: height / 2; antialiasing: true
    color: on ? "#2fae78" : "#2effffff"; border { width: 1; color: on ? "#59d9a0" : "#1fffffff" }
    Behavior on color { ColorAnimation { duration: 180 } }
    Rectangle {
        x: track.on ? parent.width - width - 3 * Look.u : 3 * Look.u; anchors.verticalCenter: parent.verticalCenter
        width: 18 * Look.u; height: width; radius: width / 2; color: "white"; antialiasing: true
        Behavior on x { NumberAnimation { duration: 220; easing { type: Easing.OutBack; overshoot: 1.4 } } }
    }
}
