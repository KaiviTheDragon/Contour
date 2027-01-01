"""Names of body parts and the panel that changes the selected one."""

import re

from PySide6.QtWidgets import QFrame, QGridLayout, QSizePolicy, QWidget

from contour.core.editing import PAIRED, twin
from contour.core.skeleton import (
    BODY_FORMS,
    EAR_FORMS,
    EXTRA,
    EYE_RANGES,
    FERALS,
    HUMAN,
    JOINTS,
    LIMIT,
    MOUTH_RANGES,
    MUSCLES,
    PERSON,
    eye_look,
    head_key,
    is_eye,
    mouth_look,
    top_look,
)
from contour.ui.style import ACC, SUB
from contour.ui.widgets import Bar, add, box, btn, check, combo, head, label, row

NAMES = {
    "root": "Таз",
    "chest": "Грудь и спина",
    "head": "Голова",
    "gaze": "Взгляд",
    "muzzle": "Морда",
    "eye": "Глаз",
    "shoulder": "Плечо",
    "elbow": "Рука до локтя",
    "wrist": "Предплечье",
    "hand": "Кисть",
    "hip": "Тазобедренный сустав",
    "knee": "Бедро",
    "ankle": "Голень",
    "foot": "Стопа",
    "earBase": "Основание уха",
    "ear": "Ухо",
    "hornBase": "Основание рога",
    "hornA": "Рог",
    "hornB": "Рог, середина",
    "hornC": "Кончик рога",
    "wingBase": "Основание крыла",
    "wingA": "Крыло до локтя",
    "wingB": "Крыло до кисти",
    "fingerA": "Верхний палец крыла",
    "fingerB": "Средний палец крыла",
    "fingerC": "Нижний палец крыла",
}
FORMS = {
    "nose": "Нос",
    "nostril": "Ноздря",
    "bridge": "Переносица",
    "chin": "Подбородок",
    "crown": "Макушка",
    "nape": "Затылок",
    "brow": "Бровь",
    "cheek": "Скула",
    "jaw": "Угол челюсти",
    "lip": "Уголок рта",
    "lipMid": "Середина губы",
    "forehead": "Лоб",
    "temple": "Висок",
    "stop": "Переход лба в нос",
    "throat": "Горло под челюстью",
    "noseTop": "Спинка носа",
    "noseWing": "Бок носа",
    "pad": "Бок морды",
    "snout": "Бок морды, у глаз",
    "under": "Низ челюсти",
    "jowl": "Бок нижней челюсти",
    "earRim": "Внутренний край уха",
    "earRimRoot": "Внутренний край уха, у головы",
    "earRimLow": "Внутренний край уха, низ",
    "earRimHigh": "Внутренний край уха, верх",
    "earEdge": "Внешний край уха",
    "earEdgeRoot": "Внешний край уха, у головы",
    "earEdgeLow": "Внешний край уха, низ",
    "earEdgeHigh": "Внешний край уха, верх",
    "earBend": "Изгиб уха",
    "waist": "Талия",
    "belly": "Живот",
    "keel": "Грудь спереди",
    "withers": "Лопатки",
    "rump": "Таз сзади",
    "loin": "Поясница",
    "groin": "Низ живота",
    "neckFront": "Шея спереди",
    "neckBack": "Загривок",
    "rib": "Рёбра",
    "flank": "Бок",
    "haunch": "Бок таза",
    "pec": "Грудная мышца",
    "deltoid": "Плечо снаружи",
    "bicep": "Бицепс",
    "tricep": "Трицепс",
    "elbowTip": "Локоть",
    "forearm": "Мышца предплечья",
    "thigh": "Бедро спереди",
    "ham": "Бедро сзади",
    "kneeTip": "Колено",
    "shin": "Голень спереди",
    "calf": "Икра",
    "hock": "Пятка",
    "lidIn": "Внутренний угол глаза",
    "lidOut": "Внешний угол глаза",
    "lidTop": "Верхнее веко",
    "lidLow": "Нижнее веко",
    "tuft": "Шерсть на щеке",
    "tuftLow": "Шерсть у челюсти",
}
NAMES.update(FORMS)
TOES = {"1": "Пальцы передней лапы", "2": "Пальцы задней лапы", "": "Пальцы ноги"}
PAWS = {"keel": "Грудина", "withers": "Холка", "rump": "Круп"}
PAWS.update({"elbow": "Передняя лапа, верх", "wrist": "Передняя лапа, низ", "hand": "Передняя пясть"})
PAWS.update(foot="Задняя плюсна", haunch="Бедро у крупа", groin="Пах")
# Points to show: a few at a time are easier to hit than all at once.
ZONES = ["Все части", "Глаза", "Морда", "Голова и уши", "Туловище", "Руки", "Ноги", "Хвост и крылья"]
STEMS = {
    1: ("eye", "lidIn", "lidOut", "lidTop", "lidLow", "brow"),
    2: (
        *("muzzle", "nose", "noseTop", "noseWing", "nostril", "bridge", "stop", "pad", "snout"),
        *("lip", "lipMid", "chin", "jowl", "under", "jaw"),
    ),
    3: (
        *("head", "gaze", "crown", "forehead", "temple", "nape", "cheek", "jaw", "throat", "brow"),
        *("tuft", "tuftLow", "ear", "earBase", "hornBase", "hornA", "hornB", "hornC", *EAR_FORMS),
    ),
    4: ("root", "chest", "neck", "head", *(n for n in BODY_FORMS if n not in {**MUSCLES, **JOINTS})),
    5: (
        "shoulder",
        "elbow",
        "wrist",
        "hand",
        *(n for n, v in {**MUSCLES, **JOINTS}.items() if v[0] == "arm"),
    ),
    6: (
        "hip",
        "knee",
        "ankle",
        "foot",
        "toe",
        *(n for n, v in {**MUSCLES, **JOINTS}.items() if v[0] == "leg"),
    ),
    7: ("root", "tail", "wingBase", "wingA", "wingB", "fingerA", "fingerB", "fingerC"),
}


