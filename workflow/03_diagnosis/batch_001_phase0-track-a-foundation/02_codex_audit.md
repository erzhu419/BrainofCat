# VERDICT: NEEDS_FIX

**Block Phase 1 scored comparisons until the P0 issues are resolved.**

The merged commit contains substantial working infrastructure, including genuine native v29 regression coverage. However, Gate 1 can certify materially unequal baselines, the Cat adapter diverges from Lua in combat-relevant branches, and continuous replay can accept cooldown decisions against the wrong encounter.

I found **no evidence of intentional cheating or fabricated native test results**. The problems are implementation defects and insufficient enforcement of the fairness contract.

## Audit scope and execution

| Check | Result |
|---|---|
| Branch and HEAD | `brainofcat/v2-phase0` at `b81cea4` |
| Diff | `8747034..b81cea4`, 33 files |
| Targeted regression tests | **153 passed** across two runs |
| Native Gate 0 | **8/8 passed** |
| Wave69 original seed pairs | **32/32 valid**, zero reported HP synchronization errors |
| Linux v29 binary | SHA-256 matches pinned value |
| Read-only compliance | No repository files modified |

The governing requirements are `workflow/ROADMAP.md:12-24,45-54,82-94`.

**Citation convention:** Python filenames below are relative to `o2o-dps/o2o_dps/` unless another directory is specified. `MVP.json` denotes `o2o-dps/configs/track_a/mvp_scenarios_dec2026_v1.json`. `Scout3` denotes `workflow/03_diagnosis/batch_001_phase0-track-a-foundation/scouts/scout_3_report.md`. Go paths are relative to `wowsims-turtle/sim/`.

---

# P0_ISSUES

## P0-01 — Gate 1 accepts crippled baselines

**Severity — Critical fairness violation. Reproduced.**

`TrackACapabilityParityReceiptV1.from_build()` accepts caller-supplied permissions, classifications and readiness counts. Actual adapter bindings are optional. Its build digest covers the raid configuration and excludes the encounter and dynamic armor timeline.

The permission representations also discard important distinctions.

- Cat combines both active trinket permissions into one `all()` boolean and omits boss-only restrictions.
- Contra unions permissions across enabled stages. An unknown, unreachable trigger buff still qualifies as an enabled stage.
- Every visible-state observation increments the readiness counter, regardless of whether the policy can actually activate the equipped trinket.
- Classifications are checked for count and valid enum values without binding them to an authoritative GUID registry.

**Evidence**

- `track_a_capability_parity_receipt_v1.py:81-133,152-179,182-207`
- `cat_warrior_evil_policy_v1.py:52-61,68-80`
- `contra260817_xxkbz_policy_v1.py:53-78,112-134`
- `track_a_native_capabilities_v1.py:242-246,290-318`
- `offline_route_baseline_program_v1.py:574-600`

**Independent counterexamples**

| Comparison | Gate 1 result |
|---|---|
| Cat permits only slot 13 versus only slot 14 | PASS |
| Boss-only trinkets versus unrestricted trinkets on an elite | PASS |
| Different target base armor, producing 605 versus 2,605 effective armor | PASS |
| Cat versus Contra with `burst_enabled=True` and an unreachable `not_a_buff` stage | PASS |

In the last native seed-19 probe, Contra observed slot 13 ready 208 times and used no burst resources. Cat used its potion, Sapper, Death Wish, Recklessness and Crest.

The existing negative tests correctly reject explicitly reported differences in consumes, buffs, classifications and bindings. They do not establish that the receipt reflects actual execution. See `tests/test_track_a_policies_and_p0_v1.py:514-544,625-645`.

**Minimal fix**

1. Generate receipts from the loaded native session and bound policy profile.
2. Record permissions per slot and resource, including restrictions, stage triggers and macro ownership.
3. Reject unknown triggers and missing or unreachable activation bindings.
4. Bind GUID, index, classification, name and maximum HP to the authoritative scenario registry.
5. Hash the complete encounter and dynamic environment alongside the raid.
6. Record per-resource readiness and eligibility evidence. Different legitimate policy decisions must remain permissible.

