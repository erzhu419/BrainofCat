VERDICT: NEEDS_FIX

**6/10 P0 defects closed. 4/10 remain open.** All five selected P1 items are closed within their Phase 0.3 triage scope.

The commit substantially improves correctness, but native v29 counterexamples still demonstrate invalid capability parity, unauthorized scored activations, incorrect historical cooldown accounting, and loader inventory bypasses. **Keep Phase 1 scored comparisons blocked.**

## Verification summary

| Check | Result |
|---|---|
| Reviewed commit | `49d0e0dfb2b7c08c0b68e1757968f539ad517e8c` |
| Diff | `b81cea4..49d0e0d`, 28 files |
| Changed test modules | 259 passed, 37 subtests passed |
| Additional regression tests | 67 passed directly, 4 passed with in-memory Windows-to-Linux path adjustments |
| Native Gate 0 | 8/8 PASS |
| Wave69 original seed pairs | 32/32 valid, zero HP synchronization errors |
| `git diff --check` | PASS |
| Read-only compliance | No files modified |

Twelve platform-dependent tests were skipped. Two tests requiring temporary file creation were excluded. Gate 0 used `development_smoke` provenance.

## Per-item verification

Source filenames are relative to `o2o-dps/o2o_dps/`. Test paths are relative to `o2o-dps/`. All line references correspond to the reviewed commit.

