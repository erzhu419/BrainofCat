from __future__ import annotations

from copy import deepcopy

import pytest

from o2o_dps.offline_route_execution_phenotype_v1 import (
    CAPTURED,
    NOT_CAPTURED,
    OfflineRouteExecutionPhenotypeV1Error,
    build_successor_execution_phenotype_v1,
    group_runtime_equivalent_candidates_v1,
    unavailable_successor_execution_phenotype_v1,
    validate_successor_execution_phenotype_v1,
)
from o2o_dps.sim_bridge import ActionRef
from o2o_dps.wave_action_sequence_search_v1 import (
    ReplayStatusV1,
    ScheduleReplayOutcomeV1,
)


BT = ActionRef(spell_id=23894).to_wire()
WW = ActionRef(spell_id=1680).to_wire()
BLOODRAGE = ActionRef(spell_id=2687).to_wire()


def _proposal(decision: int, at_ms: int) -> dict[str, object]:
    return {
        "decision_index": decision,
        "kind": "IMPORTED_REACTIVE_INCUMBENT_SELECTED",
        "binding_id": "searched-binding",
        "source_policy_id": "searched-policy",
        "state_time_ms": at_ms,
    }


def _target(decision: int, at_ms: int, target: int) -> dict[str, object]:
    return {
        "decision_index": decision,
        "operation_index": 0,
        "kind": "SET_TARGET",
        "policy_target_index": target,
        "simulator_target_index": target,
        "changed": True,
        "state_time_ms": at_ms,
    }


def _action(
    decision: int,
    at_ms: int,
    action: dict[str, int],
    kind: str = "TERMINAL_GCD",
) -> dict[str, object]:
    return {
        "decision_index": decision,
        "kind": kind,
        "action": action,
        "state_time_ms": at_ms,
    }


def _audit(
    decision: int,
    proposal_kind: str,
    action: dict[str, int],
    kind: str = "TERMINAL_GCD",
) -> dict[str, object]:
    return {
        "kind": "SEARCHED_PROPOSAL_EXECUTION_CONFIRMED",
        "proposal_index": decision,
        "execution_decision_index": decision,
        "proposal_kind": proposal_kind,
        "step_id": "explicit-step" if proposal_kind == "SEARCHED_PROGRAM_STEP" else None,
        "accepted_actions": [{"kind": kind, "action": action}],
    }


def _outcome(receipts) -> ScheduleReplayOutcomeV1:
    return ScheduleReplayOutcomeV1(
        seed=11,
        status=ReplayStatusV1.COMPLETE,
        state={"time_ms": 200, "finished": True},
        receipts=tuple(receipts),
    )


def _captured(
    *,
    decision_offset: int = 0,
    second_time: int = 160,
    first_post_unlock_source: str = "SEARCHED_PROGRAM_STEP",
):
    receipts = [
        _proposal(decision_offset, 90),
        _target(decision_offset, 90, 0),
        _action(decision_offset, 90, BT),
        _proposal(decision_offset + 1, 135),
        _target(decision_offset + 1, 135, 3),
        _action(
            decision_offset + 1,
            135,
            BLOODRAGE,
            "OPTIONAL_OFF_GCD_EXECUTED",
        ),
        _proposal(decision_offset + 2, second_time),
        _target(decision_offset + 2, second_time, 3),
        _action(decision_offset + 2, second_time, WW),
    ]
    audit = [
        _audit(decision_offset, "SEARCHED_TAIL_FILL", BT),
        _audit(
            decision_offset + 1,
            first_post_unlock_source,
            BLOODRAGE,
            "OPTIONAL_OFF_GCD_EXECUTED",
        ),
        _audit(decision_offset + 2, "SEARCHED_TAIL_FILL", WW),
    ]
    return build_successor_execution_phenotype_v1(
        _outcome(receipts), audit, successor_unlock_ms=125
    )


def test_captures_only_post_unlock_actions_and_runtime_source_counts() -> None:
    phenotype = _captured()

    assert phenotype["status"] == CAPTURED
    assert len(phenotype["key"]) == 64
    assert phenotype["accepted_action_count"] == 2
    assert phenotype["accepted_explicit_action_count"] == 1
    assert phenotype["accepted_tail_action_count"] == 1
    assert phenotype["accepted_other_action_count"] == 0
    assert validate_successor_execution_phenotype_v1(
        phenotype, require_captured=True
    ) == phenotype


def test_pre_unlock_accepted_decision_needs_no_successor_runtime_audit() -> None:
    receipts = [_proposal(0, 90), _target(0, 90, 0), _action(0, 90, BT)]

    phenotype = build_successor_execution_phenotype_v1(
        _outcome(receipts), (), successor_unlock_ms=125
    )

    assert phenotype["status"] == CAPTURED
    assert phenotype["accepted_action_count"] == 0
    assert phenotype["accepted_explicit_action_count"] == 0
    assert phenotype["accepted_tail_action_count"] == 0


