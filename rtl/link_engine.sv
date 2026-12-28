// Sends, checks or echoes a byte pattern to test the USB link without a CPU.
module link_engine #(
  parameter int WR_LOG2 = 6,
  parameter int RD_LOG2 = 6,
  parameter int TIMEOUT = 50_000_000
) (
  input  logic        clk, rst,
  output logic        av_address, av_read, av_write,
  output logic [31:0] av_writedata,
  input  logic [31:0] av_readdata,
  input  logic        av_waitrequest,
  output logic        busy, sink_error, timed_out
);
  localparam logic [31:0] SEED = 32'h1BADF00D;
  localparam logic [7:0] VERSION = 8'd1;

  function automatic logic [31:0] next(input logic [31:0] s);
    logic [31:0] x;
    x = s;
    x = x ^ (x << 13);
    x = x ^ (x >> 17);
    x = x ^ (x << 5);
    return x;
  endfunction

  logic tx_valid, tx_done, rx_want, rx_valid, abort;
  logic [7:0] tx_data, rx_data;
  logic [15:0] credit;
  typedef enum logic [1:0] {B_IDLE, B_WRITE, B_SPACE, B_READ} bus_t;
  bus_t bus;
  wire accept = !av_waitrequest;
  assign av_address = bus == B_SPACE;
  assign av_write = bus == B_WRITE;
  assign av_read = bus == B_SPACE || bus == B_READ;
  assign av_writedata = {24'b0, tx_data};
  assign tx_done = bus == B_WRITE && accept;
  assign rx_valid = bus == B_READ && accept && av_readdata[15];
  assign rx_data = av_readdata[7:0];

  always_ff @(posedge clk) begin
    if (rst) begin
      bus <= B_IDLE; credit <= 0;
    end else case (bus)
      B_IDLE:
        if (tx_valid) bus <= credit != 0 ? B_WRITE : B_SPACE;
        else if (rx_want) bus <= B_READ;
      B_WRITE: if (accept) begin credit <= credit - 16'd1; bus <= B_IDLE; end
      B_SPACE: if (accept) begin credit <= av_readdata[31:16]; bus <= B_IDLE; end
      default: if (accept) bus <= B_IDLE;
    endcase
  end

  typedef enum logic [2:0] {C_OP, C_LEN, C_SOURCE, C_SINK, C_ECHO, C_REPLY} cmd_t;
  cmd_t state;
  logic [7:0] op;
  logic [1:0] len_index;
  logic [31:0] remaining, pattern, received, errors, cycles, idle;
  logic [103:0] reply;
  logic [3:0] reply_left;
  logic echo_valid;
  logic [7:0] echo_data;

  assign busy = state != C_OP;
  assign abort = busy && idle == TIMEOUT && bus == B_IDLE;
  always_comb case (state)
    C_OP, C_LEN: rx_want = 1'b1;
    C_SINK, C_ECHO: rx_want = remaining != 0;
    default: rx_want = 1'b0;
  endcase

  always_comb case (state)
    C_SOURCE: begin tx_valid = remaining != 0; tx_data = pattern[7:0]; end
    C_REPLY:  begin tx_valid = reply_left != 0; tx_data = reply[7:0]; end
    C_ECHO:   begin tx_valid = echo_valid; tx_data = echo_data; end
    default:  begin tx_valid = 1'b0; tx_data = 8'h00; end
  endcase

  wire [31:0] length = {rx_data, remaining[31:8]};
  wire mismatch = rx_data != pattern[7:0];

  always_ff @(posedge clk) begin
    if (rst) begin
      state <= C_OP; op <= 0; len_index <= 0; remaining <= 0; pattern <= SEED;
      received <= 0; errors <= 0; cycles <= 0; idle <= 0; reply <= 0; reply_left <= 0;
      echo_valid <= 0; echo_data <= 0; sink_error <= 0; timed_out <= 0;
    end else begin
      idle <= (!busy || rx_valid || tx_done) ? 32'd0 : (idle == TIMEOUT ? idle : idle + 32'd1);
      case (state)
        C_OP: if (rx_valid && (rx_data == "I" || rx_data == "S" || rx_data == "K" || rx_data == "E")) begin
          op <= rx_data; len_index <= 0; state <= C_LEN;
        end
        C_LEN: if (rx_valid) begin
          remaining <= length; len_index <= len_index + 2'd1;
          if (len_index == 2'd3) begin
            pattern <= SEED; received <= 0; errors <= 0; cycles <= 0; echo_valid <= 0;
            case (op)
              "S": state <= C_SOURCE;
              "K": state <= C_SINK;
              "E": state <= C_ECHO;
              default: begin
                reply <= 104'({8'd0, 8'(RD_LOG2), 8'(WR_LOG2), VERSION, "K", "N", "L", "i"});
                reply_left <= 4'd8; state <= C_REPLY;
              end
            endcase
          end
        end
        C_SOURCE: begin
          if (tx_done) begin pattern <= next(pattern); remaining <= remaining - 32'd1; end
          if (remaining == 0) state <= C_OP;
        end
        C_SINK: begin
          if (received != 0 && remaining != 0) cycles <= cycles + 32'd1;
          if (rx_valid) begin
            pattern <= next(pattern); remaining <= remaining - 32'd1; received <= received + 32'd1;
            if (mismatch) begin errors <= errors + 32'd1; sink_error <= 1'b1; end
          end
          if (remaining == 0) begin
            reply <= {cycles, errors, received, "k"}; reply_left <= 4'd13; state <= C_REPLY;
          end
        end
        C_ECHO: begin
          if (rx_valid) begin echo_data <= rx_data; echo_valid <= 1'b1; remaining <= remaining - 32'd1; end
          else if (tx_done) echo_valid <= 1'b0;
          if (remaining == 0 && !echo_valid) state <= C_OP;
        end
        default: begin
          if (tx_done) begin reply <= reply >> 8; reply_left <= reply_left - 4'd1; end
          if (reply_left == 0) state <= C_OP;
        end
      endcase
      if (abort) begin
        state <= C_OP; timed_out <= 1'b1; echo_valid <= 1'b0; remaining <= 0; reply_left <= 0;
      end
    end
  end
endmodule
