# VERDICT: NEEDS_FIX

**Phase 2 is not ready for formal confirmation or a production-scale HPC campaign.** The audit reproduced causal leakage, asymmetric Sweeping Strikes eligibility, empty-residual baseline drift, unsafe expert switching, Python bridge interoperability failures, and incomplete seed-isolation enforcement.

The Go v30 implementation performed substantially better in isolation. Its mixed-profile reloads, calibration state and R1-C late-summon timing passed the live checks described below.

## Audit scope and evidence

| Check | Result |
|---|---|
| Python branch | `brainofcat/v2-phase2` |
| Audited commits | `a2dfdec` → `9d16bf0` |
| Frozen baseline | `ab22a29` |
| Changed tracked files | 17 |
| Phase 2 pytest | 25 passed, 2 deselected to avoid filesystem writes |
| Additional Track A regression tests | 123 passed |
| Mixed-profile Go bridge reloads | 66 checked |
| Independent-seed endurance check | 64/64 S4 runs completed |
| Frozen Phase 1 files and binary hashes | Verified |
| Workspace modifications | None |

All live reproductions used the supplied Linux binaries. Unless specified otherwise, the reproduction seed was `3046120001`.

Python source citations below are relative to `o2o-dps/o2o_dps/`, script citations to `o2o-dps/scripts/`, and Go citations to `wowsims-turtle/`.

# P0_ISSUES

## P0-01 — Future spawn information leaks into O3 decisions

**Severity: Scientific-integrity blocker. Reproduced live.**

The visible state itself correctly filters unavailable targets. However, the permission system derives Sweeping Strikes eligibility from the complete future attackability schedule and passes that information into online option arbitration.

The causal path is:

- `track_a_capability_parity_receipt_v1.py:132–162,187–229` constructs future activation windows.
- `track_a_capability_parity_receipt_v1.py:345–354,371` derives Sweeping permission from those windows.
- `track_a_native_capabilities_v1.py:413–418` stores the resulting permissions.
- `track_a_phase2_control_v1.py:192–193,242–246` passes denied resources to options.
- `track_a_option_teacher_v2.py:259–279,299–301` uses that permission for O3.

**Minimal reproduction**

Use S6, v30_B, Contra, `options=True`, `allow_1t_precast=True`. Change only future positive attackability timestamps to the simulation horizon of 95,306 ms.

| Observation at 0 ms | Original | Modified future |
|---|---|---|
| Visible `TrackAStateV1` | Identical | Identical |
| Attackable indexes | `(0,)` | `(0,)` |
| Native base action | Death Wish | Death Wish |
| Selected action | Sweeping Strikes | Death Wish |

The same behavior was reproduced on S4.

**Fix:** Separate offline structural capability auditing from online authorization. Runtime grants must depend on the build, inventory, configured permissions and currently observable state. Future activation windows must never determine an online action mask.

The vulnerable one-target precast setting defaults to false, but it is an exposed, supported configuration.

## P0-02 — O3 can override an explicit macro HOLD

**Severity: Macro contract violation. Reproduced live.**

`macro_allowed()` rejects Sweeping before the macro can express its intent whenever fewer than two melee targets exist.

- `track_a_native_capabilities_v1.py:271–273`
- `track_a_phase2_control_v1.py:151–160,192–193`
- `track_a_macro_v2.py:334–351`
- `track_a_option_teacher_v2.py:259–279,299–301`

Consequently, an intended HOLD never enters the blocked-resource set.

**Reproduction:** R1-C, v30_B, Contra, `S4_HOLD_SS_FOR_S6`, full options and one-target precasting enabled.

The first accepted action was Sweeping Strikes at **0 ms**. The second wave unlocked at 30,006 ms.

The same violation occurred with `S6_SS_ADD_WINDOW_ONLY` on S6.

**Fix:** Evaluate resource ownership and HOLD intent before testing whether USE is currently feasible. Every option must respect the resulting reservation, including one-target precasting.

