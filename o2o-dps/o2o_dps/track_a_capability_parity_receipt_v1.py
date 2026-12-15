"""Gate 1 compares actual player inputs and live Track A activation bindings."""

from __future__ import annotations

from dataclasses import asdict, dataclass, fields, replace
from hashlib import sha256
import json
from typing import Any, Iterable, Mapping

from .sim_bridge import ActionRef, AvailableAction
from .cat_warrior_evil_policy_v1 import WarriorEvilProfileV1
from .contra260817_xxkbz_policy_v1 import ContraXXKBZProfileV1
from .track_a_historical_build_v1 import TrackAHistoricalBuildV1, TrackATargetV1
from .track_a_native_capabilities_v1 import (
    NATIVE_ACTION_REFS, RESOURCE_ACTION_KEYS, SWEEPING_COST, TrackAPressSessionV1, cat_target_is_boss,
    effective_sweeping_cost,
)
from .trinket_cooldowns_v1 import TRINKET_ACTIVATION_MAP, TRINKET_CLOCKS, TRINKET_ITEM_BY_EFFECT
from .wowsims_profile import WARRIOR_TALENT_FIELDS


PERMISSION_KEYS = frozenset(RESOURCE_ACTION_KEYS)
_CONSUMABLES = {"mighty_rage_potion", "goblin_sapper_charge", "juju_flurry"}
_Profile = WarriorEvilProfileV1 | ContraXXKBZProfileV1
_ARMOR_DEBUFFS = ("sunderArmor", "faerieFire", "curseOfRecklessness")
_Fields = tuple[tuple[str, Any], ...]
_Binding = tuple[int, int, ActionRef]
_SWEEPING_AURA_MS = 10_000


def native_build_hash(
    request: Mapping[str, Any], dynamic: Mapping[str, Any],
    route_gates: Mapping[str, Any] | None = None,
    player_state: Mapping[str, Any] | None = None,
) -> str:
    """Hash the actual wire inputs including encounter stats and target timelines."""
    return sha256(json.dumps(
        [request, dynamic, route_gates, player_state],
        sort_keys=True, separators=(",", ":"), allow_nan=False,
    ).encode()).hexdigest()


def _fields(values: Mapping[str, Any]) -> _Fields:
    """Freeze nested protobuf messages such as consumes.miscConsumes."""
    return tuple((key, _fields(v) if isinstance(v, Mapping) else v)
                 for key, v in sorted(values.items()))


def _object(values: _Fields) -> dict[str, Any]:
    return {key: _object(v) if isinstance(v, tuple) else v for key, v in values}


def _talents(encoded: str, ravager: int) -> tuple[int, int, int]:
    # Turtle Ravager contributes Fury points outside the legacy talent string.
    trees = encoded.split("-")
    if len(trees) > 3 or type(ravager) is not int or not 0 <= ravager <= 3:
        raise ValueError("invalid Warrior talent layout")
    arms, fury, protection = trees + [""] * (3 - len(trees))
    learned: dict[str, str] = {}
    for ranks, names in zip(trees, WARRIOR_TALENT_FIELDS):
        if len(ranks) > len(names) or any(rank not in "0123456789" for rank in ranks):
            raise ValueError("invalid Warrior talent ranks")
        learned.update(zip(names, ranks))
    if (
        learned.get("sweepingStrikes") != "1"
        or learned.get("deathWish") != "1"
        or learned.get("bloodthirst", "0") != "0"
    ):
        raise ValueError("expected Sweeping Strikes and Death Wish without Bloodthirst")
    return sum(map(int, arms)), sum(map(int, fury)) + ravager, sum(map(int, protection))


def _bindings(gear: tuple[int, ...]) -> tuple[_Binding, ...]:
    return tuple(
        (slot, item, TRINKET_ACTIVATION_MAP[item])
        for slot, item in enumerate(gear[12:14], 13)
        if item in TRINKET_ACTIVATION_MAP
    )


@dataclass(frozen=True)
class ResourceBindingV1:
    key: str
    action: ActionRef | None
    owner: str
    quantity: int | None
    personal_ms: int
    shared_group: str | None
    shared_lock_ms: int
    initial_remaining_ms: int


@dataclass(frozen=True)
class ResourceEvidenceV1:
    ready: int
    eligible: int
    accepted: int
    quantity_remaining: int | None


@dataclass(frozen=True)
class BurstStageEvidenceV1:
    stage: int
    trigger: str | None
    boss_hp_threshold_pct: float | None
    resources: tuple[str, ...]
    reachable: bool


