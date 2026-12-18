import QtQuick
import QtQuick.Controls
import QtQuick.Layouts
import "../components"

Item {
    id: root
    property var app
    property bool compact: false
    property bool showTabs: true
    property string forcedTab: ""
    property int scalePercent: 100
    property var recentTags: []
    property color accentPrimary: "#FCE92B"
    property color accentSecondary: "#40A7FF"
    readonly property real s: scalePercent / 100.0

    function tabAccent(name) {
        if (name === "Scenes") return root.accentPrimary
        if (name === "Visualizers") return "#40A7FF"
        if (name === "Generated Reels") return "#EF451A"
        if (name === "Chops") return "#8CFF60"
        return "#4F8C37"
    }

    Rectangle {
        anchors.fill: parent
        color: "#000000"
        radius: 0
        border.color: root.compact ? "#000000" : "#292929"
        border.width: root.compact ? 0 : 1
    }

    ColumnLayout {
        anchors.fill: parent
        anchors.margins: root.compact ? 0 : 15 * root.s
        spacing: 11 * root.s

        RowLayout {
            Layout.fillWidth: true
            Text {
                text: root.showTabs ? "02  /  BACKGROUND ASSETS" : (root.forcedTab === "Scenes" ? "SCENE GALLERY" : "VIDEO LIBRARY")
                color: root.accentSecondary
                font.pixelSize: 12 * root.s
                font.bold: true
                font.letterSpacing: 1.1
            }
            Item { Layout.fillWidth: true }
            Button {
                visible: root.showTabs
                text: app.currentAssetTab === "Scenes" ? "SCENE GALLERY" : "SCENE PRESETS"
                onClicked: app.setAssetTab("Scenes")
                background: Rectangle { radius: 0; color: app.currentAssetTab === "Scenes" ? root.accentPrimary : "#000000"; border.width: 1; border.color: root.accentPrimary }
                contentItem: Text { text: parent.text; color: app.currentAssetTab === "Scenes" ? "#000000" : root.accentPrimary; font.pixelSize: 8 * root.s; font.bold: true; horizontalAlignment: Text.AlignHCenter; verticalAlignment: Text.AlignVCenter }
            }
            Button {
                text: app.assetsFavoritesOnly ? "★ FAVORITES" : "☆ FAVORITES"
                onClicked: app.toggleAssetsFavoritesOnly()
                background: Rectangle { radius: 0; color: app.assetsFavoritesOnly ? "#211B00" : "#000000"; border.width: 1; border.color: "#FCE92B" }
                contentItem: Text { text: parent.text; color: "#FCE92B"; font.pixelSize: 8 * root.s; font.bold: true; horizontalAlignment: Text.AlignHCenter; verticalAlignment: Text.AlignVCenter }
            }
            Button {
                visible: app.currentAssetTab === "Scenes"
                text: app.showHiddenScenes ? "HIDE HIDDEN" : "SHOW HIDDEN"
                onClicked: app.toggleShowHiddenScenes()
                background: Rectangle { radius: 0; color: "#000000"; border.width: 1; border.color: root.accentPrimary }
                contentItem: Text { text: parent.text; color: root.accentPrimary; font.pixelSize: 8 * root.s; font.bold: true; horizontalAlignment: Text.AlignHCenter; verticalAlignment: Text.AlignVCenter }
            }
            Text { text: app.filteredAssets.count + " ASSETS"; color: root.accentPrimary; font.pixelSize: 10 * root.s }
            Button {
                visible: root.showTabs && app.currentAssetTab !== "Scenes"
                text: "OPEN FOLDER"
                onClicked: studio.openAssetFolder(app.currentAssetTab)
                background: Rectangle { radius: 0; color: parent.hovered ? "#111111" : "#000000"; border.width: 1; border.color: "#40A7FF" }
                contentItem: Text { text: parent.text; color: "#40A7FF"; font.pixelSize: 8 * root.s; font.bold: true; horizontalAlignment: Text.AlignHCenter; verticalAlignment: Text.AlignVCenter }
                ToolTip.visible: hovered
                ToolTip.text: "Open the root folder for this asset category in Windows Explorer."
            }
            Button {
                text: "↻"
                ToolTip.visible: hovered
                ToolTip.text: "Rescan VideoLibrary"
                onClicked: studio.scanVideos()
                enabled: !studio.batchOperationActive
                background: Rectangle { radius: 0; color: parent.hovered ? "#08131C" : "#000000"; border.color: parent.hovered ? "#40A7FF" : "#234157" }
                contentItem: Text { text: parent.text; color: root.accentSecondary; font.pixelSize: 15 * root.s; horizontalAlignment: Text.AlignHCenter; verticalAlignment: Text.AlignVCenter }
            }
        }

        RowLayout {
            Layout.fillWidth: true
            spacing: 5 * root.s
            visible: root.showTabs
            Repeater {
                model: ["Visualizers", "Generated Reels", "Music Videos", "Chops"]
                delegate: Button {
                    required property string modelData
                    text: modelData
                    onClicked: app.setAssetTab(modelData)
                    background: Rectangle {
                        radius: 0
                        color: app.currentAssetTab === modelData ? root.tabAccent(modelData) : (parent.hovered ? "#151515" : "#000000")
                        border.width: app.currentAssetTab === modelData ? 1 : 0
                        border.color: app.currentAssetTab === modelData ? root.tabAccent(modelData) : "#252525"
                    }
                    contentItem: Text {
                        text: parent.text
                        color: app.currentAssetTab === modelData ? "#000000" : "#B0B0B0"
                        font.pixelSize: 10 * root.s
                        font.bold: app.currentAssetTab === modelData
                        horizontalAlignment: Text.AlignHCenter
                        verticalAlignment: Text.AlignVCenter
                    }
                }
            }
        }

        RowLayout {
            Layout.fillWidth: true
            spacing: 7 * root.s
            TextField {
                id: assetSearch
                Layout.fillWidth: true
                Layout.preferredHeight: 38 * root.s
                text: app.assetSearchText
                placeholderText: "Search backgrounds, tags, mood, style…"
                placeholderTextColor: "#777777"
                color: "#E8E8E8"
                font.pixelSize: 11 * root.s
                leftPadding: 34 * root.s
                rightPadding: 34 * root.s
                background: Rectangle { radius: 0; color: "#000000"; border.width: assetSearch.activeFocus ? 2 : 1; border.color: assetSearch.activeFocus ? "#FCE92B" : "#343434" }
                Text { anchors.left: parent.left; anchors.leftMargin: 12 * root.s; anchors.verticalCenter: parent.verticalCenter; text: "⌕"; color: root.accentSecondary; font.pixelSize: 20 * root.s }
                Button {
                    anchors.right: parent.right
                    anchors.rightMargin: 4 * root.s
                    anchors.verticalCenter: parent.verticalCenter
                    width: 28 * root.s
                    height: 28 * root.s
                    visible: assetSearch.text.length > 0
                    onClicked: { assetSearch.clear(); assetSearch.forceActiveFocus() }
                    background: Rectangle { radius: 0; color: parent.hovered ? "#161616" : "transparent"; border.color: parent.hovered ? root.accentPrimary : "transparent" }
                    contentItem: Text { text: "×"; color: root.accentPrimary; font.pixelSize: 20 * root.s; horizontalAlignment: Text.AlignHCenter; verticalAlignment: Text.AlignVCenter }
                }
                onTextChanged: { app.assetSearchText = text; studio.saveString("filters/assetSearch", text); app.refreshAssetResults() }
            }
            ComboBox {
                id: collectionFilter
                Layout.preferredWidth: 155 * root.s
                Layout.preferredHeight: 38 * root.s
                model: app.collectionOptions
                currentIndex: Math.max(0, find(app.collectionFilter))
                font.pixelSize: 10 * root.s
                palette.text: "#E0E0E0"
                palette.buttonText: "#E0E0E0"
                background: Rectangle { radius: 0; color: "#000000"; border.width: 1; border.color: "#343434" }
                onCurrentTextChanged: { app.collectionFilter = currentText; studio.saveString("filters/collection", currentText); app.refreshAssetResults() }
            }
            ComboBox {
                id: sortFilter
                Layout.preferredWidth: 125 * root.s
                Layout.preferredHeight: 38 * root.s
                model: ["Library Order", "Name", "Last Modified", "Duration", "Size", "Tags"]
                currentIndex: Math.max(0, find(app.assetSort))
                font.pixelSize: 10 * root.s
                palette.text: "#E0E0E0"
                palette.buttonText: "#E0E0E0"
                background: Rectangle { radius: 0; color: "#000000"; border.width: 1; border.color: "#343434" }
                onActivated: { app.assetSort = currentText; studio.saveString("filters/assetSort", currentText); app.refreshAssetResults() }
            }
        }

        RowLayout {
            Layout.fillWidth: true
            Text {
                text: app.currentAssetTab === "Scenes" ? "03  /  SCENE PRESETS" : "03  /  VISUAL ASSETS"
                color: root.tabAccent(app.currentAssetTab)
                font.pixelSize: 9 * root.s
                font.bold: true
                font.letterSpacing: 0.9
            }
            Item { Layout.fillWidth: true }
            Text {
                text: app.currentAssetTab === "Scenes" ? "16:9 SCREENSHOT CARDS · YOUR IMAGES WILL BE ADDED LATER" : "CLICK TO SELECT · DOUBLE-CLICK TO OPEN LOCALLY"
                color: "#777777"
                font.pixelSize: 9 * root.s
                elide: Text.ElideRight
            }
        }

        GridView {
            id: assetGrid
            Layout.fillWidth: true
            Layout.fillHeight: true
            clip: true
            cellWidth: Math.max(210 * root.s, Math.floor(width / Math.max(1, Math.floor(width / (260 * root.s)))))
            cellHeight: 270 * root.s
            model: app.filteredAssets
            boundsBehavior: Flickable.StopAtBounds
            flickDeceleration: 12000
            maximumFlickVelocity: 24000
            ScrollBar.vertical: ScrollBar { policy: ScrollBar.AsNeeded }
            delegate: AssetCard {
                width: assetGrid.cellWidth - 12 * root.s
                height: assetGrid.cellHeight - 10 * root.s
                assetId: model.assetId
                assetName: model.title
                assetType: model.assetType
                collection: model.collection
                duration: model.duration
                tags: model.tags
                thumbnail: model.thumbnail
                sourcePath: model.sourcePath
                sizeText: model.size || ""
                scenePlaceholder: model.assetType === "Scene"
                sceneCode: model.sceneCode || ""
                sceneHidden: model.hidden === true
                sceneHasScreenshot: model.hasScreenshot === true
                favorite: app.isAssetFavorite(model.assetId)
                selected: app.isAssetSelected(model.assetId, model.assetType)
                scalePercent: root.scalePercent
                accentPrimary: root.accentPrimary
                onSelectionToggled: function(id, type, checked) { app.toggleAssetSelection(id, type, checked) }
                onOpenRequested: function(path) { studio.openLocalPath(path) }
                onFavoriteToggled: function(id) { app.toggleAssetFavorite(id) }
                onVisibilityToggleRequested: function(code, hidden) { app.toggleSceneHidden(code, hidden) }
            }
            MouseArea {
                // Match SongBrowserPane: map raw wheel deltas directly to contentY.
                // This preserves high-resolution free-spin encoder movement instead
                // of relying on Flickable's conservative default wheel step.
                anchors.fill: parent
                z: 5
                acceptedButtons: Qt.NoButton
                hoverEnabled: false
                onWheel: function(wheel) {
                    const rawDelta = wheel.pixelDelta.y !== 0 ? wheel.pixelDelta.y : wheel.angleDelta.y
                    if (rawDelta === 0) return
                    const gain = wheel.pixelDelta.y !== 0 ? 1.0 : 0.5
                    const maxContentY = Math.max(0, assetGrid.contentHeight - assetGrid.height)
                    assetGrid.contentY = Math.max(0, Math.min(maxContentY, assetGrid.contentY - rawDelta * gain))
                    wheel.accepted = true
                }
            }
            Text {
                anchors.centerIn: parent
                visible: app.filteredAssets.count === 0
                text: studio.videosConfigured ? "No assets match these filters." : "Choose your VideoLibrary folder in Settings to load assets."
                color: "#858585"
                font.pixelSize: 12 * root.s
            }
        }

        // Recent tags live beside the selection controls, not above the gallery.
        // Clicking one adds it to the current search; the field remains editable.
        Flickable {
            Layout.fillWidth: true
            Layout.preferredHeight: root.recentTags.length > 0 ? 25 * root.s : 0
            contentWidth: recentAssetTagRow.implicitWidth
            clip: true
            interactive: true
            visible: root.recentTags.length > 0
            Row {
                id: recentAssetTagRow
                spacing: 5 * root.s
                Repeater {
                    model: root.recentTags.slice(0, 10)
                    delegate: Button {
                        required property string modelData
                        text: modelData
                        height: 23 * root.s
                        onClicked: {
                            assetSearch.text = app.addTagToSearch(assetSearch.text, modelData)
                            assetSearch.forceActiveFocus()
                        }
                        background: Rectangle { radius: 0; color: "#050505"; border.width: 1; border.color: root.accentSecondary }
                        contentItem: Text { text: parent.text; color: root.accentSecondary; font.pixelSize: 8.5 * root.s; leftPadding: 5 * root.s; rightPadding: 5 * root.s; horizontalAlignment: Text.AlignHCenter; verticalAlignment: Text.AlignVCenter }
                    }
                }
            }
        }

        Rectangle { Layout.fillWidth: true; Layout.preferredHeight: 1; color: "#252525" }

        RowLayout {
            Layout.fillWidth: true
            Layout.preferredHeight: 36 * root.s
            spacing: 5 * root.s
            Text {
                text: app.selectedIdsForType(app.currentAssetType()).length + " " + app.currentAssetType().toLowerCase() + " asset(s) selected"
                color: "#E0E0E0"
                font.pixelSize: 12.5 * root.s
                font.bold: true
            }
            Item { Layout.fillWidth: true }
            Button {
                text: "Edit metadata"
                enabled: app.selectedIdsForType(app.currentAssetType()).length > 0 && app.currentAssetTab !== "Scenes" && !studio.batchOperationActive
                onClicked: app.openAssetMetadataEditor()
                padding: 2 * root.s
                leftPadding: 8 * root.s
                rightPadding: 8 * root.s
                Layout.preferredHeight: 31 * root.s
                background: Rectangle { radius: 0; color: "#000000"; border.width: 1; border.color: parent.enabled ? "#4F8C37" : "#303030" }
                contentItem: Text { text: parent.text; color: parent.enabled ? "#4F8C37" : "#777777"; font.pixelSize: 11 * root.s; font.bold: true; horizontalAlignment: Text.AlignHCenter; verticalAlignment: Text.AlignVCenter }
            }
            Button {
                text: "Select visible"
                onClicked: app.selectVisibleAssets()
                padding: 2 * root.s
                leftPadding: 8 * root.s
                rightPadding: 8 * root.s
                Layout.preferredHeight: 31 * root.s
                background: Rectangle { radius: 0; color: parent.down ? "#080808" : "#000000"; border.width: 1; border.color: "#40A7FF" }
                contentItem: Text { text: parent.text; color: "#40A7FF"; font.pixelSize: 11 * root.s; font.bold: true; horizontalAlignment: Text.AlignHCenter; verticalAlignment: Text.AlignVCenter }
            }
            Button {
                text: "Clear selection"
                onClicked: app.clearCurrentAssetSelection()
                padding: 2 * root.s
                leftPadding: 8 * root.s
                rightPadding: 8 * root.s
                Layout.preferredHeight: 31 * root.s
                background: Rectangle { radius: 0; color: "#000000"; border.width: 1; border.color: "#EF451A" }
                contentItem: Text { text: parent.text; color: "#EF451A"; font.pixelSize: 11 * root.s; font.bold: true; horizontalAlignment: Text.AlignHCenter; verticalAlignment: Text.AlignVCenter }
            }
        }
    }
}