def in_zone(name, zone):
    """Does a point belong to the chosen zone? Circles added by the user always do."""
    if not zone or re.fullmatch(EXTRA, name):
        return True
    return any(re.fullmatch(stem + r"\d?[LR]?\d?", name) for stem in STEMS[zone])


SHAPES = ["Миндаль", "Круглые", "Большие кемоно", "Сонные", "Строгие", "Закрытые ^ ^"]
PLACES = ["По бокам", "Спереди"]
SNOUT_SHAPES = ["Обычная", "Прямая", "Тупая", "Восточная", "Клюв", "Вздёрнутая", "Острая"]
TEETH = ["Нет", "Клыки", "Все зубы"]
PUPILS = ["Круглый", "Щель", "Без зрачка"]


def title(f, name):
    """Return a readable name of a part. Sides are given as in the front view."""
    number = ""
    if name.startswith("toe"):
        name, number = name[:4], name[4:]
    match = re.fullmatch(r"(x\d+|neck\d|tail\d|[a-z]+(?:[A-Z][a-z]+)+|[a-z]+[ABC]|[a-z]+?)([LR]?)", name)
    stem, side = match.groups() if match else (name, "")
    if stem == "toe":
        text = TOES[number]
    elif stem[0] == "x":
        text = f"Круг {int(stem[1:]) + 1}"
    elif stem[:-1] in ("neck", "tail"):
        text = ("Шея" if stem[0] == "n" else "Хвост") + f", часть {int(stem[-1]) + 1}"
    elif f["body"] in FERALS and stem in PAWS:
        text = PAWS[stem]
    elif f["body"] != HUMAN and stem == "hock":
        text = "Скакательный сустав"
    elif f["body"] != HUMAN and stem == "foot":
        text = "Плюсна"
    else:
        text = NAMES.get(stem, stem)
    return text + {"L": " · левая сторона", "R": " · правая сторона", "": ""}[side]


