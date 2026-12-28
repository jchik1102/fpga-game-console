# Timing constraints of the USB link test image.
create_clock -name clk50 -period 20.000 [get_ports MAX10_CLK1_50]
derive_clock_uncertainty
set_false_path -from [get_ports KEY0]
set_false_path -to [get_ports {LEDR[*]}]
create_clock -name altera_reserved_tck -period 100.000 [get_ports altera_reserved_tck]
set_clock_groups -asynchronous -group {altera_reserved_tck}
set_input_delay -clock altera_reserved_tck -clock_fall 20.000 [get_ports {altera_reserved_tdi altera_reserved_tms}]
set_output_delay -clock altera_reserved_tck 20.000 [get_ports altera_reserved_tdo]
