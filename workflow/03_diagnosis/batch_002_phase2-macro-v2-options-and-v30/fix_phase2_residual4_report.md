All five fixes implemented and committed on `brainofcat/v2-phase2`.

**Commit:** `e554be5d989bb2e3e4c1471f7794b1779c002875`

| Verification | Result |
|---|---|
| P0-04 all-off Contra M_E | 2,841.83 DPS, exact trajectory match |
| P1-03 passive WAIT tape | 775.05 DPS, 89 entries |
| P0-07 training provenance | PASS |
| P0-08 terminal armor reconciliation | PASS |
| P0-09 v6 → v2/v3/v4/v5 | PASS |
| P0-13 and P1-07 hygiene | PASS |

**Final combined verification: 138 passed, 0 failures** across targeted runs after correcting one new test fixture.

The requested `test_track_a_native_regression_v1.py` does not exist at this revision. I ran its actual Gate 0 regression test in `test_track_a_macro_scenarios_and_gate0_v1.py`, covering all eight cases and 32 seed pairs.

No repository-wide suite was run. Frozen Phase 1 files, Go sources, and binaries remain untouched. The pre-existing untracked staging directory was preserved.