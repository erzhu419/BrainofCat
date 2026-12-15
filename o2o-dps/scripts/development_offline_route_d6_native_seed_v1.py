"""Evaluate one paired D6 route seed against a frozen campaign authority.

The shard never reopens Stage-5 or generates programs.  Selection evaluates
the authority's 256 searched successor programs plus retention; heldout
evaluates only the already-frozen winner and retention.  Each lane receives a
fresh native-v6 bridge and a fresh responsive-team model connection.
"""

from __future__ import annotations

import argparse
from concurrent.futures import ProcessPoolExecutor, as_completed
from contextlib import closing
from copy import deepcopy
from dataclasses import asdict, dataclass, replace
import hashlib
import json
import math
import multiprocessing
from pathlib import Path
import sys
from time import perf_counter
from typing import Any, Callable, Mapping, Sequence


ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from o2o_dps.chronicle_external_teammate_response_model_v1 import ABLATION_D
from o2o_dps.offline_route_authority_runtime_v1 import (
    restore_native_route_case_authority_v1,
    substitute_successor_candidate_v1,
)
from o2o_dps.offline_route_d6_selection_v1 import (
    FIXED_HORIZON,
    HELDOUT,
    SELECTION,
    SUCCESSOR_CLEAR,
    TECHNICAL_INVALID,
    build_d6_two_wave_endpoint_row_v1,
)
from o2o_dps.offline_route_execution_phenotype_v1 import (
    OfflineRouteExecutionPhenotypeV1Error,
    build_successor_execution_phenotype_v1,
    unavailable_successor_execution_phenotype_v1,
)
from o2o_dps.offline_route_campaign_profile_v1 import (
    D6_PROFILE,
    RouteCampaignProfileV1,
    profile_for_authority_v1,
)
from o2o_dps.offline_route_program_v1 import (
    build_responsive_route_program_runtime_v1,
)
from o2o_dps.responsive_route_driven_bridge_v1 import (
    NativeDynamicV6ResponsiveRouteActionProgramReplayV1,
    ResponsiveRouteDrivenBridgeV1,
)
from o2o_dps.responsive_team_hpc_result_loader_v1 import (
    CurrentSourceDeclarationV1,
)
from o2o_dps.responsive_team_runtime_store_v1 import (
    open_responsive_team_runtime_store_v1,
)
from o2o_dps.sim_bridge_dynamic_v6 import (
    ROUTE_GATE_APPLIED,
    SimulatorBridgeDynamicV6,
)
from o2o_dps.wave_action_sequence_search_v1 import ReplayStatusV1
from scripts.development_offline_route_d6_remote_v1 import (
    validate_campaign_authority_v1,
)


JSONMap = dict[str, Any]
_SHA256_CHARS = frozenset("0123456789abcdef")


@dataclass(frozen=True)
class _ForkLaneContextV1:
    args: argparse.Namespace
    base_compiled: Any
    manifests: tuple[JSONMap, ...]


_FORK_LANE_CONTEXT_V1: _ForkLaneContextV1 | None = None


