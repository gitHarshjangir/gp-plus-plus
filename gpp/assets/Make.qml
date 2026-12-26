import QtQuick

// Making one's own command in three steps: what to say, what kind of thing should
// happen, and what exactly. The fields take the keyboard, the screen keyboard and R2.
Item {
    id: page
    property bool on: false
    property Item keys          // gets the keys back when the fields are done
    onOnChanged: if (on) { say.text = ""; what.text = ""; say.forceActiveFocus() } else if (keys) keys.forceActiveFocus()

    component Field: Rectangle {
        id: field
        property alias text: input.text
        property string hint
        property bool tall: false
        signal changed(string words)
        signal done
        height: (tall ? 112 : 50) * Look.u; radius: 14 * Look.u; antialiasing: true; color: "#3d06070d"; clip: true
        border { width: input.activeFocus ? 1.5 : 1; color: input.activeFocus ? Look.gold : "#30ffffff" }
        Behavior on border.color { ColorAnimation { duration: 140 } }
        function forceActiveFocus() { input.forceActiveFocus() }
        MouseArea { anchors.fill: parent; cursorShape: Qt.IBeamCursor; onPressed: e => { input.forceActiveFocus(); e.accepted = false } }
        TextEdit {
            id: input
            x: 17 * Look.u; y: 12 * Look.u; width: parent.width - 34 * Look.u; height: parent.height - 22 * Look.u
            wrapMode: TextEdit.Wrap; textFormat: TextEdit.PlainText; color: Look.text; selectionColor: Look.gold; selectedTextColor: Look.ink; selectByMouse: true; clip: true
            font { family: Look.plain; pixelSize: 18 * Look.u }
            onTextChanged: field.changed(text)
            Keys.onPressed: e => {
                if (e.key === Qt.Key_Escape) { act.go("back"); e.accepted = true }
                else if (e.key === Qt.Key_Tab || (e.key === Qt.Key_Return || e.key === Qt.Key_Enter) && !(e.modifiers & Qt.ShiftModifier)) { field.done(); e.accepted = true }
            }
        }
        Words { visible: input.text === ""; x: input.x; y: input.y; text: field.hint; plain: true; color: Look.faint; size: 18 }
    }
    component Step: Row {  // these three follow one after the other
        id: step
        property int number
        property string text
        spacing: 11 * Look.u; height: 28 * Look.u
        Rectangle {
            width: 24 * Look.u; height: width; radius: width / 2; color: "#1fffffff"; antialiasing: true; anchors.verticalCenter: parent.verticalCenter
            Words { anchors.centerIn: parent; text: step.number; size: 13.5 }
        }
        Words { text: step.text; size: 18; anchors.verticalCenter: parent.verticalCenter }
    }

    Column {
        x: 64 * Look.u; y: 84 * Look.u; width: 330 * Look.u; spacing: 10 * Look.u
        Words { width: parent.width; text: ui.title; size: 38; wrapMode: Text.WordWrap; font { family: Look.title; letterSpacing: -0.5 * Look.u } }
        Words { width: parent.width; wrapMode: Text.WordWrap; text: ui.sub; plain: true; size: 18 }
        Row {
            spacing: 11 * Look.u; height: 42 * Look.u
            Glyph { control: "r2"; size: 34 * Look.u; anchors.verticalCenter: parent.verticalCenter }
            Words { anchors.verticalCenter: parent.verticalCenter; text: ui.makeHow; plain: true; size: 16.5; color: "#d3d8ec" }
        }
    }

    Pane {
        id: box
        x: 424 * Look.u; y: 84 * Look.u; width: page.width - x - 64 * Look.u; height: form.height + 44 * Look.u; dark: 0.66
        Column {
            id: form
            x: 24 * Look.u; y: 20 * Look.u; width: parent.width - 2 * x; spacing: 9 * Look.u
            Step { number: 1; text: ui.makeSay[0] }
            Field { id: say; objectName: "sayField"; width: parent.width; hint: ui.makeSay[1]; onChanged: words => act.draft("say", words); onDone: what.forceActiveFocus() }
            Item { width: 1; height: 1 }
            Step { number: 2; text: ui.makeThen }
            Item {
                id: kinds
                width: parent.width; height: 70 * Look.u
                readonly property real wide: (width - 2 * 10 * Look.u) / 3
                readonly property int at: Math.max(0, ui.makeKinds.findIndex(kind => kind[0] === ui.draftKind))
                Repeater {
                    model: ui.makeKinds
                    Rectangle {
                        required property int index
                        x: index * (kinds.wide + 10 * Look.u); width: kinds.wide; height: kinds.height; radius: 16 * Look.u; antialiasing: true; color: "#12ffffff"; border { width: 1; color: Look.line }
                    }
                }
                Gold {
                    x: kinds.at * (kinds.wide + 10 * Look.u); width: kinds.wide; height: kinds.height; radius: 16 * Look.u
                    Behavior on x { NumberAnimation { duration: 280; easing.type: Easing.OutQuint } }
                }
                Repeater {
                    model: ui.makeKinds
                    Item {
                        required property var modelData
                        required property int index
                        readonly property bool now: kinds.at === index
                        x: index * (kinds.wide + 10 * Look.u); width: kinds.wide; height: kinds.height
                        Column {
                            x: 16 * Look.u; anchors.verticalCenter: parent.verticalCenter; width: parent.width - 2 * x; spacing: 1 * Look.u
                            Words { width: parent.width; elide: Text.ElideRight; text: modelData[1]; size: 17.5; color: now ? Look.ink : Look.text; Behavior on color { ColorAnimation { duration: 160 } } }
                            Words { width: parent.width; elide: Text.ElideRight; text: modelData[2]; plain: true; size: 14; color: now ? Look.inkSoft : Look.soft; Behavior on color { ColorAnimation { duration: 160 } } }
                        }
                        MouseArea { anchors.fill: parent; cursorShape: Qt.PointingHandCursor; onClicked: { act.go("kind " + modelData[0]); what.forceActiveFocus() } }
                    }
                }
            }
            Item { width: 1; height: 1 }
            Step { number: 3; text: ui.makeWhat[ui.draftKind][0] }
            Field { id: what; objectName: "whatField"; width: parent.width; tall: ui.draftKind === "text"; hint: ui.makeWhat[ui.draftKind][1]; onChanged: words => act.draft("what", words); onDone: act.go("save") }
            Item { width: 1; height: 2 }
            Row {
                spacing: 10 * Look.u; height: 44 * Look.u; width: parent.width
                Button { id: save; text: ui.saveWords; main: true; ready: ui.draftOk; size: 17; anchors.verticalCenter: parent.verticalCenter; onClicked: act.go("save") }
                Button { id: leave; text: ui.say.back; size: 17; anchors.verticalCenter: parent.verticalCenter; onClicked: act.go("back") }
                Words { width: parent.width - save.width - leave.width - 26 * Look.u; elide: Text.ElideRight; leftPadding: 6 * Look.u; anchors.verticalCenter: parent.verticalCenter; text: ui.draftHint; plain: true; size: 15.5; color: ui.draftOk ? Look.mint : Look.soft }
            }
        }
    }
}
