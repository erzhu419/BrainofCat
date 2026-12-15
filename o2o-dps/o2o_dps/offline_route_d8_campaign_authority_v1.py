"""Freeze a d900 wave70 campaign guided by other Fury players' STARTs."""

from __future__ import annotations

from copy import deepcopy
import json
from pathlib import Path
from typing import Any, Mapping

from .offline_route_campaign_profile_v1 import D7_PROFILE, D8_PROFILE
from .offline_route_d6_selection_v1 import (
    build_two_wave_selection_contract_from_manifests_v1,
)
from .offline_route_d7_campaign_authority_v1 import (
    D6_AUTHORITY_RELATIVE_PATH,
    RESULTS_RELATIVE,
    _retention_manifest,
    validate_d6_compact_base_authority_v1,
)
from .offline_route_d8_donor_panel_v1 import (
    FOCAL_GUID,
    SEARCHED_COUNT,
    build_d8_donor_panel_v1,
)
from .offline_wave_searched_program_v1 import searched_wave_program_from_dict_v1


ROOT = Path(__file__).resolve().parents[1]
DONOR_SOURCE_FILENAME = "d900-d8-fury-start-donors-v1.json"
D7_FAST_SUFFIX = "::d7-candidate-0169"
RECEIPT_SCHEMA = "offline_route_d8_campaign_authority/v1/derivation_receipt"


class OfflineRouteD8CampaignAuthorityV1Error(ValueError):
    pass


def _mapping(value: object, label: str) -> Mapping[str, Any]:
    if not isinstance(value, Mapping):
        raise OfflineRouteD8CampaignAuthorityV1Error(f"{label} must be an object")
    return value


def _profile_pairs(phase: str) -> tuple[tuple[int, int], ...]:
    cohort = D8_PROFILE.selection if phase == "selection" else D8_PROFILE.heldout
    return cohort.seed_pairs(D8_PROFILE.partner_seed_offset)


def derive_d8_campaign_authority_v1(
    d6_base_authority: Mapping[str, Any],
    d7_authority: Mapping[str, Any],
    d7_selection_output: Mapping[str, Any],
    donor_source: Mapping[str, Any],
) -> dict[str, Any]:
    """Freeze 16 searched whole-wave programs and untouched paired cohorts."""

    from scripts import development_offline_route_d6_remote_v1 as remote

    base = validate_d6_compact_base_authority_v1(d6_base_authority)
    d7 = remote.validate_campaign_authority_v1(d7_authority, profile=D7_PROFILE)
    selection = _mapping(d7_selection_output, "D7 selection output")
    receipt7 = _mapping(selection.get("selection_receipt"), "D7 selection receipt")
    retention = _retention_manifest(base)
    if (
        selection.get("schema") != D7_PROFILE.selection_output_schema
        or selection.get("status") != D7_PROFILE.selection_status
        or receipt7.get("frozen_candidate", {}).get("candidate_id")
        != retention["candidate_id"]
    ):
        raise OfflineRouteD8CampaignAuthorityV1Error(
            "D7 evidence did not retain the common predecessor/retention"
        )
    d7_matches = [
        manifest
        for manifest in d7["selection_contract"]["candidate_manifests"]
        if manifest["candidate_id"].endswith(D7_FAST_SUFFIX)
    ]
    if len(d7_matches) != 1:
        raise OfflineRouteD8CampaignAuthorityV1Error("D7 fast diagnostic is absent")
    route = base["selection_contract"]["route"]
    if d7["selection_contract"]["route"] != route:
        raise OfflineRouteD8CampaignAuthorityV1Error("D7 route differs from D6")
    native = _mapping(base["native_route_case"], "native route case")
    if native["runtime_initialization"]["candidate_player_guid"] != FOCAL_GUID:
        raise OfflineRouteD8CampaignAuthorityV1Error("focal player GUID differs")
    successor = native["route_template"]["cells"][1]
    binding = _mapping(successor["runtime_binding"], "successor binding")
    target_guids = binding.get("source_target_guids")
    if (
        successor.get("wave_id") != route["successor_wave_id"]
        or not isinstance(target_guids, list)
        or len(target_guids) != 1
        or donor_source.get("source", {}).get("wave_id")
        != route["successor_wave_id"]
    ):
        raise OfflineRouteD8CampaignAuthorityV1Error(
            "donor source must be this exact single-target successor wave"
        )
    panel = build_d8_donor_panel_v1(
        searched_wave_program_from_dict_v1(retention["program"]),
        searched_wave_program_from_dict_v1(d7_matches[0]["program"]),
        donor_source,
        target_guid=target_guids[0],
        horizon_ms=route["successor_horizon_ms"],
    )
    if panel["candidate_count"] != SEARCHED_COUNT:
        raise AssertionError("D8 panel size differs from the frozen profile")
    contract = build_two_wave_selection_contract_from_manifests_v1(
        campaign_id=D8_PROFILE.campaign_id,
        predecessor_wave_id=route["predecessor_wave_id"],
        successor_wave_id=route["successor_wave_id"],
        route_cooldown_schedule_id=base["selection_contract"][
            "route_cooldown_schedule_id"
        ],
        retention_candidate=retention,
        searched_candidate_manifests=panel["manifests"],
        selection_seed_pairs=_profile_pairs("selection"),
        heldout_seed_pairs=_profile_pairs("heldout"),
        gate_gap_ms=route["gate_gap_ms"],
        successor_horizon_ms=route["successor_horizon_ms"],
    )
    authority = remote.build_campaign_authority_v1(
        selection_contract=contract,
        native_route_case=deepcopy(native),
        profile=D8_PROFILE,
    )
    authority["derivation_receipt"] = {
        "schema": RECEIPT_SCHEMA,
        "base_d6_authority": D6_AUTHORITY_RELATIVE_PATH,
        "d7_authority": f"{RESULTS_RELATIVE}/{D7_PROFILE.authority_filename}",
        "d7_selection_output": (
            f"{RESULTS_RELATIVE}/{D7_PROFILE.selection_output_filename}"
        ),
        "d7_fast_diagnostic_candidate_id": d7_matches[0]["candidate_id"],
        "d7_fast_was_promoted": False,
        "donor_source": {
            "relative_path": f"{RESULTS_RELATIVE}/{DONOR_SOURCE_FILENAME}",
            "wave_id": panel["source_wave_id"],
            "focal_player_guid": FOCAL_GUID,
            "other_fury_player_guids": panel["donor_player_guids"],
            "source_start_count": donor_source["start_count"],
        },
        "panel_coverage": panel["coverage"],
        "same_native_route_and_cooldown_owner_as_d6": True,
        "same_focal_build_for_all_lanes": True,
        "source_start_is_a_guide_not_counterfactual_reward": True,
    }
    return remote.validate_campaign_authority_v1(authority, profile=D8_PROFILE)


def build_d8_campaign_authority_from_files_v1(
    *,
    root: Path = ROOT,
) -> dict[str, Any]:
    results = root / RESULTS_RELATIVE
    return derive_d8_campaign_authority_v1(
        json.loads((root / D6_AUTHORITY_RELATIVE_PATH).read_text(encoding="utf-8")),
        json.loads((results / D7_PROFILE.authority_filename).read_text(encoding="utf-8")),
        json.loads(
            (results / D7_PROFILE.selection_output_filename).read_text(
                encoding="utf-8"
            )
        ),
        json.loads((results / DONOR_SOURCE_FILENAME).read_text(encoding="utf-8")),
    )
