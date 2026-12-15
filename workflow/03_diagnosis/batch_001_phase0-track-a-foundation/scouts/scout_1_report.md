# Phase 0 — Track A mechanics audit

**O2OBRIDGE_V29_TRACK_A_READY: PARTIAL**

The existing v29 binary can execute a genuine **21/30/0 two-handed Fury Warrior with Sweeping Strikes, Slam, stance switching, Windfury and six active trinkets** through the external-press interface.

The immediate blockers are in Python character admission, action classification, policy selection and equipment binding. A Go rebuild is required for complete mixed-faction raid buffs and Shieldrender Talisman's passive proc.

**Audit method:** Read-only source inspection, binary inspection and in-memory execution against the existing v29 executable. No workspace files were modified.

### Citation key

All paths below are relative to `/mnt/d/WOW/Interface/AddOns/BrainOfCat/`.

| Prefix | Exact path |
|---|---|
| `W/` | `wowsims-turtle/sim/warrior/` |
| `C/` | `wowsims-turtle/sim/core/` |
| `B/` | `wowsims-turtle/sim/o2o/` |
| `P/` | `o2o-dps/o2o_dps/` |
| `D/` | `o2o-dps/offline_data/derived/` |
| `DB` | `wowsims-turtle/assets/database/db.json` |
| `R` | `o2o-dps/mechanics/registry/turtle_1_18_1/warrior_fury.json` |

The requested `o2o-dps/mechanics/warrior_fury.json` does not exist at that location. `R` is the actual versioned registry.

## 1. Mechanics verification matrix

All external-press classifications below were verified against v29 at runtime.

| Skill / Item | Go sim behavior | o2obridge external-press | Python wiring status | Gap / fix |
|---|---|---|---|---|
| **Sweeping Strikes 12292** | **OFF-GCD**, Battle, 30 rage, 30s CD, 10s, 5 charges. `W/sweeping_strikes.go:48–108` | ✅ `spell_id=12292` | Offline catalog present, incorrectly GCD. R absent. | Correct lane, enable policy branch. |
| **Slam 45961** | ON-GCD, 15 rage, haste-scaled hardcast. `W/slam.go:9–48` | ✅ Result-bearing, requires `attempt_id` | Present. `R:497–510` | Enable 2H policy and delayed-result handling. |
| **Battle Stance 2457** | OFF-GCD, shared 1s stance CD. `W/stances.go:46–101` | ✅ | Present. `R:885–896` | Account for rage loss. |
| **Berserker Stance 2458** | OFF-GCD, shared 1s stance CD. `W/stances.go:135–164` | ✅ | Present. `R:911–922` | Allow temporary Battle stance. |
| **Death Wish 12328** | **ON-GCD 1.5s**, 10 rage, 180s CD, 30s, +20% physical damage, −20% armor. `W/talents.go:471–518` | ✅ | Correct. `R:869–882` | None. |
| **Berserker Rage 18499** | **ON-GCD 1.5s**, Berserker, 30s CD, 10s. `W/berserker_rage.go:14–21,42–66` | ✅ | Incorrectly OFF-GCD in two catalogs. R absent. | Correct both catalogs. |
| **Recklessness 1719** | **ON-GCD 1.5s**, Berserker, 1800s CD, 15s, +100% melee crit, +20% damage taken. `W/recklessness.go:10–44` | ✅ | Offline catalog correct. R absent. | Enable profile branch, verify Turtle calibration. |
| **Bloodrage 2687** | **OFF-GCD**, 60s CD, 10 immediate rage plus 10 periodic before talents. `W/bloodrage.go:9–48` | ✅ | Correct. `R:855–866` | None. |
| **Goblin Sapper Charge 10646** | **OFF-GCD**, instant, 300s CD, shared explosive CD 60s. `C/consumes.go:862–895,927–977` | ✅ `item_id=10646` | Catalog present. R absent. | Preserve Engineering and consume configuration. |
| **Mighty Rage Potion 13442** | **OFF-GCD**, 120s CD, 45–75 rage, +60 Strength for 20s. `C/consumes.go:1209–1252` | ✅ `item_id=13442` | Catalog present. R absent. | Preserve `defaultPotion`. |

