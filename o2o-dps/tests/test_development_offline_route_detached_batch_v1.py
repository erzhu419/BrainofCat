"""Detached node batches survive the actual SSH launcher lifecycle."""

from __future__ import annotations

import os
from pathlib import Path
import shlex
import subprocess
import time

import pytest

from o2o_dps.offline_route_campaign_profile_v1 import D12_GENERATION_PROFILES
from o2o_dps.offline_route_d6_selection_v1 import SELECTION
from scripts import development_offline_route_d6_remote_v1 as remote


def _linux_path(path: Path) -> str:
    absolute = path.resolve().as_posix()
    if os.name == "nt":
        return f"/mnt/{path.resolve().drive[0].lower()}{absolute[2:]}"
    return absolute


def _shell(command: str) -> subprocess.CompletedProcess:
    return subprocess.run(
        ["bash", "-s"], input=(command + "\n").encode(), capture_output=True, timeout=15
    )


def _local_batch(tmp_path, monkeypatch):
    runtime = tmp_path / "runtime"
    monkeypatch.setattr(remote, "RUNTIME", _linux_path(runtime))
    plan = remote.campaign_plans_v1(D12_GENERATION_PROFILES[2])[SELECTION]
    spec = remote.build_seed_shard_specs_v1(plan)[0]
    result_dir = runtime / "results/offline-wave-policy-v1" / plan.expansion_id
    result_dir.mkdir(parents=True)
    return plan, spec, result_dir


def _write_batch_script(result_dir: Path, node: str, command: str) -> str:
    script = result_dir / f"{node}.batch.sh"
    script.write_text(command + "\n", encoding="utf-8")
    return _linux_path(script)


def _status(plan, spec) -> str:
    result = _shell(remote._build_detached_node_status_v1(plan, spec.node, (spec,)))
    assert result.returncode == 0, result.stderr
    return result.stdout.decode().strip()


def _wait_status(plan, spec, expected: str, *, timeout=12) -> str:
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        status = _status(plan, spec)
        if status == expected:
            return status
        time.sleep(0.03)
    raise AssertionError(f"expected {expected!r}; last node status was {status!r}")


@pytest.mark.skipif(os.name == "nt", reason="run Linux launcher lifecycle cases via WSL Python")
def test_detached_batch_survives_launcher_exit_and_duplicate_launch(tmp_path, monkeypatch):
    plan, spec, result_dir = _local_batch(tmp_path, monkeypatch)
    calls, started, release = (tmp_path / name for name in ("calls", "started", "release"))
    output = result_dir / f"{spec.job_id}.json"
    worker = (
        "import json,pathlib,sys,time; "
        "calls,started,release,output=map(pathlib.Path,sys.argv[1:]); "
        "calls.open('a').write('called\\n'); started.touch(); "
        "deadline=time.monotonic()+12; "
        "exec('while not release.exists() and time.monotonic()<deadline:\\n time.sleep(0.01)'); "
        "assert release.exists(),'worker not released'; "
        "output.write_text(json.dumps({'complete':True}))"
    )
    command = shlex.join(
        ["python3", "-c", worker, *map(_linux_path, (calls, started, release, output))]
    )
    script = _write_batch_script(result_dir, spec.node, command)
    launch = remote._build_detached_node_launch_v1(plan, spec.node, script)
    first = _shell(launch)
    assert first.returncode == 0, first.stderr
    # The SSH/launcher shell is already gone, while its actual worker survives.
    deadline = time.monotonic() + 12
    try:
        while not started.exists() and time.monotonic() < deadline:
            time.sleep(0.03)
        assert started.exists(), first.stdout + first.stderr
        assert _status(plan, spec) == "RUNNING"
        second = _shell(launch)
        assert second.returncode == 0, second.stderr
        assert _status(plan, spec) == "RUNNING"
        assert calls.read_text().splitlines() == ["called"]
        assert not output.exists()
    finally:
        release.touch()
    assert _wait_status(plan, spec, "COMPLETE") == "COMPLETE"
    assert calls.read_text().splitlines() == ["called"]


