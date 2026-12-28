// Connects the GPU to the CPU's bus.
module tensor_port #(parameter int N = 1) (
  input logic clk, rst,
  input logic req_valid,
  output logic req_ready,
  input soc_pkg::bus_req_t req,
  output logic rsp_valid,
  input logic rsp_ready,
  output soc_pkg::bus_rsp_t rsp
);
  logic stop, reading, from_packet, presenting;
  logic drawing ;
  logic [8:0] room, tiles;
  logic [7:0] packets, length, read_mask;
  logic [63:0] picture, packet;
  wire accept = req_valid && req_ready;
  wire [18:0] at = req.addr[18:0];
  wire whole_word = req.mask == 8'hff && at[2:0] == 0;
  wire is_picture = at[18:14] == 5'b00100 && at[13:3] < 11'd1200, is_packet = at[18:8] == 11'h140,
       is_texel = at[18:15] == 4'b0011, is_register = at[18:3] < 3;
  wire can_present = !drawing && !presenting && length == 0;
  logic good;
  always_comb begin
    good = 0;
    if (at[2:0] == 0) begin
      if (is_picture) good = 1;
      else if (is_packet) good = !req.write;
      else if (is_texel) good = req.write && whole_word;
      else if (is_register) case (at[4:3])
        2'd0: good = !req.write;
        2'd1: good = !req.write || (whole_word && (!req.wdata[1] || can_present || req.wdata[0]));
        default: good = req.write && whole_word && room != 0;
      endcase
    end
  end
  wire act = accept && good && req.write, control = act && is_register && at[4:3] == 1;
  logic [15:0] lanes;
  always_comb for (int i = 0; i < 8; i++) lanes[2*i +: 2] = {2{act && is_picture && req.mask[i]}};
  assign req_ready = !rst && !reading && !rsp_valid;
  gpu_core core(.clk(clk), .rst(rst || stop), .push(act && is_register && at[4:3] == 2), .word(req.wdata), .room(room), .drawing(drawing),
    .texel_we(act && is_texel), .texel_at(at[14:3]), .texel_in(req.wdata[3:0]),
    .cpu_at(at[13:3]), .cpu_we(lanes), .cpu_in(req.wdata), .cpu_out(picture),
    .present(control && req.wdata[1] && !req.wdata[0]), .present_whole(req.wdata[2]), .present_sequence(req.wdata[15:8]),
    .presenting(presenting), .tiles(tiles), .packets(packets), .length(length), .taken(control && req.wdata[3]),
    .read_at(at[7:3]), .read_data(packet));
  logic [63:0] wide_mask, value;
  always_comb begin
    for (int i = 0; i < 8; i++) wide_mask[8*i +: 8] = {8{read_mask[i]}};
    value = at[3] ? {8'b0, packets, 7'b0, tiles, length, 7'b0, room, 6'b0, presenting, drawing} : 64'h47505531;
  end
  always_ff @(posedge clk) begin
    if (rst) begin stop <= 1; reading <= 0; rsp_valid <= 0; rsp <= '0; end
    else begin
      stop <= control && req.wdata[0];
      if (rsp_valid && rsp_ready) rsp_valid <= 0;
      if (accept) begin
        read_mask <= req.mask; from_packet <= is_packet;
        rsp.error <= !good; rsp.rdata <= 0;
        if (good && !req.write && !is_register) reading <= 1;
        else rsp_valid <= 1;
        if (good && !req.write && is_register) for (int i = 0; i < 8; i++) rsp.rdata[8*i +: 8] <= req.mask[i] ? value[8*i +: 8] : 8'b0;
      end
      if (reading) begin reading <= 0; rsp_valid <= 1; rsp.rdata <= (from_packet ? packet : picture) & wide_mask; end
    end
  end
endmodule