**Important:** Recklessness's comment at `W/recklessness.go:10` describes 50% crit, 12s duration and 5min cooldown. The executable implementation at lines 21–43 uses the values in the table.

## 2. Sweeping Strikes — already externally executable

### Native registration

The complete registration chain exists.

- `W/talents.go:30–33` invokes `registerSweepingStrikesCD()`.
- `W/sweeping_strikes.go:9–12` checks the learned talent.
- `W/sweeping_strikes.go:82–108` registers the Battle Stance spell and major cooldown.
- `C/major_cooldown.go:243–251` automatically adds `SpellFlagAPL | SpellFlagMCD`.
- `B/environment.go:493–518,535–605` exposes and executes the spell generically.

The correct Python actuator is:

```python
ActionRef(spell_id=12292)
```

No new Go hook, bridge opcode or result-bearing registration is required. Do not supply an `attempt_id`.

### Cleave mechanics

| Trigger | Secondary damage behavior |
|---|---|
| White swing, Slam, Heroic Strike, Cleave, Execute and ordinary melee specials | Spell `12723`. Uses triggering damage divided by its resistance multiplier, then resolves an always-hit secondary attack. |
| Whirlwind | Spell `26654`. Performs separate normalized main-hand weapon damage with an independent crit roll. |
| Multiple positive-damage melee results | Each qualifying result can consume a charge. |
| Only one attackable target | A charge is consumed even when no secondary hit can be generated. |

Evidence: `W/sweeping_strikes.go:14–79`, `W/whirlwind.go:10–24,45–55`, `W/execute.go:14–20`, `W/heroic_strike_cleave.go:13–18,51–80,119–128`.

Secondary targeting uses the next cyclically attackable target, skipping inaccessible enemies. Both secondary spells have empty proc masks, preventing recursion. `C/environment.go:297–312`.

The two-target requirement at `W/sweeping_strikes.go:105–107` belongs to automatic cooldown selection. An external controller can activate Sweeping Strikes against one target. I confirmed this behavior in v29.

### Python discrepancy

| File | Existing behavior |
|---|---|
| `P/offline_wave_policy_v1.py:130–140,154–178` | Contains `12292`, incorrectly assigns `LANE_GCD` at line 163. |
| `P/historical_named_warrior_episode_adapter_v1.py:105,120–128` | Incorrectly classifies activation as `gcd`. Correctly associates secondary spells with their parent. |
| `P/expert_proposals.py:25–44` | Missing Sweeping Strikes in the shared action catalog. |
| `P/cat_fury_full_policy_readiness_v4.py:352–357` | Sweeping branch disabled and implementation marked missing. |
| `P/contra_fury_burst_inventory_v1.py:380–385` | Configured without an emitted activation. |

**Calibration warning:** The actual simulator uses 30 rage and 10s. `DB:20851` contains a 20s duration, while `Cat/CatEvent-Warrior.lua:45–48,597–612` models a different rage cost. The coverage registry explicitly marks the talent runnable and uncalibrated at `D/wowsims_mechanics_coverage_registry/v1/registry.json:91672–91688`.

## 3. Slam — hardcast and swing interaction

### Native timing

`W/slam.go:9–48` implements a level-54, any-stance, normalized main-hand melee special.

For Improved Slam rank \(r\) and current melee speed multiplier \(h\):

\[
T_{\text{cast}}=\frac{2.5-0.1r}{h}
\]

\[
T_{\text{GCD}}=1.5-0.1r
\]

\[
T_{\text{lock}}=\max(T_{\text{cast}},T_{\text{GCD}},0.5)
\]

| Improved Slam | Melee speed | Cast | Nominal GCD |
|---|---:|---:|---:|
| 0/5 | 1.00× | 2.500s | 1.500s |
| 5/5 | 1.00× | 2.000s | 1.000s |
| 0/5 | 1.30× Flurry | 1.923s | 1.500s |
| 5/5 | 1.30× Flurry | 1.538s | 1.000s |

