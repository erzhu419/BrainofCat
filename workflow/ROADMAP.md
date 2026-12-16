# BrainOfCat / O2O-DPS Research & Engineering Roadmap (v2 Converged North Star)

> **Last Updated**: 2026-12-16  
> **Orchestrator**: Gemini Neon (Main Brain) · **Coding / Audits**: Codex `gpt-6.3-astra @ ultra` (Scheme A) · **Milestone Deep Review**: ChatGPT Web `6.3 Astra Pro (max)` (`brainofcat-code-gpt` on `zl701465`)  
> **Public Source Repo**: `https://github.com/erzhu419/BrainofCat` (source-only; raw data/binaries excluded)  
> **Origin Soul (`GPT_roadmap.md`)**: *Expert-Guided Policy Compiler* — heavy offline data + calibrated simulator + multi-expert search/RL → distilled lightweight factorized-action Lua `PolicyBrain` (Cat2 card) + real-game shadow/live calibration loop, strictly outperforming `Cat` (`WarriorEvil`) and `Contra_new` (`XXKBZ`) on real Upper Tower of Karazhan (UTK) encounters under 100% fair equipment/consumes/cooldowns.

---

## 0. Hard Invariants & Anti-Regression Rules

1. **Zero Crippled Baselines (Gate 1)**: Every comparison between `Ours`, `Cat`, and `Contra_new` MUST emit a machine-readable capability receipt confirming identical build, gear, active trinkets (dynamic readiness, NO permanent trinket slot lock), consumes, raid buffs, armor debuffs, target classification (`BOSS` vs `ELITE`), and burst/CD permissions.
2. **Track Priority (85% / 15%)**:
   - **Track A (85% primary)**: `21/30/0` 2H 邪修狂暴战 (Sweeping Strikes + Death Wish + Flurry + Slam + Whirlwind + Cleave + Execute, **NO Bloodthirst**). Proven **81.6% (62/76)** of Oct–Dec 2026 top UTK DPS warriors; Boss damage = **69.86%** of raid damage (Slam alone = **15.12%**).
   - **Track B (15% compatibility)**: `17/34/0` DW Fury regression & architectural generalization sanity check.
3. **Physics Fidelity (Verified Live on `o2obridge` v29)**:
   - `Death Wish` (`12328`), `Recklessness` (`1719`), and `Berserker Rage` (`18499`) are **ON-GCD (1.5s)** — NEVER place them in Off-GCD.
   - `Sweeping Strikes` (`12292`) is **OFF-GCD** (Battle Stance, 30 base rage, 30s CD, 10s, 5 charges) — switching Berserker→Battle caps rage at 25 (5/5 Tactical Mastery), requiring `>= 5` rage gain (Bloodrage / swing / MRP) before casting Sweeping Strikes.
   - `Slam` (`45961`) is an ON-GCD haste-scaled hardcast (`(2.5 - 0.1r)/h`) that preserves (pauses, does NOT reset) the swing timer and blocks actions while casting unless `stop_cast` cancels it.
   - Typed trinket bindings & exact native v29 shared-lock durations: `Slayer's Crest` (`item=23041`, 20s shared), `Earthstrike` (`item=21180`, 20s shared), `Jom Gabbar` (`item=23570 -> spell=29602`, 20s shared), `Kiss of the Spider` (`item=22954`, **15s shared**), `Diamond Flask` (`item=20130 -> spell=24427`, **60s shared**), `Badge of the Swarmguard` (`item=21670`, **0s independent**).
   - **Armor Overwrite & Manual-Sunder Guard**: Never pair native raid debuffs (`FF`/`CoR`/`Sunder`) with a `t=0` base-armor `effective_armor_events` overwrite (which erases FF+CoR `-1145` armor!), AND mask manual Sunder consistently across all lanes whenever absolute empirical `effective_armor_events` own target armor (preventing double-count & expiry drift).
   - **Drop DW HS Queue-Cancel "+19% OH hit" assumption** (patched out in Turtle WoW 1.17.2+); keep `cancel_queue` strictly for low-rage protection unless a live controlled dummy experiment proves otherwise.
