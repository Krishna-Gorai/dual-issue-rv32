// 32 x 32-bit register file: 4 read ports (2 per issue slot), 2 write ports
// (1 per pipe). Reads see same-cycle writes (write-through), so an
// instruction in ID gets the value being written back in WB.
// The two write ports never target the same register in one cycle: the
// issue logic never pairs two instructions with the same rd.
module regfile (
  input  logic        clk,
  input  logic [4:0]  ra0, ra1, ra2, ra3,
  output logic [31:0] rd0, rd1, rd2, rd3,
  input  logic        we0,
  input  logic [4:0]  wa0,
  input  logic [31:0] wd0,
  input  logic        we1,
  input  logic [4:0]  wa1,
  input  logic [31:0] wd1
);
  logic [31:0] regs [1:31];   // x0 is hard-wired to zero: no storage

  function automatic logic [31:0] rd_port(input logic [4:0] a, input logic [31:0] stored,
                                          input logic w0, input logic [4:0] a0, input logic [31:0] d0,
                                          input logic w1, input logic [4:0] a1, input logic [31:0] d1);
    if (a == 5'd0)              rd_port = 32'b0;
    else if (w0 && a0 == a)     rd_port = d0;
    else if (w1 && a1 == a)     rd_port = d1;
    else                        rd_port = stored;
  endfunction

  assign rd0 = rd_port(ra0, (ra0 == 5'd0) ? 32'b0 : regs[ra0], we0, wa0, wd0, we1, wa1, wd1);
  assign rd1 = rd_port(ra1, (ra1 == 5'd0) ? 32'b0 : regs[ra1], we0, wa0, wd0, we1, wa1, wd1);
  assign rd2 = rd_port(ra2, (ra2 == 5'd0) ? 32'b0 : regs[ra2], we0, wa0, wd0, we1, wa1, wd1);
  assign rd3 = rd_port(ra3, (ra3 == 5'd0) ? 32'b0 : regs[ra3], we0, wa0, wd0, we1, wa1, wd1);

  always_ff @(posedge clk) begin
    if (we0 && wa0 != 5'd0) regs[wa0] <= wd0;
    if (we1 && wa1 != 5'd0) regs[wa1] <= wd1;
  end
endmodule