def _sha256_file_v1(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _require_sha256_v1(value: str, label: str) -> str:
    if (
        not isinstance(value, str)
        or len(value) != 64
        or any(character not in _SHA256_CHARS for character in value)
    ):
        raise ValueError(f"{label} must be lowercase SHA-256 text")
    return value


def _load_json_with_sha256_v1(
    path: Path, expected_sha256: str, label: str
) -> JSONMap:
    expected = _require_sha256_v1(expected_sha256, f"{label} SHA-256")
    if _sha256_file_v1(path) != expected:
        raise ValueError(f"{label} file digest differs")
    value = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(value, dict):
        raise ValueError(f"{label} must be a JSON object")
    return value


def _selection_manifests_v1(
    *,
    authority: Mapping[str, Any],
    phase: str,
    selection_output: Mapping[str, Any] | None,
    profile: RouteCampaignProfileV1 = D6_PROFILE,
) -> tuple[JSONMap, ...]:
    contract = authority["selection_contract"]
    manifests = tuple(dict(row) for row in contract["candidate_manifests"])
    if phase == SELECTION:
        if selection_output is not None:
            raise ValueError("selection must not read a selection output")
        return manifests
    if phase != HELDOUT:
        raise ValueError("phase must be selection or heldout")
    if not isinstance(selection_output, Mapping):
        raise ValueError("heldout requires the frozen selection output")
    if (
        selection_output.get("schema") != profile.selection_output_schema
        or selection_output.get("status") != profile.selection_status
        or selection_output.get("implementation_revision")
        != profile.implementation_revision
        or selection_output.get("campaign_id") != contract["campaign_id"]
        or (
            profile.require_execution_phenotype
            and selection_output.get("campaign_profile_id") != profile.profile_id
        )
    ):
        raise ValueError("heldout selection output identity differs")
    receipt = selection_output.get("selection_receipt")
    frozen = receipt.get("frozen_candidate") if isinstance(receipt, Mapping) else None
    if not isinstance(frozen, Mapping):
        raise ValueError("heldout selection output lacks frozen_candidate")
    winner_id = frozen.get("candidate_id")
    by_id = {row["candidate_id"]: row for row in manifests}
    if winner_id not in by_id or dict(frozen) != by_id[winner_id]:
        raise ValueError("heldout frozen candidate differs from authority")
    retention_id = contract["retention_candidate_id"]
    if winner_id == retention_id:
        raise ValueError("heldout winner equals retention; two-lane contract cannot run")
    return (by_id[retention_id], by_id[winner_id])


def _seed_is_in_cohort_v1(
    contract: Mapping[str, Any], phase: str, simulator_seed: int, teammate_seed: int
) -> bool:
    return {
        "simulator_seed": simulator_seed,
        "teammate_seed": teammate_seed,
    } in contract["paired_seed_cohorts"][phase]


def _nonnegative_int_or_none(value: object) -> int | None:
    return value if type(value) is int and value >= 0 else None


def _finite_number_or_none(value: object) -> float | None:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return None
    result = float(value)
    return result if math.isfinite(result) else None


def _boundary_times_v1(
    gate: Mapping[str, Any] | None,
) -> tuple[int | None, int | None]:
    if not isinstance(gate, Mapping):
        return None, None
    triggered = _nonnegative_int_or_none(gate.get("triggered_at_ms"))
    unlocked = _nonnegative_int_or_none(gate.get("unlock_at_ms"))
    return (triggered, unlocked) if triggered is not None and unlocked is not None else (None, None)


def build_endpoint_row_from_route_diagnostic_v1(
    *,
    cohort: str,
    manifest: Mapping[str, Any],
    simulator_seed: int,
    teammate_seed: int,
    replay_status: str,
    replay_invalid_reason: str | None,
    route_elapsed_ms: int,
    diagnostic: Mapping[str, Any] | None,
    successor_target_indexes: Sequence[int],
    successor_initial_required_health_by_index: Mapping[int, float],
    gate_gap_ms: int,
    successor_horizon_ms: int,
) -> JSONMap:
    """Reduce one native route replay to the compact D6 endpoint schema."""

    candidate_id = str(manifest["candidate_id"])
    behavior_key = str(manifest["behavior_key"])
    technical_valid = replay_status != ReplayStatusV1.INVALID.value
    reason: str | None = None
    diagnostic = diagnostic if isinstance(diagnostic, Mapping) else {}
    gate = diagnostic.get("gate")
    gate = gate if isinstance(gate, Mapping) else None
    predecessor_dead_ms, unlock_ms = _boundary_times_v1(gate)
    state_time_ms = _nonnegative_int_or_none(diagnostic.get("state_time_ms"))
    expected_indexes = tuple(successor_target_indexes)

    if technical_valid and (
        gate is None
        or gate.get("status") != ROUTE_GATE_APPLIED
        or predecessor_dead_ms is None
        or unlock_ms is None
        or unlock_ms != predecessor_dead_ms + gate_gap_ms
        or gate.get("successor_horizon_ms") != successor_horizon_ms
        or gate.get("successor_horizon_at_ms") != unlock_ms + successor_horizon_ms
    ):
        technical_valid = False
        reason = "ROUTE_GATE_BOUNDARY_INVALID"

    targets_by_index: dict[int, Mapping[str, Any]] = {}
    raw_targets = diagnostic.get("targets")
    if isinstance(raw_targets, list):
        for row in raw_targets:
            if isinstance(row, Mapping) and type(row.get("target_index")) is int:
                index = row["target_index"]
                if index in targets_by_index:
                    targets_by_index = {}
                    break
                targets_by_index[index] = row
    successor_rows = [targets_by_index.get(index) for index in expected_indexes]
    initial_required_total = 0.0
    current_total = 0.0
    successor_cleared = False
    if technical_valid:
        if not expected_indexes or any(row is None for row in successor_rows):
            technical_valid = False
            reason = "SUCCESSOR_TARGET_ENDPOINT_MISSING"
        else:
            for row in successor_rows:
                assert row is not None
                current = _finite_number_or_none(row.get("current_health"))
                maximum = _finite_number_or_none(row.get("maximum_health"))
                initial_required = _finite_number_or_none(
                    successor_initial_required_health_by_index.get(
                        int(row["target_index"])
                    )
                )
                dead = row.get("dead")
                if (
                    current is None
                    or maximum is None
                    or maximum <= 0.0
                    or initial_required is None
                    or initial_required <= 0.0
                    or initial_required > maximum + 1e-9
                    or current < 0.0
                    or current > initial_required + 1e-9
                    or not isinstance(dead, bool)
                    or dead != (current <= 1e-9)
                ):
                    technical_valid = False
                    reason = "SUCCESSOR_TARGET_ENDPOINT_INVALID"
                    break
                current_total += current
                initial_required_total += initial_required
            if technical_valid:
                successor_cleared = all(
                    bool(row["dead"]) for row in successor_rows if row is not None
                )

    damage_summary = diagnostic.get("candidate_successor_damage")
    focal_damage = (
        _finite_number_or_none(damage_summary.get("applied_damage"))
        if isinstance(damage_summary, Mapping)
        else None
    )
    actor_audit = diagnostic.get("actor_lifecycle_leak_audit")
    if technical_valid and (
        focal_damage is None
        or focal_damage < 0.0
        or not isinstance(actor_audit, Mapping)
        or actor_audit.get("union_roster_emission_leakage_detected") is not False
        or actor_audit.get("no_responsive_wakes_observed_in_gap") is not True
        or actor_audit.get("gap_wake_violation_count") != 0
    ):
        technical_valid = False
        reason = "DAMAGE_OR_ACTOR_LIFECYCLE_DIAGNOSTIC_INVALID"

    if technical_valid:
        assert unlock_ms is not None
        horizon_at = unlock_ms + successor_horizon_ms
        exact_endpoint = diagnostic.get("endpoint_reached") is True
        if (
            state_time_ms is None
            or route_elapsed_ms != state_time_ms
            or state_time_ms < unlock_ms
        ):
            technical_valid = False
            reason = "SUCCESSOR_TERMINAL_TIME_INVALID"
        elif successor_cleared:
            if state_time_ms > horizon_at:
                technical_valid = False
                reason = "SUCCESSOR_CLEAR_AFTER_HORIZON"
        elif not exact_endpoint or state_time_ms != horizon_at:
            technical_valid = False
            reason = "FIXED_HORIZON_ENDPOINT_NOT_REACHED"

    if technical_valid:
        route_status = SUCCESSOR_CLEAR if successor_cleared else FIXED_HORIZON
        residual = current_total / initial_required_total
        row_focal_damage = focal_damage
    else:
        route_status = TECHNICAL_INVALID
        successor_cleared = None
        residual = None
        row_focal_damage = None

    row = build_d6_two_wave_endpoint_row_v1(
        cohort=cohort,
        candidate_id=candidate_id,
        behavior_key=behavior_key,
        simulator_seed=simulator_seed,
        teammate_seed=teammate_seed,
        technical_valid=technical_valid,
        replay_status=replay_status,
        successor_cleared=successor_cleared,
        successor_residual_required_health_fraction=residual,
        successor_focal_effective_damage=row_focal_damage,
        route_terminal_status=route_status,
        route_terminal_elapsed_ms=max(0, route_elapsed_ms),
        actual_predecessor_all_dead_ms=predecessor_dead_ms,
        actual_gate_unlock_ms=unlock_ms,
    )
    # Invalid rows remain compact, but retaining a reason makes simulator or
    # policy failures actionable without pulling a full trace from the node.
    if not technical_valid:
        row["technical_invalid_reason"] = reason or "REPLAY_INVALID"
        if replay_invalid_reason:
            row["replay_invalid_reason"] = str(replay_invalid_reason)
    return row


def attach_successor_execution_phenotype_v1(
    row: JSONMap,
    outcome: Any,
    runtime_audit_events: Sequence[Mapping[str, Any]],
    *,
    wave_runtime_audits: Mapping[str, Sequence[Mapping[str, Any]]] | None = None,
) -> JSONMap:
    """Attach the compact phenotype required from every new runner lane."""

    unlock_ms = row.get("actual_gate_unlock_ms")
    if unlock_ms is None:
        phenotype = unavailable_successor_execution_phenotype_v1(
            "SUCCESSOR_UNLOCK_NOT_OBSERVED"
        )
    else:
        try:
            phenotype = build_successor_execution_phenotype_v1(
                outcome,
                runtime_audit_events,
                successor_unlock_ms=unlock_ms,
                wave_runtime_audits=wave_runtime_audits,
            )
        except OfflineRouteExecutionPhenotypeV1Error:
            # A valid endpoint without attributable accepted-action evidence
            # must not silently enter a later D7 equivalence cohort.  Invalid
            # D6 lanes still retain a compact absence receipt for diagnosis.
            if row.get("technical_valid") is True:
                raise
            phenotype = unavailable_successor_execution_phenotype_v1(
                "EXECUTION_EVIDENCE_INVALID"
            )
    row["successor_execution_phenotype"] = phenotype
    return row


def _run_lane_v1(
    *,
    args: argparse.Namespace,
    base_compiled: Any,
    manifest: Mapping[str, Any],
    diagnostic_callback: Callable[..., None] | None = None,
) -> JSONMap:
    compiled = substitute_successor_candidate_v1(base_compiled, manifest)
    program, source_binding = build_responsive_route_program_runtime_v1(
        compiled.route_program
    )
    sessions: list[Any] = []
    observations: list[tuple[Any, tuple[Any, ...]]] = []
    native_observations: list[tuple[Mapping[str, Any], tuple[Any, ...]]] = []
    damage_capture: JSONMap = {}

    class DiagnosticSession:
        def __init__(self, session: Any) -> None:
            self.session = session

        def __call__(self, observation: Any, available: tuple[Any, ...]) -> Any:
            observations.append((deepcopy(observation), available))
            # The policy projection intentionally drops route gates and
            # reindexes targets. Diagnostics use the already synchronized
            # native state, without adding a read or exposing it to policy.
            native_observations.append((deepcopy(wrappers[0]._last_state), available))
            return self.session(observation, available)

        def __getattr__(self, name: str) -> Any:
            return getattr(self.session, name)

    class DiagnosticBridge(SimulatorBridgeDynamicV6):
        def __exit__(self, exc_type: Any, exc: Any, traceback: Any) -> Any:
            # This read-only stream includes actual queued melee hits, unlike
            # QUEUE_SET receipts. Capture it before the native process closes.
            try:
                damage_capture.update(asdict(self.dynamic_candidate_damage_receipts(cursor=0)))
            except Exception as error:
                damage_capture["error"] = f"{type(error).__name__}: {error}"
            return super().__exit__(exc_type, exc, traceback)

    def open_tracked_session() -> Any:
        session = source_binding.open_session()
        sessions.append(session)
        return DiagnosticSession(session) if diagnostic_callback is not None else session

    binding = replace(source_binding, resolver_factory=open_tracked_session)
    loaded = open_responsive_team_runtime_store_v1(
        args.runtime_store,
        expected_result_content_sha256=args.result_sha256,
        expected_model_content_sha256=args.model_sha256,
        variant_id=ABLATION_D,
        current_source=CurrentSourceDeclarationV1(
            stage5_content_sha256=args.stage5_content_sha256,
            component_id=args.component_id,
            declared_held_out=True,
        ),
    )
    wrappers: list[ResponsiveRouteDrivenBridgeV1] = []

    def bridge_factory() -> ResponsiveRouteDrivenBridgeV1:
        wrapper = ResponsiveRouteDrivenBridgeV1(
            bridge=(DiagnosticBridge if diagnostic_callback is not None else SimulatorBridgeDynamicV6)(
                args.bridge,
                cwd=args.simulator_root,
                environment={"GOMAXPROCS": "1"},
            ),
            compiled=compiled,
            loaded_model=loaded,
            teammate_seed=args.teammate_seed,
            pair_id=(
                f"{args.campaign_id}-{args.simulator_seed}-"
                f"{args.teammate_seed}"
            ),
            candidate_suffix_id=str(manifest["candidate_id"]),
        )
        wrappers.append(wrapper)
        return wrapper

    replay = NativeDynamicV6ResponsiveRouteActionProgramReplayV1(
        bridge_factory=bridge_factory,
        compiled=compiled,
        imported_bindings=(binding,),
    )
    try:
        outcome = replay.replay(
            args.simulator_seed,
            program,
            max_decisions=args.max_decisions,
        )
    finally:
        with closing(loaded.model):
            pass
    if len(sessions) != 1:
        raise RuntimeError(
            f"candidate {manifest['candidate_id']} opened {len(sessions)} route sessions"
        )
    if len(wrappers) > 1:
        raise RuntimeError(
            f"candidate {manifest['candidate_id']} opened multiple native environments"
        )
    diagnostic = wrappers[0].route_endpoint_diagnostic() if wrappers else None
    replay_status = (
        outcome.status.value
        if isinstance(outcome.status, ReplayStatusV1)
        else str(outcome.status)
    )
    elapsed = _nonnegative_int_or_none(outcome.state.get("time_ms")) or 0
    gate = compiled.route_gates.gates[-1]
    initial_required_health = {
        row.target_index: row.current_health
        for row in compiled.case.dynamic_config.target_health
        if row.target_index in gate.unlock_target_indexes
    }
    row = build_endpoint_row_from_route_diagnostic_v1(
        cohort=args.phase,
        manifest=manifest,
        simulator_seed=args.simulator_seed,
        teammate_seed=args.teammate_seed,
        replay_status=replay_status,
        replay_invalid_reason=outcome.invalid_reason,
        route_elapsed_ms=elapsed,
        diagnostic=diagnostic,
        successor_target_indexes=gate.unlock_target_indexes,
        successor_initial_required_health_by_index=initial_required_health,
        gate_gap_ms=gate.gap_ms,
        successor_horizon_ms=gate.successor_horizon_ms,
    )
    wave_audits = {
        cell.wave_id: child.audit_events
        for cell, child in zip(
            sessions[0].route_program.cells, sessions[0].wave_sessions, strict=True
        )
    }
    row = attach_successor_execution_phenotype_v1(
        row,
        outcome,
        sessions[0].audit_events,
        wave_runtime_audits=wave_audits,
    )
    if diagnostic_callback is not None:
        diagnostic_wave_audits = {
            cell.wave_id: (*child.audit_events, {
                "kind": "ROUTE_WAVE_SESSION_DIAGNOSTIC",
                "domain_fallback_calls": child.domain_fallback_calls,
            }) for cell, child in zip(
                sessions[0].route_program.cells, sessions[0].wave_sessions, strict=True
            )
        }
        diagnostic_callback(
            endpoint=row, outcome=outcome, observations=observations,
            native_observations=native_observations,
            route_audit=sessions[0].audit_events, wave_audits=diagnostic_wave_audits,
            candidate_damage_capture=damage_capture,
        )
    return row


def _run_lane_index_v1(index: int) -> JSONMap:
    context = _FORK_LANE_CONTEXT_V1
    if context is None:
        raise RuntimeError("fork lane context is not initialized")
    return _run_lane_v1(
        args=context.args,
        base_compiled=context.base_compiled,
        manifest=context.manifests[index],
    )


def _run_lanes_in_fork_pool_v1(
    *,
    args: argparse.Namespace,
    base_compiled: Any,
    manifests: tuple[JSONMap, ...],
    workers: int,
) -> list[JSONMap]:
    global _FORK_LANE_CONTEXT_V1
    if _FORK_LANE_CONTEXT_V1 is not None:
        raise RuntimeError("fork lane context is already initialized")
    _FORK_LANE_CONTEXT_V1 = _ForkLaneContextV1(args, base_compiled, manifests)
    try:
        fork_context = multiprocessing.get_context("fork")
        with ProcessPoolExecutor(
            max_workers=workers, mp_context=fork_context
        ) as pool:
            futures = [
                pool.submit(_run_lane_index_v1, index)
                for index in range(len(manifests))
            ]
            return [future.result() for future in as_completed(futures)]
    finally:
        _FORK_LANE_CONTEXT_V1 = None


def run(args: argparse.Namespace) -> JSONMap:
    if args.compact_output_only is not True:
        raise ValueError("route seed shards support compact output only")
    authority = _load_json_with_sha256_v1(
        args.campaign_authority,
        args.campaign_authority_sha256,
        "campaign authority",
    )
    profile = profile_for_authority_v1(authority)
    if args.implementation_revision != profile.implementation_revision:
        raise ValueError("shard implementation revision differs from authority profile")
    if args.runner_interface_revision != profile.runner_interface_revision:
        raise ValueError("native runner interface revision differs from authority profile")
    authority = validate_campaign_authority_v1(authority, profile=profile)
    contract = authority["selection_contract"]
    if args.campaign_id != contract["campaign_id"]:
        raise ValueError("campaign_id differs from campaign authority")
    if not _seed_is_in_cohort_v1(
        contract, args.phase, args.simulator_seed, args.teammate_seed
    ):
        raise ValueError("paired seed lies outside the frozen cohort")

    selection_output = None
    selection_sha = None
    if args.phase == HELDOUT:
        if args.selection_output is None or args.selection_output_sha256 is None:
            raise ValueError("heldout requires selection output and SHA-256")
        selection_sha = _require_sha256_v1(
            args.selection_output_sha256, "selection output SHA-256"
        )
        selection_output = _load_json_with_sha256_v1(
            args.selection_output, selection_sha, "selection output"
        )
        if selection_output.get("campaign_authority_sha256") != args.campaign_authority_sha256:
            raise ValueError("selection output names a different campaign authority")
    elif args.selection_output is not None or args.selection_output_sha256 is not None:
        raise ValueError("selection must not read a selection output")

    manifests = _selection_manifests_v1(
        authority=authority,
        phase=args.phase,
        selection_output=selection_output,
        profile=profile,
    )
    if len(manifests) != args.expected_lane_count:
        raise ValueError("expected lane count differs from frozen candidate lanes")
    if not 1 <= args.lane_workers <= len(manifests):
        raise ValueError("lane-workers must be within the frozen lane count")

    base_compiled = restore_native_route_case_authority_v1(
        authority["native_route_case"]
    )
    route = contract["route"]
    final_gate = base_compiled.route_gates.gates[-1]
    if (
        base_compiled.dependent_wave_start.predecessor_wave_id
        != route["predecessor_wave_id"]
        or base_compiled.dependent_wave_start.successor_wave_id
        != route["successor_wave_id"]
        or final_gate.gap_ms != route["gate_gap_ms"]
        or final_gate.successor_horizon_ms != route["successor_horizon_ms"]
    ):
        raise ValueError("native route timing differs from selection contract")

    started = perf_counter()
    rows = _run_lanes_in_fork_pool_v1(
        args=args,
        base_compiled=base_compiled,
        manifests=manifests,
        workers=args.lane_workers,
    )
    rows.sort(key=lambda row: str(row["candidate_id"]))
    valid_count = sum(row["technical_valid"] is True for row in rows)
    workers = min(args.lane_workers, len(manifests))
    return {
        "schema": profile.shard_schema,
        "status": profile.shard_status,
        "implementation_revision": profile.implementation_revision,
        "runner_interface_revision": profile.runner_interface_revision,
        "phase": args.phase,
        "campaign_id": args.campaign_id,
        "executed_seed_pair": {
            "simulator_seed": args.simulator_seed,
            "teammate_seed": args.teammate_seed,
        },
        "campaign_authority_sha256": args.campaign_authority_sha256,
        "selection_output_sha256": selection_sha,
        "lane_count": len(rows),
        "parallel_lane_workers": workers,
        "predecessor_wave_id": route["predecessor_wave_id"],
        "successor_wave_id": route["successor_wave_id"],
        "gate_gap_ms": route["gate_gap_ms"],
        "successor_horizon_ms": route["successor_horizon_ms"],
        "route_cooldown_schedule_id": contract["route_cooldown_schedule_id"],
        "endpoint_rows": rows,
        "runtime_summary": {
            "wall_seconds": round(perf_counter() - started, 3),
            "lane_count": len(rows),
            "parallel_lane_workers": workers,
            "technical_valid_lane_count": valid_count,
            "technical_invalid_lane_count": len(rows) - valid_count,
        },
    }


def build_argument_parser_v1() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__)
    # The first group preserves the already-frozen D2-D5 source closure.  Only
    # the compact authority and SQLite runtime are opened by this shard.
    parser.add_argument("--metadata", type=Path, required=True)
    parser.add_argument("--stage5", type=Path, required=True)
    parser.add_argument("--exact-build", type=Path, required=True)
    parser.add_argument("--frozen-dispatch", type=Path, required=True)
    parser.add_argument("--runtime-store", type=Path, required=True)
    parser.add_argument("--bridge", type=Path, required=True)
    parser.add_argument("--simulator-root", type=Path, required=True)
    parser.add_argument("--component-id", required=True)
    parser.add_argument("--stage5-content-sha256", required=True)
    parser.add_argument("--partition-compressed-file-sha256", required=True)
    parser.add_argument("--result-sha256", required=True)
    parser.add_argument("--model-sha256", required=True)
    parser.add_argument("--wave-id", required=True)
    parser.add_argument("--attackability-mode", required=True)
    parser.add_argument("--deployed-runtime-binding", type=Path, required=True)

    parser.add_argument("--phase", choices=(SELECTION, HELDOUT), required=True)
    parser.add_argument("--implementation-revision", required=True)
    parser.add_argument("--runner-interface-revision", required=True)
    parser.add_argument("--campaign-authority", type=Path, required=True)
    parser.add_argument("--campaign-authority-sha256", required=True)
    parser.add_argument("--campaign-id", required=True)
    parser.add_argument("--simulator-seed", type=int, required=True)
    parser.add_argument("--teammate-seed", type=int, required=True)
    parser.add_argument("--expected-lane-count", type=int, required=True)
    parser.add_argument("--lane-workers", type=int, required=True)
    parser.add_argument("--selection-output", type=Path)
    parser.add_argument("--selection-output-sha256")
    parser.add_argument("--max-decisions", type=int, default=10_000)
    parser.add_argument("--compact-output-only", action="store_true")
    return parser


def main() -> int:
    args = build_argument_parser_v1().parse_args()
    if args.simulator_seed < 0 or args.teammate_seed < 0:
        raise SystemExit("paired seeds must be nonnegative")
    if args.expected_lane_count < 1 or args.lane_workers < 1:
        raise SystemExit("lane counts and workers must be positive")
    if args.max_decisions < 1:
        raise SystemExit("max-decisions must be positive")
    print(json.dumps(run(args), ensure_ascii=False, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
