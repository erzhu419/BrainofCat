# Scout 2 — Phase 0 forensic report

**Verdict: Track A is not ready for a fair benchmark.** Both Python adapters implement earlier Fury rotations. Neither implements the complete `WarriorEvil` / `XXKBZ` policy. The D15 working tree contains both principal mechanism repairs, but full native regression remains unverified.

**Inspection status:** Strictly read-only. No files modified. Successfully collected 353 targeted tests, including a focused selection of 314 tests. No tests or native simulations executed.

**Citation convention:** Python implementation filenames below are relative to `o2o-dps/o2o_dps/`, tests and scripts relative to `o2o-dps/`. Lua paths are relative to the workspace root.

---

## P0-1 — Historical Track A build admission

| Finding | Exact evidence | Minimal fix |
|---|---|---|
| Mandatory Bloodthirst | `exact_historical_fury_wowsims_request_v1.py:59-63` | Admit a separately validated `21/30/0` Warrior with Sweeping Strikes, Death Wish, 2H weapon and no Bloodthirst. Preserve Track B admission. |
| Empty consumables | `exact_historical_fury_wowsims_request_v1.py:64-70` | Supply explicit consumables with provenance. |
| Incomplete raid environment | `exact_historical_fury_wowsims_request_v1.py:71-90` | Compose individual, party, raid buffs and debuffs explicitly. The implementation copies the controlled template, whose default buffs/debuffs are empty in `configs/wowsims/fury_warrior_clean_dual.json:83-87`. |
| Offhand assumption | `scripts/development_exact_historical_fury_request_v1.py:50-58`, `offline_route_baseline_program_v1.py:514-517,552-554` | Preserve equipment slot indexes. The compact name list drops empty slots, potentially assigning the ranged weapon to the offhand. |
| Secondary Bloodthirst gate | `development_historical_build_wave_case_v1.py:123-143` | Provide an explicit Track A path if reusing this development case builder. |

**Important correction:** The exact request module itself contains no mandatory equipped-offhand check. The shared composer already distinguishes observed-empty from missing equipment in `build_request_composer_v1.py:528-564`. The historical catalog validates 2H plus observed-empty offhand in `historical_build_catalog_v1.py:675-698`.

However, both Contra constructors reject an absent offhand name through membership validation:

- `contra260817_incantagos_v4_reactive_session_v1.py:47-53`
- `contra_incantagos_v4_policy_binding_v1.py:182-188`

Allow `None` only with verified 2H and observed-empty offhand evidence.

**Acceptance:** Produce an admitted 17-slot equipment request with slot index 15 empty, correct talent ranks, zero Bloodthirst capability, explicit environment configuration and unchanged dual-wield fixture.

---

## P0-2 — Cat/Contra fairness and wiring

### 2.1 Cat permanent trinket lock — confirmed

`cat_fury_full_policy_rollout_v5.py`:

- **78-82** — combat elapsed offset defaults to 10 seconds. Both trinkets default unsupported, with one second remaining.
- **239-250** — constructs the used-locator set and suppresses previously attempted inventory items.
- **257-271** — `inventory:13` and `inventory:14` receive a permanent minimum cooldown of 1 second after appearing in `used_locators`.

`cat_fury_ordered_sink_executor_v5.py:367-395` appends the locator **before** checking binding or native acceptance. Consequently, failed attempts also latch the slot. Reset occurs only through `reset_sidecar()` at lines 250-254.

The policy requires exactly zero cooldown and combat age greater than three seconds in `cat_fury_full_policy_readiness_v4.py:660-679`.

**Existing correct implementation:** `upper_kara_incantagos_v4_cat_binding_v1.py:552-571` derives readiness from the equipped item ID, current `AvailableAction.legal`, `triggers_gcd` and `ready_in_ms`.

**D15 nuance:** Its native inventory path already uses this dynamic implementation.

