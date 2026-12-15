# Round 1 Triage Decision (Main Brain Neon — `b81cea4` Tier-L Audit)

- **Audited Commit**: `o2o-dps` `brainofcat/v2-phase0` @ `b81cea4`
- **Tier-L Verdict**: `NEEDS_FIX` (10 P0, 7 P1; **0 cheating/fabrication**; Gate 0 8/8 native PASS; Dec 2026 fixture transcription PASS).

## Disposition Table

| ID | Issue | Decision | Target Phase | Rationale |
|---|---|---|---|---|
| **P0-01** | Gate 1 accepts crippled baselines (slot-only, boss-only, armor, unreachable stage) | **ACCEPT & FIX NOW** | Phase 0.3 | Directly prevents D4/D5/D12 crippled-Cat failure mode. |
| **P0-02** | Paired route scoring bypasses Gate 1 & initial stock/CD parity | **ACCEPT & FIX NOW** | Phase 0.3 | Directly prevents unequal potion/trinket budgets across paired lanes. |
| **P0-03** | Cat interrupts Boss Slams & cancels queues at 100 rage | **ACCEPT & FIX NOW** | Phase 0.3 | Direct Lua & Roadmap physics violation (`WarriorEvil.lua` only interrupts Slam for early non-boss Execute; queue cancel strictly low-rage). |
| **P0-04** | Equipment-dependent Cleave (20), 3pc Brotherhood (-5 HS/WW), Contra `set_bonus_count` | **ACCEPT & FIX NOW** | Phase 0.3 | Both `N_trash` and `J_route` wear 3pc Brotherhood; directly affects fair baseline DPS. |
| **P0-05** | Cat `MPInCombatTime` 3s trinket delay must reset on target change | **ACCEPT & FIX NOW** | Phase 0.3 | Verified against `Cat/CatEvent.lua:335-368`. |
| **P0-06** | Empirical armor double-counts manual Sunder | **ACCEPT & FIX NOW** | Phase 0.3 | Mask manual Sunder consistently across all lanes when absolute empirical armor owns target. |
| **P0-07** | `online_reschedule` enters Wave 2 before native death gate fires | **ACCEPT & FIX NOW** | Phase 0.3 | Critical causality violation reproduced live on v29. |
| **P0-08** | Shared trinket cooldowns fixed at 20s vs v29 (`Badge 0s`, `Kiss 15s`, `Flask 60s`, others `20s`) | **ACCEPT & FIX NOW** | Phase 0.3 | Critical cross-wave resource physics fidelity. |
| **P0-09** | Unaudited raw loader activation bypasses inventory accounting | **ACCEPT & FIX NOW** | Phase 0.3 | Prevents double-spending 1-potion budget. |
| **P0-10** | Legacy Contra `_OFF_GCD_NAMES` retains DW/Reck/BR | **ACCEPT & FIX NOW** | Phase 0.3 | Hard physics invariant; update legacy assertion cleanly. |
| **P1-01** | Sweeping stance v29 adaptation provenance | **ACCEPT (lightweight)** | Phase 0.3 | Record explicit `sweeping_stance_mode` provenance in receipt/profile. |
| **P1-02** | Dedicated Track A 8-lane runner & explicit 8-row manifest | **ACCEPT** | Phase 1.0 (roadmap updated now) | Frozen 8-row manifest written to `ROADMAP.md`; runner built right after Phase 0.3 clears `P0=0`. |
| **P1-03** | Typed personal+shared CD resource registry for DP planner | **ACCEPT & FIX NOW** | Phase 0.3 | Shared with P0-08; fixes Jom/Flask projection cleanly. |
| **P1-04** | Acceptance-driven single-use `M_E` occurrence queue | **ACCEPT & FIX NOW** | Phase 0.3 | Prevents multi-fire polling bug (`128/30128/60128ms`) in `M_E` lanes. |
| **P1-05** | R1-A mid-route gear swaps & dynamic-v6 successor delays/Incantagos Dec contract | **DEFER TO PHASE 1.0 RUNNER** | Phase 1.0 | `R1-B` static-gear route & `S4/S5/S6` run immediately; `R1-A` swap + Dec encounter contract wired cleanly in Phase 1 runner. |
| **P1-06** | Nested `miscConsumes` serialization for Juju Flurry + explicit GNPP unsupported tag | **ACCEPT & FIX NOW** | Phase 0.3 | Small clean fix preventing receipt crash on nested consumes. |
| **P1-07** | Gate 0 dev-smoke vs historical-repro provenance & `ROUTE_DEATH_GATE_UNLOCK` wake parser | **ACCEPT (lightweight)** | Phase 0.3 | Add wake-source parser & explicit dev-smoke label in Gate 0 report without blocking on absent remote SQLite store. |
| **TEST** | 2 stale `test_offline_route_d15_source_pool_v1.py` tests asserting pre-fix `18499 == off_gcd` | **ACCEPT & FIX NOW** | Phase 0.3 | Align tests to repaired upstream `18499 == gcd` while still testing legacy compact-pool repair. |
