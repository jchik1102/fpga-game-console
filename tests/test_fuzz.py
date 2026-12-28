"""Sends random packets into both ends of the link."""
import random
import shutil
import subprocess
import tempfile
import unittest
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from console import packets, protocol as p
from console.session import Session

ROOT = Path(__file__).resolve().parent.parent
BUGS = {
    "long packet stored": ("link.c", "if (length < sizeof packet) packet", "packet"),
    "too many games listed": ("link.c", "count > GAME_MAX_LISTED || ", ""),
    "name not ended": ("link.c", "i % GAME_NAME == GAME_NAME - 1 ? 0 : (char)payload[i]", "(char)payload[i]"),
    "wrong key packet size": ("link.c", "if (size == 1) set_keys(packet[2]); break;", "break;"),
    "game size not checked": ("load.c", "size > GAME_MAX_BYTES || ", ""),
    "bss size not checked": ("load.c", "bss > GAME_MAX_BYTES - size ||", ""),
    "entry not checked": ("load.c", "entry - GAME_BASE >= size || ", ""),
    "chunk size not checked": ("load.c", " || count != (left < GAME_CHUNK ? left : GAME_CHUNK)", ""),
    "COBS length not checked": ("codec.c", "code == 0 || in + code - 1 > n", "code == 0"),
}


@unittest.skipUnless(shutil.which("gcc"), "needs gcc (run in WSL)")
class KernelFuzz(unittest.TestCase):
    def build(self, folder, bug=None):
        folder = Path(folder)
        shutil.copytree(ROOT / "sw", folder / "sw")
        (folder / "tests").mkdir()
        shutil.copy(ROOT / "tests/fuzz_link.c", folder / "tests")
        if bug:
            path = folder / "sw/kernel" / bug[0]
            text = path.read_text()
            self.assertEqual(text.count(bug[1]), 1, bug)
            path.write_text(text.replace(bug[1], bug[2]))
        subprocess.run(["gcc", "-O1", "-g", "-w", "-fsanitize=address,undefined", "-fno-sanitize-recover", "-fno-strict-aliasing",
                        f"-I{ROOT.parent / 'riscv-soc/sw'}", str(folder / "tests/fuzz_link.c"), "-o", str(folder / "fuzz")], check=True)
        return folder / "fuzz"

    def test_random_packets(self):
        with tempfile.TemporaryDirectory() as folder, ThreadPoolExecutor(4) as pool:
            program = self.build(folder)
            runs = list(pool.map(lambda seed: subprocess.run([program, str(seed), "60000"], capture_output=True, text=True), range(1, 9)))
        for run in runs:
            self.assertEqual(run.returncode, 0, run.stdout + run.stderr[:3000])
            print(run.stdout.strip())

    def test_injected_bugs_are_caught(self):
        def attempt(bug):
            with tempfile.TemporaryDirectory() as folder:
                run = subprocess.run([self.build(folder, bug), "1", "60000"], capture_output=True, text=True)
                return run.returncode
        with ThreadPoolExecutor(4) as pool:
            for name, code in zip(BUGS, pool.map(attempt, BUGS.values())):
                with self.subTest(name):
                    self.assertNotEqual(code, 0)
        print(f"kernel fuzz: {len(BUGS)} injected bugs tried")


class NoisyLink:
    def __init__(self):
        self.data = b""

    def read(self):
        data, self.data = self.data, b""
        return data

    def write(self, data):
        return len(data)


class SessionFuzz(unittest.TestCase):
    def test_random_packets(self):
        chance, now, applied = random.Random(5), 0.0, 0
        for run in range(30):
            link = NoisyLink()
            session = Session(link, clock=lambda: now)
            for i in range(1500):
                kind = chance.choice([*range(1, 9), chance.randrange(256)])
                n = chance.choice([0, 1, 2, 3, 4, 5, 6, chance.randint(0, p.MAX_PAYLOAD)])
                payload = chance.randbytes(n)
                if kind == p.B2P_HELLO and chance.random() < 0.7:
                    payload = bytes([p.PROTOCOL_VERSION, p.SCREEN_W, p.SCREEN_H, 1])
                data = bytearray(packets.encode(kind, i, payload))
                if chance.random() < 0.15:
                    data[chance.randrange(len(data))] ^= 1 << chance.randrange(8)
                if chance.random() < 0.05:
                    data += chance.randbytes(chance.randint(0, 600))
                link.data += bytes(data)
                now += 0.01
                session.poll()
                applied += session.frames > 0
            link.data = b"\0" + packets.encode(p.B2P_HELLO, 0, bytes([p.PROTOCOL_VERSION, p.SCREEN_W, p.SCREEN_H, 1]))
            session.error = None
            link.data += packets.encode(p.B2P_FRAME_END, 1, bytes([7, 0, 3, p.STATE_MENU]))
            session.poll()
            self.assertEqual((session.error, session.frame, session.frame_keys, session.state), (None, 7, 3, p.STATE_MENU))
        self.assertGreater(applied, 1000)


if __name__ == "__main__":
    unittest.main()
