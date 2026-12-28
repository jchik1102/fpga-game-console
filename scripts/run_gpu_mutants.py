"""Injects one bug at a time into the GPU and checks that the comparison catches it."""
import shutil
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
S, R, P, C, T = "gpu_setup.sv", "gpu_raster.sv", "gpu_present.sv", "gpu_core.sv", "tensor_port.sv"
BUGS = [
    ("setup: every edge owns its pixels", S, "{own ? sum_e", "{1'b1 ? sum_e"),
    ("setup: top edges do not own their pixels", S, " || (dy[which] == 0 && dx[which] > 0)", ""),
    ("setup: triangles drawn backwards too", S, "area <= area - product[31:0]; state", "area <= product[31:0] - area; state"),
    ("setup: box one pixel short on the right", S, "(15'(max_x) - 15'sd8)", "(15'(max_x) - 15'sd24)"),
    ("setup: box not cut at the bottom", S, "box_b > 11'sd119 ? 7'd119", "box_b > 11'sd120 ? 7'd119"),
    ("setup: third vertex not in the box", S, "max_y <= most(max_y, vertices[2].y);", "max_y <= max_y;"),
    ("setup: gradient rounded down", S, "negative[i] ? -quotient[i]", "negative[i] ? ~quotient[i]"),
    ("setup: one division step missing", S, "count <= 6'd50;", "count <= 6'd49;"),
    ("setup: vertical gradient with the wrong edge", S, "ma <= 34'(d1); mb <= 19'(ox);", "ma <= 34'(d1); mb <= 19'(dx[0]);"),
    ("setup: value starts at the pixel's corner", S, "cx <= 15'($signed({3'b0, job.left, 4'd8})) - 15'(v0.x);", "cx <= 15'($signed({3'b0, job.left, 4'd0})) - 15'(v0.x);"),
    ("setup: flat triangles keep old gradients", S, "job.style[4] || which == 2", "which == 2 || which == 1"),
    ("raster: row ends at the first gap", R, "(was_inside && !covered)", "!covered"),
    ("raster: last row missing", R, "if (y == j.bottom) active <= 0;", "if (y + 7'd1 == j.bottom || y == j.bottom) active <= 0;"),
    ("raster: gradient of the row before", R, "v[i] <= next_v[i]; next_v[i] <= next_v[i] + j.p[i].gy;", "v[i] <= next_v[i]; next_v[i] <= next_v[i] + j.p[i].gx;"),
    ("raster: a tie is drawn", R, "q2 > stored2", "q2 >= stored2"),
    ("raster: no depth test", R, "t2.valid && q2 > stored2", "t2.valid"),
    ("raster: depth not cleared", R, "clearing ? 16'd0 : d3", "clearing ? 16'd1 : d3"),
    ("raster: clear stops early", R, "at == 15'd19199", "at == 15'd19198"),
    ("raster: colours of the clear not held", R, "upper <= clear_top;", "upper <= clear_bottom;"),
    ("raster: negative values not limited", R, "value < 0 ? 18'd0 :", ""),
    ("raster: large values not limited", R, "value > $signed({4'b0, top}) ? top : value[17:0]", "value[17:0]"),
    ("raster: normalisation misses a step", R, "if (m[15:14] == 0) begin m = m << 2; n = n + 4'd2; end", ""),
    ("raster: shift one too few", R, "u7 <= 4'(su6 >> (5'd27", "u7 <= 4'(su6 >> (5'd26"),
    ("raster: texture on its side", R, "t7.style[3:0], v7, u7", "t7.style[3:0], u7, v7"),
    ("raster: flat colour from the texture", R, "t8.style[4] ? t8.style[3:0] : texel", "texel"),
    ("raster: idle while pixels are under way", R, "assign idle = !active && !clearing && !(t1.valid", "assign idle = !active && !clearing && !(1'b0"),
    ("raster: stop leaves the triangle running", R, "if (rst) begin active <= 0; clearing <= 0; end", "if (rst) begin clearing <= 0; end"),
    ("packer: changes on the right not seen", P, "now[63:32] != old[63:32]", "1'b0"),
    ("packer: last row not compared", P, "if (row_valid) begin\n            differs", "if (row_valid && row_q != 7) begin\n            differs"),
    ("packer: copy of the sent picture not updated", P, "state == COMPARE && row_valid)", "state == COMPARE && row_valid && all)"),
    ("packer: two colours taken for more", P, "if (row_same) row_fore = half[4*x +: 4];", "if (first_row && row_same) row_fore = half[4*x +: 4];"),
    ("packer: three colours taken for two", P, "if (half[4*x +: 4] != row_fore) row_two = 0;", "if (half[4*x +: 4] != row_fore && first_row) row_two = 0;"),
    ("packer: packet closed too early", P, "FULL = 8'd206", "FULL = 8'd200"),
    ("packer: packet too long", P, "FULL = 8'd206", "FULL = 8'd208"),
    ("packer: raw tile counted short", P, "used <= used + 8'd34", "used <= used + 8'd32"),
    ("packer: CRC start value", P, "code_at <= 0; crc <= 16'hffff;\n      end", "code_at <= 0;\n      end"),
    ("packer: CRC bytes swapped", P, "coded_byte = crc[7:0]", "coded_byte = crc[15:8]"),
    ("packer: zeros in the CRC not coded", P, "if ((coded && coded_byte == 0) || closing == 3)", "if ((put && coded_byte == 0) || closing == 3)"),
    ("packer: sequence number stands still", P, "seq <= seq + 8'd1;", ""),
    ("packer: buffer reused before it was read", P, "if (!open && !full[bank_in] && closing == 0)", "if (!open && closing == 0)"),
    ("packer: done before the last packet", P, "state == IDLE && closing == 0;", "state == IDLE;"),
    ("packer: wraps to the next row one pair early", P, "base <= column == 9 ? base + 11'd71", "base <= column == 9 ? base + 11'd70"),
    ("packer: last pair missing", P, "pair == 8'd149", "pair == 8'd148"),
    ("core: clear before the pixels are done", C, "!job_valid && raster_idle && !start", "!job_valid && !start"),
    ("core: queue full one word late", C, "9'd256 - fill", "9'd257 - fill"),
    ("core: vertices overwritten during setup", C, "is_clear ? clear : setup_ready);", "is_clear ? clear : 1'b1);"),
    ("core: a triangle waiting in setup is not drawing", C, "start || !setup_ready || !raster_idle", "start || !raster_idle"),
    ("port: neighbouring byte written too", T, "{2{act && is_picture && req.mask[i]}}", "{2{act && is_picture && req.mask[i & 6]}}"),
    ("port: read ignores the mask", T, "(from_packet ? packet : picture) & wide_mask", "(from_packet ? packet : picture)"),
    ("port: full queue accepts a command", T, " && room != 0", ""),
    ("port: packing while drawing allowed", T, "!drawing && !presenting && length == 0", "1'b1"),
    ("port: stop does not reach the core", T, ".rst(rst || stop)", ".rst(rst)"),
    ("port: picture one word too long", T, "at[13:3] < 11'd1200", "at[13:3] < 11'd1201"),
]


