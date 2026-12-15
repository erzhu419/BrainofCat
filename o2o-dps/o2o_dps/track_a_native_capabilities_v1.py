"""v29 identities, live visible inputs and external-press execution for Track A.

An inventory slot denotes an equipped item. Only its registered activation
identity may be sent to the bridge. Policies return one key at a time so each
subsequent choice sees the actual shared cooldown and stance/rage state.
"""

from __future__ import annotations

from collections import Counter
from copy import deepcopy
from dataclasses import dataclass, field, replace
from typing import TYPE_CHECKING, Any, Callable, Iterable, Mapping, Sequence

from .expert_policy import SwingQueueOp
from .expert_proposals import ACTION_KEY_TO_REF, QUEUE_REFS
from .sim_bridge import ActionRef, AvailableAction
from .trinket_cooldowns_v1 import TRINKET_ACTIVATION_MAP, TRINKET_CLOCKS

if TYPE_CHECKING:
    from .cat_warrior_evil_policy_v1 import WarriorEvilProfileV1
    from .contra260817_xxkbz_policy_v1 import ContraXXKBZProfileV1
    from .fury_full_policy_rollout_v2 import ServerResultEventV2
    from .sim_bridge_dynamic_v4 import SimulatorBridgeDynamicV4
    from .track_a_historical_build_v1 import TrackAHistoricalBuildV1
    from .track_a_capability_parity_receipt_v1 import TrackACapabilityParityReceiptV1

LANE_GCD = "gcd"
LANE_OFF_GCD = "off_gcd"
LANE_QUEUE = "queue"

RESOURCE_ACTION_KEYS = {
    "trinket_slot_13": "trinket.13",
    "trinket_slot_14": "trinket.14",
    "death_wish": "warrior.death_wish",
    "recklessness": "warrior.recklessness",
    "bloodrage": "warrior.bloodrage",
    "berserker_rage": "warrior.berserker_rage",
    "sweeping_strikes": "warrior.sweeping_strikes",
    "mighty_rage_potion": "item.mighty_rage_potion",
    "goblin_sapper_charge": "item.goblin_sapper_charge",
    "juju_flurry": "item.juju_flurry",
}
ACTION_RESOURCES = {v: k for k, v in RESOURCE_ACTION_KEYS.items()}

# Chronicle START effect -> (equipment/consume id, canonical key).
ITEM_EFFECTS = {
    **{row.effect_spell_id: (item, row.resource_id) for item, row in TRINKET_CLOCKS.items()
       if row.effect_spell_id is not None},
    17546: (13458, "item.greater_nature_protection_potion"),
    17528: (13442, "item.mighty_rage_potion"),
    45425: (61181, "item.quickness_potion"),
    13241: (10646, "item.goblin_sapper_charge"),
}


def supported_item_effect(
    spell_id: int, *, equipped_item_ids: Iterable[int], consume_item_ids: Iterable[int],
    payload_item_id: int | None = None,
) -> str | None:
    """Require matching causal inventory, consume or explicit item-use evidence."""
    effect = ITEM_EFFECTS.get(spell_id)
    if effect is None:
        return None
    item, key = effect
    if payload_item_id:
        return key if payload_item_id == item else None
    evidence = equipped_item_ids if item in TRINKET_ACTIVATION_MAP else consume_item_ids
    return key if item in evidence else None


OUTCOME_IDS = frozenset({12723, 26654, 26481, 51145})

NATIVE_ACTION_REFS = {
    **ACTION_KEY_TO_REF,
    "warrior.overpower": ActionRef(spell_id=11585),
    "warrior.heroic_strike": QUEUE_REFS[SwingQueueOp.HEROIC_STRIKE],
    "warrior.cleave": QUEUE_REFS[SwingQueueOp.CLEAVE],
    "racial.perception": ActionRef(spell_id=20600),
    "racial.blood_fury": ActionRef(spell_id=20572),
    "racial.berserking": ActionRef(spell_id=26297),
    **{key: TRINKET_ACTIVATION_MAP.get(item, ActionRef(item_id=item))
       for item, key in ITEM_EFFECTS.values()},
    "item.juju_flurry": ActionRef(spell_id=16322),
    "item.earthstrike": TRINKET_ACTIVATION_MAP[21180],
}
NATIVE_ACTION_LANES = {
    key: LANE_QUEUE if ref.tag == 1 else (
        LANE_OFF_GCD if key.startswith("item.") or key in {
            "racial.perception", "racial.berserking",
            "warrior.sweeping_strikes", "warrior.bloodrage",
            "warrior.battle_stance", "warrior.berserker_stance", "warrior.defensive_stance",
        } else LANE_GCD
    )
    for key, ref in NATIVE_ACTION_REFS.items()
}
SWEEPING_COST = 30
SWEEPING_COOLDOWN_MS = 30_000
TACTICAL_MASTERY_CAP = 25
SLAM_COST = 15
GCD_MS = 1500


