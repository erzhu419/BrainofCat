# O2O v30 · Track A · Turtle WoW 1.18.1

This capsule applies to the local **v29 route fresh-pull** simulator. It contains a unified patch and a [SHA-256 manifest](manifest.json) covering every changed Go file, the embedded database, both v30 binaries and both frozen v29 binaries. No protobuf regeneration is needed.

## Applying the patch

From an unmodified v29 `wowsims-turtle` directory, run the following commands once. The working directory used to produce the capsule already contains the changes.

```bash
patch_file=../o2o-dps/simulator_patches/wowsims-turtle/o2o-v30/0001-o2o-v30-track-a-turtle-calibration.patch
git apply --check --whitespace=error-all "$patch_file"
git apply --whitespace=error-all "$patch_file"
```

The patch SHA-256 is `d1596ef7e38847c6ec068de4c15dcf9bd21dccf18f8316981f01cf08cceb7dbc`. Forward and reverse application checks passed. Reconstructing the 27 changed paths from the 448-file v29 Go backup reproduced each v30 file byte for byte.

## Dynamic input

Merge the relevant keys into the existing `dynamic` object of `load_dynamic_v4` or `load_dynamic_v6`. Keep the existing schema, target health, timing fields and schedules. The following example assumes target 2 is a boss and target 3 is a Frost-only add.

```json
{
  "track_a_v30_calibration": {
    "sunder_target_mode": "boss_targets",
    "boss_target_indexes": [2],
    "sweeping_duration_sec": 20,
    "sweeping_consume_without_secondary": false,
    "sweeping_rage_cost": 20,
    "allow_cross_faction_buffs": true,
    "shieldrender_enabled": true,
    "shieldrender_ppm": 1.5,
    "shieldrender_icd_ms": 0,
    "shieldrender_charges": 4,
    "shieldrender_duration_sec": 10,
    "target_allowed_schools": {"3": ["FROST"]}
  }
}
```

An omitted, empty or all-default calibration with no relative events preserves v29 physics. The settings belong to a single simulation. The existing v4 `content_sha256` projection matches the Python client and excludes the calibration object and relative flag. Record these options separately when identifying a replay.

| Feature | Rules and defaults |
| --- | --- |
| Auto-Sunder | The native raid switch is `request.raid.debuffs.sunderArmor`. Empty mode and `index0` retain the legacy index-0 selection. `boss_targets` selects `boss_target_indexes` with an empty-list fallback to 0. `all_targets` selects all targets. In the two new modes each target gets its first stack when first attackable, then one every 200 ms, up to five stacks of 450. An active calibration or relative schedule gives explicit armor events exclusive ownership over auto-Sunder on their targets. |
| Physical immunity | `target_allowed_schools` maps decimal target indexes to case-insensitive school lists. An absent or empty list permits physical hits. A nonempty list without `PHYSICAL` causes physical attacks to miss for zero damage. Whirlwind, Cleave and Sweeping Strikes skip immune, dead and locked secondaries. External raid damage still applies. This switch models physical immunity only. |
| Sweeping Strikes | `sweeping_duration_sec` accepts 10 or 20. The default is 10. `sweeping_rage_cost` accepts 30 or 20. The default is 30. Numeric zero uses the default. `sweeping_consume_without_secondary` defaults to true. Explicit false preserves charges until a valid copy target exists. The aura starts with five charges. |
| Cross-faction buffs | `allow_cross_faction_buffs` defaults to false. True removes faction gating for configured raid buffs and blessings. Configure Kings and Might on the player and Strength of Earth on the raid. |
| Shieldrender Talisman | `shieldrender_enabled` defaults to false. Enabling it requires item 55131 in either trinket slot. Landed melee hits trigger spell 51146 by native weapon PPM. Zero or omitted numeric values use 1.5 PPM, 0 ms ICD, four charges and 10 seconds. Ignore Armor (51145) bypasses armor for the attacker. A landed melee hit consumes one charge. Batched results reserve charges and canceled hits release them. A new proc refreshes the duration and charges. |

### Route armor timing

