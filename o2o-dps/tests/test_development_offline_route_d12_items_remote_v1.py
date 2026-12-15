from __future__ import annotations

from copy import deepcopy
from pathlib import Path, PurePosixPath
import shlex
import subprocess
import sys
import tarfile
from types import SimpleNamespace

import pytest

from o2o_dps.offline_route_campaign_profile_v1 import (
    CAMPAIGN_PROFILES_V1, D6_PROFILE, D12_BASELINE_PROFILE,
    D12_ITEM_BASELINE_PROFILE, D12_PROFILES, D12_RERANK_PROFILE, D13_PROFILE,
    profile_for_authority_v1, profile_for_campaign_id_v1,
)
from scripts import development_offline_route_d12_items_remote_v1 as runner


MODULE = "scripts.development_offline_route_d12_items_remote_v1"
NOMINEE = "d12-g3-fragment-candidate-0096"


def _authority():
    profile = D12_ITEM_BASELINE_PROFILE
    return {"schema": profile.authority_schema,
        "implementation_revision": profile.implementation_revision,
        "campaign_profile_id": profile.profile_id,
        "selection_contract": {"campaign_id": profile.campaign_id}}


def _install_controls(tmp_path, monkeypatch):
    monkeypatch.setattr(runner, "ROOT", tmp_path)
    results = tmp_path / runner.remote.RESULTS_RELATIVE
    old = {
        D6_PROFILE.authority_filename: {"frozen": "D6-base"},
        D12_BASELINE_PROFILE.authority_filename: {"frozen": "original-source-authority"},
        D12_BASELINE_PROFILE.selection_output_filename: {"frozen": "original-source-endpoints"},
        D12_RERANK_PROFILE.heldout_output_filename: {"frozen": "original-confirmation"},
        runner.d12.CAMPAIGN_RECEIPT_FILENAME: {"status": "original-D12-complete"},
        "d900-d12-frozen-nominee-vs-source-baselines-v1.summary.json": {"frozen": "original-source-comparison"},
    }
    for name, value in old.items():
        runner.d12._write(results / name, value)
    return results, {name: (results / name).read_bytes() for name in old}


def _mock_prepare(tmp_path, monkeypatch, *, proof=None):
    results, old = _install_controls(tmp_path, monkeypatch)
    events = []
    panel = {"manifests": [{"candidate_id": "native-CAT"}],
        "coverage": {"native_item_actions_from_equipment": True}}
    proof = {"technical_invalid_lane_count": 0} if proof is None else proof

    def stage(scheduler, profile):
        events.append(("stage", profile.profile_id))

    def invoke(scheduler, module, function):
        events.append(("invoke", module, function))
        if function == "freeze_panel_on_node_v1":
            assert module == MODULE
            return deepcopy(panel)
        assert function == "run_native_items_smoke_on_node_v1"
        assert module == "scripts.development_offline_route_d12_items_smoke_v1"
        return deepcopy(proof)

    def derive(base, supplied_panel, *, profile):
        events.append(("derive", profile.profile_id))
        assert base == {"frozen": "D6-base"}
        assert supplied_panel == {"generation": "fixed-source-native-inventory-repair", **panel}
        assert profile is D12_ITEM_BASELINE_PROFILE
        return _authority()

    monkeypatch.setattr(runner, "stage_sources_v1", stage)
    monkeypatch.setattr(runner, "_invoke", invoke)
    monkeypatch.setattr(runner, "derive_d12_campaign_authority_v1", derive)
    return results, old, events, panel, proof


def test_native_inventory_profile_has_independent_registry_and_outputs():
    profile = D12_ITEM_BASELINE_PROFILE
    assert profile_for_campaign_id_v1(profile.campaign_id) is profile
    assert profile_for_authority_v1(_authority()) is profile
    assert profile not in D12_PROFILES  # Fixed panel is never an adaptive search generation.
    others = [candidate for candidate in CAMPAIGN_PROFILES_V1 if candidate is not profile]
    for field in ("authority_filename", "selection_output_filename", "profile_id", "campaign_id"):
        assert getattr(profile, field) not in {getattr(candidate, field) for candidate in others}
    assert profile.selection.expansion_id not in {candidate.selection.expansion_id for candidate in others}
    assert profile.remote_node_cache_root not in {candidate.remote_node_cache_root for candidate in others}


