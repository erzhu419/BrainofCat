**All four P1 findings fixed.** All required verification passed.

| Finding | Result |
|---|---|
| P1-01 | Legacy Track B and Bloodthirst profiles excluded from Track A execution and cloning. Smoke completion bound to profile name and ID. |
| P1-02 | Cloning aborts before import or save if any existing profile would lose persisted data. |
| P1-03 | Unknown fingerprints display a neutral HUD. All four delayed-login events trigger automatic refresh. |
| P1-04 | Truncated confirmations and merged JSONL records fail read-back and cannot earn Stage 4/4. |

### Verification

| Check | Result |
|---|---:|
| Focused pytest suites | 10/10 |
| Tests passed | **345** |
| Subtests passed | **141** |
| Failures / errors / skips | **0 / 0 / 0** |
| Lua 5.0.3 `luac -p` | 20/20 |
| Forbidden constructs | 0 |
| TOC initialization | 18/18 |
| M3 probes | 9/9 |
| Disk-backed audit scenarios | 30/30 |

Both protected Lua files and the Track B `EnsureZeroConfiguration` body remain byte-identical. All three safety flags remain `false`. Protected branches and `.track-a-stage-f943mcuo/` remain untouched.

### Commit and fingerprints

Nested `o2o-dps` branch `brainofcat/v2-phase3` has a clean tracked working tree.

**Commit SHA**
```text
805cd8c90e62f7caba76a76fc292a6ebc0f5c46e
```

**`addon/Cat2ZeroConfigBridge.lua` SHA-256**
```text
2d7060ce3098ec08e6c06e7b190f653dd692654e8be31f429b25d07030c7194f
```

**`addon/Runtime.lua` SHA-256**
```text
28beda9d74f239cbdb63616cf735f5d3f628ccf5de398d6ab0a8645455a85022
```

The two root Lua files were updated directly. The nested commit contains the regression tests.

**Verification boundary:** Real Lua 5.0.3, installed Cat2 sources, mocked WoW/Nampower APIs and temporary-file read-back were exercised. Live in-game validation remains outstanding. The previously documented stock-Lua `math.huge` limitation in the legacy exporter remains unchanged.