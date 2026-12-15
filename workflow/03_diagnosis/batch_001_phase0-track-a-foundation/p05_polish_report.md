## Phase 0.5 — All five fixes implemented

**Mandatory pytest suite passed.**

| Verification | Result |
|---|---:|
| Tests passed | **519** |
| Tests failed | **0** |
| Subtests passed | 37 |
| Deselected by requested filter | 11 |
| Live v29 smoke completed | **80/80** |
| Gate 1 PASS | **10/10** |
| Technical invalids | **0** |
| `git diff --check` | PASS |

## Audit closure

| Item | Result |
|---|---|
| Bloodrage queue bypass | Fixed. All 120 macro-owned M_E activations matched distinct eligible expert occurrences. |
| R1-A transitions | Fixed. One continuous native session with `N_boss` gear `[23206, 23041]` across all five waves. |
| R1-B rage accounting | Fixed. All 31,229 observed policy states across the smoke panel matched native rage exactly. |
| Gate 1 receipts | Per-lane permissions, macro owners, armor ownership, gear and execution mode persisted and verified. |
| P0-01 | Both live v29 reachability counterexamples rejected. |
| P0-09 | Zero-time Mighty Rage/GNPP collision rejected in both replay modes. |
| HPC transport | MOTD-safe JSON extraction and SSH stdin uploads implemented with retry coverage. |
| L7/L8 probes | Default changed to `H1,H3`. All five probes remain selectable through `--probes`. |

All 20 observed Death Wish and Crest effects that should survive wave transitions retained their expected duration.

### Bloodrage regression — seed 2026121501

| Scenario | Expert occurrence | L3 actual | L4 actual |
|---|---:|---:|---:|
| S4 | 5,111 ms | 5,250 ms | 5,250 ms |
| S6 | 73,109 ms | 74,250 ms | 73,250 ms |

Exactly one activation per lane in each scenario. The unauthorized early S6 activation is gone.

## Updated two-seed live v29 smoke DPS

Mean DPS across seeds `2026121501` and `2026121502`.

| Scenario | L1 | L2 | L3 | L4 | L5 | L6 | L7 | L8 |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| S4 | 2902.05 | 2714.05 | 2955.77 | 3140.69 | 2874.17 | 2532.81 | **3248.88** | 2961.91 |
| S5 | 1199.27 | 1135.85 | 1214.22 | 1143.07 | **1261.21** | 1185.53 | **1261.21** | 1185.53 |
| S6 | 1473.73 | **1516.26** | 1245.00 | 1369.93 | 1397.80 | 1365.65 | 1253.55 | 1407.81 |
| R1-B | **1130.83** | 979.29 | 1060.81 | 994.20 | 1057.61 | 1027.39 | 1016.41 | 1118.33 |
| R1-A | 1096.31 | 1054.12 | 1120.93 | 1126.78 | 1064.56 | 1053.88 | **1159.75** | 1093.13 |
| **Overall** | **1560.44** | **1479.92** | **1519.35** | **1554.93** | **1531.07** | **1433.05** | **1587.96** | **1553.34** |

The probe lanes achieved overall improvements of **+3.72% for L7 versus L5** and **+8.39% for L8 versus L6**. Two seeds remain insufficient for establishing a statistical ranking.

## Saved artifacts

- [Markdown report](./o2o-dps/results/track-a-phase1/smoke/phase1_8lane_report.md)
- [JSON summary](./o2o-dps/results/track-a-phase1/smoke/phase1_8lane_summary.json)
- [All ten verified shards](./o2o-dps/results/track-a-phase1/smoke/)

An independent worker CLI rerun reproduced every shard exactly, excluding wall time.

**HPC status:** Local MOTD simulation and dry runs passed, covering one canary and 320 production shards. A real HPC canary remains unverified. No remote jobs were submitted.

All edits stayed inside `o2o-dps/`. Branch remains `brainofcat/v2-phase0` at `7202865`. No commit or push performed.