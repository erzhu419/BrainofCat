from dataclasses import replace

import pytest

from o2o_dps.causal_guard_v1 import ObservableCausalGuardV1, SKIP_PLAN
from o2o_dps.offline_wave_feedback_fragments_v1 import (
    FeedbackFragmentV1, FragmentWaveProgramV1, GuardedActionV1, GuardedQueueV1,
    build_feedback_fragment_variants_v1, build_fragment_neighborhood_v1,
    build_state_guard_fragment_variants_v1,
    fragment_wave_program_from_dict_v1,
)
from o2o_dps.sim_bridge import ActionRef


BT = ActionRef(spell_id=23894)
WW = ActionRef(spell_id=1680)
HS = ActionRef(spell_id=11567)


def fragment(name, action):
    return FeedbackFragmentV1(name, gcd_rules=(GuardedActionV1(action),), source_refs=(f"source:{name}",))


def test_rules_roundtrip_and_behavior_ignores_provenance():
    guard = ObservableCausalGuardV1(rage_gte=40, false_semantics=SKIP_PLAN)
    opening = FeedbackFragmentV1(
        "opening", (GuardedActionV1(BT, guard),),
        (GuardedQueueV1(HS, guard), GuardedQueueV1()),
        accepted_gcd_limit=2, max_elapsed_ms=3000, source_refs=("donor-starts",),
    )
    parent = FragmentWaveProgramV1("parent", (opening,), fragment("tail", WW))
    assert fragment_wave_program_from_dict_v1(parent.to_dict()) == parent
    renamed = replace(parent, program_id="renamed", source_refs=("other",),
                      fragments=(replace(opening, fragment_id="new", source_refs=("new",)),),
                      tail=replace(parent.tail, max_elapsed_ms=90, accepted_gcd_limit=8))
    assert renamed.behavior_key() == parent.behavior_key()
    assert parent.action_refs() == frozenset({BT, WW, HS})
    changed = replace(parent, fragments=(replace(opening, accepted_gcd_limit=3),))
    assert changed.behavior_key() != parent.behavior_key()


def test_parent_is_exact_first_and_neighborhood_has_joint_edits():
    a, b, c = fragment("a", BT), fragment("b", WW), fragment("c", HS)
    parent = FragmentWaveProgramV1("parent", (a, b), a)
    candidates = build_fragment_neighborhood_v1(parent, (a, b, c))
    assert candidates[0] is parent
    assert len({candidate.behavior_key() for candidate in candidates}) == len(candidates)
    assert any(candidate.fragments == (b, a) for candidate in candidates)
    assert any(candidate.fragments == (c, c) for candidate in candidates)
    assert any(len(candidate.fragments) == 3 for candidate in candidates)
    assert any(candidate.fragments == () for candidate in candidates)
    assert any(candidate.tail == c for candidate in candidates)
    assert all(candidate.parent_program_id == "parent" for candidate in candidates[1:])
    assert build_fragment_neighborhood_v1(parent, (c,), max_candidates=1) == (parent,)
    assert len(build_fragment_neighborhood_v1(parent, (a, b, c), max_candidates=8)) == 8


def test_supported_wire_cannot_hide_seed_conditioned_shape():
    parent = FragmentWaveProgramV1("parent", (), fragment("tail", BT))
    wire = parent.to_dict()
    wire["seed"] = 101
    with pytest.raises(ValueError, match="unsupported fields"):
        fragment_wave_program_from_dict_v1(wire)
    with pytest.raises(ValueError, match="exactly one"):
        GuardedActionV1(ActionRef(spell_id=1680, item_id=123))
    with pytest.raises(ValueError, match="at least one"):
        FeedbackFragmentV1("empty")


def test_small_budget_visits_later_positions_with_large_donor_library():
    a, b = fragment("a", BT), fragment("b", WW)
    pool = tuple(fragment(f"donor-{i}", ActionRef(spell_id=1000 + i)) for i in range(100))
    parent = FragmentWaveProgramV1("parent", (a, b), a)
    candidates = build_fragment_neighborhood_v1(parent, pool, max_candidates=24)
    assert any(p.fragments == (pool[0], b) for p in candidates)
    assert any(p.fragments == (a, pool[0]) for p in candidates)
    for position in range(3):
        expected = parent.fragments[:position] + (pool[0],) + parent.fragments[position:]
        assert any(p.fragments == expected for p in candidates)