@dataclass(frozen=True)
class TriggerContextV1:
    """Structural activation opportunities. No realized kills or policy outcomes."""

    horizon_ms: int
    battle_at_load: bool
    battle_switch_bound: bool
    racial_bound: bool
    berserker_at_load: bool
    berserker_switch_bound: bool
    cat_source_attempt_rage: int
    in_melee_range: bool
    allow_explicit_retarget: bool
    # (start, end, possible active primaries), before realized policy outcomes.
    active_windows: tuple[tuple[int, int, tuple[int, ...]], ...]
    melee_windows: tuple[tuple[int, int, tuple[int, ...]], ...]
    # (dead predecessor, successor, minimum cumulative gap)
    gate_delays: tuple[tuple[int, int, int], ...] = ()
    sweeping_cost: int = SWEEPING_COST

    @classmethod
    def from_load(cls, build: TrackAHistoricalBuildV1, state: Mapping[str, Any],
                  registered: Mapping[ActionRef, AvailableAction],
                  allow_explicit_retarget: bool = False) -> TriggerContextV1:
        horizon = build.dynamic.idle_advance_horizon_ms
        available = set(range(len(build.target_registry)))
        in_range = build.player.get("distanceFromTarget", 5) <= 5
        auto = build.dynamic.retarget_mode == "NEXT_ALIVE_CYCLIC"
        active_windows, melee_windows = [], []

        def window(start: int, end: int, indexes: Iterable[int], primary: int) -> None:
            if start >= end:
                return
            # Native auto-retarget follows cyclic order on loss of the primary.
            # The last possible primary is alone by the time it can be selected.
            # Explicit-target mode supplies no retarget path to either expert.
            ordered = tuple(sorted(indexes, key=lambda i: (i < primary, i)))
            if not ordered or (not (auto or allow_explicit_retarget) and primary not in ordered):
                return
            active_windows.append((start, end, ordered if auto or allow_explicit_retarget else ordered[:1]))
            if in_range and len(ordered) > 1:
                primaries = ordered[:-1] if auto else ordered[:1]
                melee_windows.append((start, end, ordered if allow_explicit_retarget else primaries))

        start, primary = 0, state["target_index"]
        for event in build.dynamic.attackability_events:
            window(start, min(event.time_ms, horizon), available, primary)
            start = event.time_ms
            if event.attackable:
                available.add(event.target_index)
            else:
                available.discard(event.target_index)
            if auto and primary not in available and available:
                primary = min(available, key=lambda i: (i < primary, i))
        window(start, horizon, available, primary)
        paths: dict[int, dict[int, int]] = {}
        if build.route_gates:
            # Different waves cannot jointly authorize a multi-target trigger.
            # A successor cannot start before the gaps on its predecessor path.
            for gate in build.route_gates.gates:
                delays = {}
                for i in gate.predecessor_target_indexes:
                    for pred, gap in {i: 0, **paths.get(i, {})}.items():
                        delays[pred] = max(delays.get(pred, 0), gap + gate.gap_ms)
                paths.update(dict.fromkeys(gate.unlock_target_indexes, delays))
                start = max(delays.values())
                window(start, horizon, gate.unlock_target_indexes, gate.unlock_target_indexes[0])
        return cls(
            horizon, state["stance"].lower() == "battle",
            NATIVE_ACTION_REFS["warrior.battle_stance"] in registered,
            any(k.startswith("racial.") and ref in registered for k, ref in NATIVE_ACTION_REFS.items()),
            state["stance"].lower() == "berserker",
            NATIVE_ACTION_REFS["warrior.berserker_stance"] in registered,
            10 if sum(47261 <= item.get("id", 0) <= 47269
                      for item in build.player["equipment"]["items"]) >= 2 else 20,
            in_range, allow_explicit_retarget, tuple(active_windows), tuple(melee_windows),
            tuple((i, j, gap) for j, delays in paths.items() for i, gap in delays.items()),
            effective_sweeping_cost(build.dynamic.track_a_v30_calibration),
        )

    def sweep_windows(self, p: _Profile, registry: tuple[TrackATargetV1, ...],
                      ready_ms: int, combat_start_ms: int) -> Iterable[tuple[int, int, int, tuple[int, ...]]]:
        """Yield primary, first and last activation ms, and primaries already lost."""
        if not p.sweeping_enabled:
            return
        for start, end, indexes in self.melee_windows:
            at = max(ready_ms, start)
            if at >= end:
                continue
            precombat = at < combat_start_ms
            if isinstance(p, WarriorEvilProfileV1):
                threshold = (self.cat_source_attempt_rage if p.sweeping_stance_mode == "source_faithful"
                             else self.sweeping_cost)
                if self.battle_at_load or (self.battle_switch_bound and (
                        p.sweeping_rage_cap > threshold or
                        precombat and p.sweeping_stance_mode == "v29_30rage_adapted")):
                    for i in indexes:
                        yield i, at, end - 1, ()
                continue
            can_switch = p.sweeping_stance_mode == "v29_30rage_adapted" and self.battle_switch_bound
            if not (self.battle_at_load or can_switch):
                continue
            rage_trigger = p.sweeping_in_combat_rage and end > combat_start_ms
            # The in-combat branch can request a stance swap below 30. A
            # separate Battle branch can then wait for the final rage tick.
            can_prepare = self.battle_at_load or (rage_trigger and p.sweeping_rage_threshold > 10)
            for position, i in enumerate(indexes):
                target = registry[i]
                if target.max_hp < p.sweeping_hp_threshold:
                    continue
                lost = () if self.allow_explicit_retarget else indexes[:position]
                if p.sweeping_precombat and precombat:
                    yield i, at, min(end, combat_start_ms) - 1, lost
                if not p.sweeping_on_boss and target.classification == "WORLDBOSS":
                    continue
                if p.sweeping_battle_stance and can_prepare or (
                    rage_trigger and p.sweeping_rage_threshold > self.sweeping_cost
                ):
                    first = at if p.sweeping_battle_stance and self.battle_at_load else max(at, combat_start_ms)
                    yield i, first, end - 1, lost

    def sweep_primaries(self, p: _Profile, registry: tuple[TrackATargetV1, ...],
                        ready_ms: int, combat_start_ms: int) -> tuple[int, ...]:
        return tuple(sorted({i for i, *_ in self.sweep_windows(p, registry, ready_ms, combat_start_ms)}))

    def can_sweep(self, p: _Profile, registry: tuple[TrackATargetV1, ...],
                  ready_ms: int, combat_start_ms: int) -> bool:
        return bool(self.sweep_primaries(p, registry, ready_ms, combat_start_ms))


