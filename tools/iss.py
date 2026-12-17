#!/usr/bin/env python3
"""Reference RV32I instruction-set simulator (the golden model).

Runs a program image and writes the same retire trace and store log as the
RTL testbench, so the two can be compared line by line.

    iss.py prog.hex [--trace FILE] [--stores FILE] [--max N]
"""
import argparse
import sys

M = 0xFFFFFFFF
MEM_BYTES = 256 * 1024
UART = 0x10000000


def sext(v, bits):
    v &= (1 << bits) - 1
    return v - (1 << bits) if v >> (bits - 1) else v


def s32(v):
    return v - (1 << 32) if v & 0x80000000 else v


def load_hex(path):
    mem = bytearray(MEM_BYTES)
    addr = 0
    with open(path) as f:
        for line in f:
            line = line.strip()
            if not line:
                continue
            mem[addr:addr + 4] = int(line, 16).to_bytes(4, "little")
            addr += 4
    return mem


def run(mem, trace=None, stores=None, max_instr=50_000_000, uart=sys.stdout):
    x = [0] * 32
    pc = 0
    n = 0
    status = "TIMEOUT"
    tw = trace.write if trace else None
    sw = stores.write if stores else None

    def rd32(a):
        if a + 4 <= MEM_BYTES:
            return int.from_bytes(mem[a & ~3:(a & ~3) + 4], "little")
        return 0

    while n < max_instr:
        inst = rd32(pc)
        op = inst & 0x7F
        rd = (inst >> 7) & 31
        f3 = (inst >> 12) & 7
        rs1 = (inst >> 15) & 31
        rs2 = (inst >> 20) & 31
        f7 = inst >> 25
        a = x[rs1]
        b = x[rs2]
        imm_i = sext(inst >> 20, 12)
        npc = (pc + 4) & M
        wval = None
        illegal = False
        halt = False

        if op == 0x37:                                   # LUI
            wval = inst & 0xFFFFF000
        elif op == 0x17:                                 # AUIPC
            wval = (pc + (inst & 0xFFFFF000)) & M
        elif op == 0x6F:                                 # JAL
            imm = sext(((inst >> 31) << 20) | (((inst >> 12) & 0xFF) << 12) |
                       (((inst >> 20) & 1) << 11) | (((inst >> 21) & 0x3FF) << 1), 21)
            wval = (pc + 4) & M
            npc = (pc + imm) & M
        elif op == 0x67:                                 # JALR
            if f3 != 0:
                illegal = True
            else:
                wval = (pc + 4) & M
                npc = (a + imm_i) & M & ~1
        elif op == 0x63:                                 # BRANCH
            imm = sext(((inst >> 31) << 12) | (((inst >> 7) & 1) << 11) |
                       (((inst >> 25) & 0x3F) << 5) | (((inst >> 8) & 0xF) << 1), 13)
            if f3 == 0:   t = a == b
            elif f3 == 1: t = a != b
            elif f3 == 4: t = s32(a) < s32(b)
            elif f3 == 5: t = s32(a) >= s32(b)
            elif f3 == 6: t = a < b
            elif f3 == 7: t = a >= b
            else:
                illegal = True
                t = False
            if t:
                npc = (pc + imm) & M
        elif op == 0x03:                                 # LOAD
            addr = (a + imm_i) & M
            w = rd32(addr) if addr < MEM_BYTES else 0
            sh = (addr & 3) * 8
            v = w >> sh
            if f3 == 0:   wval = sext(v, 8) & M
            elif f3 == 1: wval = sext(v, 16) & M
            elif f3 == 2: wval = v & M
            elif f3 == 4: wval = v & 0xFF
            elif f3 == 5: wval = v & 0xFFFF
            else: illegal = True
        elif op == 0x23:                                 # STORE
            imm = sext(((inst >> 25) << 5) | ((inst >> 7) & 31), 12)
            addr = (a + imm) & M
            off = addr & 3
            if f3 == 0:   be, data = 1 << off, (b & 0xFF) << (8 * off)
            elif f3 == 1: be, data = 3 << off, (b & 0xFFFF) << (8 * off)
            elif f3 == 2: be, data = 0xF, b
            else:
                illegal = True
            if not illegal:
                be &= 0xF
                data &= M
                if sw:
                    sw("%08x %x %08x\n" % (addr, be, data))
                if addr == UART:
                    uart.write(chr(b & 0xFF))
                elif addr < MEM_BYTES:
                    base = addr & ~3
                    for i in range(4):
                        if be >> i & 1:
                            mem[base + i] = (data >> (8 * i)) & 0xFF
        elif op == 0x13:                                 # OP-IMM
            sh = imm_i & 31
            if f3 == 0:   wval = (a + imm_i) & M
            elif f3 == 2: wval = int(s32(a) < imm_i)
            elif f3 == 3: wval = int(a < (imm_i & M))
            elif f3 == 4: wval = (a ^ imm_i) & M
            elif f3 == 6: wval = (a | imm_i) & M
            elif f3 == 7: wval = (a & imm_i) & M
            elif f3 == 1:
                if f7 != 0: illegal = True
                else: wval = (a << sh) & M
            else:  # f3 == 5
                if f7 == 0:      wval = a >> sh
                elif f7 == 0x20: wval = (s32(a) >> sh) & M
                else: illegal = True
        elif op == 0x33:                                 # OP
            sh = b & 31
            if f7 == 0:
                if f3 == 0:   wval = (a + b) & M
                elif f3 == 1: wval = (a << sh) & M
                elif f3 == 2: wval = int(s32(a) < s32(b))
                elif f3 == 3: wval = int(a < b)
                elif f3 == 4: wval = a ^ b
                elif f3 == 5: wval = a >> sh
                elif f3 == 6: wval = a | b
                else:         wval = a & b
            elif f7 == 0x20 and f3 == 0: wval = (a - b) & M
            elif f7 == 0x20 and f3 == 5: wval = (s32(a) >> sh) & M
            else: illegal = True
        elif op == 0x0F:                                 # FENCE: nop
            pass
        elif op == 0x73:                                 # SYSTEM: halt
            halt = True
        else:
            illegal = True

        n += 1
        if illegal or halt:
            if tw:
                tw("%08x %08x\n" % (pc, inst))
            status = "ILLEGAL" if illegal else "HALT"
            break
        if wval is not None and rd != 0:
            x[rd] = wval
            if tw:
                tw("%08x %08x x%d=%08x\n" % (pc, inst, rd, wval))
        elif tw:
            tw("%08x %08x\n" % (pc, inst))
        pc = npc

    return status, s32(x[10]), n


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("hex")
    ap.add_argument("--trace")
    ap.add_argument("--stores")
    ap.add_argument("--max", type=int, default=50_000_000)
    args = ap.parse_args()
    mem = load_hex(args.hex)
    tf = open(args.trace, "w") if args.trace else None
    sf = open(args.stores, "w") if args.stores else None
    status, a0, n = run(mem, tf, sf, args.max)
    for f in (tf, sf):
        if f:
            f.close()
    print("\n%s EXIT %d INSTRET %d" % (status, a0, n))
    sys.exit(0 if status == "HALT" else 1)


if __name__ == "__main__":
    main()
