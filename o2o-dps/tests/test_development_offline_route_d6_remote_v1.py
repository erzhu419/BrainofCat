from __future__ import annotations

from copy import deepcopy
import json
import os
from pathlib import Path
import shlex
import subprocess
import time

import pytest

import scripts.development_offline_route_d6_remote_v1 as remote
from o2o_dps.offline_route_d6_selection_v1 import (
    FIXED_HORIZON,
    HELDOUT,
    ROW_SCHEMA,
    SELECTION,
    build_d6_two_wave_selection_contract_v1,
)
from o2o_dps.offline_route_execution_phenotype_v1 import SCHEMA as PHENOTYPE_SCHEMA
from o2o_dps.offline_route_campaign_profile_v1 import (
    D12_GENERATION_PROFILES,
    D12_RERANK_PROFILE,
)
from o2o_dps.offline_wave_d6_candidate_panel_v1 import (
    build_d6_single_wave_candidate_panel_v1,
)
from o2o_dps.offline_wave_policy_v1 import LANE_GCD, LANE_OFF_GCD, LANE_QUEUE
from o2o_dps.offline_wave_searched_program_v1 import (
    SearchedWaveGapBehaviorV1,
    SearchedWaveProgramV1,
    SearchedWaveStepKindV1,
    SearchedWaveStepV1,
    SearchedWaveTargetKindV1,
    SearchedWaveTargetV1,
)
from o2o_dps.sim_bridge import ActionRef


AUTHORITY_SHA = "a" * 64
SELECTION_SHA = "b" * 64


def _action(index: int, at_ms: int, key: str, spell_id: int, lane: str):
    return SearchedWaveStepV1(
        step_id=f"step-{index}",
        kind=SearchedWaveStepKindV1.ACTION,
        at_or_after_ms=at_ms,
        max_lateness_ms=500,
        proposal_source="test-guide",
        action_key=key,
        action_ref=ActionRef(spell_id=spell_id),
        lane=lane,
        target=SearchedWaveTargetV1(SearchedWaveTargetKindV1.CURRENT),
    )


def _parent() -> SearchedWaveProgramV1:
    return SearchedWaveProgramV1(
        program_id="wave70-guide",
        parent_program_id=None,
        source_refs=("stage5-wave70",),
        applied_edit_ids=(),
        gap_behavior=SearchedWaveGapBehaviorV1.TAIL_FILL_UNTIL_STEP,
        steps=(
            _action(0, 700, "warrior.charge", 11578, LANE_GCD),
            _action(1, 2_000, "warrior.bloodrage", 2687, LANE_OFF_GCD),
            _action(2, 3_400, "warrior.bloodthirst", 23894, LANE_GCD),
            _action(3, 5_000, "warrior.heroic_strike", 25286, LANE_QUEUE),
            _action(4, 5_800, "warrior.execute", 20662, LANE_GCD),
        ),
        tail_gcd_priority=(
            "warrior.execute",
            "warrior.bloodthirst",
            "warrior.whirlwind",
        ),
        tail_queue_priority=("warrior.heroic_strike", "warrior.cleave"),
        tail_off_gcd_once=("warrior.bloodrage", "item.kiss_of_the_spider"),
    )


@pytest.fixture(scope="module")
def authority():
    parent = _parent()
    panel = build_d6_single_wave_candidate_panel_v1(parent, horizon_ms=6_109)
    contract = build_d6_two_wave_selection_contract_v1(
        campaign_id=remote.SELECTION_PLAN.campaign_id,
        predecessor_wave_id="wave69",
        successor_wave_id="wave70",
        route_cooldown_schedule_id="kots-wave69-frozen",
        retention_candidate={
            "candidate_id": "d5-retention-wave70",
            "behavior_key": parent.behavior_key(),
            "program": parent.to_dict(),
        },
        candidate_panel=panel,
        selection_seed_pairs=remote.SELECTION_PLAN.seed_pairs,
        heldout_seed_pairs=remote.HELDOUT_PLAN.seed_pairs,
        gate_gap_ms=10_375,
        successor_horizon_ms=6_109,
    )
    return remote.build_campaign_authority_v1(
        selection_contract=contract,
        native_route_case={
            "schema": "test-native-route/v1",
            "native_execution_ready": True,
        },
    )


