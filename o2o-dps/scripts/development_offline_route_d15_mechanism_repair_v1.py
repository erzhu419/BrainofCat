"""Re-evaluate the D15 panel after two identified execution-model repairs.

The original failed search stays intact. This is a same-seed mechanism repair,
not fresh confirmation or a second generation selected from incomplete scores.
"""
from __future__ import annotations

from copy import deepcopy
from pathlib import Path
import sys
from typing import Any, Mapping

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from o2o_dps.offline_route_d13_search_v1 import FULL_SOURCE_IDS
from o2o_dps.offline_route_d15_search_v1 import build_d15_block_panel_v1
from o2o_dps.offline_route_d15_selection_v1 import build_d15_single_wave_contract_v1
from o2o_dps.offline_route_d15_source_pool_v1 import normalize_existing_d15_source_pool_v1
from scripts import development_offline_route_d12_remote_v1 as files
from scripts import development_offline_route_d15_campaign_v1 as generation
from scripts import development_offline_route_d15_prepare_v1 as preparation
from scripts import development_offline_route_d15_standalone_smoke_v1 as standalone
from scripts import development_offline_route_d6_remote_v1 as remote

CAMPAIGN_ID = "d15-wave-search-g1-mechanism-repair-v1"
CAMPAIGN_RELATIVE = remote.RESULTS_RELATIVE / CAMPAIGN_ID / "campaign.json"


def build_repaired_campaign_v1(original: Mapping[str, Any], *,
        normalized_pools: Mapping[str, Mapping[str, Any]], result_directory: str) -> dict[str, Any]:
    pairs = tuple((row["simulator_seed"], row["teammate_seed"]) for row in original["seed_pairs"])
    scenes = []
    for old_scene in original["scenes"]:
        pool = normalized_pools[old_scene["evaluation_context"]["wave_id"]]
        by_id = {row["candidate_id"]: row for row in old_scene["panel"]["manifests"]}
        baselines = {"manifests": [deepcopy(by_id[candidate_id]) for candidate_id in FULL_SOURCE_IDS]}
        parents = standalone.select_standalone_guides_v1(pool, limit=2)
        panel = build_d15_block_panel_v1(1, parents, pool, baselines, candidate_budget=128)
        old_heldout = old_scene["contract"]["paired_seed_cohorts"]["heldout"]
        contract = build_d15_single_wave_contract_v1(campaign_id=CAMPAIGN_ID,
            scenario_id=old_scene["scene_id"], evaluation_context=old_scene["evaluation_context"],
            candidate_panel=panel, selection_seed_pairs=pairs,
            heldout_seed_pairs=tuple((row["simulator_seed"], row["teammate_seed"]) for row in old_heldout))
        scene = deepcopy(dict(old_scene))
        scene.update(panel=panel, contract=contract, source_pool_coverage=deepcopy(pool["coverage"]))
        # Baseline source policy descriptors and all scenario/start inputs stay exact.
        if panel["manifests"][:3] != baselines["manifests"]:
            raise ValueError("mechanism repair changed a complete source baseline")
        scenes.append(scene)
    result = deepcopy(dict(original))
    result.update(campaign_id=CAMPAIGN_ID, scenes=scenes, result_directory=result_directory,
        derivation_receipt={
            "source_campaign_id": original["campaign_id"],
            "reason": "NATIVE_AOE_TARGET_INTRODUCTION_AND_BERSERKER_RAGE_GCD_LANE",
            "all_scenes_re_evaluated": True,
            "selection_seed_pairs_reused_for_mechanism_repair": True,
            "fresh_confirmation": False,
            "parent_scores_consumed": False,
            "invalid_original_rows_removed": False,
            "heldout_rows_consumed": 0,
            "original_campaign_overwritten": False,
        },
        implementation_revision="D15_EXACT_NATIVE_TARGET_PREFIX_AND_BERSERKER_RAGE_GCD")
    return result


def prepare_on_node_v1() -> dict[str, Any]:
    path = Path(remote.RUNTIME) / CAMPAIGN_RELATIVE
    if path.exists():
        campaign = files._read(path)
    else:
        original = files._read(Path(remote.RUNTIME) / generation.CAMPAIGN_RELATIVE)
        prep = files._read(Path(remote.RUNTIME) / remote.RESULTS_RELATIVE / preparation.PREPARATION_FILENAME)
        pools = {wave: normalize_existing_d15_source_pool_v1(pool)
                 for wave, pool in prep["pools_by_wave_id"].items()}
        campaign = build_repaired_campaign_v1(original, normalized_pools=pools,
            result_directory=str(path.parent / "selection"))
        campaign["runtime_inputs"]["failed_diagnostics_directory"] = str(path.parent / "private-failure-diagnostics")
        files._freeze(path, campaign)
        files._freeze(path.parent / "normalized-source-pools.json", {"pools_by_wave_id": pools})
    return {**generation.campaign_summary_v1(campaign),
        "campaign_remote_path": str(path), "derivation_receipt": campaign["derivation_receipt"]}
