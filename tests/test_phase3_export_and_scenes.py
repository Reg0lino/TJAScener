from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from scene_presets import SCENE_PRESETS, scene_preset_rows, scene_presets_json

EXPECTED_CODES = {
    "MARIO", "TOHO", "MIKU", "IA", "GUMI", "IMAS", "IMAS_CG", "IMAS_ML", "IMAS_SIDEM",
    "LOVELIVE", "YOKAI", "YOKAI_MATSURI", "YOKAI_HATSUKOI", "YOKAI_TOKOROTEN",
    "YOKAI_YOUGOTA", "MH3RD", "MH3G", "DQ10", "PZD", "BUTTOBURST", "TONKATSUDJ",
    "TOUKEN", "TT", "YMCK", "I7ID7", "I7NATSU", "I7REV", "I7TRI", "OSHIRI", "GB", "CLOUDS",
}


def test_scene_catalog_contains_all_31_codes_and_unique_labels():
    codes = [code for code, _ in SCENE_PRESETS]
    labels = [label for _, label in SCENE_PRESETS]
    assert len(codes) == 31
    assert len(set(codes)) == 31
    assert set(codes) == EXPECTED_CODES
    assert all(labels)


def test_scene_rows_are_selectable_asset_cards_with_16_9_placeholders():
    rows = scene_preset_rows()
    assert len(rows) == 31
    for row in rows:
        assert row["assetType"] == "Scene"
        assert row["assetId"] == f"scene:{row['sceneCode']}"
        assert row["thumbnail"] == "scene_placeholder.jpg"
        assert row["sourcePath"] == ""
        assert row["resolution"] == "16:9"
        assert row["hidden"] is False


def test_scene_json_is_valid_and_preserves_user_labels():
    rows = json.loads(scene_presets_json())
    assert len(rows) == 31
    assert next(row for row in rows if row["sceneCode"] == "MIKU")["title"] == "Hatsune Miku"
    assert next(row for row in rows if row["sceneCode"] == "CLOUDS")["title"] == "Sky & Clouds"


def test_scale_starts_at_125_and_supports_180_percent():
    bridge = (ROOT / "app_bridge.py").read_text(encoding="utf-8")
    main = (ROOT / "qml" / "Main.qml").read_text(encoding="utf-8")
    assert '"ui/scale", 125' in bridge
    assert "min(180" in bridge
    assert "min(180" in main
    assert "from: 80; to: 180; stepSize: 5" in main
    assert 'text: "Reset to 125%"' in main


def test_export_dialog_offers_all_background_workflows_and_variety_default():
    dialog = (ROOT / "qml" / "components" / "ExportOptionsDialog.qml").read_text(encoding="utf-8")
    assert "Semi-randomized variety" in dialog
    assert "Use selection order" in dialog
    assert "Full music video" in dialog
    assert "Existing generated reel" in dialog
    assert "Scene preset" in dialog
    assert "Semi-randomized balanced distribution" in dialog
    assert "Use each song's audio duration" in dialog
    assert "useAudioDuration" in dialog


def test_main_persists_export_settings_and_per_song_plans():
    main = (ROOT / "qml" / "Main.qml").read_text(encoding="utf-8")
    for key in (
        "export/sourceMode", "export/sequenceMode", "export/distributionMode",
        "export/useWaveDuration", "export/fallbackDuration", "export/trimMusicVideo",
        "session/assignmentDrafts",
    ):
        assert key in main
    assert "Configure Background Export" in main
    assert "Review Saved Plan" in main


def test_scene_catalog_is_exposed_to_qml_bridge():
    bridge = (ROOT / "app_bridge.py").read_text(encoding="utf-8")
    assert "from scene_presets import scene_presets_json" in bridge
    assert "def scenePresetsJson(self)" in bridge
