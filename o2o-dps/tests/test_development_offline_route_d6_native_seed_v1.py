from __future__ import annotations

from copy import deepcopy
from concurrent.futures import Future
from hashlib import sha256
import json
from pathlib import Path
from types import SimpleNamespace

import pytest

from o2o_dps.offline_route_d6_selection_v1 import (
    FIXED_HORIZON,
    HELDOUT,
    ROW_SCHEMA,
    SELECTION,
    SUCCESSOR_CLEAR,
    TECHNICAL_INVALID,
    build_d6_two_wave_endpoint_row_v1,
)
from o2o_dps.offline_route_execution_phenotype_v1 import CAPTURED, NOT_CAPTURED
from o2o_dps.wave_action_sequence_search_v1 import (
    ReplayStatusV1,
    ScheduleReplayOutcomeV1,
)
from scripts import development_offline_route_d6_native_seed_v1 as runner
from scripts import development_offline_route_d6_remote_v1 as remote


def _manifest(candidate_id: str, role: str = "SEARCHED"):
    return {
        "candidate_id": candidate_id,
        "behavior_key": f"behavior-{candidate_id}",
        "role": role,
        "program": {"program_id": candidate_id},
    }


def _diagnostic(*, health: float, dead: bool, state_time_ms: int = 165):
    return {
        "state_time_ms": state_time_ms,
        "endpoint_reached": state_time_ms == 165,
        "gate": {
            "status": "UNLOCK_APPLIED",
            "triggered_at_ms": 100,
            "unlock_at_ms": 125,
            "successor_horizon_ms": 40,
            "successor_horizon_at_ms": 165,
        },
        "targets": [
            {
                "target_index": 0,
                "current_health": 0.0,
                "maximum_health": 100.0,
                "dead": True,
            },
            {
                "target_index": 3,
                "current_health": health,
                "maximum_health": 100.0,
                "dead": dead,
            },
        ],
        "candidate_successor_damage": {"applied_damage": 75.0},
        "actor_lifecycle_leak_audit": {
            "union_roster_emission_leakage_detected": False,
            "no_responsive_wakes_observed_in_gap": True,
            "gap_wake_violation_count": 0,
        },
    }


def test_fixed_horizon_endpoint_uses_only_successor_health_and_damage():
    row = runner.build_endpoint_row_from_route_diagnostic_v1(
        cohort=SELECTION,
        manifest=_manifest("searched-a"),
        simulator_seed=11,
        teammate_seed=100_011,
        replay_status="FRONTIER",
        replay_invalid_reason=None,
        route_elapsed_ms=165,
        diagnostic=_diagnostic(health=25.0, dead=False),
        successor_target_indexes=(3,),
        successor_initial_required_health_by_index={3: 80.0},
        gate_gap_ms=25,
        successor_horizon_ms=40,
    )

    assert row["schema"] == ROW_SCHEMA
    assert row["technical_valid"] is True
    assert row["successor_cleared"] is False
    assert row["successor_residual_required_health_fraction"] == 0.3125
    assert row["successor_focal_effective_damage"] == 75.0
    assert row["route_terminal"] == {
        "status": FIXED_HORIZON,
        "elapsed_ms": 165,
    }
    assert row["actual_predecessor_all_dead_ms"] == 100
    assert row["actual_gate_unlock_ms"] == 125


def test_successor_clear_before_relative_horizon_is_valid():
    diagnostic = _diagnostic(health=0.0, dead=True, state_time_ms=150)
    row = runner.build_endpoint_row_from_route_diagnostic_v1(
        cohort=HELDOUT,
        manifest=_manifest("searched-b"),
        simulator_seed=12,
        teammate_seed=100_012,
        replay_status="COMPLETE",
        replay_invalid_reason=None,
        route_elapsed_ms=150,
        diagnostic=diagnostic,
        successor_target_indexes=(3,),
        successor_initial_required_health_by_index={3: 100.0},
        gate_gap_ms=25,
        successor_horizon_ms=40,
    )

    assert row["technical_valid"] is True
    assert row["successor_cleared"] is True
    assert row["successor_residual_required_health_fraction"] == 0.0
    assert row["route_terminal"]["status"] == SUCCESSOR_CLEAR


def test_lifecycle_leak_is_retained_as_compact_technical_invalid_row():
    diagnostic = _diagnostic(health=25.0, dead=False)
    diagnostic["actor_lifecycle_leak_audit"][
        "union_roster_emission_leakage_detected"
    ] = True
    row = runner.build_endpoint_row_from_route_diagnostic_v1(
        cohort=SELECTION,
        manifest=_manifest("searched-c"),
        simulator_seed=13,
        teammate_seed=100_013,
        replay_status="FRONTIER",
        replay_invalid_reason=None,
        route_elapsed_ms=165,
        diagnostic=diagnostic,
        successor_target_indexes=(3,),
        successor_initial_required_health_by_index={3: 100.0},
        gate_gap_ms=25,
        successor_horizon_ms=40,
    )

    assert row["technical_valid"] is False
    assert row["route_terminal"]["status"] == TECHNICAL_INVALID
    assert row["successor_cleared"] is None
    assert row["successor_focal_effective_damage"] is None
    assert row["technical_invalid_reason"] == (
        "DAMAGE_OR_ACTOR_LIFECYCLE_DIAGNOSTIC_INVALID"
    )
    assert row["actual_predecessor_all_dead_ms"] == 100
    assert row["actual_gate_unlock_ms"] == 125


