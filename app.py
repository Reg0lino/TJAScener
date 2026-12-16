"""TJAScener — Qt Quick application entry point."""
from __future__ import annotations

import ctypes
import sys
from pathlib import Path

from PySide6.QtCore import QCoreApplication, QSettings, QUrl, Qt
from PySide6.QtGui import QIcon
from PySide6.QtWidgets import QApplication
from PySide6.QtQml import QQmlApplicationEngine
from PySide6.QtQuickControls2 import QQuickStyle

from app_bridge import StudioBridge
from quick_cut_bridge import QuickCutBridge


WINDOW_APP_USER_MODEL_ID = "Reg0lino.TJAScener"


def main() -> int:
    # Set the Windows identity before QApplication exists so the taskbar can
    # associate the running window with the TJAScener Start Menu shortcut.
    if sys.platform == "win32":
        try:
            ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID(
                WINDOW_APP_USER_MODEL_ID
            )
        except (AttributeError, OSError):
            # The app can still launch on systems where this Windows API is
            # unavailable; it simply won't receive the explicit taskbar ID.
            pass

    QCoreApplication.setOrganizationName("Reg0lino")
    QCoreApplication.setOrganizationDomain("local.tjascener")
    # Keep the internal Qt application name unchanged. QStandardPaths uses it
    # when resolving AppLocalDataLocation, where existing catalogue, tag, and
    # favorites databases live. The visible name is set to TJAScener below.
    QCoreApplication.setApplicationName("TJAScener Studio")

    QApplication.setHighDpiScaleFactorRoundingPolicy(
        Qt.HighDpiScaleFactorRoundingPolicy.PassThrough
    )
    QQuickStyle.setStyle("Basic")

    app = QApplication(sys.argv)
    app.setApplicationDisplayName("TJAScener")

    engine = QQmlApplicationEngine()
    bridge = StudioBridge()
    quick_cut_bridge = QuickCutBridge()

    app_icon = QIcon(bridge.brandIconPath) if bridge.brandIconPath else QIcon()
    if not app_icon.isNull():
        app.setWindowIcon(app_icon)

    engine.rootContext().setContextProperty("studio", bridge)
    engine.rootContext().setContextProperty("quickCut", quick_cut_bridge)

    def report_qml_warnings(warnings) -> None:
        for warning in warnings:
            print(warning.toString(), file=sys.stderr)

    engine.warnings.connect(report_qml_warnings)

    qml_path = Path(__file__).resolve().parent / "qml" / "Main.qml"
    qml_source = qml_path.read_text(encoding="utf-8")

    # Keep the established Main.qml intact while applying the current page
    # naming migration and the user-facing application title.
    qml_source = qml_source.replace('title: "TJAScener Studio"', 'title: "TJAScener"')
    qml_source = qml_source.replace('"Video Chopper"', '"Video Chop"')
    qml_source = qml_source.replace("VideoChopperPage {", "VideoChopPage {")

    settings = QSettings("Reg0lino", "TJAScenerStudioPrototype")
    if str(settings.value("ui/activePage", "")) == "Video Chopper":
        settings.setValue("ui/activePage", "Video Chop")
        settings.sync()

    engine.loadData(
        qml_source.encode("utf-8"),
        QUrl.fromLocalFile(str(qml_path)),
    )
    if not engine.rootObjects():
        print(f"Could not load QML interface: {qml_path}", file=sys.stderr)
        return 1

    # Apply the icon directly to the actual Qt Quick top-level window too.
    if not app_icon.isNull():
        for window in engine.rootObjects():
            window.setIcon(app_icon)

    return app.exec()


if __name__ == "__main__":
    raise SystemExit(main())
