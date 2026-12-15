# Neon Surgical Harness — Phase 0.2 Worktree B: Macro Planner Shared Potion CD, Online Continuous Replay, Frozen Dec 2026 MVP Scenarios (`S4/S5/S6/R1-B/R1-A`), & Gate 0 Native Regression Closure

## Working Directory (Isolated Git Worktree)
`/mnt/d/WOW/Interface/AddOns/BrainOfCat/.tmp/worktrees_v2/wt_p0_macro` (branch `work/p0-macro-scenarios`)

Read-only reference files available outside this worktree:
- Scout 1 report: `/mnt/d/WOW/Interface/AddOns/BrainOfCat/workflow/03_diagnosis/batch_001_phase0-track-a-foundation/scouts/scout_1_report.md`
- Scout 2 report: `/mnt/d/WOW/Interface/AddOns/BrainOfCat/workflow/03_diagnosis/batch_001_phase0-track-a-foundation/scouts/scout_2_report.md`
- Scout 3 report: `/mnt/d/WOW/Interface/AddOns/BrainOfCat/workflow/03_diagnosis/batch_001_phase0-track-a-foundation/scouts/scout_3_report.md`
- Shared read-only `./bin/` and `./offline_data/` are already symlinked inside this worktree. Live Linux bridge binary: `./bin/o2obridge.seedfix-v29.route-fresh-pull.withdb.goamd64v1.linux-amd64`.

## Strictly Allowed File Whitelist (DO NOT modify any file outside this list!)
You may ONLY modify or create files inside `/mnt/d/WOW/Interface/AddOns/BrainOfCat/.tmp/worktrees_v2/wt_p0_macro/`:

### Existing files you may modify:
1. `o2o_dps/raid_cooldown_schedule_v1.py`
2. `o2o_dps/upper_kara_burst_route_train_eval_v1.py`
3. `o2o_dps/continuous_route_replay_v1.py`
4. `mechanics/registry/turtle_1_18_1/warrior_fury.json`
5. `tests/test_raid_cooldown_schedule_v1.py`
6. `tests/test_continuous_route_replay_v1.py`
7. `tests/test_upper_kara_burst_route_train_eval_v1.py` (only if default `boss_independent_groups=()` updates an assertion)

### New files you MUST create:
1. `configs/track_a/mvp_scenarios_dec2026_v1.json`
2. `o2o_dps/track_a_mvp_scenarios_v1.py`
3. `o2o_dps/track_a_native_regression_v1.py`
4. `tests/test_track_a_macro_scenarios_and_gate0_v1.py`

### HARD ANTI-DRIFT & DISJOINTNESS RULES
- **DO NOT** touch `exact_historical_fury_wowsims_request_v1.py`, `expert_proposals.py`, `offline_wave_policy_v1.py`, `historical_named_warrior_episode_adapter_v1.py`, `chronicle_external_historical_fury_policy_v3.py`, `cat_fury_*`, `upper_kara_incantagos_v4_cat_binding_v1.py`, `contra260817_*`, `contra_incantagos_v4_policy_binding_v1.py`, `offline_route_baseline_program_v1.py`, or `responsive_team_bridge_adapter_v1.py` — those are owned by parallel Worktree A or already repaired! (If Gate 0 uncovers a real bug in `responsive_team_bridge_adapter_v1.py`, report the exact reproduction & line number in your final report instead of editing across worktree boundaries!)
- **DO NOT** delete or relax strict frozen replay mode in `continuous_route_replay_v1.py` — add online rescheduling as an explicit new mode alongside preserved strict frozen replay!
- **DO NOT** modify `bin` or `offline_data` symlinks, and **DO NOT** run `git commit` or `git push`.
- **DO NOT** mock out live `o2obridge` v29 execution in Gate 0 native regressions.

---

## Exact Surgical Deliverables (Implement ALL 5)

### 1. Fix Shared Potion CD Defaults (`raid_cooldown_schedule_v1.py`, `upper_kara_burst_route_train_eval_v1.py`)
- Change default `boss_independent_groups=("combat_potion",)` to `boss_independent_groups=()` in BOTH:
  - `o2o_dps/raid_cooldown_schedule_v1.py` (around line 470 & 479-482)
  - `o2o_dps/upper_kara_burst_route_train_eval_v1.py` (around line 502 & 517-519)
- Preserve the ability to explicitly pass `boss_independent_groups=("combat_potion",)` for legacy sensitivity comparisons.
- Update `tests/test_raid_cooldown_schedule_v1.py` (around lines 104-115) so the default tests assert true shared combat-potion cooldown across trash->boss boundaries, AND keep a dedicated test verifying explicit `boss_independent_groups=("combat_potion",)` opt-in isolation still works!

