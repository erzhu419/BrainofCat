# Neon Surgical Harness — Phase 0.3 Closure of ALL 10 Tier-L P0 Issues + Key P1s

## Working Directory
`/mnt/d/WOW/Interface/AddOns/BrainOfCat/o2o-dps` (branch `brainofcat/v2-phase0`, currently at `b81cea4`).

Read-only reference files:
- Full Tier-L Forensic Audit (with exact file:line citations & live v29 repros):
  `/mnt/d/WOW/Interface/AddOns/BrainOfCat/workflow/03_diagnosis/batch_001_phase0-track-a-foundation/02_codex_audit.md`
- Triage Decision:
  `/mnt/d/WOW/Interface/AddOns/BrainOfCat/workflow/03_diagnosis/batch_001_phase0-track-a-foundation/04_triage_decision.md`
- Roadmap:
  `/mnt/d/WOW/Interface/AddOns/BrainOfCat/workflow/ROADMAP.md`
- Lua ground truth:
  - `/mnt/d/WOW/Interface/AddOns/BrainOfCat/Cat/WarriorEvil.lua`
  - `/mnt/d/WOW/Interface/AddOns/BrainOfCat/Cat/CatEvent.lua`
  - `/mnt/d/WOW/Interface/AddOns/BrainOfCat/Cat/CatEvent-Warrior.lua`
  - `/mnt/d/WOW/Interface/AddOns/BrainOfCat/Contra_new/Contra_Onlogin.lua`
  - `/mnt/d/WOW/Interface/AddOns/BrainOfCat/Contra_new/Contra_Scrip_Warrior.lua`

Live Linux bridge binary: `./bin/o2obridge.seedfix-v29.route-fresh-pull.withdb.goamd64v1.linux-amd64`.

## Hard Rules
- Fix EVERY SINGLE ONE of the 10 P0 issues (`P0-01 .. P0-10`) plus `P1-01` (lightweight provenance), `P1-03`, `P1-04`, `P1-06`, `P1-07` (lightweight wake-source & dev-smoke label), AND the 2 stale `18499` assertions in `tests/test_offline_route_d15_source_pool_v1.py`.
- Do NOT break any existing passing tests!
- Do NOT touch files outside `/mnt/d/WOW/Interface/AddOns/BrainOfCat/o2o-dps/`.
- Do NOT run `git commit` or `git push` (Neon will review `git diff` and commit).
- Every single P0 fix MUST have an explicit regression test (including live `o2obridge` v29 reproduction tests matching the Tier-L audit counterexamples so every previously reproduced failure is now proved CLOSED!).

---

## Exact Surgical Fixes Required

