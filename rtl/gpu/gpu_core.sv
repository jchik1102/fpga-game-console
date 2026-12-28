// The GPU's command queue, triangle setup, pixel pipeline, tile packer and picture memory.
module gpu_core import gpu_pkg::*; (
  input logic clk, rst,
  input logic push,
  input logic [63:0] word,
  output logic [8:0] room,
  output logic drawing,
  input logic texel_we, input logic [11:0] texel_at, input logic [3:0] texel_in,
  input logic [10:0] cpu_at, input logic [15:0] cpu_we, input logic [63:0] cpu_in, output logic [63:0] cpu_out,
  input logic present, present_whole,
  input logic [7:0] present_sequence,
  output logic presenting, output logic [8:0] tiles, output logic [7:0] packets,
  output logic [7:0] length, input logic taken, input logic [4:0] read_at, output logic [63:0] read_data
);
  logic [7:0] head, tail;
  logic [8:0] fill;
  logic [63:0] front;
  logic front_valid, pull;
  gpu_store #(.WIDTH(64), .WORDS(256)) queue(.clk(clk), .we(push), .w_at(tail), .in(word), .r_at(pull ? head + 8'd1 : head), .out(front));
  assign room = 9'd256 - fill;
  always_ff @(posedge clk) begin
    if (rst) begin head <= 0; tail <= 0; fill <= 0; front_valid <= 0; end
    else begin
      if (push) tail <= tail + 8'd1;
      if (pull) head <= head + 8'd1;
      fill <= fill + 9'(push) - 9'(pull);
      front_valid <= fill > 9'(pull);
    end
  end

  vertex_t [2:0] vertices;
  logic [4:0] style;
  logic [2:0] have;
  logic setup_ready, job_valid, job_ready, raster_idle, clear, start;
  job_t job;
  wire is_clear = have == 0 && front[63:60] == 4'd1, is_triangle = have == 0 && front[63:60] == 4'd2;
  assign clear = front_valid && is_clear && setup_ready && !job_valid && raster_idle && !start;
  assign pull = front_valid && !start && (have != 0 ? setup_ready : is_clear ? clear : setup_ready);
  always_ff @(posedge clk) begin
    if (rst) begin have <= 0; start <= 0; end
    else begin
      start <= 0;
      if (pull && !is_clear && (have != 0 || is_triangle)) begin
        if (!have[0]) begin
          vertices[have[2:1]].x <= front[13:0]; vertices[have[2:1]].y <= front[29:16]; vertices[have[2:1]].q <= front[47:32];
          if (have == 0) style <= front[52:48];
        end else begin vertices[have[2:1]].s <= front[17:0]; vertices[have[2:1]].t <= front[49:32]; end
        have <= have == 5 ? 3'd0 : have + 3'd1;
        start <= have == 5;
      end
    end
  end
  gpu_setup setup(.clk(clk), .rst(rst), .start(start), .vertices(vertices), .style(style), .ready(setup_ready),
    .job_valid(job_valid), .job_ready(job_ready), .job(job));

  logic [10:0] pixel_at, present_at;
  logic [15:0] pixel_we;
  logic [63:0] pixel_data, picture;
  gpu_raster raster(.clk(clk), .rst(rst), .job_valid(job_valid), .job_ready(job_ready), .job(job),
    .clear(clear), .clear_top(front[3:0]), .clear_bottom(front[7:4]), .idle(raster_idle),
    .texel_we(texel_we), .texel_at(texel_at), .texel_in(texel_in), .pixel_at(pixel_at), .pixel_we(pixel_we), .pixel_data(pixel_data));
  assign drawing = fill != 0 || have != 0 || start || !setup_ready || !raster_idle;

  gpu_pixels pixels(.clk(clk), .a_at(cpu_at), .a_we(cpu_we), .a_in(cpu_in), .a_out(cpu_out),
    .b_at(presenting ? present_at : pixel_at), .b_we(presenting ? 16'd0 : pixel_we), .b_in(pixel_data), .b_out(picture));
  logic present_idle;
  assign presenting = !present_idle;
  gpu_present packer(.clk(clk), .rst(rst), .start(present), .whole(present_whole), .sequence_in(present_sequence), .idle(present_idle),
    .tiles(tiles), .packets(packets), .at(present_at), .now(picture), .length(length), .taken(taken), .read_at(read_at), .read_data(read_data));
endmodule