## P0-03 — Sweeping Strikes costs disagree between native experts and Phase 2 options

**Severity: Baseline fairness and physics mismatch. Reproduced live.**

Go correctly implements the configurable cost.

- `sim/warrior/sweeping_strikes.go:48–60,103–105`

Python partially implements it.

| Component | v30_B cost behavior |
|---|---|
| Go native spell | 20 |
| M_O v2 | Configured 20 |
| Phase 2 shared prep | Configured 20 |
| O3 | Configured 20 |
| Cat native expert | Hardcoded 30 |
| Contra native expert | Hardcoded 30 |
| Legacy Bloodrage bridge | Hardcoded 30 |

Relevant sources:

- `track_a_phase2_environment_v1.py:125–138`
- `track_a_phase2_runner_v1.py:79–112`
- `track_a_native_capabilities_v1.py:97,581`
- `cat_warrior_evil_policy_v1.py:78–84,134,168–175`
- `contra260817_xxkbz_policy_v1.py:163–165,372–381`
- `track_a_capability_parity_receipt_v1.py:198,222`

The Python `AvailableAction` wire representation has no native cost field at `sim_bridge.py:122–133`. Phase 2 therefore reads the requested calibration, without independently verifying the registered cost.

**Live S4 v30_B reproduction**

| Expert | Time | Rage | Native SS legal | Expert choice | O3 choice |
|---|---:|---:|---|---|---|
| Contra | 1,250 ms | 25 | Yes | Wait | SS |
| Cat | 20,250 ms | 25 | Yes | Wait | SS |

An additional mismatch occurs with `sweeping_rage_cost=0`. Go interprets zero as the default 30, while Python options reject it at `track_a_option_teacher_v2.py:75–76`.

**Fix:** Resolve the effective cost once per session, preferably from native spell metadata. Propagate it through visible state, both experts, eligibility checks, prep, macro controllers, options and telemetry.

Until corrected, v30_B and v30_full comparisons can attribute improvements to a cost-model discrepancy.

## P0-04 — Empty residual changes the fitted M_E baseline

**Severity: Experimental fairness blocker. Reproduced live.**

Plain Native versus empty M_O v2 delegation passed. A fitted macro table selecting `M_E` exposes a different behavior.

- `track_a_phase2_runner_v1.py:86–112,119,225–230`
- `track_a_native_capabilities_v1.py:555–589`
- `track_a_phase2_control_v1.py:135–149,198–223`

Adding an empty option policy creates an `Arbitration` instance and changes the underlying legacy M_E execution path.

**Reproduction:** Use a `MacroV2PolicyTable` selecting `M_E`, then compare the same lane with and without `DistilledOptionPolicyV2()`.

| Scenario | Fixed expert | M_E DPS | M_E + empty guards DPS |
|---|---|---:|---:|
| S4, v29 | Cat | 2,890.48 | 2,887.77 |
| S4, v29 | Contra | 2,841.83 | 2,938.75 |
| S6, v29 | Cat | 1,488.49 | 1,667.95 |
| S6, v29 | Contra | 1,407.06 | 1,654.49 |

Both S6 experts first diverged at 5,250 ms. The intervention counters remained zero.

**Fix:** Establish one common base decision and acceptance path before applying options. An empty residual and a passive replay tape must preserve the complete original trajectory, including M_E preparation and Bloodrage behavior.

## P0-05 — DELEGATE can still change expert priority

**Severity: Three-state contract violation. Reproduced live.**

`MacroControllerV2.propose()` returns `DELEGATE` with reason `"prepare"` when Sweeping is intended but unavailable.

- `track_a_macro_v2.py:370–382`
- `track_a_phase2_control_v1.py:167–169,198–206`

Arbitration interprets this special delegation as authorization to force a stance change.

**Reproduction:** S4 v29, `S4_WW_CLEAVE_THEN_SS`, no options or factors, at 3,250 ms.

All eight evaluated macro resources reported `DELEGATE`.

