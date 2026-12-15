from __future__ import annotations

from copy import deepcopy
from pathlib import Path

import pytest

from o2o_dps.chronicle_external_teammate_response_model_v1 import (
    DynamicTeamRuntimeV1,
)
from o2o_dps import sim_bridge_dynamic_v6 as dynamic_v6
from o2o_dps.sim_bridge import BackgroundDamageEventV1
from o2o_dps.sim_bridge_dynamic_v2 import (
    DynamicAttackabilityEventV2,
    DynamicEffectiveArmorEventV2,
)
from o2o_dps.sim_bridge_dynamic_v3 import (
    DYNAMIC_IDLE_ADVANCE_RECEIPT_SCHEMA_V3,
)
from o2o_dps.sim_bridge_dynamic_v4 import (
    DYNAMIC_TARGET_SEMANTICS_SCHEMA_V4,
    DynamicTargetHealthV4,
    DynamicTargetSemanticsConfigV4,
)
from o2o_dps.sim_bridge_dynamic_v6 import (
    DynamicV6RouteConfigError,
    ROUTE_DEATH_GATE_RECEIPT_SCHEMA_V1,
    ROUTE_DEATH_GATE_SCHEMA_V1,
    ROUTE_GATE_APPLIED,
    ROUTE_GATE_WAITING,
    ROUTE_TARGET_LOCAL_TIMING_V1,
    RouteDeathGateConfigV1,
    RouteDeathGateV1,
    SimulatorBridgeDynamicV6,
)
from o2o_dps.upper_kara_incantagos_v4_cat_binding_v1 import (
    build_incantagos_v4_prefix_projector_v1,
)
from tests.test_policy_observation_causal_projection_v1 import _state
from tests.test_sim_bridge_dynamic_v3 import external_request_v3
from tests.test_upper_kara_incantagos_v4_cat_binding_v1 import _cases


TARGET_A = "Creature-0-0-0-0-1-0000000001"
TARGET_B = "Creature-0-0-0-0-2-0000000002"
ACTOR = "Player-0-0-0-0-1-0000000001"
PROJECT_ROOT = Path(__file__).resolve().parents[1]
SIM_ROOT = PROJECT_ROOT.parent / "wowsims-turtle"
BRIDGE = (
    PROJECT_ROOT
    / "bin"
    / "o2obridge.seedfix-v29.route-fresh-pull.withdb.goamd64v1.windows-amd64.exe"
)


def _dynamic(
    *,
    attackability_events=None,
    effective_armor_events=None,
    background_damage_events=None,
) -> DynamicTargetSemanticsConfigV4:
    return DynamicTargetSemanticsConfigV4(
        target_health=(
            DynamicTargetHealthV4(0, 100.0, 100.0),
            DynamicTargetHealthV4(1, 200.0, 200.0),
        ),
        idle_advance_horizon_ms=10_000,
        attackability_events=(
            (
                DynamicAttackabilityEventV2(0, 0, 1, False),
            )
            if attackability_events is None
            else attackability_events
        ),
        effective_armor_events=(
            (
                DynamicEffectiveArmorEventV2(0, 0, 1, 1721.0),
            )
            if effective_armor_events is None
            else effective_armor_events
        ),
        background_damage_events=(
            ()
            if background_damage_events is None
            else background_damage_events
        ),
    )


def _route() -> RouteDeathGateConfigV1:
    return RouteDeathGateConfigV1(
        gates=(
            RouteDeathGateV1(
                gate_index=0,
                predecessor_target_indexes=(0,),
                unlock_target_indexes=(1,),
                gap_ms=25,
            ),
        )
    )


def _request() -> dict:
    request = external_request_v3()
    request["encounter"]["duration"] = 10.0
    first = request["encounter"]["targets"][0]
    first["stats"][34] = 100.0
    second = deepcopy(first)
    second["name"] = "successor"
    second["stats"][34] = 200.0
    request["encounter"]["targets"].append(second)
    return request


