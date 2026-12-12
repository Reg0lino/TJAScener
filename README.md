# TJAScener Studio — Phase 4 functional foundation

This update adds persistent song indexing, app-owned activity timestamps, favorites, app-only metadata and tag storage, and reusable background assignment support to the Qt Studio. It does not modify the existing Tkinter application. It is an incremental patch intended for the existing `TJAScener-Qt-Studio-Phase2-RealLibrary` folder.

## Important behavior

- The song index is stored in the user's local application data as SQLite. Startup loads cached song rows first, then checks TJA file paths, sizes and nanosecond modification times in a background worker. Only song folders containing changed/new/deleted charts are reparsed. A full rebuild remains available from the maintenance action.
- The `Last Modified` arrangement is based only on TJAScener Studio activity (saved background plans, applied assignments, song tags and app-only metadata edits). It never uses Windows file modification timestamps. Untouched songs sort alphabetically after touched songs.
- Song scroll position is anchored by song ID through catalogue refreshes and arrangement changes. Selected song IDs and in-progress background selections remain active during the current Studio session; they are not restored as stale selections after closing the app.
- Favorites are stored separately in `favorites.json` under the user's local application data. Song and asset favorites are independent.
- Song tags and app-only title/artist/genre overrides are stored in a local SQLite database and do not alter TJA files. Video display names and tags remain in the VideoLibrary metadata database.
- `Music_Videos` under the configured VideoLibrary root is treated as an assignable Music Videos category, even if duration-based classification would otherwise call those items long-form sources. The same video may be assigned to multiple songs or multiple song versions.
- Video assignments support a start offset, trimming longer footage to the song duration, and looping shorter remaining footage. A song-specific prepared copy is created only when needed; the reusable VideoLibrary master is never modified.
- Export is a three-stage workflow: configure the assignment, review and uncheck the exact selected songs and source assets, then build backgrounds. The final chart-by-chart TJA review is a separate explicit write step. No TJA is changed during generation or when the build is cancelled.
- Background generation can be cancelled while FFmpeg is active. The active render is terminated and incomplete output is removed; completed media files remain in `Generated_Reels` for reuse.
- Quick-Cut fills its output canvas by zooming and center-cropping to the selected aspect ratio. It preserves source proportions and never stretches 4:3 footage. Its progress display distinguishes encoding from MP4 finalization.
- The existing scene hide/restore settings and scene screenshot resolver remain in place. Place screenshots in the parent TJAScener project's `assets\scenes` folder using the scene code as the filename, for example `MARIO.png` or `TOHO.jpg`.

## Install

1. Close TJAScener Studio.
2. Extract the master patch ZIP directly into `C:\!CODE\TJAScener` (the project root).
3. Allow included files to overwrite. The patch does not include `genre_folder_rules.json`, so your custom folder classification rules are preserved.
4. Launch `Run-Studio.bat`.

The patch does not modify the older Tkinter application, original audio/video files, or TJA charts during installation.

## First launch after update

The previous song index will be populated if one exists. On the first run with this new SQLite index, Studio will perform an initial scan and create it. Subsequent launches load cached rows immediately and perform incremental checks in the background.

## Verification

Run the package tests from this folder with:

```powershell
.venv\Scripts\python.exe -m unittest discover -s tests -v
```
