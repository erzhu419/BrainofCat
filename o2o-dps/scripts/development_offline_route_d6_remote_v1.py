"""Orchestrate D6 one-seed route search on the six CPU nodes.

This coordinator deliberately does not construct candidate programs in a seed
process. It consumes one already-frozen campaign authority, installs that file
once in a node-local cache, and points every one-seed shard at the cached file.

The native two-wave seed runner is a separate dependency.  ``--plan-only`` and
all pure planning/merge helpers are usable before that runner is installed; a
remote execution fails closed when its source file is absent.
"""

from __future__ import annotations

import argparse
from concurrent.futures import ThreadPoolExecutor, as_completed
from dataclasses import dataclass
import hashlib
import json
from pathlib import Path
import shlex
import subprocess
import sys
import time
from typing import Any, Mapping, Sequence


ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from o2o_dps.offline_route_d6_selection_v1 import (
    CONTRACT_SCHEMA,
    HELDOUT,
    ROW_SCHEMA,
    SELECTION,
    evaluate_d6_frozen_candidate_heldout_v1,
    select_d6_successor_candidate_v1,
)
from o2o_dps.offline_route_execution_phenotype_v1 import (
    CAPTURED,
    OfflineRouteExecutionPhenotypeV1Error,
    group_runtime_equivalent_candidates_v1,
    validate_successor_execution_phenotype_v1,
)
from o2o_dps.offline_route_campaign_profile_v1 import (
    D6_PROFILE,
    D7_PROFILE,
    D8_PROFILE,
    D9_PROFILE,
    D12_PROFILES,
    D12_BASELINE_PROFILE,
    D12_ITEM_BASELINE_PROFILE,
    D13_PROFILES,
    D13_BASELINE_PROFILE,
    D14_PROFILES,
    D14_BASELINE_PROFILE,
    RouteCampaignProfileV1,
    profile_for_authority_v1,
    profile_for_campaign_id_v1,
)
from scripts.development_offline_wave_policy_d900_d2_remote_v1 import (
    RUNTIME,
    _d2_argv,
)


JSONMap = dict[str, Any]

SCHEMA = D6_PROFILE.schema_root
AUTHORITY_SCHEMA = D6_PROFILE.authority_schema
PLAN_SCHEMA = D6_PROFILE.plan_schema
SHARD_SCHEMA = D6_PROFILE.shard_schema
SELECTION_OUTPUT_SCHEMA = D6_PROFILE.selection_output_schema
HELDOUT_OUTPUT_SCHEMA = D6_PROFILE.heldout_output_schema
IMPLEMENTATION_REVISION = D6_PROFILE.implementation_revision
NATIVE_RUNNER_INTERFACE_REVISION = D6_PROFILE.runner_interface_revision

NODES = ("node001", "node002", "node003", "node004", "node005", "node006")
SEED_PARTNER_OFFSET = 100_000
# One process owns one seed.  Its candidate lanes may fan out only to this
# bounded pool. Selection seed processes assigned to a node run in series,
# avoiding the technical failures previously seen with simultaneous pools.
SELECTION_CONCURRENT_SEED_PROCESSES_PER_NODE = 1

REMOTE_PYTHON = _d2_argv()[0]
NATIVE_SEED_RUNNER_RELATIVE = (
    "scripts/development_offline_route_d6_native_seed_v1.py"
)
NATIVE_SEED_RUNNER_LOCAL = ROOT / NATIVE_SEED_RUNNER_RELATIVE
NATIVE_SEED_RUNNER_REMOTE = f"{RUNTIME}/{NATIVE_SEED_RUNNER_RELATIVE}"

D6_BRIDGE_NAME = (
    "o2obridge.seedfix-v29.route-fresh-pull.withdb.goamd64v1.linux-amd64"
)
D6_BRIDGE_LOCAL = ROOT / "bin" / D6_BRIDGE_NAME
D6_BRIDGE_REMOTE = f"{RUNTIME}/bin/{D6_BRIDGE_NAME}"

# The old runtime tree already owns the unchanged D2-D5 dependency closure.
# Stage only the route implementation added or changed for D6, plus the one
# immutable native binary that implements its wire contract.
D6_SOURCE_RELATIVES = (
    "o2o_dps/chronicle_external_teammate_response_model_v1.py",
    "o2o_dps/fury_expert_guided_search_v1.py",
    "o2o_dps/offline_route_authority_runtime_v1.py",
    "o2o_dps/offline_route_baseline_program_v1.py",
    "o2o_dps/offline_route_campaign_profile_v1.py",
    "o2o_dps/offline_route_cell_compile_v1.py",
    "o2o_dps/offline_route_cooldown_opportunity_v1.py",
    "o2o_dps/offline_route_d6_selection_v1.py",
    "o2o_dps/offline_route_mean_selection_v1.py",
    "o2o_dps/offline_route_d10_campaign_authority_v1.py",
    "o2o_dps/offline_route_execution_phenotype_v1.py",
    "o2o_dps/offline_route_native_case_v1.py",
    "o2o_dps/offline_route_program_v1.py",
    "o2o_dps/offline_route_wave_inventory_v1.py",
    "o2o_dps/offline_wave_d6_candidate_panel_v1.py",
    "o2o_dps/offline_wave_feedback_fragments_v1.py",
    "o2o_dps/offline_wave_feedback_fragment_runtime_v1.py",
    "o2o_dps/offline_wave_feedback_fragment_library_v1.py",
    "o2o_dps/offline_wave_searched_runtime_v1.py",
    "o2o_dps/policy_observation_causal_projection_v1.py",
    "o2o_dps/responsive_action_program_replay_v1.py",
    "o2o_dps/responsive_route_driven_bridge_v1.py",
    "o2o_dps/responsive_team_bridge_adapter_v1.py",
    "o2o_dps/sim_bridge_dynamic_v4.py",
    "o2o_dps/sim_bridge_dynamic_v6.py",
    "o2o_dps/upper_kara_incantagos_v4_cat_binding_v1.py",
    "o2o_dps/upper_kara_trash_dynamic_v4_adapter_v1.py",
    "o2o_dps/upper_kara_trash_target_contract_v1.py",
    "scripts/development_d900_v6_followup_plan_v1.py",
    "scripts/development_offline_wave_policy_d900_d2_remote_v1.py",
    "scripts/development_offline_route_d6_remote_v1.py",
    NATIVE_SEED_RUNNER_RELATIVE,
)

RESULTS_RELATIVE = Path("results/offline-wave-policy-v1")


def _profile_local_path_v1(profile: RouteCampaignProfileV1, filename: str) -> Path:
    return ROOT / RESULTS_RELATIVE / filename


def _profile_remote_path_v1(profile: RouteCampaignProfileV1, filename: str) -> str:
    return f"{RUNTIME}/{RESULTS_RELATIVE.as_posix()}/{filename}"


AUTHORITY_LOCAL = _profile_local_path_v1(D6_PROFILE, D6_PROFILE.authority_filename)
AUTHORITY_REMOTE = _profile_remote_path_v1(D6_PROFILE, D6_PROFILE.authority_filename)
SELECTION_OUTPUT_LOCAL = _profile_local_path_v1(
    D6_PROFILE, D6_PROFILE.selection_output_filename
)
SELECTION_OUTPUT_REMOTE = _profile_remote_path_v1(
    D6_PROFILE, D6_PROFILE.selection_output_filename
)
HELDOUT_OUTPUT_LOCAL = _profile_local_path_v1(
    D6_PROFILE, D6_PROFILE.heldout_output_filename
)


