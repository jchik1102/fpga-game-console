// Proves that the pixel pipeline never writes outside its memories for boxes inside the screen.
module gpu_store #(parameter int WIDTH = 16, WORDS = 1024, parameter INIT = "") (
  input logic clk, we, input logic [$clog2(WORDS)-1:0] w_at, r_at, input logic [WIDTH-1:0] in, output logic [WIDTH-1:0] out);
  (* anyseq *) logic [WIDTH-1:0] any_value;
  assign out = any_value;
  logic past = 0;
  always_ff @(posedge clk) begin past <= 1; if (past && we) assert (32'(w_at) < WORDS); end
endmodule

module gpu_raster_formal import gpu_pkg::*; (input logic clk, rst, job_valid, clear, texel_we, input job_t job,
  input logic [3:0] clear_top, clear_bottom, texel_in, input logic [11:0] texel_at);
  logic job_ready, idle;
  logic [10:0] pixel_at;
  logic [15:0] pixel_we;
  logic [63:0] pixel_data;
  gpu_raster dut(.*);
  logic past = 0;
  always_ff @(posedge clk) begin
    past <= 1;
    if (!past) assume (rst);
    if (job_valid) assume (job.left <= job.right && job.right <= 159 && job.top <= job.bottom && job.bottom <= 119);
    if (!idle || job_valid) assume (!clear);
    if (past && !rst && pixel_we != 0) assert (pixel_at < 1200);
    if (past) begin
      assert (!(dut.active && dut.clearing));
      if (dut.clearing) assert (dut.at < 19200);
      if (dut.active) begin
        assert (dut.j.left <= dut.j.right && dut.j.right <= 159 && dut.y <= dut.j.bottom && dut.j.bottom <= 119);
        assert (dut.x >= dut.j.left && dut.x <= dut.j.right);
        assert (32'(dut.row_at) == 32'(dut.y) * 160 && 32'(dut.at) == 32'(dut.row_at) + 32'(dut.x));
      end
      assert (!dut.t1.valid || dut.t1.at < 19200); assert (!dut.t2.valid || dut.t2.at < 19200); assert (!dut.t3.valid || dut.t3.at < 19200);
      assert (!dut.t4.valid || dut.t4.at < 19200); assert (!dut.t5.valid || dut.t5.at < 19200); assert (!dut.t6.valid || dut.t6.at < 19200);
      assert (!dut.t7.valid || dut.t7.at < 19200); assert (!dut.t8.valid || dut.t8.at < 19200);
      assert (pixel_we == 0 || pixel_at < 1200);
    end
    if (past && $past(rst) && $past(past)) assert (pixel_we == 0 && idle);
  end
endmodule
