"""Immutable identities for one-seed successor-route campaigns.

The original D6 coordinator predates profiles.  This module keeps that frozen
identity readable while giving later campaigns their own cohorts, paths,
output schemas, and evidence requirements without copying the remote coordinator.
"""

from __future__ import annotations

from dataclasses import dataclass, replace
from typing import Mapping, Any


SELECTION = "selection"
HELDOUT = "heldout"


@dataclass(frozen=True)
class RouteCampaignCohortV1:
    phase: str
    expansion_id: str
    first_seed: int
    seed_count: int
    lane_count: int
    lane_workers: int

    def seed_pairs(self, partner_offset: int) -> tuple[tuple[int, int], ...]:
        return tuple(
            (seed, seed + partner_offset)
            for seed in range(self.first_seed, self.first_seed + self.seed_count)
        )


@dataclass(frozen=True)
class RouteCampaignProfileV1:
    profile_id: str
    schema_root: str
    campaign_id: str
    implementation_revision: str
    runner_interface_revision: str
    authority_filename: str
    selection_output_filename: str
    heldout_output_filename: str
    remote_node_cache_root: str
    selection: RouteCampaignCohortV1
    heldout: RouteCampaignCohortV1
    selection_status: str
    heldout_status: str
    shard_status: str
    retained_status: str
    require_execution_phenotype: bool
    partner_seed_offset: int = 100_000

    @property
    def authority_schema(self) -> str:
        return f"{self.schema_root}/campaign_authority"

    @property
    def plan_schema(self) -> str:
        return f"{self.schema_root}/plan"

    @property
    def shard_schema(self) -> str:
        return f"{self.schema_root}/one_seed_shard"

    @property
    def selection_output_schema(self) -> str:
        return f"{self.schema_root}/selection"

    @property
    def heldout_output_schema(self) -> str:
        return f"{self.schema_root}/heldout"


D6_PROFILE = RouteCampaignProfileV1(
    profile_id="d900-d6-frozen-v1",
    schema_root="development_offline_route_d6_multinode/v1",
    campaign_id="d900-d6-two-wave-successor-search-v1",
    implementation_revision="d900-d6-one-seed-route-shard-v1",
    runner_interface_revision="d6-native-route-runner-v1",
    authority_filename="d900-d6-two-wave-campaign-authority-v1.json",
    selection_output_filename="d900-d6-selection-2026102101-2026102112-v1.json",
    heldout_output_filename="d900-d6-heldout-2026102149-2026102196-v1.json",
    remote_node_cache_root="/tmp/o2o-dps-d6-authority-v1",
    selection=RouteCampaignCohortV1(
        phase=SELECTION,
        expansion_id="d900-d6-selection-shards-2026102101-2026102112-v1",
        first_seed=2_026_102_101,
        seed_count=12,
        lane_count=257,
        lane_workers=96,
    ),
    heldout=RouteCampaignCohortV1(
        phase=HELDOUT,
        expansion_id="d900-d6-heldout-shards-2026102149-2026102196-v1",
        first_seed=2_026_102_149,
        seed_count=48,
        lane_count=2,
        lane_workers=2,
    ),
    selection_status="D6_SELECTION_COMPLETE",
    heldout_status="D6_HELDOUT_COMPLETE_NO_RESELECTION",
    shard_status="D6_ONE_SEED_SHARD_COMPLETE",
    retained_status="D6_SELECTION_RETAINED_BASELINE_NO_DISTINCT_HELDOUT_CANDIDATE",
    require_execution_phenotype=False,
)