EARS = ["Нет", "Волчьи", "Лисьи", "Кошачьи", "Кроличьи", "Драконьи", "Висячие", "Плавники"]
HORNS = ["Нет", "Назад", "Вверх", "Бараньи", "Короткие"]


class MouthPanel(QWidget):
    """Shape of the muzzle, open mouth and teeth. short leaves only the main controls."""

    CHOICES = {"place": ("Глаза", PLACES), "shape": ("Форма морды", SNOUT_SHAPES), "teeth": ("Зубы", TEETH)}
    SLIDERS = {"open": "Открыть рот", "thick": "Толщина морды", "height": "Высота морды", "jaw": "Челюсть"}

    def __init__(self, shop, short=False):
        super().__init__()
        self.shop = shop
        person = shop.f["head"] == PERSON
        names = ["open"] if person else ["open", "thick"] if short else ["open", "height", "jaw"]
        column = box(False, 8)
        column.setContentsMargins(0, 0, 0, 0)
        self.combos, self.sliders = {}, {}
        for key in () if person or short else ("shape", "teeth"):
            text, values = self.CHOICES[key]
            self.combos[key] = combo(values, 0, lambda i, k=key: self.choose(k, i))
            column.addLayout(row(label(text), 1, self.combos[key]))
        if short:
            column.addLayout(self.choices(person))
        grid = QGridLayout()
        grid.setHorizontalSpacing(18)
        for i, key in enumerate(names):
            bar = Bar()
            bar.setRange(*(LIMIT if key == "thick" else MOUTH_RANGES[key]))
            value = label("", 13, ACC, 600)
            bar.valueChanged.connect(shop.thick if key == "thick" else lambda v, k=key: shop.mouth(**{k: v}))
            self.sliders[key] = bar, value
            grid.addLayout(add(box(False, 3), row(label(self.SLIDERS[key]), 1, value), bar), i // 2, i % 2)
        column.addLayout(grid)
        self.setLayout(column)
        shop.changed.connect(self.refresh)
        self.refresh()

    def choices(self, person):
        """Kinds of ears, horns, eyes and muzzle, with a name above each."""
        grid = QGridLayout()
        grid.setHorizontalSpacing(18)
        grid.setVerticalSpacing(8)
        found = [("ears", "Уши", EARS), ("horns", "Рога", HORNS)]
        if not person:
            found += [(key, *self.CHOICES[key]) for key in ("place", "shape")]
        for i, (key, text, values) in enumerate(found):
            act = (lambda n, k=key: self.shop.top(**{k: n})) if i < 2 else lambda n, k=key: self.choose(k, n)
            self.combos[key] = combo(values, 0, act)
            grid.addLayout(add(box(False, 4), label(text, 13, SUB), self.combos[key]), i // 2, i % 2)
        return grid

    def choose(self, key, value):
        (self.shop.eye if key == "place" else self.shop.mouth)(**{key: value})

    def refresh(self):
        look = {**mouth_look(self.shop.f), **top_look(self.shop.f), "place": eye_look(self.shop.f)["place"]}
        sizes = self.shop.f["custom"].get(head_key(self.shop.f), {}).get("size", {})
        look["thick"] = round(sizes.get("muzzle", (100, 100))[1])
        for key, choice in self.combos.items():
            choice.blockSignals(True)
            choice.setCurrentIndex(look[key])
            choice.blockSignals(False)
        for key, (bar, value) in self.sliders.items():
            bar.blockSignals(True)
            bar.setValue(look[key])
            bar.blockSignals(False)
            value.setText(f"{look[key]}%")


class PartPanel(QFrame):
    """Size and shape of the selected part."""

    def __init__(self, workshop, parent=None):
        super().__init__(parent)
        self.shop = workshop
        self.setObjectName("card")
        self.name = head("")
        close = btn("×", lambda: workshop.choose(None))
        close.setFixedWidth(40)
        close.setToolTip("Закончить с этой частью")
        self.sliders = {}
        self.values = {}
        self.cells = {}
        self.names = {}
        column = add(box(False, 10, 18), row(self.name, 1, close))
        sizes = box(True, 18)
        column.addLayout(sizes)
        for index, (key, text) in enumerate((("length", "Длина"), ("thickness", "Толщина"))):
            slider = Bar()
            slider.setRange(*LIMIT)
            value = label("", 13, ACC, 600)
            slider.valueChanged.connect(lambda v, k=key: workshop.resize(**{k: v}))
            self.sliders[key], self.values[key] = slider, (value, index)
            self.cells[key] = QWidget()
            name = label(text)
            self.names[key] = name
            self.cells[key].setLayout(add(box(False, 3), row(name, 1, value), slider))
            sizes.addWidget(self.cells[key])
        self.depth = Bar()
        self.depth.setRange(-98, 98)
        self.depth.valueChanged.connect(workshop.setDepth)
        self.depthText = label("", 13, ACC, 600)
        self.depthCell = QWidget()
        self.depthCell.setLayout(add(box(False, 3), row(label("Глубина"), 1, self.depthText), self.depth))
        column.addWidget(self.depthCell)
        self.lean = Bar()
        self.lean.valueChanged.connect(workshop.setLean)
        self.leanText = label("", 13, ACC, 600)
        self.leanCell = QWidget()
        self.leanCell.setLayout(add(box(False, 3), row(label("Наклон головы"), 1, self.leanText), self.lean))
        column.addWidget(self.leanCell)
        self.eye = self.eyeControls()
        column.addWidget(self.eye)
        self.mouth = None  # Belongs to one kind of head.
        self.mouthPlace = box(False, 0)
        column.addLayout(self.mouthPlace)
        self.buttons = {
            "add": btn("+ Добавить круг", workshop.add, True),
            "reset": btn("Как было", workshop.reset),
            "remove": btn("Удалить круг", workshop.remove),
        }
        self.buttons["add"].setToolTip("Новый круг вырастет из этой точки: рог, шип, гребень, борода")
        self.buttons["reset"].setToolTip("Вернуть этой части обычные размеры и положение")
        grid = QGridLayout()
        grid.setSpacing(8)
        for i, button in enumerate(self.buttons.values()):
            button.setMinimumHeight(40)
            grid.addWidget(button, i // 2, i % 2)
        column.addLayout(grid)
        self.mirror = check("Обе стороны", workshop.mirror, self.setMirror)
        self.stretch = check("Тянуть длину", workshop.stretch, self.setStretch)
        self.stretch.setToolTip("Когда тянете точку, часть становится длиннее или короче")
        self.whole = check("Вся рука или нога следом", workshop.whole, self.setWhole)
        self.mirror.setToolTip("Размеры, форма и новые круги повторяются на второй стороне")
        add(column, self.whole, row(self.mirror, 1, self.stretch), 1)
        for cell in (*self.cells.values(), self.depthCell, self.leanCell):
            cell.setSizePolicy(QSizePolicy.Preferred, QSizePolicy.Maximum)
            cell.layout().setContentsMargins(0, 0, 0, 0)
        self.setLayout(column)
        workshop.changed.connect(self.refresh)
        workshop.chosen.connect(self.refresh)
        self.refresh()

    def eyeControls(self):
        """Look of both eyes: shape, pupil, tilt and iris."""
        self.eyeCombos = {
            "shape": combo(SHAPES, 0, lambda i: self.shop.eye(shape=i)),
            "pupil": combo(PUPILS, 0, lambda i: self.shop.eye(pupil=i)),
        }
        self.eyeSliders = {}
        rows = [
            row(label("Форма"), 1, self.eyeCombos["shape"]),
            row(label("Зрачок"), 1, self.eyeCombos["pupil"]),
        ]
        pair = box(True, 18)
        for key, text in (("tilt", "Наклон"), ("iris", "Радужка")):
            slider = Bar()
            slider.setRange(*EYE_RANGES[key])
            value = label("", 13, ACC, 600)
            slider.valueChanged.connect(lambda v, k=key: self.shop.eye(**{k: v}))
            self.eyeSliders[key] = slider, value
            pair.addLayout(add(box(False, 3), row(label(text), 1, value), slider))
        widget = QWidget()
        widget.setLayout(add(box(False, 8), *rows, pair))
        return widget

    def refreshEye(self):
        look = eye_look(self.shop.f)
        for key, choice in self.eyeCombos.items():
            choice.blockSignals(True)
            choice.setCurrentIndex(look[key])
            choice.blockSignals(False)
        for key, (slider, value) in self.eyeSliders.items():
            slider.blockSignals(True)
            slider.setValue(look[key])
            slider.blockSignals(False)
            value.setText(f"{look[key]}{'°' if key == 'tilt' else '%'}")

    def refreshMouth(self, on):
        kind = self.shop.f["head"] == PERSON
        if on and (self.mouth is None or self.mouthKind != kind):
            if self.mouth:
                self.mouth.hide()
                self.mouth.deleteLater()
            self.mouth, self.mouthKind = MouthPanel(self.shop), kind
            self.mouthPlace.addWidget(self.mouth)
        if self.mouth:
            self.mouth.setVisible(on)

    def setMirror(self, on):
        self.shop.mirror = on

    def setWhole(self, on):
        self.shop.whole = on
        self.refresh()

    def setStretch(self, on):
        self.shop.stretch = on

    def refresh(self):
        if not self.shop.part:
            return
        able = self.shop.abilities()
        sizes = self.shop.sizes()
        self.name.setText(title(self.shop.f, self.shop.part))
        for key, slider in self.sliders.items():
            value, index = self.values[key]
            slider.blockSignals(True)
            slider.setValue(round(sizes[index]))
            slider.blockSignals(False)
            value.setText(f"{round(sizes[index])}%")
            self.cells[key].setVisible(key in able)
        value = self.shop.depth()
        self.depth.blockSignals(True)
        self.depth.setValue(value)
        self.depth.blockSignals(False)
        text = "вровень" if abs(value) < 5 else f"к вам {value}%" if value > 0 else f"от вас {-value}%"
        self.depthText.setText(text)
        self.depthCell.setVisible("depth" in able)
        value, most = self.shop.lean()
        self.lean.blockSignals(True)
        self.lean.setRange(-most, most)
        self.lean.setValue(round(value))
        self.lean.blockSignals(False)
        self.leanText.setText(f"{round(value)}°")
        self.leanCell.setVisible("lean" in able)
        self.whole.setVisible("limb" in able)
        # Poses of arms and legs are never mirrored, only their sizes.
        eye = is_eye(self.shop.part)
        self.names["length"].setText("Высота" if eye else "Длина")
        form = "form" in able
        self.names["thickness"].setText("Ширина" if eye else "Размер" if form else "Толщина")
        self.stretch.setVisible(not eye and not form)
        self.mirror.setVisible(twin(self.shop.part) is not None or self.shop.part in PAIRED)
        if eye:
            self.refreshEye()
        self.eye.setVisible(eye)
        self.refreshMouth("mouth" in able)
        for key, button in self.buttons.items():
            button.setVisible(key in able or key == "reset" and self.shop.part != "head")
        for box_, value in (
            (self.mirror, self.shop.mirror),
            (self.stretch, self.shop.stretch),
            (self.whole, self.shop.whole),
        ):
            box_.blockSignals(True)
            box_.setChecked(value)
            box_.blockSignals(False)