def run(job):
    n, (name, file, old, new) = job
    copy = ROOT / f"build/gpu_mutant{n}/rtl"
    shutil.rmtree(copy.parent, ignore_errors=True)
    shutil.copytree(ROOT / "rtl/gpu", copy)
    text = (copy / file).read_text()
    (copy / file).write_text(text.replace(old, new, 1))
    built = subprocess.run(["bash", "scripts/build_gpu_sim.sh", f"gpu_mutant{n}/sim", str(copy)], cwd=ROOT, capture_output=True, text=True)
    if built.returncode:
        return f"NOT BUILT: {name}: {built.stdout[-300:]}"
    try:
        for seed in range(1, 6):
            p = subprocess.run(["./gpu_sim", str(seed), "100"], cwd=copy.parent / "sim", capture_output=True, text=True, timeout=300)
            if "GPU_SIM_PASS" not in p.stdout:
                why = [x for x in p.stdout.splitlines() if "GPU_SIM_FAIL" in x]
                return f"caught, seed {seed}: {name} ({why[0][14:] if why else 'assertion'})"
        return f"MISSED: {name}"
    finally:
        shutil.rmtree(copy.parent, ignore_errors=True)


chosen = [x for x in enumerate(BUGS) if len(sys.argv) < 2 or any(a in x[1][0] for a in sys.argv[1:])]
for _, (name, file, old, _) in chosen:
    assert (ROOT / "rtl/gpu" / file).read_text().count(old) >= 1, f"no longer in {file}: {name}"
with ThreadPoolExecutor(6) as pool:
    lines = list(pool.map(run, chosen))
caught = sum(x.startswith("caught") for x in lines)
lines.append(f"GPU_MUTANTS_{'PASS' if caught == len(chosen) else 'FAIL'}: {caught} of {len(chosen)} injected bugs caught")
if len(chosen) == len(BUGS):
    (ROOT / "results/sim/gpu_mutants.log").write_text("\n".join(lines) + "\n")
print("\n".join(lines))
sys.exit(caught != len(chosen))
