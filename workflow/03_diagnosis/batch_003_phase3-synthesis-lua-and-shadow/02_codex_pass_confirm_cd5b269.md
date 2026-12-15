# Independent Phase 3 QA Sign-Off — `cd5b269`

**VERDICT — FAIL**

All requested regression tests passed, including **410 tests and 113 subtests**. Native Phase 2 parity passed **486/486**.

All five previously documented reproductions pass. However, independent testing with the installed Cat2 nameplate polling handler exposed a remaining **P1-01 cache-expiry failure**. I recommend withholding Live deployment until it is resolved.

## 1. Workspace integrity — PASS

| Check | Verified result |
|---|---|
| Active branch | `brainofcat/v2-phase3` |
| HEAD | `cd5b2699c7668c34be723b4ff809680122ff68c9` |
| Tracked working tree | Clean |
| Protected Phase 2 | `d59600445772df7ed0c56f0db70a1c8992be4dfc` |
| Protected main | `39268526f180598bc533cb188664ad8fc26ff886` |
| `.track-a-stage-f943mcuo/` | Contents and modification timestamps unchanged |
| Git index, addon and TOC | Unchanged |
| `liveMode` default | `false` |

Both SHA-256 hashes match the supplied fix report exactly.

**`addon/GeneratedTrackAPolicyV1.lua` — 35,757 bytes**

```text
e6ae12df6a48222d5b4cf27f0b7da71741bd162e1d4ff9d608d0c139fffaed72
```

**`addon/Runtime.lua` — 158,019 bytes**

```text
5942f42863a5a5a831c1ae942e009878744fdaf6912105df777b63ced95412f5
```

## 2. Lua compatibility and deterministic compilation — PASS

| Verification | Result |
|---|---:|
| Lua interpreter and compiler | 5.0.3 |
| `luac -p` | 20/20 |
| Forbidden-construct scan | 0 violations |
| Mocked TOC-order initialization | 18/18 |
| Track A byte-identical regeneration | 6/6 |
| Inactive Fury regeneration | Byte-identical |

The independent lexical scan excluded comments and strings and checked `#`, `%`, `...`, `::`, `goto`, `select()` and `string.match`.

| `PYTHONHASHSEED` | Normal JSON | Recursively reversed JSON |
|---:|---|---|
| 1 | Identical | Identical |
| 23 | Identical | Identical |
| 8888 | Identical | Identical |

All six generated Track A artifacts reproduced the expected 35,757 bytes.

## 3. Independent pytest execution — PASS

All suites ran inside the isolated temporary copy with `LUA50=/tmp/boc-lua/bin/lua`.

| Test suite | Passed |
|---|---:|
| `test_track_a_phase3_lua_v1.py` | 58 + 113 subtests |
| `test_compile_policy.py` | 9 |
| `test_shadow_checkpoint_addon_contract.py` | 6 |
| `test_shadow_checkpoint_smoke_addon_contract.py` | 3 |
| `test_shadow_pair_export_addon_contract.py` | 9 |
| `test_addon_calibration_contract.py` | 68 |
| `test_o2o_runtime_contract.py` | 17 |
| `test_cat2_zero_config_bridge.py` | 13 |
| `test_fury_combined_shadow_policy.py` | 5 |
| `test_track_a_policies_and_p0_v1.py` | 105 |
| **Focused subtotal** | **293 + 113 subtests** |
| `test_track_a_phase2_v1.py` | 117 |
| **Total** | **410 + 113 subtests** |

**Zero failures, errors or skips.** Both JUnit reports independently confirm these totals.

## 4. Closure assessment

| ID | Requested reproduction | Final assessment |
|---|---|---|
| P0-05 | 9/9 PASS | **Closed** |
| P0-08 | 8/8 PASS | **Closed for known-observation loss** |
| P0-10 | 15/15 PASS | **Closed** |
| P1-01 | 4/4 PASS | **Open — subsequent polling gap** |
| P1-04 | 4/4 PASS | **Closed** |

### P0-05 — PASS

Real Lua 5.0.3 tests submitted Slam without synchronous acceptance, delivered `SPELLCAST_START`, and then delivered completion as the first subsequent receipt.

| Completion | Projected 19% | Projected 29% | Current 15% |
|---:|---|---|---|
| 1,499 ms | O2 WAIT | Slam | Execute |
| 1,500 ms | O2 WAIT | Slam | Execute |
| 2,500 ms | O2 WAIT | Slam | Execute |

All nine decisions occurred on the exact completion press. No extra 50 ms press was required.

I also verified the native reference using the separately extracted `d596004` controller.

| Native comparison | Matches |
|---|---:|
| O2 completion and re-entry | 294/294 |
| O5 arbitration and resource masking | 192/192 |
| **Total** | **486/486** |

Both the Python oracle and generated Lua controller matched the native reference.

### P0-08 — PASS with one scope caveat

Using installed Cat2 configuration execution, player-information refresh and Bloodrage submission, I independently removed each known observation after arming the Shadow sample, without policy-card replay.

| Removed observation | Track A counter | Fury quota |
|---|---:|---:|
| `gcd` | 0 | 5 |
| `power` | 0 | 5 |
| `targetHealth` | 0 | 5 |
| `targetPercentHealth` | 0 | 5 |

