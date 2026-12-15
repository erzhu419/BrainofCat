"""December UTK 21/30/0 actors and controlled v29 simulation inputs.

The actor gear and talent trees are observations. Buffs, consumes, professions,
opening resources and encounter assumptions are deliberately controlled. Keep
provenance outside the protobuf request sent to the bridge.
"""

from __future__ import annotations

from dataclasses import dataclass, field, replace
import math
from typing import Any, Mapping, Sequence

from .fury_encounter_scenarios_v1 import ARMOR_STAT_INDEX, HEALTH_STAT_INDEX
from .sim_bridge import BackgroundDamageEventV1
from .sim_bridge_dynamic_v2 import DynamicAttackabilityEventV2, DynamicEffectiveArmorEventV2
from .sim_bridge_dynamic_v4 import DynamicTargetHealthV4, DynamicTargetSemanticsConfigV4
from .sim_bridge_dynamic_v6 import RouteDeathGateConfigV1
from .wowsims_profile import WOW_SLOT_TO_WOWSIMS_SLOT, WOWSIMS_EQUIPMENT_SLOT_COUNT


# Both actors have the same trees. The catalog's turtle-client-build-position-map-v1
# projects these into simulator field order, with Ravager in options (not Slam).
TALENT_TREES = ("352000023320100000", "05055000503110500", "0000000000000000000")
TALENTS_STRING = "3020502033201-0505000501501005"
RAVAGER_RANK = 3

# CatEvent-Warrior.lua:614-628 and Contra_Onlogin.lua:161-168 check the
# same six names. Keys are WoW inventory slots, before the 17-slot projection.
_BROTHERHOOD_BY_SLOT = {1: 47270, 2: 47275, 3: 47271, 5: 47272, 7: 47273, 8: 47274}


def brotherhood_piece_count(items: Sequence[Mapping[str, int]]) -> int:
    """Read the current equipment, including overrides or a changed loadout."""
    if len(items) != WOWSIMS_EQUIPMENT_SLOT_COUNT:
        raise ValueError("Brotherhood count requires all 17 equipped slots")
    return sum(
        items[WOW_SLOT_TO_WOWSIMS_SLOT[slot]].get("id") == item
        for slot, item in _BROTHERHOOD_BY_SLOT.items()
    )


@dataclass(frozen=True)
class TrackATargetV1:
    """Identity supplied by the scenario, shared by every policy lane."""

    guid: str
    target_index: int
    classification: str
    name: str
    max_hp: float
    allowed_schools: tuple[str, ...] | None = None

    def __post_init__(self) -> None:
        if not all(isinstance(s, str) and s.strip() for s in (self.guid, self.name)):
            raise ValueError("each scenario target requires a GUID and name")
        if self.classification not in ("WORLDBOSS", "ELITE", "RAREELITE"):
            raise ValueError("invalid target classification")
        if type(self.target_index) is not int or self.target_index < 0:
            raise ValueError("invalid target index")
        if type(self.max_hp) not in (int, float) or not math.isfinite(self.max_hp) or self.max_hp <= 0:
            raise ValueError("invalid target maximum HP")
        object.__setattr__(self, "max_hp", float(self.max_hp))


@dataclass(frozen=True)
class TrackAActorSnapshotV1:
    name: str
    race: str
    items: tuple[int, ...]
    enchants: tuple[int, ...]
    talent_trees: tuple[str, ...] = TALENT_TREES

    def __post_init__(self) -> None:
        for field, vector in (("items", self.items), ("enchants", self.enchants)):
            if len(vector) != 19 or any(type(i) is not int or i < 0 for i in vector):
                raise ValueError(f"{field} must contain 19 observed Chronicle IDs")
            object.__setattr__(self, field, tuple(vector))
        if self.items[15] != 55127 or self.items[16] or self.enchants[16]:
            raise ValueError("UTK actor requires the verified 55127 two-hander and observed-empty offhand")
        if any(not self.items[slot - 1] for slot in WOW_SLOT_TO_WOWSIMS_SLOT if slot != 17):
            raise ValueError("incomplete UTK actor equipment")
        if tuple(self.talent_trees) != TALENT_TREES:
            raise ValueError("unsupported UTK talent layout")
        object.__setattr__(self, "talent_trees", TALENT_TREES)
        if self.race not in ("RaceHuman", "RaceTauren") or not self.name:
            raise ValueError("expected a named Human or Tauren UTK actor")


