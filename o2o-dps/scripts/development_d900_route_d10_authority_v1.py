"""Freeze D10 locally from a small remote-only confirmed-GO extraction."""
from __future__ import annotations

import argparse
from concurrent.futures import ThreadPoolExecutor
import gzip
import json
from pathlib import Path
import shlex
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from o2o_dps.offline_route_authority_runtime_v1 import restore_native_route_case_authority_v1
from o2o_dps.offline_route_campaign_profile_v1 import D6_PROFILE, D10_PROFILE
from o2o_dps.offline_wave_feedback_fragment_library_v1 import confirmed_actions_from_stage5_wave_v1
from scripts import development_offline_route_d6_remote_v1 as remote


def extract_on_node_v1() -> tuple[dict, ...]:
    authority_path = Path(remote.RUNTIME, remote.RESULTS_RELATIVE, D6_PROFILE.authority_filename)
    compiled = restore_native_route_case_authority_v1(json.loads(authority_path.read_text(encoding="utf-8"))["native_route_case"])
    binding = compiled.route_program.cells[1].runtime_binding
    argv = remote._d2_argv()
    partition = argv[argv.index("--stage5") + 1]
    with gzip.open(partition, "rt", encoding="utf-8") as stream:
        for line in stream:
            if binding.runtime_wave_id not in line:
                continue
            record = json.loads(line)
            if record["wave"]["wave_id"] == binding.runtime_wave_id:
                return confirmed_actions_from_stage5_wave_v1(record, target_guids=binding.source_target_guids)
    raise ValueError("frozen successor wave is missing from Stage-5")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--node-worker", action="store_true")
    args = parser.parse_args()
    if args.node_worker:
        print(json.dumps(extract_on_node_v1(), ensure_ascii=False))
        return
    from o2o_dps.offline_route_d10_campaign_authority_v1 import derive_d10_campaign_authority_v1
    sys.path.insert(0, str(Path.home() / "mine_code/scheduleurm/skill"))
    import scheduler
    sources = (*remote.D6_SOURCE_RELATIVES, f"scripts/{Path(__file__).name}")
    def stage(relative):
        remote._rsync_file_v1(scheduler, ROOT / relative, f"{remote.RUNTIME}/{relative}")
    with ThreadPoolExecutor(max_workers=8) as pool:
        tuple(pool.map(stage, sources))
    command = "PYTHONDONTWRITEBYTECODE=1 PYTHONPATH=" + shlex.quote(remote.RUNTIME) + " " + shlex.join([
        remote.REMOTE_PYTHON, f"{remote.RUNTIME}/scripts/{Path(__file__).name}", "--node-worker",
    ])
    rc, stdout, stderr = scheduler.run_on("node001", command, timeout=300, check=False)
    if rc:
        raise RuntimeError((stderr or stdout)[-2000:])
    groups = json.loads(stdout)
    results = ROOT / remote.RESULTS_RELATIVE
    base = json.loads((results / D6_PROFILE.authority_filename).read_text(encoding="utf-8"))
    authority = derive_d10_campaign_authority_v1(base, groups)
    output = results / D10_PROFILE.authority_filename
    if output.exists():
        if json.loads(output.read_text(encoding="utf-8")) != authority:
            raise ValueError("existing D10 authority differs; frozen panel will not be overwritten")
    else:
        output.write_text(json.dumps(authority, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    groups_path = results / "d900-d10-confirmed-go-groups-v1.json"
    if not groups_path.exists():
        groups_path.write_text(json.dumps(groups, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({"status": "D10_FRAGMENT_AUTHORITY_FROZEN", "output": str(output),
                      "candidate_counts": authority["selection_contract"]["candidate_counts"],
                      "source": authority["derivation_receipt"],
                      "selection_seed_pairs": D10_PROFILE.selection.seed_count,
                      "heldout_seed_pairs": D10_PROFILE.heldout.seed_count}, ensure_ascii=False))


if __name__ == "__main__":
    main()
