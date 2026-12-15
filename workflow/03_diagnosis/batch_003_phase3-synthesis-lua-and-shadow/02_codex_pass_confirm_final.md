# Independent Phase 3 QA Verification — `330eab3`

**VERDICT — FAIL**

All ten requested regression suites passed, including **283 tests and 81 subtests**. Lua compatibility and deterministic compilation also passed.

Additional independent probes reproduced **three residual P0 issues and two residual P1 issues**. I recommend withholding Live deployment and exact-parity certification until these are resolved.

## 1. Workspace integrity — PASS

| Check | Verified result |
|---|---|
| Active branch | `brainofcat/v2-phase3` |
| HEAD | `330eab36df838f19d79c4a187a9ec3b103799f06` |
| Tracked working tree | Clean |
| Protected Phase 2 branch | `d59600445772df7ed0c56f0db70a1c8992be4dfc` |
| Protected main branch | `39268526f180598bc533cb188664ad8fc26ff886` |
| `.track-a-stage-f943mcuo/` | Unchanged contents and modification timestamps |
| `liveMode` default | `false` |
| Addon and TOC hashes | Unchanged throughout verification |
| Repository modifications | None |

**`addon/Runtime.lua` — 155,215 bytes**

```text
cee80d7924134ab29b2b182948084645e5f6677f49c7a8d2c4638841e2003732
```

**`addon/GeneratedTrackAPolicyV1.lua` — 34,958 bytes**

```text
ff01a38a4d9fac8377eb07b14e88a57abe989817e44a519a20a6e6ccf9b0797e
```

Both hashes match the supplied fix reports exactly. The runtime fix resides outside the nested Git repository.

## 2. Lua compatibility and deterministic compilation — PASS

| Verification | Result |
|---|---:|
| Lua interpreter and compiler | 5.0.3 |
| `luac -p` | 20/20 |
| Forbidden-construct scan | 0 violations |
| Mocked TOC-order initialization | 18/18 |
| Track A byte-identical regeneration | 6/6 |
| Inactive Fury byte-identical regeneration | PASS |

The independent lexical scan excluded comments and strings and checked every requested forbidden construct.

| `PYTHONHASHSEED` | Normal JSON | Recursively reversed JSON |
|---:|---|---|
| 1 | Identical | Identical |
| 23 | Identical | Identical |
| 8888 | Identical | Identical |

All six outputs reproduced the exact 34,958-byte artifact.

## 3. Independent pytest execution — PASS

Executed in an isolated temporary copy with `LUA50=/tmp/boc-lua/bin/lua`.

| Test suite | Passed |
|---|---:|
| `test_track_a_phase3_lua_v1.py` | 48 + 81 subtests |
| `test_compile_policy.py` | 9 |
| `test_shadow_checkpoint_addon_contract.py` | 6 |
| `test_shadow_checkpoint_smoke_addon_contract.py` | 3 |
| `test_shadow_pair_export_addon_contract.py` | 9 |
| `test_addon_calibration_contract.py` | 68 |
| `test_o2o_runtime_contract.py` | 17 |
| `test_cat2_zero_config_bridge.py` | 13 |
| `test_fury_combined_shadow_policy.py` | 5 |
| `test_track_a_policies_and_p0_v1.py` | 105 |
| **Total** | **283 + 81 subtests** |

**Zero failures, errors or skips** in the complete run. An initial temporary-copy setup omitted the Contra source manifest. I supplied that dependency and its verified source files before rerunning all ten suites.

## 4. Closure assessment

| ID | Previous reproduction | Independent assessment |
|---|---|---|
| P0-05 | PASS | **FAIL — completion timeout boundary** |
| P0-08 | PASS | **FAIL — pending Shadow invalidation without replay** |
| P0-09 | PASS | PASS |
| P0-10 | PASS | **FAIL — asynchronous pre-START rejection** |
| P0-11 | PASS | PASS |
| P1-01 | PASS | **FAIL — scanner cache expiry** |
| P1-02 | PASS | PASS |
| P1-04 | PASS | **FAIL — incomplete decision ID validation** |

All eight previously documented reproductions are fixed. The following findings arise from additional boundary conditions.

## 5. Remaining P0 findings

### P0-05 — Completed Slam can still consume the next press

Direct comparison against the original `d596004` Phase 2 controller produced **294/294 matching observations**, including completed O2 re-entry and resource-specific O5 arbitration.