def test_new_runner_lane_always_attaches_a_compact_execution_phenotype():
    valid = runner.build_endpoint_row_from_route_diagnostic_v1(
        cohort=SELECTION,
        manifest=_manifest("searched-phenotype"),
        simulator_seed=14,
        teammate_seed=100_014,
        replay_status="COMPLETE",
        replay_invalid_reason=None,
        route_elapsed_ms=150,
        diagnostic=_diagnostic(health=0.0, dead=True, state_time_ms=150),
        successor_target_indexes=(3,),
        successor_initial_required_health_by_index={3: 100.0},
        gate_gap_ms=25,
        successor_horizon_ms=40,
    )
    outcome = ScheduleReplayOutcomeV1(
        seed=14,
        status=ReplayStatusV1.COMPLETE,
        state={"time_ms": 150, "finished": True},
    )

    attached = runner.attach_successor_execution_phenotype_v1(valid, outcome, ())

    assert attached["successor_execution_phenotype"]["status"] == CAPTURED
    assert attached["successor_execution_phenotype"]["accepted_action_count"] == 0
    assert "receipts" not in attached["successor_execution_phenotype"]

    invalid = build_d6_two_wave_endpoint_row_v1(
        cohort=SELECTION,
        candidate_id="invalid-before-unlock",
        behavior_key="invalid-before-unlock",
        simulator_seed=14,
        teammate_seed=100_014,
        technical_valid=False,
        replay_status="INVALID",
        successor_cleared=None,
        successor_residual_required_health_fraction=None,
        successor_focal_effective_damage=None,
        route_terminal_status=TECHNICAL_INVALID,
        route_terminal_elapsed_ms=0,
        actual_predecessor_all_dead_ms=None,
        actual_gate_unlock_ms=None,
    )
    runner.attach_successor_execution_phenotype_v1(invalid, outcome, ())
    assert invalid["successor_execution_phenotype"]["status"] == NOT_CAPTURED


def test_selection_runs_every_manifest_and_heldout_only_frozen_plus_retention():
    retention = _manifest("retention", "RETENTION")
    first = _manifest("searched-a")
    winner = _manifest("searched-b")
    authority = {
        "selection_contract": {
            "campaign_id": "campaign",
            "retention_candidate_id": "retention",
            "candidate_manifests": [retention, first, winner],
        }
    }

    assert runner._selection_manifests_v1(
        authority=authority, phase=SELECTION, selection_output=None
    ) == (retention, first, winner)

    selection_output = {
        "schema": remote.SELECTION_OUTPUT_SCHEMA,
        "status": "D6_SELECTION_COMPLETE",
        "implementation_revision": remote.IMPLEMENTATION_REVISION,
        "campaign_id": "campaign",
        "selection_receipt": {"frozen_candidate": deepcopy(winner)},
    }
    assert runner._selection_manifests_v1(
        authority=authority,
        phase=HELDOUT,
        selection_output=selection_output,
    ) == (retention, winner)

    selection_output["selection_receipt"]["frozen_candidate"] = deepcopy(
        retention
    )
    with pytest.raises(ValueError, match="winner equals retention"):
        runner._selection_manifests_v1(
            authority=authority,
            phase=HELDOUT,
            selection_output=selection_output,
        )


def test_parser_accepts_the_exact_remote_orchestrator_argv():
    spec = remote.build_seed_shard_specs_v1(remote.SELECTION_PLAN)[0]
    argv = remote.build_seed_runner_argv_v1(
        remote.SELECTION_PLAN,
        spec,
        authority_sha256="a" * 64,
        selection_receipt_sha256=None,
    )
    args = runner.build_argument_parser_v1().parse_args(argv[2:])

    assert args.phase == SELECTION
    assert args.simulator_seed == spec.simulator_seed
    assert args.teammate_seed == spec.teammate_seed
    assert args.expected_lane_count == 257
    assert args.lane_workers == 96
    assert args.compact_output_only is True


