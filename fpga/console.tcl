# Quartus build of the console, plain, with the tensor accelerator or with the GPU.
package require ::quartus::project
package require ::quartus::flow
set root [file normalize [file join [file dirname [info script]] ..]]
set soc [file normalize [file join $root .. riscv-soc]]
set seed [lindex $quartus(args) 0]
if {$seed eq ""} {set seed 4}
set tensor [lindex $quartus(args) 1]
if {$tensor eq ""} {set tensor 0}
set gpu [expr {$tensor eq "gpu"}]
if {$gpu} {set tensor 1}
set name [expr {$gpu ? "console_gpu_s$seed" : $tensor ? "console_ta_s$seed" : "console_s$seed"}]
if {![info exists env(TENSOR_RTL)]} {set env(TENSOR_RTL) [file join $root .. tensor-accelerator rtl]}
set out [file join $root build $name]
file mkdir $out
file copy -force [file join $root build kernel board kernel_words.hex] $out
cd $out
project_new $name -overwrite
set_global_assignment -name FAMILY "MAX 10"
set_global_assignment -name DEVICE 10M50DAF484C7G
set_global_assignment -name VERILOG_MACRO "SYNTHESIS=1"
set_global_assignment -name TOP_LEVEL_ENTITY console_top
set_global_assignment -name PROJECT_OUTPUT_DIRECTORY output_files
set_global_assignment -name NUM_PARALLEL_PROCESSORS 4
set_global_assignment -name INTERNAL_FLASH_UPDATE_MODE "SINGLE IMAGE WITH ERAM"
set_global_assignment -name STRATIX_DEVICE_IO_STANDARD "3.3-V LVTTL"
set_global_assignment -name RESERVE_ALL_UNUSED_PINS "AS INPUT TRI-STATED"
set_global_assignment -name SEED $seed
foreach source {soc/platform_pkg soc/soc_pkg core/core_pkg core/decoder core/alu core/load_store core/regfile core/mul_iter
                core/div_iter core/muldiv_unit core/csr_file core/core_multicycle core/core_pipeline soc/bus_arbiter
                soc/bus_decoder soc/mmio_bus peripherals/uart peripherals/jtag_uart_mmio peripherals/timer
                peripherals/perf_counters peripherals/irq_ctrl memory/cache memory/cache_regs soc/burst_arbiter
                memory/onchip_ram memory/sdram_ctrl memory/boot_rom soc/cpu_soc} {
    set_global_assignment -name SYSTEMVERILOG_FILE [file join $soc rtl $source.sv]
}
set_global_assignment -name SYSTEMVERILOG_FILE [file join $soc fpga de10_lite sdram_pll.sv]
set_global_assignment -name SYSTEMVERILOG_FILE [file join $root rtl console_top.sv]
set ip [file normalize [file join $quartus(quartus_rootpath) .. ip altera sopc_builder_ip altera_avalon_jtag_uart]]
foreach source {altera_avalon_jtag_uart altera_avalon_jtag_uart_scfifo_r altera_avalon_jtag_uart_scfifo_w} {
    set_global_assignment -name SYSTEMVERILOG_FILE [file join $ip $source.sv]
}
if {$gpu} {
    foreach source {gpu_ram gpu_setup gpu_raster gpu_present gpu_core tensor_port} {
        set_global_assignment -name SYSTEMVERILOG_FILE [file join $root rtl gpu $source.sv]
    }
    file copy -force [file join $root rtl gpu recip.hex] $out
    set_parameter -name TENSOR_N $tensor
} elseif {$tensor} {
    set_global_assignment -name SYSTEMVERILOG_FILE [file join $root rtl tensor_port.sv]
    foreach source {ta_pe ta_array ta_requant ta_ram ta_vector_ram ta_core} {
        set_global_assignment -name SYSTEMVERILOG_FILE [file join [file normalize $env(TENSOR_RTL)] $source.sv]
    }
    set_parameter -name TENSOR_N $tensor
}
set_global_assignment -name SDC_FILE [file join $soc fpga de10_lite de10_lite.sdc]
set_parameter -name IMAGE_FILE "\"[file join $out kernel_words.hex]\""
source [file join $soc fpga de10_lite de10_lite_pins.tcl]
export_assignments
execute_flow -compile
project_close
puts "CONSOLE_BUILD_DONE: $name"
