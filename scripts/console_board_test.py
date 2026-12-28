"""Tests menu, loading, recovery and link on the board."""
import argparse
import hashlib
import os
import random
import statistics
import subprocess
import sys
import time
import zlib
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
import pygame

from console import protocol as p
from console.games import Game
from console.__main__ import KEYS, App
from console.links.jtag_atlantic import JtagAtlantic, LinkError
from console.session import Session

QUARTUS_PGM = r"C:\intelFPGA_lite\24.1std\quartus\bin64\quartus_pgm.exe"
GAMES = [Game((ROOT / f).read_bytes()) for f in ("games/snake.gam", "games/testcard.gam", "build/games/crash.gam", "build/games/hang.gam")]


def padded(game, size):
    code = game.code.ljust(size, b"\0")
    words = [p.GAME_MAGIC, p.GAME_ABI, p.GAME_BASE, size, 0, int.from_bytes(game.header[20:24], "little"), zlib.crc32(code), 0]
    return Game(b"".join(w.to_bytes(4, "little") for w in words) + b"LONG SNAKE".ljust(p.GAME_NAME, b"\0") + code)


GAMES.append(padded(GAMES[0], 100000))
SNAKE, TESTCARD, CRASH, HANG, LONG = range(5)
PLAY_KEYS = [bit for bit in KEYS.values() if bit != p.KEY_ESC]
lines = []


def say(text):
    lines.append(text)
    print(text, flush=True)


def need(ok, what):
    if not ok:
        raise AssertionError(what)


def until(session, done, seconds, what):
    end = time.perf_counter() + seconds
    while not done():
        session.poll()
        need(session.error is None, session.error)
        need(time.perf_counter() < end, f"timed out: {what}")


def run_for(session, seconds):
    until(session, lambda end=time.perf_counter() + seconds: time.perf_counter() >= end, seconds + 1, "")


def check_screen(session):
    session.logs.clear()
    matched = []
    session.check()
    end = time.perf_counter() + 2
    while not any(line.startswith("cycles") for line in session.logs):
        for kind, payload in session.link_step():
            if kind == p.B2P_SCREEN_CRC:
                matched.append(session.crc_match)
        need(time.perf_counter() < end, "no answer to CHECK")
    need(matched == [True], "the PC's picture differs from the FPGA's framebuffer")
    return next(line for line in session.logs if line.startswith("cycles"))


class TestSession(Session):
    crc_match = None

    def handle(self, kind, payload):
        super().handle(kind, payload)
        if kind == p.B2P_SCREEN_CRC:
            self.crc_match = self.board_crc == self.screen.crc()

    def link_step(self):
        return self.poll()


def press(session, keys):
    for held in (keys, 0):
        session.set_keys(held)
        until(session, lambda: session.frame_keys == held, 2, f"key {held}")


def to_menu(session):
    if session.state != p.STATE_MENU:
        session.set_keys(p.KEY_ESC)
        until(session, lambda: session.state == p.STATE_MENU, 2, "Esc did not return to the menu")
        session.set_keys(0)
        until(session, lambda: session.frame_keys == 0, 2, "Esc released")


def pick(session, index):
    to_menu(session)
    for _ in GAMES:
        press(session, p.KEY_UP)
    for _ in range(index):
        press(session, p.KEY_DOWN)
    session.set_keys(p.KEY_ENTER)
    until(session, lambda: session.state != p.STATE_MENU or session.transfer, 2, "Enter did not start a load")
    session.set_keys(0)


def play(session, index):
    done = len(session.loads)
    pick(session, index)
    until(session, lambda: len(session.loads) > done, 5, f"{GAMES[index].name} did not load")
    until(session, lambda: session.frame_keys == 0, 2, "keys released")


def connect(link):
    session = TestSession(link, games=GAMES)
    start = time.perf_counter()
    until(session, lambda: session.frames >= 1, 5, "no HELLO and first frame")
    return session, (time.perf_counter() - start) * 1000


