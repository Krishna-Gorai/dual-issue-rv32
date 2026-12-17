#!/usr/bin/env python3
"""Generate docs/architecture.svg, the block diagram of the dual-issue core.

    python3 docs/gen_architecture.py

Diagram as code: edit the coordinates / text below and re-run.
"""
import os

W, H = 1440, 850
FONT = "Inter, 'Segoe UI', Helvetica, Arial, sans-serif"
MONO = "'JetBrains Mono', Menlo, Consolas, monospace"

INK = "#0f172a"
SUB = "#475569"
LINE = "#334155"
BLUE, BLUE_BG, BLUE_EDGE = "#2563eb", "#eff6ff", "#bfdbfe"
GREEN, GREEN_BG, GREEN_EDGE = "#16a34a", "#f0fdf4", "#bbf7d0"
PURPLE = "#9333ea"
ORANGE = "#ea580c"
GRAY = "#64748b"
BAR = "#cbd5e1"

out = []


def esc(s):
    return s.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")


def rect(x, y, w, h, fill="#ffffff", stroke=LINE, rx=8, dash=None, sw=1.5):
    d = ' stroke-dasharray="%s"' % dash if dash else ""
    out.append('<rect x="%g" y="%g" width="%g" height="%g" rx="%g" fill="%s" stroke="%s" stroke-width="%g"%s/>'
               % (x, y, w, h, rx, fill, stroke, sw, d))


def text(x, y, s, size=12, weight="normal", fill=INK, anchor="start", family=FONT, rotate=None, italic=False):
    t = ' transform="rotate(%g %g %g)"' % (rotate, x, y) if rotate is not None else ""
    st = ' font-style="italic"' if italic else ""
    out.append('<text x="%g" y="%g" font-family="%s" font-size="%g" font-weight="%s" fill="%s" text-anchor="%s"%s%s>%s</text>'
               % (x, y, family, size, weight, fill, anchor, st, t, esc(s)))


def label(x, y, s, size=10, weight="bold", fill=INK, anchor="start"):
    out.append('<text x="%g" y="%g" font-family="%s" font-size="%g" font-weight="%s" fill="%s" text-anchor="%s" '
               'stroke="#ffffff" stroke-width="4" stroke-linejoin="round" paint-order="stroke">%s</text>'
               % (x, y, FONT, size, weight, fill, anchor, esc(s)))


def wire(pts, color=LINE, arrow=True, dash=None, sw=1.8):
    d = "M " + " L ".join("%g %g" % p for p in pts)
    m = ' marker-end="url(#a-%s)"' % color.lstrip("#") if arrow else ""
    da = ' stroke-dasharray="%s"' % dash if dash else ""
    out.append('<path d="%s" fill="none" stroke="%s" stroke-width="%g" stroke-linejoin="round"%s%s/>'
               % (d, color, sw, da, m))


def poly(pts, fill="#ffffff", stroke=LINE, sw=1.5):
    out.append('<polygon points="%s" fill="%s" stroke="%s" stroke-width="%g" stroke-linejoin="round"/>'
               % (" ".join("%g,%g" % p for p in pts), fill, stroke, sw))


def dot(x, y, color):
    out.append('<circle cx="%g" cy="%g" r="3.6" fill="%s"/>' % (x, y, color))


def block(x, y, w, h, title, lines=(), fill="#ffffff", stroke=LINE, title_fill=INK, dash=None, size=13):
    rect(x, y, w, h, fill, stroke, dash=dash)
    n = len(lines)
    total = 17 + 15 * n
    ty = y + (h - total) / 2 + 13
    text(x + w / 2, ty, title, size, "bold", title_fill, "middle")
    for i, ln in enumerate(lines):
        text(x + w / 2, ty + 17 + 15 * i, ln, 10.5, fill=SUB, anchor="middle")


# ------------------------------------------------------------------ canvas
markers = "".join(
    '<marker id="a-%s" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="7" markerHeight="7" '
    'orient="auto-start-reverse"><path d="M 0 0 L 10 5 L 0 10 z" fill="%s"/></marker>' % (c.lstrip("#"), c)
    for c in (LINE, BLUE, GREEN, PURPLE, ORANGE, GRAY))
out.append('<svg xmlns="http://www.w3.org/2000/svg" width="%d" height="%d" viewBox="0 0 %d %d">' % (W, H, W, H))
out.append("<defs>%s</defs>" % markers)
rect(0, 0, W, H, "#ffffff", "#ffffff", rx=0)

