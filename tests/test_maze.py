"""Compares the maze with a separate Python version of its rules."""
import ctypes
import math
import random
import unittest

from console import protocol as p
from tests.game_case import GameCase

ONE, RADIUS, TURN, SPEED = 4096, 1024, 14, 256
EAST, SOUTH, WEST, NORTH = (1, 0), (0, 1), (-1, 0), (0, -1)
WAYS = (EAST, SOUTH, WEST, NORTH)


def wave(a):
    a %= 1024
    quarter = a % 512
    quarter = 512 - quarter if quarter > 256 else quarter
    return round(16384 * math.sin(math.pi * quarter / 512)) * (-1 if a >= 512 else 1)


def toward_zero(a, b):
    return abs(a) // b * (1 if a >= 0 else -1)


class Maze:
    def __init__(self, seed):
        self.seed, self.mode = seed, 1
        self.build(0)

    def random(self):
        s = self.seed
        s ^= s << 13 & 0xFFFFFFFF
        s ^= s >> 17
        self.seed = s = s ^ s << 5 & 0xFFFFFFFF
        return s

    def distances(self, start):
        found, line = {start: 0}, [start]
        for x, y in line:
            for dx, dy in WAYS:
                to = (x + dx, y + dy)
                if to in self.open and to not in found:
                    found[to] = found[(x, y)] + 1
                    line.append(to)
        return line, found

    def build(self, level):
        self.level, self.size = level, (9, 13, 17)[level]
        self.open, trail = {(1, 1)}, [(1, 1)]
        while trail:
            x, y = trail[-1]
            ways = [(dx, dy) for dx, dy in WAYS if 0 < x + 2 * dx < self.size and 0 < y + 2 * dy < self.size
                    and (x + 2 * dx, y + 2 * dy) not in self.open]
            if not ways:
                trail.pop()
                continue
            dx, dy = ways[self.random() % len(ways)]
            self.open |= {(x + dx, y + dy), (x + 2 * dx, y + 2 * dy)}
            trail.append((x + 2 * dx, y + 2 * dy))
        self.key = self.distances((1, 1))[0][-1]
        x, y = self.distances(self.key)[0][-1]
        edge = [(x + dx, y + dy) for dx, dy in WAYS if {x + dx, y + dy} & {0, self.size - 1}]
        self.door = edge[0] if edge else (0, 1)
        self.x = self.y = ONE * 3 // 2
        self.angle = 0 if (2, 1) in self.open else 256
        self.has_key = False
        self.routes = {}

    def solid(self, x, y):
        block = (x // ONE, y // ONE)
        return block not in self.open and not (self.has_key and block == self.door)

    def fits(self, x, y):
        return not any(self.solid(x + dx, y + dy) for dx in (-RADIUS, RADIUS) for dy in (-RADIUS, RADIUS))

    def tick(self, keys):
        turn = bool(keys & p.KEY_RIGHT) - bool(keys & p.KEY_LEFT)
        walk = bool(keys & p.KEY_UP) - bool(keys & p.KEY_DOWN)
        self.angle = (self.angle + TURN * turn) % 1024
        x = self.x + toward_zero(walk * SPEED * wave(self.angle + 256), 16384)
        y = self.y + toward_zero(walk * SPEED * wave(self.angle), 16384)
        if self.fits(x, self.y):
            self.x = x
        if self.fits(self.x, y):
            self.y = y
        if (self.x // ONE, self.y // ONE) == self.key:
            self.has_key = True
        reach = RADIUS + SPEED
        touched = {(self.x // ONE, self.y // ONE)} | {((self.x + dx * reach) // ONE, (self.y + dy * reach) // ONE) for dx, dy in WAYS}
        if self.has_key and self.door in touched:
            if self.level == 2:
                self.mode = 2
            else:
                self.build(self.level + 1)

    def state(self):
        n = self.size
        return [self.mode, self.level, n, self.x, self.y, self.angle, self.key[1] * n + self.key[0], self.door[1] * n + self.door[0],
                int(self.has_key)] + [int((x, y) not in self.open) for y in range(n) for x in range(n)]


def walker(maze):
    here = (maze.x // ONE, maze.y // ONE)
    goal = maze.key
    if maze.has_key:
        goal = next((maze.door[0] - dx, maze.door[1] - dy) for dx, dy in WAYS if (maze.door[0] - dx, maze.door[1] - dy) in maze.open)
    if here == goal:
        ahead = maze.door if maze.has_key else goal
    else:
        far = maze.routes.get(goal) or maze.routes.setdefault(goal, maze.distances(goal)[1])
        ahead = min(((here[0] + dx, here[1] + dy) for dx, dy in WAYS if (here[0] + dx, here[1] + dy) in maze.open), key=far.get)
    want = math.atan2(ahead[1] * ONE + ONE // 2 - maze.y, ahead[0] * ONE + ONE // 2 - maze.x) * 512 / math.pi
    off = (want - maze.angle + 512) % 1024 - 512
    turn = p.KEY_RIGHT if off > TURN / 2 else p.KEY_LEFT if off < -TURN / 2 else 0
    return turn | (p.KEY_UP if abs(off) < 60 else 0)


class MazeTest(GameCase):
    NAME = "maze"

    def begin(self, seed):
        self.start(seed)
        self.tap(p.KEY_ENTER)
        maze = Maze(seed)
        maze.tick(0)
        self.assertEqual(self.state(), maze.state())
        return maze

    def test_random_play(self):
        for seed in range(1, 13):
            maze, chance, keys = self.begin(seed), random.Random(seed), 0
            for _ in range(1500):
                if chance.random() < 0.1:
                    keys = chance.choice((p.KEY_UP, p.KEY_UP, p.KEY_DOWN, 0)) | chance.choice((0, p.KEY_LEFT, p.KEY_RIGHT))
                self.frame(keys)
                maze.tick(keys)
                self.assertEqual(self.state(), maze.state())

    def test_every_maze_can_be_finished(self):
        for seed in range(100, 130):
            maze, frames, levels = self.begin(seed), 0, set()
            while maze.mode == 1:
                keys = walker(maze)
                self.frame(keys)
                maze.tick(keys)
                self.assertEqual(self.state(), maze.state())
                levels.add(maze.level)
                frames += 1
                self.assertLess(frames, 12000, f"seed {seed} stuck on level {maze.level} at {maze.x}, {maze.y}")
            self.assertEqual(levels, {0, 1, 2})

    def test_mazes_are_connected(self):
        for seed in range(1, 300):
            maze = Maze(seed)
            for level in range(3):
                maze.build(level)
                self.assertEqual(len(maze.distances((1, 1))[0]), len(maze.open))
                self.assertEqual(len(maze.open), 2 * (maze.size // 2) ** 2 - 1)
                self.assertNotIn(maze.door, maze.open)
                self.assertTrue(any((maze.door[0] - dx, maze.door[1] - dy) in maze.open for dx, dy in WAYS))

    def test_missed_ticks_are_made_up(self):
        maze = self.begin(5)
        self.c.maze_skip(3)
        self.frame(p.KEY_UP)
        for _ in range(4):
            maze.tick(p.KEY_UP)
        self.assertEqual(self.state(), maze.state())


if __name__ == "__main__":
    unittest.main()
