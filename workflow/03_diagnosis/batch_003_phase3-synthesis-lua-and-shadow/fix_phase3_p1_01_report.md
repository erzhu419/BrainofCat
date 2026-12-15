## PASS — P1-01 closed

Fixed [Runtime.lua](addon/Runtime.lua#L1373) to preserve scan uncertainty across Cat2’s polling gap, recheck recently missing enemy GUIDs, and clear stale history on session resets or clock rollback.

The [new regression](o2o-dps/tests/test_track_a_phase3_lua_v1.py#L1693) uses the installed Cat2 `OnUpdate` handler.

- **Zero false Live Slams** at 1120.05, 1120.10 and 1120.15 seconds in both distance cases.
- Bounds remain `[1, unknown]` throughout the eviction gap. Fully visible, confirmed melee pairs retain `[2, unknown]`.
- Confirmed death restores `[1, 1]` immediately.

### Verification

| Check | Result |
|---|---:|
| 10 focused pytest suites | 295 passed + 117 subtests |
| Phase 2 pytest suite | 117 passed |
| **Total** | **412 passed + 117 subtests** |
| Failures, errors, skips | **0** |
| Lua 5.0.3 `luac -p` | 20/20 |
| Forbidden constructs | 0 |
| TOC initialization | 18/18 |
| `liveMode` default | `false` |

### Final identifiers

**Branch** `brainofcat/v2-phase3`

**Test commit**
```text
8967e9b09f70500fc60ac943a4bebc6a5c49ff64
```

**`addon/Runtime.lua` SHA-256**
```text
a17fe28da843af3758f891dc9dd14e0a2aa735a2749e996b5ec11d3d5cfe339d
```

The nested tracked working tree is clean. Both protected branches and `.track-a-stage-f943mcuo/` remain untouched. The runtime fix is saved outside the nested Git repository.

Validation used real Lua 5.0.3, installed Cat2 sources and mocked WoW APIs. No in-game combat session was performed.