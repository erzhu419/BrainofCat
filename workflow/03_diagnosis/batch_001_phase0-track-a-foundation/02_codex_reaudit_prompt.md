# Code Quality Verification — Checking Phase 0.3 Bug Fixes (`49d0e0d`)

You are running in **strict read-only sandbox** to review commit `49d0e0dfb2b7c08c0b68e1757968f539ad517e8c` (`git diff b81cea4..49d0e0d`) in `/mnt/d/WOW/Interface/AddOns/BrainOfCat/o2o-dps`.
This is a World of Warcraft (Turtle WoW 1.18.1) PvE DPS rotation simulator and policy evaluation project.
Do NOT modify any files.

## Reference Documents
- Prior review findings (`P0-01 .. P0-10` and `P1-01 .. P1-07`):
  `/mnt/d/WOW/Interface/AddOns/BrainOfCat/workflow/03_diagnosis/batch_001_phase0-track-a-foundation/02_codex_audit.md`
- Triage notes:
  `/mnt/d/WOW/Interface/AddOns/BrainOfCat/workflow/03_diagnosis/batch_001_phase0-track-a-foundation/04_triage_decision.md`

## Verification Checklist
Please inspect `git diff b81cea4..49d0e0d` and verify that each of the 10 prior P0 defects and the selected P1 items are properly resolved in the code and covered by tests:

1. **P0-01 (Capability parity receipt validation)**: Verify `track_a_capability_parity_receipt_v1.py` derives permissions directly from the bound policy profile and loaded simulator session, checks per-slot trinket permissions and boss-only flags, rejects unknown buff triggers, binds target GUID/classification/HP to the scenario registry, and includes encounter base armor & armor timeline in the build digest.
2. **P0-02 (Paired route scoring parity)**: Verify `continuous_route_replay_v1.py` enforces Gate 1 capability receipt parity, initial consumable stock equality, and historical cooldown offset equality in both frozen and online scoring modes.
3. **P0-03 (Cat WarriorEvil Execute & queue rules)**: Verify `cat_warrior_evil_policy_v1.py` separates standard Execute eligibility from early non-boss Slam-interrupt Execute (no boss Slam cancellations), and limits swing-queue cancellation strictly to low-rage protection (no cancellation at high rage).
4. **P0-04 (Equipment-derived rage thresholds)**: Verify Cat Cleave decision cost = 20, automatic 3pc Brotherhood (-5 HS/WW) derivation from equipped gear, and Contra automatic `set_bonus_count` derivation.
5. **P0-05 (Cat trinket combat-timer reset)**: Verify `MPInCombatTime` 3-second trinket delay resets on target switch while preserving native trinket cooldowns.
6. **P0-06 (Empirical armor Sunder masking)**: Verify manual Sunder (`11597`) is masked consistently across all lanes when empirical `effective_armor_events` own target armor.
7. **P0-07 (Causal encounter progression in online replay)**: Verify `online_reschedule` advances encounter ownership solely from applied native death-gate receipts and rejects same-seed downstream outcome timing shifts.
8. **P0-08 + P1-03 (Item-specific trinket cooldown registry)**: Verify `trinket_cooldowns_v1.py` applies exact v29 personal & shared cooldown durations (`Badge 0s`, `Kiss 15s`, `Diamond Flask 60s`, `Crest/Earthstrike/Jom 20s`) consistently across historical offsets, online replay, and DP allocation.
9. **P0-09 (Initial loader cooldown accounting)**: Verify raw loader activations are disallowed/audited and native initial cooldowns are reconciled accurately against `initial_cooldown_offsets_ms`.
10. **P0-10 (Legacy Contra GCD lane fallback)**: Verify `contra260817_fury_full_policy_v3.py` removes Death Wish, Recklessness, and Berserker Rage from `_OFF_GCD_NAMES`.
11. **P1-01 / P1-04 / P1-06 / P1-07**: Verify explicit Sweeping stance provenance, acceptance-driven single-use `M_E` occurrence queue, nested `miscConsumes` serialization for Juju Flurry + GNPP unsupported tag, and `ROUTE_DEATH_GATE_UNLOCK` wake-source parsing + structured Gate 0 reporting.

## Output Format
- `VERDICT: PASS | NEEDS_FIX`
- Per-item verification table (`P0-01 .. P0-10`, `P1-01/03/04/06/07`: `CLOSED | OPEN` + exact `file:line` references).
- `REMAINING_P0_ISSUES` (empty if PASS).
- `REMAINING_P1_NOTES` (concise notes for building the Phase 1 8-lane runner).