@pytest.mark.parametrize("native_rc", [7, 255])
@pytest.mark.skipif(os.name == "nt", reason="run Linux launcher lifecycle cases via WSL Python")
def test_detached_batch_publishes_real_failure_and_explicit_resume(tmp_path, monkeypatch, native_rc):
    plan, spec, result_dir = _local_batch(tmp_path, monkeypatch)
    failing = "printf 'mock native failure\\n' >&2; exit " + str(native_rc)
    script = _write_batch_script(result_dir, spec.node, failing)
    launch = remote._build_detached_node_launch_v1(plan, spec.node, script)
    result = _shell(launch)
    assert result.returncode == 0, result.stderr
    assert _wait_status(plan, spec, f"DONE {native_rc}") == f"DONE {native_rc}"

    # A later explicit retry starts under the same node lock, replacing the old
    # failure receipt, rather than treating that stale receipt as the new run.
    _write_batch_script(result_dir, spec.node, "exit 0")
    retried = _shell(remote._build_detached_node_launch_v1(plan, spec.node, script))
    assert retried.returncode == 0, retried.stderr
    assert _wait_status(plan, spec, "DONE 0") == "DONE 0"


@pytest.mark.parametrize("failure", ["ssh-255", "launch-timeout"])
def test_short_control_rpc_retries_only_transport_failure(monkeypatch, failure):
    calls, sleeps = [], []
    monkeypatch.setattr(remote.time, "sleep", sleeps.append)

    class Scheduler:
        def run_on(self, node, command, **kwargs):
            calls.append((node, command, kwargs))
            if len(calls) == 1:
                if failure == "launch-timeout":
                    raise subprocess.TimeoutExpired(command, kwargs["timeout"])
                return 255, "", "Connection closed by remote host"
            return 0, "RUNNING\n", ""

    result = remote._run_control_command_v1(Scheduler(), "node003", "short poll", timeout=30)
    assert result == (0, "RUNNING\n", "")
    assert len(calls) == 2
    assert all(call[2] == {"timeout": 30, "check": False} for call in calls)
    assert sleeps == [15]


def test_short_control_rpc_does_not_retry_real_nonzero_command(monkeypatch):
    calls = []
    monkeypatch.setattr(remote.time, "sleep", lambda _delay: pytest.fail("native failure retried"))

    class Scheduler:
        def run_on(self, node, command, **kwargs):
            calls.append(command)
            return 7, "", "actual failed control command"

    assert remote._run_control_command_v1(Scheduler(), "node001", "control", timeout=30) == (
        7, "", "actual failed control command"
    )
    assert calls == ["control"]


def _fake_batch_helpers(monkeypatch):
    monkeypatch.setattr(remote, "build_node_batch_command_v1", lambda *args, **kwargs: "native batch")
    monkeypatch.setattr(remote, "_build_detached_node_launch_v1", lambda *args, **kwargs: "LAUNCH")
    monkeypatch.setattr(remote, "_build_detached_node_status_v1", lambda *args, **kwargs: "STATUS")
    monkeypatch.setattr(remote, "_stage_node_batch_script_v1", lambda *args, **kwargs: "/node.batch.sh")
    plan = remote.campaign_plans_v1(D12_GENERATION_PROFILES[2])[SELECTION]
    return plan, remote.build_seed_shard_specs_v1(plan)[0]


def test_node_batch_recovers_lost_launch_and_disconnected_poll(monkeypatch):
    plan, spec = _fake_batch_helpers(monkeypatch)
    calls, sleeps = [], []
    statuses = iter([
        (0, "INTERRUPTED\n", ""),
        (255, "", "SSH poll disconnected"),
        (0, "RUNNING\n", ""),
        (0, "COMPLETE\n", ""),
    ])
    monkeypatch.setattr(remote.time, "sleep", sleeps.append)

    class Scheduler:
        def run_on(self, node, command, **kwargs):
            calls.append(command)
            if command == "STATUS":
                return next(statuses)
            assert command == "LAUNCH"
            if calls.count("LAUNCH") == 1:
                # The detached launch may already have succeeded remotely.
                raise subprocess.TimeoutExpired(command, kwargs["timeout"])
            return 0, "RUNNING\n", ""

    remote._run_node_batch_v1(
        Scheduler(), plan, spec.node, (spec,),
        authority_sha256="a" * 64, selection_receipt_sha256=None,
    )
    assert calls.count("LAUNCH") == 2
    assert calls.count("STATUS") == 4
    assert sleeps.count(15) >= 2


