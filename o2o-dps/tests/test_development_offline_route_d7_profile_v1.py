from __future__ import annotations

from copy import deepcopy
from hashlib import sha256
import json
from pathlib import Path
from types import SimpleNamespace
import sys

import pytest

from o2o_dps.offline_route_campaign_profile_v1 import D6_PROFILE, D7_PROFILE
from o2o_dps.offline_route_d6_selection_v1 import (
    CONTRACT_SCHEMA,
    FIXED_HORIZON,
    HELDOUT,
    ROW_SCHEMA,
    SELECTION,
    TECHNICAL_INVALID,
)
from o2o_dps.offline_route_execution_phenotype_v1 import SCHEMA as PHENOTYPE_SCHEMA
import scripts.development_offline_route_d6_native_seed_v1 as native
import scripts.development_offline_route_d6_remote_v1 as remote
import scripts.development_offline_route_d7_remote_v1 as d7_entrypoint


AUTHORITY_SHA = "a" * 64


def _pair_rows(pairs):
    return [
        {"simulator_seed": simulator, "teammate_seed": teammate}
        for simulator, teammate in pairs
    ]


def _d7_authority():
    plans = remote.campaign_plans_v1(D7_PROFILE)
    manifests = [
        {
            "candidate_id": "retention",
            "role": "RETENTION",
            "behavior_key": "retention-behavior",
            "program": {},
        }
    ] + [
        {
            "candidate_id": f"d7-candidate-{index:04d}",
            "role": "SEARCHED",
            "behavior_key": f"searched-behavior-{index:04d}",
            "program": {},
        }
        for index in range(1, 257)
    ]
    contract = {
        "schema": CONTRACT_SCHEMA,
        "campaign_id": D7_PROFILE.campaign_id,
        "candidate_counts": {"retention": 1, "searched": 256, "total": 257},
        "retention_candidate_id": "retention",
        "candidate_manifests": manifests,
        "paired_seed_cohorts": {
            SELECTION: _pair_rows(plans[SELECTION].seed_pairs),
            HELDOUT: _pair_rows(plans[HELDOUT].seed_pairs),
        },
        "route": {
            "predecessor_wave_id": "wave69",
            "successor_wave_id": "wave70",
            "gate_gap_ms": 10_375,
            "successor_horizon_ms": 6_109,
        },
        "route_cooldown_schedule_id": "kots-wave69-frozen",
    }
    return remote.build_campaign_authority_v1(
        selection_contract=contract,
        native_route_case={"native_execution_ready": True},
        profile=D7_PROFILE,
    )


def _captured_phenotype(candidate_id: str):
    return {
        "schema": PHENOTYPE_SCHEMA,
        "status": "CAPTURED",
        "key": sha256(candidate_id.encode("utf-8")).hexdigest(),
        "accepted_action_count": 0,
        "accepted_explicit_action_count": 0,
        "accepted_tail_action_count": 0,
        "accepted_other_action_count": 0,
    }


def _d7_shard(plan, spec, authority, *, with_phenotype: bool):
    identity = remote._expected_shard_identity_v1(
        plan,
        spec,
        authority_sha256=AUTHORITY_SHA,
        selection_receipt_sha256=None,
        authority=authority,
    )
    rows = []
    for manifest in authority["selection_contract"]["candidate_manifests"]:
        row = {
            "schema": ROW_SCHEMA,
            "cohort": SELECTION,
            "candidate_id": manifest["candidate_id"],
            "behavior_key": manifest["behavior_key"],
            "simulator_seed": spec.simulator_seed,
            "teammate_seed": spec.teammate_seed,
            "technical_valid": True,
            "replay_status": "COMPLETE",
            "successor_cleared": False,
            "successor_residual_required_health_fraction": 0.2,
            "successor_focal_effective_damage": 100.0,
            "route_terminal": {"status": FIXED_HORIZON, "elapsed_ms": 31_000},
            "actual_predecessor_all_dead_ms": 14_516,
            "actual_gate_unlock_ms": 24_891,
            "invalid_row_deleted": False,
            "invalid_row_imputed": False,
        }
        if with_phenotype:
            row["successor_execution_phenotype"] = _captured_phenotype(
                manifest["candidate_id"]
            )
        rows.append(row)
    identity.update(
        {
            "endpoint_rows": rows,
            "runtime_summary": {
                "wall_seconds": 1.0,
                "lane_count": len(rows),
                "parallel_lane_workers": plan.lane_workers,
                "technical_valid_lane_count": len(rows),
                "technical_invalid_lane_count": 0,
            },
        }
    )
    return identity