## P0-02 — Paired route scoring bypasses Gate 1

**Severity — Critical fairness violation. Reproduced.**

The paired evaluator checks route identity, seed separation, individual replay validity and dynamic configuration equality. It does not require verified capability receipts or identical initial resource inventories and historical cooldowns.

I obtained `COMPLETE` paired results where one lane had one Mighty Rage Potion and the other had zero. I also reproduced unequal availability by giving only the baseline a preceding `17528` activation at `-40000 ms`.

**Evidence**

- `continuous_route_replay_v1.py:242-248,1138-1151`
- `continuous_route_replay_v1.py:1738-1756,1763-1781,1826-1836`

**Minimal fix**

Require a verified Gate 1 receipt for every scored lane. Include canonical cooldown bindings, initial stock, permissions, prior activation offsets and initial remaining clocks. Reject missing or unequal evidence before computing damage deltas, in both replay modes.

## P0-03 — Cat incorrectly interrupts boss Slams and cancels swing queues

**Severity — High, baseline fidelity regression. Reproduced.**

The original Lua interrupts Slam for the special early **non-boss** Execute branch. Its ordinary Execute branches do not require `ExecuteWithoutMonster`.

Python combines these decisions into one predicate. It interrupts Slam on solo bosses below 20% HP and suppresses ordinary non-boss Execute when the special option is disabled.

A native `N_boss`, 90,000 HP, seed-19 run canceled four Slams during Execute phase. One started at 39,400 ms and was canceled at 39,600 ms.

The Python queue logic also cancels a queued attack solely because target HP falls below 20% or the preferred strike changes. I confirmed that the regression test requires cancellation at **100 rage**. Lua's cancellation is commented out, and the roadmap permits cancellation strictly for low-rage protection.

**Evidence**

- `Cat/WarriorEvil.lua:347-371,383-394,396-446`
- `cat_warrior_evil_policy_v1.py:107,116-119,155-182`
- `tests/test_track_a_policies_and_p0_v1.py:385-392,407-413`
- `workflow/ROADMAP.md:22`

The local implementation harness explicitly requested some of these divergent behaviors in `workflow/03_diagnosis/batch_001_phase0-track-a-foundation/harness_a_core_policies.md:123-125`. I used the original Lua as the fidelity authority, as requested.

**Minimal fix**

Separate ordinary Execute eligibility from early non-boss interruption. Preserve the Lua WW and Flurry ordering. Restrict queue cancellation to a documented low-rage protection condition. Replace the contradictory tests with boss/non-boss, option-enabled/disabled, 19.9%/20% and high-rage queue cases.

## P0-04 — Equipment-dependent Cleave, HS and WW thresholds are wrong

**Severity — High, asymmetric baseline degradation.**

Cat's Lua maintains a Cleave decision cost of 20. Its Ravager adjustment is commented out. Three Brotherhood pieces reduce its HS and WW decision costs by five.

Python derives Cleave cost as 17, derives HS only from the talent string, and leaves WW at 25.

For example, with WW unavailable, Python queues Cleave at 33 rage. Original Cat requires strictly more than 35.

Contra implements the correct three-piece HS threshold formulas, but its profile defaults `set_bonus_count` to zero. The native session does not derive the count from equipment. Both `N_trash` and `J_route` contain the relevant three-piece combination.

**Evidence**

- `Cat/CatEvent-Warrior.lua:57-61,614-628,650-653`
- `Cat/WarriorEvil.lua:72-83,347-366`
- `Contra_new/Contra_Onlogin.lua:161-168`
- `Contra_new/Contra_Scrip_Warrior.lua:999-1009`
- `track_a_native_capabilities_v1.py:161-163,250-253,327`
- `contra260817_xxkbz_policy_v1.py:98,224-227`
- `track_a_historical_build_v1.py:55-59,77-81`
- `development_historical_build_wave_case_v1.py:41-50`

**Minimal fix**

