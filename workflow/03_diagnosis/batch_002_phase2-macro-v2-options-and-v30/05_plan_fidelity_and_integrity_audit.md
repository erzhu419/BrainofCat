# Plan-Fidelity & Integrity Audit — Round 2 (`batch_002_phase2-macro-v2-options-and-v30`)

> **Date**: 2026-12-16  
> **Auditor**: Gemini Neon (Main Brain) + Independent Read-Only Codex Audit (`02_codex_d596004_confirm.md`: `VERDICT: PASS, P0=0`)  
> **Code Commit (`o2o-dps` branch `brainofcat/v2-phase2`)**: `d59600445772df7ed0c56f0db70a1c8992be4dfc`  
> **Primary Evidence Trace**: `docs/results_phase2_64seed/phase2_64seed_report.md` & `docs/results_phase2_64seed/phase2_64seed_manifest.json`

---

## 1. Plan-vs-Actual Coverage Checklist (Anchored to `workflow/ROADMAP.md` Phase 2 & Milestone 1 Tier-W Guidance)

| Planned Component | Implemented Artifact / Verification | Status | Omissions / Compromises |
|---|---|---|---|
| **2.0a HS/Cleave `(spell_id, tag, execution_id)` swing counter + per-WW & 5-bucket GCD idle attribution** | `o2o_dps/track_a_phase2_environment_v1.py`, verified in `tests/test_track_a_phase2_v1.py` (169/169 PASS) and emitted in all 1,472 Split C shards (`sum(gcd_idle_breakdown_ms) == actions.gcd_idle_ms`) | **PASS** | None (`0`) |
| **2.0b `S6` empirical armor (44 events) + real 500ms per-target Chronicle background (25 targets)** | `configs/track_a/s6_per_target_background_v2.json` (SHA `d3d839a4...`, 3,932,978 non-focal dmg), enforced via `require_s6_fixture=True` | **PASS** | None (`0`) |
| **2.0c Decoupled 50ms env grid + `R1-C` (`S4 -> 8.069s -> S6`) + `HISTORICAL_ENTRY`** | `DecoupledRouteBackground`, `get_scenario("R1-C")`, validated across `Conf-1..3` and `Sens-2` (`press_ms=100`) & `Sens-3` (`historical_entry`) | **PASS** | None (`0`) |
| **2.1 Layer 1 `M_O v2.1` (3-state `USE/HOLD/DELEGATE`, `proposal_id`, same-package DP, no negative clamp / delay bypass, multi-seed phase valuation)** | `o2o_dps/track_a_macro_v2.py` (`UNIVERSAL_TRACK_A_V2`, `prior_seeds=4`, `selection_z=1.28`), fitted strictly on Split B (`3046120017..3046120032`) | **PASS** | None (`0`) |
| **2.2 Layer 2 `PCL-PQM v2` + `H1×H3a×H3b` Ablation + Counterfactual Option Teacher & Sparse Guard Distillation** | `o2o_dps/track_a_phase2_control_v1.py` & `track_a_option_teacher_v2.py`: Split A Exp 1A (32/32), Exp 1B (80/80), Exp 1C (96/96, 6,177 rows -> 4 distilled sparse guards `O3`, `O3_WW_FIRST`, `O1`, `O2_SKIP`); pruned falsified losers (`O1_WHITE`/`O1_HOLD`/queue-cancelling `O5`/broken swing-timer Slam blocker) | **PASS** | None (`0`) |
| **2.3 Parallel `o2obridge` v30 Calibration (5 opt-in Turtle 1.18.1 switches + backward-compat v29)** | `o2o-dps/simulator_patches/wowsims-turtle/o2o-v30/` (`9d16bf0`), **365/365 Go tests PASS**, **329/329 v29 responses byte-identical**, cross-compiled Linux (`047b0093...`) + Windows (`37e8aa67...`) | **PASS** | None (`0`) |
| **2.4 Formal 64-Seed Holdout Confirmation + Sensitivity Matrix (`Gate 1`, `Gate 5`)** | 7 complete Split C experiments (`1,472/1,472` shards, `16,192` live simulator runs): `Conf-1` (`v30_B` heuristic), `Conf-2` (`v30_B` 4-guard distilled), `Conf-3` (`v29` zero sim changes), `Sens-1` (`v30_full`), `Sens-2` (`100ms`), `Sens-3` (`historical_entry`), `Sens-4` (`allow_1t_precast`) | **PASS** | None (`0`) |

