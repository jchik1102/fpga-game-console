#!/usr/bin/env bash
# Runs the GPU's formal proofs with SymbiYosys.
cd "$(dirname "$0")/.." || exit 1
[[ -f $HOME/oss-cad-suite/environment ]] && source "$HOME/oss-cad-suite/environment"
mkdir -p build/formal results/formal
{ sed '/function automatic/,$d' ../riscv-soc/rtl/soc/soc_pkg.sv; echo endpackage; } > build/formal/soc_pkg.sv
sed -n '/^package gpu_pkg/,/^endpackage/p' rtl/gpu/gpu_setup.sv > build/formal/gpu_pkg.sv
cp rtl/gpu/gpu_raster.sv build/formal/
for name in gpu_port gpu_raster; do sby -f --prefix build/formal/$name formal/$name.sby > build/formal/$name.txt 2>&1 & done; wait
for name in gpu_port gpu_raster; do grep -hE "ERROR|DONE|summary:.*(engine|successful)|Unreached|failed" build/formal/$name.txt | sed 's/^SBY *[0-9:]* *//'; done | tee results/formal/gpu.log
[[ $(grep -c "DONE (PASS" results/formal/gpu.log) -eq 3 ]] && echo GPU_FORMAL_PASS | tee -a results/formal/gpu.log || { echo GPU_FORMAL_FAIL | tee -a results/formal/gpu.log; exit 1; }
