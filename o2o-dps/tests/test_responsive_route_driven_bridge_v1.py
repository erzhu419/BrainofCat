from __future__ import annotations

from dataclasses import dataclass
from types import SimpleNamespace

from o2o_dps.chronicle_external_teammate_response_model_v1 import ABLATION_D
from o2o_dps.offline_route_authority_runtime_v1 import (
    substitute_successor_candidate_v1,
)
from o2o_dps.offline_route_native_case_v1 import (
    build_native_responsive_route_replay_v1,
    compile_responsive_route_native_case_v1,
)
from o2o_dps.offline_route_program_v1 import (
    build_responsive_route_program_runtime_v1,
)
from o2o_dps.responsive_route_driven_bridge_v1 import (
    ResponsiveRouteDrivenBridgeV1,
)
from o2o_dps.responsive_team_bridge_adapter_v1 import (
    LoadedResponsiveTeammateModelV1,
    TeammateModelProvenanceV1,
    validate_matched_causal_pair_v1,
)
from o2o_dps.sim_bridge import ActionRef, AvailableAction
from o2o_dps.wave_action_sequence_search_v1 import ReplayStatusV1
from tests.test_offline_route_native_case_v1 import (
    ACTORS,
    _case,
    _program,
    _route,
)


class _UnusedResponsiveModel:
    variant_id = ABLATION_D
    model_content_sha256 = "e" * 64

    def sample_delay(self, **_kwargs):  # pragma: no cover - no teammates here
        raise AssertionError("the branch-identity fixture must not sample a delay")

    def sample_emission(self, **_kwargs):  # pragma: no cover - no teammates here
        raise AssertionError("the branch-identity fixture must not emit an event")


def _loaded_model() -> LoadedResponsiveTeammateModelV1:
    provenance = TeammateModelProvenanceV1(
        source_artifact_schema=(
            "chronicle_external_teammate_response_hpc/v1/development_validation"
        ),
        source_artifact_content_sha256="a" * 64,
        model_content_sha256=_UnusedResponsiveModel.model_content_sha256,
        variant_id=ABLATION_D,
        training_scope="OLD50_OVERLAP_DEVELOPMENT_TRAINING",
        current_source_held_out=False,
    )
    return LoadedResponsiveTeammateModelV1(
        model=_UnusedResponsiveModel(),
        provenance=provenance,
        result_content_sha256=provenance.source_artifact_content_sha256,
        current_source_evidence={"schema": "route-branch-test/v1"},
    )


def _compiled_route():
    # Keeping only the candidate actor makes this identity test independent of
    # teammate scheduling while retaining the real two-phase actor lifecycle.
    actors = (ACTORS[0],)
    return compile_responsive_route_native_case_v1(
        _case(
            "wave69",
            ("mob-a", "mob-b"),
            introductions=(0, 0),
            actors=actors,
        ),
        _case("wave70", ("mob-c",), introductions=(0,), actors=actors),
        route_program=_route(),
        second_wave_start_ms=25_906,
        observed_inter_wave_gap_ms=10_375,
        horizon_ms=40_000,
    )


def _candidate_manifest(candidate_id: str) -> dict:
    program = _program(candidate_id, 0)
    return {
        "candidate_id": candidate_id,
        "behavior_key": program.behavior_key(),
        "role": "SEARCHED",
        "program": program.to_dict(),
    }


@dataclass(frozen=True)
class _DamageBatch:
    environment_generation: int
    config_digest: str
    cursor: int
    next_cursor: int
    receipts: tuple[object, ...] = ()


@dataclass(frozen=True)
class _LoadResult:
    dynamic_receipt: object
    state: dict


