"""Run D10/D11 seed shards on six nodes and reduce results on node001.

Only aggregate receipts return to the coordinator. Native shard endpoints and
the complete selection authority remain in the shared remote runtime.
"""

from __future__ import annotations

import argparse
from concurrent.futures import ThreadPoolExecutor, as_completed
import json
from pathlib import Path
import shlex
import sys
import time
from typing import Any, Mapping


ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from o2o_dps.offline_route_campaign_profile_v1 import (
    D10_PROFILE, D11_PROFILE, RouteCampaignProfileV1, profile_for_campaign_id_v1,
)
from scripts import development_offline_route_d6_remote_v1 as remote


SELF_RELATIVE = "scripts/development_offline_route_d10_remote_v1.py"
_LARGE_DETAIL_KEYS = frozenset({
    "endpoint_rows", "behavior_key", "route_terminals", "paired_seed_endpoints",
    "per_seed_deltas", "paired_seed_phenotype_keys",
})


def _compact_projection_v1(value: Any) -> Any:
    if isinstance(value, Mapping):
        return {
            key: _compact_projection_v1(item)
            for key, item in value.items() if key not in _LARGE_DETAIL_KEYS
        }
    if isinstance(value, (list, tuple)):
        return [_compact_projection_v1(item) for item in value]
    return value


def _summary_path_v1(path: Path) -> Path:
    return path.with_name(path.stem + ".summary.json")


def _runtime_summary_v1(results: Mapping[str, Any]) -> dict[str, Any]:
    shards = list(results.values())
    by_candidate: dict[str, dict[str, int]] = {}
    for shard in shards:
        for row in shard["endpoint_rows"]:
            counts = by_candidate.setdefault(row["candidate_id"], {
                "accepted_action_count": 0, "accepted_explicit_action_count": 0,
                "accepted_tail_action_count": 0, "accepted_other_action_count": 0,
            })
            phenotype = row.get("successor_execution_phenotype", {})
            for key in counts:
                counts[key] += phenotype.get(key, 0)
    return {
        "seed_shard_count": len(shards),
        "endpoint_row_count": sum(len(shard["endpoint_rows"]) for shard in shards),
        "technical_valid_lane_count": sum(
            shard["runtime_summary"]["technical_valid_lane_count"] for shard in shards
        ),
        "technical_invalid_lane_count": sum(
            shard["runtime_summary"]["technical_invalid_lane_count"] for shard in shards
        ),
        "sum_seed_wall_seconds": sum(
            shard["runtime_summary"]["wall_seconds"] for shard in shards
        ),
        "max_seed_wall_seconds": max(
            shard["runtime_summary"]["wall_seconds"] for shard in shards
        ),
        "accepted_action_counts_by_candidate": by_candidate,
    }