D7_PROFILE = RouteCampaignProfileV1(
    profile_id="d900-d7-balanced-v1",
    schema_root="development_offline_route_d7_multinode/v1",
    campaign_id="d900-d7-balanced-two-wave-successor-search-v1",
    implementation_revision="d900-d7-one-seed-route-shard-v1",
    runner_interface_revision="d7-native-route-runner-v1",
    authority_filename="d900-d7-balanced-two-wave-campaign-authority-v1.json",
    selection_output_filename="d900-d7-selection-2026102201-2026102212-v1.json",
    heldout_output_filename="d900-d7-heldout-2026102249-2026102296-v1.json",
    remote_node_cache_root="/tmp/o2o-dps-d7-authority-v1",
    selection=RouteCampaignCohortV1(
        phase=SELECTION,
        expansion_id="d900-d7-selection-shards-2026102201-2026102212-v1",
        first_seed=2_026_102_201,
        seed_count=12,
        lane_count=257,
        lane_workers=96,
    ),
    heldout=RouteCampaignCohortV1(
        phase=HELDOUT,
        expansion_id="d900-d7-heldout-shards-2026102249-2026102296-v1",
        first_seed=2_026_102_249,
        seed_count=48,
        lane_count=2,
        lane_workers=2,
    ),
    selection_status="D7_SELECTION_COMPLETE",
    heldout_status="D7_HELDOUT_COMPLETE_NO_RESELECTION",
    shard_status="D7_ONE_SEED_SHARD_COMPLETE",
    retained_status="D7_SELECTION_RETAINED_BASELINE_NO_DISTINCT_HELDOUT_CANDIDATE",
    require_execution_phenotype=True,
)


D8_PROFILE = RouteCampaignProfileV1(
    profile_id="d900-d8-offline-donor-v1",
    schema_root="development_offline_route_d8_multinode/v1",
    campaign_id="d900-d8-offline-donor-two-wave-successor-search-v1",
    implementation_revision="d900-d8-one-seed-route-shard-v1",
    runner_interface_revision="d8-native-route-runner-v1",
    authority_filename="d900-d8-offline-donor-two-wave-campaign-authority-v1.json",
    selection_output_filename="d900-d8-selection-2026102301-2026102332-v1.json",
    heldout_output_filename="d900-d8-heldout-2026102349-2026102396-v1.json",
    remote_node_cache_root="/tmp/o2o-dps-d8-authority-v1",
    selection=RouteCampaignCohortV1(
        phase=SELECTION,
        expansion_id="d900-d8-selection-shards-2026102301-2026102332-v1",
        first_seed=2_026_102_301,
        seed_count=32,
        lane_count=17,
        lane_workers=16,
    ),
    heldout=RouteCampaignCohortV1(
        phase=HELDOUT,
        expansion_id="d900-d8-heldout-shards-2026102349-2026102396-v1",
        first_seed=2_026_102_349,
        seed_count=48,
        lane_count=2,
        lane_workers=2,
    ),
    selection_status="D8_SELECTION_COMPLETE",
    heldout_status="D8_HELDOUT_COMPLETE_NO_RESELECTION",
    shard_status="D8_ONE_SEED_SHARD_COMPLETE",
    retained_status="D8_SELECTION_RETAINED_BASELINE_NO_DISTINCT_HELDOUT_CANDIDATE",
    require_execution_phenotype=True,
)


D9_PROFILE = RouteCampaignProfileV1(
    profile_id="d900-d9-donor-factorial-v1",
    schema_root="development_offline_route_d9_multinode/v1",
    campaign_id="d900-d9-donor-factorial-two-wave-successor-search-v1",
    implementation_revision="d900-d9-one-seed-route-shard-v1",
    runner_interface_revision="d9-native-route-runner-v1",
    authority_filename="d900-d9-donor-factorial-two-wave-campaign-authority-v1.json",
    selection_output_filename="d900-d9-selection-2026102401-2026102432-v1.json",
    heldout_output_filename="d900-d9-heldout-2026102449-2026102496-v1.json",
    remote_node_cache_root="/tmp/o2o-dps-d9-authority-v1",
    selection=RouteCampaignCohortV1(
        phase=SELECTION,
        expansion_id="d900-d9-selection-shards-2026102401-2026102432-v1",
        first_seed=2_026_102_401,
        seed_count=32,
        lane_count=27,
        lane_workers=27,
    ),
    heldout=RouteCampaignCohortV1(
        phase=HELDOUT,
        expansion_id="d900-d9-heldout-shards-2026102449-2026102496-v1",
        first_seed=2_026_102_449,
        seed_count=48,
        lane_count=2,
        lane_workers=2,
    ),
    selection_status="D9_SELECTION_COMPLETE",
    heldout_status="D9_HELDOUT_COMPLETE_NO_RESELECTION",
    shard_status="D9_ONE_SEED_SHARD_COMPLETE",
    retained_status="D9_SELECTION_RETAINED_BASELINE_NO_DISTINCT_HELDOUT_CANDIDATE",
    require_execution_phenotype=True,
)


