"""Small local metadata store for song tags (never writes into song folders)."""
from __future__ import annotations

import json
import sqlite3
from contextlib import contextmanager
from pathlib import Path
from typing import Iterator, Sequence


class SongTagStore:
    def __init__(self, database_path: Path | str) -> None:
        self.database_path = Path(database_path).expanduser()
        self.database_path.parent.mkdir(parents=True, exist_ok=True)
        with self._connection() as connection:
            connection.execute(
                """CREATE TABLE IF NOT EXISTS song_tags (
                    song_id TEXT PRIMARY KEY,
                    tags_json TEXT NOT NULL DEFAULT '[]',
                    updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
                )"""
            )
            connection.execute(
                """CREATE TABLE IF NOT EXISTS song_metadata_overrides (
                    song_id TEXT PRIMARY KEY,
                    title TEXT NOT NULL DEFAULT '',
                    artist TEXT NOT NULL DEFAULT '',
                    genre TEXT NOT NULL DEFAULT '',
                    updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
                )"""
            )

    @contextmanager
    def _connection(self) -> Iterator[sqlite3.Connection]:
        connection = sqlite3.connect(self.database_path, timeout=10)
        try:
            yield connection
            connection.commit()
        except Exception:
            connection.rollback()
            raise
        finally:
            connection.close()

    @staticmethod
    def _decode(value: str | None) -> list[str]:
        try:
            parsed = json.loads(value or "[]")
        except (TypeError, ValueError):
            return []
        if not isinstance(parsed, list):
            return []
        result: list[str] = []
        seen: set[str] = set()
        for item in parsed:
            if not isinstance(item, str):
                continue
            tag = item.strip()
            key = tag.casefold()
            if tag and key not in seen:
                result.append(tag)
                seen.add(key)
        return result

    def get_tags(self, song_id: str) -> list[str]:
        with self._connection() as connection:
            row = connection.execute(
                "SELECT tags_json FROM song_tags WHERE song_id = ?", (song_id,)
            ).fetchone()
        return self._decode(row[0] if row else "[]")

    def get_many(self, song_ids: Sequence[str]) -> dict[str, list[str]]:
        ids = list(dict.fromkeys(str(item) for item in song_ids if str(item)))
        if not ids:
            return {}
        result: dict[str, list[str]] = {}
        with self._connection() as connection:
            for start in range(0, len(ids), 800):
                batch = ids[start:start + 800]
                placeholders = ",".join("?" for _ in batch)
                rows = connection.execute(
                    f"SELECT song_id, tags_json FROM song_tags WHERE song_id IN ({placeholders})",
                    batch,
                ).fetchall()
                for song_id, tags_json in rows:
                    result[str(song_id)] = self._decode(tags_json)
        return result

    def save_tags(self, song_ids: Sequence[str], tags: Sequence[str], mode: str = "Add tags") -> dict[str, list[str]]:
        ids = list(dict.fromkeys(str(item) for item in song_ids if str(item)))
        clean_tags = list(dict.fromkeys(tag.strip() for tag in tags if tag.strip()))
        if not ids:
            return {}
        updated: dict[str, list[str]] = {}
        with self._connection() as connection:
            for song_id in ids:
                row = connection.execute(
                    "SELECT tags_json FROM song_tags WHERE song_id = ?", (song_id,)
                ).fetchone()
                existing = self._decode(row[0] if row else "[]")
                if mode == "Replace tags":
                    next_tags = clean_tags[:]
                elif mode == "Remove tags":
                    remove = {tag.casefold() for tag in clean_tags}
                    next_tags = [tag for tag in existing if tag.casefold() not in remove]
                else:
                    next_tags = existing[:]
                    seen = {tag.casefold() for tag in next_tags}
                    for tag in clean_tags:
                        if tag.casefold() not in seen:
                            next_tags.append(tag)
                            seen.add(tag.casefold())
                updated[song_id] = next_tags
                connection.execute(
                    """INSERT INTO song_tags(song_id, tags_json, updated_at)
                       VALUES(?, ?, CURRENT_TIMESTAMP)
                       ON CONFLICT(song_id) DO UPDATE SET
                         tags_json = excluded.tags_json,
                         updated_at = CURRENT_TIMESTAMP""",
                    (song_id, json.dumps(next_tags, ensure_ascii=False)),
                )
        return updated


    def get_metadata_many(self, song_ids: Sequence[str]) -> dict[str, dict[str, str]]:
        ids = list(dict.fromkeys(str(item) for item in song_ids if str(item)))
        if not ids:
            return {}
        result: dict[str, dict[str, str]] = {}
        with self._connection() as connection:
            for start in range(0, len(ids), 800):
                batch = ids[start:start + 800]
                placeholders = ",".join("?" for _ in batch)
                rows = connection.execute(
                    f"SELECT song_id, title, artist, genre FROM song_metadata_overrides WHERE song_id IN ({placeholders})",
                    batch,
                ).fetchall()
                for song_id, title, artist, genre in rows:
                    result[str(song_id)] = {"title": str(title), "artist": str(artist), "genre": str(genre)}
        return result

    def save_metadata(self, song_id: str, title: str, artist: str, genre: str) -> None:
        clean_id = str(song_id).strip()
        if not clean_id:
            raise ValueError("Song ID cannot be empty")
        with self._connection() as connection:
            connection.execute(
                """INSERT INTO song_metadata_overrides(song_id, title, artist, genre, updated_at)
                   VALUES(?,?,?,?,CURRENT_TIMESTAMP)
                   ON CONFLICT(song_id) DO UPDATE SET
                     title=excluded.title, artist=excluded.artist, genre=excluded.genre,
                     updated_at=CURRENT_TIMESTAMP""",
                (clean_id, str(title).strip(), str(artist).strip(), str(genre).strip()),
            )

    def delete_metadata(self, song_id: str) -> None:
        """Remove a legacy app-only override after its values have been written to TJA."""
        clean_id = str(song_id).strip()
        if not clean_id:
            return
        with self._connection() as connection:
            connection.execute("DELETE FROM song_metadata_overrides WHERE song_id = ?", (clean_id,))
