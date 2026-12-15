# Read-Only Scout 2: Track A Baselines (`Cat/WarriorEvil`, `Contra_new/XXKBZ`), 5 P0 Bugs, D15 Regression & `addon/Runtime.lua` Audit

You are running in **strict read-only sandbox** as Scout 2 for `BrainOfCat / O2O-DPS` Phase 0.
Do NOT modify any workspace files. Inspect the codebase (and you may run read-only `pytest --collect-only` or targeted read-only inspection) and produce a concise, exact forensic report with **file:line citations**.

## Workspace Root
`/mnt/d/WOW/Interface/AddOns/BrainOfCat`

## Files to Inspect
1. **In-Game Expert Addons (Reference Ground Truth)**:
   - `Cat/WarriorEvil.lua` (how Cat plays `21/30/0` 2H 邪修狂暴战: Sweeping Strikes, Slam timing & swing threshold, Whirlwind, Cleave, Heroic Strike, Execute, Stance dance, Death Wish, Recklessness, Trinkets, Boss vs Elite checks).
   - `Contra_new/Contra_Scrip_Warrior.lua` (especially `XXKBZ_A`, `XXKBZ_B`, and `Warrior_KBZ` / `Warrior_WQZ` / burst switches / Slam chaining / Sweeping Strikes / Boss vs Trash rules).
2. **Existing Python Adapters, Baseline Runners & Macro Planner**:
   - `o2o-dps/o2o_dps/cat_fury_full_policy_rollout_v5.py`
   - `o2o-dps/o2o_dps/contra260817_fury_full_policy_v3.py`
   - `o2o-dps/o2o_dps/contra260817_external_press_pilot_v1.py`
   - `o2o-dps/o2o_dps/upper_kara_incantagos_v4_cat_binding_v1.py`
   - `o2o-dps/o2o_dps/offline_route_baseline_program_v1.py`
   - `o2o-dps/o2o_dps/raid_cooldown_schedule_v1.py`
   - `o2o-dps/o2o_dps/continuous_route_replay_v1.py`
   - `o2o-dps/o2o_dps/chronicle_external_historical_fury_policy_v3.py`
   - `o2o-dps/o2o_dps/responsive_team_bridge_adapter_v1.py`
   - `o2o-dps/o2o_dps/offline_route_d15_source_pool_v1.py`
3. **Existing Counterfactual / Branch Search / Guard Modules (for Phase 2 readiness)**:
   - `o2o-dps/o2o_dps/cat_external_press_action_teacher_v1.py`
   - `o2o-dps/o2o_dps/cat_action_branch_search_v1.py`
   - `o2o-dps/o2o_dps/factored_sparse_guard_learner_v2.py`
4. **BrainOfCat Lua Runtime**:
   - `addon/Runtime.lua` (and any other files in `addon/`).

## Questions to Answer Precisely (with file:line citations)
1. **Exact P0 Bug Verification & Minimal Fix Specs**:
   - **P0-1 (`exact_historical_fury_wowsims_request_v1.py`)**: Exact lines requiring Bloodthirst, offhand assumptions, and empty `consumes={}` / missing raid buffs.
   - **P0-2 (Cat + Contra Track A Fairness & Wiring)**:
     - Exact lines in `cat_fury_full_policy_rollout_v5.py` that permanently lock trinket slots (`upper_trinket_supported`, `lower_trinket_supported`, used-slot lock) vs dynamic `AvailableAction.ready_in_ms` in `upper_kara_incantagos_v4_cat_binding_v1.py`.
     - Exact lines in `offline_route_baseline_program_v1.py` hardcoding `ELITE` target classification.
     - Exact lines in `contra260817_fury_full_policy_v3.py` defaulting `burst_enabled=False` and comparing Chinese `"旋风斩"`/`"猛击"` vs `contra260817_external_press_pilot_v1.py` writing `"warrior.whirlwind"`/`"warrior.slam"`.
     - How closely do existing Cat/Contra Python adapters already model `WarriorEvil.lua` and `Contra_Scrip_Warrior.lua` (`XXKBZ`) for `21/30/0` 2H (Sweeping Strikes, Slam, Stance switch, Cleave, Execute), and what exact adapter deltas are needed for 100% fair Track A baselines?
   - **P0-3 (`raid_cooldown_schedule_v1.py` & `continuous_route_replay_v1.py`)**:
     - Exact lines for `boss_independent_groups=("combat_potion",)` and where `continuous_route_replay_v1.py` enforces rigid fixed-sequence checks that block legal online rescheduling.
   - **P0-4 (`chronicle_external_historical_fury_policy_v3.py`)**:
     - Exact action map lines omitting Sweeping Strikes, Recklessness, trinkets, potions, Sapper.
2. **D15 Existing Working-Tree Fixes & Test Suite Baseline**:
   - Verify exact status of `responsive_team_bridge_adapter_v1.py` (Whirlwind unarrived-but-attackable target + locked target protection) and `offline_route_d15_source_pool_v1.py` (Berserker Rage `18499` GCD).
   - Inspect why `wave69` 35-rage `Contra_new` previously had `32/32` technical invalids and what exact code causes it.
   - Identify the exact fast unit test targets in `o2o-dps/tests/` covering D15, Cat/Contra policies, `raid_cooldown_schedule_v1`, `continuous_route_replay_v1`, and `offline_route_baseline_program_v1`.
3. **Phase 2 Reusable Engines & `addon/Runtime.lua` Summary**:
   - Brief inventory (2-3 bullets each) of `cat_external_press_action_teacher_v1.py`, `cat_action_branch_search_v1.py`, `factored_sparse_guard_learner_v2.py` (inputs/outputs, reuse readiness for Track A).
   - Brief inventory of `addon/Runtime.lua` (slot scanning loop, current exported state keys, shadow log hooks).

## Output Format
Actionable engineering blueprint organized by `P0-1 .. P0-5`, `Track A Cat/Contra Parity Delta`, `D15 & wave69 Root Cause`, and `Recommended File Whitelist for Phase 0.2 Codex Implementation`.