Derive equipment bonuses at session initialization and every gear transition. Maintain separate Lua decision costs and native action legality. The native simulator's 17-rage Cleave remains valid physics under `warrior/heroic_strike_cleave.go:60-62`.

## P0-05 — Cat trinket delay survives target changes incorrectly

**Severity — High, burst timing parity. Reproduced.**

Lua resets `MPInCombatTime` on combat entry and every in-combat target change. The adapter calculates combat age from one immutable starting timestamp.

With two targets and the first dying at 2,500 ms, Cat activated slot 13 at 3,200 ms, only 700 ms after retargeting. Lua requires more than three seconds.

**Evidence**

- `Cat/CatEvent.lua:335-343,354-368`
- `Cat/WarriorEvil.lua:22,114-129`
- `track_a_native_capabilities_v1.py:235-248,310-318`
- `cat_warrior_evil_policy_v1.py:68-80`

**Minimal fix**

Track Cat's last combat-entry or target-change timestamp in policy memory. Reset its trinket eligibility delay on those events while preserving native item and shared cooldowns.

## P0-06 — Empirical armor can still double-count manual Sunder

**Severity — Critical physics violation. Reproduced.**

The historical builder correctly prevents the original `t=0` native-debuff overwrite bug. Native and empirical configuration ownership are mutually exclusive.

However, both policies can still manually cast Sunder in empirical mode. The native stack effect subtracts armor independently of the absolute armor timeline.

Observed native behavior included:

- Empirical effective armor `605 → 155` after one manual Sunder.
- Armor `1750 → 1300 → 1750 → 2200` through application, a subsequent absolute overwrite and aura expiry.

**Evidence**

- `track_a_historical_build_v1.py:165-168,180-185,231-234`
- `cat_warrior_evil_policy_v1.py:150-154`
- `contra260817_xxkbz_policy_v1.py:342-345`
- `track_a_native_capabilities_v1.py:307-308,357-367`
- `core/debuffs.go:668-690`
- `o2o/dynamic_target_semantics_v2.go:515-528`

The current test covers initial ownership only in `tests/test_track_a_policies_and_p0_v1.py:215-226`.

**Minimal fix**

Mask manual Sunder consistently across all lanes when absolute empirical armor owns the target. Alternatively, implement a single stack-aware armor owner reconciling manual and historical applications. Test application, subsequent overwrite and expiration.

## P0-07 — `online_reschedule` can enter a future encounter prematurely

**Severity — Critical causality violation. Reproduced.**

The online opportunity object itself excludes future damage and death fields. Its encounter ID and elapsed time nevertheless come from scheduled cell starts or a seed-specific timing resolver. Replay does not require the corresponding native death gate to have fired before dispatching the next cell.

A native dynamic-v6 two-wave probe produced the following accepted chronology.

| Event | Route time |
|---|---:|
| Wave 2 Mighty Rage Potion accepted | 10,037 ms |
| Wave 1 actually cleared | 11,037 ms |
| Wave 2 actually unlocked | 16,074 ms |

The replay returned `COMPLETE`. Wave 2's decision ran while only wave 1 was attackable.

The seed-specific resolver also permits precomputed downstream shifts to influence online timing.

**Evidence**

- `continuous_route_replay_v1.py:563-592,884-897`
- `continuous_route_replay_v1.py:1241-1262,1284-1306`
- `continuous_route_replay_v1.py:1386-1405,1878-1887`

**Minimal fix**

Advance encounter ownership exclusively from applied native death-gate receipts and live target membership. Calculate elapsed time from actual unlock. Terminate predecessor scheduling at that boundary. Reject same-seed downstream outcome-derived timing in online evaluation. Independently verify encounter ownership during scoring.

## P0-08 — Shared trinket cooldown enforcement disagrees with v29

**Severity — Critical cross-wave resource accounting. Reproduced.**

The online ledger assigns all six active trinkets a fixed 20-second shared lock. Native v29 uses item-specific behavior.

| First activation | Native lock observed on Crest | Ledger |
|---|---:|---:|
| Badge | 0 s | 20 s |
| Kiss | 15 s | 20 s |
| Diamond Flask | 60 s | 20 s |
| Jom Gabbar | 20 s | 20 s |

