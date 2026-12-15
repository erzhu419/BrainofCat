# Scout 3 — December 2026 UTK empirical MVP fixtures

**Recommendation:** Freeze the following five scenarios for Phase 0.2. All five come from actual December raids, with two independently verified `21/30/0` two-handed Fury warriors.

| Scenario | Raid | Encounter or route | Duration | Focal actor | Observed damage |
|---|---|---|---:|---|---:|
| `S4` | SR#01 | Manascale Dragon Guard, 5T | 21.437s | Narcissly | 46,551 |
| `S5` | SR#02 | Anomalus, 1T | 64.788s | 姬塔狂暴战 | 89,271 |
| `S6` | SR#01 | Ley-Watcher Incantagos | 79.806s | Narcissly | 165,467 |
| `R1-A` | SR#01 | Four trash pulls → Echo of Medivh | 175.773s | Narcissly | 232,763 |
| `R1-B` | SR#02 | Five trash pulls → Incantagos | 157.934s | 姬塔狂暴战 | 201,996 |

All four selected boss damage totals reconcile exactly with Chronicle ranking records.

**Two important limitations for fixture construction**

- Chronicle does not provide verified NPC maximum HP, base armor or level in these ingested streams. I extracted death-truncated damage-balance HP estimates following the existing project methodology. Unknown values remain explicitly unknown.
- Both focal builds currently fail the historical Fury request builder because it requires Bloodthirst. This affects the entire observed `21/30/0` cohort.

No workspace files were created or modified.

---

## 1. Data provenance and verification

### Ingestion

```json
{
  "manifest_sha256": "562738d3767a6fff98aa677fd8f05fb13d7a18e4b69ba6035668e3efb6f63716",
  "snapshot_date": "2026-12-15",
  "instance_count": 10,
  "raw_object_references": 211,
  "unique_object_sha256": 191,
  "all_object_hashes_verified": true,
  "encounter_count": 450,
  "boss_attempt_count": 94,
  "metadata_target_occurrences": 4387,
  "metadata_censored_targets": 198,
  "wow_build": 7272,
  "wow_client": "1.18.1"
}
```

The selected manifest contains one September 23 raid, three October raids, three November raids and three December raids. Nine fall within the requested October–December interval.

I inspected all ten raids' metadata, rankings and combatant snapshots. The detailed event analysis covers 14 selected encounter frames using the project's core and state `decode_event_stream` implementations.

### Selected raid identities

```json
{
  "A": {
    "raid_id": "5e4996ee-a540-4cf9-926f-cda72c71d071",
    "slug": "JL6Zc4yivgxMDeFA",
    "guild": "时光探索者",
    "started_at": "2026-12-12T11:56:45Z",
    "instance_start_ms": 1797076605000,
    "encounters": 39,
    "contamination_label": "NO_KNOWN_RULE_MATCH"
  },
  "B": {
    "raid_id": "05276bfc-a323-4ecd-95ec-0f8bb51fef6d",
    "slug": "hVJlHwxC8TWXtTj_",
    "guild": "南北",
    "started_at": "2026-12-02T13:36:23.376Z",
    "instance_start_ms": 1796218583376,
    "encounters": 40,
    "contamination_label": "POSTFIX_KNOWN_CLEAN"
  }
}
```

### Conventions used below

- `frame` is the zero-based index in `metadata.encounters`.
- Absolute timestamps are Unix epoch milliseconds.
- Encounter-relative times are measured from `encounter.start_time`.
- Route-relative times are measured from the first selected trash pull.
- `START` means `spell_start`. `GO` means `spell_go`.
- Focal damage excludes self-damage from Bloodrage and Sapper.
- `hp_point` follows the existing compact encounter model.

```text
hp_point =
  Σ positive incoming damage after overkill adjustment
  − Σ positive healing received
```

Only events strictly preceding the first observed death, ordered by timestamp and event index, contribute to this estimate. For targets without confirmed deaths, I report observed damage separately and leave `hp_point` null.

---

## 2. Concrete focal actors

### 2.1 Primary and secondary selection

| Field | Primary `N` | Secondary `J` |
|---|---|---|
| Raid | A, SR#01 | B, SR#02 |
| Player | Narcissly | 姬塔狂暴战 |
| GUID | `0x000000000066ADAE` | `0x000000000031704D` |
| Race | Human | Tauren |
| Level | 60 | 60 |
| Talents | 21/30/0 | 21/30/0 |
| Main hand | 55127 | 55127 |
| Offhand | 0 | 0 |
| Main-hand enchant | 1900 | 1900 |
| Trash damage | 617,566 | 696,792 |
| Trash DPS | 1,605.682 | 1,641.616 |
| Nine-boss damage | 1,626,150 | 1,522,535 |
| Nine-boss duration | 899,881 ms | 994,187 ms |
| Weighted boss DPS | 1,807.072 | 1,531.437 |
| Consistent talent snapshots | 39/39 | 40/40 |

Both lead their respective raid's Fury warriors on Trash and duration-weighted boss DPS.

Among 14 December player-raid combinations with complete nine-boss rankings, `21/30/0` and consistently verified two-handed equipment, Narcissly ranks first on weighted boss DPS and second on Trash. 姬塔狂暴战 ranks first on Trash and sixth on weighted boss DPS.

The Fury leaderboard snapshot's Narcissly #1 and 姬塔狂暴战 #6 entries belong to separate October raids. Their December values above come directly from the selected raids' ranking records.

### 2.2 Exact talent and weapon configuration

Both actors have identical raw talent trees.

```json
{
  "talents_code": "21/30/0",
  "talents_summary": [21, 30, 0],
  "talent_trees": [
    "352000023320100000",
    "05055000503110500",
    "0000000000000000000"
  ],
  "talent_layout": "352000023320100000}05055000503110500}0000000000000000000",
  "sweeping_strikes": 1,
  "death_wish": 1,
  "bloodthirst": 0,
  "flurry": 5,
  "main_hand": {
    "item_id": 55127,
    "name": "Shar'tateth, the Shattered Edge",
    "hand_type": "TWO_HAND",
    "weapon_type": "AXE",
    "damage_min": 307,
    "damage_max": 453,
    "speed_seconds": 3.8,
    "enchant_id": 1900
  },
  "off_hand_item_id": 0
}
```

Weapon properties were cross-checked against the local `wowsims-turtle/assets/database/db.json`.

### 2.3 Complete equipped gear

Chronicle slot order is one-based. `0` denotes an observed empty slot.

