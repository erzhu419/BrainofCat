"""Freeze per-wave D15 search inputs beside the server-side offline sources."""
from __future__ import annotations

from copy import deepcopy
from pathlib import Path
import sys
from typing import Any, Mapping

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from o2o_dps.deployed_contra_runtime_binding_v1 import load_deployed_contra_runtime_binding_v1
from o2o_dps.offline_route_baseline_program_v1 import freeze_native_inventory_baseline_programs_from_named_route_v1
from o2o_dps.offline_route_campaign_profile_v1 import D6_PROFILE
from o2o_dps.offline_route_d13_search_v1 import FULL_SOURCE_IDS, baseline_manifests_v1
from o2o_dps.offline_route_d15_search_v1 import build_d15_block_panel_v1
from o2o_dps.offline_route_d15_selection_v1 import (
    HISTORICAL_BOUNDARY, build_d15_single_wave_contract_v1,
)
from scripts import development_offline_route_d12_remote_v1 as files
from scripts import development_offline_route_d12_smoke_v1 as common
from scripts import development_offline_route_d15_environment_smoke_v1 as environment
from scripts import development_offline_route_d15_prepare_v1 as preparation
from scripts import development_offline_route_d15_scenarios_v1 as scenarios
from scripts import development_offline_route_d15_standalone_smoke_v1 as standalone
from scripts import development_offline_route_d6_remote_v1 as remote

CAMPAIGN_ID = "d15-wave-search-g1-v1"
CAMPAIGN_RELATIVE = remote.RESULTS_RELATIVE / CAMPAIGN_ID / "campaign.json"
SELECTION_PAIRS = tuple((2026120101 + i, 2026220101 + i) for i in range(32))
HELDOUT_PAIRS = tuple((2026123001 + i, 2026223001 + i) for i in range(512))
PREFLIGHT_PAIR = (2026120001, 2026220001)
G2_CAMPAIGN_ID = "d15-wave-search-g2-v1"
G2_SELECTION_PAIRS = tuple((2026120201 + i, 2026220201 + i) for i in range(32))
G2_SOURCE_CAMPAIGN_ID = "d15-wave-search-g1-mechanism-repair-v1"


def build_scene_v1(scenario: Any, *, source_pool: Mapping[str, Any],
        metadata: Mapping[str, Any], exact_build: Mapping[str, Any],
        metadata_identity: str, deployed_binding: Mapping[str, Any]) -> dict[str, Any]:
    frozen = scenario.frozen_case_v1()
    sources = freeze_native_inventory_baseline_programs_from_named_route_v1(
        frozen, metadata=metadata, exact_build=exact_build,
        source_metadata_artifact_sha256=metadata_identity,
        deployed_runtime_binding=deployed_binding)
    baselines = {"manifests": [{"candidate_id": program.program_id,
        "role": "SEARCHED", "behavior_key": program.behavior_key(), "program": program.to_dict()}
        for program in sources.values()]}
    parents = standalone.select_standalone_guides_v1(source_pool, limit=2)
    panel = build_d15_block_panel_v1(1, parents, source_pool, baselines, candidate_budget=128)
    context = {"wave_id": scenario.wave_id,
        "build_identity": deepcopy(dict(scenario.source_build_identity)),
        "start_context": deepcopy(frozen["summary"]["player_start_state"]),
        "horizon_ms": scenario.case.dynamic_config.idle_advance_horizon_ms,
        "horizon_semantics": HISTORICAL_BOUNDARY}
    # Keep paired input authority next to its real single-wave executable case.
    contract = build_d15_single_wave_contract_v1(campaign_id=CAMPAIGN_ID,
        scenario_id=scenario.scenario_id, evaluation_context=context,
        candidate_panel=panel, selection_seed_pairs=SELECTION_PAIRS,
        heldout_seed_pairs=HELDOUT_PAIRS)
    return {"scene_id": scenario.scenario_id, "frozen_case_v1": frozen,
        "evaluation_context": context, "panel": panel, "contract": contract,
        "source_pool_coverage": deepcopy(source_pool["coverage"])}


