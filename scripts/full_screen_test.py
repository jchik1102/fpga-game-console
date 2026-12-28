"""Measures how fast the board sends whole screens."""
import re
import sys
import time
from datetime import datetime

import console_board_test as board
from console import games as gamefiles, protocol as p

SECONDS = 10


def main():
    board.GAMES[:] = gamefiles.find()[0]
    link = board.JtagAtlantic()
    session, _ = board.connect(link)
    board.until(session, lambda: session.frames, 3, "the menu")
    board.say(f"full_screen_test: {datetime.now().astimezone().isoformat(timespec='seconds')}, {SECONDS} s each, KB = 1000 bytes")
    for name in ("TEST CARD", "TETRIS", "MINESWEEPER"):
        board.play(session, [g.name for g in board.GAMES].index(name))
        board.press(session, p.KEY_ENTER)
        board.run_for(session, 0.3)
        tiles, received, whole, start = session.tiles, session.received, 0, time.perf_counter()
        session.send(p.P2B_REFRESH)
        at = session.tiles
        while time.perf_counter() - start < SECONDS:
            for kind, _ in session.poll():
                if kind == p.B2P_FRAME_END and session.tiles - at >= 300:
                    whole, at = whole + 1, session.tiles
                    session.send(p.P2B_REFRESH)
        spent = time.perf_counter() - start
        rate = (session.received - received) / spent / 1000
        log = board.check_screen(session)
        cycles = int(re.search(r"whole (\w+)", log)[1], 16)
        board.say(f"{name}: {whole / spent:.1f} whole screens/s asked one at a time, {rate:.1f} KB/s, {rate * 1000 * spent / max(whole, 1):.0f} bytes each; "
                  f"the kernel took {cycles / 50e3:.1f} ms to encode and send the last one")
        board.to_menu(session)
    board.need(session.decoder.bad + session.decoder.lost == session.decoder.before_hello, "damaged packets")
    link.close()
    board.say("FULL_SCREEN_DONE")
    (board.ROOT / "results/board" / (sys.argv[1] if len(sys.argv) > 1 else "full_screen.log")).write_text("\n".join(board.lines) + "\n", newline="\n")


if __name__ == "__main__":
    sys.exit(main())