| ID | Status | Verification and evidence |
|---|---|---|
| P0-01 | **OPEN** | Session binding, individual slot permissions, boss restrictions, registry validation and armor hashing are implemented. Structurally unreachable Sweeping configurations can still pass parity. `track_a_capability_parity_receipt_v1.py:150-169,277-278,379-425,500-526,558-565`; `contra260817_xxkbz_policy_v1.py:139-150,210-224`; `tests/test_track_a_policies_and_p0_v1.py:673-808`. |
| P0-02 | **OPEN** | Both modes reject unequal stock and historical offsets. Scoring accepts separately generated policy receipts without enforcing their restrictions on actual scheduled activations. `continuous_route_replay_v1.py:1214-1233,1643-1646,2041-2048,2076-2088,2165-2198,2231-2247`; `tests/test_track_a_macro_scenarios_and_gate0_v1.py:308-404`. |
| P0-03 | **CLOSED** | Ordinary Execute and early non-boss interruption are separated. Solo-boss Execute preserves Slam. High-rage queues survive HP and preferred-strike changes. Independent AoE WW and Sweeping interruptions remain consistent with Lua. `cat_warrior_evil_policy_v1.py:133-144,181-212`; `tests/test_track_a_policies_and_p0_v1.py:403-420,508-519,534-552,912-919`. |
| P0-04 | **CLOSED** | Cleave decision cost is 20. Brotherhood equipment derives the five-rage HS/WW discount and Contra set count. Equipment updates recompute thresholds. `track_a_historical_build_v1.py:28-40`; `track_a_native_capabilities_v1.py:291-304,439-441`; `contra260817_xxkbz_policy_v1.py:255-259`; `tests/test_track_a_policies_and_p0_v1.py:423-464`. |
| P0-05 | **CLOSED** | Retarget timestamps reset Cat combat age while native personal and shared clocks persist. The 2,500 ms retarget correctly delays Crest until 5,600 ms. `track_a_native_capabilities_v1.py:380-384,398-406,483-492`; `cat_warrior_evil_policy_v1.py:92-96`; `tests/test_track_a_policies_and_p0_v1.py:467-496`. |
| P0-06 | **CLOSED** | Empirical armor masks Sunder in the shared bridge, rejects direct submissions and filters policy observations. Native tests preserve 605 and 1,750 armor through overwrite and expiry. `sim_bridge.py:574-593,661-666`; `track_a_native_capabilities_v1.py:180-184,438`; `tests/test_track_a_policies_and_p0_v1.py:499-504,829-858`. |
| P0-07 | **CLOSED** | Native applied gates, predecessor deaths and live target membership control succession. Per-seed timing resolvers are prohibited. Scoring independently reconstructs boundaries. The original 11,037 → 16,074 ms counterexample is corrected. `continuous_route_replay_v1.py:1067-1098,1132-1164,1343-1347,1488-1534,2269-2310`; `tests/test_continuous_route_replay_v1.py:1059-1121`. |
| P0-08 | **OPEN** | All six personal/shared durations match native v29. Earthstrike historical effect `25891` is missing, allowing premature activation in session, replay and DP. `trinket_cooldowns_v1.py:36-50`; `continuous_route_replay_v1.py:919-934`; `raid_cooldown_schedule_v1.py:620-646`; `tests/test_continuous_route_replay_v1.py:1124-1180`. |
| P0-09 | **OPEN** | Direct raw-loader commands are blocked and positive clocks are checked. An internal loader activation can expire before the first audited witness, escaping inventory accounting. `continuous_route_replay_v1.py:1012-1044,1423-1436,1452-1486,2253-2266`; `tests/test_continuous_route_replay_v1.py:1183-1221`. |
| P0-10 | **CLOSED** | Death Wish, Recklessness and Berserker Rage are removed from the off-GCD fallback. Native tests confirm 1,500 ms GCD behavior with missing or incomplete metadata. `contra260817_fury_full_policy_v3.py:207-214,1891-1905`; `tests/test_contra260817_fury_full_policy_v3.py:493-527`. |
| P1-01 | **CLOSED** | Explicit `source_faithful` and `v29_30rage_adapted` modes are validated and recorded. `cat_warrior_evil_policy_v1.py:53,81-83,112-120`; `contra260817_xxkbz_policy_v1.py:129-133,363-377`; `track_a_capability_parity_receipt_v1.py:424,505`; `tests/test_track_a_policies_and_p0_v1.py:385-400,721-723`. |
| P1-03 | **CLOSED** | Typed Jom/Flask projection, separate audit inventory and personal/shared DP clock enforcement are implemented. The historical alias defect is tracked under P0-08. `simulator_cooldown_binding_v1.py:252-268,386-404`; `upper_kara_burst_package_search_v1.py:390-406,435-440`; `raid_cooldown_schedule_v1.py:753-764`; `tests/test_raid_cooldown_schedule_v1.py:372-479`. |
| P1-04 | **CLOSED** | Per-run occurrence queues consume only verified acceptances. Dense polling produces `128 / 32854 / 63339 ms`, and rejected attempts remain retryable. `track_a_mvp_scenarios_v1.py:427-478`; `continuous_route_replay_v1.py:1182-1212,1254-1280,1468-1469`; `tests/test_continuous_route_replay_v1.py:1224-1275`. |
| P1-06 | **CLOSED** | Nested Juju configuration, quantity evidence, native 60-second cooldown and explicit GNPP unsupported status are implemented. Historical GNPP retains its potion lock. `track_a_historical_build_v1.py:279-280`; `track_a_capability_parity_receipt_v1.py:41-48,174-200,482-486`; `tests/test_track_a_policies_and_p0_v1.py:811-826`. |
| P1-07 | **CLOSED** | Wake-source parsing, structured HP counters, provenance labels and hasted/canceled Slam assertions are implemented. `sim_bridge_dynamic_v3.py:60-62,1415-1420`; `responsive_team_bridge_adapter_v1.py:80-107`; `track_a_native_regression_v1.py:340-360,403-406,557-567,581-622`; `tests/test_track_a_macro_scenarios_and_gate0_v1.py:273-305`. |

## REMAINING_P0_ISSUES

### P0-01 — Gate 1 accepts structurally unreachable burst permissions

**Severity — Critical. Reproduced on native v29.**

I tested two Contra profiles with identical equipment, stock and unconditional burst stages. The second profile permits Sweeping exclusively before combat, while the session starts in combat.

| Seed 19, 200 presses | Normal Contra | Precombat-only Contra |
|---|---:|---:|
| Reported Sweeping permission | True | True |
| Structural `can_sweep()` | True | False |
| Ready | 7 | 6 |
| Eligible | 7 | 0 |
| Accepted | 2 | 0 |

**Gate 1 returned `True`.**

A second native test with a worldboss primary and one elite add also passed parity despite Contra's Sweeping-triggered burst having 77 ready observations and zero eligible trinket or potion uses.

**Root cause.** `can_sweep()` contributes to downstream trigger validation, but the Sweeping permission itself remains derived from configuration flags. Its multi-target reachability calculation also considers an eligible add without proving it can become the active primary while another target remains available.

