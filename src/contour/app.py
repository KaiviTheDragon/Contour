"""Application start: single instance, style and main window."""

import platform
import sys
import traceback

from PySide6.QtCore import QLockFile, QtMsgType, qInstallMessageHandler
from PySide6.QtWidgets import QApplication, QMessageBox

from contour import __version__, config
from contour.ui.main_window import MainWindow
from contour.ui.style import STYLE


def record_errors(journal):
    """Send unhandled exceptions and Qt warnings to the journal as well."""
    default = sys.excepthook

    def exception(kind, value, trace):
        journal.write("ОШИБКА\n" + "".join(traceback.format_exception(kind, value, trace)).rstrip())
        default(kind, value, trace)

    def message(kind, context, text):
        if kind not in (QtMsgType.QtDebugMsg, QtMsgType.QtInfoMsg):
            journal.write(f"Qt: {text}")
        if sys.stderr:
            print(text, file=sys.stderr)

    sys.excepthook = exception
    qInstallMessageHandler(message)


def main():
    app = QApplication(sys.argv)
    app.setStyle("Fusion")
    app.setStyleSheet(STYLE)
    config.prepare()
    lock = QLockFile(str(config.LOCK))
    lock.setStaleLockTime(0)
    if not lock.tryLock(0):
        QMessageBox.information(
            None,
            "Contour",
            "Contour уже запущен или файл блокировки недоступен. Проверьте значок в трее.",
        )
        sys.exit(1)
    window = MainWindow()
    record_errors(window.journal)
    screens = ", ".join(f"{name} {data[2]}x{data[3]}" for name, data in window.mon.items())
    window.journal.write(f"Contour {__version__} запущен, Windows {platform.version()}, экраны: {screens}")
    window.center()
    if "--tray" not in sys.argv or not window.tray.isVisible():
        window.show()
    sys.exit(app.exec())
