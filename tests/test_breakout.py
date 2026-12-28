"""Checks Breakout's rules in every frame of whole games."""
import random
import unittest

from console import protocol as p
from tests.game_case import GameCase

TITLE, SERVE, PLAYING, OVER = range(4)
NAMES = ("mode", "bat", "x", "y", "dx", "dy", "speed", "score", "lives", "level", "left")
ROWS = [p.RED, p.ORANGE, p.YELLOW, p.LIME, p.BLUE, p.PINK]


class BreakoutTest(GameCase):
    NAME = "breakout"

    def read(self):
        s = self.state()
        return dict(zip(NAMES, s), bricks=s[11:])

    def begin(self, seed):
        self.start(seed)
        self.tap(p.KEY_ENTER)
        self.now = self.read()
        self.assertEqual([self.now[k] for k in ("mode", "score", "lives", "level", "left")], [SERVE, 0, 3, 1, 60])

    def step(self, keys=0):
        old = self.now
        self.frame(keys)
        new = self.now = self.read()
        self.assertTrue(0 <= new["bat"] <= 136 and abs(new["bat"] - old["bat"]) <= 4)
        self.assertTrue(0 <= new["x"] <= 156 * 64 and 8 * 64 <= new["y"] < 116 * 64 + 64)
        self.assertEqual(sum(new["bricks"]), new["left"])
        self.assertLess(abs(new["dx"] ** 2 + new["dy"] ** 2 - 64 ** 2), 100)
        if new["level"] == old["level"]:
            gone = [i for i in range(60) if old["bricks"][i] and not new["bricks"][i]]
            self.assertFalse([i for i in range(60) if new["bricks"][i] and not old["bricks"][i]])
            self.assertEqual(new["score"] - old["score"], sum(10 * (6 - i // 10) for i in gone))
            for i in gone:
                left, top = i % 10 * 16, 24 + i // 10 * 8
                reach = old["speed"] / 64 + 2
                self.assertTrue(left - 4 - reach <= old["x"] / 64 <= left + 16 + reach and top - 4 - reach <= old["y"] / 64 <= top + 8 + reach)
        else:
            self.assertEqual((new["level"], new["left"], new["mode"]), (old["level"] + 1, 60, SERVE))
        if new["lives"] < old["lives"]:
            self.assertGreater(old["y"], 100 * 64)

    def check_picture(self):
        s = self.now
        ball = {(s["x"] // 64 + i, s["y"] // 64 + j) for i in range(4) for j in range(4)}
        for y in range(8, 120):
            for x in range(160):
                row, column = (y - 24) // 8, x // 16
                want = p.BLACK
                if 0 <= row < 6 and s["bricks"][row * 10 + column] and x % 16 < 15 and (y - 24) % 8 < 7:
                    want = ROWS[row]
                if 112 <= y < 116 and s["bat"] <= x < s["bat"] + 24:
                    want = p.SILVER
                if (x, y) in ball:
                    want = p.WHITE
                if self.pixel(x, y) != want:
                    self.fail(f"pixel {x},{y} is {self.pixel(x, y)}, not {want}: {s}")

    def follow(self, chooser, aim):
        s = self.now
        if s["mode"] == SERVE:
            return p.KEY_SPACE if not self.held & p.KEY_SPACE else 0
        target = s["x"] // 64 + 2 - 12 + aim
        return p.KEY_LEFT if s["bat"] > target + 2 else p.KEY_RIGHT if s["bat"] < target - 2 else 0

    def test_playing_well_clears_walls(self):
        chooser, speeds, levels = random.Random(8), set(), []
        for game in range(6):
            self.begin(chooser.randrange(1, 2**32))
            aim = 0
            for i in range(30000):
                if i % 40 == 0:
                    aim = chooser.randint(-9, 9)
                self.step(self.follow(chooser, aim))
                speeds.add(self.now["speed"])
                if i % 200 == 0 and self.now["mode"] == PLAYING:
                    self.check_picture()
                if self.now["mode"] == OVER or self.now["level"] == 4:
                    break
            levels.append(self.now["level"])
        self.assertGreaterEqual(max(levels), 3)
        self.assertEqual((min(speeds), max(speeds) <= 288), (128, True))

    def test_not_playing_loses_three_balls(self):
        self.begin(5)
        lives = []
        for _ in range(5000):
            self.step(p.KEY_LEFT | (p.KEY_SPACE if self.now["mode"] == SERVE and not self.held & p.KEY_SPACE else 0))
            if not lives or lives[-1] != self.now["lives"]:
                lives.append(self.now["lives"])
            if self.now["mode"] == OVER:
                break
        self.assertEqual((lives[-1], self.now["mode"]), (0, OVER))
        self.frame(0)
        self.tap(p.KEY_ENTER)
        self.assertEqual((self.read()["mode"], self.read()["lives"], self.read()["score"]), (SERVE, 3, 0))

    def test_random_keys(self):
        chooser = random.Random(9)
        for _ in range(20):
            self.begin(chooser.randrange(1, 2**32))
            keys = 0
            for i in range(2000):
                if chooser.random() < 0.15:
                    keys = chooser.randrange(64)
                self.step(keys)
                if self.now["mode"] == OVER:
                    break
                if i % 100 == 0 and self.now["mode"] != OVER:
                    self.check_picture()


if __name__ == "__main__":
    unittest.main()
