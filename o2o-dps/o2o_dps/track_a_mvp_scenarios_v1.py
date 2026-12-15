"""Frozen December UTK evidence and wave-local expert cooldown triggers.

The fixture is self-contained. The raw Chronicle store, bridge and historical
request composer are not needed to load it. Absolute timestamps, GO receipts,
target lifetimes and damage totals stay in the retrospective data.
"""

from __future__ import annotations

from dataclasses import dataclass
import hashlib
import json
from pathlib import Path
from types import MappingProxyType
from typing import TYPE_CHECKING, Any, Callable, Iterable, Literal, Mapping, TypedDict

if TYPE_CHECKING:
    from .continuous_route_replay_v1 import AcceptedCooldownUseAuditV1, OnlineCooldownOpportunityV1

DEFAULT_FIXTURE_PATH = (
    Path(__file__).resolve().parents[1] / "configs/track_a/mvp_scenarios_dec2026_v1.json"
)
MANIFEST_SHA256 = "562738d3767a6fff98aa677fd8f05fb13d7a18e4b69ba6035668e3efb6f63716"
SCENARIO_IDS = ("S4", "S5", "S6", "R1-B", "R1-A")

# Activation spells only. Ownership still depends on equipment or inventory.
ACTIVATION_ITEM_IDS_V1: Mapping[int, int] = MappingProxyType({
    26480: 21670,  # Badge of the Swarmguard
    29602: 23570,  # Jom Gabbar
    28777: 23041,  # Slayer's Crest
    28866: 22954,  # Kiss of the Spider
    17528: 13442,  # Mighty Rage Potion
    13241: 10646,  # Goblin Sapper Charge
    16322: 12450,  # Juju Flurry
    17546: 13458,  # Greater Nature Protection Potion
})


# Canonical JSON digest pins all observations independently of spacing/key order.
_FIXTURE_SHA256 = "4d8337a63360ac9f1484ec28ce272f15e3be6515f31605ba160713d33c61a79b"


class FocalProfileV1(TypedDict):
    player: str
    guid: str
    race: str
    level: int
    raid_id: str
    talents_code: str
    talents_summary: list[int]
    talent_trees: list[str]
    talent_layout: str
    sweeping_strikes: int
    death_wish: int
    bloodthirst: int
    flurry: int
    main_hand: dict[str, Any]
    off_hand_item_id: int
    items: list[int]
    enchants: list[int]
    buffs_by_frame: dict[str, list[int]]
    consume_evidence_spell_ids: list[int]


class _AdditionalTargetEvidence(TypedDict, total=False):
    occurrence_entry: int
    role_npc_id: int
    first_classification_ms: int
    first_damage_event_ms: int
    role: str
    allowed_schools: list[str]


class MVPTargetV1(_AdditionalTargetEvidence):
    guid: str
    npc_id: int | None
    name: str
    is_boss: bool
    classification: Literal["WORLDBOSS", "ELITE"]
    owner_guid: str | None
    arrival_ms: int
    slain_ms: int | None
    hp_point: int | None
    censored_damage: int | None
    despawn_at_boss_end: bool
    focal_damage: int


class FocalSkillDamageV1(TypedDict):
    spell_id: int
    name: str
    damage_rows: int
    positive_rows: int
    damage: int
    boss_damage: int


class ArmorDebuffChangeV1(TypedDict):
    offset_ms: int
    target_guid: str
    spell_id: int
    name: str
    stacks: int


class RaidDamageIntervalV1(TypedDict):
    start_ms: int
    end_ms: int
    raid_damage: int
    focal_damage: int
    raid_dps: float
    background_damage: int
    background_dps: float


class MVPWaveV1(TypedDict):
    frame: int
    encounter_id: str
    name: str
    start_ms: int
    end_ms: int
    duration_ms: int
    route_start_ms: int
    gear_profile: str
    trinkets: list[int]
    buffs: list[int]
    buff_stacks: dict[str, int]
    consume_evidence_spell_ids: list[int]
    boss_guid: str | None
    metadata_hostile_count: int
    targets: list[MVPTargetV1]
    focal_damage: int
    focal_skill_damage: list[FocalSkillDamageV1]
    armor_debuff_ramp: list[ArmorDebuffChangeV1]
    raid_damage_trajectory: list[RaidDamageIntervalV1]


class _RouteTiming(TypedDict, total=False):
    boss_relative_go_ms: int


class ExpertActivationV1(_RouteTiming):
    spell_id: int
    frame: int | None
    start_ms: int | None
    go_ms: int


class _ExpertReferenceEvidence(TypedDict, total=False):
    race: str
    main_hand: int
    trinkets: list[int]
    damage: int
    boss_damage: int
    dps: float
    scope: str
    entry_sweeping_charges: int


