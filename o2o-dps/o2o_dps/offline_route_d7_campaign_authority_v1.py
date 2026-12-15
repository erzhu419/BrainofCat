"""Derive D7 from the compact frozen D6 route authority.

Only the D6 native route case, route invariants, and retention program are
reused. The corrected successor panel and disjoint D7 cohorts are rebuilt in
memory; Chronicle Stage-5 records are not reopened.
"""

from __future__ import annotations

from copy import deepcopy
import json
from pathlib import Path
from typing import Any, Mapping

from .offline_route_campaign_profile_v1 import (
    D6_PROFILE,
    D7_PROFILE,
    RouteCampaignProfileV1,
)
from .offline_route_d6_selection_v1 import (
    CONTRACT_SCHEMA,
    build_d6_two_wave_selection_contract_v1,
)
from .offline_wave_d6_candidate_panel_v1 import (
    DEFAULT_CANDIDATE_BUDGET,
    SCHEMA as CANDIDATE_PANEL_SCHEMA,
    build_d6_single_wave_candidate_panel_v1,
)
from .offline_wave_searched_program_v1 import (
    searched_wave_behavior_key_v1,
    searched_wave_program_from_dict_v1,
)


JSONMap = dict[str, Any]

SCHEMA = D7_PROFILE.authority_schema
DERIVATION_RECEIPT_SCHEMA = "offline_route_d7_campaign_authority/v1/derivation_receipt"
IMPLEMENTATION_REVISION = D7_PROFILE.implementation_revision
D6_AUTHORITY_SCHEMA = D6_PROFILE.authority_schema
D6_IMPLEMENTATION_REVISION = D6_PROFILE.implementation_revision
D6_CAMPAIGN_ID = D6_PROFILE.campaign_id
D6_NEGATIVE_EVIDENCE_STATUS = "HELDOUT_EXACT_TIE_NO_GENERALIZATION"
D7_CAMPAIGN_ID = D7_PROFILE.campaign_id
D7_CANDIDATE_ID_PREFIX = "d7-candidate"

ROOT = Path(__file__).resolve().parents[1]
RESULTS_RELATIVE = "results/offline-wave-policy-v1"
D6_AUTHORITY_RELATIVE_PATH = (
    f"{RESULTS_RELATIVE}/{D6_PROFILE.authority_filename}"
)
D7_AUTHORITY_RELATIVE_PATH = (
    f"{RESULTS_RELATIVE}/{D7_PROFILE.authority_filename}"
)
D7_SELECTION_OUTPUT_RELATIVE_PATH = (
    f"{RESULTS_RELATIVE}/{D7_PROFILE.selection_output_filename}"
)
D7_HELDOUT_OUTPUT_RELATIVE_PATH = (
    f"{RESULTS_RELATIVE}/{D7_PROFILE.heldout_output_filename}"
)


class OfflineRouteD7CampaignAuthorityV1Error(ValueError):
    """The compact D6 base or derived D7 authority is inconsistent."""


def _mapping(value: object, label: str) -> Mapping[str, Any]:
    if not isinstance(value, Mapping):
        raise OfflineRouteD7CampaignAuthorityV1Error(f"{label} must be an object")
    return value


def _json_copy(value: object) -> Any:
    return json.loads(json.dumps(value, ensure_ascii=False, allow_nan=False))


def _pair_rows(pairs: tuple[tuple[int, int], ...]) -> list[JSONMap]:
    return [
        {"simulator_seed": simulator, "teammate_seed": teammate}
        for simulator, teammate in pairs
    ]


def _profile_pairs(
    profile: RouteCampaignProfileV1, phase: str
) -> tuple[tuple[int, int], ...]:
    if phase == "selection":
        cohort = profile.selection
    elif phase == "heldout":
        cohort = profile.heldout
    else:
        raise ValueError(f"unsupported campaign phase: {phase!r}")
    return cohort.seed_pairs(profile.partner_seed_offset)


def _candidate_budget(profile: RouteCampaignProfileV1) -> int:
    budget = profile.selection.lane_count - 1
    if budget != DEFAULT_CANDIDATE_BUDGET:
        raise OfflineRouteD7CampaignAuthorityV1Error(
            "D7 profile must freeze 256 searched lanes plus retention"
        )
    return budget