def test_native_inventory_fixed_pairs_and_six_node_64_lane_budget():
    profile = D12_ITEM_BASELINE_PROFILE
    plans = runner.remote.campaign_plans_v1(profile)
    plan = plans[runner.remote.SELECTION]
    confirmation = runner.remote.campaign_plans_v1(D12_RERANK_PROFILE)[runner.remote.HELDOUT]
    old_panel = runner.remote.campaign_plans_v1(D12_BASELINE_PROFILE)[runner.remote.SELECTION]
    assert plan.seed_pairs == confirmation.seed_pairs == old_panel.seed_pairs
    assert plan.seed_count == 512 and plan.lane_count == plan.lane_workers == 4
    assert plans[runner.remote.HELDOUT].seed_pairs != plan.seed_pairs
    assert runner.remote._concurrent_seed_limit_v1(plan) == 16
    assert runner.remote._concurrent_seed_limit_v1(plan) * plan.lane_workers == 64
    specs = runner.remote.build_seed_shard_specs_v1(plan)
    assert len(specs) == len({spec.seed_pair for spec in specs}) == 512
    assert {spec.node for spec in specs} == set(runner.remote.NODES)
    counts = [sum(spec.node == node for spec in specs) for node in runner.remote.NODES]
    assert max(counts) - min(counts) == 1
    assert all(spec.lane_workers == 4 for spec in specs)


def test_corrected_adapter_source_closure_includes_all_four_changed_modules():
    closure = set(runner.remote.D6_SOURCE_RELATIVES) | set(runner.EXTRA_SOURCES)
    assert {
        "o2o_dps/offline_route_baseline_program_v1.py",
        "o2o_dps/upper_kara_incantagos_v4_cat_binding_v1.py",
        "o2o_dps/upper_kara_imported_incumbent_program_v1.py",
        "o2o_dps/contra260817_incantagos_v4_reactive_session_v1.py",
    } <= closure
    assert "scripts/development_offline_route_d12_items_smoke_v1.py" in closure
    assert "scripts/development_offline_route_d12_items_remote_v1.py" in closure


def test_prepare_stages_frozen_d6_then_new_panel_and_smoke_without_touching_old_artifacts(tmp_path, monkeypatch):
    results, old, events, panel, proof = _mock_prepare(tmp_path, monkeypatch)
    # Direct CLI execution has __name__='__main__'; remote import must still use
    # its fixed real module path rather than accidentally importing __main__.
    monkeypatch.setattr(runner, "__name__", "__main__")
    prepared = runner.prepare_v1(object())
    assert prepared == {"coverage": panel["coverage"], "smoke": proof, "authority": _authority()}
    assert [event[:2] for event in events] == [
        ("stage", D6_PROFILE.profile_id), ("invoke", MODULE),
        ("derive", D12_ITEM_BASELINE_PROFILE.profile_id),
        ("stage", D12_ITEM_BASELINE_PROFILE.profile_id),
        ("invoke", "scripts.development_offline_route_d12_items_smoke_v1"),
    ]
    assert runner.d12._read(results / runner.PANEL_FILENAME) == panel
    assert runner.d12._read(results / D12_ITEM_BASELINE_PROFILE.authority_filename) == _authority()
    assert runner.d12._read(results / runner.SMOKE_FILENAME) == proof
    assert {name: (results / name).read_bytes() for name in old} == old


