# Milestone 2 Handoff — BrainOfCat / O2O-DPS Phase 2 Complete (`M_O v2.1` + `PCL-PQM v2` + `o2obridge` v30)

> **Public Repo (Synced)**: `https://github.com/erzhu419/BrainofCat`  
> **Code Commit (`o2o-dps` `brainofcat/v2-phase2`)**: `d59600445772df7ed0c56f0db70a1c8992be4dfc`  
> **Tests & Audits**: `169/169` Python Phase 2 tests PASS · `365/365` Go v30 tests PASS (`329/329` v29 byte-identical) · Tier-L Codex Read-Only Audit (`02_codex_d596004_confirm.md`): **`VERDICT: PASS, P0 = 0`**  
> **Machine-Verified Report in Repo**: `docs/results_phase2_64seed/phase2_64seed_report.md` + `docs/results_phase2_64seed/phase2_64seed_manifest.json` + `docs/results_phase2_64seed/frozen_policies/`

---

## 1. Executive Summary of What Changed Since Milestone 1

Every single Milestone 1 Tier-W action item (4 `M_O v1` structural bugs + 5 simulator/diagnostic blind spots + `o2obridge` v30 calibration + Layer 2 `PCL-PQM v2` Options) has been built, passed independent Tier-L audit (`P0 = 0`), and formally verified on **1,472 paired shards = 16,192 live simulator runs** across **7 Split C holdout experiments** (`3046120101..3046120164`) with **strict 3-way seed disjointness (`Split A ∩ Split B ∩ Split C == ∅`)**, **`100% Gate 1 PASS`**, and **`0` technical invalids**.

### Strict Zero-Leakage 3-Split Protocol
- **Split A (`3046120001..3046120016`, 16 seeds)**: Exp 1A (`diag_2x2` 32/32), Exp 1B (`H1×H3a×H3b` 80/80), Exp 1C (`option_collect` 96/96 -> 6,177 counterfactual rows -> 4 depth-1 distilled sparse guards: `O3`, `O3_WW_FIRST`, `O1`, `O2_SKIP`; falsified & pruned `O1_WHITE`, `O1_HOLD`, queue-cancelling `O5`, and broken swing-timer Slam blocker).
- **Split B (`3046120017..3046120032`, 16 seeds)**: Wave 2 joint `M_O v2.1` fitting (`54/54` fits across `v30_B`/`v29` × `heuristic`/`distilled` × `cat`/`contra`/`hysteresis_switcher`, `selection_z=1.28`, `prior_seeds=4`).
- **Split C (`3046120101..3046120164`, 64 completely untouched holdout seeds)**: Formal confirmation (`Conf-1..3`, 64 seeds each) + sensitivity sweeps (`Sens-1..4`, 16 seeds `0101..0116` each).

---

## 2. Headline 64-Seed Holdout Results (100% Full-Power Baselines, `Gate 1 = PASS`, `0` Invalids)

### A. Apples-to-Apples Legacy `v29` (`Conf-3`, ZERO Simulator Changes vs M1, 64 Fresh Holdout Seeds)
| Panel | `L1 Cat` | `L2 Contra` | `L4 M_E` | `L8 M1` | `P2_full_cat` | vs `L1 Cat` (95% CI, p, W/L) | vs `L2 Contra` (95% CI, p, W/L) | vs `L8 M1` |
|---|---:|---:|---:|---:|---:|---|---|---:|
| **`equal_5` (M1 exact)** | 1589.0 | 1577.6 | 1620.1 | 1615.7 | **1671.7** | **+82.8 (+5.21%, [+59.0,+106.3], p=7.07e-6, 50/14)** | **+94.2 (+5.97%, [+74.4,+113.3], p=2.00e-8, 54/10)** | **+56.0** |
| **`equal_6` (+R1-C)** | 1559.2 | 1546.1 | 1584.7 | 1586.8 | **1635.4** | **+76.2 (+4.89%, [+55.8,+96.2], p=1.88e-6, 51/13)** | **+89.3 (+5.78%, [+72.0,+106.2], p=5.56e-10, 56/8)** | **+48.6** |
| **`route` (R1-B/A/C)** | 1184.9 | 1159.2 | 1190.0 | 1226.1 | **1247.6** | **+62.8 (+5.30%, [+47.1,+78.5], p=3.54e-9, 55/9)** | **+88.5 (+7.63%, [+75.3,+101.7], p=7.36e-14, 60/4)** | **+21.5** |
| **`boss` (S5/S6)** | 1411.2 | 1416.2 | 1395.3 | 1393.6 | **1437.9** | **+26.7 (+1.89%, [+6.0,+46.7], p=0.0328, 41/23)** | +21.7 (+1.53%, [-0.8,+45.0], p=0.0599, 40/24) | **+44.3** |

