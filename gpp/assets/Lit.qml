import QtQuick
import QtQuick.Effects

// The gold of the chosen thing, with its light around it.
Item {
    property real radius: 14
    property bool dull: false   // it cannot be used now
    RectangularShadow { anchors.fill: plate; radius: parent.radius; blur: 22; color: "#80ffb838"; visible: !parent.dull }
    Gold { id: plate; anchors.fill: parent; radius: parent.radius; opacity: parent.dull ? 0.55 : 1 }
}
