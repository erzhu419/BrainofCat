01_handoff(2).md文档phase3_splitD_report.md文档05_plan_fidelity_and_integrity_audit(1).md文档02_codex_pass_confirm_8967e9b.md文档

# Milestone 3 / Code-Stage Final Review — BrainOfCat / O2O-DPS (Phase 3 Closure)

Public GitHub repository synced cleanly with **ZERO omitted files** (all 40/40 `o2o-dps` files since `ab22a29`, all 18 root `addon/*.lua`, `BrainOfCat.toc`, all 4 reduced Split D JSON summaries under `docs/results_phase3_splitD_64seed/`, `workflow/ROADMAP.md`, and complete `batch_003` audit dossier):
- **GitHub URL**: https://github.com/erzhu419/BrainofCat
- **Verified Pushed Commit (`main`)**: `74188411cd54de0ad7c17f54e99240c940e70a66` (nested `o2o-dps` branch `brainofcat/v2-phase3` @ `8967e9b09f70500fc60ac943a4bebc6a5c49ff64`)
- **Generated Track A Lua Policy**: `addon/GeneratedTrackAPolicyV1.lua` (`35,757` bytes, SHA-256 `e6ae12df6a48222d5b4cf27f0b7da71741bd162e1d4ff9d608d0c139fffaed72`, 6/6 deterministic byte-identical)
- **Hardened Runtime**: `addon/Runtime.lua` (`160,049` bytes, SHA-256 `a17fe28da843af3758f891dc9dd14e0a2aa735a2749e996b5ec11d3d5cfe339d`, `liveMode = false` Shadow default)

Please review the 4 attached Phase 3 closure documents (`01_handoff.md`, `phase3_splitD_report.md`, `05_plan_fidelity_and_integrity_audit.md`, `02_codex_pass_confirm_8967e9b.md`) against the pushed repository commit `74188411cd54de0ad7c17f54e99240c940e70a66` and give us:
1. A clear Milestone 3 / `code_stage_complete` disposition (`PASS`, `CONDITIONAL_PASS`, or `FAIL`) plus any concrete P0 blockers (if any exist).
2. Any remaining real-client Turtle WoW 1.18.1 / SuperWoW / Cat2 runtime blind spots that mocked WoW API tests could not exercise.
3. A concise, practical 5–8 item **In-Game Shadow -> Live Rollout Checklist** for the user's first live Turtle WoW Shadow raid/dummy test before ever enabling `liveMode = true`.

# Milestone 3 — Final Code-Stage Review

**Recommendation: CONDITIONAL_PASS. Proceed immediately to in-game Shadow testing. Keep liveMode = false.**

The offline optimization results are strong, and the addon has reached a credible Shadow-ready state. I found no P0 preventing passive Shadow collection. However, I identified one remaining policy-equivalence issue and three reproducible execution defects that should be resolved before Live deployment.

**Review deliverables**

- BrainOfCat_M3_Shadow_Review.md — Detailed review, engineering priorities and in-game diagnostic commands.
- brainofcat_m3_probes.py — Nine executable diagnostic cases using the repository’s mocked Cat2 environment.

## 1. Milestone 3 gate assessment

