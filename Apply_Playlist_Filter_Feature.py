from __future__ import annotations

import sys
from pathlib import Path


ROOT = Path(__file__).resolve().parent


def require_file(path: Path) -> str:
    if not path.is_file():
        raise FileNotFoundError(f"Required project file was not found: {path}")
    return path.read_text(encoding="utf-8")


def replace_once(source: str, old: str, new: str, label: str) -> str:
    count = source.count(old)
    if count != 1:
        raise RuntimeError(f"Expected exactly one patch point for {label}; found {count}.")
    return source.replace(old, new, 1)


def next_backup(path: Path) -> Path:
    base = Path(str(path) + ".bak")
    if not base.exists():
        return base
    index = 1
    while True:
        candidate = Path(str(base) + f".{index:03d}")
        if not candidate.exists():
            return candidate
        index += 1


def write_text(path: Path, value: str) -> None:
    with path.open("w", encoding="utf-8", newline="") as handle:
        handle.write(value)


def main() -> int:
    bridge_path = ROOT / "app_bridge.py"
    main_qml_path = ROOT / "qml" / "Main.qml"
    pane_path = ROOT / "qml" / "pages" / "SongBrowserPane.qml"
    module_path = ROOT / "playlist_import.py"
    test_path = ROOT / "tests" / "test_playlist_import.py"

    # The module and tests are supplied in this patch archive. Validate every
    # prerequisite and source insertion point before creating backups or writes.
    for required in (module_path, test_path):
        if not required.is_file():
            raise FileNotFoundError(f"Patch file is missing: {required.name}")

    bridge = require_file(bridge_path)
    main_qml = require_file(main_qml_path)
    pane = require_file(pane_path)

    if "from playlist_import import build_playlist_report" in bridge:
        print("Playlist filter feature already appears to be installed. No files changed.")
        return 0

    bridge = replace_once(
        bridge,
        "from game_favorites import build_game_favorites_report, favorites_path_for_songs_root\n",
        "from game_favorites import build_game_favorites_report, favorites_path_for_songs_root\n"
        "from playlist_import import build_playlist_report\n",
        "playlist importer bridge import",
    )

    bridge_method = '''    @Slot(result=str)
    def choosePlaylistDirectory(self) -> str:
        """Choose a playlist folder and return its read-only match report as JSON."""
        saved_folder = Path(str(self._settings.value("playlists/lastFolder", "") or "")).expanduser()
        initial_folder = saved_folder if saved_folder.is_dir() else self.project_root
        if not initial_folder.is_dir():
            initial_folder = Path.home()
        selected = QFileDialog.getExistingDirectory(
            None,
            "Open TJAPlaylister Playlist Folder",
            str(initial_folder),
        )
        if not selected:
            return ""

        folder = Path(selected).expanduser().resolve()
        playlist_file = folder / "song_list.txt"
        report = build_playlist_report(playlist_file, self._song_rows_cache)
        report["playlistName"] = folder.name
        report["folderPath"] = str(folder)
        report["ok"] = bool(report.get("fileExists") and not report.get("error"))

        if self._song_scanning:
            report["ok"] = False
            report["error"] = "The Songs catalog is still scanning. Wait for the scan to finish, then open the playlist again."
        elif not self._song_rows_cache:
            report["ok"] = False
            report["error"] = "The song catalog is not loaded yet. Wait for the Songs scan to finish, then open the playlist again."

        self._settings.setValue("playlists/lastFolder", str(folder))
        self._settings.sync()
        if report["ok"]:
            self._set_status(
                f"Playlist loaded · {report.get('matchedSongCount', 0):,} songs matched "
                f"from {report.get('totalEntries', 0):,} entries"
            )
        else:
            self._set_status(f"Playlist could not be opened: {report.get('error') or 'Unknown error'}")
        return json.dumps(report, ensure_ascii=False, separators=(",", ":"))

'''
    bridge = replace_once(
        bridge,
        "    def _merge_song_local_metadata(self, rows: list[dict]) -> list[dict]:\n",
        bridge_method + "    def _merge_song_local_metadata(self, rows: list[dict]) -> list[dict]:\n",
        "playlist folder chooser",
    )

    main_qml = replace_once(
        main_qml,
        "    property var gameFavoriteSongIds: []\n    property var gameFavoritesReport:",
        "    property var gameFavoriteSongIds: []\n"
        "    property string activePlaylistName: \"\"\n"
        "    property string activePlaylistFolder: \"\"\n"
        "    property var activePlaylistSongIds: []\n"
        "    property var activePlaylistReport: ({})\n"
        "    property string songSortBeforePlaylist: \"Song title\"\n"
        "    property var gameFavoritesReport:",
        "active playlist state",
    )

    main_qml = replace_once(
        main_qml,
        "    function rowsForCurrentSort() {\n        if (songSortedRowsCache[songSort]) return songSortedRowsCache[songSort]\n",
        '''    function rowsForCurrentSort() {
        if (songSort === "Playlist order" && activePlaylistName.length > 0) {
            const rowById = Object.create(null)
            for (let i = 0; i < songCatalogRows.length; ++i)
                rowById[String(songCatalogRows[i].songId)] = songCatalogRows[i]
            const ordered = []
            for (let i = 0; i < activePlaylistSongIds.length; ++i) {
                const row = rowById[String(activePlaylistSongIds[i])]
                if (row) ordered.push(row)
            }
            return ordered
        }
        if (songSortedRowsCache[songSort]) return songSortedRowsCache[songSort]
''',
        "playlist-order sort source",
    )

    main_qml = replace_once(
        main_qml,
        "            const song = sourceRows[i]\n            if (songsFavoritesOnly && !isSongFavorite(song.songId)) continue\n",
        "            const song = sourceRows[i]\n"
        "            if (activePlaylistName.length > 0 && activePlaylistSongIds.indexOf(String(song.songId)) < 0) continue\n"
        "            if (songsFavoritesOnly && !isSongFavorite(song.songId)) continue\n",
        "playlist membership filter",
    )

    playlist_functions = '''    function openSongPlaylist() {
        const payload = studio.choosePlaylistDirectory()
        if (!payload) return

        let report = null
        try {
            report = JSON.parse(payload)
        } catch (error) {
            showNotice("Playlist could not be opened", "The playlist match report could not be read.")
            return
        }
        if (!report || report.ok !== true) {
            showNotice("Playlist could not be opened", report && report.error ? report.error : "The selected folder is not a valid playlist.")
            return
        }

        if (!activePlaylistName || songSort !== "Playlist order")
            songSortBeforePlaylist = songSort

        activePlaylistName = String(report.playlistName || "Playlist")
        activePlaylistFolder = String(report.folderPath || "")
        activePlaylistSongIds = Array.isArray(report.matchedSongIds)
            ? report.matchedSongIds.map(function(id) { return String(id) }) : []
        activePlaylistReport = report
        songSort = "Playlist order"

        // A newly opened playlist starts at its first entry. Search remains a
        // secondary filter within the active playlist after this point.
        songBrowserPane.clearSearch()
        refreshSongResults()
        studio.setStatus("Playlist loaded · " + activePlaylistSongIds.length.toLocaleString()
            + " matched song(s) · " + Number(report.unmatchedCount || 0) + " unmatched · "
            + Number(report.ambiguousCount || 0) + " ambiguous")
    }

    function clearSongPlaylist() {
        if (!activePlaylistName) return
        activePlaylistName = ""
        activePlaylistFolder = ""
        activePlaylistSongIds = []
        activePlaylistReport = ({})
        if (songSort === "Playlist order") {
            songSort = songSortBeforePlaylist || "Song title"
            studio.saveString("filters/songSort", songSort)
        }
        refreshSongResults()
        studio.setStatus("Playlist filter cleared · showing the full song catalog")
    }

'''
    main_qml = replace_once(
        main_qml,
        "    function setSongBrowserMode(mode) {\n",
        playlist_functions + "    function setSongBrowserMode(mode) {\n",
        "playlist open/clear actions",
    )

    pane = replace_once(
        pane,
        "    readonly property var activeSongDetails: app && app.activeSongId ? app.findSong(app.activeSongId) : null\n",
        "    readonly property var activeSongDetails: app && app.activeSongId ? app.findSong(app.activeSongId) : null\n\n"
        "    function clearSearch() {\n"
        "        searchField.clear()\n"
        "        songSearchTimer.stop()\n"
        "        app.songSearchText = \"\"\n"
        "        studio.saveString(\"filters/songSearch\", \"\")\n"
        "    }\n",
        "search clear helper",
    )

    playlist_row = '''        RowLayout {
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

'''
    pane = replace_once(
        pane,
        "        TextField {\n            id: searchField\n",
        playlist_row + "        TextField {\n            id: searchField\n",
        "playlist browser controls",
    )

    pane = replace_once(
        pane,
        '                model: ["Song title", "Artist", "Genre", "Tags", "Has video", "Last Modified"]\n',
        '                model: app.activePlaylistName.length > 0\n'
        '                    ? ["Playlist order", "Song title", "Artist", "Genre", "Tags", "Has video", "Last Modified"]\n'
        '                    : ["Song title", "Artist", "Genre", "Tags", "Has video", "Last Modified"]\n',
        "playlist-aware Arrange By options",
    )

    # Every insertion point was validated above. Back up all three files before
    # writing any of them, then write the prepared outputs.
    changes = [
        (bridge_path, bridge),
        (main_qml_path, main_qml),
        (pane_path, pane),
    ]
    backups: list[tuple[Path, Path]] = []
    try:
        for path, _ in changes:
            backup = next_backup(path)
            backup.write_bytes(path.read_bytes())
            backups.append((path, backup))
        for path, content in changes:
            write_text(path, content)
    except Exception:
        for path, backup in reversed(backups):
            try:
                path.write_bytes(backup.read_bytes())
            except OSError:
                pass
        raise

    print("Installed the TJAPlaylister playlist filter.")
    print("Backups created:")
    for path, backup in backups:
        print(f"  {backup.name}")
    print("Open Playlist loads the selected folder's song_list.txt.")
    print("Search and existing filters operate within the playlist; Arrange By remains available.")
    print("Clear removes the playlist filter and restores the previous sort.")
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except Exception as exc:
        print(f"PATCH NOT APPLIED: {exc}")
        print("No project source files were changed if validation failed before the backup/write stage.")
        raise SystemExit(1)
