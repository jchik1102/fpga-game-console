// Formal properties of the GPU's bus port with an arbitrary GPU core behind it.
module gpu_core (
  input logic clk, rst, input logic push, input logic [63:0] word, output logic [8:0] room, output logic drawing,
  input logic texel_we, input logic [11:0] texel_at, input logic [3:0] texel_in,
  input logic [10:0] cpu_at, input logic [15:0] cpu_we, input logic [63:0] cpu_in, output logic [63:0] cpu_out,
  input logic present, present_whole, input logic [7:0] present_sequence,
  output logic presenting, output logic [8:0] tiles, output logic [7:0] packets,
  output logic [7:0] length, input logic taken, input logic [4:0] read_at, output logic [63:0] read_data);
  (* anyseq *) logic [8:0] any_room, any_tiles;
  (* anyseq *) logic any_drawing, any_presenting;
  (* anyseq *) logic [7:0] any_packets, any_length;
  (* anyseq *) logic [63:0] any_out, any_data;
  assign room = any_room; assign tiles = any_tiles; assign drawing = any_drawing; assign presenting = any_presenting;
  assign packets = any_packets; assign length = any_length;
  always_ff @(posedge clk) begin cpu_out <= any_out; read_data <= any_data; end
  always_ff @(posedge clk) if (!rst) begin
    assert (!(push && room == 0));
    assert (!(present && (drawing || presenting || length != 0)));
    assert (!(cpu_we != 0 && cpu_at >= 1200));
    assert (32'(push) + 32'(texel_we) + 32'(cpu_we != 0) + 32'(present) <= 1);
    cover (push); cover (texel_we); cover (cpu_we == 16'h0003); cover (present); cover (taken);
  end
endmodule

module gpu_port_formal (input logic clk, input logic req_valid, rsp_ready, input soc_pkg::bus_req_t req);
  logic rst = 1, req_ready, rsp_valid;
  soc_pkg::bus_rsp_t rsp;
  always_ff @(posedge clk) rst <= 0;
  tensor_port dut(.*);
  logic past = 0, open = 0;
  logic [1:0] age = 0;
  soc_pkg::bus_req_t held;
  wire accept = req_valid && req_ready, answer = rsp_valid && rsp_ready;
  always_ff @(posedge clk) begin
    past <= 1;
    if (past && $past(req_valid && !req_ready && !rst)) assume (req_valid && $stable(req));
  end
  always_ff @(posedge clk) if (rst) begin open <= 0; age <= 0; end
  else begin
    if (accept) begin open <= 1; held <= req; age <= 0; end
    else if (answer) open <= 0;
    else if (open && !rsp_valid) age <= age + 2'd1;
    assert (!(accept && open));
    assert (!(rsp_valid && !open));
    assert (open || req_ready);
    assert (!(open && !rsp_valid && age != 0));
    if (past && $past(rsp_valid && !rsp_ready && !rst)) assert (rsp_valid && $stable(rsp));
    if (rsp_valid && rsp.error) assert (rsp.rdata == 0);
    if (rsp_valid) for (int i = 0; i < 8; i++) if (!held.mask[i]) assert (rsp.rdata[8*i +: 8] == 0);
    if (rsp_valid && held.addr[2:0] != 0) assert (rsp.error);
    if (rsp_valid && held.addr[18:14] == 5'b00100 && held.addr[2:0] == 0) assert (rsp.error == (held.addr[13:3] >= 1200));
    cover (rsp_valid && rsp.error); cover (rsp_valid && !rsp.error && rsp.rdata != 0 && held.addr[18:14] == 5'b00100);
  end
endmodule
