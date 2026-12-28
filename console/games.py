"""Reads the game files that the PC sends to the board."""
import zlib
from pathlib import Path

from . import protocol as p

FOLDER = Path(__file__).resolve().parent.parent / "games"


class Game:
    def __init__(self, data):
        self.header, self.code = data[:p.GAME_HEADER], data[p.GAME_HEADER:]
        self.name = self.header[32:].split(b"\0")[0].decode("ascii", "replace")

    def problem(self):
        words = [int.from_bytes(self.header[i:i + 4], "little") for i in range(0, 32, 4)]
        if len(self.header) != p.GAME_HEADER or words[0] != p.GAME_MAGIC:
            return "not a game file"
        if words[3] != len(self.code) or words[6] != zlib.crc32(self.code):
            return "damaged"
        return None


def find(folder=FOLDER):
    games, problems = [], []
    for path in sorted(Path(folder).glob("*.gam")):
        game = Game(path.read_bytes())
        if game.problem():
            problems.append(f"{path.name}: {game.problem()}")
        else:
            games.append(game)
    if len(games) > p.GAME_MAX_LISTED:
        problems.append(f"only the first {p.GAME_MAX_LISTED} of {len(games)} games are listed")
    return games[:p.GAME_MAX_LISTED], problems


def names(games):
    return b"".join(g.name.encode("ascii", "replace")[:p.GAME_NAME - 1].ljust(p.GAME_NAME, b"\0") for g in games)
