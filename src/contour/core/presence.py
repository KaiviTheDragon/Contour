"""What the Discord status says: scenes, session counters and changing facts.

Only the name of a known editor gets here. Window titles, file names and other
programs never do.
"""

import math
from collections import deque
from datetime import date, timedelta

ART = "https://raw.githubusercontent.com/KaiviTheDragon/Contour/main/docs/discord/"
VERSION = "?v=2"  # Discord remembers missing pictures: raise this after changing them.
SITE = "https://github.com/KaiviTheDragon/Contour"
NAMES = {
    "krita.exe": "Krita",
    "photoshop.exe": "Photoshop",
    "clipstudiopaint.exe": "Clip Studio Paint",
    "sai.exe": "PaintTool SAI",
    "sai2.exe": "PaintTool SAI 2",
    "paintdotnet.exe": "Paint.NET",
    "gimp-3.0.exe": "GIMP",
    "gimp-2.10.exe": "GIMP",
    "firealpaca.exe": "FireAlpaca",
    "medibangpaintpro.exe": "MediBang Paint",
}
WATCHING = 3  # Discord has no word for drawing, and "playing" is wrong.
CANVAS = "canvas"
# Scenes inside Contour: picture, first line, second line.
SCENES = {
    CANVAS: ("draw", "Пробует перо на холсте", "Проверка нажима и линии"),
    "pen": ("curve", "Настраивает отклик пера", "Подбирает кривую нажима"),
    "calibration": ("target", "Калибрует перо", "Точно в центр мишени"),
    "pose": ("model", "Ставит позу модели", "Поворот, пропорции, детали"),
    "assist": ("guides", "Выбирает помощников", "Сетки, перспектива и модели"),
    "setup": ("curve", "Настраивает планшет", "Всё под свою руку"),
}
TURN = 15  # Seconds for one fact.
DRAWING = 25  # A pause between strokes that still counts as drawing.
AWAY = 600  # No input at all: the person has left.
HOLD = 120  # A look at a reference or a chat does not end the scene.
HIDE = 1800
FAST = 40  # Strokes in a minute.
LANDMARKS = [  # Metres.
    (5.5, "длиннее жирафа"),
    (30, "длиннее синего кита"),
    (93, "выше статуи Свободы"),
    (330, "выше Эйфелевой башни"),
    (828, "выше Бурдж-Халифы"),
    (8849, "выше Эвереста"),
]


def load_day(values):
    """Take the counters of the last drawing day from the file if they are valid."""
    result = dict(date="", seconds=0.0, strokes=0, streak=0)
    if not isinstance(values, dict) or not isinstance(values.get("date"), str):
        return result
    for key in ("seconds", "strokes", "streak"):
        value = values.get(key)
        if type(value) not in (int, float) or not 0 <= value < 1e9:
            return result
        result[key] = float(value) if key == "seconds" else int(value)
    return dict(result, date=values["date"])


def plural(n, one, few, many):
    if n % 10 == 1 and n % 100 != 11:
        return one
    return few if 2 <= n % 10 <= 4 and not 12 <= n % 100 <= 14 else many


def strokes(n):
    return f"{n:,}".replace(",", " ") + " " + plural(n, "штрих", "штриха", "штрихов")


def distance(mm):
    if mm < 1000:
        return f"{mm / 10:.0f} см"
    if mm < 1_000_000:
        return f"{mm / 1000:.1f} м".replace(".", ",")
    return f"{mm / 1_000_000:.2f} км".replace(".", ",")


