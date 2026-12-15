## Phase 3 implemented and committed

**Branch** `brainofcat/v2-phase3`  
**Commit** `1d1b2a7038a45e61d204a0a2eb9397f0d2e452d0`  
**Parent** `d596004`

All explicitly requested test suites pass. The broader regression run identified 32 pre-existing failures, each reproduced against the original `d596004` source.

### Implementation

- **Runtime hardening** — event-invalidated 172-slot identity cache, per-press queue sampling, explicit observation uncertainty, target and equipment epochs, Slam lifecycle tracking, boss classification, and a configurable 512-entry continuous Shadow ring.
- **Track A** — stateful Lua controller and deterministic Python compiler with matching `Resolve`, `Commit`, and `Reconcile` semantics. Includes masked HOLD, WAIT, PENDING, dynamic Sweeping costs, S5 opener handling, and O3 tie-breaking.
- **Track B** — independent DW fingerprint and Bloodthirst baseline, explicit missing-offhand handling, and protection against Track A state leakage.
- **Addon integration** — `liveMode = false` remains the default. Existing calibration, checkpoint, smoke, bridge, and legacy Cleave card contracts are preserved.

### Changed files

Final file lengths are shown below.

| File | Lines |
|---|---:|
| `BrainOfCat.toc` | 27 |
| `addon/Runtime.lua` | 3,232 |
| `addon/O2OPolicyBrainCard.lua` | 128 |
| `addon/TrackAPolicyBrainV1.lua` | 388 |
| `addon/GeneratedTrackAPolicyV1.lua` | 676 |
| `o2o-dps/o2o_dps/track_a_lua_compiler_v1.py` | 559 |
| `o2o-dps/o2o_dps/track_a_policy_v1.lua` | 532 |
| `o2o-dps/policies/track_a_phase3_v1.json` | 53 |
| `o2o-dps/tests/test_track_a_phase3_lua_v1.py` | 496 |
| `o2o-dps/tests/track_a_phase3_runtime_v1.lua` | 354 |
| **Total** | **6,445** |

The nested commit contains five new files and 1,994 insertions. The root addon files are updated in place.

### Verification

| Test | Result |
|---|---|
| Phase 3 Python ↔ Lua 5.0.3 parity | **22 passed, 15 subtests passed** |
| Phase 3 LuaJIT verification | **22 passed, 15 subtests passed** |
| Windows Python `unittest` focused run | **152 passed** |
| Existing Phase 2 suite | **117 passed** |
| Combined requested regression suites | **269 passed, 15 subtests passed** |
| Lua 5.0.3 `luac -p` | **PASS** |
| Deterministic Lua regeneration | **Byte-identical** |
| Git whitespace validation | **PASS** |

Combined pytest output:

```text
269 passed, 15 subtests passed in 294.28s (0:04:54)
```

The Lua verification used an actual Lua 5.0.3 interpreter and compiler. The golden tests also exercise cache invalidation, receipt mismatches, timeout expiry, Sweeping boundaries, cast lifecycle, continuous Shadow recording, and A → B → A transitions.

### Full regression findings

The complete existing suite collected 4,588 tests. Its initial WSL run reported 4,464 passes, 60 failures, nine errors and 56 skips. Windows reruns resolved 37 reported failures and errors.

All 32 remaining failures also occurred on the original baseline.

| Existing failure category | Count |
|---|---:|
| Frozen Python source and protocol identities | 25 |
| Deployed Cat and SavedVariables identities | 4 |
| Teammate hostile-target persistence | 2 |
| Upper Kara native replay discrepancy | 1 |

**No new regression was identified.** The repository-wide 100% pass requirement remains unmet because of these baseline failures.

[Detailed verification report and failing test IDs](/tmp/BrainOfCat-phase3-verification.txt)

### Deployment status

Shadow remains enabled by default. O4 and single-target precasting remain disabled. I selected a 500 ms observation freshness limit and a 1,500 ms pending timeout as conservative initial defaults. These require in-game calibration.

The implementation has passed interpreter and mocked-runtime verification. Live Turtle WoW combat validation remains outstanding.

The nested repository has no uncommitted tracked changes. Its pre-existing untracked `.track-a-stage-f943mcuo/sources.tar.gz` was left untouched. Neither `main` nor `brainofcat/v2-phase2` was modified.