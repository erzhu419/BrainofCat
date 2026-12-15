from __future__ import annotations

from copy import deepcopy
import json

import pytest

from o2o_dps.offline_route_campaign_profile_v1 import (
    D6_PROFILE, D12_BASELINE_PROFILE, D12_RERANK_PROFILE,
    D13_PROFILE, D13_RERANK_PROFILE, D13_BASELINE_PROFILE,
)
from o2o_dps.offline_route_d13_search_v1 import FULL_SOURCE_IDS
from scripts import development_offline_route_d13_remote_v1 as runner
from test_offline_route_d13_search_v1 import _inputs, _ranked_summary
from test_offline_route_d7_campaign_authority_v1 import _base_authority


def _proof():
    return {"status": "D13_SPENT_SEED_NATIVE_SOURCE_BLOCK_SMOKE_PASS",
        "technical_invalid_lane_count": 0, "technical_valid_lane_count": 8,
        "zero_block_source_equivalence": [{"baseline_id": candidate_id,
            "native_endpoints_equal": True, "accepted_execution_sequence_equal": True}
            for candidate_id in FULL_SOURCE_IDS],
        "confirmed_go_block_native_gcd_verified": True,
        "explicit_wait_window_reserves_gcd_verified": True,
        "cat_native_equipped_item_preserved": True}


def _install(tmp_path, monkeypatch):
    monkeypatch.setattr(runner, "ROOT", tmp_path)
    results = tmp_path / runner.remote.RESULTS_RELATIVE
    baselines, pool, nominee, _retention = _inputs()
    originals = {
        D6_PROFILE.authority_filename: _base_authority(),
        runner.d12.SOURCE_POOL_FILENAME: pool,
        runner.items.PANEL_FILENAME: baselines,
        runner.compact._summary_path_v1(results / D12_RERANK_PROFILE.selection_output_filename).name:
            {"selection_receipt": {"frozen_candidate": nominee}},
        D12_RERANK_PROFILE.heldout_output_filename: {"original": "frozen-D12-heldout"},
        D12_BASELINE_PROFILE.selection_output_filename: {"original": "old-D12-sources"},
        runner.d12.CAMPAIGN_RECEIPT_FILENAME: {"status": "original-D12-complete"},
    }
    for name, value in originals.items():
        runner.d12._write(results / name, value)
    return results, {name: (results / name).read_bytes() for name in originals}


def _patch_prepare(monkeypatch, *, proof=None):
    staged, invoked = [], []
    monkeypatch.setattr(runner.items, "stage_sources_v1",
        lambda scheduler, profile, **kwargs: staged.append((profile, kwargs)))

    def invoke(scheduler, module, function):
        invoked.append((module, function))
        assert (module, function) == ("scripts.development_offline_route_d13_smoke_v1",
                                     "run_native_source_block_smoke_on_node_v1")
        return deepcopy(_proof() if proof is None else proof)

    monkeypatch.setattr(runner.items, "_invoke", invoke)
    monkeypatch.setattr(runner.preflight, "run_v1", lambda scheduler: _repair_proof())
    return staged, invoked


def _repair_proof():
    return {"status": "D13_TARGET_RECEIPT_PREFLIGHT_PASS", "lane_count": 133,
        "technical_valid_lane_count": 133, "technical_invalid_lane_count": 0,
        "captured_phenotype_count": 133}


@pytest.mark.parametrize("field,value", (("technical_valid_lane_count", 132),
    ("technical_invalid_lane_count", 1), ("captured_phenotype_count", 132), ("lane_count", 8)))
def test_repair_preflight_failure_never_launches_training(tmp_path, monkeypatch, field, value):
    results, _originals = _install(tmp_path, monkeypatch)
    _patch_prepare(monkeypatch)
    proof = _repair_proof()
    proof[field] = value
    monkeypatch.setattr(runner.preflight, "run_v1", lambda scheduler: proof)
    monkeypatch.setattr(runner.compact, "_execute_remote_phase_v1",
        lambda *args, **kwargs: pytest.fail("invalid repair launched the remaining seeds"))
    with pytest.raises(ValueError, match="133-lane"):
        runner.execute_v1(object())
    assert not (results / runner.TARGET_RECEIPT_PREFLIGHT_FILENAME).exists()


