import QtQuick

// What every button does, shown over whatever is on screen when the pause
// button is tapped. Holding L2 turns the list over to the second jobs.
Item {
    id: root
    readonly property var titles: over.titles[over.layer ? 1 : 0]
    Sheet {
        id: card
        x: 24; width: parent.width - 48; height: parent.height - 50; radius: 28
        y: over.hints ? 14 : 44
        opacity: over.hints ? 1 : 0; line: over.layer ? "#80ffb838" : "#33ffffff"
        Behavior on y { NumberAnimation { duration: 380; easing.type: Easing.OutQuint } }
        Behavior on opacity { NumberAnimation { duration: 200 } }

        Words { x: 32; y: 20; width: parent.width - 330; elide: Text.ElideRight; text: root.titles[0]; size: 24; color: over.layer ? Look.gold : Look.text; font.family: Look.title }
        Row {
            anchors { right: parent.right; rightMargin: 32 } y: 26; spacing: 9
            Glyph { control: "l2"; size: 21; opacity: over.layer ? 1 : 0.8; anchors.verticalCenter: parent.verticalCenter }
            Words { text: root.titles[1]; plain: true; size: 15; anchors.verticalCenter: parent.verticalCenter }
        }
        Rectangle { x: 32; y: 64; width: parent.width - 64; height: 1; color: Look.line }
        Row {
            x: 32; y: 78; spacing: 24
            Repeater {
                model: over.columns   // three lists of [control, first job, second job]
                Column {
                    id: column
                    required property var modelData
                    width: (card.width - 64 - 48) / 3; spacing: 7
                    Repeater {
                        model: column.modelData
                        Row {
                            id: entry
                            required property var modelData
                            readonly property string job: over.layer ? modelData[2] : modelData[1]
                            spacing: 13; height: 30
                            opacity: job === "" ? 0.3 : 1
                            Item { width: 58; height: 30
                                Glyph { control: entry.modelData[0]; size: 27; anchors { right: parent.right; verticalCenter: parent.verticalCenter } } }
                            Words { anchors.verticalCenter: parent.verticalCenter; width: Math.min(implicitWidth, column.width - 71); elide: Text.ElideRight; text: entry.job || "–"; size: 16 }
                        }
                    }
                }
            }
        }
    }
}
