# Final Pre-Experiment Plan-Fidelity & P0-Closure Review (`7202865`)

You are running in **strict read-only sandbox** to verify commit `7202865747c59381a18f86030c4886065c82754b` (`git diff 49d0e0d..7202865`) in `/mnt/d/WOW/Interface/AddOns/BrainOfCat/o2o-dps`.
This is a World of Warcraft (Turtle WoW 1.18.1) PvE DPS rotation simulator and policy evaluation project.
Do NOT modify any files.

## Reference Documents
- Prior re-audit (`49d0e0d`, listing the 4 remaining P0 items: P0-01, P0-02, P0-08, P0-09):
  `/mnt/d/WOW/Interface/AddOns/BrainOfCat/workflow/03_diagnosis/batch_001_phase0-track-a-foundation/02_codex_reaudit.md`
- Converged Roadmap (`workflow/ROADMAP.md`):
  `/mnt/d/WOW/Interface/AddOns/BrainOfCat/workflow/ROADMAP.md`
- Local 2-seed smoke report:
  `/mnt/d/WOW/Interface/AddOns/BrainOfCat/o2o-dps/results/track-a-phase1/smoke/phase1_8lane_report.md`

## Focused Verification Checklist
1. **Final 4 P0 Closure (`P0-01`, `P0-02`, `P0-08`, `P0-09`)**:
   - **P0-01**: Confirm structural reachability for Sweeping Strikes and downstream burst stages is enforced in `track_a_capability_parity_receipt_v1.py`, `cat_warrior_evil_policy_v1.py`, and `contra260817_xxkbz_policy_v1.py` (precombat-only Sweeping on in-combat session, single-target encounter, and unreachable primary-target triggers all fail parity). Confirm intra-lane single-owner validation + cross-lane budget parity works cleanly across Native vs Macro lanes.
   - **P0-02**: Confirm `continuous_route_replay_v1.py` enforces attached Gate 1 receipt restrictions (e.g., `trinket_boss_only=True` on elites) on actual realized operations in BOTH `frozen_exact` and `online_reschedule` modes.
   - **P0-08**: Confirm `trinket_cooldowns_v1.py` registers Earthstrike effect spell `25891` alongside item `21180` and produces identical 15,000 ms Crest locks across session, replay, and DP.
   - **P0-09**: Confirm `continuous_route_replay_v1.py` enforces a pristine initial load witness (`current_time_ms == 0`, zero prior damage/advancement) so an internal loader activation that expires at `120,000 ms` is rejected in BOTH scoring modes.
2. **Phase 1 8-Lane Evaluator & HPC Runner Plan-Fidelity (`track_a_phase1_*.py`, `scripts/development_track_a_phase1_*.py`)**:
   - Confirm all 8 lanes (`L1_native_cat .. L8_probe_contra`) execute genuine unmocked `o2obridge` v29 simulations with identical gear, buffs, consumes, armor ownership, target classifications, stock, and historical cooldowns (including Bloodrage `2687`), passing Gate 1 on every scenario before scoring.
   - Confirm `M_E` uses acceptance-driven occurrence queues with zero future outcome leakage into online action decisions, and `M_O` uses separate non-test seeds for DP value estimation (zero same-seed overfitting/leakage).
   - Confirm `R1-B` and `R1-A` modeling limitations are accurately documented without hidden bias favoring any lane over `L1_native_cat` or `L2_native_contra`.
   - Confirm the HPC worker/coordinator stages only lightweight source/config files, verifies v29 binary SHA-256 on node, supports idempotent resume, and enforces canary gating before full 320-shard submission.

## Required Verdict Format
- `VERDICT: PASS | NEEDS_FIX`
- Per-item closure table (`P0-01`, `P0-02`, `P0-08`, `P0-09`, `Phase1_Evaluator`, `Phase1_HPC_Runner`: `PASS | OPEN` + exact `file:line` references).
- `REMAINING_P0_ISSUES` (must be empty for PASS).
- `P1_NOTES` (concise observations for interpreting the 64-seed Phase 1 HPC results).
