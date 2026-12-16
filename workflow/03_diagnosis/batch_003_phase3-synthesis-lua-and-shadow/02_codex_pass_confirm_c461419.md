# Focused read-only QA — `c461419`

**VERDICT: FAIL — 0 P0, 4 P1 issues.**

All reported regression totals were reproduced. Independent testing exposed four edge cases that prevent unconditional sign-off.

The audit used real Lua 5.0.3, installed Cat2 sources, mocked WoW/Nampower APIs and actual temporary-file JSONL read-back. No original workspace files were modified.

## 1. Repository integrity — PASS

| Check | Result |
|---|---|
| `brainofcat/v2-phase3` | `c461419193db1a4fed89c0184f18f0db347155d9` |
| Tracked working tree | Clean |
| Protected `brainofcat/v2-phase2` | `d596004` unchanged |
| Protected `main` | `3926852` unchanged |
| `.track-a-stage-f943mcuo/` | Contents and timestamps unchanged |
| `liveMode` default | `false` |
| `allow_o4` | `false` |
| `allow_1t_precast` | `false` |

All four exact SHA-256 fingerprints match.

| File | SHA-256 |
|---|---|
| `Cat2ZeroConfigBridge.lua` | `72582042e7c50f5f21be6072a0fe72e71fb6304e4c2be0112170f06b990c67e6` |
| `Runtime.lua` | `300b84ecef43af2f8b8b4f9bef5012bbd419e23f9d34b149459d353b765253c0` |
| `GeneratedTrackAPolicyV1.lua` | `f7aa05b5de153f7b7e1da761fd5e972dbe0bc5e9ab22e03ff97db0698fc4eba4` |
| `ShadowPairExport.lua` | `58610762abd3804a9b3485b368494c1cb6ee9b566c3b9d1899dd65163a48c851` |

## 2. Compatibility and regression — PASS

| Check | Independent result |
|---|---:|
| Lua 5.0.3 `luac -p` | 20/20 |
| Forbidden constructs | 0 |
| `string.match` in `Runtime.lua` | 0 |
| TOC initialization | 18/18 |
| M3 diagnostic probes | 9/9 |
| Focused pytest suites | 10/10 |
| Tests passed | **334** |
| Subtests passed | **129** |
| Failures / errors / skips | **0 / 0 / 0** |

The complete pytest run used `LUA50=/tmp/boc-lua/bin/lua` and finished in 23.92 seconds.

[Compatibility log](/tmp/boc-ro-c461419.eJwIOf5j/out/compat.log) · [M3 probes](/tmp/boc-ro-c461419.eJwIOf5j/out/probes.log) · [Pytest log](/tmp/boc-ro-c461419.eJwIOf5j/out/focused-complete.log) · [JUnit XML](/tmp/boc-ro-c461419.eJwIOf5j/out/focused-complete.xml)

## 3. Independent UX verification

| Scenario | Result |
|---|---|
| Ordinary existing 2H profile, Stage 1/4 login | PASS |
| Clone through public import API with `nil` overwrite and public save | PASS |
| Ordinary original profile preserved, repeated clone idempotent | PASS |
| Dedicated profile preferred when present | PASS |
| Shadow-only first step and automatic causal tracing | PASS |
| Live HUD updates and 30-second automatic verification | PASS |
| Truncated opener rejected | PASS |
| Zero confirmations rejected | PASS |
| `cost20`, `cost30`, `reset_smoke` | PASS |
| Track B DW HUD and quota isolation | PASS |
| Existing legacy Track B profile alongside user 2H | **FAIL** |
| Delayed equipment or spellbook availability | **FAIL** |
| Original profile containing unavailable cards | **FAIL** |
| Malformed JSONL read-back | **FAIL** |

The successful 30-second control produced **241 consecutive decisions, one causal confirmation, zero malformed records**, and `openerTruncated=false`. The HUD reached Stage 4/4 exactly at 30 seconds. A forced ring-buffer truncation remained at Stage 3/4 despite having a confirmation.

[Independent UX results](/tmp/boc-ro-c461419.eJwIOf5j/out/ux-complete.log) · [Normal run trace](/tmp/boc-ro-c461419.eJwIOf5j/out/audit-mdfm0fxk/client-apis-normal/trace.log) · [Exported JSONL](/tmp/boc-ro-c461419.eJwIOf5j/out/audit-mdfm0fxk/client-apis-normal/BrainOfCatTrackAShadowStream.jsonl)

## 4. Remaining P1 findings

