# Neon Surgical Harness — Phase 0.4 Final P0 Closure (4 Remaining Edge Cases) + Phase 1 8-Lane Macro × Micro Evaluation & HPC Runner

## Working Directory
`/mnt/d/WOW/Interface/AddOns/BrainOfCat/o2o-dps` (branch `brainofcat/v2-phase0`, currently at `49d0e0d`).

Read-only reference files:
- Tier-L Re-Audit (exact 4 remaining P0 items & 3 Phase 1 wiring notes):
  `/mnt/d/WOW/Interface/AddOns/BrainOfCat/workflow/03_diagnosis/batch_001_phase0-track-a-foundation/02_codex_reaudit.md`
- Converged Roadmap (exact 8-row frozen Phase 1 manifest):
  `/mnt/d/WOW/Interface/AddOns/BrainOfCat/workflow/ROADMAP.md`
- Frozen Dec 2026 MVP scenarios:
  `configs/track_a/mvp_scenarios_dec2026_v1.json`
- Proven HPC staging/submit/reduce reference:
  `scripts/development_offline_route_d15_remote_v1.py`, `scripts/development_offline_route_d6_remote_v1.py`

Live Linux bridge binary: `./bin/o2obridge.seedfix-v29.route-fresh-pull.withdb.goamd64v1.linux-amd64`.

## Hard Rules
- Keep ALL edits inside `/mnt/d/WOW/Interface/AddOns/BrainOfCat/o2o-dps/`.
- Do NOT break ANY of the 455 passing tests!
- Do NOT run `git commit` or `git push` (Neon reviews `git diff` and commits).
- Every single one of the 4 remaining P0 items MUST have an explicit negative regression test proving the exact Tier-L counterexample is now CLOSED.
- All Phase 1 smoke tests MUST run unmocked against live `./bin/o2obridge.seedfix-v29.route-fresh-pull.withdb.goamd64v1.linux-amd64`.

---

## Part A — Close the Final 4 P0 Edge Cases + 3 Phase 1 Wiring Notes

### A1. P0-01 Closure: Structural Reachability for Every Enabled Resource (`track_a_capability_parity_receipt_v1.py`, `contra260817_xxkbz_policy_v1.py`, `cat_warrior_evil_policy_v1.py`)
- Derive each enabled resource's effective permission from BOTH config flags AND structural reachability on the bound combat window / stance / target roster:
  - If `can_sweep()` is `False` (e.g., precombat-only Sweeping profile on an in-combat session, OR single-target encounter where multi-target Sweeping branch can never fire, OR a target restriction prevents any reachable active primary from qualifying), then `sweeping_strikes` effective reachability MUST be `False` (NEVER reported as `True`!).
  - Similarly, if a Contra burst stage depends on Sweeping Strikes (`trigger == sweeping`) on an encounter where `sweeping_strikes` is structurally unreachable (e.g., worldboss primary + non-primary add without a legal retarget path), reject/mark that stage structurally unreachable so Gate 1 catches the asymmetric burst!
- **Phase 1 Eight-Lane Ownership Rule (Re-Audit Note 2)**:
  - Within each lane's receipt, enforce **strictly ONE owner** (`"micro"` or `"macro"`) per enabled resource (no double-ownership or unowned active resources).
  - Across compared lanes in `verify_track_a_capability_parity(...)`, compare **physical capabilities, gear, buffs, consumes, armor ownership, target registry, initial stock, initial cooldowns, and effective resource permissions/restrictions** independently of whether `"micro"` (e.g. `L1_native_cat`) or `"macro"` (e.g. `L3_me_cat` / `L5_mo_cat`) owns the trigger timing! (Allow optional `require_same_owner=False` default for cross-macro-lane comparisons while preserving strict intra-lane single-owner validation!)

### A2. P0-02 Closure: Enforce Attached Receipt Restrictions on Actual Scored Activations (`continuous_route_replay_v1.py`)
- Bind capability evidence directly to the scored replay execution so paired scoring cannot attach a disconnected receipt.
- Before computing paired damage deltas in BOTH `frozen_exact` AND `online_reschedule` modes, verify EVERY realized accepted operation in the replay against the attached receipt's per-resource permissions and restrictions:
  - Example counterexample (MUST FAIL): Cat receipt has `trinket_boss_only=True` on an all-elite encounter (0 eligible slot-13 activations), candidate schedules Slayer's Crest at `0 ms` -> paired scoring MUST reject the unauthorized activation instead of returning `COMPLETE` with `+220.92` delta!

