import QtQuick
import QtQuick.Controls
import QtQuick.Layouts

Dialog {
    id: root
    modal: true
    title: "Configure BG Video / Scene Assignment"
    width: Math.min(760 * root.s, Overlay.overlay ? Overlay.overlay.width - 48 * root.s : 760 * root.s)
    height: Math.min(760 * root.s, Overlay.overlay ? Overlay.overlay.height - 48 * root.s : 760 * root.s)
    anchors.centerIn: Overlay.overlay
    padding: 0

    property int scalePercent: 125
    property color accentPrimary: "#FCE92B"
    property color accentSecondary: "#40A7FF"
    property int songCount: 0
    property int visualizerCount: 0
    property int reelCount: 0
    property int musicVideoCount: 0
    property int sceneCount: 0

    property string initialSourceMode: "Visualizer reel"
    property string initialSequenceMode: "Semi-randomized variety"
    property string initialDistributionMode: "Semi-randomized balanced distribution"
    property bool initialUseAudioDuration: true
    property string initialFallbackDuration: "03:30"
    property bool initialTrimMusicVideo: false
    property bool initialReplaceExisting: false

    property string sourceMode: "Visualizer reel"
    property string sequenceMode: "Semi-randomized variety"
    property string distributionMode: "Semi-randomized balanced distribution"
    property bool useAudioDuration: true
    property string fallbackDuration: "03:30"
    property bool trimMusicVideo: false
    property bool replaceExisting: false
    readonly property real s: scalePercent / 100.0

    signal configurationAccepted(string sourceMode, string sequenceMode, string distributionMode,
                                 bool useAudioDuration, string fallbackDuration, bool trimMusicVideo,
                                 bool replaceExisting)

    onOpened: {
        sourceMode = initialSourceMode
        sequenceMode = initialSequenceMode
        distributionMode = initialDistributionMode
        useAudioDuration = initialUseAudioDuration
        fallbackDuration = initialFallbackDuration
        trimMusicVideo = initialTrimMusicVideo
        replaceExisting = initialReplaceExisting
    }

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
                        text: "Build song-length visualizer reels"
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
                        text: "If a selected reel is shorter than a song, Studio automatically creates a separate song-length looped copy. The original reel is never modified."
                        color: "#929292"
                        font.pixelSize: 11 * root.s
                        wrapMode: Text.WordWrap
                        Layout.fillWidth: true
                        Layout.leftMargin: 31 * root.s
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
                    Text { text: "02 / CLIP ARRANGEMENT"; color: root.accentSecondary; font.pixelSize: 12 * root.s; font.bold: true; font.letterSpacing: 0.8 }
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
                        text: "Each selected song gets its own shuffled clip order. The full selected pool is used before the sequence repeats to fill the song."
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
                        text: "Use each song's audio duration as the target length"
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
                    visible: root.sourceMode === "Existing generated reel" || root.sourceMode === "Full music video" || root.sourceMode === "Scene preset"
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
                        enabled: (root.sourceMode === "Existing generated reel" ? root.reelCount : root.sourceMode === "Full music video" ? root.musicVideoCount : root.sceneCount) === 1
                        ButtonGroup.group: distributionGroup
                        onClicked: root.distributionMode = "Same background for every song"
                        indicator: SignalIndicator { checked: parent.checked; accent: root.accentPrimary; scaleFactor: root.s }
                        contentItem: Text { text: parent.text; color: parent.enabled ? "#EEEEEE" : "#666666"; font.pixelSize: 13 * root.s; leftPadding: 31 * root.s; verticalAlignment: Text.AlignVCenter; wrapMode: Text.WordWrap }
                    }
                    CheckBox {
                        visible: root.sourceMode === "Full music video"
                        text: "Create a song-length copy when the video is longer than the song"
                        checked: root.trimMusicVideo
                        onToggled: root.trimMusicVideo = checked
                        indicator: SignalIndicator { checked: parent.checked; accent: root.accentSecondary; scaleFactor: root.s }
                        contentItem: Text { text: parent.text; color: "#DDDDDD"; font.pixelSize: 12 * root.s; leftPadding: 31 * root.s; verticalAlignment: Text.AlignVCenter; wrapMode: Text.WordWrap }
                    }
                    CheckBox {
                        visible: root.sourceMode === "Full music video" && root.trimMusicVideo
                        text: "Use each song's audio duration for the trimmed copy"
                        checked: root.useAudioDuration
                        onToggled: root.useAudioDuration = checked
                        indicator: SignalIndicator { checked: parent.checked; accent: root.accentSecondary; scaleFactor: root.s }
                        contentItem: Text { text: parent.text; color: "#DDDDDD"; font.pixelSize: 12 * root.s; leftPadding: 31 * root.s; verticalAlignment: Text.AlignVCenter; wrapMode: Text.WordWrap }
                    }
                    RowLayout {
                        Layout.fillWidth: true
                        visible: root.sourceMode === "Full music video" && root.trimMusicVideo && !root.useAudioDuration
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
                            ? "Visualizer output: silent MP4 · H.264 · 640×360 · 30 FPS. Source clips remain untouched."
                            : root.sourceMode === "Full music video"
                                ? "Full music videos are assigned as complete source videos unless song-length trimming is selected. No audio is extracted."
                                : root.sourceMode === "Scene preset"
                                    ? "Scene presets write a SCENEPRESET code instead of a BGMOVIE video path."
                                    : "Existing generated reels are assigned directly without another render."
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
            Text { text: root.songCount + " song(s)  /  " + (root.sourceMode === "Visualizer reel" ? root.visualizerCount + " clips" : root.sourceMode === "Existing generated reel" ? root.reelCount + " reels" : root.sourceMode === "Full music video" ? root.musicVideoCount + " music videos" : root.sceneCount + " scenes"); color: "#898989"; font.pixelSize: 11 * root.s; Layout.fillWidth: true; elide: Text.ElideRight }
            Button {
                text: "CANCEL"
                onClicked: root.reject()
                background: Rectangle { color: "#000000"; border.color: "#444444" }
                contentItem: Text { text: parent.text; color: "#CCCCCC"; font.pixelSize: 12 * root.s; font.bold: true; horizontalAlignment: Text.AlignHCenter; verticalAlignment: Text.AlignVCenter }
            }
            Button {
                text: "BUILD & REVIEW ASSIGNMENTS  →"
                enabled: root.songCount > 0 && ((root.sourceMode === "Visualizer reel" && root.visualizerCount > 0)
                    || (root.sourceMode === "Existing generated reel" && root.reelCount > 0)
                    || (root.sourceMode === "Full music video" && root.musicVideoCount > 0)
                    || (root.sourceMode === "Scene preset" && root.sceneCount > 0))
                onClicked: {
                    root.configurationAccepted(root.sourceMode, root.sequenceMode, root.distributionMode,
                                               root.useAudioDuration, root.fallbackDuration, root.trimMusicVideo,
                                               root.replaceExisting)
                }
                background: Rectangle { color: parent.enabled ? root.accentPrimary : "#333333"; border.color: parent.enabled ? root.accentPrimary : "#444444" }
                contentItem: Text { text: parent.text; color: parent.enabled ? "#000000" : "#888888"; font.pixelSize: 12 * root.s; font.bold: true; horizontalAlignment: Text.AlignHCenter; verticalAlignment: Text.AlignVCenter }
            }
        }
    }
}