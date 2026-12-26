import QtQuick
import QtQuick.Effects

// Dark glass over another program, with a soft shadow so that it stands out from it.
Item {
    id: sheet
    property real radius: 26
    property color line: "#33ffffff"
    default property alias content: inside.data
    RectangularShadow { anchors.fill: inside; radius: sheet.radius; blur: 26; offset.y: 7; color: "#8c000000" }
    Rectangle {
        id: inside
        anchors.fill: parent; radius: sheet.radius; antialiasing: true; border { width: 1; color: sheet.line }
        gradient: Gradient { GradientStop { position: 0; color: "#f523253a" } GradientStop { position: 0.55; color: "#f7171827" } GradientStop { position: 1; color: "#f8121320" } }
    }
}
