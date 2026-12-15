from dataclasses import replace

import pytest

from o2o_dps.offline_route_d8_donor_panel_v1 import (
    OfflineRouteD8DonorPanelV1Error,
    build_d8_donor_panel_v1,
)
from o2o_dps.offline_wave_searched_program_v1 import (
    SearchedWaveGapBehaviorV1,
    SearchedWaveProgramV1,
    SearchedWaveStepKindV1,
    SearchedWaveStepV1,
    SearchedWaveTargetKindV1,
    SearchedWaveTargetV1,
)
from o2o_dps.sim_bridge import ActionRef


TARGET = "0xF13000F241276D09"


def _retention():
    first = SearchedWaveStepV1(
        step_id="bt",
        kind=SearchedWaveStepKindV1.ACTION,
        at_or_after_ms=900,
        max_lateness_ms=500,
        proposal_source="SOURCE",
        action_key="warrior.bloodthirst",
        action_ref=ActionRef(spell_id=23894),
        lane="gcd",
        target=SearchedWaveTargetV1(SearchedWaveTargetKindV1.CURRENT),
    )
    return SearchedWaveProgramV1(
        program_id="retention",
        parent_program_id=None,
        source_refs=("source",),
        applied_edit_ids=(),
        gap_behavior=SearchedWaveGapBehaviorV1.TAIL_FILL_UNTIL_STEP,
        steps=(first,),
        tail_gcd_priority=("warrior.bloodthirst",),
        tail_queue_priority=(),
        tail_off_gcd_once=(),
    )


def _source():
    players = [{"player_guid": "0x0000000000576754", "observed_spec": "Fury", "starts": []}]
    for index in range(5):
        starts = []
        for ordinal, (at_ms, spell_id, key) in enumerate(
            (
                (800 + index * 100, 1680, "warrior.whirlwind"),
                (1_500 + index * 150, 45961, "warrior.slam"),
            )
        ):
            starts.append(
                {
                    "wave_elapsed_ms": at_ms,
                    "observed_action": {"spell_id": spell_id, "target_guid": TARGET},
                    "derived_action_mapping": {
                        "status": "MAPPED",
                        "action_key": key,
                        "action_ref": {"spell_id": spell_id},
                        "lane": "gcd",
                    },
                }
            )
        players.append(
            {
                "player_guid": f"donor-{index}",
                "observed_spec": "Fury",
                "starts": starts,
            }
        )
    return {
        "schema": "offline_route_d8_fury_start_donors/v1",
        "source": {"wave_id": "wave-70"},
        "players": players,
    }


def test_d8_donor_panel_adds_source_actions_and_no_retention_duplicate():
    retention = _retention()
    fast = replace(
        retention,
        program_id="d7-fast",
        parent_program_id="retention",
        gap_behavior=SearchedWaveGapBehaviorV1.WAIT_UNTIL_STEP,
        steps=(replace(retention.steps[0], at_or_after_ms=500),),
    )
    panel = build_d8_donor_panel_v1(
        retention, fast, _source(), target_guid=TARGET, horizon_ms=6_109
    )
    assert panel["candidate_count"] == 16
    assert len(panel["manifests"]) == 16
    assert panel["coverage"]["distinct_behavior_count_including_retention"] == 17
    assert set(panel["coverage"]["other_fury_start_action_vocabulary_used"]) == {
        "warrior.slam",
        "warrior.whirlwind",
    }
    donor = panel["manifests"][1]["program"]
    assert [step["action_key"] for step in donor["steps"]] == [
        "warrior.whirlwind",
        "warrior.slam",
    ]
    assert donor["steps"][0]["target"] == {"kind": "CURRENT"}


def test_d8_donor_panel_rejects_another_target():
    retention = _retention()
    fast = replace(
        retention,
        program_id="d7-fast",
        parent_program_id="retention",
        gap_behavior=SearchedWaveGapBehaviorV1.WAIT_UNTIL_STEP,
    )
    source = _source()
    source["players"][1]["starts"][0]["observed_action"]["target_guid"] = "other"
    with pytest.raises(OfflineRouteD8DonorPanelV1Error, match="another creature"):
        build_d8_donor_panel_v1(
            retention, fast, source, target_guid=TARGET, horizon_ms=6_109
        )


def test_d8_donor_panel_does_not_copy_another_players_trinket():
    retention = _retention()
    fast = replace(
        retention,
        program_id="d7-fast",
        parent_program_id="retention",
        gap_behavior=SearchedWaveGapBehaviorV1.WAIT_UNTIL_STEP,
    )
    source = _source()
    source["players"][1]["starts"].append(
        {
            "wave_elapsed_ms": 2_000,
            "observed_action": {"spell_id": 28777, "target_guid": None},
            "derived_action_mapping": {
                "status": "MAPPED",
                "action_key": "item.slayers_crest",
                "action_ref": {"item_id": 23041},
                "lane": "off_gcd",
            },
        }
    )
    panel = build_d8_donor_panel_v1(
        retention, fast, source, target_guid=TARGET, horizon_ms=6_109
    )
    assert "item.slayers_crest" not in panel["coverage"][
        "other_fury_start_action_vocabulary_used"
    ]