| Expert | Original expert action | Arbitration result |
|---|---|---|
| Cat | `trinket.13` | `warrior.battle_stance` |
| Contra | `warrior.cleave` | `warrior.battle_stance` |

**Fix:** Represent preparation explicitly through the shared preparation interface. True DELEGATE must preserve native priority. Preparation must fall through when it cannot improve the current action without displacing a higher-priority native decision.

## P0-06 — HysteresisSwitcher exits while execution is unsafe

**Severity: PCL-PQM contract violation. Reproduced live.**

`track_a_phase2_control_v1.py:53–67` correctly measures entry hysteresis using elapsed milliseconds. Its exit path immediately resets to Contra when the one-target boss condition disappears, regardless of cast, queue or active option.

The switch happens at `track_a_phase2_control_v1.py:183–186`.

**Live S6 v30_B results**

| Seed | Time | Unsafe Cat → Contra transition |
|---|---:|---|
| 3046120001 | 53,000 ms | Heroic Strike queued |
| 3046120003 | 53,000 ms | Active O2 and 811 ms remaining on Slam |

**Fix:** Apply a shared safe-transition predicate in both directions. Record a pending transition when tactical conditions change during an active cast, queue or option.

## P0-07 — Training and evaluation seed isolation is incomplete

**Severity: Scientific-integrity blocker.**

Three independent gaps were verified.

### A. Option policy evaluation bypasses training-seed enforcement

`track_a_phase2_runner_v1.py:81–101` validates macro training seeds but accepts a directly supplied option policy trained on the current evaluation seed.

`track_a_phase2_runner_v1.py:191–196` checks serialized `train_seeds`, while `track_a_option_teacher_v2.py:443–468` reconstructs the authoritative seed set from `training_groups`.

Removing `train_seeds` from an otherwise valid serialized policy allowed an overlapping evaluation.

### B. Distillation cross-fitting splits the same seed across folds

`track_a_option_teacher_v2.py:816–846` groups by `(scenario_id, seed)`.

A synthetic dataset containing six scenarios, one identical seed and positive WAIT advantages produced:

- Support of six.
- Three cross-fitting folds.
- A learned WAIT guard.
- Only one unique training seed.

This does not establish independent-seed generalization.

### C. Seed zero aliases seed 19

- `track_a_macro_v2.py:506–509`
- `track_a_phase2_runner_v1.py:74–75,285–289`
- `track_a_historical_build_v1.py:316`
- Go `sim/o2o/environment.go:299–304`

The request defaults to random seed 19. Go applies the command seed only when it is nonzero.

S4 Native Contra v30_B produced identical damage of `63391.72532690232` for seeds 0 and 19.

**Fix:** Validate canonical seed identities at every execution boundary, reject zero, derive option training seeds from validated groups, and cross-fit by whole seed across scenarios. Require an explicit held-out seed set for formal option training and confirmation.

## P0-08 — Relative armor receipts fail on all three routes

**Severity: Python ↔ Go wire-contract blocker. Reproduced live.**

Python emits the relative flag correctly:

- `sim_bridge_dynamic_v2.py:117–140`
- `sim_bridge_dynamic_v6.py:215–220`

Go correctly schedules relative events against realized unlocks:

- `sim/o2o/route_death_gate_v1.go:404–415`

However, the Python receipt parser compares each returned receipt against the original input position and original offset.

- `sim_bridge_dynamic_v4.py:662–677`
- `sim_bridge_dynamic_v2.py:1295–1297,1326–1337`

Go supplies execution order, original schedule indexes and realized times.

| Route, v30_B empirical | Relative armor events | Live evaluation | `dynamic_armor_receipts()` |
|---|---:|---|---|
| R1-C | 36 | Passed | Failed |
| R1-B | 54 | Passed | Failed |
| R1-A | 70 | Passed | Failed |

All three raised:

```text
SimBridgeProtocolError: armor receipt differs from its scheduled event
```

`validate_session()` itself passed because it checks binding identity, generation, digest and armor ownership without validating armor receipts. See `track_a_capability_parity_receipt_v1.py:574–589`.

