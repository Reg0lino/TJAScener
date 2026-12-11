# TJAScener

A small Windows desktop utility for adding, replacing, or removing `SCENEPRESET` metadata in TJA chart files.

## Run it

1. Install Python 3.10 or newer. On Windows, make sure the Python installation includes **Tcl/Tk** (the standard python.org installer includes it).
2. Put the project files in your `TJAScener` folder.
3. Double-click `start_TJAScener.bat`, or run:

   ```powershell
   py -3 main.py
   ```

No third-party Python packages are required.

## Use it

1. Choose one `.tja` file or choose a folder. Folder scans include all subfolders.
2. The discovered files are selected by default. Use the checkmarks, Ctrl+click, Shift+click, Select All, or Select None to adjust the selection.
3. Choose one of the 31 scene presets, or choose **NONE — Remove SCENEPRESET**.
4. Review the summary and confirm before any file is changed.

`SCENEPRESET` is placed at the end of the shared metadata block, immediately before the blank separator (if present) and the first `COURSE:` line. The tool does not require a `GENRE:` line. It only edits the shared header before the first `COURSE:` and leaves course/chart data alone.

## Manage the available scene list

Open `scene_presets.py` and edit the `SCENE_PRESETS` dictionary near the top of the file.

- To remove a scene from the app, delete its dictionary entry.
- To add a scene, add a new `"CODE": "Description",` entry.
- The special **NONE** choice is built into the app and should not be added to the dictionary. It removes the `SCENEPRESET` line from the TJA header.

## Backups and safety

Before each actual modification, TJAScener creates a byte-for-byte backup next to the TJA file:

```text
song.tja
song.tja.bak
song.tja.bak.001
song.tja.bak.002
```

Existing backups are never overwritten. No backup is created when the file already has the requested result. If a file cannot be read, has no `COURSE:` header, changes after the review step, or cannot be safely backed up, it is not modified.

The program preserves the original encoding (including UTF-8/UTF-16 BOMs where present) and line-ending style when rewriting a file. It supports UTF-8 and CP932/Windows Japanese text, along with BOM-marked UTF-16/UTF-32.

## Tests

Run the built-in tests with:

```powershell
py -3 -m unittest discover -s tests -v
```

Or double-click `run_tests.bat`.