def test_prepare_freezes_own_panel_stages_smoke_and_reuses_valid_proof_without_changing_d12(tmp_path, monkeypatch):
    results, originals = _install(tmp_path, monkeypatch)
    staged, invoked = _patch_prepare(monkeypatch)
    first = runner.prepare_v1(object())
    assert first["smoke"] == _proof()
    assert len(first["panel"]["manifests"]) == 133
    assert runner.d12._read(results / runner.SMOKE_FILENAME) == _proof()
    assert runner.prepare_v1(object()) == first
    assert len(invoked) == 1
    assert [profile for profile, _kwargs in staged] == [D13_PROFILE, D13_PROFILE]
    assert all(kwargs["extra_source_relatives"] == runner.EXTRA_SOURCES for _, kwargs in staged)
    assert {name: (results / name).read_bytes() for name in originals} == originals


@pytest.mark.parametrize("missing", ("cat_native_equipped_item_preserved",
    "explicit_wait_window_reserves_gcd_verified", "confirmed_go_block_native_gcd_verified",
    "zero_block_source_equivalence", "technical_valid_lane_count"))
def test_incomplete_native_proof_never_launches_training_or_is_frozen(tmp_path, monkeypatch, missing):
    results, originals = _install(tmp_path, monkeypatch)
    proof = _proof()
    del proof[missing]
    _patch_prepare(monkeypatch, proof=proof)
    monkeypatch.setattr(runner.compact, "_execute_remote_phase_v1",
        lambda *args, **kwargs: pytest.fail("incomplete smoke launched heavy execution"))
    with pytest.raises(ValueError, match="requires native zero-edit"):
        runner.execute_v1(object())
    assert not (results / runner.SMOKE_FILENAME).exists()
    assert {name: (results / name).read_bytes() for name in originals} == originals


def test_prepare_only_validates_native_gate_but_never_executes_search(tmp_path, monkeypatch):
    _install(tmp_path, monkeypatch)
    _patch_prepare(monkeypatch)
    monkeypatch.setattr(runner.compact, "_execute_remote_phase_v1",
        lambda *args, **kwargs: pytest.fail("prepare-only launched search"))
    result = runner.execute_v1(object(), prepare_only=True)
    assert result["status"] == "D13_NATIVE_SOURCE_BLOCKS_PREPARED"
    assert result["coverage"]["primary_floor"] == FULL_SOURCE_IDS[0]


def _selection_summary(plan, authority, *, retain=False):
    manifests = authority["selection_contract"]["candidate_manifests"]
    index = 0 if retain else (1 if plan.profile_id == D13_BASELINE_PROFILE.profile_id else 3)
    score = lambda row, ordinal: {"candidate_id": row["candidate_id"],
        "mean_successor_focal_effective_damage": 3000 if ordinal == 0 else 4000 - ordinal,
        "all_seed_endpoints_technically_valid": True}
    scores = [score(row, ordinal) for ordinal, row in enumerate(manifests)]
    return {"selection_receipt": {"frozen_candidate": deepcopy(manifests[index]),
        "selection_score": scores[index], "retention_score": scores[0],
        "candidate_summaries": scores,
        "mean_nomination_eligible_candidate_ids": [] if retain else [row["candidate_id"] for row in manifests[1:]],
        "nomination_decision": "RETENTION_FROZEN" if retain else "SEARCHED_CANDIDATE_FROZEN_FOR_HELDOUT"},
        "runtime_summary": {"technical_invalid_lane_count": 0},
        "coordinator_phase_wall_seconds": 1.0,
        "full_output_remote_path": f"/server/{plan.profile_id}-full.json",
        "full_output_sha256": f"frozen-{plan.profile_id}"}


