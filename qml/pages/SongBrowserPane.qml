import QtQuick
import QtQuick.Controls
import QtQuick.Layouts
import "../components"

Item {
    id: root
    property var app
    property bool compact: false
    property var recentTags: []
    property int scalePercent: 100
    property color accentPrimary: "#FCE92B"
    property color accentSecondary: "#40A7FF"
    readonly property real s: scalePercent / 100.0

    function captureScrollAnchor() {
        if (songList.count <= 0) return null
        let index = songList.indexAt(4, songList.contentY + 5)
        if (index < 0) index = Math.min(songList.currentIndex >= 0 ? songList.currentIndex : 0, songList.count - 1)
        const row = app.filteredSongs.get(index)
        const delegate = songList.itemAtIndex(index)
        return { songId: row ? row.songId : "", index: index, offset: delegate ? songList.contentY - delegate.y : 0 }
    }

    function restoreScrollAnchor(anchor) {
        if (!anchor || songList.count <= 0) return
        let index = -1
        if (anchor.songId) {
            for (let i = 0; i < songList.count; ++i) {
                if (app.filteredSongs.get(i).songId === anchor.songId) { index = i; break }
            }
        }
        if (index < 0) index = Math.max(0, Math.min(Number(anchor.index || 0), songList.count - 1))
        songList.positionViewAtIndex(index, ListView.Beginning)
        Qt.callLater(function() {
            const delegate = songList.itemAtIndex(index)
            if (!delegate) return
            const maxY = Math.max(0, songList.contentHeight - songList.height)
            songList.contentY = Math.max(0, Math.min(maxY, delegate.y + Number(anchor.offset || 0)))
        })
    }

    function resetScrollToTop() {
        songList.returnToBounds()
        songList.contentY = 0
        songList.positionViewAtBeginning()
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
                text: "01  /  SONG TARGETS"
                color: root.accentPrimary
                font.pixelSize: 12 * root.s
                font.bold: true
                font.letterSpacing: 1.1
            }
            Item { Layout.fillWidth: true }
            Button {
                text: app.songsFavoritesOnly ? "★ FAVORITES" : "☆ FAVORITES"
                onClicked: app.toggleSongsFavoritesOnly()
                background: Rectangle { radius: 0; color: app.songsFavoritesOnly ? "#211B00" : "#000000"; border.width: 1; border.color: "#FCE92B" }
                contentItem: Text { text: parent.text; color: "#FCE92B"; font.pixelSize: 8.5 * root.s; font.bold: true; horizontalAlignment: Text.AlignHCenter; verticalAlignment: Text.AlignVCenter }
            }
            Text { text: app.filteredSongs.count + " shown"; color: root.accentSecondary; font.pixelSize: 10 * root.s }
            Button {
                text: "↻"
                ToolTip.visible: hovered
                ToolTip.text: "Rescan Songs"
                onClicked: studio.scanSongs()
                background: Rectangle { radius: 0; color: parent.hovered ? "#191600" : "#050505"; border.color: parent.hovered ? root.accentPrimary : "#4A4A22" }
                contentItem: Text { text: parent.text; color: root.accentPrimary; font.pixelSize: 15 * root.s; horizontalAlignment: Text.AlignHCenter; verticalAlignment: Text.AlignVCenter }
            }
        }

        TextField {
            id: searchField
            Layout.fillWidth: true
            Layout.preferredHeight: 42 * root.s
            text: app.songSearchText
            placeholderText: "Search title, artist, genre or tags… (3+ characters)"
            placeholderTextColor: "#777777"
            color: "#F0F0F0"
            font.pixelSize: 12 * root.s
            leftPadding: 35 * root.s
            rightPadding: 38 * root.s
            background: Rectangle {
                radius: 0
                color: "#000000"
                border.width: searchField.activeFocus ? 2 : 1
                border.color: searchField.activeFocus ? root.accentPrimary : "#343434"
            }
            Text {
                anchors.left: parent.left
                anchors.leftMargin: 12 * root.s
                anchors.verticalCenter: parent.verticalCenter
                text: "⌕"
                color: root.accentSecondary
                font.pixelSize: 22 * root.s
            }
            Button {
                anchors.right: parent.right
                anchors.rightMargin: 4 * root.s
                anchors.verticalCenter: parent.verticalCenter
                width: 30 * root.s
                height: 30 * root.s
                visible: searchField.text.length > 0
                onClicked: { searchField.clear(); searchField.forceActiveFocus() }
                background: Rectangle { radius: 0; color: parent.hovered ? "#1A1A1A" : "transparent"; border.color: parent.hovered ? root.accentPrimary : "transparent" }
                contentItem: Text { text: "×"; color: root.accentPrimary; font.pixelSize: 21 * root.s; horizontalAlignment: Text.AlignHCenter; verticalAlignment: Text.AlignVCenter }
                ToolTip.visible: hovered
                ToolTip.text: "Clear song search"
            }
            onTextChanged: {
                app.songSearchText = text
                songSearchTimer.restart()
            }
        }

        Timer {
            id: songSearchTimer
            interval: 360
            repeat: false
            onTriggered: {
                studio.saveString("filters/songSearch", searchField.text)
                const length = searchField.text.trim().length
                if (length === 0 || length >= 3) app.refreshSongResults()
            }
        }



        RowLayout {
            Layout.fillWidth: true
            spacing: 7 * root.s
            ComboBox {
                id: genreFilter
                Layout.fillWidth: true
                Layout.preferredHeight: 34 * root.s
                model: app.genreOptions
                currentIndex: Math.max(0, find(app.genreFilter))
                font.pixelSize: 10 * root.s
                palette.text: "#E0E0E0"
                palette.buttonText: "#E0E0E0"
                background: Rectangle { radius: 0; color: "#000000"; border.width: 1; border.color: "#343434" }
                onCurrentTextChanged: { app.genreFilter = currentText; studio.saveString("filters/genre", currentText); app.refreshSongResults() }
            }
            ComboBox {
                id: statusFilter
                Layout.fillWidth: true
                Layout.preferredHeight: 34 * root.s
                model: ["All status", "Unassigned", "Assigned", "Mixed", "Missing"]
                currentIndex: Math.max(0, find(app.songStatusFilter))
                font.pixelSize: 10 * root.s
                palette.text: "#E0E0E0"
                palette.buttonText: "#E0E0E0"
                background: Rectangle { radius: 0; color: "#000000"; border.width: 1; border.color: "#343434" }
                onCurrentTextChanged: { app.songStatusFilter = currentText; studio.saveString("filters/songStatus", currentText); app.refreshSongResults() }
            }
            ComboBox {
                id: arrangeByFilter
                Layout.fillWidth: true
                Layout.preferredHeight: 34 * root.s
                model: ["Song title", "Artist", "Genre", "Tags", "Has video", "Last Modified"]
                currentIndex: Math.max(0, find(app.songSort))
                font.pixelSize: 9.5 * root.s
                palette.text: "#E0E0E0"
                palette.buttonText: "#E0E0E0"
                background: Rectangle { radius: 0; color: "#000000"; border.width: 1; border.color: "#FCE92B" }
                onActivated: { app.songSort = currentText; studio.saveString("filters/songSort", currentText); app.refreshSongResults() }
                ToolTip.visible: hovered
                ToolTip.text: "Arrange by: " + currentText
            }
        }

        RowLayout {
            Layout.fillWidth: true
            Text { text: "SONG / ARTIST"; color: root.accentSecondary; font.pixelSize: 9 * root.s; font.bold: true; font.letterSpacing: 0.8 }
            Item { Layout.fillWidth: true }
            Text { text: "STATUS / CHARTS"; color: root.accentPrimary; font.pixelSize: 9 * root.s; font.bold: true; font.letterSpacing: 0.8 }
        }

        ListView {
            id: songList
            Layout.fillWidth: true
            Layout.fillHeight: true
            clip: true
            spacing: 6 * root.s
            model: app.filteredSongs
            boundsBehavior: Flickable.StopAtBounds
            flickDeceleration: 12000
            maximumFlickVelocity: 24000
            // Keep a real gutter inside the ListView. The old custom scrollbar
            // was parented to the ColumnLayout and positioned beyond its bounds,
            // which made it disappear or overlap the splitter on some sizes.
            rightMargin: 15 * root.s
            ScrollBar.vertical: ScrollBar {
                id: songVerticalScrollBar
                width: 9 * root.s
                policy: ScrollBar.AlwaysOn
                interactive: true
                z: 20
                background: Rectangle {
                    color: "#080808"
                    border.width: 1
                    border.color: "#292929"
                }
                contentItem: Rectangle {
                    implicitWidth: 7 * root.s
                    color: songVerticalScrollBar.pressed ? root.accentPrimary
                        : songVerticalScrollBar.hovered ? root.accentSecondary : "#555555"
                }
            }
            delegate: SongRow {
                width: Math.max(0, ListView.view.width - ListView.view.rightMargin)
                songId: model.songId
                songTitle: model.title
                artist: model.artist
                genre: model.genre
                category: model.category
                collection: model.collection
                courseNames: model.courseNames || []
                audioPath: model.audioPath || ""
                audioStatus: model.audioStatus || "No audio file found"
                accentPrimary: root.accentPrimary
                accentSecondary: root.accentSecondary
                backgroundStatus: model.backgroundStatus
                songFolder: model.folderPath || ""
                lastModifiedUtc: model.lastModifiedUtc || ""
                lastOperation: model.lastOperation || ""
                favorite: app.isSongFavorite(model.songId)
                selected: app.selectedSongIds.indexOf(model.songId) >= 0
                active: app.activeSongId === model.songId
                scalePercent: root.scalePercent
                onSelectionToggled: function(id, checked) { app.toggleSongSelection(id, checked) }
                onActivated: function(id) { app.activateSong(id) }
                onOpenAudioRequested: function(path) { studio.openLocalPath(path) }
                onOpenFolderRequested: function(path) { studio.openLocalPath(path) }
                onFavoriteToggled: function(id) { app.toggleSongFavorite(id) }
            }
            MouseArea {
                // Direct wheel-to-content mapping bypasses Flickable's conservative
                // wheel step. Large encoder deltas move proportionally farther.
                anchors.fill: parent
                z: 5
                acceptedButtons: Qt.NoButton
                hoverEnabled: false
                onWheel: function(wheel) {
                    const rawDelta = wheel.pixelDelta.y !== 0 ? wheel.pixelDelta.y : wheel.angleDelta.y
                    if (rawDelta === 0) return
                    const gain = wheel.pixelDelta.y !== 0 ? 3.0 : 2.7
                    const maxContentY = Math.max(0, songList.contentHeight - songList.height)
                    songList.contentY = Math.max(0, Math.min(maxContentY, songList.contentY - rawDelta * gain))
                    wheel.accepted = true
                }
            }
            Text {
                anchors.centerIn: parent
                visible: app.filteredSongs.count === 0
                text: studio.songsConfigured ? "No songs match these filters." : "Choose your Songs folder in Settings to load the catalog."
                color: "#858585"
                font.pixelSize: 12 * root.s
            }
        }

        Rectangle {
            Layout.fillWidth: true
            Layout.preferredHeight: 1
            color: "#252525"
        }

        Flickable {
            Layout.fillWidth: true
            Layout.preferredHeight: 25 * root.s
            contentWidth: recentTagRow.implicitWidth
            clip: true
            interactive: true
            visible: root.recentTags.length > 0
            Row {
                id: recentTagRow
                spacing: 5 * root.s
                Repeater {
                    model: root.recentTags.slice(0, 10)
                    delegate: Button {
                        required property string modelData
                        text: modelData
                        height: 23 * root.s
                        onClicked: {
                            const current = String(searchField.text || "").trim()
                            const tag = String(modelData || "").trim()
                            if (tag && current.toLowerCase().split(/\s+/).indexOf(tag.toLowerCase()) < 0) searchField.text = current ? current + " " + tag : tag
                            searchField.forceActiveFocus()
                        }
                        background: Rectangle { radius: 0; color: "#050505"; border.width: 1; border.color: root.accentSecondary }
                        contentItem: Text { text: parent.text; color: root.accentSecondary; font.pixelSize: 8.5 * root.s; leftPadding: 5 * root.s; rightPadding: 5 * root.s; horizontalAlignment: Text.AlignHCenter; verticalAlignment: Text.AlignVCenter }
                    }
                }
            }
        }

        RowLayout {
            Layout.fillWidth: true
            Text {
                text: app.selectedSongIds.length + " SELECTED"
                color: "#FCE92B"
                font.pixelSize: 10 * root.s
            }
            Item { Layout.fillWidth: true }
            Button {
                text: "Tag songs / audio"
                enabled: app.selectedSongIds.length > 0
                onClicked: app.openSongTagEditor()
                background: Rectangle { radius: 0; color: "#000000"; border.width: 1; border.color: enabled ? "#FCE92B" : "#303030" }
                contentItem: Text { text: parent.text; color: parent.enabled ? "#FCE92B" : "#777777"; font.pixelSize: 9 * root.s; horizontalAlignment: Text.AlignHCenter; verticalAlignment: Text.AlignVCenter }
            }
            Button {
                text: "Edit metadata"
                enabled: app.selectedSongIds.length === 1
                onClicked: app.openSongMetadataEditor()
                ToolTip.visible: hovered
                ToolTip.text: enabled ? "Edit app-only title, artist and genre for this song" : "Select exactly one song to edit metadata"
                background: Rectangle { radius: 0; color: "#000000"; border.width: 1; border.color: enabled ? "#4F8C37" : "#303030" }
                contentItem: Text { text: parent.text; color: parent.enabled ? "#4F8C37" : "#777777"; font.pixelSize: 9 * root.s; horizontalAlignment: Text.AlignHCenter; verticalAlignment: Text.AlignVCenter }
            }
            Button {
                text: "Select visible"
                onClicked: app.selectVisibleSongs()
                background: Rectangle { radius: 0; color: parent.down ? "#101010" : "#000000"; border.width: 1; border.color: "#40A7FF" }
                contentItem: Text { text: parent.text; color: "#40A7FF"; font.pixelSize: 10 * root.s; horizontalAlignment: Text.AlignHCenter; verticalAlignment: Text.AlignVCenter }
            }
            Button {
                text: "Clear"
                onClicked: app.clearSongSelection()
                background: Rectangle { radius: 0; color: "#000000"; border.width: 1; border.color: "#EF451A" }
                contentItem: Text { text: parent.text; color: "#EF451A"; font.pixelSize: 10 * root.s; horizontalAlignment: Text.AlignHCenter; verticalAlignment: Text.AlignVCenter }
            }
        }
    }
}
