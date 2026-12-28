#!/usr/bin/env bash
# Runs riscv-soc's FPGA and simulation flows that its console changes touch.
set -u
root=$(cd "$(dirname "$0")/.." && pwd)
clone=$(dirname "$root")/rs_flows
tag=$2
out=$root/results/riscv-soc/$3
py=$HOME/.venvs/riscv-soc/bin/python
[[ -e $clone ]] && { echo "$clone exists"; exit 1; }
git clone -q "$root/../riscv-soc" "$clone" && cd "$clone" && git checkout -q "origin/$1" || exit 1
mkdir -p build && cp -r "$root/../riscv-soc/build/mig" build/
export MSYS_NO_PATHCONV=1
linux=$(wsl -d Ubuntu --exec wslpath -a "$(pwd -W)" | tr -d '\r')
echo "riscv-soc $(git rev-parse HEAD), flows outside make test" > "$out"
step() {
  local name=$1 marker=$2 file=$3; shift 3
  "$@" > "build/$name.log" 2>&1
  [[ $file == - ]] && file=build/$name.log
  if grep -qE "$marker" "$file" 2>/dev/null; then echo "$name: pass ($(grep -hE "$marker" "$file" | tail -1 | tr -d '\r' | cut -c1-160))"
  else echo "$name: FAIL"; fi | tee -a "$out"
}
ps() { pwsh.exe -NoProfile -File "$@"; }
arty() { mkdir -p build/vivado/arty_ddr3 && cd build/vivado/arty_ddr3 &&
  "C:/AMDDesignTools/2025.2/Vivado/bin/vivado.bat" -mode batch -nojournal -log vivado.log \
    -source ../../../fpga/arty_a7/build_arty.tcl -tclargs "$(cd ../../.. && pwd -W)/build/firmware/s5_board_words.hex"; local s=$?; cd ../../..; return $s; }
wsl -d Ubuntu --cd "$linux" -- $py scripts/programs.py > build/programs.log 2>&1
mkdir -p build/xsim_accel build/xsim_core build/xsim_pipe
for core in core pipe; do cp "$root/build/rs/$tag/cores/build/xsim_$core/"*.csv* "build/xsim_$core/"; done
step questa '^QUESTA_DONE' - ps scripts/run_questa.ps1
step questa_traces '^TRACES_IDENTICAL' - perl scripts/compare_sim_traces.pl
step synthesize '^SYNTHESIS_PASS' - ps scripts/synthesize.ps1 -Stage s8 -Pipeline 1 -AccelN 4
step vivado '^VIVADO_PASS' build/vivado/synthesis_top/result.txt ps scripts/run-vivado.ps1
step soc_ddr3 '^DDR3_SOC_PASS' - ps scripts/run_soc_ddr3.ps1
step arty '^ARTY_PASS' build/vivado/arty_ddr3/result.txt arty
