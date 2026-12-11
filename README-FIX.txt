TJAScener Video Assignment GUI Fix
=================================

This is a targeted fix for two Tkinter startup errors:
1. TclError: Layout Workshop.VideoTreeview not found
2. AttributeError: VideoAssignmentWindow has no attribute 'progress'

Install:
1. Close TJAScener completely.
2. Extract these two .py files directly into C:\!CODE\TJAScener.
3. Allow Windows to replace the existing files.
4. Launch TJAScener normally and click Video Workshop.

The patch changes only the assignment-window UI module and standalone launcher.
It does not modify TJA files, video files, the SQLite video library, catalog
rules, or main.py. No .bak files are created for Python modules.

Validation performed:
- Python compile check passed.
- All 21 automated tests passed.
- Tkinter GUI smoke test under a virtual display passed: the assignment window,
  video Treeview, and progress bar all initialized successfully.

The real Windows scan and YataiDON playback still need to be tested on the
user's PC.
