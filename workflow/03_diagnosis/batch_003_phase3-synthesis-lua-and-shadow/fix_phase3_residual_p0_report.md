## Phase 3 residual fix pass complete

All **5 residual P0s and 3 residual P1s** have fixes and regression coverage. All 398 tests and 37 subtests passed.

**Nested commit** `07bee5a64aedf93f43501d53c39e174baca7c60e`  
**Branch** `brainofcat/v2-phase3`  
**Tracked working tree** Clean

### Fixes

| ID | Resolution |
|---|---|
| P0-05 | Restored completed O2 Slam immediate re-entry and resource-specific HOLD arbitration in both Python and Lua. |
| P0-08 | Blocked DW proposals on unknown or invalidated observations. Isolated unknown tracks from Fury exports and quota consumption. |
| P0-09 | Revalidated physical immunity and melee range at submission. Rejected same-GUID, immune, and unverifiable retarget candidates. |
| P0-10 | Covered all five Slam ranks and synchronous rejection events. Emergency Execute succeeds on the next 50 ms press. |
| P0-11 | Unified repeated same-press evaluations into one persisted decision and continuous-stream entry, preserving sink counts and trace links. |
| P1-01 | Consumed Cat2’s complete enemy list and prevented false single-target certification when enemy distances are unavailable. |
| P1-02 | Preserved partial talent evidence and rejected contradictory Track A/B allocations. |
| P1-04 | Required complete observations and matching causal decision IDs for Track A Shadow counting, independently of Fury quota. |

**P0-05 interpretation:** The requested Death Wish cast conflicts with the confirmation audit and Phase 2 reference implementation. I followed the verified Phase 2 behavior. With the declared next wave, queued Cleave and unrelated Sweeping HOLD, O5 preserves Cleave and holds Death Wish. The regression compares against the original Phase 2 controller.

### Verification

| Test suite | Passed |
|---|---:|
| `test_track_a_phase3_lua_v1.py` | 46 + 37 subtests |
| `test_compile_policy.py` | 9 |
| `test_shadow_checkpoint_addon_contract.py` | 6 |
| `test_shadow_checkpoint_smoke_addon_contract.py` | 3 |
| `test_shadow_pair_export_addon_contract.py` | 9 |
| `test_addon_calibration_contract.py` | 68 |
| `test_track_a_phase2_v1.py` | 117 |
| Additional runtime contract | 17 |
| Additional Cat2 bridge | 13 |
| Additional Fury Shadow | 5 |
| Additional pinned-Cat and P0 policy | 105 |
| **Total** | **398 + 37 subtests** |

Zero failures and zero skips.

| Additional verification | Result |
|---|---|
| Real Lua 5.0.3 syntax | 20/20 PASS |
| Forbidden constructs | 0 violations |
| TOC-order initialization | 18/18 PASS |
| Deterministic regeneration | 6/6 byte-identical |
| Inactive Fury regeneration | Byte-identical |
| Additional stateful Python/Lua comparisons | 500/500 PASS |

Verified using `/tmp/boc-lua/bin/lua` and `/tmp/boc-lua/bin/luac`, both Lua 5.0.3.

### Generated artifact

`addon/GeneratedTrackAPolicyV1.lua`

- **Size** 34,958 bytes
- **SHA-256** `ff01a38a4d9fac8377eb07b14e88a57abe989817e44a519a20a6e6ccf9b0797e`

All six combinations of `PYTHONHASHSEED=1,23,8888` and normal/reversed JSON keys produced identical bytes.

### Repository safeguards

- `brainofcat/v2-phase2` remains at `d596004`.
- `main` remains at `3926852`.
- `.track-a-stage-f943mcuo/` remains untouched.
- `liveMode` defaults to `false`.
- Root `addon/` changes are applied directly in the shared workspace, outside the nested commit.

Retargeting now requires affirmative evidence that the alternate GUID is physically attackable. Unknown immunity fails closed.

Runtime verification used real Lua 5.0.3 with mocked WoW APIs and installed Cat2 integration. In-game combat validation remains unperformed. **Shadow remains the default.**