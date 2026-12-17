# Benchmark results

All configurations run the same binaries; every run self-checks and matches the ISS trace (`run.py test`).

## IPC

| benchmark | instructions | scalar IPC | dual IPC | dual+swap IPC | speedup dual | speedup dual+swap |
|---|---:|---:|---:|---:|---:|---:|
| vvadd | 16452 | 0.727 | 0.864 | 0.889 | 1.19x | 1.22x |
| sort | 43236 | 0.675 | 0.762 | 0.863 | 1.13x | 1.28x |
| crc32 | 68669 | 0.783 | 1.011 | 1.130 | 1.29x | 1.44x |
| fib | 53646 | 0.789 | 1.020 | 1.131 | 1.29x | 1.43x |
| matmul | 186284 | 0.733 | 0.952 | 0.971 | 1.30x | 1.32x |
| hanoi | 25831 | 0.818 | 1.132 | 1.145 | 1.38x | 1.40x |
| strsearch | 10156 | 0.730 | 0.837 | 0.838 | 1.15x | 1.15x |
| **geomean** | | **0.749** | **0.932** | **0.987** | **1.24x** | **1.32x** |

## Where the cycles go: `dual` (% of cycles)

Every cycle is exactly one of: dual issue, single issue (with the reason the second slot was not used), or no issue.

| benchmark | dual | single | 1: RAW in pair | 1: both need A | 1: needs swap | 1: load-use | 1: WAW in pair | 0: load-use | 0: branch | 0: refill |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| vvadd | 29.7 | 35.2 | 5.4 | 24.3 | 2.7 | 2.7 | 0.0 | 2.7 | 16.2 | 16.2 |
| sort | 24.9 | 38.1 | 14.0 | 12.3 | 11.8 | 0.0 | 0.0 | 11.7 | 12.6 | 12.6 |
| crc32 | 44.1 | 26.4 | 13.6 | 0.8 | 12.1 | 0.0 | 0.0 | 1.5 | 14.0 | 14.0 |
| fib | 40.9 | 31.9 | 4.9 | 17.1 | 9.8 | 0.0 | 0.0 | 0.0 | 13.6 | 13.6 |
| matmul | 32.9 | 32.5 | 14.2 | 16.4 | 2.0 | 0.0 | 0.0 | 0.0 | 17.3 | 17.3 |
| hanoi | 46.3 | 28.5 | 2.3 | 20.6 | 3.4 | 2.2 | 0.0 | 0.1 | 12.6 | 12.6 |
| strsearch | 30.2 | 23.4 | 0.1 | 22.9 | 0.1 | 0.2 | 0.0 | 15.5 | 15.4 | 15.4 |

## Where the cycles go: `dual_swap` (% of cycles)

Every cycle is exactly one of: dual issue, single issue (with the reason the second slot was not used), or no issue.

| benchmark | dual | single | 1: RAW in pair | 1: both need A | 1: needs swap | 1: load-use | 1: WAW in pair | 0: load-use | 0: branch | 0: refill |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| vvadd | 30.6 | 33.3 | 5.6 | 24.9 | 0.0 | 2.8 | 0.0 | 2.8 | 16.7 | 16.7 |
| sort | 41.6 | 16.5 | 15.9 | 0.7 | 0.0 | 0.0 | 0.0 | 13.3 | 14.3 | 14.3 |
| crc32 | 49.3 | 17.7 | 16.9 | 0.8 | 0.0 | 0.0 | 0.0 | 1.7 | 15.6 | 15.6 |
| fib | 48.8 | 21.0 | 5.5 | 15.6 | 0.0 | 0.0 | 0.0 | 0.0 | 15.1 | 15.1 |
| matmul | 33.7 | 31.1 | 14.4 | 16.6 | 0.0 | 0.0 | 0.0 | 0.0 | 17.6 | 17.6 |
| hanoi | 46.9 | 27.6 | 4.6 | 20.7 | 0.0 | 2.3 | 0.0 | 0.1 | 12.7 | 12.7 |
| strsearch | 30.3 | 23.2 | 0.1 | 22.8 | 0.0 | 0.2 | 0.0 | 15.5 | 15.4 | 15.5 |

Columns `1: ...` are single-issue cycles by reason; `0: ...` are cycles with nothing issued. `0: branch` is the cycle a taken branch resolves; `0: refill` is the cycle after, while the new target is fetched. `needs swap` only exists without swap steering.
