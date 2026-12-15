from copy import deepcopy
import json
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

import pytest

from scripts import development_offline_route_d15_campaign_v1 as campaign
from o2o_dps.offline_route_program_v1 import route_wave_program_from_dict_v1
from o2o_dps.offline_wave_feedback_fragments_v1 import FragmentWaveProgramV1
from o2o_dps.offline_wave_source_fragment_program_v1 import SourceFragmentWaveProgramV1
from test_offline_route_d13_search_v1 import _inputs


def test_seed_cohorts_are_paired_and_disjoint():
    selection = campaign.SELECTION_PAIRS
    heldout = campaign.HELDOUT_PAIRS
    assert len(selection) == 32
    assert len(heldout) == 512
    assert all(b - a == 100000 for a, b in (*selection, *heldout))
    assert not set(sum(selection, ())) & set(sum(heldout, ()))
    assert not set(campaign.PREFLIGHT_PAIR) & set(sum((*selection, *heldout), ()))
    assert campaign.G2_SELECTION_PAIRS == tuple((2026120201 + i, 2026220201 + i) for i in range(32))
    assert not set(sum(campaign.G2_SELECTION_PAIRS, ())) & set(sum((*selection, *heldout), ()))
    assert not set(campaign.PREFLIGHT_PAIR) & set(sum(campaign.G2_SELECTION_PAIRS, ()))


def test_scene_freezes_its_own_full_baselines_and_explicit_start():
    frozen = {"summary": {"player_start_state": {"profile_id": "ZERO", "player_state": {"rage": 0}}},
              "request": {"equipment": [1, 2]}}
    scenario = SimpleNamespace(frozen_case_v1=lambda: deepcopy(frozen), wave_id="real-wave",
        scenario_id="scene-zero", source_build_identity={"build_id": "actual-build"},
        case=SimpleNamespace(dynamic_config=SimpleNamespace(idle_advance_horizon_ms=6109)))
    programs = {name: SimpleNamespace(program_id=name, behavior_key=lambda: "wire",
        to_dict=lambda: {"program": "full-source"}) for name in ("CAT", "CONTRA_NEW", "CONTRA_DEPLOYED")}
    panel = {"manifests": [{"candidate_id": "full"}], "coverage": {}}
    with patch.object(campaign, "freeze_native_inventory_baseline_programs_from_named_route_v1",
            return_value=programs) as freeze, patch.object(campaign.standalone,
            "select_standalone_guides_v1", return_value=("parent-a", "parent-b")), \
            patch.object(campaign, "build_d15_block_panel_v1", return_value=panel) as search, \
            patch.object(campaign, "build_d15_single_wave_contract_v1", return_value={"contract": True}) as contract:
        scene = campaign.build_scene_v1(scenario, source_pool={"coverage": {"raid_count": 3}},
            metadata={"units": []}, exact_build={"request": {}}, metadata_identity="existing-id",
            deployed_binding={"deployed": True})
    assert freeze.call_args.args[0] == frozen
    assert len(search.call_args.args[3]["manifests"]) == 3
    assert search.call_args.kwargs["candidate_budget"] == 128
    assert contract.call_args.kwargs["selection_seed_pairs"] == campaign.SELECTION_PAIRS
    assert scene["evaluation_context"] == {
        "wave_id": "real-wave", "build_identity": {"build_id": "actual-build"},
        "start_context": frozen["summary"]["player_start_state"],
        "horizon_ms": 6109, "horizon_semantics": campaign.HISTORICAL_BOUNDARY}
    assert "predecessor" not in scene["contract"]


def _generation_fixture():
    baselines, pool, nominee, _ = _inputs()
    for index, manifest in enumerate(pool["parent_manifests"]):
        manifest["source_guide"] = {"player_guid": f"donor-{index}", "wave_id": f"donor-wave-{index}"}
    pool["coverage"].update(matched_instance_count=3, matched_wave_count=12,
        source_parent_actor_count=4, library_fragment_count=len(pool["fragments"]))
    panel = campaign.build_d15_block_panel_v1(1, [nominee, *pool["parent_manifests"]], pool, baselines)
    frozen = {"summary": {"player_start_state": {"profile_id": "ZERO"}, "target_count": 1},
        "request": {"same_equipment": [1, 2], "same_talents": "known"}}
    context = {"wave_id": "wave70", "build_identity": {"gear_segment": "same"},
        "start_context": {"profile_id": "ZERO", "rage": 0}, "horizon_ms": 6109,
        "horizon_semantics": campaign.HISTORICAL_BOUNDARY}
    scene = {"scene_id": "scene-zero", "frozen_case_v1": frozen,
        "evaluation_context": context, "panel": panel}
    state = {"campaign_id": campaign.G2_SOURCE_CAMPAIGN_ID, "scenario_id": scene["scene_id"],
        "selection_receipt": {"campaign_id": campaign.G2_SOURCE_CAMPAIGN_ID, "scenario_id": scene["scene_id"]}}
    return scene, pool, state


