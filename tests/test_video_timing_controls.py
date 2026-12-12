from __future__ import annotations

import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


class VideoTimingControlSourceTests(unittest.TestCase):
    def test_export_dialog_resets_offset_and_uses_frame_step_repeat_controls(self):
        source = (ROOT / "qml" / "components" / "ExportOptionsDialog.qml").read_text(encoding="utf-8")
        self.assertIn("videoOffsetSeconds = 0.0", source)
        self.assertIn("autoRepeatDelay: 700", source)
        self.assertIn("autoRepeatInterval: 67", source)
        self.assertIn('text: "↻"', source)
        self.assertIn("videoOffsetStepSeconds = 1.0 / videoOffsetFrameRate", source)
        self.assertIn("root.formatVideoOffset(root.videoOffsetSeconds)", source)

    def test_fade_in_is_optional_and_user_configurable(self):
        source = (ROOT / "qml" / "components" / "ExportOptionsDialog.qml").read_text(encoding="utf-8")
        self.assertIn('text: "Fade in from black during negative offset"', source)
        self.assertIn("property bool fadeInFromBlack", source)
        self.assertIn("property int fadeInDurationMs", source)
        self.assertIn("SpinBox {", source)
        self.assertIn("onValueModified: root.fadeInDurationMs = value", source)
        self.assertIn("enabled: root.videoOffsetSeconds < -0.0000005", source)

    def test_main_uses_source_fps_and_does_not_persist_offset(self):
        source = (ROOT / "qml" / "Main.qml").read_text(encoding="utf-8")
        self.assertIn("function assetFrameRate(assetId)", source)
        self.assertIn("asset.fps", source)
        self.assertIn("initialVideoOffsetSteps = frameStepsForExportModes()", source)
        self.assertIn("videoOffsetSeconds: videoOffsetSeconds", source)
        self.assertNotIn("exportVideoStartOffset", source)
        self.assertNotIn('saveString("export/videoStartOffset"', source)


if __name__ == "__main__":
    unittest.main()
