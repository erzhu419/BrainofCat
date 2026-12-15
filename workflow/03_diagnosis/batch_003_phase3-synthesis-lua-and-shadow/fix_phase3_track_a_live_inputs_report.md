**Fixed and verified.** Track A and Track B now share `LiveCoreWarriorInputs` in `addon/Runtime.lua`.

Invalidated observations block Live submission, prevent Shadow counting, and revoke pending Shadow samples. Physical retargeting remains intact, and `liveMode = false` is unchanged.

### Verification

| Check | Result |
|---|---:|
| Lua 5.0.3 `luac -p` | 20/20 |
| Forbidden constructs | 0 |
| TOC initialization | 18/18 |
| New regression subtests | 44/44 |
| All nine pytest suites | 178 passed |
| Pytest subtests | 81 passed |

Zero failures, errors, or skips.

### Commit

**Branch:** `brainofcat/v2-phase3`

**Test commit SHA**
```text
330eab36df838f19d79c4a187a9ec3b103799f06
```

**`addon/Runtime.lua` SHA-256**
```text
cee80d7924134ab29b2b182948084645e5f6677f49c7a8d2c4638841e2003732
```

The nested repository is clean. The runtime fix remains in the root addon directory, outside the nested Git repository. Protected branches and `.track-a-stage-f943mcuo/` were untouched.