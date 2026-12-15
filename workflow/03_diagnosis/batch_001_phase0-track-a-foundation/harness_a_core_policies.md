# Neon Surgical Harness — Phase 0.2 Worktree A: Track A Core P0 Fixes, Fair `Cat (WarriorEvil)` & `Contra_new (XXKBZ)` Policies, & Gate 1 Capability Receipt

## Working Directory (Isolated Git Worktree)
`/mnt/d/WOW/Interface/AddOns/BrainOfCat/.tmp/worktrees_v2/wt_p0_core` (branch `work/p0-core-policies`)

Read-only reference files available outside this worktree:
- Scout 1 report: `/mnt/d/WOW/Interface/AddOns/BrainOfCat/workflow/03_diagnosis/batch_001_phase0-track-a-foundation/scouts/scout_1_report.md`
- Scout 2 report: `/mnt/d/WOW/Interface/AddOns/BrainOfCat/workflow/03_diagnosis/batch_001_phase0-track-a-foundation/scouts/scout_2_report.md`
- Scout 3 report: `/mnt/d/WOW/Interface/AddOns/BrainOfCat/workflow/03_diagnosis/batch_001_phase0-track-a-foundation/scouts/scout_3_report.md`
- Lua ground truth:
  - `/mnt/d/WOW/Interface/AddOns/BrainOfCat/Cat/WarriorEvil.lua`
  - `/mnt/d/WOW/Interface/AddOns/BrainOfCat/Cat/UI/Settings-WarriorEvil.lua`
  - `/mnt/d/WOW/Interface/AddOns/BrainOfCat/Cat/CatImmuneLib.lua`
  - `/mnt/d/WOW/Interface/AddOns/BrainOfCat/Contra_new/Contra_Scrip_Warrior.lua`
  - `/mnt/d/WOW/Interface/AddOns/BrainOfCat/Contra_new/Contra_Lib.lua`
  - `/mnt/d/WOW/Interface/AddOns/BrainOfCat/Contra_new/Contra_Macro.lua`
  - `/mnt/d/WOW/Interface/AddOns/BrainOfCat/Contra_new/Contra_Casting.lua`
- Shared read-only `./bin/` and `./offline_data/` are already symlinked inside this worktree. Live Linux bridge binary: `./bin/o2obridge.seedfix-v29.route-fresh-pull.withdb.goamd64v1.linux-amd64`.

## Strictly Allowed File Whitelist (DO NOT modify any file outside this list!)
You may ONLY modify or create files inside `/mnt/d/WOW/Interface/AddOns/BrainOfCat/.tmp/worktrees_v2/wt_p0_core/`:

### Existing files you may modify:
1. `o2o_dps/exact_historical_fury_wowsims_request_v1.py`
2. `o2o_dps/build_request_composer_v1.py` (only if needed to preserve `profession1`/`profession2` & `consumes` cleanly without breaking existing tests)
3. `o2o_dps/expert_proposals.py`
4. `o2o_dps/offline_wave_policy_v1.py`
5. `o2o_dps/historical_named_warrior_episode_adapter_v1.py`
6. `o2o_dps/chronicle_external_historical_fury_policy_v3.py`
7. `o2o_dps/cat_fury_full_policy_rollout_v5.py`
8. `o2o_dps/cat_fury_ordered_sink_executor_v5.py`
9. `o2o_dps/upper_kara_incantagos_v4_cat_binding_v1.py`
10. `o2o_dps/contra260817_fury_full_policy_v3.py`
11. `o2o_dps/contra260817_fury_full_policy_rollout_v4.py`
12. `o2o_dps/contra260817_fury_ordered_sink_executor_v4.py`
13. `o2o_dps/contra260817_external_press_pilot_v1.py`
14. `o2o_dps/contra260817_incantagos_v4_reactive_session_v1.py`
15. `o2o_dps/contra_incantagos_v4_policy_binding_v1.py`
16. `o2o_dps/offline_route_baseline_program_v1.py`
17. `o2o_dps/upper_kara_imported_incumbent_program_v1.py` (only if needed for typed trinket binding parity)
18. Corresponding existing test files ONLY if an existing test asserts a buggy behavior that is explicitly fixed below (otherwise keep ALL legacy tests passing untouched!).

### New files you MUST create:
1. `o2o_dps/track_a_native_capabilities_v1.py`
2. `o2o_dps/track_a_historical_build_v1.py`
3. `o2o_dps/cat_warrior_evil_policy_v1.py`
4. `o2o_dps/contra260817_xxkbz_policy_v1.py`
5. `o2o_dps/track_a_capability_parity_receipt_v1.py`
6. `tests/test_track_a_policies_and_p0_v1.py`