def _profile_receipt(profile: RouteCampaignProfileV1) -> JSONMap:
    return {
        "profile_id": profile.profile_id,
        "authority_schema": profile.authority_schema,
        "implementation_revision": profile.implementation_revision,
        "runner_interface_revision": profile.runner_interface_revision,
        "campaign_id": profile.campaign_id,
        "candidate_id_prefix": D7_CANDIDATE_ID_PREFIX,
        "candidate_budget": _candidate_budget(profile),
        "artifact_paths": {
            "authority": f"{RESULTS_RELATIVE}/{profile.authority_filename}",
            "selection_output": (
                f"{RESULTS_RELATIVE}/{profile.selection_output_filename}"
            ),
            "heldout_output": (
                f"{RESULTS_RELATIVE}/{profile.heldout_output_filename}"
            ),
        },
        "expansion_ids": {
            "selection": profile.selection.expansion_id,
            "heldout": profile.heldout.expansion_id,
        },
        "seed_partner_offset": profile.partner_seed_offset,
        "paired_seed_cohorts": {
            "selection": _pair_rows(_profile_pairs(profile, "selection")),
            "heldout": _pair_rows(_profile_pairs(profile, "heldout")),
        },
        "lane_counts": {
            "selection": profile.selection.lane_count,
            "heldout": profile.heldout.lane_count,
        },
        "lane_workers": {
            "selection": profile.selection.lane_workers,
            "heldout": profile.heldout.lane_workers,
        },
        "remote_node_cache_root": profile.remote_node_cache_root,
        "require_execution_phenotype": profile.require_execution_phenotype,
    }


def _remote_authority_api() -> Any:
    from scripts import development_offline_route_d6_remote_v1 as remote

    return remote


def _retention_manifest(base: Mapping[str, Any]) -> JSONMap:
    contract = _mapping(base.get("selection_contract"), "D6 selection_contract")
    manifests = contract.get("candidate_manifests")
    if not isinstance(manifests, list):
        raise OfflineRouteD7CampaignAuthorityV1Error(
            "D6 authority lacks candidate manifests"
        )
    rows = [
        row
        for row in manifests
        if isinstance(row, Mapping) and row.get("role") == "RETENTION"
    ]
    if len(rows) != 1:
        raise OfflineRouteD7CampaignAuthorityV1Error(
            "D6 authority must contain exactly one retention manifest"
        )
    row = rows[0]
    try:
        program = searched_wave_program_from_dict_v1(row.get("program"))
    except (TypeError, ValueError) as error:
        raise OfflineRouteD7CampaignAuthorityV1Error(
            "D6 retention program is invalid"
        ) from error
    if (
        row.get("candidate_id") != program.program_id
        or row.get("behavior_key") != searched_wave_behavior_key_v1(program)
        or contract.get("retention_candidate_id") != program.program_id
    ):
        raise OfflineRouteD7CampaignAuthorityV1Error(
            "D6 retention identity is inconsistent"
        )
    return {
        "candidate_id": program.program_id,
        "behavior_key": row["behavior_key"],
        "role": "RETENTION",
        "program": program.to_dict(),
    }


def validate_d6_compact_base_authority_v1(value: Mapping[str, Any]) -> JSONMap:
    """Validate the compact fields D7 is allowed to inherit."""

    base = _mapping(value, "D6 authority")
    if (
        base.get("schema") != D6_PROFILE.authority_schema
        or base.get("implementation_revision") != D6_PROFILE.implementation_revision
    ):
        raise OfflineRouteD7CampaignAuthorityV1Error(
            "D7 requires the frozen D6 compact campaign authority"
        )
    contract = _mapping(base.get("selection_contract"), "D6 selection_contract")
    if (
        contract.get("schema") != CONTRACT_SCHEMA
        or contract.get("campaign_id") != D6_PROFILE.campaign_id
    ):
        raise OfflineRouteD7CampaignAuthorityV1Error(
            "D6 base selection contract identity drifted"
        )
    route = _mapping(contract.get("route"), "D6 route")
    route_fields = {
        "predecessor_wave_id",
        "successor_wave_id",
        "gate_gap_ms",
        "successor_horizon_ms",
    }
    if set(route) != route_fields or any(route.get(field) is None for field in route_fields):
        raise OfflineRouteD7CampaignAuthorityV1Error(
            "D6 compact route invariants are incomplete"
        )
    retention = _retention_manifest(base)
    native = _mapping(base.get("native_route_case"), "D6 native_route_case")
    template = _mapping(native.get("route_template"), "D6 route_template")
    cells = template.get("cells")
    successor = (
        next(
            (
                row
                for row in cells
                if isinstance(row, Mapping)
                and row.get("wave_id") == route["successor_wave_id"]
            ),
            None,
        )
        if isinstance(cells, list)
        else None
    )
    if (
        native.get("native_execution_ready") is not True
        or not isinstance(cells, list)
        or len(cells) != 2
        or successor is None
        or successor.get("searched_program") != retention["program"]
    ):
        raise OfflineRouteD7CampaignAuthorityV1Error(
            "D6 native route environment/retention binding drifted"
        )
    return _json_copy(base)


