## Phase 0.4 + Phase 1 complete

**All four remaining P0 counterexamples are closed.** The eight-lane evaluator, HPC worker, coordinator, and statistical reducer are implemented.

### Verification

| Check | Result |
|---|---:|
| Mandatory regression suite | **481 passed, 0 failed** |
| Subtests | 37 passed |
| Deselected by requested filter | 11 |
| Additional HPC and bridge tests | 27 passed, 2 skipped |
| Live Linux v29 executions | **80/80 completed** |
| Gate 1 | **10/10 PASS** |
| Technical invalids | **0** |
| `git diff --check` | PASS |

The mandatory suite finished in 214.59 seconds. The additional bridge tests used the Linux equivalent of a hardcoded Windows executable path. Two Windows-specific tests remained skipped.

### P0 closure

| Issue | Status | Regression evidence |
|---|---|---|
| P0-01 | **CLOSED** | Precombat-only Sweeping, single-target encounters, and unreachable primary-target triggers fail parity as required. |
| P0-02 | **CLOSED** | Unauthorized Crest activation at 0 ms on elite targets is rejected in both scoring modes. |
| P0-08 | **CLOSED** | Earthstrike `21180` and `25891` both enforce a 15,000 ms Crest lock across session, replay, and DP. |
| P0-09 | **CLOSED** | The expired hidden potion activation at 120,000 ms is rejected in both scoring modes. |

All three wiring notes are implemented, including the exact **42,269 ms Bloodrage deadline**, single-owner validation, and native acceptance callbacks.

## Live v29 two-seed DPS

Paired seeds `2026121501` and `2026121502`. All H1–H5 probes enabled.

| Scenario | L1 Cat | L2 Contra | L3 ME Cat | L4 ME Contra | L5 MO Cat | L6 MO Contra | L7 Probe Cat | L8 Probe Contra |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| S4 | 2902.1 | 2714.0 | **3160.8** | 3139.3 | 2874.2 | 2532.8 | 2111.9 | 2290.6 |
| S5 | 1199.3 | 1135.9 | 1214.2 | 1143.1 | **1261.2** | 1185.5 | 1213.0 | 1172.2 |
| S6 | 1473.7 | **1516.3** | 1402.1 | 1376.7 | 1397.8 | 1365.7 | 1315.1 | 1335.0 |
| R1-B | 1058.5 | 958.6 | 1059.0 | 1018.7 | 1017.8 | **1101.5** | 980.0 | 948.1 |
| R1-A | 1242.3 | 1289.2 | **1384.3** | 1339.2 | 1294.0 | 1245.4 | 1132.2 | 1186.0 |
| **Equal-weight mean** | **1575.2** | **1522.8** | **1644.1** | **1603.4** | **1569.0** | **1486.2** | **1350.4** | **1386.4** |

L3 leads this smoke panel. The combined probe lanes underperform both native baselines overall. Two seeds are insufficient for promotion decisions.

### Measured shard runtime

Each shard includes all eight lanes.

| Scenario | Seed 1 | Seed 2 | Mean |
|---|---:|---:|---:|
| S4 | 3.21 s | 3.05 s | 3.13 s |
| S5 | 6.13 s | 5.81 s | 5.97 s |
| S6 | 10.38 s | 9.59 s | 9.99 s |
| R1-B | 32.40 s | 28.52 s | 30.46 s |
| R1-A | 16.23 s | 14.09 s | 15.16 s |

**320-shard projection** is approximately 1.15 aggregate worker-hours at local throughput, before scheduler and cluster overhead.

### Important modeling limitations

- R1-B uses one continuous native session with death-gated transitions. v29 lacks a mid-session rage setter, so decay limits policy spending while native damage calculations retain simulator rage. Opening cohorts unlock together and later summons follow the nominal route clock.
- R1-A carries rage, cooldowns, shared locks, and inventory across gear changes. Native swing and proc state reset between loads.
- M_O uses independently seeded, paired synthetic opener measurements. M_E delegates resources missing expert activation streams to the native policy.
- Opening rage is controlled at 35, with 250 ms presses. Reported rage waste measures stance-transition losses.

### Deliverables

- [Live smoke report](./o2o-dps/results/track-a-phase1/smoke/phase1_8lane_report.md)
- [Reduced JSON summary](./o2o-dps/results/track-a-phase1/smoke/phase1_8lane_summary.json)
- [Phase 1 evaluator](./o2o-dps/o2o_dps/track_a_phase1_pilot_v1.py)
- [HPC worker](./o2o-dps/scripts/development_track_a_phase1_worker_v1.py)
- [HPC coordinator](./o2o-dps/scripts/development_track_a_phase1_remote_v1.py)

The coordinator passed isolated staging, resume, canary-gating, and reduction tests. Dry runs generated exactly one canary and 320 production shards. **No remote HPC jobs were submitted.**

All edits remain inside `o2o-dps`. HEAD remains `49d0e0d`, with no commit or push. New source and test files remain untracked for Neon’s review.