text(40, 38, "Dual-issue RV32I core with asymmetric pipes", 22, "bold")
text(40, 60, "In-order superscalar  ·  2 instructions fetched per cycle  ·  5 stages  ·  "
     "pipe A: ALU + branch + load/store  ·  pipe B: ALU only", 13, fill=SUB)

# stage header tabs
COLS = [("IF", "Fetch", 50, 230), ("ID", "Decode · Issue", 282, 622), ("EX", "Execute", 674, 904),
        ("MEM", "Memory", 956, 1136), ("WB", "Write-back", 1188, 1390)]
for short, long_, x0, x1 in COLS:
    rect(x0, 78, x1 - x0, 26, "#f1f5f9", "#e2e8f0", rx=13, sw=1)
    cx = (x0 + x1) / 2
    out.append('<text x="%g" y="96" font-family="%s" font-size="12.5" text-anchor="middle" fill="%s">'
               '<tspan font-weight="bold">%s</tspan><tspan fill="%s">  %s</tspan></text>'
               % (cx, FONT, INK, short, SUB, esc(long_)))

# memories (outside the core)
block(50, 118, 180, 50, "Instruction memory", ["2 read ports"], "#f8fafc", GRAY, dash="6 4")
block(956, 118, 180, 50, "Data memory", ["1 read/write port"], "#f8fafc", GRAY, dash="6 4")

# core boundary
rect(30, 186, 1380, 584, "none", "#94a3b8", rx=14, dash="2 0", sw=1.2)
text(1392, 206, "core  (rtl/core.sv)", 11, "bold", GRAY, "end")

# lanes
rect(626, 222, 778, 198, BLUE_BG, BLUE_EDGE, rx=10, sw=1)
rect(626, 520, 778, 160, GREEN_BG, GREEN_EDGE, rx=10, sw=1)
text(1289, 380, "PIPE A", 14, "bold", BLUE, "middle")
text(1289, 398, "ALU + branch + load/store", 11, "bold", BLUE, "middle")
text(1289, 548, "PIPE B", 14, "bold", GREEN, "middle")
text(1289, 565, "ALU only", 11, "bold", GREEN, "middle")

# pipeline registers
for x, name in ((632, "ID/EX"), (922, "EX/MEM"), (1154, "MEM/WB")):
    rect(x, 222, 16, 458, BAR, "#94a3b8", rx=3, sw=1)
    text(x + 8, 697, name, 10.5, "bold", GRAY, "middle")

# ------------------------------------------------------------------ IF
rect(95, 252, 90, 45, "#ffffff", LINE)
text(140, 272, "PC", 13, "bold", INK, "middle")
text(140, 288, "fpc", 10.5, fill=SUB, anchor="middle", family=MONO)
poly([(80, 410), (200, 410), (185, 350), (95, 350)])
text(140, 377, "next-PC", 12, "bold", INK, "middle")
text(140, 394, "+8 · +4 · hold · target", 9.5, fill=SUB, anchor="middle")
wire([(140, 350), (140, 299)])                                   # mux -> PC
wire([(140, 252), (140, 170)])                                   # PC -> imem
text(147, 228, "pc, pc+4", 10, fill=SUB, family=MONO)

# imem -> fetch buffer
wire([(230, 143), (330, 143), (330, 250)])
text(238, 137, "2 instructions", 10, fill=SUB)

# ------------------------------------------------------------------ ID
rect(292, 252, 100, 140, "#ffffff", LINE)
text(342, 270, "Fetch buffer", 12, "bold", INK, "middle")
text(342, 284, "(IF/ID)", 10, fill=SUB, anchor="middle")
rect(302, 294, 80, 40, "#f8fafc", "#94a3b8", rx=5, sw=1)
text(342, 311, "slot 0", 11.5, "bold", INK, "middle")
text(342, 325, "older", 10, fill=SUB, anchor="middle")
rect(302, 346, 80, 40, "#f8fafc", "#94a3b8", rx=5, sw=1)
text(342, 363, "slot 1", 11.5, "bold", INK, "middle")
text(342, 377, "younger", 10, fill=SUB, anchor="middle")
wire([(302, 368), (288, 368), (288, 316), (300, 316)], GRAY, sw=1.4)   # slide
text(284, 346, "slide", 9, fill=GRAY, anchor="middle", rotate=-90)

