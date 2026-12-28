#!/usr/bin/env bash
# Lints the console's RTL with Verilator.
set -uo pipefail
[[ -d $HOME/oss-cad-suite/bin ]] && export PATH=$HOME/oss-cad-suite/bin:$PATH
cd "$(dirname "$0")/.."
SOC=../riscv-soc
files=()
for f in soc/platform_pkg soc/soc_pkg core/core_pkg core/decoder core/alu core/load_store core/regfile core/mul_iter core/div_iter \
         core/muldiv_unit core/csr_file core/core_multicycle core/core_pipeline soc/bus_arbiter soc/bus_decoder soc/mmio_bus peripherals/uart \
         peripherals/jtag_uart_mmio peripherals/timer peripherals/perf_counters peripherals/irq_ctrl memory/cache memory/cache_regs \
         soc/burst_arbiter memory/onchip_ram memory/sdram_ctrl memory/boot_rom soc/cpu_soc; do files+=("$SOC/rtl/$f.sv"); done
mkdir -p results/lint
status=0
run() {
  local name=$1 top=$2 log=results/lint/$1.txt; shift 2
  verilator --lint-only -Wall -Wno-fatal -Wno-DECLFILENAME -Wno-PINCONNECTEMPTY -Wno-UNUSEDSIGNAL -Wno-UNUSEDPARAM --timing --top-module "$top" scripts/lint_waivers.vlt "$@" > build/lint_$name.txt 2>&1
  grep -E '^%(Warning|Error)[^:]*: rtl/|^%Error' -A3 build/lint_$name.txt > "$log"
  local count; count=$(grep -cE '^%' "$log")
  echo "LINT $name: $count warnings or errors ($(verilator --version))" | tee -a "$log"
  [[ $count -eq 0 ]] || status=1
}
mkdir -p build
run console_top console_top "${files[@]}" $SOC/tb/core/sdram_pll_sim.sv rtl/console_top.sv
run console_top_gpu console_top -GTENSOR_N=1 "${files[@]}" $SOC/tb/core/sdram_pll_sim.sv rtl/gpu/{gpu_ram,gpu_setup,gpu_raster,gpu_present,gpu_core,tensor_port}.sv rtl/console_top.sv
for f in ta_pe ta_array ta_requant ta_ram ta_vector_ram ta_core; do files+=("../tensor-accelerator/rtl/$f.sv"); done
run console_top_tensor console_top -GTENSOR_N=4 "${files[@]}" $SOC/tb/core/sdram_pll_sim.sv rtl/tensor_port.sv rtl/console_top.sv
run link_engine link_engine rtl/link_engine.sv
[[ $status -eq 0 ]] && echo LINT_PASS || echo LINT_FAIL
exit $status