def _dynamic_receipt(config: DynamicTargetSemanticsConfigV4) -> dict:
    return {
        "schema": DYNAMIC_TARGET_SEMANTICS_SCHEMA_V4,
        "config_digest": config.content_sha256,
        "environment_generation": 7,
        "target_count": 2,
        "background_event_count": len(config.background_damage_events),
        "attackability_event_count": len(config.attackability_events),
        "effective_armor_event_count": len(config.effective_armor_events),
        "same_timestamp_order": config.same_timestamp_order,
        "retarget_mode": config.retarget_mode,
        "idle_advance_mode": config.idle_advance_mode,
        "idle_advance_horizon_ms": config.idle_advance_horizon_ms,
        "idle_advance_receipt_schema": DYNAMIC_IDLE_ADVANCE_RECEIPT_SCHEMA_V3,
    }


def _route_state(*, applied: bool = False) -> dict:
    row = {
        "gate_index": 0,
        "predecessor_target_indexes": [0],
        "unlock_target_indexes": [1],
        "gap_ms": 25,
        "status": ROUTE_GATE_APPLIED if applied else ROUTE_GATE_WAITING,
        "successor_fresh_pull": False,
    }
    if applied:
        row |= {"triggered_at_ms": 100, "unlock_at_ms": 125}
    return {
        "schema": ROUTE_DEATH_GATE_SCHEMA_V1,
        "environment_generation": 7,
        "next_gate_index": 1 if applied else 0,
        "receipts_processed": 1 if applied else 0,
        "gates": [row],
    }


def _fresh_pull_state() -> dict:
    return {
        "schema": dynamic_v6.ROUTE_FRESH_PULL_CHARGE_SCHEMA_V1,
        "available": False,
    }


class _FakeBridge(SimulatorBridgeDynamicV6):
    def __init__(self, responses: dict[str, dict]) -> None:
        self._dynamic_binding = None
        self._route_binding = None
        self.responses = responses
        self.calls: list[tuple[str, dict]] = []

    def _request(self, command: str, **payload):
        self.calls.append((command, payload))
        return deepcopy(self.responses[command])


def test_route_config_rejects_every_fixed_successor_timing_leak() -> None:
    route = _route()
    route.validate_against(_dynamic())
    assert route.to_wire() == {
        "schema": ROUTE_DEATH_GATE_SCHEMA_V1,
        "gates": [
            {
                "gate_index": 0,
                "predecessor_target_indexes": [0],
                "unlock_target_indexes": [1],
                "gap_ms": 25,
            }
        ],
    }

    with pytest.raises(DynamicV6RouteConfigError, match="time-zero"):
        route.validate_against(
            _dynamic(
                attackability_events=(
                    DynamicAttackabilityEventV2(0, 0, 1, False),
                    DynamicAttackabilityEventV2(1, 100, 1, True),
                )
            )
        )
    with pytest.raises(DynamicV6RouteConfigError, match="armor"):
        route.validate_against(
            _dynamic(
                effective_armor_events=(
                    DynamicEffectiveArmorEventV2(0, 100, 1, 1721.0),
                )
            )
        )
    with pytest.raises(DynamicV6RouteConfigError, match="background"):
        route.validate_against(
            _dynamic(
                background_damage_events=(
                    BackgroundDamageEventV1(0, 100, 1, "leak", 1.0),
                )
            )
        )