block(408, 252, 132, 45, "Decode × 2")
wire([(392, 274), (406, 274)])
rect(408, 312, 132, 112, "#ffffff", LINE)
text(474, 331, "Issue & hazards", 12.5, "bold", INK, "middle")
for i, s in enumerate(["RAW / WAW in pair", "only one pipe A", "load-use", "swap steering"]):
    text(420, 350 + 16 * i, "•  " + s, 10.5, fill=SUB)
wire([(474, 297), (474, 310)])

block(408, 482, 132, 130, "Register file", ["32 × 32-bit", "4 read · 2 write", "write-through"])
wire([(408, 290), (399, 290), (399, 532), (406, 532)])
text(396, 500, "rs × 4", 9.5, fill=SUB, rotate=-90, anchor="middle")

# bundle to the steering muxes
wire([(342, 392), (342, 458), (556, 458)], arrow=False)
dot(556, 458, LINE)
wire([(556, 292), (556, 632)], arrow=False)
wire([(540, 547), (556, 547)], arrow=False)
dot(556, 547, LINE)
for y in (292, 332, 592, 632):
    wire([(556, y), (567, y)])
text(472, 453, "inst + pc  (slot 0, slot 1)", 9.5, fill=SUB, anchor="middle")
text(565, 470, "operands", 9.5, fill=SUB, rotate=-90, anchor="middle")

poly([(568, 267), (612, 282), (612, 342), (568, 357)], "#ffffff", BLUE)
text(592, 317, "A", 14, "bold", BLUE, "middle")
poly([(568, 567), (612, 582), (612, 642), (568, 657)], "#ffffff", GREEN)
text(592, 617, "B", 14, "bold", GREEN, "middle")
for y, lab in ((292, "s0"), (332, "s1"), (592, "s0"), (632, "s1")):
    text(572, y + 3.5, lab, 8.5, fill=SUB, family=MONO)

# load-use: the load in EX (pipe A, from the ID/EX register) feeds the issue logic
wire([(632, 432), (548, 432), (548, 378), (542, 378)], ORANGE, dash="5 4", sw=1.6)
text(594, 446, "ld in EX", 9, "bold", ORANGE)

# swap select
wire([(540, 404), (590, 404), (590, 352)], ORANGE, dash="5 4", sw=1.6)
wire([(590, 404), (590, 572)], ORANGE, dash="5 4", sw=1.6)
text(597, 420, "swap", 10.5, "bold", ORANGE)

# issue count -> next-PC
wire([(474, 424), (474, 440), (140, 440), (140, 413)], ORANGE, dash="5 4", sw=1.6)
text(150, 434, "stall→hold · 1→+4 · 2 or empty→+8", 9.5, fill=ORANGE)

# ID/EX
wire([(612, 312), (630, 312)], BLUE)
wire([(612, 612), (630, 612)], GREEN)

# ------------------------------------------------------------------ EX
poly([(684, 262), (716, 274), (716, 398), (684, 410)], "#ffffff", PURPLE)
text(704, 336, "fwd", 11, "bold", PURPLE, "middle", rotate=-90)
poly([(684, 557), (716, 567), (716, 637), (684, 647)], "#ffffff", PURPLE)
text(704, 602, "fwd", 11, "bold", PURPLE, "middle", rotate=-90)
wire([(648, 312), (682, 312)], BLUE)
wire([(648, 612), (682, 612)], GREEN)

block(740, 262, 100, 54, "ALU", ["pipe A"], stroke=BLUE)
block(740, 336, 156, 68, "Branch unit", ["compare · target", "link = pc + 4"], stroke=BLUE)
wire([(716, 289), (738, 289)], BLUE)
wire([(716, 370), (738, 370)], BLUE)
wire([(840, 289), (920, 289)], BLUE)
wire([(896, 392), (920, 392)], BLUE)                             # link (JAL/JALR rd)

wire([(716, 326), (920, 326)], BLUE, sw=1.5)                     # store data
text(847, 322, "store data", 9, fill=BLUE)

block(740, 575, 100, 54, "ALU", ["pipe B"], stroke=GREEN)
wire([(716, 602), (738, 602)], GREEN)
wire([(840, 602), (920, 602)], GREEN)

# redirect / flush
wire([(896, 356), (908, 356), (908, 206), (60, 206), (60, 385), (85, 385)], ORANGE, dash="5 4", sw=1.6)
wire([(380, 206), (380, 250)], ORANGE, dash="5 4", sw=1.6)
text(386, 238, "flush", 10, "bold", ORANGE)
text(420, 224, "redirect: taken branch / jump target", 10, "bold", ORANGE)
text(420, 238, "(static predict-not-taken)", 9.5, fill=ORANGE)

