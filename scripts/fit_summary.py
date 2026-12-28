"""Copies the size and timing of the built FPGA images into results/fit/."""
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
PLL = "pll|altpll_component|auto_generated|pll1|clk[0]"
IMAGES = {
    "link_test": [("link_test_f6", "FIFO 64 bytes each way"), ("link_test_f11", "FIFO 2048 bytes each way")],
    "console": [("console_s4", "console, fitter seed 4"), ("console_ta_s4", "console with the 4x4 tensor accelerator, fitter seed 4"),
                ("console_gpu_s1", "console with the GPU, fitter seed 1")],
}

for report, images in IMAGES.items():
    lines = ["Quartus fits, MAX 10 10M50DAF484C7G, 50 MHz. Slack is the worst of all corners."]
    for name, title in images:
        out = ROOT / f"build/{name}/output_files"
        if not (out / f"{name}.sta.summary").exists():
            break
        fit = (out / f"{name}.fit.rpt").read_text(errors="replace")
        sta = (out / f"{name}.sta.summary").read_text()
        lines.append(f"\n{title}")
        lines.append("  logic elements " + re.search(r"Total logic elements\s*;\s*([^;]+?)\s*;", fit)[1])
        lines.append("  M9K blocks     " + re.search(r"; M9Ks\s*;\s*([^;]+?)\s*;", fit)[1])
        for clock, label in (("clk50", "50 MHz"), (PLL, "50 MHz"), ("sdram_clk_pin", "SDRAM pins"), ("altera_reserved_tck", "JTAG")):
            for kind in ("Setup", "Hold", "Recovery", "Removal"):
                slacks = [float(v) for v in re.findall(rf"{kind} '{re.escape(clock)}'\s*\nSlack : (\S+)", sta)]
                if slacks:
                    lines.append(f"  {label} {kind.lower()} slack {min(slacks):+.3f} ns")
    else:
        text = "\n".join(lines) + "\n"
        (ROOT / f"results/fit/{report}.txt").write_text(text, newline="\n")
        print(text)