def duration(seconds):
    minutes = int(seconds // 60)
    if minutes < 60:
        return f"{minutes} мин"
    return f"{minutes // 60} ч {minutes % 60} мин"


class Presence:
    def __init__(self, day=None):
        self.scene = None  # An editor's .exe or a key of SCENES.
        self.front = None  # What is in front now, while scene outlives a short switch.
        self.work = None  # When the scene was last really in front.
        self.point = None
        self.today = None
        self.day = load_day(day)
        self.reset()

    def reset(self):
        self.begin = None
        self.count = self.undone = 0
        self.length = self.stroke = self.longest = 0.0  # Millimetres.
        self.seconds = 0.0  # Drawing, with short pauses between strokes.
        self.touching = 0.0  # Only while the pen is on the canvas.
        self.force = None
        self.recent = deque()  # Starts of the strokes of the last minute.
        self.contact = -math.inf

    def turn_day(self):
        """Begin a new day with its first stroke and count the days in a row."""
        if self.today and self.day["date"] != self.today.isoformat():
            yesterday = (self.today - timedelta(days=1)).isoformat()
            streak = self.day["streak"] + 1 if self.day["date"] == yesterday else 1
            self.day = dict(date=self.today.isoformat(), seconds=0.0, strokes=0, streak=streak)

    def pen(self, now, down, x, y, force=0.0):
        """Follow the tip of the pen, in millimetres, with a pressure from 0 to 1."""
        if not down or self.front not in NAMES and self.front != CANVAS:
            self.point = None
            return
        self.turn_day()
        gap = now - self.contact
        if gap < DRAWING:
            self.seconds += gap
            self.day["seconds"] += gap
        if self.point is None:
            self.count += 1
            self.day["strokes"] += 1
            self.stroke = 0.0
            self.recent.append(now)
        else:
            step = math.dist(self.point, (x, y))
            self.length += step
            self.stroke += step
            self.longest = max(self.longest, self.stroke)
            self.touching += gap
        self.force = force if self.force is None else self.force + (force - self.force) * 0.003
        self.point = (x, y)
        self.contact = now

    def undo(self):
        if self.front in NAMES:
            self.undone += 1

    def pace(self, now):
        """Return the number of strokes in the last minute."""
        while self.recent and now - self.recent[0] > 60:
            self.recent.popleft()
        return len(self.recent)

    def facts(self, now, model, guide):
        """Return pairs of a picture and a line that take turns."""
        result = []
        pace = self.pace(now)
        if self.count:
            result.append(("draw", f"{strokes(self.count)} за сеанс"))
        if model:
            result.append(("model", f"На холсте модель: {model}"))
        if self.length >= 100:
            result.append(("draw", f"Перо прошло {distance(self.length)}"))
        if pace >= 5:
            result.append(("draw", f"Темп: {strokes(pace)} в минуту"))
        if guide:
            result.append(("guides", f"Помогает разметка: {guide}"))
        passed = [text for size, text in LANDMARKS if self.length >= size * 1000]
        if passed:
            result.append(("draw", f"Путь пера {passed[-1]}"))
        if self.count >= 5 and self.force:
            result.append(("curve", f"Средний нажим {self.force:.0%}"))
        if self.longest >= 100:
            result.append(("draw", f"Самый длинный штрих: {distance(self.longest)}"))
        if self.touching >= 60:
            result.append(("draw", f"Перо на холсте: {duration(self.touching)}"))
        if self.undone:
            word = plural(self.undone, "отмена", "отмены", "отмен")
            result.append(("think", f"{self.undone} {word} за сеанс"))
        return result or [("draw", "Первый штрих впереди")]

    def totals(self, tablet):
        """Return lines about the time spent, shown under the facts."""
        result = []
        if self.seconds >= 60:
            result.append(f"Рисует уже {duration(self.seconds)}")
        if self.today and self.day["date"] == self.today.isoformat():
            # At the start of the first session today both would say the same.
            if self.day["seconds"] >= self.seconds + 60:
                result.append(f"За сегодня {duration(self.day['seconds'])}")
            if self.day["strokes"] > self.count:
                result.append(f"За сегодня {strokes(self.day['strokes'])}")
            if self.day["streak"] > 1:
                n = self.day["streak"]
                result.append(f"Рисует {n} {plural(n, 'день', 'дня', 'дней')} подряд")
        return result or [f"Планшет {tablet}" if tablet else "Contour"]

    def update(self, now, stamp, front, idle=0, model="", guide="", tablet=""):
        """Return the activity for Discord, or None to show nothing.

        now is a monotonic time and stamp the Unix time of the same moment.
        front is the editor or scene in front, None for any other program.
        """
        self.today = date.fromtimestamp(stamp)
        self.front = front
        if front and min(idle, now - self.contact) < AWAY:
            self.scene, self.work = front, now
        rest = self.work is None or now - self.work >= HOLD
        if self.work is None or now - self.work >= HIDE:
            self.scene = self.work = self.point = None
            self.reset()
            return None
        if self.begin is None:
            self.begin = int(stamp)
        turn = int(now // TURN)
        if rest:
            self.scene = None
            picture, details = "rest", "Перерыв"
            lines = [text for _, text in self.facts(now, "", "")] if self.count else ["Перо отдыхает"]
            state = lines[turn % len(lines)]
        elif self.scene in NAMES:
            facts = self.facts(now, model, guide)
            picture, state = facts[turn % len(facts)]
            drawing = now - self.contact < DRAWING
            verb = "Обдумывает рисунок"
            if drawing:
                verb = "Увлечённо рисует" if self.pace(now) >= FAST else "Рисует"
            details = f"{verb} в {NAMES[self.scene]}"
            if not drawing and picture == "draw":
                picture = "think"
        else:
            picture, details, state = SCENES[self.scene]
        totals = self.totals(tablet)
        return {
            "details": details,
            "state": state,
            "type": WATCHING,
            "status_display_type": 0,  # The word before it needs a name, not a sentence.
            "timestamps": {"start": self.begin},
            "assets": {
                "large_image": f"{ART}{picture}.png{VERSION}",
                "large_text": totals[turn % len(totals)],
                "small_image": f"{ART}logo.png{VERSION}",
                "small_text": f"Contour · планшет {tablet}" if tablet else "Contour",
            },
            "buttons": [{"label": "Contour на GitHub", "url": SITE}],
        }