### HARD ANTI-DRIFT & DISJOINTNESS RULES
- **DO NOT** touch `raid_cooldown_schedule_v1.py`, `upper_kara_burst_route_train_eval_v1.py`, `continuous_route_replay_v1.py`, `mechanics/registry/`, `configs/track_a/`, `track_a_mvp_scenarios_v1.py`, or `track_a_native_regression_v1.py` — those are owned by parallel Worktree B!
- **DO NOT** break SHA-pinned legacy Cat v2–v4 source contracts (`cat_fury_full_policy_rollout_v5.py` legacy provenance) or existing Track B DW Bloodthirst tests!
- **DO NOT** modify `bin` or `offline_data` symlinks, and **DO NOT** run `git commit` or `git push` (Neon will review `git diff` and commit).
- **DO NOT** mock out live v29 bridge verification in the new Track A live smoke tests.

---

## Exact Surgical Deliverables (Implement ALL 7)

### 1. Shared Native Capabilities & Typed Trinket Activation Registry (`o2o_dps/track_a_native_capabilities_v1.py`)
- Define verified v29 canonical action references & lanes (confirmed live by Scout 1):
  - `warrior.sweeping_strikes`: `ActionRef(spell_id=12292)`, **OFF-GCD** (Battle Stance, 30 base rage, 30s CD)
  - `warrior.slam`: `ActionRef(spell_id=45961)`, **ON-GCD**, result-bearing (`attempt_id` required), haste-scaled hardcast
  - `warrior.death_wish`: `ActionRef(spell_id=12328)`, **ON-GCD (1.5s)**
  - `warrior.recklessness`: `ActionRef(spell_id=1719)`, **ON-GCD (1.5s)**
  - `warrior.berserker_rage`: `ActionRef(spell_id=18499)`, **ON-GCD (1.5s)**
  - `warrior.bloodrage`: `ActionRef(spell_id=2687)`, **OFF-GCD**
  - `item.goblin_sapper_charge`: `ActionRef(item_id=10646)`, **OFF-GCD**
  - `item.mighty_rage_potion`: `ActionRef(item_id=13442)`, **OFF-GCD**
- Define typed trinket activation map distinguishing **equipped item ID** from **native activation `ActionRef`**:
  ```python
  TRINKET_ACTIVATION_MAP = {
      23041: ActionRef(item_id=23041),   # Slayer's Crest (spell 28777)
      22954: ActionRef(item_id=22954),   # Kiss of the Spider (spell 28866)
      21670: ActionRef(item_id=21670),   # Badge of the Swarmguard (spell 26480)
      21180: ActionRef(item_id=21180),   # Earthstrike
      23570: ActionRef(spell_id=29602),  # Jom Gabbar (activated by spell_id, NOT item_id!)
      20130: ActionRef(spell_id=24427),  # Diamond Flask (equipment ID 20130, NOT 20131!)
  }
  ```
- Provide a single shared helper `resolve_dynamic_inventory_readiness(...)` that inspects equipped slot 13/14 item IDs + live `AvailableAction` (`legal`, `triggers_gcd`, `ready_in_ms`) so Cat, Contra, and Ours ALL read live dynamic trinket readiness and recheck after every activation (including 20s shared trinket cooldown!).

### 2. Fix Shared Action Catalogs & Chronicle Ontology (`expert_proposals.py`, `offline_wave_policy_v1.py`, `historical_named_warrior_episode_adapter_v1.py`, `chronicle_external_historical_fury_policy_v3.py`)
- `expert_proposals.py`: Add `"warrior.sweeping_strikes": ActionRef(spell_id=12292)`, `"warrior.berserker_rage": ActionRef(spell_id=18499)`, `"warrior.recklessness": ActionRef(spell_id=1719)`.
- `offline_wave_policy_v1.py` & `historical_named_warrior_episode_adapter_v1.py`:
  - Fix `warrior.sweeping_strikes` -> `LANE_OFF_GCD` (was erroneously `LANE_GCD`).
  - Fix `warrior.berserker_rage` -> `LANE_GCD` (was erroneously `LANE_OFF_GCD`).
  - Add spell-to-item mappings `26480 -> 21670` (Badge), `29602 -> 23570` (Jom Gabbar), `17546 -> 13458` (GNPP), `24427 -> 20130` (Diamond Flask), conditioned cleanly on equipped/consume evidence.
  - Keep `12723` / `26654` (Sweeping secondary hits) and `26481` / `51145` as outcome/proc events, never controllable casts.
