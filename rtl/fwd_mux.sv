// Operand forwarding for one EX-stage source register.
// Sources are listed youngest first: MEM stage (pipe A, pipe B), then WB
// stage (pipe A, pipe B). Two instructions in the same stage never write the
// same register (the issue logic forbids it), so A/B order within a stage
// does not matter.
module fwd_mux (
  input  logic [4:0]  r,
  input  logic [31:0] rf_val,      // value read from the register file in ID
  input  logic        m_a_v, input logic [4:0] m_a_rd, input logic [31:0] m_a_d,
  input  logic        m_b_v, input logic [4:0] m_b_rd, input logic [31:0] m_b_d,
  input  logic        w_a_v, input logic [4:0] w_a_rd, input logic [31:0] w_a_d,
  input  logic        w_b_v, input logic [4:0] w_b_rd, input logic [31:0] w_b_d,
  output logic [31:0] y
);
  always_comb begin
    if (r == 5'd0)                    y = 32'b0;
    else if (m_a_v && m_a_rd == r)    y = m_a_d;
    else if (m_b_v && m_b_rd == r)    y = m_b_d;
    else if (w_a_v && w_a_rd == r)    y = w_a_d;
    else if (w_b_v && w_b_rd == r)    y = w_b_d;
    else                              y = rf_val;
  end
endmodule
