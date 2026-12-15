from copy import deepcopy
import json
from pathlib import Path
import shlex
import tarfile
from types import SimpleNamespace

import pytest

from scripts import development_offline_route_d15_remote_v1 as runner


def _campaign(tmp_path):
    horizons = (6109, 15531, 6953, 43109)
    return {"campaign_id": "d15-test-g1", "scenes": [
        {"scene_id": f"wave-{i // 2}/start-{i % 2}", "frozen_case_v1": {"large": "not transferred"},
         "evaluation_context": {"wave_id": f"wave-{i // 2}", "build_identity": {"character": "focal"},
             "start_context": {"profile_id": f"start-{i % 2}"}, "horizon_ms": horizons[i // 2],
             "horizon_semantics": "HISTORICAL_OBSERVATION_BOUNDARY"},
         "panel": {"manifests": ["native panel"]}, "contract": {"scene": i}}
        for i in range(8)],
        "seed_pairs": [{"simulator_seed": 2026120101 + i, "teammate_seed": 2026220101 + i}
                       for i in range(32)], "result_directory": str(tmp_path / "selection")}


def test_one_real_scheduler_task_per_scene_seed_no_local_or_auto_trace_pull(tmp_path):
    campaign = _campaign(tmp_path)
    tasks = runner.build_task_specs_v1(campaign, campaign_remote_path="/node/campaign.json")
    assert len(tasks) == len({row["signature"] for row in tasks}) == 256
    assert {row["preferred_node"] for row in tasks} == set(runner.remote.NODES)
    seen = set()
    for row in tasks:
        assert (row["cpu"], row["ram_mb"], row["vram"]) == (4, 4096, 0)
        assert row["env"]["GOMAXPROCS"] == "1"
        assert row["allowed_nodes"] == list(runner.remote.NODES)
        assert "require_node" not in row and "result_dir" not in row
        argv = shlex.split(row["cmd"])
        assert "nohup" not in argv and "ssh" not in argv
        scene = argv[argv.index("--scene-id") + 1]
        pair = tuple(int(argv[argv.index(key) + 1]) for key in ("--simulator-seed", "--teammate-seed"))
        seen.add((scene, pair))
        assert argv[argv.index("--campaign") + 1] == "/node/campaign.json"
        assert argv[argv.index("--lane-workers") + 1] == "4"
    assert len(seen) == 256


def test_submit_longest_horizon_first_without_reindexing_shards_or_seeds(tmp_path):
    campaign = _campaign(tmp_path)
    before = deepcopy(campaign)
    tasks = runner.build_task_specs_v1(campaign, campaign_remote_path="/node/campaign.json")
    assert campaign == before
    assert [shlex.split(row["cmd"])[shlex.split(row["cmd"]).index("--scene-id") + 1]
            for row in tasks[::32]] == [campaign["scenes"][i]["scene_id"] for i in (6, 7, 2, 3, 4, 5, 0, 1)]
    assert tasks[0]["signature"].endswith("scene-06.seed-000")
    by_id = {row["signature"].rsplit("/", 1)[-1]: row for row in tasks}
    assert len(by_id) == 256
    for scene_index, scene in enumerate(campaign["scenes"]):
        for seed_index, pair in enumerate(campaign["seed_pairs"]):
            shard_id = f"scene-{scene_index:02d}.seed-{seed_index:03d}"
            argv = shlex.split(by_id[shard_id]["cmd"])
            assert argv[argv.index("--output") + 1].endswith(shard_id + ".json")
            assert argv[argv.index("--scene-id") + 1] == scene["scene_id"]
            assert int(argv[argv.index("--simulator-seed") + 1]) == pair["simulator_seed"]
            assert int(argv[argv.index("--teammate-seed") + 1]) == pair["teammate_seed"]
    assert runner.build_task_specs_v1(runner.campaign_projection_v1(campaign),
                                    campaign_remote_path="/node/campaign.json") == tasks


@pytest.mark.parametrize("kind", ("missing-scene", "duplicate-scene", "missing-seed", "duplicate-seed"))
def test_incomplete_or_duplicate_grid_is_not_submitted(tmp_path, kind):
    campaign = _campaign(tmp_path)
    if kind == "missing-scene":
        campaign["scenes"].pop()
    elif kind == "duplicate-scene":
        campaign["scenes"][-1] = deepcopy(campaign["scenes"][0])
    elif kind == "missing-seed":
        campaign["seed_pairs"].pop()
    else:
        campaign["seed_pairs"][-1] = deepcopy(campaign["seed_pairs"][0])
    with pytest.raises(ValueError, match="eight distinct|32 distinct"):
        runner.build_task_specs_v1(campaign, campaign_remote_path="/node/campaign.json")


def test_prepare_code_only_one_bundle_keeps_server_campaign_inline_data_remote(tmp_path, monkeypatch):
    monkeypatch.setattr(runner, "ROOT", tmp_path)
    for relative in ("o2o_dps/model.py", "scripts/worker.py", "offline_data/raw.csv", "results/trace.json"):
        path = tmp_path / relative
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text("content")
    bundled, commands = [], []
    def rsync(_scheduler, source, _destination):
        with tarfile.open(source) as archive:
            bundled.extend(archive.getnames())
    monkeypatch.setattr(runner.remote, "_rsync_file_v1", rsync)
    monkeypatch.setattr(runner.remote, "_run_control_command_v1", lambda _s, _n, command, **kwargs:
        commands.append(shlex.split(command)) or (0, "", ""))
    campaign = _campaign(tmp_path)
    monkeypatch.setattr(runner, "_invoke", lambda *_args, **_kwargs: runner.campaign_projection_v1(campaign))
    result = runner.prepare_v1(object(), "/node/campaign.json")
    assert bundled == ["o2o_dps/model.py", "scripts/worker.py"]
    assert [argv[0] for argv in commands] == ["mkdir", "tar"]
    assert result["status"] == "D15_CODE_STAGED_NO_TASKS_SUBMITTED"
    assert result["task_count"] == 256 and result["raw_data_transferred"] is False
    assert set(result["campaign"]["scenes"][0]) == {"scene_id", "seed_count", "evaluation_context"}
    assert result["campaign"]["scenes"][0]["evaluation_context"] == {"horizon_ms": 6109}


def test_submit_calls_true_bulk_scheduler_and_reuses_active_or_written_shards(tmp_path, monkeypatch):
    campaign = _campaign(tmp_path)
    campaign_remote_path = "/node/campaign.json"
    active_spec = runner.build_task_specs_v1(campaign, campaign_remote_path=campaign_remote_path)[1]
    calls, dispatched = [], []
    def invoke(_scheduler, function, _path, **kwargs):
        if function == "project_campaign_on_node_v1":
            return runner.campaign_projection_v1(campaign)
        return {"completed_shard_ids": ["scene-00.seed-000"]}
    monkeypatch.setattr(runner, "_invoke", invoke)
    def submit(args):
        specs = [json.loads(line) for line in Path(args.file).read_text().splitlines()]
        calls.append((args, specs))
        print(json.dumps({"count": len(specs), "submitted": [
            {"id": f"t{i:05d}"} for i in range(len(specs))]}))
    scheduler = SimpleNamespace(load_state=lambda: {"tasks": [{"signature": active_spec["signature"], "status": "running"}]},
        cmd_submit_jsonl=submit, cmd_dispatch=dispatched.append)
    result = runner.submit_v1(scheduler, campaign_remote_path, dispatch=True)
    assert result["submitted_count"] == 254
    assert calls[0][0].trusted is True and calls[0][0].json is True
    assert len(dispatched) == 1 and len(dispatched[0].dispatch_task_ids) == 254
    assert not any(row["signature"].endswith("scene-00.seed-000") or
                   row["signature"] == active_spec["signature"] for row in calls[0][1])
    assert result["automatic_result_pull_enabled"] is False


def test_complete_grid_does_not_register_or_dispatch_again(tmp_path, monkeypatch):
    campaign = _campaign(tmp_path)
    monkeypatch.setattr(runner, "_invoke", lambda _s, function, _p, **kwargs:
        runner.campaign_projection_v1(campaign) if function == "project_campaign_on_node_v1"
        else {"completed_shard_ids": [shard for shard, _scene, _pair in runner._shards(campaign)]})
    scheduler = SimpleNamespace(load_state=lambda: {"tasks": []},
        cmd_submit_jsonl=lambda *_args: pytest.fail("completed work submitted twice"),
        cmd_dispatch=lambda *_args: pytest.fail("unexpected dispatch"))
    assert runner.submit_v1(scheduler, "/node/campaign.json", dispatch=True)["submitted_count"] == 0


def test_status_counts_shared_files_once_ignores_unrelated_outputs(tmp_path, monkeypatch):
    monkeypatch.setattr(runner, "_result_directory", lambda campaign: Path(campaign["result_directory"]))
    campaign = _campaign(tmp_path)
    path = tmp_path / "campaign.json"
    runner._write(path, campaign)
    runner._write(tmp_path / "selection/scene-00.seed-000.json", {"rows": []})
    runner._write(tmp_path / "selection/other.json", {"rows": []})
    status = runner.status_on_node_v1(str(path))
    assert status["completed_shards"] == 1 and status["required_shards"] == 256
    assert status["shared_filesystem_counts_not_summed_across_nodes"] is True


def _install_outputs(tmp_path):
    campaign = _campaign(tmp_path)
    path = tmp_path / "campaign.json"
    runner._write(path, campaign)
    for shard_id, scene, pair in runner._shards(campaign):
        runner._write(tmp_path / "selection" / f"{shard_id}.json", {
            "schema": runner.SHARD_SCHEMA, "campaign_id": campaign["campaign_id"],
            "scene_id": scene["scene_id"], "cohort": "selection", **pair,
            "rows": [{"native": "kept on server", "candidate_id": "mock", "pair": pair, "technical_valid": True}]})
    return campaign, path


def test_aggregate_runs_each_context_selection_remote_returns_only_small_metrics(tmp_path, monkeypatch):
    from o2o_dps import offline_route_d15_selection_v1 as selection
    from o2o_dps import offline_route_d15_search_v1 as search
    monkeypatch.setattr(runner, "_result_directory", lambda campaign: Path(campaign["result_directory"]))
    _campaign_value, path = _install_outputs(tmp_path)
    seen = []
    def select(*, contract, selection_rows):
        seen.append((contract, selection_rows))
        return {"status": "D15_ONE_CANDIDATE_FROZEN_FOR_HELDOUT",
            "campaign_id": "d15-test-g1", "scenario_id": f"wave-{contract['scene'] // 2}/start-{contract['scene'] % 2}",
            "frozen_candidate": {"candidate_id": "best"}, "selection_seed_pair_count": 32,
            "selection_score": {"mean_successor_focal_effective_dps": 500,
                "mean_successor_focal_effective_damage": 1200,
                "comparisons_vs_complete_sources": {"cat": {"mean_focal_effective_dps_delta": 20,
                    "paired_focal_dps_deltas": ["not returned"]}}}, "native_rows": selection_rows,
            "candidate_summaries": [], "complete_source_candidate_ids": []}
    monkeypatch.setattr(selection, "select_d15_single_wave_candidate_v1", select)
    monkeypatch.setattr(search, "select_d15_elites_v1", lambda *_args: {"coverage": {
        "available_non_source_native_group_count": 0, "elite_candidate_ids": [],
        "search_parent_status": "NO_NON_SOURCE_NATIVE_PARENT_RETAIN_FULL_BASELINES"}})
    monkeypatch.setattr(search, "diverse_finalists_v1", lambda *_args: {"coverage": {"finalist_count_available": 0}})
    result = runner.aggregate_on_node_v1(str(path))
    assert len(seen) == 8 and all(len(rows) == 32 for _contract, rows in seen)
    assert result["completed_shards"] == 256 and result["cross_context_ranking_performed"] is False
    assert "native_rows" not in json.dumps(result) and "paired_focal_dps_deltas" not in json.dumps(result)
    assert len(tuple((tmp_path / "selection").glob("*.selection.json"))) == 8
    assert len(tuple((tmp_path / "selection").glob("*.search-state.json"))) == 8
    assert len(tuple((tmp_path / "selection").glob("*.elites.json"))) == 8
    assert len(tuple((tmp_path / "selection").glob("*.finalists.json"))) == 8


@pytest.mark.parametrize("failure", ("missing", "wrong-seed"))
def test_aggregate_cannot_silently_drop_missing_or_wrong_seed_shard(tmp_path, monkeypatch, failure):
    monkeypatch.setattr(runner, "_result_directory", lambda campaign: Path(campaign["result_directory"]))
    _campaign_value, path = _install_outputs(tmp_path)
    shard_path = tmp_path / "selection/scene-00.seed-000.json"
    if failure == "missing":
        shard_path.unlink()
    else:
        shard = runner._read(shard_path)
        shard["teammate_seed"] += 1
        runner._write(shard_path, shard)
    with pytest.raises(FileNotFoundError if failure == "missing" else ValueError):
        runner.aggregate_on_node_v1(str(path))


def test_aggregate_actual_selection_receipt_fields_and_three_baselines(tmp_path, monkeypatch):
    from o2o_dps.offline_route_d15_selection_v1 import build_d15_single_wave_contract_v1
    from test_offline_route_d15_selection_v1 import single_contract, _single_rows, NOMINEE
    monkeypatch.setattr(runner, "_result_directory", lambda campaign: Path(campaign["result_directory"]))
    campaign = _campaign(tmp_path)
    base = single_contract.__wrapped__()
    pairs = [(row["simulator_seed"], row["teammate_seed"]) for row in campaign["seed_pairs"]]
    for scene in campaign["scenes"]:
        scene["panel"] = {"manifests": deepcopy(base["candidate_manifests"])}
        scene["evaluation_context"] = deepcopy(base["evaluation_context"])
        scene["contract"] = build_d15_single_wave_contract_v1(campaign_id=campaign["campaign_id"],
            scenario_id=scene["scene_id"], evaluation_context=scene["evaluation_context"],
            candidate_panel={"manifests": base["candidate_manifests"]},
            selection_seed_pairs=pairs, heldout_seed_pairs=())
    path = tmp_path / "campaign.json"
    runner._write(path, campaign)
    by_scene = {scene["scene_id"]: _single_rows(scene["contract"]) for scene in campaign["scenes"]}
    for shard_id, scene, pair in runner._shards(campaign):
        rows = [row for row in by_scene[scene["scene_id"]] if
                (row["simulator_seed"], row["teammate_seed"]) == (pair["simulator_seed"], pair["teammate_seed"])]
        runner._write(tmp_path / "selection" / f"{shard_id}.json", {
            "schema": runner.SHARD_SCHEMA, "campaign_id": campaign["campaign_id"],
            "scene_id": scene["scene_id"], "cohort": "selection", **pair, "rows": rows})
    result = runner.aggregate_on_node_v1(str(path))
    assert len(result["scenes"]) == 8
    for scene in result["scenes"]:
        assert scene["frozen_candidate_id"] == NOMINEE
        assert scene["mean_focal_effective_dps"] == 60
        assert len(scene["baseline_scores"]) == len(scene["comparisons_vs_complete_sources"]) == 3
        assert scene["technical_valid_lane_count"] == 128 and scene["technical_invalid_lane_count"] == 0
        assert scene["runtime_equivalence_group_count"] == 2
        assert scene["distinct_non_source_native_group_count"] == scene["finalist_count"] == 1
        assert scene["elite_candidate_ids"] == [NOMINEE]
        state = runner._read(Path(scene["search_state_remote_path"]))
        elites = runner._read(Path(scene["elites_remote_path"]))
        finalists = runner._read(Path(scene["finalists_remote_path"]))
        assert state["selection_receipt"]["scenario_id"] == scene["scene_id"]
        assert elites["parent_manifests"][0]["candidate_id"] == NOMINEE
        assert len(finalists["manifests"]) == 4
    from o2o_dps.offline_route_d15_search_v1 import build_d15_block_panel_v1
    from test_offline_route_d13_search_v1 import _inputs
    baselines, pool, _nominee, _old = _inputs()
    next_panel = build_d15_block_panel_v1(2, elites["parent_manifests"], pool, baselines, candidate_budget=16)
    assert NOMINEE in {row["candidate_id"] for row in next_panel["manifests"]}
    assert next_panel["generation"] == 2 and next_panel["candidate_count"] == 16


def test_search_state_retains_invalid_sources_and_uncaptured_candidates_but_does_not_group_them():
    from o2o_dps.offline_route_d13_search_v1 import FULL_SOURCE_IDS
    from o2o_dps.offline_route_d15_selection_v1 import select_d15_single_wave_candidate_v1
    from o2o_dps.offline_route_d15_search_v1 import select_d15_elites_v1, diverse_finalists_v1
    from test_offline_route_d15_selection_v1 import single_contract, _single_rows, NOMINEE
    contract = single_contract.__wrapped__()
    rows = _single_rows(contract, overrides={(FULL_SOURCE_IDS[1], 0): {
        "valid": False, "reason": "CONTRA_TARGET_INIT_FAILED"}})
    receipt = select_d15_single_wave_candidate_v1(contract=contract, selection_rows=rows)
    state = runner.build_scene_search_state_v1(receipt=receipt, endpoint_rows=rows)
    grouped_ids = {candidate_id for group in state["runtime_equivalence_groups"]["groups"]
                   for candidate_id in group["member_candidate_ids"]}
    assert FULL_SOURCE_IDS[1] not in grouped_ids
    assert len(state["selection_receipt"]["candidate_summaries"]) == 4
    assert state["runtime_grouping_excluded_candidates"] == [{"candidate_id": FULL_SOURCE_IDS[1],
        "reason": "TECHNICAL_INVALID_ENDPOINT_RETAINED"}]
    panel = {"manifests": contract["candidate_manifests"]}
    assert select_d15_elites_v1(state, panel)["coverage"]["elite_candidate_ids"] == [NOMINEE]
    assert len(diverse_finalists_v1(state, panel)["manifests"]) == 4
    for row in rows:
        if row["candidate_id"] == NOMINEE:
            row.pop("successor_execution_phenotype", None)
    state = runner.build_scene_search_state_v1(receipt=receipt, endpoint_rows=rows)
    assert {row["candidate_id"] for row in state["runtime_grouping_excluded_candidates"]} == {FULL_SOURCE_IDS[1], NOMINEE}
    assert select_d15_elites_v1(state, panel)["parent_manifests"] == []
    assert len(diverse_finalists_v1(state, panel)["manifests"]) == 3