def test_feedback_fragment_variants_change_feedback_and_preserve_actions():
    guard = ObservableCausalGuardV1(rage_gte=5, rage_lte=95, false_semantics=SKIP_PLAN)
    original = FeedbackFragmentV1(
        "source-fragment", (GuardedActionV1(BT, guard), GuardedActionV1(WW)),
        (GuardedQueueV1(HS, guard),), (GuardedActionV1(ActionRef(spell_id=2687)),),
        source_refs=("confirmed-source",),
    )
    variants = build_feedback_fragment_variants_v1(original)
    assert variants[0] is original
    assert len({str(variant.behavior_dict()) for variant in variants}) == len(variants)
    assert any(tuple(rule.action_ref for rule in variant.gcd_rules) == (WW, BT) for variant in variants)
    assert {variant.max_elapsed_ms for variant in variants} == {1500, 3000, 5000}
    assert {variant.accepted_gcd_limit for variant in variants} == {1, 2, 3}
    shifted = {
        (rule.guard.rage_gte, rule.guard.rage_lte)
        for variant in variants for rule in variant.gcd_rules if rule.action_ref == BT
    }
    assert shifted == {(5, 95), (0, 85), (15, 100)}
    for variant in variants:
        assert {rule.action_ref for rule in variant.gcd_rules} == {BT, WW}
        assert variant.queue_rules[0].action_ref == HS
        assert variant.off_gcd_once == original.off_gcd_once
        assert "confirmed-source" in variant.source_refs
    assert all(any(ref.startswith("fragment-variant:") for ref in variant.source_refs)
               for variant in variants[1:])


def test_optional_transition_guards_preserve_legacy_wire_and_behavior():
    original = fragment("source", BT)
    assert set(original.to_dict()) == {
        "schema", "fragment_id", "source_refs", "gcd_rules", "queue_rules",
        "off_gcd_once", "accepted_gcd_limit", "max_elapsed_ms",
    }
    program = FragmentWaveProgramV1("legacy", (original,), original)
    assert fragment_wave_program_from_dict_v1(program.to_dict()) == program
    guarded = replace(original,
        entry_guard=ObservableCausalGuardV1(action_ready=BT),
        exit_guard=ObservableCausalGuardV1(target_index=0, target_hp_pct_lte=20))
    changed = replace(program, fragments=(guarded,))
    assert fragment_wave_program_from_dict_v1(changed.to_dict()) == changed
    assert changed.behavior_key() != program.behavior_key()
    # Transition guards cannot terminate or skip the continuous suffix.
    assert replace(program, tail=guarded).behavior_key() == program.behavior_key()


def test_current_state_variants_offer_execute_entry_and_phase_exit():
    execute = fragment("execute", ActionRef(spell_id=20662))
    variants = build_state_guard_fragment_variants_v1(execute, target_index=2)
    assert variants[0] is execute
    assert len({str(variant.behavior_dict()) for variant in variants}) == len(variants)
    assert any(v.entry_guard is not None and v.entry_guard.action_ready == execute.gcd_rules[0].action_ref
               for v in variants)
    assert any(v.entry_guard is not None and v.entry_guard.target_index == 2
               and v.entry_guard.target_hp_pct_lte == 20 for v in variants)
    assert any(v.exit_guard is not None and v.exit_guard.target_hp_pct_gte > 20 for v in variants)
    normal = replace(fragment("normal", BT), gcd_rules=(GuardedActionV1(BT,
        ObservableCausalGuardV1(rage_gte=30, target_index=1, target_attackable_is=True)),))
    normal_variants = build_state_guard_fragment_variants_v1(normal)
    assert any(v.exit_guard is not None and v.exit_guard.target_index == 1
               and v.exit_guard.target_hp_pct_lte == 20 for v in normal_variants)
    assert any(v.exit_guard is not None and v.exit_guard.rage_lte is not None
               and v.exit_guard.rage_lte < 30 for v in normal_variants)
    assert all(v.gcd_rules == normal.gcd_rules for v in normal_variants)
