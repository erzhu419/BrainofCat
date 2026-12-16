# Final Tier-L QA Sign-Off — `d7a34ad`

**VERDICT — FAIL**

All five previously open findings are independently verified as fixed. The complete 16-seed B2 replay also reproduced exactly. However, independent integration testing uncovered **two remaining P1 issues** affecting durable Shadow evidence.

**Keep Live disabled.**

[Full independent audit report and reproduction instructions](/tmp/boc-tierL-d7a34ad.pmb7bIPQ/out/signoff.md)

## 1. Workspace and integrity — PASS

| Check | Verified result |
|---|---|
| Branch | `brainofcat/v2-phase3` |
| HEAD | `d7a34adddbf12d35a1a026faac57c2f30015bdf5` |
| Tracked working tree | Clean |
| Protected Phase 2 | `d596004` unchanged |
| Protected main | `3926852` unchanged |
| Staging directory | Content and metadata unchanged |
| Root addon, TOC and Git index | Unchanged |
| Safety defaults | All three `false` |

All requested SHA-256 hashes matched exactly.

| File | SHA-256 |
|---|---|
| `GeneratedTrackAPolicyV1.lua` | `f7aa05b5de153f7b7e1da761fd5e972dbe0bc5e9ab22e03ff97db0698fc4eba4` |
| `Runtime.lua` | `ba366f549392b77d0cb0b3ca24ae7cf639703f5707f28900434620b75c080dcf` |
| `ShadowPairExport.lua` | `58610762abd3804a9b3485b368494c1cb6ee9b566c3b9d1899dd65163a48c851` |

All execution occurred inside `/tmp/boc-tierL-d7a34ad.pmb7bIPQ/`. Final integrity snapshots were byte-identical.

## 2. Compatibility, compilation and regression — PASS

| Verification | Result |
|---|---:|
| Lua interpreter and compiler | 5.0.3 |
| `luac -p` | 20/20 |
| Additional receipt fixture | PASS |
| Forbidden constructs | 0 |
| Mocked TOC initialization | 18/18 |
| Track A deterministic regeneration | 6/6 byte-identical |
| Inactive Fury regeneration | Byte-identical |
| Supplied M3 probes | 9/9 |
| Ten focused pytest suites | 317 passed |
| Additional Phase 2 regression | 117 passed |
| **Combined pytest** | **434 passed + 129 subtests** |
| Failures / errors / skips | **0 / 0 / 0** |

[Compatibility log](/tmp/boc-tierL-d7a34ad.pmb7bIPQ/out/compat.log) · [Regeneration hashes](/tmp/boc-tierL-d7a34ad.pmb7bIPQ/out/regen.log) · [M3 probes](/tmp/boc-tierL-d7a34ad.pmb7bIPQ/out/probes.log) · [Pytest results](/tmp/boc-tierL-d7a34ad.pmb7bIPQ/out/focused.log)

## 3. All five previous findings — CLOSED

| Finding | Independently observed result |
|---|---|
| P0-01 | Both explicit rejection and `SPELL_FAILED_SELF` overrode the provisional Juju event. Controller stock **3**, inventory **3**, cooldown **0**. |
| P1-01 | Secondary distance 9/0 produced `[1, unknown]`, zero Slam submissions and zero casts. |
| P1-02 | Native and Lua agreed on all three declared-route rows — HOLD, Death Wish, Death Wish. |
| P1-03 | Three targets, add targeted, visible boss and 4,000 ms TTK selected Juju Flurry. No-boss control held. |
| P1-04 | Two-piece Dreadnaught Death Wish was proposed, validated and submitted at both 9 and 10 rage. |

All positive and negative controls passed.

[Independent acceptance script](/tmp/boc-tierL-d7a34ad.pmb7bIPQ/items/verify.py) · [Detailed observations](/tmp/boc-tierL-d7a34ad.pmb7bIPQ/items/results.log)

## 4. Durable Track A Shadow export — PARTIAL PASS

### Successful checks

| Verification | Result |
|---|---|
| Default capacity | 4096 |
| Explicit capacity override | PASS |
| 30-second simulation at 20 Hz | 600/600 decisions |
| Duplicate decisions | 0 |
| Sequence continuity | 1–600 |
| Encounter identity | Consistent |
| Matched expert/server confirmations | 2/2 |
| Default-capacity wrap | 4,101/4,101 persisted |
| Pre-eviction preservation | PASS |
| Encounter truncation counters | PASS |
| Interrupted-write retry | 18/18 recovered |
| Segment, combat-end and logout flush | PASS |
| `/boctracka status` and `flush` | PASS |
| Non-Track-A filtering | 210 decisions, zero Track A file writes |
| Fury quota advancement by Track A | 0 |

The simulation used actual temporary-file append and read-back operations behind mocked Nampower APIs.

[JSONL verification results](/tmp/boc-tierL-d7a34ad.pmb7bIPQ/shadow/verify.log) · [600-decision stream](/tmp/boc-tierL-d7a34ad.pmb7bIPQ/shadow/trial/check.YQRe/thirty/BrainOfCatTrackAShadowStream.jsonl)

