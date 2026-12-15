# Independent Tier-L Audit — Phase 3

**VERDICT: FAIL — P0 correctness issues remain.**

The requested regression suites pass, the Lua 5.0 syntax checks pass, and compiler output is reproducible. Independent runtime probes nevertheless exposed failures in receipt reconciliation, Track A delegation, Shadow attribution, and cross-track isolation.

**I recommend withholding Live deployment and exact-parity certification until the P0 issues are resolved.**

## 1. Audit scope and reproducibility

| Check | Result |
|---|---|
| Nested branch | `brainofcat/v2-phase3` |
| Nested HEAD | `1d1b2a7038a45e61d204a0a2eb9397f0d2e452d0` |
| Tracked working-tree changes | None |
| Lua interpreter | Lua 5.0.3 |
| Lua compiler | Lua 5.0.3 |
| Repository modifications during audit | None |

The root addon directory is outside the nested Git repository. I verified its five specified files directly and confirmed their SHA-256 hashes remained unchanged throughout the audit. The pre-existing untracked `.track-a-stage-f943mcuo/` directory was untouched.

### Independent test results

| Test suite | Passed |
|---|---:|
| `test_track_a_phase3_lua_v1.py` | 22 |
| `test_compile_policy.py` | 9 |
| `test_shadow_checkpoint_addon_contract.py` | 6 |
| `test_shadow_checkpoint_smoke_addon_contract.py` | 3 |
| `test_shadow_pair_export_addon_contract.py` | 9 |
| `test_addon_calibration_contract.py` | 68 |
| **Requested suites** | **117** |
| Additional runtime, Cat2 bridge and Fury Shadow contracts | 35 |
| Additional Phase 2 and pinned Cat reference checks | 9 |
| **Total** | **161** |

**161 tests passed, plus 15 subtests. Zero test failures.** The Phase 3 tests ran with `LUA50=/tmp/boc-lua/bin/lua`, so their interpreter-dependent comparisons actually executed.

Additional in-memory Lua probes described below exposed failures outside those passing tests. I did not perform an in-game Turtle WoW combat session.

## 2. Strict Lua 5.0 and compiler verification

### Syntax — PASS

An independent scan found zero forbidden constructs in every requested file.

| File | `#` | `%` | `...` | `select()` | `string.match` | `luac -p` |
|---|---:|---:|---:|---:|---:|---|
| `addon/Runtime.lua` | 0 | 0 | 0 | 0 | 0 | PASS |
| `addon/O2OPolicyBrainCard.lua` | 0 | 0 | 0 | 0 | 0 | PASS |
| `addon/TrackAPolicyBrainV1.lua` | 0 | 0 | 0 | 0 | 0 | PASS |
| `addon/GeneratedTrackAPolicyV1.lua` | 0 | 0 | 0 | 0 | 0 | PASS |
| `o2o-dps/o2o_dps/track_a_policy_v1.lua` | 0 | 0 | 0 | 0 | 0 | PASS |

All 18 TOC-loaded Lua files also passed Lua 5.0.3 compilation. A complete TOC-order initialization with mocked WoW UI APIs succeeded.