- `scripts/development_offline_route_d15_campaign_v1.py:43-46`
- `offline_route_baseline_program_v1.py:587-629`
- `upper_kara_imported_incumbent_program_v1.py:375-381,502-523`

Only item IDs `23041` and `22954` are explicitly bound. The original named freezer remains unbound.

**Fix:** Extract the dynamic readiness mapping into one shared helper. Retain attempt history for diagnostics. Recheck native readiness immediately before each item execution, including shared cooldown effects. Derive combat age from the actual start/checkpoint.

The existing three-second regression explicitly overrides the default offset to zero in `tests/test_offline_route_baseline_program_v1.py:239-245,339-345`.

### 2.2 Boss classification — confirmed

`offline_route_baseline_program_v1.py:532-547` sets every target to `ContraTargetClassificationV2.ELITE` at **line 535**.

This propagates into `fury_full_policy_rollout_v2.py:1450-1459`, where only `WORLDBOSS` produces `target_is_boss=True`.

The two Lua experts have different source predicates:

| Expert | Actual boss predicate | Source |
|---|---|---|
| Cat | `worldboss`, `rareelite`, maximum HP >300,000, or specified boss names | `Cat/CatImmuneLib.lua:183-207` |
| Contra_new | `worldboss` only | `Contra_new/Contra_Lib.lua:820-829` |

**Fix:** Bind classification per target GUID with evidence, using the existing `WORLDBOSS` enum for bosses. Preserve each expert's separate predicate and explicit training-dummy handling.

### 2.3 Contra burst configuration — confirmed

`contra260817_fury_full_policy_v3.py:502-527` sets `burst_enabled=False` at **line 511**.

This agrees with fresh initialization in `Contra_new/Contra_Onlogin.lua:336`. It does not establish the actual player's saved configuration.

Further restrictions:

- `contra260817_external_press_pilot_v1.py:121-125` rejects non-default profiles.
- `contra260817_fury_full_policy_rollout_v4.py:867-872` rejects non-default profiles.
- `offline_route_baseline_program_v1.py:190-198,242-248` freezes and restores the default profile.

The default burst stages require the `强效怒气` trigger buff, even after enabling the global switch. See `contra260817_fury_full_policy_v3.py:482-499,1394-1425`.

**Fix:** Freeze a separately identified Track A profile containing global burst, both stages, manual trigger conditions, automatic boss HP thresholds, item permissions and Sweeping options. Record these in Gate 1.

### 2.4 Contra last-cast representation — confirmed

The complete mismatch chain is:

| Stage | Evidence |
|---|---|
| Canonical keys `warrior.whirlwind`, `warrior.slam` | `fury_expert_adapters.py:31-34` |
| Localized sinks converted to canonical accepted keys | `contra260817_fury_ordered_sink_executor_v4.py:123-136,425-432` |
| Accepted key copied to `last_gcd_action` | `contra260817_external_press_pilot_v1.py:195-210` |
| Forwarded unchanged | `contra260817_fury_full_policy_rollout_v4.py:280-286` |
| Assigned to `last_cast_name` | `fury_full_policy_rollout_v2.py:1468-1471` |
| Compared against `"嗜血"`, `"旋风斩"`, `"猛击"` | `contra260817_fury_full_policy_v3.py:1631-1638,1660-1663` |

The route controller independently commits accepted history at `offline_route_baseline_program_v1.py:335-344,393-405,476-488`.

**Fix:** Normalize to canonical action IDs at a shared Contra boundary. Maintain separate proposed, accepted and completed-cast histories. Track actual last Slam and mainhand timestamps.

Lua updates these from self `UNIT_CASTEVENT` events in `Contra_new/Contra_Casting.lua:323-341,431-450`. A cancelled Slam must not become a completed Slam.

---

## P0-3 — Shared cooldown planning and continuous replay

### Potion isolation — confirmed in two defaults

| File | Lines |
|---|---|
| `raid_cooldown_schedule_v1.py` | **470**, 479-482 |
| `upper_kara_burst_route_train_eval_v1.py` | **502**, 517-519 |

