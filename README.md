# Dual-Issue RV32I Superscalar Core with Asymmetric Pipes

A **2-wide, in-order superscalar RISC-V processor** written in SystemVerilog.
Each cycle it fetches two instructions and, when they are independent, issues
both at once into two pipelines with **different capabilities**: a full pipe
for memory and control instructions, and a lightweight ALU-only pipe. A
**swap-steering** option lets the core reorder a pair across the two pipes to
dual-issue more often.

The project includes the full flow around the design: a reference instruction
set simulator, random test generation, trace-level comparison, mutation testing,
C benchmarks, and Yosys synthesis. Every performance and area claim below is
measured and reproducible with one command.

### Highlights

- **1.32x faster than a scalar 5-stage pipeline** (geomean IPC 0.987 vs 0.749)
  on the same binaries.
- **Swap steering**: +6% IPC for +3.7% logic over plain dual issue.
- **Verified against a golden model**: 7 benchmarks + 200 random programs x 3
  configurations = 621 runs, all matching the reference simulator instruction by
  instruction.
- **Mutation-tested verification**: 12 deliberately planted bugs, all 12 caught.
- **One RTL, three cores**: scalar, dual-issue, and dual-issue + swap, selected
  by two parameters, for fair comparisons.
- **Open-source tools only**: Verilator, Yosys, RISC-V GCC and Python.

### Contents

