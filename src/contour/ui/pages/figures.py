"""Models part of the helpers page: heads, poseable bodies and simple shapes."""

from PySide6.QtWidgets import QGridLayout, QInputDialog, QMenu, QMessageBox, QSizePolicy, QWidget

from contour.core import editing, skeleton
from contour.core.figures import BODY, HEAD
from contour.core.skeleton import PERSON
from contour.outputs import krita
from contour.ui.figures import (
    BODIES,
    HEADS,
    KINDS,
    RANGES,
    VIEWS,
    FigureEditor,
    FigurePreview,
    choose_body,
    load,
    wrap,
)
from contour.ui.follow import mirror, settle
from contour.ui.parts import MouthPanel, PartPanel
from contour.ui.style import SUB
from contour.ui.widgets import add, box, btn, card, check, combo, head, label, note, row, slider

KEYS = ["Нет"] + [f"Кнопка {i}" for i in range(1, 9)]
POINTS = (
    "Коснитесь точки, чтобы изменить размер части или вырастить новый круг. Тяните точку, чтобы менять позу. "
)
NOTES = [
    POINTS + "Стрелка указывает, куда смотрит персонаж.",
    POINTS + "Жёлтая точка — взгляд.",
    "Любой предмет сначала можно вписать в коробку. Кресты отмечают середины граней в перспективе.",
    "Из цилиндров строят руки, ноги, шею и посуду. Чем сильнее наклон, тем круглее торец.",
    "Поворот меняет направление света. Тёмная область — тень, маленький овал — блик.",
    "Самый простой набросок головы. Где линии пересекаются, туда и смотрит персонаж. "
    "Поперечная линия — глаза, продольная — середина лица, пунктир — обратная сторона.",
    "Круг с двумя линиями без обратной стороны. Где линии пересекаются, туда и смотрит персонаж.",
]
PARTS = {"muzzle": "Морда", "ears": "Уши", "horns": "Рога", "neck": "Шея", "tail": "Хвост", "wings": "Крылья"}


def parts(f):
    """Return the names of the sliders that make a difference for this model."""
    if f["kind"] not in (HEAD, BODY):
        return []
    look = skeleton.top_look(f)
    found = ["muzzle", *(key for key in ("ears", "horns") if look[key])]
    if f["kind"] == BODY and f["body"] != skeleton.HUMAN:
        found += ["neck", "tail"]
        if f["body"] in skeleton.WINGED:
            found.append("wings")
    return found


def model_key(f):
    """Models with another key have other controls."""
    return f["kind"], f["head"], f["body"], *parts(f)


def load_characters(values):
    """Take only well-formed characters from the settings file."""
    if not isinstance(values, dict):
        return {}
    return {
        name: editing.character(load(look))
        for name, look in values.items()
        if name and isinstance(look, dict) and look.get("kind") in (HEAD, BODY)
    }


