# Quartus build of the USB link test image.
package require ::quartus::project
package require ::quartus::flow
set root [file normalize [file join [file dirname [info script]] ..]]
set depth [lindex $quartus(args) 0]
set name link_test_f$depth
set out [file join $root build $name]
file mkdir $out
cd $out
project_new $name -overwrite
set_global_assignment -name FAMILY "MAX 10"
set_global_assignment -name DEVICE 10M50DAF484C7G
set_global_assignment -name TOP_LEVEL_ENTITY link_test_top
set_global_assignment -name PROJECT_OUTPUT_DIRECTORY output_files
set_global_assignment -name NUM_PARALLEL_PROCESSORS 4
set_global_assignment -name INTERNAL_FLASH_UPDATE_MODE "SINGLE IMAGE WITH ERAM"
set_global_assignment -name RESERVE_ALL_UNUSED_PINS "AS INPUT TRI-STATED"
set_parameter -name FIFO_LOG2 $depth
set ip [file normalize [file join $quartus(quartus_rootpath) .. ip altera sopc_builder_ip altera_avalon_jtag_uart]]
foreach source {altera_avalon_jtag_uart altera_avalon_jtag_uart_scfifo_r altera_avalon_jtag_uart_scfifo_w} {
    set_global_assignment -name SYSTEMVERILOG_FILE [file join $ip $source.sv]
}
set_global_assignment -name SYSTEMVERILOG_FILE [file join $root rtl link_engine.sv]
set_global_assignment -name SYSTEMVERILOG_FILE [file join $root fpga link_test_top.sv]
set_global_assignment -name SDC_FILE [file join $root fpga link_test.sdc]
set_location_assignment PIN_P11 -to MAX10_CLK1_50
set_instance_assignment -name IO_STANDARD "3.3-V LVTTL" -to MAX10_CLK1_50
set_location_assignment PIN_B8 -to KEY0
set_instance_assignment -name IO_STANDARD "3.3 V SCHMITT TRIGGER" -to KEY0
set bit 0
foreach pin {A8 A9 A10 B10 D13 C13 E14 D14 A11 B11} {
    set_location_assignment PIN_$pin -to LEDR[$bit]
    set_instance_assignment -name IO_STANDARD "3.3-V LVTTL" -to LEDR[$bit]
    incr bit
}
export_assignments
execute_flow -compile
project_close
puts "LINK_BUILD_DONE: $name"