@pytest.mark.parametrize("profile,extra_sources", (
    (D12_ITEM_BASELINE_PROFILE, ()),
    (D13_PROFILE, ("o2o_dps/offline_wave_source_fragment_program_v1.py",
                   "scripts/development_offline_route_d13_remote_v1.py",
                   "o2o_dps/offline_wave_source_fragment_program_v1.py",
                   "o2o_dps/offline_route_program_v1.py")),
))
def test_code_bundle_contains_complete_closure_and_authority_with_two_uploads(
        tmp_path, monkeypatch, profile, extra_sources):
    monkeypatch.setattr(runner, "ROOT", tmp_path)
    runtime = "/server/current-native-route-runtime"
    monkeypatch.setattr(runner.remote, "RUNTIME", runtime)
    authority_relative = (runner.remote.RESULTS_RELATIVE / profile.authority_filename).as_posix()
    relatives = set(runner.remote.D6_SOURCE_RELATIVES) | {
        runner.compact.SELF_RELATIVE, *runner.EXTRA_SOURCES, *extra_sources, authority_relative}
    payloads = {}
    for relative in relatives:
        source = tmp_path / relative
        source.parent.mkdir(parents=True, exist_ok=True)
        payload = f"fixture content for {relative}\n"
        source.write_bytes(payload.encode("utf-8"))
        payloads[relative] = payload.encode("utf-8")
    binary = tmp_path / "bin/native-route-bridge"
    binary.parent.mkdir(parents=True)
    binary.write_bytes(b"immutable native bridge fixture")
    binary_remote = runtime + "/bin/native-route-bridge"
    monkeypatch.setattr(runner.remote, "D6_BRIDGE_LOCAL", binary)
    monkeypatch.setattr(runner.remote, "D6_BRIDGE_REMOTE", binary_remote)
    uploaded, archived, controls = [], {}, []

    def rsync(scheduler, source, destination):
        uploaded.append((Path(source), destination))
        if Path(source) == binary:
            return
        with tarfile.open(source, "r:gz") as archive:
            for member in archive.getmembers():
                assert member.isfile()
                assert "\\" not in member.name
                assert not PurePosixPath(member.name).is_absolute()
                assert member.name not in archived
                archived[member.name] = archive.extractfile(member).read()

    def control(scheduler, node, command, *, timeout):
        controls.append((node, shlex.split(command), timeout))
        return 0, "", ""

    monkeypatch.setattr(runner.remote, "_rsync_file_v1", rsync)
    monkeypatch.setattr(runner.remote, "_run_control_command_v1", control)
    runner.stage_sources_v1(object(), profile, extra_source_relatives=extra_sources)
    bundle_name = (f"{profile.profile_id}-sources.tar.gz" if extra_sources
                   else "d12-native-inventory-sources.tar.gz")
    destination = f"{runtime}/{runner.remote.RESULTS_RELATIVE.as_posix()}/{bundle_name}"
    assert len(uploaded) == 2
    assert uploaded[0][1] == destination
    assert uploaded[1] == (binary, binary_remote)
    assert archived == payloads
    assert authority_relative in archived
    assert {
        "o2o_dps/offline_route_baseline_program_v1.py",
        "o2o_dps/upper_kara_incantagos_v4_cat_binding_v1.py",
        "o2o_dps/upper_kara_imported_incumbent_program_v1.py",
        "o2o_dps/contra260817_incantagos_v4_reactive_session_v1.py",
    } <= archived.keys()
    assert controls == [(runner.remote.NODES[0], ["tar", "-xzf", destination, "-C", runtime], 60)]


@pytest.mark.parametrize("proof", ({"technical_invalid_lane_count": 1}, {}))
def test_invalid_or_missing_smoke_proof_blocks_all_heavy_execution(tmp_path, monkeypatch, proof):
    _mock_prepare(tmp_path, monkeypatch, proof=proof)
    monkeypatch.setattr(runner.compact, "_execute_remote_phase_v1",
        lambda *args, **kwargs: pytest.fail("invalid smoke launched heavy baseline work"))
    with pytest.raises(ValueError, match="technical invalid"):
        runner.execute_v1(object(), resume=True)


def test_prepare_only_never_executes_baseline_shards(tmp_path, monkeypatch):
    _mock_prepare(tmp_path, monkeypatch)
    monkeypatch.setattr(runner.compact, "_execute_remote_phase_v1",
        lambda *args, **kwargs: pytest.fail("prepare-only launched baseline shards"))
    result = runner.execute_v1(object(), resume=False, prepare_only=True)
    assert result == {"status": "D12_NATIVE_INVENTORY_PREPARED", "smoke": {"technical_invalid_lane_count": 0}}