| Slot | Equipment | N Trash `S4` | N Boss `S6` | J Route `R1-B` | J Boss `S5` |
|---:|---|---:|---:|---:|---:|
| 1 | Head | 55113 | 55113 | 55113 | 55522 |
| 2 | Neck | 47275 | 47275 | 47275 | 47275 |
| 3 | Shoulders | 55108 | 55108 | 55108 | 55523 |
| 4 | Shirt | 0 | 0 | 0 | 0 |
| 5 | Chest | 55513 | 55513 | 55079 | 55524 |
| 6 | Waist | 55357 | 55357 | 55506 | 55506 |
| 7 | Legs | 47273 | 55122 | 47273 | 55525 |
| 8 | Feet | 47274 | 23073 | 47274 | 47274 |
| 9 | Wrists | 47264 | 55356 | 47264 | 47264 |
| 10 | Hands | 21581 | 55125 | 19143 | 19143 |
| 11 | Finger 1 | 47269 | 47269 | 55353 | 55508 |
| 12 | Finger 2 | 23038 | 23038 | 47269 | 47269 |
| 13 | Trinket 1 | 23570 | 23041 | 23041 | 61194 |
| 14 | Trinket 2 | 55131 | 55131 | 55131 | 55131 |
| 15 | Back | 55515 | 55515 | 55515 | 55534 |
| 16 | Main hand | 55127 | 55127 | 55127 | 55127 |
| 17 | Offhand | 0 | 0 | 0 | 0 |
| 18 | Ranged | 55510 | 55510 | 55510 | 55510 |
| 19 | Tabard | 5976 | 5976 | 5976 | 5976 |

Machine-ready equipment and enchant vectors:

```json
{
  "N_trash": {
    "items": [55113,47275,55108,0,55513,55357,47273,47274,47264,21581,47269,23038,23570,55131,55515,55127,0,55510,5976],
    "enchants": [1506,928,2717,0,1891,362,1506,1887,1885,2564,928,928,0,0,93,1900,0,0,0]
  },
  "N_boss": {
    "items": [55113,47275,55108,0,55513,55357,55122,23073,55356,55125,47269,23038,23041,55131,55515,55127,0,55510,5976],
    "enchants": [1506,928,2717,0,1891,362,3016,1887,1885,2564,928,928,0,0,93,1900,0,0,0]
  },
  "J_route": {
    "items": [55113,47275,55108,0,55079,55506,47273,47274,47264,19143,55353,47269,23041,55131,55515,55127,0,55510,5976],
    "enchants": [3016,928,2717,0,928,362,3016,1887,1885,2564,928,928,0,0,93,1900,0,0,0]
  },
  "J_anomalus": {
    "items": [55522,47275,55523,0,55524,55506,55525,47274,47264,19143,55508,47269,61194,55131,55534,55127,0,55510,5976],
    "enchants": [1267,928,2485,0,0,362,1267,1887,1885,2564,1250,928,0,0,1257,1900,0,0,0]
  }
}
```

All selected frames have combatant snapshots at offset zero. Additional snapshots within N11 and J14 confirm unchanged equipment during those encounters.

### 2.4 Exact trinket swaps

| Raid/frame | Encounter | Profile | Slot 13 | Slot 14 |
|---|---|---|---:|---:|
| A11 | S4 | N_trash | 23570 | 55131 |
| A12 | S6 | N_boss | 23041 | 55131 |
| A20 | R1-A W1 | N_trash | 21670 | 55131 |
| A21 | R1-A W2 | N_trash | 21670 | 55131 |
| A22 | R1-A W3 | N_trash | 21670 | 23206 |
| A23 | R1-A W4 | N_trash | 23206 | 55131 |
| A24 | R1-A Boss | N_boss | 23206 | 23041 |
| B10–15 | R1-B all waves | J_route | 23041 | 55131 |
| B23 | S5 | J_anomalus | 61194 | 55131 |

| Item ID | Name | Observed activation/effect |
|---:|---|---|
| 23570 | Jom Gabbar | 29602 |
| 23041 | Slayer's Crest | 28777 |
| 21670 | Badge of the Swarmguard | 26480, proc 26481 |
| 22954 | Kiss of the Spider | 28866 |
| 55131 | Shieldrender Talisman | Passive proc 51145 |
| 23206 | Mark of the Champion | Passive |
| 61194 | The Heart of Dreams | Passive |

**R1-A is the equipment-swap stress test. R1-B is the static-equipment control.**

### 2.5 Observed buff and consume signatures

The following are the positive buff spell IDs present at pull, represented as the intersection across selected frames plus per-frame additions.

```json
{
  "N_common": [3593,10667,11328,11348,12179,16323,17175,17544,17626,19506,20707,21564,21850,24383,24932,25890,25898,25916,28145,36928,52792,57106,57108],
  "N_additions": {
    "11": [2457,11406,12970,17546,20007,24799,25895],
    "12": [2458,11406,24799,25289,25895],
    "20": [2457,18125,25289],
    "21": [2458,12970,18125,20600,25289,26480,26481,51145,51322],
    "22": [2458,10494,18125,20007,25289,26480,26481,51322],
    "23": [2458,12970,17670,18125,25289],
    "24": [2458,17670,18125]
  },
  "J_common": [10667,11328,11348,17038,17175,17537,17626,20765,21564,21850,24383,24799,24932,25890,25895,25898,25916,28145,36928,36931,57108],
  "J_route_common_additions": [11406,17544,17546],
  "J_additions": {
    "10": [2458,12970,16388,25362,41107],
    "11": [2457,12292,12970,51145],
    "12": [2458,12292,12970],
    "13": [2458,20007],
    "14": [2458,20007],
    "15": [2457,25289],
    "23": [2458,25289,25362,41107,51367]
  }
}
```

`J_route_common_additions` applies only to frames B10–15.

Important raid effects include Fortitude `21564`, Gift of the Wild `21850`, Leader of the Pack `24932`, Kings `25898`, Might `25916`, Battle Shout `25289`, Trueshot Aura `19506`, Strength of Earth `25362` and Windfury `51367/51368`.

Important consume evidence:

| Effect | Spell | Item or candidate |
|---|---:|---:|
| Rage of Ages | 10667 | 8410 |
| Agility | 11328 | 8949 |
| Greater Armor | 11348 | 13445 |
| Demonslaying | 11406 | 9224 |
| Juju Power | 16323 | 12451 |
| Winterfall Firewater | 17038 | 12820 |
| Brute Force | 17537 | 13453 |
| Titans | 17626 | 13510 |
| Blessed Sunfruit | 18125 | 13810 |
| Swiftness of Zanza | 24383 | 20081 |
| Emerald Mongoose | 36928 | 47410 |
| Arcane Giant | 36931 | 47412 |
| Blackroot Brew | 52792 | 42014 |
| Medivh's Merlot | 57106 | 61174 |

Some item identities are effect-derived candidates. Well Fed `24799` has multiple candidate items and should remain unresolved.

Pull-state carryover matters. A21 has four Badge insight stacks, A22 has six, and B11/B12 both begin with five Sweeping Strikes charges.

