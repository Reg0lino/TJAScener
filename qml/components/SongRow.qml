import QtQuick
import QtQuick.Controls
import QtQuick.Layouts

Item {
    id: root
    property string songId: ""
    property string songTitle: ""
    property string artist: ""
    property string genre: ""
    property string category: ""
    property string collection: ""
    property string audioPath: ""
    property string audioStatus: "No audio file found"
    property string backgroundStatus: "Unassigned"
    property string sceneAssignmentLabel: "—"
    property string videoAssignmentLabel: "—"
    property string assignmentDetails: ""
    property string songFolder: ""
    property string lastModifiedUtc: ""
    property string lastOperation: ""
    property bool selected: false
    property bool active: false
    property bool favorite: false
    property int scalePercent: 125
    property color accentPrimary: "#EF451A"
    property color accentSecondary: "#40A7FF"

    signal selectionToggled(string songId, bool checked)
    signal activated(string songId)
    signal openAudioRequested(string path)
    signal openFolderRequested(string path)
    signal favoriteToggled(string songId)
    signal clearAssignmentRequested(string songId, string headerName)

    readonly property real s: scalePercent / 100.0
    readonly property bool compact: width < 390 * root.s
    readonly property bool hasSceneAssignment: sceneAssignmentLabel.trim().length > 0 && sceneAssignmentLabel !== "—"
    readonly property bool hasVideoAssignment: videoAssignmentLabel.trim().length > 0 && videoAssignmentLabel !== "—"
    readonly property string statusLabel: backgroundStatus === "Video" ? "VIDEO"
        : backgroundStatus === "Scene" ? "SCENE" : "UNASSIGNED"
    readonly property color statusColor: backgroundStatus === "Video" ? "#8CFF60"
        : backgroundStatus === "Scene" ? root.accentSecondary : "#888888"

    implicitHeight: 88 * s
    width: parent ? parent.width : 360

    Rectangle {
        anchors.fill: parent
        color: root.active ? "#111111" : (rowMouse.containsMouse ? "#0D0D0D" : "#050505")
        border.width: root.active || root.selected ? 2 : 1
        border.color: root.active ? root.accentPrimary : (root.selected ? root.accentSecondary : "#292929")
    }
    Rectangle {
        anchors.left: parent.left
        anchors.top: parent.top
        anchors.bottom: parent.bottom
        width: root.active ? 4 * root.s : (root.selected ? 3 * root.s : 1 * root.s)
        color: root.active ? root.accentPrimary : (root.selected ? root.accentSecondary : "#181818")
    }

    MouseArea {
        id: rowMouse
        anchors.fill: parent
        hoverEnabled: true
        z: 0
        onClicked: root.activated(root.songId)
        onDoubleClicked: {
            if (root.audioPath.length > 0) root.openAudioRequested(root.audioPath)
            else if (root.songFolder.length > 0) root.openFolderRequested(root.songFolder)
        }
        ToolTip.visible: containsMouse
        ToolTip.text: root.lastModifiedUtc.length > 0
            ? "Last Studio activity: " + root.lastModifiedUtc + (root.lastOperation.length ? "\n" + root.lastOperation : "")
            : "Not yet modified in TJAScener Studio. Double-click to open audio."
    }

    RowLayout {
        anchors.fill: parent
        anchors.leftMargin: 11 * root.s
        anchors.rightMargin: 9 * root.s
        spacing: 6 * root.s
        z: 1

        Item {
            Layout.preferredWidth: 24 * root.s
            Layout.minimumWidth: 24 * root.s
            Layout.maximumWidth: 24 * root.s
            Layout.fillHeight: true
            Rectangle {
                width: 18 * root.s
                height: 18 * root.s
                anchors.centerIn: parent
                color: root.selected ? root.accentPrimary : "#000000"
                border.width: root.selected ? 2 : 1
                border.color: root.selected ? root.accentPrimary : "#777777"
                Text {
                    anchors.centerIn: parent
                    text: root.selected ? "✓" : ""
                    color: "#000000"
                    font.pixelSize: 13 * root.s
                    font.bold: true
                }
            }
            MouseArea {
                anchors.fill: parent
                cursorShape: Qt.PointingHandCursor
                onClicked: root.selectionToggled(root.songId, !root.selected)
            }
        }

        ColumnLayout {
            Layout.preferredWidth: 25 * root.s
            Layout.minimumWidth: 25 * root.s
            Layout.maximumWidth: 25 * root.s
            Layout.alignment: Qt.AlignVCenter
            spacing: 3 * root.s
            Rectangle {
                Layout.preferredWidth: 24 * root.s
                Layout.preferredHeight: 23 * root.s
                color: audioMouse.containsMouse ? "#191200" : "#050505"
                border.width: 1
                border.color: root.audioPath.length > 0 ? root.accentPrimary : "#333333"
                Text { anchors.centerIn: parent; text: "▶"; color: root.audioPath.length > 0 ? root.accentPrimary : "#555555"; font.pixelSize: 9 * root.s }
                MouseArea {
                    id: audioMouse
                    anchors.fill: parent
                    hoverEnabled: true
                    enabled: root.audioPath.length > 0
                    cursorShape: enabled ? Qt.PointingHandCursor : Qt.ArrowCursor
                    onClicked: root.openAudioRequested(root.audioPath)
                    ToolTip.visible: containsMouse
                    ToolTip.text: root.audioPath.length > 0 ? "Open referenced audio in Windows' default player" : root.audioStatus
                }
            }
            Rectangle {
                Layout.preferredWidth: 24 * root.s
                Layout.preferredHeight: 23 * root.s
                color: folderMouse.containsMouse ? "#171700" : "#050505"
                border.width: 1
                border.color: root.songFolder.length > 0 ? "#FCE92B" : "#333333"
                Text { anchors.centerIn: parent; text: "▰"; color: root.songFolder.length > 0 ? "#FCE92B" : "#555555"; font.pixelSize: 11 * root.s }
                MouseArea {
                    id: folderMouse
                    anchors.fill: parent
                    hoverEnabled: true
                    enabled: root.songFolder.length > 0
                    cursorShape: enabled ? Qt.PointingHandCursor : Qt.ArrowCursor
                    onClicked: root.openFolderRequested(root.songFolder)
                    ToolTip.visible: containsMouse
                    ToolTip.text: "Open song folder in File Explorer"
                }
            }
        }

        ColumnLayout {
            Layout.fillWidth: true
            Layout.minimumWidth: 0
            spacing: 3 * root.s
            RowLayout {
                Layout.fillWidth: true
                spacing: 4 * root.s
                Text {
                    text: root.songTitle
                    color: "#FFFFFF"
                    font.pixelSize: 13 * root.s
                    font.bold: true
                    elide: Text.ElideRight
                    maximumLineCount: 1
                    Layout.fillWidth: true
                    Layout.minimumWidth: 0
                }
                ToolButton {
                    Layout.preferredWidth: 22 * root.s
                    Layout.preferredHeight: 22 * root.s
                    text: root.favorite ? "★" : "☆"
                    onClicked: root.favoriteToggled(root.songId)
                    ToolTip.visible: hovered
                    ToolTip.text: root.favorite ? "Remove song from favorites" : "Add song to favorites"
                    background: Rectangle { color: parent.hovered ? "#201B00" : "transparent"; border.width: parent.hovered ? 1 : 0; border.color: "#FCE92B" }
                    contentItem: Text { text: parent.text; color: root.favorite ? "#FCE92B" : "#777777"; font.pixelSize: 17 * root.s; horizontalAlignment: Text.AlignHCenter; verticalAlignment: Text.AlignVCenter }
                }
            }
            Text {
                text: root.artist.length > 0 ? root.artist : "ARTIST UNKNOWN"
                color: root.artist.length > 0 ? "#B8B8B8" : "#666666"
                font.pixelSize: 10 * root.s
                elide: Text.ElideRight
                maximumLineCount: 1
                Layout.fillWidth: true
                Layout.minimumWidth: 0
            }
            Text {
                visible: !root.compact
                text: [root.genre, root.category, root.collection].filter(function(value) { return value && value.length > 0 }).join("  /  ")
                color: root.accentSecondary
                font.pixelSize: 8.5 * root.s
                elide: Text.ElideRight
                maximumLineCount: 1
                Layout.fillWidth: true
                Layout.minimumWidth: 0
            }
            Text {
                text: "SCENE · " + root.sceneAssignmentLabel + "    BG · " + root.videoAssignmentLabel
                color: "#FCE92B"
                font.pixelSize: 7.8 * root.s
                elide: Text.ElideRight
                maximumLineCount: 1
                Layout.fillWidth: true
                Layout.minimumWidth: 0
                ToolTip.visible: assignmentMouse.containsMouse && root.assignmentDetails.length > 0
                ToolTip.text: root.assignmentDetails
                ToolTip.delay: 350
                MouseArea {
                    id: assignmentMouse
                    anchors.fill: parent
                    hoverEnabled: true
                    acceptedButtons: Qt.NoButton
                }
            }
        }

        ColumnLayout {
            Layout.preferredWidth: root.compact ? 76 * root.s : 92 * root.s
            Layout.minimumWidth: root.compact ? 76 * root.s : 92 * root.s
            Layout.maximumWidth: root.compact ? 76 * root.s : 92 * root.s
            Layout.alignment: Qt.AlignRight
            Layout.fillHeight: true
            Layout.topMargin: 5 * root.s
            Layout.bottomMargin: 5 * root.s
            spacing: 5 * root.s
            Text {
                text: root.statusLabel
                color: root.statusColor
                font.pixelSize: 8 * root.s
                font.bold: true
                horizontalAlignment: Text.AlignRight
                elide: Text.ElideRight
                Layout.fillWidth: true
                ToolTip.visible: statusMouse.containsMouse
                ToolTip.text: root.backgroundStatus
                MouseArea { id: statusMouse; anchors.fill: parent; hoverEnabled: true }
            }
            Item { Layout.fillHeight: true }
            RowLayout {
                Layout.fillWidth: true
                spacing: 3 * root.s
                Button {
                    Layout.fillWidth: true
                    Layout.minimumWidth: 0
                    Layout.preferredHeight: 18 * root.s
                    text: "SCENE ×"
                    enabled: root.hasSceneAssignment
                    padding: 0
                    onClicked: root.clearAssignmentRequested(root.songId, "SCENEPRESET")
                    ToolTip.visible: hovered
                    ToolTip.text: "Clear this song's scene assignment only"
                    background: Rectangle {
                        radius: 0
                        color: parent.hovered && parent.enabled ? "#25110E" : "#050505"
                        border.width: 1
                        border.color: parent.enabled ? "#9A3D2F" : "#303030"
                    }
                    contentItem: Text {
                        text: parent.text
                        color: parent.enabled ? "#EF725F" : "#555555"
                        font.pixelSize: 6.2 * root.s
                        font.bold: true
                        horizontalAlignment: Text.AlignHCenter
                        verticalAlignment: Text.AlignVCenter
                    }
                }
                Button {
                    Layout.fillWidth: true
                    Layout.minimumWidth: 0
                    Layout.preferredHeight: 18 * root.s
                    text: "BG ×"
                    enabled: root.hasVideoAssignment
                    padding: 0
                    onClicked: root.clearAssignmentRequested(root.songId, "BGMOVIE")
                    ToolTip.visible: hovered
                    ToolTip.text: "Clear this song's background-video assignment only"
                    background: Rectangle {
                        radius: 0
                        color: parent.hovered && parent.enabled ? "#25110E" : "#050505"
                        border.width: 1
                        border.color: parent.enabled ? "#9A3D2F" : "#303030"
                    }
                    contentItem: Text {
                        text: parent.text
                        color: parent.enabled ? "#EF725F" : "#555555"
                        font.pixelSize: 6.5 * root.s
                        font.bold: true
                        horizontalAlignment: Text.AlignHCenter
                        verticalAlignment: Text.AlignVCenter
                    }
                }
            }
        }
    }
}
