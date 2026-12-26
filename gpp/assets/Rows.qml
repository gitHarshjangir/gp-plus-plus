import QtQuick

// A list over other programs: all buttons of one of them, or saved prompts. The
// stick walks through it; the gold line is chosen. "over" is filled from overlay.py.
Item {
    id: root
    readonly property bool on: over.menu === "rows"

    Sheet {
        id: card
        x: 24; y: 18; width: parent.width - 48; height: parent.height - 88; radius: 26
        scale: root.on ? 1 : 0.94; opacity: root.on ? 1 : 0
        Behavior on scale { NumberAnimation { duration: 220; easing.type: Easing.OutCubic } }
        Behavior on opacity { NumberAnimation { duration: 110 } }

        Words { x: 26; y: 18; width: parent.width - 130; elide: Text.ElideRight; text: over.menuTitle; size: 23; font.family: Look.title }
        Row {  // L1 and R1 jump further
            anchors { right: parent.right; rightMargin: 24 } y: 21; height: 26; spacing: 6
            Repeater { model: list.contentHeight > list.height ? ["l1", "r1"] : []
                       Glyph { required property string modelData; control: modelData; size: 20; anchors.verticalCenter: parent.verticalCenter } }
            Words { anchors.verticalCenter: parent.verticalCenter; leftPadding: 5; plain: true; size: 14; text: over.rows.length && over.chosen >= 0 ? (over.chosen + 1) + " / " + over.rows.length : "" }
        }
        Words { x: 26; y: 51; width: parent.width - 52; elide: Text.ElideRight; text: over.menuAbout; plain: true; size: 14 }

        ListView {
            id: list
            x: 13; y: 82; width: parent.width - 26; height: parent.height - y - 14; clip: true; interactive: false
            model: over.rows   // [name, note, is it in the round menu, can it be used now]
            readonly property int chosen: over.chosen
            onChosenChanged: if (chosen >= 0) positionViewAtIndex(chosen, ListView.Contain)
            onModelChanged: if (chosen >= 0) positionViewAtIndex(chosen, ListView.Contain)
            Behavior on contentY { NumberAnimation { duration: 90 } }
            delegate: Item {
                id: entry
                required property var modelData
                required property int index
                readonly property bool chosen: over.chosen === index
                width: list.width; height: 40; opacity: modelData[3] ? 1 : 0.42
                Rectangle { x: 14; width: parent.width - 28; height: 1; color: Look.line; opacity: 0.55; visible: entry.index > 0 && !entry.chosen && over.chosen !== entry.index - 1 }
                Gold { anchors { fill: parent; topMargin: 1; bottomMargin: 1 } radius: 12; visible: entry.chosen }
                Rectangle { anchors { fill: parent; topMargin: 1; bottomMargin: 1 } radius: 12; color: "transparent"; antialiasing: true; visible: over.goal === entry.index && !entry.chosen; border { width: 2; color: Look.gold } }
                Words {
                    id: name
                    x: 15; anchors.verticalCenter: parent.verticalCenter; width: Math.min(implicitWidth, entry.width * (note.text ? 0.6 : 0.88)); elide: Text.ElideRight
                    text: entry.modelData[0]; size: 16; color: entry.chosen ? Look.ink : Look.text
                }
                Words {
                    id: note
                    anchors { right: parent.right; rightMargin: entry.modelData[2] ? 38 : 15; verticalCenter: parent.verticalCenter }
                    width: Math.min(implicitWidth, entry.width - name.width - 62); elide: Text.ElideRight; text: entry.modelData[1]; plain: true; size: 13.5
                    color: entry.chosen ? Look.inkSoft : Look.faint
                }
                Icon { visible: entry.modelData[2]; anchors { right: parent.right; rightMargin: 14; verticalCenter: parent.verticalCenter } text: "\ue718"; size: 13; color: entry.chosen ? Look.inkSoft : Look.gold }
            }
        }
        Rectangle {  // how far down the list is
            visible: list.contentHeight > list.height; x: parent.width - 8; width: 3.5; radius: 2; color: "#4dffffff"; antialiasing: true
            height: Math.max(24, list.height * list.height / Math.max(1, list.contentHeight))
            y: list.y + (list.height - height) * list.contentY / Math.max(1, list.contentHeight - list.height)
        }
    }
    Legend { keys: over.menuKeys; anchors.horizontalCenter: parent.horizontalCenter; y: parent.height - 56; opacity: card.opacity }
}
