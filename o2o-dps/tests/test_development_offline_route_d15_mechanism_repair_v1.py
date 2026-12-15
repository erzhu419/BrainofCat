from copy import deepcopy
from unittest.mock import patch

from scripts import development_offline_route_d15_mechanism_repair_v1 as repair


def test_repair_reuses_exact_inputs_and_seeds_without_consuming_scores_or_mutating_original():
    baselines = [{"candidate_id": candidate_id, "role": "RETENTION" if index == 0 else "SEARCHED",
        "program": {"source": candidate_id}} for index, candidate_id in enumerate(repair.FULL_SOURCE_IDS)]
    original = {"campaign_id": "original-g1", "seed_pairs": [{"simulator_seed": 101, "teammate_seed": 100101}],
        "runtime_inputs": {"bridge": "native"}, "scenes": [{"scene_id": "wave-zero",
            "frozen_case_v1": {"request": {"equipment": [1, 2]}, "checkpoint": {"rage": 0}},
            "evaluation_context": {"wave_id": "real-wave", "start": "controlled-zero"},
            "panel": {"manifests": baselines}, "contract": {"paired_seed_cohorts": {
                "heldout": [{"simulator_seed": 3001, "teammate_seed": 103001}]}}}]}
    snapshot = deepcopy(original)
    pool = {"coverage": {"native_gcd_lane_corrected": True}}
    with patch.object(repair.standalone, "select_standalone_guides_v1", return_value=("guide-a", "guide-b")), \
            patch.object(repair, "build_d15_block_panel_v1", return_value={"manifests": baselines}) as build, \
            patch.object(repair, "build_d15_single_wave_contract_v1", return_value={"fresh_contract": True}) as contract:
        result = repair.build_repaired_campaign_v1(original,
            normalized_pools={"real-wave": pool}, result_directory="node-only/repair/selection")
    assert original == snapshot
    assert result["campaign_id"] == repair.CAMPAIGN_ID
    assert result["seed_pairs"] == original["seed_pairs"]
    assert result["scenes"][0]["frozen_case_v1"] == original["scenes"][0]["frozen_case_v1"]
    assert result["scenes"][0]["evaluation_context"] == original["scenes"][0]["evaluation_context"]
    assert build.call_args.args[0] == 1
    assert build.call_args.kwargs["candidate_budget"] == 128
    assert contract.call_args.kwargs["heldout_seed_pairs"] == ((3001, 103001),)
    assert result["derivation_receipt"]["parent_scores_consumed"] is False
    assert result["derivation_receipt"]["heldout_rows_consumed"] == 0
