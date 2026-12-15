"""Compact accepted-action phenotypes for successor-wave route execution.

The full responsive replay receipts remain worker-local.  This module joins
accepted bridge operations to the searched runtime audit, discards everything
before the observed successor unlock, and reduces the resulting action stream
to one stable key plus source counts.  The key is used to identify candidates
which executed identically on every discovery seed; it is not an artifact
integrity checksum.
"""

from __future__ import annotations

from collections import defaultdict
import hashlib
import json
from typing import Any, Mapping, Sequence

from .offline_wave_execution_trace_v1 import (
    OfflineWaveExecutionTraceV1Error,
    project_offline_wave_execution_trace_v1,
)
from .sim_bridge import ActionRef, SimBridgeProtocolError
from .wave_action_sequence_search_v1 import ScheduleReplayOutcomeV1


JSONMap = dict[str, Any]
SCHEMA = "offline_route_successor_execution_phenotype/v1"
GROUP_SCHEMA = "offline_route_successor_execution_equivalence/v1"
CAPTURED = "CAPTURED"
NOT_CAPTURED = "NOT_CAPTURED"

EXPLICIT_ACTION = "EXPLICIT_ACTION"
TAIL_FILL = "TAIL_FILL"
OTHER = "OTHER"

_SOURCE_BY_PROPOSAL_KIND = {
    "SEARCHED_PROGRAM_STEP": EXPLICIT_ACTION,
    "SEARCHED_TAIL_FILL": TAIL_FILL,
}
_OUTCOME_KINDS = frozenset(
    {
        "SEARCHED_PROPOSAL_EXECUTION_CONFIRMED",
        "SEARCHED_PROPOSAL_ACTION_NOT_EXECUTED",
        "SEARCHED_PROPOSAL_REPLACED_BEFORE_EXECUTION",
    }
)
_SOURCES = (EXPLICIT_ACTION, TAIL_FILL, OTHER)
_LANES = frozenset({"gcd", "queue", "off_gcd"})
_SHA256_CHARS = frozenset("0123456789abcdef")


class OfflineRouteExecutionPhenotypeV1Error(ValueError):
    """Accepted route execution cannot form one compact phenotype."""


def _nonnegative_int(value: object, label: str) -> int:
    if isinstance(value, bool) or not isinstance(value, int) or value < 0:
        raise OfflineRouteExecutionPhenotypeV1Error(
            f"{label} must be a nonnegative integer"
        )
    return value


def _runtime_source_by_decision_v1(
    audit_events: Sequence[Mapping[str, Any]],
) -> dict[int, tuple[str, tuple[tuple[str, tuple[int, int, int, int]], ...] | None, tuple[str, ...] | None]]:
    if not isinstance(audit_events, Sequence) or isinstance(
        audit_events, (str, bytes, bytearray)
    ):
        raise TypeError("audit_events must be a sequence")
    result: dict[
        int,
        tuple[
            str,
            tuple[tuple[str, tuple[int, int, int, int]], ...] | None,
            tuple[str, ...] | None,
        ],
    ] = {}
    for event_index, raw in enumerate(audit_events):
        if not isinstance(raw, Mapping):
            raise OfflineRouteExecutionPhenotypeV1Error(
                f"audit_events[{event_index}] must be an object"
            )
        if raw.get("kind") not in _OUTCOME_KINDS:
            continue
        decision = raw.get("execution_decision_index")
        if decision is None:
            continue
        decision_index = _nonnegative_int(
            decision,
            f"audit_events[{event_index}].execution_decision_index",
        )
        proposal_index = _nonnegative_int(
            raw.get("proposal_index"),
            f"audit_events[{event_index}].proposal_index",
        )
        if proposal_index != decision_index:
            raise OfflineRouteExecutionPhenotypeV1Error(
                "runtime proposal ordinal differs from execution decision"
            )
        if decision_index in result:
            raise OfflineRouteExecutionPhenotypeV1Error(
                f"decision {decision_index} has multiple runtime outcomes"
            )
        accepted_actions = raw.get("accepted_actions", [])
        if not isinstance(accepted_actions, list):
            raise OfflineRouteExecutionPhenotypeV1Error(
                f"decision {decision_index} runtime actions are malformed"
            )
        signatures: list[tuple[str, tuple[int, int, int, int]]] = []
        for action_index, action_row in enumerate(accepted_actions):
            if not isinstance(action_row, Mapping):
                raise OfflineRouteExecutionPhenotypeV1Error(
                    f"decision {decision_index} runtime action {action_index} is malformed"
                )
            kind = action_row.get("kind")
            if not isinstance(kind, str) or not kind:
                raise OfflineRouteExecutionPhenotypeV1Error(
                    f"decision {decision_index} runtime action {action_index} lacks kind"
                )
            signatures.append(
                (
                    kind,
                    _canonical_action_v1(
                        action_row.get("action"),
                        f"decision {decision_index} runtime action {action_index}",
                    ),
                )
            )
        source = (
            _SOURCE_BY_PROPOSAL_KIND.get(str(raw.get("proposal_kind")), OTHER)
            if raw.get("kind") == "SEARCHED_PROPOSAL_EXECUTION_CONFIRMED"
            else OTHER
        )
        result[decision_index] = (source, tuple(signatures), None)
    return result


