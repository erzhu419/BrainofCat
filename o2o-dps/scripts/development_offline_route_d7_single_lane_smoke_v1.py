"""Run one frozen D7 selection candidate on node001 without a campaign shard."""

from __future__ import annotations

import argparse
from contextlib import contextmanager
import json
from pathlib import Path
import shlex
import sys
from typing import Any, Mapping


ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from o2o_dps.offline_route_campaign_profile_v1 import D7_PROFILE
from o2o_dps.offline_route_d6_selection_v1 import SELECTION
from o2o_dps import responsive_action_program_replay_v1 as replay_module
from scripts import development_offline_route_d6_native_seed_v1 as native
from scripts import development_offline_route_d6_remote_v1 as remote


NODE = remote.NODES[0]
REMOTE_SCRIPT = f"{remote.RUNTIME}/scripts/{Path(__file__).name}"
SMOKE_AUTHORITY = f"{remote.RUNTIME}/smoke-inputs/d7-campaign-authority.json"
_PROBE_ACTION_IDS = {"charge": 11578, "bloodthirst": 23894}
_MAX_MEANINGFUL_PROBE_STEPS = 8


def _brief_audit_v1(rows: list[Mapping[str, Any]]) -> dict[str, Any]:
    """Keep guard failures and accepted/skipped operations, not full receipts."""

    brief = []
    for row in rows[:24]:
        item = {
            key: row[key]
            for key in (
                "kind", "alternative_id", "matched", "action", "gcd_action",
                "source_gcd_action", "replacement_gcd_action", "queue_op",
                "wait_ms", "selected_target_index", "state_time_ms",
            )
            if key in row
        }
        evaluation = row.get("evaluation")
        if isinstance(evaluation, Mapping):
            item["failed_predicates"] = evaluation.get("failed_predicates", [])
        brief.append(item)
    return {"rows": brief, "omitted_count": max(0, len(rows) - len(brief))}


def _probe_observation_v1(observation: Any, available: Any) -> dict[str, Any]:
    state = observation.state
    power = state.get("power")
    semantics = state.get("dynamic_target_semantics", {})
    target_rows = semantics.get("targets", [])
    targets = [
        {
            "policy_index": index,
            "simulator_index": simulator_index,
            "current_health": target_rows[index].get("current_health"),
            "maximum_health": target_rows[index].get("maximum_health"),
            "attackable": target_rows[index].get("attackable"),
            "dead": target_rows[index].get("dead"),
        }
        for index, simulator_index in enumerate(
            observation.policy_to_simulator_target_index
        )
    ]
    action_readiness = {}
    for name, spell_id in _PROBE_ACTION_IDS.items():
        row = next(
            (value for value in available if value.action.spell_id == spell_id),
            None,
        )
        action_readiness[name] = (
            {
                "legal": row.legal,
                "ready_in_ms": row.ready_in_ms,
                "label": row.label,
            }
            if row is not None else None
        )
    team = state.get("dynamic_team_background", {})
    rate = team.get("prefix_damage_rate", {}) if isinstance(team, Mapping) else {}
    target_index = state.get("target_index")
    return {
        "time_ms": observation.visibility_cutoff_ms,
        "stance": state.get("stance"),
        "rage": power.get("current") if isinstance(power, Mapping) else None,
        "target_policy_index": target_index,
        "target_simulator_index": (
            observation.policy_to_simulator_target_index[target_index]
            if isinstance(target_index, int)
            and 0 <= target_index < len(observation.policy_to_simulator_target_index)
            else None
        ),
        "targets": targets,
        "gcd_remaining_ms": state.get("gcd_remaining_ms"),
        "mh_swing_remaining_ms": state.get("mh_swing_remaining_ms"),
        "swing_queue": state.get("swing_queue"),
        "queued_swing": state.get("queued_swing"),
        "action_readiness": action_readiness,
        "observed_team_damage_per_second": rate.get("combined_damage_per_second"),
    }


