VERDICT: NEEDS_FIX

REMAINING_P0_ISSUES: [P0-04, P0-07, P0-08, P0-09, P0-12, P0-13]

**Seven P0 issues are closed. Six retain reproducible bypasses.** Four accepted P1 issues are closed and two remain partially resolved.

## Repository and test verification

| Check | Result |
|---|---|
| Branch / HEAD | `brainofcat/v2-phase2` @ `9450d9949a706cdc2f7d81f87d75dbce07afb68b` |
| `git log -n 4 --stat` | Confirmed `9450d99` → `b034780` → `9d16bf0` → `a2dfdec` |
| Four frozen Phase 1 modules | PASS — zero diff |
| `mvp_scenarios_dec2026_v1.json` | PASS — zero diff |
| Go v30 patch capsule | PASS — zero diff |
| Linux v29/v30 binary hashes | PASS — both match manifest |
| Phase 2 pytest | **91 passed**, including 10 with in-memory temporary storage. One filesystem staging test excluded |
| Additional Track A regressions | **123 passed** |
| WSL and legacy fixture checks | **11 passed** |
| `git diff --check` | PASS |

## P0 verification

Source citations are relative to `o2o-dps/o2o_dps/` unless otherwise indicated.

| Issue | Status | Verification |
|---|---|---|
| P0-01 | PASS | S4/S6 future-spawn perturbations preserved identical opening actions and runtime permissions despite changed structural permissions. |
| P0-02 | PASS | Both original HOLD reproductions blocked premature O3 Sweeping Strikes. |
| P0-03 | PASS | Cat and Contra both cast at 25 rage under v30_B. Zero cost resolves to 30. |
| P0-04 | **OPEN** | Empty guards alone preserve trajectories. A passive tape still discards a supplied `OptionController`, and the all-off factorial arm changes M_E behavior. `track_a_phase2_runner_v1.py:129–134`, `track_a_phase2_control_v1.py:88,193–200,229–263` |
| P0-05 | PASS | Original 3,250 ms Cat trinket and Contra Cleave priorities preserved. Separate preparation fills idle substeps. |
| P0-06 | PASS | Both audited S6 seeds switched safely at 54,000 ms, with no active cast, queue or option. |
| P0-07 | **OPEN** | Controller construction drops training-seed provenance. Explicit held-out seeds remain optional. `track_a_macro_v2.py:417–422`, `track_a_phase2_runner_v1.py:115–128`, `track_a_option_teacher_v2.py:887–906` |
| P0-08 | **OPEN** | All three normal route receipt tests pass. Terminal evaluation accepts incomplete armor evidence. `track_a_phase2_runner_v1.py:171–172`, `sim_bridge_dynamic_v2.py:1427–1432` |
| P0-09 | **OPEN** | Both requested v4/v6 sequences pass. v6→v2/v3/v5 still retains stale route bindings. `sim_bridge_dynamic_v2.py:605`, `sim_bridge_dynamic_v3.py:658`, `sim_bridge_dynamic_v5.py:127`, `sim_bridge_dynamic_v6.py:1010–1016` |
| P0-10 | PASS | All four S4 profiles produce correct activation and cost. All 30 scenario/profile load combinations passed. |
| P0-11 | PASS | Real local `submit --dry-run --v30-profile v30_B` selected the correct v30 SHA-256 for 384 planned shards. Incompatible overrides rejected. |
| P0-12 | **OPEN** | Bounded SSH retries, partial-response timeout and POSIX watchdog pass. Blocking stdin writes remain outside the response deadline. `sim_bridge.py:987–996,1030–1043` |
| P0-13 | **OPEN** | Original corruption cases are rejected. Whole-entry truncation and fabricated advantage values still pass resume and reduction. `track_a_phase2_runner_v1.py:327–328,335–372` |

## Remaining P0 counterexamples

All live reproductions below used seed `3046120001`.

| Issue | Reproduced residual failure |
|---|---|
| P0-04 | S4 v29 fitted M_E with a supplied WAIT controller changed from **775.05 to 2,841.83 DPS** when adding a passive tape. Option entries dropped from 89 to zero. Separately, the all-off factorial M_E arm reproduced the original Contra drift of 2,841.83 → 2,938.75 DPS. |
| P0-07 | `run_lane(macro_table=table)` rejected the training seed. `run_lane(controller=table.controller("S4"))` accepted it. A learned WAIT policy with stripped training groups also executed 89 interventions on its training seed. |
| P0-08 | Replaced the live R1-C empirical terminal batch with a cursor-consistent empty batch containing `schedule_complete=False`. Evaluation accepted **0/64 receipts**, returning `completed=True` and zero technical invalids. |
| P0-09 | After a successful R1-C v6 load, subsequent S4 v2/v3/v5 loads succeeded, but `state()` raised `state lacks route_death_gates`. |
| P0-12 | An R1-B empirical request blocked while writing to a non-reading child. A configured 100 ms timeout was bypassed until an independent 650 ms watchdog terminated it. Windows also retains unbounded `readline()`. |
| P0-13 | Removing the second complete option entry and its receipts, then recomputing coverage, reduced **9 rows to 5** and eliminated O3. Both resume and reduction passed. A fabricated `delta_dps=10**16` also passed. Null numeric features passed validation and subsequently crashed distillation. |

## Accepted P1 verification

| Issue | Status | Verification |
|---|---|---|
| P1-01 | PASS | Physical target separation, primary retargeting, O4 returns, O5 TTK and teacher target filtering verified. |
| P1-02 | PASS | Default 15-entry R1-C selection covered O1–O5, both waves, six temporal bins and seven base-action values. |
| P1-03 | **PARTIAL** | Direct policy artifacts distinguish reference replay from expert delegation correctly. A preconstructed option controller is discarded when attaching a tape, invalidating the intended reference. `track_a_phase2_runner_v1.py:129–134` |
| P1-04 | PASS | All 30 calibrated/legacy scenario-profile round-trips passed. Typed armor, immunity and both armor clock domains verified. |
| P1-06 | PASS | Live S5 recognized 1,255 effective armor at 5,000 ms with zero native Sunder stacks. |
| P1-07 | **PARTIAL** | Wait and native submission telemetry are separated. Missing S6 fixtures still silently select `raid_trajectory` under default v30_B unless strict mode is explicitly enabled. `track_a_phase2_environment_v1.py:153–161,181–182`, `scripts/development_track_a_phase2_worker_v1.py:48` |

## Commit `b034780`

**PASS — clean and non-intrusive within the audited scope.**

The WSL resolver preserves recorded drive-path suffixes and exact trace linkage. Incorrect bundle links were independently rejected. The Cat test's `target_max_health=200` matches the existing request fixture. No Phase 2 arbitration, simulator physics or frozen baseline files were changed by this commit.

## Release disposition

**HOLD formal confirmation and production-scale HPC submission.** The dedicated regressions pass, but the six remaining P0 counterexamples prevent genuine closure.

The audit was entirely read-only. No files were modified, no HPC jobs were submitted, and the pre-existing untracked `.track-a-stage-f943mcuo/` directory remains untouched.