The capsule explicitly acknowledges this outstanding incompatibility in `simulator_patches/wowsims-turtle/o2o-v30/README.md:62–64`.

**Fix:** Match receipts by `schedule_index`, verify uniqueness and execution ordering, calculate realized relative times from gate receipts, and handle unresolved cancellations separately. Require reconciled armor evidence for formal calibrated runs.

## P0-09 — Python bridge reuse fails when switching from v6 to v4

**Severity: Bridge-reuse crash. Reproduced live.**

A persistent `SimulatorBridgeDynamicV6` instance retains its previous route binding after a subsequent nonroute load.

- `sim_bridge_dynamic_v6.py:907–908,971–986`
- `sim_bridge_dynamic_v4.py:575,605–610`

**Minimal reproduction**

1. Load R1-C using `load_dynamic_v6` and v30_B.
2. Load S6 using `load_dynamic_v4` and default calibration.
3. Call `state()` or `configure_press_clock()`.

Both loads succeed. The next state validation raises:

```text
SimBridgeProtocolError: state lacks route_death_gates
```

The same sequence passed when exercised directly through the raw Go JSON protocol.

**Fix:** Clear every obsolete schema-specific binding on each load. Add mixed v4 → v6 → v4 and v6 → v4 → v6 regression tests.

Current single-scenario sharding generally avoids this sequence. The reusable Python bridge API remains broken.

## P0-10 — Valid S4 calibration profiles are rejected

**Severity: Guaranteed campaign failure for affected profiles. Reproduced live.**

- `track_a_phase2_environment_v1.py:119–138`
- `track_a_phase2_runner_v1.py:142–143`
- Go `sim/core/track_a_calibration.go:81–85`
- Go `sim/o2o/environment.go:878`

S4 has no boss and no restricted-school target. Both `v30_A` and `v30_armor_only` therefore resolve to effective default physics.

Go intentionally canonicalizes these controls to `nil`. Python treats any nonempty calibration dictionary as requiring `track_a_v30_active=True`.

Both profiles produced:

```text
ValueError: configured v30 calibration lacks native activation evidence
```

**Fix:** Validate the expected effective activation status after normalizing calibration defaults. Independently establish v30 binary identity.

## P0-11 — HPC coordinator selects an incompatible bridge by default

**Severity: HPC launch blocker.**

- `development_track_a_phase2_remote_v1.py:288,298–303`
- `development_offline_route_d6_remote_v1.py:92–95`
- `development_track_a_phase2_worker_v1.py:68–77`

The default bridge remains v29 regardless of `--v30-profile`.

A read-only dry run using `submit --dry-run --v30-profile v30_B` generated 384 planned shards using the v29 SHA-256.

A local reproduction with that binary failed on:

```text
unknown field "track_a_v30_calibration"
```

Explicit v30 selection succeeded.

**Fix:** Automatically select a compatible binary and verify it against the capsule manifest before staging. Reject incompatible overrides and preflight every requested scenario/profile combination.

## P0-12 — HPC transport and bridge operations can wait indefinitely

**Severity: Scale-safety blocker.**

The coordinator inherits unbounded transport retries.

- `development_track_a_phase2_remote_v1.py:143–153,184,198,269–281`
- `development_track_a_phase1_remote_v1.py:132–134,158–176`
- `development_offline_route_d6_remote_v1.py:823–840`

A stubbed sequence of 125 consecutive timeouts still triggered a 126th attempt.

The bridge request path also blocks indefinitely on `stdout.readline()` at `sim_bridge.py:990–1000`. Generated tasks have no explicit shard watchdog at `development_track_a_phase2_remote_v1.py:119–132`.

The outer canary timeout cannot interrupt a blocked RPC.

**Fix:** Add absolute deadlines across retries, a bounded transport retry budget, bridge response timeouts and a worker-level watchdog. Terminate stalled child processes and preserve failure evidence.

## P0-13 — Resume validation can accept incomplete scientific results