def _meaningful_decision_v1(decision: Any, observation: Any) -> bool:
    return bool(
        decision.gcd_action is not None
        or decision.queue_op.value != "KEEP"
        or decision.optional_off_gcd_prefixes
        or decision.target_index not in (None, observation.state.get("target_index"))
        or (decision.start_attack and not observation.state.get("autoattack_active"))
        or decision.stop_cast
    )


@contextmanager
def _causal_probe_tap_v1(successor_target_indexes: set[int]):
    """Observe one single-lane replay without altering its policy or result."""

    original_select = replay_module._select_decision
    original_execute = replay_module._execute_decision
    probe: dict[str, Any] = {
        "status": "NO_SUCCESSOR_DECISION",
        "steps": [],
    }
    pending: dict[int, dict[str, Any]] = {}
    meaningful_count = 0
    omitted_idle_count = 0
    omitted_idle_wait_ms = 0

    def select(program, observation, available, bindings, receipts, decision_index):
        nonlocal meaningful_count, omitted_idle_count, omitted_idle_wait_ms
        start = len(receipts)
        decision = original_select(
            program, observation, available, bindings, receipts, decision_index
        )
        semantics = observation.state.get("dynamic_target_semantics", {})
        targets = semantics.get("targets", [])
        successor_attackable = any(
            simulator_index in successor_target_indexes
            and targets[index].get("attackable") is True
            for index, simulator_index in enumerate(
                observation.policy_to_simulator_target_index
            )
        )
        if successor_attackable:
            first = not probe["steps"]
            meaningful = _meaningful_decision_v1(decision, observation)
            if first or (meaningful and meaningful_count < _MAX_MEANINGFUL_PROBE_STEPS):
                step = {
                    "decision_index": decision_index,
                    "capture_reason": (
                        "FIRST_SUCCESSOR_DECISION" if first else "MEANINGFUL_DECISION"
                    ),
                    "observation": _probe_observation_v1(observation, available),
                    "chosen": {
                        "target_policy_index": decision.target_index,
                        "gcd_action": (
                            decision.gcd_action.to_wire()
                            if decision.gcd_action is not None else None
                        ),
                        "queue_op": decision.queue_op.value,
                        "queue_action": (
                            decision.queue_action.to_wire()
                            if decision.queue_action is not None else None
                        ),
                        "optional_off_gcd_actions": [
                            row.action.to_wire()
                            for row in decision.optional_off_gcd_prefixes
                        ],
                        "wait_ms": decision.wait_ms,
                    },
                    "omitted_idle_decisions_since_previous": omitted_idle_count,
                    "omitted_idle_wait_ms_since_previous": omitted_idle_wait_ms,
                    "selection_audit": _brief_audit_v1(receipts[start:]),
                }
                probe["steps"].append(step)
                pending[decision_index] = step
                omitted_idle_count = 0
                omitted_idle_wait_ms = 0
                if meaningful:
                    meaningful_count += 1
                probe["status"] = "CAPTURED"
            elif not meaningful and meaningful_count < _MAX_MEANINGFUL_PROBE_STEPS:
                omitted_idle_count += 1
                omitted_idle_wait_ms += decision.wait_ms or 0
        return decision

    def execute(*args, **kwargs):
        decision_index = kwargs["decision_index"]
        receipts = kwargs["receipts"]
        start = len(receipts)
        try:
            return original_execute(*args, **kwargs)
        finally:
            step = pending.pop(decision_index, None)
            if step is not None:
                step["execution_audit"] = _brief_audit_v1(receipts[start:])

    replay_module._select_decision = select
    replay_module._execute_decision = execute
    try:
        yield probe
    finally:
        replay_module._select_decision = original_select
        replay_module._execute_decision = original_execute


def _candidate_v1(authority: Mapping[str, Any], candidate_id: str) -> Mapping[str, Any]:
    contract = authority["selection_contract"]
    selected_id = (
        contract["retention_candidate_id"]
        if candidate_id == "retention"
        else candidate_id
    )
    for manifest in contract["candidate_manifests"]:
        if manifest["candidate_id"] == selected_id:
            return manifest
    if candidate_id.startswith("d7-candidate-"):
        for manifest in contract["candidate_manifests"]:
            if manifest["candidate_id"].endswith(f"::{candidate_id}"):
                return manifest
    raise ValueError(f"candidate_id is absent from the frozen D7 authority: {selected_id}")