def session_checks():
    link = JtagAtlantic()
    session, ms = connect(link)
    need(session.hello[3] == 1, "the kernel's SDRAM check failed")
    say(f"connected: protocol {session.hello[0]}, {session.hello[1]}x{session.hello[2]}, SDRAM check passed, whole screen after {ms:.0f} ms")
    until(session, lambda: session.state == p.STATE_MENU and session.frames >= 2, 3, "the menu with the list of games")
    check_screen(session)
    play(session, TESTCARD)
    for _ in range(20):
        run_for(session, 0.05)
        log = check_screen(session)
    say("screen CRC: 20 of 20 checks equal between FPGA framebuffer and PC picture")

    held = [0]
    for bit in PLAY_KEYS:
        for keys in (bit, 0):
            session.set_keys(keys)
            until(session, lambda: session.frame_keys == keys, 1, f"key {bit}")
            held.append(keys)
    session.set_keys(0x7F & ~p.KEY_ESC)
    until(session, lambda: session.frame_keys == 0x7F & ~p.KEY_ESC, 1, "all keys")
    check_screen(session)
    session.set_keys(0)
    until(session, lambda: session.frame_keys == 0, 1, "keys released")
    say(f"keys: each of the {len(PLAY_KEYS)} a game can see pressed and released, then all together; every state came back in a drawn frame")

    delays = []
    for i in range(200):
        run_for(session, 0.01 + (i % 34) / 1000)
        keys = p.KEY_SPACE if i % 2 == 0 else 0
        start = time.perf_counter()
        session.set_keys(keys)
        until(session, lambda: session.frame_keys == keys, 1, "key delay")
        delays.append((time.perf_counter() - start) * 1000)
    delays.sort()
    say(f"key to picture received, 200 samples: median {statistics.median(delays):.1f} ms, 95th percentile {delays[190]:.1f} ms, max {delays[-1]:.1f} ms")

    check_screen(session)
    start, received, frames = time.perf_counter(), session.received, session.frames
    first = session.frame
    run_for(session, 20)
    seconds = time.perf_counter() - start
    say(f"20 s of the moving picture: {(session.frames - frames) / seconds:.2f} frames/s, {(session.frame - first) & 0xFFFF} frames drawn, "
        f"{session.frames - frames} received, {(session.received - received) / seconds / 1000:.2f} KB/s")
    log = check_screen(session)
    say(f"kernel {log}")
    need("bad packets 0000" in log, "the kernel saw damaged packets")
    need(session.decoder.bad + session.decoder.lost == session.decoder.before_hello and session.refreshes == 0, "damaged or lost packets")
    say("packets damaged or lost: 0 in either direction")
    game_checks(session)
    play(session, TESTCARD)
    session.link.close()

    for i in range(20):
        link = JtagAtlantic()
        session, ms = connect(link)
        check_screen(session)
        link.close()
    say(f"reconnect: 20 of 20, last one {ms:.0f} ms to a whole screen")

    link = JtagAtlantic()
    session, _ = connect(link)
    link.close()
    time.sleep(8)
    link = JtagAtlantic()
    session, ms = connect(link)
    log = check_screen(session)
    losses = int(log.rsplit(" ", 1)[1], 16)
    need(losses >= 1, "the kernel never noticed that nobody was reading")
    say(f"PC absent for 8 s: the kernel dropped the link ({losses} in total) and a new session connected in {ms:.0f} ms")
    link.close()
    time.sleep(8)
    session.link = link = JtagAtlantic()
    frames, start = session.frames, time.perf_counter()
    until(session, lambda: session.frames >= frames + 30, 5, "the open session did not resume")
    resumed = (time.perf_counter() - start) * 1000
    log = check_screen(session)
    need(int(log.rsplit(" ", 1)[1], 16) > losses, "the link was not dropped the second time")
    say(f"PC stalled for 8 s with the session kept: 30 more frames within {resumed:.0f} ms, screen CRC equal")
    link.close()


def cells(session):
    head = food = None
    body = set()
    for y in range(12):
        for x in range(18):
            start = (16 + 8 * y) * p.SCREEN_W + 8 + 8 * x
            area = [v for row in range(8) for v in session.screen.pixels[start + row * p.SCREEN_W:start + row * p.SCREEN_W + 8]]
            if area.count(p.YELLOW) > 50:
                head = x, y
            elif area.count(p.GREEN) == 36:
                body.add((x, y))
            elif area.count(p.RED) > 20:
                food = x, y
    return head, food, body