**Severity: Result-integrity blocker. Reproduced in memory.**

- `track_a_phase2_runner_v1.py:296–330,359–369`
- `development_track_a_phase2_worker_v1.py:52–59,81–86`
- `development_track_a_phase2_remote_v1.py:214–235,242–248`

A valid S4 v30_B option-collection shard was independently modified in memory.

| Modification | Resume validation | Reduction |
|---|---|---|
| Remove all advantage rows and retain only `branch_0` | Passed | Passed |
| Remove `switcher_transitions` | Passed | `KeyError` |
| Change v30 activation evidence to false | Passed | Passed |
| Substitute a fabricated realized build hash | Passed | Passed |

The first case is particularly significant because live Gate 1 requires at least two policy receipts at `track_a_capability_parity_receipt_v1.py:695–696`.

**Fix:** Require complete reducer fields, nonempty and uniquely identified option forks, DELEGATE/WAIT coverage per entry, exact receipt-to-branch correspondence, and validated native activation and realized build identities.

# P1_ISSUES

## P1-01 — Physical immunity handling is incomplete on the Python side

`track_a_native_capabilities_v1.py:476–478,504–518` correctly subtracts immune targets from `melee_count` and `nearby_count`.

It retains them in `attackable_target_indexes` and the visible health maps.

| Component | Behavior |
|---|---|
| Cat / Contra | Corrected melee counts, no general immune-primary avoidance |
| M_O v2 | Uses corrected counts |
| O1–O3 | Uses physically valid melee counts |
| O4 | Excludes immune candidates, incomplete return-target filtering |
| O5 | Includes immune-target HP in wave TTK |
| Teacher legal actions | Includes immune retarget indexes |

See `track_a_option_teacher_v2.py:31–35,106–122,329–331,351–365,613`.

In a custom S4 v30_B fixture with target 0 restricted to Frost, both experts continued attacking the immune primary while other physical targets existed. Cat attempted Execute at 18,750 ms and received a zero-damage miss.

Go correctly rejected physical damage and filtered secondary targets at `sim/core/spell_result.go:316–320,352–357` and `sim/warrior/heroic_strike_cleave.go:44–57`.

**Recommendation:** Expose separate physical-target and general attackability sets, with explicit rules for primary retargeting, pooling and nonphysical actions.

## P1-02 — Default option collection provides very limited training coverage

`development_track_a_phase2_worker_v1.py:33` and `track_a_phase2_runner_v1.py:203` default to `max_entries=1`.

`track_a_option_teacher_v2.py:697–706` prioritizes novel variants in chronological order and then truncates.

Across all six scenarios on the tested v30_B seed, there were 60–256 eligible entries per scenario. Every first entry offered only `O1` and `O1_HS`, alongside the mandatory WAIT and DELEGATE comparisons.

This establishes a coverage problem even though selection does not depend on the observed outcome.

**Recommendation:** Stratify collection by option family, encounter phase and base action. Publish coverage counts before distillation. Require represented O1–O5 families for any claim of five-option training.

## P1-03 — DELEGATE replay is ambiguous with an existing option policy

At `track_a_option_teacher_v2.py:522–526`, a DELEGATE intervention preserves the previously selected option. Validation at lines 662–665 requires reproduction of the reference trajectory.

With a supplied WAIT guard, a DELEGATE fork therefore selected WAIT again even though the underlying expert selected Berserker Stance.

This is valid as a no-intervention reference, but it does not measure delegation to the underlying expert.

**Recommendation:** Distinguish reference replay from explicit expert delegation and record the actual underlying base action separately.

## P1-04 — Additional wire round-trip incompatibilities

The following were reproduced:

- `dynamic_target_semantics_config_from_wire_v4()` rejects its own calibrated output because the exact field list omits the calibration object at `sim_bridge_dynamic_v4.py:242–257`.
- The same parser rejects relative armor flags at `sim_bridge_dynamic_v4.py:338–359`.
- Legacy dynamic-v2 and v3 typed loads reject the additional Go target fields at `sim_bridge_dynamic_v2.py:1120–1131`.
- The v4 typed parser accepts `base_armor` and `physical_immune` but drops them from its typed representation at `sim_bridge_dynamic_v4.py:459–467,1516–1537`.
- Python rejects simultaneous absolute-zero and relative-zero armor events for the same target at `sim_bridge_dynamic_v2.py:1788–1793`. Go distinguishes these events at `sim/o2o/dynamic_target_semantics_v2.go:264–290`.

**Recommendation:** Add bidirectional schema tests covering all emitted v30 fields, legacy defaults and both armor clock domains.

## P1-05 — R1-C opening cohort and R1-A/B late-add timing require explicit disclosure

R1-C late summons correctly shift with the realized unlock. Its opening cohort is deliberately simplified.

`track_a_phase2_environment_v1.py:183–195` unlocks all five initial S6 targets together despite original arrival offsets of 0, 713, 787, 1,137 and 2,680 ms.

Additionally, R1-A and R1-B retain the frozen absolute clock for late boss summons. Only R1-C invokes summon shifting at lines 528–529.

Observed empirical v30_B results:

| Route | Nominal boss pull | Actual pull | Late-add timing drift relative to pull |
|---|---:|---:|---:|
| R1-A | 115,049 ms | 117,044 ms | −1,995 ms |
| R1-B | 70,734 ms | 70,460 ms | +274 ms |

These assumptions are inherited from M1. They can influence AoE opportunity comparisons when policies clear earlier or later.

**Recommendation:** Use unlock-relative schedules consistently across routes or explicitly identify the fixed-clock cases as a sensitivity model.

## P1-06 — Empirical armor does not expose empirical Sunder stacks

The empirical path disables native armor debuffs and applies effective armor directly.

- `track_a_historical_build_v1.py:310–313`
- `track_a_phase2_environment_v1.py:198–203`
- Go `sim/o2o/dynamic_target_semantics_v2.go:550–564`

However, `track_a_native_capabilities_v1.py:489–490` derives Sunder stacks exclusively from aura 11597.

With empirical armor, live armor changed but no equivalent Sunder aura was visible. The Sunder-five conditions at `track_a_macro_v2.py:327–340` therefore cannot recognize the recorded five-stack transition through that feature.

**Recommendation:** Expose the realized empirical stack state or implement these guards using an explicitly defined observable armor condition.

## P1-07 — Fixture fallback, telemetry and scale assurance

- **Fixture fallback:** `track_a_phase2_environment_v1.py:168–169` silently selects raid-trajectory pacing if the requested S6 fixture is absent. Require the fixture for formal calibrated runs.
- **Telemetry:** `track_a_phase2_control_v1.py:99–133,260–271` and `track_a_option_teacher_v2.py:530–548` count intentional waits as accepted interventions. Separate acknowledged waits, accepted native submissions and option entry counts.
- **H1 coverage:** The live S4 v30_B 64-lane factorial run produced zero H1 eligibility. This establishes no H1 effect for that sample. It also means the sample cannot validate effectiveness of that factor.
- **Reduction memory:** `development_track_a_phase2_remote_v1.py:214–238` retains every decoded shard and constructs the complete compressed response in memory. A synthetic 64-copy ablation reduction increased resident memory from approximately 43 MiB to 108 MiB and completed successfully. Memory scales with the entire panel.
- **Canary coverage:** `development_track_a_phase2_remote_v1.py:73–79` exercises only the first scenario. A successful S4 canary can miss guaranteed failures such as R1-C with legacy coupled ticks or empirical routes on v29.

## P1-08 — Go regression references changed

The v30 patch changes the warrior test reference mechanism.

- `sim/core/test_suite.go:177–188`
- `sim/warrior/dps_warrior/dps_warrior_test.go:16`
- `sim/warrior/tank_warrior/tank_warrior_test.go:16`

The supplied `with_db` reference constants match the recorded pre-edit v29 reference checksums. This supports their provenance.