Both default to `boss_independent_groups=("combat_potion",)`.

`raid_cooldown_schedule_v1.py:686-711` creates an isolated boss clock that bypasses the incoming shared clock and leaves subsequent shared availability unchanged.

**Fix both defaults to `()`**. Keep explicitly requested isolation available for sensitivity experiments.

Existing regression `tests/test_raid_cooldown_schedule_v1.py:104-115` explicitly requires the old behavior and must be revised.

### Frozen replay prevents online rescheduling

`continuous_route_replay_v1.py`:

| Lines | Restriction |
|---|---|
| 625-666 | Constructs exact candidate resource identities and time windows from frozen assignments. |
| 904-920 | Executes the frozen action schedule. |
| 931-934, 950-956 | Checks accepted uses per encounter and across the whole route. |
| **1177-1199** | Requires exact ordered identity equality and corresponding frozen time windows. |
| 1442-1448, 1463-1482 | Revalidates encounter order and cooldown sequences during held-out evaluation. |

**Fix:** Introduce an explicit online scheduling mode alongside frozen replay. Validate accepted actions against resource ownership, native readiness, shared cooldown clocks, quantity budgets and causal decision-time evidence. Record planned versus realized uses.

Retain native cooldown-start verification at `706-742`, encounter continuity and state witnesses. Preserve strict frozen replay for reproducing historical results.

---

## P0-4 — Chronicle action ontology omissions

`chronicle_external_historical_fury_policy_v3.py:67-93` defines exactly 15 actions. Sweeping Strikes, Recklessness, active trinkets, potions and Sapper are absent.

Unknown START/FAIL events become out-of-ontology and unknown GO events unresolved at `146-171`. Nondecision labels are subsequently excluded at `565-582`.

**Existing reusable mappings** are available in `offline_wave_policy_v1.py:130-150,182-208,456-499`.

| Action | Observed spell/effect ID | Native action |
|---|---:|---|
| Sweeping Strikes | 12292 | Spell 12292 |
| Recklessness | 1719 | Spell 1719 |
| Berserker Rage | 18499 | Spell 18499 |
| Slayer's Crest | 28777 | Item 23041 |
| Kiss of the Spider | 28866 | Item 22954 |
| Mighty Rage Potion | 17528 | Item 13442 |
| Quickness Potion | 45425 | Item 61181 |
| Goblin Sapper Charge | 13241 | Item 10646 |

**Fix:** Introduce a versioned expanded ontology using these mappings, exact equipped-item evidence and native action availability. Preserve START/GO pairing, failure exclusion and proc/result separation. Audit the Fury-only eligibility filter at `chronicle_external_historical_fury_policy_v3.py:694-706` against actual Track A actors.

The existing test explicitly asserts 15 entries at `tests/test_chronicle_external_historical_fury_policy_v3.py:138-150`. Preserve historical diagnostic results under their original schema.

---

## P0-5 — Native action-lane consistency and regression closure

The request explicitly numbers four bug groups. I use P0-5 for the D15/native action-lane regression gate in `workflow/ROADMAP.md:78-84`.

**Additional blocking inconsistency discovered:**

| Action | Existing Python classification | Native Go source |
|---|---|---|
| Death Wish | Contra off-GCD | GCD, `wowsims-turtle/sim/warrior/talents.go:493-507` |
| Recklessness | Contra off-GCD | GCD, `wowsims-turtle/sim/warrior/recklessness.go:33-44` |
| Berserker Rage | Contra and legacy offline off-GCD | GCD, `wowsims-turtle/sim/warrior/berserker_rage.go:42-48` |
| Sweeping Strikes | Legacy offline GCD | Battle stance, 30 base rage, 30s cooldown, no configured GCD, `wowsims-turtle/sim/warrior/sweeping_strikes.go:82-104` |

Python evidence: `contra260817_fury_full_policy_v3.py:195-205`, `offline_wave_policy_v1.py:154-167`.

