"""What the Discord status says: scenes, session counters and changing facts.

Only the name of a known editor gets here. Window titles, file names and other
programs never do.
"""

import math

ART = "https://raw.githubusercontent.com/KaiviTheDragon/Contour/main/docs/discord/"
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
TURN = 20  # Seconds for one fact.
DRAWING = 25  # A pause between strokes that still counts as drawing.
AWAY = 600  # No input at all: the person has left.
HOLD = 120  # A look at a reference or a chat does not end the scene.
HIDE = 1800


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


class Presence:
    def __init__(self):
        self.scene = None  # An editor's .exe or a key of SCENES.
        self.front = None  # What is in front now, while scene outlives a short switch.
        self.work = None  # When the scene was last really in front.
        self.point = None
        self.reset()

    def reset(self):
        self.begin = None
        self.count = 0
        self.length = 0.0
        self.contact = -math.inf

    def pen(self, now, down, x, y):
        """Follow the tip of the pen, in millimetres."""
        if not down or self.front not in NAMES and self.front != CANVAS:
            self.point = None
            return
        if self.point is None:
            self.count += 1
        else:
            self.length += math.dist(self.point, (x, y))
        self.point = (x, y)
        self.contact = now

    def facts(self, model, guide):
        """Return pairs of a picture and a line that take turns."""
        result = []
        if self.count:
            result.append(("draw", f"{strokes(self.count)} за сеанс"))
        if self.length >= 100:
            result.append(("draw", f"Перо прошло {distance(self.length)}"))
        if model:
            result.append(("model", f"На холсте модель: {model}"))
        if guide:
            result.append(("guides", f"Помогает разметка: {guide}"))
        return result or [("draw", "Первый штрих впереди")]

    def update(self, now, stamp, front, idle=0, model="", guide="", tablet=""):
        """Return the activity for Discord, or None to show nothing.

        now is a monotonic time and stamp the Unix time of the same moment.
        front is the editor or scene in front, None for any other program.
        """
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
            state = f"Уже {strokes(self.count)} за сеанс" if self.count else "Перо отдыхает"
        elif self.scene in NAMES:
            facts = self.facts(model, guide)
            picture, state = facts[turn % len(facts)]
            drawing = now - self.contact < DRAWING
            details = f"{'Рисует' if drawing else 'Обдумывает рисунок'} в {NAMES[self.scene]}"
            if not drawing and picture == "draw":
                picture = "think"
        else:
            picture, details, state = SCENES[self.scene]
        return {
            "details": details,
            "state": state,
            "type": WATCHING,
            "status_display_type": 0,  # The word before it needs a name, not a sentence.
            "timestamps": {"start": self.begin},
            "assets": {
                "large_image": f"{ART}{picture}.png",
                "large_text": f"Планшет {tablet}" if tablet else "Contour",
                "small_image": f"{ART}logo.png",
                "small_text": "Contour: перо под вашу руку",
            },
            "buttons": [{"label": "Contour на GitHub", "url": SITE}],
        }
