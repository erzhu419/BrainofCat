# Independent Tier-L Confirmation Audit — Phase 3

**VERDICT — FAIL**

All 13 original reproductions now pass. However, additional adversarial probes exposed residual failures in five P0 issue families and three P1 improvements.

**I recommend withholding Live deployment and exact-parity certification until these failures are resolved.**

## 1. Audit scope and reproducibility

| Check | Result |
|---|---|
| Branch | `brainofcat/v2-phase3` |
| HEAD | `06fceb11c1802fa817fa059dc7b972f485750f61` |
| Lua interpreter | Lua 5.0.3 |
| Lua compiler | Lua 5.0.3 |
| Original P0 reproductions | 13/13 passed |
| P0 issues fully closed | **8/13** |
| P1 improvements fully closed | **3/6** |
| Repository modifications | None |
| Addon and TOC hashes | Unchanged |

I independently reran the focused suites in a disposable temporary copy and executed additional in-memory probes against the installed addon and Cat2 sources. The pre-existing untracked `.track-a-stage-f943mcuo/` directory remains untouched.

## 2. Focused regression suites — PASS

| Test suite | Passed |
|---|---:|
| `test_track_a_phase3_lua_v1.py` | 29 |
| `test_compile_policy.py` | 9 |
| `test_shadow_checkpoint_addon_contract.py` | 6 |
| `test_shadow_checkpoint_smoke_addon_contract.py` | 3 |
| `test_shadow_pair_export_addon_contract.py` | 9 |
| `test_addon_calibration_contract.py` | 68 |
| **Total** | **124** |

**124 passed, zero failures, zero skips.** The interpreter-dependent comparisons executed with `LUA50=/tmp/boc-lua/bin/lua`.

## 3. Lua compatibility and deterministic compilation — PASS

| Verification | Result |
|---|---|
| Lua 5.0.3 `luac -p` | 20/20 passed |
| Forbidden-construct scan | Zero violations |
| TOC-order initialization with mocked WoW APIs | 18/18 passed |
| Track A regeneration | 6/6 byte-identical |
| Inactive Fury regeneration | Byte-identical |
| Live mode default | Disabled |

The scan covered all 18 TOC-loaded files, the controller kernel and the runtime fixture. It checked `#`, `%`, `...`, `select()`, `string.match`, `goto` and labels outside comments and string literals.

Regeneration succeeded under `PYTHONHASHSEED=1`, `23` and `8888`, each with ordinary and recursively reversed JSON key ordering.

**`addon/GeneratedTrackAPolicyV1.lua` — 33,385 bytes**

```text
SHA-256
ce32a734e653da33fa50015e1722ddea333120634f0d69d0f803614679ade6e9
```

This matches the fix report exactly.

## 4. P0 closure matrix

| ID | Original adversarial reproduction | Closure |
|---|---|---|
| P0-01 | Real ExpertTrace, 2,000 ms stale A→B snapshot and changed epochs prevented submission | PASS |
| P0-02 | Pre-proposal and same-timestamp cooldown evidence rejected | PASS |
| P0-03 | Repeated synchronous Juju acceptance consumed one stock unit | PASS |
| P0-04 | Rare-elite, named bosses and target-age reset restored | PASS |
| P0-05 | Original O2 projected-health and O5 queued-Cleave examples matched Phase 2 | **FAIL — residual** |
| P0-06 | Numeric wave `0→1` invalidated pending proposals in both controllers | PASS |
| P0-07 | Installed Cat2 lower-rank cancellation bypassed correctly | PASS |
| P0-08 | Missing health/GCD and nine-second stale DW observations rejected | **FAIL — residual** |
| P0-09 | Initially out-of-range Execute and immune-target Sweeping blocked | **FAIL — residual** |
| P0-10 | Rejected Slam `45961` and synchronous `stop_cast` handled correctly | **FAIL — residual** |
| P0-11 | Ordinary real-wrapper submission produced one causal decision | **FAIL — residual** |
| P0-12 | A→B→A equipment transition invalidated the old swing anchor | PASS |
| P0-13 | Both control-action permission vetoes respected | PASS |

## 5. Remaining P0 findings

### P0-05 — Stateful O2 and masked O5 arbitration still diverge

I compared the generated Lua controller directly with the original Phase 2 `OptionController`, `Arbitration` and pinned Cat chooser.

| Additional reproduction | Phase 2 | Phase 3 Lua |
|---|---|---|
| Completed O2 Slam, projected HP 19%, Cat base Slam | WAIT | Slam |
| O5, declared next wave, TTK 2,500 ms, Cleave queued, unrelated Sweeping HOLD | Preserve queue and Death Wish | Death Wish |

Both discrepancies also occur in the Phase 3 Python oracle and produce actual submissions through the Live adapter.

The O2 failure occurs because completion sets `lastExitMs` to the current timestamp, suppressing immediate option re-entry. The O5 failure occurs because any resource mask bypasses option arbitration.

