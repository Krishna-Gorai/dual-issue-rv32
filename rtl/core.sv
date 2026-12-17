`include "defs.svh"

// ============================================================================
// Dual-issue, in-order RV32I core with ASYMMETRIC pipes.
//
//   IF  -> ID  -> EX -> MEM -> WB        (5 stages, both pipes)
//
//   Pipe A : ALU + branch/jump unit + load/store unit (+ ECALL/halt)
//   Pipe B : ALU only
//
// Fetch brings in two consecutive instructions per cycle (slot 0 = older,
// slot 1 = younger). The issue logic in ID sends:
//   - both, if they are independent and at most one needs pipe A;
//   - only slot 0 otherwise; slot 1 then becomes slot 0 for the next cycle,
//     so the issue window slides one instruction at a time.
//
// Steering:
//   SWAP = 0 : the older instruction always goes to pipe A (Pentium U/V style),
//              so "ALU ; load" pairs cannot dual-issue.
//   SWAP = 1 : if only the YOUNGER instruction needs pipe A, the pair is
//              swapped (older -> B, younger -> A) and still dual-issues.
//   DUAL_ISSUE = 0 gives a scalar 5-stage baseline from the same RTL.
//
// Hazards:
//   - Full forwarding from MEM and WB of both pipes into EX of both pipes.
//   - Load-use: 1 stall cycle (or single-issue if only slot 1 depends).
//   - Branches/jumps resolve in EX of pipe A (predict not-taken): a taken
//     branch flushes ID and, if it is younger, the pipe-B partner in EX.
// ============================================================================
module core #(
  parameter        DUAL_ISSUE = 1,
  parameter        SWAP       = 1,
  parameter [31:0] RESET_PC   = 32'h0000_0000
)(
  input  logic        clk,
  input  logic        rst,

  // instruction memory: two combinational read ports (fetch pc, pc+4)
  output logic [31:0] imem_addr0,
  output logic [31:0] imem_addr1,
  input  logic [31:0] imem_rdata0,
  input  logic [31:0] imem_rdata1,

  // data memory: one port, used by pipe A in MEM (combinational read)
  output logic        dmem_req,
  output logic        dmem_we,
  output logic [3:0]  dmem_be,
  output logic [31:0] dmem_addr,
  output logic [31:0] dmem_wdata,
  input  logic [31:0] dmem_rdata,

  // retire interface (for the testbench / tracing)
  output logic        cmt_a_valid,
  output logic [31:0] cmt_a_pc,
  output logic [31:0] cmt_a_inst,
  output logic        cmt_a_we,
  output logic [4:0]  cmt_a_rd,
  output logic [31:0] cmt_a_wdata,
  output logic        cmt_b_valid,
  output logic [31:0] cmt_b_pc,
  output logic [31:0] cmt_b_inst,
  output logic        cmt_b_we,
  output logic [4:0]  cmt_b_rd,
  output logic [31:0] cmt_b_wdata,
  output logic        cmt_b_younger,   // pipe B holds the younger instruction
  output logic        halt
);

  // --------------------------------------------------------------------------
  // Pipeline registers, named after the stage the instruction is IN.
  // --------------------------------------------------------------------------
  // IF: fetch pc
  logic [31:0] fpc;

  // ID: a fetched pair (slot 1 is at id_pc + 4)
  logic        id_valid;
  logic [31:0] id_pc, id_inst0, id_inst1;

  // EX
  logic        ex_a_valid;
  logic [31:0] ex_a_pc, ex_a_inst, ex_a_rs1v, ex_a_rs2v;
  logic        ex_b_valid_q, ex_b_younger;
  logic [31:0] ex_b_pc, ex_b_inst, ex_b_rs1v, ex_b_rs2v;

  // MEM
  logic        mem_a_valid, mem_a_we, mem_a_load, mem_a_store, mem_a_halt;
  logic [2:0]  mem_a_funct3;
  logic [4:0]  mem_a_rd;
  logic [31:0] mem_a_pc, mem_a_inst, mem_a_result, mem_a_sdata;
  logic        mem_b_valid_q, mem_b_we, mem_b_younger;
  logic [4:0]  mem_b_rd;
  logic [31:0] mem_b_pc, mem_b_inst, mem_b_result;

  // WB
  logic        wb_a_valid, wb_a_we, wb_a_halt;
  logic [4:0]  wb_a_rd;
  logic [31:0] wb_a_pc, wb_a_inst, wb_a_wdata;
  logic        wb_b_valid_q, wb_b_we, wb_b_younger;
  logic [4:0]  wb_b_rd;
  logic [31:0] wb_b_pc, wb_b_inst, wb_b_wdata;

  // Pipe B valid bits are forced to a constant 0 in the scalar build so that
  // synthesis removes pipe B entirely (it cannot prove that by itself).
  localparam bit HAS_B = (DUAL_ISSUE != 0);
  wire ex_b_valid  = HAS_B & ex_b_valid_q;
  wire mem_b_valid = HAS_B & mem_b_valid_q;
  wire wb_b_valid  = HAS_B & wb_b_valid_q;

  logic        halt_pending;   // a halting instruction has issued: issue no more
  logic        redirect;       // taken branch/jump in EX of pipe A
  logic [31:0] redirect_pc;

  // ==========================================================================
  // ID: decode both slots
  // ==========================================================================
  logic [4:0] d0_rd, d0_rs1, d0_rs2, d1_rd, d1_rs1, d1_rs2;
  logic       d0_use1, d0_use2, d0_we, d0_halts, d0_pipe_a;
  logic       d1_use1, d1_use2, d1_we, d1_halts, d1_pipe_a;

  decoder dec_id0 (
    .inst(id_inst0), .rd(d0_rd), .rs1(d0_rs1), .rs2(d0_rs2),
    .uses_rs1(d0_use1), .uses_rs2(d0_use2), .reg_write(d0_we),
    .imm(), .alu_op(), .src_a_pc(), .src_a_zero(), .src_b_imm(),
    .is_load(), .is_store(), .is_branch(), .is_jal(), .is_jalr(),
    .halts(d0_halts), .illegal(), .funct3(), .needs_pipe_a(d0_pipe_a)
  );

  decoder dec_id1 (
    .inst(id_inst1), .rd(d1_rd), .rs1(d1_rs1), .rs2(d1_rs2),
    .uses_rs1(d1_use1), .uses_rs2(d1_use2), .reg_write(d1_we),
    .imm(), .alu_op(), .src_a_pc(), .src_a_zero(), .src_b_imm(),
    .is_load(), .is_store(), .is_branch(), .is_jal(), .is_jalr(),
    .halts(d1_halts), .illegal(), .funct3(), .needs_pipe_a(d1_pipe_a)
  );

  // EX-stage decode (declared here because ID needs pipe A's load info)
  logic [4:0]  xa_rd, xa_rs1, xa_rs2, xb_rd, xb_rs1, xb_rs2;
  logic        xa_we, xa_load, xa_store, xa_branch, xa_jal, xa_jalr, xa_halts;
  logic        xa_src_a_pc, xa_src_a_zero, xa_src_b_imm;
  logic        xb_we, xb_src_a_pc, xb_src_a_zero, xb_src_b_imm;
  logic [3:0]  xa_alu_op, xb_alu_op;
  logic [2:0]  xa_funct3;
  logic [31:0] xa_imm, xb_imm;

  decoder dec_exa (
    .inst(ex_a_inst), .rd(xa_rd), .rs1(xa_rs1), .rs2(xa_rs2),
    .uses_rs1(), .uses_rs2(), .reg_write(xa_we),
    .imm(xa_imm), .alu_op(xa_alu_op), .src_a_pc(xa_src_a_pc),
    .src_a_zero(xa_src_a_zero), .src_b_imm(xa_src_b_imm),
    .is_load(xa_load), .is_store(xa_store), .is_branch(xa_branch),
    .is_jal(xa_jal), .is_jalr(xa_jalr), .halts(xa_halts), .illegal(),
    .funct3(xa_funct3), .needs_pipe_a()
  );

  decoder dec_exb (
    .inst(ex_b_inst), .rd(xb_rd), .rs1(xb_rs1), .rs2(xb_rs2),
    .uses_rs1(), .uses_rs2(), .reg_write(xb_we),
    .imm(xb_imm), .alu_op(xb_alu_op), .src_a_pc(xb_src_a_pc),
    .src_a_zero(xb_src_a_zero), .src_b_imm(xb_src_b_imm),
    .is_load(), .is_store(), .is_branch(), .is_jal(), .is_jalr(),
    .halts(), .illegal(), .funct3(), .needs_pipe_a()
  );

  // ---- hazard detection ----------------------------------------------------
  // Load in EX of pipe A whose result an ID instruction needs: its data is
  // only available after MEM, so that instruction must wait one cycle.
  wire ex_load = ex_a_valid & xa_load & xa_we;
  wire lu0 = ex_load & ((d0_use1 & (d0_rs1 == xa_rd)) | (d0_use2 & (d0_rs2 == xa_rd)));
  wire lu1 = ex_load & ((d1_use1 & (d1_rs1 == xa_rd)) | (d1_use2 & (d1_rs2 == xa_rd)));

  // Pair checks: no forwarding between two instructions in the same stage.
  wire raw01  = d0_we & ((d1_use1 & (d1_rs1 == d0_rd)) | (d1_use2 & (d1_rs2 == d0_rd)));
  wire waw01  = d0_we & d1_we & (d0_rd == d1_rd);
  wire both_a = d0_pipe_a & d1_pipe_a;          // structural: one pipe A
  wire need_swap = d1_pipe_a & ~d0_pipe_a;      // only the younger needs pipe A

  logic issue0, issue1, swap;
  always_comb begin
    issue0 = id_valid & ~redirect & ~halt_pending & ~lu0;
    issue1 = 1'b0;
    swap   = 1'b0;
    if (issue0 && (DUAL_ISSUE != 0) && !d0_halts && !lu1 && !raw01 && !waw01 && !both_a) begin
      if (!need_swap) begin
        issue1 = 1'b1;
      end else if (SWAP != 0) begin
        issue1 = 1'b1;
        swap   = 1'b1;
      end
    end
  end

  // ---- register file -------------------------------------------------------
  logic [31:0] rf0, rf1, rf2, rf3;
  regfile rf (
    .clk(clk),
    .ra0(d0_rs1), .ra1(d0_rs2), .ra2(d1_rs1), .ra3(d1_rs2),
    .rd0(rf0), .rd1(rf1), .rd2(rf2), .rd3(rf3),
    .we0(wb_a_valid & wb_a_we), .wa0(wb_a_rd), .wd0(wb_a_wdata),
    .we1(wb_b_valid & wb_b_we), .wa1(wb_b_rd), .wd1(wb_b_wdata)
  );

  // ==========================================================================
  // IF
  // Invariant: while id_valid, fpc == id_pc + 8 (the instruction after slot 1)
  // ==========================================================================
  assign imem_addr0 = fpc;
  assign imem_addr1 = fpc + 32'd4;

  always_ff @(posedge clk) begin
    if (rst) begin
      id_valid <= 1'b0;
      fpc      <= RESET_PC;
    end else if (redirect) begin
      id_valid <= 1'b0;                 // flush the wrong-path pair
      fpc      <= redirect_pc;
    end else if (id_valid && !issue0) begin
      // stall: hold the pair
    end else if (id_valid && !issue1) begin
      // single issue: slot 1 slides into slot 0, fetch one new instruction
      id_pc    <= id_pc + 32'd4;
      id_inst0 <= id_inst1;
      id_inst1 <= imem_rdata0;
      fpc      <= fpc + 32'd4;
    end else begin
      // dual issue (or ID empty): take a new pair
      id_valid <= 1'b1;
      id_pc    <= fpc;
      id_inst0 <= imem_rdata0;
      id_inst1 <= imem_rdata1;
      fpc      <= fpc + 32'd8;
    end
  end

  // ==========================================================================
  // ID -> EX
  // ==========================================================================
  always_ff @(posedge clk) begin
    if (rst) begin
      ex_a_valid   <= 1'b0;
      ex_b_valid_q <= 1'b0;
      halt_pending <= 1'b0;
    end else begin
      ex_a_valid <= issue0;
      ex_b_valid_q <= issue1;
      if ((issue0 & d0_halts) | (issue1 & d1_halts)) halt_pending <= 1'b1;
    end

    if (swap) begin
      ex_a_pc <= id_pc + 32'd4; ex_a_inst <= id_inst1; ex_a_rs1v <= rf2; ex_a_rs2v <= rf3;
      ex_b_pc <= id_pc;         ex_b_inst <= id_inst0; ex_b_rs1v <= rf0; ex_b_rs2v <= rf1;
      ex_b_younger <= 1'b0;
    end else begin
      ex_a_pc <= id_pc;         ex_a_inst <= id_inst0; ex_a_rs1v <= rf0; ex_a_rs2v <= rf1;
      ex_b_pc <= id_pc + 32'd4; ex_b_inst <= id_inst1; ex_b_rs1v <= rf2; ex_b_rs2v <= rf3;
      ex_b_younger <= 1'b1;
    end
  end

  // ==========================================================================
  // EX
  // ==========================================================================
  logic [31:0] mem_a_fwd;   // value pipe A's MEM stage forwards (never a load: see lu0/lu1)
  assign mem_a_fwd = mem_a_result;

  wire fm_a = mem_a_valid & mem_a_we;
  wire fm_b = mem_b_valid & mem_b_we;
  wire fw_a = wb_a_valid  & wb_a_we;
  wire fw_b = wb_b_valid  & wb_b_we;

  logic [31:0] a_rs1, a_rs2, b_rs1, b_rs2;

  fwd_mux fwd_a1 (.r(xa_rs1), .rf_val(ex_a_rs1v),
    .m_a_v(fm_a), .m_a_rd(mem_a_rd), .m_a_d(mem_a_fwd),
    .m_b_v(fm_b), .m_b_rd(mem_b_rd), .m_b_d(mem_b_result),
    .w_a_v(fw_a), .w_a_rd(wb_a_rd),  .w_a_d(wb_a_wdata),
    .w_b_v(fw_b), .w_b_rd(wb_b_rd),  .w_b_d(wb_b_wdata), .y(a_rs1));
  fwd_mux fwd_a2 (.r(xa_rs2), .rf_val(ex_a_rs2v),
    .m_a_v(fm_a), .m_a_rd(mem_a_rd), .m_a_d(mem_a_fwd),
    .m_b_v(fm_b), .m_b_rd(mem_b_rd), .m_b_d(mem_b_result),
    .w_a_v(fw_a), .w_a_rd(wb_a_rd),  .w_a_d(wb_a_wdata),
    .w_b_v(fw_b), .w_b_rd(wb_b_rd),  .w_b_d(wb_b_wdata), .y(a_rs2));
  fwd_mux fwd_b1 (.r(xb_rs1), .rf_val(ex_b_rs1v),
    .m_a_v(fm_a), .m_a_rd(mem_a_rd), .m_a_d(mem_a_fwd),
    .m_b_v(fm_b), .m_b_rd(mem_b_rd), .m_b_d(mem_b_result),
    .w_a_v(fw_a), .w_a_rd(wb_a_rd),  .w_a_d(wb_a_wdata),
    .w_b_v(fw_b), .w_b_rd(wb_b_rd),  .w_b_d(wb_b_wdata), .y(b_rs1));
  fwd_mux fwd_b2 (.r(xb_rs2), .rf_val(ex_b_rs2v),
    .m_a_v(fm_a), .m_a_rd(mem_a_rd), .m_a_d(mem_a_fwd),
    .m_b_v(fm_b), .m_b_rd(mem_b_rd), .m_b_d(mem_b_result),
    .w_a_v(fw_a), .w_a_rd(wb_a_rd),  .w_a_d(wb_a_wdata),
    .w_b_v(fw_b), .w_b_rd(wb_b_rd),  .w_b_d(wb_b_wdata), .y(b_rs2));

  // ---- pipe A: ALU + branch unit -------------------------------------------
  logic [31:0] a_opa, a_opb, a_alu;
  assign a_opa = xa_src_a_zero ? 32'b0 : (xa_src_a_pc ? ex_a_pc : a_rs1);
  assign a_opb = xa_src_b_imm  ? xa_imm : a_rs2;
  alu alu_a (.op(xa_alu_op), .a(a_opa), .b(a_opb), .y(a_alu));

  logic a_cond;
  always_comb begin
    case (xa_funct3)
      3'b000:  a_cond = (a_rs1 == a_rs2);
      3'b001:  a_cond = (a_rs1 != a_rs2);
      3'b100:  a_cond = ($signed(a_rs1) <  $signed(a_rs2));
      3'b101:  a_cond = ($signed(a_rs1) >= $signed(a_rs2));
      3'b110:  a_cond = (a_rs1 <  a_rs2);
      3'b111:  a_cond = (a_rs1 >= a_rs2);
      default: a_cond = 1'b0;
    endcase
  end

  assign redirect    = ex_a_valid & ((xa_branch & a_cond) | xa_jal | xa_jalr);
  assign redirect_pc = xa_jalr ? ((a_rs1 + xa_imm) & ~32'd1) : (ex_a_pc + xa_imm);

  // ---- pipe B: ALU only ----------------------------------------------------
  logic [31:0] b_opa, b_opb, b_alu;
  assign b_opa = xb_src_a_zero ? 32'b0 : (xb_src_a_pc ? ex_b_pc : b_rs1);
  assign b_opb = xb_src_b_imm  ? xb_imm : b_rs2;
  alu alu_b (.op(xb_alu_op), .a(b_opa), .b(b_opb), .y(b_alu));

  // A taken branch in pipe A kills its pipe-B partner if that one is younger.
  wire b_killed = redirect & ex_b_younger;

  // ==========================================================================
  // EX -> MEM
  // ==========================================================================
  always_ff @(posedge clk) begin
    if (rst) begin
      mem_a_valid <= 1'b0;
      mem_b_valid_q <= 1'b0;
    end else begin
      mem_a_valid <= ex_a_valid;
      mem_b_valid_q <= ex_b_valid & ~b_killed;
    end
    mem_a_pc     <= ex_a_pc;
    mem_a_inst   <= ex_a_inst;
    mem_a_result <= (xa_jal | xa_jalr) ? (ex_a_pc + 32'd4) : a_alu;
    mem_a_sdata  <= a_rs2;
    mem_a_we     <= xa_we;
    mem_a_rd     <= xa_rd;
    mem_a_load   <= xa_load;
    mem_a_store  <= xa_store;
    mem_a_funct3 <= xa_funct3;
    mem_a_halt   <= xa_halts;

    mem_b_pc      <= ex_b_pc;
    mem_b_inst    <= ex_b_inst;
    mem_b_result  <= b_alu;
    mem_b_we      <= xb_we;
    mem_b_rd      <= xb_rd;
    mem_b_younger <= ex_b_younger;
  end

  // ==========================================================================
  // MEM (pipe A only)
  // ==========================================================================
  wire [1:0] off = mem_a_result[1:0];

  assign dmem_req  = mem_a_valid & (mem_a_load | mem_a_store);
  assign dmem_we   = mem_a_valid & mem_a_store;
  assign dmem_addr = mem_a_result;

  always_comb begin
    case (mem_a_funct3[1:0])
      2'b00:   begin dmem_be = 4'b0001 << off; dmem_wdata = {4{mem_a_sdata[7:0]}};  end
      2'b01:   begin dmem_be = 4'b0011 << off; dmem_wdata = {2{mem_a_sdata[15:0]}}; end
      default: begin dmem_be = 4'b1111;        dmem_wdata = mem_a_sdata;            end
    endcase
  end

  logic [31:0] lshift, load_val;
  assign lshift = dmem_rdata >> {off, 3'b000};
  always_comb begin
    case (mem_a_funct3)
      3'b000:  load_val = {{24{lshift[7]}},  lshift[7:0]};
      3'b001:  load_val = {{16{lshift[15]}}, lshift[15:0]};
      3'b100:  load_val = {24'b0, lshift[7:0]};
      3'b101:  load_val = {16'b0, lshift[15:0]};
      default: load_val = lshift;
    endcase
  end

  // ==========================================================================
  // MEM -> WB
  // ==========================================================================
  always_ff @(posedge clk) begin
    if (rst) begin
      wb_a_valid <= 1'b0;
      wb_b_valid_q <= 1'b0;
    end else begin
      wb_a_valid <= mem_a_valid;
      wb_b_valid_q <= mem_b_valid;
    end
    wb_a_pc      <= mem_a_pc;
    wb_a_inst    <= mem_a_inst;
    wb_a_wdata   <= mem_a_load ? load_val : mem_a_result;
    wb_a_we      <= mem_a_we;
    wb_a_rd      <= mem_a_rd;
    wb_a_halt    <= mem_a_halt;

    wb_b_pc      <= mem_b_pc;
    wb_b_inst    <= mem_b_inst;
    wb_b_wdata   <= mem_b_result;
    wb_b_we      <= mem_b_we;
    wb_b_rd      <= mem_b_rd;
    wb_b_younger <= mem_b_younger;
  end

  // ==========================================================================
  // WB / retire
  // ==========================================================================
  assign cmt_a_valid   = wb_a_valid;
  assign cmt_a_pc      = wb_a_pc;
  assign cmt_a_inst    = wb_a_inst;
  assign cmt_a_we      = wb_a_we;
  assign cmt_a_rd      = wb_a_rd;
  assign cmt_a_wdata   = wb_a_wdata;
  assign cmt_b_valid   = wb_b_valid;
  assign cmt_b_pc      = wb_b_pc;
  assign cmt_b_inst    = wb_b_inst;
  assign cmt_b_we      = wb_b_we;
  assign cmt_b_rd      = wb_b_rd;
  assign cmt_b_wdata   = wb_b_wdata;
  assign cmt_b_younger = wb_b_younger;
  assign halt          = wb_a_valid & wb_a_halt;

`ifndef SYNTHESIS
  // ==========================================================================
  // Performance counters (simulation only). Every cycle is counted in exactly
  // one of: dual, single, or one of the zero-issue causes.
  // ==========================================================================
  logic [63:0] perf_cycles, perf_retired, perf_dual, perf_single, perf_swaps;
  logic [63:0] perf_z_empty, perf_z_loaduse, perf_z_redirect, perf_z_halt;
  logic [63:0] perf_s_halt, perf_s_loaduse, perf_s_raw, perf_s_waw, perf_s_both_a, perf_s_noswap, perf_s_scalar;
  logic [63:0] perf_redirects, perf_b_killed;

  always_ff @(posedge clk) begin
    if (rst) begin
      perf_cycles <= 0; perf_retired <= 0; perf_dual <= 0; perf_single <= 0; perf_swaps <= 0;
      perf_z_empty <= 0; perf_z_loaduse <= 0; perf_z_redirect <= 0; perf_z_halt <= 0;
      perf_s_halt <= 0; perf_s_loaduse <= 0; perf_s_raw <= 0; perf_s_waw <= 0;
      perf_s_both_a <= 0; perf_s_noswap <= 0; perf_s_scalar <= 0;
      perf_redirects <= 0; perf_b_killed <= 0;
    end else begin
      perf_cycles  <= perf_cycles + 1;
      perf_retired <= perf_retired + 64'(cmt_a_valid) + 64'(cmt_b_valid);
      if (redirect) perf_redirects <= perf_redirects + 1;
      if (ex_b_valid && b_killed) perf_b_killed <= perf_b_killed + 1;

      if (issue1) begin
        perf_dual <= perf_dual + 1;
        if (swap) perf_swaps <= perf_swaps + 1;
      end else if (issue0) begin
        perf_single <= perf_single + 1;
        if (DUAL_ISSUE == 0)  perf_s_scalar  <= perf_s_scalar + 1;
        else if (d0_halts)    perf_s_halt    <= perf_s_halt + 1;
        else if (lu1)         perf_s_loaduse <= perf_s_loaduse + 1;
        else if (raw01)       perf_s_raw     <= perf_s_raw + 1;
        else if (waw01)       perf_s_waw     <= perf_s_waw + 1;
        else if (both_a)      perf_s_both_a  <= perf_s_both_a + 1;
        else                  perf_s_noswap  <= perf_s_noswap + 1;
      end else begin
        if (!id_valid)         perf_z_empty    <= perf_z_empty + 1;
        else if (redirect)     perf_z_redirect <= perf_z_redirect + 1;
        else if (halt_pending) perf_z_halt     <= perf_z_halt + 1;
        else                   perf_z_loaduse  <= perf_z_loaduse + 1;
      end
    end
  end
`endif

endmodule