def snake_checks(session, seconds=60):
    moves = {p.KEY_UP: (0, -1), p.KEY_DOWN: (0, 1), p.KEY_LEFT: (-1, 0), p.KEY_RIGHT: (1, 0)}
    play(session, SNAKE)
    press(session, p.KEY_ENTER)
    until(session, lambda: None not in cells(session)[:2], 2, "Snake did not start")
    start, last, eaten, steps, compared = time.perf_counter(), None, 0, 0, 0
    food_before = cells(session)[1]
    while time.perf_counter() < start + seconds:
        seen = session.frames
        until(session, lambda: session.frames > seen, 1, "Snake stopped")
        head, food, body = cells(session)
        if head is None or any(session.screen.pixels[46 * p.SCREEN_W + x] == p.NAVY for x in (30, 130)):
            break
        if head == last or food is None:
            continue
        last, steps = head, steps + 1
        if food != food_before:
            food_before, eaten = food, eaten + 1
        choices = []
        for key, (dx, dy) in moves.items():
            to = head[0] + dx, head[1] + dy
            if 0 <= to[0] < 18 and 0 <= to[1] < 12 and to not in body:
                room, edge = {to}, [to]
                while edge:
                    x, y = edge.pop()
                    for nx, ny in ((x + 1, y), (x - 1, y), (x, y + 1), (x, y - 1)):
                        if 0 <= nx < 18 and 0 <= ny < 12 and (nx, ny) not in body | room | {head}:
                            room.add((nx, ny))
                            edge.append((nx, ny))
                choices.append((len(room) <= len(body), abs(to[0] - food[0]) + abs(to[1] - food[1]), key))
        if choices:
            session.set_keys(min(choices)[2])
        if steps % 25 == 0:
            check_screen(session)
            compared += 1
    need(eaten >= 5, f"only {eaten} apples eaten")
    session.set_keys(0)
    check_screen(session)
    say(f"Snake: played from the received picture for {time.perf_counter() - start:.0f} s, {steps} steps seen, {eaten} apples eaten, "
        f"{compared + 1} of {compared + 1} screen CRCs equal")


def game_checks(session):
    session.loads.clear()
    for i in range(20):
        play(session, SNAKE)
        check_screen(session)
        play(session, TESTCARD)
        check_screen(session)
    for game in (GAMES[SNAKE], GAMES[TESTCARD]):
        times = [ms * 1000 for name, ms, _ in session.loads if name == game.name]
        say(f"load {game.name}: 20 of 20, {len(game.header) + len(game.code)} bytes, request to running median "
            f"{statistics.median(times):.0f} ms, max {max(times):.0f} ms")
    for _ in range(3):
        play(session, LONG)
        check_screen(session)
    seconds = statistics.median(s for name, s, _ in session.loads if name == "LONG SNAKE")
    say(f"load LONG SNAKE (padded to {len(GAMES[LONG].code)} bytes): 3 of 3, median {seconds:.2f} s, {len(GAMES[LONG].code) / seconds / 1000:.0f} KB/s")
    need(sum(resends for *_, resends in session.loads) == 0, "chunks were sent again")

    snake_checks(session)
    for index, text in ((CRASH, "GAME trap, cause"), (HANG, "GAME hung, pc")):
        for _ in range(5):
            play(session, index)
            session.logs.clear()
            start = time.perf_counter()
            session.set_keys(p.KEY_ENTER)
            until(session, lambda: session.state == p.STATE_MENU, 4, "no return to the menu")
            seconds = time.perf_counter() - start
            session.set_keys(0)
            until(session, lambda: session.logs, 2, "no report")
            need(text in session.logs[0], session.logs[0])
            report = session.logs[0]
            check_screen(session)
        say(f"{GAMES[index].name}: 5 of 5 back in the menu, last after {seconds:.2f} s: {report}")
    for _ in range(5):
        play(session, HANG)
        session.logs.clear()
        session.set_keys(p.KEY_ENTER)
        run_for(session, 0.5)
        start = time.perf_counter()
        to_menu(session)
        need(not session.logs and time.perf_counter() - start < 1, "the watchdog, not Esc, stopped the game")
    say("Esc while a game hangs: 5 of 5 back in the menu before the watchdog")

    broken = bytearray(GAMES[SNAKE].code)
    broken[1000] ^= 4
    good, session.games = session.games, [Game(GAMES[SNAKE].header + bytes(broken)), *session.games[1:]]
    session.load_error = None
    pick(session, SNAKE)
    until(session, lambda: session.load_error is not None and session.state == p.STATE_MENU, 5, "damaged game not refused")
    need(session.load_error == p.LOAD_ERROR_CRC, f"load error {session.load_error}")
    session.games = good
    say("damaged game file: refused by the board's CRC check")

    for _ in range(5):
        pick(session, LONG)
        until(session, lambda: session.transfer and session.transfer.confirmed, 2, "the load did not start")
        need(session.transfer.confirmed < len(GAMES[LONG].code), "the load was already over")
        session.link.close()
        again, _ = connect(JtagAtlantic())
        until(again, lambda: again.state == p.STATE_GAME, 5, "the load did not start again")
        check_screen(again)
        session.link, session.hello, session.next_hello = again.link, None, 0.0
        until(session, lambda: session.hello is not None and session.state == p.STATE_GAME, 5, "session taken back")
    say("PC program restarted during a load: 5 of 5 loaded from the start and ran")