def test_d7_profile_freezes_requested_paths_cohorts_and_six_node_shards():
    plans = remote.campaign_plans_v1(D7_PROFILE)
    receipt = remote.plan_receipt_v1((SELECTION, HELDOUT), profile=D7_PROFILE)

    assert D7_PROFILE.campaign_id == "d900-d7-balanced-two-wave-successor-search-v1"
    assert D7_PROFILE.authority_filename == "d900-d7-balanced-two-wave-campaign-authority-v1.json"
    assert D7_PROFILE.selection_output_filename == "d900-d7-selection-2026102201-2026102212-v1.json"
    assert D7_PROFILE.heldout_output_filename == "d900-d7-heldout-2026102249-2026102296-v1.json"
    assert plans[SELECTION].seed_pairs[0] == (2_026_102_201, 2_026_202_201)
    assert plans[SELECTION].seed_pairs[-1] == (2_026_102_212, 2_026_202_212)
    assert plans[HELDOUT].seed_pairs[0] == (2_026_102_249, 2_026_202_249)
    assert plans[HELDOUT].seed_pairs[-1] == (2_026_102_296, 2_026_202_296)
    assert receipt["nodes"] == list(remote.NODES)
    assert receipt["campaign_profile_id"] == D7_PROFILE.profile_id
    assert set(receipt["phase_plans"][SELECTION]["jobs_by_node"].values()) == {2}
    assert set(receipt["phase_plans"][HELDOUT]["jobs_by_node"].values()) == {8}


def test_d7_entrypoint_is_a_thin_plan_only_profile_wrapper(monkeypatch, capsys):
    monkeypatch.setattr("sys.argv", ["d7", "--plan-only"])
    assert d7_entrypoint.main() == 0
    receipt = json.loads(capsys.readouterr().out)
    assert receipt["campaign_profile_id"] == D7_PROFILE.profile_id
    assert receipt["phase_plans"][SELECTION]["campaign_id"] == D7_PROFILE.campaign_id


def test_d7_authority_is_profile_exact_while_frozen_d6_remains_supported():
    authority = _d7_authority()
    assert remote.validate_campaign_authority_v1(
        authority, profile=D7_PROFILE
    ) == authority
    with pytest.raises(ValueError, match="profile"):
        remote.validate_campaign_authority_v1(authority, profile=D6_PROFILE)

    undeclared = deepcopy(authority)
    undeclared.pop("campaign_profile_id")
    with pytest.raises(ValueError, match="profile identity"):
        remote.validate_campaign_authority_v1(undeclared)


