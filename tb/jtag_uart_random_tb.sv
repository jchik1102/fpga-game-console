// Constrained-random testbench of the JTAG UART peripheral.
`timescale 1ns/1ps
module jtag_uart_rules #(parameter int DEPTH = 16) (
  input logic clk, rst,
  input logic av_address, av_read, av_write, av_waitrequest,
  input logic [31:0] av_writedata, av_readdata,
  input logic [3:0] tx_count, rx_count,
  input logic [15:0] credit,
  input int fifo_level,
  input logic [31:0] lost
);
  int failures = 0;
  `define RULE(name, property_text) name: assert property (@(posedge clk) disable iff (rst) property_text) else begin failures++; if (failures < 4) $display("RULE_BROKEN %s at %0t", `"name`", $time); end
  `RULE(one_request, !(av_read && av_write))
  `RULE(request_held, (av_read || av_write) && av_waitrequest |=> $stable({av_read, av_write, av_address}, @(posedge clk)) && (!av_write || $stable(av_writedata, @(posedge clk))))
  `RULE(gap_after_answer, (av_read || av_write) && !av_waitrequest |=> !(av_read || av_write))
  `RULE(write_has_credit, av_write |-> credit != 0)
  `RULE(credit_is_real, int'(credit) <= DEPTH - fifo_level + 1)
  `RULE(tx_bounded, tx_count <= 8)
  `RULE(rx_bounded, rx_count <= 8)
  `RULE(room_before_read, av_read && !av_address |-> rx_count < 8)
  `RULE(nothing_lost, lost == 0)
  `RULE(transmits, tx_count != 0 && fifo_level < DEPTH |-> ##[0:24] av_write)
  `RULE(receives, rx_count < 8 |-> ##[0:24] av_read && !av_address || rx_count == 8)
endmodule

class phase_c;
  rand int cpu_gap, pc_rd, pc_wr, accesses, to_board, reset_at;
  rand bit [6:0] w_write, w_read, w_status;
  constraint speeds {
    cpu_gap dist {0 := 5, [1:4] := 1, [5:40] :/ 2};
    pc_rd dist {0 := 2, [1:10] :/ 2, [11:99] :/ 2, 100 := 3};
    pc_wr dist {0 := 1, [1:10] :/ 2, [11:99] :/ 2, 100 := 3};
    accesses inside {[20:300]};
    to_board inside {[0:300]};
    reset_at dist {-1 := 7, [0:60] :/ 1};
    pc_rd == 0 -> accesses < 120;
  }
  constraint mix {
    w_write dist {0 := 1, [1:20] :/ 2, [21:100] :/ 4};
    w_read dist {0 := 1, [1:20] :/ 2, [21:100] :/ 4};
    w_status inside {[1:20]};
  }
endclass

module jtag_uart_random_tb;
  logic clk = 0, rst = 1;
  always #10 clk = ~clk;
  logic acc = 0, wr = 0, ok, irq;
  logic [7:0] offset = 0, mask = 0;
  logic [63:0] wdata = 0, rdata;
  jtag_uart_mmio #(.FIFO_LOG2(4)) dut(.*);
  bind jtag_uart_mmio jtag_uart_rules rules(.*, .fifo_level(int'(link.wcount) + int'(link.fifo_wr)), .lost(link.dropped));

  int checks = 0, errors = 0, pc_rd = 0, pc_wr = 0, resets = 0, at_pc;
  byte unsigned pc_front;
  byte unsigned to_board[$], from_board[$], want_board[$], want_pc[$];
  logic [1:0] ctrl = 0;
  logic flag = 0;
  function automatic void check(input bit good, input string what);
    checks++;
    if (!good) begin errors++; if (errors < 4) $display("MISMATCH %s at %0t", what, $time); end
  endfunction

  covergroup cg @(negedge clk);
    option.per_instance = 1;
    tx: coverpoint dut.tx_count { bins zero = {0}; bins some = {[1:7]}; bins full = {8}; }
    rx: coverpoint dut.rx_count { bins zero = {0}; bins some = {[1:7]}; bins full = {8}; }
    fifo: coverpoint dut.link.wcount { bins zero = {0}; bins some = {[1:15]}; bins full = {16}; }
    credit: coverpoint dut.credit { bins none = {0}; bins one = {1}; bins more = {[2:16]}; }
    bus: coverpoint dut.bus;
    in_reset: coverpoint rst;
    levels: cross tx, rx;
    held_back: cross tx, fifo { ignore_bins rare = binsof(tx.some) && binsof(fifo.zero); }
  endgroup
  cg coverage_i = new();

  always @(negedge clk) begin
    dut.link.host_wr = 0;
    dut.link.host_rd = 0;
    if (!rst) begin
      if (to_board.size() != 0 && !dut.link.host_full && $urandom_range(99) < pc_wr) begin
        dut.link.host_wr = 1; dut.link.host_wdata = to_board.pop_front();
      end
      if (!dut.link.host_empty && $urandom_range(99) < pc_rd) begin
        dut.link.host_rd = 1;
        at_pc = -1;
        if (want_pc.size() != 0) begin pc_front = want_pc.pop_front(); at_pc = int'(pc_front); end
        check(int'(dut.link.host_rdata) == at_pc, "byte at the PC");
      end
      #3 check(irq == ((ctrl[0] && dut.rx_count != 0) || (ctrl[1] && dut.tx_count == 0)), "interrupt");
    end
  end

  task automatic access(input bit write, input logic [7:0] at, input logic [63:0] value, input logic [7:0] lanes);
    logic full;
    int expected;
    byte unsigned front;
    @(negedge clk);
    #5 acc = 1; wr = write; offset = at; wdata = value; mask = lanes;
    #1 full = dut.tx_count == 8;
    check(ok == (at inside {8'h00, 8'h08, 8'h10, 8'h18, 8'h20}), "register decode");
    if (!write) case (at)
      8'h08: begin
        check(rdata[63:9] == 0 && (rdata[8] || rdata == 0), "RX format");
        if (rdata[8]) begin
          expected = -1;
          if (want_board.size() != 0) begin front = want_board.pop_front(); expected = int'(front); end
          check(int'(rdata[7:0]) == expected, "received byte");
        end
      end
      8'h10: check(rdata == {58'b0, flag, 2'b00, dut.rx_count != 0, dut.tx_count == 0, full}, "STATUS");
      8'h18: check(rdata == {62'b0, ctrl}, "CTRL");
      default: check(rdata == 0, "zero register");
    endcase
    else if (lanes[0]) case (at)
      8'h00: if (full) flag = 1; else want_pc.push_back(value[7:0]);
      8'h10: if (value[5]) flag = 0;
      8'h18: ctrl = value[1:0];
      default: ;
    endcase
    @(posedge clk) #1 acc = 0;
  endtask

  task automatic run_phase(input phase_c p);
    byte unsigned b;
    pc_rd = p.pc_rd; pc_wr = p.pc_wr;
    for (int i = 0; i < p.to_board; i++) begin b = 8'($urandom); to_board.push_back(b); want_board.push_back(b); end
    for (int i = 0; i < p.accesses; i++) begin
      repeat ($urandom_range(p.cpu_gap)) @(negedge clk);
      if (i == p.reset_at) begin
        @(negedge clk) #6 rst = 1;
        to_board.delete(); want_board.delete(); want_pc.delete(); ctrl = 0; flag = 0; resets++;
        repeat ($urandom_range(1, 4)) @(negedge clk);
        #6 rst = 0;
      end
      randcase
        p.w_write:  access(1, 8'h00, {$urandom, $urandom}, $urandom_range(9) ? 8'h01 : 8'hfe);
        p.w_read:   access(0, 8'h08, 0, 8'hff);
        p.w_status: access(0, 8'h10, 0, 8'hff);
        2:          access(1, 8'h10, 64'($urandom), 8'hff);
        2:          access(1, 8'h18, 64'($urandom), 8'hff);
        2:          access(0, 8'h18, 0, 8'hff);
        1:          access($urandom_range(1), 8'h20, 64'($urandom), 8'hff);
        1:          access($urandom_range(1), 8'($urandom_range(5, 31) * 8), 64'($urandom), 8'hff);
      endcase
    end
  endtask
  task automatic drain();
    int left;
    pc_rd = 100; pc_wr = 100;
    left = want_board.size() + want_pc.size();
    for (int still = 0; left != 0 && still < 200; still++) begin
      access(0, 8'h08, 0, 8'hff);
      if (want_board.size() + want_pc.size() != left) still = 0;
      left = want_board.size() + want_pc.size();
    end
    check(want_board.size() == 0, "bytes to the board missing");
    check(want_pc.size() == 0, "bytes to the PC missing");
  endtask

  initial begin
    automatic phase_c p = new();
    automatic int phases = 150;
    void'($value$plusargs("PHASES=%d", phases));
    repeat (3) @(negedge clk);
    #6 rst = 0;
    for (int i = 0; i < phases && errors == 0; i++) begin
      if (!p.randomize()) $fatal(1, "randomize");
      run_phase(p);
      if ($urandom_range(3) == 0) drain();
    end
    drain();
    errors += dut.rules.failures;
    if (coverage_i.get_inst_coverage() < 100.0) $display("COVERAGE_INCOMPLETE %0.1f", coverage_i.get_inst_coverage());
    $display("%s checks=%0d errors=%0d resets=%0d coverage=%0.1f cycles=%0d", errors ? "JTAG_RANDOM_FAIL" : "JTAG_RANDOM_PASS", checks, errors, resets, coverage_i.get_inst_coverage(), $time / 20000);
    $finish;
  end
  initial begin #100ms; $display("JTAG_RANDOM_FAIL timeout"); $finish; end
endmodule
