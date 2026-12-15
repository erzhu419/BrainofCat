"""Replay a frozen D10 nominee and retention; return only a small lane diagnosis."""

from __future__ import annotations

import argparse
from collections import Counter, defaultdict
from copy import deepcopy
import json
from pathlib import Path
import shlex
import sys
from typing import Any, Mapping, Sequence

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from o2o_dps.offline_route_campaign_profile_v1 import D10_PROFILE
from o2o_dps.offline_route_d6_selection_v1 import HELDOUT, SELECTION
from scripts import development_offline_route_d6_native_seed_v1 as native
from scripts import development_offline_route_d6_remote_v1 as remote

REMOTE_SCRIPT = f"{remote.RUNTIME}/scripts/{Path(__file__).name}"
PROBE_IDS = {23894, 1680, 20662, 45961, 25286, 20569}
ACCEPTED_ACTION_KINDS = {"TERMINAL_GCD", "QUEUE_SET", "OPTIONAL_OFF_GCD_EXECUTED"}


def project_decision_observation_v1(observation: Any, available: Sequence[Any]) -> dict[str, Any]:
    """Explicitly retain current policy fields, never raw environment suffixes."""
    state = observation.state
    power = state.get("power", {})
    semantics = state.get("dynamic_target_semantics", {})
    return {
        "time_ms": observation.visibility_cutoff_ms,
        "rage": power.get("current"),
        "gcd_remaining_ms": state.get("gcd_remaining_ms"),
        "mh_swing_remaining_ms": state.get("mh_swing_remaining_ms"),
        "stance": state.get("stance"),
        "swing_queue": deepcopy(state.get("swing_queue")),
        "target_health_percent": state.get("target_health_percent"),
        "execute_phase_20": state.get("execute_phase_20"),
        "targets": [
            {key: row.get(key) for key in (
                "target_index", "current_health", "maximum_health", "attackable", "dead"
            )} for row in semantics.get("targets", [])
        ],
        "action_readiness": [
            {"action": row.action.to_wire(), "legal": row.legal,
             "ready_in_ms": row.ready_in_ms, "triggers_gcd": row.triggers_gcd}
            for row in available if row.action.spell_id in PROBE_IDS
        ],
    }


