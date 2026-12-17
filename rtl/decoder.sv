`include "defs.svh"

// Combinational RV32I decoder. One instance per pipe per stage that needs
// control signals (the 32-bit instruction word travels down the pipeline).
module decoder (
  input  logic [31:0] inst,
  output logic [4:0]  rd,
  output logic [4:0]  rs1,
  output logic [4:0]  rs2,
  output logic        uses_rs1,
  output logic        uses_rs2,
  output logic        reg_write,     // writes a register other than x0
  output logic [31:0] imm,
  output logic [3:0]  alu_op,
  output logic        src_a_pc,      // ALU operand A = pc
  output logic        src_a_zero,    // ALU operand A = 0
  output logic        src_b_imm,     // ALU operand B = imm
  output logic        is_load,
  output logic        is_store,
  output logic        is_branch,
  output logic        is_jal,
  output logic        is_jalr,
  output logic        halts,         // ECALL/EBREAK/CSR or illegal: stops the core
  output logic        illegal,
  output logic [2:0]  funct3,
  output logic        needs_pipe_a   // must issue to pipe A (memory / control)
);
  logic [6:0] opcode, funct7;
  logic       wr;

  assign opcode = inst[6:0];
  assign funct3 = inst[14:12];
  assign funct7 = inst[31:25];
  assign rd     = inst[11:7];
  assign rs1    = inst[19:15];
  assign rs2    = inst[24:20];

  wire [31:0] imm_i = {{20{inst[31]}}, inst[31:20]};
  wire [31:0] imm_s = {{20{inst[31]}}, inst[31:25], inst[11:7]};
  wire [31:0] imm_b = {{19{inst[31]}}, inst[31], inst[7], inst[30:25], inst[11:8], 1'b0};
  wire [31:0] imm_u = {inst[31:12], 12'b0};
  wire [31:0] imm_j = {{11{inst[31]}}, inst[31], inst[19:12], inst[20], inst[30:21], 1'b0};

  always_comb begin
    uses_rs1   = 1'b0;
    uses_rs2   = 1'b0;
    wr         = 1'b0;
    imm        = 32'b0;
    alu_op     = `ALU_ADD;
    src_a_pc   = 1'b0;
    src_a_zero = 1'b0;
    src_b_imm  = 1'b0;
    is_load    = 1'b0;
    is_store   = 1'b0;
    is_branch  = 1'b0;
    is_jal     = 1'b0;
    is_jalr    = 1'b0;
    illegal    = 1'b0;
    halts      = 1'b0;

    case (opcode)
      `OP_LUI: begin
        wr = 1'b1; imm = imm_u; src_a_zero = 1'b1; src_b_imm = 1'b1;
      end
      `OP_AUIPC: begin
        wr = 1'b1; imm = imm_u; src_a_pc = 1'b1; src_b_imm = 1'b1;
      end
      `OP_JAL: begin
        wr = 1'b1; imm = imm_j; is_jal = 1'b1;
      end
      `OP_JALR: begin
        wr = 1'b1; imm = imm_i; is_jalr = 1'b1; uses_rs1 = 1'b1;
        illegal = (funct3 != 3'b000);
      end
      `OP_BRANCH: begin
        imm = imm_b; is_branch = 1'b1; uses_rs1 = 1'b1; uses_rs2 = 1'b1;
        illegal = (funct3 == 3'b010) || (funct3 == 3'b011);
      end
      `OP_LOAD: begin
        wr = 1'b1; imm = imm_i; is_load = 1'b1; uses_rs1 = 1'b1; src_b_imm = 1'b1;
        illegal = (funct3 == 3'b011) || (funct3 == 3'b110) || (funct3 == 3'b111);
      end
      `OP_STORE: begin
        imm = imm_s; is_store = 1'b1; uses_rs1 = 1'b1; uses_rs2 = 1'b1; src_b_imm = 1'b1;
        illegal = (funct3 > 3'b010);
      end
      `OP_IMM: begin
        wr = 1'b1; imm = imm_i; uses_rs1 = 1'b1; src_b_imm = 1'b1;
        alu_op = {(funct3 == 3'b101) ? funct7[5] : 1'b0, funct3};
        if (funct3 == 3'b001 && funct7 != 7'b0000000) illegal = 1'b1;
        if (funct3 == 3'b101 && funct7 != 7'b0000000 && funct7 != 7'b0100000) illegal = 1'b1;
      end
      `OP_REG: begin
        wr = 1'b1; uses_rs1 = 1'b1; uses_rs2 = 1'b1;
        alu_op = {funct7[5], funct3};
        if (funct7 == 7'b0100000) begin
          if (funct3 != 3'b000 && funct3 != 3'b101) illegal = 1'b1;
        end else if (funct7 != 7'b0000000) begin
          illegal = 1'b1;  // includes the M extension, which is not implemented
        end
      end
      `OP_FENCE:  ;                 // single in-order core: FENCE is a NOP
      `OP_SYSTEM: halts = 1'b1;     // ECALL/EBREAK end the simulation
      default:    illegal = 1'b1;
    endcase

    if (illegal) begin
      wr       = 1'b0;
      uses_rs1 = 1'b0;
      uses_rs2 = 1'b0;
      is_load  = 1'b0;
      is_store = 1'b0;
      is_branch = 1'b0;
      is_jal   = 1'b0;
      is_jalr  = 1'b0;
      halts    = 1'b1;
    end
  end

  assign reg_write    = wr && (rd != 5'd0);
  assign needs_pipe_a = is_load | is_store | is_branch | is_jal | is_jalr | halts;
endmodule
