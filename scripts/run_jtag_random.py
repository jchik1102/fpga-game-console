"""Runs the constrained-random test of the JTAG UART in XSim with injected bugs."""
import os
import re
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
RTL = ROOT.parent / "riscv-soc/rtl/peripherals/jtag_uart_mmio.sv"
VIVADO = Path(r"C:\AMDDesignTools\2025.2\Vivado")
SEEDS = (1, 2, 3, 42, 20261221)
BUGS = {"no_credit": ("credit != 0 ? B_WRITE : B_SPACE", "B_WRITE"),
        "credit_not_spent": ("credit <= credit - 16'd1;", ""),
        "credit_one_too_many": ("credit <= av_readdata[31:16];", "credit <= av_readdata[31:16] + 16'd1;"),
        "empty_read_kept": ("!av_waitrequest && av_readdata[15]", "!av_waitrequest"),
        "transmit_first": ("!(rx_turn && rx_count != 4'd8)", "1'b1"),
        "receive_overflow": ("end else if (rx_count != 4'd8) begin", "end else begin"),
        "write_when_full": ("mask[0] && !tx_full;", "mask[0];"),
        "byte_lane_ignored": ("offset == 8'h00 && mask[0] && !tx_full", "offset == 8'h00 && !tx_full"),
        "pop_early": ("bus == B_WRITE && !av_waitrequest;", "bus == B_WRITE && av_waitrequest;"),
        "flag_stuck": ("if (offset == 8'h10 && wdata[5]) dropped <= 0;", ""),
        "irq_when_busy": ("(ctrl[1] && tx_idle)", "(ctrl[1] && !tx_full)"),
        "credit_kept_in_reset": ("dropped <= 0; credit <= 0;", "dropped <= 0;"),
        "rx_kept_in_reset": ("tx_count <= 0; rx_count <= 0;", "tx_count <= 0;")}


def run(folder, tool, args):
    env = {k: v for k, v in os.environ.items() if k != "XILINX_VIVADO"}
    (folder / f"{tool}.args").write_text(args)
    done = subprocess.run([str(VIVADO / f"bin/{tool}.bat"), "-f", f"{tool}.args"], cwd=folder, env=env, capture_output=True, text=True)
    if done.returncode:
        raise SystemExit(f"{folder.name}: {tool} failed\n{(done.stdout + done.stderr)[-1500:]}")


def case(name, seeds):
    out = ROOT / "build/xsim_jtag_random" / name
    out.mkdir(parents=True, exist_ok=True)
    text = RTL.read_text()
    if name in BUGS:
        assert text.count(BUGS[name][0]) == 1, f"{name} does not apply"
        text = text.replace(*BUGS[name])
    (out / "jtag_uart_mmio.sv").write_text(text)
    run(out, "xvlog", f"--sv jtag_uart_mmio.sv {(ROOT / 'tb/jtag_uart_random_tb.sv').as_posix()}")
    run(out, "xelab", "jtag_uart_random_tb -s random --timescale 1ns/1ps")
    results = []
    for seed in seeds:
        run(out, "xsim", f"random -runall -onerror quit -sv_seed {seed} -log seed_{seed}.log")
        log = (out / f"seed_{seed}.log").read_text()
        first = re.search(r"(RULE_BROKEN|MISMATCH) .*", log)
        end = re.search(r"JTAG_RANDOM_\w+.*", log)
        results.append((seed, end[0] if end else "no result", first[0] if first else ""))
    return results


with ThreadPoolExecutor(5) as pool:
    jobs = {name: pool.submit(case, name, SEEDS if name == "original" else SEEDS[:1]) for name in ("original", *BUGS)}
lines, ok, caught = ["jtag_uart_mmio (riscv-soc), constrained-random"], True, 0
for name, job in jobs.items():
    for seed, end, first in job.result():
        if name == "original":
            good = "JTAG_RANDOM_PASS" in end and "coverage=100.0" in end
            lines.append(f"seed {seed}: {end}{' ' + first if first else ''}")
        else:
            good = "JTAG_RANDOM_FAIL" in end
            caught += good
            lines.append(f"bug {name}: {'caught, ' + (first or end) if good else 'NOT CAUGHT ' + end}")
        ok &= good
lines.append(f"JTAG_RANDOM_SIM_{'PASS' if ok else 'FAIL'}: {len(SEEDS)} seeds, {caught} of {len(BUGS)} injected bugs caught")
(ROOT / "results/sim/jtag_random.log").write_text("\n".join(lines) + "\n", newline="\n")
print("\n".join(lines))
sys.exit(not ok)
