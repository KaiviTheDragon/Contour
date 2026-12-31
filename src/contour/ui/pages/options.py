"""Application options page."""

import os

from PySide6.QtWidgets import QMessageBox

from contour import __version__
from contour.config import DATA
from contour.system.autostart import startup
from contour.ui.style import ACC
from contour.ui.widgets import add, box, btn, card, check, head, label, note, row


class OptionsPage:
    def optionsPage(self):
        try:
            enabled = startup()
        except OSError:
            enabled = False

        def start(v):
            try:
                startup(v)
            except OSError as err:
                QMessageBox.warning(self, "Автозапуск", str(err))

        def discord(v):
            self.option("discord", v)
            self.syncDiscord()

        self.discordState = label("", 13, ACC)
        return add(
            box(),
            card(
                head("Запуск и фон"),
                check("Запускать Contour в трее при входе в Windows", enabled, start),
                check(
                    "Сворачивать в трей при закрытии окна",
                    self.cfg.get("tray", False),
                    lambda v: self.option("tray", v),
                ),
                check(
                    "При выходе вернуть профили и калибровку к состоянию при запуске",
                    self.cfg.get("restore", False),
                    lambda v: self.option("restore", v),
                ),
                note(
                    "Настройки сохраняются автоматически. Для завершения работы используйте меню значка в трее."
                ),
            ),
            card(
                row(head("Discord"), 1, self.discordState),
                check("Показывать в профиле, чем вы заняты", self.cfg.get("discord", False), discord),
                note(
                    "Видны название редактора, время рисования, штрихи, путь пера, темп, нажим, отмены кнопкой, дни подряд, модель и разметка. Имена файлов и другие программы не передаются."
                ),
            ),
            card(
                head("Устройство и драйвер"),
                note(
                    "Планшет подключается по USB HID, поддерживаемые модели описаны в папке devices.\nContour читает координаты и нажим через установленный драйвер. Кнопки работают в поддерживаемых редакторах и программах с профилем .exe. Windows Ink, WinTab и системные касания настраиваются в драйвере."
                ),
                row(
                    btn("Панель драйвера", self.native),
                    btn("Папка настроек", lambda: os.startfile(str(DATA))),
                    1,
                ),
            ),
            card(
                head(f"Contour   /   {__version__}"),
                note(
                    "Язык интерфейса — русский. Параметры Contour не изменяют конфигурацию штатного драйвера."
                ),
            ),
            1,
        )