def _route_runtime_source_by_decision_v1(
    route_audit_events: Sequence[Mapping[str, Any]],
    wave_runtime_audits: Mapping[str, Sequence[Mapping[str, Any]]],
) -> dict[int, tuple[str, tuple[tuple[str, tuple[int, int, int, int]], ...] | None, tuple[str, ...] | None]]:
    """Join global route decisions to the wave-local proposal ordinals."""

    selected: dict[int, tuple[str, str | None, int | None]] = {}
    recorded: dict[int, Mapping[str, Any]] = {}
    wave_proposal_counts: dict[str, int] = defaultdict(int)
    for event_index, raw in enumerate(route_audit_events):
        if not isinstance(raw, Mapping):
            raise OfflineRouteExecutionPhenotypeV1Error(
                f"route audit event {event_index} must be an object"
            )
        kind = raw.get("kind")
        if kind not in {"ROUTE_DECISION_SELECTED", "ROUTE_DECISION_EXECUTION_RECORDED"}:
            continue
        decision_index = _nonnegative_int(
            raw.get("proposal_index"),
            f"route audit event {event_index} proposal_index",
        )
        if kind == "ROUTE_DECISION_SELECTED":
            if decision_index in selected:
                raise OfflineRouteExecutionPhenotypeV1Error(
                    f"route decision {decision_index} has multiple owners"
                )
            owner = raw.get("owner_kind")
            wave = raw.get("wave_id")
            if owner not in {"WAVE_PROGRAM", "ROUTE_COOLDOWN", "ROUTE_WAIT"}:
                raise OfflineRouteExecutionPhenotypeV1Error(
                    f"route decision {decision_index} has invalid owner"
                )
            if owner == "WAVE_PROGRAM":
                if not isinstance(wave, str) or not wave:
                    raise OfflineRouteExecutionPhenotypeV1Error(
                        f"route decision {decision_index} lacks wave ID"
                    )
                local_index = wave_proposal_counts[wave]
                wave_proposal_counts[wave] += 1
            else:
                local_index = None
            selected[decision_index] = (owner, wave, local_index)
        else:
            if decision_index in recorded:
                raise OfflineRouteExecutionPhenotypeV1Error(
                    f"route decision {decision_index} has multiple executions"
                )
            recorded[decision_index] = raw

    child_outcomes: dict[str, dict[int, Mapping[str, Any]]] = {}
    for wave, events in wave_runtime_audits.items():
        if not isinstance(wave, str) or not wave:
            raise OfflineRouteExecutionPhenotypeV1Error(
                "wave runtime audit has an invalid wave ID"
            )
        if not isinstance(events, Sequence) or isinstance(events, (str, bytes, bytearray)):
            raise OfflineRouteExecutionPhenotypeV1Error(
                f"wave {wave!r} runtime audit must be a sequence"
            )
        outcomes: dict[int, Mapping[str, Any]] = {}
        for event_index, raw in enumerate(events):
            if not isinstance(raw, Mapping):
                raise OfflineRouteExecutionPhenotypeV1Error(
                    f"wave {wave!r} audit event {event_index} must be an object"
                )
            if raw.get("kind") not in _OUTCOME_KINDS:
                continue
            local_index = _nonnegative_int(
                raw.get("proposal_index"),
                f"wave {wave!r} audit event {event_index} proposal_index",
            )
            if local_index in outcomes:
                raise OfflineRouteExecutionPhenotypeV1Error(
                    f"wave {wave!r} proposal {local_index} has multiple outcomes"
                )
            child_decision = raw.get("execution_decision_index")
            if child_decision is not None and child_decision != local_index:
                raise OfflineRouteExecutionPhenotypeV1Error(
                    f"wave {wave!r} proposal ordinal differs from child execution"
                )
            outcomes[local_index] = raw
        child_outcomes[wave] = outcomes

    result: dict[
        int,
        tuple[
            str,
            tuple[tuple[str, tuple[int, int, int, int]], ...] | None,
            tuple[str, ...] | None,
        ],
    ] = {}
    for decision_index, (owner, wave, local_index) in selected.items():
        execution = recorded.get(decision_index)
        if execution is None:
            continue
        if execution.get("bridge_decision_index") != decision_index:
            continue
        if execution.get("owner_kind") != owner or execution.get("wave_id") != wave:
            raise OfflineRouteExecutionPhenotypeV1Error(
                f"route decision {decision_index} owner differs across audit events"
            )
        receipt_kinds = execution.get("receipt_kinds")
        if not isinstance(receipt_kinds, list) or any(
            not isinstance(kind, str) for kind in receipt_kinds
        ):
            raise OfflineRouteExecutionPhenotypeV1Error(
                f"route decision {decision_index} lacks receipt kinds"
            )
        action_kinds = tuple(
            kind for kind in receipt_kinds
            if kind in {"OPTIONAL_OFF_GCD_EXECUTED", "QUEUE_SET", "TERMINAL_GCD"}
        )
        source = OTHER
        signatures = None
        if owner == "WAVE_PROGRAM":
            child = child_outcomes.get(wave, {}).get(local_index)
            if child is None:
                continue
            if execution.get("proposed_decision_executed") is False:
                if child.get("kind") != "SEARCHED_PROPOSAL_REPLACED_BEFORE_EXECUTION":
                    raise OfflineRouteExecutionPhenotypeV1Error(
                        f"route decision {decision_index} replacement differs from child"
                    )
            elif child.get("kind") == "SEARCHED_PROPOSAL_EXECUTION_CONFIRMED":
                source = _SOURCE_BY_PROPOSAL_KIND.get(
                    str(child.get("proposal_kind")), OTHER
                )
            elif child.get("kind") == "SEARCHED_PROPOSAL_REPLACED_BEFORE_EXECUTION":
                raise OfflineRouteExecutionPhenotypeV1Error(
                    f"route decision {decision_index} replacement differs from child"
                )
            if child.get("kind") != "SEARCHED_PROPOSAL_REPLACED_BEFORE_EXECUTION":
                accepted = child.get("accepted_actions")
                if not isinstance(accepted, list):
                    raise OfflineRouteExecutionPhenotypeV1Error(
                        f"route decision {decision_index} child actions are malformed"
                    )
                signatures = tuple(
                    (
                        str(action.get("kind")),
                        _canonical_action_v1(
                            action.get("action"),
                            f"route decision {decision_index} child action {index}",
                        ),
                    )
                    for index, action in enumerate(accepted)
                    if isinstance(action, Mapping)
                )
                if len(signatures) != len(accepted):
                    raise OfflineRouteExecutionPhenotypeV1Error(
                        f"route decision {decision_index} child actions are malformed"
                    )
        result[decision_index] = (source, signatures, action_kinds)
    return result