def campaign_summary_v1(campaign: Mapping[str, Any]) -> dict[str, Any]:
    return {"campaign_id": campaign["campaign_id"], "status": "FROZEN_NOT_SUBMITTED",
        "scene_count": len(campaign["scenes"]), "seed_shard_count":
            len(campaign["scenes"]) * len(campaign["seed_pairs"]),
        "native_evaluation_count": sum(len(scene["panel"]["manifests"])
            for scene in campaign["scenes"]) * len(campaign["seed_pairs"]),
        "seed_pair_count_per_scene": len(campaign["seed_pairs"]),
        "scenes": [{"scene_id": scene["scene_id"],
            "wave_id": scene["evaluation_context"]["wave_id"],
            "horizon_ms": scene["evaluation_context"]["horizon_ms"],
            "start_profile_id": scene["evaluation_context"]["start_context"]["profile_id"],
            "target_count": scene["frozen_case_v1"]["summary"]["target_count"],
            "lane_count": len(scene["panel"]["manifests"]),
            "branch_counts": scene["panel"]["coverage"].get("search_branch_candidate_counts"),
            "source_pool_coverage": {key: scene["source_pool_coverage"][key] for key in (
                "matched_instance_count", "matched_wave_count", "source_parent_actor_count",
                "library_fragment_count")} } for scene in campaign["scenes"]],
        "development_only": True, "heldout_executed": False,
        "deployment_authorized": False}


def build_generation_scene_v1(previous_scene: Mapping[str, Any], *,
        source_pool: Mapping[str, Any], elites: Mapping[str, Any],
        search_state: Mapping[str, Any], generation: int = 2,
        source_campaign_id: str = G2_SOURCE_CAMPAIGN_ID) -> dict[str, Any]:
    """Search around exact G1 elites while preserving each scene's authority.

    A source-only native collapse reuses the offline seeds. Missing aggregate
    artifacts or mismatched parents do not become this fallback.
    """
    if generation != 2:
        raise ValueError("this preparation freezes D15 generation 2")
    scene_id = previous_scene["scene_id"]
    if (search_state["campaign_id"] != source_campaign_id
            or search_state["scenario_id"] != scene_id
            or search_state["selection_receipt"]["campaign_id"] != source_campaign_id
            or search_state["selection_receipt"]["scenario_id"] != scene_id):
        raise ValueError("D15 G2 search state differs from its completed G1 scene")
    baselines = {"manifests": baseline_manifests_v1(previous_scene["panel"])}
    by_id = {row["candidate_id"]: row for row in previous_scene["panel"]["manifests"]}
    parents = deepcopy(list(elites["parent_manifests"]))
    if parents:
        if any(row["candidate_id"] not in by_id or row != by_id[row["candidate_id"]] for row in parents):
            raise ValueError("D15 G2 elite parent differs from its exact frozen G1 manifest")
        parent_source = "G1_NATIVE_DISTINCT_ELITES"
    else:
        coverage = elites["coverage"]
        if (coverage["available_non_source_native_group_count"] != 0 or
                coverage["search_parent_status"] != "NO_NON_SOURCE_NATIVE_PARENT_RETAIN_FULL_BASELINES"):
            raise ValueError("D15 G2 empty elites need the explicit native source-only fallback")
        parents = list(standalone.select_standalone_guides_v1(source_pool, limit=2))
        parent_source = "G1_NATIVE_SOURCE_ONLY_RESEEDED_OFFLINE_GUIDES"
    panel = build_d15_block_panel_v1(generation, parents, source_pool, baselines, candidate_budget=128)
    if baseline_manifests_v1(panel) != baselines["manifests"]:
        raise ValueError("D15 G2 changed a complete frozen G1 baseline")
    contract = build_d15_single_wave_contract_v1(campaign_id=G2_CAMPAIGN_ID,
        scenario_id=scene_id, evaluation_context=previous_scene["evaluation_context"],
        candidate_panel=panel, selection_seed_pairs=G2_SELECTION_PAIRS,
        heldout_seed_pairs=HELDOUT_PAIRS)
    lineage = {"generation": generation, "previous_campaign_id": source_campaign_id,
        "previous_scene_id": scene_id, "parent_source": parent_source,
        "parent_candidate_ids": [row["candidate_id"] for row in parents],
        "g1_elite_coverage": deepcopy(elites["coverage"]),
        "independent_guides_reseeded": True,
        "independent_mutation_slot_minimum": panel["coverage"]["independent_mutation_slot_minimum"],
        "previous_frozen_case_reused": True, "previous_evaluation_context_reused": True,
        "complete_baselines_reused_unchanged": list(FULL_SOURCE_IDS),
        "heldout_rows_consumed": 0}
    return {"scene_id": scene_id, "frozen_case_v1": deepcopy(previous_scene["frozen_case_v1"]),
        "evaluation_context": deepcopy(previous_scene["evaluation_context"]),
        "panel": panel, "contract": contract,
        "source_pool_coverage": deepcopy(source_pool["coverage"]), "search_lineage": lineage}