A historical Diamond Flask activation represented by `{24427: -30000}` allowed Crest at pull despite 30 seconds of remaining native-equivalent shared lock.

**Evidence**

- `continuous_route_replay_v1.py:780-801,851-878`
- `common/item_effects.go:2655-2664,2915-2920,2955-2958`
- `common/item_effects/phase_6.go:80-81,98-101`
- `warrior/items.go:27-39`

**Minimal fix**

Represent personal cooldown, shared-group membership and shared duration separately for each activation. Apply the same specification to historical offsets, accepted uses, DP allocation and final verification. Preserve Badge's independent behavior.

## P0-09 — Unaudited loader activation bypasses inventory accounting

**Severity — High, resource double-spending path. Reproduced.**

The raw loader receives the bridge before the audited wrapper exists. A nonzero native cooldown is accepted whenever the historical ledger has any positive remainder.

I reproduced a loader drinking one potion at time zero while the supplied history implied only one millisecond remaining. Replay accepted the native 120-second cooldown, subsequently consumed another potion at 120,000 ms, and reported one recorded use against a one-potion budget.

Ordinary audited operations correctly check quantity, aliases and native readiness. The bypass occurs before that protection begins.

**Evidence**

- `continuous_route_replay_v1.py:900-927,1010-1071,1132-1137`
- `continuous_route_replay_v1.py:1194-1205,1222-1236`

**Minimal fix**

Prohibit activation during raw loading or audit every prefix operation. Reconcile positive initial native clocks against the exact expected personal/shared history and remaining inventory. Preserve valid fresh-native loads with externally represented historical cooldowns.

## P0-10 — Legacy Contra fallback retains incorrect GCD classification

**Severity — High, hard physics invariant.**

The touched legacy Contra adapter still includes Berserker Rage, Recklessness and Death Wish in `_OFF_GCD_NAMES`. Its default `native_gcd_actions` is empty.

The production v4 mapper compensates using native metadata, and the executor has a mismatch guard. A direct or incomplete caller can nevertheless emit the wrong channel. An existing test explicitly expects off-GCD Recklessness.

**Evidence**

- `contra260817_fury_full_policy_v3.py:207-217,659,1894-1908`
- `contra260817_fury_full_policy_rollout_v4.py:375,409-412`
- `contra260817_fury_ordered_sink_executor_v4.py:711-725`
- `tests/test_contra260817_fury_full_policy_v3.py:542-547`
- `workflow/ROADMAP.md:16-19,47-50`

**Minimal fix**

Remove these three spells from the off-GCD fallback. Use the canonical Track A lane map by default, validate native metadata, and correct the legacy assertion.

---

# P1_ISSUES

## P1-01 — Sweeping stance adaptations need explicit provenance

The native physics are correctly represented by 30 rage, Battle stance and 25 retained rage. The adapters introduce additional decision rules.

Cat's Lua initiates its stance transition using a 20-rage policy threshold, reduced to 10 by the relevant T3 bonus. Python uses 30 and adds precombat and Battle-stance Bloodrage behavior. Contra Lua attempts Sweeping and subsequently Berserker stance. Python synthesizes a Battle switch and pooling interval.

**Evidence:** `Cat/CatEvent-Warrior.lua:48,597-612`, `Cat/WarriorEvil.lua:239-265,300-311`, `Contra_new/Contra_Scrip_Warrior.lua:177-193,1140-1164`, `cat_warrior_evil_policy_v1.py:112-135`, `contra260817_xxkbz_policy_v1.py:179-193,331-340`.

**Minimal fix:** Separate source-faithful attempt ordering from explicitly labeled v29 adaptations. Preserve native legality in both. Freeze the selected variant in each baseline receipt.

## P1-02 — The existing route runner does not execute the new Track A experts automatically

The imported baseline path still restores the legacy Cat/Contra sessions. The legacy Contra two-handed entrypoints are `SSKBZ_A/B`. Continuous replay iterates scheduled operations, while the new Track A policies require live external presses.