def test_one_seed_per_shard_is_balanced_over_all_six_nodes():
    selection = remote.build_seed_shard_specs_v1(remote.SELECTION_PLAN)
    heldout = remote.build_seed_shard_specs_v1(remote.HELDOUT_PLAN)

    assert len(selection) == 12
    assert len(heldout) == 48
    assert all(spec.teammate_seed - spec.simulator_seed == 100_000 for spec in (*selection, *heldout))
    assert len({spec.seed_pair for spec in selection}) == len(selection)
    assert len({spec.seed_pair for spec in heldout}) == len(heldout)
    assert {node: sum(spec.node == node for spec in selection) for node in remote.NODES} == {
        node: 2 for node in remote.NODES
    }
    assert {node: sum(spec.node == node for spec in heldout) for node in remote.NODES} == {
        node: 8 for node in remote.NODES
    }


def test_plan_freezes_256_plus_retention_and_separate_heldout():
    plan = remote.plan_receipt_v1((SELECTION, HELDOUT))
    assert plan["candidate_counts"] == {
        "searched": 256,
        "retention": 1,
        "selection_total": 257,
        "heldout_total": 2,
    }
    assert plan["selection_and_heldout_seed_components_disjoint"] is True
    assert plan["candidate_authority_cached_once_per_node"] is True
    assert plan["candidate_authority_embedded_in_seed_shard"] is False
    assert plan["candidate_generation_inside_seed_shard"] is False
    assert plan["heldout_can_reselect"] is False
    assert plan["phase_plans"][SELECTION]["lane_workers_per_seed_process"] == 96
    assert plan["phase_plans"][SELECTION]["maximum_concurrent_seed_processes_per_node"] == 1
    assert plan["phase_plans"][HELDOUT]["lane_count_per_seed"] == 2


def test_authority_requires_exact_panel_cohorts_and_execution_ready_case(authority):
    assert remote.validate_campaign_authority_v1(authority) == authority

    wrong_count = deepcopy(authority)
    wrong_count["selection_contract"]["candidate_manifests"].pop()
    with pytest.raises(ValueError, match="manifest count"):
        remote.validate_campaign_authority_v1(wrong_count)

    wrong_cohort = deepcopy(authority)
    wrong_cohort["selection_contract"]["paired_seed_cohorts"][SELECTION][0][
        "simulator_seed"
    ] += 1
    with pytest.raises(ValueError, match="cohorts drifted"):
        remote.validate_campaign_authority_v1(wrong_cohort)

    preview = deepcopy(authority)
    preview["native_route_case"]["native_execution_ready"] = False
    with pytest.raises(ValueError, match="execution-ready"):
        remote.validate_campaign_authority_v1(preview)


def test_seed_runner_reads_node_cache_and_never_generates_or_embeds_panel():
    selection_spec = remote.build_seed_shard_specs_v1(remote.SELECTION_PLAN)[0]
    argv = remote.build_seed_runner_argv_v1(
        remote.SELECTION_PLAN,
        selection_spec,
        authority_sha256=AUTHORITY_SHA,
        selection_receipt_sha256=None,
    )
    assert argv[argv.index("--campaign-authority") + 1] == remote._node_cache_path_v1(AUTHORITY_SHA)
    assert argv[argv.index("--simulator-seed") + 1] == str(selection_spec.simulator_seed)
    assert argv[argv.index("--teammate-seed") + 1] == str(selection_spec.teammate_seed)
    assert argv[argv.index("--expected-lane-count") + 1] == "257"
    assert argv[argv.index("--lane-workers") + 1] == "96"
    assert "--compact-output-only" in argv
    assert "--candidate-panel" not in argv
    assert "--generate-candidates" not in argv
    assert "--selection-output" not in argv

    heldout_spec = remote.build_seed_shard_specs_v1(remote.HELDOUT_PLAN)[0]
    with pytest.raises(ValueError, match="frozen selection"):
        remote.build_seed_runner_argv_v1(
            remote.HELDOUT_PLAN,
            heldout_spec,
            authority_sha256=AUTHORITY_SHA,
            selection_receipt_sha256=None,
        )
    heldout_argv = remote.build_seed_runner_argv_v1(
        remote.HELDOUT_PLAN,
        heldout_spec,
        authority_sha256=AUTHORITY_SHA,
        selection_receipt_sha256=SELECTION_SHA,
    )
    assert heldout_argv[heldout_argv.index("--expected-lane-count") + 1] == "2"
    assert heldout_argv[heldout_argv.index("--selection-output-sha256") + 1] == SELECTION_SHA


