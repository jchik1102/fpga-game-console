// Finds the tiles that changed and packs them into finished link packets.
module gpu_present (
  input logic clk, rst,
  input logic start, whole,
  input logic [7:0] sequence_in,
  output logic idle,
  output logic [8:0] tiles,
  output logic [7:0] packets,
  output logic [10:0] at,
  input logic [63:0] now,
  output logic [7:0] length,
  input logic taken,
  input logic [4:0] read_at,
  output logic [63:0] read_data
);
  localparam logic [7:0] TILES = 8'd2, FULL = 8'd206;
  typedef enum logic [3:0] {IDLE, COMPARE, CHOOSE, HEAD, LOOK, TILE, BITS, RAW, NEXT, CLOSE, FLUSH} state_t;
  state_t state;
  logic [7:0] pair, seq;
  logic [3:0] row, row_q;
  logic row_valid, side, all, first_row;
  logic [1:0] differs;
  logic [10:0] base;
  logic [3:0] column;
  logic [63:0] old;
  logic [7:0] used;
  logic open;
  logic [3:0] back, fore;
  logic same, two;
  logic [7:0] bits [0:7];
  logic [2:0] count;
  logic fetched;
  wire [31:0] half = side ? now[63:32] : now[31:0];
  wire [8:0] tile = {pair, side};

  assign at = base + 11'(row[2:0]) * 11'd10;
  gpu_store #(.WIDTH(64), .WORDS(1200)) sent(.clk(clk), .we(state == COMPARE && row_valid), .w_at(base + 11'(row_q[2:0]) * 11'd10), .in(now),
    .r_at(at), .out(old));

  logic [3:0] row_back, row_fore;
  logic row_same, row_two;
  logic [7:0] row_bits;
  always_comb begin
    row_back = first_row ? half[3:0] : back;
    row_fore = fore; row_same = first_row || same; row_two = first_row || two; row_bits = 0;
    for (int x = 0; x < 8; x++) if (half[4*x +: 4] != row_back) begin
      if (row_same) row_fore = half[4*x +: 4];
      row_same = 0;
      row_bits[x] = 1;
      if (half[4*x +: 4] != row_fore) row_two = 0;
    end
  end

  logic put, close;
  logic [7:0] byte_in;
  logic [15:0] crc;
  logic [2:0] closing;
  logic bank_in, bank_out;
  logic [1:0] full;
  logic [7:0] lengths [0:1];
  logic [7:0] put_at, code_at;
  function automatic logic [15:0] crc_step(input logic [15:0] c, input logic [7:0] b);
    logic [15:0] r;
    r = c ^ {b, 8'b0};
    for (int i = 0; i < 8; i++) r = r[15] ? {r[14:0], 1'b0} ^ 16'h1021 : {r[14:0], 1'b0};
    return r;
  endfunction
  logic coded;
  logic [7:0] coded_byte;
  always_comb begin
    coded = put; coded_byte = byte_in;
    if (closing == 1) begin coded = 1; coded_byte = crc[7:0]; end
    if (closing == 2) begin coded = 1; coded_byte = crc[15:8]; end
  end
  logic buf_we;
  logic [7:0] buf_at, buf_in;
  always_comb begin
    buf_we = coded || closing == 3 || closing == 4;
    buf_at = put_at; buf_in = coded_byte;
    if ((coded && coded_byte == 0) || closing == 3) begin buf_at = code_at; buf_in = put_at - code_at; end
    if (closing == 4) buf_in = 8'd0;
  end
  (* ramstyle = "M9K, no_rw_check" *) logic [7:0][7:0] buffer [0:63];
  always_ff @(posedge clk) begin
    if (buf_we) buffer[{bank_in, buf_at[7:3]}][buf_at[2:0]] <= buf_in;
    read_data <= buffer[{bank_out, read_at}];
  end
  assign length = full[bank_out] ? lengths[bank_out] : 8'd0;
  wire closed = closing == 4;
  always_ff @(posedge clk) begin
    if (rst) begin closing <= 0; bank_in <= 0; bank_out <= 0; full <= 0; put_at <= 8'd1; code_at <= 0; crc <= 16'hffff; end
    else begin
      if (put) crc <= crc_step(crc, byte_in);
      if (coded) begin
        put_at <= put_at + 8'd1;
        if (coded_byte == 0) code_at <= put_at;
      end
      if (close) closing <= 1;
      else if (closing != 0) closing <= closed ? 3'd0 : closing + 3'd1;
      if (closed) begin
        full[bank_in] <= 1; lengths[bank_in] <= put_at + 8'd1; bank_in <= !bank_in;
        put_at <= 8'd1; code_at <= 0; crc <= 16'hffff;
      end
      if (taken && full[bank_out]) begin full[bank_out] <= 0; bank_out <= !bank_out; end
    end
  end

  always_comb begin
    put = 0; byte_in = 0; close = 0;
    case (state)
      HEAD: if (!open && !full[bank_in] && closing == 0) begin put = 1; byte_in = count == 0 ? TILES : seq; end
      TILE: begin
        put = 1;
        byte_in = count == 0 ? tile[7:0] : count == 1 ? {same ? 2'd0 : two ? 2'd1 : 2'd2, 5'b0, tile[8]} : {same ? 4'd0 : fore, back};
      end
      BITS: begin put = 1; byte_in = bits[count]; end
      RAW: if (fetched) begin put = 1; byte_in = half[8*count[1:0] +: 8]; end
      CLOSE, FLUSH: close = 1;
      default: ;
    endcase
  end
  wire more = used > FULL;
  assign idle = state == IDLE && closing == 0;
  always_ff @(posedge clk) begin
    if (rst) begin state <= IDLE; tiles <= 0; packets <= 0; open <= 0; used <= 0; row <= 0; row_valid <= 0; end
    else begin
      if (put) count <= count + 3'd1;
      case (state)
        IDLE: if (start) begin
          state <= COMPARE; all <= whole; seq <= sequence_in; tiles <= 0; packets <= 0;
          pair <= 0; base <= 0; column <= 0; row <= 0; row_valid <= 0; differs <= 0; open <= 0; used <= 0;
        end
        COMPARE: begin
          if (row != 8) row <= row + 4'd1;
          row_valid <= row != 8; row_q <= row;
          if (row_valid) begin
            differs <= differs | {now[63:32] != old[63:32], now[31:0] != old[31:0]};
            if (row_q == 7) begin state <= CHOOSE; side <= 0; row_valid <= 0; end
          end
        end
        CHOOSE: begin
          row <= 0; row_valid <= 0; count <= 0; first_row <= 1;
          if (!(all || differs[side])) state <= NEXT;
          else if (open && more) state <= CLOSE;
          else state <= open ? LOOK : HEAD;
        end
        CLOSE: begin state <= HEAD; open <= 0; used <= 0; seq <= seq + 8'd1; packets <= packets + 8'd1; end
        HEAD: if (put && count == 1) begin state <= LOOK; open <= 1; count <= 0; end
        LOOK: begin
          if (row != 8) row <= row + 4'd1;
          row_valid <= row != 8; row_q <= row;
          if (row_valid) begin
            first_row <= 0; back <= row_back; fore <= row_fore; same <= row_same; two <= row_two;
            bits[row_q[2:0]] <= row_bits;
            if (row_q == 7) begin state <= TILE; row <= 0; row_valid <= 0; end
          end
        end
        TILE: begin
          fetched <= 0;
          if (count == 1 && !same && !two) begin state <= RAW; count <= 0; used <= used + 8'd34; end
          if (count == 2) begin
            count <= 0;
            state <= same ? NEXT : BITS;
            used <= used + (same ? 8'd3 : 8'd11);
          end
        end
        BITS: if (count == 7) state <= NEXT;
        RAW: begin
          fetched <= 1;
          if (fetched && count[1:0] == 3) begin
            count <= 0; fetched <= 0; row <= row + 4'd1;
            if (row == 7) state <= NEXT;
          end
        end
        NEXT: begin
          if (all || differs[side]) tiles <= tiles + 9'd1;
          side <= 1; row <= 0; row_valid <= 0;
          if (!side) state <= CHOOSE;
          else if (pair == 8'd149) state <= open ? FLUSH : IDLE;
          else begin
            state <= COMPARE; differs <= 0; pair <= pair + 8'd1;
            column <= column == 9 ? 4'd0 : column + 4'd1;
            base <= column == 9 ? base + 11'd71 : base + 11'd1;
          end
        end
        FLUSH: begin state <= IDLE; packets <= packets + 8'd1; end
        default: state <= IDLE;
      endcase
    end
  end
endmodule
