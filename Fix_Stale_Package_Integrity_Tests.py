from __future__ import annotations

from pathlib import Path


def replace_once(text: str, old: str, new: str, label: str) -> str:
    count = text.count(old)
    if count == 0:
        if new in text:
            return text  # Already fixed.
        raise SystemExit(f"Could not find expected assertion for {label}; no files changed.")
    if count != 1:
        raise SystemExit(f"Expected one assertion for {label}, found {count}; no files changed.")
    return text.replace(old, new, 1)


def main() -> int:
    target = Path(__file__).resolve().parent / "tests" / "test_package_integrity.py"
    if not target.is_file():
        raise SystemExit(f"Run this script from the TJAScener project root. Missing: {target}")

    original = target.read_text(encoding="utf-8")
    updated = original
    updated = replace_once(
        updated,
        'self.assertIn("does not modify the existing Tkinter", readme)',
        'self.assertIn("Python, PySide6, and Qt Quick/QML", readme)',
        "Qt Studio README description",
    )
    updated = replace_once(
        updated,
        'self.assertIn("app.setWindowIcon(QIcon(bridge.brandIconPath))", app)',
        'self.assertIn("QIcon(bridge.brandIconPath)", app)\n        self.assertIn("app.setWindowIcon(app_icon)", app)\n        self.assertIn("window.setIcon(app_icon)", app)',
        "application icon wiring",
    )

    if updated != original:
        backup = target.with_name(target.name + ".bak")
        if backup.exists():
            index = 1
            while target.with_name(target.name + f".bak.{index:03d}").exists():
                index += 1
            backup = target.with_name(target.name + f".bak.{index:03d}")
        backup.write_bytes(target.read_bytes())
        target.write_text(updated, encoding="utf-8", newline="")
        print(f"Updated stale test expectations: {target}")
        print(f"Backup: {backup.name}")
    else:
        print("Package integrity test expectations are already current.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