def validate_track_a_seed(seed: int) -> int:
    """Zero leaves Go's request seed (19) in place, aliasing another trial."""
    if type(seed) is not int or not 0 < seed < 2**63:
        raise ValueError("Track A seed must be a positive signed 64-bit integer")
    return seed


def effective_sweeping_cost(calibration: Mapping[str, Any] | None) -> int:
    cost = (calibration or {}).get("sweeping_rage_cost", 0)
    if type(cost) is not int or cost not in (0, 20, SWEEPING_COST):
        raise ValueError("invalid Sweeping Strikes cost")
    return cost or SWEEPING_COST

_CAST_ALIASES = {key.split(".")[1].replace("_", " "): key for key in NATIVE_ACTION_REFS}
_CAST_ALIASES.update({
    "致死打击": "warrior.mortal_strike", "mortal strike": "warrior.mortal_strike",
    "旋风斩": "warrior.whirlwind", "猛击": "warrior.slam", "嗜血": "warrior.bloodthirst",
    "斩杀": "warrior.execute", "鲁莽": "warrior.recklessness", "死亡之愿": "warrior.death_wish",
    "横扫攻击": "warrior.sweeping_strikes", "英勇打击": "warrior.heroic_strike",
    "顺劈斩": "warrior.cleave", "狂暴之怒": "warrior.berserker_rage",
    "血性狂暴": "warrior.bloodrage", "战斗怒吼": "warrior.battle_shout",
})

# Contra_Casting.lua CheckCuttingAndBloodlust updates LastCastName only for
# these four warrior CAST events. Support spells and queues leave it alone.
CONTRA_CAST_HISTORY_ACTIONS = frozenset({
    "warrior.slam", "warrior.whirlwind", "warrior.bloodthirst", "warrior.mortal_strike",
})


def canonical_cast_name(name: str | None) -> str | None:
    if not name:
        return name
    key = name.strip().casefold()
    return _CAST_ALIASES.get(key.replace("_", " "), key)


def cat_target_is_boss(classification: str, max_hp: float, name: str) -> bool:
    return (
        classification.upper() in {"WORLDBOSS", "RAREELITE"} or max_hp > 300_000
        or name in {"克尔苏加德", "拉格纳罗斯"}
    )


def resolve_dynamic_inventory_readiness(
    equipped: Mapping[int, int], available_actions: Iterable[AvailableAction],
) -> dict[int, bool]:
    """Recompute both slots on every observation, including after a failed use."""
    live = {a.action for a in available_actions if a.legal and not a.triggers_gcd and a.ready_in_ms == 0}
    return {slot: TRINKET_ACTIVATION_MAP.get(equipped.get(slot)) in live for slot in (13, 14)}