# Effect spell IDs are Chronicle history keys. The v29 actuator may instead
# be an item. GNPP has no v29 actuator but still consumes the potion clock.
_CLOCKS = {
    "death_wish": (12328, 180_000, None, 0),
    "recklessness": (1719, 1_800_000, None, 0),
    "sweeping_strikes": (12292, 30_000, None, 0),
    "bloodrage": (2687, 60_000, None, 0),
    "berserker_rage": (18499, 30_000, None, 0),
    "mighty_rage_potion": (17528, 120_000, "combat_potion", 120_000),
    "goblin_sapper_charge": (13241, 300_000, "engineering_explosive", 60_000),
    "juju_flurry": (16322, 60_000, "attack_speed_buff", 10_000),
}


def _resource_bindings(
    equipped: Mapping[int, int], registered: Mapping[ActionRef, AvailableAction],
    permissions: Mapping[str, bool], macro: set[str], quantities: Mapping[str, int],
    offsets: Mapping[str, int], combat_start_ms: int,
) -> tuple[ResourceBindingV1, ...]:
    if not macro <= PERMISSION_KEYS or not quantities.keys() <= _CONSUMABLES:
        raise ValueError("unmapped macro resource or consumable")
    if any(type(v) is not int or v < 0 for v in quantities.values()):
        raise ValueError("quantities must be nonnegative integers")
    shared = {}
    for key, offset in offsets.items():
        if type(offset) is not int or offset >= 0:
            raise ValueError("historical activation offsets must be negative milliseconds")
        at = combat_start_ms + offset
        if key in {"17546", "13458", "17528", "13442", "45425", "61181", "mighty_rage_potion"}:
            shared["combat_potion"] = max(shared.get("combat_potion", 0), at + 120_000)
        if key.isdecimal():
            item = TRINKET_ITEM_BY_EFFECT.get(int(key), int(key))
        elif key in {"trinket_slot_13", "trinket_slot_14"}:
            item = equipped[int(key[-2:])]
        elif key in _CLOCKS:
            continue
        else:
            raise ValueError(f"unmapped cooldown history key {key}")
        clock = TRINKET_CLOCKS.get(item)
        if clock and clock.shared_group:
            group = clock.shared_group
            shared[group] = max(shared.get(group, 0), at + clock.shared_lock_ms)

    rows = []
    for key, action_key in RESOURCE_ACTION_KEYS.items():
        if key in _CLOCKS:
            effect, personal, group, lock = _CLOCKS[key]
            ref = NATIVE_ACTION_REFS[action_key]
        else:
            clock = TRINKET_CLOCKS.get(equipped[int(key[-2:])])
            ref = clock.action if clock else None
            effect = clock.effect_spell_id if clock else None
            personal = clock.personal_ms if clock else 0
            group = clock.shared_group if clock else None
            lock = clock.shared_lock_ms if clock else 0
        native = registered.get(ref)
        if native is None:
            if permissions[key] or (personal and key not in _CONSUMABLES) or quantities.get(key):
                raise ValueError(f"missing native activation binding for {key}")
            ref = None
        elif (native.triggers_gcd != (key in {"death_wish", "recklessness", "berserker_rage"})
              or native.cooldown_duration_ms != personal):
            raise ValueError(f"incorrect v29 activation binding for {key}")
        if key in _CONSUMABLES and permissions[key] and key not in quantities:
            raise ValueError(f"missing initial quantity for {key}")
        quantity = quantities.get(key, 0) if key in _CONSUMABLES else None
        aliases = {key, str(effect)}
        if ref and ref.item_id:
            aliases.add(str(ref.item_id))
        if key.startswith("trinket_slot_"):
            aliases.add(str(equipped[int(key[-2:])]))
        if key == "juju_flurry":
            aliases.add("12450")
        own = max((combat_start_ms + offsets[k] + personal for k in aliases if k in offsets), default=0)
        remaining = max(0, own, shared.get(group, 0))
        if native and native.ready_in_ms and abs(native.ready_in_ms - remaining) > 1:
            raise ValueError(f"unexplained initial native clock for {key}")
        rows.append(ResourceBindingV1(
            key, ref, "macro" if key in macro else "micro", quantity, personal, group, lock, remaining,
        ))
    return tuple(rows)