def _canonical_action_v1(value: object, label: str) -> tuple[int, int, int, int]:
    if not isinstance(value, Mapping) or not value:
        raise OfflineRouteExecutionPhenotypeV1Error(
            f"{label} must be a nonempty action identity"
        )
    try:
        action = ActionRef.from_wire(value)
    except SimBridgeProtocolError as error:
        raise OfflineRouteExecutionPhenotypeV1Error(
            f"{label} is not an exact action identity"
        ) from error
    identity = (action.spell_id, action.item_id, action.other_id, action.tag)
    if not any(identity):
        raise OfflineRouteExecutionPhenotypeV1Error(
            f"{label} must identify one action"
        )
    return identity


def build_successor_execution_phenotype_v1(
    outcome: ScheduleReplayOutcomeV1,
    runtime_audit_events: Sequence[Mapping[str, Any]],
    *,
    successor_unlock_ms: int,
    wave_runtime_audits: Mapping[str, Sequence[Mapping[str, Any]]] | None = None,
) -> JSONMap:
    """Reduce accepted post-unlock actions without retaining the trace.

    Canonical action rows contain, in order: milliseconds relative to the
    actual unlock, lane, exact ``ActionRef`` tuple, and simulator target index.
    Receipt indexes, decision ordinals, and controller source are intentionally
    excluded from the key: explicit and tail proposals which execute the same
    operations are runtime-equivalent.  Source remains in the compact counts.
    """

    unlock = _nonnegative_int(successor_unlock_ms, "successor_unlock_ms")
    try:
        trace = project_offline_wave_execution_trace_v1(outcome)
    except OfflineWaveExecutionTraceV1Error as error:
        raise OfflineRouteExecutionPhenotypeV1Error(
            "accepted replay receipts cannot form an execution trace"
        ) from error
    source_by_decision = (
        _route_runtime_source_by_decision_v1(runtime_audit_events, wave_runtime_audits)
        if wave_runtime_audits is not None
        else _runtime_source_by_decision_v1(runtime_audit_events)
    )
    canonical: list[list[Any]] = []
    counts = {source: 0 for source in _SOURCES}

    for block_index, raw in enumerate(trace["blocks"]):
        if not isinstance(raw, Mapping):
            raise OfflineRouteExecutionPhenotypeV1Error(
                f"trace block {block_index} must be an object"
            )
        decision_index = _nonnegative_int(
            raw.get("decision_index"), f"trace block {block_index} decision_index"
        )
        actions = raw.get("guide_actions")
        if not isinstance(actions, list):
            raise OfflineRouteExecutionPhenotypeV1Error(
                f"trace block {block_index} lacks accepted actions"
            )
        if not actions:
            continue
        post_unlock_actions: list[tuple[int, Mapping[str, Any], int]] = []
        for action_index, action_row in enumerate(actions):
            if not isinstance(action_row, Mapping):
                raise OfflineRouteExecutionPhenotypeV1Error(
                    f"decision {decision_index} action {action_index} is malformed"
                )
            absolute_ms = _nonnegative_int(
                action_row.get("state_time_ms"),
                f"decision {decision_index} action {action_index} state_time_ms",
            )
            if absolute_ms >= unlock:
                post_unlock_actions.append(
                    (action_index, action_row, absolute_ms)
                )
        # Predecessor execution is outside this phenotype.  In particular, a
        # predecessor decision may have no searched-successor runtime audit;
        # do not demand its target/source provenance merely to discard it.
        if not post_unlock_actions:
            continue
        target = raw.get("accepted_target")
        if not isinstance(target, Mapping):
            raise OfflineRouteExecutionPhenotypeV1Error(
                f"accepted action decision {decision_index} lacks its target receipt"
            )
        target_index = _nonnegative_int(
            target.get("simulator_target_index"),
            f"decision {decision_index} simulator_target_index",
        )
        runtime_evidence = source_by_decision.get(decision_index)
        if runtime_evidence is None:
            raise OfflineRouteExecutionPhenotypeV1Error(
                f"accepted decision {decision_index} lacks runtime source evidence"
            )
        source, runtime_actions, receipt_action_kinds = runtime_evidence
        trace_actions = tuple(
            (
                str(action_row.get("kind")),
                _canonical_action_v1(
                    action_row.get("action"),
                    f"decision {decision_index} trace action {action_index}",
                ),
            )
            for action_index, action_row in enumerate(actions)
            if isinstance(action_row, Mapping)
        )
        if len(trace_actions) != len(actions) or (
            runtime_actions is not None and trace_actions != runtime_actions
        ) or (
            receipt_action_kinds is not None
            and tuple(kind for kind, _ in trace_actions) != receipt_action_kinds
        ):
            raise OfflineRouteExecutionPhenotypeV1Error(
                f"decision {decision_index} accepted actions differ across evidence"
            )
        for action_index, action_row, absolute_ms in post_unlock_actions:
            lane = action_row.get("lane")
            if lane not in _LANES:
                raise OfflineRouteExecutionPhenotypeV1Error(
                    f"decision {decision_index} action {action_index} lane is invalid"
                )
            identity = _canonical_action_v1(
                action_row.get("action"),
                f"decision {decision_index} action {action_index}",
            )
            canonical.append(
                [absolute_ms - unlock, lane, list(identity), target_index]
            )
            counts[source] += 1

    payload = json.dumps(
        canonical,
        ensure_ascii=True,
        separators=(",", ":"),
    ).encode("ascii")
    key = hashlib.sha256(SCHEMA.encode("ascii") + b"\0" + payload).hexdigest()
    return {
        "schema": SCHEMA,
        "status": CAPTURED,
        "key": key,
        "accepted_action_count": len(canonical),
        "accepted_explicit_action_count": counts[EXPLICIT_ACTION],
        "accepted_tail_action_count": counts[TAIL_FILL],
        "accepted_other_action_count": counts[OTHER],
    }


