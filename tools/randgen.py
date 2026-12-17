#!/usr/bin/env python3
"""Random RV32I test generator.

Produces an assembly program full of the situations a dual-issue core must
get right: back-to-back dependences (inside a pair and across pairs),
load-use, same-destination pairs, loads/stores of every size, forward
branches, JAL/JALR, and short counted loops (taken backward branches).

    randgen.py SEED OUT.S [--length N]

Register use:  x1-x19 random,  x20 data base,  x21 jump target,  x23 loop counter.
"""
import argparse
import random

POOL = list(range(1, 20))
BASE, JT, LOOP = 20, 21, 23

R_OPS = ["add", "sub", "sll", "slt", "sltu", "xor", "srl", "sra", "or", "and"]
I_OPS = ["addi", "slti", "sltiu", "xori", "ori", "andi"]
SH_OPS = ["slli", "srli", "srai"]
LOADS = [("lb", 1), ("lh", 2), ("lw", 4), ("lbu", 1), ("lhu", 2)]
STORES = [("sb", 1), ("sh", 2), ("sw", 4)]
BRANCHES = ["beq", "bne", "blt", "bge", "bltu", "bgeu"]
BUF_BYTES = 256


class Gen:
    def __init__(self, seed):
        self.r = random.Random(seed)
        self.out = []
        self.recent = []
        self.nlabel = 0

    def label(self):
        self.nlabel += 1
        return "L%d" % self.nlabel

    def src(self):
        # bias sources toward recently written registers to create hazards
        if self.recent and self.r.random() < 0.6:
            return self.r.choice(self.recent[-3:])
        return self.r.choice(POOL + [0])

    def dst(self):
        d = self.r.choice(POOL) if self.r.random() > 0.03 else 0
        if d:
            self.recent.append(d)
            self.recent = self.recent[-6:]
        return d

    def emit(self, s):
        self.out.append("    " + s)

    def simple(self):
        r = self.r
        k = r.random()
        if k < 0.30:
            s1, s2 = self.src(), self.src()
            self.emit("%s x%d, x%d, x%d" % (r.choice(R_OPS), self.dst(), s1, s2))
        elif k < 0.48:
            s1 = self.src()
            self.emit("%s x%d, x%d, %d" % (r.choice(I_OPS), self.dst(), s1, r.randint(-2048, 2047)))
        elif k < 0.55:
            s1 = self.src()
            self.emit("%s x%d, x%d, %d" % (r.choice(SH_OPS), self.dst(), s1, r.randint(0, 31)))
        elif k < 0.60:
            self.emit("lui x%d, 0x%x" % (self.dst(), r.randint(0, 0xFFFFF)))
        elif k < 0.63:
            self.emit("auipc x%d, 0x%x" % (self.dst(), r.randint(0, 0xFFFFF)))
        elif k < 0.82:
            op, size = r.choice(LOADS)
            self.emit("%s x%d, %d(x%d)" % (op, self.dst(), r.randrange(0, BUF_BYTES, size), BASE))
        else:
            op, size = r.choice(STORES)
            self.emit("%s x%d, %d(x%d)" % (op, self.src(), r.randrange(0, BUF_BYTES, size), BASE))

    def control(self):
        r = self.r
        k = r.random()
        lab = self.label()
        if k < 0.6:
            s1, s2 = self.src(), self.src()
            self.emit("%s x%d, x%d, %s" % (r.choice(BRANCHES), s1, s2, lab))
        elif k < 0.8:
            self.emit("jal x%d, %s" % (self.dst() if r.random() < 0.5 else 0, lab))
        else:
            self.emit("la x%d, %s" % (JT, lab))
            self.emit("jalr x%d, 0(x%d)" % (self.dst() if r.random() < 0.5 else 0, JT))
        for _ in range(r.randint(0, 4)):
            self.simple()
        self.out.append(lab + ":")

    def loop(self):
        r = self.r
        lab = self.label()
        self.emit("li x%d, %d" % (LOOP, r.randint(2, 6)))
        self.out.append(lab + ":")
        for _ in range(r.randint(2, 10)):
            if r.random() < 0.15:
                self.control()
            else:
                self.simple()
        self.emit("addi x%d, x%d, -1" % (LOOP, LOOP))
        self.emit("bnez x%d, %s" % (LOOP, lab))

    def program(self, length):
        r = self.r
        self.out += [".section .text.init", ".global _start", "_start:"]
        self.emit("la x%d, buf" % BASE)
        for reg in POOL:
            self.emit("li x%d, %d" % (reg, r.randint(-2**31, 2**31 - 1)))
        while len(self.out) < length:
            k = r.random()
            if k < 0.80:
                self.simple()
            elif k < 0.93:
                self.control()
            else:
                self.loop()
        self.emit("li a0, 0")
        self.emit("ecall")
        self.out += [".data", ".align 4", "buf:"]
        for _ in range(BUF_BYTES // 4):
            self.emit(".word 0x%08x" % r.getrandbits(32))
        return "\n".join(self.out) + "\n"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("seed", type=int)
    ap.add_argument("out")
    ap.add_argument("--length", type=int, default=600)
    args = ap.parse_args()
    with open(args.out, "w") as f:
        f.write(Gen(args.seed).program(args.length))


if __name__ == "__main__":
    main()