def _boss_targets(profile: _Profile, registry: tuple[TrackATargetV1, ...]) -> set[int]:
    if isinstance(profile, WarriorEvilProfileV1):
        return {t.target_index for t in registry if cat_target_is_boss(t.classification, t.max_hp, t.name)}
    return {t.target_index for t in registry if t.classification == "WORLDBOSS"}


def _policy_gates(
    profile: _Profile, equipped: Mapping[int, int], registry: tuple[TrackATargetV1, ...],
    resources: tuple[ResourceBindingV1, ...], context: TriggerContextV1,
    combat_start_ms: int,
) -> tuple[dict[str, bool], tuple[int, ...], tuple[str, ...], tuple[BurstStageEvidenceV1, ...]]:
    """Intersect configured grants with the load's structural opportunities."""
    macro = {r.key for r in resources if r.owner == "macro"}
    allowed = profile.capability_permissions(equipped)
    if any(not allowed[k] for k in macro):
        raise ValueError("macro controller cannot enable a disabled profile resource")
    refs = [row.action for row in resources if allowed[row.key] and row.action]
    if len(refs) != len(set(refs)):
        raise ValueError("each enabled physical activation must have exactly one resource owner")
    by_resource = {row.key: row for row in resources}
    cat = isinstance(profile, WarriorEvilProfileV1)
    berserker = context.berserker_at_load or (
        context.berserker_switch_bound and (not cat or profile.berserker_stance_enabled)
    )
    bosses = _boss_targets(profile, registry)
    sweep = "sweeping_strikes"
    sweep_primaries = context.sweep_primaries(
        profile, registry, by_resource[sweep].initial_remaining_ms, combat_start_ms,
    )

    def opportunity(key: str, *, boss_only: bool = False) -> bool:
        row = by_resource[key]
        if row.action is None or row.quantity == 0:
            return False
        if key == sweep:
            return bool(sweep_primaries)
        if key in {"recklessness", "berserker_rage"} and not berserker:
            return False
        if (cat and key != "recklessness" or key == "bloodrage") and not context.in_melee_range:
            return False
        at = row.initial_remaining_ms
        if cat or key == "bloodrage":
            at = max(at, combat_start_ms)
        if cat and key.startswith("trinket_slot_") and key not in macro:
            at = max(at, combat_start_ms + 3001)
        if cat and key == "bloodrage" and key not in macro:
            if not (profile.whirlwind_enabled or
                    sweep_primaries and profile.sweeping_stance_mode == "v29_30rage_adapted"):
                return False
        return any(max(start, at) < end and (not boss_only or bosses.intersection(indexes))
                   for start, end, indexes in context.active_windows)

    effective = {key: enabled and opportunity(key) for key, enabled in allowed.items()}
    if cat:
        restricted = {
            "death_wish": profile.death_wish_boss_only,
            "juju_flurry": profile.juju_flurry_boss_only,
            **{f"trinket_slot_{s}": profile.trinket_boss_only_for(s) for s in (13, 14)},
        }
        boss_only = tuple(sorted(k for k in restricted if restricted[k] and allowed[k]))
        for key in boss_only:
            effective[key] = opportunity(key, boss_only=True)
        return effective, sweep_primaries, boss_only, ()

    if not profile.burst_enabled:
        return effective, sweep_primaries, (), ()
    stages = {i: stage for i, stage in enumerate((profile.stage1, profile.stage2), 1) if stage.enabled}
    if not stages:
        raise ValueError("burst enabled without a reachable Contra stage")
    independent = {k for k in macro | {sweep} if effective[k]}
    has_boss = any(bosses.intersection(indexes) for _, _, indexes in context.active_windows)
    grants = {
        i: tuple(sorted(k for k, v in stage.capability_permissions(equipped).items()
                        if v and (i == 1 or context.in_melee_range or k == "mighty_rage_potion")))
        for i, stage in stages.items()
    }

    delays = {(i, j): gap for i, j, gap in context.gate_delays}

    def sweeping_overlap(ready_ms: int, boss_only: bool) -> bool:
        # Losing the second target prevents new casts but does not cancel an
        # existing aura. Earlier cyclic primaries had to die before this cast.
        for primary, first, last, lost in context.sweep_windows(
            profile, registry, by_resource[sweep].initial_remaining_ms, combat_start_ms,
        ):
            for start, end, indexes in context.active_windows:
                for t in indexes:
                    if t in lost or (t, primary) in delays or (boss_only and t not in bosses):
                        continue
                    gap = delays.get((primary, t), 0)
                    if gap < _SWEEPING_AURA_MS and max(first + gap, start, ready_ms) < min(
                        last + _SWEEPING_AURA_MS, end,
                    ):
                        return True
        return False

    for i, stage in stages.items():
        if stage.trigger_key == RESOURCE_ACTION_KEYS[sweep]:
            restricted = stage.boss_hp_threshold_pct is not None
            possible = tuple(k for k in grants[i]
                             if sweeping_overlap(by_resource[k].initial_remaining_ms, restricted))
            if not possible and (grants[i] or not sweeping_overlap(0, restricted)):
                raise ValueError(f"unreachable Contra trigger or activation binding in stage {i}")
            grants[i] = possible

    def reachable_stages(allow_boss: bool) -> set[int]:
        # A stage cannot supply its own prerequisite (e.g. waiting for its own
        # MRP). Follow prerequisite chains twice so a buff produced exclusively
        # by a boss stage cannot grant unrestricted permissions on trash.
        sources = set(independent)
        active = set()
        for _ in stages:
            for i, stage in stages.items():
                if i in active or (stage.boss_hp_threshold_pct is not None and not allow_boss):
                    continue
                trigger = stage.trigger_key
                if trigger == "racial":
                    if not context.racial_bound or not any(stages[j].racials_enabled for j in active):
                        continue
                elif trigger is not None and not any(
                    by_resource[k].action == NATIVE_ACTION_REFS[trigger] and effective[k]
                    for k in sources
                ):
                    continue
                if stage.boss_hp_threshold_pct == 0:
                    raise ValueError("unreachable Contra trigger at zero boss HP")
                active.add(i)
                sources.update(grants[i])
        return active

    reachable = reachable_stages(has_boss)
    granted = {k for i in reachable for k in grants[i]}
    for i in stages.keys() - reachable:
        # A redundant boss-only stage on a trash pull contributes no permission.
        if stages[i].trigger_key or not set(grants[i]) <= granted:
            raise ValueError(f"unreachable Contra trigger or activation binding in stage {i}")
    if not reachable:
        raise ValueError("no reachable Contra burst trigger")
    unrestricted = {k for i in reachable_stages(False) for k in grants[i]}
    boss_only = tuple(sorted(granted - unrestricted))
    for key in effective.keys() - {sweep, "bloodrage", "berserker_rage"}:
        effective[key] = key in granted and opportunity(key, boss_only=key in boss_only)
    return effective, sweep_primaries, boss_only, tuple(
        BurstStageEvidenceV1(i, s.trigger_key, s.boss_hp_threshold_pct, grants[i], i in reachable)
        for i, s in stages.items()
    )