### New P1-01 — Segment flush preserves revoked proposals

**Reproduced independently across all nine segment boundaries.**

A downstream Cat2 step re-evaluated the same Brain decision after GCD information became unavailable.

| Sequence | Final memory | Persisted JSONL |
|---|---|---|
| 63 | DELEGATE | DELEGATE |
| 64 | DELEGATE | **Sweeping Strikes** |
| 65 | DELEGATE | DELEGATE |

The same discrepancy occurred at sequences **64, 128, 192, 256, 320, 384, 448, 512 and 576**.

All 27 tested re-evaluations revoked their proposals in memory. All nine segment-ending rows retained stale proposals on disk. The 18 neighboring rows were correct.

Combat end, repeated flushes and logout failed to repair them, despite reporting 600 exported decisions and zero pending records.

The cause is the immediate segment flush at [Runtime.lua:2458–2460](addon/Runtime.lua#L2458), followed by an in-memory replacement at [Runtime.lua:2548–2563](addon/Runtime.lua#L2548) after the export cursor has advanced.

**Required closure:** Preserve the finalized decision on disk by deferring open-trace export or supporting deterministic correction records.

[Reproduction script](/tmp/boc-tierL-d7a34ad.pmb7bIPQ/out/boundary.py) · [Nine discrepancies](/tmp/boc-tierL-d7a34ad.pmb7bIPQ/out/boundary.dy70p738/player/differences.json)

### New P1-02 — Fury quota completion suppresses Track A confirmations

Reproduced through `/boc run` using the installed Cat2 configuration runner, Bloodrage card, all 18 addon modules and typed server events.

| Fury quota | Trace activation | Decisions | Confirmations |
|---|---|---:|---:|
| 7/12 | Automatic | 600 | 1 |
| 12/12 | Automatic | 600 | **0** |
| 12/12 | Manual `/bocexpert start` | 600 | 1 |

The completed-quota case recorded `causal_rejected` with zero captured expert sinks, despite receiving the same Bloodrage cast and server outcome.

[Cat2ZeroConfigBridge.lua:154–174](addon/Cat2ZeroConfigBridge.lua#L154) returns early when Fury collection is complete. The normal execution path invokes that check at [lines 682–683](addon/Cat2ZeroConfigBridge.lua#L682).

**Required closure:** Decouple Track A tracing from Fury quota completion.

Manual `/bocexpert start` is a verified workaround for this finding.

[Integration reproduction](/tmp/boc-tierL-d7a34ad.pmb7bIPQ/out/bridge_matrix.py) · [Results](/tmp/boc-tierL-d7a34ad.pmb7bIPQ/out/bridge_matrix.log)

### Fury isolation qualification

No Track A decision or confirmation entered the Fury pair exporter or advanced its quota.

However, the broader guarantee that a Track A session never touches `BrainOfCatShadowPairs.jsonl` cannot be certified. The unchanged [legacy login handler](addon/ShadowPairExport.lua#L247) initializes independently of track.

- With host-provided `math.huge`, it appended one generic `session_start` on Track A login.
- Stock Lua 5.0.3 instead recorded an encoder error in `shadowSmokeV2.lastExportError`.

Neither case exported Track A sample data into Fury. This is a pre-existing initialization side effect.

## 5. B2 replay — PASS

I verified the archived JSON, executed the first two seeds through the unchanged replay functions, and independently reproduced all remaining 14 seeds.

| Verification | Result |
|---|---:|
| Two-seed scenario pairs | 6/6 |
| Two-seed lane results | 36/36 exact |
| Two-seed matched actions | 819/819 |
| Full Gate 1 | 48/48 |
| Full scored runs | 288 |
| Technical invalids | 0 |
| Archived reference checks | 144/144 exact |
| **Exact paired DPS** | **96/96** |
| **Exact action traces** | **96/96** |
| **Matched actions** | **6,630/6,630** |

Every regenerated pair and the recomputed summary matched the archive.

The archive retains the previous Runtime hash as checkout-only metadata. The executed generated policy identity matches `f7aa05b5…` exactly.

[Full replay results](/tmp/boc-tierL-d7a34ad.pmb7bIPQ/out/replay.log) · [Independent replay driver](/tmp/boc-tierL-d7a34ad.pmb7bIPQ/out/verify_replay.py)

## 6. Final disposition

The five historical findings are closed, and controller parity is confirmed. Durable Shadow evidence still requires correction before unconditional Tier-L approval.

Actual WoW client timing, latency and event ordering remain outside this offline verification.

No repository files, protected branches, TOC, addon files or staging artifacts were modified.

```yaml
VERDICT: FAIL
REMAINING_P0_ISSUES: []
REMAINING_P1_ISSUES:
  - "A 64-row flush can persist a proposal revoked later in the same press."
  - "Track A confirmation capture under /boc run depends on Fury quota completion."
```