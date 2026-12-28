"""Counts the frames of the self-playing Snake without the accelerator."""
import subprocess
import time
from datetime import datetime

import console_board_test as board
from console import games as gamefiles, protocol as p

SECONDS = 15
sof = board.ROOT / "build/console_s4/output_files/console_s4.sof"
run = subprocess.run([board.QUARTUS_PGM, "-c", "USB-Blaster [USB-0]", "-m", "JTAG", "-o", f"p;{sof}"], capture_output=True, text=True)
board.need(run.returncode == 0, "programming failed")
time.sleep(0.5)
board.GAMES[:] = gamefiles.find()[0]
link = board.JtagAtlantic()
session, _ = board.connect(link)
board.until(session, lambda: session.frames, 3, "the menu")
board.say(f"ai_frames_test: {datetime.now().astimezone().isoformat(timespec='seconds')}, image without the accelerator, {SECONDS} s each, 30 frames/s expected")
board.play(session, [g.name for g in board.GAMES].index("AI PLAYS SNAKE"))
for checks in (True, False, True, False):
    board.run_for(session, 0.3)
    first, start, next_check, done = session.frame, time.perf_counter(), 1.0, 0
    while (now := time.perf_counter() - start) < SECONDS:
        session.poll()
        if checks and now >= next_check:
            next_check, done = now + 1, done + 1
            board.check_screen(session)
    board.say(f"{done} picture checks: {(session.frame - first) & 0xFFFF} frames of {round(now * 30)}")
link.close()
(board.ROOT / "results/board/ai_cpu_frames.log").write_text("\n".join(board.lines) + "\n", newline="\n")