---

## 3. S4 — Long five-target trash

### 3.1 Fixture identity

```json
{
  "scenario_id": "S4",
  "raid_id": "5e4996ee-a540-4cf9-926f-cda72c71d071",
  "encounter_id": "13c574ff-ba71-4fb9-bcee-8ab900cc524f",
  "frame": 11,
  "name": "Manascale Dragon Guard",
  "start_ms": 1797076948024,
  "end_ms": 1797076969461,
  "duration_ms": 21437,
  "focal_guid": "0x000000000066ADAE",
  "gear_profile": "N_trash",
  "target_count": 5,
  "total_hp_point": 1035280,
  "focal_damage": 46551,
  "focal_dps": 2171.526
}
```

### 3.2 Target inventory

| NPC | Name | GUID | Arrival ms | Slain ms | HP point | Focal damage |
|---:|---|---|---:|---:|---:|---:|
| 61942 | 魔鳞护龙者 | `0xF13000F1F6276BB2` | 0 | 19436 | 196682 | 22907 |
| 61942 | 魔鳞护龙者 | `0xF13000F1F6276BB1` | 253 | 20012 | 198823 | 10119 |
| 61940 | 魔鳞巨龙 | `0xF13000F1F4276BAE` | 503 | 15671 | 373728 | 3840 |
| 61943 | 魔鳞抑法者 | `0xF13000F1F7276BAF` | 1285 | 20773 | 139704 | 3707 |
| 61944 | 魔鳞织法者 | `0xF13000F1F8276BB0` | 1693 | 21437 | 126343 | 5978 |

All five have independently corroborated slain events. An additional 1,440 damage against B2 after its death marker is excluded from HP estimation.

The pull reaches five simultaneously active targets at `+1693 ms` and maintains all five until `+15671 ms`.

### 3.3 Focal damage breakdown

| Skill | Damage spell | Positive events | Damage | Share |
|---|---:|---:|---:|---:|
| Cleave | 20569 | 6 | 11423 | 24.5% |
| Whirlwind | 1680 | 7 | 9794 | 21.0% |
| Melee | 6603 | 7 | 9414 | 20.2% |
| Sweeping Strikes | 12723 | 5 | 7823 | 16.8% |
| Execute | 20647 | 3 | 2645 | 5.7% |
| Deep Wound | 12721 | 7 | 2113 | 4.5% |
| Goblin Sapper Charge | 13241 | 4 | 2092 | 4.5% |
| Slam | 45961 | 1 | 1247 | 2.7% |

There were three Slam casts, two of which recorded zero damage. Two Whirlwinds generated eight damage rows, including one zero.

### 3.4 Complete controllable cast timeline

Each row is `[spell_id, start_ms, go_ms, target_guid_suffix]`.

```json
[
  [2458,2019,2020,null],
  [25289,2916,2918,null],
  [2457,3167,3174,null],
  [13241,3437,3439,null],
  [12292,3579,3582,null],
  [2458,4347,4374,null],
  [2687,5111,5120,null],
  [1680,5971,5974,null],
  [20569,6112,9379,"6BB2"],
  [45961,7531,9378,"6BB2"],
  [29602,9503,9506,null],
  [45961,9736,11429,"6BB2"],
  [20569,11589,12278,"6BB2"],
  [45961,12536,14250,"6BB2"],
  [1680,14379,14381,null],
  [20569,14494,15194,"6BB2"],
  [20662,17360,17392,"6BB2"],
  [20662,19012,19018,"6BB2"],
  [20662,21244,21285,"6BB0"]
]
```

The Sweeping damage events are particularly useful for simulator validation.

```json
{
  "sweeping_activation_ms": 3582,
  "sweeping_damage": [
    [4957,"6BB0",628],
    [5974,"6BB0",753],
    [5975,"6BB2",1161],
    [5976,"6BB2",2669],
    [5977,"6BAF",2612]
  ],
  "windfury_extra_attack_ms": [5975,18059,21286],
  "invoked_silence_52386_added_ms": 11750
}
```

The observed pattern is stance change → Sapper → Sweeping → Berserker Stance → Bloodrage → Whirlwind, with all five Sweeping copies consumed within approximately 2.4 seconds of activation.

---

## 4. S5 — Steady single-target boss

I selected Anomalus because the December 2 kill falls inside the requested duration and has exactly one metadata hostile. SR#01's Anomalus kill is 59.208 seconds, slightly below the requested range.

### 4.1 Fixture identity

```json
{
  "scenario_id": "S5",
  "raid_id": "05276bfc-a323-4ecd-95ec-0f8bb51fef6d",
  "encounter_id": "3b1778d7-f55d-4177-a75e-1efda4370199",
  "frame": 23,
  "name": "Anomalus",
  "start_ms": 1796219287100,
  "end_ms": 1796219351888,
  "duration_ms": 64788,
  "focal_guid": "0x000000000031704D",
  "gear_profile": "J_anomalus",
  "boss": {
    "npc_id": 61951,
    "name": "阿诺玛鲁斯",
    "guid": "0xF13000F1FF276A34",
    "arrival_ms": 0,
    "slain_ms": 64788,
    "hp_point": 2521136,
    "observed_max_hp": null,
    "observed_base_armor": null,
    "observed_level": null
  },
  "raid_dps": 38913.626,
  "focal_damage": 89271,
  "focal_dps": 1377.894,
  "focal_parse": 91
}
```

The local boss smoke-test convention uses level `63` and selected armor `1721`, with sensitivity grid `[0,1721,1961,2861,3761,4211]`. These are existing simulation hypotheses. Anomalus' actual armor and level remain unverified.

### 4.2 Raid damage trajectory

Each row is `[start_ms, end_ms, raid_damage, focal_damage, raid_dps]`.

```json
[
  [0,5000,42367,588,8473.40],
  [5000,10000,180912,5849,36182.40],
  [10000,15000,190338,9370,38067.60],
  [15000,20000,233257,10960,46651.40],
  [20000,25000,241799,5476,48359.80],
  [25000,30000,214153,9178,42830.60],
  [30000,35000,190885,6628,38177.00],
  [35000,40000,222863,5748,44572.60],
  [40000,45000,195789,4848,39157.80],
  [45000,50000,189606,8276,37921.20],
  [50000,55000,221153,5677,44230.60],
  [55000,60000,196797,6872,39359.40],
  [60000,64788,201217,9801,42025.27]
]
```

The damage-derived 20% remaining-health threshold occurs at `+52490 ms`. The first focal Execute fires at `+54745 ms`.

For a leave-one-out background, subtract the focal damage column before replaying the candidate.

### 4.3 Observed armor debuff ramp

