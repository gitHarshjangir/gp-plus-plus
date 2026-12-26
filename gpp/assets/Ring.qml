import QtQuick
import QtQuick.Effects

// The round menu: eight entries around the mouse. The stick points at one, and the
// gold tile glides there. In the middle is what it does. "over" is filled from overlay.py.
Item {
    id: root
    readonly property bool on: over.menu === "ring"
    readonly property var entry: over.chosen >= 0 && over.chosen < over.ring.length ? over.ring[over.chosen] : null
    readonly property real far: 150           // from the middle to a tile

    Item {
        id: wheel
        width: 436; height: 436; x: (parent.width - width) / 2; y: 24
        scale: root.on ? 1 : 0.84; opacity: root.on ? 1 : 0
        Behavior on scale { NumberAnimation { duration: 240; easing { type: Easing.OutBack; overshoot: 1.3 } } }
        Behavior on opacity { NumberAnimation { duration: 110 } }

        // A shadow with a hard edge is rounder than a large Rectangle, whose corners are short straight lines.
        component Disc: RectangularShadow { anchors.fill: parent; radius: width / 2; blur: 1.5 }
        Disc { blur: 28; offset.y: 7; color: "#8c000000" }
        Disc { color: "#565b6e" }
        Disc { anchors.margins: 1; color: "#1a1b2b" }
        Rectangle {
            anchors { fill: parent; margins: 3 } radius: width / 2
            gradient: Gradient { GradientStop { position: 0; color: "#12ffffff" } GradientStop { position: 0.55; color: "#00ffffff" } GradientStop { position: 1; color: "#30000000" } }
        }

        Lit {  // goes round the circle to the chosen one
            id: glide
            property real angle: -1  // none yet
            readonly property int chosen: over.chosen
            onChosenChanged: {
                turn.stop()
                if (chosen < 0 || angle < 0) angle = chosen < 0 ? -1 : chosen * 45
                else { turn.from = angle % 360 + 360; turn.to = turn.from + ((chosen * 45 - turn.from) % 360 + 540) % 360 - 180; turn.start() }
            }
            NumberAnimation { id: turn; target: glide; property: "angle"; duration: 170; easing.type: Easing.OutCubic }
            visible: root.entry !== null; dull: !!root.entry && !root.entry[3]
            x: wheel.width / 2 + root.far * Math.sin(angle * Math.PI / 180) - width / 2
            y: wheel.height / 2 - root.far * Math.cos(angle * Math.PI / 180) - height / 2
            width: 102; height: 82; radius: 24
        }
        Repeater {
            model: over.ring   // [name, about, picture, can it be used now, did the person put it there]
            Item {
                id: tile
                required property var modelData
                required property int index
                readonly property bool chosen: over.chosen === index
                x: wheel.width / 2 + root.far * Math.sin(index * Math.PI / 4) - width / 2
                y: wheel.height / 2 - root.far * Math.cos(index * Math.PI / 4) - height / 2
                width: 100; height: 78; opacity: modelData[3] || chosen ? 1 : 0.38
                Rectangle { visible: over.goal === tile.index; anchors.fill: parent; radius: 22; color: "transparent"; border { width: 2.5; color: Look.gold } antialiasing: true }
                Icon { y: 12; width: parent.width; text: tile.modelData[2]; size: 25; color: tile.chosen ? Look.ink : Look.text }
                Words {
                    y: 44; x: 4; width: parent.width - 8; height: 24; horizontalAlignment: Text.AlignHCenter; verticalAlignment: Text.AlignVCenter
                    text: tile.modelData[0]; elide: Text.ElideRight; fontSizeMode: Text.HorizontalFit; minimumPixelSize: 11; size: 14; color: tile.chosen ? Look.ink : "#dfe2f2"
                }
                Icon { visible: tile.modelData[4]; anchors { right: parent.right; rightMargin: 10 } y: 8; text: "\ue718"; size: 11; color: tile.chosen ? Look.inkSoft : Look.gold }  // the person's own
            }
        }

        Rectangle {  // the middle: how the stick leans, and what the chosen one does
            anchors.centerIn: parent; width: 178; height: 178; radius: width / 2; antialiasing: true
            gradient: Gradient { GradientStop { position: 0; color: "#10111c" } GradientStop { position: 1; color: "#1b1d2f" } }
            border { width: 1; color: "#2effffff" }
            Rectangle {
                width: 12; height: 12; radius: 6; color: Look.gold; antialiasing: true
                visible: over.leanX * over.leanX + over.leanY * over.leanY > 0.02
                x: parent.width / 2 - width / 2 + over.leanX * 80; y: parent.height / 2 - height / 2 - over.leanY * 80
            }
            Column {
                anchors.centerIn: parent; width: 138; spacing: 4
                Words {
                    width: parent.width; horizontalAlignment: Text.AlignHCenter; elide: Text.ElideRight; maximumLineCount: 2; wrapMode: Text.WordWrap
                    text: root.entry ? root.entry[0] : over.menuTitle; size: 17
                }
                Words {
                    width: parent.width; horizontalAlignment: Text.AlignHCenter; elide: Text.ElideRight; maximumLineCount: 4; wrapMode: Text.WordWrap; plain: true; size: 12.5
                    text: root.entry ? root.entry[1] : over.menuAbout; color: root.entry && !root.entry[3] ? "#ffdf9c" : Look.soft
                }
            }
        }
    }
    Legend { keys: over.menuKeys; anchors.horizontalCenter: parent.horizontalCenter; y: 474; opacity: wheel.opacity }
}
