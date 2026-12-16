# Focused read-only QA sign-off — `805cd8c`

**VERDICT: PASS — 0 remaining P0, 0 remaining P1 issues.**

All four previously reported P1 failures were independently reproduced against `c461419` and confirmed closed against `805cd8c`.

## 1. Repository integrity — PASS

| Check | Verified result |
|---|---|
| Branch | `brainofcat/v2-phase3` |
| HEAD | `805cd8c90e62f7caba76a76fc292a6ebc0f5c46e` |
| Tracked working tree | Clean |
| Protected `brainofcat/v2-phase2` | `d596004` unchanged |
| Protected `main` | `3926852` unchanged |
| `.track-a-stage-f943mcuo/` | Contents and timestamps unchanged |
| `liveMode` default | `false` |
| `allow_o4` | `false` |
| `allow_1t_precast` | `false` |
| Track B `EnsureZeroConfiguration` | Byte-identical to previous version |

The before-and-after integrity snapshots are identical. No original workspace files were modified.

### SHA-256 fingerprints

All four exact fingerprints match the supplied reports.

| File | Verified SHA-256 |
|---|---|
| `Cat2ZeroConfigBridge.lua` | `2d7060ce3098ec08e6c06e7b190f653dd692654e8be31f429b25d07030c7194f` |
| `Runtime.lua` | `28beda9d74f239cbdb63616cf735f5d3f628ccf5de398d6ab0a8645455a85022` |
| `GeneratedTrackAPolicyV1.lua` | `f7aa05b5de153f7b7e1da761fd5e972dbe0bc5e9ab22e03ff97db0698fc4eba4` |
| `ShadowPairExport.lua` | `58610762abd3804a9b3485b368494c1cb6ee9b566c3b9d1899dd65163a48c851` |

## 2. Compatibility and regression — PASS

| Check | Independent result |
|---|---:|
| Lua 5.0.3 `luac -p` | 20/20 |
| Forbidden constructs | 0 |
| TOC initialization | 18/18 |
| M3 diagnostic probes | 9/9 |
| Focused pytest suites | 10/10 |
| Tests passed | **345** |
| Subtests passed | **141** |
| Failures / errors / skips | **0 / 0 / 0** |

The complete pytest run used `LUA50=/tmp/boc-lua/bin/lua` and finished in 24.93 seconds.

[Compatibility log](/tmp/boc-ro-805cd8c.IwPyM8hD/out/compat.log) · [M3 probes](/tmp/boc-ro-805cd8c.IwPyM8hD/out/probes.log) · [Pytest log](/tmp/boc-ro-805cd8c.IwPyM8hD/out/focused.log) · [JUnit XML](/tmp/boc-ro-805cd8c.IwPyM8hD/out/focused.xml)

## 3. Independent P1 closure verification

The independent harness exercised 48 current-version scenarios and 15 previous-version controls. **All 63 matched their expected outcomes.**

### P1-01 — Legacy Track B fallback — CLOSED

- Active ordinary 2H profile, existing legacy profile, existing macro and Fury `12/12` correctly produce Stage `1/4` with `/boc tracka`.
- `/boc run` refuses execution before cloning, with zero casts.
- An active `BrainOfCat Shadow` profile is refused with `track_b_profile_refused`, zero imports and zero saves.
- The dedicated clone executes in Shadow mode and earns its own verification.
- Previous completion evidence with a mismatched profile name or ID is discarded.

A valid manually configured active 2H Shadow profile remains supported by design. Renaming the verified profile cleared its completion and returned the HUD to Stage `3/4`.

### P1-02 — Persisted missing-card mutation — CLOSED

| Observation | Before clone | After refusal |
|---|---:|---:|
| Persisted `enabled` | 1 | 1 |
| Persisted `minimizedVisible` | 1 | 1 |
| Imports | 0 | 0 |
| Saves | 0 | 0 |

Cat2 restored the missing card as a disabled runtime placeholder. The bridge correctly refused cloning with `persisted_profile_has_missing_card_or_mismatch`.

The complete persisted configuration remained identical. An unavailable card in another existing profile also triggered safe refusal.

### P1-03 — Delayed login HUD — CLOSED

Delayed item information, delayed spellbook availability and both delays together were tested independently.

| Event after observations become available | Result |
|---|---|
| `PLAYER_ENTERING_WORLD` | Stage 1/4 |
| `UNIT_INVENTORY_CHANGED` | Stage 1/4 |
| `SPELLS_CHANGED` | Stage 1/4 |
| `CHARACTER_POINTS_CHANGED` | Stage 1/4 |

Every delayed login displayed a neutral pending HUD without stale `12/12`. Automatic refresh succeeded without manual commands, and the original Fury quota remained unchanged.

### P1-04 — Malformed JSONL acceptance — CLOSED

Real temporary-file read-back was independently checked using Python's JSON parser.

| Scenario | Valid paired confirmations | `readBackVerified` | HUD |
|---|---:|---|---|
| Valid 30-second control | 1 | `true` | Stage 4/4 |
| Final confirmation missing `}` | 0 | `false` | Stage 3/4 |
| Partial previous line corrupting first decision | 0 | `false` | Stage 3/4 |

Both corruption cases returned `malformed_json_object` and withheld completion despite an in-memory causal confirmation.

The valid control produced 241 consecutive decisions, one causal confirmation, zero malformed records and `openerTruncated=false`.

[Independent comparison results](/tmp/boc-ro-805cd8c.IwPyM8hD/out/comparison-final.log) · [Valid control](/tmp/boc-ro-805cd8c.IwPyM8hD/out/comparison-0zrd08ce/805cd8c-client-valid/trace.log) · [Truncated confirmation](/tmp/boc-ro-805cd8c.IwPyM8hD/out/comparison-0zrd08ce/805cd8c-client-cut/trace.log) · [Corrupted first decision](/tmp/boc-ro-805cd8c.IwPyM8hD/out/comparison-0zrd08ce/805cd8c-client-partial/trace.log)

## 4. Verification boundary

Testing used real Lua 5.0.3, installed Cat2 sources, mocked WoW/Nampower APIs and disk-backed JSONL files. Live game-client validation remains outstanding.

The previously documented stock-Lua `math.huge` limitation in legacy logging remains unchanged. It did not prevent any requested Track A verification.

All test copies and evidence are confined to `/tmp/boc-ro-805cd8c.IwPyM8hD/`.

[Final integrity log](/tmp/boc-ro-805cd8c.IwPyM8hD/out/integrity.log)

**Focused Track A HUD/Clone QA sign-off granted for `805cd8c`.**

```yaml
VERDICT: PASS
REMAINING_P0_ISSUES: []
REMAINING_P1_ISSUES: []
```