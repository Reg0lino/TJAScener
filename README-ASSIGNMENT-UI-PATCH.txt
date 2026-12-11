TJAScener Video Assignment UI Patch
===================================

Replace these two files in the TJAScener project root:

  video_assignment_window.py
  video_library.py

Installation
------------
1. Close TJAScener completely.
2. Extract this ZIP into C:\!CODE\TJAScener.
3. Allow the two files above to be replaced.
4. Reopen TJAScener and open Video Workshop.
5. Click Scan Songs + Videos again.

No installer is required. No .bak files are created by this patch. It does not
modify any TJA files, videos, SQLite database, tja_catalog.py, genre rules, or
main.py. The normal TJA .bak files are still created only when you confirm and
apply a BGMOVIE change.

What changed
------------
- The assignment window starts at a size fitted to the current display, remains
  resizable, is no longer marked as a transient dialog, and has a Maximize button.
- The assignment mode and Review & Apply controls are reserved at the bottom of
  the window so the expanding song/video lists cannot push them off-screen.
- Song and video rows now have visible checkbox markers. Clicking the marker
  toggles that row; Ctrl/Shift selection and Select All/Select None remain.
- Song artist display prefers the TJA ARTIST header. If absent, it reads the
  TJA SUBTITLE field (including removal of --, ++, or '/ ' display prefixes)
  as a labelled SUBTITLE fallback. The details line identifies the source.
- The video picker now includes two-minute Segment clips, including the
  Punk_Hardcore chunks. Long-form source originals remain excluded.
- A TYPE column distinguishes normal clips from two-minute segments. Note that
  YataiDON does not loop videos, so a two-minute segment can end before a song.
