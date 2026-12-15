"""v29 equipped trinkets and their distinct native activation and effect IDs."""

from __future__ import annotations

from dataclasses import dataclass
from types import MappingProxyType

from .sim_bridge import ActionRef


@dataclass(frozen=True)
class TrinketClockV1:
    item_id: int
    resource_id: str
    effect_spell_id: int | None
    action: ActionRef
    personal_ms: int
    shared_group: str | None
    shared_lock_ms: int

    @property
    def personal_group(self) -> str:
        # The item owns the cooldown even after a change of inventory slot.
        return f"trinket.item_{self.item_id}"

    @property
    def clocks(self) -> tuple[tuple[str, int], ...]:
        personal = (self.personal_group, self.personal_ms)
        if self.shared_group is None:
            return (personal,)
        return (personal, (self.shared_group, self.shared_lock_ms))


_OFFENSIVE = "offensive_trinket"
# The activating item sets the lock duration seen by every member of its group.
TRINKET_CLOCKS = MappingProxyType({row.item_id: row for row in (
    TrinketClockV1(21670, "item.badge_of_the_swarmguard", 26480, ActionRef(item_id=21670), 180_000, None, 0),
    TrinketClockV1(22954, "item.kiss_of_the_spider", 28866, ActionRef(item_id=22954), 120_000, _OFFENSIVE, 15_000),
    TrinketClockV1(20130, "item.diamond_flask", 24427, ActionRef(spell_id=24427), 360_000, _OFFENSIVE, 60_000),
    TrinketClockV1(23041, "item.slayers_crest", 28777, ActionRef(item_id=23041), 120_000, _OFFENSIVE, 20_000),
    TrinketClockV1(21180, "item.earthstrike", 25891, ActionRef(item_id=21180), 120_000, _OFFENSIVE, 20_000),
    TrinketClockV1(23570, "item.jom_gabbar", 29602, ActionRef(spell_id=29602), 120_000, _OFFENSIVE, 20_000),
)})
TRINKET_ACTIVATION_MAP = MappingProxyType({
    item: row.action for item, row in TRINKET_CLOCKS.items()
})
TRINKET_ITEM_BY_EFFECT = MappingProxyType({
    row.effect_spell_id: row.item_id for row in TRINKET_CLOCKS.values()
    if row.effect_spell_id is not None
})
TRINKET_BY_RESOURCE = MappingProxyType({row.resource_id: row for row in TRINKET_CLOCKS.values()})
_BY_ACTION = {row.action: row for row in TRINKET_CLOCKS.values()}


def trinket_clock_for_action(action: ActionRef) -> TrinketClockV1 | None:
    return _BY_ACTION.get(action)
