import QtQuick

// The page with everything that can be said: tabs, a list with a switch on each
// line, and a place to try one's voice. Works with the mouse, the arrows and Enter.
Item {
    id: page
    property int row: 0          // the line the arrows are on; the last one is "add"
    readonly property int adding: ui.rows.length
    readonly property int tab: ui.tab
    onTabChanged: { row = 0; list.contentY = 0 }

    function typed(key) {
        const before = row
        if (key === Qt.Key_Left || key === Qt.Key_Right) act.go("tab " + (ui.tab + (key === Qt.Key_Right ? 1 : -1)))
        else if (key === Qt.Key_Down) row = Math.min(adding, row + 1)
        else if (key === Qt.Key_Up) row = Math.max(0, row - 1)
        else if (key === Qt.Key_Return || key === Qt.Key_Enter) row >= adding ? act.go("add") : act.go("change " + ui.rows[row][0])
        if (row < adding) list.positionViewAtIndex(row, ListView.Contain)
        if (row !== before) act.sound("step", 0.3, before - row)
    }

    // ---------- left: what the buttons do, and a place to try ----------
    Column {
        x: 64 * Look.u; y: 84 * Look.u; width: 330 * Look.u; spacing: 11 * Look.u
        Words { text: ui.title; size: 42; font { family: Look.title; letterSpacing: -0.6 * Look.u } }
        Repeater {
            model: [[["r2"], ui.say.speak_type], [["l2", "r2"], ui.say.speak_do]]
            Row {
                required property var modelData
                spacing: 8 * Look.u; height: 36 * Look.u
                Repeater { model: modelData[0]; Glyph { required property string modelData; control: modelData; size: 34 * Look.u; anchors.verticalCenter: parent.verticalCenter } }
                Words { text: modelData[1]; anchors.verticalCenter: parent.verticalCenter; leftPadding: 5 * Look.u; plain: true; size: 17; color: "#d3d8ec" }
            }
        }
    }
    Pane {
        id: trial
        x: 64 * Look.u; y: 250 * Look.u; width: 330 * Look.u; height: 142 * Look.u; radius: 20 * Look.u; dark: 0.62
        visible: ui.note === ""
        Rectangle { anchors.fill: parent; radius: parent.radius; antialiasing: true; color: "transparent"; border { width: 1.5; color: ui.mic === "listening" ? Look.mint : "transparent" } }
        Column {
            x: 19 * Look.u; y: 15 * Look.u; width: parent.width - 2 * x; spacing: 9 * Look.u
            Row {
                spacing: 13 * Look.u; height: 25 * Look.u
                Waves { mic: ui.mic; level: ui.micLevel; count: 7; thick: 4 * Look.u; tall: 25 * Look.u; anchors.verticalCenter: parent.verticalCenter }
                Words { anchors.verticalCenter: parent.verticalCenter; text: ui.tryWords[0]; size: 16.5 }
            }
            Words {
                width: parent.width; wrapMode: Text.WordWrap; maximumLineCount: 3; elide: Text.ElideRight; plain: true; size: 16
                text: ui.heard !== "" ? "\"" + ui.heard + "\"" : ui.mic === "listening" ? ui.say.speak : ui.mic === "thinking" ? ui.say.thinking : ui.tryWords[1]
                color: ui.heard !== "" ? Look.text : Look.soft
            }
            Words { visible: ui.means !== ""; width: parent.width; elide: Text.ElideRight; text: ui.means; color: ui.heardGood ? Look.mint : Look.gold; size: 15.5 }
        }
    }
    Note { x: 64 * Look.u; y: 250 * Look.u; width: 330 * Look.u }

    // the larger model, which can be switched off
    Item {
        visible: ui.carefulWords.length > 0 && ui.note === ""
        x: 64 * Look.u; y: 408 * Look.u; width: 330 * Look.u; height: 62 * Look.u
        Switch { y: 2 * Look.u; on: ui.careful }
        Words { x: 54 * Look.u; text: ui.carefulWords[0] || ""; size: 16.5 }
        Words { x: 54 * Look.u; y: 24 * Look.u; width: parent.width - x; wrapMode: Text.WordWrap; text: ui.carefulWords[1] || ""; plain: true; size: 14 }
        MouseArea { anchors.fill: parent; cursorShape: Qt.PointingHandCursor; onClicked: act.go("careful") }
    }

    // ---------- right: tabs and the list ----------
    Pane {
        id: box
        x: 424 * Look.u; y: 84 * Look.u; width: page.width - x - 64 * Look.u; height: page.height - y - 32 * Look.u; dark: 0.66
        readonly property real side: 18 * Look.u
        Gold {  // glides to the open tab
            readonly property Item tab: { ui.tabs; return tabs.count, tabs.itemAt(ui.tab) }
            x: line.x + (tab ? tab.x : 0); y: line.y; width: tab ? tab.width : 0; height: 36 * Look.u; radius: height / 2
            Behavior on x { NumberAnimation { duration: 260; easing.type: Easing.OutQuint } }
            Behavior on width { NumberAnimation { duration: 260; easing.type: Easing.OutQuint } }
        }
        Row {
            id: line
            x: 13 * Look.u; y: 14 * Look.u; spacing: 2 * Look.u
            Repeater {
                id: tabs
                model: ui.tabs
                Item {
                    required property string modelData
                    required property int index
                    readonly property bool now: ui.tab === index
                    width: name.implicitWidth + 28 * Look.u; height: 36 * Look.u
                    Words { id: name; anchors.centerIn: parent; text: modelData; size: 16; color: parent.now ? Look.ink : over.containsMouse ? Look.text : Look.soft; Behavior on color { ColorAnimation { duration: 160 } } }
                    MouseArea { id: over; anchors.fill: parent; hoverEnabled: true; cursorShape: Qt.PointingHandCursor; onClicked: act.go("tab " + index) }
                }
            }
        }
        Words { x: 27 * Look.u; y: 58 * Look.u; text: ui.tabAbout; plain: true; size: 15 }
        Words { visible: ui.rows.length === 0; x: 27 * Look.u; y: 104 * Look.u; width: parent.width - 2 * x; wrapMode: Text.WordWrap; text: ui.rowsEmpty; size: 17 }
        ListView {
            id: list
            x: 13 * Look.u; y: 88 * Look.u; width: parent.width - 2 * x; height: parent.height - y - 66 * Look.u; clip: true
            model: ui.rows; boundsBehavior: Flickable.StopAtBounds; reuseItems: true
            WheelHandler { onWheel: e => list.contentY = Math.max(0, Math.min(Math.max(0, list.contentHeight - list.height), list.contentY - e.angleDelta.y * 0.6 * Look.u)) }
            delegate: Item {
                id: entry
                required property var modelData   // [id, what to say, what it does, is it on, is it the person's own]
                required property int index
                readonly property bool active: modelData[3]
                readonly property bool now: page.row === index
                width: list.width; height: 44 * Look.u
                Rectangle { x: 14 * Look.u; width: parent.width - 2 * x; height: 1; color: Look.line; opacity: 0.6; visible: entry.index > 0 && !entry.now && page.row !== entry.index - 1 }
                Rectangle {
                    anchors.fill: parent; radius: 13 * Look.u; antialiasing: true
                    color: entry.now ? "#22ffffff" : touch.containsMouse ? "#12ffffff" : "transparent"; border { width: entry.now ? 1.5 : 0; color: Look.gold }
                }
                Words { x: 15 * Look.u; width: parent.width * 0.44; anchors.verticalCenter: parent.verticalCenter; elide: Text.ElideRight
                        text: entry.modelData[1]; size: 16.5; opacity: entry.active ? 1 : 0.42 }
                Words { x: parent.width * 0.48; width: parent.width * 0.52 - (entry.modelData[4] ? 104 : 74) * Look.u; anchors.verticalCenter: parent.verticalCenter; elide: Text.ElideRight
                        text: entry.modelData[2]; plain: true; size: 15.5; opacity: entry.active ? 1 : 0.5 }
                Switch { visible: !entry.modelData[4]; on: entry.active; anchors { right: parent.right; rightMargin: 15 * Look.u; verticalCenter: parent.verticalCenter } }
                Rectangle {
                    visible: entry.modelData[4]; antialiasing: true
                    anchors { right: parent.right; rightMargin: 13 * Look.u; verticalCenter: parent.verticalCenter }
                    width: gone.implicitWidth + 24 * Look.u; height: 28 * Look.u; radius: height / 2; color: "#33ff6f69"; border { width: 1; color: "#66ff6f69" }
                    Words { id: gone; anchors.centerIn: parent; text: ui.removeWords; color: "#ffc9c5"; size: 14 }
                }
                MouseArea { id: touch; anchors.fill: parent; hoverEnabled: true; cursorShape: Qt.PointingHandCursor; onClicked: { page.row = entry.index; act.go("change " + entry.modelData[0]) } }
            }
        }
        Rectangle {  // how far down the list is
            visible: list.contentHeight > list.height; x: parent.width - 8 * Look.u; width: 4 * Look.u; radius: width / 2; color: "#4dffffff"; antialiasing: true
            height: Math.max(28 * Look.u, list.height * list.height / Math.max(1, list.contentHeight)); y: list.y + (list.height - height) * list.contentY / Math.max(1, list.contentHeight - list.height)
        }
        Row {
            x: 14 * Look.u; y: parent.height - 54 * Look.u; spacing: 9 * Look.u
            Button { text: ui.addWords; icon: "\ue710"; main: page.row >= page.adding; framed: true; onClicked: act.go("add") }
            Button { text: ui.say.back; onClicked: act.go("back") }
        }
    }
}