The following v6 example assumes target 2 is owned by a death gate with its required time-zero attackability lock. Add the event to the existing sorted schedule and assign its contiguous schedule index.

```json
{
  "effective_armor_events": [
    {"schedule_index": 0, "time_ms": 800, "target_index": 2, "effective_armor": 1961, "relative_to_wave_unlock": true}
  ]
}
```

With the flag set, the application time is the owning gate's realized unlock time plus the offset in milliseconds. Offset zero applies during the unlock. Absolute time-zero initialization remains valid. A fixed nonzero timestamp on a gate-owned target is rejected. Relative offsets require an owning gate.

Armor receipts are ordered by execution, retain their original `schedule_index` and report realized `time_ms`. A cancellation before a gate opens retains its unresolved offset. The v29 route load metadata retains its existing timing-mode string for loader compatibility. Consumers of `dynamic_armor_receipts` must match by schedule index and account for the realized unlock. The Python v2 receipt validator used by the v4 client at verification time still compared against input order and offsets. The live snapshots and Go receipts were verified directly.

## State

Every dynamic target entry in `dynamic_target_semantics.targets` includes `base_armor` (initial armor), `effective_armor` (current target armor floored at zero), and `physical_immune`. Personal armor penetration and Shieldrender affect the top-level `effective_target_armor` without rewriting target armor. The player `auras` list reports `stacks` and `remaining_ms`.

Every state includes `track_a_v30_active` and the following cumulative player counters. A relative schedule alone leaves the calibration flag false.

```json
{"rage_metrics":{"gained":10,"spent":20,"lost_to_cap":15,"lost_to_stance":55,"decay":0}}
```

Gained rage is the amount actually credited, including refunds. Starting rage and checkpoint restoration are excluded. Spending excludes stance loss. The native rage bar has no out-of-combat decay tick, so decay stays zero.

## Offline build and verification

Use WSL from the source root with Windows Go 1.23.4. The local checkout lacks usable VCS metadata, so the builds disable VCS stamping. The SHA-256 of `assets/database/db.bin` is `a145c0696773ef22c305ec460edec7dcebfd336303bea9c487e70e807e090668`.

```bash
set -e
cd /mnt/d/WOW/Interface/AddOns/BrainOfCat/wowsims-turtle
export WSLENV="GOCACHE:GOMODCACHE:GOPATH:GOOS:GOARCH:GOAMD64:CGO_ENABLED:GOPROXY:GOSUMDB:GOTOOLCHAIN" \
  GOCACHE='D:\WOW\Interface\AddOns\BrainOfCat\.toolchains\gocache' \
  GOMODCACHE='D:\WOW\Interface\AddOns\BrainOfCat\.toolchains\gomodcache' \
  GOPATH='D:\WOW\Interface\AddOns\BrainOfCat\.toolchains\gopath' \
  GOOS=windows GOARCH=amd64 GOAMD64=v1 CGO_ENABLED=0 GOPROXY=off GOSUMDB=off GOTOOLCHAIN=local
goexe=../.toolchains/go1.23.4/go/bin/go.exe
"$goexe" version
"$goexe" test -p=1 -tags with_db ./sim/o2o/... ./cmd/o2obridge/... ./sim/warrior/... -count=1
"$goexe" test -p=1 -tags with_db ./sim/core -count=1
"$goexe" test -p=1 -tags with_db ./sim/o2o/... ./cmd/o2obridge/... -run TrackAV30 -count=1 -v

GOOS=linux "$goexe" build -buildvcs=false -tags with_db -trimpath -o ../o2o-dps/bin/o2obridge.seedfix-v30.track-a-turtle.withdb.goamd64v1.linux-amd64 ./cmd/o2obridge
GOOS=windows "$goexe" build -buildvcs=false -tags with_db -trimpath -o ../o2o-dps/bin/o2obridge.seedfix-v30.track-a-turtle.withdb.goamd64v1.windows-amd64.exe ./cmd/o2obridge
"$goexe" version -m ../o2o-dps/bin/o2obridge.seedfix-v30.track-a-turtle.withdb.goamd64v1.linux-amd64
"$goexe" version -m ../o2o-dps/bin/o2obridge.seedfix-v30.track-a-turtle.withdb.goamd64v1.windows-amd64.exe
echo '{"command":"close"}' | ../o2o-dps/bin/o2obridge.seedfix-v30.track-a-turtle.withdb.goamd64v1.linux-amd64
echo '{"command":"close"}' | ../o2o-dps/bin/o2obridge.seedfix-v30.track-a-turtle.withdb.goamd64v1.windows-amd64.exe
sha256sum ../o2o-dps/bin/o2obridge.seedfix-v30.track-a-turtle.withdb.goamd64v1.linux-amd64 ../o2o-dps/bin/o2obridge.seedfix-v30.track-a-turtle.withdb.goamd64v1.windows-amd64.exe
```

