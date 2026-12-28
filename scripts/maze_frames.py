"""Measures how many bytes the maze's pictures need on the link."""
import ctypes
import statistics
import struct
import sys
import zlib
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from console import protocol as p
from console.screen import RGB
from tests import test_maze

FB, TILES, TICKS = 9600, 300, 2


def png(path, pixels, scale=4):
    rows = b"".join(b"\0" + b"".join(RGB[v] * scale for v in pixels[y * 160:(y + 1) * 160]) for y in range(120) for _ in range(scale))
    def chunk(kind, data): return struct.pack(">I", len(data)) + kind + data + struct.pack(">I", zlib.crc32(kind + data))
    path.write_bytes(b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", 160 * scale, 120 * scale, 8, 2, 0, 0, 0))
                     + chunk(b"IDAT", zlib.compress(rows)) + chunk(b"IEND", b""))


test_maze.MazeTest.setUpClass()
c, fb = test_maze.MazeTest.c, test_maze.MazeTest.fb
c.maze_spin.restype = c.maze_skip.restype = None
c.maze_pixels.restype = ctypes.c_int
c.tile_encode.restype = ctypes.c_uint
out = (ctypes.c_ubyte * 40)()
folder = ROOT / "build/maze"
folder.mkdir(parents=True, exist_ok=True)
sizes, kinds, triangles, pixels, shots = [], [0, 0, 0], [], [], 0
for seed in (100, 101, 102):
    c.maze_start(seed)
    c.maze_update(p.KEY_ENTER, p.KEY_ENTER)
    maze, before, frame = test_maze.Maze(seed), bytes(fb), 0
    while maze.mode == 1:
        keys = test_maze.walker(maze)
        c.maze_skip(TICKS - 1)
        c.maze_update(keys, 0)
        for _ in range(TICKS):
            if maze.mode == 1:
                maze.tick(keys)
        now, used = bytes(fb), 0
        if maze.mode != 1:
            break
        for tile in range(TILES):
            at = tile // 20 * 640 + tile % 20 * 4
            if any(now[at + 80 * y:at + 80 * y + 4] != before[at + 80 * y:at + 80 * y + 4] for y in range(8)):
                size = c.tile_encode(fb, tile, out)
                kinds[(3, 11, 34).index(size)] += 1
                used += size
        before = now
        sizes.append(used + 6 * (used // 210 + 1) + 10)
        pixels.append(c.maze_pixels())
        triangles.append(c.maze_view(maze.x, maze.y, maze.angle))
        if seed == 100 and frame % 60 == 20 and shots < 8:
            png(folder / f"view{shots}.png", [v for b in now for v in (b & 15, b >> 4)])
            shots += 1
        frame += 1
sizes.sort()
lines = [f"maze_frames: {len(sizes)} pictures, three mazes of three levels each, {TICKS} ticks apart",
         f"bytes per picture with packets: mean {statistics.mean(sizes):.0f}, median {sizes[len(sizes) // 2]}, 95% below {sizes[len(sizes) * 95 // 100]}, most {sizes[-1]}",
         f"changed tiles: {kinds[0] / len(sizes):.0f} one colour, {kinds[1] / len(sizes):.0f} two colours, {kinds[2] / len(sizes):.0f} raw per picture",
         f"triangles per picture: mean {statistics.mean(triangles):.0f}, most {max(triangles)}",
         f"pixels drawn per picture: mean {statistics.mean(pixels):.0f}, most {max(pixels)}"]
(ROOT / "results/sim/maze_frames.log").write_text("\n".join(lines) + "\n", newline="\n")
print("\n".join(lines))
