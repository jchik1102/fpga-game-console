"""Tests game loading between the kernel's code and the PC's."""
import ctypes
import random
import shutil
import sys
import unittest
import zlib
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from console import games, packets, protocol as p
from console.session import Session
from tests.kernel_library import library

ID, BEGUN, RECEIVED, ERROR, ANSWER, SIZE = range(6)


def make(code, bss=64, **changes):
    words = {"magic": p.GAME_MAGIC, "abi": p.GAME_ABI, "base": p.GAME_BASE, "size": len(code), "bss": bss,
             "entry": p.GAME_BASE, "crc": zlib.crc32(code), "zero": 0, **changes}
    return games.Game(b"".join(w.to_bytes(4, "little") for w in words.values()) + b"TEST".ljust(p.GAME_NAME, b"\0") + code)


class LossyBoard:

    def __init__(self, c, clock, chance, loss):
        self.c, self.clock, self.chance, self.loss = c, clock, chance, loss
        self.decoder, self.sequence, self.out = packets.Decoder(), 0, b""
        self.request, self.state, self.asked, self.names = 0, p.STATE_MENU, 0, None
        self.damaged = 0

    def send(self, kind, payload):
        data = bytearray(packets.encode(kind, self.sequence, payload))
        self.sequence += 1
        if kind != p.B2P_HELLO and self.chance.random() < self.loss:
            self.damaged += 1
            data[1] ^= 0x55
        self.out += bytes(data)

    def write(self, data):
        for kind, payload in self.decoder.feed(data):
            if kind in (p.P2B_LOAD_BEGIN, p.P2B_LOAD_DATA) and self.chance.random() < self.loss:
                self.damaged += 1
                continue
            if kind == p.P2B_HELLO:
                self.sequence = 0
                self.send(p.B2P_HELLO, bytes([p.PROTOCOL_VERSION, p.SCREEN_W, p.SCREEN_H, 1]))
                self.frame_end()
            elif kind == p.P2B_GAME_LIST:
                self.names = payload
            elif kind == p.P2B_LOAD_BEGIN:
                self.c.load_begin(payload, len(payload))
            elif kind == p.P2B_LOAD_DATA:
                self.c.load_data(payload, len(payload))
        return len(data)

    def frame_end(self):
        self.send(p.B2P_FRAME_END, bytes([1, 0, 0, self.state]))

    def pick(self, index):
        self.request, self.index, self.state, self.asked = self.request + 1, index, p.STATE_LOADING, 0
        self.c.load_start(self.request)

    def answer(self):
        self.c.load_answered()
        error = self.c.load_field(ERROR)
        if error:
            self.send(p.B2P_NAK, bytes([self.request, error]))
        else:
            self.send(p.B2P_ACK, bytes([self.request]) + self.c.load_field(RECEIVED).to_bytes(4, "little"))

    def read(self):
        if self.state == p.STATE_LOADING:
            if self.c.load_field(BEGUN) and self.c.load_field(RECEIVED) == self.c.load_field(SIZE) and self.c.load_finish() == 0:
                self.state = p.STATE_GAME
                self.answer()
            elif self.c.load_field(ERROR):
                self.state = p.STATE_MENU
                self.answer()
            elif self.c.load_field(ANSWER):
                self.answer()
            elif not self.c.load_field(BEGUN) and self.clock() >= self.asked:
                self.asked = self.clock() + 0.5
                self.send(p.B2P_LOAD_REQUEST, bytes([self.request, self.index]))
        if self.chance.random() < 0.3:
            self.frame_end()
        data, self.out = self.out, b""
        return data