def test_generation_two_preserves_exact_scene_baselines_and_native_elite_parents():
    old, pool, state = _generation_fixture()
    parents = [next(row for row in old["panel"]["manifests"]
        if isinstance(route_wave_program_from_dict_v1(row["program"]), kind))
        for kind in (FragmentWaveProgramV1, SourceFragmentWaveProgramV1)]
    elites = {"parent_manifests": parents, "coverage": {
        "available_non_source_native_group_count": 2, "search_parent_status": "NATIVE_DISTINCT_PARENTS_SELECTED"}}
    snapshot = deepcopy(old)
    with patch.object(campaign, "freeze_native_inventory_baseline_programs_from_named_route_v1",
            side_effect=AssertionError("G2 must not refreeze source authority")):
        new = campaign.build_generation_scene_v1(old, source_pool=pool, elites=elites, search_state=state)
    assert old == snapshot
    assert new["frozen_case_v1"] == old["frozen_case_v1"]
    assert new["evaluation_context"] == old["evaluation_context"]
    assert campaign.baseline_manifests_v1(new["panel"]) == campaign.baseline_manifests_v1(old["panel"])
    by_id = {row["candidate_id"]: row for row in new["panel"]["manifests"]}
    assert all(by_id[row["candidate_id"]] == row for row in parents)
    assert new["panel"]["generation"] == 2 and len(new["panel"]["manifests"]) == 131
    coverage = new["panel"]["coverage"]
    assert coverage["independent_guide_seeded_every_generation"]
    assert coverage["independent_mutation_slots_used"] >= coverage["independent_mutation_slot_minimum"]
    assert new["search_lineage"]["parent_source"] == "G1_NATIVE_DISTINCT_ELITES"
    assert new["contract"]["campaign_id"] == campaign.G2_CAMPAIGN_ID
    assert new["contract"]["paired_seed_cohorts"]["selection"][0] == {
        "simulator_seed": 2026120201, "teammate_seed": 2026220201}
    assert len(new["contract"]["paired_seed_cohorts"]["heldout"]) == 512
    new["frozen_case_v1"]["request"]["same_equipment"].append(3)
    assert old == snapshot


def test_source_only_native_collapse_reseeds_offline_guides_and_keeps_quarter_independent_edits():
    old, pool, state = _generation_fixture()
    elites = {"parent_manifests": [], "coverage": {
        "available_non_source_native_group_count": 0,
        "search_parent_status": "NO_NON_SOURCE_NATIVE_PARENT_RETAIN_FULL_BASELINES"}}
    new = campaign.build_generation_scene_v1(old, source_pool=pool, elites=elites, search_state=state)
    assert new["search_lineage"]["parent_source"] == "G1_NATIVE_SOURCE_ONLY_RESEEDED_OFFLINE_GUIDES"
    assert new["search_lineage"]["parent_candidate_ids"] == [row["candidate_id"]
        for row in campaign.standalone.select_standalone_guides_v1(pool, limit=2)]
    coverage = new["panel"]["coverage"]
    assert coverage["independent_mutation_slots_used"] >= coverage["independent_mutation_slot_minimum"]
    for manifest in pool["parent_manifests"]:
        preserved = next(row for row in new["panel"]["manifests"] if row["candidate_id"] == manifest["candidate_id"])
        assert preserved["source_guide"] == manifest["source_guide"]
        assert preserved["program"]["tail"] == manifest["program"]["tail"]


def test_wrong_scene_or_changed_elite_is_not_admitted_as_next_generation():
    old, pool, state = _generation_fixture()
    parents = [next(row for row in old["panel"]["manifests"] if row["candidate_id"] not in campaign.FULL_SOURCE_IDS)]
    elites = {"parent_manifests": deepcopy(parents), "coverage": {}}
    wrong = deepcopy(state)
    wrong["scenario_id"] = "other-scene"
    with pytest.raises(ValueError, match="completed G1 scene"):
        campaign.build_generation_scene_v1(old, source_pool=pool, elites=elites, search_state=wrong)
    elites["parent_manifests"][0]["source_guide"] = {"invented": True}
    with pytest.raises(ValueError, match="exact frozen G1 manifest"):
        campaign.build_generation_scene_v1(old, source_pool=pool, elites=elites, search_state=state)
    with pytest.raises(ValueError, match="explicit native source-only fallback"):
        campaign.build_generation_scene_v1(old, source_pool=pool,
            elites={"parent_manifests": [], "coverage": {"available_non_source_native_group_count": 2,
                "search_parent_status": "NATIVE_DISTINCT_PARENTS_SELECTED"}}, search_state=state)


def _write(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data), encoding="utf-8")


