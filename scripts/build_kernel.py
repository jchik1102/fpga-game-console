"""Builds the kernel for the board and for simulation."""
import json
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SOC = ROOT.parent / "riscv-soc"
VARIANTS = {"board": [], "sim": ["-DTICK_CYCLES=100000UL", "-DLINK_TIMEOUT_CYCLES=30000UL", "-DWATCHDOG_TICKS=3"],
            "sim_tensor": ["-DTICK_CYCLES=100000UL", "-DLINK_TIMEOUT_CYCLES=30000UL"]}
SOURCES = [ROOT / "sw/kernel/start.S", *(ROOT / "sw/kernel" / f"{n}.c" for n in ("main", "link", "codec", "gfx", "load"))]
ROM_WORDS = 2048
TOOL = "riscv64-unknown-elf-"

for variant, defines in VARIANTS.items():
    out = ROOT / "build/kernel" / variant
    out.mkdir(parents=True, exist_ok=True)
    elf = out / "kernel.elf"
    subprocess.run([TOOL + "gcc", "-march=rv64im_zicsr_zifencei", "-mabi=lp64", "-mcmodel=medany", "-O2", "-Wall", "-Wextra", "-Werror",
                    *defines, "-ffreestanding", "-fno-builtin", "-fno-tree-loop-distribute-patterns", "-fno-strict-aliasing",
                    "-nostdlib", "-nostartfiles", "-Wl,--no-relax", "-Wl,--no-warn-rwx-segments",
                    f"-I{SOC / 'sw'}", "-T", str(ROOT / "sw/kernel/kernel.ld"), *map(str, SOURCES), "-o", str(elf)], check=True)
    (out / "kernel.dis").write_text(subprocess.run([TOOL + "objdump", "-d", str(elf)], capture_output=True, text=True, check=True).stdout)
    symbols = subprocess.run([TOOL + "nm", str(elf)], capture_output=True, text=True, check=True).stdout
    table = {line.split()[2]: int(line.split()[0], 16) for line in symbols.splitlines()}
    (out / "symbols.json").write_text(json.dumps(table, indent=1))
    subprocess.run([TOOL + "objcopy", "-O", "binary", str(elf), str(out / "kernel.bin")], check=True)
    data = (out / "kernel.bin").read_bytes()
    if len(data) > 8 * ROM_WORDS:
        raise SystemExit("kernel does not fit the boot ROM")
    data += bytes(8 * ROM_WORDS - len(data))
    (out / "kernel_words.hex").write_text("".join(f"{int.from_bytes(data[i:i + 8], 'little'):016x}\n" for i in range(0, len(data), 8)))
    print(f"KERNEL_BUILT {variant}: {(out / 'kernel.bin').stat().st_size} bytes, RAM used to {table['__bss_end'] - 0x80000000} of 65280, "
          f"stack {table['__stack_top'] - table['__bss_end']}")