def load_d6_compact_base_authority_v1(
    path: Path = ROOT / D6_AUTHORITY_RELATIVE_PATH,
) -> JSONMap:
    return validate_d6_compact_base_authority_v1(
        json.loads(path.read_text(encoding="utf-8"))
    )


def _derivation_receipt(
    profile: RouteCampaignProfileV1, panel: Mapping[str, Any]
) -> JSONMap:
    return {
        "schema": DERIVATION_RECEIPT_SCHEMA,
        "profile": _profile_receipt(profile),
        "base_d6_authority": {
            "relative_path": D6_AUTHORITY_RELATIVE_PATH,
            "schema": D6_PROFILE.authority_schema,
            "implementation_revision": D6_PROFILE.implementation_revision,
            "campaign_id": D6_PROFILE.campaign_id,
        },
        "d6_evidence_disposition": {
            "status": D6_NEGATIVE_EVIDENCE_STATUS,
            "searched_winner_promoted": False,
            "d6_authority_or_results_overwritten": False,
        },
        "data_access": {
            "compact_d6_authority_loaded": True,
            "chronicle_stage5_or_raw_offline_data_reopened": False,
        },
        "preserved_from_d6": {
            "native_route_case_without_mutation": True,
            "retention_manifest_without_mutation": True,
            "route_invariants_without_mutation": True,
            "route_cooldown_schedule_without_mutation": True,
        },
        "rebuilt_for_d7": {
            "successor_candidate_panel": True,
            "selection_contract": True,
            "paired_seed_cohorts": True,
        },
        "candidate_panel": {
            "schema": panel["schema"],
            "candidate_id_prefix": D7_CANDIDATE_ID_PREFIX,
            "coverage_receipt": deepcopy(panel["coverage_receipt"]),
        },
    }


def derive_d7_campaign_authority_v1(
    base_authority: Mapping[str, Any],
    *,
    profile: RouteCampaignProfileV1 = D7_PROFILE,
) -> JSONMap:
    """Rebuild only the successor panel/contract from the compact D6 base."""

    base = validate_d6_compact_base_authority_v1(base_authority)
    retention = _retention_manifest(base)
    contract0 = _mapping(base["selection_contract"], "D6 selection_contract")
    route = _mapping(contract0.get("route"), "D6 route")
    panel = build_d6_single_wave_candidate_panel_v1(
        searched_wave_program_from_dict_v1(retention["program"]),
        horizon_ms=route["successor_horizon_ms"],
        candidate_budget=_candidate_budget(profile),
        candidate_id_prefix=D7_CANDIDATE_ID_PREFIX,
    )
    contract = build_d6_two_wave_selection_contract_v1(
        campaign_id=profile.campaign_id,
        predecessor_wave_id=route["predecessor_wave_id"],
        successor_wave_id=route["successor_wave_id"],
        route_cooldown_schedule_id=contract0["route_cooldown_schedule_id"],
        retention_candidate=retention,
        candidate_panel=panel,
        selection_seed_pairs=_profile_pairs(profile, "selection"),
        heldout_seed_pairs=_profile_pairs(profile, "heldout"),
        gate_gap_ms=route["gate_gap_ms"],
        successor_horizon_ms=route["successor_horizon_ms"],
    )
    remote = _remote_authority_api()
    authority = remote.build_campaign_authority_v1(
        selection_contract=contract,
        native_route_case=deepcopy(base["native_route_case"]),
        profile=profile,
    )
    authority["derivation_receipt"] = _derivation_receipt(profile, panel)
    return validate_d7_campaign_authority_v1(
        authority, base_authority=base, profile=profile
    )