def test_mixed_boundary_decision_keeps_post_unlock_action_and_strict_join() -> None:
    receipts = [
        _proposal(0, 120),
        _target(0, 120, 3),
        _action(0, 124, BLOODRAGE, "OPTIONAL_OFF_GCD_EXECUTED"),
        _action(0, 126, BT),
    ]
    audit = [
        {
            "kind": "SEARCHED_PROPOSAL_EXECUTION_CONFIRMED",
            "proposal_index": 0,
            "execution_decision_index": 0,
            "proposal_kind": "SEARCHED_PROGRAM_STEP",
            "step_id": "boundary-step",
            "accepted_actions": [
                {
                    "kind": "OPTIONAL_OFF_GCD_EXECUTED",
                    "action": BLOODRAGE,
                },
                {"kind": "TERMINAL_GCD", "action": BT},
            ],
        }
    ]

    phenotype = build_successor_execution_phenotype_v1(
        _outcome(receipts), audit, successor_unlock_ms=125
    )

    assert phenotype["accepted_action_count"] == 1
    assert phenotype["accepted_explicit_action_count"] == 1

    with pytest.raises(
        OfflineRouteExecutionPhenotypeV1Error,
        match="lacks runtime source evidence",
    ):
        build_successor_execution_phenotype_v1(
            _outcome(receipts), (), successor_unlock_ms=125
        )


def test_route_global_decision_joins_wave_local_audit_after_gap() -> None:
    receipts = [
        _proposal(0, 90), _target(0, 90, 0), _action(0, 90, BT),
        _proposal(27, 135), _target(27, 135, 3), _action(27, 135, WW),
    ]
    route_audit = [
        {"kind": "ROUTE_DECISION_SELECTED", "proposal_index": 0,
         "wave_id": "predecessor", "owner_kind": "WAVE_PROGRAM"},
        {"kind": "ROUTE_DECISION_SELECTED", "proposal_index": 27,
         "wave_id": "successor", "owner_kind": "WAVE_PROGRAM"},
        {"kind": "ROUTE_DECISION_EXECUTION_RECORDED", "proposal_index": 27,
         "bridge_decision_index": 27, "wave_id": "successor",
         "owner_kind": "WAVE_PROGRAM", "proposed_decision_executed": True,
         "receipt_kinds": ["SET_TARGET", "TERMINAL_GCD"]},
    ]
    successor_audit = [_audit(0, "SEARCHED_PROGRAM_STEP", WW)]
    successor_audit[0]["execution_decision_index"] = None

    phenotype = build_successor_execution_phenotype_v1(
        _outcome(receipts), route_audit, successor_unlock_ms=125,
        wave_runtime_audits={"predecessor": (), "successor": successor_audit},
    )

    assert phenotype["accepted_action_count"] == 1
    assert phenotype["accepted_explicit_action_count"] == 1

    with pytest.raises(
        OfflineRouteExecutionPhenotypeV1Error,
        match="lacks runtime source evidence",
    ):
        build_successor_execution_phenotype_v1(
            _outcome(receipts), route_audit, successor_unlock_ms=125,
            wave_runtime_audits={"predecessor": (), "successor": ()},
        )

    successor_audit[0]["accepted_actions"][0]["action"] = BT
    with pytest.raises(
        OfflineRouteExecutionPhenotypeV1Error,
        match="differ across evidence",
    ):
        build_successor_execution_phenotype_v1(
            _outcome(receipts), route_audit, successor_unlock_ms=125,
            wave_runtime_audits={"predecessor": (), "successor": successor_audit},
        )


def test_route_cooldown_action_uses_global_receipt_and_other_source() -> None:
    receipts = [_proposal(27, 135), _target(27, 135, 3), _action(27, 135, BT)]
    route_audit = [
        {"kind": "ROUTE_DECISION_SELECTED", "proposal_index": 27,
         "wave_id": "successor", "owner_kind": "ROUTE_COOLDOWN"},
        {"kind": "ROUTE_DECISION_EXECUTION_RECORDED", "proposal_index": 27,
         "bridge_decision_index": 27, "wave_id": "successor",
         "owner_kind": "ROUTE_COOLDOWN", "proposed_decision_executed": True,
         "receipt_kinds": ["SET_TARGET", "TERMINAL_GCD"]},
    ]

    phenotype = build_successor_execution_phenotype_v1(
        _outcome(receipts), route_audit, successor_unlock_ms=125,
        wave_runtime_audits={"successor": ()},
    )

    assert phenotype["accepted_action_count"] == 1
    assert phenotype["accepted_other_action_count"] == 1


