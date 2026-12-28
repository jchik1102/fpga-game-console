// Turns three vertices into a pixel box, edge functions and gradients.
package gpu_pkg;
  typedef struct packed { logic signed [13:0] x, y; logic [15:0] q; logic [17:0] s, t; } vertex_t;
  typedef struct packed { logic signed [33:0] value, gx, gy; } plane_t;
  typedef struct packed { logic signed [31:0] value; logic signed [14:0] dx, dy; } edge_t;
  typedef struct packed {
    logic [7:0] left, right;
    logic [6:0] top, bottom;
    logic [4:0] style;
    edge_t [2:0] e;
    plane_t [2:0] p;
  } job_t;
endpackage

module gpu_setup import gpu_pkg::*; (
  input logic clk, rst,
  input logic start,
  input vertex_t [2:0] vertices,
  input logic [4:0] style,
  output logic ready,
  output logic job_valid,
  input logic job_ready,
  output job_t job
);
  typedef enum logic [3:0] {IDLE, BOX, CUT, AREA, CHECK, EDGES, SLOPES, LOAD, DIVIDE, SIGN, BEGIN, STORE, DONE} state_t;
  state_t state;
  logic [2:0] step;
  logic [1:0] which;
  logic [5:0] count;
  logic signed [14:0] dx [0:2], dy [0:2];
  logic signed [14:0] ox, oy;
  logic signed [31:0] sum_e;
  logic signed [50:0] sum;
  logic signed [31:0] area;
  logic signed [14:0] cx, cy;
  logic signed [13:0] min_x, max_x, min_y, max_y;
  logic signed [10:0] box_l, box_r, box_t, box_b;
  assign ready = state == IDLE;
  assign job_valid = state == DONE;

  logic signed [33:0] ma;
  logic signed [18:0] mb;
  logic signed [52:0] product;
  always_ff @(posedge clk) product <= ma * mb;

  function automatic logic [17:0] pick(input vertex_t v, input logic [1:0] n);
    return n == 0 ? {2'b0, v.q} : n == 1 ? v.s : v.t;
  endfunction
  function automatic logic signed [13:0] least(input logic signed [13:0] a, b); return a < b ? a : b; endfunction
  function automatic logic signed [13:0] most(input logic signed [13:0] a, b); return a > b ? a : b; endfunction
  logic signed [18:0] d1, d2;
  always_ff @(posedge clk) begin
    d1 <= $signed({1'b0, pick(vertices[1], which)}) - $signed({1'b0, pick(vertices[0], which)});
    d2 <= $signed({1'b0, pick(vertices[2], which)}) - $signed({1'b0, pick(vertices[0], which)});
  end

  logic [34:0] num [0:1];
  logic [30:0] rest [0:1];
  logic [33:0] quotient [0:1];
  logic negative [0:1];
  logic signed [33:0] slope [0:1];
  logic [31:0] trial [0:1];
  logic [32:0] left_over [0:1];
  always_comb for (int i = 0; i < 2; i++) begin
    trial[i] = {rest[i], num[i][34]};
    left_over[i] = {1'b0, trial[i]} - {1'b0, area};
  end

  vertex_t v0, corner;
  assign v0 = vertices[0];
  assign corner = vertices[which];
  wire own = dy[which] < 0 || (dy[which] == 0 && dx[which] > 0);
  always_ff @(posedge clk) begin
    if (rst) begin state <= IDLE; step <= 0; which <= 0; count <= 0; end
    else begin
      step <= step + 3'd1;
      case (state)
        IDLE: begin
          step <= 0; which <= 0;
          if (start) begin state <= BOX; job.style <= style; job.p <= '0; end
        end
        BOX: begin
          for (int i = 0; i < 3; i++) begin
            dx[i] <= 15'(vertices[(i + 1) % 3].x) - 15'(vertices[i].x);
            dy[i] <= 15'(vertices[(i + 1) % 3].y) - 15'(vertices[i].y);
          end
          ox <= 15'(vertices[2].x) - 15'(v0.x);
          oy <= 15'(vertices[2].y) - 15'(v0.y);
          if (step == 0) begin
            min_x <= least(v0.x, vertices[1].x); max_x <= most(v0.x, vertices[1].x);
            min_y <= least(v0.y, vertices[1].y); max_y <= most(v0.y, vertices[1].y);
          end else if (step == 1) begin
            min_x <= least(min_x, vertices[2].x); max_x <= most(max_x, vertices[2].x);
            min_y <= least(min_y, vertices[2].y); max_y <= most(max_y, vertices[2].y);
          end else begin
            box_l <= 11'((15'(min_x) + 15'sd7) >>> 4); box_r <= 11'((15'(max_x) - 15'sd8) >>> 4);
            box_t <= 11'((15'(min_y) + 15'sd7) >>> 4); box_b <= 11'((15'(max_y) - 15'sd8) >>> 4);
            state <= CUT; step <= 0;
          end
        end
        CUT: begin
          job.left <= box_l < 0 ? 8'd0 : box_l[7:0]; job.right <= box_r > 11'sd159 ? 8'd159 : box_r[7:0];
          job.top <= box_t < 0 ? 7'd0 : box_t[6:0]; job.bottom <= box_b > 11'sd119 ? 7'd119 : box_b[6:0];
          state <= box_l > 11'sd159 || box_r < 0 || box_t > 11'sd119 || box_b < 0 || box_l > box_r || box_t > box_b ? IDLE : AREA;
          step <= 0;
        end
        AREA: begin
          if (step == 0) begin ma <= 34'(dx[0]); mb <= 19'(oy); end
          if (step == 1) begin ma <= 34'(dy[0]); mb <= 19'(ox); end
          if (step == 2) area <= product[31:0];
          if (step == 3) begin area <= area - product[31:0]; state <= CHECK; end
        end
        CHECK: begin state <= area <= 0 ? IDLE : EDGES; step <= 0; which <= 0; end
        EDGES: begin
          if (step == 0) begin
            cx <= 15'($signed({3'b0, job.left, 4'd8})) - 15'(corner.x);
            cy <= 15'($signed({4'b0, job.top, 4'd8})) - 15'(corner.y);
          end
          if (step == 1) begin ma <= 34'(dx[which]); mb <= 19'(cy); end
          if (step == 2) begin ma <= 34'(dy[which]); mb <= 19'(cx); end
          if (step == 3) sum_e <= product[31:0];
          if (step == 4) sum_e <= sum_e - product[31:0];
          if (step == 5) begin
            job.e[which] <= {own ? sum_e : sum_e - 32'sd1, dx[which], dy[which]};
            step <= 0;
            which <= which == 2 ? 2'd0 : which + 2'd1;
            if (which == 2) begin state <= SLOPES; end
          end
        end
        SLOPES: begin
          if (step == 1) begin ma <= 34'(d1); mb <= 19'(oy); end
          if (step == 2) begin ma <= 34'(d2); mb <= 19'(dy[0]); end
          if (step == 3) begin sum <= 51'(product); ma <= 34'(d2); mb <= 19'(dx[0]); end
          if (step == 4) begin sum <= sum - 51'(product); ma <= 34'(d1); mb <= 19'(ox); end
          if (step == 5) begin num[0] <= 35'(sum < 0 ? -sum : sum); negative[0] <= sum < 0; sum <= 51'(product); end
          if (step == 6) begin sum <= sum - 51'(product); state <= LOAD; step <= 0; end
        end
        LOAD: begin
          num[1] <= 35'(sum < 0 ? -sum : sum); negative[1] <= sum < 0;
          rest[0] <= 0; rest[1] <= 0; count <= 6'd50;
          state <= DIVIDE;
        end
        DIVIDE: begin
          for (int i = 0; i < 2; i++) begin
            rest[i] <= left_over[i][32] ? trial[i][30:0] : left_over[i][30:0];
            quotient[i] <= {quotient[i][32:0], !left_over[i][32]};
            num[i] <= {num[i][33:0], 1'b0};
          end
          count <= count - 6'd1;
          if (count == 0) state <= SIGN;
        end
        SIGN: begin
          for (int i = 0; i < 2; i++) slope[i] <= negative[i] ? -quotient[i] : quotient[i];
          cx <= 15'($signed({3'b0, job.left, 4'd8})) - 15'(v0.x);
          cy <= 15'($signed({4'b0, job.top, 4'd8})) - 15'(v0.y);
          state <= BEGIN; step <= 0;
        end
        BEGIN: begin
          if (step == 0) begin ma <= slope[0]; mb <= 19'(cx); end
          if (step == 1) begin ma <= slope[1]; mb <= 19'(cy); end
          if (step == 2) sum <= 51'(product);
          if (step == 3) begin sum <= sum + 51'(product); state <= STORE; end
        end
        STORE: begin
          job.p[which] <= {34'(sum >>> 4) + {4'b0, pick(v0, which), 12'b0}, slope[0], slope[1]};
          step <= 0;
          which <= which + 2'd1;
          state <= job.style[4] || which == 2 ? DONE : SLOPES;
        end
        default: if (job_ready) state <= IDLE;
      endcase
    end
  end
endmodule
