"""Replay captured Bosto reports into an isolated foreground test window."""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))
import win32gui
from PySide6.QtCore import Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QPlainTextEdit

import contour.ui.main_window as ct
from contour.system.shortcuts import translate


class Receiver(QPlainTextEdit):
    def keyPressEvent(self, e):
        if e.key() == Qt.Key_Z and e.modifiers() & Qt.ControlModifier:
            if e.modifiers() & Qt.ShiftModifier:
                self.redo()
            else:
                self.undo()
        else:
            super().keyPressEvent(e)


if __name__ == "__main__":
    app = QApplication(sys.argv)
    main = ct.MainWindow(testing=True)
    main.timer.stop()
    main.auto.stop()
    target = Receiver()
    target.setWindowTitle("Contour • Проверка кнопок")
    target.show()
    target.activateWindow()
    target.setFocus()
    QTest.qWait(500)
    handle = int(target.winId())
    assert win32gui.GetForegroundWindow() == handle, "Test window has no focus"
    exe = ct.executable(handle)
    assert exe == "python.exe", exe
    ct.EDITORS = {exe}
    original = ct.executable
    ct.executable = lambda hwnd: original(hwnd) if hwnd == handle else ""

    def report(packet):
        assert win32gui.GetForegroundWindow() == handle
        main.report(packet)
        QTest.qWait(70)

    def tablet(mask):
        report(bytes.fromhex("ee 01 08 04 00 00 00") + bytes([mask]) + bytes(9))

    def pen(flags):
        report(
            bytes.fromhex("ee 01 0a 01")
            + bytes([flags])
            + bytes.fromhex("39 30 43 13 ff 1f 00 00 00 00 00 00")
        )

    target.insertPlainText("test")
    tablet(128)
    tablet(128)
    tablet(0)
    assert target.toPlainText() == "", main.forwardStatus.text()
    tablet(64)
    tablet(0)
    assert target.toPlainText() == "test", main.forwardStatus.text()
    assert translate(main.s["keys"][8]) == [69]
    pen(0x30)
    pen(0x10)
    assert len(target.toPlainText()) == 5 and not target.toPlainText().endswith(" ")
    target.clear()
    target.insertPlainText("test")
    assert translate(main.s["keys"][9]) == [32]
    pen(0x13)
    pen(0x12)
    assert main.editor.space
    pen(0x10)
    assert target.toPlainText() == "test ", (target.toPlainText(), main.forwardStatus.text())
    assert not main.editor.space
    print("PASS Windows input: undo, redo, near E, far Space, no repeated keys")