def test_node_generation_reads_existing_compact_artifacts_and_freezes_without_stage5_rescan(tmp_path, monkeypatch):
    old, pool, state = _generation_fixture()
    old_scenes = [{**deepcopy(old), "scene_id": f"scene-{index}"} for index in range(8)]
    previous_path = tmp_path / campaign.remote.RESULTS_RELATIVE / campaign.G2_SOURCE_CAMPAIGN_ID / "campaign.json"
    folder = previous_path.parent / "selection"
    previous = {"schema": "development_offline_route_d15_campaign/v1", "campaign_id": campaign.G2_SOURCE_CAMPAIGN_ID,
        "scenes": old_scenes, "result_directory": str(folder), "source_authority_path": "existing-authority",
        "runtime_inputs": {"runtime_store": "existing-model", "bridge": "existing-native"}}
    _write(previous_path, previous)
    _write(previous_path.parent / "normalized-source-pools.json",
        {"pools_by_wave_id": {"wave70": pool}})
    # Neither the failed original scores nor its old off-GCD pool may enter G2.
    _write(tmp_path / campaign.CAMPAIGN_RELATIVE, {"campaign_id": "negative-original-do-not-read"})
    _write(tmp_path / campaign.remote.RESULTS_RELATIVE / campaign.preparation.PREPARATION_FILENAME,
        {"pools_by_wave_id": {"wave70": {"wrong-old-pool": True}}})
    elites = {"parent_manifests": [], "coverage": {
        "available_non_source_native_group_count": 0,
        "search_parent_status": "NO_NON_SOURCE_NATIVE_PARENT_RETAIN_FULL_BASELINES"}}
    for index, scene in enumerate(old_scenes):
        current_state = deepcopy(state)
        current_state["scenario_id"] = current_state["selection_receipt"]["scenario_id"] = scene["scene_id"]
        _write(folder / f"scene-{index:02d}.search-state.json", current_state)
        _write(folder / f"scene-{index:02d}.elites.json", elites)
    monkeypatch.setattr(campaign.remote, "RUNTIME", str(tmp_path))
    monkeypatch.setattr(campaign.scenarios, "build_d15_wave_scenarios_v1",
        lambda **kwargs: pytest.fail("G2 must not scan Stage5 again"))
    monkeypatch.setattr(campaign.common, "smoke_args_v1",
        lambda *args: pytest.fail("G2 must not rediscover exact equipment/source authority"))
    result = campaign.prepare_generation_on_node_v1()
    frozen = json.loads(Path(result["campaign_path"]).read_text(encoding="utf-8"))
    assert result["campaign_id"] == campaign.G2_CAMPAIGN_ID and result["seed_shard_count"] == 256
    assert result["native_evaluation_count"] == 33536
    assert frozen["runtime_inputs"] == previous["runtime_inputs"]
    assert all(scene["frozen_case_v1"] == old["frozen_case_v1"] for scene in frozen["scenes"])
    assert all(scene["search_lineage"]["heldout_rows_consumed"] == 0 for scene in frozen["scenes"])
    assert all(scene["search_lineage"]["previous_campaign_id"] == campaign.G2_SOURCE_CAMPAIGN_ID
        and scene["search_lineage"]["source_pool_preparation_path"].endswith("normalized-source-pools.json")
        for scene in frozen["scenes"])
    assert all(scene["search_lineage"]["previous_elites_path"].endswith(f"scene-{index:02d}.elites.json")
        for index, scene in enumerate(frozen["scenes"]))
    assert campaign.prepare_generation_on_node_v1()["campaign_path"] == result["campaign_path"]


def test_missing_aggregate_artifact_does_not_trigger_offline_fallback(tmp_path, monkeypatch):
    previous_path = tmp_path / campaign.remote.RESULTS_RELATIVE / campaign.G2_SOURCE_CAMPAIGN_ID / "campaign.json"
    _write(previous_path, {"campaign_id": campaign.G2_SOURCE_CAMPAIGN_ID, "scenes": [
        {"scene_id": f"scene-{i}", "evaluation_context": {"wave_id": "wave70"}} for i in range(8)],
        "result_directory": str(previous_path.parent / "selection")})
    _write(previous_path.parent / "normalized-source-pools.json",
        {"pools_by_wave_id": {"wave70": {}}})
    monkeypatch.setattr(campaign.remote, "RUNTIME", str(tmp_path))
    with pytest.raises(FileNotFoundError):
        campaign.prepare_generation_on_node_v1()
    assert not (tmp_path / campaign.remote.RESULTS_RELATIVE / campaign.G2_CAMPAIGN_ID / "campaign.json").exists()


def test_negative_original_generation_is_not_a_supported_g2_source():
    with pytest.raises(ValueError, match="negative original G1"):
        campaign.prepare_generation_on_node_v1(source_campaign_id=campaign.CAMPAIGN_ID)
