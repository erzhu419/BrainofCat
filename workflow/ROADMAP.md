# BrainOfCat / O2O-DPS Research & Engineering Roadmap (v2 Converged North Star)

> **Last Updated**: 2026-12-15  
> **Orchestrator**: Gemini Neon (Main Brain) · **Coding / Audits**: Codex `gpt-6.3-astra @ ultra` (Scheme A) · **Milestone Deep Review**: ChatGPT Web `6.3 Astra Pro (max)` (`brainofcat-review-gpt`)  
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

### Phase 0 — Fair Track A Infrastructure & P0 Bug Fixes (Current Focus)
- [ ] **0.1 Parallel Read-Only Scouting (Scheme A Codex `read-only`)**:
  - Scout 1: Verify `wowsims-turtle` / `o2obridge` v29 physics support for `21/30/0` (`Sweeping Strikes`, `Slam` cast/swing reset/haste, `Tactical Mastery` stance rage retention, `Death Wish` GCD, `Windfury Totem` + full raid buffs, `Shieldrender`/`Badge`/`Kiss`/`Crest`, Sapper).
  - Scout 2: Audit exact code paths for the 5 confirmed P0 bugs + `Cat/WarriorEvil.lua` & `Contra_new/Contra_Scrip_Warrior.lua` (`XXKBZ_A/B`) Track A parity + D15 fix verification.
  - Scout 3: Inspect freshly ingested Dec 2026 raids (`5e4996ee` etc.) to lock exact concrete encounters/waves/actors/buffs/gear for `S4`, `S5`, `S6`, `R1-A`, `R1-B` and extract `M_E` expert-phase timelines.
- [ ] **0.2 Phase 0 Surgical Fixes (Codex `gpt-6.3-astra @ ultra` `workspace-write`)**:
  1. Track A (`21/30/0`) historical build + full-raid-buff composer (remove mandatory Bloodthirst rejection, support 2H empty offhand, realistic raid buffs/consumes/armor debuffs).
  2. Fair complete Track A adapters for `Cat` (`WarriorEvil`) & `Contra_new` (`XXKBZ`) with dynamic `AvailableAction.ready_in_ms` trinket readiness (fix `cat_fury_full_policy_rollout_v5.py` permanent lock), `BOSS` vs `ELITE` classification fix in `offline_route_baseline_program_v1.py`, and explicit burst config parity (`burst_enabled` controlled explicitly).
  3. Fix Contra 2H `last_cast_name` English-vs-Chinese mismatch (`"warrior.whirlwind"`/`"warrior.slam"` vs `"旋风斩"`/`"猛击"`).
  4. Fix `raid_cooldown_schedule_v1.py` default `boss_independent_groups=()` for shared potion CD.
  5. Expand `chronicle_external_historical_fury_policy_v3.py` action map (Sweeping Strikes, Recklessness, trinkets, potions, Sapper).
  6. Implement **Gate 1 Capability Parity Receipt** + **Gate 0 Native Regression Suite** (including all 6 D15 scenarios + Track A smoke + `wave69` 35-rage Contra fix).
  7. Freeze MVP scenario definitions (`S4`, `S5`, `S6`, `R1-A`, `R1-B`) + extracted `M_E` schedules.
- [ ] **0.3 Gate 0 Verification & Tier-L Read-Only Forensic Audit** (local pytest + native bridge smoke + Codex `read-only` plan-fidelity check).

### Phase 1 — First Real Track A 8-Lane Baseline & Macro/Micro Mechanism Probes (HPC)
- [ ] **1.1 1-Item Canary on real HPC node** (`scheduler` MCP / `jtl110cpu` / `node001–006`) verifying Linux `o2obridge` binary, Python env, serialization, and Gate 1 receipts.
- [ ] **1.2 Phase 1 Pilot (`32–64 paired seeds`)**: Run `B0 (Cat)`, `B1 (Contra_new)`, `B2 (M_E+Cat)`, `B3 (M_E+Contra)`, plus Layer 1 `M_O (DP/Beam + continuous replay)` and targeted mechanism probes `H1–H8` (Sweeping timing, Slam window, AoE WW/Execute, Early Retargeting, End-Wave Rage Pooling, Dynamic Rage Dump, CD alignment) on `S4`, `S5`, `S6`, `R1-A`, `R1-B`.
- [ ] **1.3 Milestone 1 Two-Tier Audit & GitHub Sync**: Tier-L Codex `read-only` audit → sync source & summary to `BrainofCat` → Tier-W ChatGPT Web `6.3 Astra Pro` review of real Phase 1 numbers to lock highest-leverage Phase 2 hypotheses.

### Phase 2 — Micro Optimization (`PCL-PQM v2` + Counterfactual Advantage + Options + Sparse Rules)
- [ ] **2.1 Implement `PCL-PQM v2` empty-residual exact delegation** (`π_0 == max(Cat, Contra_new)` verified bit-for-bit).
- [ ] **2.2 Counterfactual Advantage Teacher + 5–6 Closed-Loop Options** (`SweepingBurst`, `SlamWeave`, `MultiTargetExecute`, `EndWavePool`, `EarlyRetarget`, `BurstPrep`) + sparse guard learner + local threshold refinement (`π_0 -> π_1 -> π_2 -> π_3`).
- [ ] **2.3 Multi-Scenario HPC Search & Paired Confirmation (`>= 64 seeds/route`, fresh holdout)**.

### Phase 3 — Continuous Route Confirmation, Calibration & Live Shadow
- [ ] **3.1 Lightweight Lua Shadow Upgrade (`addon/Runtime.lua`)**: Action-bar slot cache (eliminate 172-slot/press scan), Track A state exposure + `known/age`, non-filtered continuous event stream.
- [ ] **3.2 Gate 5 Multi-Route × Environment Holdout (`>= 64–128 seeds`)** + Track B DW sanity check.
- [ ] **3.3 Gate 6 Distilled Lua PolicyBrain Compilation & Live In-Game A/B Validation**.

---

## 5. Open Risks & Decision Checkpoints
- **Bridge Mechanics Risk**: Does `o2obridge` v29 already faithfully simulate `21/30/0` `Sweeping Strikes` + `Slam` (Turtle 1.17.2+ instant/hasted or 1.5s cast swing-pause/reset semantics) + `Tactical Mastery` + `Shieldrender Talisman`? Phase 0.1 Scout 1 will answer this with exact Go source lines BEFORE writing any wrapper code! If Go simulator patches are needed, we have `.toolchains/go1.23.4` + `wowsims-turtle/` ready to patch & cross-compile Linux/Windows `o2obridge` cleanly.
- **Git Topology**: `o2o-dps/.git` stays intact on a clean working branch (`brainofcat/v2-phase0`) while root `BrainOfCat` source syncs cleanly to `https://github.com/erzhu419/BrainofCat` (with `.gitignore` fixed so `o2o-dps/simulator_patches/` is included).