The bounded expert projector also omits off-GCD, stance, target and cast-control commands.

**Evidence:** `offline_route_baseline_program_v1.py:252-277`, `contra260817_fury_full_policy_v3.py:669-675`, `cat_fury_full_policy_readiness_v4.py:284-289`, `continuous_route_replay_v1.py:1290-1306`, `expert_proposals.py:127-152`, `track_a_native_capabilities_v1.py:330-381`.

**Minimal fix:** Create a dedicated Track A runner dispatching `TrackAPressSessionV1.press()` on every live input. Instantiate independent policy memory per lane and seed. Give each resource exactly one macro or micro owner and retain complete native action receipts.

Also resolve the roadmap's eight-lane ambiguity. Its stated three-by-three Cartesian product contains nine combinations. Freeze an explicit eight-row manifest before submission. See `workflow/ROADMAP.md:70-71,94`.

## P1-03 — DP resource projection is incompatible with typed Track A bindings

The existing equipped-slot projection always constructs an item reference. Jom Gabbar and Diamond Flask require spell references. The 90-second search threshold also excludes short cooldowns that online replay requires to have audit bindings.

The DP inventory models trinket groups by slot, which cannot independently represent both personal and shared clocks.

**Evidence:** `simulator_cooldown_binding_v1.py:251-255,340-345,381-385`, `upper_kara_burst_package_search_v1.py:81,386-402,583-599`, `contra_fury_burst_inventory_v1.py:340-348`, `continuous_route_replay_v1.py:786,1010-1016`, `raid_cooldown_schedule_v1.py:695-710`.

**Minimal fix:** Build one typed resource registry. Keep the complete audit inventory separate from the subset nominated for macro search. Apply the personal/shared cooldown model from P0-08.

## P1-04 — `M_E` requires single-use, acceptance-driven scheduling

`CausalMETriggerV1.eligible()` remains true after its lower time bound. The caller owns consumption. The live regression uses `any()` over triggers and offers decisions exactly at historical timestamps on a two-target surrogate.

Under additional polling, frame 15 Sweeping can fire at `128 / 30128 / 60128 ms` instead of the intended START offsets `128 / 32854 / 63339 ms`.

The current boolean gate has no explicit acceptance callback, and multiple proposed operations are selected from one initial observation.

**Evidence:** `track_a_mvp_scenarios_v1.py:361-384,396-416`, `MVP.json:2801-2805`, `continuous_route_replay_v1.py:973-1004,1020-1024,1067-1071,1139,1204-1205`, `tests/test_track_a_macro_scenarios_and_gate0_v1.py:188-229`.

**Minimal fix:** Maintain a per-seed, per-lane occurrence queue. Consume each trigger only after native acceptance. Refresh readiness after every activation and test dense polling, rejected attempts and repeated uses of the same spell.

## P1-05 — Historical route fixtures cannot yet be replayed faithfully end to end

Three interface mismatches remain.

| Mismatch | Evidence | Minimal fix |
|---|---|---|
| R1-A changes gear and trinkets between waves. Replay explicitly rejects runtime equipment changes. | `MVP.json:2870,2882-2883,3426-3427`, `continuous_route_replay_v1.py:147-152,696-701` | Support native gear transitions with per-wave receipts and persistent item cooldowns. Otherwise mark the historical route unsupported. |
| Gate-owned successors cannot receive fixed delayed arrivals, nonzero armor events or background damage. | `sim_bridge_dynamic_v6.py:203-231`, `track_a_historical_build_v1.py:170-188` | Schedule these effects relative to actual gate application and use responsive teammate state. |
| Legacy Incantagos contract accepts only 11 targets with observed deaths. The new fixtures include summons, censored targets and school-restricted Affinities. | `upper_kara_boss_encounter_contract_v1.py:330-353`, `MVP.json:961-991,2325-2340,2451-2455,3441-3445` | Add the December encounter contract with occurrence-specific F140 identities, school eligibility, explicit censored-HP assumptions and boss-end despawn. |