class _EndpointRawBridge:
    """Small executable v6 protocol double ending at the native horizon."""

    def __init__(self, compiled) -> None:
        self.compiled = compiled
        self.generation = 1
        self.load_count = 0
        gate = compiled.route_gates.gates[-1]
        self.triggered_at_ms = 100
        self.unlock_at_ms = self.triggered_at_ms + gate.gap_ms
        self.horizon_at_ms = self.unlock_at_ms + gate.successor_horizon_ms

    def _gate_wire(self) -> dict:
        gate = self.compiled.route_gates.gates[-1]
        return {
            "gate_index": gate.gate_index,
            "predecessor_target_indexes": list(
                gate.predecessor_target_indexes
            ),
            "unlock_target_indexes": list(gate.unlock_target_indexes),
            "gap_ms": gate.gap_ms,
            "status": "UNLOCK_APPLIED",
            "triggered_at_ms": self.triggered_at_ms,
            "unlock_at_ms": self.unlock_at_ms,
            "successor_horizon_ms": gate.successor_horizon_ms,
            "successor_horizon_at_ms": self.horizon_at_ms,
            "successor_horizon_reached_at_ms": self.horizon_at_ms,
            "successor_fresh_pull": gate.successor_fresh_pull,
        }

    def _state(self) -> dict:
        checkpoints = self.compiled.case.dynamic_config.target_health
        background = []
        semantics = []
        successor = set(
            self.compiled.route_gates.gates[-1].unlock_target_indexes
        )
        for row in checkpoints:
            background.append(
                {
                    "target_index": row.target_index,
                    "current_health": row.current_health,
                    "dead": False,
                }
            )
            semantics.append(
                {
                    "target_index": row.target_index,
                    "attackable": row.target_index in successor,
                    "maximum_health": row.maximum_health,
                    "current_health": row.current_health,
                    "dead": False,
                }
            )
        return {
            "time_ms": self.horizon_at_ms,
            "finished": False,
            "needs_input": True,
            "wake_ready": None,
            "dynamic_team_response": {
                "pending_wake_id": None,
                "pending_wake_time_ms": None,
            },
            "dynamic_team_background": {"targets": background},
            "dynamic_target_semantics": {"targets": semantics},
            "route_death_gates": {
                "schema": "o2o_route_death_gates/v1",
                "environment_generation": self.generation,
                "next_gate_index": 1,
                "receipts_processed": 1,
                "gates": [self._gate_wire()],
            },
        }

    def load_dynamic_v6(self, request, seed, dynamic, route_gates, player_state):
        assert request == self.compiled.case.request
        assert seed >= 0
        assert dynamic == self.compiled.case.dynamic_config
        assert route_gates == self.compiled.route_gates
        assert player_state is None
        self.load_count += 1
        return _LoadResult(
            dynamic_receipt=SimpleNamespace(environment_generation=self.generation),
            state=self._state(),
        )

    def route_death_gate_state(self, state):
        assert state["time_ms"] == self.horizon_at_ms
        gate = self._gate_wire()
        return SimpleNamespace(
            schema="o2o_route_death_gates/v1",
            environment_generation=self.generation,
            next_gate_index=1,
            receipts_processed=1,
            gates=(SimpleNamespace(**gate),),
        )

    def dynamic_damage_receipts(self, *, cursor):
        return _DamageBatch(
            self.generation,
            self.compiled.case.dynamic_config.content_sha256,
            cursor,
            cursor,
        )

    def dynamic_candidate_damage_receipts(self, *, cursor):
        return self.dynamic_damage_receipts(cursor=cursor)

    def route_death_gate_receipts(self, *, cursor):
        return {
            "cursor": cursor,
            "next_cursor": cursor,
            "schedule_complete": True,
            "receipts": [],
        }

    def actions(self):
        return [
            AvailableAction(
                index=0,
                action=ActionRef(spell_id=23894),
                label="Bloodthirst",
                legal=False,
                ready_in_ms=1,
                triggers_gcd=True,
            )
        ]


def _load_branch(compiled, *, teammate_seed: int = 29):
    raw = _EndpointRawBridge(compiled)
    wrapper = ResponsiveRouteDrivenBridgeV1(
        bridge=raw,
        compiled=compiled,
        loaded_model=_loaded_model(),
        teammate_seed=teammate_seed,
    )
    wrapper.load_dynamic_v6(
        compiled.case.request,
        17,
        compiled.case.dynamic_config,
        compiled.route_gates,
    )
    assert wrapper.branch is not None
    return wrapper.branch


def test_successor_candidates_share_prefix_and_pair_but_keep_distinct_suffixes():
    base = _compiled_route()
    left = substitute_successor_candidate_v1(
        base, _candidate_manifest("successor-a")
    )
    right = substitute_successor_candidate_v1(
        base, _candidate_manifest("successor-b")
    )

    left_branch = _load_branch(left)
    right_branch = _load_branch(right)

    assert left_branch.pair_id == right_branch.pair_id
    assert (
        left_branch.prefix_content_sha256
        == right_branch.prefix_content_sha256
    )
    assert left_branch.branch_id != right_branch.branch_id
    assert left_branch.candidate_suffix_id != right_branch.candidate_suffix_id
    receipt = validate_matched_causal_pair_v1(left_branch, right_branch)
    assert receipt["status"] == "MATCHED_PREFIX_DISTINCT_CANDIDATE_SUFFIX"


def test_public_native_builder_injects_the_route_imported_binding():
    compiled = _compiled_route()
    program, _binding = build_responsive_route_program_runtime_v1(
        compiled.route_program
    )
    raw_bridges = []

    def raw_bridge_factory():
        raw = _EndpointRawBridge(compiled)
        raw_bridges.append(raw)
        return raw

    replay = build_native_responsive_route_replay_v1(
        compiled,
        raw_bridge_factory=raw_bridge_factory,
        loaded_model=_loaded_model(),
        teammate_seed=29,
    )
    outcome = replay.replay(17, program)

    assert outcome.status is ReplayStatusV1.FRONTIER
    assert outcome.invalid_reason is None
    assert len(raw_bridges) == 1
    assert raw_bridges[0].load_count == 1
    assert any(
        receipt["kind"] == "DEVELOPMENT_RESPONSIVE_ROUTE_V6_ENDPOINT_FRONTIER"
        for receipt in outcome.receipts
    )