def test_node_batch_installs_cache_once_and_bounds_candidate_processes():
    selection_specs = tuple(
        spec
        for spec in remote.build_seed_shard_specs_v1(remote.SELECTION_PLAN)
        if spec.node == remote.NODES[0]
    )
    command = remote.build_node_batch_command_v1(
        remote.SELECTION_PLAN,
        selection_specs,
        authority_sha256=AUTHORITY_SHA,
        selection_receipt_sha256=None,
    )
    assert len(selection_specs) == 2
    assert command.count("shared authority digest mismatch") == 1
    assert command.count("--campaign-authority ") == 2
    assert command.count("--lane-workers 96") == 2
    assert " & pids=\"$pids $!\"" not in command
    assert command.count("|| status=1; fi") == 2

    heldout_specs = tuple(
        spec
        for spec in remote.build_seed_shard_specs_v1(remote.HELDOUT_PLAN)
        if spec.node == remote.NODES[0]
    )
    heldout_command = remote.build_node_batch_command_v1(
        remote.HELDOUT_PLAN,
        heldout_specs,
        authority_sha256=AUTHORITY_SHA,
        selection_receipt_sha256=SELECTION_SHA,
    )
    assert heldout_command.count("shared authority digest mismatch") == 1
    assert heldout_command.count(" & pids=\"$pids $!\"") == 8
    assert heldout_command.count("--lane-workers 2") == 8


def _local_bash_path(path: Path) -> str:
    absolute = path.resolve().as_posix()
    if os.name == "nt":
        return f"/mnt/{path.resolve().drive[0].lower()}{absolute[2:]}"
    return absolute


@pytest.mark.parametrize(
    ("profile", "phase"),
    [(D12_GENERATION_PROFILES[0], SELECTION), (D12_RERANK_PROFILE, HELDOUT)],
    ids=["serial-d12-generation", "parallel-d12-heldout"],
)
def test_replayed_node_batch_executes_seed_once_and_preserves_failure(
    tmp_path, monkeypatch, profile, phase
):
    """An overlapping SSH replay must not share an active .tmp writer."""
    shell = (
        ["wsl", "-d", "Ubuntu-22.04", "--", "bash", "-s"]
        if os.name == "nt"
        else ["bash", "-s"]
    )
    monkeypatch.setattr(remote, "RUNTIME", _local_bash_path(tmp_path / "runtime"))
    plan = remote.campaign_plans_v1(profile)[phase]
    spec = remote.build_seed_shard_specs_v1(plan)[0]
    result_dir = tmp_path / "runtime/results/offline-wave-policy-v1" / plan.expansion_id
    started = tmp_path / "started"
    release = tmp_path / "release"
    failed = tmp_path / "failed"
    calls = tmp_path / "calls"
    batches = tmp_path / "batches"
    runner = (
        "import json, pathlib, sys, time; "
        "calls, started, release, failed = map(pathlib.Path, sys.argv[1:]); "
        "calls.open('a').write('called\\n'); started.touch(); "
        "exec('while not release.exists():\\n time.sleep(0.01)'); "
        "print(json.dumps({'complete': not failed.exists()})); "
        "sys.stderr.write('mock native failure\\n' if failed.exists() else ''); "
        "sys.exit(7 if failed.exists() else 0)"
    )
    monkeypatch.setattr(
        remote,
        "build_node_cache_command_v1",
        lambda *args, **kwargs: (
            f"mkdir -p {shlex.quote(_local_bash_path(result_dir))}; "
            f"printf 'started\\n' >> {shlex.quote(_local_bash_path(batches))}"
        ),
    )
    monkeypatch.setattr(
        remote,
        "build_seed_runner_argv_v1",
        lambda *args, **kwargs: [
            "python3", "-c", runner,
            *map(_local_bash_path, (calls, started, release, failed)),
        ],
    )
    command = remote.build_node_batch_command_v1(
        plan, (spec,), authority_sha256=AUTHORITY_SHA,
        selection_receipt_sha256=SELECTION_SHA if phase == HELDOUT else None,
    )
    def start_batch():
        process = subprocess.Popen(
            shell, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE
        )
        process.stdin.write((command + "\n").encode())
        process.stdin.close()
        process.stdin = None
        return process

    first = start_batch()
    second = None
    try:
        deadline = time.monotonic() + 20
        while not started.exists() and first.poll() is None and time.monotonic() < deadline:
            time.sleep(0.02)
        assert started.exists(), "generated batch failed before entering the mock runner"
        second = start_batch()
        while len(batches.read_text().splitlines()) < 2 and time.monotonic() < deadline:
            time.sleep(0.02)
        assert len(batches.read_text().splitlines()) == 2
        assert first.poll() is None
        release.touch()
        first_output = first.communicate(timeout=20)
        second_output = second.communicate(timeout=20)
        assert first.returncode == 0, first_output
        assert second.returncode == 0, second_output
    finally:
        release.touch()
        for process in (first, second):
            if process is not None and process.poll() is None:
                process.communicate(timeout=20)

    output = result_dir / f"{spec.job_id}.json"
    assert json.loads(output.read_text()) == {"complete": True}
    assert calls.read_text().splitlines() == ["called"]
    assert not Path(str(output) + ".tmp").exists()
    skipped = subprocess.run(shell, input=(command + "\n").encode(), capture_output=True, timeout=20)
    assert skipped.returncode == 0, skipped.stderr
    assert calls.read_text().splitlines() == ["called"]

    output.unlink()
    failed.touch()
    failure = subprocess.run(shell, input=(command + "\n").encode(), capture_output=True, timeout=20)
    assert failure.returncode != 0
    assert b"mock native failure" in failure.stdout + failure.stderr
    assert not output.exists()
    assert calls.read_text().splitlines() == ["called", "called"]
    failed.unlink()
    retried = subprocess.run(shell, input=(command + "\n").encode(), capture_output=True, timeout=20)
    assert retried.returncode == 0, retried.stderr
    assert json.loads(output.read_text()) == {"complete": True}
    assert calls.read_text().splitlines() == ["called", "called", "called"]


