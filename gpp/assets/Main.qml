import QtQuick

// Everything drawn over the 3D model. "ui" holds what to show (set from Python),
// "act" receives what the person does.
Item {
    id: root
    focus: true

    readonly property real u: Math.max(0.70, Math.min(1.3, Math.min(width / 1180, height / 690)))
    readonly property real inset: 64 * u
    readonly property bool practising: ui.page === "practice"
    readonly property bool guiding: ui.page === "setup" || ui.page === "test" || practising
    readonly property bool talking: ui.page === "voice" || ui.page === "make"
    readonly property bool side: ui.page !== "intro" && !guiding && !talking
    Binding { target: Look; property: "u"; value: root.u }

    // When the mouse was last moved. A tile that appears under a resting mouse gets
    // hover events as well, but nobody has chosen it.
    property bool moved: false
    Timer { id: still; interval: 100; onTriggered: root.moved = false }
    HoverHandler {
        property point last
        property real lastAt: 0
        onPointChanged: {
            const p = point.position, now = Date.now()
            if (Math.abs(p.x - last.x) + Math.abs(p.y - last.y) < 1) return
            if (now - lastAt < 250) { root.moved = true; still.restart() }  // a single step may be a window that has just appeared
            last = Qt.point(p.x, p.y); lastAt = now
        }
    }

    // A group that belongs to some pages; it fades and rises into place.
    component Page: Item {
        property bool on: false
        property real rise: 26 * root.u
        anchors.fill: parent
        opacity: on ? 1 : 0
        visible: opacity > 0.01
        enabled: on
        Behavior on opacity { NumberAnimation { duration: 260; easing.type: Easing.OutCubic } }
        transform: Translate { y: on ? 0 : rise; Behavior on y { NumberAnimation { duration: 480; easing.type: Easing.OutQuint } } }
    }

    // ---------- the model takes clicks and drags wherever nothing else does ----------
    MouseArea {
        anchors.fill: parent
        hoverEnabled: true
        cursorShape: act.over ? Qt.PointingHandCursor : Qt.ArrowCursor
        onPressed: e => act.press(e.x, e.y)
        onPositionChanged: e => act.move(e.x, e.y, pressed)
        onReleased: e => act.release(e.x, e.y)
    }
    Marker { id: marker; anchors.fill: parent; z: 5 }
    Connections {
        target: act
        function onLearnt(x, y) { marker.learnt(x, y) }
        function onNav(way) { root.go(way) }
        function onChoose(page, tile) { (page === "home" ? homeTiles : setupTiles).chosen = tile }
    }

    // ---------- GP++, large in the intro, then small in the corner ----------
    Item {
        id: brand
        property bool big: ui.page === "intro"
        property bool shown: ui.brand
        readonly property real h: 92 * root.u
        width: letters.width; height: h
        transformOrigin: Item.TopLeft
        scale: big ? 1 : 0.27
        x: big ? (root.width - width) / 2 : root.inset
        y: big ? root.height - h - 118 * root.u : 33 * root.u
        Behavior on scale { NumberAnimation { duration: 720; easing.type: Easing.InOutQuart } }
        Behavior on x { enabled: brand.shown; NumberAnimation { duration: 720; easing.type: Easing.InOutQuart } }
        Behavior on y { enabled: brand.shown; NumberAnimation { duration: 720; easing.type: Easing.InOutQuart } }
        Row {
            id: letters
            spacing: 14 * root.u
            Text {
                text: "GP"; color: "white"; height: brand.h; verticalAlignment: Text.AlignVCenter
                font { family: "Bahnschrift"; pixelSize: brand.h * 1.18; weight: Font.Bold }
                opacity: brand.shown ? 1 : 0
                transform: Translate { y: brand.shown ? 0 : 50; Behavior on y { NumberAnimation { duration: 700; easing.type: Easing.OutQuint } } }
                Behavior on opacity { NumberAnimation { duration: 300 } }
            }
            Repeater {
                model: 2
                Item {  // each plus is the cross of a controller
                    id: plus
                    required property int index
                    width: brand.h * 0.62; height: brand.h
                    scale: brand.shown ? 1 : 0
                    rotation: brand.shown ? 0 : -180
                    Behavior on scale { SequentialAnimation { PauseAnimation { duration: 160 + plus.index * 130 } NumberAnimation { duration: 560; easing { type: Easing.OutBack; overshoot: 2 } } } }
                    Behavior on rotation { SequentialAnimation { PauseAnimation { duration: 160 + plus.index * 130 } NumberAnimation { duration: 640; easing.type: Easing.OutQuint } } }
                    Repeater {
                        model: [[1, 0.34], [0.34, 1]]
                        Rectangle {
                            required property var modelData
                            anchors.centerIn: parent; width: plus.width * modelData[0]; height: plus.width * modelData[1]; radius: plus.width * 0.095; antialiasing: true
                            color: Look.gold
                        }
                    }
                }
            }
        }
    }
    Words {
        plain: true; anchors.horizontalCenter: parent.horizontalCenter; y: root.height - 84 * root.u
        text: ui.tagline; size: 21
        opacity: ui.brand && ui.page === "intro" ? 1 : 0
        Behavior on opacity { NumberAnimation { duration: 380 } }
    }

    // ---------- controller name, top right ----------
    Rectangle {
        anchors { right: parent.right; rightMargin: root.inset }
        y: 26 * root.u; height: 38 * root.u; width: lead.width + 32 * root.u; radius: height / 2; antialiasing: true
        color: "#12ffffff"; border { width: 1; color: Look.line }
        opacity: ui.page === "intro" ? 0 : 1
        Behavior on opacity { NumberAnimation { duration: 500 } }
        Row {
            id: lead
            anchors.centerIn: parent; spacing: 10 * root.u
            Rectangle {
                anchors.verticalCenter: parent.verticalCenter; antialiasing: true
                width: 9 * root.u; height: width; radius: width / 2; color: ui.pad ? Look.mint : Look.faint
                Behavior on color { ColorAnimation { duration: 300 } }
            }
            Words { anchors.verticalCenter: parent.verticalCenter; text: ui.pad || ui.noPad; size: 15; color: ui.pad ? Look.text : Look.soft }
        }
    }

    // ---------- connect, found, home, setup overview, done ----------
    Page {
        on: root.side
        Column {
            x: root.inset
            y: ui.page === "home" || ui.page === "overview" ? root.height * 0.165 : root.height * 0.36
            Behavior on y { NumberAnimation { duration: 620; easing.type: Easing.InOutQuart } }
            width: root.width * 0.42; spacing: 10 * root.u
            Slide { width: parent.width; words: ui.title; live: root.side; size: 50 }
            Slide { width: parent.width; words: ui.sub; live: root.side; size: 20; lineHeight: 1.1; color: Look.soft; family: Look.plain; delay: 60 }
            Item { width: 1; height: 1 * root.u }
            Note { width: parent.width }
        }
        Row {  // waiting for a controller
            x: root.inset + 2; y: root.height * 0.36 + 140 * root.u; spacing: 12 * root.u
            opacity: ui.page === "connect" ? 1 : 0
            Behavior on opacity { NumberAnimation { duration: 250 } }
            Repeater {
                model: 3
                Rectangle {
                    id: dot
                    required property int index
                    property real t: 0
                    width: 11 * root.u; height: width; radius: width / 2; color: Look.gold; antialiasing: true
                    y: -14 * root.u * t; opacity: 0.45 + 0.55 * t
                    SequentialAnimation on t {
                        loops: Animation.Infinite; running: ui.awake && ui.page === "connect"
                        PauseAnimation { duration: dot.index * 140 }
                        NumberAnimation { to: 1; duration: 320; easing.type: Easing.OutQuad }
                        NumberAnimation { to: 0; duration: 320; easing.type: Easing.InQuad }
                        PauseAnimation { duration: 620 - dot.index * 140 }
                    }
                }
            }
        }
    }

    Page {
        on: ui.page === "home"; rise: 60 * root.u
        Tiles { id: homeTiles; objectName: "homeTiles"; tiles: ui.homeTiles; columns: 5; rows: 2; moved: root.moved
                x: root.inset; y: root.height - height - 74 * root.u; wide: root.width - 2 * root.inset }
        Row {  // how to use the controller here
            x: root.inset + 2; y: root.height - 50 * root.u; spacing: 24 * root.u
            Repeater {
                model: [["dpad", ui.say.choose], ["face_down", ui.say.open]]
                Row {
                    required property var modelData
                    spacing: 9 * root.u
                    Glyph { control: modelData[0]; size: 21 * root.u; anchors.verticalCenter: parent.verticalCenter }
                    Words { text: modelData[1]; plain: true; size: 15 }
                }
            }
        }
    }
    Page {
        on: ui.page === "overview"; rise: 60 * root.u
        Tiles { id: setupTiles; tiles: ui.setupTiles; columns: Math.max(4, ui.setupTiles.length); moved: root.moved
                x: root.inset; y: root.height - height - 104 * root.u; wide: root.width - 2 * root.inset }
    }

    // ---------- setup, test and practice: one instruction at a time ----------
    Page {
        id: guide
        on: root.guiding
        rise: 18 * root.u
        Column {
            x: root.inset; y: (root.practising ? 84 : 104) * root.u
            width: Math.min(root.width * 0.44, 640 * root.u); spacing: 12 * root.u
            move: Transition { NumberAnimation { properties: "y"; duration: 320; easing.type: Easing.OutQuint } }
            Row {
                spacing: 12 * root.u; height: 30 * root.u
                Words { anchors.verticalCenter: parent.verticalCenter; text: ui.group; color: Look.gold; size: 17.5 }
                Words { anchors.verticalCenter: parent.verticalCenter; text: ui.count; plain: true; size: 17.5 }
                Rectangle {  // the last one that worked
                    id: praise
                    property string words: ui.good
                    onWordsChanged: if (words !== "") won.text = words
                    anchors.verticalCenter: parent.verticalCenter; antialiasing: true
                    width: won.implicitWidth + 46 * root.u; height: 30 * root.u; radius: height / 2; color: "#2e4be3a0"; border { width: 1; color: "#664be3a0" }
                    opacity: words !== "" ? 1 : 0; scale: words !== "" ? 1 : 0.7
                    Behavior on opacity { NumberAnimation { duration: 180 } }
                    Behavior on scale { NumberAnimation { duration: 320; easing { type: Easing.OutBack; overshoot: 2.4 } } }
                    Icon { x: 13 * root.u; anchors.verticalCenter: parent.verticalCenter; text: "\ue73e"; size: 14; color: Look.mint }
                    Words { id: won; x: 34 * root.u; anchors.verticalCenter: parent.verticalCenter; color: "#d3ffe9"; size: 15 }
                }
            }
            Slide { width: parent.width; words: ui.ask; live: guide.on; size: 34 }
            Slide { width: parent.width; words: ui.how; live: guide.on; size: 19.5; lineHeight: 1.1; color: "#d3d8ec"; family: Look.plain; delay: 50 }
            Row {  // what may be printed on it, drawn as keys
                visible: ui.prints.length > 0; spacing: 10 * root.u; height: 42 * root.u
                Words { plain: true; anchors.verticalCenter: parent.verticalCenter; text: ui.prints.length > 1 ? ui.say.printed : ui.say.mark; size: 16 }
                Repeater { model: ui.prints; Cap { required property string modelData; text: modelData; size: 36 * root.u; anchors.verticalCenter: parent.verticalCenter } }
            }
            Row {
                visible: ui.job !== ""; spacing: 10 * root.u
                Words { plain: true; text: ui.say.job; size: 16 }
                Words { text: ui.job; size: 16 }
            }
            Row {  // the controls for it, in practice
                visible: root.practising; spacing: 12 * root.u; height: 40 * root.u
                Repeater {
                    model: ui.combo
                    Row {
                        required property string modelData
                        required property int index
                        spacing: 12 * root.u; height: 40 * root.u
                        Icon { visible: parent.index > 0; text: "\ue710"; size: 13; color: Look.faint; anchors.verticalCenter: parent.verticalCenter }
                        Glyph { control: parent.modelData; size: 37 * root.u; anchors.verticalCenter: parent.verticalCenter }
                    }
                }
            }
            Note { width: parent.width; visible: !root.practising }
        }
        Row {
            x: root.inset; y: root.height - (root.practising ? 58 : 136) * root.u; spacing: 9 * root.u
            Repeater {
                model: ui.links
                Button { required property var modelData; text: modelData[1]; onClicked: act.go(modelData[0]) }
            }
        }
    }

    // ---------- practice: do it for real ----------
    Page {
        id: practice
        on: root.practising; rise: 60 * root.u
        Play { id: play; objectName: "play"; anchors.fill: parent; on: practice.visible }
        Note { width: Math.min(560 * root.u, play.box.width - 80 * root.u); x: (root.width - width) / 2; y: play.box.y - 16 * root.u }
    }

    // ---------- voice: all commands, and making one ----------
    Page {
        on: ui.page === "voice"; rise: 40 * root.u
        Voice { id: voice; anchors.fill: parent }
    }
    Page {
        id: makePage
        on: ui.page === "make"; rise: 40 * root.u
        Make { anchors.fill: parent; on: makePage.on; keys: root }
    }

    Page {
        on: root.guiding && !root.practising || ui.page === "overview" || ui.page === "done" && ui.strip !== ""
        rise: 30 * root.u
        Strip { x: root.inset; y: root.height - 74 * root.u; width: root.width - 2 * root.inset }
    }

    // ---------- arrows, Enter and Esc work like the controller ----------
    function go(way) {
        const grid = ui.page === "home" ? homeTiles : ui.page === "overview" ? setupTiles : null
        const side = { left: [-1, 0], right: [1, 0], up: [0, -1], down: [0, 1] }[way]
        if (grid && side) grid.step(...side)
        else if (grid && way === "ok") grid.open()
        else if (way === "ok" && ui.page === "found") act.go("setup")
        else if (way === "back") act.go("back")
    }
    Keys.onPressed: e => {
        const way = { [Qt.Key_Left]: "left", [Qt.Key_Right]: "right", [Qt.Key_Up]: "up", [Qt.Key_Down]: "down", [Qt.Key_Return]: "ok", [Qt.Key_Enter]: "ok",
                      [Qt.Key_Space]: "ok", [Qt.Key_Escape]: "back", [Qt.Key_Backspace]: "back" }[e.key]
        if (ui.page === "intro") act.go("skipintro")
        else if (root.practising && e.key !== Qt.Key_Escape) { play.typed(e.key); e.accepted = true }
        else if (ui.page === "voice" && e.key !== Qt.Key_Escape) { voice.typed(e.key); e.accepted = true }
        else if (way) { root.go(way); e.accepted = true }
    }
}
