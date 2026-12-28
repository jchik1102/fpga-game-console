"""Compares drawing the maze by CPU and by GPU on the board."""
import re
import subprocess
import sys
import time
from datetime import datetime

import console_board_test as board
from console import protocol as p
from console.games import Game

CLOCK = 50e6
IMAGES = (("console_s4", "without the GPU"), ("console_gpu_s1", "with the GPU"))


def numbers(line):
    return [int(n) for n in re.findall(r"\d+", line)]


def ms(cycles):
    return int(cycles) / CLOCK * 1000


def measure(image, title):
    sof = board.ROOT / f"build/{image}/output_files/{image}.sof"
    done = subprocess.run([board.QUARTUS_PGM, "-c", "USB-Blaster [USB-0]", "-m", "JTAG", "-o", f"p;{sof}"], capture_output=True, text=True)
    board.need(done.returncode == 0, "programming failed: " + done.stdout[-400:])
    time.sleep(0.5)
    link = board.JtagAtlantic()
    session, _ = board.connect(link)
    board.until(session, lambda: session.frames, 3, "the menu")
    session.logs.clear()
    board.play(session, 0)
    logs = []

    def line(kind):
        logs.extend(session.logs)
        session.logs.clear()
        return next((x for x in logs if x.startswith(kind)), None)
    board.until(session, lambda: line("BENCH 200"), 90, "the 200 views")
    received, start = session.received, time.perf_counter()
    board.until(session, lambda: line("WALK"), 90, "the walk")
    seconds, count = time.perf_counter() - start, session.received - received
    checked = board.check_screen(session)
    views, soft, soft_most, gpu, gpu_most, equal, triangles, check = numbers(line("BENCH 200"))
    pictures, ticks, draw, draw_most = numbers(line("WALK"))
    board.need("link losses 0000" in checked, checked)
    board.need(session.decoder.bad + session.decoder.lost == session.decoder.before_hello and session.refreshes == 0, "damaged or lost packets")
    board.say(f"image {title}")
    board.say(f"  {views} views, {triangles / views:.1f} triangles each, software: {ms(soft):.2f} ms on average, {ms(soft_most):.2f} ms at most; checksum of all pictures {check:08x}")
    if gpu:
        board.say(f"  the same views, GPU: {ms(gpu):.2f} ms on average, {ms(gpu_most):.2f} ms at most; {equal} of {views} pictures equal")
        board.need(equal == views, "a picture of the GPU differs")
    board.say(f"  walk of {pictures} pictures: {pictures * 30 / ticks:.1f} pictures/s on the console's 30 Hz clock, "
              f"{ms(draw):.2f} ms to draw on average, {ms(draw_most):.2f} ms at most, {count / pictures:.0f} bytes each, {count / seconds / 1000:.1f} KB/s")
    slowest = [int(re.search(rf"{name} (\w+)", checked)[1], 16) for name in ("draw", "present", "whole")]
    board.say("  kernel, slowest since it started: {:.2f} ms for a game update (a benchmark view is drawn twice with a GPU), {:.2f} ms to pack and send a picture; "
              "last whole screen {:.2f} ms to pack and send".format(*map(ms, slowest)))
    board.say("  packets damaged or lost: 0 in either direction")
    link.close()
    return check, soft, gpu


def main():
    git = ["git", "-C", str(board.ROOT)]
    board.say("gpu_board_test: DE10-Lite (10M50DAF484C7G), CPU and GPU at 50 MHz, KB = 1000 bytes")
    board.say(f"date: {datetime.now().astimezone().isoformat(timespec='seconds')}")
    dirty = subprocess.run([*git, "status", "--porcelain", "--", "sw", "games", "console", "scripts", "rtl"], capture_output=True, text=True).stdout.strip()
    board.say("commit: " + subprocess.run([*git, "rev-parse", "HEAD"], capture_output=True, text=True).stdout.strip() + (" (+ uncommitted changes)" if dirty else ""))
    ok = False
    try:
        board.GAMES[:] = [Game((board.ROOT / "build/games/bench.gam").read_bytes())]
        plain, with_gpu = (measure(*image) for image in IMAGES)
        board.need(plain[0] == with_gpu[0], "the two images' software pictures differ")
        board.say(f"drawing the same 200 views: GPU {plain[1] / with_gpu[2]:.1f} times as fast as the software on the image without the GPU")
        ok = True
    except (AssertionError, board.LinkError) as problem:
        board.say(f"error: {problem}")
    board.say("GPU_BOARD_PASS" if ok else "GPU_BOARD_FAIL")
    (board.ROOT / "results/board/gpu.log").write_text("\n".join(board.lines) + "\n", newline="\n")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