| Offset ms | Spell | Event |
|---:|---:|---|
| 2010 | 17392 | Faerie Fire (Feral) applied |
| 2375 | 11597 | Sunder 1 |
| 3019 | 51144 | Shattered Armor applied |
| 3079 | 11597 | Sunder 2 |
| 4082 | 11717 | Curse of Recklessness applied |
| 4989 | 11597 | Sunder 3 |
| 8023 | 11597 | Sunder 4 |
| 11302 | 11597 | Sunder removed |
| 11303 | 11198 | Expose Armor applied |
| 28959 | 51144 | Shattered Armor removed |
| 28960 | 51144 | Shattered Armor reapplied |
| 41322 | 11198 | Expose Armor removed |
| 43555 | 11597 | Sunder 1 |
| 44898 | 11597 | Sunder 2 |
| 46424 | 11597 | Sunder 3 |
| 46510 | 11597 | Sunder 4 |
| 51064 | 11597 | Sunder 5 |

The first Sunder sequence reaches four stacks and is replaced by Expose Armor. A model assuming five stacks from combat start would substantially change the observed encounter.

The focal warrior also receives Unstable Magic `51103` during these windows:

```json
[[40444,42872],[50357,52053],[57533,60776],[64648,64788]]
```

The final interval is right-censored at encounter end.

### 4.4 Focal skill breakdown

| Skill | Spell | Damage rows | Positive rows | Damage |
|---|---:|---:|---:|---:|
| Melee | 6603 | 17 | 16 | 26343 |
| Heroic Strike | 25286 | 12 | 11 | 23022 |
| Slam | 45961 | 15 | 15 | 19899 |
| Execute | 20647 | 5 | 5 | 9671 |
| Whirlwind | 1680 | 6 | 6 | 8496 |
| Flametongue Attack | 52373 | 52 | 39 | 1840 |
| **Total** | | | | **89271** |

```json
{
  "slam_go_ms": [11345,13285,16789,18789,23835,26337,28282,31806,33664,37078,39285,42720,44763,49631,54673],
  "heroic_strike_go_ms": [9201,14075,16848,21671,24411,29023,31809,34523,37296,40085,47574,52447],
  "whirlwind_go_ms": [6523,18941,28487,39426,49752,58243],
  "execute_go_ms": [54745,56311,59775,61428,63701],
  "sunder_go_ms": [4970,8010,13477,20464,33837,44882,46410],
  "windfury_extra_attack_ms": [6525,11345,14076,18941,26338,29025,31809,44882,47576,49753,52447],
  "shieldrender_proc_ms": [4072,6526,24411,42870,47576],
  "holy_strength_proc_ms": [11345,14076,24411,26339,31808,47576,54746,61430]
}
```

姬塔狂暴战 spends Death Wish and Slayer's Crest on earlier trash. Accordingly, this boss contains no focal major DPS cooldown activation. Section 7 provides the highest-ranking same-encounter warrior schedules as additional expert references.

---

## 5. S6 — Phase-window and cleave boss

### 5.1 Fixture identity

```json
{
  "scenario_id": "S6",
  "raid_id": "5e4996ee-a540-4cf9-926f-cda72c71d071",
  "encounter_id": "9c66e0de-f019-49c0-94ec-215178b9ab65",
  "frame": 12,
  "name": "Ley-Watcher Incantagos",
  "start_ms": 1797076977530,
  "end_ms": 1797077057336,
  "duration_ms": 79806,
  "focal_guid": "0x000000000066ADAE",
  "gear_profile": "N_boss",
  "boss_npc_id": 61946,
  "boss_guid": "0xF13000F1FA276A32",
  "boss_hp_point": 3327450,
  "metadata_hostile_count": 12,
  "additional_boss_owned_summons": 13,
  "resolved_hostile_count": 25,
  "focal_damage": 165467,
  "focal_dps": 2073.365,
  "focal_parse": 99
}
```

Narcissly is the highest-ranked Fury warrior on this kill.

### 5.2 Target and phase timing

For the following ordinary NPC tables, the full GUID is reproducible using:

```python
guid = f"0xF130{npc_id:06X}27{guid_suffix}"
```

I verified that formula against every ordinary metadata hostile in all five selected fixtures.

Each row is `[npc_id, guid_suffix, arrival_ms, slain_ms, hp_point]`.

```json
[
  [59989,"A805",0,7019,115200],
  [59989,"A808",713,13765,117332],
  [61946,"6A32",787,79806,3327450],
  [59989,"A807",1137,14942,115149],
  [59989,"A806",2680,12934,115565],
  [59955,"A95E",58575,63106,8464],
  [59955,"A960",58956,64601,8023],
  [59955,"A95B",58958,62282,8703],
  [59955,"A95F",59117,63586,9947],
  [59955,"A95D",59118,63665,8464],
  [59955,"A95C",59119,62744,8392],
  [59984,"A95A",59119,65910,32734]
]
```

| NPC | Role |
|---:|---|
| 61946 | Incantagos / 魔网观察者因塔苟斯 |
| 59989 | Opening Manascale Ley-Seeker / 魔鳞魔网搜寻者 |
| 59955 | Manascale Whelp / 魔鳞幼龙 |
| 59984 | Blue Affinity / 蓝色亲和 |

**Additional boss-owned summons are essential.** `unit_classification.owner` identifies 13 further hostile entities absent from `encounters[].hostiles`.

Rows below are `[full_guid, first_classification_ms, slain_ms, hp_point]`.

```json
[
  ["0xF14000BB1700002D",52991,61013,118404],
  ["0xF14000BB1C00002E",55321,56651,8425],
  ["0xF14000BB1D00002F",55321,56902,8318],
  ["0xF14000BB1E000030",55320,56826,8022],
  ["0xF14000BB20000031",55320,56242,7950],
  ["0xF14000BB21000032",55320,56165,8557],
  ["0xF14000BB22000033",55319,56566,8834],
  ["0xF14000BB25000034",55319,56004,7988],
  ["0xF14000BB27000035",55428,57315,8549],
  ["0xF14000BB2A000036",55318,57230,8991],
  ["0xF14000BB2F000037",55318,56448,9125],
  ["0xF14000BB30000038",55428,57090,9862],
  ["0xF14000BB31000039",55317,56729,8185]
]
```

The first summon is a Ley-Seeker. The remaining 12 are Whelps. Their combined HP point is `221210`.

F140 entry numbers are occurrence-specific and should remain separate from stable NPC-template IDs.

### 5.3 Empirical phase decomposition

| Window ms | Observed situation | Focal boss damage | Focal add damage |
|---|---|---:|---:|
| 0–14942 | Four opening Ley-Seekers | 7763 | 22943 |
| 14943–52990 | Boss-focused sustained DPS | 67053 | 0 |
| 52991–61013 | Boss-owned Ley-Seeker and Whelp cleave | 6901 | 11530 |
| 61014–65910 | Remaining Whelps and Blue Affinity | 12063 | 0 |
| 65911–73336 | Boss burst preparation | 13501 | 0 |
| 73337–79806 | Final Execute window | 23713 | 0 |
| **Total** | | **130994** | **34473** |