def unavailable_successor_execution_phenotype_v1(reason: str) -> JSONMap:
    if not isinstance(reason, str) or not reason.strip():
        raise ValueError("reason must be nonempty text")
    return {
        "schema": SCHEMA,
        "status": NOT_CAPTURED,
        "key": None,
        "accepted_action_count": 0,
        "accepted_explicit_action_count": 0,
        "accepted_tail_action_count": 0,
        "accepted_other_action_count": 0,
        "reason": reason.strip(),
    }


def validate_successor_execution_phenotype_v1(
    value: Mapping[str, Any], *, require_captured: bool = False
) -> JSONMap:
    if not isinstance(value, Mapping) or value.get("schema") != SCHEMA:
        raise OfflineRouteExecutionPhenotypeV1Error(
            "successor execution phenotype has the wrong schema"
        )
    status = value.get("status")
    if status not in {CAPTURED, NOT_CAPTURED}:
        raise OfflineRouteExecutionPhenotypeV1Error(
            "successor execution phenotype has an invalid status"
        )
    if require_captured and status != CAPTURED:
        raise OfflineRouteExecutionPhenotypeV1Error(
            "a captured successor execution phenotype is required"
        )
    total = _nonnegative_int(value.get("accepted_action_count"), "accepted_action_count")
    parts = [
        _nonnegative_int(value.get(field), field)
        for field in (
            "accepted_explicit_action_count",
            "accepted_tail_action_count",
            "accepted_other_action_count",
        )
    ]
    if total != sum(parts):
        raise OfflineRouteExecutionPhenotypeV1Error(
            "successor execution phenotype action counts do not sum"
        )
    key = value.get("key")
    if status == CAPTURED:
        if (
            not isinstance(key, str)
            or len(key) != 64
            or any(character not in _SHA256_CHARS for character in key)
            or "reason" in value
        ):
            raise OfflineRouteExecutionPhenotypeV1Error(
                "captured successor execution phenotype has an invalid key"
            )
    else:
        if key is not None or total != 0:
            raise OfflineRouteExecutionPhenotypeV1Error(
                "uncaptured successor execution phenotype cannot report actions"
            )
        reason = value.get("reason")
        if not isinstance(reason, str) or not reason.strip():
            raise OfflineRouteExecutionPhenotypeV1Error(
                "uncaptured successor execution phenotype needs a reason"
            )
    return dict(value)