def test_native_255_exit_receipt_is_not_ssh_transport_retry(monkeypatch):
    plan, spec = _fake_batch_helpers(monkeypatch)
    statuses = iter([(0, "INTERRUPTED\n", ""), (0, "DONE 255\n", "")])
    calls = []
    monkeypatch.setattr(remote.time, "sleep", lambda _delay: None)

    class Scheduler:
        def run_on(self, node, command, **kwargs):
            calls.append(command)
            if command == "STATUS":
                return next(statuses)
            if command == "LAUNCH":
                return 0, "STARTED\n", ""
            return 0, "mock native exit 255\n", ""

    with pytest.raises(RuntimeError, match="255"):
        remote._run_node_batch_v1(
            Scheduler(), plan, spec.node, (spec,),
            authority_sha256="a" * 64, selection_receipt_sha256=None,
        )
    assert calls.count("LAUNCH") == 1
    assert calls.count("STATUS") == 2


def test_completed_node_batch_reuses_outputs_without_launch(monkeypatch):
    plan, spec = _fake_batch_helpers(monkeypatch)
    monkeypatch.setattr(remote, "_stage_node_batch_script_v1", lambda *args, **kwargs: pytest.fail("completed batch was restaged"))
    calls = []

    class Scheduler:
        def run_on(self, node, command, **kwargs):
            calls.append(command)
            assert command == "STATUS"
            return 0, "COMPLETE\n", ""

    remote._run_node_batch_v1(
        Scheduler(), plan, spec.node, (spec,),
        authority_sha256="a" * 64, selection_receipt_sha256=None,
    )
    assert calls == ["STATUS"]


def test_running_node_batch_attaches_without_overwriting_script(monkeypatch):
    plan, spec = _fake_batch_helpers(monkeypatch)
    monkeypatch.setattr(remote, "_stage_node_batch_script_v1", lambda *args, **kwargs: pytest.fail("running batch script was overwritten"))
    statuses = iter(["RUNNING\n", "COMPLETE\n"])
    calls = []

    class Scheduler:
        def run_on(self, node, command, **kwargs):
            calls.append(command)
            assert command == "STATUS"
            return 0, next(statuses), ""

    remote._run_node_batch_v1(
        Scheduler(), plan, spec.node, (spec,),
        authority_sha256="a" * 64, selection_receipt_sha256=None,
    )
    assert calls == ["STATUS", "STATUS"]


def test_large_batch_is_staged_as_script_not_expanded_in_ssh_argv(tmp_path, monkeypatch):
    plan, spec, _result_dir = _local_batch(tmp_path, monkeypatch)
    monkeypatch.setattr(remote, "ROOT", tmp_path)
    body = "printf '%s\\n' " + shlex.quote("native paired seed payload " * 10000)
    assert len(body.encode("utf-8")) > 128 * 1024
    monkeypatch.setattr(remote, "build_node_batch_command_v1", lambda *args, **kwargs: body)
    monkeypatch.setattr(remote, "_build_detached_node_status_v1", lambda *args, **kwargs: "STATUS")
    staged, commands = [], []
    statuses = iter(["INTERRUPTED\n", "DONE 0\n"])

    def stage_file(scheduler, source, destination):
        staged.append((Path(source).read_text(encoding="utf-8"), destination))

    monkeypatch.setattr(remote, "_rsync_file_v1", stage_file)

    class Scheduler:
        def run_on(self, node, command, **kwargs):
            commands.append(command)
            if command == "STATUS":
                return 0, next(statuses), ""
            assert len(command.encode("utf-8")) < 4096
            assert body not in command
            assert f"{spec.node}.batch.sh" in command
            return 0, "STARTED\n", ""

    remote._run_node_batch_v1(
        Scheduler(), plan, spec.node, (spec,),
        authority_sha256="a" * 64, selection_receipt_sha256=None,
    )
    assert len(staged) == 1
    assert staged[0][0] == body + "\n"
    assert staged[0][1] == f"{plan.remote_result_dir}/{spec.node}.batch.sh"
    assert commands.count("STATUS") == 2
    assert len(commands) == 3
