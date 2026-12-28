"""Measures the USB link with the link test image."""
import argparse
import hashlib
import statistics
import subprocess
import sys
import time
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from console.links.jtag_atlantic import JtagAtlantic, LinkError

QUARTUS = Path(r"C:\intelFPGA_lite\24.1std\quartus")
CABLE = "USB-Blaster [USB-0]"


def pattern(count):
    state, out = 0x1BADF00D, bytearray(count)
    for i in range(count):
        out[i] = state & 0xFF
        state ^= (state << 13) & 0xFFFFFFFF
        state ^= state >> 17
        state ^= (state << 5) & 0xFFFFFFFF
    return bytes(out)


def command(op, count=0):
    return op + count.to_bytes(4, "little")


def read_exactly(link, count, timeout=10.0):
    data = bytearray()
    deadline = time.perf_counter() + timeout
    while len(data) < count:
        part = link.read(count - len(data))
        if part:
            data += part
            deadline = time.perf_counter() + timeout
        elif time.perf_counter() > deadline:
            raise LinkError(f"read timed out with {len(data)} of {count} bytes")
        else:
            time.sleep(0)
    return bytes(data)


def compare(got, want):
    if got == want:
        return 0
    return sum(a != b for a, b in zip(got, want)) + abs(len(got) - len(want))


def drain(link, quiet=0.3):
    last, count = time.perf_counter(), 0
    while time.perf_counter() - last < quiet:
        part = link.read()
        if part:
            last, count = time.perf_counter(), count + len(part)
    return count


def info(link):
    link.write_all(command(b"I"))
    reply = read_exactly(link, 8)
    if reply[:4] != b"iLNK":
        raise LinkError(f"unexpected reply {reply!r}; is the link_test image loaded?")
    return reply[4], reply[5], reply[6]


def source(link, want):
    start = time.perf_counter()
    link.write_all(command(b"S", len(want)))
    got = read_exactly(link, len(want))
    return time.perf_counter() - start, compare(got, want), len(set(got))


def sink(link, data):
    start = time.perf_counter()
    link.write_all(command(b"K", len(data)) + data)
    reply = read_exactly(link, 13, timeout=10 + len(data) / 1000)
    seconds = time.perf_counter() - start
    received, errors, cycles = (int.from_bytes(reply[i:i + 4], "little") for i in (1, 5, 9))
    if reply[:1] != b"k" or received != len(data):
        raise LinkError(f"bad sink reply {reply!r}")
    return seconds, errors, cycles / 50e6


def echo(link, data, window):
    link.write_all(command(b"E", len(data)))
    sent, got = 0, bytearray()
    deadline = time.perf_counter() + 10
    while len(got) < len(data):
        room = min(window - (sent - len(got)), len(data) - sent)
        if room > 0:
            sent += link.write(data[sent:sent + room])
        part = link.read()
        if part:
            got += part
            deadline = time.perf_counter() + 10
        elif time.perf_counter() > deadline:
            raise LinkError(f"echo timed out with {len(got)} of {len(data)} bytes")
    return compare(bytes(got), data)


def round_trips(link, count, size, flush=False):
    samples = []
    for i in range(count):
        data = bytes((i + j) & 0xFF for j in range(size))
        start = time.perf_counter()
        link.write_all(command(b"E", size) + data)
        if flush:
            link.flush()
        got = read_exactly(link, size)
        samples.append((time.perf_counter() - start) * 1000)
        if got != data:
            raise LinkError(f"round trip {i} returned wrong data")
    samples.sort()
    return statistics.median(samples), samples[int(0.95 * count)], samples[-1]