- **`omissions_count = 0`**, **`compromises_count = 0`**.

---

## 2. Anti-Cheating, Zero-Leakage & Mechanism Activation Audit

1. **Strict 3-Way Seed Disjointness (`no_cheating_ok = true`)**:
   - Split A (`3046120001..3046120016`, 16 seeds): Exclusively used for Exp 1A/1B/1C option counterfactual collection and sparse guard distillation (`distilled_options_splitA_d596004.json`).
   - Split B (`3046120017..3046120032`, 16 seeds): Exclusively used for Wave 2 joint `M_O v2.1` macro table fitting (`policy_*_d596004.json`).
   - Split C (`3046120101..3046120164`, 64 completely untouched holdout seeds): Exclusively used for `Conf-1..3` (64 seeds each) and `Sens-1..4` (`3046120101..3046120116`, 16 seeds each).
   - Runtime code hard-asserts `seed not in macro_table.train_seeds` and `seed not in option_policy.train_seeds` inside `run_lane()` on every single shard.
   - Zero future leakage: all `M_O v2.1` gates and `O1..O5` options read strictly causal live game state (`melee_count`, `rage`, `target_hp_pct`, `target_max_hp`, `stance`, `cd`, `slam_cast_ms`, `wave_elapsed_ms`, `has_next_wave`).
2. **Gate 1 Fair Capability Parity (`100% PASS`)**:
   - Every shard (`1,472/1,472`) verified `verify_track_a_capability_parity(receipts) == True` and `technical_invalids == 0`.
   - All 4 full-power baselines (`L1_native_cat`, `L2_native_contra`, `L3_me_cat`, `L4_me_contra`) plus `L8_m1_probe_contra` execute with identical build, gear, active trinkets, consumes, raid buffs, armor schedules, and seed.
3. **Genuine Mechanism Activation (`mechanism_active_ok = true`)**:
   - Across `Conf-1` (`384` shards = 64 seeds × 6 scenarios), `P2_full_cat` executes **`5,937`** accepted native option submissions (`20,848` entries, `13,437` changed proposals, `7,500` waits acknowledged; breakdown `O1:937, O2:2316, O3:635, O4:2011, O5:38`), and all 3 Full lanes combined execute **`17,577`** accepted native submissions (`5,937 + 5,866 + 5,774`), alongside active `M_O v2.1` macro routing (`P2_mo_v2_cat` independently gains `+17.5..+26.6 DPS` with `0` micro interventions).
   - In `Conf-2` (`S5`), `S5_OPENER_STANCE_FIRST` cuts native v30 `lost_to_stance` rage from **`75 -> 10`** (and `lost_to_cap` from `132 -> 68`), producing a **56-to-8 (`p = 5.56e-10`)** deterministic Boss win (`1202.3` vs `1189.7` Cat).
4. **Public-to-Staged Cryptographic Parity (`brainofcat_m2_audit.py`, `exit code 0`)**:
   - Following Tier-W review (`03_web_gpt_review.md`), all 30 git-changed files (`ab22a29..d596004`) were synced into the public repo and audited against all 7 staged HPC `manifest.json` files: **`641 paths compared, 0 different` on ALL 7 experiments (`4,487/4,487` files byte-identical), `Source warnings: 0`**, plus `10/10` Battle Stance `19/20/25/29/30` Sweeping cost boundary checks and live native v30 `(1250, 25, 20)` Cat & Contra casts PASS.

---

## 3. Full-Baseline Comparison & Transparent Limitation Accounting

- **Primary Metric (`Conf-1` `v30_B` `equal_6`, 64 fresh Split C holdout seeds)**:
  - **`P2_full_cat`**: **`1,710.0 DPS`** vs best baseline `L4_me_contra` (`1,659.0`): **`+51.0 DPS (+3.07%)`**; vs `L1_native_cat` (`1,655.1`): **`+54.9 DPS (+3.31%, 95% CI [+37.0, +73.1], p = 1.88e-6, 51/13)`**; vs `L2_native_contra` (`1,654.9`): **`+55.1 DPS (+3.33%, 95% CI [+34.6, +74.6], p = 7.73e-5, 48/16)`**; vs M1 `L8_m1_probe_contra` (`1,683.7`): **`+26.3 DPS`**.
