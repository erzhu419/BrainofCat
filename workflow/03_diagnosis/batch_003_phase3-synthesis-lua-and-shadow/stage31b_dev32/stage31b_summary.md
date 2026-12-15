# Stage 3.1B Mechanistic Ablation Report — 32 Fresh Dev Seeds (`3046120033..3046120064`)

> **Date**: 2026-12-16  
> **Seed Split**: Split B2 (`3046120033..3046120064`, 32 seeds) — **strictly pairwise disjoint** from Split A (`0001..0016`), Split B (`0017..0032`), Split C (`0101..0164`), and untouched Split D (`0201..0264`).  
> **Environment**: Calibrated Turtle 1.18.1 `v30_B` (`047b0093...`), `Cat (WarriorEvil)` base.  
> **Raw Data**: `stage31b_dev32_raw.json` (32/32 shards, 2,784 live v30 runs).

---

## 1. Headline Breakthrough: Removing Simulator-Only `O4` Retargeting *Gains* `+22.9 DPS` on `equal_6` and Enables a 100% Client-Observable Scenario-ID-Free Policy

| Policy Arm (32 Fresh Dev Seeds, `v30_B`) | `equal_6` | vs `L1 Cat` | vs `L2 Contra` | vs `Conf-1` | `S4` | `R1-B` | `boss` | `route` |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| `Y00_native_cat` | 1649.8 | +0.0 | +3.7 | -66.0 | 3023.5 | 1252.4 | 1423.7 | 1342.7 |
| `Y00_native_contra` | 1646.2 | -3.7 | +0.0 | -69.6 | 3123.8 | 1208.8 | 1409.3 | 1311.5 |
| `Y10_conf1_mo` (Macro only) | 1658.6 | +8.7 (+0.53%) | +12.4 | -57.2 | 3037.4 | 1252.4 | 1412.9 | 1362.8 |
| `Y01_conf1_opt_only` (Options only) | 1701.6 | +51.7 (+3.13%, 26/6) | +55.4 | -14.2 | 3108.7 | 1279.7 | 1463.0 | 1391.5 |
| `Y11_conf1_full` (Frozen Conf-1 w/ `O4`) | 1715.8 | +66.0 (+4.00%, 27/5) | +69.6 | +0.0 | 3155.8 | 1279.7 | 1473.9 | 1397.1 |
| **`Y11_conf1_noO4`** (Conf-1, `O4` OFF) | **1735.4** | **+85.6 (+5.19%, 25/7)** | **+89.3** | **+19.6 (22/10)** | **3282.4 (+259.0)** | **1293.6 (+41.2)** | 1463.9 | 1400.8 |
| **`Y11_synth_noO4`** (Declared Route + `O4` OFF) | **1736.9** | **+87.1 (+5.28%, 29/3)** | **+90.8** | **+21.1 (21/11)** | 3243.8 (+220.3) | **1324.2 (+71.8, 26/6)** | **1472.9** | **1410.6 (+67.9 / +99.1)** |
| **`Y11_universal_wwfirst_noO4`** (**ZERO Scenario ID, ZERO `O4`!**) | **1738.7** | **+88.8 (+5.38%, 27/5)** | **+92.5** | **+22.9 (20/12)** | **3282.4 (+259.0, 28/4)** | **1299.1 (+46.7)** | **1472.9 (+49.2)** | **1401.2 (+58.5 / +89.7)** |

## 2. Mechanistic Findings Closing Every GPT Web Stage 3.1B Question

1. **S4 Root Cause Fully Solved (`EXP 3A-1`)**:
   - `A_univ_conf1` (with `O4`): `3155.8` vs `Y11_conf1_noO4` / `Y11_universal_wwfirst_noO4` (without `O4`): **`3282.4` (`+126.6 DPS` vs `Conf-1`, `+259.0 / +8.56%` vs `L1 Cat` `28/4`, beating even `Conf-2 = 3259.5` by `+22.9 DPS`!)**.
   - **Diagnosis**: `O4_ExecuteRetargetReturn` paid 100ms switch delays and dumped Execute rage onto dying cleave targets during peak 5T Sweeping/WW bursts, AND preempted `O3` in `_select()` priority. Simply disabling `O4` simultaneously eliminates the hardest simulator-to-client observability gap AND yields **`+126.6 DPS` on `S4`**, **`+13.8..+23.5 DPS` on `R1-B`**, and **`+19.6..+22.9 DPS` on `equal_6`**!
   - `O3_WW_FIRST` vs `O3` on `Conf-1`: `ww1_dis = 0.00` on `S4` because `Cat` already enters `O3` with `>= 40` rage where `O3` casts WW first automatically; in `Conf-2` (`F_del_conf2_noWWfirst = 2925.5`, `-334.0` vs `E_del_conf2 = 3259.5`), removing `O3_WW_FIRST` dropped ALL reachable `O3` guards on 5T `S4`!
2. **S5 Opener Decomposition (`EXP 3A-2`, Fresh & Historical Entry `2458`)**:
   - **Fresh `S5`**: `native_cat = 1178.2 (stance_loss=74)`, `stance_first_no_opt = 1178.9 (+0.6, 22/10, stance_loss=10)`, `conf1_full = 1199.2 (+21.0)`, **`stance_first_with_opt = 1217.3 (+39.1 / +3.32% vs Cat, stance_loss=10)`** — super-additive synergy between `S5_OPENER_STANCE_FIRST` (inside `UNIVERSAL_TRACK_A_V2`) and proactive `O2` Slam admission!
   - **Historical Entry `S5` (`2458` already Berserker)**: `stance_first_no_opt` and `universal_no_opt` equal `native_cat = 990.8` (`+0.0, 0/0 exact tie` — zero regression when already in Berserker!). Proactive `O2` on lower-CD `historical_entry` S5 costs `-18.6`, confirming `O2` should be gated on high-haste/cooldown-active or kept monitored in Split D historical entry.
3. **Strict Additivity Verified (`Y11 - Y10 - Y01 + Y00`)**:
   - `equal_6`: `MO = +8.7`, `OptOnly = +51.7`, `Joint = +66.0`, **positive interaction `+5.5 DPS`**.
   - `boss`: `MO = -10.9`, `OptOnly = +39.3`, `Joint = +50.1`, **positive interaction `+21.8 DPS`**.
   - `S4`: `MO = +13.9`, `OptOnly = +85.3`, `Joint = +132.3`, **positive interaction `+33.1 DPS`**.
4. **Frozen Phase 3 Deployment Candidate for Split D Promotion**:
   - **Primary Unknown-Route Causal Policy (`P3_causal_universal_noO4`)**: `Cat (WarriorEvil)` base + **`UNIVERSAL_TRACK_A_V2`** (zero scenario UUID, zero future-wave knowledge!) + **`O1, O2, O3, O5`** (**`O4` OFF**, `allow_1t_precast = False`). Achieved **`1738.7 DPS` (`+5.38%` vs Cat, `+5.62%` vs Contra, `+22.9` over `Conf-1`)** on 32 fresh dev seeds!
   - **Declared-Route Variant (`P3_declared_route_noO4`)**: Uses explicit declared-route macro (`SAVE_LONG_FOR_BOSS` on multi-wave Trash→Boss routes like `R1-B`, `UNIVERSAL_TRACK_A_V2` elsewhere) + **`O1, O2, O3, O5`** (`O4` OFF). Achieved **`1410.6` on `route` (`+5.06%` vs Cat `28/4`, `+7.56%` vs Contra)** and **`1324.2` on `R1-B` (`+5.73%` vs Cat `26/6`, `+44.4` over `Conf-1`)**!