def _node_worker_v1(argv: list[str]) -> dict[str, Any]:
    smoke_parser = argparse.ArgumentParser(add_help=False)
    smoke_parser.add_argument("--candidate-id", default="retention")
    smoke_parser.add_argument("--causal-probe", action="store_true")
    smoke_args, native_argv = smoke_parser.parse_known_args(argv)
    args = native.build_argument_parser_v1().parse_args(native_argv)
    authority = native._load_json_with_sha256_v1(
        args.campaign_authority,
        args.campaign_authority_sha256,
        "campaign authority",
    )
    authority = remote.validate_campaign_authority_v1(authority, profile=D7_PROFILE)
    contract = authority["selection_contract"]
    if (
        args.phase != SELECTION
        or args.campaign_id != D7_PROFILE.campaign_id
        or args.implementation_revision != D7_PROFILE.implementation_revision
        or args.runner_interface_revision != D7_PROFILE.runner_interface_revision
        or args.expected_lane_count != 1
        or args.lane_workers != 1
        or args.compact_output_only is not True
        or not native._seed_is_in_cohort_v1(
            contract, SELECTION, args.simulator_seed, args.teammate_seed
        )
    ):
        raise ValueError("single-lane arguments differ from the frozen D7 selection")
    manifest = _candidate_v1(authority, smoke_args.candidate_id)
    base_compiled = native.restore_native_route_case_authority_v1(
        authority["native_route_case"]
    )
    route = contract["route"]
    gate = base_compiled.route_gates.gates[-1]
    if (
        base_compiled.dependent_wave_start.predecessor_wave_id
        != route["predecessor_wave_id"]
        or base_compiled.dependent_wave_start.successor_wave_id
        != route["successor_wave_id"]
        or gate.gap_ms != route["gate_gap_ms"]
        or gate.successor_horizon_ms != route["successor_horizon_ms"]
    ):
        raise ValueError("native route timing differs from the D7 authority")
    if smoke_args.causal_probe:
        with _causal_probe_tap_v1(set(gate.unlock_target_indexes)) as probe:
            row = native._run_lane_v1(
                args=args, base_compiled=base_compiled, manifest=manifest
            )
        probe["actual_gate_unlock_ms"] = row.get("actual_gate_unlock_ms")
        for step in probe["steps"]:
            unlock = probe["actual_gate_unlock_ms"]
            step["offset_from_unlock_ms"] = (
                step["observation"]["time_ms"] - unlock
                if isinstance(unlock, int) else None
            )
    else:
        row = native._run_lane_v1(
            args=args, base_compiled=base_compiled, manifest=manifest
        )
    fields = (
        "candidate_id",
        "simulator_seed",
        "teammate_seed",
        "technical_valid",
        "technical_invalid_reason",
        "replay_status",
        "replay_invalid_reason",
        "route_terminal",
        "actual_predecessor_all_dead_ms",
        "actual_gate_unlock_ms",
        "successor_cleared",
        "successor_residual_required_health_fraction",
        "successor_focal_effective_damage",
        "successor_execution_phenotype",
    )
    result = {field: row[field] for field in fields if field in row}
    if smoke_args.causal_probe:
        result["causal_probe"] = probe
    return result