- [Background](#background)
- [Microarchitecture](#microarchitecture)
- [Results](#results)
- [Verification](#verification)
- [Getting started](#getting-started)
- [Repository layout](#repository-layout)
- [ISA support and limitations](#isa-support-and-limitations)
- [Roadmap](#roadmap)
- [References](#references)

---

## Background

A **scalar** pipeline completes at most one instruction per cycle (IPC ≤ 1).
A **superscalar** core duplicates parts of the pipeline so it can start several
instructions in the same cycle. Two instructions can issue together only if
the second does not need the first one's result and the hardware has room for
both.

Duplicating everything is expensive. A full second pipe needs a second memory
port, a second branch unit and more register-file ports. Real processors (the
original Pentium's U/V pipes, early ARM Cortex-A cores) therefore use
**asymmetric** pipes: only one pipe can do everything, the other handles just
the common simple operations. This project builds such a core and measures the
trade-off:

| | Pipe A | Pipe B |
|---|:---:|:---:|
| ALU: add/sub, shifts, compares, logic, LUI, AUIPC | yes | yes |
| Branches, JAL, JALR | yes | – |
| Loads and stores | yes | – |
| ECALL / EBREAK | yes | – |

---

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

Five stages (IF, ID, EX, MEM, WB) in both pipes.

- **Fetch** reads `pc` and `pc+4` every cycle into a two-slot buffer. After a
  single issue, slot 1 slides into slot 0 and one new instruction is fetched, so
  the issue window moves one instruction at a time and no pairing chance is lost.
- **Issue** (slot 0 is the older instruction): both issue unless one of these
  holds, in which case only slot 0 issues:
  1. slot 1 reads slot 0's result (**RAW inside the pair**: no same-stage forwarding);
  2. both write the same register (**WAW inside the pair**);
  3. both need pipe A (**structural hazard**);
  4. only slot 1 needs pipe A and swap steering is off;
  5. slot 1 depends on a load that is still in EX (**load-use**);
  6. slot 0 is ECALL/EBREAK.

  If slot 0 itself depends on a load in EX, nothing issues for one cycle.
- **Swap steering**: when only the *younger* instruction needs pipe A (e.g.
  `addi` followed by `lw`), the pair is swapped: older to pipe B, younger to
  pipe A, and both still issue.
- **Forwarding** from the MEM and WB stages of both pipes into EX of both pipes,
  youngest first. The register file has 4 read and 2 write ports and writes through.
- **Branches** use static not-taken prediction and resolve in EX of pipe A. A
  taken branch flushes the fetch buffer and, if its pipe-B partner is younger,
  kills that too (2-cycle penalty). With swapping, the partner may be *older*
  and must survive, so each pair carries a `b_younger` bit.
- **Memory**: one data port, used by pipe A in MEM. Instruction and data
  memories sit outside the core.

### Configurations

The same RTL builds three cores through two parameters:

| config | `DUAL_ISSUE` | `SWAP` | behaviour |
|---|:---:|:---:|---|
| `scalar` | 0 | 0 | classic 5-stage scalar pipeline (baseline); pipe B is removed in synthesis |
| `dual` | 1 | 0 | older instruction always goes to pipe A (Pentium U/V style) |
| `dual_swap` | 1 | 1 | adds swap steering |

---

## Results

Measured on seven self-checking C benchmarks compiled with `-O2 -march=rv32i`.
Full tables, including where every cycle goes, are in
[`results/results.md`](results/results.md) and [`results/area.md`](results/area.md).

| benchmark | instructions | scalar IPC | dual IPC | dual+swap IPC | speedup (dual+swap) |
|---|---:|---:|---:|---:|---:|
| vvadd | 16,452 | 0.727 | 0.864 | 0.889 | 1.22x |
| sort | 43,236 | 0.675 | 0.762 | 0.863 | 1.28x |
| crc32 | 68,669 | 0.783 | 1.011 | 1.130 | 1.44x |
| fib | 53,646 | 0.789 | 1.020 | 1.131 | 1.43x |
| matmul | 186,284 | 0.733 | 0.952 | 0.971 | 1.32x |
| hanoi | 25,831 | 0.818 | 1.132 | 1.145 | 1.40x |
| strsearch | 10,156 | 0.730 | 0.837 | 0.838 | 1.15x |
| **geomean** | | **0.749** | **0.932** | **0.987** | **1.32x** |

Area from Yosys (generic gates, core only, trace ports removed):

| config | logic cells | flip-flops | area vs scalar | speedup vs scalar |
|---|---:|---:|---:|---:|
| scalar | 6,794 | 1,368 | 1.00x | 1.00x |
| dual | 13,179 | 1,593 | 1.94x | 1.24x |
| dual_swap | 13,670 | 1,594 | 2.01x | 1.32x |

**What the numbers show**

- **Swap steering is cheap and worth it**: +3.7% logic for +6% IPC on top of
  plain dual issue. It matters most when an ALU operation is followed by a
  load or branch (sort: 1.13x → 1.28x, crc32: 1.29x → 1.44x).
- **Taken branches are now the main bottleneck**: 25–35% of cycles issue
  nothing while the front end recovers from a taken branch. Branch prediction
  is the next step.
- **The price of asymmetry**: in memory- and call-heavy code (vvadd, fib,
  hanoi, strsearch), 15–25% of cycles issue only one instruction because two
  memory/control instructions met in one pair and there is only one pipe A.
- **Superscalar is not free**: dual issue roughly doubles the logic, mostly the
  4-read/2-write register file, the second ALU and the wider forwarding network,
  for a 1.24–1.32x speedup.

---

## Verification

1. **Golden model.** [`tools/iss.py`](tools/iss.py) is an independent RV32I
   instruction-set simulator. For every program it writes a retire trace
   (`pc instruction rd=value`, in program order) and a log of every store. The
   testbench produces the same two files from the core's retire ports, putting
   swapped pairs back in program order. They must match line for line, along
   with the exit code and the retired-instruction count.
2. **Self-checking benchmarks.** Each C program verifies its own result.
3. **Random programs.** [`tools/randgen.py`](tools/randgen.py) generates
   programs dense in hazards: sources biased toward recently written registers,
   writes to `x0`, every load/store size, forward branches, JAL/JALR and short
   loops.
4. **Mutation testing.** [`tools/mutate.py`](tools/mutate.py) plants 12
   realistic bugs one at a time (missing hazard checks, wrong branch-kill logic,
   missing or misprioritised forwarding paths, no register-file write-through,
   a wrong store lane, ...) and checks that the test flow catches each one.
   All 12 are caught.

---

## Getting started

**Requirements** (tested on Ubuntu 24.04): Verilator 5, Yosys, the RISC-V GNU
toolchain and Python 3.

```bash
sudo apt-get install -y verilator yosys gcc-riscv64-unknown-elf
```

```bash
git clone https://github.com/Krishna-Gorai/dual-issue-rv32
```

```bash
cd dual-issue-rv32
```

```bash
make test     # RTL vs ISS: 7 benchmarks + 200 random programs on all 3 configs
```

```bash
make bench    # IPC and cycle-breakdown tables -> results/results.md
```

```bash
make synth    # gate count per configuration -> results/area.md
```

```bash
make mutate   # plant bugs and check that the tests catch every one
```

Run a single program on one configuration (after `make test` or `make bench` has built it):

```bash
python3 tools/run.py run build/sw/crc32.hex --cfg dual_swap
```

**Adding your own program:** put a C file in `sw/bench/` whose `main` returns 0
on success (use `print()` from `sw/common/util.h` for output), add its name to
`BENCHES` in `tools/run.py`, and run `make test`.

---

## Repository layout

```
rtl/       core.sv      the dual-issue pipeline (fetch, issue/steer, both pipes, forwarding)
           decoder.sv   RV32I decoder        alu.sv      ALU
           regfile.sv   4R/2W register file  fwd_mux.sv  forwarding mux
           defs.svh     opcode / ALU-op definitions
tb/        tb_top.sv    testbench: retire trace, store log, performance counters
           sim_mem.sv   simulation memory with a UART at 0x1000_0000
sw/        common/      startup code, linker script, util.h
           bench/       7 C benchmarks
tools/     iss.py       reference RV32I simulator (golden model)
           randgen.py   random program generator
           run.py       build / test / bench / synth driver
           mutate.py    mutation testing
synth/     synth_top.sv synthesis wrapper (debug ports left unconnected)
results/   results.md, area.md
```

---

## ISA support and limitations

- **RV32I base integer ISA**: all computational, load/store, branch and jump
  instructions. `FENCE` is a no-op; `ECALL`/`EBREAK` stop the simulation (the
  value in `a0` is the exit code).
- Not implemented: CSRs, exceptions and interrupts, privilege modes, the M
  extension (the compiler uses libgcc for multiply/divide), compressed
  instructions.
- Loads and stores must be naturally aligned.
- Memories are modelled as single-cycle (no caches), so results isolate the
  pipeline itself.
- Illegal instructions halt the core and are reported by the testbench.

---

## Roadmap

- [ ] Branch prediction in fetch (BTB + bimodal / gshare) to cut the taken-branch penalty.
- [ ] A `SYMMETRIC` configuration (two full pipes, two data ports) to measure
      exactly what asymmetry saves in area and costs in IPC.
- [ ] Cascaded ALU: forward a simple ALU result to its pair partner in the same
      cycle, removing the most common single-issue reason.
- [ ] RV32IM (multiplier in pipe A), then CoreMark.
- [ ] FPGA bring-up with Yosys + nextpnr (Lattice iCE40 / ECP5).

---

## References

- J. L. Hennessy and D. A. Patterson, *Computer Architecture: A Quantitative
  Approach*: instruction-level parallelism and multiple issue.
- D. A. Patterson and J. L. Hennessy, *Computer Organization and Design,
  RISC-V Edition*: the 5-stage pipeline, hazards and forwarding.
- *The RISC-V Instruction Set Manual, Volume I: Unprivileged ISA*.
- D. Alpert and D. Avnon, "Architecture of the Pentium Microprocessor,"
  *IEEE Micro*, 1993: the original U/V asymmetric dual-pipe design.
