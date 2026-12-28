"""Simulates the tensor accelerator's bus port and broken copies in XSim."""
import json
import os
import random
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
TENSOR = ROOT.parent / "tensor-accelerator"
sys.path.insert(0, str(TENSOR))
from host.ta.numeric import encode_scale, matrix

RTL = Path(sys.argv[1]) if len(sys.argv) > 1 else TENSOR / "rtl"
BASE = 0x10100000
ACT, WEIGHT, CHANNEL, ACC = 2048, 16384, 256, 256
A, W, P, D = 0x10000, 0x20000, 0x1000, 0x60000
ops, rng = [], random.Random(20261221)


def op(kind, at, value=0, error=0, mask=None, data=None):
    high = at & 4
    mask = mask if mask is not None else 0xF0 if high else 0x0F
    word = (value & 0xFFFFFFFF) << (32 if high else 0)
    noise = rng.getrandbits(64) & (0xFFFFFFFF if high else 0xFFFFFFFF << 32)
    ops.append(f"{kind:x} {BASE + at:x} {mask:x} {word | noise if kind == 1 else 0:x} {error} {word if kind != 1 and not error else 0:x}")


def read(at, value, error=0): op(0, at, value, error)
def write(at, value, error=0): op(1, at, value, error)
def poll(value): op(2, 4, value)


def byte(v): return v & 0xFF


def layer_ok(m, k, n, src, dst, wb, pb):
    return (1 <= m <= 32 and 1 <= k <= 1024 and 1 <= n <= 128 and src < ACT and dst < ACT and wb < WEIGHT and pb < CHANNEL
            and src + m * k <= ACT and dst + m * n <= ACT and m * n <= ACC and wb + n * k <= WEIGHT and pb + n <= CHANNEL
            and (src + m * k <= dst or dst + m * n <= src))


def random_channel(k):
    return rng.randrange(-20000, 20000), *encode_scale(rng.uniform(0.2, 3) / (128 * k ** 0.5))


def run(layers, inputs, first):
    m = len(inputs)
    write(8, 4)
    for i, (k, n, src, dst, wb, pb, weights, channels, relu) in enumerate(layers):
        for j, v in enumerate((m, k, n, src, dst, wb, pb, relu)):
            write(0x100 + 32 * i + 4 * j, v)
        for j, v in enumerate(v for row in weights for v in row):
            write(W + 4 * (wb + j), v)
        for j, channel in enumerate(channels):
            for z in range(3):
                write(P + 12 * (pb + j) + 4 * z, channel[z])
    write(12, len(layers))
    for j, v in enumerate(v for row in inputs for v in row):
        write(A + 4 * (first + j), v)
    write(8, 1)
    poll(2)
    for k, n, src, dst, wb, pb, weights, channels, relu in layers:
        inputs, sums = matrix(inputs, weights, *(list(c) for c in zip(*channels)), relu)
        for j, v in enumerate(v for row in inputs for v in row):
            read(A + 4 * (dst + j), v)
    for j, v in enumerate(v for row in sums for v in row):
        read(D + 4 * j, v)


def random_layer(k, n, src, dst, wb, pb):
    return (k, n, src, dst, wb, pb, [[rng.randrange(-128, 128) for _ in range(k)] for _ in range(n)], [random_channel(k) for _ in range(n)], rng.randrange(2))


def rows(m, k): return [[rng.randrange(-128, 128) for _ in range(k)] for _ in range(m)]


read(0, 0x54413031)
write(12, 5)
read(12, 5)
write(0x104, 0x12345678)
write(0x100, 0x9ABCDEF0)
read(0x104, 0x12345678)
read(0x100, 0x9ABCDEF0)
for mask in (0xFF, 0x01, 0x0C, 0x3C, 0x00, 0x80, 0x7F, 0x1F):
    for kind in (0, 1):
        op(kind, 0x100, 0x55555555, 1, mask)
for at in (0x101, 0x102, 0x106):
    op(0, at, 0, 1), op(1, at, 1, 1)
read(0x100, 0x9ABCDEF0)
read(4, 0)