The native bridge derives `TriggersGCD` directly from `spell.DefaultCast.GCD > 0` in `wowsims-turtle/sim/o2o/environment.go:493-516`.

**This conflicts with the roadmap's Sweeping GCD assumption** at `workflow/ROADMAP.md:46`. Verify the actual v29 action surface before freezing the Track A contract.

The current Contra executor rejects these discrepancies at `contra260817_fury_ordered_sink_executor_v4.py:637-651`.

**Fix:** Build a shared, versioned native capability registry. Preserve Lua attempts separately from native acceptance. Require Gate 1 receipts for learned spells, equipment, item bindings, action channels, cooldowns and execution outcomes.

---

## Track A Cat/Contra Parity Delta

### Cat — `MPEvilDPS()`

The existing Python contract explicitly binds `MPFuryDPS()` profile 1 in `cat_fury_full_policy_readiness_v4.py:284-312`. Sweeping, Death Wish and Recklessness are disabled at `351-358`.

The active route instantiates this adapter in `upper_kara_incantagos_v4_cat_binding_v1.py:498-505`.

| Mechanism | Exact WarriorEvil behavior | Required delta |
|---|---|---|
| AoE and queue | `Cat/WarriorEvil.lua:49-83,347-371` | Preserve `Once==0`, nearby count >1, Cleave/HS selection, HP ≥20%, strict rage > `15 + queue cost + ready WW cost`. Existing Python largely matches at `cat_fury_full_policy_readiness_v4.py:799-825`. |
| Sweeping | `Cat/WarriorEvil.lua:239-266,300-304` | When enabled, learned, ready and AoE, stop Slam and switch to Battle if cost ≤ rage < configured cap. Preserve `waitHS`, cast Sweeping in Battle, then return to Berserker. |
| Whirlwind / Execute | `Cat/WarriorEvil.lua:383-394` | AoE WW interrupts Slam first. Enabled non-boss Execute below 20% also interrupts Slam. Existing Python approximates both at `916-934`. |
| Slam with Flurry | `Cat/WarriorEvil.lua:396-435` | Below `Slam_Value`, WW then Execute. Between threshold and 2s, add Slam at ≥15 rage. At ≥2s, prioritize Slam. |
| Slam without Flurry | `Cat/WarriorEvil.lua:439-473` | WW → Execute → optional Hamstring with 1.4s lookahead → Slam when MH remaining >1.8s. Python uses >2s at `cat_fury_full_policy_readiness_v4.py:995-1005`. |
| Burst | `Cat/WarriorEvil.lua:115-133,174-186` | Ordered slots 13 then 14 after >3s, independent boss switches, Death Wish talent/rage/boss checks, Recklessness readiness. |
| Support | `Cat/WarriorEvil.lua:198-218,269-343` | Preserve Overpower stance waits, optional Charge/Intercept, Shout, Bloodrage and configurable Sunder behavior. |

**Configuration matters.** `Cat/UI/Settings-WarriorEvil.lua:479-519` resets Slam timing to **0.9s**, Sweeping cap to 50, both trinkets enabled, Sweeping/DW/Reck disabled. The current Python profile uses approximately 1.5s in `fury_expert_adapters.py:115-125`.

Lua uses strict cooldown `< offset` in `Cat/CatLib.lua:721-731`. Python uses `<=` at `fury_expert_adapters.py:106-107`.

Lua also derives talent and set-dependent costs in `Cat/CatEvent-Warrior.lua:45-59,569-591,598-628`. Current Python fixes several costs and combat assumptions in `fury_expert_guided_search_v1.py:151-192`.

**Recommendation:** Implement a separately versioned Evil adapter and profile. Preserve the SHA-pinned legacy source contract at `cat_fury_full_policy_rollout_v5.py:59-64,181-194`.

### Contra_new — `XXKBZ_A/B`

The Python adapter supports only `SSKBZ_A/B` and `SCKBZ_A/B`, explicitly documented in `contra260817_fury_full_policy_v3.py:647-660,672-688`.