@pytest.mark.parametrize("retain", (True, False))
def test_default_resume_pipeline_keeps_frozen_nominee_or_stops_with_cat_and_preserves_d12(tmp_path, monkeypatch, retain):
    results, originals = _install(tmp_path, monkeypatch)
    staged, _invoked = _patch_prepare(monkeypatch)
    calls, frozen = [], []

    def execute(scheduler, plan, **kwargs):
        calls.append((plan, kwargs))
        assert kwargs["resume"] is True
        if plan.phase == runner.remote.SELECTION:
            result = _selection_summary(plan, kwargs["authority"],
                retain=retain and plan.profile_id == D13_RERANK_PROFILE.profile_id)
            if plan.profile_id == D13_PROFILE.profile_id:
                ranked = _ranked_summary({"manifests": kwargs["authority"]["selection_contract"]["candidate_manifests"]})
                result["selection_receipt"]["candidate_summaries"] = ranked["selection_receipt"]["candidate_summaries"]
                result["runtime_equivalence_groups"] = ranked["runtime_equivalence_groups"]
            elif plan.profile_id == D13_RERANK_PROFILE.profile_id:
                frozen.append(result["selection_receipt"]["frozen_candidate"]["candidate_id"])
            else:
                del result["selection_receipt"]["mean_nomination_eligible_candidate_ids"]
            return result
        assert plan.profile_id == D13_RERANK_PROFILE.profile_id
        assert plan.seed_count == 512 and plan.lane_count == 2
        assert kwargs["selection_sha256"] == f"frozen-{D13_RERANK_PROFILE.profile_id}"
        assert frozen[0] in {row["candidate_id"] for row in kwargs["authority"]["selection_contract"]["candidate_manifests"]}
        return {"heldout_receipt": {"promotion_decision": "NOT_PROMOTED", "heldout_can_reselect": False},
            "runtime_summary": {"technical_invalid_lane_count": 0}, "coordinator_phase_wall_seconds": 2.0}

    monkeypatch.setattr(runner.compact, "_execute_remote_phase_v1", execute)
    monkeypatch.setattr(runner.remote, "_selection_retained_baseline_v1",
        lambda authority, summary, **kwargs: summary["selection_receipt"]["frozen_candidate"]["candidate_id"] == FULL_SOURCE_IDS[0])
    original_invoke = runner.items._invoke

    def invoke(scheduler, module, function):
        if function == "run_native_source_block_smoke_on_node_v1":
            return original_invoke(scheduler, module, function)
        assert (module, function) == ("scripts.development_offline_route_d13_remote_v1", "reduce_comparison_on_node_v1")
        assert calls[-1][0].profile_id == D13_BASELINE_PROFILE.profile_id
        assert calls[-1][0].seed_pairs == calls[-2][0].seed_pairs
        assert calls[-1][0].lane_count == 3
        return {"frozen_candidate_id": frozen[0], "nominee_reselection_allowed": False,
                "all_complete_source_baselines_beaten": False}

    monkeypatch.setattr(runner.items, "_invoke", invoke)
    result = runner.execute_v1(object())
    assert result["frozen_candidate_id"] == frozen[0]
    assert {name: (results / name).read_bytes() for name in originals} == originals
    assert runner.d12._read(results / runner.PROGRESS_FILENAME) == result
    if retain:
        assert len(calls) == 2
        assert result["status"] == "D13_COMPLETE_FULL_CAT_RETAINED_NO_IMPROVEMENT"
        assert not runner.compact._summary_path_v1(results / D13_RERANK_PROFILE.heldout_output_filename).exists()
        assert [profile for profile, _ in staged] == [D13_PROFILE, D13_RERANK_PROFILE]
    else:
        assert len(calls) == 4
        assert result["status"] == "D13_FROZEN_CONFIRMATION_AND_SOURCE_COMPARISONS_COMPLETE"
        assert result["heldout_receipt"]["heldout_can_reselect"] is False
        assert result["source_comparison"]["nominee_reselection_allowed"] is False
        assert [profile for profile, _ in staged] == [D13_PROFILE, D13_RERANK_PROFILE, D13_BASELINE_PROFILE]
    assert all(not (results / profile.selection_output_filename).exists()
               for profile in (D13_PROFILE, D13_RERANK_PROFILE, D13_BASELINE_PROFILE))


def _receipts():
    pairs = D13_RERANK_PROFILE.heldout.seed_pairs(100000)

    def score(candidate_id, damage):
        return {"candidate_id": candidate_id, "all_seed_endpoints_technically_valid": True,
            "successor_clear_count": 512, "successor_completion_rate": 1.0,
            "mean_successor_residual_required_health_fraction": 0.0,
            "mean_successor_focal_effective_damage": float(damage),
            "paired_seed_endpoints": [{"simulator_seed": sim, "teammate_seed": teammate,
                "technical_valid": True, "successor_cleared": True,
                "successor_residual_required_health_fraction": 0.0,
                "successor_focal_effective_damage": float(damage)} for sim, teammate in pairs]}

    cat = score(FULL_SOURCE_IDS[0], 3500)
    return {"frozen_candidate_score": score("one-frozen-D13-nominee", 3600),
        "retention_score": cat, "promotion_decision": "PROMOTED"}, {
        "retention_score": deepcopy(cat), "candidate_summaries": [deepcopy(cat),
            score(FULL_SOURCE_IDS[1], 3400), score(FULL_SOURCE_IDS[2], 3700)]}


