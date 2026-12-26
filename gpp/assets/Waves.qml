import QtQuick

// The microphone: bars that follow the voice, and dots that run while it thinks.
Row {
    id: waves
    property string mic               // opening, listening, thinking or nothing
    property real level: 0
    property int count: 7
    property real thick: 5            // of one bar
    property real tall: 26
    property color still: "#40ffffff"
    readonly property bool hears: mic === "listening"
    spacing: thick * 0.85; height: tall
    Repeater {
        model: waves.count
        Rectangle {
            id: bar
            required property int index
            property real t: 0
            readonly property real reach: 1 - 0.62 * Math.pow(Math.abs(index - (waves.count - 1) / 2) / ((waves.count - 1) / 2), 1.5)
            width: waves.thick; radius: width / 2; antialiasing: true; anchors.verticalCenter: parent.verticalCenter
            height: waves.hears ? width + (waves.tall - width) * Math.min(1, waves.level * reach * 1.15) : width + waves.tall * 0.28 * t
            color: waves.hears ? Look.mint : waves.mic === "thinking" ? Look.sky : waves.still
            Behavior on height { enabled: waves.hears; NumberAnimation { duration: 75 } }
            Behavior on color { ColorAnimation { duration: 160 } }
            SequentialAnimation on t {
                running: waves.mic !== "" && !waves.hears; loops: Animation.Infinite
                onRunningChanged: if (!running) bar.t = 0
                PauseAnimation { duration: bar.index * 70 }
                NumberAnimation { to: 1; duration: 240; easing.type: Easing.OutQuad }
                NumberAnimation { to: 0; duration: 240; easing.type: Easing.InQuad }
                PauseAnimation { duration: 560 - bar.index * 70 }
            }
        }
    }
}