@dataclass(frozen=True)
class CampaignPlanV1:
    profile_id: str
    phase: str
    campaign_id: str
    expansion_id: str
    first_seed: int
    seed_count: int
    lane_count: int
    lane_workers: int
    partner_seed_offset: int = SEED_PARTNER_OFFSET

    @property
    def seed_pairs(self) -> tuple[tuple[int, int], ...]:
        return tuple(
            (seed, seed + self.partner_seed_offset)
            for seed in range(self.first_seed, self.first_seed + self.seed_count)
        )

    @property
    def remote_result_dir(self) -> str:
        return f"{RUNTIME}/results/offline-wave-policy-v1/{self.expansion_id}"


def campaign_plans_v1(
    profile: RouteCampaignProfileV1,
) -> dict[str, CampaignPlanV1]:
    def build(cohort: Any) -> CampaignPlanV1:
        return CampaignPlanV1(
            profile_id=profile.profile_id,
            phase=cohort.phase,
            campaign_id=profile.campaign_id,
            expansion_id=cohort.expansion_id,
            first_seed=cohort.first_seed,
            seed_count=cohort.seed_count,
            lane_count=cohort.lane_count,
            lane_workers=cohort.lane_workers,
            partner_seed_offset=profile.partner_seed_offset,
        )

    return {SELECTION: build(profile.selection), HELDOUT: build(profile.heldout)}


PLANS = campaign_plans_v1(D6_PROFILE)
SELECTION_PLAN = PLANS[SELECTION]
HELDOUT_PLAN = PLANS[HELDOUT]


def _profile_for_plan_v1(plan: CampaignPlanV1) -> RouteCampaignProfileV1:
    profile = profile_for_campaign_id_v1(plan.campaign_id)
    if profile.profile_id != plan.profile_id:
        raise ValueError("campaign plan profile identity differs")
    return profile


@dataclass(frozen=True)
class SeedShardSpecV1:
    job_id: str
    node: str
    simulator_seed: int
    teammate_seed: int
    lane_workers: int

    @property
    def seed_pair(self) -> tuple[int, int]:
        return (self.simulator_seed, self.teammate_seed)


def build_seed_shard_specs_v1(
    plan: CampaignPlanV1,
) -> tuple[SeedShardSpecV1, ...]:
    specs = tuple(
        SeedShardSpecV1(
            job_id=f"seed-{simulator_seed}",
            node=NODES[index % len(NODES)],
            simulator_seed=simulator_seed,
            teammate_seed=teammate_seed,
            lane_workers=plan.lane_workers,
        )
        for index, (simulator_seed, teammate_seed) in enumerate(plan.seed_pairs)
    )
    if tuple(spec.seed_pair for spec in specs) != plan.seed_pairs:
        raise RuntimeError("one-seed shard assignment differs from the cohort")
    return specs


def _pair_rows(pairs: Sequence[tuple[int, int]]) -> list[JSONMap]:
    return [
        {"simulator_seed": simulator, "teammate_seed": teammate}
        for simulator, teammate in pairs
    ]


def plan_receipt_v1(
    phases: Sequence[str], *, profile: RouteCampaignProfileV1 = D6_PROFILE
) -> JSONMap:
    plans = campaign_plans_v1(profile)
    phase_rows: JSONMap = {}
    for phase in phases:
        plan = plans[phase]
        specs = build_seed_shard_specs_v1(plan)
        jobs_by_node = {
            node: sum(spec.node == node for spec in specs) for node in NODES
        }
        concurrent_seed_processes = min(
            _concurrent_seed_limit_v1(plan), max(jobs_by_node.values())
        )
        phase_rows[phase] = {
            "campaign_id": plan.campaign_id,
            "expansion_id": plan.expansion_id,
            "seed_pair_count": plan.seed_count,
            "lane_count_per_seed": plan.lane_count,
            "lane_workers_per_seed_process": plan.lane_workers,
            "one_paired_seed_per_shard": True,
            "jobs_by_node": jobs_by_node,
            "maximum_concurrent_seed_processes_per_node": (
                concurrent_seed_processes
            ),
            "maximum_concurrent_candidate_processes_per_node": (
                concurrent_seed_processes * plan.lane_workers
            ),
            "seed_pairs": _pair_rows(plan.seed_pairs),
        }
    return {
        "schema": profile.plan_schema,
        "campaign_profile_id": profile.profile_id,
        "implementation_revision": profile.implementation_revision,
        "phases": list(phases),
        "nodes": list(NODES),
        "candidate_counts": {
            "searched": plans[SELECTION].lane_count - 1,
            "retention": 1,
            "selection_total": plans[SELECTION].lane_count,
            "heldout_total": plans[HELDOUT].lane_count,
        },
        "phase_plans": phase_rows,
        "candidate_authority_cached_once_per_node": True,
        "candidate_authority_embedded_in_seed_shard": False,
        "candidate_generation_inside_seed_shard": False,
        "selection_and_heldout_seed_components_disjoint": (
            not ({row[0] for row in plans[SELECTION].seed_pairs}
                 & {row[0] for row in plans[HELDOUT].seed_pairs})
            and not ({row[1] for row in plans[SELECTION].seed_pairs}
                     & {row[1] for row in plans[HELDOUT].seed_pairs})
        ),
        "heldout_can_reselect": False,
        "native_seed_runner_dependency": NATIVE_SEED_RUNNER_RELATIVE,
    }


def build_campaign_authority_v1(
    *,
    selection_contract: Mapping[str, Any],
    native_route_case: Mapping[str, Any],
    profile: RouteCampaignProfileV1 = D6_PROFILE,
) -> JSONMap:
    """Wrap the final compiler output without rebuilding its candidate panel."""

    authority = {
        "schema": profile.authority_schema,
        "implementation_revision": profile.implementation_revision,
        "selection_contract": dict(selection_contract),
        "native_route_case": dict(native_route_case),
        "contracts": {
            "candidate_authority_cached_once_per_node": True,
            "candidate_generation_inside_seed_shard": False,
            "one_paired_seed_per_shard": True,
            "native_route_case_required": True,
        },
    }
    if profile.require_execution_phenotype:
        authority["campaign_profile_id"] = profile.profile_id
    if profile in (*D12_PROFILES, *D13_PROFILES, *D14_PROFILES):
        from o2o_dps.offline_route_mean_selection_v1 import MEAN_SELECTION_PROTOCOL_V1
        authority["mean_evaluation_protocol"] = dict(MEAN_SELECTION_PROTOCOL_V1)
    validate_campaign_authority_v1(authority, profile=profile)
    return authority


