import QtQuick

// The playground of the practice page: one small thing to do at a time, with the
// real mouse and real keys. act.play() tells Python what happened; Python
// counts, explains and moves on. Fills the window; the playground is "box".
Item {
    id: play
    property bool on: false     // also while the page fades out
    readonly property real u: Look.u
    readonly property string step: ui.play
    readonly property int count: ui.playCount
    readonly property alias box: box
    property real dragX: 0      // the mouse while a button is held, when there is no hovering
    property real dragY: 0
    property bool dragging: false
    readonly property real mx: dragging ? dragX : hover.point.position.x - box.x
    readonly property real my: dragging ? dragY : hover.point.position.y - box.y
    // Where the mouse should go now, in the window; the self-test steers there.
    readonly property point aim: stage.item && stage.item.aim !== undefined ? Qt.point(box.x + stage.item.aim.x, box.y + stage.item.aim.y) : Qt.point(-1, -1)
    signal wheeled(real by)
    signal typed(int key)

    function tell(what) { act.play(what, 0, 0) }
    function hit(x, y) { act.play("hit", box.x + x, box.y + y) }
    function near(x, y, r) { return (hover.hovered || dragging) && Math.hypot(mx - x, my - y) <= r }

    HoverHandler { id: hover }
    WheelHandler {
        acceptedDevices: PointerDevice.Mouse | PointerDevice.TouchPad
        onWheel: e => play.wheeled(e.angleDelta.y)
    }

    component Disc: Rectangle { radius: width / 2; height: width; antialiasing: true }
    component Paper: Rectangle { antialiasing: true; gradient: Gradient { GradientStop { position: 0; color: "#ffffff" } GradientStop { position: 1; color: "#dfe3f1" } } }

    Pane {
        id: box
        x: 64 * play.u; width: parent.width - 2 * x
        height: 288 * play.u; y: parent.height - height - 78 * play.u
        radius: 26 * play.u; dark: 0.7

        Loader {
            id: stage
            anchors.fill: parent
            active: play.on
            sourceComponent: ({ move: goals, click: goals, slow: goals, drag: ball, right: file, double: folder,
                                scroll: list, keys: grid, approve: ask, menu: wheel, prompts: wheel,
                                speak: talk, order: talk, hints: start, pause: start })[play.step] || null
            onLoaded: appear.restart()
            NumberAnimation { id: appear; target: stage; property: "opacity"; from: 0; to: 1; duration: 320; easing.type: Easing.OutCubic }
        }

        Disc {  // a ring around the mouse, so that the eye finds it
            visible: (hover.hovered || play.dragging) && play.my > 0 && play.my < box.height && play.mx > 0 && play.mx < box.width
            x: play.mx - width / 2; y: play.my - height / 2; width: 56 * play.u
            color: "#14ffffff"; border { width: 1.5; color: "#70ffffff" }
        }

        Row {  // how many times, and how many are done
            anchors { right: parent.right; rightMargin: 22 * play.u; top: parent.top; topMargin: 20 * play.u }
            spacing: 8 * play.u; visible: ui.playNeed > 1
            Repeater {
                model: ui.playNeed
                Disc {
                    required property int index
                    width: 12 * play.u; color: index < play.count ? Look.mint : "#30ffffff"
                    scale: index < play.count ? 1.15 : 1
                    Behavior on color { ColorAnimation { duration: 200 } }
                    Behavior on scale { NumberAnimation { duration: 300; easing { type: Easing.OutBack; overshoot: 3 } } }
                }
            }
        }
    }

    // ---------- circles to reach, to click, and small ones ----------
    Component {
        id: goals
        Item {
            id: g
            readonly property var places: ({ move: [[0.80, 0.52], [0.17, 0.40], [0.50, 0.70]],
                                             click: [[0.24, 0.58], [0.62, 0.36], [0.86, 0.66]],
                                             slow: [[0.68, 0.44], [0.30, 0.62]] })[play.step] || [[0.5, 0.5]]
            readonly property int n: Math.min(play.count, places.length - 1)
            readonly property real gx: places[n][0] * width
            readonly property real gy: places[n][1] * height
            readonly property point aim: Qt.point(gx, gy)
            readonly property bool small: play.step === "slow"
            readonly property bool over: play.count >= ui.playNeed
            readonly property real size: (small ? 27 : 96) * play.u
            readonly property bool inside: !over && play.near(gx, gy, size / 2)
            onInsideChanged: play.tell(inside ? "inside" : "outside")
            readonly property bool close: small && !over && play.near(gx, gy, 110 * play.u)
            onCloseChanged: play.tell(close ? "close" : "far")
            onGxChanged: pop.restart()

            Timer { running: play.step === "move" && g.inside; interval: 200; onTriggered: play.hit(g.gx, g.gy) }
            Item {
                id: goal
                x: g.gx; y: g.gy; visible: !g.over
                NumberAnimation { id: pop; target: goal; property: "scale"; from: 0.2; to: 1; duration: 420; easing { type: Easing.OutBack; overshoot: 1.8 } }
                Disc {  // breathes
                    id: aura
                    property real t: 0
                    anchors.centerIn: parent; width: g.size + (18 + 30 * t) * play.u
                    color: "transparent"; border { width: 2.5 * play.u; color: Look.gold } opacity: 0.75 * (1 - t)
                    NumberAnimation on t { from: 0; to: 1; duration: 1300; loops: Animation.Infinite; running: ui.awake; easing.type: Easing.OutCubic }
                }
                Disc { anchors.centerIn: parent; width: g.size; color: "#38ffb838"; border { width: 2.5 * play.u; color: Look.gold } }
                Gold { anchors.centerIn: parent; width: g.size; height: width; radius: width / 2; opacity: g.inside ? 1 : 0; Behavior on opacity { NumberAnimation { duration: 120 } } }
                Words { anchors.centerIn: parent; visible: play.step === "click"; text: ui.say.click; color: g.inside ? Look.ink : Look.text }
            }
            MouseArea {
                anchors.fill: parent; acceptedButtons: Qt.LeftButton | Qt.RightButton
                enabled: play.step !== "move" && !g.over
                onPressed: e => { if (!g.inside) play.tell("missed"); else if (e.button === Qt.RightButton) play.tell("right") }
                onClicked: e => { if (g.inside && e.button === Qt.LeftButton) play.hit(g.gx, g.gy) }
            }
        }
    }

    // ---------- a ball to carry ----------
    Component {
        id: ball
        Item {
            id: b
            readonly property real hx: width * 0.20
            readonly property real hy: height * 0.52
            readonly property point aim: held ? Qt.point(rx, ry) : Qt.point(bx, by)
            readonly property real rx: width * 0.78
            readonly property real ry: height * 0.52
            property real bx: hx
            property real by: hy
            property bool held: false
            property bool there: false
            readonly property bool inside: !there && play.near(bx, by, 40 * play.u)
            onInsideChanged: play.tell(inside ? "inside" : "outside")

            Disc {
                x: b.rx - width / 2; y: b.ry - height / 2; width: 128 * play.u
                color: b.there ? "#304be3a0" : "#12ffffff"; border { width: 2.5 * play.u; color: b.there ? Look.mint : Look.gold }
                Words { anchors.centerIn: parent; visible: !b.there; text: ui.say.here; opacity: 0.85 }
            }
            Row {  // the way there
                x: b.hx + 70 * play.u; y: (b.hy + b.ry) / 2 - 3 * play.u; spacing: 23 * play.u; visible: !b.there
                Repeater { model: Math.max(0, Math.floor((b.rx - b.hx - 210 * play.u) / (30 * play.u))); Disc { width: 7 * play.u; color: "#38ffffff" } }
            }
            Gold {
                x: b.bx - width / 2; y: b.by - height / 2; width: 74 * play.u; height: width; radius: width / 2
                scale: b.held ? 1.12 : b.inside ? 1.04 : 1
                Behavior on scale { NumberAnimation { duration: 160; easing.type: Easing.OutBack } }
            }
            ParallelAnimation {
                id: home
                NumberAnimation { target: b; property: "bx"; to: b.hx; duration: 420; easing.type: Easing.OutBack }
                NumberAnimation { target: b; property: "by"; to: b.hy; duration: 420; easing.type: Easing.OutBack }
            }
            MouseArea {
                anchors.fill: parent; enabled: !b.there
                onPressed: e => {
                    play.dragX = e.x; play.dragY = e.y; play.dragging = true
                    if (Math.hypot(e.x - b.bx, e.y - b.by) > 44 * play.u) return play.tell("missed")
                    home.stop(); b.held = true; play.tell("grabbed")
                }
                onPositionChanged: e => {
                    play.dragX = e.x; play.dragY = e.y
                    if (b.held) { b.bx = Math.max(0, Math.min(b.width, e.x)); b.by = Math.max(0, Math.min(b.height, e.y)) }
                }
                onReleased: {
                    play.dragging = false
                    if (!b.held) return
                    b.held = false
                    if (Math.hypot(b.bx - b.rx, b.by - b.ry) < 58 * play.u) { b.there = true; b.bx = b.rx; b.by = b.ry; play.hit(b.rx, b.ry) }
                    else { home.restart(); play.tell("dropped") }
                }
                onCanceled: { play.dragging = false; if (b.held) { b.held = false; home.restart() } }
            }
        }
    }

    // ---------- a file with a menu ----------
    Component {
        id: file
        Item {
            id: f
            property bool menu: false
            readonly property point aim: Qt.point(cx, cy)
            readonly property real cx: width * 0.42
            readonly property real cy: height * 0.52
            readonly property bool inside: !menu && Math.abs(play.mx - cx) < 78 * play.u && Math.abs(play.my - cy) < 96 * play.u && hover.hovered
            onInsideChanged: play.tell(inside ? "inside" : "outside")
            Paper {
                x: f.cx - width / 2; y: f.cy - height / 2; width: 140 * play.u; height: 176 * play.u; radius: 16 * play.u
                border { width: 3 * play.u; color: f.inside || f.menu ? Look.gold : "#80ffb838" }
                Behavior on border.color { ColorAnimation { duration: 140 } }
                Column {
                    x: 24 * play.u; y: 30 * play.u; spacing: 13 * play.u
                    Repeater { model: [0.62, 0.9, 0.75, 0.9]
                        Rectangle { required property real modelData; width: 92 * play.u * modelData; height: 7 * play.u; radius: height / 2; color: "#b3b9d3" } }
                }
                Words { anchors { horizontalCenter: parent.horizontalCenter; bottom: parent.bottom; bottomMargin: 14 * play.u } text: ui.say.file; color: Look.night }
            }
            Rectangle {
                x: f.cx + 40 * play.u; y: f.cy - 70 * play.u; width: 210 * play.u; height: 142 * play.u; radius: 15 * play.u; color: "#f52a2d45"; border { width: 1; color: "#40ffffff" }
                antialiasing: true; transformOrigin: Item.TopLeft; scale: f.menu ? 1 : 0.5; opacity: f.menu ? 1 : 0
                Behavior on scale { NumberAnimation { duration: 240; easing { type: Easing.OutBack; overshoot: 1.6 } } }
                Behavior on opacity { NumberAnimation { duration: 130 } }
                Column {
                    x: 22 * play.u; y: 17 * play.u; spacing: 13 * play.u
                    Repeater { model: ui.say.file_menu; Words { required property string modelData; text: modelData; size: 18 } }
                }
            }
            MouseArea {
                anchors.fill: parent; acceptedButtons: Qt.LeftButton | Qt.RightButton; enabled: !f.menu
                onPressed: e => {
                    if (!f.inside) play.tell("missed")
                    else if (e.button === Qt.LeftButton) play.tell("left")
                    else { f.menu = true; play.hit(e.x, e.y) }
                }
            }
        }
    }

    // ---------- a folder that opens ----------
    Component {
        id: folder
        Item {
            id: d
            property bool open: false
            readonly property point aim: Qt.point(cx, cy)
            readonly property real cx: width / 2
            readonly property real cy: height * 0.52
            readonly property bool inside: !open && Math.abs(play.mx - cx) < 104 * play.u && Math.abs(play.my - cy) < 80 * play.u && hover.hovered
            onInsideChanged: play.tell(inside ? "inside" : "outside")
            Item {
                x: d.cx - width / 2; y: d.cy - height / 2; width: 190 * play.u; height: 142 * play.u
                scale: d.inside ? 1.04 : 1
                Behavior on scale { NumberAnimation { duration: 180; easing.type: Easing.OutBack } }
                Rectangle { width: 82 * play.u; height: 40 * play.u; radius: 12 * play.u; color: "#c07d12"; antialiasing: true }
                Rectangle { y: 18 * play.u; width: parent.width; height: parent.height - y; radius: 16 * play.u; color: "#c07d12"; antialiasing: true }
                Paper {  // what is inside
                    x: 24 * play.u; width: parent.width - 48 * play.u; height: 80 * play.u; radius: 9 * play.u
                    y: d.open ? -22 * play.u : 34 * play.u
                    Behavior on y { NumberAnimation { duration: 380; easing { type: Easing.OutBack; overshoot: 1.7 } } }
                    Words { x: 16 * play.u; y: 11 * play.u; text: ui.say.opened; color: Look.night; visible: d.open }
                }
                Gold {
                    y: (d.open ? 58 : 34) * play.u; width: parent.width; height: parent.height - y; radius: 16 * play.u
                    Behavior on y { NumberAnimation { duration: 300; easing.type: Easing.OutCubic } }
                }
            }
            Timer { id: single; interval: 500; onTriggered: play.tell("single") }
            MouseArea {
                anchors.fill: parent; enabled: !d.open
                onPressed: if (!d.inside) play.tell("missed")
                onClicked: if (d.inside) single.restart()
                onDoubleClicked: e => { if (!d.inside) return; single.stop(); d.open = true; play.hit(e.x, e.y) }
            }
        }
    }

    // ---------- a long page ----------
    Component {
        id: list
        Item {
            id: l
            property real at: 0
            property real shownAt: at
            readonly property real row: 37 * play.u
            readonly property int goal: 24
            readonly property point aim: Qt.point(width / 2, height / 2 + off)
            readonly property real off: (goal + 0.5) * row - shownAt - page.height / 2   // of the golden line from the middle
            readonly property bool there: play.count > 0
            Behavior on shownAt { SmoothedAnimation { velocity: -1; duration: 110 } }
            Connections { target: play; function onWheeled(by) { if (!l.there) l.at = Math.max(0, Math.min(34 * l.row - page.height, l.at - by * 0.72 * play.u)) } }
            Timer { running: !l.there && Math.abs(l.off) < 1.3 * l.row; interval: 320; onTriggered: play.hit(page.x + page.width / 2, page.y + page.height / 2) }
            Item {
                id: page
                anchors.horizontalCenter: parent.horizontalCenter; y: 18 * play.u; width: Math.min(620 * play.u, parent.width - 60 * play.u); height: parent.height - 36 * play.u; clip: true
                Repeater {
                    model: 34
                    Item {
                        id: entry
                        required property int index
                        readonly property bool goal: index === l.goal
                        y: index * l.row - l.shownAt; width: page.width; height: l.row - 7 * play.u
                        Rectangle { visible: !entry.goal; anchors.fill: parent; radius: 9 * play.u; color: "#12ffffff"; antialiasing: true }
                        Rectangle { visible: !entry.goal; x: 16 * play.u; anchors.verticalCenter: parent.verticalCenter; height: 6 * play.u; radius: height / 2; antialiasing: true
                                    width: page.width * [0.62, 0.78, 0.5, 0.7, 0.84][entry.index % 5]; color: "#2effffff" }
                        Gold { visible: entry.goal && !l.there; anchors.fill: parent; radius: 9 * play.u }
                        Rectangle { visible: entry.goal && l.there; anchors.fill: parent; radius: 9 * play.u; color: Look.mint; antialiasing: true }
                        Words { visible: entry.goal; anchors.centerIn: parent; text: l.there ? ui.say.found : ui.say.middle; color: Look.ink; size: 17 }
                    }
                }
            }
            Repeater {  // the middle
                model: [-1, 1]
                Rectangle { required property int modelData; x: page.x + (modelData < 0 ? -26 * play.u : page.width + 12 * play.u); y: page.y + page.height / 2 - height / 2
                            width: 14 * play.u; height: 4 * play.u; radius: height / 2; color: Look.gold; antialiasing: true }
            }
            Words {  // how to get there
                x: page.x + page.width + 44 * play.u; anchors.verticalCenter: parent.verticalCenter; visible: !l.there && l.width - x > 90 * play.u
                text: l.off > 0 ? ui.say.down : ui.say.up; plain: true
            }
        }
    }

    // ---------- tiles for the arrow keys ----------
    Component {
        id: grid
        Item {
            id: t
            property int sx: 0
            property int sy: 0
            readonly property var place: [[3, 1], [1, 0]][Math.min(play.count, 1)]
            readonly property real side: 100 * play.u
            readonly property real gap: 14 * play.u
            readonly property bool over: play.count >= ui.playNeed
            function way() { return sx < place[0] ? "dpad_right" : sx > place[0] ? "dpad_left" : sy < place[1] ? "dpad_down" : sy > place[1] ? "dpad_up" : "face_left" }
            function lead() { play.tell("toward " + way()) }
            Component.onCompleted: lead()
            onPlaceChanged: lead()
            Connections {
                target: play
                function onTyped(key) {
                    if (t.over) return
                    if (key === Qt.Key_Left) t.sx = Math.max(0, t.sx - 1)
                    else if (key === Qt.Key_Right) t.sx = Math.min(5, t.sx + 1)
                    else if (key === Qt.Key_Up) t.sy = 0
                    else if (key === Qt.Key_Down) t.sy = 1
                    else if (key === Qt.Key_Return || key === Qt.Key_Enter) {
                        if (t.way() !== "face_left") return play.tell("enter")
                        play.hit(rows.x + (t.sx + 0.5) * t.side + t.sx * t.gap, rows.y + (t.sy + 0.5) * t.side + t.sy * t.gap)
                    } else return
                    t.lead()
                }
            }
            Item {
                id: rows
                anchors.centerIn: parent; width: 6 * t.side + 5 * t.gap; height: 2 * t.side + t.gap
                Repeater {
                    model: 12
                    Rectangle {
                        required property int index
                        readonly property bool goal: !t.over && index % 6 === t.place[0] && Math.floor(index / 6) === t.place[1]
                        x: (index % 6) * (t.side + t.gap); y: Math.floor(index / 6) * (t.side + t.gap); width: t.side; height: t.side; radius: 20 * play.u
                        color: "#14ffffff"; border { width: 1; color: Look.line } antialiasing: true
                        Gold { anchors.fill: parent; radius: parent.radius; opacity: parent.goal ? 1 : 0; Behavior on opacity { NumberAnimation { duration: 200 } } }
                        Words { anchors.centerIn: parent; visible: parent.goal; text: ui.say.enter; color: Look.ink }
                    }
                }
                Rectangle {
                    x: t.sx * (t.side + t.gap) - 5 * play.u; y: t.sy * (t.side + t.gap) - 5 * play.u; width: t.side + 10 * play.u; height: width; radius: 24 * play.u
                    color: "transparent"; border { width: 3.5 * play.u; color: "white" } antialiasing: true
                    Behavior on x { SpringAnimation { spring: 5; damping: 0.38; epsilon: 0.2 } }
                    Behavior on y { SpringAnimation { spring: 5; damping: 0.38; epsilon: 0.2 } }
                }
            }
        }
    }

    // ---------- a program that asks for permission ----------
    Component {
        id: ask
        Item {
            id: k
            readonly property bool over: play.count > 0
            Rectangle {
                anchors.centerIn: parent; width: 620 * play.u; height: 196 * play.u; radius: 20 * play.u; color: "#1affffff"; border { width: 1; color: "#33ffffff" } antialiasing: true
                Words { x: 28 * play.u; y: 22 * play.u; text: k.over ? ui.say.running : ui.say.may_i; size: 21 }
                Rectangle {
                    x: 28 * play.u; y: 62 * play.u; width: parent.width - 2 * x; height: 42 * play.u; radius: 10 * play.u; color: "#6605060c"; antialiasing: true
                    Text { x: 14 * play.u; anchors.verticalCenter: parent.verticalCenter; text: "npm test"; color: Look.soft; font { family: "Consolas"; pixelSize: 16 * play.u } }
                }
                Row {
                    anchors { right: parent.right; rightMargin: 28 * play.u } y: 126 * play.u; spacing: 12 * play.u
                    Repeater {
                        model: ui.playAsk   // yes and no
                        Rectangle {
                            required property string modelData
                            required property int index
                            readonly property bool yes: index === 1
                            width: 160 * play.u; height: 46 * play.u; radius: 13 * play.u; color: yes && k.over ? Look.mint : "#1affffff"; antialiasing: true
                            border { width: yes ? 2 * play.u : 1; color: yes ? Look.gold : "#33ffffff" }
                            Gold { visible: parent.yes && ui.playHold > 0.05; height: parent.height; radius: parent.radius; width: Math.max(2 * radius, parent.width * ui.playHold) }
                            Words { anchors.centerIn: parent; text: modelData; color: parent.yes && (k.over || ui.playHold > 0.5) ? Look.ink : Look.text }
                        }
                    }
                }
            }
        }
    }

    // ---------- the round menu and the saved prompts; they open above everything else ----------
    Component {
        id: wheel
        Item {
            id: m
            readonly property bool texts: play.step === "prompts"
            readonly property bool over: play.count >= ui.playNeed
            Column {
                anchors.centerIn: parent; spacing: 22 * play.u
                Row {
                    anchors.horizontalCenter: parent.horizontalCenter; spacing: 20 * play.u; height: 78 * play.u
                    Repeater {
                        model: m.texts ? ["l2", "face_up", "", "ls", "", "face_down"] : ["face_up", "", "ls", "", "face_down"]
                        Item {
                            required property string modelData
                            width: modelData ? one.width : then.width; height: 78 * play.u
                            Glyph { id: one; visible: !!modelData; control: modelData || "ls"; size: (modelData === "l2" ? 56 : modelData === "ls" ? 60 : 68) * play.u; anchors.verticalCenter: parent.verticalCenter }
                            Words { id: then; visible: !modelData; text: ui.say.then; plain: true; anchors.verticalCenter: parent.verticalCenter }
                        }
                    }
                }
                Rectangle {  // the text box that a prompt is written into
                    visible: m.texts; anchors.horizontalCenter: parent.horizontalCenter; antialiasing: true
                    width: 560 * play.u; height: 52 * play.u; radius: 14 * play.u; color: "#3d06070d"; border { width: 1.5; color: m.over ? Look.mint : "#33ffffff" }
                    Words { x: 18 * play.u; anchors.verticalCenter: parent.verticalCenter; text: m.over ? ui.playPrompt : ui.say.written_here; plain: true; size: 18
                            color: m.over ? Look.text : Look.faint }
                }
                Words {
                    visible: !m.texts; anchors.horizontalCenter: parent.horizontalCenter; size: 23
                    text: m.over ? ui.say.that_is_all : play.count === 0 ? ui.say.choose_save : ui.say.choose_undo
                }
            }
        }
    }

    // ---------- what the microphone hears, and what was understood ----------
    Component {
        id: talk
        Item {
            Column {
                anchors.centerIn: parent; spacing: 16 * play.u; width: parent.width - 120 * play.u
                Row {
                    anchors.horizontalCenter: parent.horizontalCenter; spacing: 14 * play.u; height: 74 * play.u
                    Glyph { visible: play.step === "order"; control: "l2"; size: 58 * play.u; anchors.verticalCenter: parent.verticalCenter }
                    Glyph { control: "r2"; size: 58 * play.u; anchors.verticalCenter: parent.verticalCenter }
                    Item { width: 8 * play.u; height: 1 }
                    Waves { mic: ui.mic; level: ui.micLevel; count: 11; thick: 8 * play.u; tall: 72 * play.u; anchors.verticalCenter: parent.verticalCenter }
                }
                Words {
                    width: parent.width; horizontalAlignment: Text.AlignHCenter; wrapMode: Text.WordWrap; maximumLineCount: 2; elide: Text.ElideRight; size: 23
                    text: ui.heard !== "" ? "\"" + ui.heard + "\"" : ui.mic === "listening" ? ui.say.speak : ui.mic === "thinking" ? ui.say.thinking
                          : ui.mic === "opening" ? ui.say.opening : play.step === "speak" ? ui.say.hold_speak : ui.say.hold_order
                }
                Words {
                    visible: ui.means !== ""; width: parent.width; horizontalAlignment: Text.AlignHCenter; text: ui.means; size: 19
                    color: ui.heardGood ? Look.mint : Look.gold
                }
            }
        }
    }

    // ---------- the button that shows the list and stops everything ----------
    Component {
        id: start
        Item {
            id: s
            readonly property bool stopped: play.step === "pause" && play.count === 1
            Column {
                anchors.centerIn: parent; spacing: 20 * play.u
                Glyph { anchors.horizontalCenter: parent.horizontalCenter; control: "mid_right"; size: 80 * play.u }
                Rectangle {  // the second it has to be held
                    visible: play.step === "pause"; anchors.horizontalCenter: parent.horizontalCenter; antialiasing: true
                    width: 340 * play.u; height: 14 * play.u; radius: height / 2; color: "#22ffffff"
                    Gold { width: Math.max(height, parent.width * ui.playHold); height: parent.height; radius: height / 2; visible: ui.playHold > 0.02 }
                }
                Words {
                    anchors.horizontalCenter: parent.horizontalCenter; size: 23
                    text: play.step === "hints" ? (play.count === 0 ? ui.say.press_once : ui.say.press_again)
                          : play.count === 0 ? ui.say.hold_second : s.stopped ? ui.say.paused : ui.say.going
                }
            }
        }
    }
}