def prepare_generation_on_node_v1(generation: int = 2,
        source_campaign_id: str = G2_SOURCE_CAMPAIGN_ID) -> dict[str, Any]:
    """Freeze G2 from the repaired G1 and its stored, aligned source pools."""
    if generation != 2:
        raise ValueError("this preparation freezes D15 generation 2")
    if source_campaign_id == CAMPAIGN_ID:
        raise ValueError("the negative original G1 cannot seed D15 G2")
    results = Path(remote.RUNTIME) / remote.RESULTS_RELATIVE
    path = results / G2_CAMPAIGN_ID / "campaign.json"
    if path.exists():
        return {**campaign_summary_v1(files._read(path)), "campaign_path": str(path), "generation": generation}
    previous_path = results / source_campaign_id / "campaign.json"
    previous = files._read(previous_path)
    if previous["campaign_id"] != source_campaign_id or len(previous["scenes"]) != 8:
        raise ValueError("D15 G2 requires the eight-scene frozen source campaign")
    previous_folder = Path(previous["result_directory"])
    if not previous_folder.is_absolute():
        previous_folder = Path(remote.RUNTIME) / previous_folder
    prep_path = previous_path.parent / "normalized-source-pools.json"
    pools = files._read(prep_path)["pools_by_wave_id"]
    scenes = []
    for index, old_scene in enumerate(previous["scenes"]):
        search_state_path = previous_folder / f"scene-{index:02d}.search-state.json"
        elites_path = previous_folder / f"scene-{index:02d}.elites.json"
        scene = build_generation_scene_v1(old_scene,
            source_pool=pools[old_scene["evaluation_context"]["wave_id"]],
            elites=files._read(elites_path), search_state=files._read(search_state_path), generation=generation,
            source_campaign_id=source_campaign_id)
        scene["search_lineage"].update(previous_search_state_path=str(search_state_path),
            previous_elites_path=str(elites_path), source_pool_preparation_path=str(prep_path))
        scenes.append(scene)
    campaign = {"schema": previous["schema"], "campaign_id": G2_CAMPAIGN_ID,
        "generation": generation, "previous_campaign_path": str(previous_path), "scenes": scenes,
        "source_authority_path": previous["source_authority_path"],
        "runtime_inputs": deepcopy(previous["runtime_inputs"]),
        "seed_pairs": [{"simulator_seed": a, "teammate_seed": b} for a, b in G2_SELECTION_PAIRS],
        "result_directory": str(path.parent / "selection"),
        "development_only": True, "deployment_authorized": False, "heldout_rows_consumed": 0}
    files._freeze(path, campaign)
    summary = campaign_summary_v1(campaign)
    for compact, scene in zip(summary["scenes"], scenes):
        compact["parent_source"] = scene["search_lineage"]["parent_source"]
        compact["parent_candidate_ids"] = scene["search_lineage"]["parent_candidate_ids"]
    return {**summary, "campaign_path": str(path), "generation": generation}