Go timing sources: `C/cast.go:53–59,161–170,204–269`, `C/constants.go:9–10`, `C/unit.go:414–416`.

The simulator checks rage at cast start, rechecks it and spends it on completion.

### Swing, movement and proc behavior

| Mechanic | Verified implementation |
|---|---|
| Swing reset | Slam has no `SpellFlagResetAttackSwing`. It preserves the existing swing deadline. |
| Swing due during cast | The blocked swing is rescheduled to `max(Hardcast.Expires, now + 100ms)`. This can introduce a small delay near completion. `C/attack.go:355–375,415–418` |
| Movement | Slam explicitly permits casting while moving. Movement independently disables autos and restarts them with 50ms delay. `W/slam.go:16–22`, `C/movement.go:107–120` |
| Incoming damage | Generic hardcast pushback can extend the cast and restart melee timing. `C/cast.go:83–105,122–135` |
| Flurry | Slam crits activate or refresh three charges. Slam itself does not consume a charge. Consumption requires a white-hit mask and observes a 500ms ICD. `W/talents.go:353–366,400–416,425–439` |
| Windfury | Landed Slam is eligible. The simulator uses 20% chance, 1.5s ICD, two AP charges for special attacks and one accelerated MH attack. `C/buffs.go:1550–1582,1593–1609`, `C/attack.go:852–873` |

Existing regression coverage: `B/slam_test.go:282–301,354–380,387–405`.

### External-press lifecycle

1. Submit `ActionRef(spell_id=45961)` with an encounter-unique `attempt_id`.
2. The cast starts immediately and consumes the decision.
3. Physical key ticks continue while casting. `CanCast()` blocks ordinary actions, including off-GCD abilities and stance switches.
4. The result remains pending until completion. The bridge reports it through the server-result ledger.
5. `stop_cast` explicitly cancels the hardcast, preserves the GCD and produces a canceled attempt.

Sources: `B/environment.go:373–449,558–605,656–685,725–777`, `C/spell.go:529–560`, `C/gcd.go:43–56`, `P/sim_bridge.py:643–670,720–776`.

**Runtime confirmation:** At 100ms into a 2450ms Slam, v29 rejected Berserker Stance. `stop_cast` returned `CANCELED`, zero damage and 2350ms remaining GCD.

## 4. Stance switching and Tactical Mastery

`W/stances.go:46–94,155–164` establishes:

- Shared stance cooldown **1.000s**.
- No spell GCD.
- Same-stance recast prohibited.
- Retained rage equals `min(currentRage, 5 × TacticalMasteryRank)`.
- Optional stance snapshot delays aura activation by 10ms. The stance identity changes immediately.

At 5/5 Tactical Mastery, switching retains at most **25 rage**.

This creates a significant Track A decision constraint:

```text
Berserker, 100 rage
→ Battle Stance
→ 25 rage
→ Sweeping Strikes illegal
→ Gain ≥5 rage
→ Sweeping Strikes legal
```

The Fury-primary default stance is Berserker. Configure `warrior.options.stance = "WarriorStanceBattle"` when the controlled opening requires Battle.

Sources: `W/warrior.go:148–157,219–240`, `W/dps_warrior/dps_warrior.go:32–55`.

## 5. UTK trinket verification

All seven named items exist in the embedded database. Six active effects were successfully executed in combat on v29.

