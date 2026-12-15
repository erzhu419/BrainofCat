# Read-Only Scout 3: Dec 2026 Live UTK Data Mining for Concrete MVP Scenarios (`S4`, `S5`, `S6`, `R1-A`, `R1-B`) & Expert-Phase `M_E`

You are running in **strict read-only sandbox** as Scout 3 for `BrainOfCat / O2O-DPS` Phase 0.
Do NOT modify any workspace files. You may run read-only Python one-liners (via stdin or `python3 -c`) to inspect the freshly ingested Chronicle data and existing route/wave builders.

## Workspace Root
`/mnt/d/WOW/Interface/AddOns/BrainOfCat`

## Data & Code to Inspect
1. Fresh Dec 2026 ingestion manifest:
   `o2o-dps/offline_data/chronicle_raw/external_api/v1/manifests/562738d3767a6fff98aa677fd8f05fb13d7a18e4b69ba6035668e3efb6f63716.json`
2. Snapshot metadata:
   `o2o-dps/offline_data/chronicle_raw/external_api/v1/snapshots_20261215/` (`selected_top_raids_20261215.json`, `ingest_result_20261215.json`, `leaderboards_utk_warrior_fury_top100.json`, `leaderboards_utk_warrior_by_encounter.json`).
3. Existing Chronicle decoding & scenario/wave builders:
   - `o2o-dps/o2o_dps/chronicle_external_state_event_normalizer_v1.py` (`decode_event_stream`)
   - `o2o-dps/o2o_dps/offline_route_wave_inventory_v1.py`
   - `o2o-dps/o2o_dps/offline_route_native_case_v1.py`
   - `o2o-dps/scripts/development_offline_route_d15_scenarios_v1.py`

## Concrete Deliverables Required
Run read-only Python analysis over the newly ingested 10 Oct–Dec 2026 UTK raids (especially SR#01 `5e4996ee-a540-4cf9-926f-cda72c71d071` and other top raids with strong `21/30/0` 2H Fury warriors) to lock exact, verified specifications for our 4 MVP scenario groups:

1. **Concrete Focal Actor(s) (`21/30/0` 2H 邪修狂暴战)**:
   - Pick 1 primary focal `21/30/0` warrior (and 1 backup/secondary from another raid for cross-actor validation) with complete gear, talents, race, buffs, and top-tier DPS across both Trash and Bosses.
   - Report exact `raid_id`, `player_name`, `player_guid`, `race`, `talents_code` (`21/30/0`), **complete equipped item IDs by slot** (weapon, armor, trinkets — note any Boss vs Trash trinket swaps!), and observed raid buff/consume/debuff signature.
2. **Exact MVP Scenario Definitions (All Anchored to Real Dec 2026 Raid Logs)**:
   - **`S4` (Long 3–5T Trash Pull, ~15–30s)**: Exact `raid_id`, time window (`start_ms`..`end_ms`), mob NPC IDs/names/counts/HP/arrival offsets, focal warrior observed damage & cast timeline, Sweeping/WW/Cleave/Execute breakdown.
   - **`S5` (Steady 60–90s Boss, e.g. Rupturan or Mephistroth or Incantagos)**: Exact `raid_id`, encounter name, duration, boss HP/armor/level, raid DPS trajectory, armor debuff ramp (Sunder/FF/CoR), focal warrior observed DPS & skill breakdown (Slam, Melee, Execute, WW, HS, procs).
   - **`S6` (Phase-Window / Cleave / Movement-Window Boss, e.g. Gnarlmoon / Ley-Watcher Incantagos / Echo of Medivh / Chess / Anomalus)**: Exact `raid_id`, encounter name, duration, add/phase timing windows, focal warrior observed DPS & skill/CD usage.
   - **`R1-A` & `R1-B` (Two Real Continuous 4–6 Wave Routes Ending in a Boss)**: Exact `raid_id`, contiguous wave sequence (Trash waves -> Boss), exact inter-wave rest/travel gaps (`ms`), mob counts & HP per wave, total route duration (~2–4 min), and observed long-CD (`Death Wish`, `Recklessness`, `Sweeping Strikes`, Trinkets, `Mighty Rage Potion`, `Goblin Sapper Charge`) usage across the route.
3. **Extracted Expert-Phase (`M_E`) Cooldown Schedules**:
   - For each of `S4`, `S5`, `S6`, `R1-A`, `R1-B`, extract the exact empirical **Expert-Phase (`M_E`)** cooldown/trinket/potion/Sapper firing times (relative to pull start & Boss phase) from the top `21/30/0` warriors in those encounters.
4. **Schema Compatibility Check**:
   - Explain concisely how these Dec 2026 scenarios map onto existing `o2o-dps` route/wave/case builders (`offline_route_native_case_v1.py`, `offline_route_wave_inventory_v1.py`, `continuous_route_replay_v1.py`, `exact_historical_fury_wowsims_request_v1.py`), highlighting any schema mismatches to handle in Phase 0.2.

## Output Format
Clean structured JSON-ready tables + exact IDs/timestamps/item IDs so Phase 0.2 Codex can turn them directly into frozen scenario fixtures without guessing.
