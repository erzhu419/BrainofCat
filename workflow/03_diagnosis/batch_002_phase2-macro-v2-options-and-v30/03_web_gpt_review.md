01_handoff(1).md文档phase2_64seed_report.md文档05_plan_fidelity_and_integrity_audit.md文档

Milestone 2 Review — BrainOfCat / O2O-DPS Phase 2 Complete (`M_O v2.1` + `PCL-PQM v2` + `o2obridge` v30)

- **GitHub Repository (Pushed & Verified)**: https://github.com/erzhu419/BrainofCat
- **Verified Pushed Commit**: `770adca60709bda0e75b794a0e5bf40efd9d260a` (`main` — includes all Phase 2 Python source/tests, `o2o-v30` Go patch capsule, `docs/results_phase2_64seed/phase2_64seed_report.md`, `phase2_64seed_manifest.json`, and 4 frozen policy JSONs)
- **Internal `o2o-dps` Commit**: `d59600445772df7ed0c56f0db70a1c8992be4dfc` (`169/169` Python tests PASS, `365/365` Go v30 tests PASS, Tier-L Codex Read-Only Audit `VERDICT: PASS, P0 = 0`)

All 7 Split-C holdout experiments (`1,472/1,472` paired shards = `16,192` live simulator runs, `100% Gate 1 PASS`, `0` technical invalids, strict 3-way disjoint Split A / Split B / Split C) are complete and machine-verified in the 3 attached files (`01_handoff.md`, `phase2_64seed_report.md`, `05_plan_fidelity_and_integrity_audit.md`).

Please provide a **constructive, sharp, non-defensive** Milestone 2 review & Phase 3 guidance covering:
1. **Milestone 2 Gate Verdict (`PASS` / `CONDITIONAL_PASS` / `HOLD`)**: Confirm whether zero-leakage 3-split integrity, Gate 1 fairness, and additive Layer 1 (`M_O v2.1`) + Layer 2 (`PCL-PQM v2`) gains across `v29`, `v30_B`, `v30_full`, `100ms`, `historical_entry`, and `allow_1t_precast` clear Milestone 2 to advance to Phase 3.
2. **Phase 3 Policy Synthesis (`Conf-1` + `Conf-2`)**: Evaluate our proposed synthesis combining `Conf-1`'s broad 2–5T cleave/route options (`O1..O5`, `equal_6 +54.9/+3.31%`, `route +68.1/+95.1`) with `Conf-2`'s `S5_OPENER_STANCE_FIRST` (`lost_to_stance 75->10`, `S5 56/8 p=5.56e-10`) and high-density `S4` `O3` priority (`+231.1`) — what should we keep, prune, or holdout-verify before compiling to Lua?
3. **High-Leverage Phase 3 Lua Deployment Blind Spots (`addon/Runtime.lua` + Cat2 `PolicyBrain` card + Track B DW check)**: Identify the concrete WoW 1.12 / Turtle 1.18.1 runtime hazards (action-bar 172-slot cache invalidation, melee enemy count proxy, Boss detection vs `target_max_hp`, Slam/swing-timer lag, `known/age` safe fallback to exact `DELEGATE`, continuous Shadow logging) that we should harden first.

Please end with an explicit `VERDICT: PASS` (or `CONDITIONAL_PASS` / `FAIL`) and concrete `P0` / `P1` list (if any).

# BrainOfCat / O2O-DPS — Milestone 2 Formal Review

**My recommendation is to advance immediately to Phase 3, with a CONDITIONAL_PASS for Milestone 2.**

The results establish a credible macro–micro optimization architecture with substantial performance gains. The remaining condition concerns the reproducibility of the publicly synchronized implementation. I also identified two important mechanistic attribution errors that should change the Phase 3 synthesis.

I have prepared the detailed review and an independent verification script.

- BrainOfCat_M2_Phase3_Review.md — Full technical review, source-level findings, implementation priorities and Split D protocol.
- brainofcat_m2_audit.py — Read-only verification script for policy provenance, source compatibility, statistical consistency and optional paired-shard analysis.

---

## Q1. Milestone 2 Gate Verdict

### 1.1 Independent verification

