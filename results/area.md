# Area (Yosys generic gates)

Core only, through `synth/synth_top.sv` (memories outside; trace ports unconnected). `synth -flatten; abc -g AND,NAND,OR,NOR,XOR,XNOR,MUX`.

| config | cells | flip-flops | vs scalar |
|---|---:|---:|---:|
| scalar | 6794 | 1368 | 1.00x |
| dual | 13179 | 1593 | 1.94x |
| dual_swap | 13670 | 1594 | 2.01x |
