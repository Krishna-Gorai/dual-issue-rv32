#!/usr/bin/env python3
"""Build, verify and benchmark the dual-issue core.

    run.py test  [--random N]   compare RTL vs ISS on all benchmarks + N random tests,
                                for every core configuration
    run.py bench                IPC / issue-breakdown tables -> results/results.md
    run.py synth                Yosys area per configuration -> results/area.md
    run.py run PROG.hex [--cfg NAME]   run one program on one configuration
"""
import argparse
import concurrent.futures as cf
import filecmp
import hashlib
import os
import re
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
BUILD = os.path.join(ROOT, "build")
sys.path.insert(0, os.path.join(ROOT, "tools"))
import iss  # noqa: E402
import randgen  # noqa: E402

# name -> (DUAL_ISSUE, SWAP)
CONFIGS = {
    "scalar":    (0, 0),
    "dual":      (1, 0),
    "dual_swap": (1, 1),
}
RTL = ["rtl/decoder.sv", "rtl/alu.sv", "rtl/regfile.sv", "rtl/fwd_mux.sv", "rtl/core.sv"]
TB = ["tb/sim_mem.sv", "tb/tb_top.sv"]
BENCHES = ["vvadd", "sort", "crc32", "fib", "matmul", "hanoi", "strsearch"]
CC = "riscv64-unknown-elf-gcc"
CFLAGS = ["-march=rv32i", "-mabi=ilp32", "-O2", "-nostdlib", "-nostartfiles", "-ffreestanding",
          "-fno-tree-loop-distribute-patterns", "-Isw/common", "-T", "sw/common/link.ld"]
JOBS = os.cpu_count() or 4


def sh(cmd, **kw):
    r = subprocess.run(cmd, cwd=ROOT, capture_output=True, text=True, errors="replace", **kw)
    return r


def must(cmd):
    r = sh(cmd)
    if r.returncode != 0:
        sys.exit("command failed: %s\n%s%s" % (" ".join(cmd), r.stdout, r.stderr))
    return r


# --------------------------------------------------------------------------- build
def build_sim(cfg):
    dual, swap = CONFIGS[cfg]
    mdir = os.path.join(BUILD, "obj_" + cfg)
    exe = os.path.join(mdir, "Vtb")
    # rebuild when the source CONTENTS change (timestamps are unreliable: restoring
    # a file from a backup brings back an old mtime)
    h = hashlib.sha256()
    for f in RTL + TB + ["rtl/defs.svh"]:
        h.update(open(os.path.join(ROOT, f), "rb").read())
    stamp = os.path.join(mdir, "src.sha256")
    if os.path.exists(exe) and os.path.exists(stamp) and open(stamp).read() == h.hexdigest():
        return exe
    must(["verilator", "--binary", "--timing", "-Wno-fatal", "-Wno-lint", "-Wno-style",
          "-Irtl", "-GDUAL_ISSUE=%d" % dual, "-GSWAP=%d" % swap, "--top-module", "tb_top",
          "--Mdir", mdir, "-o", "Vtb", "-j", "2"] + RTL + TB)
    with open(stamp, "w") as f:
        f.write(h.hexdigest())
    return exe


def to_hex(elf, hexfile):
    binf = hexfile[:-4] + ".bin"
    must(["riscv64-unknown-elf-objcopy", "-O", "binary", elf, binf])
    data = open(binf, "rb").read()
    data += b"\0" * (-len(data) % 4)
    with open(hexfile, "w") as f:
        for i in range(0, len(data), 4):
            f.write("%08x\n" % int.from_bytes(data[i:i + 4], "little"))
    must(["bash", "-c", "riscv64-unknown-elf-objdump -d %s > %s" % (elf, hexfile[:-4] + ".dis")])


def build_bench(name):
    out = os.path.join(BUILD, "sw", name)
    os.makedirs(os.path.dirname(out), exist_ok=True)
    must([CC] + CFLAGS + ["-o", out + ".elf", "sw/common/crt0.S", "sw/bench/%s.c" % name, "-lgcc"])
    to_hex(out + ".elf", out + ".hex")
    return out + ".hex"


def build_random(seed, length):
    out = os.path.join(BUILD, "rand", "rand_%d" % seed)
    os.makedirs(os.path.dirname(out), exist_ok=True)
    with open(out + ".S", "w") as f:
        f.write(randgen.Gen(seed).program(length))
    must([CC, "-march=rv32i", "-mabi=ilp32", "-nostdlib", "-nostartfiles", "-T", "sw/common/link.ld",
          "-o", out + ".elf", out + ".S"])
    to_hex(out + ".elf", out + ".hex")
    return out + ".hex"


# --------------------------------------------------------------------------- run
def run_iss(hexfile):
    base = hexfile[:-4]
    with open(base + ".iss.trace", "w") as tf, open(base + ".iss.stores", "w") as sf, \
            open(os.devnull, "w") as null:
        status, a0, n = iss.run(iss.load_hex(hexfile), tf, sf, uart=null)
    return {"status": status, "exit": a0, "instret": n}


