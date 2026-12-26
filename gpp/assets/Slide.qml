import QtQuick

// Text that slides up and out while the new text slides in.
Item {
    id: slide
    property string words
    property bool live: true     // false keeps the last words, for example while fading out
    property real size: 20
    property real lineHeight: 1.0
    property color color: Look.text
    property string family: Look.title
    property int delay: 0
    implicitHeight: now.implicitHeight
    function show() {
        if (words === now.text) return
        was.text = now.text
        now.text = words
        run.restart()
    }
    onWordsChanged: if (live) show()
    onLiveChanged: if (live) show()

    component Line: Words {
        width: slide.width; color: slide.color; lineHeight: slide.lineHeight; wrapMode: Text.WordWrap; size: slide.size
        font { family: slide.family; letterSpacing: slide.size > 30 ? -0.014 * slide.size * Look.u : 0 }
    }
    Line { id: was; opacity: 0 }
    Line { id: now }
    ParallelAnimation {
        id: run
        NumberAnimation { target: was; property: "y"; from: 0; to: -slide.size * Look.u * 0.7; duration: 170; easing.type: Easing.InCubic }
        NumberAnimation { target: was; property: "opacity"; from: 1; to: 0; duration: 150 }
        SequentialAnimation {
            PropertyAction { target: now; property: "opacity"; value: 0 }
            PauseAnimation { duration: 90 + slide.delay }
            ParallelAnimation {
                NumberAnimation { target: now; property: "y"; from: slide.size * Look.u * 0.9; to: 0; duration: 420; easing.type: Easing.OutQuint }
                NumberAnimation { target: now; property: "opacity"; from: 0; to: 1; duration: 260 }
            }
        }
    }
}
