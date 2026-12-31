"""Journal page: recording switches, recent entries and cleanup."""

import os

from PySide6.QtWidgets import QMessageBox, QPlainTextEdit

from contour.ui.style import ACC
from contour.ui.widgets import btn, card, check, head, label, note, row


class JournalPage:
    def journalPage(self):
        self.journalSize = label("", 13, ACC, 600)
        self.journalView = QPlainTextEdit()
        self.journalView.setReadOnly(True)
        self.journalView.setMinimumHeight(180)
        self.journalView.setLineWrapMode(QPlainTextEdit.NoWrap)
        self.journalShown = None
        recent = card(
            row(head("Последние события"), 1, self.journalSize),
            self.journalView,
            row(
                btn("Папка записей", lambda: os.startfile(str(self.journal.file.parent))),
                btn("Очистить записи", self.clearJournal),
                1,
            ),
        )
        recent.layout().setStretch(1, 1)
        settings = card(
            head("Запись"),
            check("Вести записи", self.cfg.get("journal", True), self.setJournal),
            check(
                "Записывать каждую точку пера",
                self.cfg.get("journalPoints", False),
                self.setJournalPoints,
            ),
            note(
                "Сохраняются кнопки планшета, начало и конец штрихов, имя активной программы, подключения и ошибки. "
                "Набор текста на клавиатуре не записывается. Записи хранятся только на этом компьютере, "
                "занимают не больше 10 МБ, самые старые удаляются сами."
            ),
        )
        page = row()
        page.setDirection(page.Direction.TopToBottom)
        page.addWidget(settings)
        page.addWidget(recent, 1)
        return page

    def setJournal(self, on):
        if not on:
            self.journal.write("Запись выключена")
        self.journal.enable(on)
        if on:
            self.journal.write("Запись включена")
        self.option("journal", on)
        self.syncJournal()

    def setJournalPoints(self, on):
        self.journal.points = on
        self.option("journalPoints", on)

    def syncJournal(self):
        size = self.journal.size()
        if size == self.journalShown:
            return
        self.journalShown = size
        self.journalSize.setText(
            f"{size / 1024:.0f} КБ" if size < 1024 * 1024 else f"{size / 1048576:.1f} МБ"
        )
        bar = self.journalView.verticalScrollBar()
        follow = bar.value() >= bar.maximum() - 2
        position = bar.value()
        self.journalView.setPlainText(self.journal.tail())
        bar.setValue(bar.maximum() if follow else position)

    def clearJournal(self):
        answer = QMessageBox.question(
            self, "Очистка", "Удалить все записи? Настройки, профили и калибровка останутся."
        )
        if answer != QMessageBox.Yes:
            return
        try:
            self.journal.clear()
        except OSError as err:
            QMessageBox.warning(self, "Очистка", str(err))
        self.journalShown = None
        self.syncJournal()