@dataclass(frozen=True)
class TrackAStateV1:
    """A single, causal observation. All time fields are in milliseconds."""

    actions: tuple[AvailableAction, ...] = ()
    equipped: Mapping[int, int] = field(default_factory=dict)
    now_ms: int = 0
    combat_age_ms: int = 0
    in_combat: bool = True
    rage: float = 0
    stance: str = "berserker"
    target_hp_pct: float = 100
    target_max_hp: float = 100_000
    target_name: str = ""
    target_index: int = 0
    attackable_target_indexes: tuple[int, ...] = ()
    target_health_pct_by_index: Mapping[int, float] = field(default_factory=dict)
    target_health_by_index: Mapping[int, float] = field(default_factory=dict)
    classification: str = "ELITE"
    nearby_count: int = 1
    melee_count: int = 1
    distance_yards: float = 5
    race: str = "Human"
    last_cast_name: str | None = None
    last_slam_completed_ms: int = -1
    last_mh_swing_ms: int = -1
    mh_swing_remaining_ms: int = 0
    mh_swing_speed_ms: int = 3800
    slam_cast_ms: int = 2500
    slam_remaining_ms: int = 0
    gcd_remaining_ms: int = 0
    buffs: frozenset[str] = frozenset()
    sunder_stacks: int = 0
    queue: str | None = None
    queue_active: bool = True
    set_bonus_count: int | None = None
    dreadnaught_piece_count: int = 0
    manual_sunder_masked: bool = False
    heroic_strike_cost: int = 12
    cleave_cost: int = 20
    whirlwind_cost: int = 25
    execute_cost: int = 13
    fight_age_ms: int = 0
    wave_index: int = 0
    wave_age_ms: int = 0
    target_age_ms: int = 0
    sweeping_strikes_stacks: int = 0
    sweeping_strikes_remaining_ms: int = 0
    boss_indexes: tuple[int, ...] = ()
    physical_immune_indexes: tuple[int, ...] = ()
    effective_armor_by_index: Mapping[int, float] = field(default_factory=dict)
    v30_active: bool = False
    sweeping_strikes_cost: int = SWEEPING_COST
    inventory_ready: Mapping[int, bool] = field(init=False)
    _by_ref: Mapping[ActionRef, AvailableAction] = field(init=False, repr=False)

    def __post_init__(self) -> None:
        if self.manual_sunder_masked:
            object.__setattr__(self, "actions", tuple(
                a for a in self.actions if a.action.spell_id != 11597
            ))
        object.__setattr__(self, "_by_ref", {a.action: a for a in self.actions})
        object.__setattr__(self, "inventory_ready", resolve_dynamic_inventory_readiness(self.equipped, self.actions))
        object.__setattr__(self, "last_cast_name", canonical_cast_name(self.last_cast_name))
        object.__setattr__(self, "classification", self.classification.upper())
        object.__setattr__(self, "stance", self.stance.lower())

    @property
    def physical_attackable_target_indexes(self) -> tuple[int, ...]:
        return tuple(i for i in self.attackable_target_indexes if i not in self.physical_immune_indexes)

    @property
    def physical_retarget(self) -> str | None:
        if self.target_index in self.physical_immune_indexes:
            return next((f"target:{i}" for i in self.physical_attackable_target_indexes), None)
        return None

    @property
    def target_effective_armor(self) -> float | None:
        return self.effective_armor_by_index.get(self.target_index)

    @property
    def armor_sunder_equivalent_met(self) -> bool:
        armor = self.target_effective_armor
        return self.sunder_stacks >= 5 or (
            (self.v30_active or self.manual_sunder_masked) and armor is not None and armor <= 1500
        )

    @property
    def cat_is_boss(self) -> bool:
        return cat_target_is_boss(self.classification, self.target_max_hp, self.target_name)

    @property
    def contra_is_boss(self) -> bool:
        return self.classification == "WORLDBOSS"

    def action(self, key: str) -> AvailableAction | None:
        if key in ("trinket.13", "trinket.14"):
            ref = TRINKET_ACTIVATION_MAP.get(self.equipped.get(int(key[-2:])))
        else:
            ref = NATIVE_ACTION_REFS.get(key)
        return self._by_ref.get(ref) if ref is not None else None

    def has(self, key: str) -> bool:
        return self.action(key) is not None

    def cd(self, key: str) -> int:
        action = self.action(key)
        return action.ready_in_ms if action else 2**63 - 1

    def ready(self, key: str) -> bool:
        if key in ("trinket.13", "trinket.14"):
            return self.inventory_ready[int(key[-2:])]
        a = self.action(key)
        if a is None or not a.legal or a.ready_in_ms != 0:
            return False
        lane = NATIVE_ACTION_LANES[key]
        return a.triggers_gcd == (lane == LANE_GCD) and not (
            (a.triggers_gcd and self.gcd_remaining_ms > 0)
            or (lane == LANE_QUEUE and self.queue == key)
        )


_AURA_KEYS = {ref: key for key, ref in NATIVE_ACTION_REFS.items()}
_AURA_KEYS.update({ActionRef(spell_id=i): "warrior.flurry" for i in range(12966, 12971)})
_AURA_KEYS.update({ActionRef(spell_id=i): key for i, (_, key) in ITEM_EFFECTS.items()})


@dataclass(frozen=True)
class TrackAPressActionV1:
    time_ms: int
    key: str
    target_index: int
    target_hp_pct: float
    action: ActionRef | None
    attempt_id: str | None
    consumed_gcd: bool
    gcd_after_ms: int


