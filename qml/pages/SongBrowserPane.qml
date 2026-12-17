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
    readonly property var activeSongDetails: app && app.activeSongId ? app.findSong(app.activeSongId) : null

    function clearSearch() {
        searchField.clear()
        songSearchTimer.stop()
        app.songSearchText = ""
        studio.saveString("filters/songSearch", "")
    }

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

    function expandFilteredTree() {
        if (app.songBrowserMode !== "Folder Tree" || String(app.songSearchText || "").trim().length < 3)
            return
        Qt.callLater(function() {
            if (songFolderTree.visible)
                songFolderTree.expandRecursively(-1, 6)
        })
    }

    function gameFavoritesReportText() {
        const report = app.gameFavoritesReport || ({})
        const lines = [
            "SOURCE: Songs/14 Favorites/song_list.txt (read-only)",
            "ENCODING: " + (report.encoding || "unknown"),
            "ENTRIES: " + Number(report.totalEntries || 0),
            "MATCHED ENTRIES: " + Number(report.matchedEntries || 0),
            "UNIQUE SONGS MATCHED: " + Number(report.matchedSongCount || 0),
            "UNMATCHED: " + Number(report.unmatchedCount || 0),
            "AMBIGUOUS: " + Number(report.ambiguousCount || 0),
            "MALFORMED: " + Number(report.malformedCount || 0),
            ""
        ]
        const unmatched = Array.isArray(report.unmatched) ? report.unmatched : []
        const ambiguous = Array.isArray(report.ambiguous) ? report.ambiguous : []
        if (unmatched.length) {
            lines.push("UNMATCHED ENTRIES (first 50)")
            for (let i = 0; i < Math.min(unmatched.length, 50); ++i) {
                const item = unmatched[i]
                lines.push("L" + item.line + " · " + item.title + (item.subtitle ? " — " + item.subtitle : ""))
                lines.push("  " + item.reason)
                const candidates = Array.isArray(item.titleCandidates) ? item.titleCandidates : []
                for (let j = 0; j < Math.min(candidates.length, 4); ++j)
                    lines.push("    ↳ " + candidates[j].title + " — " + candidates[j].relativePath)
            }
            if (unmatched.length > 50) lines.push("… " + (unmatched.length - 50) + " more unmatched entries")
            lines.push("")
        }
        if (ambiguous.length) {
            lines.push("AMBIGUOUS ENTRIES (first 50)")
            for (let i = 0; i < Math.min(ambiguous.length, 50); ++i) {
                const item = ambiguous[i]
                lines.push("L" + item.line + " · " + item.title + (item.subtitle ? " — " + item.subtitle : ""))
                lines.push("  " + item.reason)
                const candidates = Array.isArray(item.candidates) ? item.candidates : []
                for (let j = 0; j < Math.min(candidates.length, 6); ++j)
                    lines.push("    ↳ " + candidates[j].title + " — " + candidates[j].relativePath)
            }
            if (ambiguous.length > 50) lines.push("… " + (ambiguous.length - 50) + " more ambiguous entries")
        }
        if (!unmatched.length && !ambiguous.length && !report.error)
            lines.push("All valid favorite entries matched a unique song.")
        if (report.error) lines.push("ERROR: " + report.error)
        if (Array.isArray(report.malformedLines) && report.malformedLines.length)
            lines.push("MALFORMED LINE NUMBERS: " + report.malformedLines.join(", "))
        return lines.join("\n")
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
            spacing: 4 * root.s
            Text {
                Layout.fillWidth: true
                text: "01  /  SONG TARGETS"
                color: root.accentPrimary
                font.pixelSize: 12 * root.s
                font.bold: true
                font.letterSpacing: 1.1
                elide: Text.ElideRight
            }
            Button {
                text: app.songsFavoritesOnly ? "★ APP" : "☆ APP"
                Layout.preferredWidth: 52 * root.s
                onClicked: app.toggleSongsFavoritesOnly()
                ToolTip.visible: hovered
                ToolTip.text: "Toggle TJAScener App Favorites (stored locally; independent from YataiDON)"
                background: Rectangle { radius: 0; color: app.songsFavoritesOnly ? "#211B00" : "#000000"; border.width: 1; border.color: "#FCE92B" }
                contentItem: Text { text: parent.text; color: "#FCE92B"; font.pixelSize: 8 * root.s; font.bold: true; horizontalAlignment: Text.AlignHCenter; verticalAlignment: Text.AlignVCenter }
            }
            Button {
                text: app.gameFavoritesOnly ? "★ GAME" : "☆ GAME"
                Layout.preferredWidth: 58 * root.s
                enabled: app.gameFavoritesReport.fileExists === true
                onClicked: app.toggleGameFavoritesOnly()
                ToolTip.visible: hovered
                ToolTip.text: app.gameFavoritesReport.fileExists === true
                    ? "Toggle YataiDON Game Favorites · " + app.gameFavoritesReport.matchedSongCount + " matched songs"
                    : "YataiDON song_list.txt not available: " + (app.gameFavoritesReport.error || "Choose a Songs folder")
                background: Rectangle { radius: 0; color: app.gameFavoritesOnly ? "#082033" : "#000000"; border.width: 1; border.color: enabled ? root.accentSecondary : "#343434" }
                contentItem: Text { text: parent.text; color: parent.enabled ? root.accentSecondary : "#666666"; font.pixelSize: 8 * root.s; font.bold: true; horizontalAlignment: Text.AlignHCenter; verticalAlignment: Text.AlignVCenter }
            }
            Text { text: app.filteredSongs.count; color: root.accentSecondary; font.pixelSize: 10 * root.s }
            Button {
                text: "↻"
                ToolTip.visible: hovered
                ToolTip.text: "Rescan Songs"
                onClicked: studio.scanSongs()
                background: Rectangle { radius: 0; color: parent.hovered ? "#191600" : "#050505"; border.color: parent.hovered ? root.accentPrimary : "#4A4A22" }
                contentItem: Text { text: parent.text; color: root.accentPrimary; font.pixelSize: 15 * root.s; horizontalAlignment: Text.AlignHCenter; verticalAlignment: Text.AlignVCenter }
            }
        }

        Button {
            id: gameListReportButton
            Layout.fillWidth: true
            text: app.gameFavoritesReport.fileExists === true
                ? "GAME LIST · " + Number(app.gameFavoritesReport.matchedSongCount || 0).toLocaleString() + " matched / " + Number(app.gameFavoritesReport.totalEntries || 0).toLocaleString() + " entries · " + Number(app.gameFavoritesReport.unmatchedCount || 0) + " unmatched · " + Number(app.gameFavoritesReport.ambiguousCount || 0) + " ambiguous"
                : "GAME LIST · " + (app.gameFavoritesReport.error || "Checking 14 Favorites/song_list.txt")
            onClicked: gameFavoritesReportDialog.open()
            background: Rectangle { color: "transparent"; border.width: 0 }
            contentItem: Text {
                text: gameListReportButton.text
                color: app.gameFavoritesReport.fileExists === true ? root.accentSecondary : "#777777"
                font.pixelSize: 8 * root.s
                elide: Text.ElideRight
                verticalAlignment: Text.AlignVCenter
            }
            ToolTip.visible: hovered
            ToolTip.text: "Click for match details. Source is read-only: Songs/14 Favorites/song_list.txt."
        }

        RowLayout {
            Layout.fillWidth: true
            spacing: 6 * root.s
            Button {
                text: "OPEN PLAYLIST"
                Layout.preferredWidth: 112 * root.s
                Layout.preferredHeight: 31 * root.s
                onClicked: app.openSongPlaylist()
                background: Rectangle { radius: 0; color: parent.hovered ? "#191600" : "#000000"; border.width: 1; border.color: root.accentPrimary }
                contentItem: Text { text: parent.text; color: root.accentPrimary; font.pixelSize: 8.5 * root.s; font.bold: true; horizontalAlignment: Text.AlignHCenter; verticalAlignment: Text.AlignVCenter }
                ToolTip.visible: hovered
                ToolTip.text: "Open a folder containing TJAPlaylister's song_list.txt"
            }
            Text {
                Layout.fillWidth: true
                text: app.activePlaylistName.length > 0
                    ? app.activePlaylistName + " · " + Number(app.activePlaylistReport.matchedSongCount || 0).toLocaleString()
                        + " songs / " + Number(app.activePlaylistReport.totalEntries || 0).toLocaleString() + " entries"
                        + (Number(app.activePlaylistReport.unmatchedCount || 0) > 0
                            ? " · " + Number(app.activePlaylistReport.unmatchedCount || 0) + " unmatched" : "")
                    : "No playlist loaded"
                color: app.activePlaylistName.length > 0 ? "#E0E0E0" : "#777777"
                font.pixelSize: 9 * root.s
                elide: Text.ElideRight
                verticalAlignment: Text.AlignVCenter
            }
            Button {
                visible: app.activePlaylistName.length > 0
                text: "CLEAR PLAYLIST"
                Layout.preferredWidth: 88 * root.s
                Layout.preferredHeight: 31 * root.s
                onClicked: app.clearSongPlaylist()
                background: Rectangle { radius: 0; color: parent.hovered ? "#24100A" : "#000000"; border.width: 1; border.color: "#A9432B" }
                contentItem: Text { text: parent.text; color: "#E27A61"; font.pixelSize: 7.5 * root.s; font.bold: true; horizontalAlignment: Text.AlignHCenter; verticalAlignment: Text.AlignVCenter }
                ToolTip.visible: hovered
                ToolTip.text: "Clear the playlist filter and return to the full catalog"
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
                model: ["All status", "Unassigned", "Scene", "Video"]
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
                model: app.activePlaylistName.length > 0
                    ? ["Playlist order", "Song title", "Artist", "Genre", "Tags", "Has video", "Last Modified"]
                    : ["Song title", "Artist", "Genre", "Tags", "Has video", "Last Modified"]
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
            spacing: 5 * root.s
            Text { text: "BROWSE"; color: "#777777"; font.pixelSize: 8 * root.s; font.bold: true }
            Button {
                text: "LIST"
                onClicked: app.setSongBrowserMode("List")
                background: Rectangle { radius: 0; color: app.songBrowserMode === "List" ? "#202020" : "#000000"; border.width: 1; border.color: app.songBrowserMode === "List" ? root.accentPrimary : "#343434" }
                contentItem: Text { text: parent.text; color: app.songBrowserMode === "List" ? root.accentPrimary : "#999999"; font.pixelSize: 8.5 * root.s; font.bold: true; horizontalAlignment: Text.AlignHCenter; verticalAlignment: Text.AlignVCenter }
            }
            Button {
                text: "FOLDER TREE"
                onClicked: app.setSongBrowserMode("Folder Tree")
                background: Rectangle { radius: 0; color: app.songBrowserMode === "Folder Tree" ? "#202020" : "#000000"; border.width: 1; border.color: app.songBrowserMode === "Folder Tree" ? root.accentPrimary : "#343434" }
                contentItem: Text { text: parent.text; color: app.songBrowserMode === "Folder Tree" ? root.accentPrimary : "#999999"; font.pixelSize: 8.5 * root.s; font.bold: true; horizontalAlignment: Text.AlignHCenter; verticalAlignment: Text.AlignVCenter }
            }
            Item { Layout.fillWidth: true }
            Button {
                text: "↻ GAME LIST"
                enabled: studio.songsConfigured
                onClicked: studio.refreshGameFavorites()
                ToolTip.visible: hovered
                ToolTip.text: "Re-read Songs/14 Favorites/song_list.txt without modifying it"
                background: Rectangle { radius: 0; color: "#000000"; border.width: 1; border.color: enabled ? root.accentSecondary : "#343434" }
                contentItem: Text { text: parent.text; color: parent.enabled ? root.accentSecondary : "#666666"; font.pixelSize: 8 * root.s; horizontalAlignment: Text.AlignHCenter; verticalAlignment: Text.AlignVCenter }
            }
        }

        RowLayout {
            Layout.fillWidth: true
            visible: app.songBrowserMode === "List"
            Text { text: "SONG / ARTIST"; color: root.accentSecondary; font.pixelSize: 9 * root.s; font.bold: true; font.letterSpacing: 0.8 }
            Item { Layout.fillWidth: true }
            Text { text: "BACKGROUND"; color: root.accentPrimary; font.pixelSize: 9 * root.s; font.bold: true; font.letterSpacing: 0.8 }
        }

        ListView {
            id: songList
            visible: app.songBrowserMode === "List"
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
                audioPath: model.audioPath || ""
                audioStatus: model.audioStatus || "No audio file found"
                accentPrimary: root.accentPrimary
                accentSecondary: root.accentSecondary
                backgroundStatus: model.backgroundStatus
                sceneAssignmentLabel: model.sceneAssignmentLabel || "—"
                videoAssignmentLabel: model.videoAssignmentLabel || "—"
                assignmentDetails: model.assignmentDetails || ""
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
                    const gain = wheel.pixelDelta.y !== 0 ? 1.0 : 0.5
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

        TreeView {
            id: songFolderTree
            visible: app.songBrowserMode === "Folder Tree"
            Layout.fillWidth: true
            Layout.fillHeight: true
            clip: true
            model: studio.songFolderTreeModel
            selectionModel: ItemSelectionModel { }
            boundsBehavior: Flickable.StopAtBounds
            onVisibleChanged: if (visible) root.expandFilteredTree()
            rowSpacing: 1 * root.s
            columnSpacing: 0
            rightMargin: 18 * root.s
            columnWidthProvider: function(column) {
                return Math.max(0, songFolderTree.width - songFolderTree.rightMargin)
            }
            onWidthChanged: forceLayout()
            ScrollBar.vertical: ScrollBar {
                id: songTreeScrollBar
                width: 9 * root.s
                policy: ScrollBar.AsNeeded
                interactive: true
                background: Rectangle { color: "#080808"; border.width: 1; border.color: "#292929" }
                contentItem: Rectangle { implicitWidth: 7 * root.s; color: songTreeScrollBar.pressed ? root.accentPrimary : songTreeScrollBar.hovered ? root.accentSecondary : "#555555" }
            }
            delegate: Item {
                id: folderDelegate

                // TreeView and TableView populate these required properties for
                // each virtualized row. Using a plain Item avoids the Basic
                // TreeViewDelegate's uninitialized inherited `row` failure.
                required property TreeView treeView
                required property bool isTreeNode
                required property bool expanded
                required property bool hasChildren
                required property int depth
                required property int row
                required property int column
                required property bool current

                // Roles supplied by SongFolderTreeModel.
                required property string nodeLabel
                required property string nodeType
                required property string songId
                required property string artist
                required property string genre
                required property string folderPath
                required property string audioPath
                required property string audioStatus
                required property string backgroundStatus

                readonly property real indent: 15 * root.s
                implicitWidth: songFolderTree.width
                implicitHeight: 31 * root.s

                HoverHandler { id: rowHover }

                Rectangle {
                    anchors.fill: parent
                    color: folderDelegate.nodeType === "song" && folderDelegate.songId === app.activeSongId
                        ? "#181818" : rowHover.hovered ? "#101010" : "transparent"
                    border.width: folderDelegate.nodeType === "song" && folderDelegate.songId === app.activeSongId ? 1 : 0
                    border.color: root.accentPrimary
                }

                // Folder disclosure control. Clicking either this arrow or the
                // folder label expands/collapses with one click.
                Text {
                    id: folderArrow
                    x: 5 * root.s + folderDelegate.depth * folderDelegate.indent
                    width: 13 * root.s
                    height: parent.height
                    visible: folderDelegate.nodeType === "folder" && folderDelegate.hasChildren
                    text: folderDelegate.expanded ? "▾" : "▸"
                    color: root.accentSecondary
                    font.pixelSize: 13 * root.s
                    horizontalAlignment: Text.AlignHCenter
                    verticalAlignment: Text.AlignVCenter
                    TapHandler {
                        enabled: folderDelegate.nodeType === "folder" && folderDelegate.hasChildren
                        onSingleTapped: songFolderTree.toggleExpanded(folderDelegate.row)
                    }
                }

                CheckBox {
                    id: rowSelectionCheck
                    x: 5 * root.s + (folderDelegate.depth + 1) * folderDelegate.indent
                    anchors.verticalCenter: parent.verticalCenter
                    visible: folderDelegate.nodeType === "song"
                    enabled: visible
                    width: 15 * root.s
                    height: 18 * root.s
                    checked: folderDelegate.songId !== "" && app.selectedSongIds.indexOf(folderDelegate.songId) >= 0
                    onToggled: if (folderDelegate.songId) app.toggleSongSelection(folderDelegate.songId, checked)
                    indicator: Rectangle {
                        implicitWidth: 13 * root.s
                        implicitHeight: 13 * root.s
                        anchors.centerIn: parent
                        color: rowSelectionCheck.checked ? root.accentPrimary : "#000000"
                        border.width: 1
                        border.color: rowSelectionCheck.checked ? root.accentPrimary : "#666666"
                        Text {
                            anchors.centerIn: parent
                            text: rowSelectionCheck.checked ? "✓" : ""
                            color: "#000000"
                            font.pixelSize: 10 * root.s
                            font.bold: true
                        }
                    }
                    contentItem: Item { }
                }

                Text {
                    id: rowLabel
                    x: folderDelegate.nodeType === "song"
                        ? rowSelectionCheck.x + rowSelectionCheck.width + 6 * root.s
                        : 5 * root.s + (folderDelegate.depth + 1) * folderDelegate.indent
                    anchors.verticalCenter: parent.verticalCenter
                    width: Math.max(0, (rowMeta.visible ? rowMeta.x : parent.width) - x - 8 * root.s)
                    text: folderDelegate.nodeLabel
                    color: folderDelegate.nodeType === "folder" ? root.accentSecondary
                        : folderDelegate.songId === app.activeSongId ? root.accentPrimary : "#E0E0E0"
                    font.pixelSize: 10 * root.s
                    font.bold: folderDelegate.nodeType === "folder" || folderDelegate.songId === app.activeSongId
                    elide: Text.ElideRight
                    verticalAlignment: Text.AlignVCenter
                    TapHandler {
                        enabled: folderDelegate.nodeType === "folder" || folderDelegate.nodeType === "song"
                        onSingleTapped: {
                            if (folderDelegate.nodeType === "folder" && folderDelegate.hasChildren)
                                songFolderTree.toggleExpanded(folderDelegate.row)
                            else if (folderDelegate.nodeType === "song" && folderDelegate.songId !== "")
                                app.activateSong(folderDelegate.songId)
                        }
                    }
                }

                Text {
                    id: rowMeta
                    visible: folderDelegate.nodeType === "song"
                    anchors.right: parent.right
                    anchors.rightMargin: 10 * root.s
                    anchors.verticalCenter: parent.verticalCenter
                    width: Math.min(105 * root.s, parent.width * 0.30)
                    text: folderDelegate.backgroundStatus || "Unassigned"
                    color: folderDelegate.backgroundStatus === "Video" ? "#8CFF60"
                        : folderDelegate.backgroundStatus === "Scene" ? root.accentSecondary : "#888888"
                    font.pixelSize: 8.5 * root.s
                    horizontalAlignment: Text.AlignRight
                    elide: Text.ElideRight
                }
            }
            Text {
                anchors.centerIn: parent
                visible: app.filteredSongs.count === 0
                text: app.gameFavoritesOnly && app.gameFavoritesReport.fileExists !== true
                    ? "YataiDON favorites file is unavailable. Check Songs/14 Favorites/song_list.txt."
                    : "No songs match these filters."
                color: "#858585"
                font.pixelSize: 10 * root.s
                width: parent.width * 0.88
                wrapMode: Text.WordWrap
                horizontalAlignment: Text.AlignHCenter
            }
        }

        Rectangle {
            visible: app.songBrowserMode === "Folder Tree"
            Layout.fillWidth: true
            Layout.preferredHeight: 142 * root.s
            color: "#070707"
            border.width: 1
            border.color: "#292929"
            ColumnLayout {
                anchors.fill: parent
                anchors.margins: 9 * root.s
                spacing: 4 * root.s
                RowLayout {
                    Layout.fillWidth: true
                    Text {
                        Layout.fillWidth: true
                        text: root.activeSongDetails ? root.activeSongDetails.title : "NO SONG SELECTED"
                        color: root.accentPrimary
                        font.pixelSize: 11 * root.s
                        font.bold: true
                        elide: Text.ElideRight
                    }
                }
                Text {
                    Layout.fillWidth: true
                    text: root.activeSongDetails
                        ? (root.activeSongDetails.artist || "Artist not listed") + "  ·  " + (root.activeSongDetails.genre || "Unknown genre") + "  ·  " + (root.activeSongDetails.backgroundStatus || "Unassigned")
                        : "Choose a song from the folder tree to inspect its metadata."
                    color: "#BBBBBB"
                    font.pixelSize: 8.5 * root.s
                    elide: Text.ElideRight
                }
                Text {
                    Layout.fillWidth: true
                    text: root.activeSongDetails
                        ? "SCENE · " + (root.activeSongDetails.sceneAssignmentLabel || "—")
                            + "    BG · " + (root.activeSongDetails.videoAssignmentLabel || "—")
                        : ""
                    color: "#84B9E8"
                    font.pixelSize: 8 * root.s
                    elide: Text.ElideRight
                    ToolTip.visible: assignmentDetailsMouse.containsMouse && !!root.activeSongDetails
                    ToolTip.text: root.activeSongDetails ? (root.activeSongDetails.assignmentDetails || "") : ""
                    MouseArea { id: assignmentDetailsMouse; anchors.fill: parent; hoverEnabled: true; acceptedButtons: Qt.NoButton }
                }
                Text {
                    Layout.fillWidth: true
                    text: root.activeSongDetails ? (root.activeSongDetails.relativePath || "") : ""
                    color: "#777777"
                    font.pixelSize: 8 * root.s
                    elide: Text.ElideMiddle
                }
                RowLayout {
                    Layout.fillWidth: true
                    Text {
                        Layout.fillWidth: true
                        text: root.activeSongDetails
                            ? "AUDIO · " + (root.activeSongDetails.audioStatus || "Unknown")
                            : ""
                        color: "#999999"
                        font.pixelSize: 8 * root.s
                        elide: Text.ElideRight
                    }
                    Button {
                        text: app.activeSongId && app.selectedSongIds.indexOf(app.activeSongId) >= 0 ? "REMOVE FROM BATCH" : "ADD TO BATCH"
                        enabled: !!root.activeSongDetails
                        onClicked: if (root.activeSongDetails) app.toggleSongSelection(app.activeSongId, app.selectedSongIds.indexOf(app.activeSongId) < 0)
                        background: Rectangle { radius: 0; color: "#000000"; border.width: 1; border.color: root.accentPrimary }
                        contentItem: Text { text: parent.text; color: root.accentPrimary; font.pixelSize: 7.5 * root.s; horizontalAlignment: Text.AlignHCenter; verticalAlignment: Text.AlignVCenter }
                    }
                    Button {
                        text: "▶"
                        enabled: !!(root.activeSongDetails && root.activeSongDetails.audioPath)
                        onClicked: if (root.activeSongDetails) studio.openLocalPath(root.activeSongDetails.audioPath)
                        padding: 0
                        Layout.preferredWidth: 29 * root.s
                        Layout.preferredHeight: 25 * root.s
                        ToolTip.visible: hovered
                        ToolTip.text: enabled ? "Open referenced audio in Windows' default player" : "No referenced audio file found"
                        background: Rectangle { radius: 0; color: parent.hovered ? "#191200" : "#000000"; border.width: 1; border.color: parent.enabled ? root.accentPrimary : "#333333" }
                        contentItem: Text { text: parent.text; color: parent.enabled ? root.accentPrimary : "#555555"; font.pixelSize: 12 * root.s; horizontalAlignment: Text.AlignHCenter; verticalAlignment: Text.AlignVCenter }
                    }
                    Button {
                        text: "OPEN FOLDER"
                        enabled: !!(root.activeSongDetails && root.activeSongDetails.folderPath)
                        onClicked: if (root.activeSongDetails) studio.openLocalPath(root.activeSongDetails.folderPath)
                        background: Rectangle { radius: 0; color: "#000000"; border.width: 1; border.color: root.accentSecondary }
                        contentItem: Text { text: parent.text; color: root.accentSecondary; font.pixelSize: 7.5 * root.s; horizontalAlignment: Text.AlignHCenter; verticalAlignment: Text.AlignVCenter }
                    }
                }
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
            Layout.preferredHeight: 36 * root.s
            spacing: 4 * root.s
            Text {
                text: app.selectedSongIds.length + " SELECTED"
                color: "#FCE92B"
                font.pixelSize: 12.5 * root.s
                font.bold: true
            }
            Item { Layout.fillWidth: true }
            Button {
                text: "Tag songs / audio"
                enabled: app.selectedSongIds.length > 0
                onClicked: app.openSongTagEditor()
                padding: 2 * root.s
                leftPadding: 7 * root.s
                rightPadding: 7 * root.s
                Layout.preferredHeight: 31 * root.s
                background: Rectangle { radius: 0; color: "#000000"; border.width: 1; border.color: parent.enabled ? "#FCE92B" : "#303030" }
                contentItem: Text { text: parent.text; color: parent.enabled ? "#FCE92B" : "#777777"; font.pixelSize: 10.5 * root.s; font.bold: true; horizontalAlignment: Text.AlignHCenter; verticalAlignment: Text.AlignVCenter }
            }
            Button {
                text: "Edit metadata"
                enabled: app.selectedSongIds.length === 1
                onClicked: app.openSongMetadataEditor()
                ToolTip.visible: hovered
                ToolTip.text: enabled ? "Edit title, artist and declared TJA genre for this song" : "Select exactly one song to edit metadata"
                padding: 2 * root.s
                leftPadding: 7 * root.s
                rightPadding: 7 * root.s
                Layout.preferredHeight: 31 * root.s
                background: Rectangle { radius: 0; color: "#000000"; border.width: 1; border.color: enabled ? "#4F8C37" : "#303030" }
                contentItem: Text { text: parent.text; color: parent.enabled ? "#4F8C37" : "#777777"; font.pixelSize: 10.5 * root.s; font.bold: true; horizontalAlignment: Text.AlignHCenter; verticalAlignment: Text.AlignVCenter }
            }
            Button {
                text: "Clear Scene"
                enabled: app.hasSelectedAssignment("SCENEPRESET")
                onClicked: app.requestClearSelectedAssignment("SCENEPRESET")
                ToolTip.visible: hovered
                ToolTip.text: "Remove SCENEPRESET from the selected songs' TJA files"
                padding: 2 * root.s
                leftPadding: 7 * root.s
                rightPadding: 7 * root.s
                Layout.preferredHeight: 31 * root.s
                background: Rectangle { radius: 0; color: "#000000"; border.width: 1; border.color: enabled ? "#EF451A" : "#303030" }
                contentItem: Text { text: parent.text; color: parent.enabled ? "#EF451A" : "#777777"; font.pixelSize: 9.5 * root.s; font.bold: true; horizontalAlignment: Text.AlignHCenter; verticalAlignment: Text.AlignVCenter }
            }
            Button {
                text: "Clear BG"
                enabled: app.hasSelectedAssignment("BGMOVIE")
                onClicked: app.requestClearSelectedAssignment("BGMOVIE")
                ToolTip.visible: hovered
                ToolTip.text: "Remove BGMOVIE from the selected songs' TJA files"
                padding: 2 * root.s
                leftPadding: 7 * root.s
                rightPadding: 7 * root.s
                Layout.preferredHeight: 31 * root.s
                background: Rectangle { radius: 0; color: "#000000"; border.width: 1; border.color: enabled ? "#EF451A" : "#303030" }
                contentItem: Text { text: parent.text; color: parent.enabled ? "#EF451A" : "#777777"; font.pixelSize: 9.5 * root.s; font.bold: true; horizontalAlignment: Text.AlignHCenter; verticalAlignment: Text.AlignVCenter }
            }
            Button {
                text: "Select visible"
                onClicked: app.selectVisibleSongs()
                padding: 2 * root.s
                leftPadding: 7 * root.s
                rightPadding: 7 * root.s
                Layout.preferredHeight: 31 * root.s
                background: Rectangle { radius: 0; color: parent.down ? "#101010" : "#000000"; border.width: 1; border.color: "#40A7FF" }
                contentItem: Text { text: parent.text; color: "#40A7FF"; font.pixelSize: 10.5 * root.s; font.bold: true; horizontalAlignment: Text.AlignHCenter; verticalAlignment: Text.AlignVCenter }
            }
            Button {
                text: "Clear"
                onClicked: app.clearSongSelection()
                padding: 2 * root.s
                leftPadding: 7 * root.s
                rightPadding: 7 * root.s
                Layout.preferredHeight: 31 * root.s
                background: Rectangle { radius: 0; color: "#000000"; border.width: 1; border.color: "#EF451A" }
                contentItem: Text { text: parent.text; color: "#EF451A"; font.pixelSize: 10.5 * root.s; font.bold: true; horizontalAlignment: Text.AlignHCenter; verticalAlignment: Text.AlignVCenter }
            }
        }

        Connections {
            target: studio
            function onSongFolderTreeUpdated() {
                root.expandFilteredTree()
            }
        }

        Dialog {
            id: gameFavoritesReportDialog
            modal: true
            title: "YATAIDON GAME FAVORITES · MATCH REPORT"
            width: 720 * root.s
            height: 500 * root.s
            anchors.centerIn: Overlay.overlay
            standardButtons: Dialog.Ok
            contentItem: ColumnLayout {
                spacing: 8 * root.s
                Text {
                    Layout.fillWidth: true
                    text: "Matches are based on TJA title and subtitle/artist headers. Ambiguous entries are deliberately excluded from the filter."
                    color: "#BBBBBB"
                    font.pixelSize: 9 * root.s
                    wrapMode: Text.WordWrap
                }
                ScrollView {
                    Layout.fillWidth: true
                    Layout.fillHeight: true
                    clip: true
                    TextArea {
                        readOnly: true
                        selectByMouse: true
                        wrapMode: TextEdit.NoWrap
                        text: root.gameFavoritesReportText()
                        color: "#D0D0D0"
                        font.family: "Consolas"
                        font.pixelSize: 9 * root.s
                        background: Rectangle { color: "#050505"; border.width: 1; border.color: "#303030" }
                    }
                }
            }
        }
    }
}