Lua identifies 邪修 through talent positions `(1,13)` and `(2,12)` in `Contra_new/Contra_Onlogin.lua:186-193`. `/contra c` selects B for more than one attackable target within five yards, otherwise A, in `Contra_new/Contra_Macro.lua:221-245,278-284`.

| Mechanism | Exact Lua behavior in `Contra_new/Contra_Scrip_Warrior.lua` |
|---|---|
| Common prelude | `975-985,1133-1162` — attack, interrupt, burst, support, survival, stance and Sunder return. |
| A boss/dummy | `987-1056` — no explicit Sweeping. HS thresholds depend on set count and WW cooldown. WW chains after Slam or elapsed swing <0.3s. Slam requires `LastSlamTime < AttackTime` and remaining swing >0.7s above 20%. Distinct 2–20% and ≤2% Execute branches. |
| A trash | `1059-1131` — separate ≥51k, 25–51k and <25k HP branches with different HS, Slam, WW and stop-cast rules. |
| B Sweeping | `1140-1158` — configurable ≥18k maximum HP, ready, rage >9, then precombat, nonboss Battle stance, or nonboss in-combat `10 < rage < 60` with HP >20%. No explicit Battle stance cast here. |
| B boss/dummy | `1164-1207` — stop-cast and Execute gates, then WW → Cleave at ≥47 rage with cooldown/cast-time guard or ≥67 rage → Slam when a new swing occurred, remaining >0.5s and WW cooldown >0.3s. |
| B trash | `1209-1252` — ≥38k, 15–38k, <15k tiers. Larger tiers use 32/52 rage Cleave rules before WW. Slam conditions differ by tier. |
| Burst | `332-361,371-408` — two stages with separate manual-buff and automatic boss-HP gates, racials, trinkets, potions and Sapper. |

The ordinary Arms implementation starts at `1458,1606` and contains Mortal Strike logic. It is a separate specialization.

**Required adapter changes:**

1. Add explicit `XXKBZ` talent routing using semantic talents and actual weapon slots. Current routing infers talent exclusively from weapon mode in `contra260817_fury_full_policy_rollout_v4.py:333-344`.
2. Supply dynamic buffs, cooldowns, Sunder stacks, per-target range, cast time and swing history. Current frozen inputs are visible at `contra260817_fury_full_policy_rollout_v4.py:90-104,343-366`.
3. Preserve independent Lua attempts and their order. `upper_kara_imported_incumbent_program_v1.py:502-523,582-612` supports inventory-slot items only, rejects duplicate queue sinks and stops at the first legal GCD.
4. Preserve native queue semantics. `wowsims-turtle/sim/o2o/post_gcd_queue_test.go:11-35,37-58` explicitly differentiates rejected WW→Cleave from accepted pre-WW queueing.
5. Support exact named consumable bindings and route-owned GCDs. The existing route controller raises on a route-owned terminal action at `offline_route_baseline_program_v1.py:352-361`.

**Parity assessment:** Cat has reusable rotation structure. Contra has reusable macro dispatch, support and burst scaffolding. Both require new Track A policy implementations before a defensible parity claim.

---

## D15 & wave69 Root Cause

### Historical evidence

`docs/summaries_d12_d15/d15-wave-search-g1-v1.performance.summary.json:7-10,27-30,92-110`

| Metric | Count |
|---|---:|
| Entire G1 evaluated lanes | 33,536 |
| Technical invalids | 1,589 |
| HP synchronization failures | 1,237 |
| Off-GCD/GCD failures | 352 |
| wave69 / 35-rage invalid lanes | 608 |
| wave69 / 35-rage Contra_new invalid seeds | **32/32** |
| Same scene Cat / deployed Contra invalid seeds | 0 / 0 |
| Same scene GCD failures | 0 |

### Exact failure mechanism