@unittest.skipUnless(shutil.which("gcc"), "needs gcc (run in WSL)")
class LoadingTest(unittest.TestCase):
    def setUp(self):
        self.c, self.random, self.now = library(), random.Random(11), 100.0
        self.memory = (ctypes.c_ubyte * (p.GAME_MAX_BYTES + 64)).in_dll(self.c, "game_memory")

    def connect(self, listed, loss=0.0):
        self.board = LossyBoard(self.c, lambda: self.now, self.random, loss)
        self.session = Session(self.board, clock=lambda: self.now, games=listed)
        self.run_until(lambda: self.board.names is not None)

    def run_until(self, done, seconds=60):
        end = self.now + seconds
        while not done():
            self.now += 0.005
            self.session.poll()
            self.assertLess(self.now, end, "timed out")

    def in_memory(self, n):
        return bytes(memoryview(self.memory)[:n])

    def test_crc32(self):
        for n in (0, 1, 7, 4096):
            data = self.random.randbytes(n)
            self.assertEqual(self.c.crc32(0, data, n), zlib.crc32(data))

    def test_loads_every_size(self):
        sizes = [1, p.GAME_CHUNK - 1, p.GAME_CHUNK, p.GAME_CHUNK + 1, p.GAME_CHUNK * p.GAME_WINDOW, 5000, 100000]
        listed = [make(self.random.randbytes(n)) for n in sizes]
        self.connect(listed)
        self.assertEqual(self.board.names, games.names(listed))
        for i, game in enumerate(listed):
            ctypes.memset(self.memory, 0xA5, len(self.memory))
            self.board.pick(i)
            self.run_until(lambda: len(self.session.loads) == i + 1)
            self.assertEqual(self.in_memory(sizes[i] + 72), game.code + bytes(64) + b"\xa5" * 8)
            self.assertEqual((self.session.transfer, self.session.loads[-1][2]), (None, 0))
            self.board.state = p.STATE_MENU

    def test_loads_over_a_bad_link(self):
        game, damaged, resends = make(self.random.randbytes(20000)), 0, 0
        for _ in range(20):
            self.connect([game], loss=0.1)
            ctypes.memset(self.memory, 0, 20000)
            self.board.pick(0)
            self.run_until(lambda: self.session.loads)
            self.assertEqual(self.in_memory(20000), game.code)
            damaged += self.board.damaged
            resends += self.session.loads[0][2]
        self.assertGreater(damaged, 200)
        self.assertGreater(resends, 20)

    def test_bad_games_are_refused(self):
        code = self.random.randbytes(1000)
        bad = {p.LOAD_ERROR_FORMAT: [dict(magic=1)], p.LOAD_ERROR_VERSION: [dict(abi=p.GAME_ABI + 1)], p.LOAD_ERROR_CRC: [dict(crc=5)],
               p.LOAD_ERROR_BOUNDS: [dict(base=0x80000000), dict(size=0), dict(size=p.GAME_MAX_BYTES + 1), dict(size=0xFFFFFFFF),
                                     dict(bss=p.GAME_MAX_BYTES - 999), dict(bss=0xFFFFFFFF), dict(entry=p.GAME_BASE - 4),
                                     dict(entry=p.GAME_BASE + 1000), dict(entry=p.GAME_BASE + 2), dict(entry=0x80000000)]}
        for error, cases in bad.items():
            for change in cases:
                self.connect([make(code, **change)])
                self.memory[p.GAME_MAX_BYTES] = 0x77
                self.board.pick(0)
                self.run_until(lambda: self.session.load_error is not None)
                self.assertEqual(self.session.load_error, error, change)
                self.assertEqual((self.board.state, self.session.transfer, self.session.loads), (p.STATE_MENU, None, []))
                self.assertEqual(self.memory[p.GAME_MAX_BYTES], 0x77)

    def test_chunks_out_of_order(self):
        code = self.random.randbytes(3000)
        game, count = make(code), 14
        for _ in range(50):
            self.c.load_start(9)
            chunks = [bytes([9]) + n.to_bytes(2, "little") + code[n * p.GAME_CHUNK:(n + 1) * p.GAME_CHUNK] for n in range(count)]
            self.c.load_data(chunks[0], len(chunks[0]))
            self.assertEqual(self.c.load_field(RECEIVED), 0)
            self.c.load_begin(bytes([9]) + game.header, 1 + p.GAME_HEADER)
            have = 0
            while have < count:
                n = self.random.choice([have, self.random.randrange(count), 0xFFFF])
                chunk = chunks[n] if n < count else b"\x09\xff\xff" + bytes(p.GAME_CHUNK)
                action = self.random.randrange(4)
                if action == 1:
                    chunk = b"\x08" + chunk[1:]
                if action == 2:
                    chunk = chunk[:-1]
                self.c.load_data(chunk, len(chunk))
                have += action in (0, 3) and n == have
                self.assertEqual(self.c.load_field(RECEIVED), min(have * p.GAME_CHUNK, len(code)))
            self.c.load_begin(bytes([9]) + game.header, 1 + p.GAME_HEADER)
            self.assertEqual((self.c.load_finish(), self.in_memory(3000)), (0, code))

    def test_board_restarts_during_a_load(self):
        self.connect([make(self.random.randbytes(50000))])
        self.board.pick(0)
        self.run_until(lambda: self.c.load_field(RECEIVED) > 5000)
        self.board.state, self.board.request, self.board.names, self.board.sequence = p.STATE_MENU, 0, None, 0
        self.c.load_start(0)
        self.board.send(p.B2P_HELLO, bytes([p.PROTOCOL_VERSION, p.SCREEN_W, p.SCREEN_H, 1]))
        self.run_until(lambda: self.board.names is not None)
        self.assertIsNone(self.session.transfer)
        self.board.pick(0)
        self.run_until(lambda: self.session.loads)

    def test_game_files(self):
        good, problems = games.find(ROOT / "games")
        self.assertEqual(([g.name for g in good], problems), (["BLACKJACK", "BREAKOUT", "3D MAZE", "MINESWEEPER", "SNAKE", "AI PLAYS SNAKE", "TEST CARD", "TETRIS"], []))
        whole = good[1].header + good[1].code
        self.assertEqual(games.Game(whole[:-1]).problem(), "damaged")
        self.assertEqual(games.Game(b"x" * 20).problem(), "not a game file")
        self.assertEqual(games.Game(b"").problem(), "not a game file")


if __name__ == "__main__":
    unittest.main()
