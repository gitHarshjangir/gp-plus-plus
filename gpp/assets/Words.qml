import QtQuick

// Some words: a name, or with "plain" an explanation.
Text {
    property real size: 17
    property bool plain: false
    color: plain ? Look.soft : Look.text
    textFormat: Text.PlainText
    font { family: plain ? Look.plain : Look.strong; pixelSize: size * Look.u }
    renderType: font.family === Look.title ? Text.CurveRendering : Text.QtRendering  // the usual way draws a wrong C with that one
}
