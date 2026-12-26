import QtQuick

// Which button does what right now: [[control, words], ...] in a small dark bar.
Sheet {
    id: bar
    property var keys: []
    width: row.width + 34; height: 38; radius: height / 2
    visible: keys.length > 0
    Row {
        id: row
        anchors.centerIn: parent; spacing: 18
        Repeater {
            model: bar.keys
            Row {
                required property var modelData
                spacing: 8; height: 38
                Glyph { control: modelData[0]; size: 21; anchors.verticalCenter: parent.verticalCenter }
                Words { text: modelData[1]; size: 14; anchors.verticalCenter: parent.verticalCenter }
            }
        }
    }
}