1. The controlled start has 35 rage, Berserker stance, 700ms pending GCD and 1200ms Bloodthirst cooldown. `scripts/development_offline_route_d15_environment_smoke_v1.py:39-43`.
2. The historical dual-wield Contra multi-target branch attempts Whirlwind before Cleave. `contra260817_fury_full_policy_v3.py:933-934,1592-1601`.
3. Native Whirlwind applies damage to multiple attackable targets. `wowsims-turtle/sim/warrior/whirlwind.go:10,26-31,45-55`.
4. The previous adapter passed the explicit GUID but did not introduce the side target before applying damage. Nested Git HEAD `3926852`, `responsive_team_bridge_adapter_v1.py:711-744`.
5. The teammate model accepts only introduced GUIDs. An unintroduced requested GUID falls back through `STAY_ALIVE` to the current target. `chronicle_external_teammate_response_model_v1.py:2036-2044,2147-2161,2232-2255`.
6. Both collateral hits were charged to the primary target, producing the strict per-target HP mismatch at `responsive_team_bridge_adapter_v1.py:1779-1783`.

The archived investigation explicitly confirms this mechanism and reports a successful replay of one previously failing seed in `docs/codex_history/规划_Cat2_Offline_Sim_项目_完整对话记录.md:18577-18593`.

### Working-tree repair status

| Repair | Status | Evidence |
|---|---|---|
| Exact AoE side-target introduction | **Present, tracked modification** | `responsive_team_bridge_adapter_v1.py:1078-1099,1109-1130` introduces the receipt GUID before applying damage and verifies the resulting GUID and amount. |
| Miss/zero damage handling | **Present** | `responsive_team_bridge_adapter_v1.py:1049-1056,1080-1096` skips zero damage except confirmed Sunder GO, which requires live attackability before introduction. |
| Locked target protection | **Present upstream in native code** | `wowsims-turtle/sim/core/environment.go:297-306`, `sim/core/target.go:250-255,341-350` exclude locked targets from selection and damage. Positive-damage Python receipts trust native enforcement. |
| Berserker Rage 18499 | **Present, untracked source and tests** | `offline_route_d15_source_pool_v1.py:33-51,104-110,433-459,475-509` realigns new and existing pools into finite GCD blocks while preserving donor tails. |
| Original campaign preservation | **Present** | `scripts/development_offline_route_d15_mechanism_repair_v1.py:31-65` reuses original inputs, baselines and selection pairs. |

The older general ontology still marks 18499 off-GCD at `offline_wave_policy_v1.py:167`. The resulting rejection is explicit in `causal_action_program_v1.py:2094-2097`.

**Native closure remains open.** The summary still reports `ready_to_launch=false` at lines 243-245. No completed corrected 32-seed result was located.

### Gate 0 required native regressions

The six targeted cases are specified in `docs/reviews/20261215_1600_systematic_plan_gpt63_astra_pro_review.md:1782-1797`.

1. Early Whirlwind against historically unintroduced, currently attackable side targets.
2. Whirlwind against genuinely locked side targets.
3. Berserker Rage consuming GCD.
4. Primary-target death with conserved side-target damage and clear state.
5. Both trinkets attempted in one press, shared cooldown and subsequent reuse.
6. Continuous transitions with high, low and predecessor-carried rage.

Add the original wave69/35 Contra_new 32-pair panel using `scripts/development_offline_route_d15_campaign_v1.py:29-36`, plus one Track A native smoke.

---

## Fast unit-test baseline

**Verified collection:** 314 selected from 325 tests across 26 files, with 11 binary-dependent tests deselected.

Reproduce from `o2o-dps/`:

```bash
PYTEST_DISABLE_PLUGIN_AUTOLOAD=1 python3 -B -m pytest \
  --collect-only -s --assert=plain -p no:cacheprovider -q \
  tests/test_offline_route_d15_*.py \
  tests/test_development_offline_route_d15_*.py \
  tests/test_{cat_fury_full_policy_readiness_v4,cat_fury_full_policy_rollout_v5,cat_fury_ordered_sink_executor_v5}.py \
  tests/test_{contra260817_fury_full_policy_v3,contra260817_fury_full_policy_rollout_v4,contra260817_external_press_pilot_v1}.py \
  tests/test_{upper_kara_incantagos_v4_cat_binding_v1,contra260817_incantagos_v4_reactive_session_v1}.py \
  tests/test_{raid_cooldown_schedule_v1,continuous_route_replay_v1,upper_kara_burst_route_train_eval_v1}.py \
  tests/test_{offline_route_baseline_program_v1,responsive_team_bridge_adapter_v1,chronicle_external_historical_fury_policy_v3}.py \
  -k 'not test_real_v12_ and not test_real_v26_ and not test_real_bridge_'
```

High-value regression anchors:

| Test file | Lines |
|---|---|
| `tests/test_responsive_team_bridge_adapter_v1.py` | 969-1050, 1086 |
| `tests/test_offline_route_d15_source_pool_v1.py` | 129-179 |
| `tests/test_offline_route_d15_start_state_v1.py` | 22-65, 91-117 |
| `tests/test_development_offline_route_d15_mechanism_repair_v1.py` | 7-34 |
| `tests/test_offline_route_baseline_program_v1.py` | 107-147, 271-348, 390-415 |
| `tests/test_cat_fury_full_policy_rollout_v5.py` | 98, 145, 254 |
| `tests/test_contra260817_fury_full_policy_v3.py` | 452, 493 |
| `tests/test_raid_cooldown_schedule_v1.py` | 91-117, 145, 247 |
| `tests/test_continuous_route_replay_v1.py` | 423, 646-713 |

The broader 353-test collection additionally includes the exact historical request and three Phase 2 engine test files.

**Collection establishes discoverability only.** The archived 111 passing regressions are historical evidence.

---

## Phase 2 reusable engines

### `cat_external_press_action_teacher_v1.py`

- Accepts a development wave case, bridge factory, physical press period and state budget. Runs fresh same-seed whole-wave branches with exact prefix verification. `684-725,769-805`.
- Emits action opportunities, acceptance receipts and paired effective-damage labels. `807-869`.
- **Reuse:** Strongest teacher foundation. Parameterize the hardcoded Cat adapter, upgrade the default v19 bridge, add Track A observations and route-level reward support. `64-84,701-706`.

### `cat_action_branch_search_v1.py`

- Supports five interventions: suppress queue, add HS, BT→WW, WW→BT and defer GCD. `42-51,71-103`.
- Changes exactly one visited decision, resumes Cat, verifies accepted prefixes and reports terminal deltas. `150-171,292-342,375-417`.
- **Reuse:** Retain replay verification. Replace BT-specific interventions with build-legal Slam, Sweeping, Cleave, Execute, retarget and pooling alternatives. Add multi-press options separately.

### `factored_sparse_guard_learner_v2.py`

- Consumes matched case/teacher pairs with strict accepted single-intervention labels and complete opportunity inventories. `97-175`.
- Enumerates depth-one/two guards, applies three-fold seed-blocked stability and positive lower-confidence-bound gates, then returns a bounded shortlist. `178-193,307-322,556-639`.
- **Reuse:** Preserve the statistics and abstention machinery. Generalize permanent Cat fallback to the selected exact expert and extend the feature/branch contracts for Track A.

---

## `addon/Runtime.lua` audit

### Per-decision scanning

`addon/Runtime.lua:261-310` scans slots **1–172** through `GetActionText`, probing matching queue abilities with `IsCurrentAction`. It returns `KEEP` only when both HS and Cleave are observable.

`BuildState()` invokes this at `760-785`.

**Phase 3 fix:** Cache recognized slot identities, invalidate on action-bar changes, and retain the existing unknown-state semantics.

### Current state export

`addon/Runtime.lua:836-894`, copied into logs at `392-444`.