### 1. P0-01 + P1-06: Harden Gate 1 Capability Parity Receipt (`track_a_capability_parity_receipt_v1.py`, `cat_warrior_evil_policy_v1.py`, `contra260817_xxkbz_policy_v1.py`, `track_a_native_capabilities_v1.py`)
- Generate receipts directly from the loaded native session / request + bound policy profile (NEVER blindly trusting arbitrary caller-supplied permission booleans that diverge from the bound profile!).
- Record permissions **per slot and per resource** (`trinket_slot_13`, `trinket_slot_14`, `death_wish`, `recklessness`, `sweeping_strikes`, `mighty_rage_potion`, `goblin_sapper_charge`, `juju_flurry`), including boss-only restrictions, stage trigger reachability, and macro vs micro resource ownership.
- **Reject unknown / unreachable triggers** (e.g. Contra burst stage with `trigger_buff="not_a_buff"` or unmapped activation binding MUST fail Gate 1 validation instead of silently counting as enabled!).
- Bind every target's `(guid, target_index, classification, name, max_hp)` to the authoritative scenario registry and hash the **complete encounter + dynamic environment + armor timeline + base armor** alongside the raid build! (Two runs with base armor producing 605 vs 2605 effective armor MUST fail parity!).
- Track per-resource runtime readiness & eligibility evidence accurately (do NOT increment trinket readiness on unrelated observations when the trinket isn't actually activatable!).
- Fix scalar-only serializer (`track_a_capability_parity_receipt_v1.py:24-28,124`) to canonicalize nested `miscConsumes` cleanly (supporting Juju Flurry `16322` quantity/CD evidence and explicitly marking GNPP `17546` as unsupported-in-v29 while preserving its shared potion-clock impact).
- Record explicit `sweeping_stance_mode` provenance (`"source_faithful"` vs `"v29_30rage_adapted"`) per P1-01.

### 2. P0-02 + P0-07 + P0-08 + P0-09 + P1-03 + P1-04: Harden Continuous Route Replay, Shared Trinket Clocks, Loader Accounting, & Acceptance-Driven `M_E` Queue (`continuous_route_replay_v1.py`, `raid_cooldown_schedule_v1.py`, `track_a_mvp_scenarios_v1.py`, `track_a_native_capabilities_v1.py`, `sim_bridge_dynamic_v3.py`)
- **P0-02 (Paired route scoring Gate 1 enforcement)**: In paired route evaluation (`continuous_route_replay_v1.py:1738-1836`), enforce verified parity of Gate 1 capability receipts (canonical cooldown bindings, initial resource stock, permissions, prior activation offsets `initial_cooldown_offsets_ms`, and initial remaining clocks) BEFORE computing damage deltas in BOTH frozen and online modes! Reject missing or unequal stock/cooldowns (e.g., 1 potion vs 0 potions, or asymmetric `-40000ms` historical offset)!
- **P0-07 (Strict causal encounter advancement in `online_reschedule`)**:
  - Advance encounter ownership EXCLUSIVELY from applied native death-gate receipts & live target membership (NEVER dispatch Wave `k+1` operations while Wave `k` is still alive / before Wave `k+1`'s death gate has actually fired!).
  - Compute encounter-local elapsed time strictly from the actual native unlock timestamp of that wave.
  - Terminate predecessor scheduling at the death-gate boundary.
  - Reject same-seed downstream outcome-derived timing resolvers in online evaluation mode, and independently verify realized encounter ownership during scoring!
- **P0-08 + P1-03 (True per-item personal + shared trinket cooldown model)**:
  - Replace hardcoded 20s shared trinket lock with exact v29-verified per-resource personal + shared-group clock spec in BOTH `track_a_native_capabilities_v1.py` / `continuous_route_replay_v1.py` AND `raid_cooldown_schedule_v1.py`:
    - `Badge of the Swarmguard` (`item=21670`, `spell=26480`): personal 180s, **independent (`shared_group=None`, `shared_lock_ms=0`)**
    - `Kiss of the Spider` (`item=22954`, `spell=28866`): personal 120s, `shared_group="offensive_trinket"`, **`shared_lock_ms=15_000`**
    - `Diamond Flask` (`item=20130`, `spell=24427`): personal 360s, `shared_group="offensive_trinket"`, **`shared_lock_ms=60_000`**
    - `Slayer's Crest` (`item=23041`, `spell=28777`): personal 120s, `shared_group="offensive_trinket"`, **`shared_lock_ms=20_000`**
    - `Earthstrike` (`item=21180`): personal 120s, `shared_group="offensive_trinket"`, **`shared_lock_ms=20_000`**
    - `Jom Gabbar` (`item=23570`, `spell=29602`): personal 120s, `shared_group="offensive_trinket"`, **`shared_lock_ms=20_000`**
  - Apply the EXACT same personal + shared lock spec to historical offsets (`{24427: -30000}` -> 30s remaining shared lock on Crest!), accepted runtime uses, DP allocation (also fixing typed `ActionRef(spell_id=...)` projection for Jom Gabbar & Diamond Flask!), and final verification.
- **P0-09 (Close raw loader inventory bypass)**:
  - Audit or prohibit tracked-cooldown activations during raw loading before the audited wrapper attaches, AND reconcile positive initial native cooldown clocks against the EXACT expected personal/shared remaining cooldown from `initial_cooldown_offsets_ms` (within small tolerance, NEVER accepting a 120,000ms native cooldown when history implies only 1ms remaining!).
- **P1-04 (Acceptance-driven single-use `M_E` occurrence queue)**:
  - In `track_a_mvp_scenarios_v1.py` + `continuous_route_replay_v1.py`: implement a stateful per-seed, per-lane `CausalMEOccurrenceQueueV1` that emits the next unconsumed trigger when `elapsed_ms >= trigger.min_elapsed_ms`, marks that occurrence consumed ONLY upon verified native acceptance callback, and refreshes live readiness after every activation (so dense polling on frame 15 fires Sweeping at intended offsets `128 / 32854 / 63339 ms`, NEVER spuriously at `128 / 30128 / 60128 ms`!).

### 3. P0-03 + P0-04 + P0-05: Exact Lua Fidelity Fixes for `Cat (WarriorEvil)` & `Contra_new (XXKBZ)` (`cat_warrior_evil_policy_v1.py`, `contra260817_xxkbz_policy_v1.py`, `track_a_native_capabilities_v1.py`, `track_a_historical_build_v1.py`)
- **P0-03 (Cat Execute/Slam interrupt & queue cancel)**:
  - Separate **ordinary Execute eligibility** (works on bosses & non-bosses below 20% HP regardless of `ExecuteWithoutMonster`) from the **early non-boss Slam-interrupt Execute branch** (`WarriorEvil.lua:383-394`: ONLY interrupts an active Slam cast for non-boss Execute when `execute_nonboss_enabled` is True; NEVER interrupts Slam on a solo boss below 20% HP!).
  - Preserve exact Lua WW and Flurry ordering (`WarriorEvil.lua:396-446`).
  - Remove the erroneous queue-cancel on `<20%` HP or preferred-strike flip at high rage (100 rage)! Restrict `cancel_queue` strictly to a documented **low-rage protection condition** (matching `ROADMAP.md` & `Cat/WarriorEvil.lua`).
  - Update the contradictory assertions in `tests/test_track_a_policies_and_p0_v1.py:385-392,407-413` to test exact Lua behavior (boss vs non-boss, option enabled/disabled, 19.9% vs 20%, and NO cancel at 100 rage!).
- **P0-04 (Equipment-dependent Cleave, HS, WW thresholds & 3pc Brotherhood)**:
  - Derive set-bonus counts (specifically 3pc Brotherhood of the Light / T3.5 items present in `N_trash` and `J_route` — inspect exact item IDs from `Cat/CatEvent-Warrior.lua:57-61,614-628,650-653` and `Contra_new/Contra_Onlogin.lua:161-168`!) automatically from the equipped 17-slot gear at session init and every gear transition.
  - Maintain **separate Lua decision costs** vs native simulator legality:
    - Cat Cleave decision cost = **20** (NOT 17; Ravager adjustment is commented out in Lua!).
    - Cat 3pc Brotherhood reduces HS & WW decision costs by **5** (`Cat/CatEvent-Warrior.lua`).
    - Contra automatically receives derived `set_bonus_count` (instead of silently defaulting to `0` when 3pc is equipped!).
- **P0-05 (Cat `MPInCombatTime` reset on target change)**:
  - Track Cat's last combat-entry OR in-combat target-change timestamp in policy memory (`Cat/CatEvent.lua:335-368`, `WarriorEvil.lua:22,114-129`). Reset the `>3.0s` trinket eligibility delay whenever the active target GUID changes, while preserving native item & shared cooldowns!

### 4. P0-06: Eliminate Empirical Armor Double-Counting on Manual Sunder (`track_a_historical_build_v1.py`, `track_a_native_capabilities_v1.py`, `cat_warrior_evil_policy_v1.py`, `contra260817_xxkbz_policy_v1.py`)
- When absolute empirical `effective_armor_events` own target armor (`armor_ownership="empirical_events"`), **mask manual Sunder Armor (`11597`) consistently across ALL lanes** (Cat, Contra, Ours, and session action filter), record `manual_sunder_masked=True` in the Gate 1 receipt, and verify on live v29 that empirical armor never dips (`605 -> 155`) or drifts on expiry (`1750 -> 1300 -> 1750 -> 2200`)!

### 5. P0-10: Fix Legacy Contra `_OFF_GCD_NAMES` Fallback (`contra260817_fury_full_policy_v3.py`, `tests/test_contra260817_fury_full_policy_v3.py`)
- Remove `"狂暴之怒"` / `"warrior.berserker_rage"`, `"鲁莽"` / `"warrior.recklessness"`, and `"死亡之愿"` / `"warrior.death_wish"` from `_OFF_GCD_NAMES` fallback in `contra260817_fury_full_policy_v3.py`! Default to canonical ON-GCD lane classification for all three and update the single stale assertion at `tests/test_contra260817_fury_full_policy_v3.py:542-547`.

### 6. P1-07 & Stale `18499` D15 Tests (`sim_bridge_dynamic_v3.py`, `track_a_native_regression_v1.py`, `tests/test_offline_route_d15_source_pool_v1.py`)
- Add `"ROUTE_DEATH_GATE_UNLOCK"` to the accepted wake-source enum/parser in `sim_bridge_dynamic_v3.py:1351` (or wherever idle wake receipts are validated) so Case 6's idle receipt parses cleanly without rejecting the native v6 death-gate unlock!
- In `track_a_native_regression_v1.py`: explicitly distinguish `"development_smoke"` vs `"full_historical_reproduction"` provenance in the report, add structured HP-mismatch counters (instead of exception-string scraping), and add an explicit hasted/canceled Slam swing-timer assertion to Case 8.
- In `tests/test_offline_route_d15_source_pool_v1.py:138,158`: update the 2 assertions that expected upstream `offline_wave_policy_v1.py` to still misclassify `18499` as `"off_gcd"` (now upstream natively classifies `18499` as `"gcd"`, while the legacy compact-pool repair test can construct a raw `"off_gcd"` dict row directly to still test backward-compatible repair of stale pools!).

---

## Mandatory Verification Before Finishing
Run the full integrated test suite inside `/mnt/d/WOW/Interface/AddOns/BrainOfCat/o2o-dps` and report exact counts (expecting **0 unexpected failures**; only the 3 WSL-incompatible hardcoded `D:\WOW\WTF\...` tests in `test_cat_fury_full_policy_readiness_v4.py` may be excluded via `-k` with explicit note):
```bash
PYTEST_DISABLE_PLUGIN_AUTOLOAD=1 python3 -B -m pytest -p no:cacheprovider -q \
  tests/test_track_a_policies_and_p0_v1.py \
  tests/test_track_a_macro_scenarios_and_gate0_v1.py \
  tests/test_cat_fury_full_policy_rollout_v5.py \
  tests/test_cat_fury_ordered_sink_executor_v5.py \
  tests/test_contra260817_fury_full_policy_v3.py \
  tests/test_contra260817_fury_full_policy_rollout_v4.py \
  tests/test_contra260817_external_press_pilot_v1.py \
  tests/test_upper_kara_incantagos_v4_cat_binding_v1.py \
  tests/test_contra260817_incantagos_v4_reactive_session_v1.py \
  tests/test_offline_route_baseline_program_v1.py \
  tests/test_chronicle_external_historical_fury_policy_v3.py \
  tests/test_exact_historical_fury_wowsims_request_v1.py \
  tests/test_raid_cooldown_schedule_v1.py \
  tests/test_continuous_route_replay_v1.py \
  tests/test_upper_kara_burst_route_train_eval_v1.py \
  tests/test_offline_route_d15_*.py \
  tests/test_development_offline_route_d15_*.py \
  tests/test_responsive_team_bridge_adapter_v1.py \
  -k 'not test_real_v12_ and not test_real_v26_ and not test_real_bridge_'
```
Also report explicit pass/fail verification for ALL 10 P0 counterexamples (`P0-01 .. P0-10`)!
