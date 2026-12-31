"""Touch input page."""

from contour.ui.widgets import add, box, btn, card, head, note, row


class TouchPage:
    def touchPage(self):
        return add(
            box(),
            card(
                head("Касания на пробном холсте"),
                self.toggle("touch", "Разрешить сенсорный ввод на холсте"),
                self.toggle("multi", "Игнорировать одиночное касание"),
                note("При касании двумя пальцами рисует первый палец."),
                self.toggle("palm", "Игнорировать ладонь рядом с пером"),
                note("Касания блокируются на время наведения пера и ещё на полсекунды."),
            ),
            card(
                head("Сенсорный экран Windows"),
                note(
                    "Contour обрабатывает только касания, которые передаёт Windows. Если они отключены в драйвере планшета, включите их в его панели."
                ),
                row(btn("Панель драйвера", self.native), 1),
            ),
            1,
        )