D10_PROFILE = RouteCampaignProfileV1(
    profile_id="d900-d10-feedback-fragments-v1",
    schema_root="development_offline_route_d10_multinode/v1",
    campaign_id="d900-d10-feedback-fragment-two-wave-search-v1",
    implementation_revision="d900-d10-one-seed-route-shard-v1",
    runner_interface_revision="d10-native-route-runner-v1",
    authority_filename="d900-d10-feedback-fragment-two-wave-campaign-authority-v1.json",
    selection_output_filename="d900-d10-selection-2026102501-2026102532-v1.json",
    heldout_output_filename="d900-d10-heldout-2026102549-2026102596-v1.json",
    remote_node_cache_root="/tmp/o2o-dps-d10-authority-v1",
    selection=RouteCampaignCohortV1(
        phase=SELECTION,
        expansion_id="d900-d10-selection-shards-2026102501-2026102532-v1",
        first_seed=2_026_102_501, seed_count=32, lane_count=257, lane_workers=64,
    ),
    heldout=RouteCampaignCohortV1(
        phase=HELDOUT,
        expansion_id="d900-d10-heldout-shards-2026102549-2026102596-v1",
        first_seed=2_026_102_549, seed_count=48, lane_count=2, lane_workers=2,
    ),
    selection_status="D10_SELECTION_COMPLETE",
    heldout_status="D10_HELDOUT_COMPLETE_NO_RESELECTION",
    shard_status="D10_ONE_SEED_SHARD_COMPLETE",
    retained_status="D10_SELECTION_RETAINED_BASELINE_NO_DISTINCT_HELDOUT_CANDIDATE",
    require_execution_phenotype=True,
)


D11_PROFILE = RouteCampaignProfileV1(
    profile_id="d900-d11-balanced-fragment-v1",
    schema_root="development_offline_route_d11_multinode/v1",
    campaign_id="d900-d11-balanced-fragment-two-wave-search-v1",
    implementation_revision="d900-d11-one-seed-route-shard-v1",
    runner_interface_revision="d11-native-route-runner-v1",
    authority_filename="d900-d11-balanced-fragment-campaign-authority-v1.json",
    selection_output_filename="d900-d11-selection-2026102601-2026102632-v1.json",
    heldout_output_filename="d900-d11-heldout-2026102649-2026102696-v1.json",
    remote_node_cache_root="/tmp/o2o-dps-d11-authority-v1",
    selection=RouteCampaignCohortV1(
        phase=SELECTION,
        expansion_id="d900-d11-selection-shards-2026102601-2026102632-v1",
        first_seed=2_026_102_601,
        seed_count=32,
        lane_count=129,
        lane_workers=64,
    ),
    heldout=RouteCampaignCohortV1(
        phase=HELDOUT,
        expansion_id="d900-d11-heldout-shards-2026102649-2026102696-v1",
        first_seed=2_026_102_649,
        seed_count=48,
        lane_count=2,
        lane_workers=2,
    ),
    selection_status="D11_SELECTION_COMPLETE",
    heldout_status="D11_HELDOUT_COMPLETE_NO_RESELECTION",
    shard_status="D11_ONE_SEED_SHARD_COMPLETE",
    retained_status="D11_SELECTION_RETAINED_BASELINE_NO_DISTINCT_HELDOUT_CANDIDATE",
    require_execution_phenotype=True,
)


