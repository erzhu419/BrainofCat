from __future__ import annotations

from copy import deepcopy

import pytest

from o2o_dps.causal_guard_v1 import ObservableCausalGuardV1, SKIP_PLAN
from o2o_dps.offline_route_cooldown_opportunity_v1 import (
    NO_USE,
    OfflineRouteCooldownResourceV1,
    RouteCooldownOpportunityV1,
    offline_route_cooldown_resource_from_dict_v1,
)
from o2o_dps.policy_observation_causal_projection_v1 import (
    CausalLiveStateProjectionV1,
)
from o2o_dps.sim_bridge import ActionRef, AvailableAction


USE_A = ActionRef(item_id=22954)
USE_B = ActionRef(spell_id=12328)


def _guard(*, rage_gte: float = 0) -> ObservableCausalGuardV1:
    return ObservableCausalGuardV1(
        rage_gte=rage_gte,
        false_semantics=SKIP_PLAN,
    )


def _opportunity(
    opportunity_id: str,
    wave_id: str,
    action: ActionRef,
    *,
    guard: ObservableCausalGuardV1 | None = None,
    window_start_ms: int = 0,
    window_end_ms: int = 1_000,
) -> RouteCooldownOpportunityV1:
    return RouteCooldownOpportunityV1(
        opportunity_id=opportunity_id,
        wave_id=wave_id,
        action_ref=action,
        window_start_ms=window_start_ms,
        window_end_ms=window_end_ms,
        guard=guard or _guard(),
    )


def _resource(
    *opportunities: RouteCooldownOpportunityV1,
) -> OfflineRouteCooldownResourceV1:
    return OfflineRouteCooldownResourceV1(
        resource_id="resource.test",
        opportunities=opportunities,
    )


def _observation(rage: float = 100) -> CausalLiveStateProjectionV1:
    return CausalLiveStateProjectionV1(
        state={
            "time_ms": 100,
            "power": {"type": "rage", "current": rage, "maximum": 100},
        },
        policy_to_simulator_target_index=(),
        visibility_cutoff_ms=100,
    )


def _available(*actions: ActionRef) -> tuple[AvailableAction, ...]:
    return tuple(
        AvailableAction(
            index=index,
            action=action,
            label=str(action.to_wire()),
            legal=True,
            ready_in_ms=0,
            triggers_gcd=False,
        )
        for index, action in enumerate(actions)
    )


def _accepted(action: ActionRef) -> tuple[dict[str, object], ...]:
    return (
        {
            "kind": "OPTIONAL_OFF_GCD_EXECUTED",
            "action": action.to_wire(),
            "state_time_ms": 101,
        },
    )


def test_use_a_commits_only_after_matching_native_receipt() -> None:
    session = _resource(_opportunity("use-a", "wave-a", USE_A)).open_session()

    decision = session.propose(
        "wave-a", 100, _observation(), _available(USE_A)
    )

    assert decision is not None
    assert [row.action for row in decision.optional_off_gcd_prefixes] == [USE_A]
    assert session.resource_consumed is False

    session.record_last_execution_receipt_v1(decision, _accepted(USE_A))

    assert session.resource_consumed is True
    assert session.committed_opportunity_id == "use-a"
    assert session.to_dict()["exhausted"] is True
    assert session.audit_events[-1]["kind"] == "RESOURCE_USE_COMMITTED"


def test_a_guard_false_advances_to_b_without_consuming_resource() -> None:
    session = _resource(
        _opportunity("use-a", "wave-a", USE_A, guard=_guard(rage_gte=50)),
        _opportunity("use-b", "wave-b", USE_B),
    ).open_session()

    assert (
        session.propose("wave-a", 100, _observation(10), _available(USE_A))
        is None
    )
    decision = session.propose(
        "wave-b", 100, _observation(10), _available(USE_B)
    )

    assert decision is not None
    assert [row.action for row in decision.optional_off_gcd_prefixes] == [USE_B]
    assert session.resource_consumed is False
    assert session.audit_events[0]["kind"] == "OPPORTUNITY_GUARD_FALSE"


