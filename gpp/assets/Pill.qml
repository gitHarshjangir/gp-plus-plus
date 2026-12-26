import QtQuick

// The small bar at the top of the screen while the controller drives the PC. At rest it is
// hardly there: a breath of glass with the name of the program in front. It never takes a
// click. "over" is filled from overlay.py.
Item {
    id: root
    readonly property var tones: ({ on: Look.mint, did: Look.sky, warn: Look.gold, bad: Look.coral, ask: Look.gold, point: Look.gold })
    readonly property color tone: over.layer && over.kind === "on" ? Look.gold : tones[over.kind] || "white"
    readonly property bool talking: over.mic !== ""
    readonly property bool asking: (over.kind === "ask" || over.kind === "point") && !talking   // a certain button is meant
    readonly property bool open: over.words !== "" || over.hold > 0 || talking
    readonly property bool named: !open && over.app !== ""   // at rest it says which program is in front
    readonly property string app: over.app
    property bool fresh: false                               // and for a moment it says so more clearly
    onAppChanged: { fresh = true; seen.restart() }
    Timer { id: seen; interval: 1500; onTriggered: root.fresh = false }

    component Line: Words { anchors.verticalCenter: parent.verticalCenter; style: Text.Outline; styleColor: "#4d000000"; Behavior on opacity { NumberAnimation { duration: 160 } } }

    Rectangle {
        id: pill
        readonly property real glass: root.open ? 0.80 : root.fresh ? 0.62 : 0.36
        anchors.horizontalCenter: parent.horizontalCenter
        y: over.visible ? 5 : -60
        width: root.open ? Math.max(words.width, 30) + (root.talking ? 72 : 54) + (refuse.visible ? refuse.width + 18 : 0) : root.named ? name.width + 33 : 22
        height: root.open ? 34 : 22; radius: height / 2; antialiasing: true
        color: Qt.rgba(Look.night.r, Look.night.g, Look.night.b, glass)
        border { width: 1; color: over.mic === "listening" ? Look.mint : root.asking ? Look.gold : root.open ? "#3dffffff" : "#2bffffff" }
        opacity: over.faint ? 0.10 : !root.open && over.film ? 0 : 1
        clip: true
        Behavior on y { NumberAnimation { duration: 380; easing.type: Easing.OutQuint } }
        Behavior on width { NumberAnimation { duration: 360; easing { type: Easing.OutBack; overshoot: 1.1 } } }
        Behavior on height { NumberAnimation { duration: 260; easing.type: Easing.OutQuint } }
        Behavior on opacity { NumberAnimation { duration: 180 } }
        Behavior on color { ColorAnimation { duration: 260 } }

        Rectangle {  // how far a button is that has to be held
            height: parent.height; radius: height / 2; width: Math.max(height, parent.width * over.hold); visible: over.hold > 0; antialiasing: true
            gradient: Gradient { GradientStop { position: 0; color: "#a6ffd976" } GradientStop { position: 1; color: "#a6f9a31d" } }
            Behavior on width { enabled: over.hold > 0.25; NumberAnimation { duration: 70 } }
        }
        Waves { visible: root.talking; mic: over.mic; level: over.level; count: 5; thick: 3.5; tall: 22; x: 15; anchors.verticalCenter: parent.verticalCenter }
        Glyph { visible: root.asking; control: over.kind === "point" ? "face_down" : "face_left"; size: 20; x: 11; anchors.verticalCenter: parent.verticalCenter }
        Item {  // the plus of GP++
            visible: !root.talking && !root.asking
            x: root.open ? 14 : root.named ? 9 : (pill.width - width) / 2
            anchors.verticalCenter: parent.verticalCenter
            width: root.open ? 13 : 9; height: width
            Behavior on x { NumberAnimation { duration: 260; easing.type: Easing.OutQuint } }
            Behavior on width { NumberAnimation { duration: 260 } }
            Repeater {
                model: [[1, 0.36], [0.36, 1]]
                Rectangle { required property var modelData; anchors.centerIn: parent; width: parent.width * modelData[0]; height: parent.width * modelData[1]; radius: parent.width * 0.1
                            color: root.tone; antialiasing: true; Behavior on color { ColorAnimation { duration: 200 } } }
            }
        }
        Row {  // and the other button, for a no
            id: refuse
            visible: root.asking && over.no !== ""; x: words.x + words.width + 18; anchors.verticalCenter: parent.verticalCenter; spacing: 7
            Glyph { control: "face_right"; size: 20; anchors.verticalCenter: parent.verticalCenter }
            Line { text: over.no; size: words.size }
        }
        Line { id: name; x: 23; width: Math.min(implicitWidth, 220); elide: Text.ElideRight; text: over.app; size: 11.5; opacity: root.named ? 0.94 : 0 }
        Line {
            id: words
            x: root.talking ? 54 : root.asking ? 38 : 35; width: Math.min(implicitWidth, 760); elide: root.talking ? Text.ElideLeft : Text.ElideRight  // of a long sentence the end is new
            property string last
            text: over.hold > 0 ? over.holdWords : over.words !== "" ? over.words : last
            onTextChanged: if (text !== "") last = text
            size: 14.5; opacity: root.open ? 1 : 0
        }
    }
}