def _d12_profile(stage: str, *, first_seed: int, seed_count: int,
                 lane_count: int, lane_workers: int) -> RouteCampaignProfileV1:
    stem = f"d900-d12-{stage}"
    last_seed = first_seed + seed_count - 1
    return RouteCampaignProfileV1(
        profile_id=f"{stem}-v1",
        schema_root=f"development_offline_route_d12_{stage}/v1",
        campaign_id=f"{stem}-elite-fragment-search-v1",
        implementation_revision=f"{stem}-one-seed-route-shard-v1",
        runner_interface_revision="d12-native-route-runner-v1",
        authority_filename=f"{stem}-campaign-authority-v1.json",
        selection_output_filename=f"{stem}-selection-{first_seed}-{last_seed}-v1.json",
        heldout_output_filename=f"{stem}-heldout-2026110001-2026110512-v1.json",
        remote_node_cache_root=f"/tmp/o2o-dps-{stem}-authority-v1",
        selection=RouteCampaignCohortV1(
            phase=SELECTION, expansion_id=f"{stem}-selection-{first_seed}-{last_seed}-v1",
            first_seed=first_seed, seed_count=seed_count, lane_count=lane_count,
            lane_workers=lane_workers,
        ),
        heldout=RouteCampaignCohortV1(
            phase=HELDOUT, expansion_id=f"{stem}-heldout-2026110001-2026110512-v1",
            first_seed=2_026_110_001, seed_count=512, lane_count=2, lane_workers=2,
        ),
        selection_status=f"D12_{stage.upper()}_SELECTION_COMPLETE",
        heldout_status=f"D12_{stage.upper()}_HELDOUT_COMPLETE_NO_RESELECTION",
        shard_status=f"D12_{stage.upper()}_ONE_SEED_SHARD_COMPLETE",
        retained_status=f"D12_{stage.upper()}_RETAINED_BASELINE_NO_DISTINCT_HELDOUT_CANDIDATE",
        require_execution_phenotype=True,
    )


# The three adaptive generations reuse TRAINING seeds deliberately. Reranking
# and the single frozen finalist's confirmation use disjoint fresh cohorts.
D12_GENERATION_PROFILES = tuple(
    _d12_profile(f"g{generation}", first_seed=2_026_103_001, seed_count=32,
                 lane_count=129, lane_workers=64)
    for generation in (1, 2, 3)
)
D12_RERANK_PROFILE = _d12_profile(
    "rerank", first_seed=2_026_103_101, seed_count=128, lane_count=9, lane_workers=9,
)
D12_PROFILES = (*D12_GENERATION_PROFILES, D12_RERANK_PROFILE)
D12_BASELINE_PROFILE = replace(
    _d12_profile("baselines", first_seed=2_026_110_001, seed_count=512,
                 lane_count=4, lane_workers=4),
    # This fixed source panel shares the finalist's confirmation seeds. Its
    # unused heldout cohort stays separate; it never nominates a replacement.
    heldout=RouteCampaignCohortV1(
        phase=HELDOUT, expansion_id="d900-d12-baselines-unused-heldout-v1",
        first_seed=2_026_111_001, seed_count=512, lane_count=2, lane_workers=2,
    ),
)
D12_ITEM_BASELINE_PROFILE = replace(
    _d12_profile("native-inventory-baselines", first_seed=2_026_110_001,
                 seed_count=512, lane_count=4, lane_workers=4),
    # Baseline adapter repair only: reuse the fixed nominee's pairs, never
    # search or nominate against these already exposed confirmation results.
    heldout=RouteCampaignCohortV1(
        phase=HELDOUT, expansion_id="d900-d12-native-inventory-unused-heldout-v1",
        first_seed=2_026_112_001, seed_count=512, lane_count=2, lane_workers=2,
    ),
)