4. **Slimmed High-SNR Gates (Anti-Over-Defense)**:
   - **Keep**: `Gate 0` (sim mechanics & D15 native regression, 0 technical invalids) + `Gate 1` (fair baseline capability parity receipt).
   - **Drop**: `Gate 3` 98%-probe-grid filter & 70%-diversity hard block; `Gate 4` 10-seed hard block & zero single-wave regression ban.
   - **Use for Search/Promotion**: `Gate 2` (paired mean DPS/damage + 95% bootstrap CI + paired win-rate + divergence/action-diff diagnostics) during pilot/search; `Gate 5` (multi-route × environment × `>= 64 seeds/route` holdout, zero-leakage fresh seeds) for promotion; `Gate 6` (Lua runtime timing + Shadow-vs-Sim consistency) for deployment.

---

## 1. Archived Negative-Result Memory (Do NOT Repeat)

| Failed / Discarded Direction | Evidence / Root Cause | Disposition |
|---|---|---|
| D4 (`+21.97%`), D5 (`+38.85%`), early D12 (`+5.10%`) vs Cat | `CatFurySimulatorInputsV5` defaulted `upper/lower_trinket_supported=False`; giving Cat Slayer's Crest `23041` flipped D12 to **-3.13%** (`95% CI [-212.29, -14.91]`). | **ARCHIVED** — enforce Gate 1 capability receipts. |
| V8 (`+13.62%`) vs Cat | Single Battle Shout → Death Wish + Cleave swap under unequal CD permissions. | **ARCHIVED** — require equal CD budget. |
| D6–D15 `FeedbackFragmentV1` open-loop 2-opt on 6.1s 1T `wave70` | Too short, single-target, open-loop snippets, 1,589/33,536 technical invalids in D15 G1, D13 Winner's Curse (`+3.35% -> -2.41%`), D14 451/512 ties. | **ABANDONED** as primary optimization target & representation. |
| DW HS Queue-Cancel "+19% OH hit" hypothesis | Patched out in Turtle WoW 1.17.2+. | **DROPPED** unless live dummy proof exists. |
| Full Inverse Filtering hidden-state reconstruction in Phase 1–2 | Excessive engineering risk before proving macro+micro gain. | **DEFERRED** to Phase 3+ only if calibration error demands it. |
| Hard 98% probe-grid filter / zero single-wave regression gate | Blocked legitimate macro-horizon trade-offs (e.g. saving CDs on wave $k$ to smash Boss $k+1$). | **DROPPED**. |

---

## 2. Converged Target Architecture (`PCL-PQM v2` + Two-Layer Macro/Micro)

- **State Representation**: Unified visible-state vector $s_t$ + finite lightweight **Policy Memory** $m_t$ (recent casts/switches, combat elapsed, phase estimate, rolling raid DPS / $\hat{T}_{\text{rem}}$ with uncertainty, target TTK, rage/swing/CD/buff timers, `known/age` flags — **zero future leakage**).
- **5-Channel Factorized Action (`PCL-PQM v2`)**:
  1. `Off-GCD` (Sweeping Strikes `12292` in Battle Stance, trinkets, potions, Sapper, Bloodrage — NEVER Death Wish, Recklessness, or Berserker Rage)
  2. `Swing Queue` (Heroic Strike / Cleave / low-rage Cancel Queue)
  3. `Stance` (Battle / Berserker with Tactical Mastery 25-rage cap guard & 1.0s shared stance CD)
  4. `GCD` (Death Wish, Recklessness, Whirlwind, Slam, Execute, Sunder/Hamstring/Overpower, Battle Shout, Berserker Rage; plus `stop_cast` interrupt)
  5. `Targeting & Engagement` (**NEW 5th channel**: primary target selection / early retarget / execute-snipe / AoE cleave anchor)
  - **Empty-Residual Exact Delegation**: When the learned residual rule layer emits `DELEGATE`, the policy executes the chosen base expert (`Cat` or `Contra_new`) bit-for-bit identically (`π_0 == B_best`).
