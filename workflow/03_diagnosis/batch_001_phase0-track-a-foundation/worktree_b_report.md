Implemented all five deliverables in `wt_p0_macro` on `work/p0-macro-scenarios`.

- Shared potion cooldowns are now the default, with explicit legacy isolation preserved.
- Online rescheduling supports repeated activations, historical cooldowns, inventory budgets, shared locks and decision-time auditing. Strict frozen replay remains the default.
- Added all five mechanics records and all five December scenarios, covering 14 encounter frames and 103 targets.

### Verification

| Suite | Result |
|---|---:|
| New test suite | **14 passed** |
| Continuous replay | **25 passed** |
| Combined suite with shared fixture paths resolved | **232 passed**, 20 subtests passed, 10 deselected |
| Exact command without path overrides | 183 passed, 25 failed, 24 errors, 10 deselected |

The unmodified command encounters missing worktree-local `Contra_new` and `.hpc-local` fixture paths. Supplying their verified shared locations in memory resolved every failure without changing existing assertions.

### Gate 0 — live v29

| Case | Result |
|---|---|
| Early Whirlwind introduction | PASS — 0 HP mismatches |
| Locked side target | PASS — 0 damage, never introduced |
| Berserker Rage | PASS — 1,500 ms GCD |
| Primary death conservation | PASS |
| Dual trinkets | PASS — 20,000 ms shared lock |
| Dynamic-v6 rage carryover | PASS — all three starts |
| Wave69 Contra_new, 35 rage | **32/32 valid, 0/32 HP sync errors** |
| Sweeping → Slam/Whirlwind | PASS — 12723/26654 hits, 25 rage retained |

All eight cases passed using the real bridge. The original HPC teammate SQLite store was unavailable, so wave69 used the original G1 seed pairs and controlled encounter with the production teammate model fitted to an independent local trace. The harness accepts the original store through `--runtime-store`.

**Additional finding:** `sim_bridge_dynamic_v3.py:1351` rejects the native `ROUTE_DEATH_GATE_UNLOCK` idle receipt after the 5,037 ms gap. Dynamic-v6 transition receipts passed. No responsive adapter defect surfaced.

**Worktree integrity:** Six existing files modified and four required files created, all whitelisted. Both pre-existing symlinks remain unchanged. `git diff --check` passed. No commit or push performed.