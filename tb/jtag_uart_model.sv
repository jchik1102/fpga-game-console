// Behavioural model of Intel's JTAG UART.
module jtag_uart_model #(parameter int WR_DEPTH = 64, parameter int RD_DEPTH = 64) (
  input  logic        clk, rst,
  input  logic        av_address, av_read, av_write,
  input  logic [31:0] av_writedata,
  output logic [31:0] av_readdata,
  output logic        av_waitrequest,
  input  logic        host_wr,
  input  logic [7:0]  host_wdata,
  output logic        host_full,
  input  logic        host_rd,
  output logic        host_rvalid,
  output logic [7:0]  host_rdata
);
  byte unsigned wfifo[$], rfifo[$];
  int dropped = 0;
  logic fifo_wr, read_0, rvalid;
  logic [7:0] q;
  int space;

  always @(posedge clk) begin
    host_rvalid <= 1'b0;
    if (rst) begin
      wfifo.delete(); rfifo.delete();
      av_waitrequest <= 1'b1; fifo_wr <= 0; read_0 <= 0; rvalid <= 0; q <= 0;
    end else begin
      automatic bit request = (av_read || av_write) && av_waitrequest;
      automatic bit full = wfifo.size() >= WR_DEPTH;
      av_waitrequest <= !request;
      read_0 <= 1'b0;
      fifo_wr <= 1'b0;
      if (host_rd && wfifo.size() != 0) begin host_rdata <= wfifo.pop_front(); host_rvalid <= 1'b1; end
      if (fifo_wr) wfifo.push_back(av_writedata[7:0]);
      if (request && av_write && !av_address) begin
        fifo_wr <= !full;
        if (full) dropped++;
      end
      if (request && av_read && !av_address) begin
        read_0 <= 1'b1;
        rvalid <= rfifo.size() != 0;
        if (rfifo.size() != 0) q <= rfifo.pop_front();
      end
      if (host_wr && rfifo.size() < RD_DEPTH) rfifo.push_back(host_wdata);
    end
    host_full <= rfifo.size() >= RD_DEPTH;
  end
  always_comb av_readdata = read_0 ? {16'(0), rvalid, 7'b0, q} : {16'(space), 16'b0};
  always @(negedge clk) space = WR_DEPTH - wfifo.size();
endmodule
