// Simulation memory: 256 KB at address 0, two instruction read ports and one
// data port, all with combinational reads. Writes happen on the clock edge.
// MMIO: a store to 0x1000_0000 prints its low byte as a character.
module sim_mem #(
  parameter WORDS = 65536
)(
  input  logic        clk,
  input  logic [31:0] iaddr0,
  input  logic [31:0] iaddr1,
  output logic [31:0] idata0,
  output logic [31:0] idata1,
  input  logic        req,
  input  logic        we,
  input  logic [3:0]  be,
  input  logic [31:0] addr,
  input  logic [31:0] wdata,
  output logic [31:0] rdata
);
  localparam [31:0] UART_ADDR = 32'h1000_0000;

  logic [31:0] mem [0:WORDS-1];

  function automatic logic [31:0] rd(input logic [31:0] a);
    if (a[31:2] < WORDS) rd = mem[a[17:2]];
    else                 rd = 32'b0;
  endfunction

  assign idata0 = rd(iaddr0);
  assign idata1 = rd(iaddr1);
  assign rdata  = req ? rd(addr) : 32'b0;

  initial begin
    string hexfile;
    for (int i = 0; i < WORDS; i++) mem[i] = 32'b0;
    if ($value$plusargs("hex=%s", hexfile)) $readmemh(hexfile, mem);
    else $display("WARNING: no +hex=<file> given, memory is empty");
  end

  always @(posedge clk) begin
    if (req && we) begin
      if (addr == UART_ADDR) begin
        $write("%c", wdata[7:0]);
        $fflush();
      end else if (addr[31:2] < WORDS) begin
        if (be[0]) mem[addr[17:2]][7:0]   <= wdata[7:0];
        if (be[1]) mem[addr[17:2]][15:8]  <= wdata[15:8];
        if (be[2]) mem[addr[17:2]][23:16] <= wdata[23:16];
        if (be[3]) mem[addr[17:2]][31:24] <= wdata[31:24];
      end
    end
  end
endmodule
