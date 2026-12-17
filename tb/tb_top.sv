// Top-level testbench.
//   +hex=<file>        program image (one 32-bit word per line, from address 0)
//   +trace=<file>      write the retire trace (program order) to <file>
//   +stores=<file>     write every store (addr, byte enables, data) to <file>
//   +maxcycles=<n>     give up after n cycles (default 20M)
// At the end it prints EXIT <a0> and STAT lines with the performance counters.
module tb_top;
  parameter DUAL_ISSUE = 1;
  parameter SWAP       = 1;

  logic clk = 1'b0;
  logic rst = 1'b1;
  always #5 clk = ~clk;

  logic [31:0] imem_addr0, imem_addr1, imem_rdata0, imem_rdata1;
  logic        dmem_req, dmem_we;
  logic [3:0]  dmem_be;
  logic [31:0] dmem_addr, dmem_wdata, dmem_rdata;
  logic        cmt_a_valid, cmt_a_we, cmt_b_valid, cmt_b_we, cmt_b_younger, halt;
  logic [31:0] cmt_a_pc, cmt_a_inst, cmt_a_wdata, cmt_b_pc, cmt_b_inst, cmt_b_wdata;
  logic [4:0]  cmt_a_rd, cmt_b_rd;

  core #(.DUAL_ISSUE(DUAL_ISSUE), .SWAP(SWAP)) dut (
    .clk(clk), .rst(rst),
    .imem_addr0(imem_addr0), .imem_addr1(imem_addr1),
    .imem_rdata0(imem_rdata0), .imem_rdata1(imem_rdata1),
    .dmem_req(dmem_req), .dmem_we(dmem_we), .dmem_be(dmem_be),
    .dmem_addr(dmem_addr), .dmem_wdata(dmem_wdata), .dmem_rdata(dmem_rdata),
    .cmt_a_valid(cmt_a_valid), .cmt_a_pc(cmt_a_pc), .cmt_a_inst(cmt_a_inst),
    .cmt_a_we(cmt_a_we), .cmt_a_rd(cmt_a_rd), .cmt_a_wdata(cmt_a_wdata),
    .cmt_b_valid(cmt_b_valid), .cmt_b_pc(cmt_b_pc), .cmt_b_inst(cmt_b_inst),
    .cmt_b_we(cmt_b_we), .cmt_b_rd(cmt_b_rd), .cmt_b_wdata(cmt_b_wdata),
    .cmt_b_younger(cmt_b_younger), .halt(halt)
  );

  sim_mem memory (
    .clk(clk),
    .iaddr0(imem_addr0), .iaddr1(imem_addr1), .idata0(imem_rdata0), .idata1(imem_rdata1),
    .req(dmem_req), .we(dmem_we), .be(dmem_be), .addr(dmem_addr),
    .wdata(dmem_wdata), .rdata(dmem_rdata)
  );

  string       tracefile, storefile;
  integer      tf = 0, sf = 0;
  longint      maxcycles = 20000000;
  longint      cycle = 0;
  logic [31:0] shadow [0:31];   // architectural registers, rebuilt from the retire stream

  initial begin
    for (int i = 0; i < 32; i++) shadow[i] = 32'b0;
    if ($value$plusargs("trace=%s", tracefile))  tf = $fopen(tracefile, "w");
    if ($value$plusargs("stores=%s", storefile)) sf = $fopen(storefile, "w");
    void'($value$plusargs("maxcycles=%d", maxcycles));
    repeat (2) @(negedge clk);
    rst = 1'b0;
  end

  function automatic logic [31:0] bemask(input logic [3:0] be);
    bemask = {{8{be[3]}}, {8{be[2]}}, {8{be[1]}}, {8{be[0]}}};
  endfunction

  task automatic retire(input logic [31:0] pc, input logic [31:0] inst,
                        input logic we, input logic [4:0] rd, input logic [31:0] wd);
    if (we) shadow[rd] = wd;
    if (tf != 0) begin
      if (we) $fdisplay(tf, "%08x %08x x%0d=%08x", pc, inst, rd, wd);
      else    $fdisplay(tf, "%08x %08x", pc, inst);
    end
  endtask

  task automatic report();
    $display("");
    if (cmt_a_inst[6:0] != 7'b1110011)
      $display("ILLEGAL instruction %08x at pc %08x", cmt_a_inst, cmt_a_pc);
    $display("EXIT %0d", $signed(shadow[10]));
    // counters update at this same clock edge: add the final cycle by hand
    $display("STAT cycles %0d",          dut.perf_cycles + 1);
    $display("STAT retired %0d",         dut.perf_retired + 64'(cmt_a_valid) + 64'(cmt_b_valid));
    $display("STAT dual %0d",            dut.perf_dual);
    $display("STAT single %0d",          dut.perf_single);
    $display("STAT swaps %0d",           dut.perf_swaps);
    $display("STAT z_empty %0d",         dut.perf_z_empty);
    $display("STAT z_loaduse %0d",       dut.perf_z_loaduse);
    $display("STAT z_redirect %0d",      dut.perf_z_redirect);
    $display("STAT z_halt %0d",          dut.perf_z_halt);
    $display("STAT s_halt %0d",          dut.perf_s_halt);
    $display("STAT s_loaduse %0d",       dut.perf_s_loaduse);
    $display("STAT s_raw %0d",           dut.perf_s_raw);
    $display("STAT s_waw %0d",           dut.perf_s_waw);
    $display("STAT s_both_a %0d",        dut.perf_s_both_a);
    $display("STAT s_noswap %0d",        dut.perf_s_noswap);
    $display("STAT s_scalar %0d",        dut.perf_s_scalar);
    $display("STAT redirects %0d",       dut.perf_redirects);
    $display("STAT b_killed %0d",        dut.perf_b_killed);
  endtask

  always @(posedge clk) begin
    if (!rst) begin
      cycle++;
      if (sf != 0 && dmem_req && dmem_we)
        $fdisplay(sf, "%08x %1x %08x", dmem_addr, dmem_be, dmem_wdata & bemask(dmem_be));

      // retire in program order
      if (cmt_a_valid && cmt_b_valid && !cmt_b_younger) begin
        retire(cmt_b_pc, cmt_b_inst, cmt_b_we, cmt_b_rd, cmt_b_wdata);
        retire(cmt_a_pc, cmt_a_inst, cmt_a_we, cmt_a_rd, cmt_a_wdata);
      end else begin
        if (cmt_a_valid) retire(cmt_a_pc, cmt_a_inst, cmt_a_we, cmt_a_rd, cmt_a_wdata);
        if (cmt_b_valid) retire(cmt_b_pc, cmt_b_inst, cmt_b_we, cmt_b_rd, cmt_b_wdata);
      end

      if (halt) begin
        report();
        if (tf != 0) $fclose(tf);
        if (sf != 0) $fclose(sf);
        $finish;
      end
      if (cycle >= maxcycles) begin
        $display("\nTIMEOUT after %0d cycles", cycle);
        $finish;
      end
    end
  end
endmodule
