from __future__ import annotations

import tempfile
from pathlib import Path

from studio_metadata import SongTagStore


def test_song_tags_persist_and_support_add_replace_remove():
    with tempfile.TemporaryDirectory() as tmp:
        database = Path(tmp) / "metadata.sqlite3"
        store = SongTagStore(database)
        store.save_tags(["song-1", "song-2"], ["punk", "dark", "punk"], "Add tags")
        assert store.get_tags("song-1") == ["punk", "dark"]
        store.save_tags(["song-1"], ["industrial"], "Add tags")
        assert store.get_tags("song-1") == ["punk", "dark", "industrial"]
        store.save_tags(["song-1"], ["dark"], "Remove tags")
        assert store.get_tags("song-1") == ["punk", "industrial"]
        store.save_tags(["song-2"], ["electronic"], "Replace tags")
        assert SongTagStore(database).get_tags("song-2") == ["electronic"]


def test_song_tag_store_handles_empty_and_duplicate_ids():
    with tempfile.TemporaryDirectory() as tmp:
        store = SongTagStore(Path(tmp) / "metadata.sqlite3")
        result = store.save_tags(["song-1", "song-1", ""], ["dark"], "Add tags")
        assert list(result) == ["song-1"]
        assert store.get_tags("song-1") == ["dark"]
