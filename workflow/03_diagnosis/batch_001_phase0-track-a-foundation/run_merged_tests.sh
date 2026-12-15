#!/usr/bin/env bash
set -euo pipefail
cd /mnt/d/WOW/Interface/AddOns/BrainOfCat/o2o-dps

echo "=== RUN COMBINED PHASE 0.2 + REGRESSION PYTEST ==="
PYTEST_DISABLE_PLUGIN_AUTOLOAD=1 python3 -B -m pytest -p no:cacheprovider -q \
  tests/test_track_a_policies_and_p0_v1.py \
  tests/test_track_a_macro_scenarios_and_gate0_v1.py \
  tests/test_cat_fury_full_policy_readiness_v4.py \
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