def run_rtl(cfg, hexfile, trace=True, maxcycles=None):
    base = hexfile[:-4] + "." + cfg
    args = [os.path.join(BUILD, "obj_" + cfg, "Vtb"), "+hex=" + hexfile]
    if maxcycles:
        args.append("+maxcycles=%d" % maxcycles)
    if trace:
        args += ["+trace=" + base + ".trace", "+stores=" + base + ".stores"]
    r = sh(args)
    res = {"stdout": r.stdout, "stats": {}}
    m = re.search(r"^EXIT (-?\d+)", r.stdout, re.M)
    res["exit"] = int(m.group(1)) if m else None
    res["status"] = ("TIMEOUT" if "TIMEOUT" in r.stdout else
                     "ILLEGAL" if "ILLEGAL" in r.stdout else
                     "HALT" if m else "CRASH")
    for k, v in re.findall(r"^STAT (\w+) (\d+)", r.stdout, re.M):
        res["stats"][k] = int(v)
    return res


def first_diff(a, b):
    with open(a) as fa, open(b) as fb:
        for i, (la, lb) in enumerate(zip(fa, fb), 1):
            if la != lb:
                return "line %d: iss '%s' rtl '%s'" % (i, la.strip(), lb.strip())
    return "lengths differ"


def check(cfg, hexfile, ref):
    base = hexfile[:-4]
    # a correct core needs at most ~4 cycles per instruction: cap runaway runs
    res = run_rtl(cfg, hexfile, maxcycles=10 * ref["instret"] + 1000)
    name = os.path.basename(base)
    errs = []
    if res["status"] != ref["status"]:
        errs.append("status rtl=%s iss=%s" % (res["status"], ref["status"]))
    if res["exit"] != ref["exit"]:
        errs.append("exit rtl=%s iss=%s" % (res["exit"], ref["exit"]))
    for kind in ("trace", "stores"):
        a, b = base + ".iss." + kind, base + "." + cfg + "." + kind
        if not os.path.exists(b) or not filecmp.cmp(a, b, shallow=False):
            errs.append("%s mismatch (%s)" % (kind, first_diff(a, b) if os.path.exists(b) else "missing"))
    if res["stats"].get("retired") not in (None, ref["instret"]):
        errs.append("retired %s != iss %d" % (res["stats"].get("retired"), ref["instret"]))
    return name, cfg, errs, res


# --------------------------------------------------------------------------- commands
def cmd_test(args):
    with cf.ThreadPoolExecutor(JOBS) as ex:
        list(ex.map(build_sim, CONFIGS))
        hexes = list(ex.map(build_bench, BENCHES))
        hexes += list(ex.map(lambda s: build_random(s, args.length), range(1, args.random + 1)))
    with cf.ProcessPoolExecutor(JOBS) as ex:
        refs = dict(zip(hexes, ex.map(run_iss, hexes)))
    bad_ref = [h for h, r in refs.items() if r["status"] != "HALT" or r["exit"] != 0]
    for h in bad_ref:
        print("ISS FAILED on %s: %s" % (h, refs[h]))
    fails = 0
    with cf.ThreadPoolExecutor(JOBS) as ex:
        futs = [ex.submit(check, cfg, h, refs[h]) for h in hexes for cfg in CONFIGS]
        for f in futs:
            name, cfg, errs, _ = f.result()
            if errs:
                fails += 1
                print("FAIL %-12s %-10s %s" % (name, cfg, "; ".join(errs)))
    total = len(hexes) * len(CONFIGS)
    print("%d/%d runs passed (%d benchmarks + %d random tests x %d configs)"
          % (total - fails, total, len(BENCHES), args.random, len(CONFIGS)))
    sys.exit(1 if fails or bad_ref else 0)


