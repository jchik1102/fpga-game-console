"""Records the demo GIF from the board with scripted players."""
import random
import sys
import time

import console_board_test as board
import games_board_test as players
from console import games as gamefiles, gif, protocol as p
from tests.test_maze import ONE, WAYS, Maze, walker

STEP = 0.1
SHOW = {"3D MAZE": 12, "AI PLAYS SNAKE": 9, "SNAKE": 6, "TETRIS": 7, "BREAKOUT": 7, "MINESWEEPER": 5, "BLACKJACK": 6}


def snake_player():
    def player(session, chance):
        pixels = session.screen.pixels
        def cell(x, y): return pixels[(20 + 8 * y) * 160 + 8 + 8 * x:(20 + 8 * y) * 160 + 16 + 8 * x]
        cells = {(x, y): cell(x, y) for x in range(18) for y in range(12)}
        head = next((c for c, v in cells.items() if v.count(p.YELLOW) >= 6), None)
        food = next((c for c, v in cells.items() if p.RED in v), None)
        if not head or not food or session.keys:
            return 0
        steps = {p.KEY_UP: (0, -1), p.KEY_DOWN: (0, 1), p.KEY_LEFT: (-1, 0), p.KEY_RIGHT: (1, 0)}
        def free(c): return c in cells and p.GREEN not in cells[c]
        best = [(abs(head[0] + dx - food[0]) + abs(head[1] + dy - food[1]), key) for key, (dx, dy) in steps.items() if free((head[0] + dx, head[1] + dy))]
        return min(best)[1] if best else 0
    return player


class Explorer(Maze):
    def __init__(self, session):
        self.session, self.size, self.level, self.mode, self.has_key = session, 9, 0, 1, False
        self.x = self.y = ONE * 3 // 2
        self.key = self.door = None
        self.open, self.walls, self.old_keys, self.frame, self.waiting = {(1, 1)}, set(), 0, session.frame, []
        self.read_map()
        self.angle = 256 if (2, 1) in self.walls else 0
        handle = session.handle

        def watch(kind, payload):
            handle(kind, payload)
            if kind == p.B2P_FRAME_END:
                self.waiting += [self.old_keys] * ((session.frame - self.frame - 1) & 0xFFFF) + [session.frame_keys]
                self.old_keys, self.frame = session.frame_keys, session.frame
        session.handle = watch

    def build(self, level):
        self.mode = 2

    def solid(self, x, y):
        block = (x // ONE, y // ONE)
        return block in self.walls and not (self.has_key and block == self.door)

    def read_map(self):
        pixels, left = self.session.screen.pixels, p.SCREEN_W - 4 - 3 * self.size
        for y in range(self.size):
            for x in range(self.size):
                colour = pixels[(5 + 3 * y) * p.SCREEN_W + left + 3 * x + 1]
                if colour in (p.GREY, p.ORANGE):
                    self.walls.add((x, y))
                elif colour in (p.NAVY, p.YELLOW, p.RED):
                    self.open.add((x, y))
                if colour == p.ORANGE:
                    self.door = (x, y)
                if colour == p.YELLOW:
                    self.key = (x, y)
                if colour == p.RED and (self.x // ONE, self.y // ONE) != (x, y):
                    self.x = min(max(self.x, x * ONE), x * ONE + ONE - 1)
                    self.y = min(max(self.y, y * ONE), y * ONE + ONE - 1)

    def __call__(self, session, chance):
        for keys in self.waiting:
            if self.mode == 1:
                self.tick(keys)
        self.waiting.clear()
        if self.mode != 1:
            return 0
        self.read_map()
        goal = self.door if self.has_key else self.key
        if not goal:
            known = self.open | self.walls
            for x, y in self.distances((self.x // ONE, self.y // ONE))[0]:
                goal = next(((x + dx, y + dy) for dx, dy in WAYS if (x + dx, y + dy) not in known), None)
                if goal:
                    break
        if not goal:
            return 0
        view = Maze.__new__(Maze)
        view.__dict__.update(x=self.x, y=self.y, angle=self.angle, key=goal, has_key=False, routes={}, open=self.open | {goal})
        return walker(view)


def main():
    board.GAMES[:] = gamefiles.find()[0]
    link = board.JtagAtlantic()
    session, _ = board.connect(link)
    board.until(session, lambda: session.frames, 3, "the menu")
    board.to_menu(session)
    frames, names = [], [g.name for g in board.GAMES]

    def record(seconds, player=None, every=0.07):
        chance, start, next_picture, next_key = random.Random(3), time.perf_counter(), 0.0, 0.0
        while (now := time.perf_counter() - start) < seconds:
            session.poll()
            if player and now >= next_key:
                session.set_keys(player(session, chance))
                next_key = now + every
            if now >= next_picture:
                picture = bytes(session.screen.pixels)
                if frames and frames[-1][0] == picture:
                    frames[-1][1] += STEP
                else:
                    frames.append([picture, STEP])
                next_picture += STEP
        session.set_keys(0)
        board.run_for(session, 0.1)

    for name, seconds in SHOW.items():
        board.to_menu(session)
        for _ in names:
            board.press(session, p.KEY_UP)
        record(0.6)
        for _ in range(names.index(name)):
            board.press(session, p.KEY_DOWN)
        record(0.5)
        board.play(session, names.index(name))
        if name == "AI PLAYS SNAKE":
            record(0.8)
        board.press(session, p.KEY_ENTER)
        if name == "3D MAZE":
            board.press(session, p.KEY_SPACE)
            board.run_for(session, 0.3)
            record(seconds, Explorer(session), 0.02)
            del session.handle
            continue
        record(seconds, snake_player() if name == "SNAKE" else players.PLAYERS[name], 0.03 if name in ("BREAKOUT", "SNAKE") else 0.12)
    board.to_menu(session)
    link.close()
    (board.ROOT / "docs").mkdir(exist_ok=True)
    size = gif.write(board.ROOT / "docs/demo.gif", frames)
    print(f"DEMO_WRITTEN {len(frames)} pictures, {sum(f[1] for f in frames):.0f} s, {size / 1e6:.2f} MB")


if __name__ == "__main__":
    sys.exit(main())
