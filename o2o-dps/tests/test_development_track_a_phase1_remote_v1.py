"""Scheduleurm contracts and a live worker/reducer on an isolated local stage."""
from __future__ import annotations

import json
import os
from pathlib import Path
import shlex
import shutil
import subprocess
import sys
import tarfile
from types import SimpleNamespace

import pytest

from o2o_dps.track_a_phase1_stats_v1 import _paired
from scripts import development_track_a_phase1_remote_v1 as runner
from scripts import development_track_a_phase1_worker_v1 as worker


def test_cis_resample_pairs_and_exact_two_sided_sign_omits_ties():
    assert _paired([21, 41, 61], [20, 40, 60]) == {
        "mean_delta": 1, "delta_pct": 2.5, "ci95": [1, 1], "wins": 3, "ties": 0,
        "losses": 0, "p_value": 0.25}
    paired = _paired([20, 40, 62], [20, 41, 60])
    assert paired["p_value"] == 1 and paired["ci95"] == [-1, 2]
    assert (paired["wins"], paired["ties"], paired["losses"]) == (1, 1, 1)
    assert _paired([0], [0])["delta_pct"] is None


def test_exact_canary_and_disjoint_fresh_grid_round_robin():
    plan = runner.Plan("a" * 64)
    canary, = runner.build_task_specs_v1(plan, canary=True)
    assert canary["signature"].endswith("/canary")
    assert f"--scenario-id S4 --seed {runner.CANARY_SEED} --lanes all" in canary["cmd"]
    nodes = ("node003", "node005")
    specs = runner.build_task_specs_v1(plan, nodes=nodes)
    assert len(specs) == len({t["signature"] for t in specs}) == 320
    found = set()
    for index, task in enumerate(specs):
        assert task["cpu"] == 1 and task["vram"] == 0 and task["env"]["GOMAXPROCS"] == "1"
        assert task["allowed_nodes"] == list(nodes) and task["preferred_node"] == nodes[index % 2]
        assert task["skip_launch_staging"] and "result_dir" not in task
        argv = shlex.split(task["cmd"])
        assert argv[argv.index("--bridge") + 1] == runner.remote.D6_BRIDGE_REMOTE
        assert argv[argv.index("--lanes") + 1] == "all"
        scenario, seed = argv[argv.index("--scenario-id") + 1], int(argv[argv.index("--seed") + 1])
        assert seed != runner.CANARY_SEED
        assert argv[-1].endswith(f"/{scenario}.{seed}.json")
        found.add((scenario, seed))
    assert found == {(s, k) for s in runner.SCENARIOS for k in range(plan.first_seed, plan.first_seed + 64)}


@pytest.mark.parametrize("selection", ["H2,H4,H5", "all", "none"])
def test_remote_probe_ablation_isolated_from_default_canary_and_results(selection, capsys, monkeypatch):
    default = runner.Plan("a" * 64)
    monkeypatch.setattr(runner, "source_sha256_v1", lambda: default.revision)
    monkeypatch.setattr(runner, "sources_v1", lambda: ())
    expected = runner.select_probes(selection)
    for operation in ("canary", "submit"):
        assert runner.main([operation, "--dry-run", "--probes", selection]) == 0
        plan = json.loads(capsys.readouterr().out)
        task = plan["example"]
        argv = shlex.split(task["cmd"])
        assert tuple(plan["probes"]) == expected
        assert argv[argv.index("--probes") + 1] == (",".join(expected) or "none")
        assert task["project"] == "BrainOfCat" and task["resource_family"] != default.family
        assert Path(argv[-1]).parent != default.shard_dir


@pytest.mark.parametrize("kwargs", [
    {"scenarios": ()}, {"scenarios": ("S4", "S4")}, {"scenarios": ("S3",)}, {"seeds": 0},
    {"first_seed": runner.CANARY_SEED - 1}, {"probes": ("H1", "H1")},
])
def test_rejects_ambiguous_or_overlapping_panel(kwargs):
    with pytest.raises(ValueError):
        runner.Plan("b" * 64, **kwargs)


def test_worker_rejects_unpinned_bridge_before_native_launch(tmp_path, monkeypatch):
    monkeypatch.setenv("GOMAXPROCS", "1")
    bad = tmp_path / "wrong-version"
    bad.write_text("exit 1")
    bad.chmod(0o755)
    with pytest.raises(ValueError, match="SHA-256"):
        worker.main(["--bridge", str(bad), "--output", str(tmp_path / "result.json"),
                     "--scenario-id", "S4", "--seed", "19"])


