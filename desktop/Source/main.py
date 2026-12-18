"""Start Mzeka Desktop."""
import os
import sys

from PySide6.QtCore import QTimer
from PySide6.QtMultimedia import QMediaDevices
from PySide6.QtWidgets import QApplication

from app import theme as T
from app.core import APP_NAME
from app.window import MainWindow


def main():
    if sys.platform == "win32":      # own taskbar identity so the icon shows correctly
        try:
            import ctypes
            ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID("mzeka.player")
        except Exception:
            pass
    app = QApplication(sys.argv)
    app.setApplicationName(APP_NAME)
    app.setDesktopFileName("mzeka-desktop")
    app.setQuitOnLastWindowClosed(False)
    T.apply(app)
    app.setWindowIcon(T.app_icon())
    win = MainWindow()
    win.show()
    if QMediaDevices.defaultAudioOutput().isNull():
        QTimer.singleShot(600, lambda: T.notify(
            win, "No audio output found",
            "No speakers or headphones detected. Plug one in or check Sound settings."))
    app.exec()
    os._exit(0)                      # also stops any download / lookup still running, so nothing lingers


if __name__ == "__main__":
    main()
