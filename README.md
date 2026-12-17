# TJAScener Studio

TJAScener Studio is a Windows desktop application for browsing TJA song libraries and preparing background video or scene assignments for YataiDON-style rhythm-game charts.

The current application is built with **Python, PySide6, and Qt Quick/QML**. It scans existing song and video libraries in place, prepares background media with FFmpeg, and separates media generation from the final TJA write operation.

The top-level workspaces are **Studio**, **Video Chop**, and **Settings**. Studio contains the song browser and the asset browser; **Scenes**, **Visualizers**, **Generated Reels**, and **Music Videos** are tabs inside the Studio asset browser.

> **Current build:** Phase 4 Functional Foundation  
> **Build date:** 2026-12-12  
> **Repository:** [Reg0lino/TJAScener](https://github.com/Reg0lino/TJAScener)  
>
> This repository is an actively developed project. It does not currently provide a packaged Windows installer.

## What it does

### TJA song library

- Recursively scans the configured Songs folder for `.tja` files.
- Groups all TJA charts in the same song folder as one song target. Background assignments are applied to the chart files in that folder, not separately to each `COURSE` section.
- Reads common TJA header fields, including title, artist/subtitle, genre, BPM, WAVE, BGMOVIE, and SCENEPRESET.
- Supports UTF-8 and common BOM encodings, with CP932 decoding for Japanese TJA files.
- Uses an explicit TJA `GENRE` value first. When it is absent, optional folder-name rules can supply a genre fallback.
- Shows whether a song currently has a video background, a scene preset, or no background assignment. A valid BGMOVIE assignment takes precedence over a scene assignment in the status display.
- Provides list and folder-tree browsing, search, status/genre filters, sorting, and song details.
- Uses a persistent SQLite song index. It checks chart paths, file sizes, and modification timestamps and reparses affected song folders rather than rebuilding every song record on every launch.

### Song metadata and favorites

- Song tags are stored locally. Title, artist, and declared genre edits write directly to every TJA chart file in the song folder, with a non-overwriting numbered `.tja.bak` backup for each changed file.
- TJAScener App Favorites are independent of game favorites.
- The Game Favorites importer reads `Songs/14 Favorites/song_list.txt` from the configured Songs folder. It is read-only, supports UTF-8 and CP932, and reports matched, unmatched, malformed, and ambiguous entries. It does not modify YataiDON's favorites file.
- Video display names and tags are maintained as library metadata; source video filenames are not renamed by these edits.

### Background asset library

The Studio asset browser provides separate views for:

- **Scenes** — scene preset codes and available scene screenshots.
- **Visualizers** — reusable visualizer clips and segments.
- **Generated Reels** — previously rendered TJAScener reels.
- **Music Videos** — full-length video sources.

The video library can be searched, filtered, sorted, and rescanned. Local metadata and generated thumbnails support the browsing experience.

### Background assignment workflow

The assignment workflow supports four background types:

1. **Visualizer reel** — render a new silent MP4 from selected visualizer clips.
2. **Existing generated reel** — reuse a reel already in the Generated Reels library.
3. **Full music video** — use an existing full-length video.
4. **Scene preset** — assign a SCENEPRESET code without rendering a video.

The export process is deliberately staged:

1. Configure the background type and options.
2. Review the selected songs and source assets; remove anything that should not be included.
3. Build and review the required background media.
4. Review the chart-by-chart TJA changes.
5. Explicitly apply the approved TJA changes.

Building media does not itself write TJA files. Applying the final chart changes creates a byte-exact backup for each TJA file that is actually changed. The backup uses `.tja.bak`, then the next available numbered suffix such as `.tja.bak.001`; existing backups are not overwritten.

Background generation can be cancelled. The active FFmpeg render is stopped and its incomplete output is removed. Completed media from earlier steps are retained, and TJA files remain untouched until the explicit apply step.

#### Visualizer reel output: shared or per song

Visualizer Reel mode has two output strategies:

- **One shared reel for all selected songs** — the default storage-saving option. TJAScener renders one MP4 for the assignment group and assigns that same file to every selected song. When song audio duration is selected, the shared reel target is the longest readable TJA-referenced audio duration in the group. No separate song-length copies are rendered for the other songs.
- **One separate reel per song** — renders a unique MP4 for each selected song, using that song's own audio duration (or the configured fixed duration).

For either strategy, the clip sequence can use selection order or semi-randomized variety. Clips are added until the target duration is reached. If the selected footage is shorter than the target, the sequence repeats. If the target is reached before all selected clips are needed, later clips in the selection are not included in that render.

When audio-duration targeting is enabled, TJAScener reads the actual audio file referenced by the TJA `WAVE:` header where possible. A fixed fallback duration is available for songs whose audio duration cannot be read or when a fixed target is preferred.

#### Timing existing videos

For existing generated reels and full music videos, assignment options include video start offset, trim-to-song-duration, and looping shorter footage where applicable. Offset adjustment is frame-based. A positive offset skips the beginning of the source. A negative offset creates a held-frame pre-roll; an optional fade-in can fade up from black. Source videos are not modified. Song-specific prepared copies are made only when the selected timing/trim/loop options require them.

YataiDON controls the gameplay-screen lifetime of the background video. A shared video may therefore continue into a shorter song's results transition until the game screen unloads.

### Video Chop tools

The **Video Chop** workspace contains two tools.

#### Long Video Chop

- Splits one long source video into fixed-length MP4 segments.
- Supports 480p, 720p, and 1080p output choices.
- Removes source audio from the generated clips.
- Preserves the source frame rate and uses a high-quality H.264 output.
- Creates a collection folder and a collection manifest. It checks the destination and estimates output storage before processing.

#### Quick-Cut Chop

- Uses selected items from **Studio → Visualizers** as source material. Generated Reels and Music Videos are not accepted as Quick-Cut inputs.
- Divides every selected source into randomized, non-overlapping sections. The default cut range is 1–5 seconds; the controls allow a range from 1 to 30 seconds.
- Interleaves the shuffled sections from different sources, avoiding consecutive cuts from the same source whenever possible.
- Retains all usable source footage rather than silently dropping short remainders.
- Produces **one silent MP4 montage**, not a folder of tiny intermediate videos.
- Supports Source quality, 1080p, 720p, and 480p output. It does not upscale smaller sources.
- Estimates storage requirements and warns when the planned output may use or exceed the available free space.
- Writes a manifest describing the render and its source segments.

Both tools use FFmpeg locally. The original source files are not modified.

## Prepared-reel recovery utility

The repository includes a standalone recovery utility:

- `RECOVER-PREPARED-REELS.bat`
- `recover_prepared_reels.py`
- `README-RECOVERY.txt`

It is **not yet an integrated Storage & Recovery tab**.

The utility is report-only by default. It scans visualizer-reel manifests in `VideoLibrary/Generated_Reels`, uses the stored song ID to find the corresponding song folder, and reports which TJA charts are ready to receive a BGMOVIE reference. It does not rely on title matching alone.

To apply a reviewed report, run the batch file with `--apply`. The utility regenerates the report and requires the user to type `APPLY` before it writes TJA changes. Existing BGMOVIE and SCENEPRESET assignments are preserved, and each changed chart is backed up.

**Recovery limitation:** the current utility is designed for song-specific visualizer-reel manifests with one `song_id`. It does not yet automatically restore shared multi-song reels, Quick-Cut master reels, or arbitrary unassigned MP4 files. Quick-Cut manifests and other non-visualizer manifest types are intentionally ignored.

The planned in-app storage tools for identifying unused reels, reviewing them, staging them in quarantine, restoring them, and permanently deleting explicitly selected items are not part of this build.

## Requirements

- Windows
- Python 3.13 (64-bit recommended; the setup script uses `py -3.13` when the Python launcher is available)
- FFmpeg and FFprobe available on `PATH` for video processing and media-duration probing
- Internet access on first setup to install Python dependencies

The Python dependency is:

```text
PySide6 >= 6.12, < 6.13
```

## Install and launch

1. Clone or download this repository into a folder of your choice.
2. Make sure Python 3.13 is installed and available through the Windows Python launcher (`py -3.13`).
3. Make sure FFmpeg and FFprobe are installed and available on `PATH` for video features.
4. Run `Run-Studio.bat`.

On first launch, the batch file calls `Install-QtStudio.ps1`. The setup script creates a project-local `.venv` and installs the required Python dependency. Later launches use that environment directly.

In Studio, open **Settings** and select the correct Songs and VideoLibrary folders for your system. The project does not require the libraries to be stored at the example/default paths in the source code.

## Run tests

From the project root, run:

```powershell
.venv\Scripts\python.exe -m unittest discover -s tests -v
```

The test suite covers catalog parsing, indexing, metadata/favorites, export planning, TJA backup behavior, video reel generation, video timing, chopping, recovery reporting, and selected QML structure.

## Data and file safety

- Song and video libraries are scanned in place. The app does not rename original song or video files as part of indexing.
- Song tags, app-only metadata overrides, favorites, and the song index are stored in the user's local application-data area.
- Video-library metadata and thumbnails are stored with the configured VideoLibrary data.
- Generated video output is written under the configured VideoLibrary, including `Generated_Reels` for generated visualizer and Quick-Cut reels.
- TJA files are written only in the explicit apply stage, after review and backup creation.
- Recovery is report-only unless the user requests apply and confirms it.
- The current recovery utility does not delete generated videos.

## Project status

TJAScener Studio is under active development. The Qt Studio is the current application direction. The older Tkinter prototype is not the application launched by `Run-Studio.bat`.