def verdict(rate, median_ms, errors):
    if errors or rate < 5:
        return "STOP: under 5 KB/s or bytes corrupted"
    if rate >= 20 and median_ms <= 50:
        return "GO: all games"
    if rate >= 20:
        return "STOP: rate is enough for all games but the round trip is over 50 ms (not covered by the table)"
    return "GO, LIMITED: Snake and turn-based games"


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--fifo", type=int, default=6, help="log2 of the FIFO depth of the image")
    parser.add_argument("--megabytes", type=int, default=1)
    parser.add_argument("--no-program", action="store_true")
    args = parser.parse_args()
    sof = ROOT / f"build/link_test_f{args.fifo}/output_files/link_test_f{args.fifo}.sof"
    lines = []

    def say(text):
        lines.append(text)
        print(text, flush=True)

    def git(*words):
        return subprocess.run(["git", "-C", str(ROOT), *words], capture_output=True, text=True).stdout.strip()

    dirty = " (+ uncommitted changes)" if git("status", "--porcelain", "--", "rtl", "fpga", "scripts", "console") else ""
    say("link_test: DE10-Lite (10M50DAF484C7G), JTAG UART over the USB-Blaster, jtag_atlantic.dll")
    say(f"date: {datetime.now().astimezone().isoformat(timespec='seconds')}")
    say(f"commit: {git('rev-parse', 'HEAD')}{dirty}")
    say(f"image: {sof.relative_to(ROOT).as_posix()}")
    say(f"image_sha256: {hashlib.sha256(sof.read_bytes()).hexdigest()}")
    ok = False
    try:
        if not args.no_program:
            run = subprocess.run([str(QUARTUS / "bin64/quartus_pgm.exe"), "-c", CABLE, "-m", "JTAG", "-o", f"p;{sof}"],
                                 capture_output=True, text=True, timeout=120)
            if run.returncode:
                raise LinkError("programming failed; is the board connected and powered?\n" + run.stdout[-800:])
            say("programmed: yes")
        total = args.megabytes * 1024 * 1024
        want = pattern(total)
        with JtagAtlantic(QUARTUS) as link:
            say(f"stale bytes discarded: {drain(link)}")
            version, wr, rd = info(link)
            say(f"engine version {version}, FIFO to PC {1 << wr} bytes, FIFO from PC {1 << rd} bytes")
            if wr != args.fifo:
                raise LinkError("the image on the board has a different FIFO depth")
            probe = want[:65536]
            out, bad_out, _ = source(link, probe)
            back, bad_back, _ = sink(link, probe)
            say(f"probe 65536 bytes: board to PC {65.536 / out:.1f} KB/s, {bad_out} errors; "
                f"PC to board {65.536 / back:.1f} KB/s, {bad_back} errors")
            seconds, errors, values = source(link, want)
            rate = total / seconds / 1000
            say(f"board to PC: {total} bytes in {seconds:.3f} s, {rate:.1f} KB/s, {errors} errors, {values} of 256 byte values seen")
            seconds, sink_errors, board = sink(link, want)
            say(f"PC to board: {total} bytes in {seconds:.3f} s, {total / seconds / 1000:.1f} KB/s, {sink_errors} errors "
                f"(first to last byte on the board's clock: {board:.3f} s)")
            echo_errors = echo(link, probe, 1 << wr)
            say(f"echo: {len(probe)} bytes, at most {1 << wr} outstanding, {echo_errors} errors")
            median, p95, worst = round_trips(link, 200, 8)
            say(f"round trip, 13 bytes out and 8 back, 200 samples: median {median:.2f} ms, 95th percentile {p95:.2f} ms, max {worst:.2f} ms")
            slow = round_trips(link, 200, 8, flush=True)
            say(f"  same, calling the library's flush() after each write: median {slow[0]:.2f} ms, 95th percentile {slow[1]:.2f} ms, max {slow[2]:.2f} ms")
        bad = bad_out + bad_back + errors + sink_errors + echo_errors + (values != 256)
        say(f"decision: {verdict(rate, median, bad)}")
        ok = bad == 0
    except (LinkError, subprocess.TimeoutExpired) as problem:
        say(f"error: {problem}")
    say("LINK_TEST_DONE" if ok else "LINK_TEST_FAILED")
    if any(line.startswith("programmed") for line in lines) or args.no_program:
        log = ROOT / f"results/board/link_f{args.fifo}.log"
        log.parent.mkdir(parents=True, exist_ok=True)
        log.write_text("\n".join(lines) + "\n", encoding="utf-8", newline="\n")
        print(f"log: {log}")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