# Scout 3 §§2.1–2.3, offset-zero snapshots A11, A12, B10 and B23.
UTK_SNAPSHOTS = {
    "N_trash": TrackAActorSnapshotV1(
        "Narcissly", "RaceHuman",
        (
            55113, 47275, 55108, 0, 55513, 55357, 47273, 47274, 47264, 21581,
            47269, 23038, 23570, 55131, 55515, 55127, 0, 55510, 5976,
        ),
        (
            1506, 928, 2717, 0, 1891, 362, 1506, 1887, 1885, 2564,
            928, 928, 0, 0, 93, 1900, 0, 0, 0,
        ),
    ),
    "N_boss": TrackAActorSnapshotV1(
        "Narcissly", "RaceHuman",
        (
            55113, 47275, 55108, 0, 55513, 55357, 55122, 23073, 55356, 55125,
            47269, 23038, 23041, 55131, 55515, 55127, 0, 55510, 5976,
        ),
        (
            1506, 928, 2717, 0, 1891, 362, 3016, 1887, 1885, 2564,
            928, 928, 0, 0, 93, 1900, 0, 0, 0,
        ),
    ),
    "J_route": TrackAActorSnapshotV1(
        "姬塔狂暴战", "RaceTauren",
        (
            55113, 47275, 55108, 0, 55079, 55506, 47273, 47274, 47264, 19143,
            55353, 47269, 23041, 55131, 55515, 55127, 0, 55510, 5976,
        ),
        (
            3016, 928, 2717, 0, 928, 362, 3016, 1887, 1885, 2564,
            928, 928, 0, 0, 93, 1900, 0, 0, 0,
        ),
    ),
    "J_anomalus": TrackAActorSnapshotV1(
        "姬塔狂暴战", "RaceTauren",
        (
            55522, 47275, 55523, 0, 55524, 55506, 55525, 47274, 47264, 19143,
            55508, 47269, 61194, 55131, 55534, 55127, 0, 55510, 5976,
        ),
        (
            1267, 928, 2485, 0, 0, 362, 1267, 1887, 1885, 2564,
            1250, 928, 0, 0, 1257, 1900, 0, 0, 0,
        ),
    ),
}


@dataclass(frozen=True)
class TrackAHistoricalBuildV1:
    snapshot: TrackAActorSnapshotV1
    request: dict[str, Any]
    dynamic: DynamicTargetSemanticsConfigV4
    route_gates: RouteDeathGateConfigV1 | None
    armor_mode: str
    coverage_warnings: tuple[str, ...]
    trinket_override: tuple[int, int] | None
    target_registry: tuple[TrackATargetV1, ...]
    weapon_mode: str = field(default="TWO_HAND", init=False)
    offhand_status: str = field(default="OBSERVED_EMPTY", init=False)

    @property
    def player(self) -> dict[str, Any]:
        return self.request["raid"]["parties"][0]["players"][0]

    @property
    def armor_ownership(self) -> str:
        return "empirical_events" if self.dynamic.effective_armor_events else "native"

    @property
    def manual_sunder_masked(self) -> bool:
        return self.armor_ownership == "empirical_events"


def _equipment(
    actor: TrackAActorSnapshotV1, trinkets: tuple[int, int] | None
) -> list[dict[str, int]]:
    equipment: list[dict[str, int]] = [{} for _ in range(WOWSIMS_EQUIPMENT_SLOT_COUNT)]
    for slot, index in WOW_SLOT_TO_WOWSIMS_SLOT.items():
        item, enchant = actor.items[slot - 1], actor.enchants[slot - 1]
        if item:
            equipment[index]["id"] = item
        if enchant:
            equipment[index]["enchant"] = enchant
    if trinkets is not None:
        if len(trinkets) != 2 or any(type(i) is not int or i <= 0 for i in trinkets):
            raise ValueError("a controlled trinket pair requires two equipped item IDs")
        equipment[12:14] = [{"id": item} for item in trinkets]
    return equipment