The native adapter also derives nearby enemy counts from all attackable targets and one player-wide distance. Implement per-target reachability or explicitly declare the shared-melee-range approximation. See `track_a_native_capabilities_v1.py:295-296,317-318`, `Cat/WarriorEvil.lua:65-68`, `Contra_new/Contra_Macro.lua:227-241,278-279`.

## P1-06 — Historical active consumes are incomplete

S6 includes Juju Flurry `16322` and Greater Nature Protection Potion `17546`. R1-A also includes Juju Flurry. The historical request does not configure these capabilities.

Juju Flurry requires nested `miscConsumes` configuration, which the receipt's scalar-only serializer rejects. The native nature-protection registration is commented out.

**Evidence:** `MVP.json:1430-1437,3700-3707`, `track_a_historical_build_v1.py:204-213`, `track_a_capability_parity_receipt_v1.py:24-28,124`, `core/consumes.go:741-742,759-771,1332-1339`.

**Minimal fix:** Canonicalize nested consume configuration, bind Juju Flurry with quantity and cooldown evidence, and implement or explicitly mark the protection potion unsupported. Preserve its historical shared potion-clock impact.

## P1-07 — Gate 0 needs stronger provenance and receipt assertions

All eight cases execute genuine native v29 paths. Several coverage limitations remain.

- The default teammate model is fitted from one independent Stage-5 wave because the original HPC runtime store is absent.
- The CLI accepts 1–32 original seed pairs. The regression test itself correctly enforces 32.
- The wave69 HP error summary classifies exception strings.
- Case 6 verifies the applied route gate and aggregate idle time, but the inherited idle-receipt parser rejects the native `ROUTE_DEATH_GATE_UNLOCK` wake source. I reproduced this protocol failure after a successful 5,362 ms transition.
- Case 8 checks successful Slam and WW Sweeping copies without independently proving haste-scaled duration and swing-timer preservation.

**Evidence**

- `track_a_native_regression_v1.py:71-102,283-309,318-338,364-388,538-550,588-603`
- `o2o/dynamic_target_semantics_v3.go:28-30`
- `sim_bridge_dynamic_v4.py:723-744`
- `sim_bridge_dynamic_v3.py:60-62,1388-1392,1415-1420`
- `tests/test_track_a_macro_scenarios_and_gate0_v1.py:271-296`

**Minimal fix:** Distinguish development smoke and full historical reproduction in the report. Require the pinned original runtime store and all 32 pairs for the latter. Add structured HP mismatch accounting, v6 wake-source parsing, and explicit successful/canceled/hasted Slam swing-timer assertions.

---

# Verified portions of the merge

## Physics classification

The five specifically requested modules agree with the roadmap's primary action classification.

| Ability | ID | Required | Result |
|---|---:|---|---|
| Sweeping Strikes | 12292 | OFF-GCD | Correct |
| Death Wish | 12328 | ON-GCD | Correct |
| Recklessness | 1719 | ON-GCD | Correct |
| Berserker Rage | 18499 | ON-GCD | Correct |

**Evidence:** `expert_proposals.py:25-41,127-140`, `offline_wave_policy_v1.py:134-156`, `historical_named_warrior_episode_adapter_v1.py:96-111`, `track_a_native_capabilities_v1.py:65-90`, `mechanics/registry/turtle_1_18_1/warrior_fury.json:869-936`.

The legacy exception is documented in P0-10.

The registry also transparently records the discrepancy between v29's 10-second Sweeping duration and December historical evidence of 20 seconds. Retain this as a calibration limitation when interpreting real-raid results. See `warrior_fury.json:894-906` and `Scout3:646-652`.

## Dynamic trinkets, target predicates and Slam history

The six typed trinket bindings are correct, including `23570 → 29602` and `20130 → 24427`. Readiness is rebuilt from current native legality and remaining cooldown. The native tests exercise activation and reuse.

Cat's broad boss predicate and Contra's worldboss predicate are correctly distinguished. This legitimately produces different decisions against the 373,728-HP S4 elite.

The adapter canonicalizes Chinese and English cast names and updates completed Slam history from native non-canceled results. This is a justified repair of the original Contra helper's inconsistent Slam IDs.