def macro_allowed(
    binding: TrackACapabilityParityReceiptV1, permissions: Mapping[str, bool],
    resource: str, state: TrackAStateV1,
) -> bool:
    """Shared live and replay activation restrictions, before timing decisions."""
    from .cat_warrior_evil_policy_v1 import WarriorEvilProfileV1

    if not permissions[resource] or state.slam_remaining_ms or not state.nearby_count:
        return False
    profile = binding.profile
    cat = isinstance(profile, WarriorEvilProfileV1)
    if resource == "sweeping_strikes":
        if state.melee_count < 2 or state.target_index in state.physical_immune_indexes:
            return False
        if cat:
            return True
        if state.target_max_hp < profile.sweeping_hp_threshold:
            return False
        if profile.sweeping_precombat and not state.in_combat:
            return True
        return (profile.sweeping_on_boss or not state.contra_is_boss) and (
            profile.sweeping_battle_stance or (state.in_combat and profile.sweeping_in_combat_rage)
        )
    if (cat or resource in {"bloodrage", "berserker_rage"}) and not state.in_combat:
        return False
    # Gate 1's reachable stages and primaries depend on the entire schedule.
    # Only configured restrictions and the current target can authorize a cast.
    if cat:
        if resource.startswith("trinket_slot_"):
            return not profile.trinket_boss_only_for(int(resource[-2:])) or state.cat_is_boss
        if getattr(profile, resource + "_boss_only", False):
            return state.cat_is_boss
    elif resource not in ("bloodrage", "berserker_rage") and not state.contra_is_boss:
        return any(stage.enabled and stage.boss_hp_threshold_pct is None
                   and stage.capability_permissions(state.equipped).get(resource)
                   for stage in (profile.stage1, profile.stage2))
    return True


