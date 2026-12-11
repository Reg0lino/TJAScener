# TJAScener Studio — Phase 4 functional foundation

This update adds persistent song indexing, app-owned activity timestamps, favorites, app-only metadata and tag storage, and reusable background assignment support to the Qt Studio. It does not modify the existing Tkinter application. It is an incremental patch intended for the existing `TJAScener-Qt-Studio-Phase2-RealLibrary` folder.

## Important behavior

- The song index is stored in the user's local application data as SQLite. Startup loads cached song rows first, then checks TJA file paths, sizes and nanosecond modification times in a background worker. Only song folders containing changed/new/deleted charts are reparsed. A full rebuild remains available from the maintenance action.
- The `Last Modified` arrangement is based only on TJAScener Studio activity (saved background plans, applied assignments, song tags and app-only metadata edits). It never uses Windows file modification times. A parser schema change triggers a one-time index refresh so older cached metadata cannot remain stale. It never uses Windows file modification timestamps. Untouched songs sort alphabetically after touched songs.
- Song scroll position is anchored by song ID through catalogue refreshes and arrangement changes. Selected song IDs and in-progress background selections remain active during the current Studio session; they are not restored as stale selections after closing the app.
- Favorites are stored separately in `favorites.json` under the user's local application data. Song and asset favorites are independent.
- Song tags and app-only title/artist/genre overrides are stored in a local SQLite database and do not alter TJA files. Video display names and tags remain in the VideoLibrary metadata database.
- `Music_Videos` under the configured VideoLibrary root is treated as an assignable Music Videos category, even if duration-based classification would otherwise call those items long-form sources. The same video may be assigned to multiple songs or multiple song versions.
- Short existing generated reels are automatically looped into a new song-length MP4 when assigned to a longer song. The selected source reel is not modified. Full music videos are not looped by default.
- Export remains staged: Configure saves a per-song plan; Build & Review renders required media and prepares a chart-by-chart preview; Apply writes approved TJA headers only after creating a byte-exact non-overwriting `.bak` for every changed chart.
- The existing scene hide/restore settings and scene screenshot resolver remain in place. Place screenshots in the parent TJAScener project's `assets\scenes` folder using the scene code as the filename, for example `MARIO.png` or `TOHO.jpg`.

## Install

1. Close TJAScener Studio.
2. Extract the patch ZIP directly into `C:\!CODE\TJAScener\TJAScener-Qt-Studio-Phase2-RealLibrary`.
3. Allow included files to overwrite. The patch intentionally does not include `genre_folder_rules.json`, so your custom folder classification rules are preserved.
4. Launch `Run-Studio.bat`.

The patch does not modify the older Tkinter application, original audio/video files, or TJA charts during installation.

## First launch after update

The previous song index will be populated if one exists. On the first run with this new SQLite index, Studio will perform an initial scan and create it. Subsequent launches load cached rows immediately and perform incremental checks in the background.

## Verification

Run the package tests from this folder with:

```powershell
.venv\Scripts\python.exe -m unittest discover -s tests -v
```