def test_execute_runs_only_fixed_selection_and_compact_comparison_without_reselection(tmp_path, monkeypatch):
    results, old = _install_controls(tmp_path, monkeypatch)
    authority = _authority()
    runner.d12._write(results / D12_ITEM_BASELINE_PROFILE.authority_filename, authority)
    prepared = {"coverage": {"native_inventory": True},
        "smoke": {"technical_invalid_lane_count": 0}, "authority": authority}
    monkeypatch.setattr(runner, "prepare_v1", lambda _scheduler: prepared)
    calls = []
    summary = {"runtime_summary": {"technical_invalid_lane_count": 0},
        "coordinator_phase_wall_seconds": 12.0,
        "full_output_remote_path": "/server/full-source-output.json"}
    comparison = {"frozen_candidate_id": NOMINEE, "nominee_reselection_allowed": False,
        "paired_seed_count": 512, "primary_retention_promotion_decision": "PROMOTED"}

    def execute(scheduler, plan, **kwargs):
        calls.append((plan, kwargs))
        assert plan.profile_id == D12_ITEM_BASELINE_PROFILE.profile_id
        assert plan.phase == runner.remote.SELECTION
        assert plan.seed_count == 512 and plan.lane_count == 4
        assert kwargs["resume"] is True and kwargs["selection_sha256"] is None
        assert kwargs["authority"] is authority
        return deepcopy(summary)

    def invoke(scheduler, module, function):
        assert len(calls) == 1
        assert (module, function) == (MODULE, "reduce_comparison_on_node_v1")
        return deepcopy(comparison)

    monkeypatch.setattr(runner.compact, "_execute_remote_phase_v1", execute)
    monkeypatch.setattr(runner, "_invoke", invoke)
    result = runner.execute_v1(object(), resume=True)
    assert len(calls) == 1
    assert result["status"] == "D12_NATIVE_INVENTORY_FIXED_COMPARISONS_COMPLETE"
    assert result["frozen_candidate_id"] == NOMINEE
    assert result["nominee_reselection_allowed"] is False
    assert result["comparison"] == comparison
    assert runner.d12._read(results / runner.COMPARISON_FILENAME) == comparison
    assert runner.d12._read(results / runner.PROGRESS_FILENAME) == result
    assert runner.d12._read(runner.compact._summary_path_v1(
        results / D12_ITEM_BASELINE_PROFILE.selection_output_filename)) == summary
    assert not (results / D12_ITEM_BASELINE_PROFILE.selection_output_filename).exists()
    assert {name: (results / name).read_bytes() for name in old} == old


@pytest.mark.parametrize("nominee", (NOMINEE, "changed-nominee"))
def test_remote_comparison_reads_only_fixed_remote_receipts_and_rejects_new_nominee(monkeypatch, nominee):
    reads, writes = [], []
    heldout, baseline = {"heldout_receipt": {"frozen": "confirmation"}}, {"selection_receipt": {"frozen": "sources"}}

    def read(path):
        reads.append(path.name)
        if path.name == D12_RERANK_PROFILE.heldout_output_filename:
            return heldout
        assert path.name == D12_ITEM_BASELINE_PROFILE.selection_output_filename
        return baseline

    def compare(actual_heldout, actual_baseline):
        assert actual_heldout is heldout["heldout_receipt"]
        assert actual_baseline is baseline["selection_receipt"]
        return {"frozen_candidate_id": nominee, "nominee_reselection_allowed": False}

    monkeypatch.setattr(runner.d12, "_read", read)
    monkeypatch.setattr(runner.d12, "_write", lambda path, value: writes.append((path.name, deepcopy(value))))
    monkeypatch.setattr(runner.d12, "compare_frozen_sources_v1", compare)
    if nominee != NOMINEE:
        with pytest.raises(ValueError, match="exact original D12 nominee"):
            runner.reduce_comparison_on_node_v1()
        assert writes == []
    else:
        result = runner.reduce_comparison_on_node_v1()
        assert result["frozen_candidate_id"] == NOMINEE
        assert result["nominee_reselection_allowed"] is False
        assert result["confirmation_seeds_reused_for_baseline_repair_not_policy_search"] is True
        assert result["old_source_comparison_preserved"] is True
        assert result["cat_item_readiness_source"] == "CURRENT_NATIVE_AVAILABLE_ACTIONS"
        assert writes == [(runner.COMPARISON_FILENAME, result)]
    assert reads == [D12_RERANK_PROFILE.heldout_output_filename,
                     D12_ITEM_BASELINE_PROFILE.selection_output_filename]


