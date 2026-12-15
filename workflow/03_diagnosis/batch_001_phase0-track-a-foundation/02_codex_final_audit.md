VERDICT: NEEDS_FIX

**Hold the 320-shard Phase 1 submission.** All four original counterexamples now pass their regression tests, but additional native v29 counterexamples leave P0-01 and P0-09 open. The Phase 1 evaluator also has a confirmed M_E scheduling bypass and two route-modeling discrepancies that affect comparative scores.

## Verification summary

| Check | Result |
|---|---|
| Reviewed commit | `7202865747c59381a18f86030c4886065c82754b` |
| Diff | `49d0e0d..7202865`, 17 files |
| Selected regression tests | 205 passed, 15 subtests passed |
| Phase 1 evaluator tests | 5 passed using in-memory execution |
| Fresh native v29 smoke | 80/80 completed, 10/10 Gate 1 PASS, zero technical invalids |
| Saved smoke reproduction | All ten shards matched exactly except wall time |
| Statistical reduction | Saved JSON summary and Markdown report reproduced exactly |
| HPC dry run | 1 canary, 320 unique production shards |
| `git diff --check` | PASS |
| Read-only compliance | No files modified |

Three tests requiring filesystem writes were excluded. No remote HPC jobs were submitted.

## Per-item closure

Source filenames below are relative to `o2o-dps/o2o_dps/` unless otherwise indicated.

| Item | Status | Verification and evidence |
|---|---|---|
| P0-01 | **OPEN** | Precombat-only, single-target and original unreachable-primary regressions pass. Single-owner validation and cross-lane budget equality work. Downstream trigger reachability still loses temporal and primary-target dependencies. `track_a_capability_parity_receipt_v1.py:135-167,179-214,334-354,373-420,605-608,662-681`; `cat_warrior_evil_policy_v1.py:73-93,126-134`; `contra260817_xxkbz_policy_v1.py:91-102,141-169,216-230`; `tests/test_track_a_policies_and_p0_v1.py:758-867`. |
| P0-02 | **PASS** | Both scoring modes reject unauthorized Crest activations, including elite-primary, boss-present-but-unselected and premature micro-controlled uses. Execution evidence is reconstructed before paired scoring. `continuous_route_replay_v1.py:1141-1205,1345-1356,1615-1644,1804,2223-2254,2338-2370,2403-2442`; `tests/test_continuous_route_replay_v1.py:1366-1447`. |
| P0-08 | **PASS** | Earthstrike item `21180` and effect `25891` produce identical 15,000 ms Crest locks across session, replay and DP. `trinket_cooldowns_v1.py:36-50`; `track_a_capability_parity_receipt_v1.py:244-262,287-299`; `continuous_route_replay_v1.py:930-945`; `raid_cooldown_schedule_v1.py:620-646`; `tests/test_continuous_route_replay_v1.py:1189-1225`. |
| P0-09 | **OPEN** | The original expired 120,000 ms activation is rejected in both modes. A zero-time internal activation can still masquerade as a legitimate historical shared lock. `continuous_route_replay_v1.py:1058-1086,1548-1556,1585-1615,1997-2003`; `tests/test_continuous_route_replay_v1.py:1228-1309`. |
| Phase1_Evaluator | **OPEN** | Genuine native execution and independent DP estimation confirmed. M_E can bypass its Bloodrage queue. R1-A loses active buffs and R1-B can spend reserved rage through Execute. `track_a_phase1_pilot_v1.py:53-95,158-172,215-236,248-284,301-337`; `track_a_phase1_control_v1.py:78-132,221-262`; `track_a_native_capabilities_v1.py:531-549,620-626`. |
| Phase1_HPC_Runner | **PASS** | Source/config staging, node-side SHA verification, revision-scoped resume, separate canary and full-grid submission gating are implemented. `scripts/development_track_a_phase1_remote_v1.py:35-112,135-184,219-258`; `scripts/development_track_a_phase1_worker_v1.py:22-47,83-98`. Remote execution remains unverified. |