- **Two-Layer Control**:
  - **Layer 1 (Macro Cooldown & Consume Planner — Phase 1)**: Reuse & fix `raid_cooldown_schedule_v1.py` DP/Beam to nominate Top-$K$ macro schedules (`boss_independent_groups=()` for shared potion CD), evaluate & refine via `continuous_route_replay_v1.py` (lifting rigid fixed-sequence checks to allow legal rescheduling), and compile an online opportunity-cost gate $\widehat{\Delta D}_{\text{now}} > \widehat{C}_c(s)$.
  - **Layer 2 (Micro Counterfactual Advantage + Options + Sparse Rules — Phase 2)**: Revive & extend `cat_external_press_action_teacher_v1.py`, `cat_action_branch_search_v1.py`, and `factored_sparse_guard_learner_v2.py` with 5–6 short closed-loop Options (`SweepingBurst`, `SlamWeave`, `MultiTargetExecute`, `EndWavePool`, `EarlyRetarget`, `BurstPrep`) + local coordinate/CMA-ES threshold refinement.

---

## 3. MVP Scenario Suite & 8-Lane Macro × Micro Matrix

Built directly from the freshly ingested **10 Oct–Dec 2026 top UTK raids** (Manifest `562738d3767a6fff98aa677fd8f05fb13d7a18e4b69ba6035668e3efb6f63716.json`, incl. `5e4996ee-a540-4cf9-926f-cda72c71d071` world #1 speedrun 32m09s):

| Scenario ID | Description | Why High-Weight |
|---|---|---|
| **`S4`** | Long 3–5T Trash pull (15–30s, realistic staggered arrivals) | Tests Sweeping Strikes, WW/Cleave, multi-target Execute, early retargeting, end-wave rage pooling. |
| **`S5`** | Steady 60–90s Boss (full raid buffs, realistic armor debuff ramp) | Captures ~70% raid damage weight; tests Slam weaving, Flurry/WF uptime, Death Wish/Recklessness/trinket stacking, Execute phase. |
| **`S6`** | Phase-window / burst-window Boss (e.g. vulnerability / cleave / movement transition) | Tests CD hold vs immediate burn, stance dance, target priority. |
| **`R1-A` / `R1-B`** | 2 real continuous 4–6 wave routes (Trash → Trash → Boss) with cross-wave CD & rage carry-over | Tests Layer 1 Macro DP/Beam planner + cross-wave rage pooling + shared trinket/potion CDs. |

**Frozen 8-Row Phase 1 Macro × Micro Swap Manifest** (resolving Cartesian 3×3 ambiguity explicitly):
1. `L1_native_cat`: Native `Cat (WarriorEvil)` (Gate 1 fair burst/trinkets/consumes)
2. `L2_native_contra`: Native `Contra_new (XXKBZ_A/B)` (Gate 1 fair burst/trinkets/consumes)
3. `L3_me_cat`: Expert-Phase Macro `M_E` (acceptance-driven single-use queue) + `Cat (WarriorEvil)` micro
4. `L4_me_contra`: Expert-Phase Macro `M_E` + `Contra_new (XXKBZ)` micro
5. `L5_mo_cat`: Planned Layer-1 DP/Beam Macro `M_O` (`online_reschedule`) + `Cat (WarriorEvil)` micro
6. `L6_mo_contra`: Planned Layer-1 DP/Beam Macro `M_O` (`online_reschedule`) + `Contra_new (XXKBZ)` micro
7. `L7_probe_cat`: Targeted micro mechanism-probe ablations (`H1–H6`) over `Cat` + `M_O` (graduates to `Ours_Native` in Phase 2)
8. `L8_probe_contra`: Symmetric micro mechanism-probe ablations over `Contra` + `M_O` (graduates to `M_O + Ours` in Phase 2)

---

## 4. Phased Execution Plan & Milestones

### Phase 0 — Fair Track A Infrastructure & P0 Bug Fixes (**COMPLETED — `ab22a29` / GitHub `1182f1e`**)
- [x] **0.1 Parallel Read-Only Scouting**: Verified `o2obridge` v29 live Track A mechanics, Lua ground truth (`Cat/WarriorEvil`, `Contra_new/XXKBZ`), and locked 5 Dec 2026 UTK scenarios (`S4`, `S5`, `S6`, `R1-B`, `R1-A`).
- [x] **0.2–0.5 Surgical Fixes & Closure**: Closed all 10 Tier-L P0s + 4 follow-up items (`519/519` pytest PASS, `Gate 0 8/8` live v29 PASS incl. `wave69` `32/32` valid, `Gate 1` hardened, MOTD-proof HPC delta staging).
- [x] **Tier-L Audit**: `VERDICT: PASS, P0 = 0` (`02_codex_pass_confirm.md`).

### Phase 1 — Track A 64-Seed HPC 8-Lane Baseline & Milestone 1 (**COMPLETED — `PASS`**)
- [x] **1.1 Real Slurm HPC Canary & 320-Shard Production Run**: 64 fresh paired seeds × 5 scenarios × 8 lanes = **2,560 live native v29 evaluations** completed in **5m02s** (`320/320` clears, `0` technical invalids, `100%` Gate 1 PASS).
  - **First Fair Statistically Significant Win over BOTH Cat & Contra**: `L8_probe_contra` (`M_O + Contra + H1,H3`) = **`1,571.3 DPS`** (`+2.48%` vs `L1 Cat` `[+19.2, +56.2]`, `p=0.00369`; `+1.39% DPS / +2.22% dmg` vs `L2 Contra`, `47/64` dmg wins `p=0.000227`; `R1-B`: `+4.79% vs Cat p=7.7e-5`, `+7.87% vs Contra p=7.1e-6`).
- [x] **1.2 Milestone 1 Two-Tier Audit & GitHub Sync (`1182f1e`)**: ChatGPT Web `6.3 Astra Pro (max)` (`brainofcat-code-gpt` on `zl701465` + `brainofcat-review-gpt`) verdict: **`PASS` — Proceed to Phase 2**, identifying 4 `M_O v1` structural bugs + 5 high-ROI physics/diagnostic blind spots (`S6` Boss armor index-0 bug, `S6` `_pace()` compression, HS/Cleave `execution_id` collision, free `R1-C = S4 -> 8.069s -> S6` route, `o2obridge` v30 20s Sweeping / cross-faction / Shieldrender calibration).

### Phase 2 — `M_O v2.1` + `PCL-PQM v2` Options + Parallel `o2obridge` v30 Calibration (**COMPLETED — `d596004` / GitHub `939f0cb`, 16,192 Split-C Holdout Runs, Tier-L `PASS / P0=0`, Tier-W `PASS`**)
- [x] **2.0 Diagnostic & Environment Calibration Fixes (`a2dfdec`, `9450d99`, `e554be5`)**:
  - Fixed HS/Cleave `(spell_id, tag, execution_id)` swing counter + per-WW target/damage/armor diagnostics + 5-bucket GCD idle attribution.
  - Enabled `S6` empirical armor (44 Chronicle events) + real per-target 500ms S6 background fixture (`configs/track_a/s6_per_target_background_v2.json`, 25 targets, SHA `d3d839a4...`).
  - Decoupled background environment ticks (`50ms`) from policy press period (`250ms` vs `100ms`).
  - Added consecutive **`R1-C` (`S4 -> 8.069s -> S6`)** route + `HISTORICAL_ENTRY` (observed Berserker `2458` + historical CDs) alongside `FRESH_FULL_POWER`.
- [x] **2.1 Layer 1 `M_O v2.1` (`track_a_macro_v2.py`)**:
  - 3-state `MacroDecision(USE / HOLD / DELEGATE)` with `proposal_id`, same-package DP pricing, no negative clamping / blind multi-target bypass, non-blocking Sweeping prep, `UNIVERSAL_TRACK_A_V2`, `prior_seeds=4`, `selection_z=1.28`, joint macro+option fitting with strict 3-way seed disjointness (`Split A ∩ Split B ∩ Split C == ∅`).
- [x] **2.2 Layer 2 `PCL-PQM v2` + `H1 × H3a × H3b` Ablation + Option Teacher (`track_a_option_teacher_v2.py`, `d596004`)**:
  - Completed Split A (`3046120001..3046120016`) Exp 1A (`diag_2x2` 32/32), Exp 1B (`ablation_h1_h3` 80/80), Exp 1C (`option_collect` 96/96, 6,177 counterfactual rows -> 4 distilled depth-1 sparse guards: `O3`, `O3_WW_FIRST`, `O1`, `O2_SKIP`; pruned falsified `O1_WHITE`/`O1_HOLD`/queue-cancelling `O5`/broken swing-timer Slam blocker).
  - Completed Split B (`3046120017..3046120032`) Wave 2 (54/54 joint `M_O v2.1` fits across `v30_B`/`v29` × `heuristic`/`distilled` × `cat`/`contra`/`hysteresis_switcher`).
- [x] **2.3 Parallel `o2obridge` v30 Calibration (`9d16bf0`, `365/365` Go tests PASS, `329/329` v29 byte-identical)**:
  - All 5 opt-in Turtle 1.18.1 switches implemented & cross-compiled for Linux (`047b0093...`) and Windows (`37e8aa67...`): Boss auto-Sunder (`2/14/15`) + unlock-relative armor events, `target_allowed_schools` physical immunity (`FROST`/`ARCANE`), Sweeping Strikes `20s / keep-1T-charge / 20-rage`, `allow_cross_faction_buffs`, `Shieldrender Talisman 55131` + native cumulative `rage_metrics`.
- [x] **2.4 Formal Split C Holdout Confirmation (`3046120101..3046120164`, 1,472/1,472 shards = 16,192 live runs, `100% Gate 1 PASS`, `0` invalids)**:
  - **Conf-3 (`v29` zero sim changes, 64 seeds)**: `P2_full_cat` **`equal_5 = 1671.7`** (`+82.8 / +5.21%` vs `L1 Cat` `p=7.07e-6`, **`+94.2 / +5.97%`** vs `L2 Contra` `p=2.00e-8`, `+56.0` vs M1 `L8`); **`equal_6 = 1635.4`** (`+76.2 / +4.89%` vs Cat, `+89.3 / +5.78%` vs Contra); **`route`** `+5.30% / +7.63%`.
  - **Conf-1 (`v30_B` calibrated + upgraded `O1..O5`, 64 seeds)**: `P2_full_cat` **`equal_6 = 1710.0`** (`+54.9 / +3.31%`, CI `[+37.0,+73.1]`, `p=1.88e-6`, `51/13` vs Cat; `+55.1 / +3.33%` vs Contra; `+26.3` vs `L8`); **`route`** `P2_full_hysteresis = 1403.0` (`+68.1 / +5.10%` `58/6` vs Cat; **`+95.1 / +7.27%`** `61/3` vs Contra); `R1-A` `+9.10% / +11.17%`; `S6` `+50.7..+56.3` (`+118.5` vs `L8`).
  - **Conf-2 (`v30_B` + 4 Split-A distilled guards, 64 seeds)**: Pure macro `P2_mo_v2_cat` **`+26.6 DPS (+1.61%, p=4.57e-7, 52/12)`** on `equal_6` & **`+106.3 (+8.49%, 56/8)`** on `R1-A`; `P2_full_cat` **`S4 = 3290.4 (+231.1/+150.8)`** and **`S5 = 1202.3 (+12.6 vs Cat 56/8 p=5.56e-10; +23.3 vs Contra)`** via stance-loss cut `75 -> 10`.
  - **4 Holdout Sensitivities (16 fresh Split C seeds each)**: `v30_full` (`+62.2` `equal_6`, `route` **`+114.5 (+7.64%) / +120.9 (+8.11%)`**, S6 closed to `1968.9 DPS / ~159.5k` dmg!), `press_ms=100` (`+61.4/+3.65%` `15/1`, `equal_5` `+69.7/+4.07%`), `historical_entry` (`+41.2/+60.6` `equal_6`, `ex_S4` `15/1`), `allow_1t_precast` (`+49.5 DPS` on `R1-C`, `S6 = 1749.1`).
  - **Milestone 2 Closure**: Tier-L `PASS, P0 = 0` (`02_codex_d596004_confirm.md`); Tier-W `CONDITIONAL_PASS` condition 100% closed on `939f0cb` (`4,487/4,487` staged manifest SHA-256 byte-identical, `brainofcat_m2_audit.py` 0 warnings, `10/10` 19–30 rage boundary + live v30 25-rage checks PASS).

### Phase 3 — Synthesis Discovery, Untouched Split D Promotion, Lua 5.0.3 `PolicyBrain`, B2 Live-Lua Replay & Durable Shadow Export (**COMPLETED & PASSED — `a53af92` / GitHub `db05744`, Tier-L `PASS / P0=0 / P1=0`, Tier-W `PASS` — `CODE_STAGE_COMPLETE`**)
- [x] **3.1B 32-Seed Fresh Split B2 Mechanistic Ablation (`3046120033..0064`, 2,784 live v30 runs)**:
  - Proved disabling simulator-only `O4_ExecuteRetargetReturn` simultaneously removes the hardest simulator-to-client observability gap AND gains **`+126.6 DPS` on `S4`**, **`+13.8..+23.5` on `R1-B`**, and **`+19.6..+22.9` on `equal_6`** (`Y11_universal_wwfirst_noO4 = 1738.7`, `+5.38%` vs Cat, `+5.62%` vs Contra, positive `Y11 - Y10 - Y01 + Y00` additivity `+5.5 equal_6 / +21.8 boss / +33.1 S4`).
- [x] **3.2C Formal 64-Seed Untouched Split D Promotion & Unseen Route (`3046120201..0264`, 160/160 shards, `100% Gate 1 PASS`, `0` technical invalids)**:
  - Strict 5-way seed disjointness (`A ∩ B ∩ B2 ∩ C ∩ D == ∅`). **`P3_causal_universal_noO4`** and **`P3_declared_route_noO4`** strictly **PASS ALL 3** Milestone 2 promotion gates (`boss` 1% NI floor `-14.41`, `route` `-13.96`); `P3_client_obs_jitter_noO4` passes `equal_6` (`+22.27 [+3.75, +40.83]`) with secondary 1% NI honestly marked `CONDITIONAL` (`route -14.53`, `boss -18.65`):
    - **`v30_B` (64 untouched seeds)**: `P3_causal_universal_noO4` (zero scenario ID, zero `O4`) = **`1720.9` (`+60.93/+3.67%` vs Cat `[+46.9,+74.3]`, `p=3.54e-9, 55/9`; `+65.6/+3.96%` vs Contra; `+16.46 [+0.36,+32.85]` vs `Conf-1`; `boss +22.01 [+0.92,+42.36]`, Boss dmg `+1,252.9`; `route +0.94 [-12.98,+15.18]`, `+53.5/+3.98%` vs Cat `55/9`)**; `P3_declared_route_noO4` = **`1727.0` (`+67.00/+4.04%` vs Cat `54/10`, `+71.6/+4.33%` vs Contra, `+22.52 [+5.40,+39.00]` vs `Conf-1`, `route +65.7/+4.89%` vs Cat `56/8` & `+88.0/+6.66%` vs Contra)**; `P3_client_obs_jitter_noO4` = **`1726.8` (`+66.75/+4.02%` vs Cat `52/12`, `+22.27 [+3.75,+40.83]` vs `Conf-1`)**. `R1-A` wins vs Cat: `Conf-1 64/0`, `P3_causal 56/8`, `P3_declared 60/4`, `P3_jitter 59/5`.
    - **Unseen Route `R1-UNSEEN` (`S4 -> 10s -> S5`, 6 lanes, transfer diagnostic)**: `P3_causal_universal_noO4 +24.74 [-2.38,+53.69]` vs Cat (`37/27`), `-7.58 [-29.44,+14.46]` vs `Conf-1`; `P3_client_obs_jitter_noO4 +32.88 [+7.92,+59.10]` vs Cat (`40/24`).
    - **`v29` Legacy Engine (64 untouched seeds)**: `P3_causal_universal_noO4` **`equal_6 = +93.19 (+6.04%, 57/7, p=7.64e-11)`** vs Cat & `+86.2 (+5.56%)` vs Contra; `P3_declared_route_noO4` **`equal_6 = +94.1 (+6.10%, 59/5)`**, **`equal_5 = +106.6 (+6.80%)`**, **`route = +61.0 (+5.14%) / +97.9 (+8.51%)`**, **`boss = +47.9 (+3.42%, p=0.00156)`**; `P3_client_obs_jitter_noO4` **`equal_6 = +98.5 (+6.39%)`**, **`equal_5 = +115.9 (+7.40%)`**.
    - **`v30_full` & `v30_B_hist` (16 untouched seeds each)**: `v30_full` `P3_declared_route_noO4` `equal_6 = +77.5/+118.9 (+4.12%/+6.47%)`, `route = +57.0/+123.2 (+3.67%/+8.28%, 14/2)`; `v30_B_hist` `P3_declared_route_noO4` `route = +61.6/+104.1 (+4.53%/+7.90%, 13/3)`, `P3_client_obs_jitter_noO4` `equal_6 = +42.2/+71.6 (+2.71%/+4.68%, 13/3)` (transparent caveats: `S4` historical fixture starts in Battle `2457` `-106.43 [-264.47,+41.56]`; `S6` `+34.66` vs Cat / `-42.66 [-81.93,-5.49]` vs `Conf-1`).
- [x] **3.4 Exact Live-Lua 5.0.3 × Native `o2obridge` v30 Paired B2 Replay + M3 Closure (`913f0d27` -> `a53af92`)**:
  - Compiled FULL Split-D `UNIVERSAL_TRACK_A_V2` (default) + opt-in `SAVE_LONG_FOR_BOSS` with exact native visible-boss & `ROUTE_BURST` semantics (`addon/GeneratedTrackAPolicyV1.lua` SHA `f7aa05b5...`, 6/6 deterministic byte-identical).
  - **16-seed paired Split B2 live-Lua replay (`S4`, `S5`, `R1-B`, 48 pairs = 288 runs, 100% Gate 1 PASS, 0 invalids)**: **`96/96` exact paired DPS (`+0.000000`) AND `96/96` exact complete action traces (`6,630/6,630` actions matched by timestamp, action, target)** across BOTH native pacing (`S4 +341.70`, `S5 +35.81`, `R1-B +55.99` vs Cat) and 250 ms one-submission-per-press pacing (`S4 +498.03`, `S5 +0.73`, `R1-B +9.10` vs Cat).
  - Closed ALL 3 M3 Live P0s + ALL 3 M3 Runtime P1s (**9/9 `brainofcat_m3_probes.py` PASS**), PLUS added durable Track A Nampower CustomData JSONL export **`BrainOfCatTrackAShadowStream.jsonl`** (`capacity = 4096`, `openerTruncated` guard, 64-row open-trace-safe segment flush, pre-eviction / combat-end / logout auto-flush, `/boctracka status` & `/boctracka flush`, and `/boc run` Track A automatic tracing decoupled from Fury `12/12` quota).
  - **Independent Read-Only Tier-L Final Sign-Off (`02_codex_pass_confirm_d7a34ad.md` + `02_codex_pass_confirm_a53af92.md`)**: **`VERDICT: PASS, REMAINING_P0_ISSUES: [], REMAINING_P1_ISSUES: []`** (**436 passed + 129 subtests**; **20/20** real Lua 5.0.3 `luac -p` PASS; **0** forbidden constructs; **18/18** TOC init PASS; `addon/Runtime.lua` SHA `a50f9193...`, `addon/Cat2ZeroConfigBridge.lua` SHA `0a839dfc...`).
  - **Explicit Remaining Validation Boundary**: Live in-game Turtle WoW client combat Shadow session has not yet been executed; `liveMode = false` (Shadow default) remains locked until the user completes the 30-second dummy + UTK Shadow verification checklist.

---

## 5. Open Risks & Decision Checkpoints
- **Bridge Mechanics Risk**: Does `o2obridge` v29 already faithfully simulate `21/30/0` `Sweeping Strikes` + `Slam` (Turtle 1.17.2+ instant/hasted or 1.5s cast swing-pause/reset semantics) + `Tactical Mastery` + `Shieldrender Talisman`? Phase 0.1 Scout 1 will answer this with exact Go source lines BEFORE writing any wrapper code! If Go simulator patches are needed, we have `.toolchains/go1.23.4` + `wowsims-turtle/` ready to patch & cross-compile Linux/Windows `o2obridge` cleanly.
- **Git Topology**: `o2o-dps/.git` stays intact on a clean working branch (`brainofcat/v2-phase0`) while root `BrainOfCat` source syncs cleanly to `https://github.com/erzhu419/BrainofCat` (with `.gitignore` fixed so `o2o-dps/simulator_patches/` is included).
