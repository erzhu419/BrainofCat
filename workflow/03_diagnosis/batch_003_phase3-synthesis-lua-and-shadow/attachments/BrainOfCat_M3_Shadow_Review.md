# BrainOfCat M3 | Shadow field guide and release decision

**CONDITIONAL_PASS for Milestone 3. Start passive Shadow now. Keep Live off.** There is no P0 blocking observation with the expert in control. The open code-stage condition is to identify which simulated policy the shipped card actually reproduces. A good Shadow log alone cannot resolve that question.

Review target [7418841](https://github.com/erzhu419/BrainofCat/commit/74188411cd54de0ad7c17f54e99240c940e70a66) · nested 8967e9b · Track A 21/30/0 · 16 December 2026.

## First session | Seven checks

1. **Preserve the baseline.** Clone the intended Cat2 profile, put one PolicyBrain card first and leave the original expert immediately downstream. Confirm the saved step has `liveMode=false` after relog. Keep the untouched profile available. Use the real profile key. The generic Fury fallback is a different baseline.
2. **Confirm recording and ownership.** Run `/bocexpert start`, `/bocexpert status` and `/boclog status`. Require active trace, `ShadowTelemetry=true`, real self events and matching decision IDs. Confirm `track_a`, policy hash prefix `04214f10`, zero Brain-owned actions or traversal stops, and unchanged expert execution. An expert action can populate `submittedAction` in Shadow. Inspect ownership before counting it. Unknown hands or contradictory talents must delegate and leave the DW quota unchanged.
3. **Verify prices in state.** With Sweeping Strikes ready in Battle stance, two confirmed targets and no competing action, sample 19/20/25/29/30 rage. Check eligibility against the observed client cost. For calibrated 20, 19 fails and 20 qualifies. Check the saved state again after reload. Swap N_trash → N_boss → J_route and log the actual set bonuses, WW and HS costs.
4. **Exercise the 172-slot cache.** On a dummy test lower ranks, duplicates, moving a slot, changing page and changing stance. Check queue state against the visible action. Ambiguity must yield UNKNOWN. Compare the mismatch counter before and after a stable test interval with periodic verification enabled. Investigate unexplained increments.
5. **Challenge targeting.** Run 1T → 2T → 1T, include a living secondary beyond 120 seconds, then its death. Test a large hitbox, an immune secondary and disappearing nameplates. Conflicting range evidence must preclude a singleton Slam. Confirm high-HP trash stays distinct from a confirmed Boss. Switch Boss → add → Boss after 45 seconds and flag any repeated opener.
6. **Collect timing evidence.** Observe normal, delayed, failed and interrupted Slam attempts under the expert. Capture press, GUID, queue, swing and self-event times. Check that failures unblock, old events cannot confirm another target and each eligible press has one decision. Repeat under raid load. Check frame hitches separately from card runtime.
7. **Save, reload and replay.** Use short capture windows. Require continuous sequence numbers, no new drops in the test window, retrievable state and unique session/decision identities after reload. Run the offline regressions below. A failure keeps the affected capability off. Only after the Live blockers close should the next test be a supervised dummy with immediate profile rollback.

### Short-window commands

Use each command separately. For a short dummy-only diagnostic, capture the starting count and restore the previous verification setting afterward.

```lua
/run local b=BrainOfCat.PolicyBrain; b.m3PrevVerify=b.actionBarCacheVerifyEvery; b.actionBarCacheVerifyEvery=10; DEFAULT_CHAT_FRAME:AddMessage(tostring(b.actionBarCacheMismatchCount))
/run local b=BrainOfCat.PolicyBrain; DEFAULT_CHAT_FRAME:AddMessage(tostring(b.actionBarCacheMismatchCount)); b.actionBarCacheVerifyEvery=b.m3PrevVerify or 0
```

Read the last retained decision after a press. The effective price is resolved from context or temporary data, then the brain override, character DB and compiled default. A higher-priority zero becomes 30 and can still read as known. Only if the client cost has been confirmed as 20, the character setting is `BrainOfCatCharacterDB.sweepingStrikesCost=20`. Record the previous value before changing it.

```lua
/run local r=BrainOfCat.PolicyBrain.GetLogEntries(); local s=r[table.getn(r)] and r[table.getn(r)].state; if s then DEFAULT_CHAT_FRAME:AddMessage(tostring(s.sweepingCost).." known="..tostring(s.sweepingCostKnown)) end
```

The 512-entry stream is session-local. Copy it out of combat before reload. The following creates a single per-character checkpoint and preserves any prior checkpoint under that name. Use a new field name for each additional window. Inspect the saved rows after a normal UI reload. Match full observations to the shorter 200-entry log by decision ID where available. Some repeated evaluations are coalesced in that log.

```lua
/run local s=BrainOfCat.PolicyBrain.ContinuousShadowStream; DEFAULT_CHAT_FRAME:AddMessage("rows="..s.count.." drops="..s.droppedRecordCount)
/run local d=BrainOfCatCharacterDB; if d and not d.m3Shadow01 then d.m3Shadow01=BrainOfCat.PolicyBrain.ExportContinuousShadowStream() end
/run DEFAULT_CHAT_FRAME:AddMessage(tostring(table.getn(BrainOfCatCharacterDB.m3Shadow01 or {})))
```

The Track A eligibility counter does not persist the entire stream. A clean Shadow run measures one-step proposals on expert states. Only the execution path adopts the proposed memory on submission or option wait.

## Engineering decision

### One open promotion condition

The [B2 selection](https://github.com/erzhu419/BrainofCat/blob/74188411cd54de0ad7c17f54e99240c940e70a66/workflow/03_diagnosis/batch_003_phase3-synthesis-lua-and-shadow/stage31b_dev32/stage31b_summary.md#L37) names UNIVERSAL_TRACK_A_V2 and a SAVE_LONG_FOR_BOSS variant. The [frozen JSON](https://github.com/erzhu419/BrainofCat/blob/74188411cd54de0ad7c17f54e99240c940e70a66/o2o-dps/policies/track_a_phase3_v1.json) contains one declared-pack Sweeping rule. The [generated macro](https://github.com/erzhu419/BrainofCat/blob/74188411cd54de0ad7c17f54e99240c940e70a66/addon/GeneratedTrackAPolicyV1.lua#L650) has a confirmed-Boss opener. Compare the [native macro](https://github.com/erzhu419/BrainofCat/blob/74188411cd54de0ad7c17f54e99240c940e70a66/o2o-dps/o2o_dps/track_a_macro_v2.py#L332), including the 3T burst and long-cooldown reservation. In a synthetic non-Boss 1T opener at 35 rage and one second in Battle, with stance and rage potion available, the B2 universal controller chose Berserker stance and the shipped policy chose the potion. This establishes a branch difference. The reduced summaries cannot establish its prevalence in D.

Bind the candidate lane to its JSON, Lua, adapter, feature schema and expert hashes. Use recorded traces if they establish identity. Otherwise compare Conf-1, the selected native arm and the exact deployed card using identical observable inputs, one submission per press and measured event delays. The [native loop](https://github.com/erzhu419/BrainofCat/blob/74188411cd54de0ad7c17f54e99240c940e70a66/o2o-dps/o2o_dps/track_a_native_capabilities_v1.py#L670) can consume several substeps at one timestamp. Log the first divergent input, action and memory transition per wave. Start on B2 using S4, S5 and R1-B. Reuse D only to audit the unchanged freeze. Confirm a materially revised policy on fresh seeds. Keep O4 and 1T precast disabled.

### P0 before Live

| Finding reproduced under mocked APIs | Acceptance test |
|---|---|
| [Queue cancellation](https://github.com/erzhu419/BrainofCat/blob/74188411cd54de0ad7c17f54e99240c940e70a66/addon/O2OWarriorActionCards.lua#L8) returned true and KEEP while the restored GUID was B instead of A. | Require KEEP and the original live GUID. Once ClearTarget has run, consume the press even on failure, invalidate stale state and resynchronize. No downstream expert cast on a changed target. |
| [Input validation](https://github.com/erzhu419/BrainofCat/blob/74188411cd54de0ad7c17f54e99240c940e70a66/addon/Runtime.lua#L1800) allowed a captured 25 rage to become 0 before the card. A Sweeping cast reached the mock API. | Immediately before the sink, recheck action-specific price, GCD rules, stance, target legality, HP threshold and queue. On invalidation issue zero calls. Delegate only if no side effect has occurred. |
| [Receipt handling](https://github.com/erzhu419/BrainofCat/blob/74188411cd54de0ad7c17f54e99240c940e70a66/addon/TrackAPolicyBrainV1.lua#L319) accepted synchronous Juju. Moving the same event 50 ms later left five presses pending through 1,250 ms despite a new item cooldown. The next action occurred at 1,500 ms versus 200 ms. A prior rejection could also disappear under a new pending row. | Treat client initiation as provisional. Correlate a unique proposal with matched self events or item-specific inventory/cooldown evidence. Separate resolved and submitted IDs. Test late, reordered, missing and duplicate events, with at most one stock debit. Veto items and trinkets until verified. |

The [Nampower event documentation](https://octowow.st/git/brues/nampower/src/commit/f4a4ce5bb4f00b176743377e354a79f5af4ad74b/EVENTS.md) places SPELL_CAST_EVENT before transmission to the server. Confirm extension versions and the actual event sequence on the client. The 50 ms injection tests event ordering. Its in-game frequency remains unknown.

### P1 before interpreting coverage or DPS

- [Runtime](https://github.com/erzhu419/BrainofCat/blob/74188411cd54de0ad7c17f54e99240c940e70a66/addon/Runtime.lua#L1526) selected 30 with v30Active alone. At 25 rage, explicit 20 changed Death Wish to Sweeping. On N_trash at 22 rage, WW/HS costs and Dreadnaught count were absent. Injecting only WW=20 changed Battle stance to O3_WW_FIRST Whirlwind. Recompute [gear discounts](https://github.com/erzhu419/BrainofCat/blob/74188411cd54de0ad7c17f54e99240c940e70a66/o2o-dps/o2o_dps/track_a_native_capabilities_v1.py#L395) on equipment and talent changes. Record numeric costs and their sources.
- [Target age](https://github.com/erzhu419/BrainofCat/blob/74188411cd54de0ad7c17f54e99240c940e70a66/addon/Runtime.lua#L1514) truncated combat age from 45 seconds to one after reacquiring the Boss. Death Wish became a new Berserker opener. Separate fight, wave and target ages. Key opener use to the wave.
- [Projection and wave TTK](https://github.com/erzhu419/BrainofCat/blob/74188411cd54de0ad7c17f54e99240c940e70a66/addon/Runtime.lua#L1717) require external inputs. Measure their coverage. Add a same-GUID causal HP-loss estimator or evaluate O2 without projection. Enable O5 only with explicit next-wave permission and measured TTK. Never infer a confident singleton while a living secondary has contradictory range evidence.

## Split D evidence

All four attachments match their pinned counterparts. Both published Lua hashes and all four summary hashes match. Listed D seeds are disjoint from A, B, B2 and C. The 160 environment-seed shards use 64 distinct D seeds. The summaries report Gate 1 PASS and zero technical invalids throughout. This checks published aggregates. Raw runs and their bootstrap draws were not independently regenerated.

| v30_B against Conf-1 | equal_6 DPS difference, 95% CI | Route lower bound | Boss DPS lower bound |
|---|---:|---:|---:|
| Causal | +16.46 [0.36, 32.85] | −12.98 | +0.92 |
| Declared | +22.52 [5.40, 39.00] | −1.62 | +0.92 |
| Jitter | +22.27 [3.75, 40.83] | −14.53 | −18.65 |

One percent of the observed Conf-1 means gives floors of −13.96 and −14.41 DPS. Under that reading, the [report](https://github.com/erzhu419/BrainofCat/blob/74188411cd54de0ad7c17f54e99240c940e70a66/docs/results_phase3_splitD_64seed/phase3_splitD_report.md#L13) supports causal and declared. Jitter retains an equal_6 advantage, while the two secondary intervals leave noninferiority unresolved. If a different test was prespecified, publish it. For a relative margin, bootstrap the paired per-seed difference candidate − 0.99 × Conf-1 under the frozen convention. Supply a separate Boss damage interval if that is the intended endpoint. Only damage means appear in the summaries.

- Causal vs Cat on equal_6 gained 60.93 DPS on v30_B, 93.19 on v29 and 73.14 on v30_full. The causal unseen-route gain of 24.74 vs Cat has CI [−2.38, 53.69]. Against Conf-1 it is −7.58 [−29.44, 14.46]. Keep the recombination as a transfer diagnostic.
- Historical S4 vs Cat is −106.43 [−264.47, 41.56]. The [fixture](https://github.com/erzhu419/BrainofCat/blob/74188411cd54de0ad7c17f54e99240c940e70a66/o2o-dps/configs/track_a/mvp_scenarios_dec2026_v1.json#L264) shows Battle 2457 and SS last used 33.317 s earlier. Under the configured clocks, SS should be ready while Death Wish has 30.67 s left. Inspect actual t=0 and the first three seconds before assigning cause. Investigate historical S6 first, at −42.66 [−81.93, −5.49] vs Conf-1 on 16 seeds.
- Correct the audit’s v30_B R1-A claim to 56/8, 60/4 and 59/5 vs Cat for causal, declared and jitter. R1-UNSEEN contains six published lanes. Canonical scenarios contain nine.

## Reproduce offline

Use a trusted checkout. The companion script loads the checked-in mock setup in a separate process per case. It never connects to a client or writes to the checkout. Its output is diagnostic. Compare with the acceptance tests above.

```bash
python brainofcat_m3_probes.py /path/to/BrainofCat --lua /path/to/lua
```

Local checks used TeX Lua 5.3 with compatibility helpers, 13 selected tests and six byte-identical compiler outputs across three hash seeds and both JSON key orders. Two unused route-replay import types were stubbed for the compiler and test subset. The standalone probes have no such Python stubs. The supplied final Tier-L audit reports a focused 295 tests plus 117 subtests and carries forward earlier parity checks. Its Lua 5.0.3 result is credited separately. No client session was run.