@dataclass(frozen=True)
class TrackACapabilityParityReceiptV1:
    policy: str
    profile: _Profile
    seed: int
    combat_start_ms: int
    build_hash: str
    dynamic_config_digest: str
    environment_generation: int
    gear: tuple[int, ...]
    enchants: tuple[int, ...]
    talents: tuple[int, int, int]
    talents_string: str
    ravager_rank: int
    trinket_bindings: tuple[_Binding, ...]
    consumes: _Fields
    professions: _Fields
    raid_buffs: _Fields
    party_buffs: _Fields
    player_buffs: _Fields
    debuffs: _Fields
    armor_mode: str
    armor_ownership: str
    manual_sunder_masked: bool
    target_registry: tuple[TrackATargetV1, ...]
    target_classifications: tuple[tuple[str, str], ...]
    permissions: tuple[tuple[str, bool], ...]
    sweep_primaries: tuple[int, ...]
    macro_resources: tuple[str, ...]
    boss_only: tuple[str, ...]
    stages: tuple[BurstStageEvidenceV1, ...]
    trigger_context: TriggerContextV1
    sweeping_stance_mode: str
    resources: tuple[ResourceBindingV1, ...]
    initial_cooldown_offsets_ms: tuple[tuple[str, int], ...]
    unsupported_in_v29: tuple[int, ...] = (17546,)
    observations: int = 0
    readiness_checks: int = 0
    evidence: tuple[tuple[str, ResourceEvidenceV1], ...] = ()

    @property
    def runtime_permissions(self) -> dict[str, bool]:
        """Configured, physically bound grants. Structural windows are offline evidence only."""
        grants = self.profile.capability_permissions({13: self.gear[12], 14: self.gear[13]})
        return {r.key: grants[r.key] and r.action is not None and r.quantity != 0 for r in self.resources}

    @classmethod
    def _from_native_load(
        cls, policy: str, build: TrackAHistoricalBuildV1, seed: int,
        state: Mapping[str, Any], actions: Iterable[AvailableAction], profile: _Profile,
        macro: Mapping[str, Any], quantities: Mapping[str, int],
        initial_offsets: Mapping[str | int, int], combat_start_ms: int,
        allow_explicit_retarget: bool = False,
    ) -> TrackACapabilityParityReceiptV1:
        raid = build.request["raid"]
        party = raid["parties"][0]
        player = build.player
        equipment = player["equipment"]["items"]
        gear = tuple(row.get("id", 0) for row in equipment)
        equipped = {13: gear[12], 14: gear[13]}
        talents_string = player["talentsString"]
        ravager = player["warrior"]["options"]["ravagerRank"]
        semantics = state["dynamic_target_semantics"]
        if semantics["config_digest"] != build.dynamic.content_sha256:
            raise ValueError("loaded dynamic environment differs from request")
        registry = build.target_registry
        if len(set(t.guid for t in registry)) != len(registry) or not (
            len(registry) == len(semantics["targets"]) == len(build.request["encounter"]["targets"])
        ):
            raise ValueError("invalid scenario target registry")
        for i, t in enumerate(registry):
            native = semantics["targets"][i]
            if (t.target_index != i or native["target_index"] != i or t.max_hp != native["maximum_health"]
                    or t.name != build.request["encounter"]["targets"][i]["name"]):
                raise ValueError("target registry differs from native load")
        offsets = {str(k): v for k, v in initial_offsets.items()}
        if len(offsets) != len(initial_offsets):
            raise ValueError("duplicate historical activation offsets")
        registered = {a.action: a for a in actions}
        for slot, item in equipped.items():
            if item not in TRINKET_CLOCKS and item and ActionRef(item_id=item) in registered:
                raise ValueError(f"unmapped active trinket in slot {slot}")
        permissions = profile.capability_permissions(equipped)
        resources = _resource_bindings(
            equipped, registered, permissions, set(macro), quantities, offsets, combat_start_ms,
        )
        context = TriggerContextV1.from_load(build, state, registered, allow_explicit_retarget)
        permissions, primaries, boss_only, stages = _policy_gates(
            profile, equipped, registry, resources, context, combat_start_ms,
        )
        return cls(
            policy=policy, profile=profile, seed=seed, combat_start_ms=combat_start_ms,
            build_hash=native_build_hash(
                build.request, build.dynamic.to_wire(), build.route_gates.to_wire() if build.route_gates else None
            ),
            dynamic_config_digest=semantics["config_digest"],
            environment_generation=semantics["environment_generation"],
            gear=gear, enchants=tuple(row.get("enchant", 0) for row in equipment),
            talents=_talents(talents_string, ravager), talents_string=talents_string, ravager_rank=ravager,
            trinket_bindings=_bindings(gear),
            consumes=_fields(player.get("consumes", {})),
            professions=_fields({k: player[k] for k in ("profession1", "profession2") if k in player}),
            raid_buffs=_fields(raid.get("buffs", {})), party_buffs=_fields(party.get("buffs", {})),
            player_buffs=_fields(player.get("buffs", {})), debuffs=_fields(raid.get("debuffs", {})),
            armor_mode=build.armor_mode, armor_ownership=build.armor_ownership,
            manual_sunder_masked=build.manual_sunder_masked,
            target_registry=registry, target_classifications=tuple((t.guid, t.classification) for t in registry),
            permissions=tuple(sorted(permissions.items())), sweep_primaries=primaries,
            macro_resources=tuple(sorted(macro)), boss_only=boss_only, stages=stages, trigger_context=context,
            sweeping_stance_mode=profile.sweeping_stance_mode, resources=resources,
            initial_cooldown_offsets_ms=tuple(sorted(offsets.items())),
        )

    def validate_session(self, session: TrackAPressSessionV1, bridge: Any, raw: Mapping[str, Any]) -> None:
        semantics = raw["dynamic_target_semantics"]
        index = raw["target_index"]
        if (session._bridge is not bridge or session.policy is not session._bound_policy
                or self.environment_generation != semantics["environment_generation"]
                or self.dynamic_config_digest != semantics["config_digest"]
                or not 0 <= index < len(self.target_registry)
                or raw["target_health_max"] != self.target_registry[index].max_hp
                or self.manual_sunder_masked != bridge.manual_sunder_masked
                or self.gear != session.gear or session.equipped != {13: self.gear[12], 14: self.gear[13]}
                or self.combat_start_ms != session.combat_start_ms
                or session._macro.keys() != {r.key for r in self.resources if r.owner == "macro"}
                or any(session.target_classifications.get(t.target_index) != t.classification
                       or session.target_names.get(t.target_index) != t.name
                       or session._target_guids.get(t.target_index) != t.guid for t in self.target_registry)):
            raise ValueError("Gate 1 session diverged from the bound policy, build or scenario registry")

    @classmethod
    def from_session(cls, session: TrackAPressSessionV1) -> TrackACapabilityParityReceiptV1:
        """Only native press observations may supply runtime evidence."""
        if not isinstance(session, TrackAPressSessionV1) or session._binding is None:
            raise ValueError("Gate 1 requires a loaded Track A session")
        binding = session._binding
        if session.technical_invalids or session.policy is not session._bound_policy:
            raise ValueError("invalid Gate 1 session execution")
        evidence = tuple((row.key, ResourceEvidenceV1(
            session._ready[row.key], session._eligible[row.key],
            sum(a.key == RESOURCE_ACTION_KEYS[row.key] for a in session.accepted),
            session._remaining.get(row.key),
        )) for row in binding.resources)
        receipt = replace(binding, observations=session._observations,
                          readiness_checks=session.readiness_checks, evidence=evidence)
        _validate_lane(receipt)
        return receipt

    @classmethod
    def from_build(cls, *args: Any, **kwargs: Any) -> TrackACapabilityParityReceiptV1:
        raise ValueError("Gate 1 requires from_session() after TrackAPressSessionV1.load()")

    def to_dict(self) -> dict[str, Any]:
        result = asdict(self)
        for key in ("consumes", "professions", "raid_buffs", "party_buffs", "player_buffs", "debuffs"):
            result[key] = _object(getattr(self, key))
        for key in ("target_classifications", "permissions", "initial_cooldown_offsets_ms", "evidence"):
            result[key] = dict(result[key])
        result["trinket_bindings"] = [
            {"slot": slot, "item_id": item, "activation": ref.to_wire()}
            for slot, item, ref in self.trinket_bindings
        ]
        result["resources"] = {
            r.key: {**asdict(r), "action": r.action.to_wire() if r.action else None}
            for r in self.resources
        }
        result["profile_type"] = type(self.profile).__name__
        result["greater_nature_protection_potion"] = {
            "effect_spell_id": 17546, "status": "unsupported-in-v29",
            "shared_group": "combat_potion", "shared_lock_ms": 120_000,
        }
        return json.loads(json.dumps(result, allow_nan=False))


