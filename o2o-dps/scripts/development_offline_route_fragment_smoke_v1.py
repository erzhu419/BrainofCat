"""Native diagnostic of source-guided fragment edits; not a performance panel.

Run under WSL. Only code goes to node001; the Stage-5 partition is read there,
and only a compact summary returns. Existing D9 artifacts are never rewritten.
"""
from __future__ import annotations

import argparse
from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace
import gzip
import json
from pathlib import Path
import shlex
import sys
from types import SimpleNamespace

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from o2o_dps.offline_route_campaign_profile_v1 import D9_PROFILE
from o2o_dps.offline_route_authority_runtime_v1 import restore_native_route_case_authority_v1
from o2o_dps.offline_wave_feedback_fragment_library_v1 import (
    build_fury_source_fragment_library_v1,
    confirmed_actions_from_stage5_wave_v1,
    fragments_from_accepted_actions_v1,
)
from o2o_dps.offline_wave_feedback_fragments_v1 import (
    FragmentWaveProgramV1, build_fragment_neighborhood_v1,
    build_feedback_fragment_variants_v1,
)
from scripts import development_offline_route_d6_native_seed_v1 as native
from scripts import development_offline_route_d6_remote_v1 as remote


def _node_worker(seed: int, budget: int) -> dict:
    authority_path = Path(remote.RUNTIME, remote.RESULTS_RELATIVE, D9_PROFILE.authority_filename)
    authority = json.loads(authority_path.read_text(encoding="utf-8"))
    compiled = restore_native_route_case_authority_v1(authority["native_route_case"])
    binding = compiled.route_program.cells[1].runtime_binding
    # Reuse the existing native model/build closure, not a new formal campaign.
    argv = remote._d2_argv()[2:]
    values = {}
    while argv:
        option = argv.pop(0)
        key = option.removeprefix("--").replace("-", "_")
        values[key] = True if not argv or argv[0].startswith("--") else argv.pop(0)
    values.update(
        bridge=remote.D6_BRIDGE_REMOTE, phase="selection",
        campaign_id="fragment-native-diagnostic-v1", simulator_seed=seed,
        teammate_seed=seed + D9_PROFILE.partner_seed_offset,
        max_decisions=10000, lane_workers=min(8, budget + 1),
    )
    args = SimpleNamespace(**values)
    record = None
    with gzip.open(args.stage5, "rt", encoding="utf-8") as stream:
        for line in stream:
            if binding.runtime_wave_id in line:
                candidate = json.loads(line)
                if candidate["wave"]["wave_id"] == binding.runtime_wave_id:
                    record = candidate
                    break
    if record is None:
        raise ValueError("successor is absent from the existing Stage-5 partition")
    groups = confirmed_actions_from_stage5_wave_v1(record, target_guids=binding.source_target_guids)
    library = list(build_fury_source_fragment_library_v1(target_index=0))
    donor_programs = []
    for group in groups:
        fragments = fragments_from_accepted_actions_v1(
            group["actions"], source_ref=group["source_ref"], max_gcd_actions=1,
        )
        library.extend(fragments)
        if fragments:
            donor_programs.append((group, fragments))
    if not donor_programs:
        raise ValueError("successor contains no confirmed Fury GCD guide")
    normal, execute, contra = library[:3]
    tail = replace(normal, fragment_id="source-composed-tail",
                   gcd_rules=normal.gcd_rules + execute.gcd_rules,
                   queue_rules=contra.queue_rules,
                   source_refs=tuple(dict.fromkeys((*normal.source_refs, *execute.source_refs, *contra.source_refs))))
    group, fragments = donor_programs[0]
    parent = FragmentWaveProgramV1(
        program_id="fragment-smoke-parent", fragments=fragments[:3], tail=tail,
        source_refs=(group["source_ref"], "source-guided-native-diagnostic"),
    )
    variants = tuple(variant for fragment in library
                     for variant in build_feedback_fragment_variants_v1(fragment))
    programs = build_fragment_neighborhood_v1(parent, variants, max_candidates=budget)
    retention = next(row for row in authority["selection_contract"]["candidate_manifests"]
                     if row["role"] == "RETENTION")
    manifests = (retention, *(
        {"candidate_id": program.program_id, "role": "SEARCHED",
         "behavior_key": program.behavior_key(), "program": program.to_dict()}
        for program in programs
    ))
    rows = native._run_lanes_in_fork_pool_v1(
        args=args, base_compiled=compiled, manifests=manifests,
        workers=args.lane_workers,
    )
    keys = ("candidate_id", "technical_valid", "technical_invalid_reason",
            "successor_cleared", "successor_focal_effective_damage",
            "successor_execution_phenotype")
    return {
        "status": "NATIVE_FRAGMENT_DIAGNOSTIC", "performance_claim": False,
        "seed": seed, "retention_preserved": True, "parent_preserved": programs[0] is parent,
        "confirmed_offline_actor_count": len(groups),
        "confirmed_offline_actions": [
            {"player_guid": g["player_guid"], "actions": [
                {"action_key": r["action_key"], "lane": r["lane"], "elapsed_ms": r["elapsed_ms"]}
                for r in g["actions"]
            ]} for g in groups
        ],
        "library_fragment_count": len(library),
        "derived_fragment_variant_count": len(variants),
        "source_programs": [p.to_dict() for p in programs],
        "rows": [{key: row.get(key) for key in keys} for row in rows],
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--node-worker", action="store_true")
    parser.add_argument("--seed", type=int, default=D9_PROFILE.selection.first_seed + 4)
    parser.add_argument("--candidate-budget", type=int, default=12)
    args = parser.parse_args()
    if not 1 <= args.candidate_budget <= 32:
        parser.error("diagnostic candidate budget must be in 1..32")
    if args.node_worker:
        result = _node_worker(args.seed, args.candidate_budget)
    else:
        sys.path.insert(0, str(Path.home() / "mine_code/scheduleurm/skill"))
        import scheduler
        sources = (*remote.D6_SOURCE_RELATIVES, f"scripts/{Path(__file__).name}")
        def stage(relative):
            remote._rsync_file_v1(scheduler, ROOT / relative, f"{remote.RUNTIME}/{relative}")
        with ThreadPoolExecutor(max_workers=8) as pool:
            tuple(pool.map(stage, sources))
        command = "PYTHONDONTWRITEBYTECODE=1 PYTHONPATH=" + shlex.quote(remote.RUNTIME) + " " + shlex.join([
            remote.REMOTE_PYTHON, f"{remote.RUNTIME}/scripts/{Path(__file__).name}",
            "--node-worker", "--seed", str(args.seed), "--candidate-budget", str(args.candidate_budget),
        ])
        rc, stdout, stderr = scheduler.run_on("node001", command, timeout=1800, check=False)
        if rc:
            raise RuntimeError((stderr or stdout)[-2400:])
        result = json.loads(stdout)
    print(json.dumps(result, ensure_ascii=False))


if __name__ == "__main__":
    main()