def test_a_proposal_not_accepted_advances_to_b() -> None:
    session = _resource(
        _opportunity("use-a", "wave-a", USE_A),
        _opportunity("use-b", "wave-b", USE_B),
    ).open_session()
    decision_a = session.propose(
        "wave-a", 100, _observation(), _available(USE_A)
    )
    assert decision_a is not None

    session.record_last_execution_receipt_v1(
        decision_a,
        ({"kind": "TERMINAL_WAIT", "state_time_ms": 101},),
    )
    decision_b = session.propose(
        "wave-b", 100, _observation(), _available(USE_B)
    )

    assert decision_b is not None
    assert [row.action for row in decision_b.optional_off_gcd_prefixes] == [USE_B]
    assert session.resource_consumed is False
    assert any(
        row["kind"] == "OPPORTUNITY_PROPOSAL_NOT_ACCEPTED"
        for row in session.audit_events
    )


def test_accepted_a_prevents_any_b_proposal() -> None:
    session = _resource(
        _opportunity("use-a", "wave-a", USE_A),
        _opportunity("use-b", "wave-b", USE_B),
    ).open_session()
    decision_a = session.propose(
        "wave-a", 100, _observation(), _available(USE_A)
    )
    assert decision_a is not None
    session.record_last_execution_receipt_v1(decision_a, _accepted(USE_A))

    assert (
        session.propose("wave-b", 100, _observation(), _available(USE_B))
        is None
    )
    assert session.committed_opportunity_id == "use-a"


def test_future_field_guard_is_rejected_by_closed_observation_contract() -> None:
    resource = _resource(_opportunity("use-a", "wave-a", USE_A))
    wire = deepcopy(resource.to_dict())
    wire["opportunities"][0]["guard"]["all_of"][
        "future_target_death_ms"
    ] = 500

    with pytest.raises(ValueError, match="unsupported predicates"):
        offline_route_cooldown_resource_from_dict_v1(wire)


def test_missed_window_and_unavailable_action_advance_without_consumption() -> None:
    session = _resource(
        _opportunity("use-a", "wave-a", USE_A),
        _opportunity("use-b", "wave-b", USE_B),
        _opportunity("use-c", "wave-c", USE_A),
    ).open_session()

    assert (
        session.propose("wave-a", 1_001, _observation(), _available(USE_A))
        is None
    )
    assert session.propose("wave-b", 100, _observation(), ()) is None
    decision = session.propose(
        "wave-c", 100, _observation(), _available(USE_A)
    )

    assert decision is not None
    assert session.resource_consumed is False
    assert [row["kind"] for row in session.audit_events[:2]] == [
        "OPPORTUNITY_WINDOW_MISSED",
        "OPPORTUNITY_ACTION_UNAVAILABLE",
    ]


def test_resource_freezes_unique_ids_and_nondecreasing_same_wave_windows() -> None:
    with pytest.raises(ValueError, match="opportunity_id values must be unique"):
        _resource(
            _opportunity("duplicate", "wave-a", USE_A),
            _opportunity("duplicate", "wave-b", USE_B),
        )

    with pytest.raises(ValueError, match="nondecreasing window_start_ms"):
        _resource(
            _opportunity(
                "later-window",
                "wave-a",
                USE_A,
                window_start_ms=500,
                window_end_ms=900,
            ),
            _opportunity(
                "earlier-window",
                "wave-a",
                USE_B,
                window_start_ms=100,
                window_end_ms=200,
            ),
        )


def test_no_use_never_proposes_or_consumes() -> None:
    resource = OfflineRouteCooldownResourceV1.no_use("resource.test")
    session = resource.open_session()

    assert resource.selection == NO_USE
    assert session.propose("wave-a", 100, _observation(), _available(USE_A)) is None
    assert session.resource_consumed is False
    assert session.to_dict()["exhausted"] is True
