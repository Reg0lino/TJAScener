"""TJAScener Studio — Qt Quick application entry point."""
from __future__ import annotations

import sys
from pathlib import Path

from PySide6.QtCore import QCoreApplication, QUrl, Qt
from PySide6.QtGui import QIcon
from PySide6.QtWidgets import QApplication
from PySide6.QtQml import QQmlApplicationEngine
from PySide6.QtQuickControls2 import QQuickStyle

from app_bridge import StudioBridge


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
    if bridge.brandIconPath:
        app.setWindowIcon(QIcon(bridge.brandIconPath))
    engine.rootContext().setContextProperty("studio", bridge)

    def report_qml_warnings(warnings) -> None:
        for warning in warnings:
            print(warning.toString(), file=sys.stderr)

    engine.warnings.connect(report_qml_warnings)

    qml_path = Path(__file__).resolve().parent / "qml" / "Main.qml"
    engine.load(QUrl.fromLocalFile(str(qml_path)))
    if not engine.rootObjects():
        print(f"Could not load QML interface: {qml_path}", file=sys.stderr)
        return 1

    return app.exec()


if __name__ == "__main__":
    raise SystemExit(main())
