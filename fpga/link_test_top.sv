// Top level of the USB link test: a JTAG UART and the test engine.
module link_test_top #(parameter int FIFO_LOG2 = 6) (
  input  logic MAX10_CLK1_50,
  input  logic KEY0,
  output logic [9:0] LEDR
);
  logic [1:0] key_sync = 0;
  logic [7:0] por = 0;
  logic rst = 1;
  logic [25:0] beat = 0;
  always_ff @(posedge MAX10_CLK1_50) begin
    key_sync <= {key_sync[0], KEY0};
    if (!key_sync[1]) por <= 0;
    else if (por != 8'hff) por <= por + 8'd1;
    rst <= por != 8'hff;
    beat <= beat + 26'd1;
  end

  logic address, read, write, waitrequest, busy, sink_error, timed_out;
  logic [31:0] writedata, readdata;
  link_engine #(.WR_LOG2(FIFO_LOG2), .RD_LOG2(FIFO_LOG2)) engine(.clk(MAX10_CLK1_50), .rst(rst),
    .av_address(address), .av_read(read), .av_write(write), .av_writedata(writedata),
    .av_readdata(readdata), .av_waitrequest(waitrequest),
    .busy(busy), .sink_error(sink_error), .timed_out(timed_out));

  altera_avalon_jtag_uart #(
    .writeBufferDepth(1 << FIFO_LOG2), .readBufferDepth(1 << FIFO_LOG2),
    .HEX_WRITE_DEPTH_STR(1 << FIFO_LOG2), .HEX_READ_DEPTH_STR(1 << FIFO_LOG2),
    .WR_WIDTHU(FIFO_LOG2), .RD_WIDTHU(FIFO_LOG2)
  ) jtag_uart(.clk(MAX10_CLK1_50), .rst_n(!rst), .av_chipselect(read || write),
    .av_address(address), .av_read_n(!read), .av_write_n(!write), .av_writedata(writedata),
    .av_readdata(readdata), .av_waitrequest(waitrequest), .av_irq());

  assign LEDR = {timed_out, sink_error, 6'b0, busy, beat[25]};
endmodule
