"""Compares Tetris with a separate Python version of its rules."""
import ctypes
import random
import unittest

from console import protocol as p
from tests.game_case import GameCase

TITLE, PLAYING, PAUSED, OVER = range(4)
ART = ["....|####|....|....", "#..|###|...", "..#|###|...", None, ".##|##.|...", ".#.|###|...", "##.|.##|..."]
PACE = [24, 20, 16, 13, 10, 8, 6, 5, 4, 3, 2, 1]
COLOURS = [p.BLUE, p.LILAC, p.ORANGE, p.YELLOW, p.LIME, p.PINK, p.RED]


def cells(kind, turn):
    if kind == 3:
        return {(1, 0), (2, 0), (1, 1), (2, 1)}
    rows = ART[kind].split("|")
    shape = {(x, y) for y, row in enumerate(rows) for x, c in enumerate(row) if c == "#"}
    for _ in range(turn):
        shape = {(len(rows) - 1 - y, x) for x, y in shape}
    return shape


class Model:
    def __init__(self, seed):
        self.seed, self.bag, self.pile = seed, [], {}
        self.score = self.lines = self.held = 0
        self.mode, self.next = PLAYING, self.draw()
        self.new_piece()

    def draw(self):
        s = self.seed
        s ^= s << 13 & 0xFFFFFFFF
        s ^= s >> 17
        s ^= s << 5 & 0xFFFFFFFF
        self.seed = s
        self.bag = self.bag or list(range(7))
        i = s % len(self.bag)
        kind, self.bag[i] = self.bag[i], self.bag[-1]
        self.bag.pop()
        return kind

    def pace(self):
        return PACE[min(self.lines // 10, 11)]

    def fits(self, turn, x, y):
        return all(0 <= x + cx < 10 and 0 <= y + cy < 20 and (x + cx, y + cy) not in self.pile for cx, cy in cells(self.kind, turn))

    def new_piece(self):
        self.kind, self.next = self.next, self.draw()
        self.turn, self.x, self.y, self.fall, self.lock, self.moves = 0, 3, 0, self.pace(), 0, 0
        if not self.fits(0, 3, 0):
            self.mode = OVER

    def attempt(self, turn, x, y):
        if not self.fits(turn, x, y):
            return False
        self.turn, self.x, self.y = turn, x, y
        if self.lock and self.moves < 10:
            self.lock, self.moves = 0, self.moves + 1
        return True

    def settle(self):
        for cx, cy in cells(self.kind, self.turn):
            self.pile[self.x + cx, self.y + cy] = self.kind
        full = [y for y in range(20) if all((x, y) in self.pile for x in range(10))]
        self.pile = {(x, y + sum(f > y for f in full)): k for (x, y), k in self.pile.items() if y not in full}
        self.score += [0, 100, 300, 500, 800][len(full)] * (self.lines // 10 + 1)
        self.lines += len(full)
        self.new_piece()

    def frame(self, keys, pressed):
        if pressed & p.KEY_ENTER:
            self.mode = PLAYING if self.mode == PAUSED else PAUSED
        if self.mode == PAUSED:
            return
        both = p.KEY_LEFT | p.KEY_RIGHT
        if pressed & both:
            self.held = 0
            self.attempt(self.turn, self.x + (-1 if pressed & p.KEY_LEFT else 1), self.y)
        elif keys & both in (p.KEY_LEFT, p.KEY_RIGHT):
            self.held += 1
            if self.held >= 5:
                self.attempt(self.turn, self.x + (-1 if keys & p.KEY_LEFT else 1), self.y)
        if pressed & p.KEY_UP:
            any(self.attempt((self.turn + 1) % 4, self.x + dx, self.y + dy)
                for dx, dy in ((0, 0), (-1, 0), (1, 0), (0, -1), (-2, 0), (2, 0)))
        if pressed & p.KEY_SPACE:
            while self.fits(self.turn, self.x, self.y + 1):
                self.y += 1
            self.settle()
        elif not self.fits(self.turn, self.x, self.y + 1):
            self.lock += 1
            if self.lock >= 15:
                self.settle()
        else:
            self.fall -= 1
            if self.fall <= 0 or keys & p.KEY_DOWN:
                self.y, self.fall, self.lock = self.y + 1, self.pace(), 0


class TetrisTest(GameCase):
    NAME = "tetris"

    def begin(self, seed):
        self.start(seed)
        self.frame(p.KEY_ENTER)
        self.model = Model(seed)
        self.compare()

    def step(self, keys=0):
        pressed = keys & ~self.held
        self.frame(keys)
        self.model.frame(keys, pressed)
        self.compare()

    def compare(self):
        m, s = self.model, self.state()
        self.assertEqual(s[:8], [m.mode, m.kind, m.turn, m.x, m.y, m.next, m.score, m.lines])
        self.assertEqual({(i % 10, i // 10): v for i, v in enumerate(s[8:]) if v != 7}, m.pile)

    def check_picture(self):
        m = self.model
        want = dict(m.pile)
        ghost = m.y
        while m.fits(m.turn, m.x, ghost + 1):
            ghost += 1
        for top, kind in ((ghost, "ghost"), (m.y, m.kind)):
            want.update({(m.x + cx, top + cy): kind for cx, cy in cells(m.kind, m.turn)})
        for y in range(20):
            for x in range(10):
                area, kind = self.area(50 + 6 * x, 6 * y, 6, 6), want.get((x, y))
                if kind is None:
                    self.assertEqual(area, [p.BLACK] * 36)
                elif kind == "ghost":
                    self.assertEqual((area.count(p.GREY), area.count(p.BLACK)), (4, 32))
                else:
                    self.assertEqual((area.count(COLOURS[kind]), area.count(p.BLACK)), (25, 11))

    def plan(self):
        m, best = self.model, None
        for turn in range(4):
            for x in range(-2, 9):
                if not m.fits(turn, x, 0):
                    continue
                y = 0
                while m.fits(turn, x, y + 1):
                    y += 1
                pile = set(m.pile) | {(x + cx, y + cy) for cx, cy in cells(m.kind, turn)}
                full = [r for r in range(20) if all((c, r) in pile for c in range(10))]
                heights = [max([20 - r - sum(f > r for f in full) for (cx, r) in pile if cx == c and r not in full], default=0) for c in range(10)]
                kept = sum(r not in full for _, r in pile)
                cost = 8 * (sum(heights) - kept) + sum(heights) + 2 * sum(abs(a - b) for a, b in zip(heights, heights[1:])) - 10 * len(full)
                if best is None or cost < best[0]:
                    best = cost, turn, x
        return best[1:]

    def test_random_keys_match_the_rules(self):
        chooser, overs, turned = random.Random(6), 0, set()
        for _ in range(60):
            self.begin(chooser.randrange(1, 2**32))
            keys = 0
            for i in range(20000):
                if chooser.random() < 0.3:
                    keys = 0
                    for key, chance in ((p.KEY_LEFT, .3), (p.KEY_RIGHT, .3), (p.KEY_UP, .3), (p.KEY_DOWN, .3), (p.KEY_SPACE, .03), (p.KEY_ENTER, .02)):
                        keys |= key * (chooser.random() < chance)
                self.step(keys)
                turned.add((self.model.kind, self.model.turn))
                if self.model.mode == OVER:
                    overs += 1
                    break
                if i % 40 == 0 and self.model.mode == PLAYING:
                    self.check_picture()
        self.assertEqual((overs, len(turned)), (60, 28))

    def test_good_play_clears_lines(self):
        self.begin(12)
        clears, before = set(), 0
        while self.model.lines < 130 and self.model.mode == PLAYING:
            turn, x = self.plan()
            while self.model.turn != turn:
                self.step(p.KEY_UP)
                self.step()
            while self.model.x != x:
                was = self.model.x
                self.step(p.KEY_LEFT if self.model.x > x else p.KEY_RIGHT)
                self.step()
                if self.model.x == was:
                    break
            self.step(p.KEY_SPACE)
            self.step()
            clears.add(self.model.lines - before)
            before = self.model.lines
            if self.model.mode == PLAYING:
                self.check_picture()
        self.assertGreater(self.model.lines, 60)
        self.assertGreaterEqual(clears, {0, 1, 2})

    def test_lines_and_points(self):
        for full in range(1, 5):
            for level in (1, 4):
                self.begin(1)
                while self.model.kind != 0:
                    self.step(p.KEY_SPACE)
                    self.step()
                pile = {(x, y): 1 for y in range(20 - full, 20) for x in range(9)}
                pile.update({(0, y): 2 for y in range(16, 20 - full)})
                board = (ctypes.c_int * 200)(*(pile.get((i % 10, i // 10), 7) for i in range(200)))
                self.c.tetris_board(board)
                self.c.tetris_lines(level * 10 - 10)
                self.model.pile, self.model.lines, before = pile, level * 10 - 10, self.model.score
                self.step(p.KEY_UP)
                self.step()
                while self.model.x < 7:
                    self.step(p.KEY_RIGHT)
                    self.step()
                self.step(p.KEY_SPACE)
                self.assertEqual(self.model.lines, level * 10 - 10 + full)
                self.assertEqual(self.state()[6] - before, [0, 100, 300, 500, 800][full] * level)

    def test_speed_of_every_level(self):
        for level in range(14):
            self.begin(3)
            self.c.tetris_lines(level * 10)
            self.model.lines = level * 10
            self.step(p.KEY_SPACE)
            frames = 0
            while self.model.y == 0:
                self.step()
                frames += 1
            self.assertEqual(frames, PACE[min(level, 11)])


if __name__ == "__main__":
    unittest.main()
