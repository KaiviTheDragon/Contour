"""Tablet and pen buttons: editor shortcuts and test canvas actions."""

from PySide6.QtGui import QKeySequence
from PySide6.QtWidgets import QKeySequenceEdit

from contour.config import ACTIONS
from contour.ui.style import ACC, INK
from contour.ui.widgets import add, box, btn, card, check, combo, head, label, note, row


class ButtonsPage:
    def localKeys(self):
        # Snapshot old profiles once so editor shortcuts and canvas controls stay independent.
        return self.s.setdefault("canvasKeys", list(self.s["keys"]))

    def bindKey(self, group, i):
        edit = QKeySequenceEdit(QKeySequence(self.s[group][i]))
        edit.setMaximumSequenceLength(1)
        edit.setClearButtonEnabled(True)
        edit.setStyleSheet("QLineEdit{padding:0;border:0;}")
        edit.keySequenceChanged.connect(lambda k: self.assign(group, i, k.toString()))
        return edit

    def assign(self, group, i, value):
        self.s[group][i] = value
        self.changed()

    def keysPage(self):
        self.localKeys()
        self.buttonInfo = label("Нажмите кнопку", 12, ACC)
        self.forwardStatus = note(
            "Откройте редактор и нажмите кнопку планшета. Здесь появится отправленное сочетание."
        )

        def keyrow(i):
            title = f"Кнопка {i + 1}" if i < 8 else ["Ближняя", "Дальняя"][i - 8]
            name = label(title, 14, INK, 500)
            name.setFixedWidth(100)
            edit = self.bindKey("keys", i)
            edit.setFixedHeight(38)
            return row(name, edit)

        tablet = card(row(head("Планшет"), 1, self.buttonInfo), *[keyrow(i) for i in range(8)], 1)
        tablet.layout().setSpacing(15)
        pen = card(
            head("Перо"),
            keyrow(8),
            keyrow(9),
            note(
                "Ближняя кнопка расположена у наконечника. Удерживайте кнопку с пробелом, чтобы двигать холст в Krita."
            ),
        )
        output = card(
            head("Передача сочетаний"),
            check(
                "Включить в редакторах", self.cfg.get("external", True), lambda v: self.option("external", v)
            ),
            self.forwardStatus,
            1,
            row(btn("Профили", lambda: self.go(4)), btn("Панель драйвера", self.native), 1),
        )
        columns = row(tablet, add(box(), pen, output))
        columns.setStretch(0, 1)
        columns.setStretch(1, 1)
        return add(
            box(),
            note(
                "Выберите поле и нажмите сочетание клавиш. Contour передаст его в активный редактор, например Krita или Photoshop."
            ),
            columns,
        )

    def localPage(self):
        self.localInfo = label("Нажмите кнопку", 12, ACC)

        def keyrow(i):
            name = label(str(i + 1) if i < 8 else ["Ближняя", "Дальняя", "Торец"][i - 8], 13, ACC, 600)
            name.setFixedWidth(30 if i < 8 else 68)
            edit = self.bindKey("canvasKeys", i)
            edit.setFixedWidth(122)
            action = combo(
                ACTIONS, ACTIONS.index(self.s["actions"][i]), lambda j: self.assign("actions", i, ACTIONS[j])
            )
            return row(name, edit, action)

        tablet = card(row(head("Планшет"), 1, self.localInfo), *[keyrow(i) for i in range(8)], 1)
        pen = card(
            head("Перо"), *[keyrow(i) for i in range(8, 11)], note("Торец доступен только через клавиатуру.")
        )

        def quick(i):
            return row(
                label("Слот " + str(i + 1)),
                1,
                combo(
                    ACTIONS[:8],
                    ACTIONS.index(self.s["quick"][i]),
                    lambda j: self.assign("quick", i, ACTIONS[j]),
                ),
            )

        tools = card(head("Меню холста"), *[quick(i) for i in range(4)], 1)
        for f in (tablet, pen, tools):
            f.layout().setSpacing(8)
        return add(
            box(),
            note(
                "Слева указана клавиша для пробного холста, справа — действие кнопки. Настройки редакторов остаются прежними."
            ),
            row(tablet, add(box(), pen, tools)),
            row(btn("Перейти на холст", lambda: self.go(0), True), 1),
        )
