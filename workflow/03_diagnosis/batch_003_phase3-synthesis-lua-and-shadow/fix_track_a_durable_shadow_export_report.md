Implemented and verified the Track A persistence hardening in `addon/Runtime.lua`.

### Delivered

- Default ring capacity increased to **4096**, preserving explicit overrides.
- Encounter-scoped opener truncation tracking and status API.
- Track A-only append-only `BrainOfCatTrackAShadowStream.jsonl` export.
- Automatic flush at 64 pending decisions, before eviction, at combat end, and on logout.
- Deduplicated causal confirmation records.
- `/boctracka status`, `/boctracka flush`, and read-back support.

### Verification

| Check | Result |
|---|---:|
| 10 focused pytest suites | 317 passed |
| Phase 2 regression suite | 117 passed |
| **Total tests** | **434 passed** |
| Subtests | 129 passed |
| Failures / errors / skips | 0 / 0 / 0 |
| Lua 5.0.3 `luac -p` | 20/20 |
| Forbidden constructs | 0 |
| TOC initialization | 18/18 |
| M3 probes | 9/9 |

All 428 existing tests and six new regressions passed. The 30-second simulation retained all 600 decisions without duplicates and verified a matched expert action and server outcome.

### Commit and integrity

**Test commit** on `brainofcat/v2-phase3`

`d7a34adddbf12d35a1a026faac57c2f30015bdf5`

**`addon/Runtime.lua` SHA-256**

`ba366f549392b77d0cb0b3ca24ae7cf639703f5707f28900434620b75c080dcf`

**Generated policy SHA-256 — unchanged**

`f7aa05b5de153f7b7e1da761fd5e972dbe0bc5e9ab22e03ff97db0698fc4eba4`

`ShadowPairExport.lua`, Track B quota logic, TOC, protected branches, and the staging directory remain untouched. All three safety defaults remain `false`.

The root Runtime file is outside the nested Git repository and was updated directly. The logger exposes only `ExportStaticProfile`, which manual flush invokes safely. Disk persistence was verified using mocked Nampower APIs and temporary-file I/O. Live WoW client verification remains outstanding.