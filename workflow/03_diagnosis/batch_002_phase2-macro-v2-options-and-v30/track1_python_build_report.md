## Phase 2 Track 1 — Implemented and committed

**Branch** `brainofcat/v2-phase2`  
**Commit** `a2dfdec96a23ba149b5350e232e2afacdada1e05`

Implemented M_O v2, all five closed-loop options, counterfactual teacher and sparse distillation, factorial experiments, R1-C, calibrated diagnostics, statistical reduction, and HPC orchestration.

### Verification

| Check | Result |
|---|---:|
| Phase 2 tests | **27 passed** |
| Existing documented Linux regression suite | **519 passed** |
| Subtests | 37 passed |
| Windows-specific tests deselected | 11 |
| S6 legacy L1–L8 action-trace parity | **8/8 PASS** |
| Decoupled background invariance | **PASS** |
| v30 compatibility and calibration smoke | **PASS** |
| `git diff --check` | **PASS** |

The broader repository test run encountered a sandbox restriction launching a legacy Windows executable. That individual regression passed outside the sandbox. I stopped the broader run and completed the documented 519-test Linux alternative.

### Live v29 preview

Seed `3046120001`, 250 ms policy presses, 50 ms environment ticks. All reported shards passed Gate 1.

**Diagnostic 2×2 — DPS**

| Scenario / expert | 00 | 01 | 10 | 11 |
|---|---:|---:|---:|---:|
| S5 Cat | 1000.37 | 1096.40 | 1093.71 | **1217.72** |
| S5 Contra | 1039.73 | 999.13 | 1118.00 | **1120.50** |
| S6 Cat | **1623.02** | 1352.13 | 1383.23 | 1383.23 |
| S6 Contra | 1558.26 | 1428.84 | 1584.10 | **1600.40** |

S5 flags are stance-first and rage-after-stance. S6 flags are forced SS preparation and delay bypass.

**Phase 2 matrix — DPS**

| Lane | S4 | R1-C |
|---|---:|---:|
| L1 Native Cat | 3013.10 | 1344.40 |
| L2 Native Contra | 2845.33 | 1488.45 |
| L3 M_E Cat | 2890.48 | 1332.19 |
| L4 M_E Contra | 2841.83 | 1304.11 |
| L8 M1 Probe Contra | 3077.64 | 1467.60 |
| M_O v2 Cat | 3013.10 | 1344.40 |
| M_O v2 Contra | 2845.33 | 1488.45 |
| M_O v2 Hysteresis | 2845.33 | 1399.98 |
| Full Contra | 2932.51 | 1444.30 |
| Full Cat | **3694.86** | **1489.55** |
| Full Hysteresis | 2932.51 | 1384.44 |

These are single-seed smoke results. Without a fitted artifact, M_O v2 delegates and the full lanes exercise the heuristic options. The two-seed exploratory fits retained delegation under the confidence criterion.

**R1-C native carry-over** was verified with Contra. S4 cleared at 22,437 ms, S6 unlocked at 30,506 ms, and the route cleared at 111,850 ms. The first post-unlock observation retained 48.13 rage and 2,950 ms of Sweeping cooldown.

### S6 calibration

**Raw Chronicle logs found locally.** The committed fixture covers 25 targets and 3,932,978 non-focal damage using 500 ms bins.

All 44 armor observations were applied, producing 41 distinct timestamped armor writes after simultaneous changes were combined. R1-C uses native armor on v29 and supports unlock-relative empirical armor on v30.

### Changed files

All 14 committed files are within the whitelist.

- **New Python modules:** `track_a_macro_v2.py`, `track_a_option_teacher_v2.py`, `track_a_phase2_control_v1.py`, `track_a_phase2_environment_v1.py`, `track_a_phase2_runner_v1.py`
- **Additive compatibility edits:** `track_a_native_capabilities_v1.py`, `track_a_historical_build_v1.py`, `sim_bridge_dynamic_v2.py`, `sim_bridge_dynamic_v4.py`, `sim_bridge_dynamic_v6.py`
- **HPC scripts:** `development_track_a_phase2_worker_v1.py`, `development_track_a_phase2_remote_v1.py`
- **Tests:** `tests/test_track_a_phase2_v1.py`
- **Fixture:** `configs/track_a/s6_per_target_background_v2.json`

HPC delta staging, canary execution, resume, and reduction passed a local rehearsal. No cluster jobs were submitted.

The frozen Phase 1 files, original scenario fixture, Go tree, binaries, and simulator patches remain untouched by Track 1.