@pytest.fixture
def reduced_bootstrap(monkeypatch):
    from o2o_dps import offline_route_mean_selection_v1 as mean
    original = mean._bootstrap_mean_support
    monkeypatch.setattr(mean, "_bootstrap_mean_support", lambda comparison, protocol:
        original(comparison, {**protocol, "bootstrap_draw_count": 16}))


def test_fixed_three_source_comparison_is_same_512_compact_and_never_reselects(reduced_bootstrap):
    heldout, baselines = _receipts()
    before = deepcopy((heldout, baselines))
    result = runner.compare_frozen_sources_v1(heldout, baselines)
    assert (heldout, baselines) == before
    assert result["frozen_candidate_id"] == "one-frozen-D13-nominee"
    assert result["nominee_reselection_allowed"] is False
    assert result["paired_seed_count"] == 512
    assert [row["baseline_id"] for row in result["comparisons"]] == list(FULL_SOURCE_IDS)
    assert [row["baseline_beaten"] for row in result["comparisons"]] == [True, True, False]
    assert result["all_complete_source_baselines_beaten"] is False
    compact = json.dumps(result)
    assert "paired_seed_endpoints" not in compact and "per_seed_deltas" not in compact


@pytest.mark.parametrize("failure", ("completion", "residual", "mean_ci"))
def test_mean_damage_alone_cannot_claim_all_baselines_beaten(monkeypatch, reduced_bootstrap, failure):
    heldout, baselines = _receipts()
    nominee = heldout["frozen_candidate_score"]
    nominee["mean_successor_focal_effective_damage"] = 4000
    for row in nominee["paired_seed_endpoints"]:
        row["successor_focal_effective_damage"] = 4000
    if failure == "completion":
        nominee.update(successor_clear_count=511, successor_completion_rate=511 / 512)
        nominee["paired_seed_endpoints"][0]["successor_cleared"] = False
    elif failure == "residual":
        nominee["mean_successor_residual_required_health_fraction"] = 0.001
        nominee["paired_seed_endpoints"][0]["successor_residual_required_health_fraction"] = 0.512
    else:
        from o2o_dps import offline_route_mean_selection_v1 as mean
        monkeypatch.setattr(mean, "_bootstrap_mean_support", lambda comparison, protocol: {"gate_passed": False})
    result = runner.compare_frozen_sources_v1(heldout, baselines)
    assert result["all_complete_source_baselines_beaten"] is False
    assert all(row["baseline_beaten"] is False for row in result["comparisons"])


@pytest.mark.parametrize("change", ("cat_control", "source_pairs", "missing_pair", "missing_source"))
def test_exact_cat_control_all_pairs_and_three_sources_are_required(change):
    heldout, baselines = _receipts()
    if change == "cat_control":
        baselines["retention_score"]["paired_seed_endpoints"][0]["successor_focal_effective_damage"] += 1
    elif change == "source_pairs":
        baselines["candidate_summaries"][1]["paired_seed_endpoints"][0]["simulator_seed"] += 1
    elif change == "missing_pair":
        heldout["retention_score"]["paired_seed_endpoints"].pop()
        baselines["retention_score"] = deepcopy(heldout["retention_score"])
    else:
        baselines["candidate_summaries"].pop()
    with pytest.raises(ValueError):
        runner.compare_frozen_sources_v1(heldout, baselines)


def test_remote_reducer_reads_only_new_remote_receipts_and_writes_small_summary(monkeypatch):
    heldout, baselines = _receipts()
    reads, writes = [], []

    def read(path):
        reads.append(path.name)
        return ({"heldout_receipt": heldout} if path.name == D13_RERANK_PROFILE.heldout_output_filename
                else {"selection_receipt": baselines})

    expected = {"frozen_candidate_id": "one-frozen-D13-nominee", "nominee_reselection_allowed": False}
    monkeypatch.setattr(runner.d12, "_read", read)
    monkeypatch.setattr(runner, "compare_frozen_sources_v1", lambda h, b: expected if h is heldout and b is baselines else None)
    monkeypatch.setattr(runner.d12, "_write", lambda path, value: writes.append((path.name, value)))
    assert runner.reduce_comparison_on_node_v1() == expected
    assert reads == [D13_RERANK_PROFILE.heldout_output_filename, D13_BASELINE_PROFILE.selection_output_filename]
    assert writes == [(runner.COMPARISON_FILENAME, expected)]
