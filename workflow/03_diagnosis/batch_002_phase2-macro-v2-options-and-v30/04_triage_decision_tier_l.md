# Tier-L Audit Triage Decision (Batch 002 — Phase 2 Python + Go v30)

- **Audited Commits**: `a2dfdec` + `9d16bf0` on `brainofcat/v2-phase2` (`o2o-dps`) + Go `o2obridge` v30 (`047b0093...` already staged on `node001`).
- **Audit Report**: `02_codex_audit.md` (`VERDICT: NEEDS_FIX`, 13 P0s, 8 P1s).
- **Go v30 Status**: **PASS** (66/66 mixed-profile bridge reloads, 64/64 endurance runs zero leak, 27/27 patch integrity, R1-C late-summon timing verified). **ZERO Go changes required.**

## Disposition (All Python-Only Surgical Fix Pass)
- **ACCEPTED & MANDATORY (13/13 P0s)**: `P0-01` through `P0-13` — every single item is a reproduced scientific-integrity, fairness, wire-interop, or HPC scale-safety bug. Zero pedantry; all 13 must be fixed with dedicated regression tests before HPC runs.
- **ACCEPTED HIGH-ROI P1s (Fix in Same Pass)**:
  - `P1-01` (physical-immune target separation in `visible_state`, `O4`, `O5`, teacher).
  - `P1-02` & `P1-03` (stratified `O1..O5` option collection instead of `max_entries=1` O1-only truncation; distinguish reference replay vs explicit expert delegate).
  - `P1-04` (wire round-trip for v30 calibration, `relative_to_wave_unlock`, `base_armor`, `physical_immune`).
  - `P1-06` (observable armor drop / effective armor condition for empirical-armor S5/S6 macro triggers).
  - `P1-07` (separate `waits_acknowledged` vs `accepted_native_submissions`; require S6 fixture when calibrated mode requested).
- **DOCUMENTED / DEFERRED P1s**:
  - `P1-05` (R1-A/R1-B inherited M1 late-add absolute clock vs R1-C relative clock: disclose explicitly in reports; keep M1 comparability intact).
  - `P1-08` (Go v29 `with_db` test references already documented cleanly in `o2o-v30/README.md`).
