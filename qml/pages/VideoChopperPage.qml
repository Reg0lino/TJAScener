import QtQuick
import QtQuick.Controls
import QtQuick.Layouts

Item {
    id: root
    property int scalePercent: 125
    property color accentPrimary: "#EF451A"
    property color accentSecondary: "#40A7FF"
    readonly property real s: scalePercent / 100.0
    property string sourcePath: ""
    property var sourceInfo: null
    property var preflight: null
    property string lastResultJson: ""
    property bool cancelRequested: false

    function p(value) { return Math.round(value * s) }
    function formatDuration(seconds) {
        const total = Math.max(0, Math.floor(Number(seconds || 0)))
        const h = Math.floor(total / 3600)
        const m = Math.floor((total % 3600) / 60)
        const sec = total % 60
        const mm = m < 10 ? "0" + m : "" + m
        const ss = sec < 10 ? "0" + sec : "" + sec
        const hh = h < 10 ? "0" + h : "" + h
        return h > 0 ? hh + ":" + mm + ":" + ss : mm + ":" + ss
    }
    function formatBytes(value) {
        let size = Number(value || 0)
        const units = ["B", "KB", "MB", "GB", "TB"]
        let index = 0
        while (size >= 1024 && index < units.length - 1) { size /= 1024; index++ }
        return (index === 0 ? Math.round(size) : size.toFixed(1)) + " " + units[index]
    }
    function asciiProgress(percent) {
        const width = 36
        const filled = Math.max(0, Math.min(width, Math.round(width * Number(percent || 0) / 100)))
        return "[" + new Array(filled + 1).join("#") + new Array(width - filled + 1).join("-") + "] " + Math.round(percent || 0) + "%"
    }
    function requestObject() {
        return {
            sourcePath: sourcePath,
            segmentSeconds: segmentSeconds.value,
            resolution: resolutionCombo.currentText,
            collectionName: collectionField.text,
            filenamePrefix: prefixField.text.trim().length ? prefixField.text : collectionField.text
        }
    }
    function reviewChop() {
        if (!sourcePath.length) {
            errorTitle = "SOURCE VIDEO REQUIRED"
            errorMessage = "Choose a source video before reviewing the chop settings."
            errorDialog.open()
            return
        }
        let result = {}
        try { result = JSON.parse(studio.preflightVideoChop(JSON.stringify(requestObject()))) }
        catch (error) { result = { ok: false, error: String(error) } }
        if (!result.ok) {
            errorTitle = "CHOP PLAN INVALID"
            errorMessage = result.error || "The chop settings could not be validated."
            errorDialog.open()
            return
        }
        preflight = result
        preflightDialog.open()
    }
    function beginChop() {
        const ok = studio.startVideoChop(JSON.stringify(requestObject()))
        if (!ok) {
            preflightDialog.close()
            errorTitle = "COULD NOT START VIDEO CHOP"
            errorMessage = studio.statusMessage
            errorDialog.open()
            return
        }
        cancelRequested = false
        preflightDialog.close()
        progressDialog.open()
    }

    Rectangle {
        anchors.fill: parent
        color: "#000000"
        border.color: "#292929"
        border.width: 1
    }

    ColumnLayout {
        anchors.fill: parent
        anchors.margins: root.p(22)
        spacing: root.p(14)

        RowLayout {
            Layout.fillWidth: true
            spacing: root.p(12)
            Rectangle { width: root.p(5); height: root.p(46); color: root.accentPrimary }
            ColumnLayout {
                Layout.fillWidth: true
                spacing: root.p(2)
                Text { text: "VIDEO CHOPPER"; color: "#FFFFFF"; font.pixelSize: root.p(23); font.bold: true; font.letterSpacing: 1.0 }
                Text { text: "SPLIT LONG-FORM SOURCES INTO REUSABLE VIDEO COLLECTIONS"; color: "#929292"; font.pixelSize: root.p(10); font.bold: true; font.letterSpacing: 0.6 }
            }
            Rectangle {
                color: "#090909"
                border.color: root.accentSecondary
                border.width: 1
                width: root.p(142)
                height: root.p(34)
                RowLayout {
                    anchors.centerIn: parent
                    spacing: root.p(7)
                    Rectangle { width: root.p(7); height: root.p(7); color: root.accentSecondary }
                    Text { text: "FFMPEG / LOCAL"; color: root.accentSecondary; font.pixelSize: root.p(9); font.bold: true }
                }
            }
        }

        RowLayout {
            Layout.fillWidth: true
            Layout.fillHeight: true
            spacing: root.p(14)

            Rectangle {
                Layout.fillWidth: true
                Layout.fillHeight: true
                Layout.preferredWidth: root.p(610)
                color: "#050505"
                border.color: "#303030"
                ColumnLayout {
                    anchors.fill: parent
                    anchors.margins: root.p(18)
                    spacing: root.p(14)
                    RowLayout {
                        Layout.fillWidth: true
                        Text { text: "01 / SOURCE VIDEO"; color: root.accentSecondary; font.pixelSize: root.p(12); font.bold: true; font.letterSpacing: 0.6 }
                        Item { Layout.fillWidth: true }
                        Text { text: sourceInfo ? "SOURCE PROBED" : "WAITING FOR SOURCE"; color: sourceInfo ? "#8CFF60" : "#777777"; font.pixelSize: root.p(9); font.bold: true }
                    }
                    Rectangle {
                        Layout.fillWidth: true
                        Layout.preferredHeight: root.p(150)
                        color: "#000000"
                        border.color: "#353535"
                        ColumnLayout {
                            anchors.fill: parent
                            anchors.margins: root.p(14)
                            spacing: root.p(9)
                            RowLayout {
                                Layout.fillWidth: true
                                spacing: root.p(9)
                                Rectangle { width: root.p(34); height: root.p(34); color: "#090909"; border.color: root.accentSecondary; Text { anchors.centerIn: parent; text: "V"; color: root.accentSecondary; font.bold: true; font.pixelSize: root.p(17) } }
                                ColumnLayout {
                                    Layout.fillWidth: true
                                    spacing: root.p(2)
                                    Text { text: sourceInfo ? sourceInfo.fileName : "No source selected"; color: "#EEEEEE"; font.pixelSize: root.p(13); font.bold: true; elide: Text.ElideMiddle; Layout.fillWidth: true }
                                    Text { text: sourceInfo ? sourcePath : "Choose a long-form video file using Browse."; color: "#888888"; font.pixelSize: root.p(9); elide: Text.ElideMiddle; Layout.fillWidth: true }
                                }
                            }
                            RowLayout {
                                Layout.fillWidth: true
                                spacing: root.p(8)
                                Button {
                                    text: "BROWSE FOR VIDEO…"
                                    onClicked: {
                                        const chosen = studio.chooseVideoChopSource()
                                        if (!chosen.length) return
                                        sourcePath = chosen
                                        sourceInfo = null
                                        let result = {}
                                        try { result = JSON.parse(studio.probeVideoForChop(sourcePath)) }
                                        catch (error) { result = { ok: false, error: String(error) } }
                                        if (result.ok) sourceInfo = result.source
                                        else { errorTitle = "SOURCE PROBE FAILED"; errorMessage = result.error || "Could not inspect source."; errorDialog.open() }
                                    }
                                    background: Rectangle { color: parent.hovered ? "#141414" : "#090909"; border.color: parent.hovered ? root.accentSecondary : "#444444" }
                                    contentItem: Text { text: parent.text; color: "#FFFFFF"; font.pixelSize: root.p(11); font.bold: true; horizontalAlignment: Text.AlignHCenter; verticalAlignment: Text.AlignVCenter }
                                    ToolTip.visible: hovered
                                    ToolTip.text: "Browse for an original MP4, MOV, MKV or other supported video file."
                                }
                                Item { Layout.fillWidth: true }
                                Text { text: "SOURCE AUDIO WILL NOT BE COPIED"; color: "#8C8C8C"; font.pixelSize: root.p(8); font.bold: true }
                            }
                        }
                    }
                    GridLayout {
                        Layout.fillWidth: true
                        columns: 4
                        rowSpacing: root.p(11)
                        columnSpacing: root.p(10)
                        Text { text: "DURATION"; color: "#858585"; font.pixelSize: root.p(9); font.bold: true }
                        Text { text: sourceInfo ? root.formatDuration(sourceInfo.durationSeconds) : "—"; color: "#EEEEEE"; font.pixelSize: root.p(12); font.bold: true }
                        Text { text: "RESOLUTION"; color: "#858585"; font.pixelSize: root.p(9); font.bold: true }
                        Text { text: sourceInfo ? sourceInfo.resolution : "—"; color: "#EEEEEE"; font.pixelSize: root.p(12); font.bold: true }
                        Text { text: "FRAME RATE"; color: "#858585"; font.pixelSize: root.p(9); font.bold: true }
                        Text { text: sourceInfo ? Number(sourceInfo.fps).toFixed(3).replace(/0+$/, "").replace(/\.$/, "") + " FPS" : "—"; color: "#EEEEEE"; font.pixelSize: root.p(12); font.bold: true }
                        Text { text: "SOURCE SIZE"; color: "#858585"; font.pixelSize: root.p(9); font.bold: true }
                        Text { text: sourceInfo ? root.formatBytes(sourceInfo.sizeBytes) : "—"; color: "#EEEEEE"; font.pixelSize: root.p(12); font.bold: true }
                        Text { text: "VIDEO CODEC"; color: "#858585"; font.pixelSize: root.p(9); font.bold: true }
                        Text { text: sourceInfo ? String(sourceInfo.codec).toUpperCase() : "—"; color: "#EEEEEE"; font.pixelSize: root.p(12); font.bold: true }
                        Text { text: "OUTPUT AUDIO"; color: "#858585"; font.pixelSize: root.p(9); font.bold: true }
                        Text { text: "REMOVED"; color: root.accentPrimary; font.pixelSize: root.p(12); font.bold: true }
                    }
                    Item { Layout.fillHeight: true }
                    Text {
                        text: "The original source is never modified. The chopper creates silent MP4 clips in a new collection folder inside VideoLibrary."
                        color: "#909090"
                        font.pixelSize: root.p(10)
                        wrapMode: Text.WordWrap
                        Layout.fillWidth: true
                    }
                }
            }

            Rectangle {
                Layout.preferredWidth: root.p(440)
                Layout.minimumWidth: root.p(360)
                Layout.fillHeight: true
                color: "#050505"
                border.color: "#303030"
                ColumnLayout {
                    anchors.fill: parent
                    anchors.margins: root.p(18)
                    spacing: root.p(13)
                    Text { text: "02 / CHOP SETTINGS"; color: root.accentPrimary; font.pixelSize: root.p(12); font.bold: true; font.letterSpacing: 0.6 }
                    ColumnLayout {
                        Layout.fillWidth: true
                        spacing: root.p(5)
                        Text { text: "SEGMENT DURATION"; color: "#AAAAAA"; font.pixelSize: root.p(9); font.bold: true }
                        RowLayout {
                            Layout.fillWidth: true
                            SpinBox {
                                id: segmentSeconds
                                from: 1
                                to: 7200
                                value: 120
                                editable: true
                                Layout.preferredWidth: root.p(170)
                                Layout.preferredHeight: root.p(42)
                                textFromValue: function(value, locale) { return Number(value).toLocaleString(locale) + " sec" }
                                valueFromText: function(text, locale) { return Number(text.replace(/[^0-9]/g, "")) }
                                ToolTip.visible: hovered
                                ToolTip.text: "Length of each output clip. The final clip may be shorter."
                                palette.text: "#FFFFFF"
                                background: Rectangle { color: "#000000"; border.color: segmentSeconds.activeFocus ? root.accentPrimary : "#444444" }
                            }
                            Text { text: "1 sec – 2 hrs"; color: "#777777"; font.pixelSize: root.p(9) }
                        }
                    }
                    ColumnLayout {
                        Layout.fillWidth: true
                        spacing: root.p(5)
                        Text { text: "MAXIMUM OUTPUT RESOLUTION"; color: "#AAAAAA"; font.pixelSize: root.p(9); font.bold: true }
                        ComboBox {
                            id: resolutionCombo
                            Layout.fillWidth: true
                            Layout.preferredHeight: root.p(42)
                            model: ["1080p", "720p", "480p"]
                            currentIndex: 0
                            palette.text: "#FFFFFF"
                            background: Rectangle { color: "#000000"; border.color: resolutionCombo.hovered ? root.accentSecondary : "#444444" }
                            ToolTip.visible: hovered
                            ToolTip.text: "Maximum resolution. Lower-resolution sources are never upscaled. Source frame rate is retained."
                        }
                    }
                    ColumnLayout {
                        Layout.fillWidth: true
                        spacing: root.p(5)
                        Text { text: "OUTPUT COLLECTION NAME"; color: "#AAAAAA"; font.pixelSize: root.p(9); font.bold: true }
                        TextField {
                            id: collectionField
                            Layout.fillWidth: true
                            Layout.preferredHeight: root.p(42)
                            text: "New_Video_Collection"
                            placeholderText: "Example: Dark_Punk_Visualizers"
                            color: "#FFFFFF"
                            font.pixelSize: root.p(12)
                            ToolTip.visible: hovered
                            ToolTip.text: "Creates a new collection folder under the configured VideoLibrary root. Existing non-empty folders are never overwritten."
                            background: Rectangle { color: "#000000"; border.color: collectionField.activeFocus ? root.accentPrimary : "#444444" }
                        }
                    }
                    ColumnLayout {
                        Layout.fillWidth: true
                        spacing: root.p(5)
                        Text { text: "OUTPUT FILENAME PREFIX"; color: "#AAAAAA"; font.pixelSize: root.p(9); font.bold: true }
                        TextField {
                            id: prefixField
                            Layout.fillWidth: true
                            Layout.preferredHeight: root.p(42)
                            text: ""
                            placeholderText: "Defaults to collection name"
                            color: "#FFFFFF"
                            font.pixelSize: root.p(12)
                            ToolTip.visible: hovered
                            ToolTip.text: "Files are numbered automatically, for example Visualizers_001.mp4, Visualizers_002.mp4."
                            background: Rectangle { color: "#000000"; border.color: prefixField.activeFocus ? root.accentPrimary : "#444444" }
                        }
                    }
                    Rectangle {
                        Layout.fillWidth: true
                        color: "#080808"
                        border.color: "#333333"
                        implicitHeight: root.p(92)
                        ColumnLayout {
                            anchors.fill: parent
                            anchors.margins: root.p(10)
                            spacing: root.p(5)
                            Text { text: "ENCODING PROFILE"; color: root.accentSecondary; font.pixelSize: root.p(9); font.bold: true }
                            Text { text: "H.264 MP4 · lossless encoding (CRF 0) · source FPS preserved"; color: "#E0E0E0"; font.pixelSize: root.p(10); wrapMode: Text.WordWrap; Layout.fillWidth: true }
                            Text { text: "No upscaling · audio removed · original source untouched · lower resolution only when selected"; color: "#8C8C8C"; font.pixelSize: root.p(9); wrapMode: Text.WordWrap; Layout.fillWidth: true }
                        }
                    }
                    Item { Layout.fillHeight: true }
                    Button {
                        text: "REVIEW CHOP PLAN  →"
                        Layout.fillWidth: true
                        Layout.preferredHeight: root.p(50)
                        enabled: sourcePath.length > 0 && collectionField.text.trim().length > 0
                        onClicked: root.reviewChop()
                        background: Rectangle { color: parent.enabled ? root.accentPrimary : "#292929"; border.color: parent.enabled ? root.accentPrimary : "#444444" }
                        contentItem: Text { text: parent.text; color: parent.enabled ? "#000000" : "#777777"; font.pixelSize: root.p(12); font.bold: true; horizontalAlignment: Text.AlignHCenter; verticalAlignment: Text.AlignVCenter }
                        ToolTip.visible: hovered
                        ToolTip.text: "Probe the source, estimate clip count and storage, and review warnings before starting."
                    }
                    Text { text: "DESTINATION  /  " + (studio.videosRoot.length ? studio.videosRoot : "VideoLibrary not configured"); color: "#777777"; font.pixelSize: root.p(8); elide: Text.ElideMiddle; Layout.fillWidth: true }
                }
            }
        }
    }

    Dialog {
        id: preflightDialog
        modal: true
        anchors.centerIn: Overlay.overlay
        width: Math.min(root.p(650), root.width - root.p(40))
        title: "Review video chop plan"
        standardButtons: Dialog.NoButton
        closePolicy: Popup.NoAutoClose
        background: Rectangle { color: "#050505"; border.color: root.accentPrimary; border.width: 2 }
        contentItem: ColumnLayout {
            spacing: root.p(11)
            Text { text: "VIDEO CHOP / PREFLIGHT"; color: root.accentPrimary; font.pixelSize: root.p(16); font.bold: true }
            Text {
                text: preflight ? preflight.source.fileName : ""
                color: "#EEEEEE"; font.pixelSize: root.p(12); font.bold: true; wrapMode: Text.WordWrap; Layout.fillWidth: true
            }
            GridLayout {
                Layout.fillWidth: true
                columns: 2
                rowSpacing: root.p(7)
                Text { text: "Source duration"; color: "#888888"; font.pixelSize: root.p(10) }
                Text { text: preflight ? root.formatDuration(preflight.source.durationSeconds) : "—"; color: "#FFFFFF"; font.pixelSize: root.p(10); font.bold: true }
                Text { text: "Source → output"; color: "#888888"; font.pixelSize: root.p(10) }
                Text { text: preflight ? preflight.source.resolution + " → " + preflight.outputWidth + "×" + preflight.outputHeight : "—"; color: "#FFFFFF"; font.pixelSize: root.p(10); font.bold: true }
                Text { text: "Segment duration"; color: "#888888"; font.pixelSize: root.p(10) }
                Text { text: preflight ? preflight.segmentSeconds + " seconds" : "—"; color: "#FFFFFF"; font.pixelSize: root.p(10); font.bold: true }
                Text { text: "Expected clips"; color: "#888888"; font.pixelSize: root.p(10) }
                Text { text: preflight ? Number(preflight.expectedClips).toLocaleString() : "—"; color: "#FFFFFF"; font.pixelSize: root.p(10); font.bold: true }
                Text { text: "Estimated size"; color: "#888888"; font.pixelSize: root.p(10) }
                Text { text: preflight ? preflight.estimatedSize + " (estimate)" : "—"; color: "#FFFFFF"; font.pixelSize: root.p(10); font.bold: true }
                Text { text: "Collection"; color: "#888888"; font.pixelSize: root.p(10) }
                Text { text: preflight ? preflight.collectionName : "—"; color: "#FFFFFF"; font.pixelSize: root.p(10); font.bold: true }
            }
            Rectangle {
                Layout.fillWidth: true
                implicitHeight: Math.max(root.p(54), warningText.implicitHeight + root.p(18))
                visible: preflight && preflight.warnings && preflight.warnings.length > 0
                color: "#1B0D05"
                border.color: "#EF451A"
                Text {
                    id: warningText
                    anchors.fill: parent
                    anchors.margins: root.p(9)
                    text: preflight && preflight.warnings ? "PRE-FLIGHT WARNINGS\n• " + preflight.warnings.join("\n• ") : ""
                    color: "#FF9B72"
                    font.pixelSize: root.p(10)
                    wrapMode: Text.WordWrap
                }
            }
            Text {
                text: "Audio will be removed. Original file will not be changed. Existing collection folders will not be overwritten."
                color: "#999999"; font.pixelSize: root.p(9); wrapMode: Text.WordWrap; Layout.fillWidth: true
            }
            RowLayout {
                Layout.fillWidth: true
                Item { Layout.fillWidth: true }
                Button { text: "BACK"; onClicked: preflightDialog.close(); ToolTip.visible: hovered; ToolTip.text: "Return to settings without starting the chop." }
                Button {
                    text: "BEGIN VIDEO CHOP"
                    onClicked: root.beginChop()
                    background: Rectangle { color: root.accentPrimary; border.color: root.accentPrimary }
                    contentItem: Text { text: parent.text; color: "#000000"; font.pixelSize: root.p(11); font.bold: true; horizontalAlignment: Text.AlignHCenter; verticalAlignment: Text.AlignVCenter }
                    ToolTip.visible: hovered
                    ToolTip.text: "Start FFmpeg. Studio remains locked until encoding and library indexing finish."
                }
            }
        }
    }

    Dialog {
        id: progressDialog
        modal: true
        anchors.centerIn: Overlay.overlay
        width: Math.min(root.p(760), root.width - root.p(40))
        height: Math.min(root.p(640), root.height - root.p(36))
        title: "Video chop in progress"
        standardButtons: Dialog.NoButton
        closePolicy: Popup.NoAutoClose
        background: Rectangle { color: "#030303"; border.color: root.accentPrimary; border.width: 2 }
        contentItem: ColumnLayout {
            spacing: root.p(12)
            RowLayout {
                Layout.fillWidth: true
                Text { text: "ENCODING / PROGRESS MONITOR"; color: root.accentPrimary; font.pixelSize: root.p(15); font.bold: true; Layout.fillWidth: true }
                Text { text: studio.videoChopRunning ? "RUNNING" : "FINALIZING"; color: studio.videoChopRunning ? "#8CFF60" : root.accentSecondary; font.pixelSize: root.p(9); font.bold: true }
            }
            Text { text: studio.videoChopProgressDetail; color: "#E0E0E0"; font.pixelSize: root.p(11); wrapMode: Text.WordWrap; Layout.fillWidth: true }
            ProgressBar {
                Layout.fillWidth: true
                from: 0; to: 100
                value: studio.videoChopProgressPercent
                background: Rectangle { color: "#151515"; border.color: "#343434"; implicitHeight: root.p(14) }
                contentItem: Item {
                    Rectangle { width: parent.width * studio.videoChopProgressPercent / 100; height: parent.height; color: root.accentPrimary }
                }
            }
            Text { text: root.asciiProgress(studio.videoChopProgressPercent); color: root.accentSecondary; font.family: "Consolas"; font.pixelSize: root.p(11); Layout.fillWidth: true }
            Text { text: "PROCESS LOG"; color: "#888888"; font.pixelSize: root.p(9); font.bold: true }
            ScrollView {
                id: chopLogView
                Layout.fillWidth: true
                Layout.fillHeight: true
                clip: true
                TextArea {
                    id: chopLogArea
                    width: chopLogView.availableWidth
                    height: Math.max(chopLogView.availableHeight, implicitHeight)
                    text: studio.videoChopLog
                    onTextChanged: cursorPosition = text.length
                    readOnly: true
                    selectByMouse: true
                    wrapMode: TextArea.Wrap
                    color: "#C6C6C6"
                    selectionColor: root.accentSecondary
                    font.family: "Consolas"
                    font.pixelSize: root.p(9)
                    background: Rectangle { color: "#000000"; border.color: "#2E2E2E" }
                }
                onContentHeightChanged: if (contentItem) contentItem.contentY = Math.max(0, contentHeight - height)
            }
            RowLayout {
                Layout.fillWidth: true
                Text {
                    text: studio.videoChopCanCancel
                        ? "Studio input is locked while FFmpeg encodes the source."
                        : "Encoding has stopped. Completed clips are being indexed and thumbnails generated."
                    color: "#777777"; font.pixelSize: root.p(9); wrapMode: Text.WordWrap; Layout.fillWidth: true
                }
                Button {
                    text: cancelRequested ? "STOPPING…" : "CANCEL CHOP"
                    enabled: studio.videoChopCanCancel && !cancelRequested
                    onClicked: cancelDialog.open()
                    background: Rectangle { color: "#120705"; border.color: enabled ? "#EF451A" : "#55332B" }
                    contentItem: Text { text: parent.text; color: parent.enabled ? "#FF8A69" : "#777777"; font.pixelSize: root.p(10); font.bold: true; horizontalAlignment: Text.AlignHCenter; verticalAlignment: Text.AlignVCenter }
                    ToolTip.visible: hovered
                    ToolTip.text: "Stop FFmpeg. Completed clips are retained; the current incomplete clip is removed."
                }
            }
        }
    }

    Dialog {
        id: cancelDialog
        modal: true
        anchors.centerIn: Overlay.overlay
        width: Math.min(root.p(440), root.width - root.p(40))
        title: "Cancel video chop?"
        standardButtons: Dialog.NoButton
        background: Rectangle { color: "#050505"; border.color: "#EF451A"; border.width: 1 }
        contentItem: ColumnLayout {
            spacing: root.p(12)
            Text { text: "Stop the current FFmpeg process? Completed clips will be kept. The clip currently being written will be removed."; color: "#D8D8D8"; font.pixelSize: root.p(11); wrapMode: Text.WordWrap; Layout.fillWidth: true }
            RowLayout {
                Layout.fillWidth: true
                Item { Layout.fillWidth: true }
                Button { text: "KEEP RUNNING"; onClicked: cancelDialog.close() }
                Button {
                    text: "CANCEL CHOP"
                    onClicked: { cancelDialog.close(); cancelRequested = true; studio.cancelVideoChop() }
                    background: Rectangle { color: "#EF451A"; border.color: "#EF451A" }
                    contentItem: Text { text: parent.text; color: "#000000"; font.pixelSize: root.p(10); font.bold: true; horizontalAlignment: Text.AlignHCenter; verticalAlignment: Text.AlignVCenter }
                }
            }
        }
    }

    Dialog {
        id: resultDialog
        modal: true
        anchors.centerIn: Overlay.overlay
        width: Math.min(root.p(560), root.width - root.p(40))
        title: "Video chop finished"
        standardButtons: Dialog.NoButton
        background: Rectangle { color: "#050505"; border.color: resultDialog.resultColor; border.width: 2 }
        property color resultColor: "#8CFF60"
        property string resultHeading: "CHOP COMPLETE"
        property string resultBody: ""
        contentItem: ColumnLayout {
            spacing: root.p(11)
            Text { text: resultDialog.resultHeading; color: resultDialog.resultColor; font.pixelSize: root.p(16); font.bold: true }
            Text { text: resultDialog.resultBody; color: "#D0D0D0"; font.pixelSize: root.p(11); wrapMode: Text.WordWrap; Layout.fillWidth: true }
            Text {
                text: "Completed clips have been retained and indexed in the Video Library when available."
                color: "#888888"; font.pixelSize: root.p(9); wrapMode: Text.WordWrap; Layout.fillWidth: true
            }
            RowLayout {
                Layout.fillWidth: true
                Item { Layout.fillWidth: true }
                Button {
                    text: "OPEN COLLECTION IN EXPLORER"
                    onClicked: {
                        try { const data = JSON.parse(root.lastResultJson); if (data.outputFolder) studio.openLocalPath(data.outputFolder) } catch (error) {}
                    }
                    ToolTip.visible: hovered
                    ToolTip.text: "Open the completed collection folder in Windows Explorer."
                }
                Button {
                    text: "DONE"
                    onClicked: resultDialog.close()
                    background: Rectangle { color: root.accentPrimary; border.color: root.accentPrimary }
                    contentItem: Text { text: parent.text; color: "#000000"; font.pixelSize: root.p(10); font.bold: true; horizontalAlignment: Text.AlignHCenter; verticalAlignment: Text.AlignVCenter }
                }
            }
        }
    }

    Dialog {
        id: errorDialog
        modal: true
        anchors.centerIn: Overlay.overlay
        width: Math.min(root.p(500), root.width - root.p(40))
        title: root.errorTitle
        standardButtons: Dialog.Ok
        background: Rectangle { color: "#050505"; border.color: "#EF451A" }
        contentItem: Text { text: root.errorMessage; color: "#E0E0E0"; font.pixelSize: root.p(11); wrapMode: Text.WordWrap;  }
    }

    property string errorTitle: "VIDEO CHOPPER"
    property string errorMessage: ""

    Connections {
        target: studio
        function onVideoChopCompleted(payload) {
            progressDialog.close()
            cancelRequested = false
            lastResultJson = payload
            let result = {}
            try { result = JSON.parse(payload) } catch (error) { result = {} }
            if (result.status === "completed") {
                resultDialog.resultColor = "#8CFF60"
                resultDialog.resultHeading = "CHOP COMPLETE"
            } else if (result.status === "cancelled") {
                resultDialog.resultColor = "#FCE92B"
                resultDialog.resultHeading = "CHOP CANCELLED · PARTIAL CLIPS RETAINED"
            } else {
                resultDialog.resultColor = "#EF451A"
                resultDialog.resultHeading = "CHOP STOPPED · PARTIAL CLIPS RETAINED"
            }
            resultDialog.resultBody = Number(result.clipCount || 0).toLocaleString() + " clip(s) retained.\nCollection: " + (result.outputFolder || "not created") + (result.error ? "\n\n" + result.error : "") + (result.indexError ? "\n\nIndex warning: " + result.indexError : "")
            resultDialog.open()
        }
    }
}
