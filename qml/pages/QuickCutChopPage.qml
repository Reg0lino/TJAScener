import QtQuick
import QtQuick.Controls
import QtQuick.Layouts
import QtQuick.Window

Item {
    id: root
    property int scalePercent: 125
    property color accentPrimary: "#EF451A"
    property color accentSecondary: "#40A7FF"
    readonly property real s: scalePercent / 100.0
    readonly property var appWindow: Window.window

    property int minimumCutSeconds: studio.loadInt("quickCut/minimumCutSeconds", 1)
    property int maximumCutSeconds: Math.max(minimumCutSeconds, studio.loadInt("quickCut/maximumCutSeconds", 5))
    property string generationMode: studio.loadString("quickCut/generationMode", "target_duration")
    property int targetDurationMinutes: Math.min(120, Math.max(1, studio.loadInt("quickCut/targetDurationMinutes", 4)))
    property string outputResolution: studio.loadString("quickCut/resolution", "Source quality")
    property string outputName: studio.loadString("quickCut/outputName", "QuickCut_Montage")
    property var preflight: null
    property string lastResultJson: ""
    property bool cancelRequested: false
    property string errorTitle: "QUICK-CUT CHOP"
    property string errorMessage: ""

    Component.onCompleted: {
        if (["Source quality", "1080p", "720p", "480p"].indexOf(outputResolution) < 0) {
            outputResolution = "Source quality"
            studio.saveString("quickCut/resolution", outputResolution)
        }
    }

    function p(value) { return Math.round(value * s) }

    function sourceIds() {
        if (!appWindow) return []
        const result = appWindow.selectedVisualizerIds ? appWindow.selectedVisualizerIds.slice(0) : []
        const chops = appWindow.selectedChopIds ? appWindow.selectedChopIds : []
        for (let i = 0; i < chops.length; ++i) {
            if (result.indexOf(chops[i]) < 0) result.push(chops[i])
        }
        return result
    }

    function sourceTypeSummary() {
        if (!appWindow) return ""
        const visualizers = appWindow.selectedVisualizerIds ? appWindow.selectedVisualizerIds.length : 0
        const chops = appWindow.selectedChopIds ? appWindow.selectedChopIds.length : 0
        const parts = []
        if (visualizers) parts.push(visualizers + " Visualizer(s)")
        if (chops) parts.push(chops + " Chop(s)")
        return parts.join(" + ")
    }

    function sourceTypeLabel() {
        if (!appWindow) return "—"
        const visualizers = appWindow.selectedVisualizerIds ? appWindow.selectedVisualizerIds.length : 0
        const chops = appWindow.selectedChopIds ? appWindow.selectedChopIds.length : 0
        if (visualizers && chops) return "VISUALIZERS + CHOPS"
        if (chops) return "CHOPS"
        if (visualizers) return "VISUALIZERS"
        return "—"
    }

    function sourceNames() {
        const ids = sourceIds()
        const names = []
        for (let i = 0; i < ids.length && i < 5; ++i) {
            const asset = appWindow.findAsset(ids[i])
            names.push(asset ? asset.title : String(ids[i]).split("/").pop())
        }
        return names
    }

    function requestObject() {
        return {
            assetIds: sourceIds(),
            mode: generationMode,
            targetDurationSeconds: targetDurationMinutes * 60,
            minimumCutSeconds: minimumCutSeconds,
            maximumCutSeconds: maximumCutSeconds,
            resolution: outputResolution,
            outputName: outputName
        }
    }

    function formatDuration(seconds) {
        const total = Math.max(0, Math.floor(Number(seconds || 0)))
        const hours = Math.floor(total / 3600)
        const minutes = Math.floor((total % 3600) / 60)
        const secs = total % 60
        const mm = minutes < 10 ? "0" + minutes : "" + minutes
        const ss = secs < 10 ? "0" + secs : "" + secs
        return hours > 0 ? hours + ":" + mm + ":" + ss : mm + ":" + ss
    }

    function formatBytes(value) {
        let size = Number(value || 0)
        const units = ["B", "KB", "MB", "GB", "TB"]
        let index = 0
        while (size >= 1024 && index < units.length - 1) { size /= 1024; index++ }
        return (index === 0 ? Math.round(size) : size.toFixed(1)) + " " + units[index]
    }

    function manageSources(tabName) {
        if (!appWindow) return
        appWindow.navigate("Studio")
        appWindow.setAssetTab(tabName || "Visualizers")
    }

    function reviewQuickCut() {
        const request = requestObject()
        if (!request.assetIds.length) {
            errorTitle = "VIDEO SOURCES REQUIRED"
            errorMessage = "Select one or more videos in Studio → Visualizers and/or Chops before building a Quick-Cut montage."
            errorDialog.open()
            return
        }
        let result = {}
        try { result = JSON.parse(quickCut.preflightQuickCut(JSON.stringify(request))) }
        catch (error) { result = { ok: false, error: String(error) } }
        if (!result.ok) {
            errorTitle = "QUICK-CUT PLAN INVALID"
            errorMessage = result.error || "The Quick-Cut settings could not be validated."
            errorDialog.open()
            return
        }
        preflight = result
        preflightDialog.open()
    }

    function beginQuickCut() {
        const ok = quickCut.startQuickCut(JSON.stringify(requestObject()))
        if (!ok) {
            preflightDialog.close()
            errorTitle = "COULD NOT START QUICK-CUT"
            errorMessage = "The montage could not be started. Check the Studio status and try again."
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
                Text { text: "QUICK-CUT CHOP"; color: "#FFFFFF"; font.pixelSize: root.p(23); font.bold: true; font.letterSpacing: 1.0 }
                Text { text: "RANDOMIZED SHORT SECTIONS / ONE FINISHED MONTAGE"; color: "#929292"; font.pixelSize: root.p(10); font.bold: true; font.letterSpacing: 0.6 }
            }
            Rectangle {
                color: "#090909"
                border.color: root.accentPrimary
                border.width: 1
                width: root.p(142)
                height: root.p(34)
                RowLayout {
                    anchors.centerIn: parent
                    spacing: root.p(7)
                    Rectangle { width: root.p(7); height: root.p(7); color: root.accentPrimary }
                    Text { text: "FFMPEG / LOCAL"; color: root.accentPrimary; font.pixelSize: root.p(9); font.bold: true }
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
                        Text { text: "01 / SOURCE MATERIAL"; color: root.accentSecondary; font.pixelSize: root.p(12); font.bold: true; font.letterSpacing: 0.6 }
                        Item { Layout.fillWidth: true }
                        Text { text: sourceIds().length ? sourceIds().length + " SELECTED" : "NO SOURCES SELECTED"; color: sourceIds().length ? "#8CFF60" : "#777777"; font.pixelSize: root.p(9); font.bold: true }
                    }
                    Rectangle {
                        Layout.fillWidth: true
                        Layout.preferredHeight: root.p(174)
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
                                    Text { text: sourceTypeSummary() + " selected"; color: "#EEEEEE"; font.pixelSize: root.p(13); font.bold: true; Layout.fillWidth: true }
                                    Text { text: "Sources are read directly from your existing VideoLibrary."; color: "#888888"; font.pixelSize: root.p(9); wrapMode: Text.WordWrap; Layout.fillWidth: true }
                                }
                            }
                            Text {
                                Layout.fillWidth: true
                                Layout.fillHeight: true
                                text: sourceIds().length
                                    ? sourceNames().join("  /  ") + (sourceIds().length > 5 ? "  /  +" + (sourceIds().length - 5) + " more" : "")
                                    : "Select videos from Studio → Visualizers and/or Chops. Multiple collections can be combined."
                                color: sourceIds().length ? "#B8B8B8" : "#777777"
                                font.pixelSize: root.p(10)
                                wrapMode: Text.WordWrap
                                elide: Text.ElideRight
                                verticalAlignment: Text.AlignVCenter
                            }
                            RowLayout {
                                Layout.fillWidth: true
                                Button {
                                    text: "MANAGE VISUALIZER SOURCES"
                                    onClicked: root.manageSources("Visualizers")
                                    background: Rectangle { radius: 0; color: parent.hovered ? "#141414" : "#090909"; border.color: parent.hovered ? root.accentSecondary : "#444444" }
                                    contentItem: Text { text: parent.text; color: "#FFFFFF"; font.pixelSize: root.p(9); font.bold: true; horizontalAlignment: Text.AlignHCenter; verticalAlignment: Text.AlignVCenter }
                                    ToolTip.visible: hovered
                                    ToolTip.text: "Open the Visualizers tab. Your selected Chops remain selected."
                                }
                                Button {
                                    text: "MANAGE CHOP SOURCES"
                                    onClicked: root.manageSources("Chops")
                                    background: Rectangle { radius: 0; color: parent.hovered ? "#141414" : "#090909"; border.color: parent.hovered ? "#8CFF60" : "#444444" }
                                    contentItem: Text { text: parent.text; color: "#8CFF60"; font.pixelSize: root.p(9); font.bold: true; horizontalAlignment: Text.AlignHCenter; verticalAlignment: Text.AlignVCenter }
                                    ToolTip.visible: hovered
                                    ToolTip.text: "Open the Chops tab. Your selected Visualizers remain selected."
                                }
                                Item { Layout.fillWidth: true }
                                Text { text: "ORIGINALS NEVER MODIFIED"; color: "#8C8C8C"; font.pixelSize: root.p(8); font.bold: true }
                            }
                        }
                    }
                    GridLayout {
                        Layout.fillWidth: true
                        columns: 4
                        rowSpacing: root.p(11)
                        columnSpacing: root.p(10)
                        Text { text: "SOURCE COUNT"; color: "#858585"; font.pixelSize: root.p(9); font.bold: true }
                        Text { text: sourceIds().length.toLocaleString(); color: "#EEEEEE"; font.pixelSize: root.p(12); font.bold: true }
                        Text { text: "INPUT TYPE"; color: "#858585"; font.pixelSize: root.p(9); font.bold: true }
                        Text { text: sourceTypeLabel(); color: "#EEEEEE"; font.pixelSize: root.p(11); font.bold: true }
                        Text { text: "CUT LENGTH"; color: "#858585"; font.pixelSize: root.p(9); font.bold: true }
                        Text { text: minimumCutSeconds + "–" + maximumCutSeconds + " sec"; color: "#EEEEEE"; font.pixelSize: root.p(12); font.bold: true }
                        Text { text: "SOURCE USE"; color: "#858585"; font.pixelSize: root.p(9); font.bold: true }
                        Text { text: generationMode === "target_duration" ? "UP TO " + formatDuration(targetDurationMinutes * 60) : "ALL FOOTAGE"; color: "#EEEEEE"; font.pixelSize: root.p(12); font.bold: true }
                    }
                    Item { Layout.fillHeight: true }
                    Text {
                        text: generationMode === "target_duration"
                            ? "Quick-Cut samples random, non-overlapping sections from the selected Visualizers and Chops, up to your target length. Some sources may contribute multiple sections and some may not be used. No footage is repeated."
                            : "Quick-Cut divides every selected source into non-overlapping short sections, shuffles them into one sequence, and writes ONE silent MP4. All selected footage is used once."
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
                    Text { text: "02 / GENERATION SETTINGS"; color: root.accentPrimary; font.pixelSize: root.p(12); font.bold: true; font.letterSpacing: 0.6 }

                    ColumnLayout {
                        Layout.fillWidth: true
                        spacing: root.p(5)
                        Text { text: "GENERATION MODE"; color: "#AAAAAA"; font.pixelSize: root.p(9); font.bold: true }
                        ComboBox {
                            id: generationModeCombo
                            Layout.fillWidth: true
                            Layout.preferredHeight: root.p(42)
                            model: ["Target duration sampler", "Full footage (advanced)"]
                            currentIndex: root.generationMode === "full_footage" ? 1 : 0
                            palette.text: "#FFFFFF"
                            background: Rectangle { color: "#000000"; border.color: generationModeCombo.hovered ? root.accentSecondary : "#444444" }
                            onActivated: {
                                root.generationMode = currentIndex === 1 ? "full_footage" : "target_duration"
                                studio.saveString("quickCut/generationMode", root.generationMode)
                            }
                            ToolTip.visible: hovered
                            ToolTip.text: "The sampler is the recommended mode. Full footage keeps the previous workflow and uses every selected source section."
                        }
                    }

                    ColumnLayout {
                        Layout.fillWidth: true
                        spacing: root.p(5)
                        visible: root.generationMode === "target_duration"
                        Text { text: "TARGET DURATION"; color: "#AAAAAA"; font.pixelSize: root.p(9); font.bold: true }
                        RowLayout {
                            Layout.fillWidth: true
                            Text { text: "Maximum reel length"; color: "#B5B5B5"; font.pixelSize: root.p(10) }
                            Item { Layout.fillWidth: true }
                            SpinBox {
                                id: targetDurationSpin
                                from: 1; to: 120
                                value: root.targetDurationMinutes
                                editable: true
                                Layout.preferredWidth: root.p(130)
                                Layout.preferredHeight: root.p(40)
                                textFromValue: function(value, locale) { return value + " min" }
                                valueFromText: function(text, locale) { return Number(text.replace(/[^0-9]/g, "")) }
                                onValueChanged: {
                                    root.targetDurationMinutes = value
                                    studio.saveInt("quickCut/targetDurationMinutes", value)
                                }
                                palette.text: "#FFFFFF"
                                background: Rectangle { color: "#000000"; border.color: targetDurationSpin.activeFocus ? root.accentPrimary : "#444444" }
                                ToolTip.visible: hovered
                                ToolTip.text: "The montage will fill up to this duration. If the selected sources contain less unique footage, the output will be shorter."
                            }
                        }
                    }

                    ColumnLayout {
                        Layout.fillWidth: true
                        spacing: root.p(5)
                        Text { text: "RANDOM SECTION LENGTH"; color: "#AAAAAA"; font.pixelSize: root.p(9); font.bold: true }
                        RowLayout {
                            Layout.fillWidth: true
                            Text { text: "Minimum"; color: "#B5B5B5"; font.pixelSize: root.p(10) }
                            SpinBox {
                                id: minimumSpin
                                from: 1; to: 30
                                value: root.minimumCutSeconds
                                editable: true
                                Layout.preferredWidth: root.p(112)
                                Layout.preferredHeight: root.p(40)
                                textFromValue: function(value, locale) { return value + " sec" }
                                valueFromText: function(text, locale) { return Number(text.replace(/[^0-9]/g, "")) }
                                onValueChanged: {
                                    root.minimumCutSeconds = value
                                    studio.saveInt("quickCut/minimumCutSeconds", value)
                                    if (root.maximumCutSeconds < value) {
                                        root.maximumCutSeconds = value
                                        maximumSpin.value = value
                                    }
                                }
                                palette.text: "#FFFFFF"
                                background: Rectangle { color: "#000000"; border.color: minimumSpin.activeFocus ? root.accentPrimary : "#444444" }
                                ToolTip.visible: hovered
                                ToolTip.text: "Shortest randomized section. The default is one second."
                            }
                            Item { Layout.fillWidth: true }
                            Text { text: "Maximum"; color: "#B5B5B5"; font.pixelSize: root.p(10) }
                            SpinBox {
                                id: maximumSpin
                                from: root.minimumCutSeconds; to: 30
                                value: Math.max(root.minimumCutSeconds, root.maximumCutSeconds)
                                editable: true
                                Layout.preferredWidth: root.p(112)
                                Layout.preferredHeight: root.p(40)
                                textFromValue: function(value, locale) { return value + " sec" }
                                valueFromText: function(text, locale) { return Number(text.replace(/[^0-9]/g, "")) }
                                onValueChanged: {
                                    root.maximumCutSeconds = value
                                    studio.saveInt("quickCut/maximumCutSeconds", value)
                                }
                                palette.text: "#FFFFFF"
                                background: Rectangle { color: "#000000"; border.color: maximumSpin.activeFocus ? root.accentPrimary : "#444444" }
                                ToolTip.visible: hovered
                                ToolTip.text: "Longest randomized section. The default is five seconds."
                            }
                        }
                        Text {
                            text: root.generationMode === "target_duration"
                                ? "Random sections are sampled without overlapping or repeating source time. The final section is trimmed to fit the target."
                                : "Every selected source is partitioned into non-overlapping sections and used once."
                            color: "#858585"; font.pixelSize: root.p(9); wrapMode: Text.WordWrap; Layout.fillWidth: true
                        }
                    }

                    ColumnLayout {
                        Layout.fillWidth: true
                        spacing: root.p(5)
                        Text { text: "OUTPUT RESOLUTION"; color: "#AAAAAA"; font.pixelSize: root.p(9); font.bold: true }
                        ComboBox {
                            id: resolutionCombo
                            Layout.fillWidth: true
                            Layout.preferredHeight: root.p(42)
                            model: ["Source quality", "1080p", "720p", "480p"]
                            currentIndex: Math.max(0, find(root.outputResolution))
                            palette.text: "#FFFFFF"
                            background: Rectangle { color: "#000000"; border.color: resolutionCombo.hovered ? root.accentSecondary : "#444444" }
                            onActivated: {
                                root.outputResolution = currentText
                                studio.saveString("quickCut/resolution", currentText)
                            }
                            ToolTip.visible: hovered
                            ToolTip.text: "Source quality uses the highest selected source's 16:9 canvas size. Smaller sources are never upscaled."
                        }
                    }

                    ColumnLayout {
                        Layout.fillWidth: true
                        spacing: root.p(5)
                        Text { text: "OUTPUT NAME"; color: "#AAAAAA"; font.pixelSize: root.p(9); font.bold: true }
                        TextField {
                            id: outputNameField
                            Layout.fillWidth: true
                            Layout.preferredHeight: root.p(42)
                            text: root.outputName
                            placeholderText: "QuickCut_Montage"
                            color: "#FFFFFF"
                            font.pixelSize: root.p(12)
                            onTextEdited: {
                                root.outputName = text
                                studio.saveString("quickCut/outputName", text)
                            }
                            background: Rectangle { color: "#000000"; border.color: outputNameField.activeFocus ? root.accentPrimary : "#444444" }
                            ToolTip.visible: hovered
                            ToolTip.text: "Creates a uniquely named MP4 in VideoLibrary/Generated_Reels. Existing files are never overwritten."
                        }
                    }

                    Rectangle {
                        Layout.fillWidth: true
                        color: "#080808"
                        border.color: "#333333"
                        implicitHeight: root.p(108)
                        ColumnLayout {
                            anchors.fill: parent
                            anchors.margins: root.p(10)
                            spacing: root.p(5)
                            Text { text: "ENCODING PROFILE"; color: root.accentSecondary; font.pixelSize: root.p(9); font.bold: true }
                            Text { text: "H.264 MP4 · CRF 18 · slow preset · source frame rate up to 60 FPS"; color: "#E0E0E0"; font.pixelSize: root.p(10); wrapMode: Text.WordWrap; Layout.fillWidth: true }
                            Text { text: "Silent output · no source upscaling · one final file · original videos untouched"; color: "#8C8C8C"; font.pixelSize: root.p(9); wrapMode: Text.WordWrap; Layout.fillWidth: true }
                        }
                    }
                    Item { Layout.fillHeight: true }
                    Button {
                        text: "REVIEW QUICK-CUT PLAN  →"
                        Layout.fillWidth: true
                        Layout.preferredHeight: root.p(50)
                        enabled: sourceIds().length > 0 && !quickCut.running && !studio.videoChopRunning
                        onClicked: root.reviewQuickCut()
                        background: Rectangle { radius: 0; color: parent.enabled ? root.accentPrimary : "#292929"; border.color: parent.enabled ? root.accentPrimary : "#444444" }
                        contentItem: Text { text: parent.text; color: parent.enabled ? "#000000" : "#777777"; font.pixelSize: root.p(12); font.bold: true; horizontalAlignment: Text.AlignHCenter; verticalAlignment: Text.AlignVCenter }
                        ToolTip.visible: hovered
                        ToolTip.text: "Validate the selected videos, calculate cut count and duration, and review the output before encoding."
                    }
                    Text { text: "DESTINATION  /  " + studio.videosRoot + "/Generated_Reels"; color: "#777777"; font.pixelSize: root.p(8); elide: Text.ElideMiddle; Layout.fillWidth: true }
                }
            }
        }
    }

    Dialog {
        id: preflightDialog
        modal: true
        anchors.centerIn: Overlay.overlay
        width: Math.min(root.p(650), root.width - root.p(40))
        title: "Review Quick-Cut plan"
        standardButtons: Dialog.NoButton
        closePolicy: Popup.NoAutoClose
        background: Rectangle { color: "#050505"; border.color: root.accentPrimary; border.width: 2 }
        contentItem: ColumnLayout {
            spacing: root.p(11)
            Text { text: "QUICK-CUT / PREFLIGHT"; color: root.accentPrimary; font.pixelSize: root.p(16); font.bold: true }
            GridLayout {
                Layout.fillWidth: true
                columns: 2
                rowSpacing: root.p(7)
                Text { text: "Generation mode"; color: "#888888"; font.pixelSize: root.p(10) }
                Text { text: preflight ? preflight.modeLabel : "—"; color: "#FFFFFF"; font.pixelSize: root.p(10); font.bold: true }
                Text { text: "Selected / contributing sources"; color: "#888888"; font.pixelSize: root.p(10) }
                Text { text: preflight ? preflight.sourceCount + " selected / " + preflight.usedSourceCount + " used" : "—"; color: "#FFFFFF"; font.pixelSize: root.p(10); font.bold: true }
                Text { text: preflight && preflight.mode === "target_duration" ? "Requested / actual duration" : "Total footage / output duration"; color: "#888888"; font.pixelSize: root.p(10) }
                Text { text: preflight ? (preflight.mode === "target_duration" ? root.formatDuration(preflight.targetDurationSeconds) + " / " + root.formatDuration(preflight.actualDurationSeconds) : root.formatDuration(preflight.totalDurationSeconds)) : "—"; color: "#FFFFFF"; font.pixelSize: root.p(10); font.bold: true }
                Text { text: "Unique sections"; color: "#888888"; font.pixelSize: root.p(10) }
                Text { text: preflight ? Number(preflight.segmentCount).toLocaleString() : "—"; color: "#FFFFFF"; font.pixelSize: root.p(10); font.bold: true }
                Text { text: "Cut range"; color: "#888888"; font.pixelSize: root.p(10) }
                Text { text: preflight ? preflight.minimumCutSeconds + "–" + preflight.maximumCutSeconds + " sec" : "—"; color: "#FFFFFF"; font.pixelSize: root.p(10); font.bold: true }
                Text { text: "Output resolution / FPS"; color: "#888888"; font.pixelSize: root.p(10) }
                Text { text: preflight ? preflight.outputWidth + "×" + preflight.outputHeight + " / " + preflight.outputFps + " FPS" : "—"; color: "#FFFFFF"; font.pixelSize: root.p(10); font.bold: true }
                Text { text: "Estimated size"; color: "#888888"; font.pixelSize: root.p(10) }
                Text { text: preflight ? (preflight.estimatedSizeRange || preflight.estimatedSize) + " (estimate)" : "—"; color: "#FFFFFF"; font.pixelSize: root.p(10); font.bold: true }
                Text { text: "Output file"; color: "#888888"; font.pixelSize: root.p(10) }
                Text { text: preflight ? preflight.outputFileName : "—"; color: "#FFFFFF"; font.pixelSize: root.p(10); font.bold: true; elide: Text.ElideMiddle; Layout.fillWidth: true }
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
                    text: preflight && preflight.warnings ? "PREFLIGHT NOTES\n• " + preflight.warnings.join("\n• ") : ""
                    color: "#FF9B72"
                    font.pixelSize: root.p(10)
                    wrapMode: Text.WordWrap
                }
            }
            Text {
                text: preflight && preflight.mode === "target_duration"
                    ? "The plan uses unique source time ranges only. It will never exceed the requested duration or repeat footage. If the pool is too short, the output will be shorter."
                    : "All selected source footage is used once. The sections are reordered into one silent MP4. No individual clip files are created."
                color: "#999999"; font.pixelSize: root.p(9); wrapMode: Text.WordWrap; Layout.fillWidth: true
            }
            RowLayout {
                Layout.fillWidth: true
                Item { Layout.fillWidth: true }
                Button { text: "BACK"; onClicked: preflightDialog.close() }
                Button {
                    text: "BEGIN QUICK-CUT"
                    onClicked: root.beginQuickCut()
                    background: Rectangle { color: root.accentPrimary; border.color: root.accentPrimary }
                    contentItem: Text { text: parent.text; color: "#000000"; font.pixelSize: root.p(11); font.bold: true; horizontalAlignment: Text.AlignHCenter; verticalAlignment: Text.AlignVCenter }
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
        title: "Quick-Cut in progress"
        standardButtons: Dialog.NoButton
        closePolicy: Popup.NoAutoClose
        background: Rectangle { color: "#030303"; border.color: root.accentPrimary; border.width: 2 }
        contentItem: ColumnLayout {
            spacing: root.p(12)
            RowLayout {
                Layout.fillWidth: true
                Text { text: "ASSEMBLING RANDOMIZED MONTAGE"; color: root.accentPrimary; font.pixelSize: root.p(15); font.bold: true; Layout.fillWidth: true }
                Text { text: quickCut.running ? "RUNNING" : "FINALIZING"; color: quickCut.running ? "#8CFF60" : root.accentSecondary; font.pixelSize: root.p(9); font.bold: true }
            }
            Text { text: quickCut.progressDetail; color: "#E0E0E0"; font.pixelSize: root.p(11); wrapMode: Text.WordWrap; Layout.fillWidth: true }
            ProgressBar {
                Layout.fillWidth: true
                from: 0; to: 100
                value: quickCut.progressPercent
                background: Rectangle { color: "#151515"; border.color: "#343434"; implicitHeight: root.p(14) }
                contentItem: Item { Rectangle { width: parent.width * quickCut.progressPercent / 100; height: parent.height; color: root.accentPrimary } }
            }
            Text { text: "PROCESS LOG"; color: "#888888"; font.pixelSize: root.p(9); font.bold: true }
            ScrollView {
                id: quickCutLogView
                Layout.fillWidth: true
                Layout.fillHeight: true
                clip: true
                TextArea {
                    id: quickCutLogArea
                    width: quickCutLogView.availableWidth
                    height: Math.max(quickCutLogView.availableHeight, implicitHeight)
                    text: quickCut.logText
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
                Text { text: quickCut.canCancel ? "The selected footage is being assembled into one MP4. Cancelling removes the incomplete output." : "FFmpeg has stopped."; color: "#777777"; font.pixelSize: root.p(9); wrapMode: Text.WordWrap; Layout.fillWidth: true }
                Button {
                    text: cancelRequested ? "STOPPING…" : "CANCEL CHOP"
                    enabled: quickCut.canCancel && !cancelRequested
                    onClicked: cancelDialog.open()
                    background: Rectangle { color: "#120705"; border.color: enabled ? "#EF451A" : "#55332B" }
                    contentItem: Text { text: parent.text; color: parent.enabled ? "#FF8A69" : "#777777"; font.pixelSize: root.p(10); font.bold: true; horizontalAlignment: Text.AlignHCenter; verticalAlignment: Text.AlignVCenter }
                    ToolTip.visible: hovered
                    ToolTip.text: "Stop FFmpeg and remove the incomplete montage. Source videos remain untouched."
                }
            }
        }
    }

    Dialog {
        id: cancelDialog
        modal: true
        anchors.centerIn: Overlay.overlay
        width: Math.min(root.p(440), root.width - root.p(40))
        title: "Cancel Quick-Cut?"
        standardButtons: Dialog.NoButton
        background: Rectangle { color: "#050505"; border.color: "#EF451A"; border.width: 1 }
        contentItem: ColumnLayout {
            spacing: root.p(12)
            Text { text: "Stop the current FFmpeg process? The incomplete montage will be removed. Your original source videos will not be changed."; color: "#D8D8D8"; font.pixelSize: root.p(11); wrapMode: Text.WordWrap; Layout.fillWidth: true }
            RowLayout {
                Layout.fillWidth: true
                Item { Layout.fillWidth: true }
                Button { text: "KEEP RUNNING"; onClicked: cancelDialog.close() }
                Button {
                    text: "CANCEL CHOP"
                    onClicked: { cancelDialog.close(); cancelRequested = true; quickCut.cancelQuickCut() }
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
        title: "Quick-Cut finished"
        standardButtons: Dialog.NoButton
        property color resultColor: "#8CFF60"
        property string resultHeading: "QUICK-CUT COMPLETE"
        property string resultBody: ""
        background: Rectangle { color: "#050505"; border.color: resultDialog.resultColor; border.width: 2 }
        contentItem: ColumnLayout {
            spacing: root.p(11)
            Text { text: resultDialog.resultHeading; color: resultDialog.resultColor; font.pixelSize: root.p(16); font.bold: true }
            Text { text: resultDialog.resultBody; color: "#D0D0D0"; font.pixelSize: root.p(11); wrapMode: Text.WordWrap; Layout.fillWidth: true }
            Text { text: "The montage is being added to Generated Reels. Studio will refresh the library index."; color: "#888888"; font.pixelSize: root.p(9); wrapMode: Text.WordWrap; Layout.fillWidth: true }
            RowLayout {
                Layout.fillWidth: true
                Item { Layout.fillWidth: true }
                Button {
                    text: "OPEN GENERATED REELS"
                    enabled: lastResultJson.length > 0
                    onClicked: {
                        try { const data = JSON.parse(root.lastResultJson); if (data.outputFolder) studio.openLocalPath(data.outputFolder) } catch (error) {}
                    }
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
        contentItem: Text { text: root.errorMessage; color: "#E0E0E0"; font.pixelSize: root.p(11); wrapMode: Text.WordWrap }
    }

    Connections {
        target: quickCut
        function onCompleted(payload) {
            progressDialog.close()
            cancelRequested = false
            lastResultJson = payload
            let result = {}
            try { result = JSON.parse(payload) } catch (error) { result = {} }
            if (result.status === "completed") {
                resultDialog.resultColor = "#8CFF60"
                resultDialog.resultHeading = "QUICK-CUT COMPLETE"
                const modeLine = result.mode === "target_duration"
                    ? "Target " + root.formatDuration(result.targetDurationSeconds) + " · actual " + root.formatDuration(result.durationSeconds)
                    : "Full footage · " + root.formatDuration(result.durationSeconds)
                resultDialog.resultBody = result.outputFileName + "\n" + Number(result.segmentCount || 0).toLocaleString() + " randomized cuts · " + modeLine + "\n" + Number(result.usedSourceCount || 0).toLocaleString() + " contributing source(s) · " + result.resolution + "\n\n" + (result.outputPath || "")
                studio.scanVideos()
            } else if (result.status === "cancelled") {
                resultDialog.resultColor = "#FCE92B"
                resultDialog.resultHeading = "QUICK-CUT CANCELLED"
                resultDialog.resultBody = "The incomplete montage was removed. No source videos were changed."
            } else {
                resultDialog.resultColor = "#EF451A"
                resultDialog.resultHeading = "QUICK-CUT STOPPED"
                resultDialog.resultBody = result.error || "FFmpeg could not complete the montage. See the process log for details."
            }
            resultDialog.open()
        }
    }
}