- `chronicle_external_historical_fury_policy_v3.py`:
  - Preserve the existing 15-action v3 constant/behavior so `tests/test_chronicle_external_historical_fury_policy_v3.py` continues to pass 100%!
  - Add an explicitly versioned expanded ontology (e.g., `TRACK_A_EXPANDED_ACTION_ONTOLOGY_V4` + opt-in parameter / helper) including Sweeping Strikes (`12292`), Recklessness (`1719`), Berserker Rage (`18499`), Slayer's Crest (`28777 -> 23041`), Kiss (`28866 -> 22954`), Badge (`26480 -> 21670`), Jom Gabbar (`29602 -> 23570`), Mighty Rage Potion (`17528 -> 13442`), Quickness Potion (`45425 -> 61181`), Goblin Sapper Charge (`13241 -> 10646`), and support Track A (`21/30/0` without Bloodthirst) eligibility.

### 3. Fix P0-1 Historical Build Admission & Full-Raid-Buff Track A Builder (`exact_historical_fury_wowsims_request_v1.py`, `build_request_composer_v1.py`, `track_a_historical_build_v1.py`)
- In `exact_historical_fury_wowsims_request_v1.py`:
  - Preserve Track B DW Bloodthirst admission unchanged.
  - Add explicit Track A (`21/30/0`) admission branch requiring `original_summary == [21, 30, 0]`, `warrior.sweepingStrikes == 1`, `warrior.deathWish == 1`, two-handed main hand + observed-empty offhand (`slot 15` in 0-based 17-slot Wowsims equipment array).
  - Fix empty `consumes={}` bug: preserve controlled player `consumes` & `profession1`/`profession2` (e.g. `Engineering` for Sapper).
