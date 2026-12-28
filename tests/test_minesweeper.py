"""Compares Minesweeper with a separate Python version of its rules."""
import ctypes
import random
import shutil
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from console import protocol as p
from tests.kernel_library import library

TITLE, READY, PLAYING, LOST, WON = range(5)
LEVELS = [(9, 9, 10), (14, 12, 25), (18, 13, 40)]
ARROWS = {p.KEY_LEFT: (-1, 0), p.KEY_RIGHT: (1, 0), p.KEY_UP: (0, -1), p.KEY_DOWN: (0, 1)}


class Model:

    def __init__(self, level):
        self.w, self.h, self.mines = LEVELS[level]
        self.mode, self.cursor = READY, (self.w // 2, self.h // 2)
        self.mine, self.open, self.flag = set(), set(), set()

    def around(self, cell):
        return {(cell[0] + dx, cell[1] + dy) for dx in (-1, 0, 1) for dy in (-1, 0, 1)
                if (dx or dy) and 0 <= cell[0] + dx < self.w and 0 <= cell[1] + dy < self.h}

    def near(self, cell):
        return len(self.around(cell) & self.mine)

    def reveal(self, cell):
        if cell in self.open or cell in self.flag or self.mode != PLAYING:
            return
        self.open.add(cell)
        if cell in self.mine:
            self.mode = LOST
            return
        edge = [cell]
        while edge:
            at = edge.pop()
            if self.near(at) == 0:
                new = self.around(at) - self.open - self.flag
                self.open |= new
                edge += new
        if len(self.open) == self.w * self.h - self.mines:
            self.mode = WON

    def press(self, key, game_mines):
        if key in ARROWS:
            x, y = self.cursor[0] + ARROWS[key][0], self.cursor[1] + ARROWS[key][1]
            self.cursor = min(max(x, 0), self.w - 1), min(max(y, 0), self.h - 1)
        elif key == p.KEY_SPACE:
            if self.cursor not in self.open:
                self.flag ^= {self.cursor}
        elif key == p.KEY_ENTER:
            if self.mode == READY and self.cursor not in self.flag:
                self.mode, self.mine = PLAYING, game_mines
            if self.cursor in self.open:
                around = self.around(self.cursor)
                if self.near(self.cursor) and len(around & self.flag) == self.near(self.cursor):
                    for cell in sorted(around, key=lambda c: (c[1], c[0]), reverse=True):
                        self.reveal(cell)
            else:
                self.reveal(self.cursor)


@unittest.skipUnless(shutil.which("gcc"), "needs gcc (run in WSL)")
class MinesweeperTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.c = library()
        cls.fb = (ctypes.c_ubyte * (p.SCREEN_W * p.SCREEN_H // 2)).in_dll(cls.c, "framebuffer")
        cls.out = (ctypes.c_int * (5 + 18 * 13))()

    def tap(self, key):
        self.c.minesweeper_update(key, key)

    def begin(self, seed, level):
        self.c.minesweeper_start(ctypes.c_uint(seed))
        for _ in range(level):
            self.tap(p.KEY_DOWN)
        self.tap(p.KEY_ENTER)
        self.model = Model(level)
        self.compare()

    def cells(self, bit):
        n = self.c.minesweeper_state(self.out)
        return {(i % self.model.w, i // self.model.w) for i, v in enumerate(self.out[5:n]) if v & bit}

    def press(self, key):
        self.tap(key)
        first, before = self.model.cursor, self.model.mode
        self.model.press(key, self.cells(1))
        if before == READY and self.model.mode != READY:
            self.assertEqual(len(self.model.mine), self.model.mines)
            self.assertFalse(self.model.mine & (self.model.around(first) | {first}))
        self.compare()

    def compare(self):
        m = self.model
        self.assertEqual((self.cells(1), self.cells(2), self.cells(4)), (m.mine, m.open, m.flag))
        mode, _, cursor, _, flags = self.out[:5]
        self.assertEqual((mode, cursor, flags), (m.mode, m.cursor[1] * m.w + m.cursor[0], len(m.flag)))

    def go(self, cell):
        while self.model.cursor != cell:
            (x, y), (tx, ty) = self.model.cursor, cell
            self.press(p.KEY_RIGHT if tx > x else p.KEY_LEFT if tx < x else p.KEY_DOWN if ty > y else p.KEY_UP)

    def check_picture(self):
        m, shapes = self.model, {}
        for y in range(m.h):
            for x in range(m.w):
                left, top = (160 - 8 * m.w) // 2 + 8 * x, 12 + (108 - 8 * m.h) // 2 + 8 * y
                pixels = tuple(self.fb[(row * 160 + column) // 2] >> 4 * (column & 1) & 15
                               for row in range(top, top + 8) for column in range(left, left + 8))
                cell = x, y
                if cell == m.cursor and m.mode in (READY, PLAYING):
                    self.assertGreaterEqual(pixels.count(p.YELLOW), 28)
                    continue
                kind = ("open", m.near(cell)) if cell in m.open else ("flag",) if cell in m.flag else ("closed",)
                shapes.setdefault(kind, set()).add(pixels)
        if m.mode in (READY, PLAYING):
            for kind, seen in shapes.items():
                self.assertEqual(len(seen), 1, kind)
            self.assertEqual(len({s for seen in shapes.values() for s in seen}), len(shapes))

    def test_random_play_matches_the_rules(self):
        chooser, ends = random.Random(4), {LOST: 0, WON: 0}
        for game in range(180):
            self.begin(chooser.randrange(1, 2**32), game % 3)
            for i in range(3000):
                m = self.model
                if m.mode in ends:
                    ends[m.mode] += 1
                    break
                if m.mode == PLAYING and chooser.random() < 0.5:
                    closed = [(x, y) for y in range(m.h) for x in range(m.w) if (x, y) not in m.open | m.flag]
                    if not closed:
                        self.go(min(m.flag - m.mine))
                        self.press(p.KEY_SPACE)
                        continue
                    target = min(closed, key=lambda c: abs(c[0] - m.cursor[0]) + abs(c[1] - m.cursor[1]))
                    self.go(target)
                    self.press(p.KEY_SPACE if (target in m.mine) != (chooser.random() < 0.003) else p.KEY_ENTER)
                else:
                    key = chooser.choice([*ARROWS] * 4 + [p.KEY_SPACE, p.KEY_ENTER])
                    if key == p.KEY_ENTER and m.cursor in m.mine and chooser.random() < 0.9:
                        continue
                    self.press(key)
                if i % 20 == 0:
                    self.check_picture()
            self.check_picture()
        self.assertGreater(ends[WON], 20)
        self.assertGreater(ends[LOST], 20)

    def test_flagged_cells_do_not_open(self):
        self.begin(9, 0)
        self.press(p.KEY_SPACE)
        self.press(p.KEY_ENTER)
        self.assertEqual((self.model.mode, self.model.open), (READY, set()))

    def test_held_arrow_repeats_and_time_counts(self):
        self.begin(9, 2)
        self.press(p.KEY_ENTER)
        self.go((0, 0))
        self.c.minesweeper_state(self.out)
        frames = self.out[3]
        self.tap(p.KEY_RIGHT)
        columns = []
        for _ in range(60):
            self.c.minesweeper_update(p.KEY_RIGHT, 0)
            self.c.minesweeper_state(self.out)
            columns.append(self.out[2])
        self.assertEqual([columns[i] for i in (6, 7, 9, 10, 13)], [1, 2, 2, 3, 4])
        self.assertEqual(columns[-1], 17)
        self.assertEqual(self.out[3], frames + 61)

    def test_after_the_end(self):
        self.begin(3, 1)
        self.press(p.KEY_ENTER)
        self.go(min(self.model.mine))
        self.press(p.KEY_ENTER)
        self.assertEqual(self.model.mode, LOST)
        self.tap(p.KEY_LEFT)
        self.compare()
        self.tap(p.KEY_ENTER)
        self.model = Model(1)
        self.compare()


if __name__ == "__main__":
    unittest.main()
