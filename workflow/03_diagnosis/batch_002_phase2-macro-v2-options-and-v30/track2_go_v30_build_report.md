## Phase 2 Track 2 — v30 implemented

All five calibration features are implemented, and both binaries are built and smoke-tested.

### Verification

| Check | Result |
|---|---|
| Requested Go test packages | **365 passed, 0 failed, 0 skipped** |
| Additional `sim/core` tests | PASS |
| v29/v30 default physics comparison | 329 responses matched across 8 seeds |
| Patch reconstruction | 27/27 files matched byte-for-byte |
| Frozen v29 binaries | SHA-256 unchanged |
| Track 1 files | Untouched |

**Regression baseline disclosure:** The original Phase 1 DPS and tank reference files produced 65 failures on both pre-edit v29 and v30. I added Go test fixtures containing independently captured v29 results for those two `with_db` suites. Both simulator versions passed against these fixtures with the original comparisons and tolerances. The original `.results` files remain untouched.

### Verified physics

| Feature | Measurement |
|---|---|
| Boss Sunder, indexes 2/14/15 | 4211 → 3761 at unlock → 1961 after 800 ms |
| Relative armor | 37 ms unlock + 8 ms offset applied at 45 ms |
| Physical immunity | 0 physical damage, external damage successfully killed adds |
| Sweeping Strikes | All 8 combinations passed. At 16.8 s, 20 s duration copied 90.711 damage |
| Human cross-faction buffs | Strength +84.7, AP +169.4 |
| Tauren cross-faction buffs | Strength +34.9, AP +254.8 |
| Shieldrender | 500 → 1000 damage for four charges → 500 |
| Rage metrics | 15 lost to cap, 55 lost switching from 80 to 25 rage |

### Binaries

Both use Go 1.23.4, `with_db`, `-trimpath`, `GOAMD64=v1` and `CGO_ENABLED=0`.

**Linux** — [o2obridge.seedfix-v30.track-a-turtle.withdb.goamd64v1.linux-amd64](./o2o-dps/bin/o2obridge.seedfix-v30.track-a-turtle.withdb.goamd64v1.linux-amd64)

```text
047b00939fb29d30060f1652c6de81272e15398717d7979ad7632b5498f683dc
```

**Windows** — [o2obridge.seedfix-v30.track-a-turtle.withdb.goamd64v1.windows-amd64.exe](./o2o-dps/bin/o2obridge.seedfix-v30.track-a-turtle.withdb.goamd64v1.windows-amd64.exe)

```text
37e8aa67f57c1896c8113125daf853260c4d17f77dfefb0baad80b5b2d5d9f72
```

### Patch capsule

- [README.md](./o2o-dps/simulator_patches/wowsims-turtle/o2o-v30/README.md)
- [Unified v29 → v30 patch](./o2o-dps/simulator_patches/wowsims-turtle/o2o-v30/0001-o2o-v30-track-a-turtle-calibration.patch)
- [SHA-256 manifest](./o2o-dps/simulator_patches/wowsims-turtle/o2o-v30/manifest.json)

**Track 1 integration note:** Relative armor receipts report actual firing timestamps and execution order. The Python receipt validator inspected during verification still expects input offsets and source order. This needs reconciliation if Track 1 polls those receipts.

Native rage decay remains zero because the simulator has no existing decay tick.

No Git commits were made.