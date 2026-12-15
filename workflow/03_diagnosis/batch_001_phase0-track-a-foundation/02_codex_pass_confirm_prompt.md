# Fast Final Closure Verification (`ab22a29` — Diff `7202865..ab22a29`)

You are running in **strict read-only sandbox** to verify the 4 targeted fixes in commit `ab22a29a3e835beb97a9687a51e352ee6257fbf2` (`git diff 7202865..ab22a29`) inside `/mnt/d/WOW/Interface/AddOns/BrainOfCat/o2o-dps`.
This is a World of Warcraft (Turtle WoW 1.18.1) PvE DPS rotation simulator and policy evaluation project.
Do NOT modify any files. Keep this check focused strictly on the 4 remaining items from `02_codex_final_audit.md` (do NOT reopen already-PASS items).

## Reference
- Prior audit (`7202865`): `/mnt/d/WOW/Interface/AddOns/BrainOfCat/workflow/03_diagnosis/batch_001_phase0-track-a-foundation/02_codex_final_audit.md`
- Updated 2-seed smoke report: `/mnt/d/WOW/Interface/AddOns/BrainOfCat/o2o-dps/results/track-a-phase1/smoke/phase1_8lane_report.md`

## 4 Targeted Verification Items
1. **Bloodrage `M_E` occurrence queue** (`track_a_native_capabilities_v1.py`, `track_a_phase1_control_v1.py`, `track_a_phase1_pilot_v1.py`): Verify Sweeping preparation no longer bypasses macro-owned Bloodrage, and verify S4/S6 seed `2026121501` fire Bloodrage strictly on eligible expert occurrences (1 each).
2. **`R1-A` & `R1-B` native continuous fidelity** (`track_a_phase1_pilot_v1.py`, `track_a_phase1_environment_v1.py`): Verify `R1-B` uses native v29 rage directly (0 shadow rage discrepancy) and `R1-A` runs as one continuous native death-gated session with `N_boss` static gear (0 lost active Death Wish / Crest aura duration across wave transitions), plus per-lane receipt persistence in shard JSON.
3. **`P0-01` joint Sweeping reachability** (`track_a_capability_parity_receipt_v1.py`): Verify both reproduced counterexamples (boss-only + Sweeping-forbidden-on-boss contradiction, and 1,000ms target disappearance vs 20,000ms Crest readiness) now fail Gate 1 parity cleanly.
4. **`P0-09` zero-time initial active-aura witness** (`continuous_route_replay_v1.py`): Verify the GNPP `{17546: -1000}` + zero-time `EagerPotionBridge` Mighty Rage counterexample is now rejected in both `frozen_exact` and `online_reschedule` modes.
5. **MOTD-safe HPC transport & default `H1,H3` probes** (`scripts/development_track_a_phase1_remote_v1.py`, `track_a_phase1_control_v1.py`): Confirm `TRACK_A_JSON:` sentinel parsing, SSH stdin upload, and `H1,H3` default probe provenance.

## Required Verdict Format
- `VERDICT: PASS | NEEDS_FIX`
- Compact 5-row table (`Item | Status | Evidence`).
- `REMAINING_P0_ISSUES` (must be empty for PASS).