**Required fix.** Validate structural activation opportunities for each enabled resource against the bound combat window, stance and target-selection constraints. Preserve legitimate differences in actual policy decisions.

### P0-02 — Scoring accepts operations forbidden by the attached receipt

**Severity — Critical. Reproduced in both scoring modes.**

I generated genuine native Cat receipts with `trinket_boss_only=True`, two elite targets and identical equipment. Both receipts reported zero eligible slot-13 activations.

The candidate scheduled Crest at pull. The baseline waited.

| Mode | Unauthorized Crest | Paired result | Damage delta |
|---|---:|---|---:|
| `frozen_exact` | 0 ms | COMPLETE | +220.92 |
| `online_reschedule` | 0 ms | COMPLETE | +220.92 |

The evaluator checks matching bindings and budgets but attaches the supplied policy receipt independently of the scored execution.

**Required fix.** Bind capability evidence to the scored session and enforce boss-only restrictions, resource ownership and activation eligibility on actual accepted operations before computing deltas.

### P0-08 — Earthstrike historical spell identity is missing

**Severity — Critical cross-wave accounting. Reproduced.**

The local simulator database identifies Earthstrike item `21180` with activation spell `25891` at `../wowsims-turtle/assets/database/db.json:6560,31257`.

The registry instead records `effect_spell_id=None` at `trinket_cooldowns_v1.py:41`.

| Historical offset | Crest initial lock | Online Crest activation | DP allocation |
|---|---:|---:|---:|
| `{21180: -5000}` | 15,000 ms | 15,000 ms | 15,000 ms |
| `{25891: -5000}` | 0 ms | 0 ms | 0 ms |

These histories describe the same physical activation.

**Required fix.** Register `25891` as Earthstrike's effect identity while retaining `ActionRef(item_id=21180)` as its native actuator. Add equivalent item-ID and effect-ID historical tests across all three consumers.

### P0-09 — Loader prefix can conceal an expired activation

**Severity — High. Reproduced in both scoring modes.**

I extended the existing `EagerPotionBridge` regression pattern at `tests/test_continuous_route_replay_v1.py:1204-1210`.

1. The loader drinks a potion at 0 ms.
2. It advances to 120,000 ms before returning.
3. The first audited witness observes a ready potion.
4. Replay drinks another potion against a declared one-potion budget.

Both frozen and online scoring returned `COMPLETE`, recording only the second use. I reproduced this with ordinary smoke inputs and with attached Track A receipts.

The existing mismatch regression catches a positive unexplained cooldown. It cannot detect an activation whose clock has already expired.

**Required fix.** Require a pristine native load witness before internal advancement or audit the complete loading prefix. Reconcile inventory and cumulative damage from that boundary.

## REMAINING_P1_NOTES

1. **Historical short cooldowns.** The native press session omits Bloodrage `2687` from its resource ledger. With R1-B's `-17731 ms` history, I observed Bloodrage accepted at 0 ms despite its first permissible use being 42,269 ms. Wire the complete audit inventory into live presses. See `track_a_native_capabilities_v1.py:31-40,352-356,444-459` and `configs/track_a/mvp_scenarios_dec2026_v1.json:1477`.

2. **Eight-lane ownership.** Gate 1 currently compares macro/micro ownership as part of resource equality. This rejects otherwise equivalent native and planner-controlled lanes. Validate exactly one owner within each lane and compare common budgets independently. See `track_a_capability_parity_receipt_v1.py:247-249,558-563`.

3. **Live `M_E` integration.** Connect the acceptance-driven occurrence queue to `TrackAPressSessionV1`. Its existing macro callbacks receive visible state without a native acceptance callback. Preserve stance preparation when the macro owns Sweeping. See `track_a_native_capabilities_v1.py:312,468-475,527-535`.

4. **Historical-route support.** Retain the triaged Phase 1 work for R1-A gear transitions, unlock-relative successor effects and the December Incantagos contract. See `continuous_route_replay_v1.py:152-157` and `sim_bridge_dynamic_v6.py:203-231`.

5. **Gate 0 provenance.** Keep the current successful result labeled `development_smoke`. Full historical reproduction requires the original verified runtime store and all 32 seed pairs.

**Release recommendation — NEEDS_FIX.** Close P0-01, P0-02, P0-08 and P0-09 with the additional negative regressions before accepting Phase 1 comparative DPS scores.