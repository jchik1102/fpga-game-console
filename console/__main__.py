"""The console's window: shows the FPGA's picture, sends the keyboard and serves the games."""
import argparse
import sys
import time

import pygame

from . import games as gamefiles, protocol as p
from .links.jtag_atlantic import JtagAtlantic, LinkError
from .session import Session

KEYS = {pygame.K_UP: p.KEY_UP, pygame.K_DOWN: p.KEY_DOWN, pygame.K_LEFT: p.KEY_LEFT, pygame.K_RIGHT: p.KEY_RIGHT,
        pygame.K_RETURN: p.KEY_ENTER, pygame.K_SPACE: p.KEY_SPACE, pygame.K_ESCAPE: p.KEY_ESC}
STATUS_HEIGHT = 24


class App:
    def __init__(self, open_link=JtagAtlantic, scale=5, games=None):
        pygame.init()
        self.size = (p.SCREEN_W * scale, p.SCREEN_H * scale)
        self.window = pygame.display.set_mode((self.size[0], self.size[1] + STATUS_HEIGHT))
        pygame.display.set_caption("FPGA game console")
        self.font = pygame.font.SysFont("consolas", 15)
        self.open_link = open_link
        self.games = games
        if games is None:
            self.games, problems = gamefiles.find()
            for line in problems:
                print(line, flush=True)
        self.link = self.session = None
        self.held = 0
        self.message = "connecting"
        self.next_open = 0.0
        self.rate_at, self.rate_from, self.rate_text = time.perf_counter(), (0, 0), ""
        self.running = True

    def events(self):
        for event in pygame.event.get():
            if event.type == pygame.QUIT:
                self.running = False
            elif event.type in (pygame.KEYDOWN, pygame.KEYUP) and event.key in KEYS:
                bit = KEYS[event.key]
                self.held = self.held | bit if event.type == pygame.KEYDOWN else self.held & ~bit
            elif event.type == pygame.WINDOWFOCUSLOST:
                self.held = 0

    def exchange(self):
        now = time.perf_counter()
        try:
            if self.session is None:
                if now < self.next_open:
                    return False
                self.next_open = now + 1.0
                self.link = self.open_link()
                self.session = Session(self.link, games=self.games)
                self.rate_at, self.rate_from = now, (0, 0)
            session = self.session
            session.set_keys(self.held)
            changed = any(kind == p.B2P_FRAME_END for kind, _ in session.poll())
        except LinkError as problem:
            self.message = f"no board: {problem}"
            self.drop()
            return True
        if session.logs:
            for line in session.logs:
                if not line.startswith("AI step"):
                    print(line, flush=True)
            session.logs.clear()
        self.message = session.error or ("" if session.hello else "waiting for the console image to answer")
        if now - self.rate_at >= 1.0:
            seconds = now - self.rate_at
            self.rate_text = (f"{(session.received - self.rate_from[0]) / seconds / 1000:.1f} KB/s   "
                              f"{(session.frames - self.rate_from[1]) / seconds:.0f} frames/s")
            self.rate_at, self.rate_from = now, (session.received, session.frames)
            changed = True
        return changed

    def drop(self):
        if self.link:
            try:
                self.link.close()
            except LinkError:
                pass
        self.link = self.session = None

    def draw(self):
        if self.session:
            image = pygame.image.frombytes(self.session.screen.rgb(), (p.SCREEN_W, p.SCREEN_H), "RGB")
            self.window.blit(pygame.transform.scale(image, self.size), (0, 0))
        self.window.fill((24, 24, 24), (0, self.size[1], self.size[0], STATUS_HEIGHT))
        text = self.message or self.rate_text
        self.window.blit(self.font.render(text[:95], True, (200, 200, 200)), (6, self.size[1] + 4))
        pygame.display.flip()

    def step(self):
        self.events()
        if self.exchange():
            self.draw()
        else:
            time.sleep(0.001)

    def close(self):
        self.drop()
        pygame.quit()


def main():
    parser = argparse.ArgumentParser(prog="python -m console", description=__doc__)
    parser.add_argument("--scale", type=int, default=5, help="window pixels per console pixel")
    app = App(scale=parser.parse_args().scale)
    app.draw()
    try:
        while app.running:
            app.step()
    finally:
        app.close()


if __name__ == "__main__":
    sys.exit(main())