The additional F140 summons explain exactly `11530` damage missing from a metadata-only reduction.

Their first relevant activity and death times are empirical phase proxies. They do not establish exact server-side spawn or attackability timestamps.

### 5.4 Focal skill breakdown

| Skill | Damage spell | Positive rows | All targets | Boss only |
|---|---:|---:|---:|---:|
| Melee | 6603 | 24 | 45522 | 36347 |
| Slam | 45961 | 22 | 40067 | 40067 |
| Whirlwind | 1680 | 11 | 15829 | 11519 |
| Sweeping Strikes | 12723 | 10 | 14702 | 6115 |
| Heroic Strike | 25286 | 6 | 14037 | 14037 |
| Execute | 20647 | 5 | 13425 | 12546 |
| Cleave | 20569 | 8 | 11307 | 3008 |
| Deep Wound | 12721 | 40 | 10578 | 7355 |
| **Total** | | | **165467** | **130994** |

```json
{
  "whirlwind_go_ms": [2411,13631,23358,33229,41819,55638,65141,76701],
  "cleave_go_ms": [7984,10690,55478,58224],
  "heroic_strike_go_ms": [16871,21405,26701,33943,50888,68359],
  "execute_go_ms": [59553,73339,74928,78214,79733],
  "sweeping_activation_ms": [5194,38832,70708],
  "sweeping_copy_ms": [7984,7986,10691,10692,13345,54751,55479,55480,55563,55639],
  "windfury_extra_attack_count": 11
}
```

One particularly valuable regression case is the second Sweeping activation at `38832`, followed by its first recorded copy at `54751`. The elapsed time is `15919 ms`. The current sibling simulator's ten-second Sweeping aura needs investigation before using it to reproduce this encounter.

---

## 6. R1 — Continuous routes

### 6.1 R1-A — Four trash pulls into Echo of Medivh

```json
{
  "scenario_id": "R1-A",
  "raid_id": "5e4996ee-a540-4cf9-926f-cda72c71d071",
  "focal_guid": "0x000000000066ADAE",
  "start_ms": 1797077340564,
  "end_ms": 1797077516337,
  "duration_ms": 175773,
  "boss_start_route_ms": 115049,
  "frames": [20,21,22,23,24],
  "inter_wave_gaps_ms": [7155,952,8376,23194],
  "raw_focal_damage": 232763,
  "death_truncated_focal_damage": 230195
}
```

| Wave | Frame | Encounter | Route start | Duration | Gap before | Mobs | Focal damage |
|---|---:|---|---:|---:|---:|---:|---:|
| W1 | 20 | Karazhan Protector Golem | 0 | 11809 | — | 2 | 15737 |
| W2 | 21 | Karazhan Protector Golem | 18964 | 6488 | 7155 | 1 | 10022 |
| W3 | 22 | Lingering Arcanist | 26404 | 17357 | 952 | 5 | 24119 |
| W4 | 23 | Disrupted Arcane Elemental | 52137 | 39718 | 8376 | 6 | 61259 |
| Boss | 24 | Echo of Medivh | 115049 | 60724 | 23194 | 7 | 121626 |

```json
{
  "20": "48446e1a-6bac-443b-8efe-c53ca26e7ca9",
  "21": "fe7673c3-85fd-4162-a2cb-005696b425f5",
  "22": "33865269-2ea6-4447-9652-c819b56364e2",
  "23": "1ddddce1-c307-4b28-b6ac-49a33046b428",
  "24": "18fe3e29-2851-4b7d-9434-0d22ff333967"
}
```

#### Target inventory

Rows use `[npc_id, guid_suffix, arrival_ms, slain_ms, hp_point, censored_damage]`. Times are relative to each individual wave.

```json
{
  "20": [
    [61943,"6D3C",1920,11809,139342,null],
    [61953,"6D60",0,9252,226017,null]
  ],
  "21": [
    [61953,"6D61",0,6488,227380,null]
  ],
  "22": [
    [61954,"6D30",2568,13644,126135,null],
    [61954,"6D31",2569,14083,125540,null],
    [61955,"6D2F",0,13135,116030,null],
    [61956,"6D32",3043,17148,121937,null],
    [61957,"6D33",2960,17357,125100,null]
  ],
  "23": [
    [61949,"83DF",0,21907,272197,null],
    [61950,"6D4D",3919,39718,492632,null],
    [61952,"6D63",1632,20059,184684,null],
    [61955,"6D2D",1553,9836,115934,null],
    [61956,"6D2B",1555,23474,121846,null],
    [61957,"6D2C",1905,18586,124206,null]
  ],
  "24": [
    [59995,"AA3E",15506,null,null,101668],
    [59995,"AA40",29432,null,null,71134],
    [59995,"AA42",49207,null,null,22877],
    [60062,"AA3F",26783,30997,10865,null],
    [60062,"AA41",38730,42130,10530,null],
    [60062,"AA43",55169,null,null,3866],
    [61958,"6A35",0,60724,2827737,null]
  ]
}
```

| Frame | Confirmed-death HP sum | Additional censored damage |
|---:|---:|---:|
| 20 | 365359 | 0 |
| 21 | 227380 | 0 |
| 22 | 614742 | 0 |
| 23 | 1311499 | 0 |
| 24 | 2849132 | 199545 |

The final boss's three Infernal targets `59995` and last `60062` have no independent death event despite their metadata periods ending with the boss. They require an explicit boss-end despawn or censoring rule.

### 6.2 R1-B — Five trash pulls into Incantagos

```json
{
  "scenario_id": "R1-B",
  "raid_id": "05276bfc-a323-4ecd-95ec-0f8bb51fef6d",
  "focal_guid": "0x000000000031704D",
  "start_ms": 1796218938596,
  "end_ms": 1796219096530,
  "duration_ms": 157934,
  "boss_start_route_ms": 70734,
  "frames": [10,11,12,13,14,15],
  "inter_wave_gaps_ms": [5037,2565,1914,4657,10760],
  "gear_profile": "J_route",
  "raw_focal_damage": 201996
}
```

| Wave | Frame | Encounter | Route start | Duration | Gap before | Metadata mobs | Focal damage |
|---|---:|---|---:|---:|---:|---:|---:|
| W1 | 10 | Manascale Suppressor | 0 | 6329 | — | 1 | 8310 |
| W2 | 11 | Manascale Whelp | 11366 | 2237 | 5037 | 1 | 2222 |
| W3 | 12 | Manascale Whelp | 16168 | 2563 | 2565 | 3 | 8061 |
| W4 | 13 | Manascale Whelp | 20645 | 3168 | 1914 | 3 | 644 |
| W5 | 14 | Manascale Dragon Guard | 28470 | 31504 | 4657 | 5 | 36502 |
| Boss | 15 | Ley-Watcher Incantagos | 70734 | 87200 | 10760 | 11 | 146257 |