class ExpertScheduleV1(_ExpertReferenceEvidence):
    kind: Literal["retrospective_empirical"]
    phase: Literal["M_E"]
    role: Literal["focal", "reference"]
    player: str
    guid: str
    events: list[ExpertActivationV1]


class _ScenarioEvidence(TypedDict, total=False):
    encounter_id: str
    name: str
    frame: int
    gear_profile: str
    boss_start_route_ms: int
    boss_guid: str
    boss_npc_id: int
    boss_hp_point: int
    target_count: int
    total_hp_point: int
    metadata_hostile_count: int
    additional_boss_owned_summons: int
    resolved_hostile_count: int
    raid_dps: float
    focal_dps: float
    focal_parse: int
    raw_focal_damage: int
    death_truncated_focal_damage: int


class MVPScenarioV1(_ScenarioEvidence):
    scenario_id: str
    raid_id: str
    focal_guid: str
    start_ms: int
    end_ms: int
    duration_ms: int
    frames: list[int]
    inter_wave_gaps_ms: list[int]
    equipment_policy: Literal["OBSERVED_PER_WAVE", "STATIC_OBSERVED"]
    initial_fresh_pull_observed: bool
    initial_cooldown_offsets_ms: dict[str, int]
    waves: list[MVPWaveV1]
    focal_damage: int
    calibration: dict[str, Any]
    expert_schedules: list[ExpertScheduleV1]


class MVPScenariosV1(TypedDict):
    schema: str
    provenance: dict[str, Any]
    conventions: dict[str, Any]
    raids: dict[str, dict[str, Any]]
    profiles: dict[str, FocalProfileV1]
    static_stats_coverage: dict[str, Any]
    trinket_effects: dict[str, dict[str, Any]]
    consume_candidates: dict[str, dict[str, Any]]
    activation_spells: dict[str, dict[str, Any]]
    scenarios: dict[str, MVPScenarioV1]


def _validate_wave(wave: MVPWaveV1) -> None:
    label = wave["encounter_id"]
    duration = wave["duration_ms"]
    if duration <= 0 or wave["end_ms"] - wave["start_ms"] != duration:
        raise ValueError(f"{label}: inconsistent wave duration")
    targets = wave["targets"]
    guids = {t["guid"] for t in targets}
    boss = wave["boss_guid"]
    if len(guids) != len(targets) or (boss and boss not in guids):
        raise ValueError(f"{label}: invalid target inventory")
    for target in targets:
        guid = target["guid"]
        is_boss = guid == boss
        if (target["is_boss"] is not is_boss
                or target["classification"] != ("WORLDBOSS" if is_boss else "ELITE")):
            raise ValueError(f"{guid}: inconsistent boss classification")
        if guid.startswith("0xF140"):
            if not boss or target["owner_guid"] != boss or target["npc_id"] is not None:
                raise ValueError(f"{guid}: invalid owner or stable NPC ID for summon")
        elif target["npc_id"] != int(guid[6:12], 16):
            raise ValueError(f"{guid}: invalid NPC ID")
        arrival, slain = target["arrival_ms"], target["slain_ms"]
        hp, censored = target["hp_point"], target["censored_damage"]
        if not 0 <= arrival <= duration or target["despawn_at_boss_end"] is not (slain is None):
            raise ValueError(f"{guid}: invalid arrival or despawn")
        if slain is None:
            if not boss or hp is not None or censored is None or censored < 0:
                raise ValueError(f"{guid}: invalid censored target")
        elif not arrival <= slain <= duration or hp is None or hp <= 0 or censored is not None:
            raise ValueError(f"{guid}: invalid slain target")

    previous = 0
    for change in wave["armor_debuff_ramp"]:
        if (change["target_guid"] not in guids
                or not previous <= change["offset_ms"] <= duration):
            raise ValueError(f"{label}: invalid armor debuff ramp")
        previous = change["offset_ms"]
    previous = 0
    trajectory = wave["raid_damage_trajectory"]
    for row in trajectory:
        dt = row["end_ms"] - previous
        background = row["raid_damage"] - row["focal_damage"]
        if (row["start_ms"] != previous or dt <= 0 or background < 0
                or row["background_damage"] != background
                or row["background_dps"] != round(1000 * background / dt, 3)):
            raise ValueError(f"{label}: inconsistent leave-one-out damage trajectory")
        previous = row["end_ms"]
    if (previous != duration
            or sum(x["focal_damage"] for x in trajectory) != wave["focal_damage"]
            or sum(t["focal_damage"] for t in targets) != wave["focal_damage"]
            or sum(x["damage"] for x in wave["focal_skill_damage"]) != wave["focal_damage"]):
        raise ValueError(f"{label}: focal damage totals do not reconcile")