def validate_campaign_authority_v1(
    value: Mapping[str, Any],
    *,
    profile: RouteCampaignProfileV1 | None = None,
) -> JSONMap:
    resolved = profile_for_authority_v1(value)
    if profile is not None and resolved != profile:
        raise ValueError("campaign authority profile differs from requested profile")
    profile = resolved
    if profile in (*D12_PROFILES, *D13_PROFILES, *D14_PROFILES):
        from o2o_dps.offline_route_mean_selection_v1 import MEAN_SELECTION_PROTOCOL_V1
        if value.get("mean_evaluation_protocol") != MEAN_SELECTION_PROTOCOL_V1:
            raise ValueError("D12 frozen mean evaluation protocol drifted")
    if value.get("schema") != profile.authority_schema:
        raise ValueError("invalid campaign authority schema")
    if value.get("implementation_revision") != profile.implementation_revision:
        raise ValueError("campaign authority implementation drifted")
    contract = value.get("selection_contract")
    if not isinstance(contract, Mapping) or contract.get("schema") != CONTRACT_SCHEMA:
        raise ValueError("campaign authority lacks the D6 selection contract")
    plans = campaign_plans_v1(profile)
    searched_count = plans[SELECTION].lane_count - 1
    if contract.get("campaign_id") != profile.campaign_id:
        raise ValueError("campaign authority campaign_id drifted")
    if contract.get("candidate_counts") != {
        "retention": 1,
        "searched": searched_count,
        "total": plans[SELECTION].lane_count,
    }:
        raise ValueError("campaign authority candidate counts differ from profile")
    manifests = contract.get("candidate_manifests")
    if not isinstance(manifests, list) or len(manifests) != plans[SELECTION].lane_count:
        raise ValueError("campaign authority candidate manifest count drifted")
    ids = [
        row.get("candidate_id") if isinstance(row, Mapping) else None
        for row in manifests
    ]
    roles = [row.get("role") if isinstance(row, Mapping) else None for row in manifests]
    if any(not isinstance(candidate_id, str) or not candidate_id for candidate_id in ids):
        raise ValueError("campaign authority has an invalid candidate_id")
    if len(set(ids)) != plans[SELECTION].lane_count:
        raise ValueError("campaign authority candidate IDs must be unique")
    if roles.count("RETENTION") != 1 or roles.count("SEARCHED") != searched_count:
        raise ValueError("campaign authority candidate roles drifted")
    if profile in (D8_PROFILE, D9_PROFILE) and len(
        {row.get("behavior_key") for row in manifests}
    ) != plans[SELECTION].lane_count:
        raise ValueError("campaign authority candidate behaviors must be distinct")
    cohorts = contract.get("paired_seed_cohorts")
    expected_cohorts = {
        SELECTION: _pair_rows(plans[SELECTION].seed_pairs),
        HELDOUT: _pair_rows(plans[HELDOUT].seed_pairs),
    }
    if cohorts != expected_cohorts:
        raise ValueError("campaign authority paired seed cohorts drifted")
    route = contract.get("route")
    if not isinstance(route, Mapping):
        raise ValueError("campaign authority lacks its frozen route")
    for field in (
        "predecessor_wave_id",
        "successor_wave_id",
        "gate_gap_ms",
        "successor_horizon_ms",
    ):
        if route.get(field) is None:
            raise ValueError(f"campaign authority route lacks {field}")
    if not isinstance(contract.get("route_cooldown_schedule_id"), str):
        raise ValueError("campaign authority lacks route cooldown identity")
    native = value.get("native_route_case")
    if not isinstance(native, Mapping) or native.get("native_execution_ready") is not True:
        raise ValueError("campaign authority requires an execution-ready native route case")
    if value.get("contracts") != {
        "candidate_authority_cached_once_per_node": True,
        "candidate_generation_inside_seed_shard": False,
        "one_paired_seed_per_shard": True,
        "native_route_case_required": True,
    }:
        raise ValueError("campaign authority execution contracts drifted")
    return json.loads(json.dumps(value, ensure_ascii=False))


def load_campaign_authority_v1(
    path: Path = AUTHORITY_LOCAL,
    *,
    profile: RouteCampaignProfileV1 | None = None,
) -> JSONMap:
    value = json.loads(path.read_text(encoding="utf-8"))
    return validate_campaign_authority_v1(value, profile=profile)