def _d13_profile(stage: str, first_seed: int, seed_count: int,
                 lanes: int, workers: int) -> RouteCampaignProfileV1:
    stem = f"d900-d13-{stage}"
    last = first_seed + seed_count - 1
    return RouteCampaignProfileV1(
        profile_id=f"{stem}-v1", schema_root=f"development_offline_route_d13_{stage}/v1",
        campaign_id=f"{stem}-full-source-block-search-v1",
        implementation_revision=f"{stem}-one-seed-route-shard-v1",
        runner_interface_revision="d13-native-route-runner-v1",
        authority_filename=f"{stem}-campaign-authority-v1.json",
        selection_output_filename=f"{stem}-selection-{first_seed}-{last}-v1.json",
        heldout_output_filename=f"{stem}-heldout-2026114001-2026114512-v1.json",
        remote_node_cache_root=f"/tmp/o2o-dps-{stem}-authority-v1",
        selection=RouteCampaignCohortV1(SELECTION, f"{stem}-selection-{first_seed}-{last}-v1",
            first_seed, seed_count, lanes, workers),
        heldout=RouteCampaignCohortV1(HELDOUT, f"{stem}-heldout-2026114001-2026114512-v1",
            2_026_114_001, 512, 2, 2),
        selection_status=f"D13_{stage.upper()}_SELECTION_COMPLETE",
        heldout_status=f"D13_{stage.upper()}_HELDOUT_COMPLETE_NO_RESELECTION",
        shard_status=f"D13_{stage.upper()}_ONE_SEED_SHARD_COMPLETE",
        retained_status=f"D13_{stage.upper()}_RETAINED_FULL_SOURCE_FLOOR",
        require_execution_phenotype=True,
    )


D13_PROFILE = _d13_profile("source-blocks", 2_026_113_001, 32, 133, 64)
D13_RERANK_PROFILE = _d13_profile("rerank", 2_026_113_101, 128, 11, 11)
D13_PROFILES = (D13_PROFILE, D13_RERANK_PROFILE)
D13_BASELINE_PROFILE = replace(
    _d13_profile("baselines", 2_026_114_001, 512, 3, 3),
    heldout=RouteCampaignCohortV1(HELDOUT, "d900-d13-baselines-unused-heldout-v1",
        2_026_115_001, 512, 2, 2),
)


def _d14_profile(stage: str, first_seed: int, seed_count: int,
                 lanes: int, workers: int) -> RouteCampaignProfileV1:
    stem = f"d900-d14-{stage}"
    last = first_seed + seed_count - 1
    return RouteCampaignProfileV1(
        profile_id=f"{stem}-v1", schema_root=f"development_offline_route_d14_{stage}/v1",
        campaign_id=f"{stem}-checkpoint-block-search-v1",
        implementation_revision=f"{stem}-one-seed-route-shard-v1",
        runner_interface_revision="d14-native-route-runner-v1",
        authority_filename=f"{stem}-campaign-authority-v1.json",
        selection_output_filename=f"{stem}-selection-{first_seed}-{last}-v1.json",
        heldout_output_filename=f"{stem}-heldout-2026117001-2026117512-v1.json",
        remote_node_cache_root=f"/tmp/o2o-dps-{stem}-authority-v1",
        selection=RouteCampaignCohortV1(SELECTION, f"{stem}-selection-{first_seed}-{last}-v1",
            first_seed, seed_count, lanes, workers),
        heldout=RouteCampaignCohortV1(HELDOUT, f"{stem}-heldout-2026117001-2026117512-v1",
            2_026_117_001, 512, 2, 2),
        selection_status=f"D14_{stage.upper()}_SELECTION_COMPLETE",
        heldout_status=f"D14_{stage.upper()}_HELDOUT_COMPLETE_NO_RESELECTION",
        shard_status=f"D14_{stage.upper()}_ONE_SEED_SHARD_COMPLETE",
        retained_status=f"D14_{stage.upper()}_RETAINED_FULL_CAT_FLOOR",
        require_execution_phenotype=True,
    )