**Evidence**

- `track_a_native_capabilities_v1.py:25-32,92-128,167-180,268-288,297-298`
- `tests/test_track_a_policies_and_p0_v1.py:229-245,614-621`
- `Cat/CatImmuneLib.lua:183-207`
- `Contra_new/Contra_Lib.lua:493-504,594-596,820-827`
- `Contra_new/Contra_Casting.lua:446-450`
- `MVP.json:311-319`

## Shared potion defaults

Both requested public entrypoints default to `boss_independent_groups=()`. The allocation logic carries the shared clock across bosses unless isolation is explicitly requested.

**Evidence:** `raid_cooldown_schedule_v1.py:467-470,517-520,695-710`, `upper_kara_burst_route_train_eval_v1.py:499-503,517-523`.

**Result — PASS for the requested default behavior.**

## December 2026 fixture fidelity

The programmatic comparison against Scout 3 matched 103 target records, 35 focal schedule events and 40 reference schedule events. I found no fabricated fixture values in that comparison.

| Sample | Fixture | Ground truth |
|---|---|---|
| S4 GUIDs, HP and staggered arrivals | `MVP.json:282-350` | `Scout3:319-323` |
| S5 armor ramp and Expose transition | `MVP.json:565-582` | `Scout3:461-477` |
| S6 F140 summons | `MVP.json:976-1195` | `Scout3:590-602` |
| R1-B gaps and censored summons | `MVP.json:1469-1477,2325-2340` | `Scout3:748-758,858-875` |
| R1-A gaps and initial history | `MVP.json:2857-2872` | `Scout3:662-672` |
| R1-A/B expert schedules | `MVP.json:2797-2805,3697-3708` | `Scout3:944-955,971-979` |

The fixture explicitly identifies arrival proxies, inferred classifications, unobserved maximum HP, armor and level, and censored targets in `MVP.json:20-34`.

The causal compiler projects START, or GO when START is unavailable, onto frame-local elapsed time and omits recorded deaths, future target outcomes and boss-relative annotations. See `track_a_mvp_scenarios_v1.py:387-416`.

**Result — PASS for fidelity to Scout 3.** This was a comparison against Scout 3, without an independent reconstruction from every original raw combat-log object. Online dispatch remains subject to P0-07 and P1-04.

## Gate 0 authenticity

The pinned binary SHA-256 is:

```text
33f26bf9efddbb25ffa8c47849a598246b68903f83f1d441dfbded97f7eada43
```

Cases 1, 2 and 4 execute native Whirlwind and authoritative damage synchronization. Cases 3 and 5 exercise native GCD and trinket behavior. Case 6 executes native death-gated transitions. Case 7 runs the native Contra wave69 panel. Case 8 executes native Track A Sweeping copies.

The D15 helper's conditional `patch.object` is a guard for independent fragment programs. The imported Contra path selects `nullcontext()`.

**Evidence:** `track_a_native_regression_v1.py:53-58,135-193,283-309,374-388,450-505,510-551,562-603`, `scripts/development_offline_route_d15_native_seed_v1.py:127-136,203-235`.

**Result — PASS for genuine native execution.** No silent mock or skipped assertion path was found in the executed eight-case suite. P1-07 limits the historical reproduction claim.

---

## Phase 1 release recommendation

| Gate | Disposition |
|---|---|
| Gate 0 native development regression | PASS |
| Gate 1 capability parity | **FAIL** |
| Exact Lua baseline fidelity | **FAIL** |
| Native armor ownership end to end | **FAIL** |
| Online route causality and inventory accounting | **FAIL** |
| December fixture transcription | PASS |
| Eight-lane scored HPC pilot | **BLOCKED** |

Prioritize P0-01, P0-02 and P0-07 first. These defects can invalidate an entire comparison campaign even when the simulator returns technically successful outcomes.

**Final verdict — NEEDS_FIX.** All ten P0 issues require correction or demonstrated closure before accepting Phase 1 comparative DPS results. The seven P1 items define the remaining integration and regression work.