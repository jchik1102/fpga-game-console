"""Plays every game on the board with scripted keys and checks the picture."""
import random
import re
import subprocess
import sys
import time
from datetime import datetime

import console_board_test as board
from console import games as gamefiles, protocol as p

ONLY_MAZE = "--maze" in sys.argv
SECONDS = float(sys.argv[sys.argv.index("--maze") + 1]) if ONLY_MAZE else 20
TENSOR = "--tensor" in sys.argv
GPU = "--gpu" in sys.argv
CLOCK = 50e6


def bat_player(session, chance):
    pixels, held = session.screen.pixels, session.keys
    if p.WHITE in pixels[104 * 160:112 * 160] and not held:
        return p.KEY_SPACE
    ball = next((i % 160 for i, v in enumerate(pixels[72 * 160:112 * 160]) if v == p.WHITE), None)
    bat = next((x for x in range(160) if pixels[114 * 160 + x] == p.SILVER), None)
    if ball is None or bat is None:
        return 0
    return p.KEY_LEFT if ball < bat + 7 else p.KEY_RIGHT if ball > bat + 14 else 0


def random_player(*weighted):
    keys, weights = zip(*weighted)
    return lambda session, chance: 0 if session.keys else chance.choices(keys, weights)[0]


arrows = [(p.KEY_LEFT, 3), (p.KEY_RIGHT, 3), (p.KEY_UP, 3), (p.KEY_DOWN, 3)]
PLAYERS = {
    "AI PLAYS SNAKE": lambda session, chance: 0,
    "BLACKJACK": random_player((p.KEY_ENTER, 6), (p.KEY_UP, 1), (p.KEY_RIGHT, 1), (p.KEY_LEFT, 1)),
    "BREAKOUT": bat_player,
    "MINESWEEPER": random_player(*arrows, (p.KEY_ENTER, 1), (p.KEY_SPACE, 1)),
    "SNAKE": random_player((p.KEY_UP, 1), (p.KEY_RIGHT, 1), (p.KEY_DOWN, 1), (p.KEY_LEFT, 1), (p.KEY_ENTER, 1)),
    "TETRIS": random_player((p.KEY_LEFT, 4), (p.KEY_RIGHT, 4), (p.KEY_UP, 3), (p.KEY_SPACE, 2)),
    "3D MAZE": random_player((p.KEY_UP, 6), (p.KEY_UP | p.KEY_LEFT, 2), (p.KEY_UP | p.KEY_RIGHT, 3), (p.KEY_RIGHT, 1), (p.KEY_SPACE, 1)),
    "TEST CARD": random_player(*arrows, (p.KEY_SPACE, 1)),
}


def play(session, index, name):
    chance = random.Random(index)
    session.loads.clear()
    board.play(session, index)
    load = session.loads[0][1] * 1000
    board.check_screen(session)
    board.press(session, p.KEY_ENTER)
    start, received, frames, first = time.perf_counter(), session.received, session.frames, session.frame
    next_key, next_check, checks, draw, present, changed = 0.0, 1.0, 0, 0, 0, set()
    while (now := time.perf_counter() - start) < SECONDS:
        session.poll()
        board.need(session.error is None and session.state == p.STATE_GAME, f"{name} stopped: {session.logs}")
        if now >= next_key:
            session.set_keys(PLAYERS[name](session, chance))
            next_key = now + (0.03 if name == "BREAKOUT" else 0.07)
        if now >= next_check:
            next_check, checks = now + 1, checks + 1
            log = board.check_screen(session)
            draw, present = (max(old, int(new, 16)) for old, new in zip((draw, present), re.search(r"draw (\w+) present (\w+)", log).groups()))
            changed.add(session.screen.crc())
    drawn = (session.frame - first) & 0xFFFF
    session.set_keys(0)
    board.run_for(session, 0.2)
    board.need(len(changed) > 5 or name == "BLACKJACK" and len(changed) > 3, f"{name}: the picture hardly changed")
    board.need("bad packets 0000 link losses 0000" in log, log)
    board.say(f"{name}: {len(session.games[index].header) + len(session.games[index].code)} bytes, "
              f"loaded in {load:.0f} ms; {SECONDS:g} s played, {checks} of {checks} screen CRCs equal, {drawn} frames, "
              f"slowest frame {draw / CLOCK * 1000:.1f} ms to draw and {present / CLOCK * 1000:.1f} ms to send, "
              f"{(session.received - received) / now / 1000:.1f} KB/s")
    if not ONLY_MAZE and not TENSOR and not GPU or GPU and name == "3D MAZE":
        image = board.pygame.image.frombytes(session.screen.rgb(), (p.SCREEN_W, p.SCREEN_H), "RGB")
        board.pygame.image.save(board.pygame.transform.scale(image, (640, 480)), board.ROOT / f"results/board/game_{name.lower().replace(' ', '_')}.png")
    board.to_menu(session)


def main():
    git = ["git", "-C", str(board.ROOT)]
    dirty = subprocess.run([*git, "status", "--porcelain", "--", "sw", "games", "console", "scripts", "rtl"], capture_output=True, text=True).stdout.strip()
    board.say("games_board_test: DE10-Lite (10M50DAF484C7G), " + ("3D Maze only" if ONLY_MAZE else "all games") + ", image " + ("with the GPU" if GPU else ("with" if TENSOR else "without") + " the accelerator"))
    board.say(f"date: {datetime.now().astimezone().isoformat(timespec='seconds')}")
    board.say("commit: " + subprocess.run([*git, "rev-parse", "HEAD"], capture_output=True, text=True).stdout.strip() + (" (+ uncommitted changes)" if dirty else ""))
    ok = False
    try:
        if "--program" in sys.argv:
            image = "console_gpu_s1" if GPU else "console_ta_s4" if TENSOR else "console_s4"
            sof = board.ROOT / f"build/{image}/output_files/{image}.sof"
            run = subprocess.run([board.QUARTUS_PGM, "-c", "USB-Blaster [USB-0]", "-m", "JTAG", "-o", f"p;{sof}"], capture_output=True, text=True)
            board.need(run.returncode == 0, "programming failed: " + run.stdout[-400:])
            time.sleep(0.5)
        board.GAMES[:] = gamefiles.find()[0]
        link = board.JtagAtlantic()
        session, _ = board.connect(link)
        board.until(session, lambda: session.frames, 3, "the menu")
        for index, game in enumerate(board.GAMES):
            if ONLY_MAZE and game.name != "3D MAZE":
                continue
            play(session, index, game.name)
        board.need(session.decoder.bad + session.decoder.lost == session.decoder.before_hello and session.refreshes == 0, "damaged or lost packets")
        board.say("packets damaged or lost: 0 in either direction")
        link.close()
        ok = True
    except (AssertionError, board.LinkError) as problem:
        board.say(f"error: {problem}")
    board.say("GAMES_BOARD_PASS" if ok else "GAMES_BOARD_FAIL")
    (board.ROOT / "results/board" / (("maze_long_gpu.log" if GPU else "maze_long.log") if ONLY_MAZE else "games_gpu.log" if GPU else "games_tensor.log" if TENSOR else "games.log")).write_text("\n".join(board.lines) + "\n", newline="\n")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
