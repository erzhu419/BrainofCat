# Neon Surgical Harness — Phase 0.5 Final Polish: Close Remaining 4 Audit Items + MOTD-Proof HPC Transport

## Working Directory
`/mnt/d/WOW/Interface/AddOns/BrainOfCat/o2o-dps` (branch `brainofcat/v2-phase0`, currently at `7202865`).

Read-only reference:
- Final audit report: `/mnt/d/WOW/Interface/AddOns/BrainOfCat/workflow/03_diagnosis/batch_001_phase0-track-a-foundation/02_codex_final_audit.md`

Live Linux bridge binary: `./bin/o2obridge.seedfix-v29.route-fresh-pull.withdb.goamd64v1.linux-amd64`.

## Hard Rules
- Keep ALL edits strictly minimal and inside `/mnt/d/WOW/Interface/AddOns/BrainOfCat/o2o-dps/`.
- Do NOT break any of the 481 passing tests!
- Do NOT run `git commit` or `git push`.
- Add explicit regression tests for every single item below.

---

## Exact 5 Surgical Fixes

### 1. Close `Phase1_Evaluator` `M_E` Bloodrage Queue Bypass (`track_a_native_capabilities_v1.py`, `track_a_phase1_control_v1.py`, `track_a_phase1_pilot_v1.py`)
- When Bloodrage (`2687`) is macro-owned (e.g., in `L3_me_cat` / `L4_me_contra` or `M_O`), Sweeping Strikes preparation MUST NEVER bypass the Bloodrage controller!
- Every macro-owned Bloodrage activation MUST be authorized by Bloodrage's own macro controller and MUST consume a matching accepted occurrence via `on_action_accepted(...)`.
- Add a regression test verifying on `S4` (`seed=2026121501`) and `S6` (`seed=2026121501`) that `L3_me_cat` and `L4_me_contra` fire Bloodrage ONLY at/after the exact `M_E` expert occurrence (`S4 >= 5111ms`; `S6` at most 1 Bloodrage at `>= 73109ms`, NEVER an unauthorized extra cast at `5250ms`!).

### 2. Eliminate Route Transition Scoring Bias on `R1-B` and `R1-A` (`track_a_phase1_pilot_v1.py`, `track_a_phase1_environment_v1.py`, `track_a_phase1_stats_v1.py`)
- **`R1-B` (6-wave static gear)**: Remove the mismatched Python-only shadow rage-decay reserve (`_decay_reserve` / policy-vs-native rage divergence that allowed native Execute to spend reserved rage!). Run `R1-B` using **true native v29 rage directly** across the single continuous death-gated native session so policy-visible rage == native Execute rage at every millisecond (**0 rage-accounting discrepancy!**).
- **`R1-A` (5-wave route → Echo of Medivh)**: Run `R1-A` in **single-process native continuous v29 death-gated mode** using Narcissly's `N_boss` gear (`[23206, 23041]`) consistently across all 5 waves (so **0 active Death Wish / trinket aura duration is lost and 0 swing/proc state resets across wave transitions!**). Clearly tag `execution_mode = "continuous_native_death_gates_static_boss_gear"` in the shard, summary, and Markdown report! (Zero differential scoring bias across `L1..L8`!)
- Persist stronger per-lane Gate 1 receipt metadata (permissions + macro owners + armor ownership + execution mode) inside every shard JSON and verify it in `read_verified` (closing the `P1_NOTES` receipt persistence item!).