### 2. Add Online Rescheduling Mode to Continuous Route Replay (`continuous_route_replay_v1.py`)
- Preserve strict frozen replay mode (`schedule_mode="frozen_exact"`, default for backward compatibility so ALL existing `tests/test_continuous_route_replay_v1.py` pass!).
- Add explicit `schedule_mode="online_reschedule"` (plus an optional opportunity-cost / dynamic trigger hook `online_cooldown_gate` for Layer 1 macro control):
  - Lift the rigid exact-ordered-sequence & exact-frozen-time-window check (`1177-1199` / `1442-1482`) when `schedule_mode="online_reschedule"`.
  - Instead validate EVERY realized cooldown/consume activation against hard physical legality:
    1. Resource ownership & quantity budget (e.g., potion / Sapper charges, trinket equipped).
    2. Live native readiness & shared cooldown clocks (including 20s shared trinket lock & 120s shared potion CD across waves!).
    3. Support **repeated multi-use resources** across a route (e.g. Sweeping Strikes 30s CD used 3–4 times across `R1-A`/`R1-B`) without single-commit lockout!
    4. Support **historical entry-state cooldown history** (pre-existing active CDs at route start, lifting the rigid rejection of already-on-CD tracked resources at lines 837–852 when `initial_cooldown_offsets_ms` is explicitly supplied!).
    5. Causal decision-time provenance: record `planned_uses` vs `realized_uses` + `reschedule_deltas` cleanly in the replay summary.
  - Keep native cooldown-start verification (`706-742`), encounter continuity, and state witnesses intact!

### 3. Update Turtle 1.18.1 Mechanics Registry (`mechanics/registry/turtle_1_18_1/warrior_fury.json`)
Add the 5 missing verified cooldown/item records matching live `o2obridge` v29 (Scout 1):
- `Sweeping Strikes` (`spell_id=12292`): `triggers_gcd=false` (OFF-GCD), Battle Stance, 30 base rage, 30s CD, 5 charges (note v29 sim duration 10s vs live Dec 2026 UTK log observed 20s in provenance note).
- `Berserker Rage` (`spell_id=18499`): `triggers_gcd=true` (ON-GCD 1.5s), Berserker Stance, 30s CD, 10s duration.
- `Recklessness` (`spell_id=1719`): `triggers_gcd=true` (ON-GCD 1.5s), Berserker Stance, 1800s CD (v29), 15s duration, +100% crit.
- `Goblin Sapper Charge` (`item_id=10646`, `spell_id=13241`): `triggers_gcd=false` (OFF-GCD), 300s CD, shared explosive CD 60s, requires Engineering.
- `Mighty Rage Potion` (`item_id=13442`, `spell_id=17528`): `triggers_gcd=false` (OFF-GCD), 120s shared combat potion CD.
Verify existing JSON schema consistency so any registry loader/tests pass cleanly.

### 4. Freeze Verified Dec 2026 MVP 5-Scenario Fixtures & Loader (`configs/track_a/mvp_scenarios_dec2026_v1.json`, `o2o_dps/track_a_mvp_scenarios_v1.py`)
Encode ALL 5 concrete verified Dec 2026 UTK scenarios extracted by Scout 3 (read exact tables/JSON directly from `scout_3_report.md` — zero invented numbers!):
- Manifest provenance: `562738d3767a6fff98aa677fd8f05fb13d7a18e4b69ba6035668e3efb6f63716`, `wow_build=7272`, `wow_client=1.18.1`.
- Focal actor profiles (`N_trash`, `N_boss` for Narcissly `0x000000000066ADAE` Human `21/30/0`; `J_route`, `J_anomalus` for 姬塔狂暴战 `0x000000000031704D` Tauren `21/30/0`): exact 19-slot items, enchants, talent trees, weapon `55127`, buffs, consumes, and static-stats coverage notes (`55127`, `55131`, `23073`, enchant `2485`).
- All 5 scenarios (`S4`, `S5`, `S6`, `R1-B`, `R1-A`):
  - Exact raid/encounter IDs, frame indices, timestamps, durations, inter-wave gaps (`R1-B`: `[5037,2565,1914,4657,10760]`; `R1-A`: `[7155,952,8376,23194]`).
  - Complete target inventories (NPC IDs, GUIDs, `arrival_ms`, `slain_ms`, `hp_point`, censored targets + boss-end despawn flags, AND S6 / R1-B owner-linked `F140` summons + Affinity target `59984`/`59982`).
  - Explicit `is_boss` (`WORLDBOSS` vs `ELITE`) per target GUID!
  - Observed armor debuff ramp (`S5` exact Sunder->Expose->Sunder timeline) + raid damage trajectory + leave-one-out background DPS.
  - Observed focal skill damage breakdown (calibration anchors).
  - Entry-state cooldown history (`initial_cooldown_offsets_ms`).
  - Retrospective **Expert-Phase `M_E` schedules** (both primary focal AND top-ranked same-encounter references: `阿强赶快送` on S4, `联盟张柏芝`/`永无信仰` on S5, `挥剑断情` on S6, `Wsilence`/`张楚嵐` on R1-B), clearly tagged as retrospective empirical schedules + helper to compile causal `M_E` macro trigger specs (no future leakage!).
