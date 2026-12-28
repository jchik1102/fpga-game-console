// The GPU's picture, depth and texture memories in M9K blocks.
module gpu_pixels (
  input logic clk,
  input logic [10:0] a_at, input logic [15:0] a_we, input logic [63:0] a_in, output logic [63:0] a_out,
  input logic [10:0] b_at, input logic [15:0] b_we, input logic [63:0] b_in, output logic [63:0] b_out
);
  genvar i;
  generate for (i = 0; i < 16; i = i + 1) begin : lane
    gpu_lane ram(.clk(clk), .a_at(a_at), .a_we(a_we[i]), .a_in(a_in[4*i +: 4]), .a_out(a_out[4*i +: 4]),
      .b_at(b_at), .b_we(b_we[i]), .b_in(b_in[4*i +: 4]), .b_out(b_out[4*i +: 4]));
  end endgenerate
endmodule

module gpu_lane (
  input logic clk, a_we, b_we,
  input logic [10:0] a_at, b_at,
  input logic [3:0] a_in, b_in,
  output logic [3:0] a_out, b_out
);
  (* ramstyle = "M9K, no_rw_check" *) reg [3:0] data [2047:0];
  always @(posedge clk)
    if (a_we) begin data[a_at] <= a_in; a_out <= a_in; end
    else a_out <= data[a_at];
  always @(posedge clk)
    if (b_we) begin data[b_at] <= b_in; b_out <= b_in; end
    else b_out <= data[b_at];
endmodule

module gpu_store #(parameter int WIDTH = 16, WORDS = 1024, parameter INIT = "") (
  input logic clk, we,
  input logic [$clog2(WORDS)-1:0] w_at, r_at,
  input logic [WIDTH-1:0] in,
  output logic [WIDTH-1:0] out
);
  (* ramstyle = "M9K, no_rw_check" *) logic [WIDTH-1:0] data [0:WORDS-1] ;
  initial if (INIT != "") $readmemh(INIT, data);
  always_ff @(posedge clk) begin
    if (we) data[w_at] <= in;
    out <= data[r_at];
  end
endmodule
