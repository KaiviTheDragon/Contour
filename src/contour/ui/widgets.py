"""Small builders for the shared look of all pages."""

from PySide6.QtCore import QPoint, QSize, Qt
from PySide6.QtGui import QColor, QFont, QIcon, QPainter, QPen, QPixmap
from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QFrame,
    QHBoxLayout,
    QLabel,
    QLayout,
    QPushButton,
    QScrollArea,
    QSlider,
    QVBoxLayout,
    QWidget,
)

from contour.ui.style import ACC, INK, SUB


def box(horizontal=False, gap=12, margin=0):
    b = QHBoxLayout() if horizontal else QVBoxLayout()
    b.setContentsMargins(*([margin] * 4))
    b.setSpacing(gap)
    return b


def add(b, *items):
    for i in items:
        if isinstance(i, int):
            b.addStretch(i)
        elif isinstance(i, QLayout):
            b.addLayout(i)
        else:
            b.addWidget(i)
    return b


def row(*items):
    return add(box(True), *items)


def label(t, size=14, color=INK, weight=400, wrap=False):
    q = QLabel(t)
    q.setStyleSheet(f"color:{color};font-size:{size}px;font-weight:{weight};background:transparent")
    q.setWordWrap(wrap)
    return q


def note(t):
    return label(t, 13, SUB, 400, True)


def btn(t, fn, primary=False):
    b = QPushButton(t)
    b.clicked.connect(lambda: fn())
    b.setCursor(Qt.PointingHandCursor)
    if primary:
        b.setObjectName("primary")
    return b


def tool(code, hint, fn):
    """Square button with an icon. The hint says what it does."""
    b = btn("", fn)
    b.setObjectName("tool")
    b.setIcon(icon(code, INK))
    b.setIconSize(QSize(18, 18))
    b.setToolTip(hint)
    b.setAccessibleName(hint)
    return b


def scroll(layout):
    """Put a column into an area that scrolls, so that it never makes the window taller."""
    inside = QWidget()
    inside.setObjectName("plain")
    layout.setContentsMargins(0, 0, 8, 0)
    inside.setLayout(layout)
    area = QScrollArea()
    area.setWidgetResizable(True)
    area.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
    area.setWidget(inside)
    return area


def card(*items):
    f = QFrame()
    f.setObjectName("card")
    f.setLayout(add(box(False, 12, 20), *items))
    return f


def head(t):
    return label(t, 17, INK, 600)


class Bar(QSlider):
    """Slider that leaves the wheel to the page: scrolling must not change settings."""

    def __init__(self):
        super().__init__(Qt.Horizontal)
        self.setFocusPolicy(Qt.StrongFocus)

    def wheelEvent(self, event):
        event.ignore()


class Dropdown(QComboBox):
    def wheelEvent(self, event):
        event.ignore()

    def paintEvent(self, event):
        super().paintEvent(event)
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        p.setPen(QPen(QColor(SUB), 1.6))
        p.translate(self.width() - 17, self.height() // 2)
        p.drawPolyline([QPoint(-4, -2), QPoint(0, 2), QPoint(4, -2)])


def combo(values, index, fn):
    b = Dropdown()
    b.addItems(values)
    b.setCurrentIndex(index)
    b.currentIndexChanged.connect(fn)
    return b


def slider(title, start, low, high, suffix, fn):
    value = label(f"{start}{suffix}", 13, ACC, 600)
    b = Bar()
    b.setRange(low, high)
    b.setValue(start)

    def update(v):
        value.setText(f"{v}{suffix}")
        fn(v)

    b.valueChanged.connect(update)
    return add(box(False, 3), row(label(title), 1, value), b)


def check(t, on, fn):
    b = QCheckBox(t)
    b.setChecked(on)
    b.toggled.connect(fn)
    return b


def icon(code, color=INK, size=22):
    pix = QPixmap(40, 40)
    pix.fill(Qt.transparent)
    p = QPainter(pix)
    f = QFont("Segoe MDL2 Assets")
    f.setPixelSize(int(size * 1.55))
    p.setFont(f)
    p.setPen(QColor(color))
    p.drawText(pix.rect(), Qt.AlignCenter, chr(code))
    p.end()
    return QIcon(pix)
