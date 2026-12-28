// Top level of the console on the DE10-Lite: CPU, caches, SDRAM, JTAG UART and an optional accelerator.
module console_top #(
  parameter IMAGE_FILE = "kernel_words.hex",
  parameter int IMAGE_WORDS = 2048,
  parameter int TENSOR_N = 0,
  parameter SDRAM_PHASE_PS = "-3000"
) (
  input logic MAX10_CLK1_50,
  input logic [1:0] KEY,
  input logic [9:0] SW,
  output logic [9:0] LEDR,
  output logic [7:0] HEX0, HEX1, HEX2, HEX3, HEX4, HEX5,
  output logic [12:0] DRAM_ADDR,
  output logic [1:0] DRAM_BA,
  output logic DRAM_CAS_N, DRAM_RAS_N, DRAM_WE_N, DRAM_CS_N, DRAM_CKE, DRAM_CLK, DRAM_LDQM, DRAM_UDQM,
  inout wire [15:0] DRAM_DQ
);
  import soc_pkg::*;
  localparam logic [63:0] STATUS = platform_pkg::RAM_BASE + 64'hff00;
  localparam int RAM_WORDS = int'(platform_pkg::RAM_BYTES / 8);
  logic clk, pll_locked;
  sdram_pll #(.SDRAM_PHASE_PS(SDRAM_PHASE_PS)) pll(.inclk(MAX10_CLK1_50), .c0(clk), .c1(DRAM_CLK), .locked(pll_locked));

  logic [1:0] key_sync [0:1];
  logic [1:0] lock_sync = 0;
  logic [7:0] por_count = 0;
  logic sdram_rst, system_rst;
  always_ff @(posedge clk) begin
    key_sync[0] <= KEY; key_sync[1] <= key_sync[0];
    lock_sync <= {lock_sync[0], pll_locked};
    if (!lock_sync[1]) por_count <= 0;
    else if (por_count != 8'hff) por_count <= por_count + 8'd1;
  end
  assign sdram_rst = por_count != 8'hff;
  assign system_rst = sdram_rst || !key_sync[1][0];

  logic [13:0] load_index;
  logic [12:0] load_word;
  logic [63:0] rom_q;
  logic load_we, load_from_rom, cpu_rst;
  boot_rom #(.WORDS(IMAGE_WORDS), .INIT_FILE(IMAGE_FILE)) image_rom(.clk(clk),
    .addr(load_index[$clog2(IMAGE_WORDS)-1:0]), .q(rom_q));
  always_ff @(posedge clk) begin
    load_from_rom <= load_index < IMAGE_WORDS;
    if (system_rst) begin
      load_index <= 0; load_we <= 0; load_word <= 0;
    end else begin
      load_we <= load_index < RAM_WORDS;
      load_word <= load_index[12:0];
      if (load_index <= RAM_WORDS) load_index <= load_index + 14'd1;
    end
  end
  assign cpu_rst = system_rst || load_index <= RAM_WORDS;

  retire_t trace;
  logic trace_valid, halted, req_valid, req_ready, rsp_valid, rsp_ready;
  bus2_req_t req;
  bus2_rsp_t rsp;
  cpu_soc #(.PIPELINE(1), .SDRAM(1), .CACHE(1), .JTAG_UART(1), .TENSOR_N(TENSOR_N)) soc(.clk(clk), .rst(cpu_rst),
    .loader_we(load_we), .loader_word(load_word), .loader_data(load_from_rom ? rom_q : 64'b0),
    .trace_valid(trace_valid), .trace(trace), .halted(halted),
    .event_retired(), .event_mem_wait(), .event_arith_wait(), .event_fetch_wait(), .event_load_use(), .event_redirect(),
    .uart_tx(), .uart_rx(1'b1), .cache_enable_init(2'b11),
    .sdram_req_valid(req_valid), .sdram_req_ready(req_ready), .sdram_req(req),
    .sdram_rsp_valid(rsp_valid), .sdram_rsp_ready(rsp_ready), .sdram_rsp(rsp));

  logic init_done, dq_oe;
  logic [15:0] dq_o;
  sdram_ctrl ctrl(.clk(clk), .rst(sdram_rst), .bus_rst(cpu_rst),
    .req_valid(req_valid), .req_ready(req_ready), .req(req), .rsp_valid(rsp_valid), .rsp_ready(rsp_ready),
    .rsp(rsp), .init_done(init_done),
    .sdram_cke(DRAM_CKE), .sdram_cs_n(DRAM_CS_N), .sdram_ras_n(DRAM_RAS_N), .sdram_cas_n(DRAM_CAS_N),
    .sdram_we_n(DRAM_WE_N), .sdram_ba(DRAM_BA), .sdram_a(DRAM_ADDR), .sdram_dqm({DRAM_UDQM, DRAM_LDQM}),
    .sdram_dq_o(dq_o), .sdram_dq_oe(dq_oe), .sdram_dq_i(DRAM_DQ), .extra_wait(2'b00), .extra_capture(1'b0));
  assign DRAM_DQ = dq_oe ? dq_o : 16'bz;

  logic [31:0] status;
  logic status_valid;
  logic [25:0] heartbeat = 0;
  always_ff @(posedge clk) begin
    status_valid <= !cpu_rst && trace_valid && !trace.trap && trace.mem_wmask == 8'hff && trace.mem_addr == STATUS;
    if (cpu_rst) status <= 0;
    else if (trace_valid && !trace.trap && trace.mem_wmask == 8'hff && trace.mem_addr == STATUS) status <= trace.mem_wdata[31:0];
    heartbeat <= heartbeat + 26'd1;
    LEDR <= {status[2] || halted, 5'b0, status[0], status[1], init_done, heartbeat[25]};
  end
  assign {HEX0, HEX1, HEX2, HEX3, HEX4, HEX5} = '1;
endmodule