All eight track-specific cases invalidated the sample before native submission. Valid Track A and Track B controls produced `(1, 5)` and `(0, 6)` respectively.

**Scope caveat.** With percentage-only HP reporting of `50/100`, absolute health was already classified as unknown at capture. Removing the redundant raw `targetHealth` value while retaining known percentage health still permits counting. I treated this separately because no previously certified absolute-health observation was lost.

Sources include [Runtime.lua:1306–1314](addon/Runtime.lua#L1306-L1314), [Runtime.lua:1749–1763](addon/Runtime.lua#L1749-L1763) and [Runtime.lua:2199–2218](addon/Runtime.lua#L2199-L2218).

### P0-10 — PASS

All five Slam ranks were independently exercised with rejection delivered 10 ms after submission and before START.

| Rejection event | Execute at 50 ms |
|---|---:|
| `SPELL_CAST_EVENT(0, id)` | 5/5 |
| `SPELL_FAILED_SELF(id, 2)` | 5/5 |
| `SPELLCAST_FAILED` | 5/5 |

Every case reported a failed cast with zero remaining cast time and submitted Execute on the next 50 ms press.

### P1-04 — PASS

Each mismatch was introduced into a confirmed, uncounted Track A record.

| Modified field | Eligible | Counted |
|---|---|---|
| `observedActualOutcome.actions[1].decisionId` | False | False |
| `expertActual.sinkActions[1].decisionId` | False | False |
| `state.decisionId` | False | False |
| `shadowSample.actionDecisionId` | False | False |

Missing IDs were also rejected. Restoring each ID allowed exactly one Track A count while Fury quota remained at five.

## 5. Remaining finding

### P1-01 — Cat2 cache expiry still permits false single-target certification

**Severity — P1**

The exact requested reproduction passes. When Cat2 reports `nearby=1, total=2`, the truncated fourth return correctly prevents single-target certification.

The committed regression manually calls `Cat2.PushObject("second")` on every 50 ms press. The installed Cat2 nameplate handler polls every **200 ms**.

I independently exercised that installed handler with a continuously present second enemy, the installed configuration runner, player-information refresh and real Cat2 cast dispatch. Both enemies remained alive, attackable and within melee range.

| Time | Nearby / total | Second GUID in living list | Bounds | Live decision |
|---:|---:|---|---|---|
| 1119.90 | 1 / 2 | Yes | `[1, unknown]` | Delegate |
| 1119.95 | 1 / 2 | Yes | `[1, unknown]` | Delegate |
| 1120.00 | 1 / 2 | No | `[1, unknown]` | Delegate |
| **1120.05** | **1 / 1** | **No** | **`[1,1]`** | **Slam submitted** |
| 1120.10 | 1 / 1 | No | `[1,1]` | Pending |
| 1120.15 | 1 / 1 | No | `[1,1]` | Pending |
| 1120.20 | 1 / 2 | Yes | `[1, unknown]` | Pending |

The failure also reproduced when the second enemy's ordinary distance was known to be zero.

#### Root cause

1. Cat2 does not refresh an existing object's insertion timestamp.
2. At 120 seconds, the scanner removes the object after including it in the reported total.
3. Subsequent scans omit the object entirely until the next nameplate poll.
4. `SingleTargetScan` accepts the temporarily consistent `1/1` result and assigns an upper bound of one.
5. The Live controller submits Slam while two melee enemies remain present.

Relevant sources:

- [Installed CatEvent.lua:120–126](../Cat2/Core/CatEvent.lua#L120-L126) — object insertion.
- [Installed CatEvent.lua:388–433](../Cat2/Core/CatEvent.lua#L388-L433) — 200 ms nameplate polling.
- [Installed CatEvent.lua:654–693](../Cat2/Core/CatEvent.lua#L654-L693) — cache expiry and removal.
- [Runtime.lua:1350–1365](addon/Runtime.lua#L1350-L1365) — scanner consistency validation.
- [Runtime.lua:1394–1405](addon/Runtime.lua#L1394-L1405) — single-target upper-bound inference.
- [Regression test:1699–1707](o2o-dps/tests/test_track_a_phase3_lua_v1.py#L1699-L1707) — manual per-press reinsertion.

**Recommended closure criterion.** Preserve uncertainty following an inconsistent or truncated scanner result until fresh evidence resolves the missing enemy. Add a regression using the installed `OnUpdate` polling cadence, without manually reinserting the second GUID each press.

## 6. Final disposition

The three previously open P0 reproductions and P1-04 are resolved. Compilation, deterministic regeneration, regression tests and the requested native parity matrix all pass.

**P1-01 remains open.** The observed false single-target decision prevents unconditional Phase 3 Live sign-off.

Verification used real Lua 5.0.3, copied installed Cat2 sources, mocked WoW APIs and the original Phase 2 controller. No in-game combat session was performed.

The temporary verification directory was removed. The final workspace comparison matched the initial baseline exactly. No repository, addon or staging files were modified.

```yaml
VERDICT: FAIL
REMAINING_P0_ISSUES: []
REMAINING_P1_ISSUES:
  - "P1-01 — Installed Cat2's 120-second cache eviction leaves a gap before the next 200 ms nameplate poll, producing false [1,1] melee certification and a Live Slam at 1120.05 seconds."
```