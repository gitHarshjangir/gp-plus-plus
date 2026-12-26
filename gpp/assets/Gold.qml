import QtQuick

// The gold that marks a chosen thing on a pane.
Rectangle {
    antialiasing: true
    gradient: Gradient { GradientStop { position: 0; color: Look.goldTop } GradientStop { position: 1; color: Look.goldLow } }
    border { width: 1; color: "#66ffffff" }
}