### A3. P0-08 Closure: Earthstrike Historical Effect Spell ID `25891` (`trinket_cooldowns_v1.py`, `continuous_route_replay_v1.py`, `raid_cooldown_schedule_v1.py`)
- Register `effect_spell_id=25891` for `Earthstrike` (`item_id=21180`, personal 120s, shared `"offensive_trinket"` 20s) in `o2o_dps/trinket_cooldowns_v1.py` while keeping `ActionRef(item_id=21180)` as its native actuator!
- Add explicit equivalence tests proving `{21180: -5000}` and `{25891: -5000}` produce IDENTICAL `15,000 ms` initial shared lock on Slayer's Crest across `TrackAPressSessionV1`, `continuous_route_replay_v1`, and `raid_cooldown_schedule_v1` DP allocation!

### A4. P0-09 Closure: Pristine Initial Load Witness (`continuous_route_replay_v1.py`)
- Close the `EagerPotionBridge` expired-activation bypass in BOTH `frozen_exact` and `online_reschedule` modes:
  - Require a pristine initial native load witness before any replay advancement: assert `initial_witness.current_time_ms == 0` (or exact configured start timestamp), zero prior cumulative damage (`total_damage == 0`), and zero unexpected elapsed action/cooldown advancement before audited execution begins!
  - Add a regression test reproducing `EagerPotionBridge` (drinking potion at `0 ms` and advancing internally to `120,000 ms` before returning) and proving BOTH `frozen_exact` and `online_reschedule` reject it!

### A5. Phase 1 Live Session Wiring (Re-Audit Notes 1 & 3 — `track_a_native_capabilities_v1.py`)
- **Historical short cooldowns**: Include `Bloodrage (2687, 60s CD)` (and `Berserker Rage 18499, 30s CD`, `Sweeping Strikes 12292, 30s CD`) in `TrackAPressSessionV1`'s historical cooldown ledger so R1-B's `{2687: -17731}` history blocks Bloodrage until `42,269 ms`!
- **Live `M_E` / `M_O` acceptance-driven macro controller hook**: Upgrade `TrackAPressSessionV1` so macro controllers receive BOTH visible state AND an explicit `on_action_accepted(action_ref, now_ms, receipt)` callback, connecting cleanly to `CausalMEOccurrenceQueueV1` and supporting Battle-stance preparation + Bloodrage rage-bridge when the macro layer owns Sweeping Strikes!

---

## Part B — Build Phase 1 Track A 8-Lane Macro × Micro Evaluation Harness & HPC Runner

### B1. Core Phase 1 Evaluator (`o2o_dps/track_a_phase1_pilot_v1.py`)
Implement a clean, self-contained, fast, zero-cheating Track A 8-lane evaluator executing directly on live `o2obridge` v29 across our 5 frozen Dec 2026 MVP scenarios (`S4`, `S5`, `S6`, `R1-B`, `R1-A`):

1. **Frozen 8-Row Phase 1 Manifest** (matching `workflow/ROADMAP.md` exactly):
   - `L1_native_cat`: Native `Cat (WarriorEvil)` (Gate 1 fair burst/trinkets/consumes/Sweeping)
   - `L2_native_contra`: Native `Contra_new (XXKBZ_A/B)` (Gate 1 fair burst/trinkets/consumes/Sweeping)
   - `L3_me_cat`: Acceptance-driven `M_E` Expert-Phase macro + `Cat (WarriorEvil)` micro
   - `L4_me_contra`: Acceptance-driven `M_E` Expert-Phase macro + `Contra_new (XXKBZ)` micro
   - `L5_mo_cat`: Layer-1 DP/Beam Macro Planner `M_O` (`raid_cooldown_schedule_v1.py` + causal online opportunity-cost dispatch) + `Cat (WarriorEvil)` micro
   - `L6_mo_contra`: Layer-1 DP/Beam Macro Planner `M_O` + `Contra_new (XXKBZ)` micro
   - `L7_probe_cat`: Targeted micro mechanism-probe layer (`H1–H5`) over `Cat + M_O`
   - `L8_probe_contra`: Symmetric micro mechanism-probe layer (`H1–H5`) over `Contra + M_O`
   *(Also support optional `--probe-ablation` flags to toggle individual probes `H1..H5` cleanly: `H1` Sweeping-Bloodrage 25->30 rage stance bridge, `H2` Haste-aware Slam cast window `(2.5-0.1r)/h`, `H3` AoE WW/Cleave rage-reserve refinement, `H4` Early Execute-snipe / low-HP target switching [5th channel prototype], `H5` End-wave rage pooling in final 3.5s of dying trash waves!)*

