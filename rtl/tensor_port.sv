// Connects the tensor accelerator to the CPU's bus.
module tensor_port #(
  parameter int N = 4,
  parameter int WEIGHT_AW = 14,
  parameter int ACT_AW = 11,
  parameter int CHANNEL_AW = 8,
  parameter int ACC_AW = 8
) (
  input logic clk, rst,
  input logic req_valid,
  output logic req_ready,
  input soc_pkg::bus_req_t req,
  output logic rsp_valid,
  input logic rsp_ready,
  output soc_pkg::bus_rsp_t rsp
);
  logic high, waiting, bad, core_ready, core_valid, core_error;
  logic [31:0] core_rdata;
  wire upper = req.mask == 8'hf0;
  wire word_access = (upper || req.mask == 8'h0f) && req.addr[1:0] == 0;
  wire accept = req_valid && req_ready;
  assign req_ready = !rst && !waiting && !rsp_valid && core_ready;
  ta_core #(.ARRAY_N(N), .WEIGHT_AW(WEIGHT_AW), .ACT_AW(ACT_AW), .CHANNEL_AW(CHANNEL_AW), .ACC_AW(ACC_AW)) core(
    .clk(clk), .reset(rst), .req_valid(accept && word_access), .req_write(req.write),
    .req_addr({13'b0, req.addr[18:3], upper, 2'b00}), .req_wdata(upper ? req.wdata[63:32] : req.wdata[31:0]),
    .req_ready(core_ready), .rsp_valid(core_valid), .rsp_error(core_error), .rsp_rdata(core_rdata));
  always_ff @(posedge clk) begin
    if (rst) begin
      waiting <= 0; bad <= 0; high <= 0; rsp_valid <= 0; rsp <= '0;
    end else begin
      if (accept) begin
        waiting <= 1; bad <= !word_access; high <= upper;
      end
      if (waiting && (bad || core_valid)) begin
        waiting <= 0; rsp_valid <= 1;
        rsp.error <= bad || core_error;
        rsp.rdata <= bad ? 64'b0 : high ? {core_rdata, 32'b0} : {32'b0, core_rdata};
      end
      if (rsp_valid && rsp_ready) rsp_valid <= 0;
    end
  end
endmodule