def test_post_unlock_action_still_requires_target_provenance() -> None:
    receipts = [_proposal(0, 135), _action(0, 135, BT)]
    audit = [_audit(0, "SEARCHED_PROGRAM_STEP", BT)]

    with pytest.raises(
        OfflineRouteExecutionPhenotypeV1Error, match="lacks its target receipt"
    ):
        build_successor_execution_phenotype_v1(
            _outcome(receipts), audit, successor_unlock_ms=125
        )


def test_internal_decision_ordinals_do_not_change_execution_key() -> None:
    assert _captured(decision_offset=0)["key"] == _captured(decision_offset=10)[
        "key"
    ]
    assert _captured(second_time=161)["key"] != _captured(second_time=160)["key"]


def test_explicit_vs_tail_is_counted_but_does_not_split_runtime_equivalence() -> None:
    explicit = _captured(first_post_unlock_source="SEARCHED_PROGRAM_STEP")
    tail = _captured(first_post_unlock_source="SEARCHED_TAIL_FILL")

    assert explicit["key"] == tail["key"]
    assert explicit["accepted_explicit_action_count"] == 1
    assert tail["accepted_explicit_action_count"] == 0
    assert explicit["accepted_tail_action_count"] == 1
    assert tail["accepted_tail_action_count"] == 2


def test_rejects_action_disagreement_between_bridge_and_runtime_audit() -> None:
    receipts = [_proposal(0, 135), _target(0, 135, 3), _action(0, 135, BT)]
    audit = [_audit(0, "SEARCHED_PROGRAM_STEP", WW)]

    with pytest.raises(
        OfflineRouteExecutionPhenotypeV1Error, match="differ across evidence"
    ):
        build_successor_execution_phenotype_v1(
            _outcome(receipts), audit, successor_unlock_ms=125
        )


def _endpoint(candidate: str, simulator: int, teammate: int, phenotype):
    return {
        "candidate_id": candidate,
        "simulator_seed": simulator,
        "teammate_seed": teammate,
        "successor_execution_phenotype": deepcopy(phenotype),
    }


def test_groups_candidates_only_when_all_discovery_seed_keys_match() -> None:
    seed_a = _captured()
    seed_b = _captured(second_time=170)
    seed_b_different = _captured(second_time=171)
    rows = [
        _endpoint("candidate-a", 11, 1011, seed_a),
        _endpoint("candidate-a", 12, 1012, seed_b),
        _endpoint("candidate-b", 11, 1011, seed_a),
        _endpoint("candidate-b", 12, 1012, seed_b),
        _endpoint("candidate-c", 11, 1011, seed_a),
        _endpoint("candidate-c", 12, 1012, seed_b_different),
    ]

    grouped = group_runtime_equivalent_candidates_v1(rows)

    assert grouped["candidate_count"] == 3
    assert grouped["paired_seed_count"] == 2
    assert grouped["runtime_equivalence_group_count"] == 2
    assert grouped["collapsed_candidate_count"] == 1
    assert grouped["nontrivial_group_count"] == 1
    assert [row["representative_candidate_id"] for row in grouped["groups"]] == [
        "candidate-a",
        "candidate-c",
    ]
    assert [row["member_candidate_ids"] for row in grouped["groups"]] == [
        ["candidate-a", "candidate-b"],
        ["candidate-c"],
    ]


def test_grouping_rejects_missing_or_repeated_seed_coverage() -> None:
    phenotype = _captured()
    missing = [
        _endpoint("candidate-a", 11, 1011, phenotype),
        _endpoint("candidate-a", 12, 1012, phenotype),
        _endpoint("candidate-b", 11, 1011, phenotype),
    ]
    with pytest.raises(
        OfflineRouteExecutionPhenotypeV1Error,
        match="identical paired-seed coverage",
    ):
        group_runtime_equivalent_candidates_v1(missing)

    repeated = [
        _endpoint("candidate-a", 11, 1011, phenotype),
        _endpoint("candidate-a", 11, 1011, phenotype),
    ]
    with pytest.raises(
        OfflineRouteExecutionPhenotypeV1Error, match="repeats paired seed"
    ):
        group_runtime_equivalent_candidates_v1(repeated)


def test_uncaptured_receipt_is_valid_for_legacy_d6_but_not_d7_grouping() -> None:
    phenotype = unavailable_successor_execution_phenotype_v1(
        "SUCCESSOR_UNLOCK_NOT_OBSERVED"
    )
    assert phenotype["status"] == NOT_CAPTURED
    validate_successor_execution_phenotype_v1(phenotype)
    with pytest.raises(
        OfflineRouteExecutionPhenotypeV1Error, match="captured.*required"
    ):
        validate_successor_execution_phenotype_v1(
            phenotype, require_captured=True
        )


def test_validator_rejects_count_drift() -> None:
    phenotype = _captured()
    phenotype["accepted_tail_action_count"] += 1
    with pytest.raises(
        OfflineRouteExecutionPhenotypeV1Error, match="counts do not sum"
    ):
        validate_successor_execution_phenotype_v1(phenotype)
