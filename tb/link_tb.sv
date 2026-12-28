// Testbench of the USB link test engine.
module link_tb;
  localparam int DEPTH = 64;
  localparam int TIMEOUT = 3000;
  logic clk = 0, rst = 1;
  always #10 clk = ~clk;
  logic a, r, w, wait_n, busy, sink_error, timed_out;
  logic [31:0] wd, rd;
  logic host_wr = 0, host_full, host_rd = 0, host_rvalid;
  logic [7:0] host_wdata = 0, host_rdata;

  link_engine #(.WR_LOG2(6), .RD_LOG2(6), .TIMEOUT(TIMEOUT)) dut(.clk(clk), .rst(rst),
    .av_address(a), .av_read(r), .av_write(w), .av_writedata(wd), .av_readdata(rd), .av_waitrequest(wait_n),
    .busy(busy), .sink_error(sink_error), .timed_out(timed_out));
  jtag_uart_model #(.WR_DEPTH(DEPTH), .RD_DEPTH(DEPTH)) uart(.clk(clk), .rst(rst),
    .av_address(a), .av_read(r), .av_write(w), .av_writedata(wd), .av_readdata(rd), .av_waitrequest(wait_n),
    .host_wr(host_wr), .host_wdata(host_wdata), .host_full(host_full),
    .host_rd(host_rd), .host_rvalid(host_rvalid), .host_rdata(host_rdata));

  byte unsigned to_board[$], from_board[$];
  int rd_percent = 100, wr_percent = 100, checks = 0;
  always @(negedge clk) begin
    host_wr = 0;
    if (!rst && to_board.size() != 0 && !host_full && $urandom_range(99) < wr_percent) begin
      host_wr = 1; host_wdata = to_board.pop_front();
    end
    host_rd = !rst && $urandom_range(99) < rd_percent;
    if (host_rvalid) from_board.push_back(host_rdata);
  end

  function automatic logic [31:0] next(input logic [31:0] s);
    s ^= s << 13; s ^= s >> 17; s ^= s << 5; return s;
  endfunction
  task automatic check(input bit ok, input string what);
    checks++;
    if (!ok) $fatal(1, "LINK_TEST_FAIL: %s", what);
  endtask
  task automatic command(input byte unsigned op, input int n);
    to_board.push_back(op);
    for (int i = 0; i < 4; i++) to_board.push_back(8'(n >> (8 * i)));
  endtask
  task automatic pattern(input int n, input int corrupt = -1);
    automatic logic [31:0] s = 32'h1BADF00D;
    for (int i = 0; i < n; i++) begin
      to_board.push_back(i == corrupt ? ~s[7:0] : s[7:0]); s = next(s);
    end
  endtask
  task automatic expect_bytes(input int n);
    automatic int limit = 0;
    while (from_board.size() < n && limit < 400_000) begin @(posedge clk); limit++; end
    check(from_board.size() >= n, $sformatf("expected %0d bytes, got %0d", n, from_board.size()));
  endtask
  function automatic int word();
    logic [31:0] v;
    for (int i = 0; i < 4; i++) v[8*i +: 8] = from_board.pop_front();
    return v;
  endfunction
  task automatic check_source(input int n);
    automatic logic [31:0] s = 32'h1BADF00D;
    expect_bytes(n);
    for (int i = 0; i < n; i++) begin
      check(from_board.pop_front() == s[7:0], $sformatf("source byte %0d", i)); s = next(s);
    end
  endtask
  task automatic check_sink(input int n, input int errors);
    expect_bytes(13);
    check(from_board.pop_front() == "k", "sink reply marker");
    check(word() == n, "sink byte count");
    check(word() == errors, "sink error count");
    void'(word());
  endtask
  task automatic check_echo(input int n);
    expect_bytes(n);
    for (int i = 0; i < n; i++) check(from_board.pop_front() == 8'(i * 7 + (i >> 8)), $sformatf("echo byte %0d", i));
  endtask
  task automatic check_quiet();
    repeat (600) @(posedge clk);
    check(from_board.size() == 0 && !busy, "extra bytes or engine still busy");
  endtask

  int total;
  int speeds[4][2] = '{'{100, 100}, '{2, 100}, '{100, 2}, '{30, 30}};
  initial begin
    repeat (5) @(posedge clk);
    rst <= 0;
    foreach (speeds[k]) begin
      rd_percent = speeds[k][0]; wr_percent = speeds[k][1];
      command("I", 0);
      expect_bytes(8);
      check(from_board.pop_front() == "i" && from_board.pop_front() == "L" && from_board.pop_front() == "N"
            && from_board.pop_front() == "K" && from_board.pop_front() == 1 && from_board.pop_front() == 6
            && from_board.pop_front() == 6 && from_board.pop_front() == 0, "info reply");
      command("S", 2000); expect_bytes(2000);
      total = 0;
      foreach (from_board[i]) total += int'(from_board[i]);
      check(total == 260022, "pattern differs from the PC tool's");
      check_source(2000);
      command("K", 2000); pattern(2000); check_sink(2000, 0);
      check(!sink_error, "sink_error set by a clean run");
      command("E", 2000);
      for (int i = 0; i < 2000; i++) to_board.push_back(8'(i * 7 + (i >> 8)));
      check_echo(2000);
      command("S", 0); command("K", 0); command("S", 100); command("K", 50); pattern(50); command("S", 1);
      check_sink(0, 0); check_source(100); check_sink(50, 0); check_source(1);
      check_quiet();
    end
    rd_percent = 0; wr_percent = 100;
    command("S", 500);
    repeat (TIMEOUT / 2) @(posedge clk);
    check(uart.wfifo.size() == DEPTH, "FIFO should be full while the PC is not reading");
    rd_percent = 100; check_source(500);
    command("K", 300); pattern(300, 123); check_sink(300, 1);
    check(sink_error && !timed_out, "flags after one bad byte");
    to_board.push_back(8'h00); to_board.push_back(8'hff); command("S", 10); check_source(10);
    command("K", 100); pattern(40);
    repeat (TIMEOUT + 2000) @(posedge clk);
    check(timed_out && !busy, "timeout"); check(from_board.size() == 0, "no reply after a timeout");
    command("S", 20); check_source(20);
    check_quiet();
    check(uart.dropped == 0, "bytes written to a full FIFO");
    $display("LINK_TEST_PASS checks=%0d", checks);
    $finish;
  end
endmodule