fill = {base: [rng.getrandbits(32) for _ in range(size)] for base, size in ((A, ACT), (W, WEIGHT), (P, 3 * CHANNEL))}
for base, values in fill.items():
    for i, v in enumerate(values):
        write(base + 4 * i, v)
for base, values in fill.items():
    for i, v in enumerate(values):
        read(base + 4 * i, v if base == P else (v & 0xFF) - 256 * (v >> 7 & 1))
for base, size in ((A, ACT), (W, WEIGHT), (P, 3 * CHANNEL), (D, ACC)):
    read(4, 0)
    read(base + 4 * size, 0, 1)
    read(4, 4)
    read(16, 1)
    write(8, 2)
    write(base + 4 * size, 7, 1)
    read(16, 1)
    write(8, 2)

limits = [(1, 1024, 1, 1024, 0, 0, 0), (2, 1023, 1, 2, 0, 0, 0), (1, 128, 128, 0, 1920, 0, 128), (4, 8, 64, 0, 1792, 0, 0), (32, 4, 8, 0, 128, 0, 248),
          (1, 128, 127, 0, 200, 128, 129), (3, 5, 7, 2033, 0, 16349, 249), (1, 1, 1, 2047, 0, 16383, 255), (2, 4, 128, 0, 1792, 0, 0), (1, 1, 1, 0, 2047, 5, 5)]
for m, k, n, src, dst, wb, pb in limits:
    assert layer_ok(m, k, n, src, dst, wb, pb), (m, k, n, src, dst, wb, pb)
    run([random_layer(k, n, src, dst, wb, pb)], rows(m, k), src)
refused = [(1, 1024, 1, 1025, 0, 0, 0), (1, 1, 1, 2048, 0, 0, 0), (1, 1, 1, 0, 2048, 0, 0), (1, 128, 128, 0, 1921, 0, 0), (1, 1, 1, 0, 9, 16384, 0), (1, 1, 1, 0, 9, 0, 256),
           (1, 128, 128, 0, 200, 1, 0), (1, 1, 8, 0, 9, 0, 249), (32, 1, 9, 0, 64, 0, 0), (3, 1, 86, 0, 64, 0, 0), (1, 8, 8, 0, 7, 0, 0), (33, 1, 1, 0, 99, 0, 0), (1, 1, 129, 0, 99, 0, 0), (1, 1025, 1, 0, 1500, 0, 0)]
for m, k, n, src, dst, wb, pb in refused:
    assert not layer_ok(m, k, n, src, dst, wb, pb), (m, k, n, src, dst, wb, pb)
    write(8, 4)
    for j, v in enumerate((m, k, n, src, dst, wb, pb, 0)):
        write(0x100 + 4 * j, v)
    write(12, 1)
    write(8, 1)
    poll(4)
    read(16, 3)

