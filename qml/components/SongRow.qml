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
    // Course metadata can arrive as a JS array, null, a JSON string, or a nested
    // QQmlListModel (Qt converts list-valued ListModel roles into child models).
    // Normalize once so delegates never call array methods on a Qt model object.
    property var courseNames: []
    readonly property var safeCourseNames: normalizeCourseNames(courseNames)
    property string audioPath: ""
    property string audioStatus: "No audio file found"
    property string backgroundStatus: "Unassigned"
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

    readonly property real s: scalePercent / 100.0
    readonly property bool compact: width < 390 * root.s
    readonly property string statusLabel: backgroundStatus === "Assigned" ? "ASSIGNED"
        : backgroundStatus === "Mixed" ? "MIXED"
        : backgroundStatus === "Missing" ? "MISSING" : "NO BG"
    readonly property color statusColor: backgroundStatus === "Assigned" ? "#4F8C37"
        : backgroundStatus === "Mixed" ? "#40A7FF"
        : backgroundStatus === "Missing" ? "#EF451A" : "#FCE92B"

    implicitHeight: 88 * s
    width: parent ? parent.width : 360

    function courseNameFromValue(value) {
        if (value === null || value === undefined)
            return ""
        if (typeof value === "string" || typeof value === "number")
            return String(value).trim()
        if (typeof value === "object") {
            const fields = ["modelData", "courseName", "course", "name", "title", "label", "text", "difficulty"]
            for (let i = 0; i < fields.length; ++i) {
                const candidate = value[fields[i]]
                if (candidate !== null && candidate !== undefined && String(candidate).trim().length > 0)
                    return String(candidate).trim()
            }
        }
        return ""
    }

    function normalizeCourseNames(value) {
        if (value === null || value === undefined)
            return []

        // JSON string support is useful for older cached records and for callers
        // that explicitly serialize arrays to avoid nested QML ListModel roles.
        if (typeof value === "string") {
            const text = value.trim()
            if (!text)
                return []
            try {
                const parsed = JSON.parse(text)
                if (Array.isArray(parsed))
                    return parsed.map(courseNameFromValue).filter(function(item) { return item.length > 0 })
            } catch (error) {
                // Treat a plain string as one course label below.
            }
            return [text]
        }

        if (Array.isArray(value))
            return value.map(courseNameFromValue).filter(function(item) { return item.length > 0 })

        // Nested ListModel roles are exposed as QQmlListModel objects. They have
        // count/get rather than Array.slice/map/join.
        if (typeof value.count === "number" && typeof value.get === "function") {
            const result = []
            for (let i = 0; i < value.count; ++i) {
                const item = courseNameFromValue(value.get(i))
                if (item.length > 0)
                    result.push(item)
            }
            return result
        }

        // Accommodate other list-like Qt values without assuming Array methods.
        if (typeof value.length === "number") {
            const result = []
            for (let i = 0; i < value.length; ++i) {
                const item = courseNameFromValue(value[i])
                if (item.length > 0)
                    result.push(item)
            }
            return result
        }

        const single = courseNameFromValue(value)
        return single.length > 0 ? [single] : []
    }

    function courseColor(name) {
        const value = String(name || "").toLowerCase()
        if (value.indexOf("easy") >= 0) return "#40A7FF"
        if (value.indexOf("normal") >= 0) return "#4F8C37"
        if (value.indexOf("hard") >= 0) return "#FCE92B"
        if (value.indexOf("ura") >= 0 || value.indexOf("edit") >= 0) return "#B77BFF"
        if (value.indexOf("oni") >= 0) return "#EF451A"
        return "#888888"
    }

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
        }

        ColumnLayout {
            Layout.preferredWidth: root.compact ? 58 * root.s : 82 * root.s
            Layout.minimumWidth: root.compact ? 58 * root.s : 82 * root.s
            Layout.maximumWidth: root.compact ? 58 * root.s : 82 * root.s
            Layout.alignment: Qt.AlignVCenter | Qt.AlignRight
            spacing: 5 * root.s
            Item {
                id: courseMarkerHitArea
                Layout.alignment: Qt.AlignRight
                implicitWidth: courseMarkers.implicitWidth
                implicitHeight: courseMarkers.implicitHeight
                Row {
                    id: courseMarkers
                    anchors.fill: parent
                    spacing: (root.compact ? 2 : 3) * root.s
                    readonly property int markerLimit: root.compact ? 4 : 5
                    Repeater {
                        model: root.safeCourseNames.slice(0, courseMarkers.markerLimit)
                        delegate: Rectangle {
                            required property string modelData
                            width: (root.compact ? 7 : 9) * root.s
                            height: 15 * root.s
                            color: root.courseColor(modelData)
                            border.width: 1
                            border.color: Qt.darker(color, 1.5)
                        }
                    }
                    Text {
                        visible: root.safeCourseNames.length > courseMarkers.markerLimit
                        text: "+" + (root.safeCourseNames.length - courseMarkers.markerLimit)
                        color: root.accentSecondary
                        font.pixelSize: 8 * root.s
                        font.bold: true
                        verticalAlignment: Text.AlignVCenter
                    }
                }
                MouseArea {
                    anchors.fill: parent
                    acceptedButtons: Qt.NoButton
                    hoverEnabled: true
                    ToolTip.visible: containsMouse && root.safeCourseNames.length > 0
                    ToolTip.text: root.safeCourseNames.length > 0 ? "DIFFICULTIES\n" + root.safeCourseNames.join("\n") : "No chart difficulties found"
                }
            }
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
        }
    }
}