def group_runtime_equivalent_candidates_v1(
    endpoint_rows: Sequence[Mapping[str, Any]],
) -> JSONMap:
    """Group candidates with the same phenotype key on every paired seed."""

    if not isinstance(endpoint_rows, Sequence) or isinstance(
        endpoint_rows, (str, bytes, bytearray)
    ):
        raise TypeError("endpoint_rows must be a sequence")
    by_candidate: dict[str, dict[tuple[int, int], str]] = defaultdict(dict)
    all_pairs: set[tuple[int, int]] = set()
    for row_index, raw in enumerate(endpoint_rows):
        if not isinstance(raw, Mapping):
            raise OfflineRouteExecutionPhenotypeV1Error(
                f"endpoint_rows[{row_index}] must be an object"
            )
        candidate_id = raw.get("candidate_id")
        if not isinstance(candidate_id, str) or not candidate_id:
            raise OfflineRouteExecutionPhenotypeV1Error(
                f"endpoint_rows[{row_index}] lacks candidate_id"
            )
        pair = (
            _nonnegative_int(raw.get("simulator_seed"), "simulator_seed"),
            _nonnegative_int(raw.get("teammate_seed"), "teammate_seed"),
        )
        raw_phenotype = raw.get("successor_execution_phenotype")
        if not isinstance(raw_phenotype, Mapping):
            raise OfflineRouteExecutionPhenotypeV1Error(
                f"endpoint_rows[{row_index}] lacks a captured phenotype"
            )
        phenotype = validate_successor_execution_phenotype_v1(
            raw_phenotype, require_captured=True
        )
        if pair in by_candidate[candidate_id]:
            raise OfflineRouteExecutionPhenotypeV1Error(
                f"candidate {candidate_id!r} repeats paired seed {pair}"
            )
        by_candidate[candidate_id][pair] = str(phenotype["key"])
        all_pairs.add(pair)
    if not by_candidate:
        raise OfflineRouteExecutionPhenotypeV1Error(
            "at least one endpoint row is required"
        )
    if any(set(rows) != all_pairs for rows in by_candidate.values()):
        raise OfflineRouteExecutionPhenotypeV1Error(
            "runtime-equivalence grouping requires identical paired-seed coverage"
        )

    pairs = tuple(sorted(all_pairs))
    grouped: dict[tuple[str, ...], list[str]] = defaultdict(list)
    for candidate_id, rows in by_candidate.items():
        grouped[tuple(rows[pair] for pair in pairs)].append(candidate_id)
    ordered = sorted(
        grouped.items(), key=lambda item: tuple(sorted(item[1]))
    )
    groups = [
        {
            "group_id": f"runtime-equivalence-{index:04d}",
            "representative_candidate_id": sorted(candidate_ids)[0],
            "member_candidate_ids": sorted(candidate_ids),
            "member_count": len(candidate_ids),
            "paired_seed_phenotype_keys": list(signature),
        }
        for index, (signature, candidate_ids) in enumerate(ordered, start=1)
    ]
    return {
        "schema": GROUP_SCHEMA,
        "candidate_count": len(by_candidate),
        "paired_seed_count": len(pairs),
        "runtime_equivalence_group_count": len(groups),
        "collapsed_candidate_count": len(by_candidate) - len(groups),
        "nontrivial_group_count": sum(
            len(candidate_ids) > 1 for _, candidate_ids in ordered
        ),
        "paired_seeds": [
            {"simulator_seed": simulator, "teammate_seed": teammate}
            for simulator, teammate in pairs
        ],
        "groups": groups,
    }


__all__ = (
    "CAPTURED",
    "GROUP_SCHEMA",
    "NOT_CAPTURED",
    "OfflineRouteExecutionPhenotypeV1Error",
    "SCHEMA",
    "build_successor_execution_phenotype_v1",
    "group_runtime_equivalent_candidates_v1",
    "unavailable_successor_execution_phenotype_v1",
    "validate_successor_execution_phenotype_v1",
)