The ordering in [BrainOfCat.toc](BrainOfCat.toc#L10-L27) correctly initializes Runtime, the Track A adapter, generated controller, policy card, bridge, calibration modules, checkpoint modules and ExpertTrace.

### Compiler determinism — PASS

Independent regeneration under `PYTHONHASHSEED=1`, `23`, and `8888`, including reversed JSON key order, produced byte-identical output.

- Size of generated artifact — **30,165 bytes**
- SHA-256 — `d8514b07b821db73f923de9845802af42bdd382597c309a7845ad3f94869ac45`

No nondeterministic compiler output was observed.

## 3. Controller and delegation audit

| Contract | Assessment |
|---|---|
| Zero Bloodthirst in Track A chooser, adapter and compiled policy | PASS |
| Dynamic Sweeping costs 20 / 30 / zero → 30 | PASS |
| Sweeping off-GCD lane | PASS |
| O4 disabled by default | PASS |
| Single-target precast disabled by default | PASS |
| No scenario UUID dependency | PASS |
| Future-wave information restricted to declared route permissions | PASS |
| Matching proposal ID and accepted receipt in `Commit` | PASS |
| Rejected, mismatched and duplicate receipt handling | PASS |
| Basic masked HOLD re-evaluation | PASS |
| Intentional WAIT prevents Live fall-through | PASS |
| Fresh epoch changes and ordinary pending timeout | PASS |
| Stale observation protection | **FAIL** |
| Exact Phase 2 arbitration and option parity | **FAIL** |
| Complete pinned Cat delegation | **FAIL** |

The pure controller's `Commit` implementation at [track_a_policy_v1.lua:47–72](o2o-dps/o2o_dps/track_a_policy_v1.lua#L47-L72) correctly protects direct stock and cursor mutation. The surrounding lifecycle can still supply an invalid acceptance or repeat an already accepted action.

### P0-01 — Stale ExpertTrace snapshots bypass track and epoch invalidation

[O2OPolicyBrainCard.lua:43–69](addon/O2OPolicyBrainCard.lua#L43-L69) copies the trace entry's original state. The controller compares field timestamps against that snapshot's frozen `nowMs`.

I reproduced the following sequence using the real `ExpertTrace.Start()` wrapper.

| Observation | Value |
|---|---|
| Trace entry | Track A, target/equipment epochs 2/2 |
| Before policy card executes | Switch to Track B, emit target and equipment changes |
| Actual current epochs | 3/3 |
| Snapshot age | 2,000 ms |
| Live submitted action | **Sweeping Strikes** |

The continuous stream correctly reported the 2,000 ms observation age, but dispatch had already occurred.

I also reproduced an expired proposal being submitted again from its old frozen snapshot.

**Required correction:** Check current time, target epoch, equipment epoch and track immediately before submission. An invalidated snapshot must lose execution authority.

### P0-02 — Reconcile accepts evidence predating its own proposal

[track_a_policy_v1.lua:96–109](o2o-dps/o2o_dps/track_a_policy_v1.lua#L96-L109) accepts cooldown evidence subject to general freshness checks. It does not establish that the evidence occurred after submission.

Independent reproduction:

| Event | Time |
|---|---:|
| Sweeping cooldown observation reporting 28 seconds | 101,450 ms |
| Sweeping proposal | 101,600 ms |
| Reconciliation | 101,700 ms |

The older observation advanced the Sweeping cursor to `1` and activated O3 without a matching receipt.

The Python oracle shares this defect.

### P0-03 — Same-press replay can exhaust consumable stock

Phase 2 maintains a per-press `seen` set in [track_a_phase2_control_v1.py:179–222](o2o-dps/o2o_dps/track_a_phase2_control_v1.py#L179-L222). Phase 3 has no equivalent protection after synchronous acceptance clears pending memory.

Using one unchanged observation and decision ID:

| Substep | Accepted action | Remaining Juju stock |
|---|---|---:|
| 1 | `item.juju_flurry` | 2 |
| 2 | `item.juju_flurry` | 1 |
| 3 | `item.juju_flurry` | 0 |

The live adapter reproduced this behavior with mocked synchronous item receipts and unchanged cooldown observations.

The normal Cat2 stop bit limits exposure during an ordinary configuration traversal. The controller still violates the same-press replay contract.

### P0-04 — Pinned Cat boss and target-age semantics diverge

[Runtime.lua:1155–1163](addon/Runtime.lua#L1155-L1163) correctly distinguishes confirmed bosses from the strict `>300000` health threshold. It omits the pinned Cat `RAREELITE` classification and named boss exceptions in [track_a_native_capabilities_v1.py:141–145](o2o-dps/o2o_dps/track_a_native_capabilities_v1.py#L141-L145).

A reproduced rare-elite case with 10% HP, Flurry and 2.5 seconds of swing time produced:

- Runtime classification — `targetIsCatBossLike=false`, choosing **Execute**.
- Pinned classification — `targetIsCatBossLike=true`, choosing **Slam**.

There is also a target-age discrepancy. The Python native adapter resets `combat_age_ms` when the target changes. Runtime retains the original combat-entry timestamp.

After twelve seconds of combat and a target swap, the Lua delegate immediately selected `trinket.13`. The pinned Cat three-second target-age gate would still be closed.

### P0-05 — O2 and O5 differ from the Phase 2 reference

I compared these decisions directly against the original Phase 2 option implementation.

| Reproduced state | Phase 2 | Phase 3 Lua |
|---|---|---|
| O5, next wave declared, TTK 2,500 ms, 25 rage, Cleave queued, Death Wish ready | Preserve queue | `cancel_queue` |
| O2, Hamstring base, projected HP 20.25% | Hamstring | Slam |
| O2, Hamstring base, projected HP 19% | Hamstring | WAIT |

Relevant reference code is in [track_a_option_teacher_v2.py:262–273](o2o-dps/o2o_dps/track_a_option_teacher_v2.py#L262-L273) and [432–439](o2o-dps/o2o_dps/track_a_option_teacher_v2.py#L432-L439).

The Phase 3 Python oracle duplicates these differences. Passing Python-versus-Lua comparisons therefore cannot establish Phase 2 equivalence.

### P0-06 — Zero-based wave identity breaks Python/Lua parity

Python treats numeric zero as false when resolving `waveId`. Lua treats it as true.

I submitted Sweeping on wave `0`, then reconciled on wave `1` with a cooldown observation.

| Result | Lua | Python |
|---|---|---|
| Initial wave identity | 0 | 1 |
| Pending proposal invalidated | Yes | No |
| Sweeping cursor | Unchanged | 1 |
| Active option | None | O3 |

This affects zero-based replay inputs. The ordinary string-valued checkpoint pull IDs avoid this particular discrepancy.

## 4. Runtime hardening audit

### Action-bar cache — PASS with one execution-path exception

[Runtime.lua:274–385](addon/Runtime.lua#L274-L385) successfully implements:

- A 172-slot identity scan.
- Incremental slot invalidation.
- Page, bonus-bar, shapeshift, spellbook, macro, binding and world invalidation.
- Per-press `IsCurrentAction` sampling.
- Ambiguous binding and contradictory queue rejection.
- Both HS and Cleave observability before returning `KEEP`.

The exception occurs when executing queue cancellation.

### P0-07 — Hidden rank gate makes queue cancellation stall

Runtime recognizes lower-rank Heroic Strike and Cleave bindings. The adapter delegates cancellation to the installed `Cat2.WarriorCancelHeroic()` helper.

The installed helper at `../Cat2/Core/CatEvent-Warrior.lua:421–459` rescans all 172 slots and recognizes only IDs `25286`, `20569`, and `45961`.

I loaded those actual Cat2 functions into the Lua fixture.

| Active HS spell ID | Cancellation result | ClearTarget calls |
|---|---|---:|
| 78 | Rejected, `no_matching_sink` | 0 |
| 78, next press | Rejected again | 0 |
| 25286 | Submitted, queue becomes KEEP | 1 |

Both failed presses returned `stopped=true`. `StartAttack()` was still called.

This is a concrete hidden execution gate capable of repeatedly consuming the press.

### P0-08 — Missing and stale observations reach DW and Shadow decisions

Runtime records explicit known flags, and the Track A controller checks its mandatory inputs. Other consumers bypass those protections.

With Track B, 15 rage, missing target health and missing GCD, I observed:

```text
gcdKnown                 false
targetPercentHealthKnown false
candidateShadow.gcd[1]   warrior_execute
shadowSample.status      pending
```

The inactive Fury resolver consumes zero-filled values at [FuryCombinedCandidateShadowV1.lua:67–73](addon/FuryCombinedCandidateShadowV1.lua#L67-L73).

A separate DW snapshot with a nine-second-old player refresh still produced a Cleave recommendation.

[ShadowCheckpoint.lua:178–185](addon/ShadowCheckpoint.lua#L178-L185) also accepts the zero-filled GCD as a partial observation without checking `gcdKnown`.

The missing-health Execute reproduction was an inactive Shadow proposal. It can corrupt paired evaluation data even when no live Execute is submitted.

### P0-09 — Action readiness omits physical target legality

[Runtime.lua:1077–1100](addon/Runtime.lua#L1077-L1100) derives several readiness flags from cooldown availability alone.

I reproduced a live Execute submission with:

- Current target explicitly outside melee range.
- Two other enemies in melee range.
- Target health at 10%.
- Execute cooldown ready.

The controller also selected Sweeping Strikes when `temporary.targetPhysicalImmune=true` and two other enemies were in range, without a validated retarget token.

The reference requires physical eligibility and prioritizes mandatory retargeting.

### P0-10 — Rejected Slam and successful interruption leave incorrect pending state

The separate Slam lifecycle is a useful improvement. Two terminal paths remain broken.

**Rejected Slam**

A synchronous `SPELL_CAST_EVENT(0, 45961)` produced a rejected receipt, followed by a synthetic pending Slam.

| Elapsed time | Runtime state |
|---|---|
| 0 ms | Receipt rejected, Slam pending |
| 400 ms | Unknown Slam remainder, external delegation |
| 1,600 ms | Slam unknown |
| 3,200 ms | Another Slam can finally be proposed |

**Emergency interruption**

A successful `SpellStopCasting()` emitting `SPELLCAST_INTERRUPTED` produced `slamCastState="canceled"` with zero remaining cast time. The `stop_cast` proposal remained pending through the full 1,500 ms timeout. Execute was first submitted at 1,750 ms.

This defeats the intended O2 emergency response.

## 5. Shadow and calibration integration

### P0-11 — ExpertTrace creates duplicate causal decisions

This failure was reproduced with the actual [ExpertTrace.lua](addon/ExpertTrace.lua) wrappers enabled.

One Live Sweeping submission generated two persisted decisions and two continuous-stream entries.

| Decision ID | Policy | Outcome | Receipt |
|---|---|---|---|
| `boc-decision-5` | `expert:Cat2` | NOOP | rejected |
| `boc-decision-5` | `track_a_cat_shadow_v1` | ACTION | pending |

The first persisted record held the causal sink and remained `expertTraceOpen=true`. The second held the trace link and was finalized.

The sequence is:

1. The card executes the live proposal.
2. ExpertTrace observes the sink and creates a placeholder decision.
3. The card unconditionally records another decision under the same ID.
4. `FindDecision` resolves the latest record.

This splits causal evidence across records and undermines calibration attribution.

The supplied Phase 3 fixture replaces ExpertTrace with a small stub at `tests/track_a_phase3_runtime_v1.lua:255–264`, so it does not exercise the failing interaction.

**Confirmed positive:** [Runtime.lua:1872–1873](addon/Runtime.lua#L1872-L1873) records continuous events before legacy pending-press coalescing. Ring wraparound, resizing, deep-copy isolation and dropped-record accounting passed.

## 6. Track B DW isolation

| Requirement | Assessment |
|---|---|
| Fresh Track A and Track B fingerprints | PASS |
| Bloodthirst preserved in DW baseline | PASS |
| Sweeping excluded from DW baseline | PASS |
| Explicit missing offhand timing handling | PASS |
| No queue-cancel hit bonus | PASS |
| Track A pending memory invalidation on observed track exit | PASS |
| Complete A → B → A isolation | **FAIL** |

### P0-12 — Previous weapon swing timing survives equipment transitions

`ChangeEpoch` clears Slam state but leaves the previous Cat2 main-hand timing anchor usable.

I reproduced this transition:

| Track | Current weapon speed | Reported swing remainder | Decision |
|---|---:|---:|---|
| A | 4.0 s | 3.5 s | Battle Stance |
| B | 2.0 s | 2.0 s | Cleave |
| A, immediately after re-equipping | 4.0 s | 0.5 s from DW | Cleave |

The final Track A snapshot claimed `mainHandSwingRemainingKnown=true` without a new main-hand event after the weapon change.

O3 consequently selected Cleave using the previous DW weapon's timer.

### P0-13 — Explicit control-action vetoes are ignored

The controller documents permission vetoes for native action keys. Ordinary spell actions use those checks, while control actions can bypass them.

Both independent probes returned prohibited actions:

```text
permissions.cancel_queue = false  → cancel_queue
permissions.stop_cast    = false  → stop_cast
```

The direct return branches in `cat()` and the option handlers must respect the same permission contract.

## 7. High-value P1 improvements

1. **Provide trustworthy single-target bounds.** Ordinary Cat2 observations produce `[1, unknown]` without an injected upper bound. The conservative gate delegates those decisions, leaving S5 and single-target O2 unavailable through the installed observation path. Preserve uncertainty and add a validated producer.

2. **Verify exact talent allocations.** `GetTrackFingerprint` uses signature abilities and equipped hand categories. A synthetic `31/20/0` two-handed build with Sweeping and no Bloodthirst also qualified as Track A.

3. **Prevent cross-track legacy coalescing.** Three pending Shadow presses across B → A → B became one legacy record with a combined evaluation count. The continuous stream retained the individual observations.

4. **Separate Track A Shadow export eligibility.** `Cat2ZeroConfigBridge` remains pinned to `fury_combined_candidate_shadow_v1`. Track A candidates cannot advance that existing smoke/export workflow. Provide a separate explicitly scoped Track A path while preserving the legacy quota.

5. **Connect calibrated Sweeping cost to runtime configuration.** The controller handles 20 and 30 correctly. The installed observation path defaults to 30 unless an external context supplies the override.

6. **Strengthen regression coverage.** Add real ExpertTrace wrapper integration, stale-snapshot dispatch, lower-rank cancellation, equipment-anchor invalidation, rejected Slam, same-press stock replay, and direct Phase 2 option comparisons.

## 8. Final disposition

The implementation satisfies the Lua language and deterministic compilation requirements. The current evidence does not support exact controller parity, complete runtime hardening, or leakage-free DW isolation.

The most urgent corrections are stale dispatch prevention, causal receipt validation, unique decision attribution and equipment-bound swing timing.

```yaml
VERDICT: FAIL

REMAINING_P0_ISSUES: [
  "P0-01 addon/O2OPolicyBrainCard.lua:43-69,110-115 — stale ExpertTrace state permits Track A Sweeping submission after switching to Track B",
  "P0-02 o2o-dps/o2o_dps/track_a_policy_v1.lua:21-29,96-109 — pre-proposal cooldown evidence falsely commits cursor and activates O3",
  "P0-03 o2o-dps/o2o_dps/track_a_policy_v1.lua:37-61,448-451,508-518 — missing same-press acceptance guard permits repeated stock consumption",
  "P0-04 addon/Runtime.lua:1155-1163,1251-1257 — pinned Cat rare-elite and named boss classification omitted, target-age gate survives target swaps",
  "P0-05 o2o-dps/o2o_dps/track_a_policy_v1.lua:346-354,363-373 — O5 cancels existing Cleave and O2 violates Phase 2 projected-health fallback",
  "P0-06 o2o-dps/o2o_dps/track_a_lua_compiler_v1.py:261 and track_a_policy_v1.lua:77 — numeric wave zero aliases wave one only in Python",
  "P0-07 addon/TrackAPolicyBrainV1.lua:159-161,382-387 — lower-rank queue cancellation fails through Cat2 helper and repeatedly consumes presses",
  "P0-08 addon/Runtime.lua:1301,1400-1401,1422-1423,1657-1664 and addon/O2OPolicyBrainCard.lua:79-104 — unknown or stale DW observations authorize invalid policy proposals",
  "P0-09 addon/Runtime.lua:1077-1100,1168-1205 and addon/GeneratedTrackAPolicyV1.lua:366-392 — out-of-range Execute and physically immune target decisions remain eligible",
  "P0-10 addon/TrackAPolicyBrainV1.lua:262-265,293-308 and addon/Runtime.lua:977-978 and addon/GeneratedTrackAPolicyV1.lua:240-256 — rejected Slam creates false pending state and successful stop_cast remains pending until timeout",
  "P0-11 addon/O2OPolicyBrainCard.lua:110-122 and addon/Runtime.lua:1872-1877,1897-1929,1953 — actual ExpertTrace creates duplicate decision IDs and splits causal attribution",
  "P0-12 addon/Runtime.lua:204-231,863-876,1316-1317 — previous DW main-hand anchor survives re-equipping a two-hander and changes O3 decisions",
  "P0-13 o2o-dps/o2o_dps/track_a_policy_v1.lua:145-146,179-182,358-361,387-390 — cancel_queue and stop_cast bypass explicit permission vetoes"
]

P1_IMPROVEMENTS: [
  "addon/Runtime.lua:1175-1206 — supply validated single-target upper bounds",
  "addon/Runtime.lua:1034-1054 — validate exact talent allocations alongside signature abilities",
  "addon/Runtime.lua:1768-1783 — constrain coalescing by track, policy, pull and observation epochs",
  "addon/Cat2ZeroConfigBridge.lua:21,215-225 — provide independently scoped Track A Shadow export eligibility",
  "addon/Runtime.lua:1262-1268 — connect calibrated Sweeping cost to installed runtime configuration",
  "o2o-dps/tests/test_track_a_phase3_lua_v1.py:145-496 — add independent Phase 2 and real-wrapper regression cases for the reproduced P0 failures"
]
```