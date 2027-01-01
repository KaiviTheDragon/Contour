"""Drawing helpers page: straight lines, adaptive smoothing and guides."""

from contour.core.assist import STEPS
from contour.ui.guides import KINDS, AreaPicker
from contour.ui.widgets import add, box, btn, card, check, combo, head, label, note, row, slider

KEYS = ["Нет"] + [f"Кнопка {i}" for i in range(1, 9)]


class AssistPage:
    def assistPage(self):
        g = self.guide
        line = card(
            head("Прямая линия"),
            row(
                label("Кнопка планшета"),
                1,
                combo(KEYS, self.s["lineButton"], lambda i: self.put("lineButton", i)),
            ),
            row(
                label("Угол"),
                1,
                combo(
                    ["Шаг 15°", "Шаг 30°", "Шаг 45°", "Любой"],
                    STEPS.index(self.s["lineStep"]),
                    lambda i: self.put("lineStep", STEPS[i]),
                ),
            ),
            note(
                "Зажмите кнопку и ведите перо: штрих до конца останется прямым. Работает на пробном холсте "
                "и в Krita. Сочетание клавиш этой кнопки там не отправляется."
            ),
        )
        smooth = card(
            head("Умная стабилизация"),
            self.toggle("adaptive", "Подстраивать под скорость пера"),
            self.slider("smooth", "Стабилизация линии", 0, 95),
            note(
                "Медленные линии сглаживаются сильнее, быстрые почти не отстают от пера. "
                "Силу задаёт ползунок, при нуле помощник не действует."
            ),
        )
        self.guideCheck = check("Показывать поверх всех окон", g["on"], lambda v: self.setGuide("on", v))

        self.guideFollow = check("По холсту Krita", g["follow"], lambda v: self.setGuide("follow", v))
        self.guideFollow.setToolTip("Сетка ложится на рисунок и двигается вместе с ним")

        def guide_slider(key, title, low, high, suffix):
            return slider(title, g[key], low, high, suffix, lambda v: self.setGuide(key, v))

        guides = card(
            head("Направляющие"),
            self.guideCheck,
            self.guideFollow,
            row(label("Вид"), 1, combo(KINDS, g["kind"], lambda i: self.setGuide("kind", i))),
            row(
                label("Показать и скрыть"), 1, combo(KEYS, g["button"], lambda i: self.setGuide("button", i))
            ),
            guide_slider("opacity", "Заметность", 5, 100, "%"),
            guide_slider("count", "Количество линий", 2, 24, ""),
            guide_slider("x", "Точка схода по горизонтали", 0, 100, "%"),
            guide_slider("y", "Линия горизонта", 0, 100, "%"),
            row(
                btn("Обвести холст", self.pickArea),
                btn("Весь экран", lambda: self.setArea([0.0, 0.0, 1.0, 1.0])),
                1,
            ),
            note(
                "Видны в любой программе и не попадают в рисунок. "
                "В Krita сами находят холст и двигаются с ним. В других программах обведите холст рамкой."
            ),
            1,
        )
        columns = row(add(box(), line, smooth, 1), guides)
        columns.setStretch(0, 1)
        columns.setStretch(1, 1)
        return columns

    def setGuide(self, key, value):
        self.guide[key] = value
        self.changed()
        self.guides.apply(self.guide, self.qscreen())
        self.follow()

    def setArea(self, area):
        self.guideFollow.setChecked(False)
        self.setGuide("area", area)

    def toggleGuides(self):
        self.guideCheck.setChecked(not self.guide["on"])
        self.journal.write("Направляющие " + ("показаны" if self.guide["on"] else "скрыты"))

    def pickArea(self):
        def done(area):
            self.setArea(area)
            self.guideCheck.setChecked(True)

        AreaPicker(self, self.qscreen(), done)
