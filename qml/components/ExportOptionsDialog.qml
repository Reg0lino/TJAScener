import QtQuick
import QtQuick.Controls
import QtQuick.Layouts

Dialog {
    id: root
    modal: true
    title: "Configure BG Video / Scene Assignment"
    width: Math.min(820 * root.s, Overlay.overlay ? Overlay.overlay.width - 32 * root.s : 820 * root.s)
    height: Math.min(820 * root.s, Overlay.overlay ? Overlay.overlay.height - 32 * root.s : 820 * root.s)
    anchors.centerIn: Overlay.overlay
    padding: 0

    property int scalePercent: 125
    property color accentPrimary: "#FCE92B"
    property color accentSecondary: "#40A7FF"
    property int songCount: 0
    property int visualizerCount: 0
    property int reelCount: 0
    property int chopCount: 0
    property int musicVideoCount: 0
    property int sceneCount: 0

    property string initialSourceMode: "Visualizer reel"
    property string initialSequenceMode: "Semi-randomized variety"
    property string initialVisualizerOutputMode: "One shared reel for all selected songs"
    property string initialDistributionMode: "Semi-randomized balanced distribution"
    property bool initialUseAudioDuration: true
    property string initialFallbackDuration: "03:30"
    property bool initialTrimToSongDuration: true
    property bool initialLoopShortVideos: true
    property var initialVideoOffsetSteps: ({})
    property bool initialFadeInFromBlack: false
    property int initialFadeInDurationMs: 350
    property bool initialReplaceExisting: false

    property string sourceMode: "Visualizer reel"
    property string sequenceMode: "Semi-randomized variety"
    property string visualizerOutputMode: "One shared reel for all selected songs"
    property string distributionMode: "Semi-randomized balanced distribution"
    property bool useAudioDuration: true
    property string fallbackDuration: "03:30"
    property bool trimToSongDuration: true
    property bool loopShortVideos: true
    property real videoOffsetSeconds: 0.0
    property real videoOffsetStepSeconds: 1.0 / 30.0
    property real videoOffsetFrameRate: 30.0
    property int videoOffsetSourceCount: 0
    property bool fadeInFromBlack: false
    property int fadeInDurationMs: 350
    property bool replaceExisting: false
    readonly property real s: scalePercent / 100.0

    signal configurationAccepted(string sourceMode, string sequenceMode, string visualizerOutputMode, string distributionMode,
                                 bool useAudioDuration, string fallbackDuration, bool trimToSongDuration,
                                 bool loopShortVideos, real videoOffsetSeconds, bool fadeInFromBlack,
                                 int fadeInDurationMs, bool replaceExisting)

    function pad2(value) { return String(value).padStart(2, "0") }
    function pad3(value) { return String(value).padStart(3, "0") }
    function formatVideoOffset(value) {
        const numeric = Number(value || 0)
        const sign = numeric < -0.0000005 ? "-" : numeric > 0.0000005 ? "+" : ""
        let milliseconds = Math.round(Math.abs(numeric) * 1000)
        const totalSeconds = Math.floor(milliseconds / 1000)
        const ms = milliseconds % 1000
        const seconds = totalSeconds % 60
        const totalMinutes = Math.floor(totalSeconds / 60)
        const minutes = totalMinutes % 60
        const hours = Math.floor(totalMinutes / 60)
        const clock = hours > 0
            ? pad2(hours) + ":" + pad2(minutes) + ":" + pad2(seconds)
            : pad2(totalMinutes) + ":" + pad2(seconds)
        return sign + clock + "." + pad3(ms)
    }
    function adjustVideoOffset(direction) {
        const next = videoOffsetSeconds + Number(direction) * videoOffsetStepSeconds
        videoOffsetSeconds = Math.round(next * 1000000) / 1000000
    }
    function updateVideoOffsetStep() {
        const info = initialVideoOffsetSteps && initialVideoOffsetSteps[sourceMode]
            ? initialVideoOffsetSteps[sourceMode] : null
        const fps = Number(info && info.fps)
        videoOffsetFrameRate = Number.isFinite(fps) && fps >= 1 && fps <= 240 ? fps : 30.0
        videoOffsetStepSeconds = 1.0 / videoOffsetFrameRate
        videoOffsetSourceCount = Number(info && info.sourceCount) || 0
    }

    onOpened: {
        sourceMode = initialSourceMode
        sequenceMode = initialSequenceMode
        visualizerOutputMode = initialVisualizerOutputMode
        distributionMode = initialDistributionMode
        useAudioDuration = initialUseAudioDuration
        fallbackDuration = initialFallbackDuration
        trimToSongDuration = initialTrimToSongDuration
        loopShortVideos = initialLoopShortVideos
        // Timing is deliberately transient: every new export starts at zero.
        videoOffsetSeconds = 0.0
        fadeInFromBlack = initialFadeInFromBlack
        fadeInDurationMs = Math.max(50, Math.min(5000, initialFadeInDurationMs))
        replaceExisting = initialReplaceExisting
        updateVideoOffsetStep()
    }

    onSourceModeChanged: updateVideoOffsetStep()

    background: Rectangle {
        color: "#030303"
        border.width: 2
        border.color: root.accentPrimary
    }

    contentItem: ColumnLayout {
        spacing: 0

        Rectangle {
            Layout.fillWidth: true
            Layout.preferredHeight: 72 * root.s
            color: "#000000"
            border.color: "#292929"
            RowLayout {
                anchors.fill: parent
                anchors.margins: 18 * root.s
                spacing: 12 * root.s
                Rectangle { Layout.preferredWidth: 5 * root.s; Layout.fillHeight: true; color: root.accentPrimary }
                ColumnLayout {
                    Layout.fillWidth: true
                    spacing: 3 * root.s
                    Text { text: "BG VIDEO / SCENE ASSIGNMENT"; color: root.accentPrimary; font.pixelSize: 17 * root.s; font.bold: true; font.letterSpacing: 1.1 }
                    Text { text: root.songCount + " song(s) selected · Configure how the backgrounds should be prepared"; color: "#A0A0A0"; font.pixelSize: 11 * root.s }
                }
            }
        }

        ScrollView {
            Layout.fillWidth: true
            Layout.fillHeight: true
            clip: true
            ScrollBar.vertical.policy: ScrollBar.AsNeeded
            ColumnLayout {
                width: parent.width - 34 * root.s
                x: 17 * root.s
                spacing: 16 * root.s

                ColumnLayout {
                    Layout.fillWidth: true
                    spacing: 8 * root.s
                    Text { text: "01 / CHOOSE BACKGROUND TYPE"; color: root.accentSecondary; font.pixelSize: 12 * root.s; font.bold: true; font.letterSpacing: 0.8 }
                    ButtonGroup { id: sourceGroup }

                    RadioButton {
                        text: "Build visualizer reel(s) from selected clips"
                        checked: root.sourceMode === "Visualizer reel"
                        enabled: root.visualizerCount > 0
                        ButtonGroup.group: sourceGroup
                        onClicked: root.sourceMode = "Visualizer reel"
                        indicator: SignalIndicator { checked: parent.checked; accent: root.accentPrimary; scaleFactor: root.s }
                        contentItem: Text { text: parent.text + "  ·  " + root.visualizerCount + " clip(s)"; color: parent.enabled ? "#EEEEEE" : "#666666"; font.pixelSize: 13 * root.s; leftPadding: 31 * root.s; verticalAlignment: Text.AlignVCenter }
                    }
                    RadioButton {
                        text: "Use selected generated reel(s)"
                        checked: root.sourceMode === "Existing generated reel"
                        enabled: root.reelCount > 0
                        ButtonGroup.group: sourceGroup
                        onClicked: root.sourceMode = "Existing generated reel"
                        indicator: SignalIndicator { checked: parent.checked; accent: root.accentPrimary; scaleFactor: root.s }
                        contentItem: Text { text: parent.text + "  ·  " + root.reelCount + " available"; color: parent.enabled ? "#EEEEEE" : "#666666"; font.pixelSize: 13 * root.s; leftPadding: 31 * root.s; verticalAlignment: Text.AlignVCenter }
                    }
                    Text {
                        visible: root.sourceMode === "Existing generated reel"
                        text: "Video timing below lets you choose where the selected reel begins and what happens when its remaining footage is longer or shorter than the song. The source reel is never modified."
                        color: "#929292"
                        font.pixelSize: 11 * root.s
                        wrapMode: Text.WordWrap
                        Layout.fillWidth: true
                        Layout.leftMargin: 31 * root.s
                    }
                    RadioButton {
                        text: "Use selected chopped clip(s)"
                        checked: root.sourceMode === "Chopped clip"
                        enabled: root.chopCount > 0
                        ButtonGroup.group: sourceGroup
                        onClicked: root.sourceMode = "Chopped clip"
                        indicator: SignalIndicator { checked: parent.checked; accent: root.accentPrimary; scaleFactor: root.s }
                        contentItem: Text { text: parent.text + "  ·  " + root.chopCount + " selected"; color: parent.enabled ? "#EEEEEE" : "#666666"; font.pixelSize: 13 * root.s; leftPadding: 31 * root.s; verticalAlignment: Text.AlignVCenter }
                    }
                    RadioButton {
                        text: "Use full music video(s)"
                        checked: root.sourceMode === "Full music video"
                        enabled: root.musicVideoCount > 0
                        ButtonGroup.group: sourceGroup
                        onClicked: root.sourceMode = "Full music video"
                        indicator: SignalIndicator { checked: parent.checked; accent: root.accentPrimary; scaleFactor: root.s }
                        contentItem: Text { text: parent.text + "  ·  " + root.musicVideoCount + " selected"; color: parent.enabled ? "#EEEEEE" : "#666666"; font.pixelSize: 13 * root.s; leftPadding: 31 * root.s; verticalAlignment: Text.AlignVCenter }
                    }
                    RadioButton {
                        text: "Apply a scene preset"
                        checked: root.sourceMode === "Scene preset"
                        enabled: root.sceneCount > 0
                        ButtonGroup.group: sourceGroup
                        onClicked: root.sourceMode = "Scene preset"
                        indicator: SignalIndicator { checked: parent.checked; accent: root.accentPrimary; scaleFactor: root.s }
                        contentItem: Text { text: parent.text + "  ·  " + root.sceneCount + " selected"; color: parent.enabled ? "#EEEEEE" : "#666666"; font.pixelSize: 13 * root.s; leftPadding: 31 * root.s; verticalAlignment: Text.AlignVCenter }
                    }
                }

                Rectangle { Layout.fillWidth: true; height: 1; color: "#292929" }

                ColumnLayout {
                    visible: root.sourceMode === "Visualizer reel"
                    Layout.fillWidth: true
                    spacing: 9 * root.s
                    Text { text: "02 / REEL OUTPUT STRATEGY"; color: root.accentSecondary; font.pixelSize: 12 * root.s; font.bold: true; font.letterSpacing: 0.8 }
                    ButtonGroup { id: visualizerOutputGroup }
                    RadioButton {
                        text: "ONE SHARED REEL FOR ALL SELECTED SONGS  /  STORAGE SAVER"
                        checked: root.visualizerOutputMode === "One shared reel for all selected songs"
                        ButtonGroup.group: visualizerOutputGroup
                        onClicked: root.visualizerOutputMode = "One shared reel for all selected songs"
                        indicator: SignalIndicator { checked: parent.checked; accent: root.accentPrimary; scaleFactor: root.s }
                        contentItem: Text { text: parent.text; color: "#EEEEEE"; font.pixelSize: 12 * root.s; leftPadding: 31 * root.s; verticalAlignment: Text.AlignVCenter; wrapMode: Text.WordWrap }
                    }
                    Text {
                        text: root.useAudioDuration
                            ? "Creates exactly 1 new MP4 for this assignment group. Its duration matches the longest selected song's TJA-referenced audio file, and every selected song references that same file. No per-song duplicates are rendered. YataiDON unloads the video when the game screen closes; for shorter songs it may continue into the results transition."
                            : "Creates exactly 1 new MP4 for this assignment group using the configured fixed fallback length. Every selected song references that same file. No per-song reel duplicates are rendered."
                        color: "#929292"; font.pixelSize: 11 * root.s; wrapMode: Text.WordWrap; Layout.leftMargin: 31 * root.s; Layout.fillWidth: true
                        visible: root.visualizerOutputMode === "One shared reel for all selected songs"
                    }
                    RadioButton {
                        text: "ONE SEPARATE REEL PER SONG"
                        checked: root.visualizerOutputMode === "One separate reel per song"
                        ButtonGroup.group: visualizerOutputGroup
                        onClicked: root.visualizerOutputMode = "One separate reel per song"
                        indicator: SignalIndicator { checked: parent.checked; accent: root.accentPrimary; scaleFactor: root.s }
                        contentItem: Text { text: parent.text; color: "#EEEEEE"; font.pixelSize: 12 * root.s; leftPadding: 31 * root.s; verticalAlignment: Text.AlignVCenter; wrapMode: Text.WordWrap }
                    }
                    Text {
                        text: "Creates " + root.songCount + " MP4 file(s): one unique reel per song. "
                            + (root.useAudioDuration ? "Each reel uses that song's own audio duration." : "Each reel uses the configured fixed fallback length.")
                            + " Use this when you intentionally want different video sequences for individual songs."
                        color: "#929292"; font.pixelSize: 11 * root.s; wrapMode: Text.WordWrap; Layout.leftMargin: 31 * root.s; Layout.fillWidth: true
                        visible: root.visualizerOutputMode === "One separate reel per song"
                    }
                    Rectangle { Layout.fillWidth: true; height: 1; color: "#292929"; Layout.topMargin: 4 * root.s; Layout.bottomMargin: 2 * root.s }
                    Text { text: "03 / CLIP ARRANGEMENT"; color: root.accentSecondary; font.pixelSize: 12 * root.s; font.bold: true; font.letterSpacing: 0.8 }
                    ButtonGroup { id: sequenceGroup }
                    RadioButton {
                        text: "Semi-randomized variety  /  RECOMMENDED"
                        checked: root.sequenceMode === "Semi-randomized variety"
                        ButtonGroup.group: sequenceGroup
                        onClicked: root.sequenceMode = "Semi-randomized variety"
                        indicator: SignalIndicator { checked: parent.checked; accent: root.accentPrimary; scaleFactor: root.s }
                        contentItem: Text { text: parent.text; color: "#EEEEEE"; font.pixelSize: 13 * root.s; leftPadding: 31 * root.s; verticalAlignment: Text.AlignVCenter; wrapMode: Text.WordWrap }
                    }
                    Text {
                        text: root.visualizerOutputMode === "One shared reel for all selected songs"
                            ? "The clip sequence is arranged once for the shared reel. Clips are used until the longest-song target is filled; if the selected footage is shorter, the sequence repeats. Later clips may be skipped when the target is reached first."
                            : "Each song gets its own clip sequence and target length. Footage repeats when it is too short; later clips may be skipped when that song's target is reached first."
                        color: "#929292"; font.pixelSize: 11 * root.s; wrapMode: Text.WordWrap; Layout.leftMargin: 31 * root.s; Layout.fillWidth: true
                    }
                    RadioButton {
                        text: "Use selection order"
                        checked: root.sequenceMode === "Selection order"
                        ButtonGroup.group: sequenceGroup
                        onClicked: root.sequenceMode = "Selection order"
                        indicator: SignalIndicator { checked: parent.checked; accent: root.accentPrimary; scaleFactor: root.s }
                        contentItem: Text { text: parent.text; color: "#EEEEEE"; font.pixelSize: 13 * root.s; leftPadding: 31 * root.s; verticalAlignment: Text.AlignVCenter }
                    }
                    CheckBox {
                        text: root.visualizerOutputMode === "One shared reel for all selected songs"
                            ? "Use the longest selected song's audio duration as the target length"
                            : "Use each song's audio duration as the target length"
                        checked: root.useAudioDuration
                        onToggled: root.useAudioDuration = checked
                        indicator: SignalIndicator { checked: parent.checked; accent: root.accentSecondary; scaleFactor: root.s }
                        contentItem: Text { text: parent.text; color: "#DDDDDD"; font.pixelSize: 12 * root.s; leftPadding: 31 * root.s; verticalAlignment: Text.AlignVCenter; wrapMode: Text.WordWrap }
                    }
                    RowLayout {
                        Layout.fillWidth: true
                        visible: root.sourceMode === "Visualizer reel" && !root.useAudioDuration
                        Text { text: "Fallback length"; color: "#B5B5B5"; font.pixelSize: 12 * root.s }
                        TextField {
                            Layout.preferredWidth: 125 * root.s
                            text: root.fallbackDuration
                            placeholderText: "MM:SS"
                            onTextEdited: root.fallbackDuration = text
                            color: "#FFFFFF"
                            font.pixelSize: 13 * root.s
                            background: Rectangle { color: "#050505"; border.color: root.accentSecondary; border.width: 1 }
                        }
                        Text { text: "MM:SS or HH:MM:SS"; color: "#777777"; font.pixelSize: 10 * root.s }
                    }
                }

                ColumnLayout {
                    visible: root.sourceMode === "Existing generated reel" || root.sourceMode === "Chopped clip" || root.sourceMode === "Full music video" || root.sourceMode === "Scene preset"
                    Layout.fillWidth: true
                    spacing: 9 * root.s
                    Text { text: "02 / DISTRIBUTION ACROSS SONGS"; color: root.accentSecondary; font.pixelSize: 12 * root.s; font.bold: true; font.letterSpacing: 0.8 }
                    ButtonGroup { id: distributionGroup }
                    RadioButton {
                        text: "Semi-randomized balanced distribution  /  RECOMMENDED"
                        checked: root.distributionMode === "Semi-randomized balanced distribution"
                        ButtonGroup.group: distributionGroup
                        onClicked: root.distributionMode = "Semi-randomized balanced distribution"
                        indicator: SignalIndicator { checked: parent.checked; accent: root.accentPrimary; scaleFactor: root.s }
                        contentItem: Text { text: parent.text; color: "#EEEEEE"; font.pixelSize: 13 * root.s; leftPadding: 31 * root.s; verticalAlignment: Text.AlignVCenter; wrapMode: Text.WordWrap }
                    }
                    Text { text: "Spreads the selected backgrounds across the selected songs, avoiding a simple one-by-one pattern."; color: "#929292"; font.pixelSize: 11 * root.s; Layout.leftMargin: 31 * root.s; Layout.fillWidth: true; wrapMode: Text.WordWrap }
                    RadioButton {
                        text: "Cycle selected backgrounds in order"
                        checked: root.distributionMode === "Cycle selected backgrounds in order"
                        ButtonGroup.group: distributionGroup
                        onClicked: root.distributionMode = "Cycle selected backgrounds in order"
                        indicator: SignalIndicator { checked: parent.checked; accent: root.accentPrimary; scaleFactor: root.s }
                        contentItem: Text { text: parent.text; color: "#EEEEEE"; font.pixelSize: 13 * root.s; leftPadding: 31 * root.s; verticalAlignment: Text.AlignVCenter; wrapMode: Text.WordWrap }
                    }
                    RadioButton {
                        text: "Use the same selected background for every song"
                        checked: root.distributionMode === "Same background for every song"
                        enabled: (root.sourceMode === "Existing generated reel" ? root.reelCount : root.sourceMode === "Chopped clip" ? root.chopCount : root.sourceMode === "Full music video" ? root.musicVideoCount : root.sceneCount) === 1
                        ButtonGroup.group: distributionGroup
                        onClicked: root.distributionMode = "Same background for every song"
                        indicator: SignalIndicator { checked: parent.checked; accent: root.accentPrimary; scaleFactor: root.s }
                        contentItem: Text { text: parent.text; color: parent.enabled ? "#EEEEEE" : "#666666"; font.pixelSize: 13 * root.s; leftPadding: 31 * root.s; verticalAlignment: Text.AlignVCenter; wrapMode: Text.WordWrap }
                    }
                }

                ColumnLayout {
                    visible: root.sourceMode === "Existing generated reel" || root.sourceMode === "Chopped clip" || root.sourceMode === "Full music video"
                    Layout.fillWidth: true
                    spacing: 9 * root.s
                    Text { text: "03 / VIDEO TIMING"; color: root.accentSecondary; font.pixelSize: 12 * root.s; font.bold: true; font.letterSpacing: 0.8 }
                    ColumnLayout {
                        Layout.fillWidth: true
                        spacing: 5 * root.s
                        Text { text: "VIDEO OFFSET"; color: "#D8D8D8"; font.pixelSize: 11 * root.s; font.bold: true; font.letterSpacing: 0.6 }
                        RowLayout {
                            Layout.fillWidth: true
                            spacing: 6 * root.s
                            Rectangle {
                                Layout.fillWidth: true
                                Layout.preferredWidth: 220 * root.s
                                Layout.maximumWidth: 240 * root.s
                                Layout.preferredHeight: 47 * root.s
                                color: "#050505"
                                border.color: root.accentSecondary
                                border.width: 1
                                Text {
                                    anchors.centerIn: parent
                                    text: root.formatVideoOffset(root.videoOffsetSeconds)
                                    color: root.videoOffsetSeconds < -0.0000005 ? "#55C98B" : "#FFFFFF"
                                    font.pixelSize: 21 * root.s
                                    font.family: "Consolas"
                                    font.bold: true
                                }
                            }
                            ColumnLayout {
                                spacing: 3 * root.s
                                Button {
                                    text: "▲"
                                    Layout.preferredWidth: 42 * root.s
                                    Layout.preferredHeight: 22 * root.s
                                    autoRepeat: true
                                    autoRepeatDelay: 700
                                    autoRepeatInterval: 67
                                    onClicked: root.adjustVideoOffset(1)
                                    ToolTip.visible: hovered
                                    ToolTip.text: "Advance video by one source frame"
                                    background: Rectangle { color: parent.down ? "#252525" : "#080808"; border.color: root.accentSecondary; border.width: 1 }
                                    contentItem: Text { text: parent.text; color: "#EEEEEE"; font.pixelSize: 11 * root.s; horizontalAlignment: Text.AlignHCenter; verticalAlignment: Text.AlignVCenter }
                                }
                                Button {
                                    text: "▼"
                                    Layout.preferredWidth: 42 * root.s
                                    Layout.preferredHeight: 22 * root.s
                                    autoRepeat: true
                                    autoRepeatDelay: 700
                                    autoRepeatInterval: 67
                                    onClicked: root.adjustVideoOffset(-1)
                                    ToolTip.visible: hovered
                                    ToolTip.text: "Delay video by one source frame"
                                    background: Rectangle { color: parent.down ? "#252525" : "#080808"; border.color: root.accentSecondary; border.width: 1 }
                                    contentItem: Text { text: parent.text; color: "#EEEEEE"; font.pixelSize: 11 * root.s; horizontalAlignment: Text.AlignHCenter; verticalAlignment: Text.AlignVCenter }
                                }
                            }
                            Button {
                                text: "↻"
                                Layout.preferredWidth: 42 * root.s
                                Layout.preferredHeight: 47 * root.s
                                onClicked: root.videoOffsetSeconds = 0.0
                                ToolTip.visible: hovered
                                ToolTip.text: "Reset video offset to zero"
                                background: Rectangle { color: parent.down ? "#202020" : "#080808"; border.color: root.accentPrimary; border.width: 1 }
                                contentItem: Text { text: parent.text; color: root.accentPrimary; font.pixelSize: 24 * root.s; horizontalAlignment: Text.AlignHCenter; verticalAlignment: Text.AlignVCenter }
                            }
                        }
                        Text {
                            text: "Step: 1 frame · " + root.videoOffsetFrameRate.toFixed(3) + " FPS · "
                                + (root.videoOffsetStepSeconds * 1000).toFixed(2) + " ms"
                                + (root.videoOffsetSourceCount > 1 ? " · slowest selected source" : "")
                            color: "#777777"
                            font.pixelSize: 10 * root.s
                            Layout.fillWidth: true
                        }
                        Text {
                            text: "Positive skips the beginning of the source. Negative holds the first frame before playback. The offset resets to zero for each new export."
                            color: "#929292"
                            font.pixelSize: 10 * root.s
                            wrapMode: Text.WordWrap
                            Layout.fillWidth: true
                        }
                    }
                    CheckBox {
                        text: "Fade in from black during negative offset"
                        checked: root.fadeInFromBlack
                        enabled: root.videoOffsetSeconds < -0.0000005
                        onToggled: root.fadeInFromBlack = checked
                        indicator: SignalIndicator { checked: parent.checked; accent: root.accentSecondary; scaleFactor: root.s }
                        contentItem: Text { text: parent.text; color: parent.enabled ? "#DDDDDD" : "#777777"; font.pixelSize: 12 * root.s; leftPadding: 31 * root.s; verticalAlignment: Text.AlignVCenter; wrapMode: Text.WordWrap }
                    }
                    RowLayout {
                        visible: root.fadeInFromBlack && root.videoOffsetSeconds < -0.0000005
                        Layout.fillWidth: true
                        Layout.leftMargin: 31 * root.s
                        Text { text: "Fade duration"; color: "#B5B5B5"; font.pixelSize: 11 * root.s }
                        SpinBox {
                            id: fadeDurationSpin
                            from: 50
                            to: 5000
                            stepSize: 50
                            value: root.fadeInDurationMs
                            editable: true
                            onValueModified: root.fadeInDurationMs = value
                            Layout.preferredWidth: 112 * root.s
                            font.pixelSize: 11 * root.s
                        }
                        Text { text: "milliseconds"; color: "#777777"; font.pixelSize: 10 * root.s }
                    }
                    CheckBox {
                        text: "Trim longer footage to the song duration"
                        checked: root.trimToSongDuration
                        onToggled: root.trimToSongDuration = checked
                        indicator: SignalIndicator { checked: parent.checked; accent: root.accentSecondary; scaleFactor: root.s }
                        contentItem: Text { text: parent.text; color: "#DDDDDD"; font.pixelSize: 12 * root.s; leftPadding: 31 * root.s; verticalAlignment: Text.AlignVCenter; wrapMode: Text.WordWrap }
                    }
                    CheckBox {
                        text: "Loop the remaining footage if it is shorter than the song"
                        checked: root.loopShortVideos
                        onToggled: root.loopShortVideos = checked
                        indicator: SignalIndicator { checked: parent.checked; accent: root.accentSecondary; scaleFactor: root.s }
                        contentItem: Text { text: parent.text; color: "#DDDDDD"; font.pixelSize: 12 * root.s; leftPadding: 31 * root.s; verticalAlignment: Text.AlignVCenter; wrapMode: Text.WordWrap }
                    }
                    CheckBox {
                        text: "Use each song's audio duration for trim / loop decisions"
                        checked: root.useAudioDuration
                        onToggled: root.useAudioDuration = checked
                        indicator: SignalIndicator { checked: parent.checked; accent: root.accentSecondary; scaleFactor: root.s }
                        contentItem: Text { text: parent.text; color: "#DDDDDD"; font.pixelSize: 12 * root.s; leftPadding: 31 * root.s; verticalAlignment: Text.AlignVCenter; wrapMode: Text.WordWrap }
                    }
                    RowLayout {
                        Layout.fillWidth: true
                        visible: !root.useAudioDuration && (root.trimToSongDuration || root.loopShortVideos)
                        Text { text: "Fallback length"; color: "#B5B5B5"; font.pixelSize: 12 * root.s }
                        TextField {
                            Layout.preferredWidth: 125 * root.s
                            text: root.fallbackDuration
                            placeholderText: "MM:SS"
                            onTextEdited: root.fallbackDuration = text
                            color: "#FFFFFF"
                            font.pixelSize: 13 * root.s
                            background: Rectangle { color: "#050505"; border.color: root.accentSecondary; border.width: 1 }
                        }
                        Text { text: "MM:SS or HH:MM:SS"; color: "#777777"; font.pixelSize: 10 * root.s }
                    }
                    Text {
                        text: "The assignment gets its own prepared copy when an offset, fade, trim, or loop is needed. Your library master is always left untouched."
                        color: "#929292"; font.pixelSize: 11 * root.s; wrapMode: Text.WordWrap; Layout.fillWidth: true
                    }
                }

                Rectangle { Layout.fillWidth: true; height: 1; color: "#292929" }
                ColumnLayout {
                    Layout.fillWidth: true
                    spacing: 4 * root.s
                    Text { text: "OUTPUT / SAFETY"; color: root.accentSecondary; font.pixelSize: 11 * root.s; font.bold: true; font.letterSpacing: 0.8 }
                    CheckBox {
                        text: "Replace existing SCENEPRESET / BGMOVIE assignments"
                        checked: root.replaceExisting
                        onToggled: root.replaceExisting = checked
                        indicator: SignalIndicator { checked: parent.checked; accent: root.accentPrimary; scaleFactor: root.s }
                        contentItem: Text { text: parent.text; color: "#EEEEEE"; font.pixelSize: 12 * root.s; leftPadding: 31 * root.s; verticalAlignment: Text.AlignVCenter; wrapMode: Text.WordWrap }
                    }
                    Text {
                        text: root.replaceExisting
                            ? "Replacement is enabled. Existing scene/video headers will be replaced after the final review."
                            : "Replacement is off by default. Existing background assignments are preserved on every TJA."
                        color: root.replaceExisting ? root.accentPrimary : "#929292"
                        font.pixelSize: 11 * root.s
                        wrapMode: Text.WordWrap
                        Layout.fillWidth: true
                        Layout.leftMargin: 31 * root.s
                    }
                    Text {
                        text: root.sourceMode === "Visualizer reel"
                            ? (root.visualizerOutputMode === "One shared reel for all selected songs"
                                ? "Visualizer output: exactly 1 silent MP4 shared by all selected songs · H.264 · 640×360 · 30 FPS. " + (root.useAudioDuration ? "Target: longest selected audio file." : "Target: fixed fallback length " + root.fallbackDuration + ".") + " Source clips remain untouched."
                                : "Visualizer output: 1 silent MP4 per selected song · H.264 · 640×360 · 30 FPS. " + (root.useAudioDuration ? "Target: each song's audio file." : "Target: fixed fallback length " + root.fallbackDuration + ".") + " Source clips remain untouched.")
                            : root.sourceMode === "Full music video"
                                ? "Full music videos can be frame-offset, delayed with an optional frozen-frame fade-in, trimmed, or looped. No audio is extracted."
                                : root.sourceMode === "Scene preset"
                                    ? "Scene presets write a SCENEPRESET code instead of a BGMOVIE video path."
                                    : root.sourceMode === "Chopped clip"
                                        ? "Chopped clips can be frame-offset, trimmed, or looped to fit a song. The original chop remains untouched."
                                        : "Generated reels can be frame-offset, delayed with an optional frozen-frame fade-in, trimmed, or looped. The original reel remains reusable."
                        color: "#929292"; font.pixelSize: 11 * root.s; wrapMode: Text.WordWrap; Layout.fillWidth: true
                    }
                    Text { text: "BUILD & REVIEW starts media preparation and creates a chart-by-chart assignment review. TJA files remain unchanged until you approve the final Apply step."; color: root.accentPrimary; font.pixelSize: 11 * root.s; wrapMode: Text.WordWrap; Layout.fillWidth: true }
                }
            }
        }

        Rectangle { Layout.fillWidth: true; height: 1; color: "#303030" }
        RowLayout {
            Layout.fillWidth: true
            Layout.preferredHeight: 62 * root.s
            Layout.leftMargin: 18 * root.s
            Layout.rightMargin: 18 * root.s
            spacing: 10 * root.s
            Text { text: root.songCount + " song(s)  /  " + (root.sourceMode === "Visualizer reel" ? root.visualizerCount + " clips" : root.sourceMode === "Existing generated reel" ? root.reelCount + " reels" : root.sourceMode === "Chopped clip" ? root.chopCount + " chopped clips" : root.sourceMode === "Full music video" ? root.musicVideoCount + " music videos" : root.sceneCount + " scenes"); color: "#898989"; font.pixelSize: 11 * root.s; Layout.fillWidth: true; elide: Text.ElideRight }
            Button {
                text: "CANCEL"
                onClicked: root.reject()
                background: Rectangle { color: "#000000"; border.color: "#444444" }
                contentItem: Text { text: parent.text; color: "#CCCCCC"; font.pixelSize: 12 * root.s; font.bold: true; horizontalAlignment: Text.AlignHCenter; verticalAlignment: Text.AlignVCenter }
            }
            Button {
                text: "REVIEW SELECTIONS  →"
                enabled: root.songCount > 0 && ((root.sourceMode === "Visualizer reel" && root.visualizerCount > 0)
                    || (root.sourceMode === "Existing generated reel" && root.reelCount > 0)
                    || (root.sourceMode === "Chopped clip" && root.chopCount > 0)
                    || (root.sourceMode === "Full music video" && root.musicVideoCount > 0)
                    || (root.sourceMode === "Scene preset" && root.sceneCount > 0))
                onClicked: {
                    root.configurationAccepted(root.sourceMode, root.sequenceMode, root.visualizerOutputMode, root.distributionMode,
                                               root.useAudioDuration, root.fallbackDuration, root.trimToSongDuration,
                                               root.loopShortVideos, root.videoOffsetSeconds, root.fadeInFromBlack,
                                               root.fadeInDurationMs, root.replaceExisting)
                }
                background: Rectangle { color: parent.enabled ? root.accentPrimary : "#333333"; border.color: parent.enabled ? root.accentPrimary : "#444444" }
                contentItem: Text { text: parent.text; color: parent.enabled ? "#000000" : "#888888"; font.pixelSize: 12 * root.s; font.bold: true; horizontalAlignment: Text.AlignHCenter; verticalAlignment: Text.AlignVCenter }
            }
        }
    }
}