### P1-01 — Legacy Track B configuration can bypass cloning and earn Stage 4/4

**Reproduced** with an active ordinary 2H profile, an existing stock `BrainOfCat Shadow` profile, an existing `/boc run` macro and completed Fury quota.

- Login incorrectly displays Stage 3/4.
- `/boc run` executes `BrainOfCat Shadow`.
- The 30-second check passes with zero imports and zero saves.
- Creating the dedicated clone afterward retains this previous PASS.

When the legacy profile is active, `/boc tracka` can also clone its DW action list, including `warrior_bloodthirst`.

[Cat2ZeroConfigBridge.lua:531–585](addon/Cat2ZeroConfigBridge.lua#L531) permits legacy fallback. The [existing regression test](o2o-dps/tests/test_track_a_phase3_lua_v1.py#L2950) explicitly expects this fallback, explaining why pytest remains green.

**Recommended correction:** Exclude the legacy bridge from Track A source selection and execution. Bind verification evidence to the dedicated configuration.

### P1-02 — The original saved profile can change during cloning

**Reproduced** with a valid 2H profile containing a temporarily unregistered third-party card.

| Original saved field | Before clone | After clone |
|---|---:|---:|
| `enabled` | 1 | 0 |
| `minimizedVisible` | 1 | 0 |

Cat2 restores missing cards as disabled placeholders. Its public serializer subsequently saves every runtime profile. The bridge compares against the already-normalized runtime representation and reports the original unchanged.

[Bridge source verification](addon/Cat2ZeroConfigBridge.lua#L1059) · [Cat2 placeholder restoration](../Cat2/Core/Persistence.lua#L106) · [Cat2 serializer](../Cat2/Core/Persistence.lua#L209)

**Recommended correction:** Check persisted source equivalence before importing and saving. Refuse cloning when serialization would change the original.

### P1-03 — Delayed login observations leave stale Track B `12/12`

**Reproduced independently** with delayed `GetItemInfo` and delayed spellbook availability.

After `PLAYER_ENTERING_WORLD`, `UNIT_INVENTORY_CHANGED` and `SPELLS_CHANGED`, the runtime fingerprint correctly resolves to `track_a`, while the HUD continues displaying `12/12`. Manual `/boc status` restores Stage 1/4.

[HUD dispatch](addon/Cat2ZeroConfigBridge.lua#L1245) · [Login event subscriptions](addon/Cat2ZeroConfigBridge.lua#L1402)

**Recommended correction:** Display a neutral pending state for unknown fingerprints and refresh the HUD when equipment or talent observations become available.

### P1-04 — Incomplete JSONL confirmations can falsely pass read-back

Two independently parsed corruption cases reproduced false acceptance.

| Read-back fault | Valid paired confirmations | HUD result |
|---|---:|---|
| Final confirmation missing closing `}` | 0 | Stage 4/4 PASS |
| Partial previous line corrupting the first decision | 0 | Stage 4/4 PASS |

Both cases set `readBackVerified=true`. Python's JSON parser independently rejected the malformed records.

The [JSONL scanner](addon/Runtime.lua#L2448) uses Lua 5.0-compatible `string.find`, but extracts envelope fields without validating complete JSON record boundaries.

**Recommended correction:** Require a complete, structurally valid decision and confirmation record before counting either toward acceptance.

[Corrupted read-back evidence](/tmp/boc-ro-c461419.eJwIOf5j/out/audit-mdfm0fxk/client-apis-cut/returned.jsonl) · [False-PASS trace](/tmp/boc-ro-c461419.eJwIOf5j/out/audit-mdfm0fxk/client-apis-cut/trace.log)

## 5. Verification boundary

Track B `17/34/0` controls preserved both 5/12 and 12/12 HUD and quota states through the Track A commands. An existing stock-Lua `math.huge` compatibility issue affects the legacy exporter at login. The Track A stream handles that condition successfully.

No live game-client session was performed. All independent harnesses and evidence remain confined to `/tmp/boc-ro-c461419.eJwIOf5j/`.

**Sign-off withheld pending closure of the four P1 findings.**

```yaml
VERDICT: FAIL
REMAINING_P0_ISSUES: []
REMAINING_P1_ISSUES:
  - "P1-01 Legacy Track B profile can bypass cloning and earn Track A verification"
  - "P1-02 Cloning can modify persisted original profile flags for unavailable cards"
  - "P1-03 Delayed login observations can leave stale Track B 12/12 HUD"
  - "P1-04 Malformed JSONL records can falsely pass Stage 4/4 read-back verification"
```