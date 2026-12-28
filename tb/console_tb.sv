// XSim testbench of the whole console with a scripted PC.
`timescale 1ns/1ps
module console_tb #(parameter int TENSOR_N = 0, parameter int GPU = 0);
  logic clk = 0;
  always #10 clk = ~clk;
  logic [1:0] KEY = 2'b11;
  logic [9:0] SW = 0, LEDR;
  logic [7:0] HEX0, HEX1, HEX2, HEX3, HEX4, HEX5;
  logic [12:0] DRAM_ADDR;
  logic [1:0] DRAM_BA;
  logic DRAM_CAS_N, DRAM_RAS_N, DRAM_WE_N, DRAM_CS_N, DRAM_CKE, DRAM_CLK, DRAM_LDQM, DRAM_UDQM;
  wire [15:0] DRAM_DQ;
  console_top #(.TENSOR_N(TENSOR_N)) dut(.MAX10_CLK1_50(clk), .*);
  sdram_model sdram(.clk(DRAM_CLK), .cke(DRAM_CKE), .cs_n(DRAM_CS_N), .ras_n(DRAM_RAS_N), .cas_n(DRAM_CAS_N),
    .we_n(DRAM_WE_N), .ba(DRAM_BA), .a(DRAM_ADDR), .dqm({DRAM_UDQM, DRAM_LDQM}), .dq(DRAM_DQ));

  int script, from_board, frames, code, value, read_rate = 0, fb_word;
  int unsigned sent = 0, received = 0, dumped = 0;
  string op;
  always @(negedge dut.clk) begin
    dut.soc.pipeline.jtag_serial.port.link.host_rd = 0;
    if (!dut.cpu_rst && !dut.soc.pipeline.jtag_serial.port.link.host_empty && $urandom_range(999) < read_rate) begin
      dut.soc.pipeline.jtag_serial.port.link.host_rd = 1;
      $fwrite(from_board, "%02x\n", dut.soc.pipeline.jtag_serial.port.link.host_rdata);
      received++;
    end
    if (dut.status_valid && !GPU) begin
      $fwrite(frames, "%0d ", dut.status[31:16]);
      for (int i = 0; i < 1200; i++)
        $fwrite(frames, "%02x%02x%02x%02x%02x%02x%02x%02x",
          dut.soc.ram.lanes[0].data[fb_word + i], dut.soc.ram.lanes[1].data[fb_word + i],
          dut.soc.ram.lanes[2].data[fb_word + i], dut.soc.ram.lanes[3].data[fb_word + i],
          dut.soc.ram.lanes[4].data[fb_word + i], dut.soc.ram.lanes[5].data[fb_word + i],
          dut.soc.ram.lanes[6].data[fb_word + i], dut.soc.ram.lanes[7].data[fb_word + i]);
      $fwrite(frames, "\n");
      dumped++;
    end
    if (dut.halted) $fatal(1, "CPU halted");
    if (dut.status[2]) $fatal(1, "Kernel crashed");
  end
  generate if (GPU) begin : from_gpu
    logic [63:0] picture [0:1199];
    genvar i;
    for (i = 0; i < 16; i++) begin : lane
      always @(negedge dut.clk) if (dut.status_valid)
        for (int k = 0; k < 1200; k++) picture[k][4*i +: 4] = dut.soc.pipeline.tensor.port.core.pixels.lane[i].ram.data[k];
    end
    always @(posedge dut.clk) if (dut.status_valid) begin
      $fwrite(frames, "%0d ", dut.status[31:16]);
      for (int k = 0; k < 1200; k++) for (int b = 0; b < 8; b++) $fwrite(frames, "%02x", picture[k][8*b +: 8]);
      $fwrite(frames, "\n");
      dumped++;
    end
  end endgenerate
  initial begin
    if (!$value$plusargs("FB_WORD=%d", fb_word)) $fatal(1, "FB_WORD required");
    script = $fopen("pc_script.txt", "r");
    from_board = $fopen("from_board.txt", "w");
    frames = $fopen("frames.txt", "w");
    if (script == 0) $fatal(1, "pc_script.txt missing");
    while ($fscanf(script, "%s %h", op, value) == 2) begin
      case (op)
        "W": repeat (value) @(negedge dut.clk);
        "R": read_rate = value;
        "K": begin KEY[0] = 0; repeat (value) @(negedge dut.clk); KEY[0] = 1; end
        "B": begin
          @(negedge dut.clk);
          while (dut.soc.pipeline.jtag_serial.port.link.host_full) @(negedge dut.clk);
          dut.soc.pipeline.jtag_serial.port.link.host_wr = 1;
          dut.soc.pipeline.jtag_serial.port.link.host_wdata = 8'(value);
          @(negedge dut.clk) dut.soc.pipeline.jtag_serial.port.link.host_wr = 0;
          sent++;
        end
        default: $fatal(1, "Bad script line %s", op);
      endcase
    end
    if (sdram.errors) $fatal(1, "SDRAM model reported %0d errors", sdram.errors);
    if (dut.soc.pipeline.jtag_serial.port.link.dropped != 0) $fatal(1, "Bytes written to a full JTAG FIFO");
    if (LEDR[3:1] !== 3'b111 || LEDR[9] !== 0) $fatal(1, "LEDs %b: SDRAM, check or link off", LEDR);
    $display("CONSOLE_TB_DONE sent=%0d received=%0d frames=%0d cycles=%0d", sent, received, dumped, $time / 20000);
    $fclose(from_board); $fclose(frames);
    $finish;
  end
endmodule
