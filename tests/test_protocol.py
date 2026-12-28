"""Compares the kernel's packet and drawing code with the PC's."""
import ctypes
import random
import shutil
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from console import packets, protocol as p
from console.screen import TILES, Screen
from console.session import Session
from tests.kernel_library import library

FB = p.SCREEN_W * p.SCREEN_H // 2


@unittest.skipUnless(shutil.which("gcc"), "needs gcc (run in WSL)")
class KernelCode(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.c = library()

    def setUp(self):
        self.random = random.Random(7)

    def payload(self):
        zero = self.random.choice([0, 0.1, 0.9, 1])
        return bytes(0 if self.random.random() < zero else self.random.randrange(256) for _ in range(self.random.randint(0, p.MAX_PAYLOAD)))

    def c_encode(self, kind, sequence, payload):
        raw = ctypes.create_string_buffer(bytes(2) + payload, p.MAX_PAYLOAD + 4)
        out = ctypes.create_string_buffer(p.MAX_PAYLOAD + 6)
        size = self.c.packet_encode(raw, kind, sequence, len(payload), out)
        return out.raw[:size]

    def test_packets_are_the_same_both_ways(self):
        for i in range(3000):
            payload, kind = self.payload(), self.random.randrange(256)
            encoded = packets.encode(kind, i, payload)
            self.assertEqual(self.c_encode(kind, i & 255, payload), encoded)
            self.assertEqual(encoded.count(0), 1)
            decoder = packets.Decoder()
            self.assertEqual(decoder.feed(encoded), [(kind, payload)])
            buffer = ctypes.create_string_buffer(encoded[:-1], len(encoded))
            self.assertEqual(self.c.packet_decode(buffer, len(encoded) - 1), len(payload))
            self.assertEqual(buffer.raw[:len(payload) + 2], bytes([kind, i & 255]) + payload)

    def test_damage_is_detected_by_both(self):
        for i in range(3000):
            encoded = bytearray(packets.encode(2, i, self.payload()))[:-1]
            action = self.random.randrange(3)
            at = self.random.randrange(len(encoded))
            if action == 0:
                encoded[at] ^= 1 << self.random.randrange(8)
            elif action == 1:
                del encoded[at]
            else:
                encoded.insert(at, self.random.randrange(1, 256))
            decoder = packets.Decoder()
            got = decoder.feed(bytes(encoded) + b"\0")
            buffer = ctypes.create_string_buffer(bytes(encoded), len(encoded) + 1)
            size = self.c.packet_decode(buffer, len(encoded))
            if 0 not in encoded:
                self.assertEqual((got, size), ([], -1))
            self.assertEqual(got, [])

    def test_random_bytes_never_break_the_c_decoder(self):
        for _ in range(20000):
            n = self.random.randint(0, p.MAX_PAYLOAD + 6)
            buffer = ctypes.create_string_buffer(self.random.randbytes(n) + b"\xa5" * 8, n + 8)
            self.assertLessEqual(self.c.packet_decode(buffer, n), max(n - 4, -1))
            self.assertEqual(buffer.raw[n:], b"\xa5" * 8)

    def test_tiles(self):
        out = ctypes.create_string_buffer(34)
        for colours, size in ((1, 3), (2, 11), (16, 34)):
            chosen = self.random.sample(range(16), colours)
            pixels = [self.random.choice(chosen) for _ in range(2 * FB)]
            fb = bytes(a | b << 4 for a, b in zip(pixels[::2], pixels[1::2]))
            screen, buffer = Screen(), ctypes.create_string_buffer(fb, FB)
            for tile in range(TILES):
                used = self.c.tile_encode(buffer, tile, out)
                self.assertEqual(used, size)
                self.assertEqual(screen.apply(out.raw[:used]), 1)
            self.assertEqual(screen.framebuffer(), fb)
            self.assertEqual(screen.crc(), self.c.crc16(0xFFFF, buffer, FB))

    def test_drawing_is_clipped(self):
        fb = (ctypes.c_ubyte * FB).in_dll(self.c, "framebuffer")
        want = bytearray(2 * FB)
        self.c.clear(0)
        for _ in range(400):
            x, y, w, h = (self.random.randint(-60, 200) for _ in range(4))
            colour = self.random.randrange(16)
            self.c.rect(x, y, w, h, colour)
            for row in range(max(y, 0), min(y + h, p.SCREEN_H)):
                a, b = max(x, 0), min(x + w, p.SCREEN_W)
                if b > a:
                    want[row * p.SCREEN_W + a:row * p.SCREEN_W + b] = bytes([colour]) * (b - a)
            self.assertEqual(bytes(fb), bytes(a | b << 4 for a, b in zip(want[::2], want[1::2])))
        for _ in range(400):
            x, y, w, h = self.random.randint(-20, 170), self.random.randint(-20, 130), self.random.randint(0, 16), self.random.randint(0, 16)
            art = bytes(self.random.randrange(4) for _ in range(w * h))
            self.c.sprite(x, y, w, h, art, 2)
            for i, colour in enumerate(art):
                px, py = x + i % w, y + i // w
                if colour != 2 and 0 <= px < p.SCREEN_W and 0 <= py < p.SCREEN_H:
                    want[py * p.SCREEN_W + px] = colour
            self.assertEqual(bytes(fb), bytes(a | b << 4 for a, b in zip(want[::2], want[1::2])))
        for value, shown in ((0, b"    0"), (7, b"    7"), (12345, b"12345"), (1234567, b"34567")):
            self.c.number(8, 8, value, 5, 7, 1)
            drawn = bytes(fb)
            self.c.text(8, 8, shown, 7, 1)
            self.assertEqual(bytes(fb), drawn)
        for x, y in ((-4, -4), (157, 117), (-100, 5), (5, 300)):
            self.c.text(x, y, b"Edge\x01\xff", 7, 1)


class Board:

    def __init__(self):
        self.decoder, self.sequence, self.out, self.got = packets.Decoder(), 0, b"", []
        self.writes = 0

    def write(self, data):
        for kind, payload in self.decoder.feed(data[:7]):
            self.got.append((kind, payload))
            if kind == p.P2B_HELLO:
                self.sequence = 0
                self.out += b"\0" + self.packet(p.B2P_HELLO, bytes([p.PROTOCOL_VERSION, p.SCREEN_W, p.SCREEN_H, 1]))
        self.writes += 1
        return min(len(data), 7)

    def packet(self, kind, payload):
        self.sequence += 1
        return packets.encode(kind, self.sequence - 1, payload)

    def read(self):
        data, self.out = self.out, b""
        return data


class SessionTest(unittest.TestCase):
    def setUp(self):
        self.now = 100.0
        self.board = Board()
        self.session = Session(self.board, clock=lambda: self.now)

    def run_for(self, seconds):
        for _ in range(int(seconds * 100)):
            self.now += 0.01
            self.session.poll()

    def kinds(self):
        return [k for k, _ in self.board.got]

    def test_connects_and_repeats_keys(self):
        self.board.out = b"\x05junk from before"
        self.run_for(0.2)
        self.assertIsNotNone(self.session.hello)
        self.session.set_keys(p.KEY_LEFT)
        self.run_for(1)
        self.assertEqual(self.kinds().count(p.P2B_HELLO), 1)
        self.assertGreaterEqual(self.board.got.count((p.P2B_KEYS, bytes([p.KEY_LEFT]))), 4)
        self.assertNotIn(p.P2B_REFRESH, self.kinds())

    def test_keeps_writing_when_idle(self):
        self.run_for(0.5)
        writes, packets_seen = self.board.writes, len(self.board.got)
        self.run_for(1)
        self.assertGreaterEqual(self.board.writes - writes, 95)
        self.assertLessEqual(len(self.board.got) - packets_seen, 5)
        self.assertEqual(self.board.decoder.bad, 0)

    def test_board_restarts_mid_session(self):
        self.run_for(0.2)
        self.board.packet(p.B2P_LOG, b"")
        self.board.sequence = 0
        self.board.out += b"\x07cut off\0" + self.board.packet(p.B2P_HELLO, bytes([p.PROTOCOL_VERSION, p.SCREEN_W, p.SCREEN_H, 1]))
        self.board.out += self.board.packet(p.B2P_FRAME_END, bytes([1, 0, 0, p.STATE_MENU]))
        self.run_for(1)
        self.assertEqual((self.session.frame, self.session.error), (1, None))
        self.assertNotIn(p.P2B_REFRESH, self.kinds())

    def test_refresh_after_loss_or_damage(self):
        self.run_for(0.2)
        self.board.packet(p.B2P_LOG, b"never arrives")
        self.board.out += self.board.packet(p.B2P_FRAME_END, bytes([1, 0, 0, p.STATE_MENU]))
        self.run_for(1)
        self.assertEqual((self.session.decoder.lost, self.kinds().count(p.P2B_REFRESH)), (1, 1))
        damaged = bytearray(self.board.packet(p.B2P_FRAME_END, bytes([2, 0, 0, p.STATE_MENU])))
        damaged[3] ^= 0x10
        self.board.out += bytes(damaged)
        self.run_for(1)
        self.assertEqual(self.kinds().count(p.P2B_REFRESH), 2)

    def test_frames_keys_and_picture(self):
        self.run_for(0.2)
        tile = (21 | p.TILE_SOLID << 14).to_bytes(2, "little") + bytes([p.LIME])
        self.board.out += self.board.packet(p.B2P_TILES, tile) + self.board.packet(p.B2P_FRAME_END, bytes([0x34, 0x12, 5, p.STATE_GAME]))
        self.run_for(0.1)
        self.assertEqual((self.session.frame, self.session.frame_keys, self.session.state), (0x1234, 5, p.STATE_GAME))
        self.assertEqual([i for i, v in enumerate(self.session.screen.pixels) if v][:9],
                         [8 * 160 + x for x in range(8, 16)] + [9 * 160 + 8])


if __name__ == "__main__":
    unittest.main()
