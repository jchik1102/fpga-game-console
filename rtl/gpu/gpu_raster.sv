// Draws a triangle one pixel per clock with depth test and perspective-correct texture.
module gpu_raster import gpu_pkg::*; (
  input logic clk, rst,
  input logic job_valid,
  output logic job_ready,
  input job_t job,
  input logic clear,
  input logic [3:0] clear_top, clear_bottom,
  output logic idle,
  input logic texel_we,
  input logic [11:0] texel_at,
  input logic [3:0] texel_in,
  output logic [10:0] pixel_at,
  output logic [15:0] pixel_we,
  output logic [63:0] pixel_data
);
  job_t j;
  logic active, clearing;
  logic [3:0] upper, lower;
  logic [7:0] x;
  logic [6:0] y;
  logic [14:0] row_at, at;
  logic was_inside;
  logic signed [31:0] e [0:2], next_e [0:2];
  logic signed [33:0] v [0:2], next_v [0:2];
  wire covered = !(e[0][31] || e[1][31] || e[2][31]);
  wire row_done = x == j.right || (was_inside && !covered);
  assign job_ready = !active && !clearing;
  wire take = job_valid && job_ready;

  always_ff @(posedge clk) begin
    if (rst) begin active <= 0; clearing <= 0; end
    else begin
      if (clear) begin clearing <= 1; at <= 0; upper <= clear_top; lower <= clear_bottom; end
      if (clearing) begin
        at <= at + 15'd1;
        if (at == 15'd19199) clearing <= 0;
      end
      if (take) begin
        j <= job; active <= 1; x <= job.left; y <= job.top; was_inside <= 0;
        row_at <= 15'(job.top) * 15'd160;
        at <= 15'(job.top) * 15'd160 + 15'(job.left);
        for (int i = 0; i < 3; i++) begin
          e[i] <= job.e[i].value; next_e[i] <= job.e[i].value + 32'($signed({job.e[i].dx, 4'b0}));
          v[i] <= job.p[i].value; next_v[i] <= job.p[i].value + job.p[i].gy;
        end
      end
      if (active) begin
        if (row_done) begin
          x <= j.left; y <= y + 7'd1; was_inside <= 0;
          row_at <= row_at + 15'd160; at <= row_at + 15'd160 + 15'(j.left);
          for (int i = 0; i < 3; i++) begin
            e[i] <= next_e[i]; next_e[i] <= next_e[i] + 32'($signed({j.e[i].dx, 4'b0}));
            v[i] <= next_v[i]; next_v[i] <= next_v[i] + j.p[i].gy;
          end
          if (y == j.bottom) active <= 0;
        end else begin
          x <= x + 8'd1; at <= at + 15'd1; was_inside <= covered;
          for (int i = 0; i < 3; i++) begin
            e[i] <= e[i] - 32'($signed({j.e[i].dy, 4'b0}));
            v[i] <= v[i] + j.p[i].gx;
          end
        end
      end
    end
  end

  function automatic logic [17:0] limit(input logic signed [21:0] value, input logic [17:0] top);
    return value < 0 ? 18'd0 : value > $signed({4'b0, top}) ? top : value[17:0];
  endfunction
  typedef struct packed { logic valid; logic [14:0] at; logic [4:0] style; } tag_t;
  tag_t t1, t2, t3, t4, t5, t6, t7, t8;
  logic [15:0] q1, q2, stored, stored2, norm3;
  logic [17:0] s1, s2, s3, s4, s5, w1, w2, w3, w4, w5;
  logic [3:0] n3, n4, n5, n6;
  logic [15:0] recip_out, r5;
  logic [33:0] su6, sw6;
  logic [3:0] u7, v7, texel, colour;
  wire pass2 = t2.valid && q2 > stored2;

  logic [15:0] m;
  logic [3:0] n;
  always_comb begin
    m = q2; n = 0;
    if (m[15:8] == 0) begin m = m << 8; n = 4'd8; end
    if (m[15:12] == 0) begin m = m << 4; n = n + 4'd4; end
    if (m[15:14] == 0) begin m = m << 2; n = n + 4'd2; end
    if (!m[15]) begin m = m << 1; n = n + 4'd1; end
  end
  logic [15:0] d3;
  always_ff @(posedge clk) begin
    t1 <= {active && covered && !rst, at, j.style};
    q1 <= 16'(limit(v[0][33:12], 18'd65535)); s1 <= limit(v[1][33:12], 18'h3ffff); w1 <= limit(v[2][33:12], 18'h3ffff);
    t2 <= t1; q2 <= q1; s2 <= s1; w2 <= w1; stored2 <= stored;
    t3 <= {pass2 && !rst, t2.at, t2.style}; d3 <= q2; norm3 <= m; n3 <= n; s3 <= s2; w3 <= w2;
    t4 <= t3; n4 <= n3; s4 <= s3; w4 <= w3;
    t5 <= t4; n5 <= n4; s5 <= s4; w5 <= w4; r5 <= recip_out;
    t6 <= t5; n6 <= n5; su6 <= s5 * r5; sw6 <= w5 * r5;
    t7 <= t6; u7 <= 4'(su6 >> (5'd27 - 5'(n6))); v7 <= 4'(sw6 >> (5'd27 - 5'(n6)));
    t8 <= t7;
    if (rst) begin t1.valid <= 0; t2.valid <= 0; t3.valid <= 0; t4.valid <= 0; t5.valid <= 0; t6.valid <= 0; t7.valid <= 0; t8.valid <= 0; end
  end
  gpu_store #(.WIDTH(16), .WORDS(19200)) depth(.clk(clk), .we(clearing || t3.valid), .w_at(clearing ? at : t3.at), .in(clearing ? 16'd0 : d3),
    .r_at(at), .out(stored));
  gpu_store #(.WIDTH(16), .WORDS(512), .INIT("recip.hex")) reciprocal(.clk(clk), .we(1'b0), .w_at(9'd0), .in(16'd0), .r_at(norm3[14:6]), .out(recip_out));
  gpu_store #(.WIDTH(4), .WORDS(4096)) texture(.clk(clk), .we(texel_we), .w_at(texel_at), .in(texel_in), .r_at({t7.style[3:0], v7, u7}), .out(texel));
  assign colour = t8.style[4] ? t8.style[3:0] : texel;
  always_ff @(posedge clk) begin
    pixel_at <= clearing ? at[10:0] : t8.at[14:4];
    pixel_we <= rst ? 16'd0 : clearing ? {16{at < 15'd1200}} : t8.valid ? 16'd1 << t8.at[3:0] : 16'd0;
    pixel_data <= {16{clearing ? (at < 15'd600 ? upper : lower) : colour}};
  end
`ifndef SYNTHESIS
  always_ff @(posedge clk) if (!rst && take)
    assert (job.left <= job.right && job.right <= 159 && job.top <= job.bottom && job.bottom <= 119) else $fatal(1, "box outside the screen");
`endif
  assign idle = !active && !clearing && !(t1.valid || t2.valid || t3.valid || t4.valid || t5.valid || t6.valid || t7.valid || t8.valid || |pixel_we);
endmodule