def _endpoint_rows(plan, spec, authority, frozen_id=None):
    manifests = authority["selection_contract"]["candidate_manifests"]
    if plan.phase == HELDOUT:
        allowed = {
            authority["selection_contract"]["retention_candidate_id"],
            frozen_id,
        }
        manifests = [row for row in manifests if row["candidate_id"] in allowed]
    return [
        {
            "schema": ROW_SCHEMA,
            "cohort": plan.phase,
            "candidate_id": manifest["candidate_id"],
            "behavior_key": manifest["behavior_key"],
            "simulator_seed": spec.simulator_seed,
            "teammate_seed": spec.teammate_seed,
            "technical_valid": True,
            "replay_status": "COMPLETE",
            "successor_cleared": False,
            "successor_residual_required_health_fraction": 0.2,
            "successor_focal_effective_damage": (
                101.0 if manifest["role"] == "SEARCHED" else 100.0
            ),
            "route_terminal": {"status": FIXED_HORIZON, "elapsed_ms": 31_000},
            "actual_predecessor_all_dead_ms": 14_516,
            "actual_gate_unlock_ms": 24_891,
            "invalid_row_deleted": False,
            "invalid_row_imputed": False,
        }
        for manifest in manifests
    ]


def _shard(plan, spec, authority, selection_sha=None, frozen_id=None):
    identity = remote._expected_shard_identity_v1(
        plan,
        spec,
        authority_sha256=AUTHORITY_SHA,
        selection_receipt_sha256=selection_sha,
        authority=authority,
    )
    rows = _endpoint_rows(plan, spec, authority, frozen_id=frozen_id)
    identity.update(
        {
            "endpoint_rows": rows,
            "runtime_summary": {
                "wall_seconds": 3.5,
                "lane_count": len(rows),
                "parallel_lane_workers": min(spec.lane_workers, len(rows)),
                "technical_valid_lane_count": len(rows),
                "technical_invalid_lane_count": 0,
            },
        }
    )
    return identity


def test_compact_shards_require_exact_identity_seed_and_candidate_lanes(authority):
    specs = remote.build_seed_shard_specs_v1(remote.SELECTION_PLAN)[:2]
    expected = {
        spec.job_id: remote._expected_shard_identity_v1(
            remote.SELECTION_PLAN,
            spec,
            authority_sha256=AUTHORITY_SHA,
            selection_receipt_sha256=None,
            authority=authority,
        )
        for spec in specs
    }
    results = {
        spec.job_id: _shard(remote.SELECTION_PLAN, spec, authority)
        for spec in specs
    }
    rows = remote._validated_shard_rows_v1(
        remote.SELECTION_PLAN,
        specs,
        results,
        expected_identities=expected,
        authority=authority,
        selection_output=None,
    )
    assert len(rows) == 2 * 257

    stale = deepcopy(results)
    stale[specs[0].job_id]["parallel_lane_workers"] = 64
    with pytest.raises(ValueError, match="stale shard identity"):
        remote._validated_shard_rows_v1(
            remote.SELECTION_PLAN,
            specs,
            stale,
            expected_identities=expected,
            authority=authority,
            selection_output=None,
        )

    bulky = deepcopy(results)
    bulky[specs[0].job_id]["campaign_authority"] = authority
    with pytest.raises(ValueError, match="bulky authority or traces"):
        remote._validated_shard_rows_v1(
            remote.SELECTION_PLAN,
            specs,
            bulky,
            expected_identities=expected,
            authority=authority,
            selection_output=None,
        )