def maze_stops(times=40):
    GAMES.append(Game((ROOT / "games/maze.gam").read_bytes()))
    session, _ = connect(JtagAtlantic())
    to_menu(session)
    run_for(session, 0.3)
    chance = random.Random(5)
    for _ in range(times):
        play(session, len(GAMES) - 1)
        press(session, p.KEY_ENTER)
        session.set_keys(p.KEY_RIGHT)
        run_for(session, 0.1 + chance.random() / 10)
        to_menu(session)
        log = check_screen(session)
    need("bad packets 0000" in log and session.decoder.bad + session.decoder.lost == session.decoder.before_hello and session.refreshes == 0, "damaged or lost packets")
    session.link.close()
    GAMES.pop()
    say(f"3D MAZE stopped with Esc at random moments and started again: {times} of {times}, screen CRC equal after each")


def window_checks():
    app = App()

    def wait(done, what):
        end = time.perf_counter() + 5
        while not done():
            app.step()
            need(time.perf_counter() < end, f"window: {what} ({app.message})")

    def tap(key):
        for kind, want in ((pygame.KEYDOWN, KEYS[key]), (pygame.KEYUP, 0)):
            pygame.event.post(pygame.event.Event(kind, key=key))
            wait(lambda: app.session.frame_keys == want, f"key {pygame.key.name(key)}")

    def picture(name):
        app.draw()
        pygame.image.save(app.window.subsurface((0, 0, *app.size)), ROOT / f"results/board/{name}.png")

    wait(lambda: app.session and app.session.frames, "no picture")
    if app.session.state != p.STATE_MENU:
        tap(pygame.K_ESCAPE)
    for _ in app.games:
        tap(pygame.K_UP)
    picture("menu")
    corner = app.window.get_at((2, 2))[:3]
    need(corner == p.PALETTE[app.session.screen.pixels[0]], "window colour differs from the palette")
    for _ in range([g.name for g in app.games].index("SNAKE")):
        tap(pygame.K_DOWN)
    tap(pygame.K_RETURN)
    wait(lambda: app.session.state == p.STATE_GAME, "Snake did not load")
    for key in (pygame.K_RETURN, pygame.K_SPACE, pygame.K_UP, pygame.K_RIGHT, pygame.K_DOWN, pygame.K_LEFT):
        tap(key)
    head = cells(app.session)[0]
    wait(lambda: cells(app.session)[0] not in (None, head), "the snake does not move")
    picture("snake")
    tap(pygame.K_ESCAPE)
    wait(lambda: app.session.state == p.STATE_MENU, "Esc")
    app.close()
    say("window: Snake picked, played and left again with key events; screenshots menu.png and snake.png")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--image", default="console_s4")
    parser.add_argument("--log", default="console_m2.log")
    parser.add_argument("--no-program", action="store_true")
    args = parser.parse_args()
    sof = ROOT / f"build/{args.image}/output_files/{args.image}.sof"

    def commit(folder, *paths):
        git = ["git", "-C", str(folder)]
        head = subprocess.run([*git, "rev-parse", "HEAD"], capture_output=True, text=True).stdout.strip()
        dirty = subprocess.run([*git, "status", "--porcelain", "--", *paths], capture_output=True, text=True).stdout.strip()
        return head + (" (+ uncommitted changes)" if dirty else "")

    say("console_board_test: DE10-Lite (10M50DAF484C7G), milestone 2")
    say(f"date: {datetime.now().astimezone().isoformat(timespec='seconds')}")
    say(f"commit: {commit(ROOT, 'rtl', 'fpga', 'sw', 'console', 'scripts', 'protocol')}")
    say(f"riscv-soc commit: {commit(ROOT.parent / 'riscv-soc', 'rtl', 'fpga', 'sw')}")
    say(f"image: {sof.relative_to(ROOT).as_posix()} sha256 {hashlib.sha256(sof.read_bytes()).hexdigest()}")
    ok = False
    try:
        if not args.no_program:
            run = subprocess.run([QUARTUS_PGM, "-c", "USB-Blaster [USB-0]", "-m", "JTAG", "-o", f"p;{sof}"], capture_output=True, text=True)
            need(run.returncode == 0, "programming failed: " + run.stdout[-400:])
            say("programmed: yes")
            time.sleep(0.5)
        session_checks()
        if "gpu" in args.image:
            maze_stops()
        window_checks()
        ok = True
    except (AssertionError, LinkError) as problem:
        say(f"error: {problem}")
    say("CONSOLE_BOARD_PASS" if ok else "CONSOLE_BOARD_FAIL")
    (ROOT / "results/board" / args.log).write_text("\n".join(lines) + "\n", encoding="utf-8", newline="\n")
    return 0 if ok else 1


if __name__ == "__main__":
    os.environ.setdefault("PYGAME_HIDE_SUPPORT_PROMPT", "1")
    sys.exit(main())