def reduce_lane_diagnostic_v1(*, endpoint: Mapping[str, Any], outcome: Any,
        observations: Sequence[tuple[Any, Sequence[Any]]],
        route_audit: Sequence[Mapping[str, Any]],
        wave_audits: Mapping[str, Sequence[Mapping[str, Any]]],
        candidate_damage_capture: Mapping[str, Any], successor_wave_id: str,
        successor_target_indexes: Sequence[int]) -> dict[str, Any]:
    unlock = endpoint.get("actual_gate_unlock_ms")
    if not isinstance(unlock, int):
        return {"status": "NO_SUCCESSOR_UNLOCK", "endpoint": dict(endpoint)}
    audit = wave_audits.get(successor_wave_id, ())
    selected_by_time: dict[int, list[Mapping[str, Any]]] = defaultdict(list)
    for row in audit:
        if (str(row.get("kind", "")).endswith("SELECTED") or row.get("kind") == "SEARCHED_WAIT"):
            at = row.get("state_time_ms")
            if isinstance(at, int):
                selected_by_time[at].append(row)
    route_selected = {row["proposal_index"]: row for row in route_audit
        if row.get("kind") == "ROUTE_DECISION_SELECTED"}
    receipts_by_decision: dict[int, list[Mapping[str, Any]]] = defaultdict(list)
    for row in outcome.receipts:
        if isinstance(row.get("decision_index"), int):
            receipts_by_decision[row["decision_index"]].append(row)

    accepted, bins, wait_checkpoints = [], {}, []
    waits: dict[tuple[Any, Any], dict[str, Any]] = {}
    blocked_counts: Counter[str] = Counter()
    for index, (observation, available) in enumerate(observations):
        now = observation.visibility_cutoff_ms
        if now < unlock:
            continue
        observed = project_decision_observation_v1(observation, available)
        observed["offset_from_unlock_ms"] = now - unlock
        owner = route_selected.get(index, {})
        options = selected_by_time.get(now, [])
        source = options.pop(0) if owner.get("owner_kind") == "WAVE_PROGRAM" and options else {}
        reason = source.get("reason", owner.get("owner_kind", "UNATTRIBUTED"))
        fragment_index = source.get("fragment_index")
        observed["fragment_index"] = fragment_index
        observed["selection_reason"] = reason
        bins.setdefault((now - unlock) // 500, observed)
        for receipt in receipts_by_decision[index]:
            kind = receipt.get("kind")
            if kind in ACCEPTED_ACTION_KINDS:
                accepted.append({"kind": kind, "action": dict(receipt["action"]),
                    "time_ms": receipt["state_time_ms"],
                    "offset_from_unlock_ms": receipt["state_time_ms"] - unlock,
                    "fragment_index": fragment_index, "reason": reason,
                    "before": observed})
            elif kind == "TERMINAL_WAIT":
                key = (fragment_index, reason)
                if key not in waits and len(wait_checkpoints) < 2:
                    wait_checkpoints.append(observed)
                item = waits.setdefault(key, {"fragment_index": fragment_index, "reason": reason,
                    "count": 0, "requested_wait_ms": 0, "actual_wait_ms": 0,
                    "first_offset_ms": now - unlock, "last_offset_ms": now - unlock,
                    "ready_actions_ignored": {}})
                item["count"] += 1
                item["requested_wait_ms"] += receipt["wait_ms"]
                # Native wait schedules a wake but returns the pre-wait
                # timestamp. The next clean decision (or terminal endpoint)
                # observes completion; teammate wakes may interrupt it early.
                completed_at = (observations[index + 1][0].visibility_cutoff_ms
                    if index + 1 < len(observations) else outcome.elapsed_ms)
                item["actual_wait_ms"] += max(0, completed_at - now)
                item["last_offset_ms"] = completed_at - unlock
                for action in observed["action_readiness"]:
                    name = json.dumps(action["action"], sort_keys=True)
                    if action["legal"] and action["ready_in_ms"] == 0 and action["triggers_gcd"]:
                        counts = item["ready_actions_ignored"]
                        counts[name] = counts.get(name, 0) + 1
                    elif not action["legal"]:
                        blocked_counts[name] += 1

    damage_events, by_action = [], {}
    for row in candidate_damage_capture.get("receipts", ()):
        if row["time_ms"] < unlock or row["target_index"] not in successor_target_indexes:
            continue
        action = {key: value for key, value in row["action"].items() if value}
        name = json.dumps(action, sort_keys=True)
        item = by_action.setdefault(name, {"action": action, "event_count": 0,
            "applied_damage": 0.0, "outcomes": {}, "execution_ids": set()})
        item["event_count"] += 1
        item["applied_damage"] += row["applied_damage"]
        item["execution_ids"].add(row["execution_id"])
        item["outcomes"][row["outcome"]] = item["outcomes"].get(row["outcome"], 0) + 1
        damage_events.append({key: row[key] for key in (
            "time_ms", "target_index", "applied_damage", "outcome", "status", "execution_id"
        )} | {"action": action, "offset_from_unlock_ms": row["time_ms"] - unlock})
    for item in by_action.values():
        item["execution_count"] = len(item.pop("execution_ids"))
    rejected = [row for row in audit if row.get("kind") == "FRAGMENT_GUARD_REJECTED"]
    return {
        "status": "CAPTURED", "endpoint": dict(endpoint),
        "successor_duration_ms": outcome.elapsed_ms - unlock,
        "accepted_gcd_count": sum(row["kind"] == "TERMINAL_GCD" for row in accepted),
        "accepted_queue_set_count": sum(row["kind"] == "QUEUE_SET" for row in accepted),
        "accepted_actions": accepted, "observation_bins_500ms": list(bins.values()),
        "wait_groups": list(waits.values()), "wait_checkpoints": wait_checkpoints,
        "illegal_action_wait_observation_counts": dict(blocked_counts),
        "fragment_completions": [dict(row) for row in audit if row.get("kind") == "FRAGMENT_COMPLETED"],
        "guard_failed_predicate_counts": dict(Counter(predicate for row in rejected
            for predicate in row.get("failed_predicates", ()))),
        "guard_rejection_examples": [dict(row) for row in rejected[:6]],
        "native_damage_by_action": list(by_action.values()), "native_damage_events": damage_events,
        "damage_capture_error": candidate_damage_capture.get("error"),
        "contract": {"waits_count_as_gcd": False, "queue_set_is_swing_execution": False,
            "wait_completion_source": "NEXT_CLEAN_DECISION_OR_TERMINAL_ENDPOINT",
            "observation_source": "ALREADY_CAUSAL_POLICY_VIEW", "diagnostic_only": True},
    }


def _node_worker_v1(argv: list[str]) -> dict[str, Any]:
    parser = argparse.ArgumentParser(add_help=False)
    parser.add_argument("--seed", type=int, required=True)
    parser.add_argument("--candidate-id", default="d10-fragment-candidate-0042")
    options, remaining = parser.parse_known_args(argv)
    args = native.build_argument_parser_v1().parse_args(remaining)
    args.simulator_seed = options.seed
    args.teammate_seed = options.seed + D10_PROFILE.partner_seed_offset
    authority = native._load_json_with_sha256_v1(
        args.campaign_authority, args.campaign_authority_sha256, "campaign authority")
    authority = remote.validate_campaign_authority_v1(authority, profile=D10_PROFILE)
    contract = authority["selection_contract"]
    if not native._seed_is_in_cohort_v1(contract, args.phase, args.simulator_seed, args.teammate_seed):
        raise ValueError("diagnostic seed is outside the frozen D10 cohort")
    by_id = {row["candidate_id"]: row for row in contract["candidate_manifests"]}
    manifests = (by_id[contract["retention_candidate_id"]], by_id[options.candidate_id])
    compiled = native.restore_native_route_case_authority_v1(authority["native_route_case"])
    diagnoses = []
    for manifest in manifests:
        def capture(**values: Any) -> None:
            diagnoses.append(reduce_lane_diagnostic_v1(**values,
                successor_wave_id=contract["route"]["successor_wave_id"],
                successor_target_indexes=compiled.route_gates.gates[-1].unlock_target_indexes))
        native._run_lane_v1(args=args, base_compiled=compiled, manifest=manifest,
            diagnostic_callback=capture)
    return {"schema": "offline_route_fragment_diagnostic/v1", "status": "DIAGNOSTIC_REPLAY_COMPLETE",
        "seed": options.seed, "candidate_id": options.candidate_id, "lanes": diagnoses}


def build_remote_command_v1(seed: int, authority_sha256: str,
        candidate_id: str = "d10-fragment-candidate-0042") -> str:
    phase = HELDOUT if D10_PROFILE.heldout.first_seed <= seed < (
        D10_PROFILE.heldout.first_seed + D10_PROFILE.heldout.seed_count
    ) else SELECTION
    argv = list(remote._d2_argv())
    argv[1] = REMOTE_SCRIPT
    for option in ("--simulator-seed", "--teammate-seed", "--seed-count", "--lane-workers"):
        if option in argv:
            at = argv.index(option)
            del argv[at:at + 2]
    argv[argv.index("--bridge") + 1] = remote.D6_BRIDGE_REMOTE
    authority_path = remote._profile_remote_path_v1(D10_PROFILE, D10_PROFILE.authority_filename)
    argv.extend(["--seed", str(seed), "--candidate-id", candidate_id,
        "--phase", phase, "--implementation-revision", D10_PROFILE.implementation_revision,
        "--runner-interface-revision", D10_PROFILE.runner_interface_revision,
        "--campaign-authority", authority_path, "--campaign-authority-sha256", authority_sha256,
        "--campaign-id", D10_PROFILE.campaign_id, "--simulator-seed", str(seed),
        "--teammate-seed", str(seed + D10_PROFILE.partner_seed_offset),
        "--expected-lane-count", "2", "--lane-workers", "1", "--compact-output-only"])
    return f"PYTHONDONTWRITEBYTECODE=1 PYTHONPATH={shlex.quote(remote.RUNTIME)} " + shlex.join(argv)


def main() -> int:
    print(json.dumps(_node_worker_v1(sys.argv[1:]), ensure_ascii=False, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