def test_fork_pool_submits_each_frozen_lane_once(monkeypatch: pytest.MonkeyPatch):
    manifests = tuple(_manifest(f"candidate-{index}") for index in range(4))
    args = SimpleNamespace(marker="args")
    compiled = SimpleNamespace(marker="compiled")
    fork_context = object()
    observed = []

    class FakeProcessPoolExecutor:
        def __init__(self, *, max_workers, mp_context):
            assert max_workers == 3
            assert mp_context is fork_context
            context = runner._FORK_LANE_CONTEXT_V1
            assert context is not None
            assert context.args is args
            assert context.base_compiled is compiled
            assert context.manifests is manifests

        def __enter__(self):
            return self

        def __exit__(self, exc_type, exc, traceback):
            return False

        def submit(self, function, index):
            observed.append(index)
            future = Future()
            future.set_result({"candidate_id": manifests[index]["candidate_id"]})
            return future

    monkeypatch.setattr(
        runner.multiprocessing, "get_context", lambda method: fork_context
    )
    monkeypatch.setattr(runner, "ProcessPoolExecutor", FakeProcessPoolExecutor)

    rows = runner._run_lanes_in_fork_pool_v1(
        args=args,
        base_compiled=compiled,
        manifests=manifests,
        workers=3,
    )

    assert observed == [0, 1, 2, 3]
    assert {row["candidate_id"] for row in rows} == {
        manifest["candidate_id"] for manifest in manifests
    }
    assert runner._FORK_LANE_CONTEXT_V1 is None


def test_run_emits_only_compact_identity_rows_and_runtime_summary(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
):
    retention = _manifest("retention", "RETENTION")
    searched = _manifest("searched")
    authority = {
        "schema": remote.AUTHORITY_SCHEMA,
        "implementation_revision": remote.IMPLEMENTATION_REVISION,
        "selection_contract": {
            "campaign_id": remote.SELECTION_PLAN.campaign_id,
            "retention_candidate_id": "retention",
            "candidate_manifests": [retention, searched],
            "paired_seed_cohorts": {
                SELECTION: [
                    {"simulator_seed": 11, "teammate_seed": 100_011}
                ],
                HELDOUT: [
                    {"simulator_seed": 12, "teammate_seed": 100_012}
                ],
            },
            "route": {
                "predecessor_wave_id": "wave-a",
                "successor_wave_id": "wave-b",
                "gate_gap_ms": 25,
                "successor_horizon_ms": 40,
            },
            "route_cooldown_schedule_id": "route-cooldown",
        },
        "native_route_case": {"ready": True},
    }
    authority_path = tmp_path / "authority.json"
    authority_path.write_text(json.dumps(authority), encoding="utf-8")
    authority_sha = sha256(authority_path.read_bytes()).hexdigest()
    compiled = SimpleNamespace(
        dependent_wave_start=SimpleNamespace(
            predecessor_wave_id="wave-a", successor_wave_id="wave-b"
        ),
        route_gates=SimpleNamespace(
            gates=(SimpleNamespace(gap_ms=25, successor_horizon_ms=40),)
        ),
    )
    monkeypatch.setattr(
        runner, "validate_campaign_authority_v1", lambda value, **_kwargs: value
    )
    monkeypatch.setattr(
        runner, "restore_native_route_case_authority_v1", lambda value: compiled
    )

    def fake_pool(**kwargs):
        return [
            build_d6_two_wave_endpoint_row_v1(
                cohort=SELECTION,
                candidate_id=manifest["candidate_id"],
                behavior_key=manifest["behavior_key"],
                simulator_seed=11,
                teammate_seed=100_011,
                technical_valid=True,
                replay_status="FRONTIER",
                successor_cleared=False,
                successor_residual_required_health_fraction=0.25,
                successor_focal_effective_damage=75.0,
                route_terminal_status=FIXED_HORIZON,
                route_terminal_elapsed_ms=165,
                actual_predecessor_all_dead_ms=100,
                actual_gate_unlock_ms=125,
            )
            for manifest in kwargs["manifests"]
        ]

    monkeypatch.setattr(runner, "_run_lanes_in_fork_pool_v1", fake_pool)
    args = SimpleNamespace(
        implementation_revision=remote.IMPLEMENTATION_REVISION,
        runner_interface_revision=remote.NATIVE_RUNNER_INTERFACE_REVISION,
        compact_output_only=True,
        campaign_authority=authority_path,
        campaign_authority_sha256=authority_sha,
        campaign_id=remote.SELECTION_PLAN.campaign_id,
        phase=SELECTION,
        simulator_seed=11,
        teammate_seed=100_011,
        selection_output=None,
        selection_output_sha256=None,
        expected_lane_count=2,
        lane_workers=2,
    )

    result = runner.run(args)

    assert result["schema"] == remote.SHARD_SCHEMA
    assert result["status"] == "D6_ONE_SEED_SHARD_COMPLETE"
    assert result["lane_count"] == 2
    assert result["selection_output_sha256"] is None
    assert [row["candidate_id"] for row in result["endpoint_rows"]] == [
        "retention",
        "searched",
    ]
    assert result["runtime_summary"] == {
        "wall_seconds": result["runtime_summary"]["wall_seconds"],
        "lane_count": 2,
        "parallel_lane_workers": 2,
        "technical_valid_lane_count": 2,
        "technical_invalid_lane_count": 0,
    }
    assert "campaign_authority" not in result
    assert "candidate_manifests" not in result