*(Per-scenario on legacy `v29`: `S4 +215.6/+227.3`, `S6 +66.3/+45.4`, `R1-A +132.4 (+12.19%, 60/4)/+127.1`, `R1-C +43.4/+65.2`, `R1-B +12.4/+73.1`.)*

### B. Calibrated Turtle 1.18.1 `v30_B` (`Conf-1` Heuristic `O1..O5` vs `Conf-2` 4 Distilled Split-A Guards, 64 Fresh Holdout Seeds)
| Exp & Panel | `L1 Cat` | `L2 Contra` | `L8 M1` | Pure `P2_mo_v2_cat` (vs Cat) | `P2_full_cat` (vs Cat / vs Contra) | `P2_full_hysteresis` (vs Cat / vs Contra) |
|---|---:|---:|---:|---|---|---|
| **Conf-1 `equal_6`** | 1655.1 | 1654.9 | 1683.7 | 1672.6 (**+17.5**, p=0.0037, 44/20) | **1710.0** (**+54.9/+3.31%**, CI [+37.0,+73.1], p=1.88e-6, 51/13 / **+55.1/+3.33%**) | **1705.3** (**+50.2/+3.03%**, 50/14 / **+50.4/+3.04%**, p=2e-8, 54/10) |
| **Conf-1 `equal_5`** | 1681.5 | 1687.2 | 1710.4 | 1701.7 (**+20.2**, p=0.0081, 43/21) | **1746.3** (**+64.8/+3.86%**, 51/13 / **+59.1/+3.50%**) | **1734.7** (+53.2/+3.16% / +47.5/+2.81%) |
| **Conf-1 `ex_S4`** | 1337.0 | 1324.1 | 1347.8 | 1353.6 (+16.5 / +29.4) | **1391.0** (**+54.0/+4.04%**, p=2.44e-5 / **+66.9/+5.05%**, p=4.57e-7) | **1386.3** (+49.3/+3.69% / +62.2/+4.70%, p=5.6e-10) |
| **Conf-1 `route`** | 1334.9 | 1307.9 | 1383.4 | 1357.0 (**+22.1**, 50/14 / +49.1) | **1396.0** (**+61.0/+4.57%**, 57/7 / **+88.1/+6.73%**, 63/1!) | **1403.0** (**+68.1/+5.10%**, 58/6 / **+95.1/+7.27%**, 61/3!) |
| **Conf-2 `equal_6`** | 1655.1 | 1654.9 | 1683.7 | **1681.7** (**+26.6/+1.61%**, p=4.57e-7, 52/12!) | **1698.0** (**+42.9/+2.59%**, p=2.27e-4, 47/17 / **+43.1/+2.61%**) | 1669.6 (+14.5 / +14.7) |
| **Conf-2 `S4` & `S5`** | 3059.3 / 1189.7 | 3139.6 / 1179.0 | 3160.9 / 1176.6 | S5: **1202.3** (**+12.6, 56/8, p=5.56e-10!**) | **S4: 3290.4 (+231.1/+150.8)** · **S5: 1202.3 (+12.6/+23.3, 56/8!)** | S4: 3220.4 (+161.1/+80.8) |

