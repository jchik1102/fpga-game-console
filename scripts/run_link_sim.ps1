# Simulates the link test engine and two broken copies in XSim.
param([string]$Vivado = 'C:\AMDDesignTools\2025.2\Vivado')
$ErrorActionPreference = 'Stop'
$root = Split-Path $PSScriptRoot -Parent
$rtl = Get-Content -LiteralPath (Join-Path $root 'rtl/link_engine.sv') -Raw
$cases = [ordered]@{
    good        = $null
    no_credit   = @('credit != 0 ? B_WRITE : B_SPACE', 'B_WRITE')
    ignore_rvalid = @('accept && av_readdata[15]', 'accept')
}
$results = Join-Path $root 'results/sim'
foreach ($name in $cases.Keys) {
    $out = Join-Path $root "build/xsim_link/$name"
    New-Item -ItemType Directory -Force $out, $results | Out-Null
    $text = $rtl
    if ($cases[$name]) {
        $text = $rtl.Replace($cases[$name][0], $cases[$name][1])
        if ($text -eq $rtl) { throw "Mutation $name did not apply" }
    }
    Set-Content -LiteralPath (Join-Path $out 'link_engine.sv') -Value $text -NoNewline
    Push-Location $out
    try {
        & (Join-Path $Vivado 'bin/xvlog.bat') --sv link_engine.sv (Join-Path $root 'tb/jtag_uart_model.sv') (Join-Path $root 'tb/link_tb.sv')
        if ($LASTEXITCODE -ne 0) { throw 'Compilation failed' }
        & (Join-Path $Vivado 'bin/xelab.bat') link_tb -s link_tb --timescale 1ns/1ps
        if ($LASTEXITCODE -ne 0) { throw 'Elaboration failed' }
        & (Join-Path $Vivado 'bin/xsim.bat') link_tb -runall -onerror quit -log link.log | Out-Host
        Copy-Item link.log (Join-Path $results "link_$name.log")
        $log = Get-Content -LiteralPath link.log -Raw
    } finally { Pop-Location }
    if ($name -eq 'good') {
        if ($log -notmatch 'LINK_TEST_PASS' -or $log -match '(?im)^\s*(Fatal|Error):') { throw 'Link simulation failed' }
    } elseif ($log -notmatch 'LINK_TEST_FAIL') { throw "Broken copy $name was not detected" }
}
Write-Host 'LINK_SIM_PASS (engine passes, 2 of 2 broken copies detected)'