def test_d7_requires_captured_phenotypes_and_selection_emits_groups(monkeypatch):
    authority = _d7_authority()
    plan = remote.campaign_plans_v1(D7_PROFILE)[SELECTION]
    spec = remote.build_seed_shard_specs_v1(plan)[0]
    expected = {
        spec.job_id: remote._expected_shard_identity_v1(
            plan,
            spec,
            authority_sha256=AUTHORITY_SHA,
            selection_receipt_sha256=None,
            authority=authority,
        )
    }
    missing = {spec.job_id: _d7_shard(plan, spec, authority, with_phenotype=False)}
    with pytest.raises(ValueError, match="required execution phenotype"):
        remote._validated_shard_rows_v1(
            plan,
            (spec,),
            missing,
            expected_identities=expected,
            authority=authority,
            selection_output=None,
        )

    retention = authority["selection_contract"]["candidate_manifests"][0]
    monkeypatch.setattr(
        remote,
        "select_d6_successor_candidate_v1",
        lambda **_kwargs: {
            "frozen_candidate": deepcopy(retention),
            "heldout_rows_consumed": 0,
        },
    )
    complete = {spec.job_id: _d7_shard(plan, spec, authority, with_phenotype=True)}
    output = remote._merge_selection_v1(
        authority=authority,
        authority_sha256=AUTHORITY_SHA,
        specs=(spec,),
        results=complete,
        expected_identities=expected,
        profile=D7_PROFILE,
    )
    groups = output["runtime_equivalence_groups"]
    assert output["status"] == D7_PROFILE.selection_status
    assert groups["candidate_count"] == 257
    assert groups["runtime_equivalence_group_count"] == 257
    assert groups["excluded_candidate_count"] == 0


def test_d7_merge_retains_invalid_uncaptured_lane_without_losing_selection(monkeypatch):
    authority = _d7_authority()
    plan = remote.campaign_plans_v1(D7_PROFILE)[SELECTION]
    specs = remote.build_seed_shard_specs_v1(plan)
    expected = {
        spec.job_id: remote._expected_shard_identity_v1(
            plan,
            spec,
            authority_sha256=AUTHORITY_SHA,
            selection_receipt_sha256=None,
            authority=authority,
        )
        for spec in specs
    }
    results = {
        spec.job_id: _d7_shard(plan, spec, authority, with_phenotype=True)
        for spec in specs
    }
    invalid_id = authority["selection_contract"]["candidate_manifests"][1][
        "candidate_id"
    ]
    invalid_row = next(
        row
        for row in results[specs[0].job_id]["endpoint_rows"]
        if row["candidate_id"] == invalid_id
    )
    invalid_row.update(
        {
            "technical_valid": False,
            "technical_invalid_reason": "ROUTE_GATE_BOUNDARY_INVALID",
            "replay_status": "INVALID",
            "successor_cleared": None,
            "successor_residual_required_health_fraction": None,
            "successor_focal_effective_damage": None,
            "route_terminal": {"status": TECHNICAL_INVALID, "elapsed_ms": 0},
            "actual_predecessor_all_dead_ms": None,
            "actual_gate_unlock_ms": None,
            "successor_execution_phenotype": {
                "schema": PHENOTYPE_SCHEMA,
                "status": "NOT_CAPTURED",
                "key": None,
                "accepted_action_count": 0,
                "accepted_explicit_action_count": 0,
                "accepted_tail_action_count": 0,
                "accepted_other_action_count": 0,
                "reason": "SUCCESSOR_UNLOCK_NOT_OBSERVED",
            },
        }
    )
    summary = results[specs[0].job_id]["runtime_summary"]
    summary["technical_valid_lane_count"] -= 1
    summary["technical_invalid_lane_count"] += 1
    retention = authority["selection_contract"]["candidate_manifests"][0]

    def retained_selection(*, contract, selection_rows):
        assert contract is authority["selection_contract"]
        assert len(selection_rows) == plan.seed_count * plan.lane_count
        assert invalid_row in selection_rows
        return {
            "status": "D6_SELECTION_RETAINED_BASELINE_NO_SUPPORTED_IMPROVEMENT",
            "frozen_candidate": deepcopy(retention),
            "heldout_rows_consumed": 0,
        }

    monkeypatch.setattr(remote, "select_d6_successor_candidate_v1", retained_selection)
    output = remote._merge_selection_v1(
        authority=authority,
        authority_sha256=AUTHORITY_SHA,
        specs=specs,
        results=results,
        expected_identities=expected,
        profile=D7_PROFILE,
    )

    assert output["selection_receipt"]["frozen_candidate"] == retention
    assert invalid_row in output["endpoint_rows"]
    groups = output["runtime_equivalence_groups"]
    assert groups["total_candidate_count"] == 257
    assert groups["candidate_count"] == 256
    assert groups["excluded_candidate_count"] == 1
    assert groups["excluded_candidates"] == [
        {
            "candidate_id": invalid_id,
            "uncaptured_seed_count": 1,
            "technical_invalid_reason_counts": {"ROUTE_GATE_BOUNDARY_INVALID": 1},
        }
    ]


