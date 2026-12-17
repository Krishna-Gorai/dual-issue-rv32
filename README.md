# Dual-issue RV32I core with asymmetric pipes

An in-order **superscalar** RISC-V (RV32I) core in SystemVerilog. It fetches two
instructions per cycle and issues both when it can, into two **different**
pipelines:

| | Pipe A | Pipe B |
|---|---|---|
| ALU (add, shifts, compares, logic, LUI, AUIPC) | yes | yes |
| Branches, JAL, JALR | yes | – |
| Loads and stores | yes | – |
| ECALL / EBREAK (halt) | yes | – |

The same RTL builds three configurations, so the benefit of each feature can be
measured on identical binaries:

| config | `DUAL_ISSUE` | `SWAP` | behaviour |
|---|---|---|---|
| `scalar` | 0 | 0 | classic 5-stage scalar pipeline (baseline) |
| `dual` | 1 | 0 | older instruction always goes to pipe A (Pentium U/V-style) |
| `dual_swap` | 1 | 1 | if only the *younger* instruction needs pipe A, the pair is swapped and still dual-issues |

## Microarchitecture

```
            +---------+   2 instr/cycle   +-----------------+
   imem --> |   IF    | ----------------> |       ID        |   decode x2, hazard check,
 (2 ports)  |  fpc    |   pair: pc, pc+4  |  issue / steer  |   regfile read (4R)
            +---------+                   +--------+--------+
                 ^                       slot -> A |  | slot -> B
                 | redirect                        v  v
                 |                    +-----------+  +-----------+
                 +--------------------| EX  pipe A|  | EX  pipe B|  ALU + branch | ALU
                                      +-----+-----+  +-----+-----+
                       forwarding <---------+--------------+
                                      +-----v-----+  +-----v-----+
                            dmem <--> | MEM pipe A|  | MEM pipe B|  load/store | pass
                                      +-----+-----+  +-----+-----+
                                      +-----v-----+  +-----v-----+
                                      | WB  pipe A|  | WB  pipe B|  regfile write (2W)
                                      +-----------+  +-----------+
```

* **Fetch**: reads `pc` and `pc+4` every cycle into a two-slot ID buffer. After a
  single issue, slot 1 slides into slot 0 and one new instruction is fetched, so
  the issue window moves one instruction at a time and pairing opportunities are
  not lost.
* **Issue rules** (slot 0 is older): both issue unless one of these holds, in
  which case only slot 0 issues:
  1. slot 1 reads slot 0's destination (**RAW inside the pair**: no same-stage forwarding);
  2. both write the same register (**WAW inside the pair**);
  3. both need pipe A (**structural**);
  4. only slot 1 needs pipe A and `SWAP=0`;
  5. slot 1 depends on a load that is in EX (**load-use**);
  6. slot 0 halts the core.

  If slot 0 itself depends on a load in EX, nothing issues for one cycle.
* **Forwarding**: from MEM and WB of both pipes into EX of both pipes, youngest
  first. The register file writes through, so ID sees values being written in WB.
* **Branches**: predict not-taken; resolved in EX of pipe A. A taken branch
  flushes ID and, if its pipe-B partner is younger, kills that too (2-cycle
  penalty). With swapping, the pipe-B partner may be *older* and must survive:
  each pair carries a `b_younger` bit for this.
* **Memory**: one data port (pipe A, MEM stage), combinational reads in
  simulation. Memories are outside the core.

## Layout

```
rtl/      core.sv  decoder.sv  alu.sv  regfile.sv  fwd_mux.sv  defs.svh
tb/       tb_top.sv (retire trace, store log, perf counters)  sim_mem.sv
sw/       common/ (crt0, linker script, util.h)   bench/ (7 C benchmarks)
tools/    iss.py      reference RV32I simulator (golden model)
          randgen.py  random instruction-stream generator
          run.py      build / test / bench / synth driver
          mutate.py   mutation testing of the verification flow
synth/    synth_top.sv  synthesis wrapper (trace ports left unconnected)
results/  results.md (IPC), area.md (Yosys)
```

## Running

Requirements (Ubuntu 24.04): `verilator yosys gcc-riscv64-unknown-elf python3`.

```bash
sudo apt-get install -y verilator yosys gcc-riscv64-unknown-elf
```

```bash
make test       # RTL vs ISS on all benchmarks + 200 random programs, all 3 configs
make bench      # IPC and cycle-breakdown tables -> results/results.md
make synth      # gate count per config -> results/area.md
make mutate     # plant bugs, check the tests catch every one
```

Run one program: `python3 tools/run.py run build/sw/crc32.hex --cfg dual_swap`.

## Verification

1. **Golden model.** `tools/iss.py` is an independent RV32I simulator. For every
   program it writes a retire trace (`pc inst rd=value`, in program order) and a
   store log. The testbench writes the same two files from the core's retire
   ports (putting the pair back in program order when it was swapped). They must
   match line for line, along with the exit code and instruction count.
2. **Self-checking benchmarks.** Each C benchmark checks its own result and
   returns 0.
3. **Random programs.** `tools/randgen.py` generates programs dense in hazards:
   sources biased toward recently written registers, writes to `x0`, all load and
   store sizes, forward branches, JAL/JALR, and short counted loops.
4. **Mutation testing.** `tools/mutate.py` plants 12 realistic bugs (missing
   hazard checks, wrong kill logic, missing forwarding paths, ...) and checks
   that the flow catches every one.

## Results

Full tables: [`results/results.md`](results/results.md) (IPC, where every cycle
goes) and [`results/area.md`](results/area.md) (Yosys gate count).

| config | geomean IPC | speedup | cells | flip-flops |
|---|---:|---:|---:|---:|
| scalar | 0.749 | 1.00x | 6794 | 1368 |
| dual | 0.932 | 1.24x | 13179 | 1593 |
| dual_swap | 0.987 | **1.32x** | 13670 | 1594 |

Findings:

* **Swap steering is cheap and worth it**: +3.7% cells for +6% IPC on top of
  plain dual issue. It helps most where an ALU op is followed by a load or a
  branch (sort 1.13x -> 1.28x, crc32 1.29x -> 1.44x).
* **Taken branches are now the biggest loss**: 25-35% of cycles issue nothing
  because a taken branch flushed the front end (columns `0: branch` and
  `0: refill`). Branch prediction is the obvious next step.
* **The asymmetric design's cost shows up as "both need A"**: 15-25% of
  cycles in memory- and call-heavy code (vvadd, fib, hanoi, strsearch) issue
  only one instruction because two loads/stores/branches meet in one pair.
* **Dual issue roughly doubles the core's logic** (cells 1.94x scalar), mostly the
  4-read/2-write register file, the second ALU and the wider forwarding
  network, for a 1.24-1.32x speedup: the usual superscalar trade-off.

## Next steps

* Branch prediction in fetch (BTB + bimodal/gshare) to cut the 2-cycle taken-branch penalty.
* A `SYMMETRIC` configuration (both pipes full, two data ports) to quantify what
  the asymmetric design saves in area against what it loses in IPC.
* Intra-pair forwarding of simple ALU results ("cascaded ALU"), which removes the
  most common single-issue reason.
* RV32IM (a multiplier in pipe A), then CoreMark.
* FPGA bring-up (e.g. a Lattice iCE40/ECP5 board with Yosys + nextpnr).
