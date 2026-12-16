# Stage 3.4 paired Lua B2 replay

Fresh v30_B loads for 16 paired B2 seeds (3046120033–3046120048), 48 scenario/seed pairs and 288 scored runs. Every pair passed Gate 1 and all runs cleared with zero technical invalids. Cat, frozen Conf-1 and native P3 reproduced every archived Stage 3.1B damage, duration and DPS value in this sample. B2 is a development split. Split D was left untouched.

## Mean DPS and paired differences

All differences are row minus reference, averaged over common seeds. P3 uses native pacing in the penultimate column. The last column compares to Python P3 at the same pacing as the row. The JSON stores unrounded values and per-seed action hashes.

| Scenario | Arm | Mean DPS | Δ Cat | Δ Conf-1 | Δ P3 | Δ P3 same pace |
|---|---|---:|---:|---:|---:|---:|
| S4 | `L1_native_cat` | 3000.102943 | +0.000000 | -166.971448 | -341.697741 | -341.697741 |
| S4 | `Conf1_frozen_cat` | 3167.074391 | +166.971448 | +0.000000 | -174.726294 | -174.726294 |
| S4 | `P3_causal_universal_noO4` | 3341.800684 | +341.697741 | +174.726294 | +0.000000 | +0.000000 |
| S4 | `P3_causal_universal_noO4_one` | 3498.129551 | +498.026608 | +331.055160 | +156.328866 | +0.000000 |
| S4 | `GeneratedTrackAPolicyV1.lua` | 3341.800684 | +341.697741 | +174.726294 | +0.000000 | +0.000000 |
| S4 | `GeneratedTrackAPolicyV1.lua_one` | 3498.129551 | +498.026608 | +331.055160 | +156.328866 | +0.000000 |
| S5 | `L1_native_cat` | 1160.387708 | +0.000000 | -45.928072 | -35.814666 | -35.814666 |
| S5 | `Conf1_frozen_cat` | 1206.315780 | +45.928072 | +0.000000 | +10.113406 | +10.113406 |
| S5 | `P3_causal_universal_noO4` | 1196.202374 | +35.814666 | -10.113406 | +0.000000 | +0.000000 |
| S5 | `P3_causal_universal_noO4_one` | 1161.121483 | +0.733776 | -45.194297 | -35.080891 | +0.000000 |
| S5 | `GeneratedTrackAPolicyV1.lua` | 1196.202374 | +35.814666 | -10.113406 | +0.000000 | +0.000000 |
| S5 | `GeneratedTrackAPolicyV1.lua_one` | 1161.121483 | +0.733776 | -45.194297 | -35.080891 | +0.000000 |
| R1-B | `L1_native_cat` | 1263.171736 | +0.000000 | -15.753087 | -55.994301 | -55.994301 |
| R1-B | `Conf1_frozen_cat` | 1278.924823 | +15.753087 | +0.000000 | -40.241214 | -40.241214 |
| R1-B | `P3_causal_universal_noO4` | 1319.166037 | +55.994301 | +40.241214 | +0.000000 | +0.000000 |
| R1-B | `P3_causal_universal_noO4_one` | 1272.268687 | +9.096951 | -6.656136 | -46.897350 | +0.000000 |
| R1-B | `GeneratedTrackAPolicyV1.lua` | 1319.166037 | +55.994301 | +40.241214 | +0.000000 | +0.000000 |
| R1-B | `GeneratedTrackAPolicyV1.lua_one` | 1272.268687 | +9.096951 | -6.656136 | -46.897350 | +0.000000 |

## First different action and pacing effect

Policy comparisons subtract Python from Lua. Pacing comparisons subtract native pacing from one submission per press. The first example follows seed order, then chronological wave and zero-based substep. Identical traces require every accepted timestamp, key and target to match. The JSON also records first input and option memory differences per wave.

