import QtQuick
import QtQuick.Controls
import QtQuick.Layouts
import "."

Item {
    id: root
    property int scalePercent: 125
    property color accentPrimary: "#EF451A"
    property color accentSecondary: "#40A7FF"
    readonly property real s: scalePercent / 100.0
    property string activeMode: studio.loadString("ui/videoChopMode", "Long Video Chop")

    function setMode(value) {
        activeMode = value
        studio.saveString("ui/videoChopMode", value)
    }

    Rectangle {
        anchors.fill: parent
        color: "#000000"
        border.color: "#292929"
        border.width: 1
    }

    ColumnLayout {
        anchors.fill: parent
        spacing: 0

        Rectangle {
            Layout.fillWidth: true
            Layout.preferredHeight: root.p(62)
            color: "#030303"
            border.color: "#292929"
            RowLayout {
                anchors.fill: parent
                anchors.leftMargin: root.p(18)
                anchors.rightMargin: root.p(18)
                spacing: root.p(12)
                Rectangle { Layout.preferredWidth: root.p(5); Layout.preferredHeight: root.p(36); color: root.accentPrimary }
                ColumnLayout {
                    Layout.preferredWidth: root.p(250)
                    Layout.minimumWidth: root.p(200)
                    spacing: root.p(2)
                    Text { text: "VIDEO CHOP"; color: "#FFFFFF"; font.pixelSize: root.p(16); font.bold: true; font.letterSpacing: 1.0 }
                    Text { text: "LOCAL FFMPEG PROCESSING / REUSABLE VIDEO OUTPUT"; color: "#858585"; font.pixelSize: root.p(8); font.bold: true; font.letterSpacing: 0.6; elide: Text.ElideRight; Layout.fillWidth: true }
                }
                Rectangle {
                    Layout.preferredWidth: root.p(190)
                    Layout.preferredHeight: root.p(43)
                    color: "#080808"
                    border.color: root.activeMode === "Long Video Chop" ? root.accentSecondary : "#343434"
                    Button {
                        anchors.fill: parent
                        text: "LONG VIDEO CHOP"
                        enabled: !studio.videoChopRunning && !quickCut.running
                        onClicked: root.setMode("Long Video Chop")
                        padding: root.p(1)
                        leftPadding: root.p(13)
                        rightPadding: root.p(3)
                        background: Rectangle { radius: 0; color: root.activeMode === "Long Video Chop" ? root.accentSecondary : (parent.hovered ? "#151515" : "#050505") }
                        contentItem: Text { text: parent.text; color: root.activeMode === "Long Video Chop" ? "#000000" : "#B8B8B8"; font.pixelSize: root.p(14); font.bold: true; horizontalAlignment: Text.AlignLeft; verticalAlignment: Text.AlignVCenter; elide: Text.ElideRight }
                        ToolTip.visible: hovered
                        ToolTip.text: "Split one long source video into fixed-length reusable clips."
                    }
                }
                Rectangle {
                    Layout.preferredWidth: root.p(190)
                    Layout.preferredHeight: root.p(43)
                    color: "#080808"
                    border.color: root.activeMode === "Quick-Cut Chop" ? root.accentPrimary : "#343434"
                    Button {
                        anchors.fill: parent
                        text: "QUICK-CUT CHOP"
                        enabled: !studio.videoChopRunning && !quickCut.running
                        onClicked: root.setMode("Quick-Cut Chop")
                        padding: root.p(1)
                        leftPadding: root.p(13)
                        rightPadding: root.p(3)
                        background: Rectangle { radius: 0; color: root.activeMode === "Quick-Cut Chop" ? root.accentPrimary : (parent.hovered ? "#151515" : "#050505") }
                        contentItem: Text { text: parent.text; color: root.activeMode === "Quick-Cut Chop" ? "#000000" : "#B8B8B8"; font.pixelSize: root.p(14); font.bold: true; horizontalAlignment: Text.AlignLeft; verticalAlignment: Text.AlignVCenter; elide: Text.ElideRight }
                        ToolTip.visible: hovered
                        ToolTip.text: "Randomize short sections from multiple Visualizer videos into one montage."
                    }
                }
            }
        }

        StackLayout {
            Layout.fillWidth: true
            Layout.fillHeight: true
            currentIndex: root.activeMode === "Quick-Cut Chop" ? 1 : 0

            VideoChopperPage {
                scalePercent: root.scalePercent
                accentPrimary: root.accentPrimary
                accentSecondary: root.accentSecondary
            }

            QuickCutChopPage {
                scalePercent: root.scalePercent
                accentPrimary: root.accentPrimary
                accentSecondary: root.accentSecondary
            }
        }
    }

    function p(value) { return Math.round(value * s) }
}