```json
{
  "10": "c857d3e3-cd07-45e8-b68e-d8b546b238f4",
  "11": "d0a5eff4-c75c-44de-bcce-25d703879452",
  "12": "c543f6b2-dad8-4df1-85d4-698ea05243d6",
  "13": "59709e5a-b04a-4159-89c7-b63abb56e203",
  "14": "6daa4d85-bcd2-454d-97bf-600264cd6267",
  "15": "71859304-9a92-4d55-8e62-e1a0d75f027e"
}
```

#### Target inventory

Rows use `[npc_id, guid_suffix, arrival_ms, slain_ms, hp_point]`.

```json
{
  "10": [
    [61943,"6BA0",0,6329,139612]
  ],
  "11": [
    [59988,"6BB9",0,2237,14422]
  ],
  "12": [
    [59988,"6BB6",642,2563,15480],
    [59988,"6BB7",0,2216,14887],
    [59988,"6BB8",642,1981,15377]
  ],
  "13": [
    [59988,"6BB3",1458,3168,14733],
    [59988,"6BB4",787,2404,14150],
    [59988,"6BB5",0,2171,14550]
  ],
  "14": [
    [61940,"6BAE",582,14044,375034],
    [61942,"6BB1",649,31504,197463],
    [61942,"6BB2",0,26294,197795],
    [61943,"6BAF",661,15299,139027],
    [61944,"6BB0",656,16398,128572]
  ],
  "15": [
    [59955,"A9C6",53510,62832,9568],
    [59955,"A9C7",53510,65670,8011],
    [59955,"A9C8",53510,62605,8556],
    [59955,"A9C9",53509,62763,8833],
    [59955,"A9CA",53509,63221,7777],
    [59955,"A9CB",53509,67849,9644],
    [59989,"A805",0,9349,115470],
    [59989,"A806",1572,12611,114911],
    [59989,"A807",2145,12293,114684],
    [59989,"A808",497,12046,115695],
    [61946,"6A32",497,87200,3327086]
  ]
}
```

Metadata-roster HP sums are `[139612,14422,45744,43433,1037891,3840235]`.

#### R1-B boss additional targets

The boss has 26 additional owner-linked F140 summons, plus an independently observed Mana Affinity `59982` outside the metadata roster.

| Group | Count | Window ms | Damage-balance evidence |
|---|---:|---|---|
| First summoned Ley-Seeker | 1 | 39017–46262 | 119802 |
| First summoned Whelps | 12 | 47628–50063 | Individual values below |
| Mana Affinity | 1 | 53507–62454 | 32834 |
| Second summoned Ley-Seeker | 1 | 72561–83711 | 118677 |
| Final summoned Whelps | 12 | 84785–87200 | Two deaths, ten censored |

Rows below use `[GUID, first_classification_ms, slain_ms, hp_point, censored_damage]`.

```json
[
  ["0xF1400173CF00001E",39017,46262,119802,null],
  ["0xF1400173E300001F",47631,49690,8300,null],
  ["0xF1400173E4000020",47631,49158,7983,null],
  ["0xF1400173E5000021",47629,49779,8000,null],
  ["0xF1400173E7000022",47629,48917,9419,null],
  ["0xF1400173E9000023",47629,50063,8374,null],
  ["0xF1400173EA000024",47629,49227,8451,null],
  ["0xF1400173EB000025",47628,49086,8538,null],
  ["0xF1400173EE000026",47628,49456,9114,null],
  ["0xF1400173EF000027",47628,48746,8330,null],
  ["0xF1400173F0000028",47628,48592,10398,null],
  ["0xF1400173F3000029",47628,49523,8064,null],
  ["0xF1400173F400002A",47628,50056,9804,null],
  ["0xF13000EA4E27A9C5",56930,62454,32834,null],
  ["0xF14001742A00002B",72561,83711,118677,null],
  ["0xF14001746000002C",84788,86812,8463,null],
  ["0xF14001746100002D",85293,null,null,3761],
  ["0xF14001746200002E",85293,null,null,4664],
  ["0xF14001746300002F",84786,null,null,4652],
  ["0xF140017464000030",85293,null,null,4472],
  ["0xF140017465000031",84785,null,null,3800],
  ["0xF140017466000032",85293,null,null,4474],
  ["0xF140017467000033",84786,null,null,7094],
  ["0xF140017468000034",85292,null,null,3820],
  ["0xF140017469000035",85292,null,null,4472],
  ["0xF14001746B000036",85290,null,null,4504],
  ["0xF14001746C000037",85290,87061,8225,null]
]
```

The Mana Affinity first records a damage event at `53507`, with positive damage and hostile classification beginning at `56930`.

The focal warrior's additional summon damage is `19338`, reconciling the metadata-only boss damage of `126919` with the actual `146257` ranking record.

---

## 7. Exact Expert-Phase `M_E` schedules

### 7.1 Canonical action mapping

| Action | Activation spell | Item ID |
|---|---:|---:|
| Sweeping Strikes | 12292 | — |
| Death Wish | 12328 | — |
| Recklessness | 1719 | — |
| Bloodrage | 2687 | — |
| Blood Fury | 20572 | — |
| Perception | 20600 | — |
| Berserker Rage | 18499 | — |
| Badge of the Swarmguard | 26480 | 21670 |
| Jom Gabbar | 29602 | 23570 |
| Slayer's Crest | 28777 | 23041 |
| Kiss of the Spider | 28866 | 22954 |
| Mighty Rage Potion | 17528 | 13442 |
| Goblin Sapper Charge | 13241 | 10646 |
| Juju Flurry | 16322 | 12450 |
| Greater Nature Protection Potion | 17546 | 13458 |

Use activation spell IDs for scheduling. Sweeping damage `12723`, Badge stack proc `26481` and Shieldrender proc `51145` must remain outcome events.

### 7.2 Primary focal schedules

Each row is `[activation_spell, START_ms, GO_ms]`, relative to the selected encounter pull.

```json
{
  "S4": [
    [13241,3437,3439],
    [12292,3579,3582],
    [2687,5111,5120],
    [29602,9503,9506]
  ],
  "S5": [
    [2687,14301,14301]
  ],
  "S6": [
    [12328,3901,3902],
    [12292,5193,5194],
    [16322,9081,9082],
    [17546,18913,18915],
    [12292,38831,38832],
    [28777,65474,65474],
    [12292,70706,70708],
    [2687,73109,73112],
    [16322,73230,73231]
  ]
}
```

All unlisted major cooldowns have no observed focal activation within those windows.