def _validate_lane(lane: TrackACapabilityParityReceiptV1) -> None:
    if len(lane.build_hash) != 64 or any(c not in "0123456789abcdef" for c in lane.build_hash):
        raise ValueError(f"{lane.policy} invalid build SHA-256")
    if len(lane.gear) != 17 or len(lane.enchants) != 17 or not lane.gear[14] or (
        lane.gear[15] or lane.enchants[15]
    ):
        raise ValueError(f"{lane.policy} requires 17 slots with observed-empty offhand")
    if lane.talents != (21, 30, 0) or lane.talents != _talents(lane.talents_string, lane.ravager_rank):
        raise ValueError(f"{lane.policy} is missing the 21/30/0 talent build")
    if lane.trinket_bindings != _bindings(lane.gear):
        raise ValueError(f"{lane.policy} missing or incorrect active trinket binding")
    permissions = dict(lane.permissions)
    equipped = {13: lane.gear[12], 14: lane.gear[13]}
    if (len(lane.resources) != len(PERMISSION_KEYS) or {r.key for r in lane.resources} != PERMISSION_KEYS
            or any(r.owner not in ("micro", "macro") for r in lane.resources)
            or lane.macro_resources != tuple(sorted(r.key for r in lane.resources if r.owner == "macro"))):
        raise ValueError(f"{lane.policy} requires exactly one bound owner per resource")
    expected, primaries, boss_only, stages = _policy_gates(
        lane.profile, equipped, lane.target_registry, lane.resources, lane.trigger_context, lane.combat_start_ms,
    )
    if (len(lane.permissions) != len(PERMISSION_KEYS) or any(type(v) is not bool for v in permissions.values())
            or expected != permissions or lane.sweeping_stance_mode != lane.profile.sweeping_stance_mode):
        raise ValueError(f"{lane.policy} permissions differ from the bound profile")
    if (primaries, boss_only, stages) != (lane.sweep_primaries, lane.boss_only, lane.stages):
        raise ValueError(f"{lane.policy} burst restrictions differ from the bound profile")
    evidence = dict(lane.evidence)
    if (lane.observations <= 0 or set(evidence) != PERMISSION_KEYS
            or len(lane.evidence) != len(PERMISSION_KEYS)
            or lane.readiness_checks != sum(evidence[f"trinket_slot_{s}"].ready for s in (13, 14))):
        raise ValueError(f"{lane.policy} missing or inconsistent dynamic readiness evidence")
    runtime = lane.runtime_permissions
    for row in lane.resources:
        e = evidence[row.key]
        key = RESOURCE_ACTION_KEYS[row.key]
        ref = (TRINKET_ACTIVATION_MAP.get(equipped[int(key[-2:])])
               if key.startswith("trinket.") else NATIVE_ACTION_REFS[key])
        if row.action != ref and (row.key not in _CONSUMABLES or row.action is not None or row.quantity):
            raise ValueError(f"{lane.policy} invalid activation binding for {row.key}")
        if (not 0 <= e.accepted <= e.eligible <= e.ready <= lane.observations
                or (e.eligible and not runtime[row.key])
                or (permissions[row.key] and row.action is None)
                or (row.quantity is not None and (row.quantity < e.accepted
                    or e.quantity_remaining != row.quantity - e.accepted))):
            raise ValueError(f"{lane.policy} inconsistent evidence for {row.key}")
    if not lane.target_registry or lane.target_classifications != tuple(
        (t.guid, t.classification) for t in lane.target_registry
    ):
        raise ValueError(f"{lane.policy} invalid target classifications")
    debuffs = dict(lane.debuffs)
    if (lane.armor_mode not in ("native", "empirical")
            or lane.armor_ownership != ("native" if lane.armor_mode == "native" else "empirical_events")
            or lane.manual_sunder_masked != (lane.armor_mode == "empirical")
            or any(debuffs.get(k, False) != (lane.armor_mode == "native") for k in _ARMOR_DEBUFFS)):
        raise ValueError(f"{lane.policy} inconsistent armor ownership")