def _reduce_phase_v1(phase: str, authority_sha256: str,
                     profile: RouteCampaignProfileV1 = D10_PROFILE) -> dict[str, Any]:
    """Runs on node001; validate and merge all endpoint rows there."""
    plans = remote.campaign_plans_v1(profile)
    plan = plans[phase]
    authority_path = Path(remote._profile_remote_path_v1(profile, profile.authority_filename))
    if remote._sha256_file_v1(authority_path) != authority_sha256:
        raise ValueError("D10 reduction authority differs from executed shards")
    authority = remote.load_campaign_authority_v1(authority_path, profile=profile)
    selection_path = Path(remote._profile_remote_path_v1(profile, profile.selection_output_filename))
    selection = None
    selection_sha256 = None
    if phase == remote.HELDOUT:
        selection = json.loads(selection_path.read_text(encoding="utf-8"))
        selection_sha256 = remote._selection_receipt_sha256_v1(selection_path, profile=profile)
    specs = remote.build_seed_shard_specs_v1(plan)
    results = {
        spec.job_id: json.loads(Path(remote._seed_result_path(plan, spec)).read_text(encoding="utf-8"))
        for spec in specs
    }
    expected = {
        spec.job_id: remote._expected_shard_identity_v1(
            plan, spec, authority_sha256=authority_sha256,
            selection_receipt_sha256=selection_sha256, authority=authority,
        ) for spec in specs
    }
    kwargs = dict(
        authority=authority, authority_sha256=authority_sha256, specs=specs,
        results=results, expected_identities=expected, profile=profile,
    )
    if phase == remote.SELECTION:
        output = remote._merge_selection_v1(**kwargs)
        output_path = selection_path
    else:
        output = remote._merge_heldout_v1(
            **kwargs, selection_output=selection, selection_output_sha256=selection_sha256,
        )
        output_path = Path(remote._profile_remote_path_v1(profile, profile.heldout_output_filename))
    output_path.write_text(json.dumps(output, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    summary = _compact_projection_v1(output)
    summary["runtime_summary"] = _runtime_summary_v1(results)
    summary["full_output_remote_path"] = str(output_path)
    # Heldout already binds this complete server-side selection file. The local
    # compact projection is deliberately never substituted for that authority.
    summary["full_output_sha256"] = remote._sha256_file_v1(output_path)
    summary["endpoint_details_returned_to_coordinator"] = False
    _summary_path_v1(output_path).write_text(
        json.dumps(summary, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    return summary


def _remote_reduce_v1(scheduler: Any, phase: str, authority_sha256: str,
                      profile: RouteCampaignProfileV1 = D10_PROFILE) -> dict[str, Any]:
    code = (
        "import json,sys; "
        "from scripts.development_offline_route_d10_remote_v1 import _reduce_phase_v1; "
        "from o2o_dps.offline_route_campaign_profile_v1 import profile_for_campaign_id_v1; "
        "print(json.dumps(_reduce_phase_v1(sys.argv[1],sys.argv[2],"
        "profile_for_campaign_id_v1(sys.argv[3])),ensure_ascii=False))"
    )
    command = (
        f"PYTHONDONTWRITEBYTECODE=1 PYTHONPATH={shlex.quote(remote.RUNTIME)} "
        + shlex.join([remote.REMOTE_PYTHON, "-c", code, phase, authority_sha256, profile.campaign_id])
    )
    plan = remote.campaign_plans_v1(profile)[phase]
    command = (f"flock -x {shlex.quote(plan.remote_result_dir + '/reduction.lock')} "
               f"sh -c {shlex.quote(command)}")
    rc, stdout, stderr = remote._run_control_command_v1(scheduler, remote.NODES[0], command, timeout=600)
    if rc:
        raise RuntimeError(f"D10 {phase} remote reduction failed: {stderr[-4000:] or stdout[-4000:]}")
    return json.loads(stdout)


def _stage_inputs_parallel_v1(scheduler: Any,
                              profile: RouteCampaignProfileV1 = D10_PROFILE, *,
                              extra_source_relatives: tuple[str, ...] = ()) -> None:
    """Stage code in four parallel transfers; rsync skips unchanged files."""
    sources = {
        ROOT / relative: f"{remote.RUNTIME}/{relative}"
        for relative in (*remote.D6_SOURCE_RELATIVES, SELF_RELATIVE, *extra_source_relatives)
    }
    sources[remote.D6_BRIDGE_LOCAL] = remote.D6_BRIDGE_REMOTE
    if profile == D11_PROFILE:
        relative = "o2o_dps/offline_route_d11_campaign_authority_v1.py"
        sources[ROOT / relative] = f"{remote.RUNTIME}/{relative}"
    sources[remote._profile_local_path_v1(profile, profile.authority_filename)] = (
        remote._profile_remote_path_v1(profile, profile.authority_filename)
    )
    missing = [str(source) for source in sources if not source.is_file()]
    if missing:
        raise FileNotFoundError("D10 source closure is incomplete: " + ", ".join(missing))
    directories = sorted({str(Path(destination).parent).replace("\\", "/") for destination in sources.values()})
    rc, _stdout, stderr = remote._run_control_command_v1(
        scheduler, remote.NODES[0], shlex.join(["mkdir", "-p", *directories]), timeout=60)
    if rc:
        raise RuntimeError(f"cannot prepare D10 runtime directories: {stderr[-2000:]}")
    with ThreadPoolExecutor(max_workers=4) as pool:
        futures = [
            pool.submit(remote._rsync_file_v1, scheduler, source, destination)
            for source, destination in sources.items()
        ]
        for future in as_completed(futures):
            future.result()
    rc, _stdout, stderr = remote._run_control_command_v1(
        scheduler, remote.NODES[0], shlex.join(["chmod", "u+x", remote.D6_BRIDGE_REMOTE]), timeout=30)
    if rc:
        raise RuntimeError(f"cannot mark D10 bridge executable: {stderr[-2000:]}")


def _execute_remote_phase_v1(
    scheduler: Any, plan: remote.CampaignPlanV1, *, resume: bool,
    authority_sha256: str, selection_sha256: str | None, authority: Mapping[str, Any],
) -> dict[str, Any]:
    started = time.monotonic()
    specs = remote.build_seed_shard_specs_v1(plan)
    expected = {
        spec.job_id: remote._expected_shard_identity_v1(
            plan, spec, authority_sha256=authority_sha256,
            selection_receipt_sha256=selection_sha256, authority=authority,
        ) for spec in specs
    }
    remote._prepare_remote_dir_v1(scheduler, plan, resume=resume)
    if resume:
        remote._resume_preflight_v1(scheduler, plan, specs, expected)
    with ThreadPoolExecutor(max_workers=len(remote.NODES)) as pool:
        futures = [
            pool.submit(
                remote._run_node_batch_v1, scheduler, plan, node,
                tuple(spec for spec in specs if spec.node == node),
                authority_sha256=authority_sha256,
                selection_receipt_sha256=selection_sha256,
            ) for node in remote.NODES if any(spec.node == node for spec in specs)
        ]
        for future in as_completed(futures):
            future.result()
    summary = _remote_reduce_v1(scheduler, plan.phase, authority_sha256,
                                profile_for_campaign_id_v1(plan.campaign_id))
    summary["coordinator_phase_wall_seconds"] = time.monotonic() - started
    return summary


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--phase", choices=(remote.SELECTION, remote.HELDOUT, "full"), default="full")
    parser.add_argument("--plan-only", action="store_true")
    parser.add_argument("--resume", action="store_true")
    parser.add_argument("--campaign", choices=("d10", "d11"), default="d10")
    args = parser.parse_args()
    phases = (remote.SELECTION, remote.HELDOUT) if args.phase == "full" else (args.phase,)
    profile = D10_PROFILE if args.campaign == "d10" else D11_PROFILE
    if args.plan_only:
        print(json.dumps(remote.plan_receipt_v1(phases, profile=profile), ensure_ascii=False))
        return 0
    authority_path = remote._profile_local_path_v1(profile, profile.authority_filename)
    authority = remote.load_campaign_authority_v1(authority_path, profile=profile)
    authority_sha256 = remote._sha256_file_v1(authority_path)
    sys.path.insert(0, str(Path.home() / "mine_code/scheduleurm/skill"))
    import scheduler

    _stage_inputs_parallel_v1(scheduler, profile)
    plans = remote.campaign_plans_v1(profile)
    selection_path = _summary_path_v1(remote._profile_local_path_v1(profile, profile.selection_output_filename))
    if remote.SELECTION in phases:
        selection = _execute_remote_phase_v1(
            scheduler, plans[remote.SELECTION], resume=args.resume,
            authority_sha256=authority_sha256, selection_sha256=None, authority=authority,
        )
    else:
        # Read only a fresh aggregate projection; the full selection is already
        # on the server and is used directly by heldout workers.
        command = shlex.join([
            "cat", str(_summary_path_v1(Path(remote._profile_remote_path_v1(profile, profile.selection_output_filename)))),
        ])
        rc, stdout, stderr = scheduler.run_on(remote.NODES[0], command, timeout=30, check=False)
        if rc:
            raise RuntimeError(f"cannot read D10 selection summary: {stderr[-2000:]}")
        selection = json.loads(stdout)
    selection_path.parent.mkdir(parents=True, exist_ok=True)
    selection_path.write_text(json.dumps(selection, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    if remote.HELDOUT in phases and not remote._selection_retained_baseline_v1(authority, selection, profile=profile):
        heldout = _execute_remote_phase_v1(
            scheduler, plans[remote.HELDOUT], resume=args.resume,
            authority_sha256=authority_sha256,
            selection_sha256=selection["full_output_sha256"], authority=authority,
        )
        heldout_path = _summary_path_v1(remote._profile_local_path_v1(profile, profile.heldout_output_filename))
        heldout_path.write_text(json.dumps(heldout, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        print(json.dumps({
            "status": heldout["status"], "selection_summary": str(selection_path),
            "heldout_summary": str(heldout_path),
            "promotion_decision": heldout["heldout_receipt"]["promotion_decision"],
        }, ensure_ascii=False))
    else:
        print(json.dumps({
            "status": selection["status"], "selection_summary": str(selection_path),
            "frozen_candidate_id": selection["selection_receipt"]["frozen_candidate"]["candidate_id"],
            "nomination_decision": selection["selection_receipt"]["nomination_decision"],
            "heldout_executed": False,
        }, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
