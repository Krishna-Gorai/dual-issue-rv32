// Synthesis wrapper: only the real interfaces (memories, halt). The core's
// retire/trace ports are left unconnected, so registers that exist only for
// tracing (pc/inst copies in MEM/WB) are removed, as they would be in silicon.
module synth_top #(
  parameter DUAL_ISSUE = 1,
  parameter SWAP       = 1
)(
  input  logic        clk,
  input  logic        rst,
  output logic [31:0] imem_addr0,
  output logic [31:0] imem_addr1,
  input  logic [31:0] imem_rdata0,
  input  logic [31:0] imem_rdata1,
  output logic        dmem_req,
  output logic        dmem_we,
  output logic [3:0]  dmem_be,
  output logic [31:0] dmem_addr,
  output logic [31:0] dmem_wdata,
  input  logic [31:0] dmem_rdata,
  output logic        halt
);
  core #(.DUAL_ISSUE(DUAL_ISSUE), .SWAP(SWAP)) u_core (
    .clk(clk), .rst(rst),
    .imem_addr0(imem_addr0), .imem_addr1(imem_addr1),
    .imem_rdata0(imem_rdata0), .imem_rdata1(imem_rdata1),
    .dmem_req(dmem_req), .dmem_we(dmem_we), .dmem_be(dmem_be),
    .dmem_addr(dmem_addr), .dmem_wdata(dmem_wdata), .dmem_rdata(dmem_rdata),
    .cmt_a_valid(), .cmt_a_pc(), .cmt_a_inst(), .cmt_a_we(), .cmt_a_rd(), .cmt_a_wdata(),
    .cmt_b_valid(), .cmt_b_pc(), .cmt_b_inst(), .cmt_b_we(), .cmt_b_rd(), .cmt_b_wdata(),
    .cmt_b_younger(), .halt(halt)
  );
endmodule