def verify_track_a_capability_parity(
    lane_receipts: Iterable[TrackACapabilityParityReceiptV1], *, require_same_owner: bool = False,
) -> bool:
    """Compare budgets and restrictions independently of live policy decisions."""
    lanes = tuple(lane_receipts)
    if len(lanes) < 2:
        raise ValueError("Gate 1 requires at least two policy lanes")
    seen = set()
    for lane in lanes:
        if not isinstance(lane, TrackACapabilityParityReceiptV1):
            raise ValueError("expected a frozen Track A capability receipt per lane")
        if not lane.policy.strip() or lane.policy in seen:
            raise ValueError("Gate 1 requires unique policy names")
        seen.add(lane.policy)
        _validate_lane(lane)
        mismatches = [
            f.name for f in fields(lane)
            if f.name not in {"policy", "profile", "stages", "environment_generation",
                              "observations", "readiness_checks", "evidence", "resources", "macro_resources"}
            and getattr(lane, f.name) != getattr(lanes[0], f.name)
        ]
        # Compare physical bindings and clocks by resource. Timing ownership
        # was validated locally above and can differ in a macro/micro swap.
        if {r.key: replace(r, owner="micro") for r in lane.resources} != {
            r.key: replace(r, owner="micro") for r in lanes[0].resources
        }:
            mismatches.append("resources")
        if require_same_owner and lane.macro_resources != lanes[0].macro_resources:
            mismatches.append("owner")
        # The experts classify some elites differently. Identically named
        # boss-only gates can therefore permit different target subsets.
        if lane.boss_only and _boss_targets(lane.profile, lane.target_registry) != _boss_targets(
            lanes[0].profile, lanes[0].target_registry
        ):
            mismatches.append("boss_only target eligibility")
        if mismatches:
            raise ValueError(f"{lane.policy} differs from {lanes[0].policy} in {', '.join(mismatches)}")
    return True
