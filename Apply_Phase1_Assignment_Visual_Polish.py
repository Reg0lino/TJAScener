from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent

REPLACEMENTS = {
    Path("qml/components/ExportOptionsDialog.qml"): [
        (
            'width: Math.min(760 * root.s, Overlay.overlay ? Overlay.overlay.width - 48 * root.s : 760 * root.s)',
            'width: Math.min(820 * root.s, Overlay.overlay ? Overlay.overlay.width - 32 * root.s : 820 * root.s)',
        ),
        (
            'height: Math.min(760 * root.s, Overlay.overlay ? Overlay.overlay.height - 48 * root.s : 760 * root.s)',
            'height: Math.min(820 * root.s, Overlay.overlay ? Overlay.overlay.height - 32 * root.s : 820 * root.s)',
        ),
        (
            '                                Layout.fillWidth: true\n'
            '                                Layout.preferredHeight: 47 * root.s',
            '                                Layout.fillWidth: true\n'
            '                                Layout.preferredWidth: 220 * root.s\n'
            '                                Layout.maximumWidth: 240 * root.s\n'
            '                                Layout.preferredHeight: 47 * root.s',
        ),
    ],
    Path("qml/components/AssetCard.qml"): [
        (
            'border.color: root.selected ? root.accentPrimary : "#303030"',
            'border.color: root.selected ? root.accentSecondary : "#303030"',
        ),
    ],
}


def backup_path(path: Path) -> Path:
    index = 1
    while True:
        candidate = path.with_name(path.name + f".bak.{index:03d}")
        if not candidate.exists():
            return candidate
        index += 1


def main() -> int:
    planned: dict[Path, str] = {}
    errors: list[str] = []
    already_applied = True

    # Validate every file and every insertion point before making any backup
    # or writing any source file.
    for relative, edits in REPLACEMENTS.items():
        path = ROOT / relative
        if not path.is_file():
            errors.append(f"Missing required file: {relative.as_posix()}")
            continue
        try:
            original = path.read_text(encoding="utf-8")
        except OSError as exc:
            errors.append(f"Could not read {relative.as_posix()}: {exc}")
            continue

        updated = original
        file_has_unapplied_edit = False
        for old, new in edits:
            count = updated.count(old)
            if count == 1:
                updated = updated.replace(old, new, 1)
                file_has_unapplied_edit = True
                already_applied = False
            elif count == 0 and new in updated:
                # This exact change is already installed.
                continue
            else:
                errors.append(
                    f"{relative.as_posix()}: expected one exact insertion point, found {count}. "
                    "The source may differ from the supported version."
                )
        if file_has_unapplied_edit:
            planned[path] = updated

    test_path = ROOT / "tests" / "test_phase1_assignment_visual_polish.py"
    if test_path.exists():
        expected_test = (ROOT / "tests" / "test_phase1_assignment_visual_polish.py").read_text(encoding="utf-8")
        if "test_assignment_dialog_is_responsive_and_offset_readout_is_bounded" not in expected_test:
            errors.append("A different test_phase1_assignment_visual_polish.py already exists; it was not overwritten.")

    if errors:
        print("PATCH NOT APPLIED. No source files were changed.")
        for error in errors:
            print(" - " + error)
        return 1

    if already_applied:
        print("Phase 1 assignment dialog and selected-video outline changes are already installed.")
        return 0

    backups: list[tuple[Path, Path]] = []
    try:
        for path, updated in planned.items():
            backup = backup_path(path)
            backup.write_bytes(path.read_bytes())
            backups.append((path, backup))
        for path, updated in planned.items():
            temporary = path.with_name(path.name + ".phase1.tmp")
            temporary.write_text(updated, encoding="utf-8", newline="\n")
            temporary.replace(path)
    except Exception as exc:
        print(f"PATCH WRITE FAILED: {exc}")
        print("Original backups created before writing:")
        for path, backup in backups:
            print(f" - {backup.relative_to(ROOT)}")
        return 1

    print("Installed Phase 1 assignment dialog and selected-video outline polish.")
    print("Backups created:")
    for path, backup in backups:
        print(f" - {backup.relative_to(ROOT)}")
    print("\nNext: run the focused test:")
    print('  py -m unittest discover -s tests -p "test_phase1_assignment_visual_polish.py" -v')
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