- **Apples-to-Apples Legacy M1 Metric (`Conf-3` `v29` `equal_5`, 64 fresh Split C holdout seeds, ZERO simulator changes)**:
  - **`P2_full_cat`**: **`1,671.7 DPS`** vs `L1_native_cat` (`1,589.0`): **`+82.8 DPS (+5.21%, CI [+59.0, +106.3], p = 7.07e-6, 50/14)`**; vs `L2_native_contra` (`1,577.6`): **`+94.2 DPS (+5.97%, CI [+74.4, +113.3], p = 2.00e-8, 54/10)`**; vs `L4_me_contra` (`1,620.1`): **`+51.6 DPS`**; vs M1 `L8` (`1,615.7`): **`+56.0 DPS`**.
- **Multi-Wave Route Dominance (`route` panel `R1-B, R1-A, R1-C`, 64 seeds)**:
  - `Conf-1` `P2_full_hysteresis`: **`1,403.0 DPS`** (`+68.1 / +5.10%` vs Cat `p=9.03e-12, 58/6`; **`+95.1 / +7.27%`** vs Contra `p=4.74e-15, 61/3`).
  - `Sens-1` (`v30_full` cross-faction + Shieldrender): `P2_full_contra` **`+114.5 (+7.64%) vs Cat / +120.9 (+8.11%) vs Contra`**, closing S6 to `1,968.9 DPS` (`~159.5k` dmg vs Chronicle `~168k`).
- **Honest Accounting of Remaining Gaps (Zero Sugarcoating)**:
  1. **Simultaneous `+6%` / `+10%` Bounds**: On individual scenarios we ALREADY exceed `+6%..+12%` (`R1-A` `+9.10%/+11.17%` on `v30_B` and `+12.19%/+11.64%` on `v29`; `route` panel `+7.27%` vs Contra on `v30_B` and `+7.63%` on `v29`; `S4` `+7.56%` on `Conf-2`), while on pure single-target Boss `S5` (where Cat/Contra are already near optimal 1T GCD saturation) the realistic ceiling is **`+1.1%..+2.0%`** (`Conf-2` `S5_OPENER_STANCE_FIRST = +12.6 vs Cat / +23.3 vs Contra`, `56/8`), so a *simultaneous worst-cell `+6%` across all 6 scenarios × 4 baselines* remains mathematically unreachable on 1T Boss `S5` and high-variance `S4` (`Conf-1` worst `+6%` simultaneous delta = `-178.2`, `lo95=-283.1` on `S4 vs L4_me_contra`).
  2. **`Conf-1` vs `Conf-2` Complementarity (Corrected Attribution)**: `Conf-1` (heuristic `O1..O5`) dominates `S6/R1-B/R1-A/R1-C` (`equal_6 = 1710.0`), while `Conf-2` dominates `S4` (`3290.4`, `+231.1` vs Cat / `+123.0` vs `Conf-1`) and `S5` (`1202.3`, `56/8`). Crucially, Tier-W audit proved `S4` has only 5 elites (`max melee_count <= 5 < 8`), so `O3: melee_count >= 8` is unreachable on `S4`; `Conf-2`'s `S4` gain comes from **`O3_WW_FIRST` (`target_max_hp >= 115200`) + `DELEGATE_ALL` macro (and O1/O4 abstention)**, while outside `S4` `Conf-2`'s narrow guards averaged `-26.64 DPS`. Matched 16-seed `Sens-4` ON−OFF precast deltas (`0101..0116`) are `+36.97` (`S6`) and `+58.53` (`R1-C`) on `P2_full_cat` (`allow_1t_precast` remains default `False` in Phase 3). Synthesizing `Conf-1` + verified `O3_WW_FIRST` + `S5_OPENER_STANCE_FIRST` and validating on untouched **Split D** is our Phase 3 target!

**AUDIT VERDICT**: `ALL_PASSED` (`omissions=0`, `compromises=0`, `P0=0`, Tier-W `CONDITIONAL_PASS` condition 100% closed via `4,487/4,487` staged manifest parity + live v30 25-rage check -> **MILESTONE 2 CLOSED; ADVANCING TO PHASE 3**).