### C. All 4 Holdout Sensitivities (`16` Fresh Split-C Seeds `3046120101..3046120116`, `100% Gate 1 PASS`)
1. **`Sens-1` (`v30_full` Cross-Faction Kings+Might+SoE + Shieldrender 55131)**:
   - Closes S6 sim-to-real to **`1,968.9 DPS`** (`~159.5k` dmg vs Chronicle `~168k`, up from M1's `112k`!).
   - **`equal_6`**: `P2_full_cat = 1930.8` (**`+62.2/+3.33%` vs Cat, `+62.0/+3.32%` vs Contra `p=0.021`**); **`route`**: `P2_full_contra = 1613.0` (**`+114.5/+7.64%` vs Cat, `+120.9/+8.11%` vs Contra, `14/2`**; `P2_full_hysteresis` `15/1`!).
2. **`Sens-2` (`press_ms=100` High-Frequency Press)**:
   - Gains **expand**: `P2_full_cat` **`equal_6 = 1746.7 (+61.4/+3.65%, 15/1, p=0.00052)`**, **`equal_5 = 1784.6 (+69.7/+4.07%, 15/1)`**, **`boss = 1495.6 (+35.1 vs Cat, +92.6 vs L4 ME)`**, `S6 = 1782.0 (+77.1 vs Cat, +190.3 vs L8)`.
3. **`Sens-3` (`historical_entry` Observed Stance `2458` + Historical CDs)**:
   - **`equal_6`**: `P2_full_cat = 1576.3 (+41.2/+2.68% vs Cat, +60.6/+4.00% vs Contra p=0.0042)`; **`ex_S4`**: `+58.6/+4.56%` (`15/1`); **`route`**: `+57.6/+4.33%` (`15/1`) vs Cat / `+78.7/+6.02%` vs Contra.
4. **`Sens-4` (`allow_1t_precast=True` on `S6` & `R1-C`)**:
   - `S6`: `FullCon = 1749.1 (+85.5 vs Cat, +32.9 vs Contra, +141.9 vs L8)`; `R1-C`: `FullCat = 1562.4 (+54.5 vs Cat, +69.2 vs Contra)` — **`+49.5 DPS` pure gain on `R1-C` from 20s keep-1T-charge Sweeping pre-cast!**

---

## 3. Key Mechanistic Discoveries & Transparent Limitations

1. **Exact `S5` Physics Closure**: `Conf-2`'s `S5_OPENER_STANCE_FIRST` dropped native v30 `lost_to_stance` rage from **`75 -> 10`** (65 rage saved!), turning `S5` from `-12.8` (`Conf-1`) into **`1202.3 (+12.6 vs Cat, 56/8, p=5.56e-10; +23.3 vs Contra)`**.
2. **`Conf-1` vs `Conf-2` Complementarity**: `Conf-1` (heuristic `O1..O5`) beats all baselines across `S6/R1-B/R1-A/R1-C`, whereas `Conf-2` (4 distilled Split-A guards from `contra` rollouts) crushes `S4` (`+231.1`) and `S5` (`56/8`) while under-firing on 2–5 target waves (`O3` guard `melee >= 8` too narrow; `O2_SKIP` without proactive Slam admission hurt `S6`/`R1-C`).
3. **Why `Cat` Base Outperformed `Contra` Base in `v30_B`**: Fixing Boss auto-Sunder, real 500ms S6 background, physical immunity, and 20s Sweeping Strikes flipped `L1 Cat` ahead of `L2 Contra` on 4/6 scenarios (`ex_S4 +12.9`, `route +27.0`), and `P2_full_cat` carries that advantage cleanly (`1710.0` `equal_6` on `v30_B`, `1671.7` `equal_5` on `v29`).
4. **Honest `+6%/+10%` Simultaneous Shortfall Status**: Individual route/cleave encounters exceed `+6%..+12%`, while pure 1T Boss `S5` has a realistic ceiling of `~+1.1%..+2.0%` (`56/8` wins) because both experts already saturate 1T GCDs; simultaneous worst-cell `+6%` remains negative on `S4`/`S5`.

---

## 4. Specific Questions for Constructive Tier-W Review (`6.3 Astra Pro` max)

1. **Milestone 2 Gate Verdict**: Given `16,192` zero-leakage Split C holdout runs (`100% Gate 1 PASS`, `0` invalids, Tier-L `PASS / P0=0`), strong additive Layer 1 + Layer 2 gains across `v29`, `v30_B`, `v30_full`, `100ms`, `historical_entry`, and `precast`, do you **PASS Milestone 2** and approve advancing to **Phase 3 (Lua `PolicyBrain` compilation + lightweight `addon/Runtime.lua` Shadow upgrade + Track B DW sanity check)**?
2. **Phase 3 Policy Synthesis (`Conf-1` + `Conf-2`)**: Should Phase 3 compile **one unified Track A Lua `PolicyBrain` card** synthesizing:
   - Base expert = `Cat (WarriorEvil)` (or optional toggle `Cat` / `Hysteresis`),
   - Layer 1 `M_O v2.1` causal gates (`S5_OPENER_STANCE_FIRST` on 1T Bosses + `UNIVERSAL_TRACK_A_V2` / `ROUTE_OPPORTUNITY_COST` on multi-wave/cleave + opt-in `allow_1t_precast`),
   - Layer 2 micro options (`O1/O2/O3/O3_WW_FIRST/O4/O5` from `Conf-1` plus the `melee >= 8` high-density `O3` priority from `Conf-2`, dropping `O2_SKIP` standalone),
   and validate that exact synthesized Lua-compiled policy on a fresh untouched Split D holdout before in-game live Shadow testing?
3. **Blind Spots for Phase 3 Lua Deployment (`addon/Runtime.lua` + Cat2 Card)**: What are the highest-leverage pitfalls in WoW 1.12 / Turtle 1.18.1 Lua APIs (e.g., `nearbyEnemies` accuracy / melee range proxy, `target_max_hp` vs `Boss` detection, swing timer / Slam cast state lag, `known/age` stale-state fallback to pure `DELEGATE`, 172-slot action-bar cache invalidation) that we MUST harden in Phase 3?
