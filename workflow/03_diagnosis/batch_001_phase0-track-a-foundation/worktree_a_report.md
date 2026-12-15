Implemented all seven deliverables on `work/p0-core-policies`. **All 68 new tests passed**, including unmocked live v29 execution for both Track A policies.

### Live v29 verification

| Scenario | Policy | Sweeping | WW | Cleave queues | Completed Slams | Executes | Technical invalids |
|---|---|---:|---:|---:|---:|---:|---:|
| N_trash | Cat | 1 | 8 | 20 | 12 | 0 | 0 |
| N_trash | Contra | 2 | 8 | 15 | 17 | 0 | 0 |
| Dual-active trinkets | Cat | 4 | 19 | 45 | 31 | 0 | 0 |
| Dual-active trinkets | Contra | 5 | 18 | 35 | 40 | 0 | 0 |
| N_boss | Cat | 0 | 7 | 0 | 14 | 6 | 0 |
| N_boss | Contra | 0 | 5 | 0 | 15 | 4 | 0 |

Both policies demonstrated stance dancing, shared 20-second trinket cooldowns, subsequent trinket reuse, and successful boss Execute casts below 20% HP. **Gate 1 parity passed** for both live policies.

The dual-active scenario replaces Narcissly’s passive `55131` with `23041`. Original equipment was tested separately. All four December snapshots loaded successfully, with static-only coverage warnings and faction-specific buff limitations recorded.

### Regression results

| Run | Passed | Failed | Deselected |
|---|---:|---:|---:|
| New comprehensive suite | 68 | 0 | 0 |
| Exact requested combined command | 163 | 12 | 1 |
| Combined with shared binding paths | 172 | 3 | 1 |
| Supplemental regressions with Linux paths | 39 | 0 | 0 |

The combined runs also passed two subtests. The supplemental run passed four subtests.

**Full legacy verification remains blocked by existing environment dependencies.**

- Nine failures resolve when using the existing shared `.hpc-local` Contra runtime binding.
- Three Cat v4 provenance tests remain blocked. Both available Cat trees contain 99 files against the pinned 102-file manifest. The mounted SavedVariables file matches its expected SHA-256.

I preserved the SHA-pinned contracts and left every existing test untouched.

### Worktree integrity

- `git diff --check` passed.
- Whitelist verification passed with 17 modified files and six required new files.
- Both pre-existing symlinks remain unchanged.
- No Worktree B files changed.
- No commit or push performed.

The worktree is ready for Neon’s diff review, with the three unresolved Cat provenance checks explicitly outstanding.