- Provide clean typed Python loader & validation helpers in `o2o_dps/track_a_mvp_scenarios_v1.py` (`load_mvp_scenarios_v1()`, `get_scenario(scenario_id)`, `validate_mvp_scenarios_v1()`).

### 5. Gate 0 Native Regression Harness (`o2o_dps/track_a_native_regression_v1.py`)
Build a fast, repeatable, zero-mocking **Gate 0** native verification suite running directly on `./bin/o2obridge.seedfix-v29.route-fresh-pull.withdb.goamd64v1.linux-amd64` covering ALL 6 required D15 scenarios PLUS `wave69` 35-rage `Contra_new` closure PLUS Track A `Sweeping -> Slam/WW` native smoke:
1. **Case 1 (Early Whirlwind on unintroduced-but-attackable side target)**: Verify `responsive_team_bridge_adapter_v1.py` introduces the receipt GUID cleanly and achieves **0 HP synchronization mismatches**.
2. **Case 2 (Whirlwind with genuinely locked side target)**: Verify locked target receives **0 damage** and is NEVER spuriously introduced.
3. **Case 3 (Berserker Rage `18499` ON-GCD)**: Verify v29 consumes 1.5s GCD (and `offline_route_d15_source_pool_v1.py` realigns 18499 to GCD blocks cleanly).
4. **Case 4 (Primary-target death conservation)**: Verify side-target damage & clear state are strictly conserved when primary target dies mid-AoE.
5. **Case 5 (Dual-trinket single-press attempt, 20s shared CD, & subsequent reuse)**: Verify attempting slot 13 + slot 14 activates slot 13, enforces shared 20s CD on slot 14, and allows slot 14 activation once shared CD expires.
6. **Case 6 (Continuous multi-wave transition rage carryover)**: Verify high rage, low rage, and predecessor-carried rage across a dynamic-v6 route boundary.
7. **Case 7 (`wave69` 35-rage `Contra_new` D15 closure)**: Run the actual `wave69` 35-rage `Contra_new` D15 scenario on live v29 (verify at least a fast representative multi-seed batch, e.g., 8–32 seeds — run all 32 seeds if total runtime is < 60s!) and report exact `valid_seeds / total_seeds` (target: **100% valid, 0/N HP sync errors!**).
8. **Case 8 (Track A `21/30/0` live v29 smoke)**: Execute `Battle Stance -> Sweeping Strikes (OFF-GCD) -> Slam` and `Sweeping -> Berserker -> Whirlwind` verifying secondary `12723`/`26654` hits and 25-rage Tactical Mastery retention.

Provide CLI/function entrypoint `run_gate0_native_regression(...) -> dict` returning a structured JSON pass/fail report.

---

## Mandatory Verification Before Finishing
Run ALL of the following from `/mnt/d/WOW/Interface/AddOns/BrainOfCat/.tmp/worktrees_v2/wt_p0_macro` and report exact pass/fail counts + Gate 0 live v29 results:
1. New test suite (`tests/test_track_a_macro_scenarios_and_gate0_v1.py`) including live v29 Gate 0 regression execution!
2. Existing regression suite (verify ZERO regressions!):
```bash
PYTEST_DISABLE_PLUGIN_AUTOLOAD=1 python3 -B -m pytest -p no:cacheprovider -q \
  tests/test_track_a_macro_scenarios_and_gate0_v1.py \
  tests/test_raid_cooldown_schedule_v1.py \
  tests/test_continuous_route_replay_v1.py \
  tests/test_upper_kara_burst_route_train_eval_v1.py \
  tests/test_offline_route_d15_*.py \
  tests/test_development_offline_route_d15_*.py \
  tests/test_responsive_team_bridge_adapter_v1.py \
  -k 'not test_real_v12_ and not test_real_v26_ and not test_real_bridge_'
```
3. Run `git status --short` and verify ONLY whitelisted files were modified/created.