def _validate_scenario(data: MVPScenariosV1, sid: str) -> None:
    scenario = data["scenarios"][sid]
    waves = scenario["waves"]
    frames = {w["frame"]: w for w in waves}
    gaps = [b["start_ms"] - a["end_ms"] for a, b in zip(waves, waves[1:])]
    if (scenario["scenario_id"] != sid or not waves or len(waves) != len(frames)
            or scenario["frames"] != list(frames) or scenario["inter_wave_gaps_ms"] != gaps
            or scenario["start_ms"] != waves[0]["start_ms"]
            or scenario["end_ms"] != waves[-1]["end_ms"]
            or scenario["duration_ms"] != scenario["end_ms"] - scenario["start_ms"]):
        raise ValueError(f"{sid}: invalid frame order, timestamps or inter-wave gaps")
    for wave in waves:
        profile = data["profiles"][wave["gear_profile"]]
        if (wave["route_start_ms"] != wave["start_ms"] - scenario["start_ms"]
                or profile["guid"] != scenario["focal_guid"]
                or profile["raid_id"] != scenario["raid_id"]
                or profile["buffs_by_frame"][str(wave["frame"])] != wave["buffs"]):
            raise ValueError(f"{sid}: inconsistent wave or focal profile")
        _validate_wave(wave)
    if sum(w["focal_damage"] for w in waves) != scenario["focal_damage"]:
        raise ValueError(f"{sid}: inconsistent focal damage")
    activations = data["activation_spells"]
    for spell, offset in scenario["initial_cooldown_offsets_ms"].items():
        if spell not in activations or type(offset) is not int or offset >= 0:
            raise ValueError(f"{sid}: expected negative last-GO offsets")
    for schedule in scenario["expert_schedules"]:
        if schedule["kind"] != "retrospective_empirical" or schedule["phase"] != "M_E":
            raise ValueError(f"{sid}: missing retrospective M_E provenance")
        for event in schedule["events"]:
            frame, start, go = event["frame"], event["start_ms"], event["go_ms"]
            if str(event["spell_id"]) not in activations:
                raise ValueError(f"{sid}: expected an activation spell")
            if frame is None and go < 0:
                continue  # Reference activation preceding S4.
            if frame is None or frame not in frames:
                raise ValueError(f"{sid}: invalid expert frame")
            wave = frames[frame]
            lo = wave["route_start_ms"]
            if not lo <= (go if start is None else start) <= go <= lo + wave["duration_ms"]:
                raise ValueError(f"{sid}: invalid expert START/GO times")


def _read_fixture(path: str | Path) -> MVPScenariosV1:
    data: MVPScenariosV1 = json.loads(Path(path).read_text(encoding="utf-8"))
    if not isinstance(data, dict):
        raise ValueError("December MVP fixture must be an object")
    return data


