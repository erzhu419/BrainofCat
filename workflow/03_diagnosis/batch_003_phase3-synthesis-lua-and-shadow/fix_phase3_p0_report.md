## Phase 3 surgical fix pass — PASS

Implemented all **13 P0 fixes and 6 P1 improvements**. All requested regression suites passed under real Lua 5.0.3.

| Verification | Result |
|---|---|
| Branch | `brainofcat/v2-phase3` |
| Commit | `06fceb11c1802fa817fa059dc7b972f485750f61` |
| Requested seven suites | **241 passed, 30 subtests passed** |
| Additional runtime, bridge, Fury and pinned Cat tests | **55 passed** |
| Total distinct tests | **296 passed, 30 subtests passed** |
| Lua 5.0.3 `luac -p` | PASS |
| Forbidden constructs | **0** |
| Deterministic regeneration | PASS |
| Tracked working tree | Clean |

## P0 fix map

| ID | Fix implemented |
|---|---|
| P0-01 | Revalidate live time, target GUID, target/equipment epochs and track fingerprint before resolution and submission. Reject stale snapshots. |
| P0-02 | Require strictly post-submission cooldown, buff, stance and queue evidence in both Lua and Python. |
| P0-03 | Add per-press acceptance memory, consumable replay protection and shared queue-slot guards. |
| P0-04 | Restore Cat rare-elite and named-boss classification. Reset target combat age on swaps. |
| P0-05 | Restore Phase 2 O2 projected-health branches and O5 queue preservation. |
| P0-06 | Preserve numeric wave zero in both controllers. |
| P0-07 | Cancel cached lower-rank HS/Cleave directly, verify queue clearance and release rejected presses. |
| P0-08 | Gate DW and inactive Fury on known, fresh observations. Preserve missing GCD semantics in checkpoints. |
| P0-09 | Enforce physical immunity, melee range and validated retarget constraints. |
| P0-10 | Prevent synthetic pending state after rejected Slam. Reconcile successful interruptions immediately. |
| P0-11 | Merge ExpertTrace sink attribution into one causal decision and one continuous-stream entry. |
| P0-12 | Invalidate weapon swing anchors across equipment transitions until fresh evidence arrives. |
| P0-13 | Enforce control-action permission vetoes across Cat delegation and option handlers. |

## P1 fix map

| ID | Improvement implemented |
|---|---|
| P1-01 | Produce validated single-target upper bounds while retaining uncertainty for unavailable or inconsistent scans. |
| P1-02 | Validate known talent allocations against Track A `21/30/0` and Track B `17/34/0`. |
| P1-03 | Scope legacy coalescing by track, policy, pull, session and observation epochs. |
| P1-04 | Add independent Track A Shadow eligibility and counting without consuming Fury export quota. |
| P1-05 | Connect calibrated Sweeping cost through runtime and character configuration, supporting 20 and default 30. |
| P1-06 | Add real-Lua regressions covering all reproduced failures, real ExpertTrace wrappers, installed Cat2 cancellation and direct Phase 2 comparisons. |

## Lua and compiler verification

- All **11 touched Lua files** passed Lua 5.0.3 compilation and the forbidden-construct scan.
- All **18 TOC-loaded files** compiled and initialized successfully with mocked WoW APIs.
- Regeneration matched byte-for-byte under `PYTHONHASHSEED=1`, `23`, `8888`, and recursively reversed JSON keys.
- The inactive Fury artifact was also regenerated and verified against its compiler.

**Generated Track A artifact**

`addon/GeneratedTrackAPolicyV1.lua` — 33,385 bytes

```text
SHA-256
ce32a734e653da33fa50015e1722ddea333120634f0d69d0f803614679ade6e9
```

## Full test output

**Requested seven-suite run**

```text
.......................................... [ 17%]
........................................................................ [ 47%]
........................................................................ [ 77%]
.......................................................                  [100%]
241 passed, 30 subtests passed in 282.90s (0:04:42)
```

**Final addon/compiler rerun after hardening**

```text
.......................................... [ 33%]
........................................................................ [ 91%]
..........                                                               [100%]
124 passed, 30 subtests passed in 15.06s
```

**Independent Phase 2 run**

```text
........................................................................ [ 61%]
.............................................                            [100%]
117 passed in 270.29s (0:04:30)
```

**Additional runtime, bridge, Fury and pinned Cat tests**

```text
.......................................................                  [100%]
55 passed in 14.93s
```

## Repository integrity

Both protected branches remain unchanged.

| Branch | HEAD |
|---|---|
| `brainofcat/v2-phase2` | `d59600445772df7ed0c56f0db70a1c8992be4dfc` |
| `main` | `39268526f180598bc533cb188664ad8fc26ff886` |

The six nested repository changes are committed. The nine root addon files were updated directly because `addon/` is outside the nested Git repository. The pre-existing untracked `.track-a-stage-f943mcuo/` directory remains untouched.

I retained the 500 ms freshness limit and used observation timestamps as fallback press identities for anonymous replays. Existing same-timestamp reconciliation tests now explicitly verify rejection before advancing the clock.

**Remaining validation boundary:** No in-game Turtle WoW combat session was performed. Live mode remains disabled by default. The regression results establish closure in the tested Lua runtime and simulator environment.