class TrackAPressSessionV1:
    """One actor, one native environment generation, one attempt ledger.

    Use load() for scored sessions. The callable constructor also supports
    unscored probes. The caller owns advance/finish_press in both cases.
    """

    def __init__(
        self, player: Mapping[str, Any], policy: Callable[[TrackAStateV1], str | None],
        target_classifications: Mapping[int, str], *,
        target_names: Mapping[int, str] | None = None,
        combat_start_ms: int = 0, weapon_speed_ms: int = 3800,
    ) -> None:
        self.policy = policy
        self.target_classifications = dict(target_classifications)
        self.target_names = dict(target_names or {})
        self._target_guids: dict[int, str] = {}
        self._last_target = None
        self._combat_since_ms = combat_start_ms
        self._retarget: tuple[int, int] | None = None
        self._last_seen_ms = -1
        self.combat_start_ms = combat_start_ms
        self.weapon_speed_ms = weapon_speed_ms
        self.distance = player.get("distanceFromTarget", 5)
        self.race = player["race"].removeprefix("Race")
        arms, fury, *_ = player["talentsString"].split("-")
        self._base_hs_cost = 15 - int(arms[0])
        self.execute_cost = 15 - (0, 2, 5)[int(fury.ljust(10, "0")[9])]
        self.update_equipment(player["equipment"]["items"])
        self.base_slam_ms = 2500 - 100 * int(fury.ljust(12, "0")[11])
        self.last_cast_name: str | None = None
        self.last_slam_completed_ms = -1
        self.last_mh_swing_ms = -1
        self._cursor = 0
        self._pending: dict[str, str] = {}
        self._binding = None
        self._bridge = None
        self._observer = None
        self._macro = {}
        self._micro_probe = None
        self._arbitrator = None
        self._sweeping_bloodrage_bridge = True
        self.sweeping_strikes_cost = SWEEPING_COST
        self._remaining = {}
        self._ready_at = {}
        self._observations = 0
        self._ready = Counter()
        self._eligible = Counter()
        self.accepted: list[TrackAPressActionV1] = []
        self.results: list[ServerResultEventV2] = []
        self.native_submissions = 0

    def update_equipment(self, items: Sequence[Mapping[str, int]]) -> None:
        """Recompute Lua costs on inventory changes. v29 decides cast legality."""
        from .track_a_historical_build_v1 import brotherhood_piece_count

        if len(items) != 17 or items[15].get("id", 0) or not items[14].get("id"):
            raise ValueError("Track A requires a main hand and an empty offhand in 17 slots")
        self.gear = tuple(item.get("id", 0) for item in items)
        self.equipped = {slot: self.gear[slot - 1] for slot in (13, 14)}
        self.set_bonus_count = brotherhood_piece_count(items)
        self.dreadnaught_piece_count = sum(47261 <= item <= 47269 for item in self.gear)
        discount = 5 if self.set_bonus_count >= 3 else 0
        self.hs_cost = self._base_hs_cost - discount
        self.whirlwind_cost = 25 - discount
        self.cleave_cost = 20

    @classmethod
    def load(
        cls, bridge: SimulatorBridgeDynamicV4, build: TrackAHistoricalBuildV1, seed: int,
        profile: WarriorEvilProfileV1 | ContraXXKBZProfileV1, *,
        lane_id: str, resource_quantities: Mapping[str, int] | None = None,
        initial_cooldown_offsets_ms: Mapping[int | str, int] | None = None,
        macro_controllers: Mapping[str, Callable[[TrackAStateV1], bool]] | None = None,
        allow_explicit_retarget: bool = False,
        sweeping_bloodrage_bridge: bool = True,
        micro_probe: Callable[[TrackAStateV1, str | None], str | None] | None = None,
        observer: Callable[[TrackAStateV1], None] | None = None,
        combat_start_ms: int = 0,
        arbitrator: Any = None,
    ) -> TrackAPressSessionV1:
        """Bind the request, target registry, spellbook and decision function.

        A macro controller replaces the expert's trigger for its resource.
        An optional prepare_sweeping(state) can request a stance change before
        the spell is legal. Only an actual native cooldown start generates an
        on_action_accepted(action_ref, now_ms, post_cast_available_action).
        """
        from .cat_warrior_evil_policy_v1 import WarriorEvilProfileV1, choose_cat_warrior_evil_action
        from .contra260817_xxkbz_policy_v1 import ContraXXKBZProfileV1, choose_contra_xxkbz_action
        from .track_a_capability_parity_receipt_v1 import TrackACapabilityParityReceiptV1

        validate_track_a_seed(seed)
        if type(profile) is WarriorEvilProfileV1:
            choose = choose_cat_warrior_evil_action
        elif type(profile) is ContraXXKBZProfileV1:
            choose = choose_contra_xxkbz_action
        else:
            raise ValueError("Gate 1 requires a bound Track A policy profile")
        build = deepcopy(build)
        session = cls(
            build.player, lambda s: choose(s, profile),
            {t.target_index: t.classification for t in build.target_registry},
            target_names={t.target_index: t.name for t in build.target_registry},
            combat_start_ms=combat_start_ms,
        )
        session._target_guids = {t.target_index: t.guid for t in build.target_registry}
        session._observer = observer
        session._arbitrator = arbitrator
        if macro_controllers is not None and not isinstance(macro_controllers, Mapping):
            raise ValueError("expected one macro controller per owned resource")
        session._macro = dict(macro_controllers or {})
        session._micro_probe = micro_probe
        session._sweeping_bloodrage_bridge = sweeping_bloodrage_bridge
        if any(not callable(gate) or not callable(getattr(gate, "on_action_accepted", gate))
               for gate in session._macro.values()):
            raise ValueError("each macro resource requires a controller")
        if build.route_gates is None:
            loaded = bridge.load_dynamic_v4(build.request, seed, build.dynamic)
        else:
            loaded = bridge.load_dynamic_v6(build.request, seed, build.dynamic, build.route_gates)
        session._bridge = bridge
        session._last_target = session._target_guids.get(loaded.state["target_index"])
        session._last_seen_ms = loaded.state["time_ms"]
        session._bound_policy = session.policy
        session._binding = TrackACapabilityParityReceiptV1._from_native_load(
            lane_id, build, seed, loaded.state, bridge.actions(), profile,
            session._macro, resource_quantities or {}, initial_cooldown_offsets_ms or {},
            combat_start_ms, allow_explicit_retarget,
        )
        session._permissions = session._binding.runtime_permissions
        session.sweeping_strikes_cost = session._binding.trigger_context.sweeping_cost
        session._bound_refs = {r.action for r in session._binding.resources if r.action}
        session._macro_refs = {r.action for r in session._binding.resources if r.owner == "macro"}
        for resource in session._binding.resources:
            if resource.quantity is not None:
                session._remaining[resource.key] = resource.quantity
            if resource.action and resource.initial_remaining_ms:
                session._ready_at[resource.action] = resource.initial_remaining_ms
        return session

    @property
    def readiness_checks(self) -> int:
        return self._ready["trinket_slot_13"] + self._ready["trinket_slot_14"]

    @property
    def technical_invalids(self) -> int:
        return self.native_submissions - len(self.accepted)

    def observe_results(self, bridge: SimulatorBridgeDynamicV4) -> None:
        """Use native completion and swing timestamps, never the submission time."""
        if self._pending:
            batch = bridge.server_results_since_last_decision(tuple(self._pending))
            for event in batch.events:
                key = self._pending.pop(event.attempt_id)
                if event.action != NATIVE_ACTION_REFS[key]:
                    raise ValueError("native result differs from submitted action")
                self.results.append(event)
                if event.outcome != "CANCELED" and key in CONTRA_CAST_HISTORY_ACTIONS:
                    self.last_cast_name = key
                    if key == "warrior.slam":
                        self.last_slam_completed_ms = event.time_ms
        damage = bridge.dynamic_candidate_damage_receipts(cursor=self._cursor)
        self._cursor = damage.next_cursor
        for hit in damage.receipts:
            if hit.retargeted_to is not None:
                self._retarget = (hit.time_ms, hit.retargeted_to)
            # OtherActionAttack MH, or the tag-0 replacement of that swing.
            if hit.action == ActionRef(other_id=7, tag=1) or (
                hit.action.spell_id in {25286, 11567, 20569} and hit.action.tag == 0
            ):
                self.last_mh_swing_ms = hit.time_ms

    def visible_state(
        self, raw: Mapping[str, Any], actions: Iterable[AvailableAction],
    ) -> TrackAStateV1:
        now = raw["time_ms"]
        index = raw["target_index"]
        semantics = raw["dynamic_target_semantics"]
        targets = semantics["targets"]
        guid = self._target_guids.get(index, index)
        if self._last_target is not None and guid != self._last_target and now >= self.combat_start_ms:
            # A native kill may have retargeted between two physical key presses.
            changed = now
            if self._retarget and self._retarget[1] == index and self._retarget[0] >= self._last_seen_ms:
                changed = self._retarget[0]
            self._combat_since_ms = max(self.combat_start_ms, changed)
        self._last_target = guid
        self._last_seen_ms = now
        active = {row["target_index"]: row for row in targets if row["attackable"] and not row["dead"]}
        immune = tuple(i for i, t in active.items() if t.get("physical_immune", False))
        count = len(active) - len(immune)
        cast = raw.get("current_cast", {})
        slam = cast.get("action", {}).get("spell_id") == 45961
        duration = raw["mh_swing_duration_ms"]
        buffs = set()
        for aura in raw["auras"]:
            key = _AURA_KEYS.get(ActionRef.from_wire(aura["action"]))
            if key:
                buffs.add(key)
            if aura["label"] == "Enrage":
                buffs.add("warrior.enrage")
        sunder = next((a["stacks"] for a in raw["target_auras"]
                       if a["action"].get("spell_id") == 11597), 0)
        queue = raw["swing_queue"]["kind"]
        unlocks = [gate["unlock_at_ms"] for gate in raw.get("route_death_gates", {}).get("gates", ())
                   if gate["status"] == "UNLOCK_APPLIED"]
        sweep = next((a for a in raw["auras"] if a["action"].get("spell_id") == 12292), {})
        return TrackAStateV1(
            actions=tuple(actions), equipped=self.equipped, now_ms=now,
            combat_age_ms=max(0, now - self._combat_since_ms),
            target_age_ms=max(0, now - self._combat_since_ms),
            fight_age_ms=max(0, now - self.combat_start_ms),
            wave_index=len(unlocks),
            wave_age_ms=max(0, now - (unlocks[-1] if unlocks else self.combat_start_ms)),
            sweeping_strikes_stacks=sweep.get("stacks", 0),
            sweeping_strikes_remaining_ms=sweep.get("remaining_ms", 0),
            boss_indexes=tuple(i for i in active if self.target_classifications.get(i) == "WORLDBOSS"),
            physical_immune_indexes=immune,
            effective_armor_by_index={i: t["effective_armor"] for i, t in active.items()
                                      if t.get("effective_armor") is not None},
            v30_active=raw.get("track_a_v30_active", False),
            sweeping_strikes_cost=self.sweeping_strikes_cost,
            in_combat=now >= self.combat_start_ms, rage=raw["power"]["current"],
            stance=raw["stance"], target_hp_pct=raw["target_health_percent"],
            target_max_hp=raw["target_health_max"], target_name=self.target_names.get(index, ""),
            target_index=index, attackable_target_indexes=tuple(active),
            target_health_by_index={i: row["current_health"] for i, row in active.items()},
            target_health_pct_by_index={
                i: 100 * row["current_health"] / row["maximum_health"] for i, row in active.items()
            },
            classification=self.target_classifications[index], nearby_count=count,
            melee_count=count if self.distance <= 5 else 0, distance_yards=self.distance,
            race=self.race, last_cast_name=self.last_cast_name,
            last_slam_completed_ms=self.last_slam_completed_ms,
            last_mh_swing_ms=self.last_mh_swing_ms, mh_swing_speed_ms=duration,
            mh_swing_remaining_ms=raw["mh_swing_remaining_ms"],
            slam_cast_ms=cast["duration_ms"] if slam else round(self.base_slam_ms * duration / self.weapon_speed_ms),
            slam_remaining_ms=cast["remaining_ms"] if slam else 0,
            gcd_remaining_ms=raw["gcd_remaining_ms"], buffs=frozenset(buffs),
            sunder_stacks=sunder, queue=None if queue == "NONE" else "warrior." + queue.lower(),
            queue_active=raw["swing_queue"]["status"] == "ACTIVE",
            manual_sunder_masked=bool(semantics.get("effective_armor_events_total")),
            set_bonus_count=self.set_bonus_count, dreadnaught_piece_count=self.dreadnaught_piece_count,
            heroic_strike_cost=self.hs_cost, cleave_cost=self.cleave_cost,
            whirlwind_cost=self.whirlwind_cost, execute_cost=self.execute_cost,
        )

    def _decide(self, state: TrackAStateV1) -> str | None:
        """Observe each registered capability once per live decision, before priority."""
        if self._binding:
            for row in self._binding.resources:
                if row.action and state.action(RESOURCE_ACTION_KEYS[row.key]) is None:
                    raise ValueError(f"missing native activation binding for {row.key}")
            blocked = {
                row.action for row in self._binding.resources
                if self._remaining.get(row.key) == 0
            }
            if blocked or self._ready_at:
                state = replace(state, actions=tuple(
                    replace(a, legal=False, ready_in_ms=max(a.ready_in_ms, self._ready_at[a.action] - state.now_ms))
                    if self._ready_at.get(a.action, 0) > state.now_ms else a
                    for a in state.actions if a.action not in blocked
                ))
        self._observations += 1
        ready = {k for k, key in RESOURCE_ACTION_KEYS.items() if state.ready(key)}
        self._ready.update(ready)
        if self._observer:
            self._observer(state)
        if self._arbitrator is not None:
            return self._arbitrator.decide(self, state, ready)
        eligible = set()
        choice = self.base_decision(state, ready, self.policy, self._binding and self._binding.profile, eligible)
        self._eligible.update(eligible)
        return choice

    def base_decision(self, state, ready, chooser, profile, eligible):
        """Apply native or M1 priority once, before any residual intervention."""
        if state.physical_retarget:
            return state.physical_retarget
        if self._binding:
            micro_eligible = {k for k in profile.eligible_resources(state) & ready
                              if k not in self._macro and self._permissions[k]}
            eligible.update(micro_eligible)
            for resource, gate in self._macro.items():
                if not macro_allowed(self._binding, self._permissions, resource, state):
                    continue
                key = RESOURCE_ACTION_KEYS[resource]
                if resource in ready and gate(state):
                    eligible.add(resource)
                    return key
                if (resource == "sweeping_strikes" and resource not in ready and not state.cd(key)
                        and getattr(gate, "prepare_sweeping", gate)(state)):
                    # Stay in Battle while pooling the five rage lost to the
                    # Tactical Mastery cap. Never consume an SS occurrence here.
                    if state.stance != "battle":
                        if self._micro_probe:
                            choice = self._micro_probe(state, "warrior.battle_stance")
                            if choice is None:
                                # Defer the stance change without blocking other legal GCDs.
                                continue
                            if choice in ("warrior.cleave", "warrior.whirlwind"):
                                return choice
                        return "warrior.battle_stance" if state.ready("warrior.battle_stance") else None
                    if (self._sweeping_bloodrage_bridge and state.rage < state.sweeping_strikes_cost
                            and "bloodrage" in ready
                            and macro_allowed(self._binding, self._permissions, "bloodrage", state)):
                        if "bloodrage" in micro_eligible:
                            return "warrior.bloodrage"
                        if "bloodrage" in self._macro and self._macro["bloodrage"](state):
                            eligible.add("bloodrage")
                            return "warrior.bloodrage"
                    return None
            if self._macro_refs:
                state = replace(state, actions=tuple(a for a in state.actions if a.action not in self._macro_refs))
        choice = chooser(state)
        if self._micro_probe:
            choice = self._micro_probe(state, choice)
        if self._binding and (choice in ACTION_RESOURCES or NATIVE_ACTION_REFS.get(choice) in self._bound_refs):
            if ACTION_RESOURCES.get(choice) not in micro_eligible:
                raise ValueError(f"activation outside micro permissions: {choice}")
        return choice

    def press(self, bridge: SimulatorBridgeDynamicV4, raw: Mapping[str, Any]) -> Mapping[str, Any]:
        """Run one ready physical key. Fail loudly on rejected or stale actions."""
        if not raw["press_clock"]["ready"] or not raw["needs_input"]:
            raise ValueError("expected a ready external press")
        if self._binding:
            self._binding.validate_session(self, bridge, raw)
        if self._last_target is not None and self._last_target != self._target_guids.get(
            raw["target_index"], raw["target_index"]
        ):
            for event in bridge.dynamic_damage_receipts().receipts:
                if event.retargeted_to is not None and event.time_ms >= self._last_seen_ms:
                    self._retarget = (event.time_ms, event.retargeted_to)
        seen = set()
        while True:
            self.observe_results(bridge)
            state = self.visible_state(raw, bridge.actions())
            if not state.nearby_count:
                return raw
            key = self._decide(state)
            if key is None:
                return raw
            if key in seen:
                raise RuntimeError(f"repeated action on one key: {key}")
            seen.add(key)
            attempt_id = None
            ref = None
            if key.startswith("target:"):
                index = int(key.split(":")[1])
                if index not in state.physical_attackable_target_indexes or index == state.target_index:
                    raise ValueError("invalid explicit retarget")
                self.native_submissions += 1
                result = bridge.set_target(index)
                accepted = result.changed and result.target_index == index
            elif key == "stop_cast":
                self.native_submissions += 1
                result = bridge.stop_cast()
                accepted = result.accepted
            elif key == "cancel_queue":
                self.native_submissions += 1
                result = bridge.cancel_queue()
                accepted = result.canceled
            else:
                action = state.action(key)
                if not state.ready(key) or action is None:
                    raise RuntimeError(f"policy requested an unavailable action: {key}")
                ref = action.action
                if action.result_bearing:
                    attempt_id = f"track-a-{len(self.accepted)}"
                elif key == "warrior.slam":
                    raise RuntimeError("Slam lacks v29 result metadata")
                self.native_submissions += 1
                result = bridge.act(ref, attempt_id=attempt_id)
                accepted = result.casted
                if result.consumes_decision != action.triggers_gcd:
                    raise RuntimeError(f"unexpected native lane for {key}")
            if not accepted:
                raise RuntimeError(f"native rejection at {state.now_ms} ms: {key}")
            resource = ACTION_RESOURCES.get(key)
            if resource in self._remaining:
                self._remaining[resource] -= 1
            if attempt_id:
                self._pending[attempt_id] = key
            consumed = False if key.startswith("target:") else result.consumes_decision
            self.accepted.append(TrackAPressActionV1(
                state.now_ms, key, raw["target_index"], state.target_hp_pct, ref, attempt_id,
                consumed, result.state["gcd_remaining_ms"],
            ))
            if self._arbitrator is not None:
                self._arbitrator.on_accepted(self.accepted[-1], bridge)
                callback = None
            else:
                callback = getattr(self._macro.get(resource), "on_action_accepted", None)
            if callback is not None:
                receipt = next((a for a in bridge.actions() if a.action == ref), None)
                if (receipt is None or receipt.cooldown_duration_ms <= 0
                        or receipt.ready_in_ms != receipt.cooldown_duration_ms):
                    raise RuntimeError(f"missing native cooldown start for {key}")
                callback(ref, state.now_ms, receipt)
            raw = result.state
            if raw["finished"] or consumed:
                self.observe_results(bridge)
                return raw
