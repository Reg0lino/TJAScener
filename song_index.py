"""Persistent incremental TJA song index and app-owned assignment activity log.

The index avoids reparsing every TJA on each application launch. A lightweight
filesystem walk compares each TJA's size and mtime_ns with SQLite. Only song
folders containing a new, changed, or deleted chart are reparsed.
"""
from __future__ import annotations

import hashlib
import json
import sqlite3
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path
from typing import Callable, Iterator

from tja_catalog import discover_tja_files, load_folder_genre_rules
from studio_data import scan_song_rows

Progress = Callable[[int, int, str], None]


class SongIndexStore:
    SCHEMA_VERSION = 4

    def __init__(self, database_path: Path | str) -> None:
        self.database_path = Path(database_path).expanduser()
        self.database_path.parent.mkdir(parents=True, exist_ok=True)
        with self._connection() as db:
            db.execute("PRAGMA journal_mode=WAL")
            db.executescript(
                """
                CREATE TABLE IF NOT EXISTS song_index_meta (
                    root TEXT PRIMARY KEY,
                    rules_signature TEXT NOT NULL DEFAULT '',
                    schema_version INTEGER NOT NULL DEFAULT 1,
                    last_scan_utc TEXT NOT NULL DEFAULT ''
                );
                CREATE TABLE IF NOT EXISTS song_index_files (
                    root TEXT NOT NULL,
                    path TEXT NOT NULL,
                    relative_folder TEXT NOT NULL,
                    size_bytes INTEGER NOT NULL,
                    mtime_ns INTEGER NOT NULL,
                    PRIMARY KEY(root, path)
                );
                CREATE INDEX IF NOT EXISTS idx_song_index_files_root_folder
                    ON song_index_files(root, relative_folder);
                CREATE TABLE IF NOT EXISTS song_index_rows (
                    root TEXT NOT NULL,
                    relative_folder TEXT NOT NULL,
                    song_id TEXT NOT NULL,
                    title TEXT NOT NULL,
                    data_json TEXT NOT NULL,
                    PRIMARY KEY(root, relative_folder),
                    UNIQUE(root, song_id)
                );
                CREATE INDEX IF NOT EXISTS idx_song_index_rows_root_title
                    ON song_index_rows(root, title);
                CREATE TABLE IF NOT EXISTS song_activity (
                    root TEXT NOT NULL,
                    song_id TEXT NOT NULL,
                    last_modified_utc TEXT NOT NULL,
                    last_modified_epoch REAL NOT NULL,
                    last_operation TEXT NOT NULL,
                    operation_count INTEGER NOT NULL DEFAULT 1,
                    last_output_paths_json TEXT NOT NULL DEFAULT '[]',
                    PRIMARY KEY(root, song_id)
                );
                CREATE TABLE IF NOT EXISTS song_activity_log (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    root TEXT NOT NULL,
                    song_id TEXT NOT NULL,
                    occurred_utc TEXT NOT NULL,
                    occurred_epoch REAL NOT NULL,
                    operation TEXT NOT NULL,
                    output_paths_json TEXT NOT NULL DEFAULT '[]'
                );
                CREATE INDEX IF NOT EXISTS idx_song_activity_log_root_song
                    ON song_activity_log(root, song_id, occurred_epoch DESC);
                """
            )

    @contextmanager
    def _connection(self) -> Iterator[sqlite3.Connection]:
        db = sqlite3.connect(self.database_path, timeout=20)
        db.row_factory = sqlite3.Row
        try:
            yield db
            db.commit()
        except Exception:
            db.rollback()
            raise
        finally:
            db.close()

    @staticmethod
    def _rules_signature(rules_path: Path | str | None) -> str:
        if rules_path is None:
            return "default:no-explicit-file"
        path = Path(rules_path).expanduser()
        if not path.is_file():
            return f"missing:{path}"
        try:
            return hashlib.sha1(path.read_bytes()).hexdigest()
        except OSError:
            stat = path.stat()
            return f"stat:{stat.st_size}:{stat.st_mtime_ns}"

    @staticmethod
    def _decode_rows(rows: list[sqlite3.Row]) -> list[dict]:
        decoded: list[dict] = []
        for row in rows:
            try:
                item = json.loads(row["data_json"])
            except (TypeError, ValueError):
                continue
            if isinstance(item, dict):
                decoded.append(item)
        return decoded

    def load(self, songs_root: Path | str) -> list[dict]:
        root = str(Path(songs_root).expanduser().resolve())
        with self._connection() as db:
            rows = db.execute(
                "SELECT data_json FROM song_index_rows WHERE root = ? ORDER BY title COLLATE NOCASE, relative_folder COLLATE NOCASE",
                (root,),
            ).fetchall()
            activity = db.execute(
                "SELECT song_id, last_modified_utc, last_modified_epoch FROM song_activity WHERE root = ?",
                (root,),
            ).fetchall()
        activity_map = {str(row["song_id"]): row for row in activity}
        result = self._decode_rows(rows)
        for item in result:
            # Upgrade prior cached catalog rows in memory. Older builds counted
            # COURSE sections and classified only BGMOVIE, so their persisted
            # status may be stale even when no TJA file changed. The actual TJA
            # references were already cached and let us derive the new status
            # without forcing a full scan or touching source files.
            video_references = item.get("videoReferences") or []
            has_video = any(str(value).strip() for value in video_references)
            has_scene = bool(str(item.get("scenePreset") or "").strip())
            item["backgroundStatus"] = "Video" if has_video else "Scene" if has_scene else "Unassigned"
            item.pop("chartCount", None)
            item.pop("difficulty", None)

            entry = activity_map.get(str(item.get("songId", "")))
            item["lastModifiedUtc"] = str(entry["last_modified_utc"]) if entry else ""
            item["lastModifiedEpoch"] = float(entry["last_modified_epoch"]) if entry else 0.0
        return result

    def refresh_chart_paths(
        self,
        songs_root: Path | str,
        chart_paths: list[str] | tuple[str, ...],
        rules_path: Path | str | None = None,
        progress: Progress | None = None,
    ) -> list[dict]:
        """Refresh only the song folders containing the supplied changed charts.

        All TJA files in each affected folder are reread to keep the song's
        aggregate metadata and difficulty variants coherent. Other folders are
        neither enumerated nor reparsed.
        """
        root_path = Path(songs_root).expanduser().resolve()
        if not root_path.is_dir():
            raise FileNotFoundError(f"Songs folder does not exist: {root_path}")
        root = str(root_path)

        affected_folders: dict[str, Path] = {}
        for raw_path in chart_paths or ():
            candidate = Path(str(raw_path)).expanduser().resolve()
            try:
                candidate.relative_to(root_path)
            except ValueError:
                continue
            if candidate.suffix.casefold() != ".tja" or not candidate.is_file():
                continue
            folder = candidate.parent
            relative_folder = folder.relative_to(root_path).as_posix()
            affected_folders[relative_folder] = folder

        if not affected_folders:
            return []

        all_paths: list[Path] = []
        current_stats: list[tuple[str, str, int, int]] = []
        for relative_folder, folder in sorted(affected_folders.items(), key=lambda item: item[0].casefold()):
            charts = sorted(
                (item for item in folder.iterdir() if item.is_file() and item.suffix.casefold() == ".tja"),
                key=lambda item: item.name.casefold(),
            )
            for chart in charts:
                try:
                    stat = chart.stat()
                except OSError:
                    continue
                resolved = chart.resolve()
                all_paths.append(resolved)
                current_stats.append((str(resolved), relative_folder, int(stat.st_size), int(stat.st_mtime_ns)))

        changed_rows: list[dict] = []
        if all_paths:
            changed_rows = scan_song_rows(
                root_path,
                rules_path,
                progress=(
                    (lambda current, total, name: progress(current, total, f"Refreshing assigned songs · {name}"))
                    if progress else None
                ),
                paths_override=all_paths,
            )

        rows_by_folder = {str(row.get("relativePath", "")): row for row in changed_rows}
        affected = sorted(affected_folders, key=str.casefold)
        with self._connection() as db:
            for start in range(0, len(affected), 500):
                batch = affected[start:start + 500]
                placeholders = ",".join("?" for _ in batch)
                parameters = (root, *batch)
                db.execute(
                    f"DELETE FROM song_index_rows WHERE root = ? AND relative_folder IN ({placeholders})",
                    parameters,
                )
                db.execute(
                    f"DELETE FROM song_index_files WHERE root = ? AND relative_folder IN ({placeholders})",
                    parameters,
                )
            db.executemany(
                "INSERT OR REPLACE INTO song_index_rows(root, relative_folder, song_id, title, data_json) VALUES(?,?,?,?,?)",
                [
                    (root, relative_folder, str(row.get("songId", "")), str(row.get("title", "")),
                     json.dumps(row, ensure_ascii=False, separators=(",", ":")))
                    for relative_folder, row in rows_by_folder.items()
                ],
            )
            db.executemany(
                "INSERT INTO song_index_files(root, path, relative_folder, size_bytes, mtime_ns) VALUES(?,?,?,?,?)",
                [(root, *item) for item in current_stats],
            )

        return changed_rows

    def sync(
        self,
        songs_root: Path | str,
        rules_path: Path | str | None = None,
        progress: Progress | None = None,
        *,
        force: bool = False,
    ) -> tuple[list[dict], dict[str, int | bool]]:
        root_path = Path(songs_root).expanduser().resolve()
        if not root_path.is_dir():
            raise FileNotFoundError(f"Songs folder does not exist: {root_path}")
        root = str(root_path)
        paths = discover_tja_files(root_path)
        rules_signature = self._rules_signature(rules_path)

        current_stats: list[tuple[str, str, int, int]] = []
        current_paths: set[str] = set()
        total = len(paths)
        for index, path in enumerate(paths, start=1):
            try:
                stat = path.stat()
            except OSError:
                continue
            abs_path = str(path.resolve())
            current_paths.add(abs_path)
            relative_folder = path.parent.resolve().relative_to(root_path).as_posix()
            current_stats.append((abs_path, relative_folder, int(stat.st_size), int(stat.st_mtime_ns)))
            if progress and (index % 200 == 0 or index == total):
                progress(index, total, f"Checking chart timestamps · {path.name}")

        with self._connection() as db:
            existing = db.execute(
                "SELECT path, relative_folder, size_bytes, mtime_ns FROM song_index_files WHERE root = ?",
                (root,),
            ).fetchall()
            existing_map = {
                str(row["path"]): (str(row["relative_folder"]), int(row["size_bytes"]), int(row["mtime_ns"]))
                for row in existing
            }
            meta = db.execute(
                "SELECT rules_signature, schema_version FROM song_index_meta WHERE root = ?",
                (root,),
            ).fetchone()
            cached_row_count = int(db.execute(
                "SELECT COUNT(*) FROM song_index_rows WHERE root = ?", (root,)
            ).fetchone()[0])

        current_map = {path: (folder, size, mtime) for path, folder, size, mtime in current_stats}
        changed_paths = {
            path for path, state in current_map.items()
            if path not in existing_map or existing_map[path] != state
        }
        deleted_paths = set(existing_map) - current_paths
        affected_folders = {current_map[path][0] for path in changed_paths}
        affected_folders.update(existing_map[path][0] for path in deleted_paths)
        rule_changed = bool(meta and meta["rules_signature"] != rules_signature)
        schema_changed = bool(meta and int(meta["schema_version"]) != self.SCHEMA_VERSION)
        initial_index = cached_row_count == 0 and bool(current_stats)
        full_reparse = force or rule_changed or schema_changed or initial_index
        if full_reparse:
            affected_folders.update(folder for _, folder, _, _ in current_stats)
            affected_folders.update(str(row["relative_folder"]) for row in existing)

        paths_by_folder: dict[str, list[Path]] = {}
        for abs_path, relative_folder, _, _ in current_stats:
            if relative_folder in affected_folders:
                paths_by_folder.setdefault(relative_folder, []).append(Path(abs_path))

        folders_to_parse = sorted(paths_by_folder, key=str.casefold)
        total_parse = sum(len(items) for items in paths_by_folder.values())
        changed_rows: list[dict] = []
        if folders_to_parse:
            all_affected_paths = [path for folder in folders_to_parse for path in paths_by_folder[folder]]
            changed_rows = scan_song_rows(
                root_path,
                rules_path,
                progress=(
                    (lambda current, _total, name: progress(current, total_parse, f"Reading changed charts · {name}"))
                    if progress else None
                ),
                paths_override=all_affected_paths,
            )

        rows_by_folder = {str(row.get("relativePath", "")): row for row in changed_rows}
        now_utc = datetime.now(timezone.utc).isoformat()
        with self._connection() as db:
            if full_reparse:
                db.execute("DELETE FROM song_index_rows WHERE root = ?", (root,))
            elif affected_folders:
                # Keep below SQLite's traditional 999-parameter limit on older
                # Python/SQLite builds when a large library has many song folders.
                affected = sorted(affected_folders)
                for start in range(0, len(affected), 500):
                    batch = affected[start:start + 500]
                    placeholders = ",".join("?" for _ in batch)
                    db.execute(
                        f"DELETE FROM song_index_rows WHERE root = ? AND relative_folder IN ({placeholders})",
                        (root, *batch),
                    )
            db.executemany(
                "INSERT OR REPLACE INTO song_index_rows(root, relative_folder, song_id, title, data_json) VALUES(?,?,?,?,?)",
                [
                    (root, relative_folder, str(row.get("songId", "")), str(row.get("title", "")),
                     json.dumps(row, ensure_ascii=False, separators=(",", ":")))
                    for relative_folder, row in rows_by_folder.items()
                ],
            )
            db.execute("DELETE FROM song_index_files WHERE root = ?", (root,))
            db.executemany(
                "INSERT INTO song_index_files(root, path, relative_folder, size_bytes, mtime_ns) VALUES(?,?,?,?,?)",
                [(root, *item) for item in current_stats],
            )
            db.execute(
                """INSERT INTO song_index_meta(root, rules_signature, schema_version, last_scan_utc)
                   VALUES(?,?,?,?) ON CONFLICT(root) DO UPDATE SET
                   rules_signature=excluded.rules_signature,
                   schema_version=excluded.schema_version,
                   last_scan_utc=excluded.last_scan_utc""",
                (root, rules_signature, self.SCHEMA_VERSION, now_utc),
            )

        rows = self.load(root_path)
        stats: dict[str, int | bool] = {
            "total_tja": len(current_stats),
            "total_songs": len(rows),
            "changed_tja": len(changed_paths),
            "deleted_tja": len(deleted_paths),
            "parsed_tja": total_parse,
            "reused_songs": max(0, len(rows) - len(rows_by_folder)),
            "from_cache": (
                len(changed_paths) == 0 and len(deleted_paths) == 0
                and not force and not rule_changed and not schema_changed
            ),
        }
        return rows, stats

    def record_activity(
        self,
        songs_root: Path | str,
        song_ids: list[str] | tuple[str, ...],
        *,
        operation: str = "Background assignment",
        output_paths: list[str] | tuple[str, ...] = (),
    ) -> dict[str, dict[str, object]]:
        root = str(Path(songs_root).expanduser().resolve())
        ids = list(dict.fromkeys(str(item) for item in song_ids if str(item)))
        if not ids:
            return {}
        outputs = [str(Path(item)) for item in output_paths if str(item)]
        outputs_json = json.dumps(outputs, ensure_ascii=False)
        now = datetime.now(timezone.utc)
        utc = now.isoformat()
        epoch = now.timestamp()
        with self._connection() as db:
            db.executemany(
                """INSERT INTO song_activity(root, song_id, last_modified_utc, last_modified_epoch, last_operation, operation_count, last_output_paths_json)
                   VALUES(?,?,?,?,?,1,?)
                   ON CONFLICT(root, song_id) DO UPDATE SET
                     last_modified_utc=excluded.last_modified_utc,
                     last_modified_epoch=excluded.last_modified_epoch,
                     last_operation=excluded.last_operation,
                     operation_count=song_activity.operation_count+1,
                     last_output_paths_json=excluded.last_output_paths_json""",
                [(root, song_id, utc, epoch, operation, outputs_json) for song_id in ids],
            )
            db.executemany(
                "INSERT INTO song_activity_log(root, song_id, occurred_utc, occurred_epoch, operation, output_paths_json) VALUES(?,?,?,?,?,?)",
                [(root, song_id, utc, epoch, operation, outputs_json) for song_id in ids],
            )
        return self.activity_for(root, ids)

    def activity_for(self, songs_root: Path | str, song_ids: list[str] | tuple[str, ...] | None = None) -> dict[str, dict[str, object]]:
        root = str(Path(songs_root).expanduser().resolve())
        query = "SELECT song_id, last_modified_utc, last_modified_epoch, last_operation, operation_count FROM song_activity WHERE root = ?"
        rows: list[sqlite3.Row] = []
        with self._connection() as db:
            if song_ids is None:
                rows = db.execute(query, [root]).fetchall()
            else:
                ids = list(dict.fromkeys(str(item) for item in song_ids if str(item)))
                if not ids:
                    return {}
                # Chunk large multi-song selections so batch operations remain
                # compatible with older SQLite builds' bound-variable limits.
                for start in range(0, len(ids), 500):
                    batch = ids[start:start + 500]
                    placeholders = ",".join("?" for _ in batch)
                    rows.extend(db.execute(query + f" AND song_id IN ({placeholders})", [root, *batch]).fetchall())
        return {
            str(row["song_id"]): {
                "lastModifiedUtc": str(row["last_modified_utc"]),
                "lastModifiedEpoch": float(row["last_modified_epoch"]),
                "lastOperation": str(row["last_operation"]),
                "operationCount": int(row["operation_count"]),
            }
            for row in rows
        }