def validate_mvp_scenarios_v1(data: MVPScenariosV1 | None = None) -> None:
    """Raise ValueError for inconsistent evidence or any drift from the freeze."""
    if data is None:
        data = _read_fixture(DEFAULT_FIXTURE_PATH)
    try:
        source = data["provenance"]
        if (data["schema"] != "track_a_mvp_scenarios_dec2026/v1"
                or source["manifest_sha256"] != MANIFEST_SHA256
                or source["wow_build"] != 7272 or source["wow_client"] != "1.18.1"
                or set(data["scenarios"]) != set(SCENARIO_IDS)):
            raise ValueError("invalid December MVP provenance or scenario set")
        for name, profile in data["profiles"].items():
            if (len(profile["items"]) != 19 or len(profile["enchants"]) != 19
                    or profile["items"][15:17] != [55127, 0]
                    or profile["talents_code"] != "21/30/0"):
                raise ValueError(f"{name}: invalid focal gear or build")
        for spell, item in ACTIVATION_ITEM_IDS_V1.items():
            if data["activation_spells"][str(spell)]["item_id"] != item:
                raise ValueError(f"invalid activation item for spell {spell}")
        for sid in SCENARIO_IDS:
            _validate_scenario(data, sid)
        canonical = json.dumps(data, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
        if hashlib.sha256(canonical.encode()).hexdigest() != _FIXTURE_SHA256:
            raise ValueError("December MVP fixture differs from the frozen evidence")
    except (KeyError, IndexError, TypeError, AttributeError, OverflowError) as exc:
        raise ValueError(f"malformed December MVP fixture ({exc})") from exc


def load_mvp_scenarios_v1(path: str | Path = DEFAULT_FIXTURE_PATH) -> MVPScenariosV1:
    """Read an independent, validated copy. No mutable fixture is cached."""
    data = _read_fixture(path)
    validate_mvp_scenarios_v1(data)
    return data


def get_scenario(scenario_id: str) -> MVPScenarioV1:
    """Return one retrospective fixture, raising KeyError for unknown IDs."""
    return load_mvp_scenarios_v1()["scenarios"][scenario_id]


@dataclass(frozen=True)
class CausalMETriggerV1:
    """Single-use proposal. Consume it only after native acceptance.

    The caller supplies elapsed time since the *actual* frame pull and current
    eligibility. Readiness includes ownership, budget and shared cooldowns.
    """

    frame: int
    spell_id: int
    item_id: int | None
    at_or_after_ms: int

    @property
    def min_elapsed_ms(self) -> int:
        return self.at_or_after_ms

    def eligible(
        self, *, frame: int, elapsed_ms: int, ready: bool,
        legal_target_available: bool, phase_eligible: bool,
    ) -> bool:
        return (
            frame == self.frame
            and elapsed_ms >= self.at_or_after_ms
            and ready
            and legal_target_available
            and phase_eligible
        )


def compile_causal_me_triggers(
    scenario_id: str, *, player: str | None = None,
) -> tuple[CausalMETriggerV1, ...]:
    """Project M_E evidence onto observable frame-local elapsed-time triggers.

    Use START when available, with GO as a timing proxy for GO-only references.
    Pre-pull history is never dispatched. No recorded route boundary, future
    target, damage, kill time or boss-relative deadline enters a trigger.
    """
    scenario = get_scenario(scenario_id)
    origins = {w["frame"]: w["route_start_ms"] for w in scenario["waves"]}
    for schedule in scenario["expert_schedules"]:
        if player is None:
            if schedule["role"] != "focal":
                continue
        elif player != schedule["player"]:
            continue
        triggers = []
        for event in schedule["events"]:
            frame = event["frame"]
            if frame is None:
                continue
            spell = event["spell_id"]
            start = event["start_ms"]
            offset = (event["go_ms"] if start is None else start) - origins[frame]
            triggers.append(CausalMETriggerV1(
                frame=frame, spell_id=spell,
                item_id=ACTIVATION_ITEM_IDS_V1.get(spell), at_or_after_ms=offset,
            ))
        return tuple(triggers)
    raise KeyError(f"{scenario_id} has no M_E schedule for {player!r}")


class CausalMEOccurrenceQueueV1:
    """A fresh cursor per route run, with independent queues per frame and action.

    A poll proposes the earliest outstanding occurrence. A rejected proposal,
    including one displaced by another GCD, leaves that occurrence available.
    Replay calls on_accepted only after checking the native cooldown start.
    """

    def __init__(
        self, triggers: Iterable[CausalMETriggerV1], frames: Mapping[str, int],
        *, phase_eligible: Callable[[OnlineCooldownOpportunityV1], bool] | None = None,
    ) -> None:
        self._triggers = tuple(sorted(triggers, key=lambda row: row.min_elapsed_ms))
        self._frames = dict(frames)
        self._phase_eligible = phase_eligible
        self._consumed: set[int] = set()
        self._pending: dict[int, OnlineCooldownOpportunityV1] = {}

    def new_run(self) -> CausalMEOccurrenceQueueV1:
        return CausalMEOccurrenceQueueV1(
            self._triggers, self._frames, phase_eligible=self._phase_eligible
        )

    def __call__(self, decision: OnlineCooldownOpportunityV1) -> bool:
        frame = self._frames[decision.encounter_id]
        for index, trigger in enumerate(self._triggers):
            if index in self._consumed or frame != trigger.frame:
                continue
            if not (trigger.spell_id == decision.action.spell_id or
                    trigger.item_id and trigger.item_id == decision.action.item_id):
                continue
            if not trigger.eligible(
                frame=frame, elapsed_ms=decision.encounter_elapsed_ms, ready=decision.ready,
                legal_target_available=bool(decision.attackable_target_indexes),
                phase_eligible=self._phase_eligible is None or self._phase_eligible(decision),
            ):
                return False
            self._pending[index] = decision
            return True
        return False

    def on_accepted(self, use: AcceptedCooldownUseAuditV1) -> None:
        decision = use.decision
        index = next((i for i, proposal in self._pending.items() if proposal == decision), None)
        if (decision is None or index is None
                or (decision.action, decision.encounter_id, decision.resource_id, decision.route_time_ms)
                != (use.action, use.encounter_id, use.resource_id, use.route_time_ms)
                or use.ready_in_ms_after_accept != use.cooldown_duration_ms
                or use.cooldown_duration_ms <= 0):
            raise ValueError("M_E acceptance lacks a matching proposal and cooldown start")
        self._consumed.add(index)
        del self._pending[index]