| Item / DB citation | Go sim behavior | External-press | Python wiring | Gap / fix |
|---|---|---|---|---|
| Slayer's Crest **23041** `DB:7277` | +260 AP, 20s/120s. `sim/common/item_effects/phase_6.go:123` | ✅ `item_id=23041` | Present | Bind equipped slot. |
| Kiss of the Spider **22954** `DB:7241` | +20% attack speed, 15s/120s. `sim/common/item_effects/phase_6.go:78–111` | ✅ `item_id=22954` | Present | Precombat allowlist caveat below. |
| Badge of the Swarmguard **21670** `DB:6801` | 30s activation, 180s CD, 10 PPM, six × 200 ArP. `sim/common/item_effects.go:2625–2674` | ✅ `item_id=21670` | Missing from standard offline item catalog | Add binding and resolve stack-expiry issue. |
| Earthstrike **21180** `DB:6560` | +280 AP, 20s/120s. `sim/common/item_effects.go:2820` | ✅ `item_id=21180` | Missing | Add binding. |
| Jom Gabbar **23570** `DB:7429` | +65 AP immediately and every 2s, ten stacks, 20s/120s. `sim/common/item_effects.go:2917–2968` | ✅ **`spell_id=29602`** | Item-only matching fails | Add typed spell mapping. |
| Shieldrender Talisman **55131** `DB:8983` | Static +84 AP. Passive spells `51146/51145`, `DB:37056–37057` | ❌ Passive proc unimplemented | Coverage unsupported | Implement passive Go item effect. |
| Diamond Flask **20130** `DB:6319` | +75 Strength, 60s/360s. `W/items.go:16–51` | ✅ **`spell_id=24427`** | Item-only matching fails | Correct ID and add typed spell mapping. |

The `sim/common/` paths above are under `wowsims-turtle/`.

**Diamond Flask correction:** Its equipment ID is `20130`. The requested `20131` corresponds to Redoubt in the spell database at `DB:26979`. Also, `DB:30201` describes +50 Strength, while Go implements +75.

### Three additional findings

1. **Badge stack persistence.** `sim/common/item_effects.go:2628–2653` gives the proc aura `NeverExpires`. V29 still retained accumulated armor penetration after 35s. Validate the intended expiration before using this item for calibrated comparisons.
2. **Kiss precombat rejection.** `sim/common/item_effects/phase_6.go:92` lacks `SpellFlagOffensiveEquipment`. The explicit precombat validator at `B/precombat_actions_v1.go:81–87,115–122` rejects it. In-combat activation succeeds.
3. **Shieldrender coverage.** `D/wowsims_mechanics_coverage_registry/v1/registry.json:76906–76945` records the unsupported item effect. The static stats load successfully.

### CAT binding blocker

`P/upper_kara_incantagos_v4_cat_binding_v1.py:498–505` initializes empty simulator item bindings. Lines 552–571 require `action.item_id == equipped`, excluding spell-based activations.

Related constraints exist at:

- `P/offline_route_baseline_program_v1.py:604–623`
- `P/cat_fury_ordered_sink_executor_v5.py:86–98`
- `P/contra260817_fury_ordered_sink_executor_v4.py:98–108`

The Python binding must distinguish equipment identity from native activation identity.

## 6. Full raid buffs and consumes

### Request construction

`P/exact_historical_fury_wowsims_request_v1.py:59–89` currently:

- Requires learned Bloodthirst.
- Passes `consumes={}` and `database={}` into the historical character constructor.
- Preserves controlled individual, party and raid buffs.
- Preserves controlled raid debuffs.

The dynamic bridges forward the composed request and dynamic encounter configuration separately at `P/sim_bridge_dynamic_v4.py:552–575` and `P/sim_bridge_dynamic_v6.py:885–916`.

### Exact request fields

| Request location | Required values |
|---|---|
| `raid.buffs` | `giftOfTheWild=2`, `strengthOfEarthTotem=2`, `battleShout=2`, `trueshotAura=true`, `leaderOfThePack=true` |
| Focal `player.buffs` | `blessingOfKings=true`, `blessingOfMight=2` |
| `player.consumes.agilityElixir` | `ElixirOfTheMongoose` |
| `player.consumes.strengthBuff` | `JujuPower` |
| `player.consumes.attackPowerBuff` | `JujuMight` **or** `WinterfallFirewater` |
| `player.consumes.food` | `FoodSmokedDesertDumpling` |
| `player.consumes.flask` | `FlaskOfTheTitans` |
| `player.consumes.mainHandImbue` | `Windfury`, `DenseSharpeningStone` **or** `ElementalSharpeningStone` |
| `player.consumes.defaultPotion` | `MightyRagePotion` |
| `player.consumes.sapperExplosive` | `SapperGoblinSapper` |
| `player.profession1` or `profession2` | `Engineering` for Sapper |

