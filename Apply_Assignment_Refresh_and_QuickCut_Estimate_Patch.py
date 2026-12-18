from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent


def replace_once(path: Path, old: str, new: str, label: str) -> str:
    text = path.read_text(encoding="utf-8")
    count = text.count(old)
    if count != 1:
        raise RuntimeError(f"Expected one patch anchor for {label} in {path.relative_to(ROOT)}, found {count}.")
    return text.replace(old, new, 1)


def main() -> int:
    changes: dict[Path, str] = {}

    # 1) Add targeted song-folder refresh support to the persistent TJA index.
    path = ROOT / "song_index.py"
    anchor = "    def record_activity(\n"
    insertion = '''    def refresh_chart_paths(
        self,
        songs_root: Path | str,
        chart_paths: list[str] | tuple[str, ...],
        rules_path: Path | str | None = None,
        progress: Progress | None = None,
    ) -> list[dict]:
        """Refresh only song folders containing the supplied changed charts.

        Every TJA in each affected song folder is reread so its aggregate song
        metadata remains coherent. Unrelated folders are neither walked nor
        reparsed, and their cached index rows remain untouched.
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
            for chart in sorted(
                (item for item in folder.iterdir() if item.is_file() and item.suffix.casefold() == ".tja"),
                key=lambda item: item.name.casefold(),
            ):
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
    current = path.read_text(encoding="utf-8")
    if current.count(anchor) != 1:
        raise RuntimeError("Could not locate the SongIndexStore.record_activity insertion point.")
    changes[path] = current.replace(anchor, insertion + anchor, 1)

    # 2) Add an incremental song-row signal and run TJA index refresh in the worker.
    path = ROOT / "app_bridge.py"
    current = path.read_text(encoding="utf-8")
    old_signal = "    songsLoaded = Signal(str)\n    assetsLoaded = Signal(str)\n"
    new_signal = "    songsLoaded = Signal(str)\n    songsPatched = Signal(str)\n    assetsLoaded = Signal(str)\n"
    if current.count(old_signal) != 1:
        raise RuntimeError("Could not locate the StudioBridge song signal declarations.")
    current = current.replace(old_signal, new_signal, 1)

    old_branch = '''        elif kind == "export_apply":
            self._export_running = False
            token, result = result
            prepared = self._pending_exports.pop(str(token), None)
            updated_rows = result.get("updated", []) if isinstance(result, dict) else []
            updated_song_ids = list(dict.fromkeys(
                str(item.get("songId", "")) for item in updated_rows
                if isinstance(item, dict) and item.get("songId")
            ))
            if updated_song_ids and self.songsConfigured:
                output_paths = [str(path) for path in (prepared.generated_paths if prepared else [])]
                self._song_index.record_activity(
                    self._songs_root,
                    updated_song_ids,
                    operation="Background assignment",
                    output_paths=output_paths,
                )
            payload = json.dumps(result, ensure_ascii=False, separators=(",", ":"))
            self.exportApplyFinished.emit(payload)
            self._set_status(
                f"Background assignments applied · {result.get('updatedCount', 0):,} TJA chart(s) updated · "
                f"{result.get('errorCount', 0):,} failed · {len(updated_song_ids):,} song(s) timestamped"
            )
            if self.songsConfigured and not self._song_scanning:
                self.scanSongs()
            if self.videosConfigured and not self._video_scanning:
                self.scanVideos()
