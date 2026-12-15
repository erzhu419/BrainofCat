"""Exercise the complete D13 panel on its first training seed before resuming.

The completed shard is reused by training. Only lane counts and its frozen
identity return locally; endpoints and execution phenotypes stay on node001.
"""
from __future__ import annotations

import json
from pathlib import Path
import shlex
import sys
from typing import Any, Mapping

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from o2o_dps.offline_route_campaign_profile_v1 import D13_PROFILE
from o2o_dps.offline_route_execution_phenotype_v1 import CAPTURED
from scripts import development_offline_route_d6_remote_v1 as remote

PASS = "D13_TARGET_RECEIPT_PREFLIGHT_PASS"
FILENAME = "d900-d13-target-receipt-preflight-v1.json"


def receipt_on_node_v1(authority_sha256: str) -> dict[str, Any]:
    """Read and validate one native shard on the shared server filesystem."""
    plan = remote.campaign_plans_v1(D13_PROFILE)[remote.SELECTION]
    spec = remote.build_seed_shard_specs_v1(plan)[0]
    path = Path(remote._profile_remote_path_v1(D13_PROFILE, D13_PROFILE.authority_filename))
    if remote._sha256_file_v1(path) != authority_sha256:
        raise ValueError("D13 preflight authority differs from staged authority")
    authority = remote.load_campaign_authority_v1(path, profile=D13_PROFILE)
    identity = remote._expected_shard_identity_v1(
        plan, spec, authority_sha256=authority_sha256,
        selection_receipt_sha256=None, authority=authority,
    )
    shard = json.loads(Path(remote._seed_result_path(plan, spec)).read_text(encoding="utf-8"))
    rows = remote._validated_shard_rows_v1(
        plan, (spec,), {spec.job_id: shard}, expected_identities={spec.job_id: identity},
        authority=authority, selection_output=None,
    )
    valid = sum(row["technical_valid"] is True for row in rows)
    captured = sum(row["successor_execution_phenotype"]["status"] == CAPTURED for row in rows)
    return {
        "schema": "development_offline_route_d13_target_receipt_preflight/v1",
        "status": PASS if valid == captured == plan.lane_count else "D13_TARGET_RECEIPT_PREFLIGHT_FAILED",
        "campaign_profile_id": D13_PROFILE.profile_id,
        "campaign_id": plan.campaign_id,
        "implementation_revision": D13_PROFILE.implementation_revision,
        "executed_seed_pair": identity["executed_seed_pair"],
        "campaign_authority_sha256": authority_sha256,
        "lane_count": len(rows),
        "technical_valid_lane_count": valid,
        "technical_invalid_lane_count": len(rows) - valid,
        "captured_phenotype_count": captured,
        "all_successor_execution_phenotypes_captured": captured == len(rows),
        "training_shard_reused": True,
        "endpoint_details_returned_to_coordinator": False,
    }


def validate_receipt_v1(receipt: Mapping[str, Any], authority_sha256: str) -> None:
    plan = remote.campaign_plans_v1(D13_PROFILE)[remote.SELECTION]
    spec = remote.build_seed_shard_specs_v1(plan)[0]
    expected = {
        "status": PASS, "campaign_profile_id": D13_PROFILE.profile_id,
        "campaign_id": plan.campaign_id,
        "implementation_revision": D13_PROFILE.implementation_revision,
        "campaign_authority_sha256": authority_sha256,
        "executed_seed_pair": {"simulator_seed": spec.simulator_seed, "teammate_seed": spec.teammate_seed},
        "lane_count": plan.lane_count, "technical_valid_lane_count": plan.lane_count,
        "technical_invalid_lane_count": 0, "captured_phenotype_count": plan.lane_count,
        "all_successor_execution_phenotypes_captured": True,
        "training_shard_reused": True, "endpoint_details_returned_to_coordinator": False,
    }
    if any(receipt.get(key) != value for key, value in expected.items()):
        raise ValueError("D13 target-receipt preflight requires all 133 frozen lanes valid and captured")


def run_v1(scheduler: Any) -> dict[str, Any]:
    """Called after staging the repair; never stages data or changes authority."""
    plan = remote.campaign_plans_v1(D13_PROFILE)[remote.SELECTION]
    spec = remote.build_seed_shard_specs_v1(plan)[0]
    path = remote._profile_local_path_v1(D13_PROFILE, D13_PROFILE.authority_filename)
    authority = remote.load_campaign_authority_v1(path, profile=D13_PROFILE)
    authority_sha256 = remote._sha256_file_v1(path)
    identity = remote._expected_shard_identity_v1(
        plan, spec, authority_sha256=authority_sha256,
        selection_receipt_sha256=None, authority=authority,
    )
    remote._prepare_remote_dir_v1(scheduler, plan, resume=True)
    remote._resume_preflight_v1(scheduler, plan, (spec,), {spec.job_id: identity})
    remote._run_node_batch_v1(
        scheduler, plan, spec.node, (spec,),
        authority_sha256=authority_sha256, selection_receipt_sha256=None,
    )
    code = (
        "import json,sys; "
        "from scripts.development_offline_route_d13_target_receipt_preflight_v1 import receipt_on_node_v1; "
        "print(json.dumps(receipt_on_node_v1(sys.argv[1]),ensure_ascii=False))"
    )
    command = (
        f"PYTHONDONTWRITEBYTECODE=1 PYTHONPATH={shlex.quote(remote.RUNTIME)} "
        + shlex.join([remote.REMOTE_PYTHON, "-c", code, authority_sha256])
    )
    rc, stdout, stderr = remote._run_control_command_v1(scheduler, spec.node, command, timeout=180)
    if rc:
        raise RuntimeError(f"D13 native preflight receipt failed: {stderr[-3000:] or stdout[-3000:]}")
    receipt = json.loads(stdout)
    validate_receipt_v1(receipt, authority_sha256)
    return receipt