# kill younger pipe-B partner
wire([(888, 404), (888, 560), (920, 560)], ORANGE, dash="5 4", sw=1.6)
text(882, 508, "kill B if younger", 10, "bold", ORANGE, "end")

# ------------------------------------------------------------------ MEM
block(966, 262, 160, 80, "Load / store unit", ["byte enables", "sign / zero extend"], stroke=BLUE)
wire([(938, 289), (964, 289)], BLUE)
wire([(1020, 262), (1020, 170)], BLUE)
text(1013, 228, "addr, wdata", 10, fill=SUB, anchor="end", family=MONO)
wire([(1080, 170), (1080, 260)], BLUE)
text(1087, 228, "rdata", 10, fill=SUB, family=MONO)
wire([(1126, 302), (1152, 302)], BLUE)

block(966, 575, 160, 54, "pass-through", ["no memory port"], "#ffffff", GREEN, SUB, dash="5 4", size=12)
wire([(938, 602), (964, 602)], GREEN)
wire([(1126, 602), (1152, 602)], GREEN)

# ------------------------------------------------------------------ WB
block(1198, 262, 182, 80, "Write-back", ["regfile write port 0", "ECALL / EBREAK → halt"], stroke=BLUE)
wire([(1170, 302), (1196, 302)], BLUE)
block(1198, 575, 182, 54, "Write-back", ["regfile write port 1"], stroke=GREEN)
wire([(1170, 602), (1196, 602)], GREEN)

wire([(1380, 302), (1396, 302), (1396, 748), (495, 748), (495, 614)], BLUE)
wire([(1289, 629), (1289, 728), (455, 728), (455, 614)], GREEN)
text(1010, 743, "write port 0  (pipe A)", 10, "bold", BLUE, "middle")
text(1010, 723, "write port 1  (pipe B)", 10, "bold", GREEN, "middle")

# ------------------------------------------------------------------ forwarding network
wire([(946, 289), (946, 470)], PURPLE, arrow=False, sw=1.6)
wire([(946, 602), (946, 470)], PURPLE, arrow=False, sw=1.6)
wire([(1178, 302), (1178, 470)], PURPLE, arrow=False, sw=1.6)
wire([(1178, 602), (1178, 470)], PURPLE, arrow=False, sw=1.6)
wire([(1178, 470), (700, 470)], PURPLE, arrow=False, sw=2.2)
wire([(700, 470), (700, 412)], PURPLE, sw=2)
wire([(700, 470), (700, 555)], PURPLE, sw=2)
for x, y in ((946, 289), (946, 602), (1178, 302), (1178, 602), (946, 470), (1178, 470), (700, 470)):
    dot(x, y, PURPLE)
text(800, 462, "forwarding:  MEM, WB  →  EX", 10.5, "bold", PURPLE, "middle")
text(1062, 462, "from both pipes", 10, fill=PURPLE, anchor="middle")

# ------------------------------------------------------------------ legend
LY = 806
items = [("line", BLUE, "Pipe A"), ("line", GREEN, "Pipe B"), ("line", PURPLE, "Forwarding"),
         ("dash", ORANGE, "Control: redirect, flush, kill, swap, load-use, next-PC select"),
         ("bar", BAR, "Pipeline register"), ("box", GRAY, "Outside the core")]
x = 40
for kind, c, label in items:
    if kind == "line":
        wire([(x, LY), (x + 28, LY)], c, arrow=False, sw=2.4)
    elif kind == "dash":
        wire([(x, LY), (x + 28, LY)], c, arrow=False, dash="5 4", sw=2)
    elif kind == "bar":
        rect(x + 8, LY - 10, 12, 20, BAR, "#94a3b8", rx=2, sw=1)
    else:
        rect(x + 2, LY - 9, 24, 18, "#f8fafc", c, rx=4, dash="4 3", sw=1.2)
    text(x + 36, LY + 4, label, 11.5, fill=INK)
    x += 36 + len(label) * 5.6 + 30

out.append("</svg>")

path = os.path.join(os.path.dirname(os.path.abspath(__file__)), "architecture.svg")
with open(path, "w") as f:
    f.write("\n".join(out) + "\n")
print("wrote", path)