## REMAINING_P0_ISSUES

### P0-01 — Gate 1 accepts impossible downstream burst triggers

**Critical. Reproduced on native v29.**

The reachability algorithm independently establishes that Sweeping is possible, a boss exists, and a resource can become ready. It does not establish that these conditions can hold simultaneously.

I reproduced two independent failures with seed 19.

| Counterexample | Unconditional or ordinary stage | Sweeping-dependent stage | Gate 1 |
|---|---|---|---|
| Boss primary followed by two elite adds, Sweeping forbidden on bosses, boss-only burst | Crest accepted at 250 ms | 119 ready, zero eligible, zero accepted | **PASS** |
| Second target disappears at 1,000 ms, Crest becomes ready at 20,000 ms | Crest accepted at 20,000 ms | 20 ready, zero eligible, zero accepted | **PASS** |

In the first case, the boss must die before an eligible elite becomes primary. In the second, Sweeping's ten-second aura must expire before Crest becomes available.

The defect is in `track_a_capability_parity_receipt_v1.py:373-420`. The actual Contra trigger requires the conditions together at `contra260817_xxkbz_policy_v1.py:91-102`.

**Required fix:** Preserve compatible target-selection paths, activation windows and aura lifetimes through downstream stage validation. Reject structurally impossible grants without requiring identical realized policy decisions.

### P0-09 — Historical shared locks can conceal a zero-time loader activation

**Critical. Reproduced in both scoring modes with attached Track A receipts.**

The original 120-second advancement regression is fixed. I reproduced a separate inventory bypass using the existing `EagerPotionBridge` pattern.

- Route clock origin and combat start are both 1,000 ms.
- Historical GNPP activation is `{17546: -1000}`.
- Declared Mighty Rage Potion stock is one.
- The internal loader drinks Mighty Rage Potion at simulator time zero.
- Its 120,000 ms native cooldown exactly matches the expected historical GNPP shared lock.
- The candidate drinks a second potion at simulator time 120,000 ms.

| Mode | Initial witness | Actual candidate uses | Audited uses | Paired result |
|---|---|---:|---:|---|
| `frozen_exact` | 0 ms, zero damage | 2 | 1 | COMPLETE |
| `online_reschedule` | 0 ms, zero damage | 2 | 1 | COMPLETE |

Both lanes used the same eager loader. The candidate alone scheduled the additional potion. The native activation changed strength, melee attack power and active auras before the first witness. A clean baseline correctly failed the receipt-equality check.

`continuous_route_replay_v1.py:1548-1556` accepts the matching clock, while `:1078-1086` exempts bound clocks from explicit checkpoint verification.

**Required fix:** Require positive initial native clocks to have independently verified checkpoint provenance, or capture the pristine native state before internal loader actions. Historical offsets alone cannot establish that no inventory was consumed.

### Phase1_Evaluator — M_E bypasses its acceptance-driven occurrence queue

**Critical for interpreting L3/L4 comparisons. Reproduced in the supplied smoke panel.**

Sweeping preparation can directly return Bloodrage even when Bloodrage has its own macro controller. The callback subsequently skips queue consumption because there was no pending proposal.

- `track_a_native_capabilities_v1.py:538-549`
- `track_a_phase1_control_v1.py:221-244`
- `track_a_phase1_pilot_v1.py:90-95`

For seed `2026121501`:

| Scenario | Expert Bloodrage occurrence | L3 actual | L4 actual |
|---|---:|---:|---:|
| S4 | 5,111 ms | 3,750 ms | 3,750 ms |
| S6 | 73,109 ms | 5,250 and 73,250 ms | 5,250 and 74,000 ms |

The S6 expert stream contains exactly one Bloodrage occurrence.

Evidence at `configs/track_a/mvp_scenarios_dec2026_v1.json:481,1422-1437` and `results/track-a-phase1/smoke/S4.2026121501.json:1,S6.2026121501.json:1`.

