"""Small executable fragments from source branches and confirmed server casts.

Source branches are proposal guides, not full copies of the plugin controllers.
Chronicle GO confirms a submitted action; START without GO, FAIL, and passive
time gaps supply no executed-action or intentional-WAIT training label.
"""

from __future__ import annotations

import math
from typing import Any, Mapping, Sequence

from .causal_guard_v1 import ObservableCausalGuardV1
from .offline_route_wave_inventory_v1 import _canonical_start
from .offline_wave_feedback_fragments_v1 import (
    FeedbackFragmentV1,
    GuardedActionV1,
    GuardedQueueV1,
)
from .sim_bridge import ActionRef


def build_fury_source_fragment_library_v1(
    *, target_index: int = 0, target_is_boss: bool = False,
    window_ms: int = 5000,
) -> tuple[FeedbackFragmentV1, ...]:
    """Extract expressible branches for a level-60 melee dual-wield domain.

    The native action surface still checks readiness, range, stance and costs.
    Cat's dynamic reserve and Contra's private swing predicates are deliberately
    not approximated. Only branch subregions stated in the source are copied.
    The caller freezes the target classification for the modeled wave.
    target_index is source-wave local; the runtime maps it into route indexes.
    """

    def rule(spell_id: int, **predicates: Any) -> GuardedActionV1:
        guard = ObservableCausalGuardV1(
            target_index=target_index, target_attackable_is=True, **predicates
        )
        return GuardedActionV1(ActionRef(spell_id=spell_id), guard)

    bt_normal = rule(23894, rage_gte=30, target_hp_pct_gte=20)
    ww_normal = rule(1680, rage_gte=25, target_hp_pct_gte=20)
    bt_execute = rule(23894, rage_gte=45,
                      target_hp_pct_lte=math.nextafter(20.0, -math.inf))
    execute = rule(20662, rage_gte=15,
                   target_hp_pct_lte=math.nextafter(20.0, -math.inf))
    fragments = [
        FeedbackFragmentV1(
            fragment_id="cat.profile1.normal.bt-ww",
            gcd_rules=(bt_normal, ww_normal), accepted_gcd_limit=2,
            max_elapsed_ms=window_ms,
            source_refs=("cat.fury.profile1", "Cat/WarriorFury.lua:580-589"),
        ),
        FeedbackFragmentV1(
            fragment_id="cat.profile1.execute.bt-execute",
            gcd_rules=(bt_execute, execute), accepted_gcd_limit=2,
            max_elapsed_ms=window_ms,
            source_refs=("cat.fury.profile1", "Cat/WarriorFury.lua:609-616"),
        ),
    ]
    for source, execute_floor, queue_hp, refs in (
        ("contra.deployed.fury.raid_a", 59, 21,
         ("Contra/Contra_ALL.lua:32053-32056",)),
        ("contra260817.fury.source_default_c.v1", 69, 20,
         ("Contra_new/Contra_Scrip_Warrior.lua:1269-1275",)),
    ):
        execute_rage = math.nextafter(float(execute_floor), math.inf) if target_is_boss else 15
        execute_rule = rule(20662, rage_gte=execute_rage, target_hp_pct_lte=20)
        queue_rule = GuardedQueueV1(
            ActionRef(spell_id=25286, tag=1),
            ObservableCausalGuardV1(
                target_index=target_index, target_attackable_is=True,
                rage_gte=math.nextafter(59.0, math.inf),
                target_hp_pct_gte=math.nextafter(float(queue_hp), math.inf),
            ),
        )
        fragments.append(FeedbackFragmentV1(
            fragment_id=f"{source}.execute-or-high-rage-queue",
            gcd_rules=(execute_rule,), queue_rules=(queue_rule,),
            max_elapsed_ms=window_ms, source_refs=(source, *refs),
        ))
    # Multi_B's WW/rage>36 Cleave branch is direct source guidance for the
    # clustered, in-melee modeled domain. No private swing timer is needed for
    # these two source disjuncts; native readiness decides actuator feasibility.
    fragments.append(FeedbackFragmentV1(
        fragment_id="contra260817.source_default.multi.ww-cleave",
        gcd_rules=(rule(1680, attackable_target_count_gte=2),),
        queue_rules=(GuardedQueueV1(
            ActionRef(spell_id=20569, tag=1),
            ObservableCausalGuardV1(
                rage_gte=math.nextafter(36.0, math.inf),
                attackable_target_count_gte=2,
            ),
        ),),
        max_elapsed_ms=window_ms,
        source_refs=("contra260817.fury.source_default_c.v1",
                     "Contra_new/Contra_Scrip_Warrior.lua:1304-1310"),
    ))
    return tuple(fragments)


