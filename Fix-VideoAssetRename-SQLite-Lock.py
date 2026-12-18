from __future__ import annotations

import ast
import os
import re
import shutil
import sys
import tempfile
from datetime import datetime
from pathlib import Path


TARGET = Path(__file__).resolve().parent / "video_asset_rename.py"
BACKUP_DIR = Path(__file__).resolve().parent / "BAK" / "Repository-Backups"


def main() -> int:
    if not TARGET.is_file():
        raise FileNotFoundError(f"Could not find {TARGET.name} beside this script.")

    original = TARGET.read_text(encoding="utf-8")
    updated = original

    replacements = [
        (
            "import sqlite3\n",
            "",
            "remove direct sqlite3 import",
        ),
        (
            "    database = index.database_path\n    rows: dict[str, dict[str, Any]] = {}\n    with sqlite3.connect(database, timeout=30) as connection:\n        connection.row_factory = sqlite3.Row\n",
            "    rows: dict[str, dict[str, Any]] = {}\n    with index._connection() as connection:\n",
            "use VideoLibraryIndex managed connection and row factory",
        ),
        (
            "        connection.commit()\n\n\ndef _remap_favorites(",
            "\n\ndef _remap_favorites(",
            "remove redundant manual commit",
        ),
    ]

    for old, new, description in replacements:
        count = updated.count(old)
        if count != 1:
            raise RuntimeError(
                f"Preflight failed for '{description}': expected exactly one match, found {count}. "
                "No source files were changed."
            )
        updated = updated.replace(old, new, 1)

    if "sqlite3." in updated or re.search(r"^import sqlite3$", updated, re.MULTILINE):
        raise RuntimeError("Preflight found remaining direct sqlite3 usage; no source files were changed.")

    ast.parse(updated, filename=str(TARGET))
    if updated == original:
        raise RuntimeError("The source already appears to contain this fix; nothing was changed.")

    BACKUP_DIR.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now().strftime("%Y%m%d-%H%M%S-%f")
    backup = BACKUP_DIR / f"video_asset_rename.py.{stamp}.bak"
    shutil.copy2(TARGET, backup)

    fd, temporary_name = tempfile.mkstemp(
        prefix=".video_asset_rename.", suffix=".tmp", dir=TARGET.parent
    )
    temporary = Path(temporary_name)
    try:
        with os.fdopen(fd, "w", encoding="utf-8", newline="\n") as handle:
            handle.write(updated)
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(temporary, TARGET)
    except Exception:
        try:
            temporary.unlink(missing_ok=True)
        except OSError:
            pass
        raise

    print("PATCH APPLIED")
    print(f"Updated: {TARGET}")
    print(f"Backup:  {backup}")
    print("SQLite index access now uses VideoLibraryIndex._connection(), which commits/rolls back and closes the handle.")
    print("No video files, thumbnails, manifests, TJA files, or library databases were modified by this patch script.")
    print("Next: run the focused rename tests shown in the instructions.")
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except Exception as exc:
        print(f"PATCH NOT APPLIED: {exc}", file=sys.stderr)
        raise SystemExit(1)