class FiguresPage:
    def figuresPage(self):
        f = self.figure
        shop = self.workshop
        self.builtModel = model_key(f)
        self.figureView = FigurePreview(shop)
        self.figureView.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Expanding)
        self.figureCheck = check("Показывать модель на холсте", f["on"], lambda v: shop.change({"on": v}))
        views = btn("Ракурс", lambda: self.figureMenu(views, VIEWS, self.setView))
        self.undoButton = btn("Отменить", shop.undo)
        self.goneButton = btn("Убрать", lambda: self.figureCheck.setChecked(False))
        self.goneButton.setToolTip("Убрать модель с холста")
        controls = [views]
        closer = []
        self.detailButton = None
        if f["kind"] in (HEAD, BODY):
            detail = btn("Все точки", lambda: shop.change({"detail": detail.isChecked()}))
            detail.setObjectName("tab")
            detail.setCheckable(True)
            detail.setChecked(f["detail"])
            detail.setToolTip("Подбородок, нос, брови, скулы, спина, живот, пальцы и другие мелкие части")
            closer.append(detail)
            self.detailButton = detail
        if f["kind"] == BODY:
            poses = btn("Поза", lambda: self.figureMenu(poses, self.poseNames(), shop.preset))
            controls.append(poses)
            zoom = btn("Голова ближе", self.zoomHead)
            zoom.setObjectName("tab")
            zoom.setCheckable(True)
            closer.append(zoom)
            self.zoomButton = zoom
        preview = card(
            row(head("Модель"), 1, *closer, combo(KINDS, f["kind"], lambda i: shop.change({"kind": i}))),
            self.figureView,
            row(*controls, self.undoButton, 1, self.goneButton, btn("На холст", self.editFigure, True)),
            note(NOTES[f["kind"]]),
        )
        preview.layout().setStretch(1, 1)
        right = box()
        self.characterBox = self.partPanel = None
        if f["kind"] in (HEAD, BODY):
            self.characterBox = self.characterCard()
            self.partPanel = PartPanel(shop)
            add(right, self.characterBox, self.partPanel)
        self.tilt = slider(
            "Наклон модели", round(f["roll"]), -180, 180, "°", lambda v: shop.change({"roll": v})
        )
        follow = check("Держаться за холст Krita", f["follow"], self.setFollow)
        follow.setToolTip("Модель поворачивается, двигается и меняет размер вместе с рисунком")
        pin = check("Закрепить: только картинка", f["light"], lambda v: shop.change({"light": v}))
        pin.setToolTip("Модель едет за холстом готовой картинкой. Пока вы рисуете, Contour не трогает Krita")
        self.canvasState = label("", 13, SUB, 400, True)
        self.updateButton = btn("Обновить и перезапустить Krita", self.updateKrita, True)
        self.updateButton.hide()
        self.matchButton = btn("По рисунку", self.matchFigure)
        self.matchButton.setToolTip("Отметьте на рисунке глаза, нос и уши: голова подстроится под него сама")
        place = card(
            row(head("На холсте"), 1, *([self.matchButton] if f["kind"] == HEAD else [])),
            self.figureCheck,
            follow,
            pin,
            self.canvasState,
            self.updateButton,
            row(
                self.tilt,
                slider("Заметность", f["opacity"], 5, 100, "%", lambda v: shop.change({"opacity": v})),
            ),
            row(
                label("Кнопка: показать и скрыть"),
                1,
                combo(KEYS, f["button"], lambda i: shop.change({"button": i})),
            ),
            row(label("Кнопка: настроить"), 1, combo(KEYS, f["edit"], lambda i: shop.change({"edit": i}))),
        )
        self.syncCanvas()
        columns = row(preview, add(right, place, 1))
        columns.setStretch(0, 1)
        columns.setStretch(1, 1)
        # A widget without a parent must only be hidden: showing it would open a window.
        if self.partPanel:
            (self.partPanel if shop.part is None else self.characterBox).hide()
        self.undoButton.setEnabled(bool(shop.history))
        self.goneButton.setEnabled(f["on"])
        return columns

    def zoomHead(self):
        self.figureView.near = not self.figureView.near
        self.figureView.update()

    def poseNames(self):
        return ["Стоит", *skeleton.presets(self.figure["body"])]

    def characterCard(self):
        f = self.figure
        shop = self.workshop
        saved = btn("Мои персонажи", lambda: self.characterMenu(saved))
        styles = btn("Стиль", lambda: self.figureMenu(styles, editing.STYLES, shop.style))
        styles.setToolTip("Готовый вид глаз, морды и пропорций. Поза и добавленные круги останутся")
        rows = [row(head("Персонаж"), 1, styles, saved)]
        if f["kind"] == BODY:
            bodies = combo(BODIES, f["body"], lambda i: shop.change(choose_body(i, f["head"])))
        heads = combo(HEADS, f["head"], lambda i: shop.change({"head": i}))
        if f["kind"] == BODY:
            rows.append(row(label("Тело"), bodies, 1, label("Голова"), heads))
        else:
            rows.append(row(label("Голова"), 1, heads))
        grid = QGridLayout()
        grid.setContentsMargins(0, 0, 0, 0)
        grid.setHorizontalSpacing(18)
        self.proportions = {}
        for i, key in enumerate(parts(f)):
            text = PARTS[key]
            if key == "muzzle" and f["head"] == PERSON:
                text = "Подбородок"
            low, high = RANGES[key]
            cell = QWidget()
            cell.setLayout(slider(text, f[key], low, high, "%", lambda v, k=key: shop.change({k: v})))
            self.proportions[key] = cell
            grid.addWidget(cell, i // 2, i % 2)
        rows.append(grid)
        rows.append(MouthPanel(shop, short=True))
        whole = card(*rows)
        whole.layout().setSpacing(8)
        return whole

    def figureMenu(self, button, names, choose):
        menu = QMenu(self)
        for name in names:
            menu.addAction(name, lambda n=name: choose(n))
        menu.exec(button.mapToGlobal(button.rect().bottomLeft()))

    def characterMenu(self, button):
        menu = QMenu(self)
        for name, look in self.characters.items():
            menu.addAction(name, lambda n=look: self.workshop.recall(n))
        if self.characters:
            menu.addSeparator()
            gone = menu.addMenu("Удалить")
            for name in self.characters:
                gone.addAction(name, lambda n=name: self.forgetCharacter(n))
        menu.addAction("Сохранить персонажа…", self.askCharacter)
        menu.addAction("Вернуть обычный вид", self.workshop.plain)
        menu.exec(button.mapToGlobal(button.rect().bottomLeft()))

    def askCharacter(self):
        name, ok = QInputDialog.getText(self, "Персонаж", "Имя персонажа")
        name = name.strip()[:40]
        if not ok or not name:
            return
        if name in self.characters:
            answer = QMessageBox.question(self, "Персонаж", f"Заменить персонажа «{name}»?")
            if answer != QMessageBox.Yes:
                return
        self.saveCharacter(name)

    def saveCharacter(self, name):
        self.characters[name] = editing.character(self.figure)
        self.changed()

    def forgetCharacter(self, name):
        answer = QMessageBox.question(self, "Персонаж", f"Удалить персонажа «{name}»?")
        if answer == QMessageBox.Yes:
            del self.characters[name]
            self.changed()

    def setView(self, name):
        yaw, pitch = VIEWS[name]
        self.workshop.change({"yaw": yaw, "pitch": pitch, "roll": 0})

    def showPart(self):
        """Show the panel of the selected part in place of the whole character."""
        if self.partPanel:
            chosen = self.workshop.part is not None
            # Hide first: both together would make the window taller.
            old, new = self.characterBox, self.partPanel
            if not chosen:
                old, new = new, old
            old.hide()
            new.show()

    def figureChanged(self):
        """React to any change of the model, made on the page or over the canvas."""
        f = self.figure
        if self.builtModel != model_key(f):
            self.build()  # Another model has other controls.
        elif self.partPanel:
            for key, cell in self.proportions.items():  # After undo.
                bar = cell.layout().itemAt(1).widget()
                bar.setValue(f[key])
        self.figureCheck.blockSignals(True)
        self.figureCheck.setChecked(f["on"])
        self.figureCheck.blockSignals(False)
        self.goneButton.setEnabled(f["on"])
        text, bar = self.tilt.itemAt(0).layout(), self.tilt.itemAt(1).widget()
        bar.blockSignals(True)
        bar.setValue(round(f["roll"]))
        bar.blockSignals(False)
        text.itemAt(text.count() - 1).widget().setText(f"{round(f['roll'])}°")
        if self.detailButton:
            self.detailButton.setChecked(f["detail"])
        self.undoButton.setEnabled(bool(self.workshop.history))
        self.figures.apply(f, self.qscreen(), bool(self.figureEditor))
        self.follow()
        self.changed()

    def follow(self):
        """Watch the Krita canvas only while something has to follow it."""
        self.follower.setScreen(self.localMatrix())
        model = self.figure["follow"] and (self.figure["on"] or self.figureEditor is not None)
        # An old plugin stops Krita for 50 ms at every question about the canvas.
        self.follower.run(self.pluginReady and (model or self.guide["follow"] and self.guide["on"]))

    def canvasMoved(self):
        if self.figures.active:
            self.figures.follow()
        if self.guides.isVisible():
            self.guides.apply(self.guide, self.qscreen())

    def syncCanvas(self):
        state = krita.status()
        if not state:
            text = "Krita не найдена, модель стоит на месте."
        elif not krita.current(state):
            text = "В Krita работает старое расширение. Чтобы не тормозить рисование, модель стоит на месте."
        else:
            text = "Krita подключена, холст виден."
        self.canvasState.setText(text)
        self.canvasState.setVisible(self.figure["follow"])
        self.updateButton.setVisible(bool(state) and not krita.current(state) and krita.INSTALLER.exists())
        if state and not self.testing and self.pluginReady != krita.current(state):
            self.pluginReady = krita.current(state)
            self.follow()

    def updateKrita(self):
        answer = QMessageBox.question(
            self,
            "Обновить Krita",
            "Krita закроется, получит новое расширение и откроется снова.\n"
            "Если рисунок не сохранён, она сначала спросит об этом. Продолжить?",
        )
        if answer == QMessageBox.Yes:
            self.kritaRestart.start()

    def setFollow(self, on):
        if not on:
            self.settleFigure()
        self.follower.anchor()
        self.workshop.change({"follow": on})
        self.syncCanvas()

    def settleFigure(self):
        """Turn the shift of the canvas into the model's own place, size and tilt."""
        shift = self.follower.shift()
        if not self.figure["follow"] or shift.isIdentity():
            return
        f = self.figure
        full = self.qscreen().geometry()
        w, h = full.width(), full.height()
        center, size, roll, mirrored = settle(shift, f["x"] * w, f["y"] * h, f["size"], f["roll"])
        # A model that has left the screen comes back to its edge.
        x, y = max(0.0, min(1.0, center.x() / w)), max(0.0, min(1.0, center.y() / h))
        low, high = RANGES["size"]
        center.setX(x * w)
        center.setY(y * h)
        self.follower.anchor(mirror(center) if mirrored else None)
        self.workshop.moved({"x": x, "y": y, "size": max(low, min(high, size)), "roll": wrap(roll)})

    def toggleFigure(self):
        self.figureCheck.setChecked(not self.figure["on"])
        self.journal.write("Модель " + ("показана" if self.figure["on"] else "скрыта"))

    def matchFigure(self):
        """Lay the head over a drawing by marks on it."""
        if not self.figureEditor:
            self.editFigure()
        self.figureEditor.mark()

    def editFigure(self):
        """Open the editor over the canvas, or close it if it is open."""
        if self.figureEditor:
            self.figureEditor.close()
            return

        def closed():
            self.figureEditor = None
            self.figureChanged()

        self.follow()
        self.settleFigure()
        self.figureEditor = FigureEditor(
            self, self.workshop, self.qscreen(), self.follower, self.poseNames, closed
        )
        self.figureCheck.setChecked(True)
        self.figureChanged()
        self.journal.write(f"Настройка модели: {KINDS[self.figure['kind']]}")