2. **Honest Scenario Execution Engine on Live `o2obridge` v29**:
   - Load frozen specs directly from `o2o_dps/track_a_mvp_scenarios_v1.py` (`configs/track_a/mvp_scenarios_dec2026_v1.json`) and build requests via `track_a_historical_build_v1.py`.
   - **`S4` (5T Manascale Dragon Guard, 21.4s, `N_trash`)**: Staggered arrival timeline (`0..1693ms`), `ELITE` targets, realistic leave-one-out background raid DPS pacing so targets die near their observed HP/timestamps; fresh encounter cooldowns so all 8 lanes exercise Sweeping + Jom Gabbar + Sapper + Death Wish + Potion fairly.
   - **`S5` (1T Anomalus Boss, 64.8s, `J_anomalus`)**: `WORLDBOSS` target, empirical `Sunder->Expose->Sunder` armor ramp (`manual_sunder_masked=True` across ALL 8 lanes!), leave-one-out raid DPS trajectory so 20% Execute phase arrives cleanly around `~52.5s`; fresh encounter cooldowns (`Death Wish`, `Recklessness`, `Bloodrage`, `Mighty Rage Potion`) so macro lanes have real CD timing decisions alongside pure Slam/HS/WW/Execute micro!
   - **`S6` (Incantagos Boss + Opening Ley-Seekers + Summoned Whelps/Affinity, 79.8s, `N_boss`)**: `WORLDBOSS` boss + `ELITE` adds with empirical phase windows (`0–15s` opening adds, `15–53s` boss sustained, `53–61s` whelp/seeker cleave, `73–80s` Execute!), fresh encounter cooldowns (`Slayer's Crest 23041`, `Death Wish`, `Recklessness`, `Sweeping`, `Juju Flurry`, `Bloodrage`, `Mighty Rage Potion`).
   - **`R1-B` (6-Wave Static-Gear Continuous Route: 5 Trash pulls → Incantagos Boss, 157.9s, `J_route`)**: True continuous multi-wave execution with cross-wave rage decay/carryover, inter-wave gaps (`[5037,2565,1914,4657,10760]`), historical entry-state cooldowns (`initial_cooldown_offsets_ms`, incl. Bloodrage `-17731ms`), and cross-wave shared trinket/potion/Sweeping/DW cooldown persistence!
   - **`R1-A` (5-Wave Gear-Swap Continuous Route: 4 Trash pulls → Echo of Medivh Boss, 175.8s, `N_trash -> N_boss`)**: Explicit wave-chained execution carrying over exact remaining rage (after inter-wave decay), personal cooldowns, shared trinket locks (Badge 0s / Crest 20s!), and consumable stock across the observed per-wave gear/trinket transitions (`21670 -> 23041`), transparently recorded with `route_execution_mode="wave_chained_gear_swap_carryover"`!
   - **Important physical parity guard**: On EVERY scenario, run `verify_track_a_capability_parity(...)` across ALL 8 lanes BEFORE aggregating scores! Any lane with technical invalids or Gate 1 failure MUST fail closed.

3. **Rich Paired Diagnostics & Statistical Reduction**:
   - For each `(scenario_id, seed)` run all 8 lanes with the exact same simulator seed.
   - Compute per-scenario & overall reduced summary:
     - Mean DPS, mean total damage, std, min/max, clear/completion counts, technical invalid count (must be `0`).
     - Paired delta vs `L1_native_cat` AND paired delta vs `L2_native_contra` (mean delta, % delta, **95% paired bootstrap CI**, paired win/tie/loss counts, two-sided sign/permutation p-value).
     - Full action & resource diagnostics per lane (Sweeping, Slam completed/canceled, WW, Cleave, HS, Execute, DW, Reck, Trinkets, Potion, Sapper, Bloodrage, Stance switches, GCD idle time, rage wasted, target switches).
     - Calibration anchor ratio vs observed Dec 2026 focal damage/DPS & skill shares (Slam%, WW%, Sweeping%, Cleave%, HS%, Execute%, Melee%).

### B2. HPC Worker & Remote Coordinator (`scripts/development_track_a_phase1_worker_v1.py`, `scripts/development_track_a_phase1_remote_v1.py`)
Follow the proven `development_offline_route_d15_remote_v1.py` pattern cleanly:
- **`development_track_a_phase1_worker_v1.py`**:
  - CLI: `--scenario-id <S4|S5|S6|R1-B|R1-A> --seed <int> --lanes <all|comma_list> --bridge <path> --output <json_path> [--ablation-probes]`
  - Supports idempotent resume (skip cleanly if valid output JSON with matching schema/scenario/seed already exists, unless `--force`).
  - Runs strictly in-process with `GOMAXPROCS=1` and emits a compact per-`(scenario, seed)` shard JSON (~10–30 KB).
