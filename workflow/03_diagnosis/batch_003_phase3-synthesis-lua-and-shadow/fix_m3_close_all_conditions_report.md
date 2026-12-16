## Milestone 3 closure completed

All **3 Live P0s and 3 Runtime P1s** are fixed and verified offline. The universal macro and opt-in declared-route mode are compiled into the shipped Lua.

**Nested commit** — `c475c6cdae8d1ff0e0cc58afe04093d95a1f135f`  
**Branch** — `brainofcat/v2-phase3`

The tracked working tree is clean. Both protected branches remain unchanged, and `.track-a-stage-f943mcuo/` remains untouched. Shadow is still the default, with O4 and single-target precasting disabled.

## 1. Verification results

| Check | Result |
|---|---:|
| Supplied diagnostic probes | **9/9 PASS** |
| Lua 5.0.3 `luac -p` | **20/20 PASS** |
| Forbidden constructs | **0** |
| TOC initialization | **18/18 PASS** |
| Deterministic Track A regeneration | **6/6 byte-identical** |
| Inactive Fury regeneration | **Byte-identical** |
| Ten focused pytest suites | **305 passed + 117 subtests** |
| Phase 2 pytest suite | **117 passed** |
| **Combined pytest** | **422 passed + 117 subtests** |
| Failures / errors / skips | **0 / 0 / 0** |

### Final SHA-256 hashes

| File | SHA-256 |
|---|---|
| `addon/GeneratedTrackAPolicyV1.lua` | `0b65393a5ef68139ab405811277cdc4bab0c6f6953db7b44c3fb80b86703ffea` |
| `addon/Runtime.lua` | `70cb06474f634c539afa3938badb37c8ff664a9abf534e558375809b1f391763` |

## 2. Exact diagnostic probe results

| Probe | Observed output values |
|---|---|
| Shadow control | `Lua 5.0.3` · `warrior.sweeping_strikes` · `false` · `false` · `0` |
| Restored target differs | `false` · `KEEP` · `B` |
| Rage drops between trace and card | `25` · `0` · `nil` · `0` |
| Juju synchronous | `item.juju_flurry accepted` → `200 ACTION warrior.slam true` |
| Juju successful event 50 ms later | `item.juju_flurry pending` → `200 ACTION warrior.slam true` |
| Rejected P1 and new P2 | P1 `pending false nil nil` → P2 `pending deny_test` · P1 `rejected` |
| SS calibration | `30 true warrior.death_wish false` → `20 true warrior.sweeping_strikes O3` |
| Boss → add → Boss | `45000 DELEGATE warrior.death_wish` → `47000 DELEGATE warrior.death_wish` |
| N_trash WW threshold | `20 7 2 O3_WW_FIRST warrior.whirlwind` on both observations |

The exact proposal IDs in the telemetry probe were:

```text
track_a_cat_shadow_v1/boc-decision-13/1
track_a_cat_shadow_v1/boc-decision-14/2
```

Additional regressions confirm failed target restoration consumes the press, asynchronous stock accounting is idempotent, and the returning Boss retains a 47,000 ms encounter age with a 1,000 ms target age.

## 3. Paired live-Lua B2 replay

Executed the exact shipped Lua using Lua 5.0.3 and the verified native v30 bridge across **16 seeds, 48 paired scenarios and 288 scored runs**.

All 48 pairs passed Gate 1. Zero technical invalids. All 144 archived reference scores reproduced exactly.

### Mean DPS

| Scenario | Native Cat | Conf-1 | Python P3 native | Lua native | Python P3 one/press | Lua one/press |
|---|---:|---:|---:|---:|---:|---:|
| S4 | 3000.102943 | 3167.074391 | 3341.800684 | 3341.800684 | 3498.129551 | 3498.129551 |
| S5 | 1160.387708 | 1206.315780 | 1196.202374 | 1196.202374 | 1161.121483 | 1161.121483 |
| R1-B | 1263.171736 | 1278.924823 | 1319.166037 | 1319.166037 | 1272.268687 | 1272.268687 |

### Shipped Lua paired DPS differences

| Scenario | Pacing | Δ Cat | Δ Conf-1 | Δ native P3 |
|---|---|---:|---:|---:|
| S4 | Native | +341.697741 | +174.726294 | +0.000000 |
| S4 | One/press | +498.026608 | +331.055160 | +156.328866 |
| S5 | Native | +35.814666 | −10.113406 | +0.000000 |
| S5 | One/press | +0.733776 | −45.194297 | −35.080891 |
| R1-B | Native | +55.994301 | +40.241214 | +0.000000 |
| R1-B | One/press | +9.096951 | −6.656136 | −46.897350 |

### Equivalence finding

**96/96 paired DPS values matched exactly.** Complete action traces matched 94/96 comparisons, including all 48 comparisons on the first eight seeds.

Two R1-B traces differed because your requested late-trash preservation rule includes Sweeping Strikes, which the frozen native `ROUTE_BURST` excludes.

| Seed | Pacing | First divergence | Native → Lua |
|---|---|---:|---|
| 3046120042 | One/press | 17,750 ms | Sweeping Strikes → wait |
| 3046120045 | Native | 46,750 ms | Battle Stance → wait |

Two additional native diagnostic runs applying only that requested hold reproduced both Lua action traces exactly. The declared-route reservation also includes Juju as requested.

## 4. Delivered artifacts

- [Complete closure report and exact probe stdout](workflow/03_diagnosis/batch_003_phase3-synthesis-lua-and-shadow/fix_m3_close_all_conditions_report.md)
- [Stage 3.4 paired replay report](workflow/03_diagnosis/batch_003_phase3-synthesis-lua-and-shadow/stage34_lua_b2_replay_report.md)
- [Machine-readable replay results](workflow/03_diagnosis/batch_003_phase3-synthesis-lua-and-shadow/stage34_lua_b2_replay.json)
- [Reproducible replay script](o2o-dps/scripts/verify_phase3_lua_b2_replay.py)
- [Regression suite](o2o-dps/tests/test_track_a_phase3_lua_v1.py)

The root addon and workflow files are saved outside the nested commit.

**Disposition — offline engineering closure passed.** The replay establishes matched DPS on the tested B2 sample and explains both action-trace exceptions. Actual game-client latency, event ordering and target detection still require supervised in-game verification. Live remains off.