"""TJAScener Studio — Qt Quick application entry point."""
from __future__ import annotations

import sys
from pathlib import Path

from PySide6.QtCore import QCoreApplication, QSettings, QUrl, Qt
from PySide6.QtGui import QIcon
from PySide6.QtWidgets import QApplication
from PySide6.QtQml import QQmlApplicationEngine
from PySide6.QtQuickControls2 import QQuickStyle

from app_bridge import StudioBridge
from quick_cut_bridge import QuickCutBridge


def main() -> int:
    QCoreApplication.setOrganizationName("Reg0lino")
    QCoreApplication.setOrganizationDomain("local.tjascener")
    QCoreApplication.setApplicationName("TJAScener Studio")

    QApplication.setHighDpiScaleFactorRoundingPolicy(
        Qt.HighDpiScaleFactorRoundingPolicy.PassThrough
    )
    QQuickStyle.setStyle("Basic")

    app = QApplication(sys.argv)
    app.setApplicationDisplayName("TJAScener Studio")

    engine = QQmlApplicationEngine()
    bridge = StudioBridge()
    quick_cut_bridge = QuickCutBridge()
    if bridge.brandIconPath:
        app.setWindowIcon(QIcon(bridge.brandIconPath))
    engine.rootContext().setContextProperty("studio", bridge)
    engine.rootContext().setContextProperty("quickCut", quick_cut_bridge)

    def report_qml_warnings(warnings) -> None:
        for warning in warnings:
            print(warning.toString(), file=sys.stderr)

    engine.warnings.connect(report_qml_warnings)

    qml_path = Path(__file__).resolve().parent / "qml" / "Main.qml"
    qml_source = qml_path.read_text(encoding="utf-8")
    # The page implementation is wrapped in VideoChopPage, while the original
    # Long Video Chop component remains available as VideoChopperPage.qml.
    # Apply these two presentation/type migrations to the loaded Main.qml text
    # so the established large Main.qml file does not need to be duplicated in
    # this focused patch.
    qml_source = qml_source.replace('"Video Chopper"', '"Video Chop"')
    qml_source = qml_source.replace("VideoChopperPage {", "VideoChopPage {")

    settings = QSettings("Reg0lino", "TJAScenerStudioPrototype")
    if str(settings.value("ui/activePage", "")) == "Video Chopper":
        settings.setValue("ui/activePage", "Video Chop")
        settings.sync()

    engine.loadData(qml_source.encode("utf-8"), QUrl.fromLocalFile(str(qml_path)))
    if not engine.rootObjects():
        print(f"Could not load QML interface: {qml_path}", file=sys.stderr)
        return 1

    return app.exec()


if __name__ == "__main__":
    raise SystemExit(main())