### 3. Close Final `P0-01` Temporal/Target Reachability Edge Case (`track_a_capability_parity_receipt_v1.py`)
- In `track_a_capability_parity_receipt_v1.py:373-420`, close BOTH reproduced counterexamples from `02_codex_final_audit.md`:
  1. **Boss-only + Sweeping-forbidden-on-boss contradiction**: If a burst stage requires BOTH `boss_only` (or boss target) AND `sweeping_strikes` active, while Sweeping cannot activate on a boss and no eligible non-boss target can legally be active primary before the boss dies, mark that stage structurally unreachable (`eligible = False`).
  2. **Temporal Sweeping-aura vs resource-ready window overlap**: Compute the latest possible Sweeping active window `[earliest_sweeping_ms, latest_sweeping_activation_ms + sweeping_aura_duration_ms]` (using v29 `10,000ms` duration when `>= 2` targets exist) and verify it overlaps `[resource_first_ready_ms, encounter_end_ms]` (so if the 2nd target disappears at `1,000ms` and Crest isn't ready until `20,000ms`, the Sweeping-dependent Crest stage is structurally unreachable!).
- Add regression tests reproducing BOTH counterexamples on live v29 and asserting Gate 1 rejects both!

### 4. Close Final `P0-09` Zero-Time Active-Aura Initial Witness Check (`continuous_route_replay_v1.py`)
- Close the zero-time `EagerPotionBridge` + GNPP historical-lock collision counterexample in BOTH `frozen_exact` and `online_reschedule` modes:
  - Inspect `initial_witness` active player auras (and/or require zero undeclared active on-use buff auras from any tracked consumable/trinket/cooldown — e.g. Mighty Rage `17528`, Slayer's Crest `28777`, Kiss `28866`, Jom Gabbar `29602`, Badge `26480`, Earthstrike `25891`, Diamond Flask `24427`, Death Wish `12328`, Recklessness `1719`, Bloodrage `2687`, Sweeping `12292` — unless explicitly declared in `initial_active_auras`) AND verify that an external historical offset for resource A (e.g. GNPP `17546`) CANNOT silently excuse a native active aura or personal cooldown from a different tracked resource B (e.g. Mighty Rage Potion `17528` buff active at `t=0`)!
- Add a regression test reproducing the exact `02_codex_final_audit.md` GNPP `{17546: -1000}` + zero-time `EagerPotionBridge` Mighty Rage counterexample and asserting BOTH `frozen_exact` and `online_reschedule` reject it!

### 5. Fix HPC Remote Transport for Slurm MOTD & Converge Default `L7/L8` Probes (`scripts/development_track_a_phase1_remote_v1.py`, `o2o_dps/track_a_phase1_control_v1.py`)
- **MOTD-proof HPC transport (`scripts/development_track_a_phase1_remote_v1.py`)**:
  - `node001` prints a multi-line Slurm MOTD table to stdout on every SSH login (breaking both `rsync` handshake AND bare `json.loads(stdout)`!).
  - In `_invoke(...)`: have the remote Python snippet print `print("TRACK_A_JSON:" + json.dumps(..., allow_nan=False))` on its own line, and parse ONLY the line starting with `"TRACK_A_JSON:"` (raising a clear diagnostic error with stdout/stderr tail if not found)!
  - In `stage_sources_v1(...)`: replace `remote._rsync_file_v1(...)` with a clean MOTD-proof SSH stdin transfer helper `_upload_file_ssh_v1(scheduler, local_path, remote_path)` that iterates `scheduler._ssh_base_arg_variants(remote.NODES[0])` and streams `local_path.read_bytes()` into `ssh ... "cat > <remote_path>.tmp && mv <remote_path>.tmp <remote_path>"` (retried on rc=255 / timeout, 100% immune to remote login MOTD!).
  - Add unit tests in `tests/test_development_track_a_phase1_remote_v1.py` verifying MOTD stdout stripping (`GRES ... \nTRACK_A_JSON:{"status":"STAGED"}`) and SSH stdin upload!
- **Data-driven Default `L7/L8` Probes (`track_a_phase1_control_v1.py`, `track_a_phase1_pilot_v1.py`)**:
  - Keep ALL 5 probes (`H1..H5`) intact and selectable via `--probes` for ablations!
  - Update the default probe tuple for `L7_probe_cat` & `L8_probe_contra` from `("H1", "H2", "H3", "H4", "H5")` (which suffered `-14%` from `H2/H4/H5` adding `+12s` GCD idle) to `("H1", "H3")` — specifically testing:
    - `H1`: Sweeping-Bloodrage 25->30 rage stance bridge (ONLY when Bloodrage is owned & legal!),
    - `H3`: High-rage stance-switch waste guard + AoE Cleave/WW threshold tuning (avoiding throwing away `>45` rage on Berserker->Battle Sweeping switches by spending a Cleave/WW first before dipping into Battle Stance!).
  - Clearly record active `probe_ids` in the shard, summary, and report!

---

## Mandatory Verification Before Finishing
1. Re-run the fresh local 2-seed live v29 8-lane smoke (`results/track-a-phase1/smoke/`, seeds `2026121501` & `2026121502`, all 5 scenarios × 8 lanes = 80 native runs), verifying:
   - **80/80 completed, 10/10 Gate 1 PASS, 0 technical invalids**
   - `L3/L4` S4/S6 Bloodrage fires strictly on expert occurrences!
   - `R1-A` & `R1-B` both run in clean single-process `continuous_native_death_gates` mode with 0 aura loss & 0 shadow-rage mismatch!
2. Run the FULL mandatory pytest suite inside `/mnt/d/WOW/Interface/AddOns/BrainOfCat/o2o-dps`:
```bash
PYTEST_DISABLE_PLUGIN_AUTOLOAD=1 python3 -B -m pytest -p no:cacheprovider -q \
  tests/test_track_a_policies_and_p0_v1.py \
  tests/test_track_a_macro_scenarios_and_gate0_v1.py \
  tests/test_track_a_phase1_pilot_v1.py \
  tests/test_development_track_a_phase1_remote_v1.py \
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
Report exact pass/fail counts AND the updated 2-seed live v29 8-lane smoke DPS table!
