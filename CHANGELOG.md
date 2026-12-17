# Changelog

This file records the major features present in the public TJAScener Studio repository. Dates follow the repository's published commit history. The project has not yet adopted semantic version tags; the build label is maintained in `VERSION.txt`.

## 2026-12-17 — Consolidated Studio navigation and assignment controls

- Wired the consolidated Video Chop workspace through its mode selector, keeping both Long Video Chop and Quick-Cut Chop accessible.

### Changed

- Simplified the top-level navigation to **Studio**, **Video Chop**, and **Settings**. The song browser and all background asset categories remain available inside Studio.
- Removed the duplicate Library and Scenes workspace pages. Existing saved navigation state is migrated: Library and Scenes reopen in Studio, while the former Video Chopper page maps to Video Chop.
- Made scene and background-video clearing individual song actions from the song cards and metadata editor; these actions do not follow batch selection.
- Added visible scene/video assignment details, asset-card folder access, and persisted gallery thumbnail sizing without rescanning or regenerating previews.
- Updated song Title, Artist, and declared Genre editing to write directly to the song folder's TJA chart files with numbered backups.

## 2026-12-12 — Studio expansion

### Added

- **Quick-Cut Chop:** introduced randomized, frame-aligned cuts from selected Visualizer sources, interleaved into one silent montage. Added configurable cut-length range, output resolution choices, storage preflight estimates, render progress/cancellation, and a source-segment manifest.
- **Shared Visualizer Reel output:** added an explicit choice between one shared MP4 for the selected assignment group and one unique reel per song. Shared output is the default and targets the longest selected song's readable audio duration when audio-duration targeting is enabled.
- **YataiDON Game Favorites:** added a read-only importer for `Songs/14 Favorites/song_list.txt`, including CP932 support and a report of matched, unmatched, malformed, and ambiguous entries.
- **Song Folder Tree:** added a folder-tree browsing mode alongside the song list, keeping a song folder as one assignment target.
- **Prepared-reel recovery utility:** added the standalone `RECOVER-PREPARED-REELS.bat` launcher and `recover_prepared_reels.py` report-first recovery workflow. Applying assignments requires `--apply` and an explicit `APPLY` confirmation.
- Added the associated tests for Quick-Cut, shared/per-song Visualizer output, Game Favorites, folder-tree behavior, recovery reports, and QML interaction/structure.

### Changed

- Expanded the assignment dialog to explain reel output count and duration behavior before generation.
- Improved song/asset selection controls, selection summaries, and the folder-tree song inspector.
- Updated the Video Chop workspace to provide direct access to Long Video Chop and Quick-Cut Chop.
- Refined export planning and cancellation handling so completed media is retained, incomplete active output is cleaned up, and TJA writes remain a separate reviewed step.
- Updated TJA catalog handling and song-index integration for the expanded browsing and assignment workflows.

## 2026-12-11 — Qt Studio baseline

- Established the PySide6 / Qt Quick Studio application as the current UI.
- Added the Studio, Library, Scenes, Video Chop, and Settings workspaces.
- Added recursive TJA catalog scanning and VideoLibrary indexing.
- Added scene preset browsing, visualizer/generated-reel/music-video asset categories, and background assignment preparation.
- Added persistent song indexing, local song tags and metadata overrides, favorites, and video-library metadata.
- Added staged background export and reviewed TJA update behavior with non-overwriting chart backups.
- Added the Windows launcher and project-local Python environment setup scripts.

## Current limitations

The following items are planned or remain outside the current integrated UI:

- An in-app **Storage & Recovery** tab for inventorying generated reels and comparing them with active TJA `BGMOVIE` references.
- Reviewable quarantine staging, restore, and explicit permanent deletion for unused generated reels.
- Automatic recovery support for shared multi-song reel manifests in the standalone recovery utility.

The current recovery script handles per-song visualizer-reel manifests only. It does not delete videos, and it does not currently recover shared multi-song or Quick-Cut reels.