def validate_d7_campaign_authority_v1(
    value: Mapping[str, Any],
    *,
    base_authority: Mapping[str, Any] | None = None,
    profile: RouteCampaignProfileV1 = D7_PROFILE,
) -> JSONMap:
    """Validate remote compatibility and D7-specific derivation evidence."""

    authority = _mapping(value, "D7 authority")
    try:
        _remote_authority_api().validate_campaign_authority_v1(
            authority, profile=profile
        )
    except (TypeError, ValueError) as error:
        raise OfflineRouteD7CampaignAuthorityV1Error(
            "D7 authority fails the remote coordinator contract"
        ) from error
    receipt = _mapping(authority.get("derivation_receipt"), "D7 receipt")
    panel_receipt = _mapping(receipt.get("candidate_panel"), "D7 panel receipt")
    expected = _derivation_receipt(
        profile,
        {
            "schema": CANDIDATE_PANEL_SCHEMA,
            "coverage_receipt": panel_receipt.get("coverage_receipt"),
        },
    )
    if receipt != expected:
        raise OfflineRouteD7CampaignAuthorityV1Error(
            "D7 compact derivation provenance drifted"
        )
    coverage = _mapping(
        panel_receipt.get("coverage_receipt"), "D7 panel coverage"
    )
    if (
        coverage.get("candidate_count") != _candidate_budget(profile)
        or coverage.get("distinct_behavior_count") != _candidate_budget(profile)
        or coverage.get("gap_behavior_candidate_counts")
        != {"WAIT_UNTIL_STEP": 128, "TAIL_FILL_UNTIL_STEP": 128}
        or coverage.get("gap_behavior_stratification_satisfied") is not True
    ):
        raise OfflineRouteD7CampaignAuthorityV1Error(
            "D7 corrected candidate panel coverage drifted"
        )
    manifests = authority["selection_contract"]["candidate_manifests"]
    searched = [row for row in manifests if row.get("role") == "SEARCHED"]
    if any(
        f"::{D7_CANDIDATE_ID_PREFIX}-" not in row.get("candidate_id", "")
        for row in searched
    ):
        raise OfflineRouteD7CampaignAuthorityV1Error(
            "D7 searched candidate identity prefix drifted"
        )
    if base_authority is not None:
        base = validate_d6_compact_base_authority_v1(base_authority)
        base_contract = base["selection_contract"]
        contract = authority["selection_contract"]
        retention = next(row for row in manifests if row.get("role") == "RETENTION")
        if authority["native_route_case"] != base["native_route_case"]:
            raise OfflineRouteD7CampaignAuthorityV1Error(
                "D7 mutated the frozen D6 native environment"
            )
        if retention != _retention_manifest(base):
            raise OfflineRouteD7CampaignAuthorityV1Error(
                "D7 mutated the frozen D6 retention manifest"
            )
        if (
            contract["route"] != base_contract["route"]
            or contract["route_cooldown_schedule_id"]
            != base_contract["route_cooldown_schedule_id"]
        ):
            raise OfflineRouteD7CampaignAuthorityV1Error(
                "D7 mutated frozen D6 route invariants"
            )
    return _json_copy(authority)


def build_actual_d900_d7_campaign_authority_v1(
    *,
    base_path: Path = ROOT / D6_AUTHORITY_RELATIVE_PATH,
    profile: RouteCampaignProfileV1 = D7_PROFILE,
) -> JSONMap:
    return derive_d7_campaign_authority_v1(
        load_d6_compact_base_authority_v1(base_path), profile=profile
    )


__all__ = [
    "D6_AUTHORITY_RELATIVE_PATH",
    "D6_NEGATIVE_EVIDENCE_STATUS",
    "D7_AUTHORITY_RELATIVE_PATH",
    "D7_CAMPAIGN_ID",
    "D7_HELDOUT_OUTPUT_RELATIVE_PATH",
    "D7_PROFILE",
    "D7_SELECTION_OUTPUT_RELATIVE_PATH",
    "IMPLEMENTATION_REVISION",
    "OfflineRouteD7CampaignAuthorityV1Error",
    "SCHEMA",
    "build_actual_d900_d7_campaign_authority_v1",
    "derive_d7_campaign_authority_v1",
    "load_d6_compact_base_authority_v1",
    "validate_d6_compact_base_authority_v1",
    "validate_d7_campaign_authority_v1",
]