def test_explicit_fresh_pull_wire_and_typed_state_are_source_bound() -> None:
    route = RouteDeathGateConfigV1(
        gates=(
            RouteDeathGateV1(
                gate_index=0,
                predecessor_target_indexes=(0,),
                unlock_target_indexes=(1,),
                gap_ms=25,
                successor_fresh_pull=True,
            ),
        ),
        initial_fresh_pull=True,
    )
    assert route.to_wire() == {
        "schema": ROUTE_DEATH_GATE_SCHEMA_V1,
        "initial_fresh_pull": True,
        "gates": [
            {
                "gate_index": 0,
                "predecessor_target_indexes": [0],
                "unlock_target_indexes": [1],
                "gap_ms": 25,
                "successor_fresh_pull": True,
            }
        ],
    }
    assert route.fresh_pull_gate_count == 1

    waiting_raw = _route_state()
    waiting_raw["gates"][0]["successor_fresh_pull"] = True
    waiting = dynamic_v6._route_state(
        waiting_raw, generation=7, config=route
    )
    initial = dynamic_v6._fresh_pull_charge_state(
        {
            "schema": dynamic_v6.ROUTE_FRESH_PULL_CHARGE_SCHEMA_V1,
            "available": True,
            "armed_at_ms": 0,
            "source": dynamic_v6.FRESH_PULL_SOURCE_INITIAL,
        },
        config=route,
        route_state=waiting,
    )
    assert initial.available is True
    assert initial.gate_index is None

    applied_raw = _route_state(applied=True)
    applied_raw["gates"][0]["successor_fresh_pull"] = True
    applied = dynamic_v6._route_state(
        applied_raw, generation=7, config=route
    )
    successor = dynamic_v6._fresh_pull_charge_state(
        {
            "schema": dynamic_v6.ROUTE_FRESH_PULL_CHARGE_SCHEMA_V1,
            "available": False,
            "armed_at_ms": 125,
            "source": dynamic_v6.FRESH_PULL_SOURCE_SUCCESSOR,
            "gate_index": 0,
            "consumed_at_ms": 359,
            "consumption_cause": dynamic_v6.FRESH_PULL_CONSUMED_BY_CHARGE,
        },
        config=route,
        route_state=applied,
    )
    assert successor.consumed_at_ms == 359

    with pytest.raises(
        DynamicV6RouteConfigError, match="successor_fresh_pull"
    ):
        RouteDeathGateV1(0, (0,), (1,), 25, successor_fresh_pull=1)
    with pytest.raises(
        DynamicV6RouteConfigError, match="initial_fresh_pull"
    ):
        RouteDeathGateConfigV1((_route().gates[0],), initial_fresh_pull=1)
    with pytest.raises(
        dynamic_v6.SimBridgeProtocolError, match="actual unlock|route binding"
    ):
        dynamic_v6._fresh_pull_charge_state(
            {
                "schema": dynamic_v6.ROUTE_FRESH_PULL_CHARGE_SCHEMA_V1,
                "available": True,
                "armed_at_ms": 124,
                "source": dynamic_v6.FRESH_PULL_SOURCE_SUCCESSOR,
                "gate_index": 0,
            },
            config=route,
            route_state=applied,
        )


