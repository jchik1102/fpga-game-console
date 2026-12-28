"""Tests the link measurement tool against a fake board."""
import random
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))
import link_test as tool


class FakeBoard:

    def __init__(self, corrupt_out=None, corrupt_in=None):
        self.inbox, self.outbox = bytearray(), bytearray()
        self.corrupt_out, self.corrupt_in = corrupt_out, corrupt_in
        self.random = random.Random(1)

    def write(self, data):
        taken = self.random.randint(0, len(data))
        self.inbox += data[:taken]
        self.step()
        return taken

    def write_all(self, data):
        while data:
            data = data[self.write(data):]

    def flush(self):
        pass

    def read(self, limit=65536):
        count = min(limit, self.random.randint(0, 3000), len(self.outbox))
        data, self.outbox = bytes(self.outbox[:count]), self.outbox[count:]
        return data

    def step(self):
        while len(self.inbox) >= 5:
            op, n = self.inbox[:1], int.from_bytes(self.inbox[1:5], "little")
            size = n if op in (b"K", b"E") else 0
            if len(self.inbox) < 5 + size:
                return
            body, self.inbox = bytearray(self.inbox[5:5 + size]), self.inbox[5 + size:]
            if op == b"I":
                self.outbox += b"iLNK" + bytes([1, 6, 6, 0])
            elif op == b"S":
                data = bytearray(tool.pattern(n))
                if self.corrupt_out is not None and n > self.corrupt_out:
                    data[self.corrupt_out] ^= 1
                self.outbox += data
            elif op == b"E":
                self.outbox += body
            else:
                if self.corrupt_in is not None and n > self.corrupt_in:
                    body[self.corrupt_in] ^= 1
                errors = sum(a != b for a, b in zip(body, tool.pattern(n)))
                self.outbox += b"k" + b"".join(v.to_bytes(4, "little") for v in (n, errors, 50_000_000))


class LinkToolTest(unittest.TestCase):
    def test_pattern_matches_rtl(self):
        self.assertEqual(sum(tool.pattern(2000)), 260022)

    def test_clean_link(self):
        board, want = FakeBoard(), tool.pattern(50000)
        self.assertEqual(tool.info(board), (1, 6, 6))
        self.assertEqual(tool.source(board, want)[1:], (0, 256))
        self.assertEqual(tool.sink(board, want)[1:], (0, 1.0))
        self.assertEqual(tool.round_trips(FakeBoard(), 20, 8)[0] >= 0, True)

    def test_echo_waits_for_the_window(self):
        class Echo(FakeBoard):
            def step(self):
                if len(self.inbox) >= 5:
                    self.outbox += self.inbox[5:]
                    self.inbox = self.inbox[:5]
                assert len(self.outbox) <= 64
        self.assertEqual(tool.echo(Echo(), tool.pattern(5000), 64), 0)

    def test_errors_are_counted(self):
        want = tool.pattern(5000)
        self.assertEqual(tool.source(FakeBoard(corrupt_out=77), want)[1], 1)
        self.assertEqual(tool.sink(FakeBoard(corrupt_in=99), want)[1], 1)
        self.assertGreater(tool.compare(want[:100] + want[101:], want), 1000)

    def test_gate(self):
        self.assertIn("all games", tool.verdict(20, 50, 0))
        self.assertIn("LIMITED", tool.verdict(19.9, 10, 0))
        self.assertIn("LIMITED", tool.verdict(5, 10, 0))
        for case in ((4.9, 10, 0), (100, 10, 1), (100, 51, 0)):
            self.assertTrue(tool.verdict(*case).startswith("STOP"))


if __name__ == "__main__":
    unittest.main()
