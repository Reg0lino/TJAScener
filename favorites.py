"""Atomic JSON persistence for user favorites (independent of source media)."""
from __future__ import annotations

import json
import os
import tempfile
from pathlib import Path
from threading import RLock


class FavoritesStore:
    VERSION = 1
    KINDS = {"songs", "assets"}

    def __init__(self, path: Path | str) -> None:
        self.path = Path(path).expanduser()
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self._lock = RLock()
        self._data = self._read()

    @staticmethod
    def _clean(values) -> list[str]:
        if not isinstance(values, list):
            return []
        result: list[str] = []
        seen: set[str] = set()
        for raw in values:
            value = str(raw or "").strip()
            key = value.casefold()
            if value and key not in seen:
                result.append(value)
                seen.add(key)
        return result

    def _read(self) -> dict:
        try:
            payload = json.loads(self.path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            payload = {}
        if not isinstance(payload, dict):
            payload = {}
        return {
            "version": self.VERSION,
            "songs": self._clean(payload.get("songs")),
            "assets": self._clean(payload.get("assets")),
        }

    def to_dict(self) -> dict:
        with self._lock:
            return {key: (value[:] if isinstance(value, list) else value) for key, value in self._data.items()}

    def to_json(self) -> str:
        return json.dumps(self.to_dict(), ensure_ascii=False, separators=(",", ":"))

    def contains(self, kind: str, identity: str) -> bool:
        if kind not in self.KINDS:
            return False
        value = str(identity or "").strip().casefold()
        with self._lock:
            return any(item.casefold() == value for item in self._data[kind])

    def toggle(self, kind: str, identity: str) -> bool:
        if kind not in self.KINDS:
            raise ValueError(f"Unsupported favorite type: {kind}")
        value = str(identity or "").strip()
        if not value:
            raise ValueError("Favorite identity cannot be empty")
        with self._lock:
            values = self._data[kind]
            matches = [item for item in values if item.casefold() == value.casefold()]
            if matches:
                self._data[kind] = [item for item in values if item.casefold() != value.casefold()]
                self._write()
                return False
            values.append(value)
            values.sort(key=str.casefold)
            self._write()
            return True

    def _write(self) -> None:
        payload = json.dumps(self._data, ensure_ascii=False, indent=2) + "\n"
        fd, temp_name = tempfile.mkstemp(prefix=self.path.name + ".", suffix=".tmp", dir=self.path.parent)
        try:
            with os.fdopen(fd, "w", encoding="utf-8", newline="\n") as handle:
                handle.write(payload)
                handle.flush()
                os.fsync(handle.fileno())
            os.replace(temp_name, self.path)
        except Exception:
            try:
                os.unlink(temp_name)
            except OSError:
                pass
            raise