- **`development_track_a_phase1_remote_v1.py`**:
  - Subcommands: `stage`, `canary`, `submit`, `status`, `reduce`.
  - Stages ONLY `.py` + `configs/track_a/mvp_scenarios_dec2026_v1.json` + `mechanics/registry/turtle_1_18_1/warrior_fury.json` (ZERO raw data transfer; uses already-staged `o2obridge.seedfix-v29...linux-amd64` on shared HPC filesystem, verifying its SHA-256 on node before launch!).
  - **`canary` mode**: Submits exactly 1 shard (`S4`, 1 seed, all 8 lanes) to a real CPU node and verifies JSON schema, Gate 1 PASS, and 0 technical invalids before full batch submission!
  - **`submit` mode**: Supports configurable `--scenarios S4,S5,S6,R1-B,R1-A --seeds 64` (default 64 fresh paired seeds per scenario = 320 fast shards, using `scheduleurm` `cmd_submit_jsonl` + `cmd_dispatch` across available CPU nodes with `preferred_node` round-robin!).
  - **`reduce` mode**: Reduces all shard JSONs on the shared filesystem into one compact `phase1_8lane_summary.json` + human-readable `phase1_8lane_report.md` and pulls ONLY the compact summary/report back locally!

### B3. Comprehensive Tests & Local 2-Seed Live v29 Smoke (`tests/test_track_a_phase1_pilot_v1.py`)
- Unit tests covering ALL 4 newly closed P0 counterexamples (`P0-01` unreachable Sweeping, `P0-02` unauthorized Crest on elite with `trinket_boss_only=True`, `P0-08` Earthstrike `21180 == 25891` across all 3 consumers, `P0-09` `EagerPotionBridge` advancing to 120s before audited witness) + Bloodrage historical CD + 8-lane intra-lane ownership / cross-lane budget parity + `M_E` live acceptance callback.
- **LIVE `o2obridge` v29 Local Smoke Test**: Execute ALL 8 lanes (`L1..L8`) on `S4`, `S5`, `S6`, `R1-B`, and `R1-A` for **2 paired seeds** locally, verifying:
  - **0 technical invalids** across all `5 × 8 × 2 = 80` live native v29 runs!
  - **Gate 1 PASS** across all 8 lanes on every scenario!
  - Print the real 2-seed local smoke DPS table (so Neon sees real live numbers immediately before HPC launch!).
  - Verify per-shard runtime (confirming fast HPC wall-clock projection!).

---

## Mandatory Verification Before Finishing
Run inside `/mnt/d/WOW/Interface/AddOns/BrainOfCat/o2o-dps`:
```bash
PYTEST_DISABLE_PLUGIN_AUTOLOAD=1 python3 -B -m pytest -p no:cacheprovider -q \
  tests/test_track_a_policies_and_p0_v1.py \
  tests/test_track_a_macro_scenarios_and_gate0_v1.py \
  tests/test_track_a_phase1_pilot_v1.py \
  tests/test_cat_fury_full_policy_rollout_v5.py \
  tests/test_cat_fury_ordered_sink_executor_v5.py \
  tests/test_contra260817_fury_full_policy_v3.py \
  tests/test_contra260817_fury_full_policy_rollout_v4.py \
  tests/test_contra260817_external_press_pilot_v1.py \
  tests/test_upper_kara_incantagos_v4_cat_binding_v1.py \
  tests/test_contra260817_incantagos_v4_reactive_session_v1.py \
  tests/test_offline_route_baseline_program_v1.py \
  tests/test_chronicle_external_historical_fury_policy_v3.py \
  tests/test_exact_historical_fury_wowsims_request_v1.py \
  tests/test_raid_cooldown_schedule_v1.py \
  tests/test_continuous_route_replay_v1.py \
  tests/test_upper_kara_burst_route_train_eval_v1.py \
  tests/test_offline_route_d15_*.py \
  tests/test_development_offline_route_d15_*.py \
  tests/test_responsive_team_bridge_adapter_v1.py \
  -k 'not test_real_v12_ and not test_real_v26_ and not test_real_bridge_'
```
Report exact pass/fail counts, explicit closure status for `P0-01/02/08/09`, AND the real 2-seed live v29 8-lane smoke DPS table + per-shard wall-clock timing!