@pytest.mark.parametrize("status_result", ("ok", "ssh-255", "timeout"))
def test_status_is_one_finite_rpc_without_retry_or_progress_mutation(tmp_path, monkeypatch, capsys, status_result):
    results, old = _install_controls(tmp_path, monkeypatch)
    own_progress = {"status": "D12_NATIVE_INVENTORY_FIXED_BASELINES_STARTED", "frozen_candidate_id": NOMINEE}
    runner.d12._write(results / runner.PROGRESS_FILENAME, own_progress)
    calls = []

    def run_on(node, command, **kwargs):
        calls.append((node, command, kwargs))
        assert "status_on_node_v1" in command
        if status_result == "timeout":
            raise subprocess.TimeoutExpired(command, kwargs["timeout"])
        if status_result == "ssh-255":
            return 255, "", "connection closed"
        return 0, '{"completed_shards": 17}\n', ""

    monkeypatch.setitem(sys.modules, "scheduler", SimpleNamespace(run_on=run_on))
    monkeypatch.setattr(sys, "argv", ["d12_items", "--status"])
    monkeypatch.setattr(runner.remote, "_run_control_command_v1",
        lambda *args, **kwargs: pytest.fail("read-only status used infinite execution retry"))
    monkeypatch.setattr(runner, "execute_v1",
        lambda *args, **kwargs: pytest.fail("status started experiment execution"))
    if status_result == "ok":
        assert runner.main() == 0
        assert capsys.readouterr().out.strip() == '{"completed_shards": 17}'
    else:
        error_type = subprocess.TimeoutExpired if status_result == "timeout" else RuntimeError
        with pytest.raises(error_type):
            runner.main()
    assert len(calls) == 1
    assert calls[0][0] == runner.remote.NODES[0]
    assert calls[0][2] == {"timeout": 60, "check": False}
    assert runner.d12._read(results / runner.PROGRESS_FILENAME) == own_progress
    assert {name: (results / name).read_bytes() for name in old} == old


@pytest.mark.parametrize("prepare_only", (False, True))
def test_main_records_failure_only_in_own_comparison_progress(tmp_path, monkeypatch, prepare_only):
    results, old = _install_controls(tmp_path, monkeypatch)
    initial = {"status": "D12_NATIVE_INVENTORY_FIXED_BASELINES_STARTED",
        "frozen_candidate_id": NOMINEE, "nominee_reselection_allowed": False}
    own_path = results / runner.PROGRESS_FILENAME
    runner.d12._write(own_path, initial)
    monkeypatch.setitem(sys.modules, "scheduler", SimpleNamespace())
    monkeypatch.setattr(sys, "argv", ["d12_items", "--prepare-only" if prepare_only else "--resume"])

    def fail(scheduler, *, resume, prepare_only):
        raise RuntimeError("mock native baseline failure")

    monkeypatch.setattr(runner, "execute_v1", fail)
    with pytest.raises(RuntimeError, match="mock native baseline failure"):
        runner.main()
    actual = runner.d12._read(own_path)
    if prepare_only:
        assert actual == initial
    else:
        assert actual == {**initial, "status": "D12_NATIVE_INVENTORY_COMPARISON_FAILED",
            "error": "mock native baseline failure"}
    assert {name: (results / name).read_bytes() for name in old} == old
