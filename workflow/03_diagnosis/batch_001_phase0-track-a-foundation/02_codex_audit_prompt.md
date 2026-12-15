# Tier-L Forensic Plan-Fidelity & Anti-Cheating Audit (Phase 0.2 Merged `b81cea4`)

You are running in **strict read-only sandbox** as Tier-L Auditor (`gpt-6.3-astra @ ultra`) for `BrainOfCat / O2O-DPS` Round 1 (`batch_001_phase0-track-a-foundation`).
Do NOT modify any files. Inspect the merged git commit `b81cea4` on branch `brainofcat/v2-phase0` inside `/mnt/d/WOW/Interface/AddOns/BrainOfCat/o2o-dps` (`git diff 8747034..b81cea4`) against `workflow/ROADMAP.md` and the original Lua ground truth (`Cat/WarriorEvil.lua`, `Contra_new/Contra_Scrip_Warrior.lua`).

## Audit Checklist (Give Exact `file:line` Citations for Every Finding)
1. **Zero Crippled Baselines & Gate 1 Integrity**:
   - Inspect `o2o_dps/cat_warrior_evil_policy_v1.py`, `o2o_dps/contra260817_xxkbz_policy_v1.py`, `o2o_dps/track_a_capability_parity_receipt_v1.py`, `o2o_dps/track_a_native_capabilities_v1.py`.
   - Are `Cat (WarriorEvil)` and `Contra_new (XXKBZ_A/B)` faithful to their Lua ground truth on Sweeping Strikes, Battle<->Berserker stance dance, Slam timing & cast-completion tracking, Cleave/HS rage thresholds, Execute/stop-cast, Boss vs Elite predicates, and dynamic trinkets (incl. spell-activated `23570 -> 29602` & `20130 -> 24427`)?
   - Can `verify_track_a_capability_parity` be bypassed or fooled by a crippled baseline (e.g. silent trinket disable, mismatched consumes/buffs, wrong Boss/Elite flag)?
2. **Physics Fidelity & Anti-Leakage**:
   - Verify `Sweeping Strikes` = OFF-GCD (`12292`), `Death Wish` = ON-GCD (`12328`), `Recklessness` = ON-GCD (`1719`), `Berserker Rage` = ON-GCD (`18499`) across ALL touched files (`expert_proposals.py`, `offline_wave_policy_v1.py`, `historical_named_warrior_episode_adapter_v1.py`, `track_a_native_capabilities_v1.py`, `mechanics/registry/turtle_1_18_1/warrior_fury.json`).
   - Verify armor ownership in `track_a_historical_build_v1.py`: does it strictly prevent double-counting OR `t=0` base-armor overwrites erasing FF+CoR?
   - Verify `continuous_route_replay_v1.py` `online_reschedule` mode: does it leak future encounter outcomes, allow double-spending potions/trinkets across waves, or break shared cooldown enforcement?
   - Verify `raid_cooldown_schedule_v1.py` & `upper_kara_burst_route_train_eval_v1.py`: is `boss_independent_groups=()` truly enforced by default?
3. **Dec 2026 MVP Fixtures & Gate 0 Rigor**:
   - Spot-check `configs/track_a/mvp_scenarios_dec2026_v1.json` & `o2o_dps/track_a_mvp_scenarios_v1.py` against `scouts/scout_3_report.md` (are GUIDs, HP points, arrival times, gaps, F140 summons, armor ramp, and `M_E` schedules faithful without fabrication or future-leakage into online policies?).
   - Inspect `o2o_dps/track_a_native_regression_v1.py`: are all 8 Gate 0 cases genuinely executing unmocked `o2obridge` v29 (no fake mocks or skipped assertions)?
4. **Integration Readiness for Phase 1 (8-Lane Macro × Micro HPC Runner)**:
   - Identify any cross-module interface mismatch between Phase 0.2A (`track_a_historical_build_v1.py`, `cat_warrior_evil_policy_v1.py`, `contra260817_xxkbz_policy_v1.py`, `track_a_capability_parity_receipt_v1.py`) and Phase 0.2B (`track_a_mvp_scenarios_v1.py`, `continuous_route_replay_v1.py`, `raid_cooldown_schedule_v1.py`) that must be wired cleanly in Phase 1.

## Required Verdict Format
- `VERDICT: PASS | NEEDS_FIX`
- `P0_ISSUES` (hard bugs / fairness violations / physics errors / silent mocks — MUST be empty for PASS)
- `P1_ISSUES` (important refinements or Phase 1 wiring notes)
- Exact minimal fix spec for every P0/P1 item.