I examined the three attachments, frozen policy artifacts, Python implementation, Go patch capsule and Lua runtime at [commit 770adca](https://github.com/erzhu419/BrainofCat/commit/770adca60709bda0e75b794a0e5bf40efd9d260a).

| Assessment | Verdict | Finding |
| --- | --- | --- |
| Three-way seed isolation | **PASS** | All nine macro tables and the distilled option artifact have consistent training provenance, disjoint from Split C. |
| Frozen policy integrity | **PASS** | Four policy SHA-256 hashes and byte counts match. |
| Experimental accounting | **PASS** | 1,472 × 11 = 16,192 simulator evaluations. |
| Statistical reporting | **PASS** | All 282 displayed sign-test entries reproduce from their reported W/L counts. |
| Gate 1 capability parity | **CONDITIONAL** | Internal results report complete parity. Public dependency versions contain reproducibility conflicts. |
| Macro–micro effectiveness | **PASS** | Strong positive conditional gains, especially on Conf-1. |
| Unseen-encounter generalization | **OPEN** | Split C establishes fresh-seed performance on known encounter fixtures. |
| Phase 3 development | **GO** | Start compilation, runtime instrumentation and passive Shadow immediately. |

The seven original reduced summaries, individual HPC shards and executable binaries were unavailable for independent replay. Consequently, the reported 169 Python tests, 365 Go tests, confidence intervals and zero-invalid results remain internally verified evidence.

### 1.2 One genuine P0 — public source synchronization

The most consequential finding is that 770adca contains mutually incompatible Python interfaces.

| Public implementation | Conflict |
| --- | --- |
| [Phase 2 environment](https://github.com/erzhu419/BrainofCat/blob/770adca/o2o-dps/o2o_dps/track_a_phase2_environment_v1.py#L199) | Passes six arguments to TrackATargetV1. |
| [Historical builder](https://github.com/erzhu419/BrainofCat/blob/770adca/o2o-dps/o2o_dps/track_a_historical_build_v1.py#L44) | Accepts five target fields and lacks the new initial_stance and v30_calibration keywords. |
| [Dynamic V4](https://github.com/erzhu419/BrainofCat/blob/770adca/o2o-dps/o2o_dps/sim_bridge_dynamic_v4.py#L88) | Missing track_a_v30_calibration. |
| [Capability receipts](https://github.com/erzhu419/BrainofCat/blob/770adca/o2o-dps/o2o_dps/track_a_capability_parity_receipt_v1.py#L468) | Missing runtime_permissions and the required trigger-context cost field. |
| [Cat](https://github.com/erzhu419/BrainofCat/blob/770adca/o2o-dps/o2o_dps/cat_warrior_evil_policy_v1.py#L78) and [Contra](https://github.com/erzhu419/BrainofCat/blob/770adca/o2o-dps/o2o_dps/contra260817_xxkbz_policy_v1.py#L163) | Still compare Sweeping eligibility against the fixed 30-rage constant. |

The last issue directly affects fairness. Your [Phase 2 regression test](https://github.com/erzhu419/BrainofCat/blob/770adca/o2o-dps/tests/test_track_a_phase2_v1.py#L1148) explicitly requires both native experts to cast Sweeping Strikes at 25 rage with a 20-rage cost.

I reproduced the constructor incompatibilities through isolated signature checks. The supplied verification script identifies seven source-contract warnings.

**My assessment is that this is likely a public synchronization omission.** There is insufficient evidence to conclude that the internal HPC campaign used incorrect baselines.

Fortunately, your [HPC staging coordinator](https://github.com/erzhu419/BrainofCat/blob/770adca/o2o-dps/scripts/development_track_a_phase2_remote_v1.py#L279) already maintains source-file hashes.

The shortest resolution is to compare those staged manifests against GitHub, restore the missing companion versions, execute the existing 25-rage regression and run one paired canary per scenario on v29 and v30_B.

If the staged versions agree with the intended implementation, retain the existing campaign. There is no justification for automatically repeating all 16,192 evaluations.

### 1.3 How strong are the actual gains?

The most informative decomposition holds the base expert constant.

| Experiment | Native Cat | Macro only | Full Cat | Increment from micro |
| --- | --- | --- | --- | --- |
| Conf-1 equal_6 | 1655.1 | 1672.6 | **1710.0** | **+37.4** |
| Conf-1 route | 1334.9 | 1357.0 | **1396.0** | **+39.0** |
| Conf-2 equal_6 | 1655.1 | 1681.7 | **1698.0** | **+16.3** |
| Conf-2 route | 1334.9 | **1384.6** | 1353.3 | **−31.3** |
| Conf-3 equal_5 | 1589.0 | 1608.9 | **1671.7** | **+62.8** |

Conf-1 demonstrates the strongest architectural evidence.

- Layer 1 contributes **+17.5 DPS**.
- Layer 2 contributes another **+37.4 DPS** conditional on the fitted macro.
- Combined improvement reaches **+54.9 DPS**, with a 95% CI of [+37.0,+73.1].
- The improvement over M1 L8 is **+26.3 DPS**.

That is sufficient evidence to invest in compilation.

One statistical qualification matters. The present matrix lacks an options-only arm over an otherwise native expert. Consequently, it establishes conditional incremental gains, while strict additivity and interaction effects remain unidentified.

Add that inexpensive diagnostic lane during Phase 3 development.

### 1.4 Interpretation of the sensitivities

| Environment | FullCat improvement vs Cat / Contra | Assessment |
| --- | --- | --- |
| v29 equal_5 | +82.8 / +94.2 | Strong legacy-engine evidence |
| v30_B equal_6 | +54.9 / +55.1 | Primary confirmation |
| v30_full equal_6 | +62.2 / +62.0 | Encouraging calibration robustness |
| 100ms equal_6 | +61.4 / +57.1 | Strong high-frequency potential |
| historical_entry equal_6 | +41.2 / +60.6 | Encouraging entry-state robustness |
| precast R1-C | +54.5 / +69.2 | Promising, isolated feature effect unresolved |

Two corrections are necessary.

**First**, Conf-3 preserves the v29 executable and M1 scenario weighting, while using Phase 2 environmental improvements. It should be described as a legacy-engine comparison. An exact M1 environmental replication would require the old coupled-tick configuration.

**Second**, the claimed pure +49.5 DPS precast improvement combines the 16-seed +54.5 result and the 64-seed +5.0 result. Calculate the direct ON−OFF difference using the same first 16 Conf-1 seeds. The accompanying script implements this paired comparison when supplied with the original shards.

---

# Q2. Phase 3 Policy Synthesis

## 2.1 Compile one unified Track A card

**Yes. Use Cat as the default expert, Conf-1 as the reference controller, and selectively integrate verified Conf-2 mechanisms.**

This revises the earlier M1 preference for Contra based on the stronger calibrated evidence now available.

Hysteresis should remain a research challenger. Its route result of +68.1/+95.1 is impressive, although its incremental advantage over FullCat is only **7 DPS**, and its equal_6 performance is 4.7 DPS lower.

Maintaining two experts in the initial production resolver introduces additional state-management costs for a relatively small demonstrated advantage.

## 2.2 The most important discovery — the proposed S4 mechanism is incorrectly attributed

**The melee_count >= 8 guard cannot explain Conf-2's S4 improvement.**

The [actual S4 fixture](https://github.com/erzhu419/BrainofCat/blob/770adca/o2o-dps/configs/track_a/mvp_scenarios_dec2026_v1.json#L245) contains exactly five targets.

| Target | Arrival | Maximum HP |
| --- | --- | --- |
| 1 | 0 ms | 196,682 |
| 2 | 253 ms | 198,823 |
| 3 | 503 ms | 373,728 |
| 4 | 1,285 ms | 139,704 |
| 5 | 1,693 ms | 126,343 |

The [option feature extractor](https://github.com/erzhu419/BrainofCat/blob/770adca/o2o-dps/o2o_dps/track_a_option_teacher_v2.py#L33) caps melee count by physically attackable targets.

Therefore,

$$
\max_t \operatorname{melee\_count}(t)\leq 5<8.
$$

The [frozen distilled policy](https://github.com/erzhu419/BrainofCat/blob/770adca/docs/results_phase2_64seed/frozen_policies/distilled_options_splitA_d596004.json) provides the explanation.

| Guard | S4 reachability |
| --- | --- |
| O3: melee_count >= 8 | Impossible |
| O3_WW_FIRST: target_max_hp >= 115200 | HP predicate satisfied by all five targets |

The telemetry aggregates both variants into the O3 family. Consequently, the reported O3:2.5 is consistent with O3_WW_FIRST.

There is also a simultaneous macro change.

- Conf-1 S4 selects UNIVERSAL_TRACK_A_V2.
- Conf-2 S4 selects DELEGATE_ALL.

The observed **+231.1 DPS** belongs to the combined Conf-2 policy. Its advantage over Conf-1 is **+123.0 DPS**.

### Immediate coding recommendation

Run the following development-seed experiment before freezing the synthesized policy.

| Variant | Macro | Micro |
| --- | --- | --- |
| A | Universal | Conf-1 |
| B | Delegate | Conf-1 |
| C | Universal | Conf-1 + WW-first priority |
| D | Delegate | Conf-1 + WW-first priority |
| E | Delegate | Original Conf-2 |
| F | Delegate | Conf-2 without WW-first |

Additionally, test removing O4 competition.

Ordinary O3 already chooses Whirlwind first under certain conditions, including sufficient rage. Simply appending O3_WW_FIRST behind O3 could make the new rule unreachable.

Implement WW-first as an explicit variant-selection decision inside O3, and record every actual disagreement.

**This is probably the highest-value immediate experiment in the entire Phase 3 program.**

## 2.3 S5 — preserve the opener package

The S5 result is genuinely compelling.

| Policy | S5 DPS |
| --- | --- |
| Native Cat | 1189.7 |
| Conf-1 macro only | 1170.4 |
| Conf-1 full | 1176.9 |
| Conf-2 macro only | **1202.3** |
| Conf-2 full | **1202.3** |

The decomposition shows that changing macro tables gains **31.9 DPS**, while Conf-2 micro contributes zero on S5.

The 56/8 result provides strong evidence for the opener package.

However, three mechanisms change simultaneously.

- Stance rage loss decreases from 75 to 10.
- Rage cap loss decreases from 132 to 68.
- Potion, Bloodrage, Death Wish and Recklessness sequencing changes.

I recommend retaining S5_OPENER_STANCE_FIRST, including its resource-preservation logic, and testing the contribution of each component separately.

One particularly valuable blind spot is that the historical S5 fixture already contains Berserker Stance 2458. Sens-3 used the Conf-1 policy, leaving the synthesized opener's performance under historical entry unresolved.

The +1.1%–2.0% S5 ceiling should remain an empirical working hypothesis.

## 2.4 Why wholesale Conf-2 integration would be dangerous

Subtracting each experiment's macro-only arm from its full arm reveals the actual micro-layer contribution.

| Scenario | Conf-1 micro | Conf-2 micro |
| --- | --- | --- |
| S4 | +73.3 | **+231.1** |
| S5 | +6.5 | 0.0 |
| S6 | **+27.5** | −39.3 |
| R1-B | **+64.2** | −22.9 |
| R1-A | **+51.7** | −15.9 |
| R1-C | +1.0 | −55.1 |

Outside S4, Conf-2's micro layer averages **−26.64 DPS**.

This suggests that sparse distillation may have removed valuable coverage and altered option arbitration. The next teacher should collect counterfactual states from the selected Cat base, concentrating on option conflicts, abstentions and rejected proposals.

## 2.5 Recommended synthesis specification

| Component | Decision |
| --- | --- |
| Cat WarriorEvil | **Default base** |
| Hysteresis | Challenger |
| S5_OPENER_STANCE_FIRST | **Keep and verify historical entry** |
| UNIVERSAL_TRACK_A_V2 | Keep for appropriate cleave contexts |
| ROUTE_OPPORTUNITY_COST | Keep for explicitly known routes |
| O1 WW reserve | Keep |
| O2 proactive Slam admission | Keep, independently test pure 1T behavior |
| O3 Sweeping preparation | Keep |
| O3_WW_FIRST | **Highest-priority ablation** |
| O3 melee >= 8 | Experimental genuine 8+ packs only |
| O4 Execute retarget | Retain conditionally on reliable target observations |
| O5 long-CD pooling | Keep revised implementation |
| O2_SKIP standalone | Prune |
| O1_WHITE, O1_HOLD | Prune |
| Queue-cancelling O5 | Prune |
| Old swing-timer Slam blocker | Prune |
| allow_1t_precast | Default OFF until paired verification |

### A useful reality check on the +6% objective

Even retrospectively selecting the better FullCat result from Conf-1 and Conf-2 for every individual scenario produces approximately:

$$
\mathrm{DPS}=1734.7,\qquad
\Delta_{\mathrm{Cat}}=+4.81\%.
$$

That remains approximately **19.7 DPS below the +6% equal-weight target**.

This calculation is an optimistic diagnostic of simple policy selection. Reaching the next performance level will require productive interactions between options, improved cooldown allocation or genuinely new decisions.

---

# Q3. High-Leverage Lua Deployment Blind Spots

## 3.1 P0 — exact DELEGATE semantics

This is my highest-priority Lua engineering recommendation.

The current [PolicyBrain card](https://github.com/erzhu419/BrainofCat/blob/770adca/addon/O2OPolicyBrainCard.lua#L33) uses a [Fury baseline](https://github.com/erzhu419/BrainofCat/blob/770adca/addon/FuryWarriorBaseline.lua#L31) containing Bloodthirst.

Track A 21/30/0 has no Bloodthirst.

Returning false from the card also does not establish exact delegation. Your [Cleave action card](https://github.com/erzhu419/BrainofCat/blob/770adca/addon/O2OWarriorActionCards.lua#L50) can issue an action and subsequently return false.

Implement a pinned Cat resolver and distinguish four outcomes.

| Outcome | Required semantics |
| --- | --- |
| DELEGATE | Original expert retains its exact priority order |
| HOLD | Suppress only the specified resource |
| WAIT | Intentional decision to end the current action opportunity |
| PENDING | Submitted action awaiting confirmation |

A stale observation before submission may trigger delegation. A stale observation after a stance change or queue mutation must preserve pending state and prevent duplicate execution.

## 3.2 P0 — compile a stateful controller

The current [Lua compiler](https://github.com/erzhu419/BrainofCat/blob/770adca/o2o-dps/o2o_dps/compile_policy.py#L16) supports bounded static rules.

The [Phase 2 Python controller](https://github.com/erzhu419/BrainofCat/blob/770adca/o2o-dps/o2o_dps/track_a_phase2_control_v1.py#L186) recomputes decisions after individual substeps and commits macro state upon matching receipts.

Preserve that architecture.

纯文本

`Resolve(snapshot, memory, permissions)
Commit(proposal_id, receipt)
Reconcile(pending, observation)`

The most important parity test is the entire ordered decision trajectory, including rejected actions, resource masks, queue state, option memory and subsequent decisions.

A matching first proposed spell is insufficient.

## 3.3 Runtime hardening priorities

| Priority | Hazard | Recommended implementation |
| --- | --- | --- |
| **P0** | 172-slot scan | Cache slot identities and duplicate ranks. Recheck active queue state every press. Invalidate on slot, page, stance, macro, spellbook and profile changes. |
| **P0** | Melee enemy count | Maintain conservative lower and upper bounds on living, attackable, physically eligible targets. |
| **P0** | Boss detection | Separate confirmed Boss, Cat compatibility classification, active Boss set and current-target classification. |
| **P0** | Target HP | Track absolute HP availability explicitly. Never apply absolute thresholds to percentage-only observations. |
| **P0** | Slam timing | Maintain cast-start, delay, completion, failure and cancellation states. Preserve swing phase and distinguish queue acceptance from swing consumption. |
| **P0** | Missing state | Propagate known, observed_at, source, target_epoch and equipment_epoch through the entire pipeline. |
| **P0** | O4 targeting | Require reliable candidate identity, range, health trajectory, survival and return-target information. |
| **P0** | Shadow logging | Capture every decision before current pending-record coalescing. |
| **P1** | Track B | Isolate talent and equipment fingerprints, hand timers and expert memory. |

The Vanilla 1.12.1 event reference documents action-bar changes, macro updates, spellbook changes and cast lifecycle events. Their availability and payloads should be confirmed against the actual Turtle client and installed extensions. [GitHub](https://github.com/shagu/wow-vanilla-api/blob/master/events.md?utm_source=chatgpt.com)

### Three particularly important runtime discoveries

**1. A transient single-target observation can be misleading.**

S4 begins with only one target. Its remaining four arrive over 1.693 seconds.

S6 also begins with an elite, with the Boss arriving at 787 ms.

A naive melee_count == 1 opener classifier can therefore misclassify both encounters. Require positive Boss evidence and a reliable encounter context.

**2. Cat's internal Boss definition creates a classification collision.**

The [native implementation](https://github.com/erzhu419/BrainofCat/blob/770adca/o2o-dps/o2o_dps/track_a_native_capabilities_v1.py#L141) treats targets above 300,000 HP as Boss-like.

S4 includes a 373,728-HP elite.

Preserve that behavior for exact expert parity while maintaining a separate confirmed-Boss signal for the synthesized macro policy.

**3. O4 may be the largest simulator-to-client performance loss.**

The simulator provides complete per-target arrays, health trajectories, attackability, immunity and deterministic target indexes.

The client may expose only a subset.

R1-B reports 10.3 O4-family interventions on average. Measure FullCat performance with O4 disabled or restricted to genuinely observable candidates before allocating substantial engineering effort to retargeting.

## 3.4 Continuous Shadow logging

The current [Runtime.lua](https://github.com/erzhu419/BrainofCat/blob/770adca/addon/Runtime.lua#L1119) coalesces pending presses. The existing smoke infrastructure also stops its owned trace after reaching its sample target.

Retain the smoke workflow and add a separate continuous decision stream.

Record at minimum:

纯文本

`session_id, pull_id, decision_id, substep
policy_hash, observation_timestamp
known_mask, observation_age
base_action, macro_mode, option_variant
candidate_action, delegate_reason
submitted_action, receipt, rejection_reason
queue_before, queue_after, target_epoch
runtime_us, dropped_record_count`

Use bounded buffers with explicit sequence gaps and export per pull.

Shadow should measure observation coverage, timing, action disagreement, missed opportunities and execution feasibility. Counterfactual DPS still belongs in the simulator.

---

# Phase 3 Recommended Execution Pipeline

| Stage | Deliverable | Acceptance criterion |
| --- | --- | --- |
| **3.0** | Restore public source parity | Staged hash reconciliation and native 25-rage regression |
| **3.1A** | Runtime state and continuous Shadow | Reliable snapshots, explicit uncertainty, zero candidate side effects |
| **3.1B** | S4/S5 mechanism experiments | WW-first contribution and opener attribution understood |
| **3.2A** | Unified Python candidate | Frozen Cat-based controller using deployable observations |
| **3.2B** | Lua compiler and executor | 100% deterministic golden-trace parity |
| **3.2C** | Fresh Split D | ≥64 paired seeds per promoted route/environment |
| **3.3** | Track B regression and in-game Shadow | Equipment transitions, timing and observation consistency verified |

For Split D, I recommend retaining frozen Conf-1 as a mandatory comparator alongside L1–L4 and L8.

The most valuable new comparison is the progression from ideal simulator observations through client-observable features to the actual compiled Lua controller under delayed acknowledgments. This will quantify how much of the current performance survives deployment.

---

# Final decisions

## P0

1. Restore the missing public Phase 2 dependencies and establish native 20-rage Sweeping parity.
2. Correct the S4 attribution and isolate O3_WW_FIRST.
3. Implement exact Cat delegation and receipt-driven Lua substeps.
4. Remove dependence on unavailable encounter identifiers, future-wave knowledge and unverified target observations.
5. Validate the exact synthesized Lua artifact on untouched Split D before live execution.

## P1

1. Compute matched 16-seed precast ON−OFF effects.
2. Isolate O4 observability loss and Hysteresis switching benefits.
3. Verify S5 with historical Berserker entry.
4. Separate cross-faction, Shieldrender and Sweeping calibration effects.
5. Complete Track B dual-wield regression and continuous Shadow performance profiling.

**The strategic direction is correct.** Phase 2 has established sufficient evidence to move engineering resources into deployment. The most promising next breakthrough is to exploit the interaction between Whirlwind priority, Sweeping preparation, rage preservation and route-level cooldown allocation.

Proceed with Phase 3 immediately. Resolve the public synchronization issue in parallel.

**VERDICT: CONDITIONAL_PASS**

BrainOfCat_M2_Phase3_Review.md文档打开文件brainofcat_m2_audit.py代码打开文件