def test_merger_validates_new_phenotypes_but_reads_legacy_d6_rows(authority):
    spec = remote.build_seed_shard_specs_v1(remote.SELECTION_PLAN)[0]
    expected = {
        spec.job_id: remote._expected_shard_identity_v1(
            remote.SELECTION_PLAN,
            spec,
            authority_sha256=AUTHORITY_SHA,
            selection_receipt_sha256=None,
            authority=authority,
        )
    }
    legacy = {spec.job_id: _shard(remote.SELECTION_PLAN, spec, authority)}
    # Existing D6 output is deliberately not backfilled or rejected.
    remote._validated_shard_rows_v1(
        remote.SELECTION_PLAN,
        (spec,),
        legacy,
        expected_identities=expected,
        authority=authority,
        selection_output=None,
    )

    current = deepcopy(legacy)
    for row in current[spec.job_id]["endpoint_rows"]:
        row["successor_execution_phenotype"] = {
            "schema": PHENOTYPE_SCHEMA,
            "status": "CAPTURED",
            "key": "c" * 64,
            "accepted_action_count": 0,
            "accepted_explicit_action_count": 0,
            "accepted_tail_action_count": 0,
            "accepted_other_action_count": 0,
        }
    remote._validated_shard_rows_v1(
        remote.SELECTION_PLAN,
        (spec,),
        current,
        expected_identities=expected,
        authority=authority,
        selection_output=None,
    )

    current[spec.job_id]["endpoint_rows"][0][
        "successor_execution_phenotype"
    ]["accepted_tail_action_count"] = 1
    with pytest.raises(ValueError, match="invalid execution phenotype"):
        remote._validated_shard_rows_v1(
            remote.SELECTION_PLAN,
            (spec,),
            current,
            expected_identities=expected,
            authority=authority,
            selection_output=None,
        )


def test_selection_then_heldout_merge_uses_separate_frozen_cohorts(authority):
    selection_specs = remote.build_seed_shard_specs_v1(remote.SELECTION_PLAN)
    selection_expected = {
        spec.job_id: remote._expected_shard_identity_v1(
            remote.SELECTION_PLAN,
            spec,
            authority_sha256=AUTHORITY_SHA,
            selection_receipt_sha256=None,
            authority=authority,
        )
        for spec in selection_specs
    }
    selection_results = {
        spec.job_id: _shard(remote.SELECTION_PLAN, spec, authority)
        for spec in selection_specs
    }
    selection_output = remote._merge_selection_v1(
        authority=authority,
        authority_sha256=AUTHORITY_SHA,
        specs=selection_specs,
        results=selection_results,
        expected_identities=selection_expected,
    )
    assert selection_output["status"] == "D6_SELECTION_COMPLETE"
    assert selection_output["selection_receipt"]["heldout_rows_consumed"] == 0
    frozen_id = selection_output["selection_receipt"]["frozen_candidate"][
        "candidate_id"
    ]

    heldout_specs = remote.build_seed_shard_specs_v1(remote.HELDOUT_PLAN)
    heldout_expected = {
        spec.job_id: remote._expected_shard_identity_v1(
            remote.HELDOUT_PLAN,
            spec,
            authority_sha256=AUTHORITY_SHA,
            selection_receipt_sha256=SELECTION_SHA,
            authority=authority,
        )
        for spec in heldout_specs
    }
    heldout_results = {
        spec.job_id: _shard(
            remote.HELDOUT_PLAN,
            spec,
            authority,
            selection_sha=SELECTION_SHA,
            frozen_id=frozen_id,
        )
        for spec in heldout_specs
    }
    heldout_output = remote._merge_heldout_v1(
        authority=authority,
        authority_sha256=AUTHORITY_SHA,
        selection_output=selection_output,
        selection_output_sha256=SELECTION_SHA,
        specs=heldout_specs,
        results=heldout_results,
        expected_identities=heldout_expected,
    )
    assert heldout_output["status"] == "D6_HELDOUT_COMPLETE_NO_RESELECTION"
    assert heldout_output["heldout_receipt"]["selection_reopened"] is False
    assert heldout_output["heldout_receipt"]["heldout_can_reselect"] is False