def build_track_a_historical_v1(
    snapshot: str | TrackAActorSnapshotV1 = "N_trash",
    *,
    target_health: Sequence[float] = (100_000, 100_000),
    target_registry: Sequence[TrackATargetV1] | None = None,
    duration_ms: int = 120_000,
    starting_rage: float = 100,
    stance: str = "WarriorStanceBattle",
    base_armor: float = 4000,
    trinkets: tuple[int, int] | None = None,
    juju_flurry: bool = False,
    armor_mode: str | None = None,
    effective_armor_events: Sequence[DynamicEffectiveArmorEventV2] = (),
    background_damage_events: Sequence[BackgroundDamageEventV1] = (),
    attackability_events: Sequence[DynamicAttackabilityEventV2] = (),
    route_gates: RouteDeathGateConfigV1 | None = None,
    initial_stance: str | None = None,
    v30_calibration: dict | None = None,
) -> TrackAHistoricalBuildV1:
    """Build inputs for load(request), load_dynamic_v4 or load_dynamic_v6.

    Supply route_gates to insert the required time-zero locks on successor
    targets. Absolute armor events exclusively own armor when supplied.
    """
    actor = UTK_SNAPSHOTS[snapshot] if isinstance(snapshot, str) else snapshot
    if not isinstance(actor, TrackAActorSnapshotV1):
        raise TypeError("expected a UTK snapshot key or TrackAActorSnapshotV1")
    if not math.isfinite(base_armor) or base_armor < 0 or isinstance(base_armor, bool):
        raise ValueError("base_armor must be finite and nonnegative")
    if isinstance(starting_rage, bool) or not 0 <= starting_rage <= 100:
        raise ValueError("starting_rage must be in [0, 100]")
    if initial_stance is not None:
        stance = initial_stance
    if stance not in ("WarriorStanceBattle", "WarriorStanceBerserker"):
        raise ValueError("expected an opening Battle or Berserker stance")
    if armor_mode is None:
        armor_mode = "empirical" if effective_armor_events else "native"
    if armor_mode not in ("native", "empirical") or bool(effective_armor_events) != (armor_mode == "empirical"):
        raise ValueError("effective_armor_events require exactly one empirical armor owner")

    locks = ()
    if route_gates is not None:
        locks = tuple(
            DynamicAttackabilityEventV2(i, 0, index, False)
            for i, index in enumerate(route_gates.owned_unlock_target_indexes)
        )
        attackability_events = tuple(
            replace(event, schedule_index=event.schedule_index + len(locks))
            for event in attackability_events
        )
    if v30_calibration is not None and target_registry:
        schools = {str(t.target_index): list(t.allowed_schools)
                   for t in target_registry if t.allowed_schools}
        if schools:
            v30_calibration = {**v30_calibration, "target_allowed_schools": {
                **schools, **v30_calibration.get("target_allowed_schools", {}),
            }}
    dynamic = DynamicTargetSemanticsConfigV4(
        target_health=tuple(DynamicTargetHealthV4(i, hp, hp) for i, hp in enumerate(target_health)),
        idle_advance_horizon_ms=duration_ms,
        effective_armor_events=tuple(effective_armor_events),
        background_damage_events=tuple(background_damage_events),
        attackability_events=locks + tuple(attackability_events),
        track_a_v30_calibration=v30_calibration,
    )
    if route_gates is not None:
        route_gates.validate_against(dynamic)

    if target_registry is None:
        # Synthetic test scenarios have no historical GUIDs.
        registry = tuple(
            TrackATargetV1(f"target-{i}", i, "ELITE", f"target-{i}", row.maximum_health)
            for i, row in enumerate(dynamic.target_health)
        )
    else:
        registry = tuple(target_registry)
        if (
            len(registry) != len(dynamic.target_health)
            or any(not isinstance(row, TrackATargetV1) for row in registry)
            or len({row.guid for row in registry}) != len(registry)
            or any(row.target_index != hp.target_index or row.max_hp != hp.maximum_health
                   for row, hp in zip(registry, dynamic.target_health))
        ):
            raise ValueError("target registry must match scenario indexes and HP with unique GUIDs")

    equipment = _equipment(actor, trinkets)
    player = {
        "name": actor.name,
        "race": actor.race,
        "class": "ClassWarrior",
        "equipment": {"items": equipment},
        "talentsString": TALENTS_STRING,
        "warrior": {"options": {
            "startingRage": starting_rage, "stance": stance, "ravagerRank": RAVAGER_RANK,
        }},
        "rotation": {},
        "distanceFromTarget": 5,
        "profession1": "Engineering",
        "buffs": {"blessingOfKings": True, "blessingOfMight": 2},
        "consumes": {
            "agilityElixir": "ElixirOfTheMongoose",
            "strengthBuff": "JujuPower",
            "attackPowerBuff": "JujuMight",
            "food": "FoodSmokedDesertDumpling",
            "flask": "FlaskOfTheTitans",
            "mainHandImbue": "Windfury",
            "defaultPotion": "MightyRagePotion",
            "sapperExplosive": "SapperGoblinSapper",
        },
    }
    if juju_flurry:
        player["consumes"]["miscConsumes"] = {"jujuFlurry": True}
    targets = []
    for target in registry:
        stats = [0.0] * (HEALTH_STAT_INDEX + 1)
        stats[ARMOR_STAT_INDEX] = base_armor
        stats[HEALTH_STAT_INDEX] = target.max_hp
        targets.append({
            "name": target.name, "level": 63,
            "mobType": "MobTypeUnknown", "stats": stats,
        })
    request = {
        "raid": {
            "parties": [{"players": [player], "buffs": {}}],
            "buffs": {
                "giftOfTheWild": 2, "strengthOfEarthTotem": 2, "battleShout": 2,
                "trueshotAura": True, "leaderOfThePack": True,
            },
            "debuffs": {
                key: armor_mode == "native"
                for key in ("sunderArmor", "faerieFire", "curseOfRecklessness")
            },
        },
        "encounter": {"duration": duration_ms / 1000, "useHealth": True, "targets": targets},
        "simOptions": {"iterations": 1, "randomSeed": "19", "interactive": True},
    }
    warnings = [
        f"item:{item['id']} STATIC_STATS_ONLY (passive effect not modeled)"
        for item in equipment if item.get("id") in (55127, 55131, 23073)
    ]
    if any(item.get("enchant") == 2485 for item in equipment):
        warnings.append("enchant:2485 STATIC_STATS_ONLY (unverified enchant coverage)")
    gated = "Strength of Earth" if actor.race == "RaceHuman" else "Kings and Might"
    warnings.append(f"v29 faction gate excludes {gated} for {actor.race}")
    return TrackAHistoricalBuildV1(
        actor, request, dynamic, route_gates, armor_mode, tuple(warnings), trinkets, registry
    )