### Binary SHA-256

Paths below are relative to the simulator source root.

```text
047b00939fb29d30060f1652c6de81272e15398717d7979ad7632b5498f683dc  ../o2o-dps/bin/o2obridge.seedfix-v30.track-a-turtle.withdb.goamd64v1.linux-amd64
37e8aa67f57c1896c8113125daf853260c4d17f77dfefb0baad80b5b2d5d9f72  ../o2o-dps/bin/o2obridge.seedfix-v30.track-a-turtle.withdb.goamd64v1.windows-amd64.exe
```

### Regression baseline

Both pre-edit v29 and default v30 failed the same 39 DPS and 26 tank subtests against the older Phase 1 `.results` files. The complete result streams were byte-identical between the two simulator versions, including the 424 Strength value where the older DPS file expects 445.

The two warrior suites now use separate `v29_with_db_test.go` reference constants for `with_db`. These contain the complete prototext captured from the **pre-edit v29** tests, with only scratch output redirected to the test temporary directory and echoed for capture. The original generators, checks, precision, comparison tolerances and concurrent simulation comparisons remain in effect. Existing `.results` and `.results.tmp` files retain their original bytes. Other suites keep their file-based references.

To verify the references independently on a clean v29 source tree, apply only the test reference changes below in a separate checkout. This check passed all five packages before applying any v30 physics.

```bash
git apply --include='sim/core/test_suite.go' \
  --include='sim/warrior/dps_warrior/*_test.go' \
  --include='sim/warrior/tank_warrior/*_test.go' "$patch_file"
"$goexe" test -p=1 -tags with_db ./sim/o2o/... ./cmd/o2obridge/... ./sim/warrior/... -count=1
```

### Measured results

The five requested packages passed 146 top-level tests, 365 tests including subtests, with no failures or skips. The additional core package passed. Both binary smoke commands returned success.

| Check | Observed result |
| --- | --- |
| Frozen v29 Linux comparison | All 329 responses, including 256 snapshots, matched after removing only the additive state fields. Loads used v4 and v6 with seeds 1, 19, 77, 101, 2026, 8096, 88888 and 999999. |
| Boss indexes 2, 14 and 15 | 4211 armor while locked, 3761 at the 1200 ms unlock and 1961 at 2000 ms. |
| Relative armor | Death at 12 ms, unlock at 37 ms, armor 2300 to 1800 at unlock and 1200 at 45 ms. A separate Linux v6 run applied 2307 armor at 2125 + 50 = 2175 ms. |
| School restrictions | Physical damage applied was 0. Fixed raid damage killed a 100 HP Frost add. Responsive damage killed a 200 HP Arcane add. |
| Sweeping Strikes | All eight duration, consumption and cost combinations passed. The delayed hit at 16.8 seconds copied 90.711 damage with the 20-second aura and zero with the 10-second aura. |
| Cross-faction regular buffs | Human Strength 293.7 to 378.4 and AP 1092.4 to 1261.8. Tauren Strength 349 to 383.9 and AP 1018 to 1272.8. |
| Shieldrender | Against 5500 armor, the controlled hit went from 500 to 1000 for four charges, then back to 500. The charge test forced 60 PPM with a 30-second ICD. A separate seeded test verified default activation and expiry. |
| Rage | Starting at 90, adding 25 credited 10 and lost 15 to cap. Spending 20 left 80. The stance switch retained 25 and lost 55. |