def prepare_on_node_v1() -> dict[str, Any]:
    path = Path(remote.RUNTIME) / CAMPAIGN_RELATIVE
    if path.exists():
        return campaign_summary_v1(files._read(path))
    results = Path(remote.RUNTIME) / remote.RESULTS_RELATIVE
    authority_path = results / D6_PROFILE.authority_filename
    args = common.smoke_args_v1(authority_path, files._read(authority_path))
    prep = files._read(results / preparation.PREPARATION_FILENAME)
    metadata = files._read(Path(args.metadata))
    exact_build = files._read(Path(args.exact_build))
    deployed = load_deployed_contra_runtime_binding_v1(Path(args.deployed_runtime_binding))
    base_scenes = scenarios.build_d15_wave_scenarios_v1(stage5_path=args.stage5,
        metadata=metadata, exact_build=exact_build,
        buff_hypotheses=(scenarios.NORMAL_SHOUT,))
    scenes = [build_scene_v1(environment.controlled_scenario_v1(base, name, checkpoint),
        source_pool=prep["pools_by_wave_id"][base.wave_id], metadata=metadata,
        exact_build=exact_build, metadata_identity=Path(args.metadata).stem,
        deployed_binding=deployed) for base in base_scenes
        for name, checkpoint in environment.START_PROFILES]
    runtime_names = ("bridge", "simulator_root", "runtime_store", "result_sha256",
        "model_sha256", "stage5_content_sha256", "component_id", "max_decisions")
    campaign = {"schema": "development_offline_route_d15_campaign/v1",
        "campaign_id": CAMPAIGN_ID, "scenes": scenes,
        "source_authority_path": str(authority_path),
        "runtime_inputs": {name: str(getattr(args, name)) if isinstance(getattr(args, name), Path)
            else getattr(args, name) for name in runtime_names},
        "seed_pairs": [{"simulator_seed": a, "teammate_seed": b} for a, b in SELECTION_PAIRS],
        "result_directory": str(path.parent / "selection"),
        "development_only": True, "deployment_authorized": False}
    files._freeze(path, campaign)
    return campaign_summary_v1(campaign)


def prepare_preflight_on_node_v1() -> dict[str, Any]:
    """Separate spent proof inputs exercise both wave lengths and all kinds."""
    campaign_path = Path(remote.RUNTIME) / CAMPAIGN_RELATIVE
    campaign = files._read(campaign_path)
    selected = [campaign["scenes"][0], campaign["scenes"][-1]]
    for scene in selected:
        manifests = scene["panel"]["manifests"]
        selected_manifests = list(manifests[:3])
        for kind in ("FragmentWaveProgramV1", "SourceFragmentWaveProgramV1"):
            from o2o_dps.offline_route_program_v1 import route_wave_program_from_dict_v1
            selected_manifests.extend([row for row in manifests[3:]
                if type(route_wave_program_from_dict_v1(row["program"])).__name__ == kind][:2])
        scene["panel"] = {"manifests": selected_manifests,
            "coverage": {"preflight_only": True}}
        scene["contract"] = build_d15_single_wave_contract_v1(
            campaign_id=CAMPAIGN_ID + "-preflight", scenario_id=scene["scene_id"],
            evaluation_context=scene["evaluation_context"], candidate_panel=scene["panel"],
            selection_seed_pairs=(PREFLIGHT_PAIR,), heldout_seed_pairs=())
    campaign.update(campaign_id=CAMPAIGN_ID + "-preflight", scenes=selected,
        seed_pairs=[dict(zip(("simulator_seed", "teammate_seed"), PREFLIGHT_PAIR))],
        result_directory=str(campaign_path.parent / "preflight"), fresh_evaluation_evidence=False)
    preflight_path = campaign_path.with_name("preflight-campaign.json")
    files._freeze(preflight_path, campaign)
    return {"campaign_path": str(preflight_path), "scene_ids": [scene["scene_id"] for scene in selected],
        "lane_count": sum(len(scene["panel"]["manifests"]) for scene in selected)}
