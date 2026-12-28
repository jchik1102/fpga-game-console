# Runs riscv-soc's full regression in parallel clones.
param([Parameter(Mandatory)][string]$Tag, [string]$Revision = 'main',
      [string]$LinuxPython = "$(wsl -d Ubuntu --exec printenv HOME)/.venvs/riscv-soc/bin/python", [string]$Distro = 'Ubuntu')
$ErrorActionPreference = 'Stop'
$root = Split-Path $PSScriptRoot -Parent
$source = Join-Path (Split-Path $root -Parent) 'riscv-soc'
$commit = (git -C $source rev-parse "$Revision^{commit}").Trim()
$work = Join-Path $root "build/rs/$Tag"
if (Test-Path -LiteralPath $work) { throw "$work exists; use a new tag" }
$logs = Join-Path $root "results/riscv-soc/$Tag"
New-Item -ItemType Directory -Force $work, $logs | Out-Null

$cores = @'
foreach ($core in 'multicycle', 'pipeline') {
    $file = if ($core -eq 'pipeline') { 'config/regression_pipeline.json' } else { 'config/regression.json' }
    $compiled = $false
    foreach ($group in (Get-Content -LiteralPath $file -Raw | ConvertFrom-Json)) {
        $cases = if ($group.cases -is [string] -and $group.cases -eq 'all') { @() } else { @($group.cases) }
        foreach ($cycle in $group.reset_cycles) {
            $mode = if ($group.reset_mode) { $group.reset_mode } else { 0 }
            $extra = @{}
            if ($core -eq 'pipeline') { $extra = @{ Core = 'pipeline'; IrqRate = $(if ($group.irq_rate) { $group.irq_rate } else { 0 }) } }
            & scripts/run_core.ps1 @extra -SkipCompile:$compiled -MaxDelay $group.max_delay -Seed $group.seed -ResetCycle $cycle -ResetMode $mode -Cases $cases
            $compiled = $true
        }
    }
    if ($core -eq 'pipeline') { Python scripts/check_all.py --core pipeline } else { Python scripts/check_all.py }
}
Python scripts/compare_cores.py
'@
$groups = [ordered]@{
    units  = "Python scripts/gen_map.py --check; Python -m pytest -q; & scripts/qualify_xsim.ps1; & scripts/run_ram.ps1; & scripts/run_muldiv.ps1; & scripts/run_muldiv_mutants.ps1; & scripts/run_fir.ps1 -SkipMatlab; if (Test-Path scripts/run_jtag_uart.ps1) { & scripts/run_jtag_uart.ps1 }; & scripts/run_integration.ps1"
    cores  = "$cores`nPython scripts/check_fault_injection.py; Python scripts/spike_compare.py"
    soc    = "& scripts/run_soc_s4.ps1; & scripts/run_soc_s5.ps1; & scripts/run_soc_s6.ps1; & scripts/run_soc_s7.ps1"
    pipe   = "& scripts/run_pipeline_mutants.ps1"
    sdram  = "& scripts/run_sdram.ps1; & scripts/run_sdram_mutants.ps1; & scripts/run_soc_s8.ps1"
    accel  = "& scripts/run_cache.ps1; & scripts/run_cache_mutants.ps1; & scripts/run_accel.ps1; & scripts/run_accel_mutants.ps1"
    uvm    = "& scripts/regress_uvm.ps1"
}
$started = Get-Date
$jobs = foreach ($name in $groups.Keys) {
    $clone = Join-Path $work $name
    git clone -q --no-hardlinks $source $clone
    git -C $clone checkout -q $commit
    if ($LASTEXITCODE -ne 0) { throw 'clone failed' }
    $script = Join-Path $work "$name.ps1"
    @"
`$ErrorActionPreference = 'Stop'
Set-Location -LiteralPath '$clone'
`$linux = ((& wsl -d $Distro --exec wslpath -a '$($clone.Replace('\','/'))') | Out-String).Trim()
function Python { & wsl -d $Distro --cd `$linux --exec $LinuxPython @args; if (`$LASTEXITCODE -ne 0) { throw "Python failed: `$args" } }
Python scripts/programs.py
$($groups[$name])
Write-Host 'GROUP_PASS: $name'
"@ | Set-Content -LiteralPath $script
    $process = Start-Process pwsh -ArgumentList '-NoProfile', '-File', "`"$script`"" -NoNewWindow -PassThru `
        -RedirectStandardOutput (Join-Path $work "$name.log") -RedirectStandardError (Join-Path $work "$name.err")
    @{ Name = $name; Process = $process }
}
$summary = @("riscv-soc regression, every step of make test in $($groups.Count) parallel groups", "revision: $commit ($Revision)", "started: $($started.ToString('s'))")
$failed = $false
foreach ($job in $jobs) {
    $job.Process.WaitForExit()
    $text = Get-Content -LiteralPath (Join-Path $work "$($job.Name).log") -Raw
    $ok = $text -match "(?m)^GROUP_PASS: $($job.Name)"
    if (!$ok) { $failed = $true }
    $markers = [regex]::Matches($text, '(?m)^[A-Z0-9_]*(PASS|DETECTED|TOTAL)\b.*$').Count
    $summary += "$($job.Name): $(if ($ok) { 'pass' } else { 'FAIL' }), $markers marker lines, $([int]($job.Process.ExitTime - $started).TotalMinutes) min"
    ($text -split "`n") -match '^\s*[A-Z0-9_]*(PASS|FAIL|TOTAL|DETECTED|MUTANT)|passed|^GROUP' | Set-Content (Join-Path $logs "$($job.Name).txt")
}
$summary += if ($failed) { 'RISCV_SOC_REGRESSION_FAIL' } else { 'RISCV_SOC_REGRESSION_PASS' }
$summary | Set-Content (Join-Path $logs 'summary.txt')
$summary | Write-Host
if ($failed) { exit 1 }