Relevant sources include [track_a_policy_v1.lua:146–148](o2o-dps/o2o_dps/track_a_policy_v1.lua#L146-L148), [line 586](o2o-dps/o2o_dps/track_a_policy_v1.lua#L586), [track_a_lua_compiler_v1.py:516](o2o-dps/o2o_dps/track_a_lua_compiler_v1.py#L516) and the [Phase 2 reference](o2o-dps/o2o_dps/track_a_option_teacher_v2.py#L592-L601).

### P0-08 — Unknown observations still authorize DW and Shadow proposals

Using the installed Cat2 Execute card and `Cat2.Cast`, I reproduced the following with 15 rage, 10% target HP and GCD zero.

| Melee observation | Shadow candidate | Live Execute |
|---|---|---|
| Distance 4, known | None | Blocked |
| Distance 4, explicitly unknown | Execute | **Submitted** |
| `UnitXP` unavailable | Execute | **Submitted** |
| Distance 0, known | Execute | Submitted |

The failing cases had `actionReady["warrior.execute"]=false`.

A separate real-wrapper probe removed GCD and health observations between trace capture and policy execution. Both DW proposals remained available, and the Shadow sample remained `pending`. Fresh execution correctly returned `ineligible`.

I also observed an `unknown_track` character with a complete `31/20/0` allocation and a two-hander produce Fury Shadow exports, advancing the mocked legacy quota from 5 to 7.

See [Runtime.lua:1636–1667](addon/Runtime.lua#L1636-L1667), [O2OPolicyBrainCard.lua:105–110](addon/O2OPolicyBrainCard.lua#L105-L110) and [FuryCombinedCandidateShadowV1.lua:74–76](addon/FuryCombinedCandidateShadowV1.lua#L74-L76).

### P0-09 — Physical legality can change after trace capture

The original illegal-target tests pass. The following additional transitions fail with real ExpertTrace and Cat2 configuration execution.

| Change before policy execution | Observed submission |
|---|---|
| Current target becomes physically immune | **Sweeping Strikes** |
| Current target moves from melee distance 0 to 4 | **Execute** |
| Retarget token resolves to the same immune target GUID | **TargetUnit**, repeatedly |

In the retarget case, the proposal remained pending until expiration and was submitted again at 1,600 ms.

The final validation checks identity, epochs, track and observation age while retaining the earlier physical eligibility. Retarget dispatch also accepts an alias of the existing immune target.

See [Runtime.lua:1647–1667](addon/Runtime.lua#L1647-L1667) and [TrackAPolicyBrainV1.lua:164–170](addon/TrackAPolicyBrainV1.lua#L164-L170).

### P0-10 — Lower-rank and alternative Slam rejection events retain pending state

The original `45961` rejection now works. Other supported Slam identities still fail.

| Synchronous rejection event | Initial receipt | First subsequent Execute observed |
|---|---|---:|
| `SPELL_CAST_EVENT(0,45961)` | rejected | 50 ms |
| `SPELL_CAST_EVENT(0,11605)` | pending | **1,650 ms** |
| `SPELL_FAILED_SELF(45961,2)` | pending | **1,650 ms** |
| `SPELLCAST_FAILED` before START | pending | **3,200 ms** |

Ranks `1464`, `8820` and `11604` reproduced the same lower-rank defect.

Runtime recognizes these spell identities, but the adapter's synchronous receipt mapping recognizes only `45961`. A failure before an active Slam exists can consequently leave the controller pending.

See [TrackAPolicyBrainV1.lua:307–330](addon/TrackAPolicyBrainV1.lua#L307-L330), [Runtime.lua:928–943](addon/Runtime.lua#L928-L943) and the supported identities in [CalibrationTasks.lua:579](addon/CalibrationTasks.lua#L579).

**Confirmed improvement:** Successful synchronous interruption immediately clears `stop_cast`. Execute submitted on the next 50 ms press. The delayed interruption test also passed.

### P0-11 — Same-press ExpertTrace replay still splits causal attribution

One ordinary Live evaluation now produces exactly one persisted record and one continuous entry.

Re-evaluating the policy card twice inside the same real ExpertTrace entry reproduced the original attribution split.

| Decision ID | Sink count | Trace links | `expertTraceOpen` |
|---|---:|---:|---|
| `boc-decision-32` | 1 | 0 | true |
| `boc-decision-32` | 0 | 1 | false |

There was exactly one Sweeping submission, two persisted decisions and two continuous entries.

The merge applies only while `awaitingPolicy` remains set. A subsequent evaluation inserts another record under the same reserved decision ID, and finalization selects the newest record.

The ordinary Cat2 stop bit limits exposure. The adversarial same-press replay contract remains broken.

See [Runtime.lua:2097–2140](addon/Runtime.lua#L2097-L2140) and [ExpertTrace.lua:234–241](addon/ExpertTrace.lua#L234-L241).

## 6. Confirmed P0 improvements

The following original counterexamples are genuinely resolved in the tested paths.

- **Causal reconciliation.** Cooldown evidence at 101,450 ms and 101,600 ms could not confirm a 101,600 ms proposal. Evidence at 101,601 ms correctly advanced the cursor and activated O3.
- **Stock replay.** Three evaluations of one Juju decision left stock at `2, 2, 2`, with cursor `1`.
- **Pinned Cat semantics.** `RAREELITE`, 克尔苏加德 and 拉格纳罗斯 restored the expected Cat base choice. Target swaps reset combat age to zero and restored the strict three-second trinket gate.
- **Lower-rank cancellation.** The installed Cat2 helper retained its original rank restriction. The Brain adapter successfully cleared HS `78`, Cleave `845` and HS `25286`. Failed clearance released the press without calling `StartAttack`.
- **Equipment isolation.** The old DW 0.5-second remainder became unknown after re-equipping the two-hander. A fresh main-hand event restored timing authority.
- **Control permissions.** Explicit `cancel_queue=false` and `stop_cast=false` prevented both proposals and pending-memory creation.

## 7. P1 improvement verification

| ID | Assessment | Result |
|---|---|---|
| P1-01 | Single-target bounds can still become falsely certain | **FAIL** |
| P1-02 | Complete allocations verified, contradictory partial allocations accepted | **FAIL** |
| P1-03 | B→A→B retained three distinct legacy records | PASS |
| P1-04 | Separate counting implemented, eligibility validation incomplete | **FAIL** |
| P1-05 | Runtime and character Sweeping cost configuration verified | PASS |
| P1-06 | Real-wrapper and direct Phase 2 regression coverage added | PASS |

### P1-01 — Installed scanner can certify a false single-target bound

Using the actual Cat2 `ScanNearbyEnemies` implementation with two living attackable enemies, I made the second enemy's ordinary distance unavailable while both melee-distance checks returned zero.

| Observation | Result |
|---|---|
| Cat2 nearby count | 1 |
| Cat2 total count | 2 |
| Complete enemy list | Two GUIDs |
| Runtime melee bounds | **[1,1]** |
| Controller action | Slam |

Restoring the second ordinary distance produced `[2,unknown]` and removed the Slam proposal.

[Runtime.lua:1486–1493](addon/Runtime.lua#L1486-L1493) discards the scanner's fourth return value, which contains the complete enemy list.

### P1-02 — Contradictory partial talent evidence is discarded

| Talent observation | Classification |
|---|---|
| `31/20/0`, two-handed | unknown |
| `21/30/0`, two-handed | Track A |
| `17/34/0`, dual-wield | Track B |
| `31/unknown/0`, two-handed | **Track A** |
| `31/unknown/0`, dual-wield | **Track B** |

The known 31 Arms points already contradict both required builds. An incomplete summary discards that evidence and restores signature-only admission.

See [Runtime.lua:1093–1141](addon/Runtime.lua#L1093-L1141).

### P1-04 — Track A eligibility counting accepts invalid samples

Two valid real-wrapper Track A sequences advanced the independent counter from 0 to 2 while preserving the Fury quota at 5.

However, subsequent decisions delegated because of `unknown_queuedSwing` and `unknown_whirlwindCooldown` still became confirmed, export-eligible samples, advancing the counter to 4.

An independently constructed causal action carrying an unrelated decision ID also passed the eligibility check.

The new path implements independent eligibility counting. It does not perform durable Track A CustomData export.

See [Cat2ZeroConfigBridge.lua:188–247](addon/Cat2ZeroConfigBridge.lua#L188-L247) and [O2OPolicyBrainCard.lua:71–78](addon/O2OPolicyBrainCard.lua#L71-L78).

## 8. Final disposition

The fix pass materially improved the implementation. All originally documented examples, focused tests, syntax checks and deterministic compilation checks passed.

The remaining stateful arbitration, physical legality, observation validity, Slam rejection and causal attribution failures prevent certification.

This audit used real Lua 5.0.3, installed Cat2 code and mocked WoW APIs. No in-game Turtle WoW combat session was performed.

```yaml
VERDICT: FAIL

REMAINING_P0_ISSUES:
  - "P0-05 — Completed Slam suppresses O2 re-entry, and unrelated Sweeping HOLD bypasses O5 arbitration."
  - "P0-08 — Unknown melee observations and invalidated trace inputs still authorize DW and Shadow proposals. Unknown builds can advance Fury export quota."
  - "P0-09 — Physical legality changes after trace capture permit illegal submissions, and retargeting accepts the same immune GUID."
  - "P0-10 — Lower-rank Slam rejection and alternative failure events retain pending state and delay emergency Execute."
  - "P0-11 — Repeated card evaluation within one ExpertTrace entry duplicates decision IDs and splits causal attribution."

REMAINING_P1_ISSUES:
  - "P1-01 — Incomplete installed Cat2 distance observations can falsely certify single-target melee bounds."
  - "P1-02 — Contradictory partial talent allocations still qualify for Track A or Track B."
  - "P1-04 — Independent Track A eligibility counting accepts missing-observation delegations and mismatched causal decision IDs."
```