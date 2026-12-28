// Testbench of the tensor accelerator's bus port.
`timescale 1ns/1ps
module tensor_tb;
  import soc_pkg::*;
  logic clk = 0, rst = 1;
  always #10 clk = ~clk;
  logic req_valid = 0, req_ready, rsp_valid, rsp_ready = 0;
  bus_req_t req = '0;
  bus_rsp_t rsp;
  tensor_port dut(.*);
  typedef struct {int kind; logic [63:0] addr; logic [7:0] mask; logic [63:0] wdata; logic error; logic [63:0] rdata;} op_t;
  op_t expected[$];
  int checks = 0, errors = 0, held = 0, waited = 0, file, line = 0;
  logic poll_busy;

  property held_response; @(posedge clk) disable iff (rst) rsp_valid && !rsp_ready |=> rsp_valid && $stable(rsp); endproperty
  assert property (held_response) else begin errors++; $display("TENSOR_FAIL response not held at %0t", $time); end
  assert property (@(posedge clk) disable iff (rst) rsp_valid |-> !req_ready) else begin errors++; $display("TENSOR_FAIL accepted during a response at %0t", $time); end

  always @(negedge clk) rsp_ready = $urandom_range(3) != 0;
  always @(posedge clk) if (!rst) begin
    if (rsp_valid && !rsp_ready) held++;
    if (req_valid && !req_ready) waited++;
    if (rsp_valid && rsp_ready) begin
      automatic op_t e;
      if (expected.size() == 0) begin errors++; $display("TENSOR_FAIL response without a request at %0t", $time); end
      else begin
        e = expected.pop_front();
        poll_busy = e.kind == 2 && rsp.rdata[e.addr[2] ? 32 : 0];
        if (!poll_busy) begin
          checks++;
          if (rsp.error !== e.error || (e.kind != 1 && rsp.rdata !== e.rdata)) begin
            errors++;
            if (errors < 10) $display("TENSOR_FAIL kind %0d addr %h mask %h: got %b %h, expected %b %h", e.kind, e.addr, e.mask, rsp.error, rsp.rdata, e.error, e.rdata);
          end
        end
      end
    end
  end

  task automatic request(input op_t o);
    req_valid = 1; req.addr = o.addr; req.mask = o.mask; req.wdata = o.wdata; req.write = o.kind == 1;
    do @(posedge clk); while (!req_ready);
    expected.push_back(o);
    @(negedge clk) req_valid = 0;
    if ($urandom_range(7) == 0) repeat ($urandom_range(4)) @(negedge clk);
  endtask
  initial begin
    automatic op_t o;
    file = $fopen("ops.txt", "r");
    if (file == 0) $fatal(1, "ops.txt missing");
    repeat (4) @(negedge clk);
    rst = 0;
    while ($fscanf(file, "%h %h %h %h %h %h", o.kind, o.addr, o.mask, o.wdata, o.error, o.rdata) == 6) begin
      request(o);
      if (o.kind == 2) begin
        wait (expected.size() == 0);
        while (poll_busy) begin @(negedge clk); request(o); wait (expected.size() == 0); end
      end
      if (errors > 20) break;
    end
    if (errors <= 20) wait (expected.size() == 0);
    if (held < 100 || waited < 100) begin errors++; $display("TENSOR_FAIL too few stalls: %0d %0d", held, waited); end
    $display("%s checks=%0d errors=%0d held=%0d waited=%0d cycles=%0d", errors ? "TENSOR_TEST_FAIL" : "TENSOR_TEST_PASS", checks, errors, held, waited, $time / 20000);
    $finish;
  end
  initial begin #400ms; $display("TENSOR_TEST_FAIL timeout"); $finish; end
endmodule