def _stage_v1(scheduler: Any, authority_path: Path) -> None:
    sources = (*remote.D6_SOURCE_RELATIVES, f"scripts/{Path(__file__).name}")
    directories = {
        str(Path(remote.RUNTIME, relative).parent).replace("\\", "/")
        for relative in sources
    }
    directories.update((f"{remote.RUNTIME}/bin", str(Path(SMOKE_AUTHORITY).parent)))
    rc, _stdout, stderr = scheduler.run_on(
        NODE, shlex.join(["mkdir", "-p", *sorted(directories)]),
        timeout=60, check=False,
    )
    if rc:
        raise RuntimeError(f"cannot prepare node001 smoke inputs: {stderr[-1200:]}")
    for relative in sources:
        remote._rsync_file_v1(
            scheduler, ROOT / relative, f"{remote.RUNTIME}/{relative}"
        )
    remote._rsync_file_v1(scheduler, remote.D6_BRIDGE_LOCAL, remote.D6_BRIDGE_REMOTE)
    remote._rsync_file_v1(scheduler, authority_path, SMOKE_AUTHORITY)
    rc, _stdout, stderr = scheduler.run_on(
        NODE, shlex.join(["chmod", "u+x", remote.D6_BRIDGE_REMOTE]),
        timeout=30, check=False,
    )
    if rc:
        raise RuntimeError(f"cannot mark node001 bridge executable: {stderr[-1200:]}")


def _remote_command_v1(
    seed: int, candidate_id: str, authority_sha256: str, *, causal_probe: bool = False
) -> str:
    plan = remote.campaign_plans_v1(D7_PROFILE)[SELECTION]
    spec = remote.SeedShardSpecV1(
        job_id=f"smoke-seed-{seed}",
        node=NODE,
        simulator_seed=seed,
        teammate_seed=seed + D7_PROFILE.partner_seed_offset,
        lane_workers=1,
    )
    argv = remote.build_seed_runner_argv_v1(
        plan, spec,
        authority_sha256=authority_sha256,
        selection_receipt_sha256=None,
    )
    argv[1] = REMOTE_SCRIPT
    argv[argv.index("--campaign-authority") + 1] = SMOKE_AUTHORITY
    argv[argv.index("--expected-lane-count") + 1] = "1"
    argv[argv.index("--lane-workers") + 1] = "1"
    argv[2:2] = ["--node-worker", "--candidate-id", candidate_id]
    if causal_probe:
        argv.insert(5, "--causal-probe")
    return (
        f"PYTHONDONTWRITEBYTECODE=1 PYTHONPATH={shlex.quote(remote.RUNTIME)} "
        + shlex.join(argv)
    )


def _local_v1(argv: list[str]) -> dict[str, Any]:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--candidate-id", default="retention")
    parser.add_argument("--seed", type=int, default=D7_PROFILE.selection.first_seed)
    parser.add_argument("--causal-probe", action="store_true")
    args = parser.parse_args(argv)
    plan = remote.campaign_plans_v1(D7_PROFILE)[SELECTION]
    if (args.seed, args.seed + D7_PROFILE.partner_seed_offset) not in plan.seed_pairs:
        raise ValueError("seed is outside the frozen D7 selection cohort")
    authority_path = remote._profile_local_path_v1(
        D7_PROFILE, D7_PROFILE.authority_filename
    )
    authority = remote.load_campaign_authority_v1(authority_path, profile=D7_PROFILE)
    manifest = _candidate_v1(authority, args.candidate_id)
    authority_sha256 = remote._sha256_file_v1(authority_path)

    sys.path.insert(0, str(Path.home() / "mine_code/scheduleurm/skill"))
    import scheduler

    _stage_v1(scheduler, authority_path)
    command = _remote_command_v1(
        args.seed, manifest["candidate_id"], authority_sha256,
        causal_probe=args.causal_probe,
    )
    rc, stdout, stderr = scheduler.run_on(
        NODE, command, timeout=3600, check=False
    )
    if rc:
        raise RuntimeError((stderr.strip() or stdout.strip())[-1800:])
    row = json.loads(stdout)
    if row.get("candidate_id") != manifest["candidate_id"]:
        raise RuntimeError("node001 returned a different candidate")
    return row


def main(argv: list[str] | None = None) -> int:
    argv = list(sys.argv[1:] if argv is None else argv)
    try:
        if argv and argv[0] == "--node-worker":
            row = _node_worker_v1(argv[1:])
        else:
            row = _local_v1(argv)
        print(json.dumps(row, ensure_ascii=False, sort_keys=True))
        return 0
    except Exception as exc:
        print(json.dumps({"status": "ERROR", "error": f"{type(exc).__name__}: {exc}"}, ensure_ascii=False))
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
