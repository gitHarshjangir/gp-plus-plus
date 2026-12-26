import QtQuick

// One of the pictures that Windows has as letters.
Text {
    property real size: 18
    color: Look.text
    textFormat: Text.PlainText
    horizontalAlignment: Text.AlignHCenter; verticalAlignment: Text.AlignVCenter
    font { family: Look.icons; pixelSize: size * Look.u }
}