def test_invoke_accepts_only_marked_json_amid_slurm_motd():
    def run_on(node, command, **kwargs):
        assert node == "node001"
        assert "TRACK_A_JSON:" in shlex.split(command)[-1]
        return 0, 'GRES ...\nnode001 idle\nTRACK_A_JSON:{"status":"STAGED"}\nlogout\n', ""
    scheduler = SimpleNamespace(run_on=run_on)
    assert runner._invoke(scheduler, runner.Plan("a" * 64), "verify") == {"status": "STAGED"}


def test_invoke_missing_marker_reports_both_streams():
    scheduler = SimpleNamespace(run_on=lambda *a, **kw: (0, "GRES ...\n{}", "node warning"))
    with pytest.raises(RuntimeError, match="TRACK_A_JSON:.*GRES.*node warning"):
        runner._invoke(scheduler, runner.Plan("a" * 64), "verify")


@pytest.mark.parametrize("rc", [0, 1])
def test_ssh_upload_binary_stdin_retries_only_transport_errors(tmp_path, monkeypatch, rc):
    bundle = tmp_path / "sources.tar.gz"
    bundle.write_bytes(b"\x1f\x8b\x00\xff\n")
    calls, pauses = [], []
    scheduler = SimpleNamespace(_ssh_base_arg_variants=lambda node: (
        ["ssh", "-4", node], ["ssh", "-6", node]))
    def run(argv, **kwargs):
        calls.append(argv[1])
        assert argv[2] == "node001"
        assert argv[3] == "cat > '/stage dir/src.tmp' && mv '/stage dir/src.tmp' '/stage dir/src'"
        assert kwargs["input"] == bundle.read_bytes()
        if len(calls) == 1:
            raise subprocess.TimeoutExpired(argv, kwargs["timeout"])
        return subprocess.CompletedProcess(argv, 255 if len(calls) == 2 else rc, b"GRES ...", b"disk full")
    monkeypatch.setattr(subprocess, "run", run)
    monkeypatch.setattr(runner.remote, "_pause_after_transport_error_v1", pauses.append)
    if rc:
        with pytest.raises(RuntimeError, match="disk full"):
            runner._upload_file_ssh_v1(scheduler, bundle, "/stage dir/src")
    else:
        runner._upload_file_ssh_v1(scheduler, bundle, "/stage dir/src")
    assert calls == ["-4", "-6", "-4"] and pauses == ["node001"]


def test_submit_blocks_before_canary_then_dispatches_only_unfinished(monkeypatch):
    plan = runner.Plan("c" * 64, ("S4", "R1-B"), seeds=2, first_seed=101)
    calls, dispatched = [], []
    def submit(args):
        tasks = [json.loads(line) for line in Path(args.file).read_text().splitlines()]
        assert args.trusted and args.json
        calls.extend(tasks)
        print(json.dumps({"submitted": [{"id": f"t{i}"} for i in range(len(tasks))]}))
    scheduler = SimpleNamespace(
        probe_node=lambda node: {"alive": node in ("node002", "node004"),
                                 "free_cpu": 4, "free_ram_mb": 8192},
        load_state=lambda: {"tasks": [{"id": "active", "status": "running",
                                       "signature": f"{plan.family}/S4.102"}]},
        cmd_submit_jsonl=submit, cmd_dispatch=dispatched.append)
    state = {"canary_passed": False, "completed": ["S4.101"], "invalid": ["canary"]}
    monkeypatch.setattr(runner, "_invoke", lambda *_: state)
    with pytest.raises(ValueError, match="canary"):
        runner.submit_v1(scheduler, plan)
    assert not calls and not dispatched
    assert runner.submit_v1(scheduler, plan, canary=True)["submitted_count"] == 1
    assert calls[0]["signature"].endswith("/canary")
    state.update(canary_passed=True, completed=["canary", "S4.101"], invalid=[])
    assert runner.submit_v1(scheduler, plan)["submitted_count"] == 2
    assert [task["preferred_node"] for task in calls[1:]] == ["node002", "node004"]
    assert [task["signature"].split("/")[-1] for task in calls[1:]] == ["R1-B.101", "R1-B.102"]
    assert [d.dispatch_task_ids for d in dispatched] == [["t0"], ["t0", "t1"]]
    state["completed"] += ["R1-B.101", "R1-B.102"]
    assert runner.submit_v1(scheduler, plan)["submitted_count"] == 0
    assert len(dispatched) == 2


