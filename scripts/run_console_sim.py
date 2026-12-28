"""Simulates the whole console in XSim with a scripted PC and checks every picture."""
import json
import os
import re
import shutil
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from console import packets, protocol as p
from console.games import Game, names
from console.screen import Screen

SOC = ROOT.parent / "riscv-soc"
VIVADO = Path(r"C:\AMDDesignTools\2025.2\Vivado\bin")
OUT = ROOT / "build" / os.environ.get("CONSOLE_SIM_FOLDER", "xsim_console")
SOC_RTL = """soc/platform_pkg soc/soc_pkg core/core_pkg core/decoder core/alu core/load_store core/regfile core/mul_iter
core/div_iter core/muldiv_unit core/csr_file core/core_multicycle core/core_pipeline soc/bus_arbiter soc/bus_decoder
soc/mmio_bus peripherals/uart peripherals/jtag_uart_mmio peripherals/timer peripherals/perf_counters peripherals/irq_ctrl
memory/cache memory/cache_regs soc/burst_arbiter memory/onchip_ram memory/sdram_ctrl memory/boot_rom soc/cpu_soc""".split()


LISTED = ["games/snake.gam", "games/testcard.gam", "build/games/crash.gam", "build/games/hang.gam", "games/snake_ai.gam"]
SNAKE, TESTCARD, CRASH, HANG, SNAKE_AI = range(5)
GPU = "--gpu" in sys.argv
if GPU:
    OUT = OUT.with_name(OUT.name + "_gpu")
SCENARIOS = ["keys", "hang", "resume", "reset", "play", "switch", "trap", "stuck", "badload", "midload"] + (["maze", "mazestop", "bench"] if GPU else ["tensor", "mazesoft", "bench"])


LONG = ("tensor", "maze", "mazestop", "mazesoft", "bench")


