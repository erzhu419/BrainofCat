# Read-Only Scout 1: `wowsims-turtle` & `o2obridge` Track A (`21/30/0`) Mechanics Audit

You are running in **strict read-only sandbox** as Scout 1 for `BrainOfCat / O2O-DPS` Phase 0.
Do NOT modify any workspace files. Inspect the codebase and produce a concise, high-precision forensic report with **exact file paths and line numbers**.

## Workspace Root
`/mnt/d/WOW/Interface/AddOns/BrainOfCat`

## Files to Inspect
1. `wowsims-turtle/` (especially `sim/warrior/` — `sweeping_strikes.go`, `slam.go`, `stances.go`, `death_wish.go`, `recklessness.go`, `berserker_rage.go`, `execute.go`, `whirlwind.go`, `cleave.go`, `heroic_strike.go`, `items.go`, `talents.go`, `warrior.go`, and `cmd/o2obridge/` or bridge Go sources).
2. `o2o-dps/simulator_patches/wowsims-turtle/` (especially `o2o-v22`, `o2o-v27`, and check if `wowsims-turtle` working tree matches `o2obridge.seedfix-v29`).
3. `o2o-dps/mechanics/warrior_fury.json`
4. `o2o-dps/o2o_dps/exact_historical_fury_wowsims_request_v1.py`, `sim_bridge_dynamic_v4.py`, `sim_bridge_dynamic_v6.py`, `responsive_team_bridge_adapter_v1.py`, `upper_kara_incantagos_v4_cat_binding_v1.py`.

## Questions to Answer Precisely (with file:line citations)
1. **Sweeping Strikes (`21/30/0` Arms 21pt talent)**:
   - How is Sweeping Strikes implemented in `wowsims-turtle/sim/warrior/`? What are its rage cost, cooldown, GCD behavior (on-GCD vs off-GCD!), duration, charges, and AoE cleave behavior?
   - Is Sweeping Strikes already wired as an external-press action in `o2obridge` (Go + Python action catalog)? If not, what exact action ID / Go hook / Python catalog entry is missing?
2. **Slam (Turtle WoW 1.17.2+ 2H Fury core skill)**:
   - How does `wowsims-turtle` simulate `Slam` (cast time with Improved Slam, swing timer pause vs reset, movement/auto-attack interaction, Flurry consumption, Windfury proc eligibility)?
   - How does `o2obridge` external-press handle a cast-time spell like `Slam` (cast start, cast completion, GCD overlap, interrupting or blocking presses while casting)?
3. **Stance Switching & Tactical Mastery**:
   - How does `wowsims-turtle` / `o2obridge` expose `Battle Stance` and `Berserker Stance` switches? Rage retention with 5/5 Tactical Mastery (25 rage)? Stance internal CD (1.5s vs 1.0s) vs spell GCD?
4. **Cooldowns, GCD Classification, & Items/Trinkets/Consumes**:
   - Verify exact GCD vs Off-GCD behavior in Go sim AND `mechanics/warrior_fury.json` for: `Death Wish` (`12328`), `Berserker Rage` (`18499`), `Recklessness` (`1719`), `Sweeping Strikes` (`12292`), `Bloodrage` (`2687`), `Goblin Sapper Charge` (`10646`), `Mighty Rage Potion` (`13442`).
   - Check whether key UTK 2026 warrior items/trinkets exist in `wowsims-turtle` DB and are usable via `o2obridge` dynamic `AvailableAction`: `Slayer's Crest` (`23041`), `Kiss of the Spider` (`22954`), `Badge of the Swarmguard` (`21670`), `Earthstrike` (`21180`), `Jom Gabbar` (`23570`), `Shieldrender Talisman` (find exact Turtle WoW item ID if present!), `Diamond Flask` (`20131`).
   - Check how full raid buffs (`Windfury Totem`, `Strength of Earth`, `Battle Shout`, `Blessing of Kings`, `Blessing of Might`, `Mark of the Wild`, `Trueshot Aura`, `Leader of the Pack`, consumes: `Elixir of the Mongoose`, `Juju Power`, `Juju Might`, `Winterfall Firewater`, `Smoked Desert Dumplings`, `Dense Sharpening Stone` / `Elemental Sharpening Stone`, `Flask of the Titans`) and dynamic armor debuffs (`Sunder Armor`, `Faerie Fire`, `Curse of Recklessness`) are passed into `exact_historical_fury_wowsims_request_v1.py` / `o2obridge`.
5. **Binary / Source Sync Check**:
   - Check `wowsims-turtle` git status / commit and verify whether `o2obridge.seedfix-v29.route-fresh-pull.withdb.goamd64v1.linux-amd64` can ALREADY run a `21/30/0` 2H Fury Warrior with Sweeping Strikes + Slam + Stance Switching + Full Raid Buffs + Trinkets out-of-the-box, OR if specific Go changes + binary rebuild are required!

## Output Format
1. Executive verdict: `O2OBRIDGE_V29_TRACK_A_READY: YES | PARTIAL | REBUILD_NEEDED`.
2. Structured mechanics verification table (Skill/Item | Go Sim Behavior | o2obridge External-Press Support | Python Wiring Status | Gap/Fix).
3. Exact minimal Go patch spec (if any) and exact Python wiring spec for Phase 0.2.
