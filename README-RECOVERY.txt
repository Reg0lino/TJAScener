TJASCENER PREPARED REEL RECOVERY
================================

PURPOSE
-------
Find song-specific visualizer reels that were successfully rendered but not
written into their matching TJA files after an interrupted/closed batch.

This utility uses the song_id stored in each visualizer reel manifest. The ID
is calculated from the song folder's relative path using the same SHA-1 rule
as TJAScener's song catalog. It does not rely on title matching alone.

DEFAULT MODE IS REPORT ONLY
---------------------------
1. Extract these files into the TJAScener project root:
       recover_prepared_reels.py
       RECOVER-PREPARED-REELS.bat
       README-RECOVERY.txt
2. Run RECOVER-PREPARED-REELS.bat
3. It scans the default library folders:
       I:\YataiDON-Windows\Songs
       I:\YataiDON-Windows\VideoLibrary\Generated_Reels
4. It writes a CSV and TXT report beneath:
       VideoLibrary\Generated_Reels\Recovery_Reports
5. No TJA files are changed in this first run.

REVIEW THE REPORT
-----------------
Check the CSV/TXT for each reel's manifest song title, matched catalog title,
song_id, MP4 path, chart paths, and status.

Eligible status:
    READY_TO_ASSIGN

Potentially non-actionable statuses include:
    SONG_ID_NOT_FOUND
    DUPLICATE_MANIFESTS_FOR_SONG_ID
    MISSING_MP4
    NO_TJA_CHARTS_FOUND
    ALREADY_ASSIGNED_OR_EXISTING_ASSIGNMENT_PRESERVED

Only manifests with kind "visualizer_reel" are considered. Quick-Cut master
reels and other manifest types are ignored intentionally.

APPLY AFTER REVIEW
------------------
Only after the report looks correct, run:

    RECOVER-PREPARED-REELS.bat --apply

The utility regenerates the report, then asks you to type APPLY. It only adds
BGMOVIE to TJA charts with no existing BGMOVIE or SCENEPRESET assignment.
Existing assignments are left untouched; it never replaces them.

Before each changed TJA is replaced, the original bytes are saved to:
    <chart>.tja.bak
or the next unused numbered .bak.001, .bak.002, etc.

The MP4 and manifest are never moved or modified. No rendering is performed.
After a successful write, re-open TJAScener and rescan Songs to refresh its
catalog status. You can then review the resulting BGMOVIE references.

CUSTOM LIBRARY LOCATIONS
------------------------
If your folders are different, pass them as arguments, for example:

    RECOVER-PREPARED-REELS.bat --songs-root "I:\YataiDON-Windows\Songs" --video-root "I:\YataiDON-Windows\VideoLibrary"

You can also run the Python script directly with:
    .venv\Scripts\python.exe recover_prepared_reels.py --help

SAFETY
------
- Report-only unless --apply is specified and the user types APPLY.
- Uses song_id matching, not filename guessing.
- Duplicate manifest IDs are marked ambiguous and skipped.
- Missing MP4s and missing/unknown song IDs are skipped.
- Existing BGMOVIE and SCENEPRESET entries are preserved.
- Uses TJAScener's byte-exact backup and atomic write implementation.