def confirmed_actions_from_stage5_wave_v1(
    record: Mapping[str, Any], *, target_guids: tuple[str, ...] | None = None,
) -> tuple[dict[str, Any], ...]:
    """Return direct GO actions once, grouped by exactly observed Fury actor.

    GO and damage outcomes are distinct records. Only GO is used, so a hit does
    not become a second skill and a queued START subsequently failing cannot
    become a confirmed guide. A GO on a non-enemy (stance/self buff) stays self.
    """

    wave = record["wave"]
    groups = []
    for player in record["players"]:
        identity = player["player"]
        lane = player.get("warrior_spec_lane", {})
        if (identity.get("class") != "WARRIOR"
            or lane.get("partition_key") != "WARRIOR_FURY"
            or lane.get("observed_spec") != "Fury"
            or lane.get("evidence_status") != "OBSERVED"
            or lane.get("exact_guid_match") is not True
            or lane.get("fury_or_arms_conflict_free_observation") is not True):
            continue
        source_ref = (f"chronicle:{wave['instance_id']}:{wave['wave_id']}:"
                      f"{identity['guid']}")
        actions = []
        for transition in player["prefix_transitions"]:
            label = transition["current_event_label"]
            if (label.get("event_type") != "GO"
                or label.get("source_lane") != "FRIENDLY_PLAYER"
                or label.get("attribution_kind") != "DIRECT_FRIENDLY_PLAYER"):
                continue
            canonical = _canonical_start(label)
            if canonical is None:
                continue
            key, action_ref, action_lane, _ = canonical
            target = label.get("target", {})
            target_guid = target.get("guid") if target.get("voting_enemy_target") is True else None
            if target_guid is not None and target_guids is not None and target_guid not in target_guids:
                continue
            row = {
                "accepted": True, "phase": "GO", "action_key": key,
                "lane": action_lane, "action_ref": action_ref.to_wire(),
                "source_ref": f"{source_ref}:trace:{transition['trace_index']}",
                "target_guid": target_guid,
                "elapsed_ms": transition["state_before"]["wave_elapsed_ms"],
            }
            if target_guid is not None and target_guids is not None:
                row["target_index"] = target_guids.index(target_guid)
            actions.append(row)
        if actions:
            groups.append({"player_guid": identity["guid"],
                           "source_ref": source_ref, "actions": tuple(actions)})
    return tuple(groups)


def fragments_from_accepted_actions_v1(
    rows: Sequence[Mapping[str, Any]], *, source_ref: str,
    max_gcd_actions: int = 3, target_index: int = 0, window_ms: int = 5000,
) -> tuple[FeedbackFragmentV1, ...]:
    """Convert accepted 1--3 GCD chunks plus adjacent queue/support into guides.

    Single-GCD fragments come first in source order; concatenate them for a
    guided sequence. Optional multi-GCD fragments are named priority abstractions,
    not preserved cast sequences. Historical timestamps only order examples;
    they never prescribe an idle WAIT.
    """

    if max_gcd_actions not in (1, 2, 3):
        raise ValueError("fragments support one to three accepted GCD actions")
    accepted = [row for row in rows if row.get("accepted") is True
                and row.get("phase") != "FAIL" and row.get("failed") is not True]
    gcd_positions = [i for i, row in enumerate(accepted) if row["lane"] == "gcd"]
    fragments = []
    for size in range(1, max_gcd_actions + 1):
        for start in range(len(gcd_positions) - size + 1):
            left = 0 if start == 0 else gcd_positions[start - 1] + 1
            next_gcd = start + size
            right = gcd_positions[next_gcd] if next_gcd < len(gcd_positions) else len(accepted)
            chunk = accepted[left:right]
            gcd, queue, off = [], [], []
            refs = [source_ref]
            for row in chunk:
                ref = row["action_ref"]
                action = ref if isinstance(ref, ActionRef) else ActionRef.from_wire(ref)
                guard = row.get("guard")
                if guard is None and row.get("target_guid") is not None:
                    guard = ObservableCausalGuardV1(
                        target_index=target_index, target_attackable_is=True,
                    )
                if row["lane"] == "gcd":
                    gcd.append(GuardedActionV1(action, guard))
                elif row["lane"] == "queue":
                    queue.append(GuardedQueueV1(action, guard))
                elif row["lane"] == "off_gcd":
                    off.append(GuardedActionV1(action, guard))
                else:
                    raise ValueError(f"unsupported action lane {row['lane']!r}")
                refs.append(row.get("source_ref", source_ref))
            fragments.append(FeedbackFragmentV1(
                fragment_id=(f"{source_ref}:gcd-{start}:n-1" if size == 1
                             else f"{source_ref}:priority-{size}:gcd-{start}"),
                gcd_rules=tuple(dict.fromkeys(gcd)),
                queue_rules=tuple(dict.fromkeys(queue)),
                off_gcd_once=tuple(dict.fromkeys(off)),
                accepted_gcd_limit=size, max_elapsed_ms=window_ms,
                source_refs=tuple(dict.fromkeys(refs)),
            ))
    return tuple(fragments)