Here `2` means the improved tristate.

Sources: `wowsims-turtle/proto/common.proto:308–311,569–600,648–654,674–701`, `wowsims-turtle/proto/api.proto:37–38`, `C/consumes.go:61–91,148–163,196–200,337–340,503–547`.

**Two exclusivity constraints:** The simulator represents Juju Might and Firewater using one enum. Windfury and both sharpening stones also share one main-hand enum. Select one value in each group.

### Mixed-faction blocker

`C/buffs.go:219–235,285–293,329–330,356–366` implements faction gates.

| Buff | Alliance | Horde |
|---|---|---|
| Kings | ✅ | ❌ |
| Might | ✅ | ❌ |
| Strength of Earth | ❌ | ✅ |
| Windfury through weapon imbue | ✅ | ✅ |

I verified the faction-dependent stat differences in v29. Providing every requested JSON field does not produce all three faction-restricted buffs simultaneously.

**A Go change is required for the complete mixed-faction buff scenario.**

## 7. Dynamic armor debuffs — confirmed overwrite defect

The native raid configuration is:

```json
{
  "debuffs": {
    "sunderArmor": true,
    "faerieFire": true,
    "curseOfRecklessness": true
  }
}
```

| Debuff | Native behavior | Source |
|---|---|---|
| Sunder Armor | Target index 0, five × 450 reduction, immediate first stack and 200ms intervals | `C/debuffs.go:111–139,668–689` |
| Faerie Fire | Permanent −505 armor, all targets | `C/debuffs.go:146–148,740–765` |
| Curse of Recklessness | Permanent −640 armor and +90 AP, all targets | `C/debuffs.go:142–144,720–737` |

Player-cast Sunder is separately available as `spell_id=11597` at `W/sunder_armor.go:16–60`.

### UTK interaction

`effective_armor_events` assigns absolute target armor values after simulator reset.

- Python configuration: `P/sim_bridge_dynamic_v4.py:86–96,125–138`
- Go application: `B/dynamic_target_semantics_v2.go:377–396,515–541`
- UTK boss setup: `P/upper_kara_resolved_dynamic_v4_adapter_v1.py:418–425,804–816`
- UTK trash setup: `P/upper_kara_trash_dynamic_v4_adapter_v1.py:276–285`

The UTK adapters initialize base armor and then write that same armor again through time-zero events.

**Measured v29 result with 4000 starting armor:**

| Configuration | Armor at 900ms |
|---|---:|
| Native FF + CoR + five Sunders | **605** |
| Same debuffs plus UTK-style 4000 armor event at t=0 | **1750** |

The time-zero assignment erased the 1145 reduction from FF and CoR. Subsequent Sunder stacks still applied.

Phase 0.2 should select one authoritative armor model and provide explicit teammate reference armor when removing the time-zero assignment. `P/responsive_team_bridge_adapter_v1.py:608–624,1557–1563`.

V6 also rejects fixed nonzero-time armor events for route-unlocked targets. See `P/sim_bridge_dynamic_v6.py:203–223`, `B/route_death_gate_v1.go:203–222`.

## 8. Binary and source synchronization

### Inspected executable

`o2o-dps/bin/o2obridge.seedfix-v29.route-fresh-pull.withdb.goamd64v1.linux-amd64`

SHA-256:

```text
33f26bf9efddbb25ffa8c47849a598246b68903f83f1d441dfbded97f7eada43
```

| Check | Finding |
|---|---|
| Go metadata | Go 1.23.4, `with_db`, `GOAMD64=v1`, `CGO_ENABLED=0`, trimpath |
| Embedded database | Exact byte match with local `wowsims-turtle/assets/database/db.bin`, 7,564,503 bytes |
| Function/source line comparison | **1,049/1,049** comparable Go function start lines matched the executable's Go line table |
| V29 fresh-pull behavior | Confirmed through dynamic-v6 runtime execution |
| Git commit | Unverifiable. `wowsims-turtle/` has no accessible Git metadata. |
| Exact source equivalence | Strong evidence of alignment. Byte-identical source provenance remains unproven. |