- In `track_a_historical_build_v1.py`:
  - Build complete, runtime-executable `o2obridge` v29 `SingleSimRequest` / `DynamicV4` / `DynamicV6` player specs directly from Dec 2026 UTK actor snapshots (such as Scout 3's `N_trash`, `N_boss`, `J_route`, `J_anomalus` with 19-slot Chronicle item/enchant arrays properly mapped to 17-slot Wowsims equipment with observed-empty offhand, exact `21/30/0` talent string + `ravagerRank`, race, full raid buffs, consumes, and Engineering profession!).
  - Explicitly record static-stats-only provenance (`coverage_warnings`) for `55127`, `55131`, `23073`, and enchant `2485` so real Dec 2026 builds execute cleanly on v29 without silently pretending passive procs exist!
  - Enforce **single authoritative armor ownership**: when native raid debuffs (`sunderArmor`, `faerieFire`, `curseOfRecklessness`) are enabled, NEVER emit conflicting `t=0` base-armor `effective_armor_events` that wipe out FF+CoR `-1145` armor; conversely, when empirical `effective_armor_events` own armor, disable native auto-debuffs so armor reduction is never double-counted!

### 4. Fix P0-2 Shared Cat/Contra Infrastructure Bugs
- **Cat permanent trinket lock (`cat_fury_full_policy_rollout_v5.py`, `cat_fury_ordered_sink_executor_v5.py`, `upper_kara_incantagos_v4_cat_binding_v1.py`)**:
  - Replace permanent `used_locators` latch with shared dynamic `resolve_dynamic_inventory_readiness(...)` from live `AvailableAction` (keeping `used_locators` strictly as diagnostic history, NOT a permanent lockout!).
  - Support typed `TRINKET_ACTIVATION_MAP` (both `item_id` and `spell_id` activations like Jom Gabbar `29602` and Diamond Flask `24427`) in `upper_kara_incantagos_v4_cat_binding_v1.py` and executors.
  - Ensure failed trinket attempts or shared 20s trinket CDs never permanently lock out the second trinket once its live `ready_in_ms == 0`.
  - Keep combat-age derivation honest (derive from actual combat start / checkpoint, preserving existing legacy default behavior where pinned legacy tests expect it).
- **Contra `last_cast_name` English-vs-Chinese mismatch, `burst_enabled`, & 2H empty offhand (`contra260817_*`, `contra_incantagos_v4_policy_binding_v1.py`)**:
  - Normalize `last_cast_name` / `last_gcd_action` at a shared canonical boundary so `"warrior.whirlwind"` / `"warrior.slam"` / `"warrior.bloodthirst"` match cleanly regardless of Chinese vs canonical English strings!
  - Distinguish **completed** casts from **canceled** casts (so a `stop_cast` canceled Slam NEVER updates `last_slam_completed_time`!).
  - Allow explicit non-default Track A burst profiles (e.g. `allow_custom_profile=True` or dedicated Track A profile path) while preserving frozen legacy default checks when `allow_custom_profile=False`.
  - Allow `offhand_name=None` ONLY when verified 2H main-hand + observed-empty offhand evidence is supplied.
- **Per-target `WORLDBOSS` vs `ELITE` classification & 17-slot preservation (`offline_route_baseline_program_v1.py`)**:
  - Stop hardcoding `ContraTargetClassificationV2.ELITE` for all targets! Bind classification per target GUID (supporting `WORLDBOSS` vs `ELITE` + Cat's boss predicate `worldboss / rareelite / max_hp > 300000 / boss name` vs Contra's `worldboss` predicate!).
  - Preserve 17-slot equipment indices instead of compacting out empty offhand slot (preventing ranged weapon from sliding into offhand!).

### 5. Exact Track A `Cat (WarriorEvil)` Policy Adapter (`o2o_dps/cat_warrior_evil_policy_v1.py`)
Faithfully implement `Cat/WarriorEvil.lua` (`MPEvilDPS()`) + `Cat/UI/Settings-WarriorEvil.lua` defaults as a clean, testable, callable Track A expert policy operating on unified visible state + live `AvailableAction` readiness:
- Explicit configurable `WarriorEvilProfileV1` (default matching `Settings-WarriorEvil.lua`: `slam_value=0.9`, `sweeping_rage_cap=50`, explicit switches for `sweeping_enabled`, `death_wish_enabled`, `recklessness_enabled`, `trinket_13_enabled`, `trinket_14_enabled`, `trinket_boss_only`, `death_wish_boss_only`, `execute_nonboss_enabled`, `hamstring_enabled`, `sunder_enabled`).
- **Sweeping Strikes & Battle Stance dance** (`WarriorEvil.lua:239-266,300-304`): when enabled, learned, ready, and AoE (`>=2` attackable targets), stop Slam if needed, switch to Battle Stance when `sweeping_cost <= rage < sweeping_rage_cap` (or pre-combat/Battle ready — accounting for actual 30-rage cost & 25-rage Tactical Mastery retention!), cast Sweeping Strikes (OFF-GCD), and return to Berserker Stance once Sweeping is active/on CD.
- **AoE & Swing Queue** (`WarriorEvil.lua:49-83,347-371`): Cleave vs Heroic Strike selection (`nearby_count > 1`, HP >= 20%, strict `rage > 15 + queue_cost + ready_ww_cost`), cancel/avoid queue below threshold.
- **Whirlwind / Execute / Stop-Cast** (`WarriorEvil.lua:383-394`): AoE WW interrupts Slam; enabled non-boss/boss Execute `<20%` interrupts Slam cleanly via `stop_cast`.
- **Slam Timing (Flurry vs non-Flurry)** (`WarriorEvil.lua:396-473`):
  - With Flurry: `< slam_value (0.9s)` -> WW then Execute; `slam_value .. 2.0s` -> add Slam at `>=15` rage; `>=2.0s` -> prioritize Slam.
  - Without Flurry: WW -> Execute -> optional Hamstring (1.4s lookahead) -> Slam when `mh_swing_remaining > 1.8s`.
- **Burst & Support**: Dynamic trinkets slot 13 then 14 (`combat_age > 3.0s`, boss/always switch, shared CD recheck), Death Wish (ON-GCD!), Recklessness (ON-GCD!), Battle Shout, Bloodrage, Berserker Rage (ON-GCD!).
- Strict `< offset` cooldown semantics matching `Cat/CatLib.lua:721-731`.

### 6. Exact Track A `Contra_new (XXKBZ_A / XXKBZ_B)` Policy Adapter (`o2o_dps/contra260817_xxkbz_policy_v1.py`)
Faithfully implement `Contra_new/Contra_Scrip_Warrior.lua` (`XXKBZ_A` single-target & `XXKBZ_B` AoE `>1` targets within 5yd) + `Contra_Macro.lua` + `Contra_Casting.lua` as a clean, testable Track A expert policy:
- Explicit configurable `ContraXXKBZProfileV1` (global `burst_enabled`, stage 1/2 triggers & boss HP thresholds, trinket/potion/Sapper permissions, Sweeping HP threshold `18000` & rage rules, set-bonus tier count).
- Mode selection: `XXKBZ_B` when `>1` attackable targets in melee/5yd range, else `XXKBZ_A`.
- **`XXKBZ_A` Boss/Dummy & Trash (`987-1131`)**:
  - Proper Slam chaining (`last_slam_completed_ms < last_mh_swing_ms`, remaining swing `> 0.7s` above 20% HP), WW after Slam or elapsed swing `< 0.3s`, distinct `2-20%` and `<= 2%` Execute branches, trash HP tiers (`>=51k`, `25-51k`, `<25k`), HS thresholds.
- **`XXKBZ_B` Sweeping, Boss & Trash (`1140-1252`)**:
  - Sweeping Strikes when ready, target max HP `>= 18k`, rage rules (`10 < rage < 60` / Battle stance / precombat; respecting v29 30-rage cost + Battle stance requirement cleanly!).
  - Stop-cast & Execute gates; Boss/Dummy WW -> Cleave (`>=47` rage with CD/cast guard or `>=67` rage) -> Slam (new swing, remaining `>0.5s`, WW CD `>0.3s`); Trash tiers (`>=38k`, `15-38k`, `<15k`, Cleave at 32/52 rage before WW).
- **2-Stage Burst (`332-408`)**: Racials, dynamic trinkets (via typed `TRINKET_ACTIVATION_MAP`), Mighty Rage Potion, Goblin Sapper Charge, Death Wish (ON-GCD!), Recklessness (ON-GCD!).
- Proper canonical `last_cast` & completed-Slam tracking (NO Chinese-vs-English mismatch, NO canceled Slam polluting completed history).

### 7. Gate 1 Capability Parity Receipt (`o2o_dps/track_a_capability_parity_receipt_v1.py`)
- Define a frozen, JSON-serializable `TrackACapabilityParityReceiptV1` and verifier `verify_track_a_capability_parity(lane_receipts)`:
  - Records for each compared policy (`Cat_WarriorEvil`, `Contra_XXKBZ`, `Ours`, `M_E+Cat`, etc.): build hash, 17-slot gear & enchant vector, talents (`21/30/0`), active trinket bindings (slot 13 & 14 + activation `ActionRef`), consumables & professions, raid buffs, armor ownership mode, per-target `WORLDBOSS`/`ELITE` classifications, burst/CD permissions (`death_wish`, `recklessness`, `sweeping`, `trinkets`, `potion`, `sapper`), and runtime dynamic readiness check count.
  - Hard-fails (`ValueError` / structured mismatch report) if ANY baseline is crippled (e.g., missing active trinket binding that another lane has, mismatched consumes/raid buffs, wrong target boss classification, disabled burst on a baseline while enabled on candidate).

---

## Mandatory Verification Before Finishing
Run ALL of the following from `/mnt/d/WOW/Interface/AddOns/BrainOfCat/.tmp/worktrees_v2/wt_p0_core` and report exact pass/fail counts + live v29 execution proof:
1. New comprehensive test suite (`tests/test_track_a_policies_and_p0_v1.py`) covering:
   - All 7 deliverables (unit tests for P0-1, P0-2, P0-4, `WarriorEvil`, `XXKBZ_A/B`, Gate 1 parity receipt catching crippled baselines & passing fair ones).
   - **LIVE `o2obridge` v29 execution tests** running BOTH `Cat (WarriorEvil)` AND `Contra_new (XXKBZ)` on a real `21/30/0` 2H build (Narcissly `N_trash` / `N_boss`) in:
     a. A 2-target AoE scenario (proving Sweeping Strikes, Battle<->Berserker stance dance, WW, Cleave, Slam, AND dynamic trinket activation + shared CD reuse execute with **0 technical invalids**!)
     b. A 1-target Boss (`WORLDBOSS`) scenario (proving `target_is_boss=True`, Slam weaving, Death Wish ON-GCD, Execute `<20%`, and Gate 1 parity receipt PASS!).
2. Existing regression suite (verify ZERO regressions!):
```bash
PYTEST_DISABLE_PLUGIN_AUTOLOAD=1 python3 -B -m pytest -p no:cacheprovider -q \
  tests/test_track_a_policies_and_p0_v1.py \
  tests/test_cat_fury_full_policy_readiness_v4.py \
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
  -k 'not test_real_v12_ and not test_real_v26_ and not test_real_bridge_'
```
3. Run `git status --short` and verify ONLY whitelisted files were modified/created.