for _ in range(25):
    m, count = rng.choice((1, 1, 2, 5)), rng.randrange(1, 5)
    sizes, at, wb, pb, layers = [rng.randrange(1, 61) for _ in range(count + 1)], 0, 0, 0, []
    for k, n in zip(sizes, sizes[1:]):
        n = min(n, ACC // m)
        layers.append(random_layer(k, n, at, at + m * k, wb, pb))
        at, wb, pb = at + m * k, wb + n * k, pb + n
    if all(layer_ok(m, *layer[:6]) for layer in layers) and all(a[1] == b[0] for a, b in zip(layers, layers[1:])):
        run(layers, rows(m, sizes[0]), 0)

artifact = json.loads((ROOT / "nn/model.json").read_text())
at = wb = pb = 0
layers = []
for layer in artifact["layers"]:
    k, n = len(layer["weights"][0]), len(layer["weights"])
    layers.append((k, n, at, at + k, wb, pb, layer["weights"], list(zip(layer["bias"], layer["multipliers"], layer["shifts"])), int(layer["relu"])))
    at, wb, pb = at + k, wb + k * n, pb + n
for _ in range(3):
    run(layers, [[rng.choice((0, 0, 0, 127, rng.randrange(33, 128))) for _ in range(layers[0][0])]], 0)
write(8, 2)
write(8, 1)
write(A, 1, 1)
poll(6)
read(16, 2)
write(8, 4)
read(4, 0)

VIVADO = Path(r"C:\AMDDesignTools\2025.2\Vivado\bin")
CASES = {"good": None,
         "half_ignored": ("tensor_port", "high ? {core_rdata, 32'b0} : {32'b0, core_rdata}", "{32'b0, core_rdata}"),
         "write_half": ("tensor_port", "upper ? req.wdata[63:32] : req.wdata[31:0]", "req.wdata[31:0]"),
         "not_held": ("tensor_port", "if (rsp_valid && rsp_ready) rsp_valid <= 0;", "if (rsp_valid) rsp_valid <= 0;"),
         "bad_mask_passed": ("tensor_port", "accept && word_access", "accept"),
         "error_lost": ("tensor_port", "bad || core_error", "bad"),
         "weights_wrap": ("ta_core", "req_addr<'h20000+4*WEIGHTS;", "req_addr<'h60000;"),
         "accumulators_unchecked": ("ta_core", " || m[5:0]*n[7:0]>ACCS", ""),
         "weight_end": ("ta_core", "wb+n[7:0]*k[10:0]>WEIGHTS", "wb+n[7:0]*k[10:0]>65536"),
         "activation_end": ("ta_core", "src+m[5:0]*k[10:0]>ACTS", "src+m[5:0]*k[10:0]>8192"),
         "channel_end": ("ta_core", "pb+n>CHANNELS", "pb+n>1024")}


def simulate(name):
    out = ROOT / "build/xsim_tensor" / name
    out.mkdir(parents=True, exist_ok=True)
    (out / "ops.txt").write_text("\n".join(ops) + "\n")
    sources = [ROOT.parent / "riscv-soc/rtl/soc" / f"{s}.sv" for s in ("platform_pkg", "soc_pkg")]
    for s in ("ta_pe", "ta_array", "ta_requant", "ta_ram", "ta_vector_ram", "ta_core", "tensor_port"):
        text = ((ROOT / "rtl" if s == "tensor_port" else RTL) / f"{s}.sv").read_text()
        if CASES[name] and CASES[name][0] == s:
            assert text.count(CASES[name][1]) == 1, name
            text = text.replace(*CASES[name][1:])
        (out / f"{s}.sv").write_text(text)
        sources.append(out / f"{s}.sv")
    env = {k: v for k, v in os.environ.items() if k != "XILINX_VIVADO"}
    for command in (["xvlog.bat", "--sv", *map(str, sources), str(ROOT / "tb/tensor_tb.sv")], ["xelab.bat", "tensor_tb", "-O3", "-s", "tensor_tb", "--timescale", "1ns/1ps"],
                    ["xsim.bat", "tensor_tb", "-runall", "-onerror", "quit", "-log", "tensor.log"]):
        done = subprocess.run([str(VIVADO / command[0]), *command[1:]], cwd=out, env=env, capture_output=True, text=True)
        if done.returncode:
            return name, "TOOL_ERROR " + (done.stdout + done.stderr)[-1500:]
    lines = [line for line in (out / "tensor.log").read_text().splitlines() if line.startswith("TENSOR_")]
    return name, "\n".join(lines[:3] + lines[-1:] if len(lines) > 4 else lines)


with ThreadPoolExecutor(4) as pool:
    results = list(pool.map(simulate, CASES))
report, ok = [f"tensor_port and ta_core, 4x4, {WEIGHT} weights, {ACT} activations, {CHANNEL} channels; {len(ops)} bus accesses"], True
for name, text in results:
    passed = "TENSOR_TEST_PASS" in text if name == "good" else "TENSOR_TEST_FAIL" in text
    ok &= passed
    report.append(f"{name}: {'pass' if name == 'good' and passed else 'detected' if passed else 'NOT AS EXPECTED'}\n  " + text.replace("\n", "\n  "))
report.append(f"TENSOR_SIM_{'PASS' if ok else 'FAIL'} ({len(CASES) - 1} broken copies)")
(ROOT / "results/sim/tensor.log").write_text("\n".join(report) + "\n")
print("\n".join(report))
sys.exit(not ok)