'''
    new_branch = '''        elif kind == "export_apply":
            self._export_running = False
            token, result = result
            prepared = self._pending_exports.pop(str(token), None)
            updated_rows = result.get("updated", []) if isinstance(result, dict) else []
            updated_song_ids = list(dict.fromkeys(
                str(item.get("songId", "")) for item in updated_rows
                if isinstance(item, dict) and item.get("songId")
            ))
            refreshed_rows = [dict(row) for row in result.pop("_refreshedSongRows", []) if isinstance(row, dict)]
            if refreshed_rows:
                merged_rows = self._merge_song_local_metadata(refreshed_rows)
                replacement_by_id = {str(row.get("songId", "")): row for row in merged_rows}
                self._song_rows_cache = [
                    replacement_by_id.get(str(row.get("songId", "")), row)
                    for row in self._song_rows_cache
                ]
                self.songsPatched.emit(json.dumps(merged_rows, ensure_ascii=False, separators=(",", ":")))
            payload = json.dumps(result, ensure_ascii=False, separators=(",", ":"))
            self.exportApplyFinished.emit(payload)
            status = (
                f"Background assignments applied · {result.get('updatedCount', 0):,} TJA chart(s) updated · "
                f"{result.get('errorCount', 0):,} failed · {len(updated_song_ids):,} song(s) timestamped"
            )
            if result.get("catalogRefreshWarning"):
                status += " · catalog refresh warning: " + str(result["catalogRefreshWarning"])
            self._set_status(status)
'''
    if current.count(old_branch) != 1:
        raise RuntimeError("Could not locate the post-assignment scan block in app_bridge.py.")
    current = current.replace(old_branch, new_branch, 1)

    old_worker = '''        worker = ScanWorker(
            "export_apply",
            lambda progress: (prepared.token, apply_prepared_export(prepared, progress)),
        )
        self._export_running = True
'''
    new_worker = '''        def apply_task(progress):
            result = apply_prepared_export(prepared, progress)
            updated_rows = result.get("updated", []) if isinstance(result, dict) else []
            updated_song_ids = list(dict.fromkeys(
                str(item.get("songId", "")) for item in updated_rows
                if isinstance(item, dict) and item.get("songId")
            ))
            if updated_song_ids and self.songsConfigured:
                output_paths = [str(path) for path in prepared.generated_paths]
                try:
                    self._song_index.record_activity(
                        self._songs_root,
                        updated_song_ids,
                        operation="Background assignment",
                        output_paths=output_paths,
                    )
                except Exception as exc:
                    result["catalogRefreshWarning"] = f"Activity history could not be updated: {exc}"
                changed_chart_paths = [
                    str(item.get("path", "")) for item in updated_rows
                    if isinstance(item, dict) and item.get("path")
                ]
                try:
                    refreshed_rows = self._song_index.refresh_chart_paths(
                        self._songs_root,
                        changed_chart_paths,
                        self.rules_path,
                        progress=progress,
                    )
                    result["_refreshedSongRows"] = refreshed_rows
                    if not refreshed_rows:
                        result["catalogRefreshWarning"] = (
                            "TJA files were updated, but no affected song rows could be refreshed."
                        )
                except Exception as exc:
                    warning = f"Affected song entries could not be refreshed: {exc}"
                    previous = str(result.get("catalogRefreshWarning", ""))
                    result["catalogRefreshWarning"] = (previous + " " + warning).strip()
                if result.get("catalogRefreshWarning"):
                    result["summaryText"] = str(result.get("summaryText", "")) + (
                        "\\n\\nCATALOG REFRESH NOTE\\n" + str(result["catalogRefreshWarning"])
                    )
            return prepared.token, result

        worker = ScanWorker("export_apply", apply_task)
        self._export_running = True