def cmd_bench(args):
    with cf.ThreadPoolExecutor(JOBS) as ex:
        list(ex.map(build_sim, CONFIGS))
        hexes = list(ex.map(build_bench, BENCHES))
    with cf.ThreadPoolExecutor(JOBS) as ex:
        res = {(b, c): ex.submit(run_rtl, c, h, False) for b, h in zip(BENCHES, hexes) for c in CONFIGS}
        res = {k: v.result() for k, v in res.items()}
    for (b, c), r in res.items():
        if r["status"] != "HALT" or r["exit"] != 0:
            sys.exit("benchmark %s failed on %s: %s" % (b, c, r["stdout"][-500:]))

    L = []
    L.append("# Benchmark results\n")
    L.append("All configurations run the same binaries; every run self-checks and "
             "matches the ISS trace (`run.py test`).\n")
    L.append("## IPC\n")
    L.append("| benchmark | instructions | scalar IPC | dual IPC | dual+swap IPC | speedup dual | speedup dual+swap |")
    L.append("|---|---:|---:|---:|---:|---:|---:|")
    geo = {c: 1.0 for c in CONFIGS}
    for b in BENCHES:
        st = {c: res[(b, c)]["stats"] for c in CONFIGS}
        ipc = {c: st[c]["retired"] / st[c]["cycles"] for c in CONFIGS}
        for c in CONFIGS:
            geo[c] *= ipc[c]
        L.append("| %s | %d | %.3f | %.3f | %.3f | %.2fx | %.2fx |" % (
            b, st["scalar"]["retired"], ipc["scalar"], ipc["dual"], ipc["dual_swap"],
            st["scalar"]["cycles"] / st["dual"]["cycles"],
            st["scalar"]["cycles"] / st["dual_swap"]["cycles"]))
    n = len(BENCHES)
    g = {c: geo[c] ** (1 / n) for c in CONFIGS}
    L.append("| **geomean** | | **%.3f** | **%.3f** | **%.3f** | **%.2fx** | **%.2fx** |" % (
        g["scalar"], g["dual"], g["dual_swap"], g["dual"] / g["scalar"], g["dual_swap"] / g["scalar"]))

    for cfg in ("dual", "dual_swap"):
        L.append("\n## Where the cycles go: `%s` (%% of cycles)\n" % cfg)
        L.append("Every cycle is exactly one of: dual issue, single issue (with the reason the "
                 "second slot was not used), or no issue.\n")
        cols = [("dual", "dual"), ("single", "single"),
                ("s_raw", "1: RAW in pair"), ("s_both_a", "1: both need A"),
                ("s_noswap", "1: needs swap"), ("s_loaduse", "1: load-use"),
                ("s_waw", "1: WAW in pair"),
                ("z_loaduse", "0: load-use"), ("z_redirect", "0: branch"), ("z_empty", "0: refill")]
        L.append("| benchmark | " + " | ".join(c[1] for c in cols) + " |")
        L.append("|---|" + "---:|" * len(cols))
        for b in BENCHES:
            st = res[(b, cfg)]["stats"]
            L.append("| %s | " % b + " | ".join("%.1f" % (100 * st[k] / st["cycles"]) for k, _ in cols) + " |")
    L.append("\nColumns `1: ...` are single-issue cycles by reason; `0: ...` are cycles with nothing issued. "
             "`0: branch` is the cycle a taken branch resolves; `0: refill` is the cycle after, while the "
             "new target is fetched. `needs swap` only exists without swap steering.")

    os.makedirs(os.path.join(ROOT, "results"), exist_ok=True)
    out = os.path.join(ROOT, "results", "results.md")
    with open(out, "w") as f:
        f.write("\n".join(L) + "\n")
    print("\n".join(L))
    print("\nwritten to", os.path.relpath(out, ROOT))


def synth_one(cfg):
    dual, swap = CONFIGS[cfg]
    script = ("read_verilog -sv -Irtl %s synth/synth_top.sv; "
              "chparam -set DUAL_ISSUE %d -set SWAP %d synth_top; "
              "synth -flatten -top synth_top; abc -g AND,NAND,OR,NOR,XOR,XNOR,MUX; opt_clean; stat"
              % (" ".join(RTL), dual, swap))
    r = must(["yosys", "-q", "-p", script + "; tee -o build/synth_%s.txt stat" % cfg])
    text = open(os.path.join(BUILD, "synth_%s.txt" % cfg)).read()
    cells = int(re.search(r"Number of cells:\s+(\d+)", text).group(1))
    ffs = sum(int(n) for n in re.findall(r"\$_S?DFFE?_\w+\s+(\d+)", text))
    return cfg, cells, ffs


def cmd_synth(args):
    os.makedirs(BUILD, exist_ok=True)
    with cf.ThreadPoolExecutor(len(CONFIGS)) as ex:
        rows = list(ex.map(synth_one, CONFIGS))
    base = rows[0][1]
    L = ["# Area (Yosys generic gates)\n",
         "Core only, through `synth/synth_top.sv` (memories outside; trace ports unconnected). "
         "`synth -flatten; abc -g AND,NAND,OR,NOR,XOR,XNOR,MUX`.\n",
         "| config | cells | flip-flops | vs scalar |", "|---|---:|---:|---:|"]
    for cfg, cells, ffs in rows:
        L.append("| %s | %d | %d | %.2fx |" % (cfg, cells, ffs, cells / base))
    out = os.path.join(ROOT, "results", "area.md")
    os.makedirs(os.path.dirname(out), exist_ok=True)
    with open(out, "w") as f:
        f.write("\n".join(L) + "\n")
    print("\n".join(L))


def cmd_run(args):
    build_sim(args.cfg)
    r = run_rtl(args.cfg, os.path.abspath(args.hex))
    print(r["stdout"])


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    t = sub.add_parser("test")
    t.add_argument("--random", type=int, default=50)
    t.add_argument("--length", type=int, default=600)
    sub.add_parser("bench")
    sub.add_parser("synth")
    r = sub.add_parser("run")
    r.add_argument("hex")
    r.add_argument("--cfg", default="dual_swap", choices=list(CONFIGS))
    args = ap.parse_args()
    {"test": cmd_test, "bench": cmd_bench, "synth": cmd_synth, "run": cmd_run}[args.cmd](args)


if __name__ == "__main__":
    main()
