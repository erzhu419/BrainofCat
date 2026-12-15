"""Repair native inventory exposure in the fixed D12 source-baseline panel.

The trained nominee and the old panel are immutable. All complete endpoints
stay on the six CPU nodes; only source descriptors and compact receipts return.
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path
import shlex
import sys
import tarfile
import tempfile
from typing import Any, Sequence

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from o2o_dps.offline_route_campaign_profile_v1 import (
    D6_PROFILE, D12_ITEM_BASELINE_PROFILE, D12_RERANK_PROFILE,
)
from o2o_dps.offline_route_d12_search_v1 import derive_d12_campaign_authority_v1
from scripts import development_offline_route_d6_remote_v1 as remote
from scripts import development_offline_route_d10_remote_v1 as compact
from scripts import development_offline_route_d12_remote_v1 as d12

PANEL_FILENAME = "d900-d12-native-inventory-baseline-panel-v1.json"
SMOKE_FILENAME = "d900-d12-native-inventory-spent-seed-smoke-v1.json"
COMPARISON_FILENAME = "d900-d12-frozen-nominee-vs-native-inventory-baselines-v1.summary.json"
PROGRESS_FILENAME = "d900-d12-native-inventory-progress-v1.json"
EXTRA_SOURCES = (*d12.EXTRA_SOURCES,
    "o2o_dps/upper_kara_imported_incumbent_program_v1.py",
    "o2o_dps/contra260817_incantagos_v4_reactive_session_v1.py",
    "scripts/development_offline_route_d12_items_remote_v1.py",
    "scripts/development_offline_route_d12_items_smoke_v1.py",
)


def stage_sources_v1(scheduler: Any, profile: Any, *,
                     extra_source_relatives: Sequence[str] = ()) -> None:
    """One bounded code bundle avoids a fresh SSH handshake for every file."""
    relatives = tuple(dict.fromkeys((*remote.D6_SOURCE_RELATIVES,
        compact.SELF_RELATIVE, *EXTRA_SOURCES, *extra_source_relatives,
        (remote.RESULTS_RELATIVE / profile.authority_filename).as_posix())))
    bundle_name = (f"{profile.profile_id}-sources.tar.gz" if extra_source_relatives
                   else "d12-native-inventory-sources.tar.gz")
    destination = f"{remote.RUNTIME}/{remote.RESULTS_RELATIVE.as_posix()}/{bundle_name}"
    with tempfile.TemporaryDirectory(prefix="o2o-d12-items-stage-") as directory:
        bundle = Path(directory) / "sources.tar.gz"
        with tarfile.open(bundle, "w:gz") as archive:
            for relative in relatives:
                archive.add(ROOT / relative, arcname=relative)
        remote._rsync_file_v1(scheduler, bundle, destination)
    # The immutable binary is already deployed; rsync skips its unchanged data.
    remote._rsync_file_v1(scheduler, remote.D6_BRIDGE_LOCAL, remote.D6_BRIDGE_REMOTE)
    command = shlex.join(["tar", "-xzf", destination, "-C", remote.RUNTIME])
    rc, stdout, stderr = remote._run_control_command_v1(
        scheduler, remote.NODES[0], command, timeout=60)
    if rc:
        raise RuntimeError(f"native-inventory code installation failed: {stderr[-2000:] or stdout[-2000:]}")


def _invoke(scheduler: Any, module: str, function: str) -> dict[str, Any]:
    code = (f"import json; from {module} import {function}; "
            f"print(json.dumps({function}(),ensure_ascii=False))")
    command = (f"PYTHONDONTWRITEBYTECODE=1 PYTHONPATH={shlex.quote(remote.RUNTIME)} "
               + shlex.join([remote.REMOTE_PYTHON, "-c", code]))
    rc, stdout, stderr = remote._run_control_command_v1(
        scheduler, remote.NODES[0], command, timeout=600)
    if rc:
        raise RuntimeError(f"native-inventory control failed: {stderr[-4000:] or stdout[-4000:]}")
    return json.loads(stdout)


def freeze_panel_on_node_v1() -> dict[str, Any]:
    from types import SimpleNamespace
    from o2o_dps.offline_route_baseline_program_v1 import (
        freeze_d12_native_inventory_baseline_panel_on_node_v1,
    )
    argv = remote._d2_argv()
    args = SimpleNamespace(**{key.replace("-", "_"): Path(argv[argv.index("--" + key) + 1])
        for key in ("metadata", "exact-build", "deployed-runtime-binding")})
    base = d12._read(Path(remote._profile_remote_path_v1(D6_PROFILE, D6_PROFILE.authority_filename)))
    panel = freeze_d12_native_inventory_baseline_panel_on_node_v1(base, args)
    d12._freeze(Path(remote.RUNTIME) / remote.RESULTS_RELATIVE / PANEL_FILENAME, panel)
    return panel


def reduce_comparison_on_node_v1() -> dict[str, Any]:
    heldout = d12._read(Path(remote._profile_remote_path_v1(
        D12_RERANK_PROFILE, D12_RERANK_PROFILE.heldout_output_filename)))
    baseline = d12._read(Path(remote._profile_remote_path_v1(
        D12_ITEM_BASELINE_PROFILE, D12_ITEM_BASELINE_PROFILE.selection_output_filename)))
    result = d12.compare_frozen_sources_v1(heldout["heldout_receipt"], baseline["selection_receipt"])
    if result["frozen_candidate_id"] != "d12-g3-fragment-candidate-0096":
        raise ValueError("native-inventory repair must keep the exact original D12 nominee")
    result.update(
        baseline_panel="NATIVE_EQUIPPED_ITEM_BINDING_REPAIR",
        cat_item_readiness_source="CURRENT_NATIVE_AVAILABLE_ACTIONS",
        contra_manual_burst_gates_unchanged=True,
        confirmation_seeds_reused_for_baseline_repair_not_policy_search=True,
        old_source_comparison_preserved=True,
    )
    d12._write(Path(remote.RUNTIME) / remote.RESULTS_RELATIVE / COMPARISON_FILENAME, result)
    return result


def prepare_v1(scheduler: Any) -> dict[str, Any]:
    results = ROOT / remote.RESULTS_RELATIVE
    stage_sources_v1(scheduler, D6_PROFILE)
    panel = _invoke(scheduler, "scripts.development_offline_route_d12_items_remote_v1",
                    "freeze_panel_on_node_v1")
    d12._freeze(results / PANEL_FILENAME, panel)
    authority = derive_d12_campaign_authority_v1(
        d12._read(results / D6_PROFILE.authority_filename),
        {"generation": "fixed-source-native-inventory-repair", **panel},
        profile=D12_ITEM_BASELINE_PROFILE)
    d12._freeze(results / D12_ITEM_BASELINE_PROFILE.authority_filename, authority)
    stage_sources_v1(scheduler, D12_ITEM_BASELINE_PROFILE)
    proof_path = results / SMOKE_FILENAME
    if proof_path.exists():
        proof = d12._read(proof_path)
    else:
        proof = _invoke(scheduler, "scripts.development_offline_route_d12_items_smoke_v1",
                        "run_native_items_smoke_on_node_v1")
        d12._write(proof_path, proof)
    if proof.get("technical_invalid_lane_count", 1) != 0:
        raise ValueError("native-inventory smoke contains technical invalid lanes")
    return {"coverage": panel["coverage"], "smoke": proof, "authority": authority}


def status_on_node_v1() -> dict[str, Any]:
    plan = remote.campaign_plans_v1(D12_ITEM_BASELINE_PROFILE)[remote.SELECTION]
    folder = Path(plan.remote_result_dir)
    logs = [path for path in sorted(folder.glob("seed-*.log")) if path.stat().st_size]
    return {"completed_shards": len(tuple(folder.glob("seed-*.json"))),
            "required_shards": plan.seed_count, "nonempty_seed_log_count": len(logs),
            "log_tails": [{"file": path.name, "tail": path.read_text(encoding="utf-8")[-1200:]}
                          for path in logs[:3]],
            "shared_filesystem_counts_not_summed_across_nodes": True}


def execute_v1(scheduler: Any, *, resume: bool, prepare_only: bool = False) -> dict[str, Any]:
    prepared = prepare_v1(scheduler)
    print(json.dumps({"event": "D12_NATIVE_INVENTORY_SMOKE_COMPLETE",
                      "coverage": prepared["coverage"], "smoke": prepared["smoke"]},
                     ensure_ascii=False), flush=True)
    if prepare_only:
        return {"status": "D12_NATIVE_INVENTORY_PREPARED", "smoke": prepared["smoke"]}
    results = ROOT / remote.RESULTS_RELATIVE
    profile = D12_ITEM_BASELINE_PROFILE
    progress = {"status": "D12_NATIVE_INVENTORY_FIXED_BASELINES_STARTED",
        "frozen_candidate_id": "d12-g3-fragment-candidate-0096",
        "nominee_reselection_allowed": False, "seed_pair_count": 512,
        "lanes_per_seed": 4, "native_lane_budget_per_node": 64}
    d12._write(results / PROGRESS_FILENAME, progress)
    print(json.dumps({"event": progress["status"], **progress}, ensure_ascii=False), flush=True)
    summary = compact._execute_remote_phase_v1(
        scheduler, remote.campaign_plans_v1(profile)[remote.SELECTION], resume=resume,
        authority_sha256=remote._sha256_file_v1(results / profile.authority_filename),
        selection_sha256=None, authority=prepared["authority"])
    d12._write(compact._summary_path_v1(results / profile.selection_output_filename), summary)
    comparison = _invoke(scheduler, "scripts.development_offline_route_d12_items_remote_v1",
                         "reduce_comparison_on_node_v1")
    d12._write(results / COMPARISON_FILENAME, comparison)
    progress.update(status="D12_NATIVE_INVENTORY_FIXED_COMPARISONS_COMPLETE",
        runtime_summary=summary["runtime_summary"],
        coordinator_phase_wall_seconds=summary["coordinator_phase_wall_seconds"],
        comparison=comparison)
    d12._write(results / PROGRESS_FILENAME, progress)
    return progress


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--prepare-only", action="store_true")
    parser.add_argument("--resume", action="store_true")
    parser.add_argument("--status", action="store_true")
    args = parser.parse_args()
    sys.path.insert(0, str(Path.home() / "mine_code/scheduleurm/skill"))
    import scheduler
    if args.status:
        code = ("import json; from scripts.development_offline_route_d12_items_remote_v1 "
                "import status_on_node_v1; print(json.dumps(status_on_node_v1(),ensure_ascii=False))")
        command = (f"PYTHONDONTWRITEBYTECODE=1 PYTHONPATH={shlex.quote(remote.RUNTIME)} "
                   + shlex.join([remote.REMOTE_PYTHON, "-c", code]))
        rc, stdout, stderr = scheduler.run_on(remote.NODES[0], command, timeout=60, check=False)
        if rc:
            raise RuntimeError(f"native-inventory status failed: {stderr[-2000:]}")
        print(stdout.strip())
        return 0
    try:
        result = execute_v1(scheduler, resume=args.resume, prepare_only=args.prepare_only)
    except Exception as error:
        progress_path = ROOT / remote.RESULTS_RELATIVE / PROGRESS_FILENAME
        if not args.prepare_only and progress_path.exists():
            progress = d12._read(progress_path)
            progress.update(status="D12_NATIVE_INVENTORY_COMPARISON_FAILED", error=str(error))
            d12._write(progress_path, progress)
        raise
    print(json.dumps(result, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