def _sha256_file_v1(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _node_cache_path_v1(
    authority_sha256: str, *, profile: RouteCampaignProfileV1 = D6_PROFILE
) -> str:
    if len(authority_sha256) != 64 or any(
        character not in "0123456789abcdef" for character in authority_sha256
    ):
        raise ValueError("authority_sha256 must be lowercase SHA-256 text")
    return (
        f"{profile.remote_node_cache_root}/{authority_sha256}/campaign-authority.json"
    )


def build_node_cache_command_v1(
    authority_sha256: str, *, profile: RouteCampaignProfileV1 = D6_PROFILE
) -> str:
    """Install or verify the immutable authority once on one node."""

    destination = _node_cache_path_v1(authority_sha256, profile=profile)
    authority_remote = _profile_remote_path_v1(profile, profile.authority_filename)
    program = (
        "import hashlib,os,shutil,sys\n"
        "source,destination,expected=sys.argv[1:]\n"
        "def digest(path):\n"
        " h=hashlib.sha256()\n"
        " with open(path,'rb') as stream:\n"
        "  for chunk in iter(lambda:stream.read(1048576),b''):h.update(chunk)\n"
        " return h.hexdigest()\n"
        "if digest(source)!=expected:raise SystemExit('shared authority digest mismatch')\n"
        "os.makedirs(os.path.dirname(destination),exist_ok=True)\n"
        "if os.path.isfile(destination):\n"
        " if digest(destination)!=expected:raise SystemExit('stale node authority cache')\n"
        "else:\n"
        " temporary=destination+'.tmp.'+str(os.getpid())\n"
        " shutil.copyfile(source,temporary)\n"
        " if digest(temporary)!=expected:raise SystemExit('copied authority digest mismatch')\n"
        " os.replace(temporary,destination)\n"
    )
    return shlex.join(
        [REMOTE_PYTHON, "-c", program, authority_remote, destination, authority_sha256]
    )


def _selection_receipt_sha256_v1(
    path: Path = SELECTION_OUTPUT_LOCAL,
    *,
    profile: RouteCampaignProfileV1 = D6_PROFILE,
) -> str:
    value = json.loads(path.read_text(encoding="utf-8"))
    if (
        not isinstance(value, Mapping)
        or value.get("schema") != profile.selection_output_schema
        or value.get("status") != profile.selection_status
        or value.get("implementation_revision") != profile.implementation_revision
        or value.get("campaign_id") != profile.campaign_id
        or (
            profile.require_execution_phenotype
            and value.get("campaign_profile_id") != profile.profile_id
        )
    ):
        raise ValueError("invalid selection output")
    return _sha256_file_v1(path)


def _selection_retained_baseline_v1(
    authority: Mapping[str, Any],
    selection_output: Mapping[str, Any],
    *,
    profile: RouteCampaignProfileV1 | None = None,
) -> bool:
    """Return true when search produced no distinct heldout candidate."""

    resolved = profile_for_authority_v1(authority)
    if profile is not None and resolved != profile:
        raise ValueError("selection profile differs from authority")
    profile = resolved
    validated = validate_campaign_authority_v1(authority, profile=profile)
    if (
        not isinstance(selection_output, Mapping)
        or selection_output.get("schema") != profile.selection_output_schema
        or selection_output.get("status") != profile.selection_status
        or selection_output.get("implementation_revision")
        != profile.implementation_revision
        or selection_output.get("campaign_id") != profile.campaign_id
        or (
            profile.require_execution_phenotype
            and selection_output.get("campaign_profile_id") != profile.profile_id
        )
    ):
        raise ValueError("invalid selection output")
    receipt = selection_output.get("selection_receipt")
    frozen = receipt.get("frozen_candidate") if isinstance(receipt, Mapping) else None
    if not isinstance(frozen, Mapping):
        raise ValueError("selection output lacks its frozen candidate")
    return (
        frozen.get("candidate_id")
        == validated["selection_contract"]["retention_candidate_id"]
    )


def build_seed_runner_argv_v1(
    plan: CampaignPlanV1,
    spec: SeedShardSpecV1,
    *,
    authority_sha256: str,
    selection_receipt_sha256: str | None,
) -> list[str]:
    profile = _profile_for_plan_v1(plan)
    if spec.seed_pair not in plan.seed_pairs:
        raise ValueError("seed shard lies outside the requested cohort")
    if plan.phase == HELDOUT and selection_receipt_sha256 is None:
        raise ValueError("heldout execution requires the frozen selection output")
    if plan.phase == SELECTION and selection_receipt_sha256 is not None:
        raise ValueError("selection must not read heldout or selection results")
    # Preserve the frozen Stage-5/model/build/simulator input closure used by
    # D2-D5.  A route shard is still self-contained at one paired seed, but it
    # must not silently drop those source arguments merely because the compact
    # campaign authority is cached separately.
    argv = list(_d2_argv())
    argv[1] = NATIVE_SEED_RUNNER_REMOTE
    for option in (
        "--simulator-seed",
        "--teammate-seed",
        "--seed-count",
        "--lane-workers",
    ):
        if option not in argv:
            continue
        index = argv.index(option)
        if index + 1 >= len(argv):
            raise ValueError(f"{option} lacks a value in the frozen D2 argv")
        del argv[index : index + 2]
    bridge_index = argv.index("--bridge")
    argv[bridge_index + 1] = D6_BRIDGE_REMOTE
    argv.extend([
        "--phase",
        plan.phase,
        "--implementation-revision",
        profile.implementation_revision,
        "--runner-interface-revision",
        profile.runner_interface_revision,
        "--campaign-authority",
        _node_cache_path_v1(authority_sha256, profile=profile),
        "--campaign-authority-sha256",
        authority_sha256,
        "--campaign-id",
        plan.campaign_id,
        "--simulator-seed",
        str(spec.simulator_seed),
        "--teammate-seed",
        str(spec.teammate_seed),
        "--expected-lane-count",
        str(plan.lane_count),
        "--lane-workers",
        str(spec.lane_workers),
        "--compact-output-only",
    ])
    if selection_receipt_sha256 is not None:
        argv.extend(
            (
                "--selection-output",
                _profile_remote_path_v1(
                    profile, profile.selection_output_filename
                ),
                "--selection-output-sha256",
                selection_receipt_sha256,
            )
        )
    return argv


def _seed_result_path(plan: CampaignPlanV1, spec: SeedShardSpecV1) -> str:
    return f"{plan.remote_result_dir}/{spec.job_id}.json"


def _expected_shard_identity_v1(
    plan: CampaignPlanV1,
    spec: SeedShardSpecV1,
    *,
    authority_sha256: str,
    selection_receipt_sha256: str | None,
    authority: Mapping[str, Any],
) -> JSONMap:
    profile = _profile_for_plan_v1(plan)
    validated = validate_campaign_authority_v1(authority, profile=profile)
    contract = validated["selection_contract"]
    route = contract["route"]
    return {
        "schema": profile.shard_schema,
        "status": profile.shard_status,
        "implementation_revision": profile.implementation_revision,
        "runner_interface_revision": profile.runner_interface_revision,
        "phase": plan.phase,
        "campaign_id": plan.campaign_id,
        "executed_seed_pair": {
            "simulator_seed": spec.simulator_seed,
            "teammate_seed": spec.teammate_seed,
        },
        "campaign_authority_sha256": authority_sha256,
        "selection_output_sha256": selection_receipt_sha256,
        "lane_count": plan.lane_count,
        "parallel_lane_workers": min(spec.lane_workers, plan.lane_count),
        "predecessor_wave_id": route["predecessor_wave_id"],
        "successor_wave_id": route["successor_wave_id"],
        "gate_gap_ms": route["gate_gap_ms"],
        "successor_horizon_ms": route["successor_horizon_ms"],
        "route_cooldown_schedule_id": contract["route_cooldown_schedule_id"],
    }


def build_node_batch_command_v1(
    plan: CampaignPlanV1,
    specs: Sequence[SeedShardSpecV1],
    *,
    authority_sha256: str,
    selection_receipt_sha256: str | None,
) -> str:
    if not specs or len({spec.node for spec in specs}) != 1:
        raise ValueError("one node batch requires one node's nonempty shard list")
    if any(spec.seed_pair not in plan.seed_pairs for spec in specs):
        raise ValueError("node batch includes a seed outside the cohort")
    if plan.phase == SELECTION:
        assigned = sum(
            spec.node == specs[0].node for spec in build_seed_shard_specs_v1(plan)
        )
        if len(specs) > assigned:
            raise ValueError("selection node batch exceeds its frozen assignment")
    seed_limit = _concurrent_seed_limit_v1(plan)
    parallel_seed_shards = seed_limit > 1
    profile = _profile_for_plan_v1(plan)
    statements = [
        build_node_cache_command_v1(authority_sha256, profile=profile),
        "status=0",
    ]
    if parallel_seed_shards:
        statements.append("pids=''")
    logs: list[str] = []
    for ordinal, spec in enumerate(specs, start=1):
        output = _seed_result_path(plan, spec)
        temporary = output + ".tmp"
        log = f"{plan.remote_result_dir}/{spec.job_id}.log"
        argv = build_seed_runner_argv_v1(
            plan,
            spec,
            authority_sha256=authority_sha256,
            selection_receipt_sha256=selection_receipt_sha256,
        )
        command = (
            f"PYTHONDONTWRITEBYTECODE=1 PYTHONPATH={shlex.quote(RUNTIME)} "
            + shlex.join(argv)
        )
        body = (
            f"if test ! -s {shlex.quote(output)}; then "
            f"{command} > {shlex.quote(temporary)} 2> {shlex.quote(log)}"
            f" && mv {shlex.quote(temporary)} {shlex.quote(output)}; fi"
        )
        # SSH retries can overlap the original remote batch. Lock before the
        # second existence check so only one worker computes/publishes a seed.
        body = shlex.join(("flock", "-x", output + ".lock", "sh", "-c", body))
        if parallel_seed_shards:
            statements.append(
                f"if test ! -s {shlex.quote(output)}; then {body} "
                f"& pids=\"$pids $!\"; fi"
            )
            if ordinal % seed_limit == 0:
                statements.extend(("for pid in $pids; do wait $pid || status=1; done", "pids=''"))
        else:
            statements.append(
                f"if test ! -s {shlex.quote(output)}; then {body} "
                "|| status=1; fi"
            )
        logs.append(log)
    if parallel_seed_shards:
        statements.append("for pid in $pids; do wait $pid || status=1; done")
    statements.extend(
        (
            "if test $status -ne 0; then "
            + " ".join(
                f"test ! -s {shlex.quote(log)} || tail -n 30 {shlex.quote(log)};"
                for log in logs
            )
            + " fi",
            "exit $status",
        )
    )
    return "; ".join(statements)


def _concurrent_seed_limit_v1(plan: CampaignPlanV1) -> int:
    profile = _profile_for_plan_v1(plan)
    if profile in (*D12_PROFILES, D12_BASELINE_PROFILE, D12_ITEM_BASELINE_PROFILE,
                   *D13_PROFILES, D13_BASELINE_PROFILE,
                   *D14_PROFILES, D14_BASELINE_PROFILE):
        # Many small-lane shards can run together, while preserving the same
        # 64 native-lane/node budget used by the large training panel.
        return max(1, 64 // min(plan.lane_workers, plan.lane_count))
    if plan.phase == SELECTION:
        return SELECTION_CONCURRENT_SEED_PROCESSES_PER_NODE
    return max(sum(spec.node == node for spec in build_seed_shard_specs_v1(plan))
               for node in NODES)


def _prepare_remote_dir_v1(
    scheduler: Any, plan: CampaignPlanV1, *, resume: bool
) -> None:
    command = (
        shlex.join(["mkdir", "-p", plan.remote_result_dir])
        if resume
        else f"test ! -e {shlex.quote(plan.remote_result_dir)} && "
        + shlex.join(["mkdir", "-p", plan.remote_result_dir])
    )
    rc, _stdout, stderr = _run_control_command_v1(scheduler, NODES[0], command, timeout=30)
    if rc:
        raise RuntimeError(f"cannot prepare {plan.expansion_id}: {stderr[-2000:]}")


def _resume_preflight_v1(
    scheduler: Any,
    plan: CampaignPlanV1,
    specs: Sequence[SeedShardSpecV1],
    expected_identities: Mapping[str, Mapping[str, Any]],
) -> None:
    """A nonempty checkpoint may be skipped only when exact identity matches."""

    fields = tuple(next(iter(expected_identities.values())).keys())
    program = (
        "import json,os,sys\n"
        f"fields={fields!r}\n"
        "for path in sys.argv[1:]:\n"
        " if os.path.isfile(path) and os.path.getsize(path)>0:\n"
        "  with open(path,encoding='utf-8') as stream:value=json.load(stream)\n"
        "  identity={field:value.get(field) for field in fields}\n"
        "  print(json.dumps({'path':path,'identity':identity},sort_keys=True,separators=(',',':')))\n"
    )
    paths = [_seed_result_path(plan, spec) for spec in specs]
    command = shlex.join([REMOTE_PYTHON, "-c", program, *paths])
    rc, stdout, stderr = _run_control_command_v1(scheduler, NODES[0], command, timeout=180)
    if rc:
        raise RuntimeError(
            f"cannot validate {plan.phase} resume identities: {stderr[-3000:]}"
        )
    expected_by_path = {
        _seed_result_path(plan, spec): expected_identities[spec.job_id]
        for spec in specs
    }
    seen: set[str] = set()
    for line in stdout.splitlines():
        if not line.strip():
            continue
        row = json.loads(line)
        path = row.get("path") if isinstance(row, Mapping) else None
        identity = row.get("identity") if isinstance(row, Mapping) else None
        if path not in expected_by_path or path in seen:
            raise RuntimeError("resume preflight returned unknown or repeated shard")
        seen.add(path)
        if identity != expected_by_path[path]:
            raise RuntimeError(
                f"resume checkpoint identity mismatch: {Path(path).name}"
            )


def _rsync_file_v1(scheduler: Any, source: Path, destination: str) -> None:
    if not source.is_file():
        raise FileNotFoundError(source)
    while True:
        variants = scheduler._ssh_base_arg_variants(NODES[0])
        for ssh_args in variants:
            try:
                subprocess.run(
                    [
                        "rsync", "--archive", "--no-owner", "--no-group", "--no-perms",
                        "-e", shlex.join(ssh_args[:-1]), str(source),
                        f"{ssh_args[-1]}:{destination}",
                    ],
                    check=True,
                    timeout=180,
                )
            except subprocess.CalledProcessError as error:
                if error.returncode != 255:
                    raise
            except subprocess.TimeoutExpired:
                pass
            else:
                return
        _pause_after_transport_error_v1(NODES[0])


def _pause_after_transport_error_v1(node: str) -> None:
    print(json.dumps({"event": "D12_CONTROL_SSH_WAIT_RETRY", "node": node}),
          file=sys.stderr, flush=True)
    time.sleep(15)


def _run_control_command_v1(scheduler: Any, node: str, command: str, *,
                            timeout: int) -> tuple[int, str, str]:
    """Retry transport, not native exit codes, for short execution-control RPCs."""
    while True:
        try:
            result = scheduler.run_on(node, command, timeout=timeout, check=False)
        except subprocess.TimeoutExpired:
            pass
        else:
            if result[0] != 255:
                return result
        _pause_after_transport_error_v1(node)


def _stage_node_batch_script_v1(scheduler: Any, plan: CampaignPlanV1,
                                node: str, command: str) -> str:
    directory = ROOT / RESULTS_RELATIVE / plan.expansion_id
    directory.mkdir(parents=True, exist_ok=True)
    script = directory / f"{node}.batch.sh"
    script.write_text(command + "\n", encoding="utf-8", newline="\n")
    remote_script = f"{plan.remote_result_dir}/{script.name}"
    _rsync_file_v1(scheduler, script, remote_script)
    return remote_script


def _build_detached_node_launch_v1(plan: CampaignPlanV1, node: str,
                                  script_path: str) -> str:
    base = f"{plan.remote_result_dir}/{node}.batch"
    receipt = base + ".exit"
    worker = (
        f"sh {shlex.quote(script_path)}; result=$?; "
        f"printf '%s\\n' \"$result\" > {shlex.quote(receipt + '.tmp')}; "
        f"mv {shlex.quote(receipt + '.tmp')} {shlex.quote(receipt)}; exit \"$result\""
    )
    # Acquire/reset before detaching; the worker inherits fd 9 and the lock.
    return (
        f"(flock -n 9 || exit 0; : > {shlex.quote(receipt)}; "
        f"nohup setsid sh -c {shlex.quote(worker)} </dev/null "
        f">> {shlex.quote(base + '.log')} 2>&1 &) 9> {shlex.quote(base + '.lock')}"
    )


def _build_detached_node_status_v1(plan: CampaignPlanV1, node: str,
                                   specs: Sequence[SeedShardSpecV1]) -> str:
    base = f"{plan.remote_result_dir}/{node}.batch"
    receipt = shlex.quote(base + ".exit")
    complete = " && ".join(f"test -s {shlex.quote(_seed_result_path(plan, spec))}" for spec in specs)
    return (
        f"if {complete}; then echo COMPLETE; else "
        f"(if flock -n 9; then if test -s {receipt}; then "
        f"printf 'DONE '; cat {receipt}; else echo INTERRUPTED; fi; "
        f"else echo RUNNING; fi) 9> {shlex.quote(base + '.lock')}; fi"
    )


def _stage_inputs_v1(
    scheduler: Any,
    *,
    include_selection_output: bool,
    profile: RouteCampaignProfileV1 = D6_PROFILE,
) -> None:
    if not NATIVE_SEED_RUNNER_LOCAL.is_file():
        raise FileNotFoundError(
            "D6 native seed runner is not installed: "
            f"{NATIVE_SEED_RUNNER_LOCAL}"
        )
    missing = [
        relative
        for relative in D6_SOURCE_RELATIVES
        if not (ROOT / relative).is_file()
    ]
    if missing:
        raise FileNotFoundError(
            "D6 source closure is incomplete: " + ", ".join(missing)
        )
    if not D6_BRIDGE_LOCAL.is_file():
        raise FileNotFoundError(D6_BRIDGE_LOCAL)
    authority_remote = _profile_remote_path_v1(
        profile, profile.authority_filename
    )
    selection_remote = _profile_remote_path_v1(
        profile, profile.selection_output_filename
    )
    authority_local = _profile_local_path_v1(
        profile, profile.authority_filename
    )
    selection_local = _profile_local_path_v1(
        profile, profile.selection_output_filename
    )
    directories = sorted(
        {
            str(Path(RUNTIME, relative).parent).replace("\\", "/")
            for relative in D6_SOURCE_RELATIVES
        }
        | {f"{RUNTIME}/bin", str(Path(authority_remote).parent).replace("\\", "/")}
    )
    rc, _stdout, stderr = scheduler.run_on(
        NODES[0],
        shlex.join(["mkdir", "-p", *directories]),
        timeout=60,
        check=False,
    )
    if rc:
        raise RuntimeError(f"cannot prepare D6 runtime directories: {stderr[-2000:]}")
    for relative in D6_SOURCE_RELATIVES:
        _rsync_file_v1(
            scheduler, ROOT / relative, f"{RUNTIME}/{relative}"
        )
    _rsync_file_v1(scheduler, D6_BRIDGE_LOCAL, D6_BRIDGE_REMOTE)
    rc, _stdout, stderr = scheduler.run_on(
        NODES[0],
        shlex.join(["chmod", "u+x", D6_BRIDGE_REMOTE]),
        timeout=30,
        check=False,
    )
    if rc:
        raise RuntimeError(f"cannot mark D6 bridge executable: {stderr[-2000:]}")
    _rsync_file_v1(scheduler, authority_local, authority_remote)
    if include_selection_output:
        _rsync_file_v1(scheduler, selection_local, selection_remote)


def _run_node_batch_v1(
    scheduler: Any,
    plan: CampaignPlanV1,
    node: str,
    specs: Sequence[SeedShardSpecV1],
    *,
    authority_sha256: str,
    selection_receipt_sha256: str | None,
) -> None:
    command = build_node_batch_command_v1(
        plan,
        specs,
        authority_sha256=authority_sha256,
        selection_receipt_sha256=selection_receipt_sha256,
    )
    status = _build_detached_node_status_v1(plan, node, specs)

    def read_status() -> str:
        rc, stdout, stderr = _run_control_command_v1(scheduler, node, status, timeout=30)
        if rc:
            raise RuntimeError(f"cannot read {plan.phase} batch on {node}: {stderr[-3000:]}")
        return stdout.strip()

    def start() -> None:
        # The full 128/512-seed batch exceeds SSH's single-argument limit after
        # shell quoting. Transfer it as a file, keeping control RPCs short.
        script_path = _stage_node_batch_script_v1(scheduler, plan, node, command)
        launch = _build_detached_node_launch_v1(plan, node, script_path)
        rc, _stdout, stderr = _run_control_command_v1(scheduler, node, launch, timeout=30)
        if rc:
            raise RuntimeError(f"cannot launch {plan.phase} batch on {node}: {stderr[-3000:]}")

    state = read_status()
    if state == "COMPLETE":
        return
    if state != "RUNNING":
        start()  # Explicit resume retries a failed/interrupted batch's missing shards.
    while True:
        state = read_status()
        if state == "COMPLETE":
            return
        if state.startswith("DONE "):
            code = int(state.split()[1])
            if code == 0:
                return
            log = f"{plan.remote_result_dir}/{node}.batch.log"
            _rc, stdout, stderr = _run_control_command_v1(
                scheduler, node, shlex.join(("tail", "-n", "30", log)), timeout=30)
            raise RuntimeError(f"{plan.phase} native batch on {node} failed (rc={code}): "
                               f"{stderr[-3000:] or stdout[-8000:]}")
        if state == "INTERRUPTED":
            start()
        elif state != "RUNNING":
            raise RuntimeError(f"unknown {plan.phase} batch state on {node}: {state}")
        time.sleep(15)


def _fetch_seed_results_v1(
    scheduler: Any,
    plan: CampaignPlanV1,
    specs: Sequence[SeedShardSpecV1],
) -> dict[str, Mapping[str, Any]]:
    command = shlex.join(
        ["cat", *(_seed_result_path(plan, spec) for spec in specs)]
    )
    rc, stdout, stderr = scheduler.run_on(
        NODES[0], command, timeout=180, check=False
    )
    if rc:
        raise RuntimeError(f"cannot fetch {plan.phase} shards: {stderr[-3000:]}")
    lines = [line for line in stdout.splitlines() if line.strip()]
    if len(lines) != len(specs):
        raise RuntimeError(
            f"expected {len(specs)} {plan.phase} shards, got {len(lines)}"
        )
    results: dict[str, Mapping[str, Any]] = {}
    for spec, line in zip(specs, lines):
        value = json.loads(line)
        if not isinstance(value, Mapping):
            raise RuntimeError(f"{spec.job_id} shard is not an object")
        results[spec.job_id] = value
    return results


_FORBIDDEN_SHARD_KEYS = {
    "accepted_execution_trace",
    "runtime_audit",
    "candidate_manifests",
    "candidate_panel",
    "campaign_authority",
    "native_route_case",
}


def _allowed_candidate_ids_v1(
    plan: CampaignPlanV1,
    authority: Mapping[str, Any],
    selection_output: Mapping[str, Any] | None,
) -> set[str]:
    contract = authority["selection_contract"]
    manifests = contract["candidate_manifests"]
    if plan.phase == SELECTION:
        return {row["candidate_id"] for row in manifests}
    if not isinstance(selection_output, Mapping):
        raise ValueError("heldout validation requires the selection output")
    receipt = selection_output.get("selection_receipt")
    frozen = receipt.get("frozen_candidate") if isinstance(receipt, Mapping) else None
    if not isinstance(frozen, Mapping):
        raise ValueError("selection output lacks its frozen candidate")
    return {contract["retention_candidate_id"], frozen["candidate_id"]}


def _validated_shard_rows_v1(
    plan: CampaignPlanV1,
    specs: Sequence[SeedShardSpecV1],
    results: Mapping[str, Mapping[str, Any]],
    *,
    expected_identities: Mapping[str, Mapping[str, Any]],
    authority: Mapping[str, Any],
    selection_output: Mapping[str, Any] | None,
) -> list[JSONMap]:
    profile = _profile_for_plan_v1(plan)
    validate_campaign_authority_v1(authority, profile=profile)
    if set(results) != {spec.job_id for spec in specs}:
        raise ValueError("seed shard identities differ from the frozen plan")
    allowed_ids = _allowed_candidate_ids_v1(plan, authority, selection_output)
    if len(allowed_ids) != plan.lane_count:
        raise ValueError("allowed candidate lane count drifted")
    rows: list[JSONMap] = []
    for spec in specs:
        shard = results[spec.job_id]
        expected = expected_identities[spec.job_id]
        if {field: shard.get(field) for field in expected} != expected:
            raise ValueError(f"{spec.job_id} has a stale shard identity")
        if _FORBIDDEN_SHARD_KEYS & set(shard):
            raise ValueError(f"{spec.job_id} retained bulky authority or traces")
        endpoint_rows = shard.get("endpoint_rows")
        if not isinstance(endpoint_rows, list) or len(endpoint_rows) != plan.lane_count:
            raise ValueError(f"{spec.job_id} has the wrong endpoint lane count")
        if any(
            not isinstance(row, Mapping)
            or row.get("schema") != ROW_SCHEMA
            or _FORBIDDEN_SHARD_KEYS & set(row)
            for row in endpoint_rows
        ):
            raise ValueError(f"{spec.job_id} endpoint rows are not compact")
        # Legacy D6 shards remain readable and are never backfilled.  Every
        # newly emitted row carries this field; if present it is validated
        # strictly, and valid endpoints must have captured evidence.
        for row in endpoint_rows:
            phenotype = row.get("successor_execution_phenotype")
            if phenotype is None:
                if profile.require_execution_phenotype:
                    raise ValueError(
                        f"{spec.job_id} lacks required execution phenotype"
                    )
                continue
            try:
                validate_successor_execution_phenotype_v1(
                    phenotype,
                    require_captured=row.get("technical_valid") is True,
                )
            except OfflineRouteExecutionPhenotypeV1Error as error:
                raise ValueError(
                    f"{spec.job_id} has an invalid execution phenotype"
                ) from error
        lane_ids = [row.get("candidate_id") for row in endpoint_rows]
        if len(set(lane_ids)) != plan.lane_count or set(lane_ids) != allowed_ids:
            raise ValueError(f"{spec.job_id} candidate lane identities drifted")
        expected_pair = {
            "simulator_seed": spec.simulator_seed,
            "teammate_seed": spec.teammate_seed,
        }
        if any(
            row.get("cohort") != plan.phase
            or {
                "simulator_seed": row.get("simulator_seed"),
                "teammate_seed": row.get("teammate_seed"),
            }
            != expected_pair
            for row in endpoint_rows
        ):
            raise ValueError(f"{spec.job_id} endpoint seed/cohort drifted")
        summary = shard.get("runtime_summary")
        if not isinstance(summary, Mapping) or set(summary) != {
            "wall_seconds",
            "lane_count",
            "parallel_lane_workers",
            "technical_valid_lane_count",
            "technical_invalid_lane_count",
        }:
            raise ValueError(f"{spec.job_id} lacks its compact runtime summary")
        if summary.get("lane_count") != plan.lane_count or (
            summary.get("technical_valid_lane_count", 0)
            + summary.get("technical_invalid_lane_count", 0)
            != plan.lane_count
        ):
            raise ValueError(f"{spec.job_id} runtime lane accounting drifted")
        if summary.get("parallel_lane_workers") != min(
            spec.lane_workers, plan.lane_count
        ):
            raise ValueError(f"{spec.job_id} worker bound drifted")
        rows.extend(dict(row) for row in endpoint_rows)
    return rows


def _merge_selection_v1(
    *,
    authority: Mapping[str, Any],
    authority_sha256: str,
    specs: Sequence[SeedShardSpecV1],
    results: Mapping[str, Mapping[str, Any]],
    expected_identities: Mapping[str, Mapping[str, Any]],
    profile: RouteCampaignProfileV1 = D6_PROFILE,
) -> JSONMap:
    plans = campaign_plans_v1(profile)
    selection_plan = plans[SELECTION]
    rows = _validated_shard_rows_v1(
        selection_plan,
        specs,
        results,
        expected_identities=expected_identities,
        authority=authority,
        selection_output=None,
    )
    if profile in (*D12_PROFILES, *D13_PROFILES, *D14_PROFILES):
        from o2o_dps.offline_route_mean_selection_v1 import select_mean_successor_candidate_v1
        receipt = select_mean_successor_candidate_v1(
            contract=authority["selection_contract"], selection_rows=rows,
            protocol=authority["mean_evaluation_protocol"],
        )
    else:
        receipt = select_d6_successor_candidate_v1(
            contract=authority["selection_contract"], selection_rows=rows
        )
    output = {
        "schema": profile.selection_output_schema,
        "status": profile.selection_status,
        "campaign_profile_id": profile.profile_id,
        "implementation_revision": profile.implementation_revision,
        "campaign_id": selection_plan.campaign_id,
        "campaign_authority_sha256": authority_sha256,
        "selection_receipt": receipt,
        "endpoint_rows": rows,
        "contracts": {
            "one_paired_seed_per_shard": True,
            "candidate_authority_embedded_in_shard": False,
            "candidate_generation_inside_shard": False,
            "heldout_rows_consumed": 0,
        },
    }
    if profile.require_execution_phenotype:
        by_candidate: dict[str, list[JSONMap]] = {}
        for row in rows:
            by_candidate.setdefault(row["candidate_id"], []).append(row)
        captured_ids = {
            candidate_id
            for candidate_id, candidate_rows in by_candidate.items()
            if all(
                row["successor_execution_phenotype"]["status"] == CAPTURED
                for row in candidate_rows
            )
        }
        groups = group_runtime_equivalent_candidates_v1(
            [row for row in rows if row["candidate_id"] in captured_ids]
        )
        excluded: list[JSONMap] = []
        for candidate_id in sorted(set(by_candidate) - captured_ids):
            candidate_rows = by_candidate[candidate_id]
            invalid_reasons: dict[str, int] = {}
            for row in candidate_rows:
                if row["technical_valid"] is False:
                    reason = str(row.get("technical_invalid_reason") or "REPLAY_INVALID")
                    invalid_reasons[reason] = invalid_reasons.get(reason, 0) + 1
            excluded.append(
                {
                    "candidate_id": candidate_id,
                    "uncaptured_seed_count": sum(
                        row["successor_execution_phenotype"]["status"] != CAPTURED
                        for row in candidate_rows
                    ),
                    "technical_invalid_reason_counts": dict(sorted(invalid_reasons.items())),
                }
            )
        groups["total_candidate_count"] = len(by_candidate)
        groups["excluded_candidate_count"] = len(excluded)
        groups["excluded_candidates"] = excluded
        output["runtime_equivalence_groups"] = groups
    return output


def _merge_heldout_v1(
    *,
    authority: Mapping[str, Any],
    authority_sha256: str,
    selection_output: Mapping[str, Any],
    selection_output_sha256: str,
    specs: Sequence[SeedShardSpecV1],
    results: Mapping[str, Mapping[str, Any]],
    expected_identities: Mapping[str, Mapping[str, Any]],
    profile: RouteCampaignProfileV1 = D6_PROFILE,
) -> JSONMap:
    plans = campaign_plans_v1(profile)
    heldout_plan = plans[HELDOUT]
    if selection_output.get("campaign_authority_sha256") != authority_sha256:
        raise ValueError("selection output names a different campaign authority")
    rows = _validated_shard_rows_v1(
        heldout_plan,
        specs,
        results,
        expected_identities=expected_identities,
        authority=authority,
        selection_output=selection_output,
    )
    if profile in (*D12_PROFILES, *D13_PROFILES, *D14_PROFILES):
        from o2o_dps.offline_route_mean_selection_v1 import evaluate_mean_frozen_candidate_heldout_v1
        receipt = evaluate_mean_frozen_candidate_heldout_v1(
            contract=authority["selection_contract"],
            selection_receipt=selection_output["selection_receipt"], heldout_rows=rows,
            protocol=authority["mean_evaluation_protocol"],
        )
    else:
        receipt = evaluate_d6_frozen_candidate_heldout_v1(
            contract=authority["selection_contract"],
            selection_receipt=selection_output["selection_receipt"], heldout_rows=rows,
        )
    return {
        "schema": profile.heldout_output_schema,
        "status": profile.heldout_status,
        "campaign_profile_id": profile.profile_id,
        "implementation_revision": profile.implementation_revision,
        "campaign_id": heldout_plan.campaign_id,
        "campaign_authority_sha256": authority_sha256,
        "selection_output_sha256": selection_output_sha256,
        "selection_receipt": selection_output["selection_receipt"],
        "heldout_receipt": receipt,
        "endpoint_rows": rows,
        "contracts": {
            "one_paired_seed_per_shard": True,
            "candidate_authority_embedded_in_shard": False,
            "candidate_generation_inside_shard": False,
            "winner_frozen_before_heldout": True,
            "heldout_can_reselect": False,
        },
    }


def _execute_plan_v1(
    scheduler: Any,
    plan: CampaignPlanV1,
    *,
    resume: bool,
    authority_sha256: str,
    selection_receipt_sha256: str | None,
    authority: Mapping[str, Any],
) -> tuple[
    tuple[SeedShardSpecV1, ...],
    dict[str, Mapping[str, Any]],
    dict[str, JSONMap],
]:
    specs = build_seed_shard_specs_v1(plan)
    expected = {
        spec.job_id: _expected_shard_identity_v1(
            plan,
            spec,
            authority_sha256=authority_sha256,
            selection_receipt_sha256=selection_receipt_sha256,
            authority=authority,
        )
        for spec in specs
    }
    _prepare_remote_dir_v1(scheduler, plan, resume=resume)
    if resume:
        _resume_preflight_v1(scheduler, plan, specs, expected)
    by_node = {
        node: tuple(spec for spec in specs if spec.node == node) for node in NODES
    }
    with ThreadPoolExecutor(max_workers=len(NODES)) as pool:
        futures = {
            pool.submit(
                _run_node_batch_v1,
                scheduler,
                plan,
                node,
                node_specs,
                authority_sha256=authority_sha256,
                selection_receipt_sha256=selection_receipt_sha256,
            ): node
            for node, node_specs in by_node.items()
            if node_specs
        }
        for future in as_completed(futures):
            future.result()
    return specs, _fetch_seed_results_v1(scheduler, plan, specs), expected


def _selection_stdout_summary_v1(selection_output: Mapping[str, Any]) -> JSONMap:
    receipt = selection_output["selection_receipt"]
    summary: JSONMap = {
        "status": selection_output["status"],
        "selection_status": receipt["status"],
        "nomination_decision": receipt["nomination_decision"],
        "frozen_candidate_id": receipt["frozen_candidate"]["candidate_id"],
        "selection_seed_pair_count": receipt["selection_seed_pair_count"],
        "endpoint_row_count": len(selection_output.get("endpoint_rows", ())),
        "aggregate_feasible_candidate_count": len(
            receipt["aggregate_feasible_candidate_ids"]
        ),
        "paired_support_eligible_candidate_count": len(
            receipt["paired_support_nomination_eligible_candidate_ids"]
        ),
    }
    groups = selection_output.get("runtime_equivalence_groups")
    if isinstance(groups, Mapping):
        summary["runtime_equivalence_group_count"] = groups[
            "runtime_equivalence_group_count"
        ]
    return summary


def main(profile: RouteCampaignProfileV1 = D6_PROFILE) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--phase", choices=(SELECTION, HELDOUT, "full"), default="full"
    )
    parser.add_argument("--plan-only", action="store_true")
    parser.add_argument("--resume", action="store_true")
    args = parser.parse_args()
    phases = (SELECTION, HELDOUT) if args.phase == "full" else (args.phase,)
    plans = campaign_plans_v1(profile)
    authority_local = _profile_local_path_v1(
        profile, profile.authority_filename
    )
    selection_output_local = _profile_local_path_v1(
        profile, profile.selection_output_filename
    )
    heldout_output_local = _profile_local_path_v1(
        profile, profile.heldout_output_filename
    )
    if args.plan_only:
        print(
            json.dumps(
                plan_receipt_v1(phases, profile=profile), ensure_ascii=False
            )
        )
        return 0

    authority = load_campaign_authority_v1(authority_local, profile=profile)
    authority_sha256 = _sha256_file_v1(authority_local)
    if not NATIVE_SEED_RUNNER_LOCAL.is_file():
        raise FileNotFoundError(
            "remote D6 execution is waiting for the final native route seed runner: "
            f"{NATIVE_SEED_RUNNER_LOCAL}"
        )

    sys.path.insert(0, str(Path.home() / "mine_code/scheduleurm/skill"))
    import scheduler

    if SELECTION in phases:
        _stage_inputs_v1(
            scheduler, include_selection_output=False, profile=profile
        )
        specs, results, expected = _execute_plan_v1(
            scheduler,
            plans[SELECTION],
            resume=args.resume,
            authority_sha256=authority_sha256,
            selection_receipt_sha256=None,
            authority=authority,
        )
        selection_output = _merge_selection_v1(
            authority=authority,
            authority_sha256=authority_sha256,
            specs=specs,
            results=results,
            expected_identities=expected,
            profile=profile,
        )
        selection_output_local.parent.mkdir(parents=True, exist_ok=True)
        selection_output_local.write_text(
            json.dumps(selection_output, ensure_ascii=False, indent=2) + "\n",
            encoding="utf-8",
        )
    else:
        selection_output = json.loads(
            selection_output_local.read_text(encoding="utf-8")
        )

    if HELDOUT in phases:
        if _selection_retained_baseline_v1(
            authority, selection_output, profile=profile
        ):
            print(
                json.dumps(
                    {
                        "status": profile.retained_status,
                        "selection_output": str(selection_output_local),
                        "selection": _selection_stdout_summary_v1(selection_output),
                        "heldout_executed": False,
                        "next_action": "EXPAND_OR_REVISE_SUCCESSOR_SEARCH",
                    },
                    ensure_ascii=False,
                )
            )
            return 0
        selection_sha256 = _selection_receipt_sha256_v1(
            selection_output_local, profile=profile
        )
        _stage_inputs_v1(
            scheduler, include_selection_output=True, profile=profile
        )
        specs, results, expected = _execute_plan_v1(
            scheduler,
            plans[HELDOUT],
            resume=args.resume,
            authority_sha256=authority_sha256,
            selection_receipt_sha256=selection_sha256,
            authority=authority,
        )
        heldout_output = _merge_heldout_v1(
            authority=authority,
            authority_sha256=authority_sha256,
            selection_output=selection_output,
            selection_output_sha256=selection_sha256,
            specs=specs,
            results=results,
            expected_identities=expected,
            profile=profile,
        )
        heldout_output_local.parent.mkdir(parents=True, exist_ok=True)
        heldout_output_local.write_text(
            json.dumps(heldout_output, ensure_ascii=False, indent=2) + "\n",
            encoding="utf-8",
        )
        print(
            json.dumps(
                {
                    "status": heldout_output["status"],
                    "selection_output": str(selection_output_local),
                    "heldout_output": str(heldout_output_local),
                    "frozen_candidate_id": heldout_output["heldout_receipt"][
                        "frozen_candidate"
                    ]["candidate_id"],
                    "promotion_decision": heldout_output["heldout_receipt"][
                        "promotion_decision"
                    ],
                },
                ensure_ascii=False,
            )
        )
    else:
        print(
            json.dumps(
                {
                    "status": selection_output["status"],
                    "selection_output": str(selection_output_local),
                    "selection": _selection_stdout_summary_v1(selection_output),
                },
                ensure_ascii=False,
            )
        )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
