TJASCENER VIDEO WORKSHOP - UPDATE 2.0.1
====================================

WHAT THIS ADDS
--------------
1. Video Assignment Workshop integrated into the main TJAScener window.
2. One-video-to-many-song assignment.
3. Sequential cycling or randomized balanced distribution of multiple videos.
4. Multi-select songs and videos (Ctrl/Shift, Select All, Select None).
5. Preview of all proposed BGMOVIE changes before writing.
6. Per-TJA byte-exact backups before every edit:
       chart.tja.bak
       chart.tja.bak.001
       chart.tja.bak.002
   Existing backups are never overwritten.
7. Separate relative BGMOVIE path calculated for every song folder.
8. Existing BGMOVIE assignments are preserved by default. Enable
   "Replace existing BGMOVIE assignments" to explicitly replace them.
9. Long-form source videos and two-minute source segments are excluded from
   the assignment picker. They remain visible in the Video Library.
10. Video Library display names (SQLite metadata only; source filenames remain
    untouched), bulk tag adding/replacement/clearing, multi-select, and sorting
    by duration, size, tags, collection, type, and name.
11. Thumbnail preview uses a real 16:9 display area. Assignment video rows
    show thumbnail images.
12. Song list shows title, artist, collection, approximate music genre, Taiko
    category and BGMOVIE status from the existing v3 TJA catalog scanner.

INSTALLATION
------------
1. Close TJAScener completely.
2. Extract this ZIP anywhere, for example to your Desktop.
3. Open PowerShell in the extracted folder.
4. Run the preview first:

   .\Install-VideoWorkshop.ps1 -ProjectRoot "C:\!CODE\TJAScener"

5. Review the files it says it will create/update. The preview makes no changes.
6. Apply the update:

   .\Install-VideoWorkshop.ps1 -ProjectRoot "C:\!CODE\TJAScener" -Apply

The installer copies the workshop modules to the TJAScener project root and
adds a Video Workshop button to main.py. It does not create .bak files for
Python or JSON application files. If the ZIP is extracted directly into the
project folder, files already in that destination are detected and skipped
rather than copied onto themselves. Existing tja_catalog.py and
genre_folder_rules.json files are left alone; the package copies them only
when they are missing, so your catalog and custom folder rules are not
overwritten. If main.py no longer matches the known TJAScener footer/import
anchors, the installer stops rather than guessing where to edit.

Backup policy: only TJA chart files receive .bak backups, and only when a
reviewed BGMOVIE assignment actually modifies them. Existing chart backups
are never overwritten; additional backups use .bak.001, .bak.002, and so on.

The existing VideoLibrary\Metadata\video_library.sqlite3 database is not
replaced. The updated library module adds a display_name column if the old
library database does not already have one; existing tags and thumbnail paths
remain in place.

LAUNCH
------
Launch TJAScener normally and click Video Workshop.

Standalone launchers are also available from the project root:

   python open_video_assignment.py
   python open_video_library.py

DEFAULT LOCATIONS
-----------------
Songs:  I:\YataiDON-Windows\Songs
Videos: I:\YataiDON-Windows\VideoLibrary

RECOMMENDED FIRST RUN
---------------------
1. Open Video Workshop.
2. Click Scan Songs + Videos. The scan is performed in a worker thread.
3. Confirm that the song list and video thumbnails are present.
4. Select one test song and one short video.
5. Leave Replace existing BGMOVIE unchecked.
6. Preview the assignment, then apply it to the test song.
7. Check the TJA folder for chart.tja.bak and confirm that BGMOVIE points to
   the central VideoLibrary file.
8. Test the song in YataiDON before doing a large batch.

ASSIGNMENT MODES
----------------
Same video for all selected songs:
  Requires exactly one selected video. Applies that video to every selected
  song that has no BGMOVIE header, unless replacement is enabled.

Cycle selected videos in order:
  Cycles through the selected videos in the order shown in the video list.
  If there are more songs than videos, the cycle repeats.

Random balanced distribution:
  Shuffles the selected videos, then cycles through the shuffled list. Counts
  assigned per video differ by no more than one when enough songs are selected.

SAFETY
------
- No TJA is edited during scanning or preview.
- Existing BGMOVIE lines are preserved unless the replacement checkbox is on.
- The first COURSE: line marks the end of the editable shared header. Chart
  commands after COURSE are not interpreted or modified by the header editor;
  the file is re-encoded using its detected original text encoding.
- The current file is checked again immediately before writing. If another
  process changed the TJA after preview, that TJA is skipped.
- A temporary file and protected backup are created before atomic replacement.
- Files with no COURSE: header, undecodable text, or unrepresentable path
  encodings are skipped rather than rewritten unsafely.
- The video database stores display names and tags; it does not rename, move,
  delete or rewrite video source files.
- Long-form videos and two-minute segments are filtered out of the song
  assignment picker automatically.

TESTS
-----
From this extracted package folder, run:

   python -m unittest discover -s tests -v

The automated tests cover header updates, UTF-8/UTF-16 BOM preservation,
backup naming and protection, stale-plan detection, relative paths, database
migration, display names and bulk tags. They do not replace a real YataiDON
playback test or a Windows GUI test.

DEPENDENCIES
------------
- Python 3.10 or later
- Tkinter (normally included with the Windows Python distribution)
- FFmpeg and FFprobe on PATH for thumbnail generation and media metadata
- No additional Python packages are required by this update.
