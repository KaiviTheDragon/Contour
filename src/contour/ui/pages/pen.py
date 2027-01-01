"""Pen response page and the programs it is connected to."""

from PySide6.QtWidgets import QMessageBox, QProgressBar

from contour.config import DEFAULT
from contour.core.pen_response import LIMITS
from contour.outputs import krita
from contour.ui.style import ACC, INK
from contour.ui.widgets import add, box, btn, card, check, head, label, note, row


class PenPage:
    def penPage(self):
        reset = btn("Сбросить", self.resetPen)
        control = card(
            row(head("Отклик пера"), 1, reset),
            self.curve,
            self.slider("power", "Жёсткость", 35, 240),
            self.slider("sens", "Чувствительность", 0, 100),
            self.slider("dead", "Мёртвая зона", 0, 30),
            self.slider("smooth", "Стабилизация линии", 0, 95),
            self.slider("filter", "Сглаживание нажима", 0, 95),
            1,
        )
        self.linkStatus = label("Проверка подключения", 15, ACC, 600, True)
        self.linkProfile = note("")
        self.linkValue = label("—", 17, INK, 600)
        self.linkMeter = QProgressBar()
        self.linkMeter.setTextVisible(False)
        self.linkMeter.setFixedHeight(7)
        self.linkMeter.setRange(0, 1000)
        self.linkHelp = note("")
        link = card(
            row(head("Подключение к Krita"), 1, self.linkStatus),
            check(
                "Обрабатывать штрихи в Krita",
                self.cfg.get("kritaPen", True),
                lambda v: self.option("kritaPen", v),
            ),
            self.linkProfile,
            self.linkHelp,
        )
        monitor = card(
            head("Нажим в Krita"),
            self.linkValue,
            self.linkMeter,
            note("Вход и выход последней точки до применения собственной кривой Krita."),
        )
        others = card(
            head("Другие программы"),
            note(
                "Кнопки работают в редакторах и программах с профилем .exe. Нажим они пока получают от драйвера планшета без изменений."
            ),
            row(btn("Проверить штрих", lambda: self.go(0), True), 1),
        )
        right = add(box(), link, monitor, others, 1)
        layout = row(control, right)
        layout.setStretch(0, 45)
        layout.setStretch(1, 55)
        self.syncKrita()
        return add(
            box(),
            note(
                "Отклик пера общий для всех подключений. Сейчас он действует на пробном холсте и в Krita. Изменения применяются со следующего штриха."
            ),
            layout,
        )

    def syncKrita(self):
        state = krita.status()
        if state is None:
            self.journal.state("Krita", "нет связи")
            self.linkStatus.setText("Нет связи")
            self.linkProfile.setText(
                "Откройте Krita и проверьте, что Contour Pen включён в диспетчере модулей Python."
            )
            self.linkHelp.setText("Если расширение только что установлено, перезапустите Krita.")
            self.linkMeter.setValue(0)
            self.linkValue.setText("—")
            return
        self.linkStatus.setText(
            "Ошибка" if state.get("error") else "Подключено" if state.get("enabled") else "Выключено"
        )
        profile = state.get("profile", "")
        self.journal.state(
            "Krita",
            f"{self.linkStatus.text().lower()}, профиль «{profile}», источник {state.get('source') or 'неизвестен'}"
            + (f", ошибка {state['error']}" if state.get("error") else ""),
        )
        self.linkProfile.setText("Профиль Krita · " + profile)
        helptext = "Проведите линию пером в Krita. Здесь появится источник сигнала."
        if "source" not in state:
            helptext = "Перезапустите Krita, чтобы загрузить обновлённое расширение."
        elif state.get("count"):
            helptext = (
                "Нажим поступает напрямую от планшета."
                if state.get("source") == "USB"
                else "Нажим поступает от планшетного ввода Krita."
            )
        elif state.get("mouse") and not state.get("tablet"):
            helptext = "Krita видит мышь. Проверьте подключение пера."
        if not state.get("enabled"):
            helptext = "Используется стандартный ввод Krita."
        if profile != self.name:
            helptext = "Чтобы изменить отклик в Krita, выберите профиль «" + profile + "»."
        if state.get("error"):
            helptext = "Ошибка расширения · " + str(state["error"])
        self.linkHelp.setText(helptext)
        if state.get("count") and state.get("enabled"):
            self.linkValue.setText(f"{state['raw']:.1%}   →   {state['output']:.1%}")
            self.linkMeter.setValue(round(state["output"] * 1000))
        else:
            self.linkMeter.setValue(0)
            self.linkValue.setText("Нет штрихов")

    def resetPen(self):
        answer = QMessageBox.question(
            self, "Отклик пера", f"Вернуть обычный отклик пера в профиле «{self.name}»?"
        )
        if answer != QMessageBox.Yes:
            return
        for k in LIMITS:
            self.s[k] = DEFAULT[k]
        self.build()
        self.changed()
