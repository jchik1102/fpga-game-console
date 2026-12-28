# Lists the nodes behind the FPGA's JTAG hub, with a scan sequence from OpenOCD.
set hardware [lindex [get_hardware_names] 0]
if {$hardware eq ""} {puts "HUB_FAILED: no cable found"; exit 1}
set device [lindex [get_device_names -hardware_name $hardware] 0]
puts "cable: $hardware"
puts "device: $device"
open_device -hardware_name $hardware -device_name $device
device_lock -timeout 10000
proc word {} {
    set value 0
    for {set i 0} {$i < 8} {incr i} {
        set nibble [expr "0x[device_dr_shift -length 4 -dr_value 0 -value_in_hex]"]
        set value [expr {$value | ($nibble << (4 * $i))}]
    }
    return $value
}
device_ir_shift -ir_value 0x006
puts "idcode: 0x[device_dr_shift -length 32 -dr_value 00000000 -value_in_hex]"
device_ir_shift -ir_value 0x00E
device_dr_shift -length 64 -dr_value 0000000000000000 -value_in_hex
device_ir_shift -ir_value 0x00C
set hub [word]
set nodes [expr {($hub >> 19) & 0xFF}]
puts [format "hub: 0x%08X version %d, %d nodes, maker 0x%03X, instruction width %d" $hub [expr {($hub >> 27) & 31}] $nodes [expr {($hub >> 8) & 0x7FF}] [expr {$hub & 0xFF}]]
for {set i 1} {$i <= $nodes && $i <= 16} {incr i} {
    set node [word]
    puts [format "node %d: 0x%08X version %d, type %d, maker 0x%03X, instance %d" $i $node [expr {($node >> 27) & 31}] [expr {($node >> 19) & 0xFF}] [expr {($node >> 8) & 0x7FF}] [expr {$node & 0xFF}]]
}
device_unlock
close_device
puts [expr {(($hub >> 8) & 0x7FF) == 0x6E ? "HUB_PASS" : "HUB_FAILED: not an Altera hub"}]
