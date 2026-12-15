from __future__ import annotations

from copy import deepcopy
import json
from pathlib import Path

from scripts import development_offline_route_d10_remote_v1 as runner


def test_compact_projection_keeps_scores_not_seed_or_behavior_payloads():
    source = {
        "selection_receipt": {"frozen_candidate": {"candidate_id": "winner", "program": {"fragments": ["bt"]}},
            "candidate_summaries": [{"candidate_id": "winner", "behavior_key": "big",
                "mean_successor_focal_effective_damage": 4000, "paired_seed_endpoints": ["big"],
                "route_terminals": ["big"], "comparison_vs_retention": {"paired_support": {
                    "paired_win_count": 24, "per_seed_deltas": ["big"]}}}]},
        "endpoint_rows": ["big"], "runtime_equivalence_groups": {"groups": [{
            "member_candidate_ids": ["winner", "equivalent"], "paired_seed_phenotype_keys": ["big"]}]},
    }
    original = deepcopy(source)
    compact = runner._compact_projection_v1(source)
    assert source == original
    assert "endpoint_rows" not in compact
    summary = compact["selection_receipt"]["candidate_summaries"][0]
    assert summary == {"candidate_id": "winner", "mean_successor_focal_effective_damage": 4000,
        "comparison_vs_retention": {"paired_support": {"paired_win_count": 24}}}
    assert compact["selection_receipt"]["frozen_candidate"]["program"]["fragments"] == ["bt"]
    assert compact["runtime_equivalence_groups"]["groups"] == [{"member_candidate_ids": ["winner", "equivalent"]}]


def test_runtime_summary_reports_invalid_lanes_and_actual_source_counts():
    shard = {"runtime_summary": {"wall_seconds": 10, "technical_valid_lane_count": 1,
        "technical_invalid_lane_count": 1}, "endpoint_rows": [
        {"candidate_id": "candidate", "successor_execution_phenotype": {
            "accepted_action_count": 6, "accepted_explicit_action_count": 4,
            "accepted_tail_action_count": 2, "accepted_other_action_count": 0}},
        {"candidate_id": "invalid", "successor_execution_phenotype": {}},
    ]}
    summary = runner._runtime_summary_v1({"first": shard, "second": shard})
    assert summary["endpoint_row_count"] == 4
    assert summary["technical_valid_lane_count"] == 2
    assert summary["technical_invalid_lane_count"] == 2
    assert summary["sum_seed_wall_seconds"] == 20
    assert summary["accepted_action_counts_by_candidate"]["candidate"]["accepted_explicit_action_count"] == 8
    assert summary["accepted_action_counts_by_candidate"]["invalid"]["accepted_action_count"] == 0


def test_d11_has_new_seed_cohorts_and_distinct_output_authority():
    profile = runner.D11_PROFILE
    plans = runner.remote.campaign_plans_v1(profile)
    assert plans[runner.remote.SELECTION].lane_count == 129
    assert plans[runner.remote.SELECTION].lane_workers == 64
    assert plans[runner.remote.HELDOUT].lane_count == 2
    d10_seeds = {seed for phase in (runner.D10_PROFILE.selection, runner.D10_PROFILE.heldout)
                 for seed, _ in phase.seed_pairs(runner.D10_PROFILE.partner_seed_offset)}
    d11_seeds = {seed for phase in (profile.selection, profile.heldout)
                 for seed, _ in phase.seed_pairs(profile.partner_seed_offset)}
    assert d10_seeds.isdisjoint(d11_seeds)
    assert profile.authority_filename != runner.D10_PROFILE.authority_filename
    assert profile.selection.seed_count == 32 and profile.heldout.seed_count == 48


def test_execute_uses_six_node_batches_and_only_remote_reduction(monkeypatch):
    remote = runner.remote
    plan = remote.campaign_plans_v1(runner.D10_PROFILE)[remote.SELECTION]
    calls = []
    monkeypatch.setattr(remote, "_expected_shard_identity_v1", lambda *a, **kw: {})
    monkeypatch.setattr(remote, "_prepare_remote_dir_v1", lambda *a, **kw: None)
    monkeypatch.setattr(remote, "_resume_preflight_v1", lambda *a, **kw: None)
    monkeypatch.setattr(remote, "_run_node_batch_v1", lambda sched, p, node, specs, **kw: calls.append((node, len(specs))))
    def no_fetch(*args, **kwargs):
        raise AssertionError("D10 must not pull shard endpoints")
    monkeypatch.setattr(remote, "_fetch_seed_results_v1", no_fetch)
    monkeypatch.setattr(runner, "_remote_reduce_v1", lambda *a, **kw: {"status": "merged"})
    result = runner._execute_remote_phase_v1(
        object(), plan, resume=True, authority_sha256="authority", selection_sha256=None, authority={},
    )
    assert set(node for node, _ in calls) == set(remote.NODES)
    assert sum(count for _, count in calls) == 32
    assert result["status"] == "merged"
    assert result["coordinator_phase_wall_seconds"] >= 0


def test_reducer_preserves_full_remote_selection_and_binds_its_digest(tmp_path, monkeypatch):
    remote = runner.remote
    profile = runner.D10_PROFILE
    monkeypatch.setattr(remote, "_profile_remote_path_v1", lambda p, name: str(tmp_path / name))
    authority_path = tmp_path / profile.authority_filename
    authority_path.write_text("{}", encoding="utf-8")
    monkeypatch.setattr(remote, "load_campaign_authority_v1", lambda *a, **kw: {})
    monkeypatch.setattr(remote, "_expected_shard_identity_v1", lambda *a, **kw: {})
    plan = remote.campaign_plans_v1(profile)[remote.SELECTION]
    spec = remote.build_seed_shard_specs_v1(plan)[0]
    monkeypatch.setattr(remote, "build_seed_shard_specs_v1", lambda p: (spec,))
    shard = {"runtime_summary": {"wall_seconds": 1, "technical_valid_lane_count": 1,
        "technical_invalid_lane_count": 0}, "endpoint_rows": [{"candidate_id": "winner"}]}
    shard_path = tmp_path / "shard.json"
    shard_path.write_text(json.dumps(shard), encoding="utf-8")
    monkeypatch.setattr(remote, "_seed_result_path", lambda *a: str(shard_path))
    full = {"status": profile.selection_status, "endpoint_rows": shard["endpoint_rows"],
        "selection_receipt": {"frozen_candidate": {"candidate_id": "winner"}}}
    monkeypatch.setattr(remote, "_merge_selection_v1", lambda **kwargs: full)
    summary = runner._reduce_phase_v1(remote.SELECTION, remote._sha256_file_v1(authority_path))
    output_path = Path(summary["full_output_remote_path"])
    assert json.loads(output_path.read_text(encoding="utf-8")) == full
    assert "endpoint_rows" not in summary
    assert summary["full_output_sha256"] == remote._sha256_file_v1(output_path)
    assert json.loads(runner._summary_path_v1(output_path).read_text(encoding="utf-8")) == summary