def test_retention_winner_has_no_distinct_heldout_candidate(authority):
    retention = next(
        row
        for row in authority["selection_contract"]["candidate_manifests"]
        if row["role"] == "RETENTION"
    )
    selection_output = {
        "schema": remote.SELECTION_OUTPUT_SCHEMA,
        "status": "D6_SELECTION_COMPLETE",
        "implementation_revision": remote.IMPLEMENTATION_REVISION,
        "campaign_id": remote.SELECTION_PLAN.campaign_id,
        "selection_receipt": {"frozen_candidate": deepcopy(retention)},
    }

    assert remote._selection_retained_baseline_v1(
        authority, selection_output
    ) is True


class _FakeScheduler:
    def __init__(self, result):
        self.result = result
        self.calls = []

    def run_on(self, node, command, **kwargs):
        self.calls.append((node, command, kwargs))
        return self.result


@pytest.mark.parametrize("returncode", (255, 23))
def test_rsync_falls_back_only_for_ssh_transport_failure(tmp_path, monkeypatch, returncode):
    source = tmp_path / "input.json"
    source.touch()
    routes = [["ssh", "-J", jump, "user@node001"] for jump in ("jtl110gpu", "jtl110gpu2")]
    calls = []

    class Scheduler:
        def _ssh_base_arg_variants(self, node):
            assert node == remote.NODES[0]
            return routes

    def upload(argv, **kwargs):
        calls.append(argv)
        if len(calls) == 1:
            raise remote.subprocess.CalledProcessError(returncode, argv)

    monkeypatch.setattr(remote.subprocess, "run", upload)
    if returncode == 255:
        remote._rsync_file_v1(Scheduler(), source, "/server/input.json")
        assert len(calls) == 2
        assert calls[1][calls[1].index("-e") + 1] == "ssh -J jtl110gpu2"
    else:
        with pytest.raises(remote.subprocess.CalledProcessError):
            remote._rsync_file_v1(Scheduler(), source, "/server/input.json")
        assert len(calls) == 1
    assert all(call[-1] == "user@node001:/server/input.json" for call in calls)


def test_rsync_waits_for_recovery_when_both_ssh_routes_fail(tmp_path, monkeypatch):
    source = tmp_path / "input.json"
    source.touch()
    calls = []
    waits = []

    class Scheduler:
        def _ssh_base_arg_variants(self, node):
            return [["ssh", "-J", jump, "user@node001"] for jump in ("jtl110gpu", "jtl110gpu2")]

    def upload(argv, **kwargs):
        calls.append(argv)
        if len(calls) <= 2:
            raise remote.subprocess.CalledProcessError(255, argv)

    monkeypatch.setattr(remote.subprocess, "run", upload)
    monkeypatch.setattr(remote.time, "sleep", waits.append)
    remote._rsync_file_v1(Scheduler(), source, "/server/input.json")
    assert len(calls) == 3
    assert waits == [15]


def test_resume_skips_only_exact_identity(authority):
    spec = remote.build_seed_shard_specs_v1(remote.SELECTION_PLAN)[0]
    expected = {
        spec.job_id: remote._expected_shard_identity_v1(
            remote.SELECTION_PLAN,
            spec,
            authority_sha256=AUTHORITY_SHA,
            selection_receipt_sha256=None,
            authority=authority,
        )
    }
    path = f"{remote.SELECTION_PLAN.remote_result_dir}/{spec.job_id}.json"
    output = json.dumps({"path": path, "identity": expected[spec.job_id]}) + "\n"
    scheduler = _FakeScheduler((0, output, ""))
    remote._resume_preflight_v1(
        scheduler, remote.SELECTION_PLAN, (spec,), expected
    )

    stale = deepcopy(expected[spec.job_id])
    stale["campaign_authority_sha256"] = "c" * 64
    scheduler = _FakeScheduler(
        (0, json.dumps({"path": path, "identity": stale}) + "\n", "")
    )
    with pytest.raises(RuntimeError, match="checkpoint identity mismatch"):
        remote._resume_preflight_v1(
            scheduler, remote.SELECTION_PLAN, (spec,), expected
        )
