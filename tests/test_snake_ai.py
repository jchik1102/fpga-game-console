"""Compares the self-playing Snake with the training environment and the integer model."""
import ctypes
import random
import unittest

from console import protocol as p
from tests.game_case import GameCase

try:
    import numpy as np
    from host.ta.numeric import requantize
except ImportError:
    try:
        import sys
        from pathlib import Path
        import numpy as np
        sys.path.append(str(Path(__file__).resolve().parents[2] / "tensor-accelerator"))
        from host.ta.numeric import requantize
    except ImportError:
        np = None

W, H = 18, 12


def features(body, direction, food):
    age = np.zeros((H, W), int)
    for i, cell in enumerate(body):
        age[cell // W, cell % W] = i + 1
    value = np.where(age == 0, 0, np.where(age > 95, 127, 32 + age))
    padded = np.pad(value, 12, constant_values=127)
    marks = np.zeros_like(padded)
    marks[body[-1] // W + 12, body[-1] % W + 12] = 1
    marks[food // W + 12, food % W + 12] = 2
    padded, marks = np.rot90(padded, direction), np.rot90(marks, direction)
    (hy,), (hx,) = np.where(marks == 1)
    (fy,), (fx,) = np.where(marks == 2)
    ahead, right = hy - fy, fx - hx
    near = padded[hy - 6:hy + 7, hx - 6:hx + 7].ravel()
    return [*near, 7 * ahead, 7 * right, 127 * (ahead > 0), 127 * (ahead < 0), 127 * (right > 0), 127 * (right < 0), len(body) // 2]


@unittest.skipUnless(np, "needs numpy and tensor-accelerator beside this repository")
class SnakeAi(GameCase):
    NAME = "snake_ai"

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.c.snake_ai_log.restype = ctypes.c_char_p

    def test_environment_plays_like_the_game(self):
        from nn.env import Env
        rng, eaten = random.Random(7), 0
        for seed in range(1, 121):
            env = Env([seed])
            self.c.snake_start(ctypes.c_uint(seed))
            self.c.snake_update(p.KEY_ENTER, p.KEY_ENTER)
            while True:
                n = self.c.snake_state(self.out)
                mode, direction, food, score, length, *body = self.out[:n]
                self.assertEqual(list(env.look()[0][0]), features(body, direction, food))
                turn = rng.choice([0, 1, 1, 2])
                if rng.random() < 0.8:
                    x, y, fx, fy = body[-1] % W, body[-1] // W, food % W, food // W
                    good = [d for d, yes in enumerate((fy < y, fx > x, fy > y, fx < x)) if yes and d != direction ^ 2]
                    turn = (good[0] - direction + 1) & 3 if good else turn
                key = (p.KEY_UP, p.KEY_RIGHT, p.KEY_DOWN, p.KEY_LEFT)[(direction + turn - 1) & 3]
                self.c.snake_update(key, key if turn != 1 else 0)
                before = list(self.out[:n])
                for _ in range(10):
                    if list(self.out[:self.c.snake_state(self.out)]) != before:
                        break
                    self.c.snake_update(0, 0)
                over, score = env.step([turn])
                self.assertEqual((self.out[0] != 1, self.out[3]), (over[0] in (1, 3), score[0]))
                if over[0]:
                    eaten += int(score[0])
                    break
        self.assertGreater(eaten, 300)

    def test_requantize(self):
        rng = random.Random(3)
        for i in range(60000):
            shift = rng.randrange(63)
            value = rng.randrange(-2**31, 2**31) if i % 2 else rng.randrange(-3000, 3000)
            multiplier = rng.randrange(1, 2**31) if i % 3 else 1 << rng.randrange(31)
            relu = rng.random() < 0.5
            self.assertEqual(self.c.ai_requantize(value, multiplier, shift, relu), requantize(value, multiplier, shift, relu))

    def test_network_on_the_cpu(self):
        from host.ta.model import load, run_batch
        from nn.env import ROOT
        rng = np.random.default_rng(1)
        x = rng.integers(-128, 128, (400, 176), dtype=np.int8)
        want, out = run_batch(load(ROOT / "nn/model.json"), x)[0], (ctypes.c_byte * 3)()
        for row, expected in zip(x, want):
            self.c.ai_network(row.ctypes.data_as(ctypes.c_void_p), out)
            self.assertEqual(list(out), list(expected))

    def test_whole_games_replay(self):
        from nn.replay import Mismatch, replay
        self.start(99)
        lines = []
        for _ in range(200000):
            before = self.c.snake_ai_log()
            self.frame()
            line = self.c.snake_ai_log()
            if line != before:
                lines.append(line.decode())
                if sum(text.startswith("AI seed") for text in lines) == 5:
                    break
        result = replay(lines)
        self.assertEqual(result["games"], 4)
        self.assertGreater(min(result["scores"]), 0)
        broken = list(lines)
        words = broken[50].split()
        words[4] = str(int(words[4]) ^ 1)
        broken[50] = " ".join(words)
        with self.assertRaises(Mismatch):
            replay(broken)
        with self.assertRaises(Mismatch):
            replay(lines[:50] + lines[51:])


if __name__ == "__main__":
    unittest.main()