'''
    if current.count(old_worker) != 1:
        raise RuntimeError("Could not locate the export-apply worker setup in app_bridge.py.")
    current = current.replace(old_worker, new_worker, 1)
    changes[path] = current

    # 3) Add a QML handler that patches just the changed song records.
    path = ROOT / "qml" / "Main.qml"
    current = path.read_text(encoding="utf-8")
    old_handler_end = '''            refreshSongResults()
        }
        function onAssetsLoaded(rowsJson) {
'''
    new_handler_end = '''            refreshSongResults()
        }
        function onSongsPatched(rowsJson) {
            const rows = window.parseRowsPayload(rowsJson, "Updated song records")
            if (rows === null || rows.length === 0) return
            const patchedRows = window.prepareSongRows(rows)
            const replacementById = Object.create(null)
            for (let i = 0; i < patchedRows.length; ++i)
                replacementById[String(patchedRows[i].songId)] = patchedRows[i]
            const nextCatalog = songCatalogRows.slice()
            let changed = 0
            for (let i = 0; i < nextCatalog.length; ++i) {
                const replacement = replacementById[String(nextCatalog[i].songId)]
                if (replacement) {
                    nextCatalog[i] = replacement
                    changed++
                }
            }
            if (changed === 0) return
            songCatalogRows = nextCatalog
            songSortedRowsCache = ({ "Song title": songCatalogRows })
            refreshSongResults()
        }
        function onAssetsLoaded(rowsJson) {
'''
    if current.count(old_handler_end) != 1:
        raise RuntimeError("Could not locate the QML song-catalog signal handler insertion point.")
    changes[path] = current.replace(old_handler_end, new_handler_end, 1)

    # 4) Replace the source-size heuristic with a duration/resolution/FPS model.
    path = ROOT / "quick_cut_chopper.py"
    current = path.read_text(encoding="utf-8")
    old_helper_anchor = "def _format_duration_label(seconds: float) -> str:\n"
    helper = '''def _estimate_output_size_range(
    width: int,
    height: int,
    frame_rate: int,
    duration_seconds: float,
) -> tuple[int, int, int]:
    """Estimate CRF 18 output size from the encoded canvas and duration.

    The 720p/30 FPS center estimate starts from the observed Studio render of
    approximately 58 MiB per minute. CRF output varies with motion and detail,
    so the returned low/high bounds deliberately remain broad estimates.
    """
    output_width = max(2, int(width))
    output_height = max(2, int(height))
    fps = max(1, int(frame_rate))
    duration = max(0.0, float(duration_seconds))
    pixel_scale = (output_width * output_height) / float(1280 * 720)
    frame_scale = fps / 30.0
    baseline_bytes_per_second = (58.0 * 1024 * 1024) / 60.0
    nominal_bytes = baseline_bytes_per_second * pixel_scale * frame_scale * duration
    low_bytes = max(256 * 1024, int(round(nominal_bytes * 0.70)))
    center_bytes = max(256 * 1024, int(round(nominal_bytes)))
    high_bytes = max(center_bytes, int(round(nominal_bytes * 1.35)))
    return low_bytes, center_bytes, high_bytes


'''
    if current.count(old_helper_anchor) != 1:
        raise RuntimeError("Could not locate the Quick-Cut duration helper insertion point.")
    current = current.replace(old_helper_anchor, helper + old_helper_anchor, 1)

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
    new_estimator = '''    estimated_low_bytes, estimated_bytes, estimated_high_bytes = _estimate_output_size_range(
        output_width, output_height, output_fps, total_duration
    )
'''
    if current.count(old_estimator) != 1:
        raise RuntimeError("Could not locate the Quick-Cut source-bitrate estimator.")
    current = current.replace(old_estimator, new_estimator, 1)

    old_warning = '''        if estimated_bytes > free_bytes:
            warnings.append(
                f"Estimated output ({_human_size(estimated_bytes)}) exceeds available free space ({_human_size(free_bytes)})."
            )
        elif estimated_bytes > free_bytes * 0.80:
            warnings.append(f"Estimated output will use most of the available free space ({_human_size(free_bytes)} free).")
'''
    new_warning = '''        if estimated_high_bytes > free_bytes:
            warnings.append(
                f"Estimated output upper range ({_human_size(estimated_high_bytes)}) exceeds available free space ({_human_size(free_bytes)})."
            )
        elif estimated_high_bytes > free_bytes * 0.80:
            warnings.append(
                f"Estimated output upper range may use most of the available free space ({_human_size(free_bytes)} free)."
            )
'''
    if current.count(old_warning) != 1:
        raise RuntimeError("Could not locate the Quick-Cut free-space warning block.")
    current = current.replace(old_warning, new_warning, 1)

    old_return = '''        "estimatedBytes": estimated_bytes,
        "estimatedSize": _human_size(estimated_bytes),
        "warnings": warnings,
'''
    new_return = '''        "estimatedBytes": estimated_bytes,
        "estimatedSize": _human_size(estimated_bytes),
        "estimatedLowBytes": estimated_low_bytes,
        "estimatedHighBytes": estimated_high_bytes,
        "estimatedSizeRange": f"{_human_size(estimated_low_bytes)}–{_human_size(estimated_high_bytes)}",
        "warnings": warnings,
'''
    if current.count(old_return) != 1:
        raise RuntimeError("Could not locate the Quick-Cut preflight estimate fields.")
    current = current.replace(old_return, new_return, 1)
    # Remove the now-unused aggregate source-size counter.
    current = current.replace("    total_source_bytes = 0\n", "", 1)
    current = current.replace("        total_source_bytes += int(asset.size_bytes)\n", "", 1)
    changes[path] = current

    # 5) Display the range in the Quick-Cut review dialog.
    path = ROOT / "qml" / "pages" / "QuickCutChopPage.qml"
    old = 'Text { text: preflight ? preflight.estimatedSize + " (estimate)" : "—"; color: "#FFFFFF"; font.pixelSize: root.p(10); font.bold: true }'
    new = 'Text { text: preflight ? (preflight.estimatedSizeRange || preflight.estimatedSize) + " (estimate)" : "—"; color: "#FFFFFF"; font.pixelSize: root.p(10); font.bold: true }'
    changes[path] = replace_once(path, old, new, "Quick-Cut estimated-size label")

    # 6) Add focused regression tests.
    test_path = ROOT / "tests" / "test_quick_cut_estimate.py"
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

    def test_size_scales_with_output_duration_and_pixel_count(self):
        _, one_minute_720p, _ = _estimate_output_size_range(1280, 720, 30, 60)
        _, two_minutes_720p, _ = _estimate_output_size_range(1280, 720, 30, 120)
        _, one_minute_1080p, _ = _estimate_output_size_range(1920, 1080, 30, 60)
        self.assertEqual(two_minutes_720p, one_minute_720p * 2)
        self.assertAlmostEqual(one_minute_1080p / one_minute_720p, 2.25, places=6)

    def test_size_scales_with_output_frame_rate(self):
        _, at_30_fps, _ = _estimate_output_size_range(1280, 720, 30, 60)
        _, at_60_fps, _ = _estimate_output_size_range(1280, 720, 60, 60)
        self.assertEqual(at_60_fps, at_30_fps * 2)


if __name__ == "__main__":
    unittest.main()
'''

    test_path = ROOT / "tests" / "test_assignment_refresh.py"
    if test_path.exists():
        raise RuntimeError(f"Refusing to overwrite existing test file: {test_path.relative_to(ROOT)}")
    changes[test_path] = '''from __future__ import annotations

import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


class AssignmentRefreshWiringTests(unittest.TestCase):
    def test_post_assignment_path_refreshes_only_affected_song_rows(self):
        source = (ROOT / "app_bridge.py").read_text(encoding="utf-8")
        marker = '        elif kind == "export_apply":\\n'
        start = source.index(marker)
        end = source.index("    def _queue_song_index_sync", start)
        branch = source[start:end]
        self.assertIn("songsPatched.emit", branch)
        self.assertNotIn("self.scanSongs(", branch)
        self.assertNotIn("self.scanVideos(", branch)

    def test_export_apply_worker_uses_targeted_chart_refresh(self):
        source = (ROOT / "app_bridge.py").read_text(encoding="utf-8")
        self.assertIn("self._song_index.refresh_chart_paths(", source)


if __name__ == "__main__":
    unittest.main()
'''

    test_path = ROOT / "tests" / "test_song_index_targeted_refresh.py"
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
    def test_refreshes_only_affected_song_folder_without_recursive_catalog_walk(self):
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

            with patch("song_index.discover_tja_files", side_effect=AssertionError("full song walk must not run")):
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

    # Validate all target anchors before touching any project file.
    for path, content in changes.items():
        path.parent.mkdir(parents=True, exist_ok=True)
        if path.suffix == ".py":
            compile(content, str(path), "exec")

    for path, content in changes.items():
        path.write_text(content, encoding="utf-8", newline="\n")

    print("TJAScener patch applied.")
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
