"""Builds the games into .gam files."""
import subprocess
import sys
import zlib
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from console import protocol as p

GAMES = {"snake": ("SNAKE", "snake/snake.c", "games"), "testcard": ("TEST CARD", "testcard/testcard.c", "games"),
         "minesweeper": ("MINESWEEPER", "minesweeper/minesweeper.c", "games"),
         "blackjack": ("BLACKJACK", "blackjack/blackjack.c", "games"), "tetris": ("TETRIS", "tetris/tetris.c", "games"),
         "breakout": ("BREAKOUT", "breakout/breakout.c", "games"),
         "snake_ai": ("AI PLAYS SNAKE", "snake_ai/snake_ai.c", "games"),
         "maze": ("3D MAZE", "maze/maze.c", "games"),
         "bench": ("MAZE BENCHMARK", "maze/bench.c", "build/games"),
         "bench_short": ("MAZE BENCHMARK", "maze/bench_short.c", "build/games"),
         "crash": ("CRASH TEST", "faults/crash.c", "build/games"), "hang": ("HANG TEST", "faults/hang.c", "build/games")}
TOOL = "riscv64-unknown-elf-"
check = "--check" in sys.argv
work = ROOT / "build/games"
work.mkdir(parents=True, exist_ok=True)

for name, (title, source, folder) in GAMES.items():
    elf, common = work / f"{name}.elf", ROOT / "sw/games/common"
    subprocess.run([TOOL + "gcc", "-march=rv64im_zicsr", "-mabi=lp64", "-mcmodel=medany", "-O2", "-Wall", "-Wextra", "-Werror", "-ffreestanding",
                    "-fno-builtin", "-fno-tree-loop-distribute-patterns", "-nostdlib", "-nostartfiles", "-Wl,--no-relax",
                    "-Wl,--no-warn-rwx-segments", "-T", str(common / "game.ld"), str(ROOT / "sw/games" / source),
                    str(common / "memory.c"), "-o", str(elf)], check=True)
    symbols = subprocess.run([TOOL + "nm", str(elf)], capture_output=True, text=True, check=True).stdout
    at = {line.split()[2]: int(line.split()[0], 16) for line in symbols.splitlines()}
    subprocess.run([TOOL + "objcopy", "-O", "binary", str(elf), str(work / f"{name}.bin")], check=True)
    code = (work / f"{name}.bin").read_bytes()
    if len(code) != at["__bss_start"] - p.GAME_BASE or at["__bss_end"] - p.GAME_BASE > p.GAME_MAX_BYTES:
        raise SystemExit(f"{name}: unexpected layout")
    words = (p.GAME_MAGIC, p.GAME_ABI, p.GAME_BASE, len(code), at["__bss_end"] - at["__bss_start"], at["start"], zlib.crc32(code), 0)
    data = b"".join(w.to_bytes(4, "little") for w in words) + title.encode().ljust(p.GAME_NAME, b"\0") + code
    out = ROOT / folder / f"{name}.gam"
    if check and folder == "games":
        if not out.exists() or out.read_bytes() != data:
            raise SystemExit(f"GAMES_CHECK_FAIL: {out.relative_to(ROOT)} is out of date")
    else:
        out.parent.mkdir(exist_ok=True)
        out.write_bytes(data)
    print(f"{name}: {len(data)} bytes, {words[4]} of bss")
print("GAMES_CHECK_PASS" if check else "GAMES_BUILT")
