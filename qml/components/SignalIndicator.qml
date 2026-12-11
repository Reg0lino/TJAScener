import QtQuick

Rectangle {
    property bool checked: false
    property color accent: "#FCE92B"
    property real scaleFactor: 1.0
    implicitWidth: 18 * scaleFactor
    implicitHeight: 18 * scaleFactor
    color: "#000000"
    border.width: 1
    border.color: checked ? accent : "#666666"

    Rectangle {
        anchors.centerIn: parent
        width: 8 * parent.scaleFactor
        height: 8 * parent.scaleFactor
        color: parent.accent
        visible: parent.checked
    }
}