Formal reporting should distinguish regression against these captured v29 references from regression against the older Phase 1 `.results` files. The distinction is documented in `simulator_patches/wowsims-turtle/o2o-v30/README.md:114–126`.

# VERIFIED_OK

## 1. Causal observation and macro implementation

The following checks passed outside the identified exceptions.

- `track_a_native_capabilities_v1.py:460–532` constructs visible health, target classifications, boss indexes, immunity and armor information from active, living targets.
- `track_a_option_teacher_v2.py:100–122` computes TTK using observed HP changes and resets memory on wave transitions.
- No direct online read of the S6 background fixture, future kill times, true remaining wave duration or retrospective Execute boundaries was found in the expert, macro or option decision functions.
- `track_a_macro_v2.py:175–210` nominates and prices the selected DP package using the same assignment and a skip-cell opportunity-cost calculation.
- `track_a_macro_v2.py:296–308` rejects unsupported, expired and nonpositive net gains. The old negative-gain floor is absent from v2.
- Early release requires an explicit entry trigger. The former general multi-target delay bypass remains confined to the legacy v1 implementation.
- `track_a_macro_v2.py:360–395` verifies proposal identity, action reference, acceptance time and native cooldown start before consuming a cursor or stock.
- Named-resource HOLD masking permits unrelated actions in the tested cases.
- `fit_macro_v2_policy` rejects explicitly overlapping training/evaluation seeds, duplicate training seeds and subsequent macro-table evaluation on a recorded training seed, subject to the zero-seed exception.

## 2. Empty Native delegation and option replay

All **12 comparisons** across six scenarios and both fixed experts matched under v30_B for empty M_O v2 versus Native on the tested seed.

The accepted action ledgers, durations and total damage were identical.

The exception is the fitted M_E selection documented in P0-04.

The teacher correctly enumerates DELEGATE, WAIT and offered options at selected entries. It verifies prefix identity, native action receipts, no-cast decisions and terminal reference reproduction.

See `track_a_option_teacher_v2.py:598–665,683–732`.

No general cast-only selection filter was found.

## 3. Go v30 state hygiene

**Passed the mixed-profile raw bridge checks.**

A single v30 process handled 66 alternating v4/v6 loads across different calibration profiles. Each was compared with independently launched processes.

The sampled results matched for:

- Cross-faction Strength and Attack Power.
- Sweeping cost, duration and charge behavior.
- Shieldrender activation and aura state, including a forced high-PPM test.
- Target immunity and armor.
- Power, damage and rage metrics.

The relevant state is scoped to the simulation, player or rage bar:

- `sim/o2o/environment.go:299–318`
- `sim/core/environment.go:56–59,143–144`
- `sim/core/buffs.go:221–223`
- `sim/core/shieldrender.go:24–47`
- `sim/core/rage.go:234–240`
- `sim/warrior/sweeping_strikes.go:49–60`

No cross-profile Go singleton leakage was observed. The Python binding defect in P0-09 remains separate.

## 4. S6 fixture and R1-C timing

The S6 fixture passed canonical hash, manifest association, target registry and damage-budget checks.

All 25 targets reconciled their pre-tail non-focal damage budgets, totaling **3,931,166 damage**.

R1-C retained its exact 8,069 ms inter-wave gap. I also perturbed S4 background damage in memory to force earlier and later clears.

| S4 background multiplier | Realized S6 unlock | First late spawn offset | First late-target background offset |
|---:|---:|---:|---:|
| 1.30 | 25,069 ms | 52,991 ms | 53,031 ms |
| 1.00 | 30,506 ms | 52,991 ms | 53,044 ms |
| 0.92 | 32,006 ms | 52,991 ms | 53,044 ms |

All 20 late summon offsets matched the fixture across these runs. Background damage followed the realized pull, subject to the configured 50 ms environment grid.

The implementation is at `track_a_phase2_environment_v1.py:267–358,524–537`.

## 5. Gate 1 capability parity