def test_live_v29_worker_resume_and_remote_reduction_on_minimal_stage(tmp_path, monkeypatch):
    """Copy only the allowlist. Keep the native executable in its original bin directory."""
    bridge = runner.remote.D6_BRIDGE_LOCAL
    monkeypatch.setattr(runner.remote, "RUNTIME", str(tmp_path))
    monkeypatch.setattr(runner.remote, "D6_BRIDGE_REMOTE", str(bridge))
    monkeypatch.setattr(runner.remote, "REMOTE_PYTHON", sys.executable)
    # Snapshot the controller source once. An edit in the developer tree while
    # the bridge is running must not invalidate this isolated deployment.
    local = tmp_path / "local"
    for name in runner.sources_v1():
        (local / name).parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(runner.ROOT / name, local / name)
    monkeypatch.setattr(runner, "ROOT", local)
    plan = runner.Plan(runner.source_sha256_v1(), ("S4",), seeds=1, first_seed=2917)
    def local_control(_node, command, **_kwargs):
        # The shared binary remains outside the stage. Substitute only its absolute path.
        cmd = shlex.split(command)
        if cmd[0] == "cd":
            src = cmd[1]
            cmd = cmd[3:]
            cmd[-1] = ("from scripts import development_offline_route_d6_remote_v1 as d6; "
                       f"d6.RUNTIME={str(tmp_path)!r}; d6.D6_BRIDGE_REMOTE={str(bridge)!r}; " + cmd[-1])
        else:
            src = tmp_path
        stdout = subprocess.check_output(cmd, cwd=src, text=True, env={**os.environ, "PYTHONPATH": ""})
        return 0, "GRES ...\nnode001 idle\n" + stdout, ""
    # Execute the actual stdin upload and rename under a local shell with a login banner.
    scheduler = SimpleNamespace(run_on=local_control, _ssh_base_arg_variants=lambda node: [
        ["sh", "-c", 'echo "GRES ..."; exec sh -c "$1"', node]])
    assert runner.stage_sources_v1(scheduler, plan)["bridge_sha256"] == worker.BRIDGE_SHA256
    with tarfile.open(plan.base / "sources.tar.gz") as archive:
        transferred = archive.getnames()
    monkeypatch.setattr(runner, "ROOT", Path(plan.base) / "src")
    assert set(p for p in transferred if not p.endswith(".py")) == set(runner.DATA)
    assert all(p.startswith(("scripts/", "o2o_dps/")) for p in transferred if p.endswith(".py"))
    def run(canary, *extra):
        task, = runner.build_task_specs_v1(plan, canary=canary)
        output = subprocess.check_output([*shlex.split(task["cmd"]), *extra], cwd=task["cwd"],
                                         text=True, env={**os.environ, "PYTHONPATH": ""})
        return json.loads(output)
    receipt = run(True)
    assert receipt["status"] == "COMPLETE"
    assert run(True)["status"] == "RESUMED"
    canary_row = worker.read_verified(Path(receipt["output"]), "S4", runner.CANARY_SEED)
    assert canary_row["probe_ids"] == ["H1", "H3"]
    assert runner.on_node_v1(plan, "canary")["canary_passed"] is True
    with pytest.raises(ValueError, match="Cannot reduce"):
        runner.on_node_v1(plan, "reduce")
    # A partial lane or ablation must never resume as an eight-lane production row.
    all_probes = run(False, "--lanes", "L7_probe_cat", "--probes", "all")
    worker.read_verified(Path(all_probes["output"]), "S4", plan.first_seed,
                         lanes=("L7_probe_cat",), probes=worker.PROBES)
    partial = run(False, "--lanes", "L7_probe_cat", "--probe-ablation", "H2,H4")
    worker.read_verified(Path(partial["output"]), "S4", plan.first_seed,
                         lanes=("L7_probe_cat",), probes=("H1", "H3", "H5"))
    assert runner.on_node_v1(plan, "status")["invalid"] == ["S4.2917"]
    assert run(False)["status"] == "COMPLETE"
    full_row = worker.read_verified(Path(partial["output"]), "S4", plan.first_seed)
    with pytest.raises(ValueError, match="duplicate"):
        runner.reduce_shards([full_row, full_row])
    with pytest.raises(ValueError):
        runner.reduce_shards([full_row, {**canary_row, "build_hash": "e" * 64}])
    out = tmp_path / "returned"
    assert runner.reduce_v1(scheduler, plan, out)["status"] == "REDUCED"
    assert {p.name for p in out.iterdir()} == {runner.REPORT, runner.SUMMARY}
    summary = json.loads((out / runner.SUMMARY).read_bytes())
    assert summary["seeds"] == [plan.first_seed] and summary["run_count"] == 8
    assert "S4" in (out / runner.REPORT).read_text()
    Path(receipt["output"]).write_text("{}")
    assert runner.on_node_v1(plan, "canary")["canary_passed"] is False
