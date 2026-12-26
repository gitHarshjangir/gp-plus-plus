import QtQuick

// Sheets of glass on a grid; the gold one glides to the chosen tile.
// A tile is [name, title, subtitle, column, row, columns wide, rows high].
Item {
    id: grid
    property var tiles: []
    property int columns: 3
    property int rows: 1
    property int chosen: 0
    property real th: 112 * Look.u
    property real wide: 0            // of all of them together
    property bool moved: false       // the mouse has just moved; under a resting one nothing is chosen
    readonly property real gap: 14 * Look.u
    readonly property real tw: (wide - (columns - 1) * gap) / columns
    readonly property var current: tiles[chosen] || ["", "", "", 0, 0, 1, 1]
    readonly property var icons: ({
        drive: ["\ue7fc", "face_down"], stop: ["\ue769", "face_right"], practice: ["\uf272", "face_up"], voice: ["\ue720", "face_right"],
        language: ["\uf2b7", "face_up"], speed: ["\uec4a", "face_down"], sound: ["\ue767", "face_left"], overview: ["\ue9e9", "face_left"], test: ["\ue9d5", "face_up"],
        look: ["\ue790", "face_right"], missing: ["\ue7ba", "face_down"], setup: ["\ue72c", "face_left"], back: ["\ue72b", ""] })
    width: wide; height: rows * th + (rows - 1) * gap

    function open(x, y) {
        press.restart()
        if (x === undefined) gold.touch(gold.width / 2, gold.height / 2)
        else gold.touch(x, y)
        act.go(tiles[chosen][0])
    }
    function across(tile) { return tile[5] * tw + (tile[5] - 1) * gap }
    function high(tile) { return tile[6] * th + (tile[6] - 1) * gap }
    function step(dx, dy) {  // to the nearest tile on that side
        const here = current, x = here[3] + here[5] / 2, y = here[4] + here[6] / 2
        let best = -1, close = 1e9
        for (let i = 0; i < tiles.length; i++) {
            const t = tiles[i], ax = t[3] + t[5] / 2 - x, ay = t[4] + t[6] / 2 - y
            const along = ax * dx + ay * dy, beside = Math.abs(ax * dy) + Math.abs(ay * dx)
            const same = dx ? t[4] < here[4] + here[6] && here[4] < t[4] + t[6] : t[3] < here[3] + here[5] && here[3] < t[3] + t[5]
            if (i !== chosen && along > 0.4 && same && along + beside * 0.1 < close) { best = i; close = along + beside * 0.1 }
        }
        if (best >= 0) { chosen = best; act.sound("move", heard(best), dx - dy) }
    }
    function heard(i) { return 1.4 * (tiles[i][3] + tiles[i][5] / 2) / columns - 0.7 }   // where a tile is between the ears
    onTilesChanged: chosen = Math.max(0, Math.min(tiles.length - 1, chosen))
    Timer { id: press; interval: 130 }

    Pane {
        id: gold
        gold: 1; level: 2
        x: grid.current[3] * (grid.tw + grid.gap); y: grid.current[4] * (grid.th + grid.gap)
        width: grid.across(grid.current); height: grid.high(grid.current); radius: 25 * Look.u
        scale: press.running ? 0.96 : 1 + 9 * Look.u / Math.max(1, width)
        Behavior on x { SpringAnimation { spring: 4.2; damping: 0.36; epsilon: 0.2 } }
        Behavior on y { SpringAnimation { spring: 4.2; damping: 0.36; epsilon: 0.2 } }
        Behavior on width { SpringAnimation { spring: 4.2; damping: 0.4; epsilon: 0.2 } }
        Behavior on height { SpringAnimation { spring: 4.2; damping: 0.4; epsilon: 0.2 } }
        Behavior on scale { SpringAnimation { spring: 5; damping: 0.3; epsilon: 0.002 } }
    }
    Repeater {
        model: grid.tiles
        Pane {
            id: tile
            required property var modelData
            required property int index
            readonly property bool on: grid.chosen === index
            readonly property bool big: modelData[6] > 1
            readonly property var icon: grid.icons[modelData[0]]
            readonly property real side: (big ? 26 : 17) * Look.u
            x: modelData[3] * (grid.tw + grid.gap); y: modelData[4] * (grid.th + grid.gap)
            width: grid.across(modelData); height: grid.high(modelData)
            Rectangle {  // its picture
                id: badge
                x: tile.side; y: tile.big ? 24 * Look.u : 15 * Look.u; width: (tile.big ? 50 : 34) * Look.u; height: width; radius: width * 0.32; antialiasing: true
                readonly property var gem: Look.gems[tile.icon[1]] || ["#8a92bb", "#565d86"]
                gradient: Gradient { GradientStop { position: 0; color: tile.on ? "#3a2606" : badge.gem[0] } GradientStop { position: 1; color: tile.on ? "#241602" : badge.gem[1] } }
                border { width: 1; color: tile.on ? "#30ffffff" : "#55ffffff" }
                Icon { anchors.centerIn: parent; text: tile.icon[0]; size: tile.big ? 27 : 18; color: tile.on ? Look.goldTop : "white" }
            }
            Words {
                id: name
                x: tile.side; y: (tile.big ? 90 : 56) * Look.u; width: tile.width - 2 * x; height: (tile.big ? 46 : 26) * Look.u
                text: tile.modelData[1]; size: tile.big ? 37 : 19.5; color: tile.on ? Look.ink : Look.text
                font { family: Look.title; letterSpacing: tile.big ? -0.5 * Look.u : 0 }
                fontSizeMode: Text.HorizontalFit; minimumPixelSize: 11; verticalAlignment: Text.AlignVCenter
                Behavior on color { ColorAnimation { duration: 160 } }
            }
            Words {
                plain: true; x: tile.side; y: (tile.big ? 139 : 82) * Look.u; width: name.width; elide: Text.ElideRight
                text: tile.modelData[2]; size: tile.big ? 18 : 14.5; color: tile.on ? Look.inkSoft : Look.soft
                Behavior on color { ColorAnimation { duration: 160 } }
            }
            Row {  // the three things that matter most, on the big tile
                visible: tile.big; x: tile.side; anchors { bottom: parent.bottom; bottomMargin: 20 * Look.u } spacing: 8 * Look.u
                Repeater {
                    model: tile.big ? ui.basics : []
                    Rectangle {
                        required property var modelData
                        width: chip.width + 26 * Look.u; height: 40 * Look.u; radius: height / 2; antialiasing: true
                        color: tile.on ? "#f02b1b03" : "#17ffffff"; border { width: 1; color: tile.on ? "#40ffffff" : "#22ffffff" }
                        Behavior on color { ColorAnimation { duration: 160 } }
                        Row {
                            id: chip
                            anchors.centerIn: parent; spacing: 8 * Look.u
                            Glyph { control: modelData[0]; size: 24 * Look.u; anchors.verticalCenter: parent.verticalCenter }
                            Words { text: modelData[1]; size: 15; anchors.verticalCenter: parent.verticalCenter }
                        }
                    }
                }
            }
            MouseArea {
                anchors.fill: parent; hoverEnabled: true; cursorShape: Qt.PointingHandCursor
                onPositionChanged: if (grid.moved && grid.chosen !== tile.index) { grid.chosen = tile.index; act.sound("move", grid.heard(tile.index), 0) }
                onClicked: e => { grid.chosen = tile.index; grid.open(e.x, e.y) }
            }
        }
    }
}