The runner shares the scene, profile configuration, initial resources, environment clock and policy press settings across treatment arms.

The live parity verifier compares build identity, gear, talents, trinkets, consumes, buffs, armor ownership, permissions, physical resource bindings and clocks at `track_a_capability_parity_receipt_v1.py:635–727`.

Representative live v30_B checks passed:

| Mode | Scenario | Verified lanes/receipts | Gate 1 |
|---|---|---:|---|
| `diag_2x2` | S5 | 8 | PASS |
| `diag_2x2` | S6 | 8 | PASS |
| `ablation_h1_h3` | S4, both experts | 64 | PASS |
| `phase2_matrix` | S4 | 11 | PASS |
| `phase2_matrix` | R1-C | 11 | PASS |
| `option_collect` | S4 | 5 | PASS |
| `option_collect` | S6 | 5 | PASS |
| `option_collect` | R1-A | 5 | PASS |

These results establish structural capability parity in the sampled executions. They do not resolve the behavioral fairness defects in P0-03 and P0-04.

## 6. Frozen baseline and patch integrity

All four frozen Phase 1 modules and `configs/track_a/mvp_scenarios_dec2026_v1.json` have zero diff against `ab22a29`.

| Artifact | SHA-256 prefix | Result |
|---|---|---|
| v29 Linux | `33f26bf9efddbb25` | PASS |
| v29 Windows | `c32ee4c0862edc33` | PASS |
| v30 Linux | `047b00939fb29d30` | PASS |
| v30 Windows | `37e8aa67f57c1896` | PASS |
| v30 patch | `d1596ef7e38847c6` | PASS |

Full hashes matched `simulator_patches/wowsims-turtle/o2o-v30/manifest.json`.

The 448-file v29 source aggregate, 454-file v30 source aggregate, all 27 changed Go paths, embedded database and test-reference hashes matched. Forward and reverse patch application checks passed without applying changes.

## 7. HPC mechanics and endurance

Verified in source and local checks:

- MOTD-resistant `TRACK_A_JSON:` extraction, including duplicate and missing response rejection.
- SHA-256 verification of supplied bridge and policy artifacts.
- `GOMAXPROCS=1` and `OMP_NUM_THREADS=1` in generated tasks.
- Revision-specific staging and content-based delta selection.
- Atomic shard publication.
- Compact normal output with replay traces excluded from published lane scores.
- Completed-shard and active-task skipping.

The independent 64-seed S4 v30_B Contra full-option run reused one bridge process.

| Completed seeds | Python RSS | Go RSS |
|---:|---:|---:|
| 1 | 39.6 MiB | 52.8 MiB |
| 16 | 40.0 MiB | 57.0 MiB |
| 32 | 40.0 MiB | 58.8 MiB |
| 64 | 40.0 MiB | 56.6 MiB |

All 64 runs cleared with zero technical invalids. No sustained memory growth was observed in this workload.

This was a local endurance test. No remote HPC jobs were submitted, and the complete multi-scenario 64-seed campaign was not executed.

---

## Recommended release disposition

| Component | Disposition |
|---|---|
| Frozen M1 baseline | **PASS** |
| Go v30 capsule integrity | **PASS** |
| Go per-load state isolation | **PASS — sampled** |
| R1-C late-summon timing | **PASS — sampled** |
| Online zero-leakage | **FAIL** |
| M_O v2 three-state contract | **FAIL** |
| Empty-residual exact delegation | **FAIL — M_E selection** |
| Seed isolation | **FAIL** |
| Python ↔ Go v30 wire contract | **FAIL** |
| Structural Gate 1 parity | **PASS — sampled** |
| Formal experimental fairness | **FAIL** |
| HPC production readiness | **FAIL** |

**Release recommendation: HOLD formal confirmation.** Correct P0-01 through P0-13, add regression tests for each reproduced failure, then repeat the paired evaluation with fresh held-out seeds.

The audit was entirely read-only. No tracked files, binaries, fixtures, patches or existing results were modified.