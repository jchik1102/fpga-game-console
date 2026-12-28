"""Compares Snake with a separate Python version of its rules."""
import ctypes
import random
import shutil
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from console import protocol as p
from tests.kernel_library import library

W, H = 18, 12
TITLE, PLAYING, OVER, WON = range(4)
MOVES = [(0, -1), (1, 0), (0, 1), (-1, 0)]
KEYS = [p.KEY_UP, p.KEY_RIGHT, p.KEY_DOWN, p.KEY_LEFT]


class Model:

    def __init__(self, seed):
        self.seed, self.mode = seed, TITLE
        self.body, self.direction, self.food, self.score = [], 0, None, 0

    def random(self):
        s = self.seed
        s ^= s << 13 & 0xFFFFFFFF
        s ^= s >> 17
        s ^= s << 5 & 0xFFFFFFFF
        self.seed = s
        return s

    def place_food(self):
        free = [(x, y) for y in range(H) for x in range(W) if (x, y) not in self.body]
        self.food = free[self.random() % len(free)]

    def update(self, pressed):
        if self.mode != PLAYING:
            if pressed & (p.KEY_ENTER | p.KEY_SPACE):
                self.body, self.direction, self.turns = [(3, 6), (4, 6), (5, 6)], 1, []
                self.score, self.wait, self.since, self.mode = 0, 8, 0, PLAYING
                self.place_food()
            return
        for d in range(4):
            last = (self.turns or [self.direction])[-1]
            if pressed & KEYS[d] and len(self.turns) < 2 and d % 2 != last % 2:
                self.turns.append(d)
        self.wait -= 1
        self.since += 1
        if self.wait and not (self.turns and self.since >= 3):
            return
        self.since = 0
        if self.turns:
            self.direction = self.turns.pop(0)
        x, y = self.body[-1]
        to = x + MOVES[self.direction][0], y + MOVES[self.direction][1]
        eats = to == self.food
        inside = 0 <= to[0] < W and 0 <= to[1] < H
        if inside and not eats:
            self.body.pop(0)
        if not inside or to in self.body:
            self.mode = OVER
        else:
            self.body.append(to)
            if eats:
                self.score += 1
                if len(self.body) == W * H:
                    self.mode = WON
                else:
                    self.place_food()
        self.wait = max(8 - self.score // 4, 3)


@unittest.skipUnless(shutil.which("gcc"), "needs gcc (run in WSL)")
class SnakeTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.c = library()
        cls.fb = (ctypes.c_ubyte * (p.SCREEN_W * p.SCREEN_H // 2)).in_dll(cls.c, "framebuffer")
        cls.out = (ctypes.c_int * (5 + W * H))()

    def begin(self, seed):
        self.c.snake_start(ctypes.c_uint(seed))
        self.model = Model(seed)
        self.press(p.KEY_ENTER)
        self.assertEqual(self.model.mode, PLAYING)

    def state(self):
        n = self.c.snake_state(self.out)
        mode, direction, food, score, length, *cells = self.out[:n]
        return mode, direction, (food % W, food // W), score, [(c % W, c // W) for c in cells]

    def press(self, keys=0):
        self.c.snake_update(keys, keys)
        self.model.update(keys)
        m = self.model
        food = self.state()[2] if m.mode == WON else m.food
        self.assertEqual(self.state(), (m.mode, m.direction, food, m.score, m.body))

    def cell(self, x, y):
        at = [(16 + 8 * y + row) * 160 + 8 + 8 * x + column for row in range(8) for column in range(8)]
        return [self.fb[i // 2] >> 4 * (i & 1) & 15 for i in at]

    def check_picture(self):
        m = self.model
        for y in range(H):
            for x in range(W):
                pixels = self.cell(x, y)
                if (x, y) == m.body[-1]:
                    self.assertEqual((pixels.count(p.YELLOW), pixels.count(p.BLACK)), (62, 2))
                elif (x, y) in m.body:
                    self.assertEqual((pixels.count(p.GREEN), pixels.count(p.BLACK)), (36, 28))
                elif (x, y) == m.food:
                    self.assertGreater(pixels.count(p.RED), 30)
                else:
                    self.assertEqual(pixels, [p.BLACK] * 64)
        edge = {self.fb[(8 + row) * 80] & 15 for row in range(112)} | {self.fb[r * 80 + 79] >> 4 for r in range(8, 120)}
        self.assertEqual(edge, {p.GREY})

    def test_random_play_matches_the_rules(self):
        chooser, ends, best = random.Random(3), set(), 0
        for game in range(150):
            self.begin(chooser.randrange(1, 2**32))
            for i in range(4000):
                keys = 0
                m = self.model
                if chooser.random() < 0.25:
                    dx, dy = m.food[0] - m.body[-1][0], m.food[1] - m.body[-1][1]
                    keys = KEYS[1 if dx > 0 else 3] if dx else KEYS[2 if dy > 0 else 0]
                    if chooser.random() < 0.02:
                        keys = chooser.randrange(16)
                self.press(keys)
                if m.mode != PLAYING:
                    break
                if i % 50 == 0:
                    self.check_picture()
            x, y = m.body[-1]
            dx, dy = MOVES[m.direction]
            ends.add("wall" if not (0 <= x + dx < W and 0 <= y + dy < H) else "body")
            best = max(best, m.score)
        self.assertEqual(ends, {"wall", "body"})
        self.assertGreater(best, 10)

    def test_wall(self):
        self.begin(1)
        for _ in range(12 * 8):
            self.press()
        self.assertEqual((self.state()[0], self.model.body[-1][0]), (PLAYING, 17))
        for _ in range(8):
            self.press()
        self.assertEqual(self.state()[0], OVER)

    def test_cannot_reverse_but_can_turn_round(self):
        self.begin(1)
        self.press(p.KEY_LEFT)
        for _ in range(8):
            self.press()
        self.assertEqual(self.state()[:2], (PLAYING, 1))
        self.press(p.KEY_UP)
        self.press(p.KEY_LEFT)
        for _ in range(16):
            self.press()
        self.assertEqual(self.state()[:2], (PLAYING, 3))

    def test_turns_are_made_at_once(self):
        for pressed_at in range(1, 9):
            self.begin(1)
            for _ in range(8 + pressed_at - 1):
                self.press()
            self.assertEqual(self.model.body[-1], (6, 6))
            frames = 1
            self.press(p.KEY_UP)
            while self.state()[4][-1] == (6, 6):
                self.press()
                frames += 1
            self.assertEqual((self.state()[4][-1], frames), ((6, 5), max(1, 4 - pressed_at)))

    def test_full_board_speed_and_restart(self):
        self.begin(5)
        path = {}
        for x in range(W):
            for y in range(1, H):
                if x % 2 == 0:
                    path[x, y] = 2 if y < H - 1 else 1
                else:
                    path[x, y] = 0 if y > 1 else 1
        path[W - 1, 1] = 0
        for x in range(W):
            path[x, 0] = 3 if x else 2
        steps, waits, frames = 0, {}, 0
        at = self.model.body[-1]
        self.press(p.KEY_UP)
        while self.model.mode == PLAYING:
            head = self.model.body[-1]
            frames += 1
            if head != at:
                waits.setdefault(self.model.score, set()).add(frames)
                at, frames, steps = head, 0, steps + 1
                if steps % 100 == 0:
                    self.check_picture()
            want = path[head]
            m = self.model
            self.press(KEYS[want] if m.direction != want and not m.turns else 0)
        self.assertEqual((self.state()[0], self.model.score, len(self.model.body)), (WON, W * H - 3, W * H))
        self.assertEqual(max(waits[200]), 3)
        self.press(p.KEY_ENTER)
        self.assertEqual((self.state()[0], self.state()[3]), (PLAYING, 0))
        self.check_picture()


if __name__ == "__main__":
    unittest.main()
