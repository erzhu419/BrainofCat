"""Freeze a new paired-seed campaign isolating donor timing and tail choices."""

from __future__ import annotations

from copy import deepcopy
import json
from pathlib import Path
from typing import Any, Mapping

from .offline_route_campaign_profile_v1 import D8_PROFILE, D9_PROFILE
from .offline_route_d6_selection_v1 import (
    build_two_wave_selection_contract_from_manifests_v1,
)
from .offline_route_d7_campaign_authority_v1 import (
    D6_AUTHORITY_RELATIVE_PATH,
    RESULTS_RELATIVE,
    _retention_manifest,
    validate_d6_compact_base_authority_v1,
)
from .offline_route_d9_factorial_panel_v1 import (
    SEARCHED_COUNT,
    build_d9_factorial_panel_v1,
)
from .offline_wave_searched_program_v1 import searched_wave_program_from_dict_v1


ROOT = Path(__file__).resolve().parents[1]
RECEIPT_SCHEMA = "offline_route_d9_campaign_authority/v1/derivation_receipt"
TAIL_SUFFIX = "::d8-candidate-0008"
WAIT_SUFFIX = "::d8-candidate-0007"


def _donor_manifest(authority: Mapping[str, Any], suffix: str) -> Mapping[str, Any]:
    matches = [
        row
        for row in authority["selection_contract"]["candidate_manifests"]
        if row["candidate_id"].endswith(suffix)
    ]
    if len(matches) != 1:
        raise ValueError(f"D8 donor diagnostic {suffix} is absent")
    return matches[0]


def derive_d9_campaign_authority_v1(
    d6_base_authority: Mapping[str, Any],
    d8_authority: Mapping[str, Any],
    d8_selection_output: Mapping[str, Any],
) -> dict[str, Any]:
    """Freeze a factorial panel, the unchanged route, and untouched new seeds."""

    from scripts import development_offline_route_d6_remote_v1 as remote

    base = validate_d6_compact_base_authority_v1(d6_base_authority)
    d8 = remote.validate_campaign_authority_v1(d8_authority, profile=D8_PROFILE)
    receipt = d8_selection_output.get("selection_receipt")
    retention = _retention_manifest(base)
    if (
        d8_selection_output.get("schema") != D8_PROFILE.selection_output_schema
        or d8_selection_output.get("status") != D8_PROFILE.selection_status
        or not isinstance(receipt, Mapping)
        or receipt.get("frozen_candidate", {}).get("candidate_id")
        != retention["candidate_id"]
    ):
        raise ValueError("D8 selection did not retain the common route baseline")
    route = base["selection_contract"]["route"]
    if d8["selection_contract"]["route"] != route:
        raise ValueError("D8 route differs from the frozen D6 route")
    tail = _donor_manifest(d8, TAIL_SUFFIX)
    wait = _donor_manifest(d8, WAIT_SUFFIX)
    panel = build_d9_factorial_panel_v1(
        searched_wave_program_from_dict_v1(retention["program"]),
        searched_wave_program_from_dict_v1(tail["program"]),
        searched_wave_program_from_dict_v1(wait["program"]),
    )
    if panel["candidate_count"] != SEARCHED_COUNT:
        raise AssertionError("D9 panel count differs from the frozen profile")
    selection = D9_PROFILE.selection.seed_pairs(D9_PROFILE.partner_seed_offset)
    heldout = D9_PROFILE.heldout.seed_pairs(D9_PROFILE.partner_seed_offset)
    contract = build_two_wave_selection_contract_from_manifests_v1(
        campaign_id=D9_PROFILE.campaign_id,
        predecessor_wave_id=route["predecessor_wave_id"],
        successor_wave_id=route["successor_wave_id"],
        route_cooldown_schedule_id=base["selection_contract"][
            "route_cooldown_schedule_id"
        ],
        retention_candidate=retention,
        searched_candidate_manifests=panel["manifests"],
        selection_seed_pairs=selection,
        heldout_seed_pairs=heldout,
        gate_gap_ms=route["gate_gap_ms"],
        successor_horizon_ms=route["successor_horizon_ms"],
    )
    authority = remote.build_campaign_authority_v1(
        selection_contract=contract,
        native_route_case=deepcopy(base["native_route_case"]),
        profile=D9_PROFILE,
    )
    authority["derivation_receipt"] = {
        "schema": RECEIPT_SCHEMA,
        "base_d6_authority": D6_AUTHORITY_RELATIVE_PATH,
        "d8_authority": f"{RESULTS_RELATIVE}/{D8_PROFILE.authority_filename}",
        "d8_selection_output": (
            f"{RESULTS_RELATIVE}/{D8_PROFILE.selection_output_filename}"
        ),
        "d8_diagnostics_promoted": False,
        "d8_tail_diagnostic_candidate_id": tail["candidate_id"],
        "d8_wait_diagnostic_candidate_id": wait["candidate_id"],
        "panel_coverage": panel["coverage"],
        "same_native_route_and_cooldown_owner_as_d6": True,
        "same_focal_build_for_all_lanes": True,
        "offline_start_timing_and_tail_priorities_separately_tested": True,
    }
    return remote.validate_campaign_authority_v1(authority, profile=D9_PROFILE)


def build_d9_campaign_authority_from_files_v1(*, root: Path = ROOT) -> dict[str, Any]:
    results = root / RESULTS_RELATIVE
    return derive_d9_campaign_authority_v1(
        json.loads((root / D6_AUTHORITY_RELATIVE_PATH).read_text(encoding="utf-8")),
        json.loads((results / D8_PROFILE.authority_filename).read_text(encoding="utf-8")),
        json.loads(
            (results / D8_PROFILE.selection_output_filename).read_text(
                encoding="utf-8"
            )
        ),
    )