I checked the four attachments against [commit 7418841](https://github.com/erzhu419/BrainofCat/commit/74188411cd54de0ad7c17f54e99240c940e70a66), including the published Phase 3 source, addon files, TOC and Split D summaries.

| Gate | Disposition |
| --- | --- |
| Public artifact integrity and supplied SHA-256 hashes | **PASS** |
| Split A/B/B2/C/D seed separation | **PASS** |
| Gate 1 and technical validity, as reported across 160 shards | **PASS** |
| Causal universal policy promotion | **PASS** |
| Declared-route policy promotion | **PASS** |
| Jitter robustness across all promotion endpoints | **CONDITIONAL** |
| Deterministic Lua generation | **PASS — independently reproduced 6/6** |
| Passive Shadow readiness | **PASS** |
| Exact deployed-policy equivalence | **CONDITIONAL** |
| Live execution readiness | **HOLD** |

I independently passed 13 focused tests and reproduced the diagnostic cases using Lua 5.3 compatibility mode. The supplied Lua 5.0.3 Tier-L certification remains valuable separate evidence. I did not rerun the full HPC experiments or a real Turtle client.

### The principal research result holds

The [Split D summaries](https://github.com/erzhu419/BrainofCat/tree/74188411cd54de0ad7c17f54e99240c940e70a66/docs/results_phase3_splitD_64seed) support the central breakthrough.

| v30_B candidate | Δ vs Cat | Δ vs Conf-1 | 95% CI vs Conf-1 |
| --- | --- | --- | --- |
| Causal universal | +60.93 | +16.46 | [+0.36, +32.85] |
| Declared route | +67.00 | +22.52 | [+5.40, +39.00] |
| Client observation jitter | +66.75 | +22.27 | [+3.75, +40.83] |

**Removing O4 was the correct architectural decision.** Retain the causal candidate as the default, preserve declared-route optimization as an explicitly enabled extension, and keep O4 and 1T precast disabled.

Two statistical corrections are necessary.

- **Jitter noninferiority remains unresolved.** The observed 1% route and Boss DPS margins are −13.96 and −14.41. Jitter’s published lower confidence bounds are −14.53 and −18.65. Its aggregate gain survives, but the published intervals do not establish both secondary gates. Report the prespecified paired noninferiority calculation and a separate Boss damage interval.
- **R1-UNSEEN remains encouraging but inconclusive.** Causal gains +24.74 against Cat, with CI [−2.38, +53.69], and loses 7.58 against Conf-1, with CI [−29.44, +14.46].

Neither finding warrants restarting Phase 3 optimization.

## 2. The most important remaining blind spot

### The shipped Lua has not yet demonstrated the complete Split D policy

The [B2 selection document](https://github.com/erzhu419/BrainofCat/blob/74188411cd54de0ad7c17f54e99240c940e70a66/workflow/03_diagnosis/batch_003_phase3-synthesis-lua-and-shadow/stage31b_dev32/stage31b_summary.md#L37) specifies UNIVERSAL_TRACK_A_V2 and SAVE_LONG_FOR_BOSS.

The [frozen JSON](https://github.com/erzhu419/BrainofCat/blob/74188411cd54de0ad7c17f54e99240c940e70a66/o2o-dps/policies/track_a_phase3_v1.json) and [generated Lua](https://github.com/erzhu419/BrainofCat/blob/74188411cd54de0ad7c17f54e99240c940e70a66/addon/GeneratedTrackAPolicyV1.lua#L650) implement a narrower macro structure.

A synthetic non-Boss 1T opener at 35 rage demonstrated a concrete difference. The documented universal controller selected Berserker stance, while the compiled policy selected a rage potion.

There is also a timing difference. The native simulator can execute multiple off-GCD substeps at one timestamp. Cat2 executes one candidate submission per card invocation.

**The shortest closure experiment** is therefore a paired replay of Conf-1, the selected native candidate and the exact shipped Lua under measured keypress intervals and delayed acknowledgments. Start with S4, S5 and R1-B on B2. Record the first divergent state and action.

Shadow alone cannot establish closed-loop DPS because it observes states generated by the existing expert.

## 3. Reproduced runtime defects

These findings come from executing the pinned addon with mocked APIs. Their real-client incidence remains unknown.

| Priority | Reproduced finding | Required correction |
| --- | --- | --- |
| **P0 Live** | Queue cancellation returned success with KEEP after restoring GUID B instead of original GUID A. | Require identical restored GUID and queue confirmation. Stop traversal after target mutation. |
| **P0 Live** | Rage changed from 25 to 0 after snapshot capture. Sweeping still reached the cast API. | Revalidate action-specific rage, stance, GCD, HP and queue immediately before submission. |
| **P0 Live** | Delaying a successful Juju event by 50 ms blocked five subsequent presses until 1,500 ms. The synchronous control resumed at 200 ms. | Implement asynchronous receipt correlation, independent item evidence and exactly-once stock accounting. |
| **P1** | At 22 rage with N_trash equipment, supplying whirlwindCost=20 changed Battle stance into WW-first. | Reconstruct equipment discounts and set bonuses on every equipment epoch. |
| **P1** | Returning to the same Boss after 45 seconds restarted the opener. | Separate encounter, wave and target clocks. |
| **P1** | A previous rejection disappeared when another pending proposal was submitted on the same press. | Log resolved and newly submitted proposal IDs independently. |

The receipt issue deserves particular attention. Nampower documents SPELL_CAST_EVENT as occurring before transmission to the server. Treat it as provisional evidence of client initiation. [octowow.st](https://octowow.st/git/brues/nampower/src/commit/f4a4ce5bb4f00b176743377e354a79f5af4ad74b/EVENTS.md?utm_source=chatgpt.com)

### Historical S4 deserves a revised diagnosis

The historical S4 fixture contains Battle stance 2457, with Sweeping last used 33.317 seconds earlier. Under the configured cooldowns, Sweeping should be ready while Death Wish still has approximately 30.67 seconds remaining.

The current explanation attributing the regression to Berserker entry without fresh Sweeping needs verification.

I would prioritize **historical S6** instead. Its causal delta against Conf-1 is **−42.66 [−81.93, −5.49]**, a stronger regression signal than S4’s wide interval.

## 4. In-Game Shadow → Live Rollout Checklist

| # | Test | Pass criterion |
| --- | --- | --- |
| 1 | **Profile isolation** | Clone the Cat2 profile, place PolicyBrain first, retain the original expert downstream, verify liveMode=false after reload. Zero Brain-originated casts or sequence stops. |
| 2 | **Telemetry** | Run /bocexpert start, /bocexpert status, /boclog status. Confirm ShadowTelemetry=true, Track A identity and matching decision IDs. |
| 3 | **Rage and equipment** | Verify actual Sweeping cost at 19/20/25/29/30 rage. Confirm N_trash → N_boss → J_route equipment discounts. v30Active=true alone does not activate the 20-rage threshold. |
| 4 | **172-slot queue cache** | Exercise low ranks, duplicate bindings, slot changes, stance changes and page switches. Ambiguous queues must become UNKNOWN. |
| 5 | **Enemy counting and Boss identity** | Test 1T → 2T → 1T, disappearing nameplates, immune secondary targets, large hitboxes and the 120-second cache boundary. Zero false singleton Slams or repeated Boss openers. |
| 6 | **Slam and raid timing** | Capture successful, delayed, interrupted and failed Slams. Confirm correct event attribution under raid load, with no stale-target confirmations or unexplained frame stalls. |
| 7 | **Persistence and rollback** | Export the 512-entry continuous stream before reload. Verify sequence continuity, drop counts, retained observations and session identity. Close the Live P0s before a supervised dummy canary. |

The accompanying review contains copy-ready /run commands for checking these conditions and preserving the session-local stream.

## 5. Final engineering priorities

**P0 — Before enabling Live**

- Fix GUID restoration and post-mutation traversal.
- Enforce final action-specific legality checks.
- Repair asynchronous receipt handling and stock accounting.

**P1 — Before claiming deployed-policy DPS**

- Establish exact Lua-to-Split-D equivalence with realistic execution timing.
- Restore equipment-dependent costs and separate encounter clocks.
- Verify O2 HP projection and O5 TTK input availability.
- Correct the jitter noninferiority and historical-entry reporting.

**My recommendation is to freeze further policy optimization now.** The highest-value next work is measuring how much of the demonstrated simulator advantage survives the actual client observation and execution pipeline.

Passive Shadow testing can begin immediately.

**VERDICT: CONDITIONAL_PASS**

BrainOfCat_M3_Shadow_Review.md文档打开文件brainofcat_m3_probes.py代码打开文件
