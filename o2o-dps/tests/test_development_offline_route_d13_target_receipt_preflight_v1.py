from __future__ import annotations

import json

import pytest

from scripts import development_offline_route_d13_target_receipt_preflight_v1 as probe


def _patch_binding(monkeypatch):
    monkeypatch.setattr(probe.remote, "load_campaign_authority_v1", lambda *args, **kwargs: {"frozen": True})
    monkeypatch.setattr(probe.remote, "_sha256_file_v1", lambda path: "existing-authority-binding")
    plan = probe.remote.campaign_plans_v1(probe.D13_PROFILE)[probe.remote.SELECTION]
    spec = probe.remote.build_seed_shard_specs_v1(plan)[0]
    identity = {"executed_seed_pair": {"simulator_seed": spec.simulator_seed, "teammate_seed": spec.teammate_seed}}
    monkeypatch.setattr(probe.remote, "_expected_shard_identity_v1", lambda *args, **kwargs: identity)
    return plan, spec, identity


def _server_receipt(tmp_path, monkeypatch, *, invalid=False):
    plan, spec, identity = _patch_binding(monkeypatch)
    shard_path = tmp_path / "first-seed.json"
    shard_path.write_text(json.dumps({"endpoint_rows": "server-only"}), encoding="utf-8")
    monkeypatch.setattr(probe.remote, "_seed_result_path", lambda *args: str(shard_path))
    rows = [{"technical_valid": True, "successor_execution_phenotype": {"status": probe.CAPTURED}}
            for _ in range(plan.lane_count)]
    if invalid:
        rows[0] = {"technical_valid": False, "successor_execution_phenotype": {"status": "NOT_CAPTURED"}}
    calls = []
    def validated(*args, **kwargs):
        calls.append((args, kwargs))
        return rows
    monkeypatch.setattr(probe.remote, "_validated_shard_rows_v1", validated)
    receipt = probe.receipt_on_node_v1("existing-authority-binding")
    assert len(calls) == 1
    assert calls[0][0][1] == (spec,)
    assert calls[0][1]["expected_identities"] == {spec.job_id: identity}
    assert "endpoint_rows" not in receipt
    assert "successor_execution_phenotype" not in receipt
    return receipt


def test_server_receipt_requires_actual_complete_panel_without_pulling_endpoints(tmp_path, monkeypatch):
    receipt = _server_receipt(tmp_path, monkeypatch)
    assert receipt["lane_count"] == receipt["technical_valid_lane_count"] == 133
    assert receipt["captured_phenotype_count"] == 133
    assert receipt["executed_seed_pair"]["simulator_seed"] == 2026113001
    probe.validate_receipt_v1(receipt, "existing-authority-binding")
    with pytest.raises(ValueError, match="all 133"):
        probe.validate_receipt_v1(receipt, "another-authority")


def test_one_invalid_or_uncaptured_lane_blocks_resume(tmp_path, monkeypatch):
    receipt = _server_receipt(tmp_path, monkeypatch, invalid=True)
    assert receipt["technical_invalid_lane_count"] == 1
    with pytest.raises(ValueError, match="all 133"):
        probe.validate_receipt_v1(receipt, "existing-authority-binding")


def test_runs_only_first_training_shard_and_resumes_it_by_existing_identity(tmp_path, monkeypatch):
    receipt = _server_receipt(tmp_path, monkeypatch)
    plan, spec, identity = _patch_binding(monkeypatch)
    calls = []
    for name in ("_prepare_remote_dir_v1", "_resume_preflight_v1", "_run_node_batch_v1"):
        monkeypatch.setattr(probe.remote, name,
            lambda *args, _name=name, **kwargs: calls.append((_name, args, kwargs)))
    controls = []
    monkeypatch.setattr(probe.remote, "_run_control_command_v1",
        lambda *args, **kwargs: (controls.append((args, kwargs)) or (0, json.dumps(receipt), "")))
    assert probe.run_v1(object()) == receipt
    assert [call[0] for call in calls] == ["_prepare_remote_dir_v1", "_resume_preflight_v1", "_run_node_batch_v1"]
    assert calls[0][2]["resume"] is True
    assert calls[1][1][2:] == ((spec,), {spec.job_id: identity})
    assert calls[2][1][2:] == ("node001", (spec,))
    assert calls[2][2] == {"authority_sha256": "existing-authority-binding", "selection_receipt_sha256": None}
    assert len(controls) == 1
    assert "receipt_on_node_v1" in controls[0][0][2]


def test_server_rejects_changed_staged_authority_before_reading_shard(monkeypatch):
    _patch_binding(monkeypatch)
    with pytest.raises(ValueError, match="staged authority"):
        probe.receipt_on_node_v1("another-authority")