- Player identity, level, combat, health, power, rage, energy, mana and GCD.
- `bloodrageCooldown`, `bloodthirstCooldown`, `whirlwindCooldown`, `mainHandSwingRemaining`, `queuedSwing` and corresponding known flags.
- Target GUID, name, level, classification, attackability, death/combat, health, HP percentage, boss flag, melee/AoE distances and buff counts.
- Nearby enemy count and known flag, checkpoint session/pull IDs.

Missing from the main decision snapshot are explicit stance, Slam cast timing/history, Flurry state and duration, Sweeping stacks/CD, DW/Reck readiness, trinket readiness, target maximum HP and per-field observation age.

`addon/ShadowCheckpoint.lua:176-219` separately captures some stance, aura and timer evidence.

### Shadow logging

- `addon/Runtime.lua:12-24,1098-1135,1159-1228` — 200-entry decision ring, pending-sample coalescing, separate active policy, expert actual, candidate shadow and observed outcome blocks.
- `addon/Runtime.lua:2451-2485`, `addon/CalibrationLogger.lua:1144-1145,1643-1644` — typed event attribution.
- `addon/Cat2ZeroConfigBridge.lua:215-257`, `addon/ShadowPairExport.lua:206` — confirmed causal pair export with smoke-count filtering.
- `addon/ExpertTrace.lua:21-32,571-608` — already wraps `MPEvilDPS`, but concrete Contra policy markers omit `Contra_XXKBZ_A/B`.

The present export is filtered and coalesced. Continuous Track A telemetry requires a separate event stream.

---

## Recommended File Whitelist for Phase 0.2 Codex Implementation

### Existing implementation files

All relative to `o2o-dps/o2o_dps/`.

| Scope | Files |
|---|---|
| Build composition | `exact_historical_fury_wowsims_request_v1.py`, `development_historical_build_wave_case_v1.py` |
| Baseline wiring | `offline_route_baseline_program_v1.py`, `upper_kara_imported_incumbent_program_v1.py` |
| Cat readiness | `cat_fury_full_policy_rollout_v5.py`, `cat_fury_ordered_sink_executor_v5.py`, `upper_kara_incantagos_v4_cat_binding_v1.py` |
| Contra integration | `contra260817_fury_full_policy_v3.py`, `contra260817_fury_full_policy_rollout_v4.py`, `contra260817_fury_ordered_sink_executor_v4.py`, `contra260817_external_press_pilot_v1.py`, `contra260817_incantagos_v4_reactive_session_v1.py`, `contra_incantagos_v4_policy_binding_v1.py` |
| Macro planning | `raid_cooldown_schedule_v1.py`, `upper_kara_burst_route_train_eval_v1.py`, `continuous_route_replay_v1.py` |
| Historical actions | `chronicle_external_historical_fury_policy_v3.py`, `offline_wave_policy_v1.py` |
| D15 preservation and verification | `responsive_team_bridge_adapter_v1.py`, `offline_route_d15_source_pool_v1.py` |

Also allow `scripts/development_exact_historical_fury_request_v1.py`, the D15 mechanism-repair and native-seed scripts, and corresponding targeted test files.

### Recommended new modules

```text
track_a_historical_build_v1.py
track_a_native_capabilities_v1.py
cat_warrior_evil_policy_v1.py
contra260817_xxkbz_policy_v1.py
track_a_baseline_binding_v1.py
track_a_capability_parity_receipt_v1.py
track_a_native_regression_v1.py
```

Keep the Lua expert references, generated policies, historical results and SHA-pinned legacy Cat v2–v4 implementation unchanged. Reserve the three Phase 2 engines and addon runtime changes for their scheduled phases.

**Implementation priority:** Historical admission → native action capability verification → exact Evil/XXKBZ adapters → shared readiness and classification → planner/replay corrections → D15 native regression → Gate 1 parity receipt.

**Release criterion:** No Track A benchmark claim until both experts have verified build-legal action coverage, explicit configuration, matched native execution conditions and zero unexplained technical invalids on the regression panel.