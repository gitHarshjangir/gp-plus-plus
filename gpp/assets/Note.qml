import QtQuick

// Something the person should read now; it shakes when a press was wrong.
Item {
    id: note
    property bool on: ui.note !== ""
    property bool bad: ui.noteBad
    property string words: ui.note
    height: on ? box.height : 0
    opacity: on ? 1 : 0
    Behavior on height { NumberAnimation { duration: 260; easing.type: Easing.OutCubic } }
    Behavior on opacity { NumberAnimation { duration: 200 } }
    onWordsChanged: if (words !== "") { said.text = words; if (bad) shake.restart() }
    Connections { target: act; function onWrong() { if (note.on) shake.restart() } }
    Pane {
        id: box
        width: parent.width; height: said.implicitHeight + 26 * Look.u; radius: 16 * Look.u; dark: 0.8; level: 3
        visible: note.opacity > 0.01
        Rectangle { anchors.fill: parent; radius: parent.radius; antialiasing: true; color: note.bad ? "#30ffab2e" : "#305d8dff"; border { width: 1; color: note.bad ? "#a0ffb838" : "#8074a8ff" } }
        Icon { x: 15 * Look.u; y: 15 * Look.u; text: note.bad ? "\ue7ba" : "\ue946"; size: 18; color: note.bad ? Look.goldTop : "#a9c8ff" }
        Words {
            id: said
            x: 44 * Look.u; y: 12 * Look.u; width: parent.width - 60 * Look.u; size: 17.5; wrapMode: Text.WordWrap
            color: note.bad ? "#ffe6b0" : "#e2ebff"
        }
        SequentialAnimation {
            id: shake
            NumberAnimation { target: box; property: "x"; to: -9 * Look.u; duration: 50 }
            NumberAnimation { target: box; property: "x"; to: 8 * Look.u; duration: 80 }
            NumberAnimation { target: box; property: "x"; to: -5 * Look.u; duration: 70 }
            NumberAnimation { target: box; property: "x"; to: 0; duration: 90; easing.type: Easing.OutQuad }
        }
    }
}