| Scenario | Comparison | Δ DPS | Identical traces | Seed / wave / ms / substep | Left → right |
|---|---|---:|---:|---|---|
| S4 | `policy_native_pace` | +0.000000 | 16/16 | — | — |
| S4 | `policy_one_per_press` | +0.000000 | 16/16 | — | — |
| S4 | `python_pacing` | +156.328866 | 0/16 | 3046120033 / 0 / 0 / 1 | item.juju_flurry → no substep |
| S4 | `lua_pacing` | +156.328866 | 0/16 | 3046120033 / 0 / 0 / 1 | item.juju_flurry → no substep |
| S5 | `policy_native_pace` | +0.000000 | 16/16 | — | — |
| S5 | `policy_one_per_press` | +0.000000 | 16/16 | — | — |
| S5 | `python_pacing` | -35.080891 | 0/16 | 3046120033 / 0 / 0 / 1 | item.juju_flurry → no substep |
| S5 | `lua_pacing` | -35.080891 | 0/16 | 3046120033 / 0 / 0 / 1 | item.juju_flurry → no substep |
| R1-B | `policy_native_pace` | +0.000000 | 16/16 | — | — |
| R1-B | `policy_one_per_press` | +0.000000 | 16/16 | — | — |
| R1-B | `python_pacing` | -46.897350 | 0/16 | 3046120033 / 0 / 0 / 1 | item.juju_flurry → no substep |
| R1-B | `lua_pacing` | -46.897350 | 0/16 | 3046120033 / 0 / 0 / 1 | item.juju_flurry → no substep |

The first eight seeds matched 48/48 complete action traces at equal pacing. Across all 16 seeds, 96/96 action traces and 96/96 paired DPS values matched exactly.

## What changed the first decision

No policy action differences were observed under matched pacing.

## Method and scope

- All arms use the frozen Cat profile, fresh 35 rage, 250 ms presses and 50 ms environment ticks. Conf-1 retains its historical options including O4. P3 and Lua disable O4 and 1T precast. The selected P3 arm uses the native universal macro, O5/O3/O1/O2 and the 115200 HP WW-first tie break.
- The native loop can repeat after off-GCD actions. Both `_one` lanes return after one accepted submission including queues, controls and stance changes. Each lane drives its own v30 world. Shared seeds do not force common state after a decision differs.
- Lua 5.0.3 loads the exact addon file with `dofile`. Its own Resolve, Reconcile and Commit methods control each decision. The bridge supplies observed activation receipts and actual result times. Resource commits require a native cooldown start and stock must agree after every acceptance.
- The adapter supplies complete native observations, same-target HP loss projections and wave TTK from causal OptionMemory. Both P3 and Lua receive the phase 2 runner’s explicit hasNextWave bit. Both see the visible boss flag independently from target classification. Lua receives no scenario names or future timings. The declared save mode is off.
- This replay measures the generated controller under simulated press pacing. It excludes the game client, Cat2 traversal, target detection errors and extra client event latency. Option memory strings record active variant, phase and last exit time. Empty phases in Python can correspond to named phases in Lua.

## Reproduction

Run `python3 scripts/verify_phase3_lua_b2_replay.py --seeds 16` from `o2o-dps` with the sibling addon, archived reference files, pinned bridge and `/tmp/boc-lua/bin/lua` available.

- Generated Lua SHA-256 `f7aa05b5de153f7b7e1da761fd5e972dbe0bc5e9ab22e03ff97db0698fc4eba4`
- v30 SHA-256 `047b00939fb29d30060f1652c6de81272e15398717d7979ad7632b5498f683dc`
- Policy hash `8846e94ab61311a5a80ecb12575fa1b6a78d64f6b272d3d037715ed1c1c46305`
- Runtime.lua SHA-256 (checkout only) `70b4ccd9b2109a54fec0421936ec6934681ba12531c00aa925e6df641b784100`
- TrackAPolicyBrainV1.lua SHA-256 (checkout only) `6a59a51e67d160bb2e9fca1bf08f2a7d5cdccac52c316b5f4cbec753d77070f4`
- The JSON records the Lua executable, adapter, compiler, policy and native reference hashes.
