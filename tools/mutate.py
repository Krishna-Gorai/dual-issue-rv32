#!/usr/bin/env python3
"""Mutation testing: does the verification flow catch real bugs?

Each mutation plants a known bug in the RTL, runs `run.py test`, and expects at
least one failure. The original file is always restored afterwards.

    mutate.py [--random N]
"""
import argparse
import os
import shutil
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

# (description, file, original text, mutated text)
MUTATIONS = [
    ("no RAW check inside a pair", "rtl/core.sv",
     "!lu1 && !raw01 && !waw01", "!lu1 && !waw01"),
    ("no WAW check inside a pair", "rtl/core.sv",
     "!raw01 && !waw01 && !both_a", "!raw01 && !both_a"),
    ("no load-use stall for slot 0", "rtl/core.sv",
     "~halt_pending & ~lu0;", "~halt_pending;"),
    ("no load-use check for slot 1", "rtl/core.sv",
     "!d0_halts && !lu1 &&", "!d0_halts &&"),
    ("younger pipe-B partner of a taken branch not killed", "rtl/core.sv",
     "wire b_killed = redirect & ex_b_younger;", "wire b_killed = 1'b0;"),
    ("older pipe-B partner of a taken branch killed", "rtl/core.sv",
     "wire b_killed = redirect & ex_b_younger;", "wire b_killed = redirect;"),
    ("swap does not exchange operands", "rtl/core.sv",
     "ex_a_inst <= id_inst1; ex_a_rs1v <= rf2;", "ex_a_inst <= id_inst1; ex_a_rs1v <= rf0;"),
    ("no forwarding from pipe-B MEM", "rtl/fwd_mux.sv",
     "else if (m_b_v && m_b_rd == r)", "else if (1'b0)"),
    ("no forwarding from pipe-A WB", "rtl/fwd_mux.sv",
     "else if (w_a_v && w_a_rd == r)", "else if (1'b0)"),
    ("older WB value wins over newer MEM value", "rtl/fwd_mux.sv",
     "else if (m_a_v && m_a_rd == r)    y = m_a_d;\n    else if (m_b_v && m_b_rd == r)    y = m_b_d;\n    else if (w_a_v && w_a_rd == r)    y = w_a_d;",
     "else if (w_a_v && w_a_rd == r)    y = w_a_d;\n    else if (m_a_v && m_a_rd == r)    y = m_a_d;\n    else if (m_b_v && m_b_rd == r)    y = m_b_d;"),
    ("regfile has no write-through", "rtl/regfile.sv",
     "else if (w0 && a0 == a)     rd_port = d0;\n    else if (w1 && a1 == a)     rd_port = d1;\n", ""),
    ("SH stores the wrong half", "rtl/core.sv",
     "dmem_wdata = {2{mem_a_sdata[15:0]}}", "dmem_wdata = {2{mem_a_sdata[31:16]}}"),
]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--random", type=int, default=30)
    ap.add_argument("--only", help="run only mutations whose description contains this text")
    args = ap.parse_args()
    caught = 0
    muts = [m for m in MUTATIONS if not args.only or args.only in m[0]]
    for desc, path, old, new in muts:
        full = os.path.join(ROOT, path)
        backup = full + ".orig"
        shutil.copy(full, backup)
        try:
            src = open(full).read()
            if src.count(old) != 1:
                print("SKIP  %-55s (pattern not found)" % desc)
                continue
            open(full, "w").write(src.replace(old, new))
            r = subprocess.run([sys.executable, os.path.join(ROOT, "tools", "run.py"), "test",
                                "--random", str(args.random)], capture_output=True, text=True)
            summary = r.stdout.strip().splitlines()[-1] if r.stdout.strip() else r.stderr.strip()[-200:]
            ok = r.returncode != 0
            caught += ok
            print("%s %-55s %s" % ("CAUGHT" if ok else "MISSED", desc, summary))
        finally:
            shutil.move(backup, full)
    print("\n%d/%d mutations caught" % (caught, len(muts)))
    sys.exit(0 if caught == len(muts) else 1)


if __name__ == "__main__":
    main()
