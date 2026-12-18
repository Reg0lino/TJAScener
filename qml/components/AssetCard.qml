import QtQuick
import QtQuick.Controls
import QtQuick.Layouts

Item {
    id: root

    property string assetId: ""
    property string assetName: ""
    property string assetType: "Visualizer"
    property string collection: ""
    property string duration: ""
    property string tags: ""
    property string thumbnail: ""
    property string sourcePath: ""
    property string sizeText: ""
    property bool selected: false
    property bool scenePlaceholder: false
    property string sceneCode: ""
    property bool sceneHidden: false
    property bool sceneHasScreenshot: false
    property bool favorite: false
    property int scalePercent: 100
    property color accentPrimary: "#FCE92B"
    property color accentSecondary: "#40A7FF"

    signal selectionToggled(string assetId, string assetType, bool checked)
    signal openRequested(string sourcePath)
    signal visibilityToggleRequested(string sceneCode, bool hidden)
    signal favoriteToggled(string assetId)

    readonly property real s: scalePercent / 100.0
    readonly property color signalColor: assetType === "Scene" ? "#FCE92B"
        : assetType === "Visualizer" ? "#40A7FF"
        : assetType === "Generated Reel" ? "#EF451A"
        : assetType === "Chop" ? "#8CFF60" : "#4F8C37"

    implicitWidth: 248 * s
    implicitHeight: 230 * s

    ColumnLayout {
        anchors.fill: parent
        spacing: 8 * root.s

        Rectangle {
            id: previewFrame
            Layout.fillWidth: true
            Layout.preferredHeight: width * 0.5625
            radius: 0
            color: "#000000"
            clip: true
            border.width: root.selected ? 2 : 1
            border.color: root.selected ? root.accentSecondary : "#303030"

            Image {
                anchors.fill: parent
                source: root.thumbnail.length > 0
                    ? (root.thumbnail.startsWith("file:") ? root.thumbnail : Qt.resolvedUrl("../../assets/thumbnails/" + root.thumbnail))
                    : ""
                fillMode: Image.PreserveAspectCrop
                asynchronous: true
                cache: true
                smooth: true
            }

            Rectangle {
                anchors.fill: parent
                color: root.sceneHidden ? "#99000000" : "#17000000"
                visible: root.scenePlaceholder && (root.sceneHidden || !root.sceneHasScreenshot)
            }

            Column {
                anchors.centerIn: parent
                spacing: 4 * root.s
                visible: root.scenePlaceholder && (root.sceneHidden || !root.sceneHasScreenshot)
                Text {
                    anchors.horizontalCenter: parent.horizontalCenter
                    text: root.sceneHidden ? "◌" : "▧"
                    color: root.sceneHidden ? "#EF451A" : "#D1DCE6"
                    font.pixelSize: 30 * root.s
                }
                Text {
                    anchors.horizontalCenter: parent.horizontalCenter
                    text: root.sceneHidden ? "SCENE HIDDEN" : "SCREENSHOT PENDING"
                    color: root.sceneHidden ? "#EF451A" : root.accentPrimary
                    font.pixelSize: 9 * root.s
                    font.bold: true
                    font.letterSpacing: 1.0
                }
            }

            Rectangle {
                anchors.left: parent.left
                anchors.top: parent.top
                anchors.margins: 8 * root.s
                radius: 0
                color: "#000000"
                border.width: 1
                border.color: root.signalColor
                height: 22 * root.s
                width: typeLabel.implicitWidth + 16 * root.s
                Text {
                    id: typeLabel
                    anchors.centerIn: parent
                    text: root.scenePlaceholder ? "SCENE PRESET" : root.assetType.toUpperCase()
                    color: root.signalColor
                    font.pixelSize: 9 * root.s
                    font.bold: true
                    font.letterSpacing: 0.7
                }
            }

            Rectangle {
                anchors.right: parent.right
                anchors.top: parent.top
                anchors.margins: 8 * root.s
                width: 23 * root.s
                height: 23 * root.s
                radius: 0
                color: root.selected ? root.accentPrimary : "#000000"
                border.width: 1
                border.color: root.selected ? root.accentPrimary : "#777777"
                Text {
                    anchors.centerIn: parent
                    text: root.selected ? "✓" : ""
                    color: "#101010"
                    font.pixelSize: 14 * root.s
                    font.bold: true
                }
            }

            Rectangle {
                anchors.left: parent.left
                anchors.right: parent.right
                anchors.bottom: parent.bottom
                height: 34 * root.s
                gradient: Gradient {
                    GradientStop { position: 0.0; color: "#00000000" }
                    GradientStop { position: 1.0; color: "#D9000000" }
                }
                Text {
                    anchors.left: parent.left
                    anchors.leftMargin: 9 * root.s
                    anchors.bottom: parent.bottom
                    anchors.bottomMargin: 7 * root.s
                    text: root.duration
                    color: "#E8E8E8"
                    font.pixelSize: 10 * root.s
                    font.bold: true
                }
            }

            // Card-wide selection/open interaction stays behind the scene control.
            MouseArea {
                anchors.fill: parent
                z: 1
                onClicked: root.selectionToggled(root.assetId, root.assetType, !root.selected)
                onDoubleClicked: root.openRequested(root.sourcePath)
                cursorShape: Qt.PointingHandCursor
            }

            // Scene visibility is an explicit control, separate from card selection.
            Rectangle {
                id: visibilityControl
                visible: root.scenePlaceholder
                z: 3
                anchors.right: parent.right
                anchors.bottom: parent.bottom
                anchors.margins: 8 * root.s
                width: Math.max(47 * root.s, visibilityLabel.implicitWidth + 14 * root.s)
                height: 23 * root.s
                color: root.sceneHidden ? "#4F8C37" : "#000000"
                border.width: 1
                border.color: root.sceneHidden ? "#4F8C37" : root.accentPrimary

                Text {
                    id: visibilityLabel
                    anchors.centerIn: parent
                    text: root.sceneHidden ? "RESTORE" : "HIDE"
                    color: root.sceneHidden ? "#000000" : root.accentPrimary
                    font.pixelSize: 8 * root.s
                    font.bold: true
                    font.letterSpacing: 0.5
                }

                MouseArea {
                    anchors.fill: parent
                    hoverEnabled: true
                    cursorShape: Qt.PointingHandCursor
                    onClicked: root.visibilityToggleRequested(root.sceneCode, !root.sceneHidden)
                    ToolTip.visible: containsMouse
                    ToolTip.text: root.sceneHidden ? "Restore this scene" : "Hide this scene"
                    ToolTip.delay: 350
                }
            }
        }

        ColumnLayout {
            Layout.fillWidth: true
            spacing: 3 * root.s
            RowLayout {
                Layout.fillWidth: true
                spacing: 4 * root.s
                Text {
                    text: root.assetName
                    color: "#EEEEEE"
                    font.pixelSize: 12 * root.s
                    font.bold: true
                    elide: Text.ElideRight
                    Layout.fillWidth: true
                    Layout.minimumWidth: 0
                }
                ToolButton {
                    Layout.preferredWidth: 24 * root.s
                    Layout.preferredHeight: 24 * root.s
                    text: root.favorite ? "★" : "☆"
                    onClicked: root.favoriteToggled(root.assetId)
                    ToolTip.visible: hovered
                    ToolTip.text: root.favorite ? "Remove asset from favorites" : "Add asset to favorites"
                    background: Rectangle { radius: 0; color: parent.hovered ? "#201B00" : "transparent"; border.width: parent.hovered ? 1 : 0; border.color: "#FCE92B" }
                    contentItem: Text { text: parent.text; color: root.favorite ? "#FCE92B" : "#777777"; font.pixelSize: 17 * root.s; horizontalAlignment: Text.AlignHCenter; verticalAlignment: Text.AlignVCenter }
                }
            }
            Text {
                text: root.collection + (root.sizeText.length > 0 ? " · " + root.sizeText : "")
                color: "#A0A0A0"
                font.pixelSize: 10 * root.s
                elide: Text.ElideRight
                Layout.fillWidth: true
            }
            Text {
                text: root.tags
                color: root.accentSecondary
                font.pixelSize: 9 * root.s
                elide: Text.ElideRight
                Layout.fillWidth: true
            }
        }
    }

    // Draw the selection frame last so the thumbnail image and card contents
    // cannot paint over it. This frames the complete asset card, not just preview.
    Rectangle {
        id: selectionOutline
        anchors.fill: parent
        z: 100
        color: "transparent"
        border.width: root.selected ? Math.max(2, 2 * root.s) : 0
        border.color: root.selected ? root.accentSecondary : "transparent"
        visible: root.selected
        antialiasing: false
    }
}