# Adaptive generations share training pairs. Reranking and confirmation are
# disjoint from training and all previously exposed D12/D13 confirmation pairs.
D14_GENERATION_PROFILES = tuple(
    _d14_profile(f"g{generation}", 2_026_116_001, 64, 131, 64)
    for generation in (1, 2, 3)
)
D14_RERANK_PROFILE = _d14_profile("rerank", 2_026_116_101, 256, 11, 11)
D14_BASELINE_PROFILE = replace(
    _d14_profile("baselines", 2_026_117_001, 512, 3, 3),
    heldout=RouteCampaignCohortV1(HELDOUT, "d900-d14-baselines-unused-heldout-v1",
        2_026_118_001, 512, 2, 2),
)
D14_PROFILES = (*D14_GENERATION_PROFILES, D14_RERANK_PROFILE)

CAMPAIGN_PROFILES_V1 = (
    D6_PROFILE, D7_PROFILE, D8_PROFILE, D9_PROFILE, D10_PROFILE, D11_PROFILE,
    *D12_PROFILES, D12_BASELINE_PROFILE, D12_ITEM_BASELINE_PROFILE,
    *D13_PROFILES, D13_BASELINE_PROFILE,
    *D14_PROFILES, D14_BASELINE_PROFILE,
)


def profile_for_campaign_id_v1(campaign_id: str) -> RouteCampaignProfileV1:
    matches = tuple(
        profile for profile in CAMPAIGN_PROFILES_V1
        if profile.campaign_id == campaign_id
    )
    if len(matches) != 1:
        raise ValueError(f"unknown route campaign_id: {campaign_id!r}")
    return matches[0]


def profile_for_authority_v1(
    authority: Mapping[str, Any],
) -> RouteCampaignProfileV1:
    """Resolve old D6 authorities and new explicitly-profiled authorities."""

    if not isinstance(authority, Mapping):
        raise ValueError("campaign authority must be an object")
    contract = authority.get("selection_contract")
    campaign_id = contract.get("campaign_id") if isinstance(contract, Mapping) else None
    matches = tuple(
        profile
        for profile in CAMPAIGN_PROFILES_V1
        if authority.get("schema") == profile.authority_schema
        and authority.get("implementation_revision") == profile.implementation_revision
        and campaign_id == profile.campaign_id
    )
    if len(matches) != 1:
        raise ValueError("campaign authority does not identify a supported profile")
    profile = matches[0]
    declared = authority.get("campaign_profile_id")
    if profile.require_execution_phenotype and declared != profile.profile_id:
        raise ValueError("new campaign authority lacks its exact profile identity")
    if declared is not None and declared != profile.profile_id:
        raise ValueError("campaign authority profile identity differs")
    return profile


__all__ = [
    "CAMPAIGN_PROFILES_V1",
    "D6_PROFILE",
    "D7_PROFILE",
    "D8_PROFILE",
    "D9_PROFILE",
    "D10_PROFILE",
    "D11_PROFILE",
    "D12_GENERATION_PROFILES",
    "D12_RERANK_PROFILE",
    "D12_PROFILES",
    "D12_BASELINE_PROFILE",
    "D12_ITEM_BASELINE_PROFILE",
    "D13_PROFILE",
    "D13_RERANK_PROFILE",
    "D13_PROFILES",
    "D13_BASELINE_PROFILE",
    "D14_GENERATION_PROFILES",
    "D14_RERANK_PROFILE",
    "D14_BASELINE_PROFILE",
    "D14_PROFILES",
    "HELDOUT",
    "RouteCampaignCohortV1",
    "RouteCampaignProfileV1",
    "SELECTION",
    "profile_for_authority_v1",
    "profile_for_campaign_id_v1",
]
