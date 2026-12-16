# Tier-L Independent Final Sign-Off — Milestone 3

**VERDICT — FAIL**

All nine supplied probes passed, all reported pytest results reproduced, and the complete 16-seed B2 replay was byte-identical to the archived results.

However, independent acceptance testing uncovered **one remaining Live P0 and four Runtime or macro P1 issues**. Unconditional Milestone 3 closure is not justified. Passive Shadow testing can continue with Live disabled.

## 1. Workspace integrity — PASS

| Check | Verified result |
|---|---|
| Branch | `brainofcat/v2-phase3` |
| HEAD | `c475c6cdae8d1ff0e0cc58afe04093d95a1f135f` |
| Tracked working tree | Clean |
| Protected `brainofcat/v2-phase2` | `d596004` unchanged |
| Protected `main` | `3926852` unchanged |
| `.track-a-stage-f943mcuo/` | Content and metadata unchanged |
| Root addon and TOC | All hashes unchanged |
| `liveMode` | `false` |
| `allow_o4` | `false` |
| `allow_1t_precast` | `false` |

Both requested SHA-256 values matched exactly.

| File | SHA-256 |
|---|---|
| `GeneratedTrackAPolicyV1.lua` | `0b65393a5ef68139ab405811277cdc4bab0c6f6953db7b44c3fb80b86703ffea` |
| `Runtime.lua` | `70cb06474f634c539afa3938badb37c8ff664a9abf534e558375809b1f391763` |

All executions occurred inside `/tmp/boc-tierL-c475c6c.NtR5hjBF/`. Final source integrity checks passed.

## 2. Compatibility and compilation — PASS

| Verification | Result |
|---|---:|
| Actual interpreter | Lua 5.0.3 |
| `luac -p` | 20/20 PASS |
| Additional receipt fixture | PASS |
| Independent forbidden-construct scan | 0 violations |
| Mocked TOC initialization | 18/18 PASS |
| Track A regeneration, three seeds × two key orders | 6/6 byte-identical |
| Inactive Fury regeneration | Byte-identical |

## 3. Nine supplied probes — 9/9 PASS

| Probe | Independently observed result |
|---|---|
| Shadow control | Sweeping candidate, no submission, no traversal stop, zero casts |
| Restored target differs | `false`, `KEEP`, `B` |
| Rage invalidation | `25 → 0`, `nil`, zero casts |
| Synchronous Juju | Accepted, Slam at 200 ms |
| Delayed Juju | Pending, Slam at 200 ms |
| Rejected P1 alongside P2 | Distinct IDs, `rejected`, `deny_test` |
| Sweeping calibration | 30 → Death Wish, 20 → Sweeping O3 |
| Boss → add → Boss | `45000 → 47000`, delegated Death Wish |
| N_trash | WW=20, HS=7, Dreadnaught=2, `O3_WW_FIRST` Whirlwind |

Additional positive acceptance checks also passed.

- Failed restoration consumed the press, invalidated the previous target epoch and produced zero downstream casts.
- Duplicate Juju receipts consumed exactly one stock unit.
- Returning Boss retained encounter and wave ages of 47,000 ms with target age of 1,000 ms.
- The synthetic non-Boss opener selected `warrior.berserker_stance` and held the rage potion, matching native.
- O5 required both explicit next-wave permission and known positive TTK.

## 4. Independent pytest — PASS

| Suite | Passed |
|---|---:|
| `test_track_a_phase3_lua_v1.py` | 70 |
| `test_compile_policy.py` | 9 |
| `test_shadow_checkpoint_addon_contract.py` | 9 |
| `test_shadow_checkpoint_smoke_addon_contract.py` | 3 |
| `test_shadow_pair_export_addon_contract.py` | 6 |
| `test_addon_calibration_contract.py` | 68 |
| `test_o2o_runtime_contract.py` | 17 |
| `test_cat2_zero_config_bridge.py` | 13 |
| `test_fury_combined_shadow_policy.py` | 5 |
| `test_track_a_policies_and_p0_v1.py` | 105 |
| **Focused total** | **305 + 117 subtests** |
| Additional Phase 2 suite | 117 |
| **Combined total** | **422 + 117 subtests** |

Final runs had **zero failures, errors or skips**. Initial isolated-copy runs lacked the ignored Contra binding and baseline sources. I copied those dependencies into `/tmp` and reran the unchanged suites successfully.

## 5. Native v30 paired B2 replay — PASS

