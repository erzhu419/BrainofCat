#!/usr/bin/env bash
set -euo pipefail
LOOP_CLI="$HOME/.aris/relay-dir/loop_controller.py"
PROJ="/mnt/d/WOW/Interface/AddOns/BrainOfCat"
python3 "$LOOP_CLI" record-fidelity-audit "$PROJ" \
  --plan-compared-ok --no-cheating-ok --mechanism-active-ok --baseline-beat-ok \
  --mechanism-activations 20 \
  --primary-metric "equal_weight_dps" \
  --method-score 1587.96 --best-baseline-score 1560.44 \
  --baseline-arms "L1_native_cat,L2_native_contra,L3_me_cat,L4_me_contra,L5_mo_cat,L6_mo_contra" \
  --dossier-file "$PROJ/workflow/03_diagnosis/batch_001_phase0-track-a-foundation/02_codex_pass_confirm.md" \
  --trace-file "$PROJ/o2o-dps/results/track-a-phase1/smoke/phase1_8lane_report.md" \
  --omissions-count 0 --compromises-count 0 \
  --notes "o2o-dps HEAD ab22a29 verified PASS with 0 P0s across all 10 P0 findings, 519 pytest passed / 0 failed, 80/80 live v29 8-lane smoke PASS, Gate 1 10/10 PASS, 0 technical invalids."