def script(scenario):
    games = [Game((ROOT / path).read_bytes()) for path in LISTED]
    if scenario == "tensor":
        games = games[SNAKE_AI:]
    if scenario in LONG and scenario != "tensor":
        games = [Game((ROOT / ("build/games/bench_short.gam" if scenario == "bench" else "games/maze.gam")).read_bytes())]
    sequence = request = selected = 0
    lines = []
    want = {"keys": [0], "requests": [], "ran": 0, "naks": [], "logs": [], "hellos": 1, "bad": 0, "cut": 0, "losses": 0}

    def wait(frames):
        lines.append(f"W {int(frames * 100000):x}")

    def send(kind, payload=b"", damage=False):
        nonlocal sequence
        data = bytearray(packets.encode(kind, sequence, payload))
        sequence += 1
        if damage:
            data[2] ^= 0x40
        lines.extend(f"B {b:x}" for b in data)

    def hello():
        lines.append("B 0")
        send(p.P2B_HELLO, bytes([p.PROTOCOL_VERSION]))
        wait(8)
        send(p.P2B_GAME_LIST, names(games))
        wait(3)

    def keys(value, frames=2.0):
        send(p.P2B_KEYS, bytes([value]))
        wait(frames)
        if want["keys"][-1] != value:
            want["keys"].append(value)

    def tap(value):
        keys(value, 4)
        keys(0, 4)

    def pick(index):
        nonlocal selected, request
        while selected != index:
            step = 1 if index > selected else -1
            tap(p.KEY_DOWN if step > 0 else p.KEY_UP)
            selected += step
        request += 1
        want["requests"].append((request, index))
        tap(p.KEY_ENTER)

    def transfer(game, chunks=None, damage=None):
        send(p.P2B_LOAD_BEGIN, bytes([request]) + game.header)
        for n in chunks if chunks is not None else range((len(game.code) + p.GAME_CHUNK - 1) // p.GAME_CHUNK):
            data = game.code[n * p.GAME_CHUNK:(n + 1) * p.GAME_CHUNK]
            send(p.P2B_LOAD_DATA, bytes([request]) + n.to_bytes(2, "little") + data, n == damage)

    def load(index):
        pick(index)
        transfer(games[index])
        want["ran"] += 1
        wait(10)

    lines.append("R c8")
    wait(2)
    hello()
    if scenario in ("keys", "hang", "resume", "reset"):
        load(TESTCARD)
    if scenario == "keys":
        for held in (p.KEY_UP | p.KEY_ENTER, p.KEY_LEFT | p.KEY_SPACE, 0):
            keys(held)
        send(p.P2B_KEYS, bytes([0x7F]), damage=True)
        lines.extend(f"B {1 + i % 255:x}" for i in range(400))
        lines.append("B 0")
        want["bad"] = 2
        send(p.P2B_REFRESH)
        wait(8)
    elif scenario == "reset":
        lines.append("K 64")
        wait(2)
        keys(p.KEY_UP, 8)
        want["hellos"] = 2
    elif scenario in ("hang", "resume"):
        send(p.P2B_REFRESH)
        lines.append("R 0")
        wait(8)
        lines.append("R c8")
        wait(1)
        want.update(hellos=2, cut=1, losses=1)
        if scenario == "hang":
            hello()
        else:
            keys(p.KEY_UP, 8)
    elif scenario == "play":
        load(SNAKE)
        keys(p.KEY_ENTER, 7)
        keys(0, 9)
        tap(p.KEY_UP)
        tap(p.KEY_LEFT)
        wait(10)
        keys(p.KEY_ESC, 8)
        keys(0)
    elif scenario == "switch":
        load(TESTCARD)
        tap(p.KEY_SPACE)
        keys(p.KEY_ESC, 8)
        keys(0)
        load(SNAKE)
        keys(p.KEY_ENTER, 7)
        keys(0)
    elif scenario == "trap":
        load(CRASH)
        keys(p.KEY_ENTER, 9)
        keys(0)
        want["logs"].append(r"GAME trap, cause 0[57] pc 901[0-9a-f]{5} addr 0{15}8")
        load(TESTCARD)
    elif scenario == "stuck":
        load(HANG)
        send(p.P2B_REFRESH)
        keys(p.KEY_ENTER, 14)
        keys(0)
        want["logs"].append(r"GAME hung, pc 901[0-9a-f]{5}")
        load(HANG)
        keys(p.KEY_ENTER, 1.5)
        want["keys"].pop()
        keys(p.KEY_ESC, 8)
        keys(0)
    elif scenario == "badload":
        pick(SNAKE)
        transfer(games[SNAKE], damage=2)
        want["bad"] = 1
        wait(3)
        transfer(games[SNAKE], range(1, (len(games[SNAKE].code) + p.GAME_CHUNK - 1) // p.GAME_CHUNK))
        want["ran"] += 1
        wait(10)
        keys(p.KEY_ESC, 8)
        keys(0)
        pick(TESTCARD)
        code = bytearray(games[TESTCARD].code)
        code[700] ^= 1
        broken = Game(games[TESTCARD].header + bytes(code))
        transfer(broken)
        want["naks"].append((request, p.LOAD_ERROR_CRC))
        wait(6)
    elif scenario == "tensor":
        load(0)
        wait(15)
        keys(p.KEY_ENTER, 8)
        keys(0, 50)
        keys(p.KEY_ESC, 8)
        keys(0)
        want["ai"] = True
    elif scenario == "maze":
        load(0)
        keys(p.KEY_ENTER, 8)
        keys(0, 4)
        keys(p.KEY_SPACE, 4)
        keys(p.KEY_UP, 12)
        keys(p.KEY_UP | p.KEY_RIGHT, 12)
        keys(p.KEY_LEFT, 12)
        keys(0, 4)
        keys(p.KEY_ESC, 8)
        keys(0)
    elif scenario == "mazestop":
        load(0)
        for n in range(3):
            keys(p.KEY_ENTER, 5.13 + 0.31 * n)
            keys(p.KEY_RIGHT, 5.37)
            keys(p.KEY_ESC, 8)
            keys(0)
            if n < 2:
                load(0)
    elif scenario == "mazesoft":
        load(0)
        keys(p.KEY_ENTER, 65)
        keys(0, 65)
        keys(p.KEY_UP, 65)
        keys(p.KEY_ESC, 8)
        keys(0)
    elif scenario == "bench":
        load(0)
        wait(150 if GPU else 390)
        want["logs"].append(r"BENCH 2 soft \d+ most \d+ gpu \d+ most \d+ equal %d tri \d+ check \d+" % (2 if GPU else 0))
        want["logs"].append(r"WALK 5 ticks \d+ draw \d+ most \d+")
    elif scenario == "midload":
        pick(TESTCARD)
        transfer(games[TESTCARD], range(2))
        keys(p.KEY_ESC, 4)
        keys(0)
        pick(TESTCARD)
        transfer(games[TESTCARD], range(2))
        hello()
        want["hellos"] = 2
        request += 1
        want["requests"].append((request, TESTCARD))
        transfer(games[TESTCARD])
        want["ran"] += 1
        wait(10)
    send(p.P2B_CHECK)
    wait(70 if scenario == "bench" else 6)
    want["logs"].append(rf"cycles .* bad packets {want['bad']:04x} link losses {want['losses']:04x}")
    return "\n".join(lines) + "\n", want


def run(folder, name, *args):
    done = subprocess.run([str(VIVADO / f"{name}.bat"), *map(str, args)], cwd=folder, capture_output=True, text=True)
    if done.returncode:
        sys.exit(f"{name} failed\n" + "\n".join(l for l in done.stdout.splitlines() if re.search("ERROR|Fatal|FATAL", l)))


def build():
    shutil.rmtree(OUT, ignore_errors=True)
    OUT.mkdir(parents=True)
    shutil.copy(ROOT / "rtl/gpu/recip.hex", OUT)
    run(OUT, "xvlog", "--sv", *(SOC / f"rtl/{n}.sv" for n in SOC_RTL), SOC / "tb/unit/sdram_model.sv", SOC / "tb/core/sdram_pll_sim.sv",
        *(ROOT / f"rtl/gpu/{n}.sv" for n in ("gpu_ram", "gpu_setup", "gpu_raster", "gpu_present", "gpu_core", "tensor_port") if GPU),
        *(ROOT.parent / f"tensor-accelerator/rtl/{n}.sv" for n in ("ta_pe", "ta_array", "ta_requant", "ta_ram", "ta_vector_ram", "ta_core") if not GPU),
        *([] if GPU else [ROOT / "rtl/tensor_port.sv"]), ROOT / "rtl/console_top.sv", ROOT / "tb/console_tb.sv")
    shutil.copy(ROOT / "build/kernel/sim/kernel_words.hex", OUT)
    for name, size in [("console_tb", "1 -generic_top GPU=1")] if GPU else [("console_tb", 0), ("tensor_tb", 4)]:
        (OUT / "elab.args").write_text(f"console_tb -s {name} -O3 --timescale 1ns/1ps -generic_top TENSOR_N={size}")
        run(OUT, "xelab", "-f", "elab.args")


def simulate(scenario):
    out = OUT / scenario
    out.mkdir()
    kernel = ROOT / "build/kernel" / ("sim_tensor" if scenario in LONG else "sim")
    shutil.copy(ROOT / "rtl/gpu/recip.hex", out)
    shutil.copy(kernel / "kernel_words.hex", out)
    shutil.copytree(OUT / "xsim.dir", out / "xsim.dir")
    (out / "pc_script.txt").write_text(script(scenario)[0])
    word = (json.loads((kernel / "symbols.json").read_text())["framebuffer"] - 0x80000000) // 8
    (out / "sim.args").write_text(f"{'tensor_tb' if scenario == 'tensor' else 'console_tb'} -runall -onerror quit -log console.log -testplusarg FB_WORD={word}")
    run(out, "xsim", "-f", "sim.args")
    log = (out / "console.log").read_text()
    done = re.search(r"CONSOLE_TB_DONE.*", log)
    if not done or re.search(r"(?m)^\s*(Fatal|Error):", log):
        return "FAILED: " + " / ".join(log.splitlines()[-6:])
    return done[0]


def replay(path):
    linux = ["wsl", "-d", "Ubuntu", "--cd", str(ROOT), "--", "~/.venvs/tensor-accelerator/bin/python", "nn/replay.py", path.relative_to(ROOT).as_posix()]
    done = subprocess.run(linux, capture_output=True, text=True)
    return done.stdout.strip() if done.returncode == 0 else "REPLAY_FAIL " + done.stderr[-400:]


def check(scenario, report):
    out = OUT / scenario
    want = script(scenario)[1]
    data = bytes(int(line, 16) for line in (out / "from_board.txt").read_text().split())
    def need(ok, what):
        if not ok:
            raise AssertionError(f"{scenario}: {what}")

    need(report.startswith("CONSOLE_TB_DONE"), report)
    runs = [{}]
    for line in (out / "frames.txt").read_text().splitlines():
        number, text = line.split()
        if int(number) in runs[-1]:
            runs.append({})
        runs[-1][int(number)] = bytes.fromhex(text)

    decoder, screen = packets.Decoder(), Screen()
    hellos = compared = crcs = tiles = whole = 0
    keys_seen, logs, states, requests, naks, sizes = [], [], [], [], [], []
    first = True
    stored, last = runs.pop(0), 0
    for i in range(len(data)):
        for kind, payload in decoder.feed(data[i:i + 1]):
            need(not first or kind == p.B2P_HELLO, "the board spoke before the PC's HELLO")
            first = False
            if kind == p.B2P_HELLO:
                hellos += 1
                need(tuple(payload) == (p.PROTOCOL_VERSION, p.SCREEN_W, p.SCREEN_H, 1), f"HELLO {payload.hex()}")
                screen, tiles = Screen(), 0
            elif kind == p.B2P_TILES:
                tiles += screen.apply(payload)
            elif kind == p.B2P_FRAME_END:
                number = int.from_bytes(payload[:2], "little")
                if number <= last:
                    need(bool(runs), f"frame number went back from {last} to {number}")
                    stored = runs.pop(0)
                last = number
                need(number in stored, f"frame {number} was not captured")
                need(screen.framebuffer() == stored[number], f"frame {number}: the PC's picture differs from the framebuffer")
                compared += 1
                whole += tiles == 300
                tiles = 0
                if not states or states[-1] != payload[3]:
                    states.append(payload[3])
                if not keys_seen or keys_seen[-1] != payload[2]:
                    keys_seen.append(payload[2])
            elif kind == p.B2P_SCREEN_CRC:
                need(int.from_bytes(payload, "little") == screen.crc(), "the kernel's screen CRC")
                crcs += 1
            elif kind == p.B2P_LOAD_REQUEST:
                if tuple(payload) not in requests:
                    requests.append(tuple(payload))
            elif kind == p.B2P_NAK:
                naks.append(tuple(payload))
            elif kind == p.B2P_ACK:
                sizes.append(int.from_bytes(payload[1:], "little"))
            elif kind == p.B2P_LOG:
                logs.append(payload.decode())
    need(hellos == want["hellos"], f"{hellos} HELLO packets")
    if scenario in ("keys", "hang", "resume", "reset"):
        need(whole == 2, f"{whole} whole screens, expected 2")
    if scenario in ("trap", "stuck"):
        need(whole == {"trap": 3, "stuck": 2}[scenario], f"{whole} whole screens")
    need(compared >= 6 + (scenario != "bench") * 2 * want["ran"], f"only {compared} frames compared")
    need(crcs == 1, f"{crcs} screen CRCs, expected 1")
    need(keys_seen == want["keys"], f"keys echoed: {keys_seen}, expected {want['keys']}")
    need(requests == want["requests"], f"games asked for: {requests}, expected {want['requests']}")
    need(naks == want["naks"], f"refused: {naks}, expected {want['naks']}")
    need(states.count(p.STATE_GAME) == want["ran"], f"states {states}, expected {want['ran']} games")
    need(decoder.bad <= want["cut"] and decoder.lost == 0, f"{decoder.bad} damaged and {decoder.lost} lost packets")
    if "ai" in want:
        ai, logs = [line for line in logs if line.startswith("AI ")], [line for line in logs if not line.startswith("AI ")]
        (out / "ai.log").write_text("\n".join(ai) + "\n")
        need(len(ai) > 5 and ai[0].startswith("AI seed") and ai[0].endswith("accelerator"), f"AI log {ai[:3]}")
        logs.append(replay(out / "ai.log"))
        want["logs"].append("REPLAY_PASS .*")
    need(len(logs) == len(want["logs"]) and all(re.fullmatch(w, l) for w, l in zip(want["logs"], logs)), f"log lines: {logs}")
    return [f"{scenario}: {report}", f"  frames compared with the FPGA's RAM: {compared}, all equal",
            f"  games run: {want['ran']}, load requests: {len(requests)}, refused: {len(naks)}, packets cut off: {decoder.bad}", *(f"  kernel: {line}" for line in logs)]


if __name__ == "__main__":
    os.environ["XILINX_VIVADO"] = str(VIVADO.parent)
    scenarios = [a for a in sys.argv[1:] if a != "--gpu"] or SCENARIOS
    build()
    with ThreadPoolExecutor(5) as pool:
        reports = list(pool.map(simulate, scenarios))
    lines, failed = [], 0
    for scenario, report in zip(scenarios, reports):
        try:
            lines += check(scenario, report)
        except AssertionError as problem:
            lines.append(f"FAIL {problem}")
            failed += 1
    lines.append("CONSOLE_SIM_FAIL" if failed else "CONSOLE_SIM_PASS")
    print("\n".join(lines))
    if scenarios == SCENARIOS:
        (ROOT / ("results/sim/console_sim_gpu.log" if GPU else "results/sim/console_sim.log")).write_text("\n".join(lines) + "\n", newline="\n")
    sys.exit(failed != 0)
