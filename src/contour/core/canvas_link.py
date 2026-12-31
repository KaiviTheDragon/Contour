"""Place of the Krita canvas, shared between the plugin and Contour in memory.

Contour asks, the plugin answers only while it is asked. Coordinates are physical
screen pixels. Nothing is written to disk.
"""

import mmap
import struct
import time
from typing import NamedTuple

NAME = "Local\\ContourCanvas"
ASK = struct.Struct("<d")
COUNT = struct.Struct("<Q")
# Time, document, image to screen matrix, image size, visible rectangle.
DATA = struct.Struct("<dQ6d2d4d")
START = 16


class View(NamedTuple):
    time: float
    document: int
    matrix: tuple  # m11, m12, m21, m22, dx, dy as in QTransform.
    size: tuple
    rect: tuple  # Left, top, width and height of the canvas widget.

    @property
    def fresh(self):
        return abs(time.time() - self.time) < 1


class CanvasLink:
    def __init__(self, name=NAME):
        self.memory = mmap.mmap(-1, START + DATA.size, tagname=name)

    def ask(self):
        ASK.pack_into(self.memory, 0, time.time())

    def asked(self):
        return abs(time.time() - ASK.unpack_from(self.memory, 0)[0]) < 1.5

    def send(self, document, matrix, size, rect):
        # An odd counter means that the data is being written.
        count = COUNT.unpack_from(self.memory, 8)[0] | 1
        COUNT.pack_into(self.memory, 8, count)
        DATA.pack_into(self.memory, START, time.time(), document, *matrix, *size, *rect)
        COUNT.pack_into(self.memory, 8, count + 1)

    def read(self):
        """Return the last View, or None if there was none or it is being written."""
        for _ in range(3):
            count = COUNT.unpack_from(self.memory, 8)[0]
            values = DATA.unpack_from(self.memory, START)
            if count == COUNT.unpack_from(self.memory, 8)[0] and count and count % 2 == 0:
                return View(values[0], values[1], values[2:8], values[8:10], values[10:])
        return None
