"""Profiles page, import and export."""

import copy
import json
from pathlib import Path

from PySide6.QtWidgets import QFileDialog, QInputDialog, QMessageBox

from contour.config import ACTIONS, DEFAULT, read
from contour.core.assist import DEFAULTS as ASSIST
from contour.core.assist import options
from contour.core.pen_response import LIMITS
from contour.ui.widgets import add, box, btn, card, check, head, note, row


class ProfilesPage:
    def profilesPage(self):
        return add(
            box(),
            card(
                head(self.name),
                note(
                    "Профиль хранит сочетания клавиш и отклик пера. Инструменты пробного холста остаются в Contour."
                ),
                row(
                    btn("Новый профиль", self.newProfile, True),
                    btn("Для приложения…", self.appProfile),
                    btn("Удалить", self.deleteProfile),
                    1,
                ),
            ),
            card(
                head("Автоматический выбор"),
                check(
                    "Выбирать профиль по активному приложению",
                    self.cfg.get("auto", False),
                    lambda v: self.option("auto", v),
                ),
                note(
                    "Для редактора с профилем .exe используются его сочетания клавиш. Для остальных редакторов действует общий профиль."
                ),
            ),
            card(
                head("Перенос настроек"),
                row(btn("Экспорт JSON", self.export), btn("Импорт JSON", self.importProfile), 1),
            ),
            1,
        )

    def newProfile(self):
        name, ok = QInputDialog.getText(self, "Профиль", "Название копии текущего профиля")
        if ok:
            self.createProfile(name.strip())

    def createProfile(self, name, values=None):
        if not name or name in self.profiles:
            QMessageBox.information(self, "Профиль", "Выберите новое непустое имя.")
            return
        self.profiles[name] = copy.deepcopy(values or self.s)
        self.select(name)

    def appProfile(self):
        path, _ = QFileDialog.getOpenFileName(self, "Выберите программу", "", "Программы (*.exe)")
        if path:
            self.createProfile(Path(path).name.lower())

    def deleteProfile(self):
        if self.name == "Общий":
            QMessageBox.information(self, "Профиль", "Общий профиль используется по умолчанию.")
            return
        if QMessageBox.question(self, "Удаление", "Удалить выбранный профиль?") == QMessageBox.Yes:
            del self.profiles[self.name]
            self.select("Общий")

    def export(self):
        path, _ = QFileDialog.getSaveFileName(self, "Экспорт", "Contour-profile.json", "JSON (*.json)")
        if path:
            try:
                Path(path).write_text(json.dumps(self.s, ensure_ascii=False, indent=2), encoding="utf8")
            except OSError as err:
                QMessageBox.warning(self, "Экспорт", str(err))

    def importProfile(self):
        path, _ = QFileDialog.getOpenFileName(self, "Импорт", "", "JSON (*.json)")
        if not path:
            return
        s = read(Path(path))
        if isinstance(s, dict):
            s = {**ASSIST, **s}  # Files exported before 0.9.
        ranges = dict(LIMITS, brush=(1, 60), color=(0, 3), rotate=(0, 3), area=(30, 100))
        try:
            options(s)
        except (ValueError, AttributeError):
            s = None
        if (
            isinstance(s, dict)
            and all(type(s.get(k)) is type(v) for k, v in DEFAULT.items())
            and all(lo <= s[k] <= hi for k, (lo, hi) in ranges.items())
            and isinstance(s.get("canvasKeys", []), list)
            and len(s.get("canvasKeys", s["keys"])) == 11
            and all(isinstance(k, str) for k in s.get("canvasKeys", []))
            and len(s["keys"]) == len(s["actions"]) == 11
            and len(s["quick"]) == 4
            and all(isinstance(k, str) for k in s["keys"])
            and all(a in ACTIONS for a in s["actions"])
            and all(a in ACTIONS[:8] for a in s["quick"])
        ):
            self.createProfile(Path(path).stem, s)
        else:
            QMessageBox.warning(self, "Импорт", "Неверный формат профиля.")