def test_native_runner_rejects_revision_not_named_by_d7_authority(
    tmp_path: Path,
):
    authority = {
        "schema": D7_PROFILE.authority_schema,
        "implementation_revision": D7_PROFILE.implementation_revision,
        "campaign_profile_id": D7_PROFILE.profile_id,
        "selection_contract": {"campaign_id": D7_PROFILE.campaign_id},
    }
    path = tmp_path / "authority.json"
    path.write_text(json.dumps(authority), encoding="utf-8")
    args = SimpleNamespace(
        implementation_revision=D6_PROFILE.implementation_revision,
        runner_interface_revision=D7_PROFILE.runner_interface_revision,
        compact_output_only=True,
        campaign_authority=path,
        campaign_authority_sha256=sha256(path.read_bytes()).hexdigest(),
    )
    with pytest.raises(ValueError, match="revision differs from authority profile"):
        native.run(args)


def test_d7_heldout_main_stops_before_dispatch_when_retention_is_frozen(
    tmp_path: Path, monkeypatch, capsys
):
    authority = _d7_authority()
    retention = authority["selection_contract"]["candidate_manifests"][0]
    selection_path = tmp_path / D7_PROFILE.selection_output_filename
    selection_path.write_text(
        json.dumps(
            {
                "schema": D7_PROFILE.selection_output_schema,
                "status": D7_PROFILE.selection_status,
                "campaign_profile_id": D7_PROFILE.profile_id,
                "implementation_revision": D7_PROFILE.implementation_revision,
                "campaign_id": D7_PROFILE.campaign_id,
                "selection_receipt": {
                    "frozen_candidate": deepcopy(retention),
                    "status": "D6_SELECTION_RETAINED_BASELINE_NO_SUPPORTED_IMPROVEMENT",
                    "nomination_decision": "RETENTION_FROZEN_NO_SEARCHED_CANDIDATE_PASSING_ALL_GATES",
                    "selection_seed_pair_count": 12,
                    "aggregate_feasible_candidate_ids": [],
                    "paired_support_nomination_eligible_candidate_ids": [],
                },
            }
        ),
        encoding="utf-8",
    )

    def local_path(_profile, filename):
        return tmp_path / filename

    monkeypatch.setattr(remote, "_profile_local_path_v1", local_path)
    monkeypatch.setattr(
        remote, "load_campaign_authority_v1", lambda *_args, **_kwargs: authority
    )
    monkeypatch.setattr(remote, "_sha256_file_v1", lambda _path: AUTHORITY_SHA)
    monkeypatch.setattr(
        remote,
        "_stage_inputs_v1",
        lambda *_args, **_kwargs: pytest.fail("retention must not stage heldout"),
    )
    monkeypatch.setattr(
        remote,
        "_execute_plan_v1",
        lambda *_args, **_kwargs: pytest.fail("retention must not dispatch heldout"),
    )
    monkeypatch.setitem(sys.modules, "scheduler", SimpleNamespace())
    monkeypatch.setattr(sys, "argv", ["d7", "--phase", HELDOUT])

    assert remote.main(D7_PROFILE) == 0
    receipt = json.loads(capsys.readouterr().out)
    assert receipt["status"] == D7_PROFILE.retained_status
    assert receipt["heldout_executed"] is False
    assert receipt["selection"]["frozen_candidate_id"] == retention["candidate_id"]
    assert "behavior_key" not in json.dumps(receipt)
