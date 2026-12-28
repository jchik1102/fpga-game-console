"""Checks the self-playing Snake on the board step by step."""
import subprocess
import sys
import time
from datetime import datetime

import console_board_test as board
from console import games as gamefiles, protocol as p

CLOCK = 50e6
SECONDS = float(sys.argv[sys.argv.index("--seconds") + 1]) if "--seconds" in sys.argv else 60
STEPS = board.ROOT / "results/board/ai_steps.txt"


def main():
    git = ["git", "-C", str(board.ROOT)]
    dirty = subprocess.run([*git, "status", "--porcelain", "--", "sw", "games", "console", "scripts", "rtl", "nn"], capture_output=True, text=True).stdout.strip()
    board.say("ai_board_test: DE10-Lite (10M50DAF484C7G), the network plays Snake on the accelerator")
    board.say(f"date: {datetime.now().astimezone().isoformat(timespec='seconds')}")
    board.say("commit: " + subprocess.run([*git, "rev-parse", "HEAD"], capture_output=True, text=True).stdout.strip() + (" (+ uncommitted changes)" if dirty else ""))
    ok = False
    try:
        if "--program" in sys.argv:
            sof = board.ROOT / "build/console_ta_s4/output_files/console_ta_s4.sof"
            run = subprocess.run([board.QUARTUS_PGM, "-c", "USB-Blaster [USB-0]", "-m", "JTAG", "-o", f"p;{sof}"], capture_output=True, text=True)
            board.need(run.returncode == 0, "programming failed: " + run.stdout[-400:])
            time.sleep(0.5)
        board.GAMES[:] = gamefiles.find()[0]
        link = board.JtagAtlantic()
        session, _ = board.connect(link)
        board.until(session, lambda: session.frames, 3, "the menu")
        board.play(session, [g.name for g in board.GAMES].index("AI PLAYS SNAKE"))
        board.press(session, p.KEY_UP)
        first = len(session.logs)
        board.press(session, p.KEY_ENTER)
        start, next_check, checks, equal = time.perf_counter(), 5.0, 0, 0
        while (now := time.perf_counter() - start) < SECONDS:
            for kind, _ in session.poll():
                equal += kind == p.B2P_SCREEN_CRC and session.crc_match
            board.need(session.error is None and session.state == p.STATE_GAME, f"stopped: {session.logs[-3:]}")
            if now >= next_check:
                next_check, checks = now + 5, checks + 1
                session.check()
        board.need(equal == checks, f"{equal} of {checks} screen CRCs equal")
        lines = [line for line in session.logs[first:] if line.startswith("AI ")]
        board.need(session.decoder.bad + session.decoder.lost == session.decoder.before_hello and session.refreshes == 0, "damaged or lost packets")
        STEPS.write_text("\n".join(lines) + "\n", newline="\n")
        image = board.pygame.image.frombytes(session.screen.rgb(), (p.SCREEN_W, p.SCREEN_H), "RGB")
        board.pygame.image.save(board.pygame.transform.scale(image, (640, 480)), board.ROOT / "results/board/game_ai_plays_snake.png")
        board.to_menu(session)
        link.close()
        board.need(any(line.endswith("accelerator") for line in lines), f"no accelerator: {lines[:1]}")
        done = subprocess.run(["wsl", "-d", "Ubuntu", "--cd", str(board.ROOT), "--", "~/.venvs/tensor-accelerator/bin/python", "nn/replay.py",
                               STEPS.relative_to(board.ROOT).as_posix()], capture_output=True, text=True)
        board.need(done.returncode == 0, "replay: " + done.stderr[-600:])
        board.say(f"{SECONDS:.0f} s, {equal} of {checks} screen CRCs equal, no lost or damaged packets")
        board.say("replayed on the PC, every output of every step equal to the integer model: " + done.stdout.strip())
        steps = [list(map(int, line.split()[7:10])) for line in lines if line.startswith("AI step")]
        for i, name in enumerate(("reading the board into the network's inputs (CPU)", "network on the CPU, C loop at -O2", "network on the accelerator, with writing inputs and reading outputs")):
            times = sorted(s[i] for s in steps)
            board.say(f"{name}: median {times[len(times) // 2]} cycles ({times[len(times) // 2] / CLOCK * 1e6:.0f} us at 50 MHz), max {times[-1]}")
        ratio = sum(s[1] for s in steps) / sum(s[2] for s in steps)
        board.say(f"accelerator against that CPU loop: {ratio:.1f} times faster over {len(steps)} steps; loading the weights once is not counted")
        ok = True
    except (AssertionError, board.LinkError) as problem:
        board.say(f"error: {problem}")
    board.say("AI_BOARD_PASS" if ok else "AI_BOARD_FAIL")
    (board.ROOT / "results/board/ai.log").write_text("\n".join(board.lines) + "\n", newline="\n")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
