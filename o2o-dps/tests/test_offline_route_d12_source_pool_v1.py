from copy import deepcopy
import gzip
import json

import pytest

from o2o_dps.offline_route_d12_source_pool_v1 import (
    build_d12_source_pool_v1, collect_d12_source_pool_gzip_v1,
)
from o2o_dps.offline_wave_feedback_fragments_v1 import (
    feedback_fragment_from_dict_v1, fragment_wave_program_from_dict_v1,
)
from o2o_dps.sim_bridge import ActionRef


def _transition(index, spell, *, phase="GO", elapsed=None):
    return {"trace_index": index, "state_before": {"wave_elapsed_ms": elapsed if elapsed is not None else index * 1000},
        "current_event_label": {"event_type": phase, "spell": {"id": spell, "name": "test"},
            "action": {"phase": phase, "item_id": None},
            "source_lane": "FRIENDLY_PLAYER", "attribution_kind": "DIRECT_FRIENDLY_PLAYER",
            "target": {"guid": "enemy-0", "voting_enemy_target": True}}}


def _record(wave="anchor", spells=(23894, 1680), *, duration=5000, count=1, clean=True):
    return {"schema": "chronicle_external_team_wave_model_wave/v2",
        "wave": {"instance_id": "raid", "wave_id": wave},
        "raid_provenance": {"contamination": {"candidate_filter_passed": clean}},
        "exact_trace": [{"event": {"target": {"guid": f"enemy-{i}", "voting_enemy_target": True}}}
                        for i in range(count)],
        "descriptive_outcome": {"reconstruction_binding": {"window": {
            "first_anchor": {"timestamp_ms": 10000}, "last_boundary_anchor": {"timestamp_ms": 10000 + duration},
            "last_context_anchor": {"timestamp_ms": 10000 + duration},
            "start_offset_ms": 0, "last_hostile_creature_boundary_offset_ms": duration,
            "last_observed_context_offset_ms": duration, "boundary_duration_ms": duration,
            "context_duration_ms": duration}}},
        "players": [{"player": {"guid": "warrior", "class": "WARRIOR"},
            "warrior_spec_lane": {"partition_key": "WARRIOR_FURY", "observed_spec": "Fury",
                "evidence_status": "OBSERVED", "exact_guid_match": True,
                "fury_or_arms_conflict_free_observation": True},
            "prefix_transitions": [_transition(i, spell) for i, spell in enumerate(spells)]}]}


def test_pool_uses_additional_matched_wave_and_preserves_chronological_parent():
    anchor = _record()
    other = _record("other", (1680, 23894))
    pool = build_d12_source_pool_v1(iter((other, anchor)), anchor_wave_id="anchor")
    assert pool["coverage"]["matched_wave_count"] == 2
    assert pool["coverage"]["additional_matched_wave_count"] == 1
    assert pool["coverage"]["npc_identity_hp_armor_equivalence_inferred"] is False
    assert pool["coverage"]["library_fragment_count"] == 2
    parent = fragment_wave_program_from_dict_v1(pool["parent_manifests"][0]["program"])
    assert "other" in parent.program_id
    assert [fragment.gcd_rules[0].action_ref.spell_id for fragment in parent.fragments] == [1680, 23894]
    assert all(manifest["role"] == "SEARCHED" and manifest["candidate_id"] == manifest["program"]["program_id"]
               for manifest in pool["parent_manifests"])
    assert all(fragment["accepted_gcd_limit"] == 1 for fragment in pool["fragments"])


def test_pool_removes_route_owned_go_and_never_labels_start_fail_or_damage_as_action():
    anchor = _record(spells=(28866, 23894))
    transitions = anchor["players"][0]["prefix_transitions"]
    transitions.extend((_transition(2, 1680, phase="START"), _transition(3, 1680, phase="FAIL"),
                        _transition(4, 1680, phase="DMG")))
    pool = build_d12_source_pool_v1((anchor,), anchor_wave_id="anchor",
        route_owned_action_refs=({"item_id": 22954},))
    assert pool["coverage"]["route_owned_go_actions_removed_count"] == 1
    fragments = tuple(feedback_fragment_from_dict_v1(raw) for raw in pool["fragments"])
    assert len(fragments) == 1 and fragments[0].gcd_rules[0].action_ref == ActionRef(spell_id=23894)
    assert not fragments[0].off_gcd_once
    assert pool["coverage"]["confirmed_go_action_count"] == 1


def test_pool_excludes_contaminated_enemy_count_and_duration_mismatches():
    anchor = _record()
    records = [anchor, _record("dirty", clean=False), _record("two-enemies", count=2),
               _record("too-short", duration=1000), _record("too-long", duration=15000),
               _record("matched", (20662,), duration=10000)]
    pool = build_d12_source_pool_v1(records, anchor_wave_id="anchor")
    assert [row["wave_id"] for row in pool["coverage"]["matched_waves"]] == ["anchor", "matched"]
    assert sum(pool["coverage"]["rejected_wave_counts"].values()) == 4
    with pytest.raises(ValueError, match="clean"):
        build_d12_source_pool_v1((_record(clean=False),), anchor_wave_id="anchor")


def test_pool_bounds_waves_fragments_parents_and_reports_source_prefix():
    anchor = _record(spells=(23894, 1680, 20662))
    records = [anchor, _record("second", (1680, 23894)), _record("third", (20662, 23894))]
    pool = build_d12_source_pool_v1(records, anchor_wave_id="anchor",
        max_waves=2, max_fragments=2, max_parents=1, max_parent_gcd_actions=2)
    assert len(pool["fragments"]) == 2
    assert len(pool["parent_manifests"]) == 1
    assert pool["coverage"]["matched_wave_count"] == 2
    assert pool["coverage"]["source_prefix_truncated_count"] == 1
    single = build_d12_source_pool_v1(records, anchor_wave_id="anchor", max_waves=1)
    assert single["coverage"]["matched_wave_count"] == 1


def test_pool_sorts_go_by_observed_order_without_using_elapsed_as_schedule():
    anchor = _record()
    anchor["players"][0]["prefix_transitions"] = [
        _transition(1, 1680, elapsed=17000), _transition(0, 23894, elapsed=100)]
    pool = build_d12_source_pool_v1((anchor,), anchor_wave_id="anchor")
    parent = fragment_wave_program_from_dict_v1(pool["parent_manifests"][0]["program"])
    assert [f.gcd_rules[0].action_ref.spell_id for f in parent.fragments] == [23894, 1680]
    assert all(f.max_elapsed_ms == 5000 for f in parent.fragments)
    assert all(f.gcd_rules[0].guard.pull_relative_time_gte_ms is None for f in parent.fragments)


def test_remote_collector_returns_only_bounded_pool_not_source_records(tmp_path):
    path = tmp_path / "stage5.jsonl.gz"
    records = [_record("before", (20662,)), _record(), _record("after", (1680,))]
    with gzip.open(path, "wt", encoding="utf-8") as stream:
        for record in records:
            stream.write(json.dumps(record) + "\n")
    pool = collect_d12_source_pool_gzip_v1(path, anchor_wave_id="anchor")
    assert pool["coverage"]["matched_wave_count"] == 3
    assert set(pool) == {"schema", "fragments", "parent_manifests", "coverage"}
    assert "exact_trace" not in json.dumps(pool)
    with pytest.raises(ValueError, match="absent"):
        collect_d12_source_pool_gzip_v1(path, anchor_wave_id="missing")