The S6 consume stream additionally records Juju Flurry and Nature Protection aura evidence at `23063` and `29118`. These are separate evidence records for previous activations and should not generate extra potion uses.

### 7.3 R1-A focal schedule — Narcissly

Rows are `[spell_id, frame, route_START_ms, route_GO_ms, boss_relative_GO_ms]`.

```json
[
  [12292,20,1539,1539,-113510],
  [2687,20,2207,2207,-112842],
  [26480,20,3690,3692,-111357],
  [20600,20,5159,5159,-109890],
  [12292,22,32495,32499,-82550],
  [12292,23,63999,63999,-51050],
  [2687,23,69131,69131,-45918],
  [12328,24,118182,118182,3133],
  [28777,24,127764,127765,12716],
  [16322,24,128125,128125,13076],
  [17528,24,128839,128841,13792],
  [2687,24,131256,131275,16226]
]
```

- Three Sweeping activations on trash.
- Badge used on W1, with observed effects carrying through subsequent pulls.
- Death Wish, Crest, Juju Flurry and Mighty Rage reserved for Echo.
- No focal Recklessness or Sapper activation.
- Mighty Rage produced a logged resource gain of `704` in Chronicle's raw rage units.

### 7.4 R1-B focal schedule — 姬塔狂暴战

Same column order.

```json
[
  [12292,10,2264,2266,-68468],
  [12292,14,32532,32533,-38201],
  [2687,14,42386,42388,-28346],
  [28777,14,43833,43833,-26901],
  [12292,15,70862,70862,128],
  [12328,15,72011,72013,1279],
  [12292,15,103588,103588,32854],
  [2687,15,103705,103705,32971],
  [12292,15,134073,134075,63341]
]
```

The first Sweeping activation carries into B11 and B12. The final trash pull spends Crest `26901 ms` before the boss.

No focal Recklessness, Sapper or Mighty Rage activation occurs within R1-B. Sapper was used in the preceding wave.

### 7.5 Entry-state cooldown history

This is the last observed `GO` for relevant cooldowns before each fixture origin. Negative values are relative to that fixture's pull or route start.

```json
{
  "S4": {
    "12292": -33317,
    "12328": -149330,
    "28777": -43600,
    "26480": -44661,
    "17528": -217126,
    "2687": -87579
  },
  "S5": {
    "12292": -51257,
    "12328": -50432,
    "28777": -29699,
    "13241": -377517,
    "1719": -471829,
    "2687": -48524
  },
  "S6": {
    "12292": -25924,
    "12328": -178836,
    "28777": -73106,
    "29602": -20000,
    "13241": -26067,
    "17528": -246632,
    "2687": -24386
  },
  "R1-A": {
    "12292": -149286,
    "12328": -89505,
    "28777": -94713,
    "26480": -204147,
    "28866": -71619,
    "17528": -197018,
    "13241": -389101,
    "2687": -67405
  },
  "R1-B": {
    "12292": -37471,
    "12328": -128368,
    "28777": -87871,
    "13241": -29013,
    "1719": -123325,
    "2687": -17731
  }
}
```

These observations justify preserving historical resource availability across boundaries. They do not establish the exact cooldown duration for every resource.

### 7.6 Additional top-warrior expert references

The focal actors are selected for consistency across encounters. The following independent schedules capture the highest-performing `21/30/0` actors in the same selected windows.

Times are successful `GO` offsets.

#### S4 — Highest damage, 52,433

```json
{
  "player": "阿强赶快送",
  "guid": "0x00000000004F20E0",
  "main_hand": 55127,
  "trinkets": [21670,55131],
  "events": [
    [12292,-3339],
    [26480,748],
    [2687,1160],
    [13241,2434]
  ]
}
```

Sweeping was activated in the preceding encounter. The actor enters S4 with five charges.

#### S5 — Highest DPS, 1,574.150

```json
{
  "player": "联盟张柏芝",
  "guid": "0x000000000066518A",
  "main_hand": 55116,
  "trinkets": [61194,22954],
  "damage": 101986,
  "events": [
    [12328,25045],
    [16322,31680],
    [28866,39500],
    [2687,51872]
  ]
}
```

For a same-weapon `55127` comparison, 永无信仰 records 1,468.744 DPS.

```json
{
  "player": "永无信仰",
  "guid": "0x000000000072769D",
  "main_hand": 55127,
  "damage": 95157,
  "events": [[28777,8423],[12328,17000],[2687,18503]]
}
```

#### S6 — Alternative Recklessness schedule

Narcissly leads this encounter. The third-ranked warrior provides a useful independent Recklessness reference.

```json
{
  "player": "挥剑断情",
  "guid": "0x000000000033D2D7",
  "main_hand": 55127,
  "damage": 159570,
  "dps": 1999.474,
  "events": [
    [2687,1800],
    [12292,12315],
    [12292,44595],
    [12328,51158],
    [28777,51361],
    [20600,52697],
    [1719,54369],
    [2687,62915]
  ]
}
```

The Recklessness activation is inside the summoned-add window.

#### R1-A — Highest route damage

Narcissly is the route leader. Use the schedule in Section 7.3.

#### R1-B — Highest route damage

Wsilence records `232462` route damage, including `168713` on the boss. The actor is an Orc using `55127` and trinkets `[23041,55131]`.

```json
{
  "player": "Wsilence",
  "guid": "0x00000000004E8901",
  "route_go_ms": [
    [2687,31713],
    [18499,52605],
    [2687,92784],
    [12292,108598],
    [12328,109638],
    [20572,109805],
    [28777,110043],
    [17528,110220],
    [13241,119575],
    [12292,142228],
    [2687,153147]
  ],
  "boss_relative_go_ms": [
    [2687,22050],
    [12292,37864],
    [12328,38904],
    [20572,39071],
    [28777,39309],
    [17528,39486],
    [13241,48841],
    [12292,71494],
    [2687,82413]
  ]
}
```

The highest-ranked B15 boss warrior, 张楚嵐, records `174626` damage and `2002.592` DPS.

```json
{
  "player": "张楚嵐",
  "guid": "0x000000000064FB92",
  "boss_relative_go_ms": [
    [13241,3986],
    [12292,5275],
    [16322,29704],
    [12328,33319],
    [2687,37502],
    [17528,39729],
    [12292,40423],
    [28777,65605],
    [12292,77464],
    [18499,86483]
  ]
}
```

No `21/30/0` warrior in either selected continuous route fires Recklessness. Preserve that absence in the empirical schedules.

---

## 8. Phase 0.2 schema compatibility

### 8.1 Existing builder compatibility matrix

