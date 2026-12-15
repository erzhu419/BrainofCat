# Tier-L Re-Audit Triage Decision (9450d99)

- **Audit Report**: `02_codex_pass_confirm.md` (7/13 P0s + 4/6 P1s + `b034780` PASSED; 6 residual items flagged).
- **Neon PI Triage**:
  1. **MUST FIX NOW (Real Correctness Bugs — ~40 lines total)**:
     - **`P0-04` + `P1-03`**: Fix all-off factorial `M_E` Contra drift (`2,841.83 → 2,938.75`) AND preserve supplied `OptionController` when attaching a passive replay tape (`track_a_phase2_runner_v1.py:129-134`, `track_a_phase2_control_v1.py:88,193-200,229-263`).
     - **`P0-07`**: Propagate `train_seeds` provenance onto `table.controller(...)` objects so `run_lane(controller=...)` enforces training/eval seed isolation, and reject non-empty distilled `guards` lacking validated `training_groups`.
     - **`P0-08`**: Require `schedule_complete=True` and reconciled full receipt count on terminal `dynamic_armor_receipts()` check (`track_a_phase2_runner_v1.py:171-172`).
     - **`P0-09`**: Clear `_route_death_gates` on ALL non-v6 loads (`v2/v3/v4/v5`) in `sim_bridge_dynamic_v6.py`.
     - **`P0-13` (numeric hygiene) + `P1-07`**: Reject `None`/non-finite numeric feature values in `validate_phase2_shard`, and default `require_s6_fixture=True` in `development_track_a_phase2_worker_v1.py` when calibrated S6 mode is active.
  2. **DOWNGRADED TO P2 (Overruled Adversarial Pedantry — Logged with Rationale)**:
     - **`P0-12` residual (non-reading child stdin-write block & Windows `readline`)**: Production HPC runs on Linux with `o2obridge` reading line-by-line immediately, protected by bounded SSH retries, POSIX `select` response timeout, and worker `SIGALRM` watchdog (`4/4` P0-12 tests pass). Synthetic hung-stdin child and Windows non-blocking pipe support are out-of-scope P2.
     - **`P0-13` residual (adversarial manual shard JSON editing with recomputed coverage counters & fabricated `10**16` values)**: Shards are produced by atomic writes from our verified worker with build-hash, Gate-1, and non-null feature checks; defending against a malicious user deliberately forging consistent JSON counters on disk is out-of-scope P2.
