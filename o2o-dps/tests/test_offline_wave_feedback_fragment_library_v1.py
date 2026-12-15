from o2o_dps.causal_guard_v1 import evaluate_observable_guard_v1
from o2o_dps.fury_expert_adapters import CatFurySourceAdapter, FuryExpertState
from o2o_dps.offline_wave_feedback_fragment_library_v1 import (
    build_fury_source_fragment_library_v1,
    confirmed_actions_from_stage5_wave_v1,
    fragments_from_accepted_actions_v1,
)


def _transition(i, spell, phase, *, direct=True):
    return {
        "trace_index": i,
        "state_before": {"wave_elapsed_ms": i * 1000},
        "current_event_label": {
            "event_type": phase,
            "spell": {"id": spell, "name": "test"},
            "action": {"phase": phase, "item_id": None},
            "target": {"guid": "target", "voting_enemy_target": True},
            "source_lane": "FRIENDLY_PLAYER" if direct else "FRIENDLY_OBJECT",
            "attribution_kind": "DIRECT_FRIENDLY_PLAYER" if direct else "OFFICIAL_OWNER",
        },
    }


def test_only_direct_go_becomes_action_and_failed_queue_is_not_reintroduced():
    player = {
        "player": {"guid": "warrior", "class": "WARRIOR"},
        "warrior_spec_lane": {
            "partition_key": "WARRIOR_FURY", "observed_spec": "Fury",
            "evidence_status": "OBSERVED", "exact_guid_match": True,
            "fury_or_arms_conflict_free_observation": True,
        },
        "prefix_transitions": [
            _transition(0, 20569, "START"), _transition(1, 20569, "FAIL"),
            _transition(2, 23894, "START"), _transition(3, 23894, "GO"),
            _transition(4, 23894, "DMG"), _transition(5, 1680, "GO", direct=False),
        ],
    }
    groups = confirmed_actions_from_stage5_wave_v1({
        "wave": {"instance_id": "raid", "wave_id": "wave70"}, "players": [player],
    }, target_guids=("target",))
    assert len(groups) == 1
    rows = groups[0]["actions"]
    assert len(rows) == 1 and rows[0]["action_ref"] == {"spell_id": 23894}
    fragment, = fragments_from_accepted_actions_v1(
        rows, source_ref=groups[0]["source_ref"], target_index=3,
    )
    assert fragment.gcd_rules[0].guard.target_index == 3
    assert "chronicle:raid:wave70:warrior:trace:3" in fragment.source_refs
    assert not fragment.queue_rules


def test_exact_single_chunks_preserve_cast_order_and_support_without_idle_labels():
    def row(spell, lane, **extra):
        return {"accepted": True, "action_ref": {"spell_id": spell}, "lane": lane, **extra}
    rows = [
        row(2687, "off_gcd"), row(23894, "gcd", elapsed_ms=100),
        {"accepted": False, "action_ref": {"spell_id": 20569}, "lane": "queue"},
        row(1680, "gcd", elapsed_ms=20000), row(20662, "gcd", elapsed_ms=40000),
    ]
    fragments = fragments_from_accepted_actions_v1(rows, source_ref="native:cat:accepted")
    assert [f.gcd_rules[0].action_ref.spell_id for f in fragments[:3]] == [23894, 1680, 20662]
    assert all(f.accepted_gcd_limit == 1 for f in fragments[:3])
    assert fragments[0].off_gcd_once[0].action_ref.spell_id == 2687
    assert not any(f.queue_rules for f in fragments)
    assert all(f.max_elapsed_ms == 5000 for f in fragments)
    assert all("priority" in f.fragment_id for f in fragments[3:])


def test_cat_source_fragment_matches_normal_and_execute_branch_boundary():
    fragments = build_fury_source_fragment_library_v1()
    cat = CatFurySourceAdapter()
    normal, execute = fragments[:2]
    assert cat.propose(FuryExpertState(rage=30, target_health_pct=20)).gcd == "warrior.bloodthirst"
    state = {
        "power": {"type": "rage", "current": 30},
        "dynamic_target_semantics": {"targets": [
            {"target_index": 0, "maximum_health": 100, "current_health": 20,
             "attackable": True, "dead": False},
        ]},
    }
    assert evaluate_observable_guard_v1(normal.gcd_rules[0].guard, state, ()).satisfied
    assert not evaluate_observable_guard_v1(execute.gcd_rules[1].guard, state, ()).satisfied
    state["dynamic_target_semantics"]["targets"][0]["current_health"] = 19
    assert evaluate_observable_guard_v1(execute.gcd_rules[1].guard, state, ()).satisfied
    assert cat.propose(FuryExpertState(rage=30, target_health_pct=19)).gcd == "warrior.execute"
