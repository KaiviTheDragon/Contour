"""Scenes of the Discord status and the exchange with a fake Discord pipe."""

import json
import os
import struct
import sys
import threading
import time
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))

import win32file
import win32pipe

from contour.core.presence import (
    ART,
    AWAY,
    DRAWING,
    FAST,
    HIDE,
    HOLD,
    NAMES,
    SCENES,
    VERSION,
    Presence,
    distance,
    duration,
    load_day,
    strokes,
)
from contour.system import discord
from contour.system.shortcuts import EDITORS


class Scenes(unittest.TestCase):
    def setUp(self):
        self.p = Presence()

    def update(self, now, front="krita.exe", **more):
        return self.p.update(now, 1000 + now, front, **more)

    def test_words(self):
        self.assertEqual([strokes(n) for n in (1, 3, 11, 1248)], ["1 штрих", "3 штриха", "11 штрихов", "1 248 штрихов"])
        self.assertEqual([distance(n) for n in (250, 34200, 1_500_000)], ["25 см", "34,2 м", "1,50 км"])
        self.assertEqual(set(NAMES), EDITORS)

    def test_drawing_then_thinking(self):
        self.update(0)
        for x in (0, 100, 200):
            self.p.pen(1, True, x, 0)
        self.p.pen(1, False, 0, 0)
        self.p.pen(1, True, 900, 0)  # The jump between strokes is not drawn.
        self.assertEqual((self.p.count, self.p.length), (2, 200))
        self.assertEqual(self.update(2)["details"], "Рисует в Krita")
        self.assertEqual(self.update(2 + DRAWING)["details"], "Обдумывает рисунок в Krita")

    def test_facts_take_turns(self):
        seen = set()
        for now in range(0, 400, 5):
            self.p.pen(now, True, now * 10, 0, 0.5)
            self.p.pen(now, False, 0, 0)
            seen.add(self.update(now, model="голова · волк", guide="трети")["assets"]["large_image"])
        self.assertEqual(seen, {f"{ART}{n}.png{VERSION}" for n in ("draw", "model", "guides", "curve")})

    def test_counters(self):
        self.update(0)
        for i in range(FAST):  # A stroke of 10 cm every second.
            self.p.pen(i, True, 0, 0, 0.5)
            self.p.pen(i + 0.5, True, 100, 0, 0.5)
            self.p.pen(i + 0.6, False, 0, 0)
        self.p.undo()
        self.assertEqual((self.p.count, self.p.length, self.p.longest), (FAST, FAST * 100, 100))
        self.assertAlmostEqual(self.p.seconds, FAST - 0.5)
        self.assertAlmostEqual(self.p.touching, FAST * 0.5)
        self.assertEqual(self.update(FAST)["details"], "Увлечённо рисует в Krita")
        self.p.length = 31_000
        lines = [text for _, text in self.p.facts(FAST, "", "")]
        for text in ("Темп: 40 штрихов в минуту", "Путь пера длиннее синего кита", "Средний нажим 50%", "1 отмена за сеанс"):
            self.assertIn(text, lines)
        self.assertEqual(self.p.pace(FAST + 200), 0)

    def test_days(self):
        day = 86400
        p = Presence()
        for n in (10, 11, 13):
            p.update(n * day, n * day + day / 2, "krita.exe")
            p.pen(n * day, True, 0, 0)
            p.pen(n * day + 1, False, 0, 0)
            self.assertEqual((p.day["strokes"], p.day["streak"]), (1, 2 if n == 11 else 1))
        p.pen(13 * day + 2, True, 0, 0)
        again = Presence(json.loads(json.dumps(p.day)))
        again.update(0, 13 * day + day / 2, "krita.exe")
        self.assertEqual(again.day["strokes"], 2)
        self.assertEqual(again.totals(""), ["За сегодня 2 штриха"])
        self.assertEqual(duration(4830), "1 ч 20 мин")
        for bad in (None, [], {"date": 5}, {"date": "x", "seconds": "a"}, {"date": "x", "seconds": float("nan")}):
            self.assertEqual(load_day(bad)["date"], "")

    def test_break_and_hiding(self):
        self.assertIsNone(self.update(0, None))
        self.assertEqual(self.update(5)["timestamps"]["start"], 1005)
        self.assertIn("Krita", self.update(5 + HOLD - 1, None)["details"])
        self.p.pen(6, True, 0, 0)  # Drawn in another program.
        self.assertEqual(self.p.count, 0)
        self.assertEqual(self.update(5 + HOLD, None)["details"], "Перерыв")
        self.assertIsNone(self.update(5 + HIDE, None))
        self.assertEqual(self.update(5 + HIDE + 1)["timestamps"]["start"], 1006 + HIDE)

    def test_away_in_open_editor(self):
        self.update(0)
        self.assertEqual(self.update(HOLD, idle=AWAY)["details"], "Перерыв")

    def test_pictures_and_limits(self):
        for scene in [*NAMES, *SCENES]:
            activity = Presence().update(0, 0, scene, model="фигура · фурри-дракон", guide="перспектива: 2 точки")
            for text in (activity["details"], activity["state"]):
                self.assertTrue(2 <= len(text) <= 128)
            for key in ("large_image", "small_image"):
                name = activity["assets"][key].removeprefix(ART).removesuffix(VERSION)
                self.assertTrue((ROOT / "docs" / "discord" / name).is_file(), name)


class Pipe(unittest.TestCase):
    def test_exchange(self):
        name = rf"\\.\pipe\contour-test-{os.getpid()}"
        server = win32pipe.CreateNamedPipe(name, win32pipe.PIPE_ACCESS_DUPLEX, 0, 1, 65536, 65536, 0, None)
        got = []

        def read():
            op, size = struct.unpack("<II", win32file.ReadFile(server, 8)[1])
            got.append((op, json.loads(win32file.ReadFile(server, size)[1])))
            return got[-1][1]

        def serve():
            win32pipe.ConnectNamedPipe(server, None)
            read()
            win32file.WriteFile(server, discord.pack(discord.FRAME, {"evt": "READY"}))
            for _ in range(2):
                nonce = read()["nonce"]
                win32file.WriteFile(server, discord.pack(discord.PING, {}))
                win32file.WriteFile(server, discord.pack(discord.FRAME, {"nonce": nonce, "evt": None}))
                read()  # The answer to the ping.

        thread = threading.Thread(target=serve, daemon=True)
        thread.start()
        link = discord.Link([name], gap=0.05, retry=0.05)
        link.show({"details": "Рисует"})
        link.start()
        end = time.monotonic() + 5
        while len(got) < 3 and time.monotonic() < end:
            time.sleep(0.01)
        self.assertEqual(link.state, discord.READY)
        link.show(None)
        thread.join(5)
        self.assertFalse(thread.is_alive())
        link.stop()
        link.join(5)
        self.assertFalse(link.is_alive())
        self.assertEqual(got[0], (discord.HANDSHAKE, {"v": 1, "client_id": discord.APP}))
        self.assertEqual(got[1][1]["args"]["activity"], {"details": "Рисует"})
        self.assertEqual(got[2][0], discord.PONG)
        self.assertNotIn("activity", got[3][1]["args"])

    def test_no_discord(self):
        link = discord.Link([r"\\.\pipe\contour-missing"], retry=0.05)
        link.start()
        time.sleep(0.2)
        self.assertEqual(link.state, discord.SEARCH)
        link.stop()
        link.join(5)
        self.assertFalse(link.is_alive())


if __name__ == "__main__":
    unittest.main()
