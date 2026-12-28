"""Measures the delay from a key press to the snake's turn on the board."""
import random
import statistics
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import console_board_test as board
from console import protocol as p

lines = []
for path in sys.argv[1:]:
    chance, delays = random.Random(1), []
    game = board.Game(Path(path).read_bytes())
    board.GAMES[board.SNAKE] = game
    link = board.JtagAtlantic()
    session, _ = board.connect(link)
    board.play(session, board.SNAKE)
    while len(delays) < 60:
        board.press(session, p.KEY_ENTER)
        board.until(session, lambda: board.cells(session)[0], 2, "Snake did not start")
        for key, axis in ((p.KEY_UP, 1), (p.KEY_LEFT, 0), (p.KEY_DOWN, 1), (p.KEY_RIGHT, 0)):
            board.run_for(session, 0.3 + chance.random() * 0.27)
            start_cell = board.cells(session)[0]
            across = start_cell[axis]
            start = time.perf_counter()
            session.set_keys(key)
            board.until(session, lambda: (board.cells(session)[0] or start_cell)[axis] != across, 2, "no turn")
            delays.append((time.perf_counter() - start) * 1000)
            session.set_keys(0)
        board.to_menu(session)
        board.play(session, board.SNAKE)
    link.close()
    delays.sort()
    lines.append(f"{path}: {len(delays)} turns, median {statistics.median(delays):.0f} ms, "
                 f"95th percentile {delays[int(len(delays) * 0.95)]:.0f} ms, max {delays[-1]:.0f} ms")
    print(lines[-1], flush=True)
(board.ROOT / "results/board/turn_delay.log").write_text("Snake at its starting speed, key sent to turn seen\n" + "\n".join(lines) + "\n", newline="\n")