This is an occurrence-accounting failure. I found no direct future-outcome leakage into the online decision function.

**Required fix:** Every macro-owned Bloodrage activation, including Sweeping preparation, must receive authorization from its own controller and consume a matching accepted occurrence.

### Phase1_Evaluator — Route transitions introduce differential scoring bias

**R1-A loses active Death Wish duration.**

I traced both native baselines through the final gear transition using seed `2026121501`.

| Measurement | L1 Cat | L2 Contra |
|---|---:|---:|
| Death Wish activation | 91,119 ms | 91,119 ms |
| Aura remaining at trash-wave exit | 27,282 ms | 27,282 ms |
| Inter-wave gap | 23,194 ms | 23,194 ms |
| Expected remaining aura at boss pull | 4,088 ms | 4,088 ms |
| Actual remaining aura | **0 ms** | **0 ms** |
| Remaining personal cooldown | 154,088 ms | 154,088 ms |

L3 and L4 activate Death Wish after the boss transition and avoid this loss. Death Wish supplies a 1.2× physical damage multiplier for 30 seconds.

`track_a_phase1_pilot_v1.py:215-236,279-284`; `mechanics/registry/turtle_1_18_1/warrior_fury.json:869-878`; `results/track-a-phase1/smoke/R1-A.2026121501.json:1`.

The smoke report at `phase1_8lane_report.md:19` discloses swing and proc resets but omits active on-use aura loss.

**R1-B allows native Execute to consume reserved rage.**

At 81,000 ms in L3, seed `2026121501`, I observed 57.63 policy-visible rage, 66.63 native rage and a nine-rage decay reserve. Execute landed and drained native rage to zero.

The simulator computes Execute damage from actual native rage. Consequently, the reserved amount can contribute to damage despite its removal from the visible spending budget.

`track_a_phase1_pilot_v1.py:53-84,163-166`; `../wowsims-turtle/sim/warrior/execute.go:40-54`.

The approximation is partially documented. Its effect varies with policy behavior, and the magnitude of the resulting comparative bias remains unquantified.

**Required fix:** Preserve active cooldown effects across R1-A transitions and reconcile R1-B decay with native rage-dependent damage. Until then, exclude these route scores from claims of physically faithful comparative performance.

## P1_NOTES

- **Physical parity.** All eight lanes use genuine v29 simulations with consistent initial builds, buffs, consumes, armor ownership, target registries and stock. R1-B Bloodrage respects the 42,269 ms deadline. S4–S6 intentionally use fresh cooldowns under the Phase 1 implementation specification.
- **Planner independence.** M_O uses independent synthetic opener seed `183502`. The canary uses `2046120000`, and production uses `2046120001–2046120064`. No same-seed DP estimation leakage was found. A single estimation seed and Cat-based opener micro limit transfer reliability. `track_a_phase1_control_v1.py:27,78-132,142-171`.
- **HPC readiness.** The staging inventory contains 630 tracked Python/config files totaling 18.1 MB uncompressed, with exactly two JSON configurations. The pinned Linux bridge SHA-256 matches. The local canary passed, and submission was rejected without a valid canary. A real HPC canary is still required.
- **Receipt persistence.** The shard validator accepts inconsistent permission and macro-owner metadata in an otherwise valid shard. Persisting stronger per-lane evidence would improve independent canary and resume verification. `track_a_phase1_pilot_v1.py:327-335,353-381`.
- **Statistical interpretation.** The paired whole-seed bootstrap and exact sign tests are appropriate for the pilot. Overall results equally weight scenarios. The combined H1–H5 probe lanes cannot establish individual mechanism effects without ablations. `track_a_phase1_stats_v1.py:71-100,119-165`.

**Release recommendation — NEEDS_FIX.** Preserve the current smoke panel as execution evidence. Correct the four findings above and repeat the native two-seed panel before launching the comparative 64-seed experiment.