| Component | Current behavior | Required Phase 0.2 handling |
|---|---|---|
| `upper_kara_route_wave_registry_v1.py:570` | Accepts all ten metadata instances | Reuse as the initial occurrence registry |
| `offline_route_wave_inventory_v1.py:368–480` | Requires `chronicle_external_team_wave_model_wave/v2` records | Generate matching Stage-5 partitions for the new raids |
| `offline_route_wave_inventory_v1.py:144–205` | Uses reconstruction window anchors | Preserve raw encounter timestamps alongside reconstructed wave boundaries |
| `offline_route_wave_inventory_v1.py:239–317` | Extracts directly attributed friendly `START` actions | Retain both START and GO timestamps for empirical schedules |
| `offline_route_native_case_v1.py:376–418` | Compiles two responsive cases and one dependent gate | Generalize to five and six cells with four and five successive gates |
| `offline_route_native_case_v1.py:447–548` | Requires consistent actor/build/source bindings | Preserve exact GUIDs, membership provenance and equipment changes |
| `continuous_route_replay_v1.py:89–225` | Supports ordered multiple cells with static gear | R1-B fits the gear contract. R1-A requires explicit swap support |
| `continuous_route_replay_v1.py:837–852` | Rejects already-active tracked cooldowns | Add historical entry-state initialization or sufficient pre-roll |
| `exact_historical_fury_wowsims_request_v1.py:39–70` | Requires learned Bloodthirst and an exact segment start | Support the verified `21/30/0` talent family and segment containment |
| `development_offline_route_d15_scenarios_v1.py:52–85,172–192` | Hardcoded historical raid, first-wave IDs, nonboss compiler | Parameterize IDs, actor, encounter type and build profile |

The new raid IDs have no matching local derived Stage-5 partitions yet. Raw decoder results are sufficient to specify the empirical fixtures, while compiling them through the existing pipeline requires those derived inputs.

### 8.2 Critical build admission failure

The existing request composer contains this requirement:

```python
row.get("talent_id") == "warrior.bloodthirst" and row.get("rank") == 1
```

Across all ten raids, the inspected `21/30/0` cohort contains:

```json
{
  "combatant_snapshots": 3802,
  "raid_guid_pairs": 62,
  "distinct_tree_signatures": 12,
  "confirmed_two_hand_empty_offhand_snapshots": 3728,
  "translated_sweeping_strikes_rank": 1,
  "translated_death_wish_rank": 1,
  "translated_bloodthirst_rank": 0
}
```

Both focal builds translate successfully into semantic talents. The Bloodthirst admission check rejects them afterward.

I recommend an explicit build-family admission path based on verified talent layout, learned Sweeping Strikes and Death Wish, and confirmed two-handed equipment.

The current historical coverage registry also reports these blockers for selected builds:

| Identity | Coverage issue |
|---|---|
| 55127 | Uncovered weapon effect 51144 |
| 55131 | Uncovered Shieldrender effect |
| 23073 | Uncovered equipment effect |
| Enchant 2485 | Unknown coverage on J's Anomalus shoulders |

All 14 selected first snapshots are eligible as representative builds under the catalog logic, but fail its runtime-executable coverage check.

### 8.3 Incantagos target-universe mismatch

`upper_kara_boss_encounter_contract_v1.py:306–344` expects exactly:

```json
{"61946":1,"59989":4,"59955":6}
```

SR#01 additionally contains `59984`, causing the current stage-plan assertion to reject S6.

The separate `upper_kara_incantagos_actionability_contract_v1.py` already recognizes affinity targets and their school restrictions.

Phase 0.2 should preserve:

- Stable metadata NPC occurrences.
- Owner-linked F140 summons.
- Extra affinity targets with school eligibility.
- Confirmed deaths versus encounter-end censoring.
- Observed collateral damage during opening add phases.

The existing Incantagos stage contract also forbids boss collateral damage during add stages. Narcissly records `7763` boss damage during the opening phase, which requires explicit reconciliation with that contract.

### 8.4 Native route and cooldown scheduling

Recommended route bindings:

```json
{
  "R1-A": {
    "raid_start_ms": [0,18964,26404,52137,115049],
    "gap_after_all_dead_ms": [7155,952,8376,23194],
    "equipment_policy": "OBSERVED_PER_WAVE",
    "initial_fresh_pull_observed": false
  },
  "R1-B": {
    "raid_start_ms": [0,11366,16168,20645,28470,70734],
    "gap_after_all_dead_ms": [5037,2565,1914,4657,10760],
    "equipment_policy": "STATIC_OBSERVED",
    "initial_fresh_pull_observed": false
  }
}
```

The gap values are metadata end-to-next-start observations. They include travel, rest and any unobserved activity during that interval.

For `FrozenContinuousRouteCellV1`, use positive `pull_time_ms` and convert encounter-relative action times using:

```text
at_or_after_ms = pull_time_ms + encounter_relative_START_ms
```

`ExpectedAcceptedCooldownUseV1` requires explicit action references, resource IDs, cooldown duration and acceptance windows. The current route cooldown opportunity implementation commits an opportunity once, so repeated Sweeping usage needs rearming or a scheduler that supports multiple activations of the same resource.

The static activation mapping in `offline_wave_policy_v1.py:201–219` also needs verified support for:

```json
{
  "26480": 21670,
  "29602": 23570,
  "17546": 13458
}
```

These spell events can have null item IDs. Spell-to-item resolution must be conditioned on the equipped build or consume evidence.

### 8.5 Armor and HP modeling

Reuse `upper_kara_compact_encounter_model_v1.py:325–379,552–565` for damage-balance HP points and explicit armor hypotheses.

Avoid simultaneously applying an empirical armor-event ramp and the sibling simulator's default automatic Sunder/FF/CoR configuration. The latter would double-count armor reductions.

The current native route compiler assumes constant target armor, and dynamic-v6 imposes restrictions on delayed successor attackability and armor events. Staggered target arrivals and changing boss debuffs need explicit runtime support.

---

## 9. Recommended fixture freeze order

| Priority | Fixture | Primary validation objective |
|---:|---|---|
| 1 | `S4` | Five-target timing, Sweeping copies, queued Cleave, Sapper, Jom Gabbar |
| 2 | `S5` | Single-target Slam/HS/Execute, armor ramp, Windfury and Flametongue |
| 3 | `S6` | Delayed Sweeping consumption, summoned adds, burst timing |
| 4 | `R1-B` | Continuous six-wave state carryover with identical equipment |
| 5 | `R1-A` | Continuous five-wave cooldown allocation and actual equipment swaps |

**The highest-priority Phase 0.2 dependency is admitting the real `21/30/0` build and resolving its simulator coverage.** The next is preserving target identity and historical cooldown state across waves.

The extracted schedules should be frozen as retrospective `M_E` evidence. Executable expert policies should additionally respect current observable phase, resource readiness and legal target availability. This preserves the empirical reference without introducing future encounter outcomes into the policy.