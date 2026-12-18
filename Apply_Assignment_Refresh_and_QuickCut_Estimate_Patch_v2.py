from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent


def require_once(source: str, needle: str, label: str) -> int:
    count = source.count(needle)
    if count != 1:
        raise RuntimeError(f"Expected one anchor for {label}; found {count}.")
    return source.index(needle)


def main() -> int:
    changes: dict[Path, str] = {}

    # 1) Targeted song-folder refresh: never walk the full Songs tree.
    path = ROOT / "song_index.py"
    source = path.read_text(encoding="utf-8")
    sync_anchor = "    def sync(\n"
    require_once(source, sync_anchor, "SongIndexStore.sync insertion point")
    method = '''    def refresh_chart_paths(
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

'''
    changes[path] = source.replace(sync_anchor, method + sync_anchor, 1)

    # 2) Run activity persistence and targeted refresh in the export worker.
    path = ROOT / "app_bridge.py"
    source = path.read_text(encoding="utf-8")
    signal_anchor = "    songsLoaded = Signal(str)\n    assetsLoaded = Signal(str)\n"
    require_once(source, signal_anchor, "StudioBridge song signal declarations")
    source = source.replace(
        signal_anchor,
        "    songsLoaded = Signal(str)\n    songsPatched = Signal(str)\n    assetsLoaded = Signal(str)\n",
        1,
    )

    completed_marker = '        elif kind == "export_apply":\n'
    start = source.find(completed_marker, source.find("def _worker_completed"))
    if start < 0:
        raise RuntimeError("Could not find the export_apply completion branch in app_bridge.py.")
    end_marker = "    def _queue_song_index_sync("
    end = source.find(end_marker, start)
    if end < 0:
        raise RuntimeError("Could not find the end of the export_apply completion branch in app_bridge.py.")
    new_branch = '''        elif kind == "export_apply":
            self._export_running = False
            token, result, refreshed_rows = result
            self._pending_exports.pop(str(token), None)
            updated_rows = result.get("updated", []) if isinstance(result, dict) else []
            updated_song_ids = list(dict.fromkeys(
                str(item.get("songId", "")) for item in updated_rows
                if isinstance(item, dict) and item.get("songId")
            ))
            if refreshed_rows:
                merged_rows = self._merge_song_local_metadata([dict(row) for row in refreshed_rows])
                replacement_by_id = {str(row.get("songId", "")): row for row in merged_rows}
                next_rows = []
                seen_ids = set()
                for row in self._song_rows_cache:
                    song_id = str(row.get("songId", ""))
                    replacement = replacement_by_id.get(song_id)
                    next_rows.append(replacement if replacement is not None else row)
                    if song_id:
                        seen_ids.add(song_id)
                for song_id, row in replacement_by_id.items():
                    if song_id and song_id not in seen_ids:
                        next_rows.append(row)
                self._song_rows_cache = next_rows
                self.songsPatched.emit(json.dumps(merged_rows, ensure_ascii=False, separators=(",", ":")))
            payload = json.dumps(result, ensure_ascii=False, separators=(",", ":"))
            self.exportApplyFinished.emit(payload)
            status = (
                f"Background assignments applied · {result.get('updatedCount', 0):,} TJA chart(s) updated · "
                f"{result.get('errorCount', 0):,} failed · {len(updated_song_ids):,} song(s) timestamped"
            )
            if result.get("catalogRefreshWarnings"):
                status += " · catalog refresh warning(s): " + "; ".join(result["catalogRefreshWarnings"])
            self._set_status(status)

'''
    source = source[:start] + new_branch + source[end:]

    # Replace the worker construction inside applyPreparedExport, not by a
    # brittle full-method text match.
    method_start = source.find("    def applyPreparedExport(")
    if method_start < 0:
        raise RuntimeError("Could not find StudioBridge.applyPreparedExport.")
    worker_start = source.find('        worker = ScanWorker(\n            "export_apply",', method_start)
    running_anchor = "        self._export_running = True\n"
    running_pos = source.find(running_anchor, worker_start)
    if worker_start < 0 or running_pos < 0:
        raise RuntimeError("Could not locate the export_apply worker setup in app_bridge.py.")
    worker_block = '''        songs_root = self._songs_root if self.songsConfigured else ""
        rules_path = self.rules_path

        def apply_task(progress):
            result = apply_prepared_export(prepared, progress)
            updated_rows = result.get("updated", []) if isinstance(result, dict) else []
            updated_song_ids = list(dict.fromkeys(
                str(item.get("songId", "")) for item in updated_rows
                if isinstance(item, dict) and item.get("songId")
            ))
            catalog_warnings = []
            if updated_song_ids and songs_root:
                try:
                    self._song_index.record_activity(
                        songs_root,
                        updated_song_ids,
                        operation="Background assignment",
                        output_paths=[str(item) for item in prepared.generated_paths],
                    )
                except Exception as exc:
                    catalog_warnings.append(f"Activity history could not be updated: {exc}")

            changed_chart_paths = [
                str(item.get("path", "")) for item in updated_rows
                if isinstance(item, dict) and item.get("path")
            ]
            refreshed_rows = []
            if songs_root and changed_chart_paths:
                try:
                    refreshed_rows = self._song_index.refresh_chart_paths(
                        songs_root,
                        changed_chart_paths,
                        rules_path,
                        progress=progress,
                    )
                    if not refreshed_rows:
                        catalog_warnings.append(
                            "TJA files were updated, but no affected song rows could be refreshed."
                        )
                except Exception as exc:
                    catalog_warnings.append(f"Affected song entries could not be refreshed: {exc}")

            if catalog_warnings:
                result["catalogRefreshWarnings"] = catalog_warnings
                result["summaryText"] = str(result.get("summaryText", "")) + (
                    "\\n\\nCATALOG REFRESH NOTE\\n" + "\\n".join(catalog_warnings)
                )
            return prepared.token, result, refreshed_rows

        worker = ScanWorker("export_apply", apply_task)
'''
    source = source[:worker_start] + worker_block + source[running_pos:]
    changes[path] = source

    # 3) Update only affected QML song rows, preserving the rest of both catalogs.
    path = ROOT / "qml" / "Main.qml"
    source = path.read_text(encoding="utf-8")
    assets_anchor = "        function onAssetsLoaded(rowsJson) {\n"
    require_once(source, assets_anchor, "QML asset signal handler")
    qml_handler = '''        function onSongsPatched(rowsJson) {
            const rows = window.parseRowsPayload(rowsJson, "Updated song records")
            if (rows === null || rows.length === 0) return
            const patchedRows = window.prepareSongRows(rows)
            const replacementById = Object.create(null)
            for (let i = 0; i < patchedRows.length; ++i)
                replacementById[String(patchedRows[i].songId)] = patchedRows[i]
            const nextCatalog = songCatalogRows.slice()
            const seenIds = Object.create(null)
            for (let i = 0; i < nextCatalog.length; ++i) {
                const id = String(nextCatalog[i].songId)
                const replacement = replacementById[id]
                if (replacement) nextCatalog[i] = replacement
                seenIds[id] = true
            }
            for (let i = 0; i < patchedRows.length; ++i) {
                const id = String(patchedRows[i].songId)
                if (!seenIds[id]) nextCatalog.push(patchedRows[i])
            }
            songCatalogRows = nextCatalog
            songSortedRowsCache = ({ "Song title": songCatalogRows })
            refreshSongResults()
        }
'''
    changes[path] = source.replace(assets_anchor, qml_handler + assets_anchor, 1)

    # 4) Replace source-bitrate math with an empirically anchored output model.
    path = ROOT / "quick_cut_chopper.py"
    source = path.read_text(encoding="utf-8")
    helper_anchor = "def _format_duration_label(seconds: float) -> str:\n"
    require_once(source, helper_anchor, "Quick-Cut duration helper")
    helper = '''def _estimate_output_size_range(
    width: int,
    height: int,
    frame_rate: int,
    duration_seconds: float,
) -> tuple[int, int, int]:
    """Estimate CRF 18 MP4 size from output resolution, FPS, and duration.

    The center estimate is anchored to an observed ~58 MiB render for one
    minute at 720p/30 FPS. Motion/detail changes CRF output substantially, so
    low/high bounds are intentionally broad rather than false precision.
    """
    output_width = max(2, int(width))
    output_height = max(2, int(height))
    fps = max(1, int(frame_rate))
    duration = max(0.0, float(duration_seconds))
    pixel_scale = (output_width * output_height) / float(1280 * 720)
    frame_scale = fps / 30.0
    nominal = (58.0 * 1024 * 1024) * pixel_scale * frame_scale * (duration / 60.0)
    low_bytes = max(256 * 1024, int(round(nominal * 0.70)))
    center_bytes = max(256 * 1024, int(round(nominal)))
    high_bytes = max(center_bytes, int(round(nominal * 1.35)))
    return low_bytes, center_bytes, high_bytes


'''
    source = source.replace(helper_anchor, helper + helper_anchor, 1)

    old_estimator = '''    used_source_duration: dict[int, float] = {}
    for segment in sequence:
        selected_index = int(segment["selectedSourceIndex"])
        used_source_duration[selected_index] = (
            used_source_duration.get(selected_index, 0.0) + float(segment["durationSeconds"])
        )
    estimated_input_bytes = 0.0
    for source_index, used_seconds in used_source_duration.items():
        source = selected_sources[source_index]
        source_duration = max(0.001, float(source["durationSeconds"]))
        estimated_input_bytes += int(source["sizeBytes"]) * min(1.0, used_seconds / source_duration)
    estimated_bytes = max(1_000_000, int(estimated_input_bytes * 1.35))
'''
    require_once(source, old_estimator, "Quick-Cut source-size estimator")
    source = source.replace(
        old_estimator,
        '''    estimated_low_bytes, estimated_bytes, estimated_high_bytes = _estimate_output_size_range(
        output_width, output_height, output_fps, total_duration
    )
''',
        1,
    )

    old_warning = '''        if estimated_bytes > free_bytes:
            warnings.append(
                f"Estimated output ({_human_size(estimated_bytes)}) exceeds available free space ({_human_size(free_bytes)})."
            )
        elif estimated_bytes > free_bytes * 0.80:
            warnings.append(f"Estimated output will use most of the available free space ({_human_size(free_bytes)} free).")
'''
    require_once(source, old_warning, "Quick-Cut free-space warning")
    source = source.replace(
        old_warning,
        '''        if estimated_high_bytes > free_bytes:
            warnings.append(
                f"Estimated output upper range ({_human_size(estimated_high_bytes)}) exceeds available free space ({_human_size(free_bytes)})."
            )
        elif estimated_high_bytes > free_bytes * 0.80:
            warnings.append(
                f"Estimated output upper range may use most of the available free space ({_human_size(free_bytes)} free)."
            )
''',
        1,
    )

    old_return = '''        "estimatedBytes": estimated_bytes,
        "estimatedSize": _human_size(estimated_bytes),
        "warnings": warnings,
'''
    require_once(source, old_return, "Quick-Cut preflight return fields")
    source = source.replace(
        old_return,
        '''        "estimatedBytes": estimated_bytes,
        "estimatedSize": _human_size(estimated_bytes),
        "estimatedLowBytes": estimated_low_bytes,
        "estimatedHighBytes": estimated_high_bytes,
        "estimatedSizeRange": f"{_human_size(estimated_low_bytes)}–{_human_size(estimated_high_bytes)}",
        "warnings": warnings,
''',
        1,
    )
    source = source.replace("    total_source_bytes = 0\n", "", 1)
    source = source.replace("        total_source_bytes += int(asset.size_bytes)\n", "", 1)
    changes[path] = source

    # 5) Display the estimate interval in the Quick-Cut review.
    path = ROOT / "qml" / "pages" / "QuickCutChopPage.qml"
    source = path.read_text(encoding="utf-8")
    old = 'Text { text: preflight ? preflight.estimatedSize + " (estimate)" : "—"; color: "#FFFFFF"; font.pixelSize: root.p(10); font.bold: true }'
    require_once(source, old, "Quick-Cut estimated-size label")
    changes[path] = source.replace(
        old,
        'Text { text: preflight ? (preflight.estimatedSizeRange || preflight.estimatedSize) + " (estimate)" : "—"; color: "#FFFFFF"; font.pixelSize: root.p(10); font.bold: true }',
        1,
    )

    # 6) Focused regression tests.
    test_dir = ROOT / "tests"
    init_path = test_dir / "__init__.py"
    if not init_path.exists():
        changes[init_path] = '"""TJAScener automated tests."""\n'

    test_path = test_dir / "test_quick_cut_estimate.py"
    if test_path.exists():
        raise RuntimeError(f"Refusing to overwrite existing test file: {test_path.relative_to(ROOT)}")
    changes[test_path] = '''from __future__ import annotations

import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from quick_cut_chopper import _estimate_output_size_range


class QuickCutEstimateTests(unittest.TestCase):
    def test_720p_one_minute_uses_the_observed_58_mib_reference(self):
        low, center, high = _estimate_output_size_range(1280, 720, 30, 60)
        observed = 58 * 1024 * 1024
        self.assertAlmostEqual(center, observed, delta=1)
        self.assertAlmostEqual(low, observed * 0.70, delta=1)
        self.assertAlmostEqual(high, observed * 1.35, delta=1)

    def test_estimate_scales_with_duration_and_pixel_count(self):
        _, base, _ = _estimate_output_size_range(1280, 720, 30, 60)
        _, double_duration, _ = _estimate_output_size_range(1280, 720, 30, 120)
        _, full_hd, _ = _estimate_output_size_range(1920, 1080, 30, 60)
        self.assertEqual(double_duration, base * 2)
        self.assertAlmostEqual(full_hd / base, 2.25, places=6)

    def test_estimate_scales_with_frame_rate(self):
        _, at_30, _ = _estimate_output_size_range(1280, 720, 30, 60)
        _, at_60, _ = _estimate_output_size_range(1280, 720, 60, 60)
        self.assertEqual(at_60, at_30 * 2)


if __name__ == "__main__":
    unittest.main()
'''

    test_path = test_dir / "test_song_index_targeted_refresh.py"
    if test_path.exists():
        raise RuntimeError(f"Refusing to overwrite existing test file: {test_path.relative_to(ROOT)}")
    changes[test_path] = '''from __future__ import annotations

import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from song_index import SongIndexStore


def write_chart(path: Path, title: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        f"TITLE:{title}\\nARTIST:Test Artist\\nGENRE:Rock\\nWAVE:audio.ogg\\nCOURSE:Oni\\n#START\\n0,\\n#END\\n",
        encoding="utf-8",
    )


class TargetedSongIndexRefreshTests(unittest.TestCase):
    def test_refreshes_only_affected_song_folder_without_full_tree_walk(self):
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            songs = base / "Songs"
            changed_folder = songs / "Pack" / "Song A"
            untouched_folder = songs / "Pack" / "Song B"
            changed_chart = changed_folder / "oni.tja"
            write_chart(changed_chart, "Song A")
            write_chart(changed_folder / "ura.tja", "Song A")
            write_chart(untouched_folder / "oni.tja", "Song B")

            index = SongIndexStore(base / "state" / "catalog.sqlite3")
            initial, _ = index.sync(songs)
            self.assertEqual(len(initial), 2)

            original = changed_chart.read_text(encoding="utf-8")
            changed_chart.write_text(
                original.replace("GENRE:Rock\\n", "GENRE:Rock\\nBGMOVIE:../../Visualizers/shared.mp4\\n"),
                encoding="utf-8",
            )

            with patch("song_index.discover_tja_files", side_effect=AssertionError("full Songs walk must not run")):
                refreshed = index.refresh_chart_paths(songs, [str(changed_chart)])

            self.assertEqual(len(refreshed), 1)
            self.assertEqual(refreshed[0]["title"], "Song A")
            self.assertEqual(refreshed[0]["backgroundStatus"], "Video")
            self.assertEqual(refreshed[0]["videoReferences"], ["../../Visualizers/shared.mp4"])

            cached = {row["title"]: row for row in index.load(songs)}
            self.assertEqual(set(cached), {"Song A", "Song B"})
            self.assertEqual(cached["Song A"]["backgroundStatus"], "Video")
            self.assertEqual(cached["Song B"]["backgroundStatus"], "Unassigned")

            rows_after_sync, stats = index.sync(songs)
            self.assertTrue(stats["from_cache"])
            self.assertEqual(stats["parsed_tja"], 0)
            self.assertEqual(len(rows_after_sync), 2)


if __name__ == "__main__":
    unittest.main()
'''

    test_path = test_dir / "test_assignment_refresh.py"
    if test_path.exists():
        raise RuntimeError(f"Refusing to overwrite existing test file: {test_path.relative_to(ROOT)}")
    changes[test_path] = '''from __future__ import annotations

import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


class AssignmentRefreshWiringTests(unittest.TestCase):
    def test_apply_completion_does_not_launch_full_catalog_scans(self):
        source = (ROOT / "app_bridge.py").read_text(encoding="utf-8")
        marker = '        elif kind == "export_apply":\\n'
        start = source.index(marker, source.index("def _worker_completed"))
        end = source.index("    def _queue_song_index_sync", start)
        branch = source[start:end]
        self.assertIn("songsPatched.emit", branch)
        self.assertNotIn("self.scanSongs(", branch)
        self.assertNotIn("self.scanVideos(", branch)

    def test_export_worker_performs_targeted_refresh(self):
        source = (ROOT / "app_bridge.py").read_text(encoding="utf-8")
        self.assertIn("self._song_index.refresh_chart_paths(", source)


if __name__ == "__main__":
    unittest.main()
'''

    # Compile every Python file and verify no unexpected overwrites before writing.
    for path, content in changes.items():
        if path.suffix == ".py":
            compile(content, str(path), "exec")

    for path, content in changes.items():
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(content, encoding="utf-8", newline="\n")

    print("TJAScener assignment-refresh / Quick-Cut estimate patch applied.")
    print("Updated:")
    for path in changes:
        print(f"  {path.relative_to(ROOT)}")
    print("\nRun focused tests:")
    print("  .venv\\Scripts\\python.exe -m unittest tests.test_quick_cut_estimate tests.test_song_index_targeted_refresh tests.test_assignment_refresh tests.test_quick_cut_chopper tests.test_quick_cut_sampling tests.test_song_index -v")
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except Exception as exc:
        print(f"PATCH FAILED: {exc}", file=sys.stderr)
        raise SystemExit(1)