def test_typed_load_carries_route_gate_and_exposes_actual_unlock(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    config = _dynamic()
    route = _route()
    state = {
        "route_death_gates": _route_state(),
        "fresh_pull_charge": _fresh_pull_state(),
    }
    responses = {
        "load_dynamic_v6": {
            "ok": True,
            "command": "load_dynamic_v6",
            "environment_generation": 7,
            "dynamic_load": _dynamic_receipt(config),
            "route_death_gate_load": {
                "schema": ROUTE_DEATH_GATE_SCHEMA_V1,
                "environment_generation": 7,
                "gate_count": 1,
                "owned_unlock_target_count": 1,
                "target_local_timing_mode": ROUTE_TARGET_LOCAL_TIMING_V1,
                "initial_fresh_pull": False,
                "fresh_pull_gate_count": 0,
            },
            "state": state,
        },
        "route_death_gate_receipts": {
            "ok": True,
            "command": "route_death_gate_receipts",
            "environment_generation": 7,
            "route_death_gate_receipts": {
                "schema": ROUTE_DEATH_GATE_RECEIPT_SCHEMA_V1,
                "environment_generation": 7,
                "cursor": 0,
                "next_cursor": 1,
                "schedule_complete": True,
                "receipts": [
                    {
                        "gate_index": 0,
                        "predecessor_target_indexes": [0],
                        "unlock_target_indexes": [1],
                        "gap_ms": 25,
                        "triggered_at_ms": 100,
                        "unlock_at_ms": 125,
                        "fired_at_ms": 125,
                        "status": ROUTE_GATE_APPLIED,
                        "retargeted_to": 1,
                        "canceled_responsive_wake_id": "old-phase-wake",
                        "canceled_responsive_wake_time_ms": 110,
                        "successor_fresh_pull": False,
                        "fresh_pull_charge_armed": False,
                    }
                ],
            },
        },
    }
    monkeypatch.setattr(
        "o2o_dps.sim_bridge_dynamic_v6._v4._validate_dynamic_state_binding_v4",
        lambda *args, **kwargs: None,
    )
    bridge = _FakeBridge(responses)
    loaded = bridge.load_dynamic_v6(_request(), 19, config, route)

    assert loaded.route_receipt.target_local_timing_mode == (
        ROUTE_TARGET_LOCAL_TIMING_V1
    )
    command, payload = bridge.calls[0]
    assert command == "load_dynamic_v6"
    assert payload["route_gates"] == route.to_wire()
    assert "player_state" not in payload
    batch = bridge.route_death_gate_receipts()
    assert batch.receipts[0].unlock_at_ms == 125
    assert batch.receipts[0].fired_at_ms == 125
    assert batch.receipts[0].canceled_responsive_wake_id == "old-phase-wake"
    assert batch.receipts[0].canceled_responsive_wake_time_ms == 110


def test_empty_native_route_receipt_stream_accepts_go_nil_slice() -> None:
    batch = dynamic_v6._route_receipt_batch(
        {
            "schema": ROUTE_DEATH_GATE_RECEIPT_SCHEMA_V1,
            "environment_generation": 7,
            "cursor": 0,
            "next_cursor": 0,
            "schedule_complete": False,
            "receipts": None,
        },
        generation=7,
        config=_route(),
        cursor=0,
    )

    assert batch.receipts == ()
    assert batch.next_cursor == 0
    assert batch.schedule_complete is False


def test_typed_relative_successor_horizon_is_bound_to_actual_unlock() -> None:
    route = RouteDeathGateConfigV1(
        gates=(
            RouteDeathGateV1(
                gate_index=0,
                predecessor_target_indexes=(0,),
                unlock_target_indexes=(1,),
                gap_ms=25,
                successor_horizon_ms=40,
            ),
        )
    )
    assert route.to_wire()["gates"][0]["successor_horizon_ms"] == 40
    raw_state = {
        "schema": ROUTE_DEATH_GATE_SCHEMA_V1,
        "environment_generation": 7,
        "next_gate_index": 1,
        "receipts_processed": 1,
        "gates": [
            {
                "gate_index": 0,
                "predecessor_target_indexes": [0],
                "unlock_target_indexes": [1],
                "gap_ms": 25,
                "status": ROUTE_GATE_APPLIED,
                "triggered_at_ms": 100,
                "unlock_at_ms": 125,
                "successor_horizon_ms": 40,
                "successor_horizon_at_ms": 165,
                "successor_horizon_reached_at_ms": 165,
                "successor_fresh_pull": False,
            }
        ],
    }
    state = dynamic_v6._route_state(raw_state, generation=7, config=route)
    assert state.gates[0].successor_horizon_at_ms == 165
    raw_batch = {
        "schema": ROUTE_DEATH_GATE_RECEIPT_SCHEMA_V1,
        "environment_generation": 7,
        "cursor": 0,
        "next_cursor": 1,
        "schedule_complete": True,
        "receipts": [
            {
                "gate_index": 0,
                "predecessor_target_indexes": [0],
                "unlock_target_indexes": [1],
                "gap_ms": 25,
                "triggered_at_ms": 100,
                "unlock_at_ms": 125,
                "fired_at_ms": 125,
                "status": ROUTE_GATE_APPLIED,
                "successor_horizon_ms": 40,
                "successor_horizon_at_ms": 165,
                "successor_horizon_reached_at_ms": 165,
                "successor_fresh_pull": False,
                "fresh_pull_charge_armed": False,
            }
        ],
    }
    batch = dynamic_v6._route_receipt_batch(
        raw_batch, generation=7, config=route, cursor=0
    )
    assert batch.receipts[0].successor_horizon_reached_at_ms == 165


def test_bound_state_uses_realized_route_horizon_for_responsive_wakes(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    dynamic = _dynamic()
    route = RouteDeathGateConfigV1(
        gates=(
            RouteDeathGateV1(
                gate_index=0,
                predecessor_target_indexes=(0,),
                unlock_target_indexes=(1,),
                gap_ms=25,
                successor_horizon_ms=40,
            ),
        )
    )
    raw_route_state = {
        "schema": ROUTE_DEATH_GATE_SCHEMA_V1,
        "environment_generation": 7,
        "next_gate_index": 1,
        "receipts_processed": 0,
        "gates": [
            {
                "gate_index": 0,
                "predecessor_target_indexes": [0],
                "unlock_target_indexes": [1],
                "gap_ms": 25,
                "status": ROUTE_GATE_APPLIED,
                "triggered_at_ms": 100,
                "unlock_at_ms": 125,
                "successor_horizon_ms": 40,
                "successor_horizon_at_ms": 165,
                "successor_fresh_pull": False,
            }
        ],
    }
    observed: list[dict[str, object]] = []

    def capture(*args, **kwargs):
        observed.append(dict(kwargs))
        return "parsed-route-state"

    monkeypatch.setattr(
        dynamic_v6._v4,
        "_validate_dynamic_state_binding_v4",
        capture,
    )
    bridge = _FakeBridge({})
    bridge._dynamic_binding = (7, dynamic.content_sha256, dynamic)
    bridge._route_binding = (7, route)
    state = {
        "route_death_gates": raw_route_state,
        "fresh_pull_charge": _fresh_pull_state(),
    }
    bridge._validate_bound_state(state)
    assert bridge.parsed_dynamic_state(state) == "parsed-route-state"

    assert len(observed) == 2
    assert all(row["generation"] == 7 for row in observed)
    assert all(row["config"] is dynamic for row in observed)
    assert all(row["execution_horizon_ms"] == 165 for row in observed)


def test_authoritative_runtime_does_not_reveal_source_timed_future_target() -> None:
    runtime = DynamicTeamRuntimeV1(
        actors=(
            {"player_guid": ACTOR, "class": "MAGE", "spec_key": "FIRE"},
        ),
        target_health_by_guid={TARGET_A: 100, TARGET_B: 200},
        target_introduced_at_ms_by_guid={TARGET_A: 0, TARGET_B: 100},
        authoritative_target_introduction=True,
    )
    runtime.advance_to(200)
    assert runtime.alive_target_guids() == [TARGET_A]
    assert [
        row["target_guid"]
        for row in runtime.snapshot_for_actor(ACTOR)["target_state"]["targets"]
    ] == [TARGET_A]

    introduced = runtime.synchronize_attackable_targets(
        time_ms=250, attackable_target_guids=(TARGET_B,)
    )
    assert introduced == (TARGET_B,)
    assert runtime.alive_target_guids() == [TARGET_A, TARGET_B]
    target_b = next(
        row
        for row in runtime.snapshot_for_actor(ACTOR)["target_state"]["targets"]
        if row["target_guid"] == TARGET_B
    )
    assert target_b["first_seen_ms"] == 250


def test_authoritative_projector_ignores_descriptive_introduction_until_live_unlock() -> None:
    fixed, responsive, _, _ = _cases()
    projector = build_incantagos_v4_prefix_projector_v1(
        fixed, responsive, authoritative_attackability=True
    )
    digest = responsive.dynamic_config.content_sha256
    raw = _state(
        [(100.0, 100.0, 0.0, False)],
        config_digest=digest,
        environment_generation=7,
    )
    raw["time_ms"] = 30  # later than the source-descriptive add time (20ms)
    for block in (
        raw["dynamic_team_background"],
        raw["dynamic_target_semantics"],
    ):
        block["schema"] = DYNAMIC_TARGET_SEMANTICS_SCHEMA_V4
    for index, target in enumerate(
        raw["dynamic_target_semantics"]["targets"]
    ):
        target["maximum_health"] = (1000.0, 100.0)[index]
    raw["dynamic_target_semantics"]["targets"][1]["attackable"] = False

    hidden = projector(raw, ())
    assert hidden.policy_to_simulator_target_index == (0,)
    assert len(hidden.state["dynamic_target_semantics"]["targets"]) == 1

    raw["time_ms"] = 50
    raw["dynamic_target_semantics"]["targets"][1]["attackable"] = True
    visible = projector(raw, ())
    assert visible.policy_to_simulator_target_index == (0, 1)
    assert visible.state["dynamic_target_semantics"]["targets"][1][
        "maximum_health"
    ] == 100.0


@pytest.mark.skipif(not BRIDGE.is_file(), reason="v29 route fresh-pull bridge is not built")
def test_real_bridge_executes_explicit_initial_fresh_pull_charge() -> None:
    route = RouteDeathGateConfigV1(
        gates=(
            RouteDeathGateV1(
                gate_index=0,
                predecessor_target_indexes=(0,),
                unlock_target_indexes=(1,),
                gap_ms=25,
                successor_fresh_pull=True,
            ),
        ),
        initial_fresh_pull=True,
    )
    bridge = SimulatorBridgeDynamicV6(BRIDGE, cwd=SIM_ROOT)
    try:
        loaded = bridge.load_dynamic_v6(_request(), 19, _dynamic(), route)
        route_state = bridge.route_death_gate_state(loaded.state)
        fresh_pull = bridge.fresh_pull_charge_state(loaded.state)
        assert loaded.state["time_ms"] == 0
        assert route_state.gates[0].status == ROUTE_GATE_WAITING
        assert fresh_pull.available is True
        assert fresh_pull.source == dynamic_v6.FRESH_PULL_SOURCE_INITIAL
        assert fresh_pull.armed_at_ms == 0
        assert loaded.state["dynamic_target_semantics"]["targets"][1][
            "attackable"
        ] is False

        ready = bridge.advance()
        assert ready["needs_input"] is True
        actions = {row.action.spell_id: row for row in bridge.actions()}
        assert actions[11578].legal is False
        assert actions[11578].triggers_gcd is True
        assert actions[11578].cooldown_duration_ms == 15_000

        # The searched route program prefixes every operation with /startattack.
        # That control must stay idempotent without releasing the frozen swing.
        started = bridge.start_attack()
        assert started.accepted is True
        assert started.consumes_decision is False
        assert started.state["mh_swing_remaining_ms"] > 1_000_000_000
        assert bridge.fresh_pull_charge_state(started.state).available is True

        battle = bridge.act(actions[2457].action)
        assert battle.casted is True
        assert battle.consumes_decision is False
        assert battle.state["stance"] == "BATTLE"
        charge = next(
            row for row in bridge.actions() if row.action.spell_id == 11578
        )
        assert charge.legal is True
        applied = bridge.act(charge.action)
        assert applied.casted is True
        assert applied.consumes_decision is True
        consumed = bridge.fresh_pull_charge_state(applied.state)
        assert consumed.available is False
        assert consumed.consumed_at_ms == 0
        assert consumed.consumption_cause == dynamic_v6.FRESH_PULL_CONSUMED_BY_CHARGE
    finally:
        bridge.close()
        if bridge._process.stdout is not None:
            bridge._process.stdout.close()
        if bridge._process.stderr is not None:
            bridge._process.stderr.close()