The requested `--seeds 2` command exits with argparse error code 2 because [the shipping CLI](o2o-dps/scripts/verify_phase3_lua_b2_replay.py#L537) permits only 8 or 16 seeds.

I independently executed the first two seeds through its unchanged replay functions, then verified the complete supported 16-seed execution.

| Verification | Result |
|---|---:|
| Two-seed scenario pairs | 6/6 PASS |
| Two-seed complete lane results | 36/36 exact |
| Full Gate 1 pairs | 48/48 PASS |
| Full scored runs | 288 |
| Technical invalids | 0 |
| Archived reference scores | 144/144 exact |
| Lua/native paired DPS | 96/96 exact |
| Complete matching action traces | 94/96 |
| Regenerated replay JSON and Markdown | Both byte-identical |

### Reproduced mean DPS

| Scenario | Native P3 | Lua native | Python one/press | Lua one/press |
|---|---:|---:|---:|---:|
| S4 | 3341.800684 | 3341.800684 | 3498.129551 | 3498.129551 |
| S5 | 1196.202374 | 1196.202374 | 1161.121483 | 1161.121483 |
| R1-B | 1319.166037 | 1319.166037 | 1272.268687 | 1272.268687 |

Both documented R1-B trace exceptions reproduced, including their matching late-Sweeping diagnostics.

## 6. Remaining blocking findings

### P0-01 — Provisional item acceptance survives an explicit rejection

**Independently reproduced.**

I injected a matching successful Juju client event at 50 ms, followed at 100 ms by an explicit rejection carrying the same proposal ID and action. Inventory remained at three and cooldown remained zero.

| Observation at 200 ms | Result |
|---|---|
| Explicit rejection accepted by handler | `false` |
| Resolved status | `accepted` |
| Controller stock | 2 |
| Actual mocked inventory | 3 |
| Cooldown | 0 |

A separate `SPELL_FAILED_SELF` injection produced the same false acceptance. Rejection without the preceding positive client event correctly preserved stock.

[TrackAPolicyBrainV1.lua:394–416](addon/TrackAPolicyBrainV1.lua#L394) prevents a subsequent rejection from overriding an accepted client event. [Lines 434–440](addon/TrackAPolicyBrainV1.lua#L434) also discard item failure events.

This violates the original review's provisional-initiation requirement. The successful delayed-event regression remains valid.

### P1-01 — Contradictory range evidence still permits singleton Slam

With the installed Cat2 scanner and a living secondary reporting ordinary distance 9 and melee distance 0, the runtime produced:

```text
total=2
meleeCountUpperKnown=true
meleeCountUpper=1
submittedAction=warrior.slam
castCount=1
```

[Runtime.lua:1372–1377](addon/Runtime.lua#L1372) skips the melee-distance recheck for a present secondary. The existing [regression at lines 2102–2106](o2o-dps/tests/test_track_a_phase3_lua_v1.py#L2102) explicitly expects this singleton Slam.

This contradicts the Shadow Review's P1 acceptance condition.

### P1-02 — Declared `SAVE_LONG_FOR_BOSS` differs from native

Using matched synthetic observations, the actual shipped Lua and native controller produced:

| Condition | Native | Lua |
|---|---|---|
| 350,000-HP elite trash, no boss | HOLD | Death Wish |
| Add targeted, visible boss present | Death Wish | HOLD |
| Confirmed boss targeted | Death Wish | Death Wish |

[GeneratedTrackAPolicyV1.lua:761–784](addon/GeneratedTrackAPolicyV1.lua#L761) uses the current target's boss-like classification. [Native `track_a_macro_v2.py:352–353`](o2o-dps/o2o_dps/track_a_macro_v2.py#L352) uses visible boss indexes.

Declared mode was disabled throughout the paired B2 replay.

### P1-03 — Universal late-trash reservation ignores a visible boss

With three melee targets, an add targeted, a visible boss, wave age 4,000 ms, measured TTK 4,000 ms and next-wave permission:

- Native selected `item.juju_flurry`.
- Lua held Juju and submitted no action.

The difference persisted with native option arbitration enabled.

[GeneratedTrackAPolicyV1.lua:770–775](addon/GeneratedTrackAPolicyV1.lua#L770) incorporates `activeBossPresent` into pack burst eligibility after computing the late-trash hold. [Native lines 335–342](o2o-dps/o2o_dps/track_a_macro_v2.py#L335) incorporate visible bosses into both decisions.

### P1-04 — Death Wish proposal and execution disagree

With two Dreadnaught pieces equipped:

| Rage | Generated decision | Runtime execution |
|---|---|---|
| 9 | Death Wish | Rejected, `insufficient_rage` |
| 10 | Death Wish | Submitted |

[GeneratedTrackAPolicyV1.lua:550–551](addon/GeneratedTrackAPolicyV1.lua#L550) permits Death Wish below ten rage with two pieces. [Runtime.lua:1971](addon/Runtime.lua#L1971) enforces a fixed ten-rage minimum.

The inconsistency is reproducible under unchanged observations. The effective price should be reconciled across proposal and execution.

## 7. Disposition

**Keep Live disabled.** The supplied regression results and archived B2 evidence are independently confirmed. Full macro equivalence and the broader Live acceptance conditions remain unresolved.

Actual client event ordering, latency and projection/TTK coverage remain unverified. The replay supplies projection and TTK observations externally.

Supplemental evidence is retained in the isolated directory.

- [Reproduction script](/tmp/boc-tierL-c475c6c.NtR5hjBF/out/supplemental-checks.sh)
- [Supplemental results](/tmp/boc-tierL-c475c6c.NtR5hjBF/out/supplemental-checks.log)
- [Focused pytest results](/tmp/boc-tierL-c475c6c.NtR5hjBF/out/focused-complete.log)
- [Fresh full replay JSON](/tmp/boc-tierL-c475c6c.NtR5hjBF/out/full/stage34_lua_b2_replay.json)

```yaml
VERDICT: FAIL
REMAINING_P0_ISSUES:
  - "Provisional Juju acceptance overrides a matching rejection and incorrectly debits stock."
REMAINING_P1_ISSUES:
  - "Contradictory secondary range evidence permits singleton Slam."
  - "SAVE_LONG_FOR_BOSS disagrees with native visible-boss semantics."
  - "UNIVERSAL_TRACK_A_V2 late-trash reservation ignores a visible boss."
  - "Death Wish proposal and runtime rage requirements disagree with two Dreadnaught pieces."
```