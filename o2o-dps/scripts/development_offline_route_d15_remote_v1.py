"""Register D15 scene/seed evaluations with scheduleurm; keep native data remote.

Preparation stages code only. Submission creates real scheduler tasks, rather
than detached SSH batches. The eight scene selections are reduced on the shared
CPU-node filesystem; only the small summary returns to the coordinator.
"""
from __future__ import annotations

import argparse
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from contextlib import redirect_stdout
import io
import json
from pathlib import Path, PurePosixPath
import shlex
import sys
import tarfile
import tempfile
from typing import Any, Mapping, Sequence

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from scripts import development_offline_route_d6_remote_v1 as remote

MODULE = "scripts.development_offline_route_d15_remote_v1"
WORKER = "scripts/development_offline_route_d15_native_seed_v1.py"
SHARD_SCHEMA = "development_offline_route_d15_native_seed/v1"
SUMMARY_FILENAME = "selection.summary.json"
ACTIVE = frozenset(("queued", "launching", "running"))


def _read(path: Path) -> dict[str, Any]:
    return json.loads(path.read_text(encoding="utf-8"))


def _write(path: Path, value: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def campaign_projection_v1(campaign: Mapping[str, Any]) -> dict[str, Any]:
    """Task planning does not need to transfer inline cases or candidate panels."""
    pairs = [dict(row) for row in campaign["seed_pairs"]]
    scenes = [{"scene_id": row["scene_id"], "seed_count": len(pairs),
               "evaluation_context": {"horizon_ms": row["evaluation_context"]["horizon_ms"]}}
              for row in campaign["scenes"]]
    if len(scenes) != 8 or len({row["scene_id"] for row in scenes}) != 8:
        raise ValueError("D15 search requires eight distinct frozen wave/start scenes")
    if len(pairs) != 32 or len({(row["simulator_seed"], row["teammate_seed"]) for row in pairs}) != 32:
        raise ValueError("D15 selection requires 32 distinct frozen paired seeds")
    return {"campaign_id": campaign["campaign_id"], "scenes": scenes,
            "seed_pairs": pairs, "result_directory": campaign["result_directory"]}


def project_campaign_on_node_v1(campaign_path: str) -> dict[str, Any]:
    return campaign_projection_v1(_read(Path(campaign_path)))


def _result_directory(campaign: Mapping[str, Any]) -> PurePosixPath:
    path = PurePosixPath(campaign["result_directory"])
    return path if path.is_absolute() else PurePosixPath(remote.RUNTIME) / path


def _shards(campaign: Mapping[str, Any]):
    for scene_index, scene in enumerate(campaign["scenes"]):
        for seed_index, pair in enumerate(campaign["seed_pairs"]):
            shard_id = f"scene-{scene_index:02d}.seed-{seed_index:03d}"
            yield shard_id, scene, pair


def build_task_specs_v1(campaign: Mapping[str, Any], *, campaign_remote_path: str,
                        ram_mb: int = 4096, lane_workers: int = 4) -> list[dict[str, Any]]:
    campaign = campaign_projection_v1(campaign)
    tasks = []
    family = f"BrainOfCat/{campaign['campaign_id']}"
    # Long waves enter the queue first, retaining original scene/seed indexes
    # for file names, task identities and the independently frozen panels.
    indexed_shards = sorted(enumerate(_shards(campaign)),
        key=lambda row: -row[1][1]["evaluation_context"]["horizon_ms"])
    for index, (shard_id, scene, pair) in indexed_shards:
        command = shlex.join([remote.REMOTE_PYTHON, "-u", "-B", f"{remote.RUNTIME}/{WORKER}",
            "--campaign", campaign_remote_path, "--scene-id", scene["scene_id"],
            "--simulator-seed", str(pair["simulator_seed"]),
            "--teammate-seed", str(pair["teammate_seed"]),
            "--lane-workers", str(lane_workers),
            "--output", str(_result_directory(campaign) / f"{shard_id}.json")])
        tasks.append({"description": f"D15 evaluate {scene['scene_id']} paired seed {index % 32 + 1}/32",
            "cmd": command, "cwd": remote.RUNTIME, "signature": f"{family}/{shard_id}",
            "project": "BrainOfCat", "resource_family": family,
            "vram": 0, "cpu": lane_workers, "ram_mb": ram_mb, "priority": "normal",
            "preferred_node": remote.NODES[index % len(remote.NODES)],
            "allowed_nodes": list(remote.NODES), "skip_launch_staging": True,
            "env_spec": "none", "env": {"GOMAXPROCS": "1", "OMP_NUM_THREADS": "1",
                                          "PYTHONDONTWRITEBYTECODE": "1"}})
    return tasks


def _invoke(scheduler: Any, function: str, campaign_remote_path: str, *, timeout: int = 60) -> dict[str, Any]:
    code = (f"import json; from {MODULE} import {function}; "
            f"print(json.dumps({function}({campaign_remote_path!r}),ensure_ascii=False))")
    command = shlex.join([remote.REMOTE_PYTHON, "-B", "-c", code])
    command = f"PYTHONPATH={shlex.quote(remote.RUNTIME)} {command}"
    rc, stdout, stderr = remote._run_control_command_v1(
        scheduler, remote.NODES[0], command, timeout=timeout)
    if rc:
        raise RuntimeError(f"D15 {function} failed: {stderr[-2500:] or stdout[-2500:]}")
    if len(stdout.encode("utf-8")) > 100_000:
        raise ValueError("D15 coordinator response exceeds the small-summary boundary")
    return json.loads(stdout)


def stage_sources_v1(scheduler: Any, *, extra_source_relatives: Sequence[str] = (),
                     campaign_path: Path | None = None) -> dict[str, Any]:
    """One Python-code bundle; existing simulator, SQLite and raw data stay put."""
    relatives = {path.relative_to(ROOT).as_posix()
        for directory in (ROOT / "o2o_dps", ROOT / "scripts")
        for path in directory.rglob("*.py") if "__pycache__" not in path.parts}
    relatives.update(extra_source_relatives)
    if campaign_path is not None:
        relatives.add(campaign_path.resolve().relative_to(ROOT.resolve()).as_posix())
    destination = f"{remote.RUNTIME}/{remote.RESULTS_RELATIVE.as_posix()}/d15-search-code.tar.gz"
    rc, stdout, stderr = remote._run_control_command_v1(scheduler, remote.NODES[0],
        shlex.join(["mkdir", "-p", str(PurePosixPath(destination).parent)]), timeout=60)
    if rc:
        raise RuntimeError(f"D15 stage directory failed: {stderr[-1500:] or stdout[-1500:]}")
    with tempfile.TemporaryDirectory(prefix="o2o-d15-stage-") as directory:
        bundle = Path(directory) / "sources.tar.gz"
        with tarfile.open(bundle, "w:gz") as archive:
            for relative in sorted(relatives):
                archive.add(ROOT / relative, arcname=relative, recursive=False)
        bundle_bytes = bundle.stat().st_size
        remote._rsync_file_v1(scheduler, bundle, destination)
    rc, stdout, stderr = remote._run_control_command_v1(scheduler, remote.NODES[0],
        shlex.join(["tar", "-xzf", destination, "-C", remote.RUNTIME]), timeout=60)
    if rc:
        raise RuntimeError(f"D15 code install failed: {stderr[-1500:] or stdout[-1500:]}")
    return {"status": "D15_CODE_STAGED_NO_TASKS_SUBMITTED", "source_file_count": len(relatives),
            "bundle_bytes": bundle_bytes, "raw_data_transferred": False}


def _remote_campaign_path(campaign_path: Path | str) -> str:
    path = Path(campaign_path)
    if path.is_file():
        return f"{remote.RUNTIME}/{path.resolve().relative_to(ROOT.resolve()).as_posix()}"
    return str(campaign_path)


def prepare_v1(scheduler: Any, campaign_path: Path | str, *,
               extra_source_relatives: Sequence[str] = ()) -> dict[str, Any]:
    path = Path(campaign_path)
    staged = stage_sources_v1(scheduler, extra_source_relatives=extra_source_relatives,
                             campaign_path=path if path.is_file() else None)
    campaign_remote_path = _remote_campaign_path(campaign_path)
    campaign = _invoke(scheduler, "project_campaign_on_node_v1", campaign_remote_path)
    return {**staged, "campaign_remote_path": campaign_remote_path,
            "campaign": campaign, "task_count": len(build_task_specs_v1(campaign,
                campaign_remote_path=campaign_remote_path))}


def status_on_node_v1(campaign_path: str) -> dict[str, Any]:
    campaign = campaign_projection_v1(_read(Path(campaign_path)))
    folder = Path(str(_result_directory(campaign)))
    completed = [shard_id for shard_id, _scene, _pair in _shards(campaign)
                 if (folder / f"{shard_id}.json").is_file()]
    latest = max((folder / f"{shard_id}.json" for shard_id in completed),
                 key=lambda path: path.stat().st_mtime, default=None)
    return {"campaign_id": campaign["campaign_id"], "required_shards": 256,
            "completed_shards": len(completed), "completed_shard_ids": completed,
            "latest_shard": latest.name if latest else None,
            "latest_mtime": latest.stat().st_mtime if latest else None,
            "shared_filesystem_counts_not_summed_across_nodes": True}


def status_v1(scheduler: Any, campaign_path: Path | str) -> dict[str, Any]:
    status = _invoke(scheduler, "status_on_node_v1", _remote_campaign_path(campaign_path))
    prefix = f"BrainOfCat/{status['campaign_id']}/"
    tasks = [row for row in scheduler.load_state()["tasks"] if row.get("signature", "").startswith(prefix)]
    status.update(scheduler_status_counts=dict(Counter(row["status"] for row in tasks)),
        running_by_node=dict(Counter(row.get("node") for row in tasks if row["status"] == "running")),
        failed_task_examples=[{key: row.get(key) for key in ("id", "signature", "status", "node", "log_path")}
                              for row in tasks if row["status"] == "failed"][:3])
    return status


def submit_v1(scheduler: Any, campaign_path: Path | str, *, dispatch: bool = False,
              ram_mb: int = 4096, lane_workers: int = 4) -> dict[str, Any]:
    """Register pending shards atomically. The normal watcher may launch them."""
    campaign_remote_path = _remote_campaign_path(campaign_path)
    campaign = _invoke(scheduler, "project_campaign_on_node_v1", campaign_remote_path)
    completed = set(_invoke(scheduler, "status_on_node_v1", campaign_remote_path)["completed_shard_ids"])
    active = {row.get("signature") for row in scheduler.load_state()["tasks"] if row["status"] in ACTIVE}
    tasks = [row for row in build_task_specs_v1(campaign, campaign_remote_path=campaign_remote_path,
                                              ram_mb=ram_mb, lane_workers=lane_workers)
             if row["signature"].rsplit("/", 1)[-1] not in completed and row["signature"] not in active]
    if not tasks:
        return {"status": "D15_NO_UNREGISTERED_PENDING_SHARDS", "submitted_count": 0}
    with tempfile.TemporaryDirectory(prefix="o2o-d15-submit-") as directory:
        specs = Path(directory) / "tasks.jsonl"
        specs.write_text("".join(json.dumps(row) + "\n" for row in tasks), encoding="utf-8")
        output = io.StringIO()
        with redirect_stdout(output):
            scheduler.cmd_submit_jsonl(argparse.Namespace(file=str(specs), stdin=False, trusted=True,
                json=True, lock_timeout=60, intent_ttl=900, intent_label=f"D15-{campaign['campaign_id']}"))
        receipt = json.loads(output.getvalue())
    if dispatch:
        scheduler.cmd_dispatch(argparse.Namespace(algorithm=None, hard_rule_mode=None,
            dispatch_task_ids=[row["id"] for row in receipt["submitted"]], bulk_window=True,
            intent_ttl=900, intent_label=f"D15-{campaign['campaign_id']}", lock_timeout=60))
    return {"status": "D15_REAL_SCHEDULER_TASKS_REGISTERED", "submitted_count": receipt["count"],
            "task_ids": [row["id"] for row in receipt["submitted"]],
            "dispatch_requested": dispatch, "automatic_result_pull_enabled": False}


def aggregate_on_node_v1(campaign_path: str) -> dict[str, Any]:
    from o2o_dps.offline_route_d15_selection_v1 import select_d15_single_wave_candidate_v1
    from o2o_dps.offline_route_d15_search_v1 import select_d15_elites_v1, diverse_finalists_v1

    campaign = _read(Path(campaign_path))
    campaign_projection_v1(campaign)
    folder = Path(str(_result_directory(campaign)))
    summaries = []
    for scene_index, scene in enumerate(campaign["scenes"]):
        rows = []
        for seed_index, pair in enumerate(campaign["seed_pairs"]):
            path = folder / f"scene-{scene_index:02d}.seed-{seed_index:03d}.json"
            shard = _read(path)
            expected = {"schema": SHARD_SCHEMA, "campaign_id": campaign["campaign_id"],
                "scene_id": scene["scene_id"], "cohort": "selection", **pair}
            if any(shard.get(key) != value for key, value in expected.items()):
                raise ValueError(f"D15 shard identity differs: {path.name}")
            rows.extend(shard["rows"])
        receipt = select_d15_single_wave_candidate_v1(contract=scene["contract"], selection_rows=rows)
        receipt_path = folder / f"scene-{scene_index:02d}.selection.json"
        _write(receipt_path, receipt)
        search_state = build_scene_search_state_v1(receipt=receipt, endpoint_rows=rows)
        elites = select_d15_elites_v1(search_state, scene["panel"])
        finalists = diverse_finalists_v1(search_state, scene["panel"])
        search_state_path = folder / f"scene-{scene_index:02d}.search-state.json"
        elites_path = folder / f"scene-{scene_index:02d}.elites.json"
        finalists_path = folder / f"scene-{scene_index:02d}.finalists.json"
        _write(search_state_path, search_state)
        _write(elites_path, elites)
        _write(finalists_path, finalists)
        score = receipt["selection_score"]
        summaries.append({"scene_id": scene["scene_id"], "status": receipt["status"],
            "frozen_candidate_id": receipt["frozen_candidate"]["candidate_id"],
            "selection_seed_pair_count": receipt["selection_seed_pair_count"],
            "mean_focal_effective_dps": score["mean_successor_focal_effective_dps"],
            "mean_focal_effective_damage": score["mean_successor_focal_effective_damage"],
            "technical_valid_lane_count": sum(row["technical_valid"] for row in rows),
            "technical_invalid_lane_count": sum(not row["technical_valid"] for row in rows),
            "runtime_equivalence_group_count": search_state["runtime_equivalence_groups"]["runtime_equivalence_group_count"],
            "runtime_grouped_candidate_count": search_state["runtime_equivalence_groups"]["candidate_count"],
            "distinct_non_source_native_group_count": elites["coverage"]["available_non_source_native_group_count"],
            "elite_candidate_ids": elites["coverage"]["elite_candidate_ids"],
            "search_parent_status": elites["coverage"]["search_parent_status"],
            "finalist_count": finalists["coverage"]["finalist_count_available"],
            "baseline_scores": {row["candidate_id"]: {key: row[key] for key in (
                "mean_successor_focal_effective_dps", "mean_successor_focal_effective_damage",
                "successor_completion_rate", "mean_successor_residual_required_health_fraction",
                "technical_invalid_seed_count")} for row in receipt["candidate_summaries"]
                if row["candidate_id"] in receipt["complete_source_candidate_ids"]},
            "comparisons_vs_complete_sources": {source: {key: comparison.get(key) for key in (
                "mean_focal_effective_dps_delta", "mean_focal_effective_dps_relative_delta_vs_baseline",
                "feasible_vs_retention", "clear_by_bound_transitions", "paired_both_clear_count",
                "mean_killclock_delta_ms_both_clear", "observed_noop_pair_count")}
                for source, comparison in score["comparisons_vs_complete_sources"].items()},
            "full_receipt_remote_path": str(receipt_path),
            "search_state_remote_path": str(search_state_path),
            "elites_remote_path": str(elites_path), "finalists_remote_path": str(finalists_path)})
    result = {"status": "D15_EIGHT_SCENE_SELECTIONS_COMPLETE", "campaign_id": campaign["campaign_id"],
        "completed_shards": 256, "selection_seed_pair_count_per_scene": 32, "scenes": summaries,
        "cross_context_ranking_performed": False, "heldout_rows_consumed": 0,
        "native_traces_returned_to_coordinator": False}
    _write(folder / SUMMARY_FILENAME, result)
    return result


def build_scene_search_state_v1(*, receipt: Mapping[str, Any],
        endpoint_rows: Sequence[Mapping[str, Any]]) -> dict[str, Any]:
    """Keep the selection panel intact; group only complete measured executions."""
    from o2o_dps.offline_route_execution_phenotype_v1 import (
        GROUP_SCHEMA, group_runtime_equivalent_candidates_v1,
    )

    by_candidate: dict[str, list[Mapping[str, Any]]] = {}
    for row in endpoint_rows:
        by_candidate.setdefault(row["candidate_id"], []).append(row)
    groupable, excluded = set(), []
    for summary in receipt["candidate_summaries"]:
        candidate_id = summary["candidate_id"]
        candidate_rows = by_candidate.get(candidate_id, ())
        if not summary["all_seed_endpoints_technically_valid"] or any(
                not row["technical_valid"] for row in candidate_rows):
            reason = "TECHNICAL_INVALID_ENDPOINT_RETAINED"
        elif len(candidate_rows) != receipt["selection_seed_pair_count"]:
            reason = "INCOMPLETE_PAIRED_EXECUTION_COVERAGE"
        elif not all((row.get("successor_execution_phenotype") or {}).get("status") == "CAPTURED"
                     for row in candidate_rows):
            reason = "INCOMPLETE_EXACT_EXECUTION_CAPTURE"
        else:
            groupable.add(candidate_id)
            continue
        excluded.append({"candidate_id": candidate_id, "reason": reason})
    group_rows = [row for row in endpoint_rows if row["candidate_id"] in groupable]
    groups = group_runtime_equivalent_candidates_v1(group_rows) if group_rows else {
        "schema": GROUP_SCHEMA, "candidate_count": 0, "paired_seed_count": 0,
        "runtime_equivalence_group_count": 0, "collapsed_candidate_count": 0,
        "nontrivial_group_count": 0, "paired_seeds": [], "groups": []}
    return {"schema": "development_offline_route_d15_search_state/v1",
        "campaign_id": receipt["campaign_id"], "scenario_id": receipt["scenario_id"],
        "selection_receipt": receipt, "runtime_equivalence_groups": groups,
        "runtime_grouping_excluded_candidates": excluded,
        "invalid_selection_rows_deleted": False, "heldout_rows_consumed": 0}


def aggregate_v1(scheduler: Any, campaign_path: Path | str) -> dict[str, Any]:
    return _invoke(scheduler, "aggregate_on_node_v1", _remote_campaign_path(campaign_path), timeout=600)


def probe_resources_v1(scheduler: Any) -> dict[str, Any]:
    with ThreadPoolExecutor(max_workers=6) as pool:
        nodes = list(pool.map(scheduler.probe_node, remote.NODES))
    fields = ("name", "alive", "free_cpu", "total_cpu", "free_ram_mb", "total_ram_mb", "loadavg", "error")
    return {"nodes": [{key: row[key] for key in fields if key in row} for row in nodes]}


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("operation", choices=("prepare", "submit", "status", "aggregate", "probe"))
    parser.add_argument("--campaign", type=Path)
    parser.add_argument("--dispatch", action="store_true")
    parser.add_argument("--ram-mb", type=int, default=4096)
    parser.add_argument("--lane-workers", type=int, default=4)
    args = parser.parse_args()
    sys.path.insert(0, str(Path.home() / "mine_code/scheduleurm/skill"))
    import scheduler
    if args.operation == "probe":
        result = probe_resources_v1(scheduler)
    else:
        if args.campaign is None:
            parser.error("--campaign is required")
        if args.operation == "prepare":
            result = prepare_v1(scheduler, args.campaign)
        elif args.operation == "submit":
            result = submit_v1(scheduler, args.campaign, dispatch=args.dispatch,
                               ram_mb=args.ram_mb, lane_workers=args.lane_workers)
        elif args.operation == "status":
            result = status_v1(scheduler, args.campaign)
            result.pop("completed_shard_ids")
        else:
            result = aggregate_v1(scheduler, args.campaign)
    print(json.dumps(result, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