The queued-Cleave case correctly preserves Cleave and holds Death Wish when a next wave is declared. Removing that declaration permits Death Wish.

A separate Live adapter probe exposed a timing-dependent failure when `SPELLCAST_START` is observed without synchronous client acceptance, and completion is the first subsequent receipt.

| Completion time | Expected immediate decision | Actual |
|---:|---|---|
| 1,499 ms | O2 WAIT, Slam or Execute | Correct |
| 1,500 ms | O2 WAIT, Slam or Execute | `PENDING / expired` |
| 2,500 ms | O2 WAIT, Slam or Execute | `PENDING / expired` |

At 2,500 ms, the Phase 2 reference independently selected WAIT for projected 19% health, Slam for projected 29%, and Execute for current 15% health.

The Lua adapter delayed each decision until the following 50 ms press. Synchronous acceptance controls passed.

The kernel expires the proposal before processing completion evidence, and the adapter consumes the current press after expiration.

Sources: [track_a_policy_v1.lua:147–161](o2o-dps/o2o_dps/track_a_policy_v1.lua#L147-L161), [TrackAPolicyBrainV1.lua:374–396](addon/TrackAPolicyBrainV1.lua#L374-L396), [Phase 2 reference:592–601](o2o-dps/o2o_dps/track_a_option_teacher_v2.py#L592-L601).

### P0-08 — Pending Shadow samples can survive invalidation

The new `LiveCoreWarriorInputs` correctly blocks invalidated Live submissions on both tracks. Unknown melee distance, unavailable `UnitXP`, and invalidated observations also block ordinary Shadow evaluation.

However, pending Shadow revocation depends on another policy-card evaluation.

Using the installed Cat2 configuration runner and Bloodrage card, I removed each of `gcd`, `power`, `targetHealth` and `targetPercentHealth` after the Shadow card armed its sample but before the expert cast reached the native API.

| Scenario | Track A counter | Fury quota |
|---|---:|---:|
| Invalidated before card evaluation | 0 | 5 |
| Invalidated after arming, card re-evaluated | 0 | 5 |
| Invalidated after arming, no re-evaluation, Track A | **1** | 5 |
| Invalidated after arming, no re-evaluation, Track B | 0 | **6** |

All eight no-replay cases confirmed and counted despite `ValidateDecisionState` explicitly returning `missing_or_stale_observation`.

I applied the requested pending-sample revocation requirement through the first expert submission. This extends the timing coverage of the committed regression tests.

Sources: [O2OPolicyBrainCard.lua:63–78](addon/O2OPolicyBrainCard.lua#L63-L78), [Runtime.lua:1729–1755](addon/Runtime.lua#L1729-L1755), [Runtime.lua:2368–2396](addon/Runtime.lua#L2368-L2396), [Runtime.lua:3246–3285](addon/Runtime.lua#L3246-L3285).

### P0-10 — Delayed rejection still postpones Execute

All synchronous rejection combinations passed for Slam ranks `1464`, `8820`, `11604`, `11605` and `45961`.

I repeated each test with the rejection delivered 10 ms after the original cast call returned, before any `SPELLCAST_START`.

| Event | Synchronous | Delayed pre-START |
|---|---|---|
| `SPELL_CAST_EVENT(0, id)` | 5/5 PASS | 5/5 FAIL |
| `SPELL_FAILED_SELF(id, 2)` | 5/5 PASS | 5/5 FAIL |
| `SPELLCAST_FAILED` | 5/5 PASS | 5/5 FAIL |

The delayed case consistently produced this sequence.

| Time | Observation |
|---:|---|
| 0 ms | Slam submitted, receipt pending |
| 10 ms | Observer reports failed, zero remaining cast time |
| 50 ms | `PENDING`, rejected, stopped, no Execute |
| 100 ms | Execute submitted |

The controller correctly clears the pending proposal during reconciliation. The adapter subsequently returns `PENDING` and consumes the press.

Sources: [GeneratedTrackAPolicyV1.lua:319–320](addon/GeneratedTrackAPolicyV1.lua#L319-L320), [TrackAPolicyBrainV1.lua:374–396](addon/TrackAPolicyBrainV1.lua#L374-L396).

## 6. Remaining P1 findings

### P1-01 — Cat2 cache expiry can falsely certify single-target combat

The ordinary two-enemy missing-distance reproduction passes. The fourth scanner result correctly prevents `[1,1]` certification.

A further probe reproduced a failure at the installed scanner's 120-second cache expiration boundary. Both enemies remained living, attackable and at melee distance zero. The second enemy's ordinary distance remained unavailable.

| Time | Nearby / total | Second GUID in fourth result | Bounds | Decision |
|---:|---|---|---|---|
| 1119.90 s | 1 / 2 | Yes | `[1, unknown]` | Delegate |
| 1119.95 s | 1 / 2 | Yes | `[1, unknown]` | Delegate |
| 1120.00 s | 1 / 2 | No | **`[1,1]`** | **Live Slam** |
| 1120.05 s | 1 / 2 | Yes | `[1, unknown]` | Pending |

Cat2 does not refresh the timestamp of an existing object when `PushObject` is called again. At expiry, the object disappears from the living list while remaining included in the reported total.

Runtime trusts the truncated living list and certifies a false single-target bound.

Sources: [Installed CatEvent.lua:120–126](../Cat2/Core/CatEvent.lua#L120-L126), [CatEvent.lua:654–693](../Cat2/Core/CatEvent.lua#L654-L693), [Runtime.lua:1350–1362](addon/Runtime.lua#L1350-L1362), [Runtime.lua:1394–1402](addon/Runtime.lua#L1394-L1402).

### P1-04 — Track A counting validates only some causal IDs

Valid Track A samples counted independently. Both `unknown_queuedSwing` and `unknown_whirlwindCooldown` delegations were rejected, and Fury quota remained unchanged.

I then introduced individual ID mismatches into separate confirmed, uncounted records and passed each through the original bridge counting function.

| Modified field | Eligible | Counted |
|---|---|---|
| `observedActualOutcome.actions[1].decisionId` | No | No |
| `expertActual.sinkActions[1].decisionId` | **Yes** | **Yes** |
| `state.decisionId` | **Yes** | **Yes** |
| `shadowSample.actionDecisionId` | **Yes** | **Yes** |

This is a synthetic validation counterexample. I observed no spontaneous ID corruption during normal execution.

The bridge validates outcome-action IDs but does not enforce agreement across the other causal records.

Sources: [Cat2ZeroConfigBridge.lua:188–230](addon/Cat2ZeroConfigBridge.lua#L188-L230), [Cat2ZeroConfigBridge.lua:310–332](addon/Cat2ZeroConfigBridge.lua#L310-L332).

## 7. Confirmed closures

- **P0-09 — PASS.** Post-capture immunity blocked Sweeping Strikes. Melee distance changing from zero to four blocked Execute. Sixteen repeated invalid retarget attempts produced zero `TargetUnit` calls. A verified alternate GUID produced exactly one.
- **P0-11 — PASS.** Five evaluations inside one open ExpertTrace entry produced one persisted decision, one continuous-stream entry, one Sweeping sink and one intact trace link. Causal validation succeeded.
- **P1-02 — PASS.** Both equipment modes rejected `31/unknown/0` and `31/20/0`. Valid `21/30/0` two-handed and `17/34/0` dual-wield allocations selected their correct tracks.
- **P0-08 unknown-track isolation — PASS.** Repeated unknown-track decisions produced zero Fury exports and zero quota increments. Valid Track B controls advanced the quota correctly.

## 8. Final disposition

The fixes in `07bee5a` and `330eab3` materially improve runtime correctness. The remaining timing, Shadow eligibility and scanner-boundary failures prevent full certification.

All testing used real Lua 5.0.3, copied installed Cat2 sources and mocked WoW APIs. No in-game Turtle WoW combat session was performed.

All temporary verification directories were removed. The final workspace comparison matched the initial baseline exactly.

```yaml
VERDICT: FAIL
REMAINING_P0_ISSUES:
  - "P0-05 — Completed Slam without prior synchronous acceptance consumes the next press at or beyond the 1500 ms proposal timeout."
  - "P0-08 — Pending Shadow samples on both tracks can still confirm and count after core observation loss when the policy card is not re-evaluated before expert submission."
  - "P0-10 — Asynchronous pre-START Slam rejection consumes the next 50 ms press and delays Execute until 100 ms."
REMAINING_P1_ISSUES:
  - "P1-01 — Installed Cat2's 120-second object-cache expiry can produce false [1,1] melee certification and permit Slam."
  - "P1-04 — Track A eligibility accepts synthetic decision ID mismatches in sink actions, captured state and the Shadow sample."
```