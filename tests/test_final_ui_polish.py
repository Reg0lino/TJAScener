from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def test_song_search_is_debounced_and_requires_three_characters():
    pane = (ROOT / "qml" / "pages" / "SongBrowserPane.qml").read_text(encoding="utf-8")
    main = (ROOT / "qml" / "Main.qml").read_text(encoding="utf-8")
    assert "interval: 360" in pane
    assert "length === 0 || length >= 3" in pane
    assert "fuzzySongScore" in main
    assert "boundedEditDistance" in main
    assert "primaryFields = [song.title, song.artist]" in main
    assert "secondaryFields" in main
    assert "song.tags" in main
    assert "\\u3040-\\u30ff" in main
    assert "candidates.sort(function(left, right)" in main


def test_song_search_has_clear_control_and_recent_tag_chips():
    song_pane = (ROOT / "qml" / "pages" / "SongBrowserPane.qml").read_text(encoding="utf-8")
    asset_pane = (ROOT / "qml" / "pages" / "AssetBrowserPane.qml").read_text(encoding="utf-8")
    assert 'text: "×"' in song_pane
    assert 'text: "×"' in asset_pane
    assert "recentTags.slice" in song_pane
    assert "recentTags.slice" in asset_pane


def test_song_arrangement_options_include_all_requested_fields():
    pane = (ROOT / "qml" / "pages" / "SongBrowserPane.qml").read_text(encoding="utf-8")
    for label in ("Song title", "Artist", "Genre", "Tags", "Has video"):
        assert f'"{label}"' in pane


def test_song_and_video_tag_editors_share_recent_tag_history():
    bridge = (ROOT / "app_bridge.py").read_text(encoding="utf-8")
    main = (ROOT / "qml" / "Main.qml").read_text(encoding="utf-8")
    song_pane = (ROOT / "qml" / "pages" / "SongBrowserPane.qml").read_text(encoding="utf-8")
    assert "def saveSongTags" in bridge
    assert "_remember_recent_tags(tags_to_apply)" in bridge
    assert "recentTagsJson" in bridge
    assert "openSongTagEditor" in song_pane
    assert "Edit video names and tags" in main


def test_song_scrollbar_uses_gutter_toward_splitter():
    pane = (ROOT / "qml" / "pages" / "SongBrowserPane.qml").read_text(encoding="utf-8")
    assert "parent: songList.parent" in pane
    assert "songList.x + songList.width + 6 * root.s" in pane
    assert "width: 8 * root.s" in pane


def test_taiko_theme_is_the_default_and_first_theme_option():
    main = (ROOT / "qml" / "Main.qml").read_text(encoding="utf-8")
    bridge = (ROOT / "app_bridge.py").read_text(encoding="utf-8")
    assert 'studio.loadString("ui/theme", "Taiko Signal")' in main
    assert 'themeOptions: ["Taiko Signal"' in main
    assert '_migrate_default_theme' in bridge


def test_audio_labels_and_duration_setting_no_longer_say_wave_file():
    dialog = (ROOT / "qml" / "components" / "ExportOptionsDialog.qml").read_text(encoding="utf-8")
    main = (ROOT / "qml" / "Main.qml").read_text(encoding="utf-8")
    song_row = (ROOT / "qml" / "components" / "SongRow.qml").read_text(encoding="utf-8")
    assert "Use each song's audio duration" in dialog
    assert "export/useAudioDuration" in main
    assert "linked audio file" in song_row
    assert "WAVE file" not in dialog
    assert "audio duration" in dialog


def test_audio_finder_has_common_non_wav_formats():
    source = (ROOT / "studio_data.py").read_text(encoding="utf-8")
    for ext in (".ogg", ".oga", ".mp3", ".flac", ".m4a", ".aac", ".opus"):
        assert ext in source
    assert "probe_audio_duration_seconds" in source
