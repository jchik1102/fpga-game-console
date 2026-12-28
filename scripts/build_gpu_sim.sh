#!/usr/bin/env bash
# Builds the Verilator comparison of the GPU with the C reference.
set -e
cd "$(dirname "$0")/.."
out=build/${1:-gpu}; rtl=${2:-rtl/gpu}
[[ -d $HOME/oss-cad-suite/bin ]] && export PATH=$HOME/oss-cad-suite/bin:$PATH
mkdir -p "$out"
cp rtl/gpu/recip.hex "$out/"
gcc -O2 -Wall -Wextra -Werror -Wno-unused-function -Wno-unused-variable -fno-strict-aliasing -fsanitize=undefined -fno-sanitize-recover -I../riscv-soc/sw -c tb/gpu_ref.c -o "$out/gpu_ref.o"
verilator --cc --exe --build --assert -j 8 -O3 -Wno-fatal --top-module tensor_port -CFLAGS -O2 -LDFLAGS -fsanitize=undefined --Mdir "$out" \
  scripts/gpu_sim.vlt ../riscv-soc/rtl/soc/soc_pkg.sv "$rtl"/gpu_ram.sv "$rtl"/gpu_setup.sv "$rtl"/gpu_raster.sv "$rtl"/gpu_present.sv "$rtl"/gpu_core.sv "$rtl"/tensor_port.sv \
  tb/gpu_sim.cpp "$PWD/$out/gpu_ref.o" -o gpu_sim > "$out/build.log" 2>&1 || { grep -E '%Error|error:|undefined' -A3 "$out/build.log" | head -40; exit 1; }