Relevant sources include `wowsims-turtle/assets/database/loader.go:10–18`, `C/database_load.go:13–41`, `wowsims-turtle/cmd/o2obridge/main.go:321–389`, `B/route_fresh_pull_charge_v1.go:10–18,47–63`.

The separate `o2o-dps` repository is dirty at commit `39268526f180598bc533cb188664ad8fc26ff886`. Its dynamic-v6 Python client is untracked.

### Patch lineage

- `o2o-dps/simulator_patches/wowsims-turtle/o2o-v22/README.md:3–16,24–38` identifies upstream base `64cfa6ae2777b20bc95f3573dd9b2572634dddd7` and the precombat, cooldown metadata and armor-floor changes.
- `o2o-dps/simulator_patches/wowsims-turtle/o2o-v27/README.md:3–10,18–22` adds atomic **dynamic-v3** precombat external-press loading.
- The local Go tree contains the later v29 route functionality. No corresponding v29 patch capsule was found.

The upstream base commit must not be reported as the current v29 source commit.

### Actual Track A execution test

I selected a representative, runtime-executable historical build from `D/historical_build_catalog/v1/catalog.jsonl.gz:1814` using its decompressed line number.

| Property | Value |
|---|---|
| Talents | 21/30/0 |
| Weapon | Might of Menethil, 22798 |
| Off-hand | Observed empty |
| Tactical Mastery | 5/5 |
| Flurry | 5/5 |
| Improved Slam | 0/5 |
| Wowsims talent string | `3020502033201-0505000502501005` |
| Separate Ravager rank | 2 |

The exact historical wrapper rejected this build at `P/exact_historical_fury_wowsims_request_v1.py:59–63`. The lower-level composer admitted it successfully.

Using seed 19, 100ms external presses, controlled Battle stance, 100 starting rage and two attackable targets:

| Runtime observation | Result |
|---|---|
| Activate Slayer's Crest → Sweeping Strikes → Slam on one press | PASS |
| Sweeping activation | 100 → 70 rage, five charges |
| Slam completion | CRIT at 2378ms |
| Secondary Sweeping damage | `12723` on target 1 at 2378ms |
| Switch to Berserker at 2600ms | PASS, retained 25 rage |
| Separate two-target Sweeping → Whirlwind test | Two `26654` hits, three charges remaining |

These were controlled mechanics tests using the actual historical character. A complete UTK raid replay was outside the execution test.

## 9. Phase 0.2 — exact minimal patch specification

### P0 — Python changes, no binary rebuild

**1. Admit Track A characters.**

Modify `P/exact_historical_fury_wowsims_request_v1.py:59–76`.

Retain the existing Bloodthirst admission branch and add a Track A branch requiring:

```python
segment["talents"]["original_summary"] == [21, 30, 0]
```

- Learned `warrior.sweepingStrikes`, rank 1.
- Two-handed main hand.
- `OBSERVED_EMPTY` off-hand.
- Existing exact translation, coverage and representativeness checks.

Reuse `P/historical_build_catalog_v1.py:675–698,1311–1344`. Preserve historical `ravagerRank` translation at `P/wowsims_profile.py:407–414,453–464,575–588`.

Move controlled-player lookup before character construction and pass:

```python
consumes=deepcopy(base_player.get("consumes", {}))
```

Preserve profession fields through `P/build_request_composer_v1.py:66–85,218–245,753–779`.

**2. Correct the action catalog.**

Add missing shared entries to `P/expert_proposals.py:25–39`:

```python
"warrior.sweeping_strikes": ActionRef(spell_id=12292),
"warrior.berserker_rage": ActionRef(spell_id=18499),
"warrior.recklessness": ActionRef(spell_id=1719),
```

Correct `P/offline_wave_policy_v1.py:163,167`:

```python
"warrior.sweeping_strikes": LANE_OFF_GCD,
"warrior.berserker_rage": LANE_GCD,
```

Apply matching corrections at `P/historical_named_warrior_episode_adapter_v1.py:105,109`. Regenerate affected saved action classifications.

Keep `12723` and `26654` as triggered effects. Keep Slam in the result-bearing action set.

**3. Implement a Track A policy branch.**

Add Sweeping eligibility and stance-transition logic before the forced Berserker return at `P/cat_fury_full_policy_readiness_v4.py:624–640`.

Use the existing Lua branch at `Cat/WarriorFury.lua:235–258` as behavioral evidence. Preserve the frozen baseline through a separate Track A profile.

The controller must account for:

- Two or more currently attackable targets.
- Actual Sweeping rage cost of 30 in v29.
- Tactical Mastery retention and shared stance cooldown.
- Absent Bloodthirst.
- Slam hardcast and pending results.
- Two-handed weapon timing.

**4. Replace item-only matching with typed activation bindings.**

```python
TRINKET_ACTIONS = {
    23041: ActionRef(item_id=23041),
    22954: ActionRef(item_id=22954),
    21670: ActionRef(item_id=21670),
    21180: ActionRef(item_id=21180),
    23570: ActionRef(spell_id=29602),
    20130: ActionRef(spell_id=24427),
}
```

Populate inventory slots 13 and 14 at `P/upper_kara_incantagos_v4_cat_binding_v1.py:498–505,552–571`. Validate against the equipped item and its mapped `AvailableAction`. Recheck native legality and shared cooldowns after each activation.

**5. Complete external-press replay integration.**

`P/responsive_action_program_replay_v1.py:208–216,309–345` currently calls the decision executor without enabling its external-press mode.

Configure the press clock, handle environment wakes, pass `external_press_clock=True`, treat WAIT as abstention, and issue `finish_press()` for every nonterminal physical key.

Reference implementations: `P/sim_bridge_dynamic_v3.py:573–605`, `P/causal_action_program_v1.py:1961–1983,2067–2116,2456–2475`.

**6. Correct armor ownership and extend the mechanics registry.**

Remove conflicting time-zero base-armor writes when native debuffs own armor. Add the five missing cooldown records to `R`, using the measured GCD classifications.

### P1 — Go changes requiring rebuild

| Priority | Minimal Go change | Location |
|---|---|---|
| Required for complete mixed-faction buffs | Add opt-in `bool allow_cross_faction_buffs = 36` to `RaidBuffs`. Permit the requested Kings, Might and Strength of Earth effects when enabled. Regenerate Go protobuf sources. | `wowsims-turtle/proto/common.proto:569–583`, `C/buffs.go:329–330,360–366` |
| Required for Shieldrender fidelity | Register `core.NewItemEffect(55131, ...)` implementing passive `51146` and triggered `51145`. Establish proc probability, charge count, armor-ignore behavior and ICD from validated evidence. | `wowsims-turtle/sim/common/item_effects.go`, `DB:37056–37057` |
| Required if Kiss must be preactivated | Add `core.SpellFlagOffensiveEquipment` to its registration. | `wowsims-turtle/sim/common/item_effects/phase_6.go:92` |
| Calibration-dependent | Deactivate Badge's stacked proc aura when its activation expires, if confirmed by game evidence. | `wowsims-turtle/sim/common/item_effects.go:2628–2653` |
| Conditional route enhancement | Support armor events relative to successor unlock if per-wave timed debuff ramping is required. | `B/route_death_gate_v1.go:203–222,370–392` |

Rebuild with `with_db`, preserving the existing v29 route and press-clock functionality. Capture a reproducible source revision and binary checksum.

## Final recommendation

**Proceed with Phase 0.2 immediately using the existing v29 binary.** The core Track A combat mechanics are executable today.

Reserve a subsequent Go rebuild for the mixed-faction buff model, Shieldrender fidelity and any confirmed calibration corrections. Sweeping Strikes, Slam, stance switching and the six active trinkets require no new Go bridge actions.