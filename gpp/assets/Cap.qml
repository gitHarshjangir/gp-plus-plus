import QtQuick

// A key with something printed on it. Its size is in pixels.
Rectangle {
    id: cap
    property alias text: name.text
    property real size: 34
    property real letters: 0.5
    width: Math.max(size, name.implicitWidth + size * 0.56); height: size; radius: size * 0.27; antialiasing: true
    color: "#8f96b8"
    Rectangle {
        width: parent.width; height: parent.height - Math.max(1.5, cap.size * 0.075); radius: parent.radius; antialiasing: true
        gradient: Gradient { GradientStop { position: 0; color: "#ffffff" } GradientStop { position: 1; color: "#d9dded" } }
        Text { id: name; anchors.centerIn: parent; color: "#1b1d30"; textFormat: Text.PlainText; font { family: Look.strong; pixelSize: cap.size * cap.letters } }
    }
}
