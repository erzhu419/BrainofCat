"""Execute each golden substep against both the frozen controller and the Python oracle."""
from copy import deepcopy
from dataclasses import replace
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import tempfile
import unittest

from o2o_dps.track_a_lua_compiler_v1 import (
    BATTLE, BERSERKER, BR, CLEAVE, DEFAULT_POLICY, EXECUTE, HAM, HS, ROOT, SLAM, SS, WW,
    TrackAStatefulControllerV1, _lua, compile_policy, freeze_policy,
)

ADDON = ROOT.parent / "addon"
GENERATED = ADDON / "GeneratedTrackAPolicyV1.lua"
MOCK = Path(__file__).with_name("track_a_phase3_runtime_v1.lua")
SPEC = json.loads(DEFAULT_POLICY.read_text())
LUA = os.getenv("LUA50") or next((exe for name in ("lua5.0", "lua", "luajit", "texluajit")
                                  if (exe := shutil.which(name))), None)
DW, RECK = "warrior.death_wish", "warrior.recklessness"
POTION = "item.mighty_rage_potion"


def policy(**changes):
    spec = dict(SPEC, option_rules=[], macro_rules=[], macro_template="DELEGATE_ALL", s5_opener_stance_first=False)
    spec.pop("policy_hash")
    return freeze_policy(dict(spec, **changes))


def snapshot(**changes):
    s = dict(nowMs=5000, inCombat=True, stance=2457, targetExists=True, targetCanAttack=True,
             targetIsDead=False, targetMeleeRange=True, targetIsConfirmedBoss=False, targetIsCatBossLike=False,
             targetMaxHealth=126343, targetPercentHealth=85, targetEpoch=1, equipmentEpoch=1,
             meleeCountLower=2, meleeCountUpper=2, queuedSwing="KEEP", rage=25, gcd=0,
             sweepingCost=20, sweepingActive=False, flurryActive=False, battleShoutActive=True,
             slamCastState="idle", slamRemainingMs=0, mainHandSwingRemaining=1.8, combatAgeMs=1000,
             sweepingStrikesCooldown=0, whirlwindCooldown=0, deathWishCooldown=8, recklessnessCooldown=8,
             bloodrageCooldown=9, actionReady={k: True for k in (SLAM, BATTLE, BERSERKER, CLEAVE, HS, EXECUTE, HAM)})
    s.update({k + "Known": True for k in s if k != "actionReady"})
    return dict(s, **changes)


def _validate(source):
    # Validate code tokens independently of the host Lua version, including on
    # installations where only a newer Lua parser is available.
    code = re.sub(r'--[^\n]*|"(?:\\.|[^"\\])*"|\'(?:\\.|[^\'\\])*\'', " ", source)
    forbidden = r"#|%|\.\.\.|::|\bgoto\b|\bselect\s*\(|\bstring\s*\.\s*match\s*\("
    assert not re.search(forbidden, code), re.search(forbidden, code)
    stack = []
    pairs = {"}": "{", "]": "[", ")": "(", "until": "repeat"}
    for token in re.findall(r"[{}()\[\]]|\b(?:function|if|do|repeat|end|until)\b", code):
        if token == "end":
            assert stack.pop() in ("function", "if", "do")
        elif token in pairs:
            assert stack.pop() == pairs[token]
        else:
            stack.append(token)
    assert not stack, stack


def _run(body):
    if not LUA:
        return
    with tempfile.TemporaryDirectory() as directory:
        path = Path(directory) / "trace.lua"
        compat = """math.mod = math.mod or math.fmod
if not table.getn then
    function table.getn(t)
        local n = 0
        while t[n+1] ~= nil do n = n+1 end
        return n
    end
end
"""
        path.write_text(compat + "addon = " + _lua(ADDON.as_posix()+"/") + "\n" + body, encoding="utf-8")
        out = subprocess.run([LUA, str(path)], capture_output=True, text=True, timeout=30)
        if out.returncode:
            raise AssertionError(out.stdout + out.stderr)
        return out.stdout


def _runtime_probe(body, *, fresh_stream=False):
    """Start a fresh real ExpertTrace wrapper just before its first evaluation."""
    if not LUA:
        raise unittest.SkipTest("set LUA50 to run the Lua runtime probes")
    setup, marker, _ = MOCK.read_text(encoding="utf-8").partition("local row, stopped = traced()")
    assert marker and setup.rstrip().endswith("trace.Start()")
    if fresh_stream:
        # Leave the ring pristine for seq=1, skipping the fixture's earlier wrap and combat exercises.
        setup, _, exercises = setup.partition("brain.ContinuousShadowStream.capacity = 3")
        _, marker, card = exercises.partition("-- Run the real card")
        assert marker
        setup += marker + card
    code = setup + "local ctrl, logs = BrainOfCat.TrackAPolicyBrain, brain.GetLogEntries()\n" + body
    _validate(code)
    return _run(code)


def _item_probe(body):
    fixture = MOCK.with_name("track_a_phase3_receipts.lua").read_text(encoding="utf-8")
    setup, marker, _ = fixture.partition("-- Receipt scenarios")
    assert marker
    _runtime_probe(setup + body)


_INSTALLED_CAST = """
do
    local frame, spell, cooldown = CreateFrame, Cat2.GetSpellID, Cat2.GetSpellCooldown
    function CreateFrame()
        local f = frame()
        function f:SetOwner() end
        return f
    end
    dofile(addon .. "../../Cat2/Core/CatLib.lua")
    CreateFrame, Cat2.GetSpellID, Cat2.GetSpellCooldown = frame, spell, cooldown
    function Cat2.GetChanneled() return 0 end
    Cat2.PlayerInformation, ctx.parameters = ctx.playerInformation, {}
    dofile(addon .. "../../Cat2/Cards/Warrior/Execute.lua")
end
"""


_FIRST_LIVE_SLAM = _INSTALLED_CAST + """
live, p.stance, p.power, p.targetClassification = true, 2458, 25, "elite"
p.targetMaxHealth, p.targetHealth, p.targetPercentHealth = 100000, 31000, 31
ctx.meleeCountLower, ctx.meleeCountUpper = 1, 1
ctx.actionReady["warrior.execute"] = true
function Cat2.GetMainHandTime() return 2 end
function Cat2.GetMainHandLeft() return 2 end
function Cat2.GetSpellCooldown() return 5 end
local start = now
local function submit(rank, duration)
    slots[3] = rank
    emit("ACTIONBAR_SLOT_CHANGED", 3)
    trace.Stop()
    local cast = CastSpellByName
    function CastSpellByName(spell)
        cast(spell)
        if spell == "Slam" and duration then emit("SPELLCAST_START", spell, duration)
        elseif spell == "Execute" then emit("SPELL_CAST_EVENT", 1, 20662) end
    end
    trace.Start()
    local row, stopped = traced()
    assert(stopped and row.submittedAction == "warrior.slam" and row.optionVariant == "O2")
    assert(row.receipt == "pending" and castCount == 1 and lastCast == "Slam")
    return row.proposalId
end
"""


_COMPARE = """
local function same(a, b, path)
    if type(a) == "table" and type(b) == "table" then
        for k, v in pairs(a) do same(v, b[k], path .. "." .. k) end
        for k in pairs(b) do assert(a[k] ~= nil, path .. "." .. k .. " missing") end
    else
        assert(a == b, path .. " got " .. tostring(a) .. " expected " .. tostring(b))
    end
end
"""


class Trace:
    def __init__(self, spec=SPEC):
        self.c = TrackAStatefulControllerV1(spec)
        self.m = self.c.NewMemory()
        self.code = compile_policy(spec)
        self.steps = [_COMPARE, "local ctrl, mem = BrainOfCat.TrackAPolicyBrain, BrainOfCat.TrackAPolicyBrain.NewMemory()",
                      f'same(mem, {_lua(self.m)}, "initial")']

    def step(self, method, *args):
        before = deepcopy((self.m, args))
        result = getattr(self.c, method)(*args)
        assert (self.m, args) == before
        n = len(self.steps)
        expr = {"Resolve": "s, mem, g", "Commit": "mem, id, r", "Reconcile": "mem, s"}[method]
        setup = {"Resolve": ("s", "mem", "g"), "Commit": ("mem", "id", "r"),
                 "Reconcile": ("mem", "s")}[method]
        lines = ["do"]
        for key, arg in zip(setup, args):
            if key != "mem":
                lines.append(f"local {key} = {_lua(arg)}")
        lines.append(f"local actual = ctrl.{method}({expr})")
        for key, arg in zip(setup, args):
            lines.append(f'same({key}, {_lua(arg)}, "{method} mutated {key}")')
        lines.append(f'same(actual, {_lua(result)}, "step {n} {method}")')
        lines.append("mem = actual.nextMemory or actual\nend")
        self.steps.extend(lines)
        self.m = result.get("nextMemory", result)
        return result

    def resolve(self, s, grants=None):
        return self.step("Resolve", s, self.m, grants or {})

    def commit(self, accepted=True, proposal_id=None, **fields):
        return self.step("Commit", self.m, proposal_id or self.m["pendingProposal"]["proposalId"],
                         dict(accepted=accepted, **fields))

    def reconcile(self, s):
        return self.step("Reconcile", self.m, s)

    def check(self):
        _validate(self.code)
        # Without an interpreter, verify the exact frozen table, action mappings,
        # and unchanged runtime kernel for every trajectory as well as the oracle.
        assert "local policy = " + _lua(self.c.policy) + "\n" in self.code
        kernel = (ROOT / "o2o_dps" / "track_a_policy_v1.lua").read_text(encoding="utf-8")
        assert self.code.endswith(kernel)
        _run(self.code + "\n" + "\n".join(self.steps))


class Phase3Tests(unittest.TestCase):
    def test_completed_slam_reenters_o2_once_against_phase2(self):
        from o2o_dps.cat_warrior_evil_policy_v1 import choose_cat_warrior_evil_action
        from o2o_dps.sim_bridge import AvailableAction
        from o2o_dps.track_a_native_capabilities_v1 import NATIVE_ACTION_REFS, TrackAStateV1
        from o2o_dps.track_a_option_teacher_v2 import OptionController
        from o2o_dps.track_a_phase1_control_v1 import profile_for

        profile = profile_for("cat")
        for terminal, projected, wave in (("completed", 19, 0), ("idle", 20, 0),
                                          ("completed", 21, 0), ("completed", 20, 1)):
            with self.subTest(terminal=terminal, projected=projected, wave=wave):
                # Over one 2500 ms cast, losing 6000 HP projects 25 down to 19.
                start_hp = 25 + (25 - projected)
                native = TrackAStateV1(
                    now_ms=2500, rage=25, target_hp_pct=start_hp, mh_swing_remaining_ms=2000,
                    attackable_target_indexes=(0,), target_health_by_index={0: start_hp * 1000},
                    actions=(AvailableAction(0, NATIVE_ACTION_REFS[SLAM], SLAM, True, 0, True),
                             AvailableAction(1, NATIVE_ACTION_REFS[WW], WW, False, 2000, True)))
                s = snapshot(nowMs=2500, waveIndex=0, stance=2458, meleeCountLower=1, meleeCountUpper=1,
                             targetPercentHealth=start_hp, targetMaxHealth=100000, whirlwindCooldown=2,
                             mainHandSwingRemaining=2, actionReady={SLAM: True})
                ref, t = OptionController(enabled="O2"), Trace()
                base = choose_cat_warrior_evil_action(native, profile)
                self.assertEqual(base, SLAM)
                self.assertEqual(t.resolve(s)["action"], ref.decide(native, base))
                t.commit()
                self.assertEqual(t.m["activeOption"], ref.active)

                hp = projected if wave else 25
                native = replace(native, now_ms=5000, wave_index=wave, target_hp_pct=hp,
                                 target_health_by_index={0: hp * 1000})
                s.update(nowMs=5000, waveIndex=wave, targetPercentHealth=hp, slamCastState=terminal,
                         projectedSlamHpPctKnown=True, projectedSlamHpPct=projected)
                if terminal == "completed":
                    t.reconcile(s)  # the Live adapter reconciles before calling Resolve
                base = choose_cat_warrior_evil_action(native, profile)
                d = t.resolve(s)
                self.assertEqual((d["baseAction"], d["optionVariant"]), (SLAM, "O2"))
                self.assertEqual(d["action"], ref.decide(native, base) or False)
                self.assertEqual(d["outcome"], "WAIT" if projected <= 20 else "ACTION")
                if projected <= 20:
                    self.assertFalse(t.m["pendingProposal"])
                    self.assertEqual(t.m["lastExitMs"], ref.memory.last_exit_ms)
                    # A terminal wait consumes the exception. The next substep
                    # at exactly this time has only the ordinary Cat choice.
                    again = t.resolve(s)
                    self.assertFalse(again["optionVariant"])
                    self.assertEqual(again["action"], ref.decide(native, base))
                t.check()

    def test_masked_o5_against_phase2_arbitration(self):
        from types import SimpleNamespace

        from o2o_dps.cat_warrior_evil_policy_v1 import choose_cat_warrior_evil_action
        from o2o_dps.sim_bridge import AvailableAction
        from o2o_dps.track_a_macro_v2 import MacroControllerV2, PlanEntry
        from o2o_dps.track_a_native_capabilities_v1 import NATIVE_ACTION_REFS, TrackAStateV1
        from o2o_dps.track_a_option_teacher_v2 import OptionController
        from o2o_dps.track_a_phase1_control_v1 import profile_for
        from o2o_dps.track_a_phase2_control_v1 import Arbitration

        profile = profile_for("cat")
        for has_next, approved, expected in ((True, (), None), (False, (), DW),
                                             (True, ("death_wish", "bloodrage"), BR)):
            with self.subTest(has_next=has_next, approved=approved):
                entries = [PlanEntry("wave", "pack", "sweeping_strikes", 0, "later", 100,
                                     delay_ms=3000, trigger_min_targets=2)]
                entries.extend(PlanEntry("wave", "pack", r, 0, "now", 100) for r in approved)
                macro = MacroControllerV2(entries=entries)
                macro.begin_wave("wave", 1, 4000, has_next_wave=has_next)
                options = OptionController(enabled="O5")
                arb = Arbitration("cat", macro, options, None, press_ms=250, phase_ms=0, hysteresis_ms=1000)
                arb.has_next = has_next
                session = SimpleNamespace(
                    policy=lambda state: choose_cat_warrior_evil_action(state, profile),
                    _binding=SimpleNamespace(profile=profile), _permissions=dict.fromkeys(approved, True),
                    _macro={e.resource: macro.propose for e in entries}, _eligible=set(), accepted=[], results=[])
                native = TrackAStateV1(
                    now_ms=5000, rage=25, queue=CLEAVE, target_hp_pct=25, target_max_hp=20000,
                    attackable_target_indexes=(0,), target_health_by_index={0: 5000},
                    actions=tuple(AvailableAction(i, NATIVE_ACTION_REFS[key], key, True, 0, key == DW)
                                  for i, key in enumerate((DW, SS, BR))))
                options.memory.update(replace(native, now_ms=4000, target_health_by_index={0: 7000}))
                self.assertEqual(session.policy(native), DW)
                choice = arb.decide(session, native, {"death_wish", "bloodrage"})
                self.assertEqual(arb.modes["sweeping_strikes", "HOLD"], 1)
                self.assertEqual(options.memory.wave_ttk_ms, 2500)
                self.assertEqual(choice, expected)
                rules = SPEC["macro_rules"] + [dict(mode="USE", resource=r) for r in approved]
                t = Trace(policy(option_rules=SPEC["option_rules"], macro_rules=rules))
                s = snapshot(stance=2458, meleeCountLower=1, meleeCountUpper=1, queuedSwing="CLEAVE",
                             targetPercentHealth=25, targetMaxHealth=20000, deathWishCooldown=0,
                             bloodrageCooldown=0, whirlwindCooldown=5, waveTtkMsKnown=True, waveTtkMs=2500)
                d = t.resolve(s, {"declaredRoute": {"id": "declared_pack", "hasNextWave": has_next}})
                self.assertEqual((d["baseAction"], d["action"]), (DW, choice or False))
                self.assertEqual(d["optionVariant"], "O5" if has_next else False)
                self.assertIn("sweeping_strikes", d["resourceMask"])
                self.assertEqual("death_wish" in d["resourceMask"], has_next)
                if choice is None:
                    self.assertFalse(t.m["pendingProposal"])
                else:
                    t.commit()
                self.assertEqual(t.m["macroCursor"], {choice.split(".")[1]: 1} if choice else {})
                t.check()

    def test_live_slam_completion_as_first_receipt_reenters_on_that_press(self):
        for ms in (1499, 1500, 2500):
            for hp, projected, expected in ((25, 19, "WAIT"), (35, 29, SLAM), (15, 9, EXECUTE)):
                with self.subTest(ms=ms, hp=hp, projected=projected):
                    _runtime_probe(_FIRST_LIVE_SLAM + f"""
local id = submit(45961, {ms})
now, p.targetHealth, p.targetPercentHealth = start + {ms} / 1000, {hp * 1000}, {hp}
ctx.projectedSlamHpPct, ctx.projectedSlamHpPctKnown = {projected}, true
emit("SPELL_GO_SELF", nil, 45961)
local row, stopped = traced()
assert(stopped and row.outcome ~= "PENDING" and not row.rejectionReason)
local expected = "{expected}"
if expected == "WAIT" then
    assert(row.baseAction == "warrior.slam" and row.optionVariant == "O2")
    assert(row.outcome == "WAIT" and row.receipt == "accepted" and not row.submittedAction and castCount == 1)
else
    assert(row.submittedAction == expected and row.proposalId ~= id and castCount == 2)
    if expected == "warrior.slam" then assert(row.optionVariant == "O2" and lastCast == "Slam")
    else assert(lastCast == "Execute" and row.receipt == "accepted") end
end
""")

    def test_live_in_progress_slam_survives_proposal_timeout(self):
        _runtime_probe(_FIRST_LIVE_SLAM + """
submit(45961, 2500)
now = start + 1.5
local row, stopped = traced()
assert(stopped and row.receipt == "accepted" and row.optionVariant == "O2")
assert(row.outcome == "WAIT" and not row.submittedAction and castCount == 1)
emit("SPELLCAST_DELAYED", 500)
now = start + 2.55
row, stopped = traced()
assert(stopped and row.outcome == "WAIT" and row.optionVariant == "O2" and castCount == 1)
-- Continued pushback is still an observed cast past the O2 fallback deadline.
emit("SPELLCAST_DELAYED", 3000)
now = start + 5.55
row, stopped = traced()
assert(stopped and row.outcome == "WAIT" and row.optionVariant == "O2" and castCount == 1)
now, p.targetPercentHealth, p.targetHealth = start + 6, 15, 15000
emit("SPELL_GO_SELF", nil, 45961)
row, stopped = traced()
assert(stopped and row.submittedAction == "warrior.execute" and castCount == 2)
""")

    def test_live_unresolved_proposal_only_blocks_until_expiry(self):
        _runtime_probe("""
live = true
local start, first = now, traced()
assert(first.submittedAction == "warrior.sweeping_strikes" and first.receipt == "pending")
now = start + 1.499
local row, stopped = traced()
assert(stopped and row.outcome == "PENDING" and row.proposalId == first.proposalId and castCount == 1)
now = start + 1.5
row, stopped = traced()
assert(stopped and row.outcome == "ACTION" and row.submittedAction == "warrior.sweeping_strikes")
assert(row.proposalId ~= first.proposalId and castCount == 2 and row.rejectionReason == "expired_or_invalidated")
assert(row.resolvedProposalId == first.proposalId and row.resolvedStatus == "expired")
""")

    def test_live_completed_slam_and_masked_o5_do_not_submit(self):
        _runtime_probe("""
live, p.stance, p.power, p.targetClassification = true, 2458, 25, "elite"
p.targetMaxHealth, p.targetHealth, p.targetPercentHealth = 100000, 31000, 31
ctx.meleeCountLower, ctx.meleeCountUpper = 1, 1
function Cat2.GetMainHandTime() return 2 end
function Cat2.GetMainHandLeft() return 2 end
function Cat2.GetSpellCooldown() return 5 end
function Cat2.Cast(name)
    CastSpellByName(name)
    if name == "Slam" then
        emit("SPELL_CAST_EVENT", 1, 45961)
        emit("SPELLCAST_START", "Slam", 2500)
    end
end
local row, stopped = traced()
assert(stopped and row.submittedAction == "warrior.slam" and row.receipt == "accepted")
now, p.targetHealth, p.targetPercentHealth = now + 2.5, 25000, 25
emit("SPELL_GO_SELF", nil, 45961)
ctx.projectedSlamHpPct, ctx.projectedSlamHpPctKnown = 19, true
row, stopped = traced()
assert(stopped and row.baseAction == "warrior.slam" and row.optionVariant == "O2")
assert(row.outcome == "WAIT" and not row.submittedAction and castCount == 1)

-- Completion may itself be the first receipt seen on a subsequent press.
now, ctx.projectedSlamHpPct = now + 0.25, 25
function Cat2.Cast(name)
    CastSpellByName(name)
    emit("SPELLCAST_START", name, 1000)
end
row = traced()
assert(row.submittedAction == "warrior.slam" and row.receipt == "pending")
now, ctx.projectedSlamHpPct = now + 1, 19
emit("SPELL_GO_SELF", nil, 45961)
row, stopped = traced()
assert(stopped and row.receipt == "accepted" and row.optionVariant == "O2")
assert(row.outcome == "WAIT" and not row.submittedAction and castCount == 2)

now, current[172] = now + 0.25, 1
emit("PLAYER_TARGET_CHANGED")
ctx.waveIndex, ctx.waveTtkMs, ctx.waveTtkMsKnown = 2, 2500, true
-- Cat's boss flag leaves long resources to O5. The declared pack window
-- still masks Sweeping while there is only one melee target.
p.targetClassification, ctx.waveAgeMs = "rareelite", 500
ctx.trackAPermissions = {declaredRoute={id="declared_pack", hasNextWave=true}}
function Cat2.GetSpellCooldown(name)
    if name == "Death Wish" then return 0 end
    return 5
end
row, stopped = traced()
assert(stopped and row.baseAction == "warrior.death_wish" and row.optionVariant == "O5")
assert(row.outcome == "HOLD" and row.resourceMask.sweeping_strikes and row.resourceMask.death_wish)
assert(not row.submittedAction and not row.proposalId and castCount == 2)
queue("CLEAVE")
""")

    def test_reproducible_self_contained_policy_and_legacy_syntax(self):
        code = GENERATED.read_text(encoding="utf-8")
        self.assertEqual(code, compile_policy(SPEC))
        reversed_keys = json.loads(DEFAULT_POLICY.read_text(), object_pairs_hook=lambda pairs: dict(reversed(pairs)))
        self.assertEqual(code, compile_policy(reversed_keys))
        self.assertNotIn("bloodthirst", code.lower())
        self.assertFalse(SPEC["allow_1t_precast"] or SPEC["allow_o4"])
        toc = (ADDON.parent / "BrainOfCat.toc").read_text()
        names = ["Runtime", "TrackAPolicyBrainV1", "GeneratedTrackAPolicyV1", "O2OPolicyBrainCard",
                 "Cat2ZeroConfigBridge", "TimerCalibrationDebug", "ShadowCheckpoint"]
        order = [toc.index(name + ".lua") for name in names]
        self.assertEqual(order, sorted(order))
        for evil in ("a = #b", "a=b%2", "string.match(s,p)", "goto label", "f(...)", "select(1,t)"):
            with self.assertRaises(AssertionError):
                _validate(evil)
        for bad in (dict(policy_hash="stale"), dict(base_expert="contra"), dict(sweeping_cost_default=25),
                    dict(scenario="forbidden"), dict(option_rules=[dict(option_id="O3",
                         predicates=[["future_unlock", ">=", 1]])]), dict(allow_o4="true"),
                    dict(macro_rules=[dict(mode="USE", resource="bloodthirst")])):
            with self.assertRaises(ValueError):
                compile_policy(dict(SPEC, **bad))

    def test_all_lua_sources_and_toc_order_initialization(self):
        toc = (ADDON.parent / "BrainOfCat.toc").read_text(encoding="utf-8-sig")
        files = [ADDON.parent / line.strip().replace("\\", "/") for line in toc.splitlines()
                 if line.strip().endswith(".lua") and not line.lstrip().startswith("#")]
        self.assertEqual(len(files), 18)
        for path in [*files, ROOT / "o2o_dps/track_a_policy_v1.lua", MOCK]:
            _validate(path.read_text(encoding="utf-8"))
        _run("""
SlashCmdList, UIParent, Cat2 = {}, {}, {cards={}}
function Cat2.RegisterCard(card)
    assert(not Cat2.cards[card.id])
    Cat2.cards[card.id] = card
end
local function noop() end
function CreateFrame()
    return {SetWidth=noop, SetHeight=noop, SetPoint=noop, SetFrameStrata=noop, SetBackdrop=noop,
        SetBackdropColor=noop, CreateFontString=CreateFrame, SetJustifyH=noop, SetJustifyV=noop,
        Hide=noop, RegisterEvent=noop, SetScript=noop}
end
local files = """ + _lua([p.as_posix() for p in files]) + """
for _, file in ipairs(files) do dofile(file) end
assert(Cat2.cards.warrior_o2o_policy_brain.optionSchema[1].default == false)
assert(BrainOfCat.TrackAPolicyBrain.Resolve and BrainOfCat.ExpertTrace.Start)
assert(BrainOfCat.Cat2Bridge.IsTrackAShadowExportEligible and BrainOfCat.ShadowPairExport.Record)
""")

    def test_native_sweeping_boundaries_and_off_gcd(self):
        for price in (20, 30, 0):
            for rage in (19, 20, 25, 29, 30):
                with self.subTest(price=price, rage=rage):
                    t = Trace(policy())
                    d = t.resolve(snapshot(sweepingCost=price, rage=rage, gcd=1.3))
                    self.assertEqual(d["outcome"], "DELEGATE")
                    if rage >= (price or 30):
                        self.assertEqual((d["action"], d["channel"]), (SS, "off_gcd"))
                        self.assertFalse(t.m["macroCursor"])
                        t.commit()
                        self.assertEqual(t.m["macroCursor"], {"sweeping_strikes": 1})
                    else:
                        self.assertFalse(d["action"])
                        self.assertEqual(t.resolve(snapshot(sweepingCost=price, rage=rage,
                                                            bloodrageCooldown=0))["action"], BR)
                    t.check()

    def test_on_gcd_physics_and_rejection(self):
        for key, field in ((DW, "deathWishCooldown"), (RECK, "recklessnessCooldown"),
                           ("warrior.berserker_rage", "berserkerRageCooldown")):
            t = Trace(policy(macro_rules=[dict(mode="USE", resource=key.split(".")[1])]))
            s = snapshot(stance=2458, actionReady={key: True}, **{field: 0, field+"Known": True})
            self.assertNotEqual(t.resolve(dict(s, gcd=1))["action"], key)
            d = t.resolve(s)
            self.assertEqual((d["action"], d["channel"]), (key, "gcd"))
            self.assertFalse(t.commit(False)["macroCursor"])
            t.check()

    def test_masked_hold_reconsiders_cat(self):
        t = Trace(policy(macro_rules=[dict(resource="death_wish", mode="USE", delay_ms=1500, occurrence=0)]))
        s = snapshot(deathWishCooldown=0, stance=2458, sweepingStrikesCooldown=9)
        d = t.resolve(s)
        self.assertEqual((d["baseAction"], d["outcome"], d["action"]), (DW, "HOLD", WW))
        self.assertEqual(d["resourceMask"], {"death_wish": True})
        t.commit()
        self.assertEqual(t.resolve(dict(s, nowMs=5500))["action"], DW)
        t.commit()
        self.assertEqual(t.resolve(dict(s, nowMs=5600))["outcome"], "DELEGATE")
        t.check()

    def test_wait_has_no_action_or_pending(self):
        t = Trace(policy(option_rules=[dict(option_id="WAIT", predicates=[["rage", "<=", 30]])]))
        d = t.resolve(snapshot())
        self.assertEqual((d["baseAction"], d["outcome"], d["action"]), (SS, "WAIT", False))
        self.assertFalse(t.m["pendingProposal"])
        self.assertEqual(t.resolve(snapshot(rage=31))["action"], SS)
        t.check()

    def test_pending_mismatched_duplicate_and_delayed_receipts(self):
        t = Trace(policy(macro_rules=[dict(resource="mighty_rage_potion", mode="USE")]))
        s = snapshot(actionReady={POTION: True})
        d = t.resolve(s)
        self.assertEqual(d["action"], POTION)
        before = deepcopy(t.m)
        self.assertEqual(t.resolve(s)["outcome"], "PENDING")
        self.assertEqual(before, t.commit(proposal_id="wrong"))
        self.assertEqual(before, t.commit(action=BR))
        self.assertFalse(t.commit(False)["pendingProposal"])
        again = t.resolve(s)
        self.assertNotEqual(again["proposalId"], d["proposalId"])
        t.commit(proposal_id=d["proposalId"])
        self.assertEqual(t.m["macroStock"]["mighty_rage_potion"], 2)
        receipt = dict(accepted=True, action=POTION, proposalId=again["proposalId"])
        t.reconcile(dict(s, receipt=receipt, nowMs=5350))
        self.assertEqual(t.m["macroStock"]["mighty_rage_potion"], 1)
        self.assertFalse(t.m["pendingProposal"])
        self.assertEqual(t.m, t.commit(proposal_id=again["proposalId"]))
        t.check()

    def test_timeout_without_evidence_and_both_epochs_cannot_commit(self):
        stale = {"sweepingStrikesCooldown": {"known": True, "observedAtMs": 5000}}
        for changes in ({"nowMs": 6500, "sweepingStrikesCooldownKnown": False},
                        {"nowMs": 6500, "fieldMeta": stale},
                        {"nowMs": 5050, "targetEpoch": 2}, {"nowMs": 5050, "equipmentEpoch": 2}):
            t = Trace()
            d = t.resolve(snapshot())
            self.assertEqual(d["optionVariant"], "O3")
            t.reconcile(snapshot(sweepingStrikesCooldown=29, **changes))
            t.commit(proposal_id=d["proposalId"])
            self.assertFalse(t.m["activeOption"] or t.m["macroCursor"] or t.m["pendingProposal"])
            t.check()

    def test_receipt_and_fresh_evidence_precede_timeout(self):
        for evidence in ("cooldown", "accepted", "rejected"):
            with self.subTest(evidence=evidence):
                t = Trace()
                d = t.resolve(snapshot())
                self.assertEqual(d["action"], SS)
                s = snapshot(nowMs=6500, sweepingStrikesCooldown=0 if evidence == "accepted" else 29)
                if evidence != "cooldown":
                    s["receipt"] = dict(proposalId=d["proposalId"], action=SS, accepted=evidence == "accepted")
                t.reconcile(s)
                self.assertFalse(t.m["pendingProposal"])
                self.assertEqual(t.m["macroCursor"], {} if evidence == "rejected" else {"sweeping_strikes": 1})
                t.check()

    def test_resolve_reconciles_slam_before_deciding_whether_to_wait(self):
        for ms in (1499, 1500, 2500):
            with self.subTest(ms=ms):
                t = Trace()
                s = snapshot(stance=2458, meleeCountLower=1, meleeCountUpper=1, whirlwindCooldown=5,
                             mainHandSwingRemaining=2, actionReady={SLAM: True}, slamEventGeneration=7)
                first = t.resolve(s)
                self.assertEqual((first["action"], first["optionVariant"]), (SLAM, "O2"))
                pending = t.resolve(dict(s, nowMs=5050, slamCastState="pending", slamEventGeneration=8))
                self.assertEqual((pending["outcome"], pending["proposalId"]), ("PENDING", first["proposalId"]))
                done = dict(s, nowMs=5000 + ms, slamCastState="completed", slamEventGeneration=10,
                            projectedSlamHpPctKnown=True, projectedSlamHpPct=19, targetPercentHealth=25,
                            receipt=dict(proposalId="unrelated", accepted=False))
                decision = t.resolve(done)
                self.assertEqual((decision["outcome"], decision["optionVariant"]), ("WAIT", "O2"))
                self.assertEqual(t.m["lastExitMs"], done["nowMs"])
                self.assertFalse(t.m["pendingProposal"] or t.m["finishedSlam"])
                t.check()

    def test_s5_fresh_and_already_berserker(self):
        t = Trace()
        s = snapshot(meleeCountLower=1, meleeCountUpper=1, rage=35, deathWishCooldown=0,
                     targetIsConfirmedBoss=True, targetIsCatBossLike=True)
        d = t.resolve(s)
        self.assertEqual((d["action"], d["baseAction"]), (BERSERKER, DW))
        self.assertEqual(set(d["resourceMask"]), {"bloodrage", "mighty_rage_potion", "death_wish"})
        self.assertTrue(t.reconcile(s)["pendingProposal"])
        self.assertTrue(t.reconcile(dict(s, stance=2458))["pendingProposal"])
        s.update(nowMs=5001, stance=2458)
        self.assertFalse(t.reconcile(s)["pendingProposal"])
        self.assertEqual(t.resolve(s)["action"], DW)
        t.commit()
        self.assertFalse(t.resolve(dict(s, rage=81))["action"])
        d = t.resolve(dict(s, nowMs=5250, rage=81))
        self.assertEqual((d["outcome"], d["action"]), ("DELEGATE", DW))
        self.assertTrue(t.m["openerDone"])
        self.assertEqual(d["resourceMask"], {})
        t.check()

    def test_o3_tiebreak_then_stance_bridge_and_return(self):
        for validated, tie in ((True, True), (False, True), (True, False)):
            t = Trace(policy(option_rules=SPEC["option_rules"], o3_ww_first_tiebreak=tie))
            s = snapshot(stance=2458, rage=35, targetMaxHealthKnown=validated)
            d = t.resolve(s)
            if validated and tie:
                self.assertEqual((d["optionVariant"], d["action"]), ("O3_WW_FIRST", WW))
                t.commit()
                self.assertEqual(t.m["optionDeadlineMs"], 8000)
                d = t.resolve(dict(s, rage=10, whirlwindCooldown=8, bloodrageCooldown=0, nowMs=5250))
            else:
                self.assertEqual(d["optionVariant"], "O3")
            self.assertEqual(d["action"], BATTLE)
            t.reconcile(snapshot(nowMs=5500))
            self.assertEqual(t.resolve(snapshot(nowMs=5500, rage=10, bloodrageCooldown=0))["action"], BR)
            t.commit()
            self.assertEqual(t.resolve(snapshot(nowMs=5600))["action"], SS)
            t.reconcile(snapshot(nowMs=5750, sweepingStrikesCooldown=30))
            self.assertEqual(t.m["optionPhase"], "return")
            self.assertEqual(t.resolve(snapshot(nowMs=5800, sweepingStrikesCooldown=29))["action"], BERSERKER)
            t.commit()
            self.assertFalse(t.m["activeOption"])
            t.check()


    def test_insufficient_or_stale_evidence_and_equal_prefixes(self):
        t = Trace()
        for field in ("gcd", "rage", "targetPercentHealth", "queuedSwing", "stance", "slamRemainingMs"):
            d = t.resolve(snapshot(**{field+"Known": False}))
            self.assertEqual((d["outcome"], d["action"]), ("DELEGATE", False))
        for meta in (dict(known=False, observedAt=5), dict(known=True, observedAt=4)):
            self.assertFalse(t.resolve(snapshot(fieldMeta={"rage": meta}))["action"])
        self.assertFalse(t.resolve(snapshot(meleeCountLower=1, meleeCountUpper=2))["action"])
        self.assertEqual(t.resolve(snapshot(scenarioId="hidden", futureUnlockMs=1, hasNextWave=True)),
                         Trace().resolve(snapshot(scenarioId="other", futureUnlockMs=8899)))
        self.assertFalse(t.m["hasNextWave"])
        t.check()

    def test_queued_cleave_waits_for_consumption_and_deadline(self):
        t = Trace()
        s = snapshot(stance=2458, rage=60, whirlwindCooldown=3, mainHandSwingRemaining=.4)
        d = t.resolve(s)
        self.assertEqual((d["action"], d["channel"]), (CLEAVE, "queue"))
        t.reconcile(dict(s, queuedSwing="CLEAVE", nowMs=5100))
        self.assertEqual(t.m["optionPhase"], "cleave")
        self.assertEqual(t.resolve(dict(s, queuedSwing="CLEAVE", gcd=1, nowMs=5150))["outcome"], "WAIT")
        self.assertEqual(t.resolve(dict(s, nowMs=5500, rage=40))["action"], BATTLE)
        t.commit()
        d = t.resolve(snapshot(nowMs=8050))
        self.assertEqual(d["action"], BERSERKER)
        t.commit()
        self.assertFalse(t.m["activeOption"])
        t.check()

    def test_o1_reservation_is_narrow(self):
        t = Trace(policy(option_rules=[dict(option_id="O1")]))
        s = snapshot(stance=2458, rage=30, whirlwindCooldown=.5, meleeCountLower=1, meleeCountUpper=1)
        self.assertEqual(t.resolve(s)["outcome"], "WAIT")
        self.assertEqual(t.resolve(dict(s, whirlwindCooldown=0))["action"], WW)
        t.commit()
        self.assertEqual(t.resolve(dict(s, nowMs=6000, deathWishCooldown=0))["action"], DW)
        t.check()

    def test_o2_cast_commit_emergency_and_recovery(self):
        t = Trace(policy(option_rules=[dict(option_id="O2")]))
        s = snapshot(meleeCountLower=1, meleeCountUpper=1, stance=2458, whirlwindCooldown=2)
        self.assertEqual(t.resolve(s)["action"], SLAM)
        t.reconcile(dict(s, nowMs=5300, slamCastState="started", slamRemainingMs=1200))
        self.assertEqual(t.m["activeOption"], "O2")
        casting = dict(s, nowMs=5500, slamCastState="delayed", slamRemainingMs=900)
        self.assertEqual(t.resolve(casting)["outcome"], "WAIT")
        self.assertEqual(t.resolve(dict(casting, targetPercentHealth=15))["action"], "stop_cast")
        t.commit(False)
        self.assertFalse(t.reconcile(dict(s, nowMs=5600, slamCastState="canceled"))["activeOption"])
        t.check()

    def test_observed_slam_pushback_outlives_o2_fallback_deadline(self):
        t = Trace()
        s = snapshot(meleeCountLower=1, meleeCountUpper=1, stance=2458, whirlwindCooldown=2,
                     slamEventGeneration=1, mainHandSwingRemaining=2)
        self.assertEqual(t.resolve(s)["action"], SLAM)
        casting = dict(s, nowMs=10550, slamCastState="delayed", slamEventGeneration=4, slamRemainingMs=450)
        self.assertEqual(t.resolve(casting)["outcome"], "WAIT")
        self.assertEqual(t.m["activeOption"], "O2")
        self.assertEqual(t.resolve(dict(casting, targetPercentHealth=15))["action"], "stop_cast")
        t.commit(False)
        t.reconcile(dict(s, nowMs=11000, slamCastState="completed", slamEventGeneration=5))
        self.assertTrue(t.m["finishedSlam"])
        self.assertFalse(t.m["activeOption"])
        t.check()

    def test_delayed_pre_start_slam_rejections_free_the_next_50ms_press(self):
        for rank in (1464, 8820, 11604, 11605, 45961):
            for event in (f'"SPELL_CAST_EVENT", 0, {rank}', f'"SPELL_FAILED_SELF", {rank}, 2', '"SPELLCAST_FAILED"'):
                with self.subTest(rank=rank, event=event):
                    _runtime_probe(_FIRST_LIVE_SLAM + f"""
local id = submit({rank})
assert(snapshot().slamCastState == "pending")
now = start + 0.01
emit({event})
local observed = snapshot()
assert(observed.slamCastState == "failed" and observed.slamRemainingMs == 0)
now, p.targetPercentHealth, p.targetHealth = start + 0.05, 10, 10000
local row, stopped = traced()
assert(stopped and row.outcome ~= "PENDING" and row.submittedAction == "warrior.execute")
assert(row.receipt == "accepted" and row.proposalId ~= id and row.rejectionReason == "failed")
assert(lastCast == "Execute" and castCount == 2)
assert(not ctrl.OnReceipt(id, "warrior.slam", true))
""")

    def test_synchronous_slam_failures_free_the_next_50ms_press(self):
        _runtime_probe(_INSTALLED_CAST + """
live, p.stance, p.power = true, 2458, 20
p.targetMaxHealth, p.targetClassification = 50000, "elite"
ctx.meleeCountLower, ctx.meleeCountUpper = 1, 1
ctx.actionReady["warrior.execute"] = true
function Cat2.GetSpellCooldown() return 9 end
function Cat2.GetMainHandLeft() return 2 end
trace.Stop()
local cast, onSlam = CastSpellByName
function CastSpellByName(spell)
    cast(spell)
    if spell == "Slam" then onSlam()
    elseif spell == "Execute" then emit("SPELL_CAST_EVENT", 1, 20662) end
end
trace.Start()
local function reject(name, first, second, afterStart)
    local previous = castCount
    onSlam = function()
        if afterStart then
            emit("SPELL_CAST_EVENT", 1, 11605)
            emit("SPELLCAST_START", "Slam", 1500)
        end
        emit(name, first, second)
    end
    now, p.targetPercentHealth, p.targetHealth = now + 0.05, 60, 30000
    local row = traced()
    local case = name .. " " .. tostring(first) .. " " .. tostring(second)
    assert(row.submittedAction == "warrior.slam" and row.receipt == "rejected", case)
    assert(not ctrl.OnReceipt(row.proposalId, "warrior.slam", true), case)
    local observed = snapshot()
    assert(observed.slamCastState == "failed" and observed.slamRemainingMs == 0, case)
    now, p.targetPercentHealth, p.targetHealth = now + 0.05, 10, 5000
    row = traced()
    assert(row.submittedAction == "warrior.execute" and row.receipt == "accepted", case)
    assert(castCount == previous + 2 and lastCast == "Execute", case)
end
local ranks = {1464, 8820, 11604, 11605, 45961}
for _, rank in ipairs(ranks) do
    reject("SPELL_CAST_EVENT", 0, rank)
    reject("SPELL_FAILED_SELF", rank, 2)
end
reject("SPELLCAST_FAILED")
reject("SPELL_CAST_EVENT", 0, 11605, true)
reject("SPELLCAST_FAILED", nil, nil, true)
reject("SPELL_FAILED_SELF", 11605, 2, true)
for _, rank in ipairs(ranks) do
    onSlam = function()
        arg4 = "other-target"
        emit("SPELL_CAST_EVENT", 0, rank)
        arg4 = nil
        emit("SPELL_FAILED_SELF", 20662, 2)
        emit("SPELL_FAILED_SELF", 45963, 2)
        emit("SPELL_CAST_EVENT", 1, rank)
    end
    now, p.targetPercentHealth, p.targetHealth = now + 0.05, 60, 30000
    local row = traced()
    assert(row.submittedAction == "warrior.slam" and row.receipt == "accepted", tostring(rank))
    emit("SPELL_GO_SELF", nil, rank)
end
""")

    def test_old_slam_completion_cannot_confirm_a_new_cast(self):
        t = Trace(policy(option_rules=[dict(option_id="O2")]))
        s = snapshot(meleeCountLower=1, meleeCountUpper=1, stance=2458, whirlwindCooldown=2,
                     slamEventGeneration=7, slamCastState="completed")
        self.assertEqual(t.resolve(s)["action"], SLAM)
        self.assertTrue(t.reconcile(dict(s, nowMs=5300))["pendingProposal"])
        failed = dict(s, nowMs=5450, slamEventGeneration=8, slamCastState="failed")
        self.assertFalse(t.reconcile(failed)["pendingProposal"])
        self.assertFalse(t.m["activeOption"])
        t.check()

    def test_held_sweep_veto_and_retarget_priority(self):
        t = Trace(policy(macro_rules=[dict(mode="HOLD", resource="sweeping_strikes")],
                         option_rules=[dict(option_id="O3")]))
        d = t.resolve(snapshot())
        self.assertEqual((d["outcome"], d["action"]), ("HOLD", BERSERKER))
        t.commit(False)
        d = t.resolve(snapshot(physicalRetargetKnown=True, physicalRetarget="target:raid2target"))
        self.assertEqual((d["action"], d["channel"]), ("target:raid2target", "target"))
        t.commit()
        self.assertFalse(t.resolve(snapshot(), {"warrior.berserker_stance": False})["action"])
        t.check()

    def test_o1_queued_cost_reserves_ww_without_bonus(self):
        t = Trace(policy(option_rules=[dict(option_id="O1")]))
        s = snapshot(stance=2458, rage=36, queuedSwing="CLEAVE", sweepingStrikesCooldown=20,
                     whirlwindCooldown=.4, mainHandSwingRemaining=.25)
        self.assertEqual(t.resolve(s)["action"], "cancel_queue")
        self.assertTrue(t.reconcile(s)["pendingProposal"])
        self.assertTrue(t.reconcile(dict(s, queuedSwing="KEEP"))["pendingProposal"])
        self.assertFalse(t.reconcile(dict(s, queuedSwing="KEEP", nowMs=5001))["pendingProposal"])
        t.check()

    def test_reconcile_requires_evidence_strictly_after_submission(self):
        for key, value, action, changes in (
            ("sweepingStrikesCooldown", 28, SS, {}),
            ("sweepingActive", True, SS, {}),
            ("stance", 2457, BATTLE, dict(stance=2458, whirlwindCooldown=5)),
            ("queuedSwing", "CLEAVE", CLEAVE,
             dict(stance=2458, rage=60, whirlwindCooldown=3, mainHandSwingRemaining=.4)),
        ):
            with self.subTest(field=key):
                t = Trace()
                s = snapshot(nowMs=101600, **changes)
                d = t.resolve(s)
                self.assertEqual((d["action"], d["optionVariant"]), (action, "O3"))
                self.assertEqual(t.m["pendingProposal"]["submittedAtMs"], 101600)
                observed = dict(s, nowMs=101700, **{key: value})
                for timestamp in (dict(observedAt=101.450), dict(observedAtMs=101600)):
                    t.reconcile(dict(observed, fieldMeta={key: dict(known=True, **timestamp)}))
                    self.assertEqual(t.m["pendingProposal"]["proposalId"], d["proposalId"])
                    self.assertFalse(t.m["macroCursor"] or t.m["activeOption"])
                t.reconcile(dict(observed, fieldMeta={key: dict(known=True, observedAtMs=101601)}))
                self.assertFalse(t.m["pendingProposal"])
                self.assertEqual(t.m["activeOption"], "O3")
                self.assertEqual(t.m["macroCursor"], {"sweeping_strikes": 1} if action == SS else {})
                t.check()

    def test_same_press_consumable_receipts_cannot_drain_stock(self):
        for action, press in (("item.juju_flurry", "decisionId"), (POTION, "pressId")):
            with self.subTest(action=action):
                resource = action.split(".")[1]
                rules = [dict(resource=resource, mode="USE")] if action == POTION else []
                t = Trace(policy(macro_rules=rules))
                stock = t.m["macroStock"][resource]
                s = snapshot(actionReady={action: True}, **{press: "first"})
                self.assertEqual(t.resolve(s)["action"], action)
                t.commit()
                for substep in (2, 3):
                    if press == "pressId":
                        s["decisionId"] = str(substep)
                    self.assertFalse(t.resolve(s)["action"])
                    self.assertFalse(t.m["pendingProposal"])
                    self.assertEqual(t.m["macroStock"][resource], stock - 1)
                    self.assertEqual(t.m["macroCursor"][resource], 1)
                self.assertEqual(t.resolve(dict(s, **{press: "second"}))["action"], action)
                t.commit()
                self.assertEqual(t.m["macroStock"][resource], stock - 2)
                t.check()

    def test_same_press_queue_changes_share_one_slot(self):
        pack = snapshot(pressId="one", stance=2458, rage=60, sweepingStrikesCooldown=20,
                        whirlwindCooldown=3)
        states = {CLEAVE: pack, HS: dict(pack, meleeCountLower=1, meleeCountUpper=1),
                  "cancel_queue": dict(pack, rage=15, queuedSwing="CLEAVE")}
        for first, state in states.items():
            with self.subTest(first=first):
                t = Trace(policy())
                self.assertEqual(t.resolve(state)["action"], first)
                t.commit()
                for action, replay in states.items():
                    d = t.resolve(replay)
                    self.assertEqual(d["baseAction"], action)
                    self.assertFalse(d["action"] or t.m["pendingProposal"])
                self.assertEqual(t.resolve(dict(state, pressId="two"))["action"], first)
                t.check()

    def test_wave_zero_is_distinct_from_one_before_reconcile(self):
        for field in ("waveId", "waveIndex"):
            with self.subTest(field=field):
                t = Trace()
                s = snapshot(checkpointPullId="fallback", **{field: 0})
                self.assertEqual(t.resolve(s)["action"], SS)
                self.assertIsNot(t.m["waveId"], False)
                self.assertEqual(t.m["waveId"], 0)
                self.assertTrue(t.reconcile(dict(s, nowMs=5050))["pendingProposal"])
                t.reconcile(dict(s, nowMs=5100, sweepingStrikesCooldown=28, **{field: 1}))
                self.assertEqual(t.m["waveId"], 1)
                self.assertFalse(t.m["pendingProposal"] or t.m["macroCursor"] or t.m["activeOption"])
                t.check()

    def test_control_permission_veto_in_cat_and_options(self):
        queued = snapshot(stance=2458, rage=15, queuedSwing="CLEAVE", sweepingStrikesCooldown=20,
                          whirlwindCooldown=.4, mainHandSwingRemaining=.25)
        casting = snapshot(stance=2458, meleeCountLower=1, meleeCountUpper=1, slamCastState="started",
                           slamRemainingMs=1000, targetPercentHealth=15)
        for action, option, state in (
            ("cancel_queue", False, queued), ("cancel_queue", "O1", dict(queued, rage=36)),
            ("stop_cast", False, casting), ("stop_cast", "O2", dict(casting, targetIsCatBossLike=True)),
        ):
            with self.subTest(action=action, option=option):
                t = Trace(policy(option_rules=[dict(option_id=option)] if option else []))
                d = t.resolve(state)
                self.assertEqual((d["action"], d["optionVariant"]), (action, option))
                self.assertEqual(d["baseAction"], False if option else action)
                t.commit(False)
                vetoed = t.resolve(state, {action: False})
                self.assertFalse(vetoed["action"] or vetoed["baseAction"] or t.m["pendingProposal"])
                t.check()

    def test_deterministic_mixed_press_trace(self):
        from random import Random
        rng = Random(317)
        t = Trace()
        for step in range(80):
            count = rng.choice((1, 2, 4))
            s = snapshot(nowMs=6000+step*250, targetEpoch=step // 20, meleeCountLower=count,
                         meleeCountUpper=count, targetPercentHealth=rng.choice((8, 20, 35, 91)),
                         rage=rng.randrange(101), stance=rng.choice((2457, 2458)),
                         sweepingStrikesCooldown=rng.choice((0, 5)), sweepingCost=rng.choice((0, 20, 30)),
                         mainHandSwingRemaining=rng.choice((.2, .9, 1.8, 2.1)), whirlwindCooldown=rng.choice((0, .2, 3)),
                         deathWishCooldown=rng.choice((0, 4)), queuedSwing=rng.choice(("KEEP", "CLEAVE")),
                         flurryActive=bool(rng.randrange(2)), gcd=rng.choice((0, 1.5)))
            if t.m["pendingProposal"]:
                t.reconcile(s)
            d = t.resolve(s)
            if d["proposalId"] and rng.random() < .7:
                t.commit(rng.random() < .6)
        t.check()

    def test_o5_only_masks_long_resources_on_declared_route(self):
        t = Trace()
        s = snapshot(stance=2458, sweepingStrikesCooldown=20, deathWishCooldown=0,
                     waveTtkMsKnown=True, waveTtkMs=2500, hasNextWave=True, targetIsCatBossLike=True)
        self.assertEqual(t.resolve(s)["action"], DW)
        t.commit(False)
        d = t.resolve(s, {"declaredRoute": {"hasNextWave": True}})
        self.assertEqual((d["outcome"], d["optionVariant"], d["action"]), ("HOLD", "O5", WW))
        self.assertNotIn("bloodrage", d["resourceMask"])
        t.check()

    def test_universal_hold_does_not_double_count_a_masked_major_as_o5(self):
        t = Trace()
        s = snapshot(stance=2458, rage=50, targetPercentHealth=2, queuedSwing="CLEAVE",
                     sweepingStrikesCooldown=25.5, deathWishCooldown=0, whirlwindCooldown=2.25,
                     waveTtkMsKnown=True, waveTtkMs=3500)
        d = t.resolve(s, {"declaredRoute": {"hasNextWave": True}})
        self.assertEqual((d["baseAction"], d["macroMode"], d["action"]), (DW, "HOLD", EXECUTE))
        self.assertFalse(d["optionVariant"])
        t.commit()
        self.assertEqual(t.m["lastExitMs"], -1)
        t.check()

    def test_shared_trinket_lock_persists_across_equipment_epoch(self):
        t = Trace(policy())
        s = snapshot(combatAgeMs=3100, equipped={"13": 22954, "14": 20130},
                     actionReady={"trinket.13": True, "trinket.14": True})
        self.assertEqual(t.resolve(s)["action"], "trinket.13")
        t.commit()
        s.update(equipmentEpoch=2, nowMs=5100, actionReady={"trinket.14": True})
        self.assertEqual(t.resolve(s)["action"], SS)
        t.commit(False)
        self.assertEqual(t.resolve(dict(s, nowMs=20000))["action"], "trinket.14")
        t.check()

    def test_no_precast_without_permission_and_no_implicit_o4(self):
        t = Trace()
        s = snapshot(meleeCountLower=1, meleeCountUpper=1, v30Active=True,
                     sweepingConsumeWithoutSecondary=False)
        self.assertNotEqual(t.resolve(s, {"declaredRoute": {"precast": True}})["action"], SS)
        t.check()
        t = Trace(policy(allow_1t_precast=True, option_rules=[dict(option_id="O3")]))
        self.assertNotEqual(t.resolve(s)["action"], SS)
        t.commit(False)
        self.assertEqual(t.resolve(s, {"declaredRoute": {"precast": True}})["action"], SS)
        t.check()

    def test_illegal_physical_targets_and_emergency_slam_exit(self):
        for spec in (policy(), SPEC):
            t = Trace(spec)
            self.assertFalse(t.resolve(snapshot(targetPhysicalImmune=True))["action"])
            self.assertEqual(t.resolve(snapshot(targetPhysicalImmune=True, physicalRetargetKnown=True,
                                                physicalRetarget="target:raid2target"))["action"],
                             "target:raid2target")
            t.commit()
            for rage, hp in ((15, 10), (70, 90), (25, 80)):
                d = t.resolve(snapshot(stance=2458, rage=rage, targetPercentHealth=hp,
                                       whirlwindCooldown=3, sweepingStrikesCooldown=5, targetMeleeRange=False))
                self.assertFalse(d["action"])
            t.check()
        for terminal in ("idle", "canceled"):
            t = Trace(policy(option_rules=[dict(option_id="O2")]))
            s = snapshot(stance=2458, targetPercentHealth=15, slamRemainingMs=900,
                         slamCastState="started", meleeCountLower=1, meleeCountUpper=1)
            self.assertEqual(t.resolve(s)["action"], "stop_cast")
            s.update(nowMs=5001, slamCastState=terminal, slamRemainingMs=0)
            self.assertFalse(t.reconcile(s)["pendingProposal"])
            self.assertEqual(t.resolve(s)["action"], EXECUTE)
            t.check()

    def test_o2_o5_against_phase2_option_controller(self):
        from o2o_dps.sim_bridge import AvailableAction
        from o2o_dps.track_a_native_capabilities_v1 import NATIVE_ACTION_REFS, TrackAStateV1
        from o2o_dps.track_a_option_teacher_v2 import OptionController

        def action(key, cooldown=0):
            return AvailableAction(0, NATIVE_ACTION_REFS[key], key, True, cooldown, True)

        native = TrackAStateV1(now_ms=5000, rage=25, target_hp_pct=25, target_max_hp=100000,
                               target_health_by_index={0: 25000}, attackable_target_indexes=(0,),
                               actions=(action(SLAM), action(WW, 2000)))
        for base in (None, HAM, SLAM):
            for projected in (19, 20, 20.25, 20.5, 21):
                ref = OptionController(enabled="O2")
                # A 2.5s cast projects the loss from the last one-second interval.
                previous = 25000 + (25 - projected) * 400
                ref.memory.update(replace(native, now_ms=4000, target_health_by_index={0: previous}))
                expected = ref.decide(native, base)
                s = snapshot(stance=2458, meleeCountLower=1, meleeCountUpper=1, targetPercentHealth=25,
                             targetMaxHealth=100000, whirlwindCooldown=2, projectedSlamHpPctKnown=True,
                             projectedSlamHpPct=projected, mainHandSwingRemaining=2 if base == SLAM else 1,
                             actionReady={SLAM: True, HAM: base == HAM})
                t = Trace(policy(option_rules=[dict(option_id="O2")]))
                d = t.resolve(s)
                self.assertEqual((d["baseAction"], d["action"]), (base or False, expected or False))
                t.check()
        for queued, kind in ((HS, "HEROIC_STRIKE"), (CLEAVE, "CLEAVE")):
            ref = OptionController(enabled="O5")
            end = replace(native, queue=queued, actions=(action(DW),), target_health_by_index={0: 5000})
            ref.memory.update(replace(end, now_ms=4000, target_health_by_index={0: 7000}))
            expected = ref.decide(end, DW, has_next_wave=True, reconsider=lambda mask: "cancel_queue")
            self.assertEqual(ref.memory.wave_ttk_ms, 2500)
            self.assertIsNone(expected)
            t = Trace()
            s = snapshot(stance=2458, sweepingStrikesCooldown=10, deathWishCooldown=0,
                         queuedSwing=kind, waveTtkMsKnown=True, waveTtkMs=2500, targetIsCatBossLike=True)
            d = t.resolve(s, {"declaredRoute": {"hasNextWave": True}})
            self.assertEqual((d["baseAction"], d["action"], d["outcome"]), (DW, expected or False, "HOLD"))
            self.assertFalse(t.m["pendingProposal"])
            t.check()

    def test_same_press_trace_replay_keeps_one_sweeping_decision_and_sink(self):
        _runtime_probe("""
live = true
brain.SetShadowTelemetryStatus(true)
trace.Stop()
local originalCast = CastSpellByName
function CastSpellByName(name)
    originalCast(name)
    brain.ObserveCalibrationRecord({event="SPELL_CAST_EVENT", time=now, spellID=12292,
        castSucceeded=true, castType=1})
end
trace.Start()
local before = table.getn(logs)
local first, firstRow
beforePolicy = function()
    assert(card.Execute(ctx, {}))
    first = logs[before + 1]
    local stream = brain.ExportContinuousShadowStream()
    firstRow = stream[table.getn(stream)]
    assert(first.decisionId == trace.GetCurrentDecisionId() and first.expertTraceOpen)
end
local row, stopped = traced()
assert(stopped and castCount == 1 and lastCast == "Sweeping Strikes")
assert(table.getn(logs) == before + 1 and logs[before + 1] == first)
assert(row.seq == firstRow.seq and first.proposalId == row.proposalId)
assert(row.decisionId == first.decisionId and row.receipt == "pending")
assert(row.submittedAction == "warrior.sweeping_strikes" and first.submittedAction == row.submittedAction)
assert(first.expertTraceOpen == false and first.expertTraceFinalizedAt == now)
local actual = first.expertActual
assert(table.getn(actual.sinkActions) == 1 and table.getn(actual.expertTraceLinks) == 1)
assert(actual.expertTraceLinks[1].actionCount == 1 and actual.sinkActions[1].decisionId == row.decisionId)
local actions = first.observedActualOutcome.actions
assert(table.getn(actions) == 1 and actions[1].generation == actual.sinkActions[1].generation)
assert(actions[1].clientAccepted)
assert(brain.ObserveCalibrationRecord({event="SPELL_GO_SELF", spellID=12292, time=now}) == row.decisionId)
assert(first.observedActualOutcome.causalValidated and actions[1].status == "go_no_result")
""")

    def test_nested_configuration_cannot_coalesce_open_shadow_decision(self):
        _runtime_probe("""
trace.Stop()
brain.ContinuousShadowStream.capacity = 512
local before, seq = table.getn(logs), brain.ContinuousShadowStream.seq
function Cat2.ExecuteConfiguration(name)
    assert(not card.Execute(ctx, {}))
    if name == "outer" then
        assert(Cat2.ExecuteConfiguration("inner"))
        assert(not card.Execute(ctx, {}))
    end
    return true, 1, 0, false, {}
end
trace.Start()
assert(Cat2.ExecuteConfiguration("outer"))
local stream = brain.ExportContinuousShadowStream()
assert(brain.ContinuousShadowStream.seq == seq + 2 and table.getn(logs) == before + 2)
local outer, inner = logs[before+1], logs[before+2]
assert(stream[table.getn(stream)-1].decisionId == outer.decisionId)
assert(stream[table.getn(stream)].decisionId == inner.decisionId)
assert(outer.decisionId ~= inner.decisionId and not outer.expertTraceOpen and not inner.expertTraceOpen)
assert(table.getn(outer.expertActual.expertTraceLinks) == 1 and table.getn(inner.expertActual.expertTraceLinks) == 1)
""")

    def test_repeated_shadow_evaluation_replaces_the_same_stream_slot(self):
        _runtime_probe("""
local first, seq
beforePolicy = function()
    assert(not card.Execute(ctx, {}))
    first = logs[table.getn(logs)]
    assert(first.shadowSample.status == "pending" and first.proposalId)
    seq = brain.ContinuousShadowStream.seq
    now = now + 2
end
local row, stopped = traced()
assert(not stopped and castCount == 0)
assert(row.seq == seq and row.decisionId == first.decisionId and first == logs[table.getn(logs)])
assert(row.delegateReason == "missing_or_stale_observation" and first.delegateReason == row.delegateReason)
assert(not row.proposalId and not first.proposalId and not first.activePolicy.proposalAvailable)
assert(first.shadowSample.status == "ineligible" and not first.candidateShadow.proposalAvailable)
assert(table.getn(first.expertActual.expertTraceLinks) == 1 and first.expertTraceOpen == false)
""")

    _track_a_shadow_pair = """
trace.Stop()
dofile(addon .. "Cat2ZeroConfigBridge.lua")
local bridge = BrainOfCat.Cat2Bridge
local legacy = {schemaVersion=4, count=5, target=12, lastDecisionId="fury"}
BrainOfCatCharacterDB.shadowSmokeV2 = legacy
brain.SetShadowTelemetryStatus(true)
function CastSpellByName(name)
    assert(name == "Sweeping Strikes")
    brain.ObserveCalibrationRecord({event="SPELL_CAST_EVENT", time=now, spellID=12292,
        castSucceeded=true, castType=1})
    brain.ObserveCalibrationRecord({event="SPELL_GO_SELF", time=now, spellID=12292})
end
function Cat2.ExecuteConfiguration(name)
    assert(not card.Execute(ctx, {}))
    CastSpellByName("Sweeping Strikes")
    return true, 1, 0, false, {}
end
trace.Start()
"""

    def test_track_a_shadow_rejects_missing_or_mismatched_ids_before_counting(self):
        _runtime_probe(self._track_a_shadow_pair + """
-- Intercept the notification so each probe starts from a confirmed, uncounted pair.
local count = bridge.OnActualActionMaterialized
bridge.OnActualActionMaterialized = nil
traced()
bridge.OnActualActionMaterialized = count
local entry = logs[table.getn(logs)]
assert(entry.shadowSample.status == "confirmed" and not entry.shadowSample.trackAExportEligible)
assert(bridge.IsTrackAShadowExportEligible(entry))
local function assertRejected()
    local eligible, counted = bridge.IsTrackAShadowExportEligible(entry), count(entry)
    assert(eligible == false and counted == false)
    assert(not entry.shadowSample.trackAExportEligible and not BrainOfCatCharacterDB.trackAShadowExportV1)
end
local function check(record, key)
    assert(record[key] == entry.decisionId)
    record[key] = "unrelated"
    assertRejected()
    record[key] = nil
    assertRejected()
    record[key] = entry.decisionId
end
local actions, sinks = entry.observedActualOutcome.actions, entry.expertActual.sinkActions
check(actions[1], "decisionId")
check(sinks[1], "decisionId")
check(entry.state, "decisionId")
check(entry.shadowSample, "actionDecisionId")
-- A gap in a synthetic action list must not hide a later mismatched ID.
actions[3] = brain.CopyState(actions[1])
check(actions[3], "decisionId")
actions[3] = nil
table.insert(sinks, brain.CopyState(sinks[1]))
check(sinks[2], "decisionId")
table.remove(sinks, 2)
assert(bridge.IsTrackAShadowExportEligible(entry) and count(entry) and not count(entry))
assert(BrainOfCatCharacterDB.trackAShadowExportV1.count == 1)
assert(BrainOfCatCharacterDB.shadowSmokeV2 == legacy and legacy.count == 5 and legacy.lastDecisionId == "fury")
""")

    def test_track_a_shadow_requires_complete_observations_and_matching_causal_ids(self):
        _runtime_probe(self._track_a_shadow_pair + """
local entry
for i = 1, 2 do
    now = now + 0.05
    local row = traced()
    entry = logs[table.getn(logs)]
    assert(row.decisionId == entry.decisionId and entry.shadowSample.status == "confirmed")
    assert(entry.shadowSample.trackAExportEligible and not entry.shadowSample.counted)
    assert(BrainOfCatCharacterDB.trackAShadowExportV1.count == i)
    assert(not bridge.OnActualActionMaterialized(entry))
end
local action = entry.observedActualOutcome.actions[1]
assert(action.decisionId == entry.decisionId and bridge.IsTrackAShadowExportEligible(entry))
action.decisionId = "unrelated"
assert(not bridge.IsTrackAShadowExportEligible(entry))
action.decisionId = nil
assert(not bridge.IsTrackAShadowExportEligible(entry))
action.decisionId = entry.decisionId
local actions = entry.observedActualOutcome.actions
table.insert(actions, brain.CopyState(action))
actions[2].decisionId = "unrelated-second"
assert(not bridge.IsTrackAShadowExportEligible(entry))
table.remove(actions, 2)
for _, field in ipairs({"queuedSwing", "whirlwindCooldown", "inCombat", "meleeCountLower",
    "slamCastState", "sweepingCost", "targetMeleeRange"}) do
    entry.state[field .. "Known"] = false
    assert(not bridge.IsTrackAShadowExportEligible(entry), field)
    entry.state[field .. "Known"] = true
end
entry.state.observationsComplete = false
assert(not bridge.IsTrackAShadowExportEligible(entry))
entry.state.observationsComplete = nil
entry.delegateReason = "unknown_other_field"
assert(not bridge.IsTrackAShadowExportEligible(entry))
for _, key in ipairs({"queuedSwing", "whirlwindCooldown"}) do
    p[key .. "Known"] = false
    now = now + 0.05
    local row = traced()
    entry = logs[table.getn(logs)]
    assert(row.delegateReason == "unknown_" .. key and entry.delegateReason == row.delegateReason)
    assert(entry.observedActualOutcome.causalValidated and entry.shadowSample.status == "ineligible")
    assert(not entry.candidateShadow.proposalAvailable and not entry.shadowSample.trackAExportEligible)
    assert(not bridge.IsTrackAShadowExportEligible(entry))
    assert(BrainOfCatCharacterDB.trackAShadowExportV1.count == 2)
    p[key .. "Known"] = nil
end
assert(BrainOfCatCharacterDB.shadowSmokeV2 == legacy and legacy.count == 5 and legacy.lastDecisionId == "fury")
""")

    def test_live_cancel_requires_clear_and_guid_and_consumes_mutated_press(self):
        _runtime_probe("""
trace.Stop()
live, p.power, p.stance = true, 10, 2458
ctx.meleeCountLower, ctx.meleeCountUpper = 1, 1
function Cat2.GetSpellCooldown() return 9 end
local guid, restored, after, queueState, starts, clears = p.targetGUID, nil, nil, nil, 0, 0
function UnitExists() return guid ~= nil, guid end
function ClearTarget() clears, guid, queueState = clears + 1, nil, after end
function TargetUnit(unit)
    assert(unit == p.targetGUID)
    if restored == "error" then error("failed restore") end
    guid = restored
end
function Cat2.StartAttack() starts = starts + 1 end
function brain.ProbeQueuedSwing() return queueState, queueState ~= "UNKNOWN" end
for _, test in ipairs({
    {"KEEP", "B"}, {"NONE", "B"}, {"KEEP", p.targetGUID}, {"CLEAVE", p.targetGUID},
    {"HEROIC_STRIKE", p.targetGUID}, {"UNKNOWN", p.targetGUID}, {"NONE", "error"},
    {"NONE", p.targetGUID, true},
}) do
    after, restored, guid, queueState = test[1], test[2], p.targetGUID, "CLEAVE"
    local state = snapshot()
    local count = clears
    local row, stopped = run()
    if not stopped then Cat2.Cast("downstream") end
    assert(stopped and clears == count + 1 and castCount == 0)
    assert(row.queueAfter == after and row.candidateAction == "cancel_queue")
    assert(not brain.ValidateDecisionState(state, ctx) and snapshot().targetEpoch > state.targetEpoch)
    if test[3] then
        assert(row.receipt == "accepted" and row.submittedAction == "cancel_queue" and starts == 1)
    else
        assert(row.receipt == "rejected" and not row.submittedAction and starts == 0)
        assert(row.rejectionReason == "target_not_restored" or row.rejectionReason == "queue_not_cleared")
    end
    now = now + 0.25
end
local old = clears
queueState, guid = "CLEAVE", "B"
local ok, observed, mutated = brain.CancelQueuedSwing("CLEAVE", p.targetGUID)
assert(not ok and not mutated and clears == old and observed == "CLEAVE")
guid, after, restored = p.targetGUID, "NONE", "B"
assert(registry.warrior_o2o_cancel_queue.Execute(ctx) and clears == old + 1 and starts == 1)
""")

    def test_live_trace_and_last_sink_recheck_action_price_and_queue(self):
        _runtime_probe("""
live = true
local function rejected()
    local row, stopped = traced()
    assert(not stopped and row.receipt == "rejected" and row.submittedAction == nil and castCount == 0)
    assert(row.rejectionReason and table.getn(logs[table.getn(logs)].expertActual.sinkActions) == 0)
end
beforePolicy = function() assert(frozen.rage == 25) p.power = 0 end
rejected()
beforePolicy, p.power = nil, 25
local original = Cat2.Cast
for _, sink in ipairs({"cast", "queue", "action"}) do
    trace.Stop()
    function QueueSpellByName() castCount = castCount + 1 end
    function UseAction() castCount = castCount + 1 end
    trace.Start()
    function Cat2.Cast(spell)
        assert(spell == "Sweeping Strikes")
        if sink == "cast" then p.power = 0 original(spell)
        elseif sink == "queue" then p.stance = 2458 QueueSpellByName(spell)
        else current[172] = 1 UseAction(172) end
    end
    rejected()
    p.power, p.stance, current[172] = 25, 2457, nil
end
Cat2.Cast = original
local retry, stopped = traced()
assert(stopped and retry.submittedAction == "warrior.sweeping_strikes" and castCount == 1)
""")

    def test_live_action_specific_legality_at_concrete_sinks(self):
        _runtime_probe("""
trace.Stop()
local distance = 0
function UnitXP() return distance end
local cases = {
    {"sweeping_strikes", 2457, 20, {power=19, stance=2458, targetCanAttack=false}},
    {"whirlwind", 2458, 25, {power=24, stance=2457, gcd=0.01}},
    {"execute", 2458, 15, {power=14, targetPercentHealth=20, gcd=1, distance=1}},
    {"slam", 2458, 15, {power=14, gcd=1, distance=1}},
    {"cleave", 2458, 20, {power=19}},
    {"heroic_strike", 2458, 12, {power=11}},
    {"death_wish", 2458, 10, {power=9, gcd=1}},
    {"recklessness", 2458, 0, {stance=2457, gcd=1}},
    {"berserker_rage", 2458, 0, {stance=2457, gcd=1}},
    {"battle_stance", 2458, 0, {stance=2457}},
    {"berserker_stance", 2457, 0, {stance=2458}},
}
for _, c in ipairs(cases) do
    local action = "warrior." .. c[1]
    local d = {action=action, channel="gcd", outcome="ACTION"}
    p.stance, p.power, p.targetPercentHealth = c[2], c[3], 19
    local state, proposal = snapshot(), ctrl.AsProposal(d)
    for field, value in pairs(c[4]) do
        local previous = p[field]
        function Cat2.Cast(spell)
            if field == "distance" then distance = value else p[field] = value end
            CastSpellByName(spell)
        end
        local calls = castCount
        local stopped, attempts, err, sinks, sent, request = ctrl.Submit(ctx, proposal, d, action, state)
        assert(not err and not sent and not stopped and table.getn(sinks) == 0, action .. field)
        assert(request.used and request.rejectionReason and calls == castCount, action .. field)
        distance, p[field] = 0, previous
    end
    function Cat2.Cast(spell) CastSpellByName(spell) end
    local _, _, err, sinks, sent = ctrl.Submit(ctx, proposal, d, action, state)
    assert(not err and sent and table.getn(sinks) == 1, action)
    if action == "warrior.slam" then emit("SPELL_GO_SELF", nil, 45961) end
end
local stanceCalls = 0
function CastShapeshiftForm(index) stanceCalls = stanceCalls + 1 end
local stance = {action="warrior.berserker_stance", channel="off_gcd", outcome="ACTION"}
for _, change in ipairs({true, false}) do
    p.stance = 2457
    function Cat2.Cast()
        if change then p.stance = 2458 end
        CastShapeshiftForm(3)
    end
    local _, _, err, sinks, sent = ctrl.Submit(ctx, ctrl.AsProposal(stance), stance, "switch", snapshot())
    assert(not err and sent == (not change) and stanceCalls == (change and 0 or 1))
end
-- A changed item observation can invalidate a target after card validation.
local calls, initial = 0, true
function GetContainerNumSlots(bag) if bag == 0 then return 1 end return 0 end
function GetContainerItemLink() return "|Hitem:12450:0|h[Juju]|h" end
function GetContainerItemCooldown()
    if initial then initial = false else p.targetIsDead = true end
    return 0, 0, 1
end
function UseContainerItem() calls = calls + 1 end
emit("BAG_UPDATE")
live, p.targetPercentHealth, p.stance, p.power = true, 60, 2458, 15
ctx.meleeCountLower, ctx.meleeCountUpper = 1, 1
local row, stopped = run()
assert(row.candidateAction == "item.juju_flurry" and p.targetIsDead)
assert(not stopped and not row.submittedAction and calls == 0 and row.receipt == "rejected")
""")

    def test_live_death_wish_dreadnaught_rage_threshold(self):
        for pieces, rage in ((1, 9), (1, 10), (2, 0), (2, 9), (2, 10)):
            with self.subTest(pieces=pieces, rage=rage):
                _runtime_probe(f"""
local pieces, allowed = {pieces}, {_lua(pieces >= 2 or rage >= 10)}
local link = GetInventoryItemLink
function GetInventoryItemLink(unit, slot)
    if slot == 9 then return "|Hitem:47264:0|h[gear]|h" end
    if slot == 11 and pieces == 2 then return "|Hitem:47269:0|h[gear]|h" end
    return link(unit, slot)
end
function Cat2.GetSpellCooldown(name)
    if name == "Death Wish" then return 0 end
    return 8
end
live, p.power, p.stance, p.targetClassification = true, {rage}, 2458, "elite"
p.targetMaxHealth, p.targetHealth = 196682, 98341
local row, stopped = traced()
assert(frozen.dreadnaughtPieceCount == pieces and frozen.dreadnaughtPieceCountKnown)
assert((row.candidateAction == "warrior.death_wish") == allowed)
assert(brain.ValidateLiveAction(frozen, ctx, "warrior.death_wish") == allowed)
assert((row.submittedAction == "warrior.death_wish") == allowed)
if allowed then assert(stopped and castCount == 1 and lastCast == "Death Wish") end
""")

    def test_loadout_costs_talents_and_calibration_per_epoch(self):
        _runtime_probe("""
trace.Stop()
local ids={55113,47275,55108,0,55513,55357,47273,47274,47264,21581,47269,23038,23570,55131,55515,55127,0,55510,5976}
local scanned = {}
function GetInventoryItemLink(unit, slot)
    scanned[slot] = true
    if ids[slot] > 0 then return "|Hitem:" .. ids[slot] .. ":0|h[gear]|h" end
end
p.power, p.stance, p.targetClassification = 22, 2458, "elite"
p.targetMaxHealth, p.targetHealth = 196682, 98341
function Cat2.GetSpellCooldown(name)
    if name == "Death Wish" or name == "Recklessness" then return 8 end
    return 0
end
local s = snapshot()
for i = 1, 19 do assert(scanned[i]) end
assert(s.brotherhoodPieceCount == 3 and s.dreadnaughtPieceCount == 2)
assert(s.whirlwindCost == 20 and s.heroicStrikeCost == 7 and s.cleaveCost == 20)
for _, key in ipairs({"brotherhoodPieceCount","dreadnaughtPieceCount","whirlwindCost","heroicStrikeCost","cleaveCost"}) do
    assert(s[key .. "Known"] and s.fieldMeta[key].known and s.fieldMeta[key].source)
end
local d = ctrl.Resolve(s,ctrl.NewMemory(),{})
assert(d.optionVariant == "O3_WW_FIRST" and d.action == "warrior.whirlwind")
local rank = 0
function Cat2.IsTalentLearned(tab, index)
    if tab == 1 and index == 1 then return rank end
    if tab == 2 and index == 13 then return 2 end
end
assert(snapshot().heroicStrikeCost == 10 and snapshot().executeCost == 10)
rank = 2
assert(snapshot().heroicStrikeCost == 8)
ids[7], ids[19] = 47261, 47273
emit("PLAYER_EQUIPMENT_CHANGED", 7)
assert(not brain.ValidateDecisionState(s, ctx))
s = snapshot()
assert(s.brotherhoodPieceCount == 2 and s.dreadnaughtPieceCount == 3)
assert(s.whirlwindCost == 25 and s.heroicStrikeCost == 13)
ctx.whirlwindCost, ctx.heroicStrikeCost, ctx.sweepingCost, ctx.v30Active = 21, 8, nil, true
s = snapshot()
assert(s.whirlwindCost == 21 and s.heroicStrikeCost == 8 and s.sweepingCost == 30)
assert(s.fieldMeta.whirlwindCost.source == "context" and s.fieldMeta.heroicStrikeCost.source == "context")
BrainOfCatCharacterDB.sweepingStrikesCost = 20
assert(snapshot().sweepingCost == 20 and snapshot().fieldMeta.sweepingCost.source == "BrainOfCatCharacterDB")
ctx.sweepingCost = 30
assert(snapshot().sweepingCost == 30)
""")

    def test_encounter_wave_and_target_clocks_and_trinket_gate(self):
        _runtime_probe("""
trace.Stop()
p.power, p.stance, p.targetClassification = 65, 2457, "worldboss"
ctx.meleeCountLower, ctx.meleeCountUpper, ctx.waveIndex = 1, 1, 0
emit("PLAYER_REGEN_DISABLED")
emit("PLAYER_TARGET_CHANGED")
local boss = p.targetGUID
local epoch = snapshot().encounterEpoch
now = now + 45
assert(snapshot().waveAgeMs == 45000)
p.targetGUID, p.targetClassification = "add", "elite"
emit("PLAYER_TARGET_CHANGED")
assert(snapshot().targetCombatAgeMs == 0)
now, p.targetGUID, p.targetClassification = now + 1, boss, "worldboss"
emit("PLAYER_TARGET_CHANGED")
now = now + 1
local s, d = snapshot(), run()
assert(s.targetCombatAgeMs == 1000 and s.waveAgeMs == 47000 and s.encounterAgeMs == 47000)
assert(d.macroMode == "DELEGATE" and d.candidateAction == "warrior.death_wish")
local previous = GetInventoryItemLink
function GetInventoryItemLink(unit, slot)
    if slot == 13 then return "|Hitem:23570:0|h[trinket]|h" end
    return previous(unit, slot)
end
function GetInventoryItemCooldown() return 0, 0, 1 end
now = now + 2
assert(snapshot().targetCombatAgeMs == 3000 and run().candidateAction == "warrior.death_wish")
now = now + 0.001
assert(run().candidateAction == "trinket.13")
ctx.waveIndex = 1
s = snapshot()
assert(s.waveAgeMs == 0 and s.encounterAgeMs == 49001 and s.targetCombatAgeMs == 3001)
assert(run().candidateAction == "warrior.berserker_stance")
emit("PLAYER_REGEN_ENABLED")
emit("PLAYER_REGEN_DISABLED")
s = snapshot()
assert(s.waveAgeMs == 0 and s.encounterAgeMs == 0 and s.encounterEpoch > epoch)
""")

    def test_universal_opener_matches_native_and_latches_per_wave(self):
        from o2o_dps.sim_bridge import AvailableAction
        from o2o_dps.track_a_macro_v2 import MacroControllerV2, UNIVERSAL_TRACK_A_V2
        from o2o_dps.track_a_native_capabilities_v1 import NATIVE_ACTION_REFS, TrackAStateV1

        native = MacroControllerV2(UNIVERSAL_TRACK_A_V2)
        native.begin_wave("trash", 0, 0)
        actions = tuple(AvailableAction(i, NATIVE_ACTION_REFS[key], key, True, 0, False)
                        for i, key in enumerate((BERSERKER, POTION, BR)))
        observed = TrackAStateV1(actions=actions, rage=35, now_ms=1000, wave_age_ms=1000, stance="battle")
        self.assertEqual(native.stance_action(observed), BERSERKER)
        for resource in ("bloodrage", "mighty_rage_potion"):
            self.assertEqual(native.propose(observed, None, resource).mode, "HOLD")
        s = snapshot(meleeCountLower=1, meleeCountUpper=1, stance=2457, rage=35,
                     combatAgeMs=47000, waveAgeMs=1000, waveAgeMsKnown=True, waveIndex=0,
                     actionReady={POTION: True, BERSERKER: True}, bloodrageCooldown=0)
        t = Trace()
        d = t.resolve(s)
        self.assertEqual((d["macroMode"], d["action"], d["baseAction"]), ("USE", BERSERKER, POTION))
        self.assertEqual(set(d["resourceMask"]), {"bloodrage", "mighty_rage_potion"})
        t.commit()
        for wave, expected in ((0, POTION), (1, BERSERKER)):
            d = t.resolve(dict(s, nowMs=5050, waveIndex=wave, targetEpoch=2, targetCombatAgeMs=0))
            self.assertEqual(d["action"], expected)
            t.commit(False)
        t.check()
        for boss, age, expected in ((False, 1500, BERSERKER), (False, 1501, POTION),
                                    (True, 9999, BERSERKER), (True, 10000, POTION)):
            t = Trace()
            d = t.resolve(dict(s, waveAgeMs=age, targetIsConfirmedBoss=boss, targetIsCatBossLike=boss))
            self.assertEqual(d["action"], expected)
            t.check()
        for invalid in (dict(meleeCountUpperKnown=False), dict(slamRemainingMs=1000),
                        dict(actionReady={POTION: True, BERSERKER: False})):
            t = Trace()
            d = t.resolve(dict(s, **invalid))
            self.assertNotIn(d["action"], (BERSERKER, POTION, BR))
            t.check()

    def test_late_trash_pack_windows_and_opt_in_save_long(self):
        from o2o_dps.track_a_macro_v2 import LONG, ROUTE_BURST

        s = snapshot(stance=2458, rage=35, sweepingStrikesCooldown=9, whirlwindCooldown=9,
                     meleeCountLower=3, meleeCountUpper=3, deathWishCooldown=0, waveAgeMsKnown=True,
                     waveAgeMs=5001, waveTtkMs=5000, waveTtkMsKnown=True)
        for boss, age, mode in ((False, 5001, "USE"), (True, 5000, "USE"), (True, 5001, "DELEGATE")):
            t = Trace()
            d = t.resolve(dict(s, targetIsConfirmedBoss=boss, targetIsCatBossLike=boss, waveAgeMs=age))
            self.assertEqual((d["action"], d["macroMode"]), (DW, mode))
            t.check()
        for ttl, known, grant, hold in ((0, True, True, False), (1, True, True, True),
                                        (5000, True, True, True), (5001, True, True, False),
                                        (3000, False, True, False), (3000, True, False, False)):
            t = Trace()
            d = t.resolve(dict(s, waveTtkMs=ttl, waveTtkMsKnown=known), {"declaredRoute": {"hasNextWave": grant}})
            self.assertEqual(d["macroMode"], "HOLD" if hold else "USE")
            self.assertEqual(set(d["resourceMask"]), set(ROUTE_BURST) if hold else set())
            t.check()
        # Both late R1-B decisions still permit Sweeping or its stance preparation.
        for stance, rage, gcd, expected in ((2457, 25, 1, SS), (2458, 50.19, 0.75, BATTLE)):
            t = Trace()
            d = t.resolve(dict(s, stance=stance, rage=rage, gcd=gcd, sweepingStrikesCooldown=0),
                          {"hasNextWave": True})
            self.assertEqual((d["action"], set(d["resourceMask"])), (expected, set(ROUTE_BURST)))
            t.check()
        trash = dict(s, meleeCountLower=2, meleeCountUpper=2, actionReady={POTION: True})
        for permission in ({"declaredRoute": {"routeMode": "save_long_for_boss"}},
                           {"routeMode": "save_long_for_boss"}):
            t = Trace()
            self.assertEqual(t.resolve(trash)["action"], POTION)
            t.commit(False)
            d = t.resolve(trash, permission)
            self.assertEqual((d["macroMode"], set(d["resourceMask"])), ("HOLD", set(LONG)))
            self.assertNotIn(d["action"], (POTION, DW))
            if d["action"]:
                t.commit(False)
            d = t.resolve(dict(trash, nowMs=5500, targetIsConfirmedBoss=True), permission)
            self.assertEqual((d["macroMode"], d["action"]), ("USE", DW))
            t.check()

    def test_exact_shipped_lua_b2_replay_smoke(self):
        from scripts import verify_phase3_lua_b2_replay as b2

        self.assertEqual(GENERATED.read_bytes(), compile_policy(SPEC).encode())
        pair = b2.replay_pair("S4", b2.B2, None, LUA)
        b2.validate_archive([pair])
        self.assertEqual(pair["gate1"], "PASS")
        lanes = pair["lanes"]
        self.assertEqual(set(lanes), set(b2.LANES))
        for native, shipped in ((b2.PY, b2.LUA), (b2.PY_ONE, b2.LUA_ONE)):
            self.assertEqual(lanes[native]["action_sha256"], lanes[shipped]["action_sha256"])
            self.assertEqual(lanes[native]["dps"], lanes[shipped]["dps"])
        for lane in (b2.PY_ONE, b2.LUA_ONE):
            self.assertEqual(lanes[lane]["max_submissions_per_press"], 1)
        self.assertGreater(lanes[b2.PY]["max_submissions_per_press"], 1)
        self.assertTrue(pair["comparisons"]["lua_pacing"]["action_mismatches"])

    def test_live_item_receipts_stock_and_same_press_telemetry(self):
        _runtime_probe(MOCK.with_name("track_a_phase3_receipts.lua").read_text(encoding="utf-8"))

    def test_live_provisional_juju_yields_to_rejection(self):
        for rejection in (
            'assert(ctrl.OnReceipt(row.proposalId, row.submittedAction, false, "deny_test"))',
            'emit("SPELL_FAILED_SELF", 16322, 2)',
            'emit("SPELL_CAST_EVENT", 0, 16322)',
        ):
            with self.subTest(rejection=rejection):
                _item_probe(f"""
local row, t = first(12450, "item.juju_flurry")
now = t + 0.05
cast(16322, 12450)
now = t + 0.10
{rejection}
local result = press(t + 0.20)
assert(result.resolvedProposalId == row.proposalId and result.resolvedStatus == "rejected")
assert(count == 3 and start == 0 and duration == 0 and lastMemory.macroStock.juju_flurry == 3)
assert(not ctrl.OnReceipt(row.proposalId, row.submittedAction, true))
-- An immediate retry must still accept a matching failure.
assert(result.proposalId ~= row.proposalId and result.submittedAction == row.submittedAction)
now = t + 0.25
emit("SPELL_FAILED_SELF", 16322, 2)
cast(16322, 12450)
local retry = press(t + 0.4)
assert(retry.resolvedProposalId == result.proposalId and retry.resolvedStatus == "rejected")
assert(lastMemory.macroStock.juju_flurry == 3)
""")

    def test_live_synchronous_juju_initiation_stays_pending_until_rejection(self):
        _item_probe("""
local use = UseContainerItem
function UseContainerItem(bag, index)
    use(bag, index)
    cast(16322, 12450)
end
local row, t = first(12450, "item.juju_flurry")
waiting(row, t + 0.075)
now = t + 0.10
assert(ctrl.OnReceipt(row.proposalId, row.submittedAction, false, "deny_test"))
local result = press(t + 0.20)
assert(result.resolvedProposalId == row.proposalId and result.resolvedStatus == "rejected")
assert(result.rejectionReason == "deny_test" and lastMemory.macroStock.juju_flurry == 3)
""")

    def test_live_item_failure_requires_matching_spell_across_presses(self):
        for item, action, spell in ((12450, "item.juju_flurry", 16322), (13442, POTION, 17528),
                                    (10646, "item.goblin_sapper_charge", 13241), (23570, "trinket.13", 29602)):
            with self.subTest(action=action):
                _item_probe(f"""
local row, t = first({item}, "{action}")
now = t + 0.05
cast({spell})
assert(not ctrl.OnReceipt(row.proposalId, "warrior.slam", false, "wrong_action"))
assert(not ctrl.OnReceipt(row.proposalId .. "-stale", row.submittedAction, false, "wrong_id"))
emit("SPELL_FAILED_SELF", 28777, 2)
arg5 = 23041
emit("SPELL_CAST_EVENT", 0, {spell})
arg5 = nil
waiting(row, t + 0.075)
now = t + 0.10
emit("SPELL_FAILED_SELF", {spell}, 2)
local result = press(t + 0.20)
assert(result.resolvedProposalId == row.proposalId and result.resolvedStatus == "rejected")
assert(lastMemory.trinketLockUntilMs == 0)
for resource, stock in pairs(ctrl.NewMemory().macroStock) do
    assert(lastMemory.macroStock[resource] == stock)
end
""")

    def test_observation_stream_and_card(self):
        body = MOCK.read_text(encoding="utf-8")
        _validate(body)
        _run(body)
        runtime = (ADDON / "Runtime.lua").read_text(encoding="utf-8")
        start = runtime.index("function brain.RecordDecision(")
        self.assertLess(runtime.index("RecordContinuousDecision(", start),
                        runtime.index("CoalesceLatestPendingShadowPress(", start))
        for token in ("actionBarCacheMismatchCount", "actionBarCacheGeneration", "brain.OnSlamCastEvent",
                      "brain.GetTrackFingerprint", "brain.ExportContinuousShadowStream", "brain.CopyState"):
            self.assertIn(token, runtime)


class TrackAShadowDiskTests(unittest.TestCase):
    def _capture(self, body):
        """Use the addon's encoder and parse exactly what the CustomData reader returns."""
        text = _runtime_probe(r"""
dofile(addon .. "TimerCalibrationDebug.lua")
local filename, lines, chat = "BrainOfCatTrackAShadowStream.jsonl", {}, {}
local disk = assert(io.tmpfile())
local badWrite, readName
function WriteCustomFile(name, payload, mode)
    if name ~= filename or mode ~= "a" or string.sub(payload, -1) ~= "\n"
        or string.find(payload, "\n") ~= string.len(payload) then badWrite = true end
    assert(disk:write(payload))
    table.insert(lines, payload)
end
function ReadCustomFile(name)
    readName = name
    assert(disk:seek("set", 0))
    return disk:read("*a")
end
function DEFAULT_CHAT_FRAME:AddMessage(text) table.insert(chat, text) end
local stream, status = brain.ContinuousShadowStream, brain.GetContinuousShadowStreamStatus
local function press(track)
    return brain.RecordContinuousShadowEvent({track=track, sessionId="test", decisionId="d" .. (stream.seq + 1)})
end
assert(stream.capacity == 4096 and status().capacity == 4096 and status().seq == 0)
assert(status().fileName == filename and status().pendingFlushCount == 0)
emit("PLAYER_REGEN_DISABLED")
local start = now
""" + body + """
local raw = brain.ReadTrackAShadowStream()
disk:close()
assert(readName == filename and not badWrite and raw == table.concat(lines))
io.write(raw)
""", fresh_stream=True)
        documents = [json.loads(line) for line in text.splitlines()]
        self.assertTrue(documents)
        for doc in documents:
            self.assertEqual(doc["schema"], "brainofcat_track_a_shadow_stream/v1")
            self.assertEqual(doc["schemaVersion"], 1)
            self.assertEqual(doc["fileName"], "BrainOfCatTrackAShadowStream.jsonl")
            if doc["kind"] == "flush_checkpoint":
                continue
            self.assertIn(doc["kind"], ("track_a_shadow_decision", "track_a_shadow_confirmed"))
            self.assertEqual(doc["row"]["track"], "track_a")
            for key in ("sessionId", "encounterId", "encounterStartedAt", "seq", "decisionId",
                        "openerTruncated", "droppedRecordCount", "encounterDroppedCount"):
                self.assertEqual(doc[key], doc["row"][key])
        return documents

    def test_segment_flush_waits_for_same_press_gcd_loss_replay(self):
        documents = self._capture("""
beforePolicy = function()
    assert(not card.Execute(ctx, {}))
    local seq = stream.seq
    assert(stream.entries[seq].candidateAction == "warrior.sweeping_strikes")
    if seq == 64 then SlashCmdList.BOCTRACKA("flush") end
    if math.mod(seq, 64) == 0 then
        assert(status().lastExportedSeq == seq - 1 and status().pendingFlushCount == 1)
    end
    p.gcd = nil
end
for i = 1, 600 do
    now = start + (i - 1) / 20
    assert(Cat2.ExecuteConfiguration("brain"))
    p.gcd = 0
    local row = stream.entries[i]
    assert(stream.seq == i and not row.expertTraceOpen and row.outcome == "DELEGATE")
    assert(not row.candidateAction and not row.proposalId)
    assert(row.delegateReason == "missing_or_stale_observation")
end
emit("PLAYER_REGEN_ENABLED")
SlashCmdList.BOCTRACKA("flush")
emit("PLAYER_LOGOUT")
assert(status().exportedCount == 600 and status().pendingFlushCount == 0)
""")
        rows = [d["row"] for d in documents if d["kind"] == "track_a_shadow_decision"]
        self.assertEqual([r["seq"] for r in rows], list(range(1, 601)))
        self.assertEqual(len({r["decisionId"] for r in rows}), 600)
        segments = [(d["firstSeq"], d["lastSeq"], d["exportedThisFlush"]) for d in documents
                    if d["kind"] == "flush_checkpoint" and d["reason"] == "segment"]
        self.assertEqual(segments, [(end - 63, end, 64) for end in range(64, 601, 64)])
        for row in rows:
            self.assertEqual((row["outcome"], row["delegateReason"], row["candidateAction"], row["proposalId"]),
                             ("DELEGATE", "missing_or_stale_observation", False, False), row["seq"])

    def test_boc_run_completed_fury_quota_only_suppresses_track_b_tracing(self):
        documents = self._capture("""
trace.Stop()
Cat2.CurrentExecutionContext, Cat2.PlayerInformation = nil, ctx.playerInformation
dofile(addon .. "../../Cat2/Core/ConfigurationRunner.lua")
dofile(addon .. "../../Cat2/Cards/Warrior/Bloodrage.lua")
dofile(addon .. "Cat2ZeroConfigBridge.lua")
function UnitClass() return "Warrior", "WARRIOR" end
function Cat2.EnsureConfigurationDataLoaded() end
function Cat2.SaveConfigurationData() error("unexpected save") end
Cat2.UI = {ApplyImportedConfiguration=function() error("unexpected import") end}
card.enabled, card.optionValues = 1, {liveMode=false}
Cat2.RuntimeConfigurations = {profileOrder={"dw", "twohand"}, activeProfileId="dw", profiles={
    dw={id="dw", name="BrainOfCat Shadow", steps={card, registry.warrior_bloodrage}},
    twohand={id="twohand", name="BrainOfCat TrackA Shadow", steps={card, registry.warrior_bloodrage}},
}}
function Cat2.ResolveStepOption(step, key) return step.optionSchema[1].default end
function Cat2.TargetDistance() return true end
function Cat2.SpellReady(name) return not dw and name == "血性狂暴" end
function CastSpellByName(name)
    assert(name == "血性狂暴")
    brain.ObserveCalibrationRecord({event="SPELL_CAST_EVENT", time=now, spellID=2687, castSucceeded=true})
end
p.meleeCountLower, p.meleeCountUpper = 2, 2
brain.SetShadowTelemetryStatus(true)
local quota = {schemaVersion=4, count=12, target=12, completed=true, lastDecisionId="fury"}
BrainOfCatCharacterDB.shadowSmokeV2 = quota
local run = SlashCmdList.BRAINOFCATCAT2BRIDGE
dw = true
run("run")
assert(stream.entries[1].track == "track_b" and not trace.enabled and BrainOfCat.Cat2Bridge.ProfileId == "dw")
dw, now = false, now + 0.05
run("run")
assert(stream.entries[2].track == "track_a" and trace.enabled and BrainOfCat.Cat2Bridge.CausalTraceOwned)
local entry = logs[table.getn(logs)]
now = now + 0.013
assert(brain.ObserveCalibrationRecord({event="SPELL_GO_SELF", time=now, spellID=2687}) == entry.decisionId)
assert(entry.profileId == "twohand" and entry.shadowSample.trackAExportEligible)
assert(BrainOfCatCharacterDB.trackAShadowExportV1.count == 1)
emit("PLAYER_LOGOUT")
assert(BrainOfCatCharacterDB.shadowSmokeV2 == quota and quota.count == 12 and quota.target == 12)
assert(quota.completed and quota.lastDecisionId == "fury")
""")
        decision, = [d for d in documents if d["kind"] == "track_a_shadow_decision"]
        confirmed, = [d["row"] for d in documents if d["kind"] == "track_a_shadow_confirmed"]
        self.assertEqual((confirmed["seq"], confirmed["decisionId"]), (2, decision["decisionId"]))
        sink, = confirmed["expertActual"]["sinkActions"]
        self.assertEqual(sink["decisionId"], decision["decisionId"])
        self.assertEqual(confirmed["expertActual"]["materializedSpellID"], 2687)
        outcome = confirmed["observedActualOutcome"]
        self.assertTrue(outcome["causalValidated"] and outcome["serverGoCount"] == 1)
        self.assertEqual(outcome["actions"][0]["generation"], sink["generation"])

    def test_pre_eviction_flush_preserves_opener_on_wrap_and_shrink(self):
        documents = self._capture("""
stream.capacity = 4
local append, firstOnWrite = WriteCustomFile
function WriteCustomFile(name, payload, mode)
    if not firstOnWrite then firstOnWrite = brain.ExportContinuousShadowStream()[1].seq end
    append(name, payload, mode)
end
for i = 1, 4 do press("track_a") end
assert(status().pendingFlushCount == 4 and not firstOnWrite)
press("track_a")
local s = status()
assert(firstOnWrite == 1 and s.lastExportedSeq == 4 and s.pendingFlushCount == 1)
assert(s.capacity == 4 and s.count == 4 and s.encounterSeqStart == 1)
assert(s.openerTruncated and s.encounterDroppedCount == 1 and s.droppedRecordCount == 1)
for i = 6, 8 do press("track_a") end
stream.capacity = 2
press("track_a")
assert(status().encounterDroppedCount == 7 and status().lastExportedSeq == 8)
emit("PLAYER_REGEN_ENABLED")
now = start + 12
emit("PLAYER_REGEN_DISABLED")
press("track_a")
local nextPull = status()
assert(nextPull.encounterId == s.encounterId + 1 and nextPull.encounterStartedAt == now)
assert(nextPull.encounterSeqStart == 10 and nextPull.droppedRecordCount == 8)
assert(not nextPull.openerTruncated and nextPull.encounterDroppedCount == 0)
emit("PLAYER_LOGOUT")
assert(status().lastExportedSeq == 10 and status().pendingFlushCount == 0)
""")
        rows = [d for d in documents if d["kind"] == "track_a_shadow_decision"]
        self.assertEqual([d["seq"] for d in rows], list(range(1, 11)))
        self.assertEqual([d["openerTruncated"] for d in rows], [False] * 4 + [True] * 5 + [False])
        self.assertEqual(rows[8]["encounterDroppedCount"], 7)
        self.assertEqual(documents[-1]["reason"], "player_logout")

    def test_pre_eviction_write_failure_retries_opener_before_surviving_rows(self):
        documents = self._capture("""
stream.capacity = 2
local append = WriteCustomFile
function WriteCustomFile() return false, "disk busy" end
press("track_a")
press("track_b")
press("track_a")
assert(status().lastExportError == "disk busy" and status().lastExportedSeq == 0)
assert(status().openerTruncated and status().pendingFlushCount == 2)
WriteCustomFile = append
emit("PLAYER_REGEN_ENABLED")
assert(status().exportedCount == 2 and status().pendingFlushCount == 0 and not status().lastExportError)
emit("PLAYER_LOGOUT")
""")
        self.assertEqual([d["seq"] for d in documents if d["kind"] != "flush_checkpoint"], [1, 3])
        self.assertEqual((documents[-1]["firstSeq"], documents[-1]["lastSeq"]), (1, 3))

    def test_thirty_seconds_at_twenty_hz_confirmed_after_segment_and_repeated_flushes(self):
        documents = self._capture("""
trace.Stop()
dofile(addon .. "Cat2ZeroConfigBridge.lua")
local quota = {schemaVersion=4, count=5, target=12, lastDecisionId="fury"}
BrainOfCatCharacterDB.shadowSmokeV2 = quota
brain.SetShadowTelemetryStatus(true)
local index, exportReason
BrainOfCat.CalibrationLogger = {ExportStaticProfile=function(reason)
    exportReason = reason
    error("optional logger failure")
end}
function CastSpellByName(name)
    brain.ObserveCalibrationRecord({event="SPELL_CAST_EVENT", time=now, spellID=12292,
        castSucceeded=true, castType=1})
end
function Cat2.ExecuteConfiguration()
    assert(not live and not card.Execute(ctx, {}))
    if index == 63 then assert(not card.Execute(ctx, {})) end  -- replay must retain the row's encounter
    if index == 64 then CastSpellByName("Sweeping Strikes") end
    return true, 1, 0, false, {}
end
trace.Start()
assert(SLASH_BOCTRACKA1 == "/boctracka")
for i = 1, 600 do
    now, index = start + (i-1) / 20, i
    assert(Cat2.ExecuteConfiguration("brain"))
    if i == 63 then assert(table.getn(lines) == 0 and status().pendingFlushCount == 63) end
    if i == 64 then
        local entry = logs[table.getn(logs)]
        assert(status().lastExportedSeq == 64 and entry.shadowSample.status == "bound")
        now = now + 0.01
        assert(brain.ObserveCalibrationRecord({event="SPELL_GO_SELF", spellID=12292, time=now}) == entry.decisionId)
        assert(entry.shadowSample.trackAExportEligible)
        local ok, count = brain.FlushTrackAShadowStream("confirmation_only", false)
        assert(ok and count == 0)
    elseif i == 580 then
        assert(status().exportedCount == 576 and status().pendingFlushCount == 4)
        SlashCmdList.BOCTRACKA("flush")
        assert(exportReason == "manual_slash" and status().lastExportedSeq == 580)
        assert(string.find(table.concat(chat), "flushed=4") and string.find(table.concat(chat), "openerTruncated=false"))
    end
end
now = start + 30
assert(status().pendingFlushCount == 20)
emit("PLAYER_REGEN_ENABLED")
local s = status()
assert(s.exportedCount == 600 and s.lastExportedSeq == 600 and s.pendingFlushCount == 0)
assert(s.encounterStartedAt == start and s.encounterSeqStart == 1 and not s.openerTruncated)
assert(BrainOfCatCharacterDB.shadowSmokeV2 == quota and quota.count == 5 and quota.lastDecisionId == "fury")
chat = {}
SlashCmdList.BOCTRACKA("status")
for _, token in ipairs({"capacity=4096", "rows=600", "seq=600", "droppedRecordCount=0", "openerTruncated=false",
        "exportedCount=600", "lastExportedSeq=600", filename, "lastExportError="}) do
    assert(string.find(table.concat(chat), token, 1, true), token)
end
SlashCmdList.BOCTRACKA("flush")
local ok, count = brain.FlushTrackAShadowStream("repeat", false)
assert(ok and count == 0)
""")
        rows = [d for d in documents if d["kind"] == "track_a_shadow_decision"]
        self.assertEqual([d["seq"] for d in rows], list(range(1, 601)))
        self.assertEqual(len({d["sessionId"] for d in documents}), 1)
        self.assertEqual(len({(d["encounterId"], d["encounterStartedAt"]) for d in documents}), 1)
        self.assertTrue(all(d["openerTruncated"] is False for d in documents))
        self.assertTrue(all(d["droppedRecordCount"] == d["encounterDroppedCount"] == 0 for d in rows))
        checkpoints = [(d["reason"], d["exportedThisFlush"], d["totalExported"], d["firstSeq"], d["lastSeq"])
                       for d in documents if d["kind"] == "flush_checkpoint" and d["exportedThisFlush"]]
        self.assertIn(("manual_slash", 4, 580, 577, 580), checkpoints)
        self.assertIn(("combat_end", 20, 600, 581, 600), checkpoints)
        confirmed, = [d for d in documents if d["kind"] == "track_a_shadow_confirmed"]
        self.assertEqual((confirmed["seq"], confirmed["decisionId"]), (64, rows[63]["decisionId"]))
        sink, = confirmed["row"]["expertActual"]["sinkActions"]
        outcome = confirmed["row"]["observedActualOutcome"]
        self.assertTrue(outcome["causalValidated"] and outcome["serverGoCount"] == 1)
        self.assertEqual(sink["decisionId"], confirmed["decisionId"])
        self.assertEqual(outcome["actions"][0]["decisionId"], confirmed["decisionId"])

    def test_track_b_and_unknown_decisions_never_enter_track_a_file(self):
        documents = self._capture("""
function Cat2.GetTalentSummary()
    if dw then return 17, 34, 0 end
    return 31, 20, 0
end
for i = 1, 64 do
    now, dw = now + 0.05, i <= 32
    local row = traced()
    assert(row.track == (dw and "track_b" or "unknown"))
end
press("unknown_track")
emit("PLAYER_REGEN_ENABLED")
assert(status().pendingFlushCount == 0 and table.getn(lines) == 0)
emit("PLAYER_REGEN_DISABLED")
press("track_a")
press("unknown_track")
press("track_b")
assert(status().pendingFlushCount == 1)
emit("PLAYER_LOGOUT")
assert(status().exportedCount == 1 and status().lastExportedSeq == 66)
""")
        self.assertEqual([d["seq"] for d in documents if d["kind"] != "flush_checkpoint"], [66])

    def test_no_nampower_or_encoder_leaves_shadow_running_and_cursor_unchanged(self):
        _runtime_probe("""
emit("PLAYER_REGEN_DISABLED")
brain.ContinuousShadowStream.capacity = 4
for i = 1, 70 do
    local row, stopped = traced()
    assert(row.track == "track_a" and row.seq == i and not stopped and castCount == 0)
end
emit("PLAYER_REGEN_ENABLED")
local raw, readError = brain.ReadTrackAShadowStream()
assert(raw == nil and readError)
for i = 1, 2 do
    local ok, reason = brain.FlushTrackAShadowStream("unavailable", false)
    local s = brain.GetContinuousShadowStreamStatus()
    assert(ok == false and reason and s.lastExportError == reason)
    assert(s.lastExportedSeq == 0 and s.exportedCount == 0 and s.openerTruncated)
    function WriteCustomFile() error("no encoder") end
end
""", fresh_stream=True)

    def test_partial_write_and_encoding_failures_retry_only_pending_decisions(self):
        documents = self._capture("""
for i = 1, 3 do press("track_a") end
local append, read, debug, huge = WriteCustomFile, ReadCustomFile, BrainOfCat.TimerCalibrationDebug, math.huge
function ReadCustomFile() error("read failure") end
local raw, reason = brain.ReadTrackAShadowStream()
assert(raw == nil and reason)
ReadCustomFile = read
function WriteCustomFile(name, payload, mode)
    if table.getn(lines) == 1 then error("disk full") end
    append(name, payload, mode)
end
local ok, err = brain.FlushTrackAShadowStream("partial", false)
assert(math.huge == huge and not ok and err and status().lastExportedSeq == 1 and status().pendingFlushCount == 2)
local encode = debug.JsonEncode
WriteCustomFile, debug.JsonEncode = append, function() error("encode failure") end
ok, err = brain.FlushTrackAShadowStream("encode", false)
assert(math.huge == huge and not ok and err and status().lastExportedSeq == 1 and status().lastExportError == err)
debug.JsonEncode = encode
local success, count = brain.FlushTrackAShadowStream("retry", false)
assert(math.huge == huge and success and count == 2 and status().exportedCount == 3 and not status().lastExportError)
""")
        self.assertEqual([d["seq"] for d in documents if d["kind"] != "flush_checkpoint"], [1, 2, 3])


class CatProfileParity(unittest.TestCase):
    def test_pinned_cat_native_priorities(self):
        """Compare to real Phase 2 legal action rows, including trinket identities."""
        from random import Random

        from o2o_dps.cat_warrior_evil_policy_v1 import choose_cat_warrior_evil_action
        from o2o_dps.sim_bridge import AvailableAction
        from o2o_dps.track_a_lua_compiler_v1 import _cat
        from o2o_dps.track_a_native_capabilities_v1 import (
            NATIVE_ACTION_LANES, NATIVE_ACTION_REFS, TRINKET_ACTIVATION_MAP, TrackAStateV1,
        )
        from o2o_dps.track_a_phase1_control_v1 import profile_for

        profile = profile_for("cat")
        rng = Random(31003)
        equipped = {13: 21670, 14: 22954}
        refs = {k: v for k, v in NATIVE_ACTION_REFS.items() if k.startswith("warrior.")}
        refs.update({f"trinket.{k}": TRINKET_ACTIVATION_MAP[v] for k, v in equipped.items()})
        for k in ("item.juju_flurry", "item.mighty_rage_potion", "item.goblin_sapper_charge"):
            refs[k] = NATIVE_ACTION_REFS[k]
        queues = {"KEEP": None, "CLEAVE": "warrior.cleave", "HEROIC_STRIKE": "warrior.heroic_strike"}
        for i in range(500):
            stance = rng.choice((2457, 2458))
            queue = rng.choice(tuple(queues))
            melee = rng.choice((1, 2))
            cds = {"warrior.whirlwind": rng.choice((0, 1399, 1400, 1499, 1500)),
                   "warrior.sweeping_strikes": rng.choice((0, 30000))}
            state = TrackAStateV1(
                equipped=equipped, in_combat=bool(i % 3), combat_age_ms=rng.choice((3000, 3001)),
                stance="battle" if stance == 2457 else "berserker", rage=rng.randrange(101),
                nearby_count=melee, melee_count=melee, distance_yards=rng.choice((5, 5, 6)),
                queue=queues[queue], queue_active=bool(i % 2), target_hp_pct=rng.choice((19, 20, 80)),
                classification=rng.choice(("ELITE", "WORLDBOSS")), sweeping_strikes_cost=rng.choice((20, 30)),
                mh_swing_remaining_ms=rng.choice((899, 900, 1800, 1801, 2000)),
                slam_remaining_ms=rng.choice((0, 0, 0, 250)), gcd_remaining_ms=rng.choice((0, 0, 500)),
                buffs=frozenset(rng.sample(("warrior.flurry", "warrior.battle_shout",
                                           "warrior.sweeping_strikes"), k=rng.randrange(3))),
                actions=tuple(AvailableAction(j, ref, key, rng.random() < .35, cds.get(key, 0),
                                              NATIVE_ACTION_LANES.get(key) == "gcd")
                              for j, (key, ref) in enumerate(refs.items())),
            )
            snap = dict(
                inCombat=state.in_combat, combatAgeMs=state.combat_age_ms, combatAgeMsKnown=True,
                stance=stance, rage=state.rage, meleeCountLower=melee, meleeCountUpper=melee,
                targetMeleeRange=state.distance_yards <= 5, targetMeleeRangeKnown=True,
                queuedSwing=queue, queueActive=state.queue_active, targetPercentHealth=state.target_hp_pct,
                targetIsCatBossLike=state.cat_is_boss, slamRemainingMs=state.slam_remaining_ms,
                mainHandSwingRemaining=state.mh_swing_remaining_ms / 1000, mainHandSwingRemainingKnown=True,
                whirlwindCooldown=cds["warrior.whirlwind"] / 1000,
                sweepingStrikesCooldown=cds["warrior.sweeping_strikes"] / 1000, sweepingStrikesCooldownKnown=True,
                sweepingActive="warrior.sweeping_strikes" in state.buffs, sweepingActiveKnown=True,
                battleShoutActive="warrior.battle_shout" in state.buffs, battleShoutActiveKnown=True,
                flurryActive="warrior.flurry" in state.buffs, flurryActiveKnown=True,
            )
            self.assertEqual(_cat(snap, state.ready, state.sweeping_strikes_cost, lambda _: False),
                             choose_cat_warrior_evil_action(state, profile), i)


class ResidualRuntimeTests(unittest.TestCase):
    _track_a_invalidations = (
        "ctx.playerInformation.temporary = nil", "p.initialized = false", "p.powerType = 0",
        "p.gcd = nil", "p.gcd = -1", "p.power = nil", "p.power = -1",
        "p.targetHealth = nil", "p.targetHealth = -1", "p.targetPercentHealth = nil",
        "p.targetPercentHealth = -1", "p.targetPercentHealth = 101",
        "p.lastRefreshTime = now - 0.51", "p.lastRefreshTime = now + 1",
        *(f"{source}.{field}Known = false" for source in ("p", "ctx")
          for field in ("gcd", "rage", "targetHealth", "targetPercentHealth")),
    )

    def test_track_a_live_blocks_observation_loss_after_capture(self):
        for change in self._track_a_invalidations:
            with self.subTest(change=change):
                _runtime_probe("""
live = true
beforePolicy = function()
    assert(frozen.track == "track_a" and frozen.gcdKnown and frozen.rageKnown)
    assert(frozen.targetHealthKnown and frozen.targetPercentHealthKnown)
    """ + change + """
end
local row, stopped = traced()
local entry = logs[table.getn(logs)]
assert(not stopped and not row.submittedAction and castCount == 0)
assert(row.delegateReason == "missing_or_stale_observation" and not row.proposalId)
assert(not entry.activePolicy.executionRequested and table.getn(entry.expertActual.sinkActions) == 0)
assert(entry.shadowSample.status == "ineligible")
""")

    def test_track_a_shadow_revokes_pending_on_observation_loss_after_capture(self):
        for change in self._track_a_invalidations:
            with self.subTest(change=change):
                _runtime_probe("""
trace.Stop()
dofile(addon .. "Cat2ZeroConfigBridge.lua")
brain.SetShadowTelemetryStatus(true)
function CastSpellByName(name)
    assert(name == "Sweeping Strikes")
    brain.ObserveCalibrationRecord({event="SPELL_CAST_EVENT", time=now, spellID=12292,
        castSucceeded=true, castType=1})
    brain.ObserveCalibrationRecord({event="SPELL_GO_SELF", time=now, spellID=12292})
end
local pending
function Cat2.ExecuteConfiguration()
    assert(not card.Execute(ctx, {}))
    pending = logs[table.getn(logs)]
    assert(pending.state.track == "track_a" and pending.shadowSample.status == "pending")
    if beforePolicy then
        beforePolicy()
        assert(not card.Execute(ctx, {}))
    end
    CastSpellByName("Sweeping Strikes")
    return true, 1, 0, false, {}
end
trace.Start()
traced()
assert(pending.shadowSample.trackAExportEligible and BrainOfCatCharacterDB.trackAShadowExportV1.count == 1)
now = now + 0.05
beforePolicy = function() """ + change + """ end
local row = traced()
assert(row.decisionId == pending.decisionId and pending == logs[table.getn(logs)])
assert(pending.observedActualOutcome.causalValidated and BrainOfCatCharacterDB.trackAShadowExportV1.count == 1)
assert(row.delegateReason == "missing_or_stale_observation" and not row.proposalId)
assert(pending.shadowSample.status == "ineligible" and not pending.candidateShadow.proposalAvailable)
assert(not pending.shadowSample.trackAExportEligible and not BrainOfCat.Cat2Bridge.IsTrackAShadowExportEligible(pending))
""")

    def test_shadow_revalidates_bloodrage_without_card_replay(self):
        for track in ("track_a", "track_b"):
            with self.subTest(track=track):
                _runtime_probe(_INSTALLED_CAST + """
local track = """ + _lua(track) + """
trace.Stop()
dw, Cat2.CurrentExecutionContext = track == "track_b", nil
dofile(addon .. "../../Cat2/Core/ConfigurationRunner.lua")
dofile(addon .. "../../Cat2/Cards/Warrior/Bloodrage.lua")
dofile(addon .. "Cat2ZeroConfigBridge.lua")
local bridge, quota = BrainOfCat.Cat2Bridge, {schemaVersion=4, count=5, target=12}
BrainOfCatCharacterDB.shadowSmokeV2 = quota
local exports, confirmed = 0, 0
BrainOfCat.ShadowPairExport = {Record=function() exports = exports + 1 return true end}
brain.SetShadowTelemetryStatus(true)
Cat2.RuntimeConfigurations = {profileOrder={"test"}, profiles={test={
    name="test", steps={card, registry.warrior_bloodrage}}}}
function Cat2.ResolveStepOption(step, key) return step.optionSchema[1].default end
function Cat2.TargetDistance() return true end
function Cat2.SpellReady(name) return name == "血性狂暴" end
p.meleeCountLower, p.meleeCountUpper = 2, 2
p.initialized, p.lastRefreshTime = true, now
local flags = {"gcdKnown", "powerKnown", "rageKnown", "targetHealthKnown", "targetPercentHealthKnown"}
for _, flag in ipairs(flags) do p[flag] = true end
local original, cast, execute = brain.CopyState(p), Cat2.Cast, card.Execute
local entry, invalidate, phase, armedContext
function card.Execute(context, step)
    armedContext = context
    for _, flag in ipairs(flags) do context[flag] = true end
    return execute(context, step)
end
function Cat2.Cast(name)
    entry = logs[table.getn(logs)]
    assert(entry.state.track == track and entry.state.targetHealthKnown)
    assert(entry.shadowSample.status == "pending" and name == "血性狂暴")
    if phase == "submission" or phase == "transient" then invalidate() end
    cast(name)
    if phase == "finalize" then invalidate() end
end
function CastSpellByName(name)
    assert(name == "血性狂暴")
    if phase == "submission" or phase == "transient" then
        assert(entry.shadowSample.status == "invalidated")
        -- Loss at the sink is terminal even if observations recover immediately.
        if phase == "transient" then Cat2.PlayerInformation.temporary = brain.CopyState(original) end
    end
    brain.ObserveCalibrationRecord({event="SPELL_CAST_EVENT", time=now, spellID=2687, castSucceeded=true})
    if phase ~= "delayed" then
        brain.ObserveCalibrationRecord({event="SPELL_GO_SELF", time=now, spellID=2687})
    end
end
trace.Start()
local function check(stage, change, label)
    p = brain.CopyState(original)
    Cat2.PlayerInformation.temporary = p
    phase, invalidate, entry = stage, change, nil
    local ok, total, failed = Cat2.ExecuteConfiguration("test")
    assert(ok and total == 2 and failed == 0 and entry, label)
    if stage == "delayed" then
        assert(entry.shadowSample.status == "bound")
        if change then invalidate()
        else
            now = now + 0.6
            p.lastRefreshTime = now
        end
        brain.ObserveCalibrationRecord({event="SPELL_GO_SELF", time=now, spellID=2687})
    end
    assert(entry.observedActualOutcome.causalValidated and not entry.expertTraceOpen, label)
    local sample, counter = entry.shadowSample, BrainOfCatCharacterDB.trackAShadowExportV1
    if change then
        assert(sample.status == "invalidated" and not sample.materialized, label)
        assert(not sample.trackAExportEligible and not sample.counted and not bridge.OnActualActionMaterialized(entry))
        assert((not counter or counter.count == 0) and exports == 0 and quota.count == 5, label)
    else
        confirmed = confirmed + 1
        assert(sample.status == "confirmed" and sample.materialized)
        if dw then assert(exports == confirmed and quota.count == 5 + confirmed and not counter)
        else assert(counter.count == confirmed and exports == 0 and quota.count == 5) end
    end
end
for _, key in ipairs({"gcd", "power", "targetHealth", "targetPercentHealth", "initialized", "lastRefreshTime"}) do
    check("submission", function() p[key] = nil end, key)
end
for _, flag in ipairs(flags) do
    check("submission", function() p[flag] = nil end, flag)
    check("submission", function() p[flag] = false end, flag)
    check("submission", function() Cat2.CurrentExecutionContext[flag] = nil end, flag)
    check("finalize", function() Cat2.CurrentExecutionContext[flag] = false end, flag)
end
check("transient", function() p.power = nil end, "temporary loss")
check("submission", function() p.initialized = false end, "uninitialized")
check("submission", function() p.lastRefreshTime = now - 0.51 end, "stale")
check("submission", function() armedContext.playerInformation = nil end, "missing player information")
check("finalize", function() p.power = nil end, "trace finalization")
check("delayed", function() p.gcd = nil end, "delayed GO")
check("delayed", function() armedContext.powerKnown = false end, "delayed context loss")
check("valid")
check("delayed")
""")

    def test_dw_execute_requires_verified_melee_in_shadow_and_live(self):
        _runtime_probe(_INSTALLED_CAST + """
dw, p.power, p.gcd, p.targetPercentHealth = true, 15, 0, 10
local function check(distance, known, allowed)
    p.targetMeleeRangeKnown = known
    UnitXP = nil
    if distance then function UnitXP() return distance end end
    for _, mode in ipairs({false, true}) do
        live = mode
        local count = castCount
        local row, stopped = traced()
        local record = logs[table.getn(logs)]
        assert(row.track == "track_b")
        if allowed then
            assert(record.candidateShadow.proposal.gcd[1] == "warrior_execute")
            assert(record.activePolicy.proposal.gcd[1] == "warrior_execute")
            assert(stopped == live and castCount == count + (live and 1 or 0))
            if live then assert(lastCast == "斩杀") end
        else
            assert(frozen.actionReady["warrior.execute"] == false)
            assert(not brain.PrepareInactiveFuryShadow(frozen, ctx))
            assert(not brain.Propose("fury_warrior_rule_baseline_v1", frozen, ctx))
            assert(not record.candidateShadow.proposalAvailable and not record.activePolicy.proposalAvailable)
            assert(record.shadowSample.status == "ineligible" and not stopped and castCount == count)
        end
    end
end
check(4, true, false)
check(4, false, false)
check(0, false, false)
check(nil, nil, false)
check(0, true, true)
""")

    def test_dw_trace_reservation_disarmed_on_live_observation_loss(self):
        _runtime_probe(_INSTALLED_CAST + """
dw, p.power, p.gcd, p.targetPercentHealth = true, 15, 0, 10
local original, range = brain.CopyState(p), UnitXP
for _, change in ipairs({
    function() p.gcd = nil end,
    function() p.targetHealth = nil end,
    function() p.targetPercentHealth = nil end,
    function() p.targetPercentHealth, p.targetHealth = nil, nil end,
    function() p.targetPercentHealthKnown = false end,
    function() p.gcdKnown = false end,
    function() p.gcd, p.targetPercentHealth, p.targetHealth = nil, nil, nil end,
    function() p.lastRefreshTime = now - 9 end,
    function() p.targetMeleeRangeKnown = false end,
    function() UnitXP = nil end,
    function() UnitXP = function() return 4 end end,
}) do
    for _, mode in ipairs({false, true}) do
        live = mode
        p, UnitXP = brain.CopyState(original), range
        ctx.playerInformation.temporary = p
        beforePolicy = function()
            local reserved = trace.currentEntry.shadowReservation
            assert(reserved.candidateProposal.gcd[1] == "warrior_execute")
            change()
            assert(not brain.PrepareInactiveFuryShadow(frozen, ctx))
            assert(not brain.Propose("fury_warrior_rule_baseline_v1", frozen, ctx))
        end
        local row, stopped = traced()
        local record = logs[table.getn(logs)]
        assert(not row.candidateAction and not row.submittedAction and not stopped and castCount == 0)
        assert(not record.activePolicy.proposalAvailable and not record.candidateShadow.proposalAvailable)
        assert(record.shadowSample.status == "ineligible")
    end
end
""")

    def test_unknown_track_cannot_export_fury_or_consume_quota(self):
        _runtime_probe("""
trace.Stop()
dofile(addon .. "Cat2ZeroConfigBridge.lua")
local quota = {schemaVersion=4, count=5, target=12}
BrainOfCatCharacterDB.shadowSmokeV2 = quota
local exports = 0
BrainOfCat.ShadowPairExport = {Record=function() exports = exports + 1 return true end}
brain.SetShadowTelemetryStatus(true)
function Cat2.GetTalentSummary()
    if dw then return 17, 34, 0 end
    return 31, 20, 0
end
function CastSpellByName()
    brain.ObserveCalibrationRecord({event="SPELL_CAST_EVENT", time=now, spellID=12292,
        castSucceeded=true, castType=1})
end
function Cat2.ExecuteConfiguration()
    card.Execute(ctx, {})
    CastSpellByName("Sweeping Strikes")
    return true, 1, 0, true, {}
end
trace.Start()
for i = 1, 3 do
    now, dw = now + 0.1, i == 3
    local row = traced()
    local entry = logs[table.getn(logs)]
    assert(brain.ObserveCalibrationRecord({event="SPELL_GO_SELF", spellID=12292, time=now}) == row.decisionId)
    assert(entry.observedActualOutcome.causalValidated)
    if dw then
        assert(row.track == "track_b" and exports == 1 and quota.count == 6)
        local forged = brain.CopyState(entry)
        forged.state.track, forged.shadowSample.counted, quota.lastDecisionId = "unknown", false, nil
        assert(not BrainOfCat.Cat2Bridge.OnActualActionMaterialized(forged))
        assert(exports == 1 and quota.count == 6)
    else
        assert(row.track == "unknown" and entry.policyId == "unknown_track")
        assert(not brain.PrepareInactiveFuryShadow(frozen, ctx))
        assert(not entry.candidateShadow.proposalAvailable and entry.shadowSample.status == "ineligible")
        assert(exports == 0 and quota.count == 5)
    end
end
""")

    def test_live_physical_transition_during_trace_and_inside_submission(self):
        _runtime_probe(_INSTALLED_CAST + """
live = true
local executeCard = Cat2.ExecuteCardById
for _, atDispatch in ipairs({false, true}) do
    for _, sweep in ipairs({true, false}) do
        local distance = 0
        function UnitXP() return distance end
        function Cat2.GetSpellCooldown(name)
            if sweep and name == "Sweeping Strikes" then return 0 end
            return 9
        end
        p.targetPhysicalImmune = false
        p.power, p.stance, p.targetPercentHealth = 25, 2457, 60
        if not sweep then p.power, p.stance, p.targetPercentHealth = 15, 2458, 10 end
        ctx.actionReady["warrior.execute"] = true
        local function invalidate()
            if sweep then p.targetPhysicalImmune = true else distance = 4 end
        end
        beforePolicy = nil
        Cat2.ExecuteCardById = executeCard
        if atDispatch then
            function Cat2.ExecuteCardById(id, context)
                assert(id == (sweep and "warrior_o2o_sweeping_strikes" or "warrior_o2o_execute"))
                invalidate()
                return executeCard(id, context)
            end
        else
            beforePolicy = invalidate
        end
        local row, stopped = traced()
        assert(frozen.targetMeleeRange and not frozen.targetPhysicalImmune)
        assert((sweep and p.targetPhysicalImmune) or distance == 4)
        assert(not stopped and not row.submittedAction and castCount == 0)
        assert(row.outcome ~= "PENDING")
        now = now + 0.05
    end
end
""")

    def test_final_native_cast_rechecks_each_tracks_target(self):
        _runtime_probe(_INSTALLED_CAST + """
live, p.stance, p.power, p.targetPercentHealth = true, 2458, 15, 10
ctx.actionReady["warrior.execute"] = true
function Cat2.GetSpellCooldown() return 9 end
local original, distance = Cat2.Cast, 0
function UnitXP() return distance end
for _, dual in ipairs({true, false}) do
    dw = dual
    for _, immune in ipairs({false, true}) do
        p.targetPhysicalImmune, distance = false, 0
        function Cat2.Cast(spell)
            assert(spell == (dw and "斩杀" or "Execute"))
            if immune then p.targetPhysicalImmune = true else distance = 4 end
            original(spell)
        end
        local row, stopped = traced()
        assert(distance == 4 or p.targetPhysicalImmune)
        assert(not stopped and row.receipt == "rejected" and not row.submittedAction)
        local entry = logs[table.getn(logs)]
        assert(table.getn(entry.expertActual.sinkActions) == 0 and castCount == 0)
        assert(entry.shadowSample.status == "ineligible")
        now = now + 0.05
    end
end
""")

    def test_retarget_rejects_same_missing_or_immune_guid_without_pending(self):
        _runtime_probe("""
trace.Stop()
live, p.targetPhysicalImmune, ctx.physicalRetarget = true, true, "target:raid2target"
local guid, targets = p.targetGUID, 0
function UnitExists(unit)
    if unit == "target" then return true, p.targetGUID end
    assert(unit == "raid2target")
    return true, guid
end
function UnitCanAttack() return true end
function UnitIsDead() return false end
function TargetUnit(unit) assert(unit == "raid2target") targets = targets + 1 end
ctx.physicalImmuneByGUID = {immune=true, valid=false}
trace.Start()
for _, token in ipairs({p.targetGUID, "immune", "missing", "unverified"}) do
    guid = token
    if token == "missing" then guid = nil end
    for _, dt in ipairs({0, 0.05, 1.55}) do
        now = now + dt
        local row, stopped = traced()
        assert(not stopped and targets == 0 and not row.submittedAction)
        assert(row.receipt == "rejected" and row.outcome ~= "PENDING")
    end
end
guid, now = "valid", now + 0.05
local row, stopped = traced()
assert(stopped and targets == 1 and row.submittedAction == ctx.physicalRetarget)
""")

    _installed_scanner = """
local ordinary, missingBoth, secondaryMelee = nil, nil, 0
function UnitXP(command, player, unit, mode)
    if missingBoth and not mode then return nil end
    if unit == "second" then
        if not mode then return ordinary end
        if secondaryMelee == "error" then error("unavailable") end
        return secondaryMelee
    end
    return 0
end
function UnitExists(unit)
    if unit == "target" then return true, p.targetGUID end
    return true, unit
end
function UnitCanAttack() return true end
function UnitIsDead() return false end
dofile(addon .. "../../Cat2/Core/CatEvent.lua")
Cat2.SuperWoW, Cat2.PlayerInformation = true, ctx.playerInformation
function Cat2.GetMainHandTime() return 0.1 end
function Cat2.GetMainHandLeft() return 1 end
function Cat2.GetSpellCooldown() return 9 end
ctx.meleeCountLower, ctx.meleeCountUpper = nil, nil
p.stance, p.power, p.targetClassification = 2458, 20, "elite"
p.targetMaxHealth, p.targetHealth = 50000, 25000
local scan, near, total, visible, living = Cat2.ScanNearbyEnemies
function Cat2.ScanNearbyEnemies(range)
    near, total, visible, living = scan(range)
    return near, total, visible, living
end
"""

    def test_installed_nameplate_poll_gap_after_scanner_eviction(self):
        cases = ((None, False, False), (0, False, False), (0, False, True), (0, True, False))
        for distance, dies, fallback in cases:
            with self.subTest(distance=distance, dies=dies, fallback=fallback):
                _runtime_probe(_INSTALLED_CAST + self._installed_scanner + """
ordinary, live = """ + _lua(distance) + """, true
local dies = """ + _lua(dies) + """
-- Cat2's interaction-distance fallback can report only the primary even
-- when the runtime can read zero distance for both GUIDs.
if """ + _lua(fallback) + """ then
    Cat2.UnitXP = false
    function CheckInteractDistance(unit) return unit == p.targetGUID end
end
local update, plate, polls = frames[table.getn(frames)].update, {}, 0
function GetPlayerMapPosition() return 0, 0 end
function plate:GetObjectType() return "Button" end
function plate:GetName() return "second" end
WorldFrame = {}
function WorldFrame:GetNumChildren() polls = polls + 1 return 1 end
function WorldFrame:GetChildren() return plate end
function UnitIsDead(unit) return unit == "second" and dies and now >= 1120.05 end

-- CatEvent's OnUpdate first sees the plate at 1000.00, polls before the
-- 1120.00 eviction scan, then cannot reinsert the GUID until 1120.20.
for ms = 999850, 1120200, 50 do
    now, arg1 = ms / 1000, 0.05
    update()
    arg1 = nil
    if now >= 1119.90 then
        local row, stopped = traced()
        local dead = UnitIsDead("second")
        local present = now < 1120 or (now == 1120.20 and not dead)
        local count = present and Cat2.UnitXP and ordinary == 0 and 2 or 1
        assert(polls == 1 + math.floor((ms - 1000000) / 200), tostring(now))
        assert(near == count and total == ((present or now == 1120) and 2 or 1), tostring(now))
        assert(visible[p.targetGUID] and living[p.targetGUID] and (living.second == true) == present)
        assert(frozen.meleeCountLower == count, tostring(now))
        if dead then
            assert(frozen.meleeCountUpperKnown and frozen.meleeCountUpper == 1)
            if now == 1120.05 then assert(stopped and row.submittedAction == "warrior.slam") end
            assert(castCount == 1 and lastCast == "Slam")
        else
            assert(not frozen.meleeCountUpperKnown and not frozen.meleeCountUpper, tostring(now))
            if count == 1 then assert(row.outcome == "DELEGATE" and not stopped, tostring(now)) end
            assert(not row.submittedAction and castCount == 0, tostring(now))
        end
    end
end
""")

    def test_installed_scanner_cache_expiry_cannot_certify_live_slam(self):
        _runtime_probe(self._installed_scanner + """
-- PushObject does not refresh an existing GUID. At 120 s the scanner
-- counts that GUID in total but evicts it before building the living list.
live, now = true, 1000
Cat2.PushObject("second")
for _, time in ipairs({1119.90, 1119.95, 1120.00, 1120.05}) do
    now = time
    Cat2.PushObject("second")
    local row, stopped = traced()
    assert(near == 1 and total == 2 and visible[p.targetGUID] and living[p.targetGUID])
    assert((living.second == true) == (time ~= 1120), tostring(time))
    assert(frozen.meleeCountLower == 1 and not frozen.meleeCountUpperKnown
        and not frozen.meleeCountUpper, tostring(time))
    assert(row.outcome == "DELEGATE" and not stopped and not row.submittedAction and castCount == 0)
end
-- A living secondary outside the ordinary radius can still be in melee.
ordinary = 9
for i = 1, 3 do
    now, secondaryMelee = 1120.05 + i * 0.05, ({0, nil, "error"})[i]
    local row, stopped = traced()
    assert(near == 1 and total == 2 and living.second and not visible.second)
    assert(frozen.meleeCountLower == 1 and not frozen.meleeCountUpperKnown and not frozen.meleeCountUpper)
    assert(row.candidateAction ~= "warrior.slam" and not stopped and not row.submittedAction and castCount == 0)
end
-- Both distance modes now exclude the secondary.
now, secondaryMelee = 1120.25, 1
local row, stopped = traced()
assert(frozen.meleeCountLower == 1 and frozen.meleeCountUpperKnown and frozen.meleeCountUpper == 1)
assert(stopped and row.submittedAction == "warrior.slam" and castCount == 1)
""")

    def test_installed_scanner_eviction_with_partial_history(self):
        _runtime_probe(self._installed_scanner + """
-- The first observation is already truncated, with no GUID to recheck.
now = 1000
Cat2.PushObject("second")
now = 1120
assert(not snapshot().meleeCountUpperKnown and total == 2)
now = 1120.20
assert(not snapshot().meleeCountUpperKnown and total == 1)
ctx.meleeCountLower, ctx.meleeCountUpper = 1, 1
assert(snapshot().meleeCountUpper == 1)
ctx.meleeCountLower, ctx.meleeCountUpper = nil, nil
now = 1120.31
assert(snapshot().meleeCountUpper == 1)
""")
        _runtime_probe(self._installed_scanner + """
-- Another caller consumes the eviction. The runtime sees a pack followed
-- directly by 1/1, with no inconsistent total to start the timer.
now, ordinary = 1000, 0
Cat2.PushObject("second")
now = 1119.95
assert(snapshot().meleeCountLower == 2)
now = 1120
scan(7)
now, ordinary = 1120.05, 7
assert(not snapshot().meleeCountUpperKnown and total == 1)  -- still in melee
now, ordinary = 1120.15, nil
assert(not snapshot().meleeCountUpperKnown)
function UnitXP(command, player, unit, mode)
    if unit == "second" then return 7 end
    return 0
end
assert(snapshot().meleeCountUpper == 1)
""")

    def test_installed_scanner_missing_distance_does_not_certify_slam(self):
        _runtime_probe(self._installed_scanner + """
local single = traced()
assert(single.optionVariant == "O2" and single.candidateAction == "warrior.slam" and frozen.meleeCountUpper == 1)
Cat2.PushObject("second")
local near, total, visible, all = Cat2.ScanNearbyEnemies(7)
assert(near == 1 and total == 2 and not visible.second and all.second and all[p.targetGUID])
local uncertain = traced()
assert(frozen.meleeCountLower >= 1 and not frozen.meleeCountUpperKnown)
assert(not frozen.meleeCountUpper and uncertain.candidateAction ~= "warrior.slam")
ctx.meleeCountLower, ctx.meleeCountUpper, missingBoth = 1, 1, true
local missing = traced()
assert(frozen.nearbyEnemies == 0 and not frozen.meleeCountUpperKnown)
assert(missing.candidateAction ~= "warrior.slam")
ctx.meleeCountLower, ctx.meleeCountUpper, missingBoth = nil, nil, false
ordinary = 0
local pack = traced()
assert(frozen.meleeCountLower == 2 and not frozen.meleeCountUpperKnown)
assert(pack.candidateAction ~= "warrior.slam")
""")

    def test_partial_talent_tabs_and_summary_do_not_discard_contradictions(self):
        _runtime_probe("""
local tabs
function GetTalentTabInfo(tab) return "talents", nil, tabs[tab] end
for _, dual in ipairs({false, true}) do
    dw = dual
    local arms, fury = dw and 17 or 21, dw and 34 or 30
    local track = dw and "track_b" or "track_a"
    for _, evidence in ipairs({{31, nil, 0}, {31, 20, 0}, {nil, 22, 0}, {nil, nil, 1},
        {arms, 52}, {fury=20}, "31/unknown/0"}) do
        tabs = {}
        ctx.playerInformation.basic.talentSummary = evidence
        assert(snapshot().track == "unknown")
        ctx.playerInformation.basic.talentSummary = nil
        if type(evidence) == "table" and not evidence.fury then
            tabs = evidence
            assert(snapshot().track == "unknown")
            function Cat2.GetTalentSummary() return arms, fury, 0 end
            assert(snapshot().track == "unknown")
            Cat2.GetTalentSummary = nil
        end
    end
    tabs = {arms, nil, 0}
    assert(snapshot().track == track and not snapshot().talentAllocationKnown)
    tabs = {arms, fury, 0}
    assert(snapshot().track == track and snapshot().talentAllocationKnown)
end
""")

    def test_save_long_uses_visible_boss_indexes_even_when_target_is_an_add(self):
        from o2o_dps.sim_bridge import AvailableAction
        from o2o_dps.track_a_macro_v2 import MacroControllerV2
        from o2o_dps.track_a_native_capabilities_v1 import NATIVE_ACTION_REFS, TrackAStateV1

        native = MacroControllerV2("SAVE_LONG_FOR_BOSS")
        native.begin_wave("pull", 0, 0)
        action = AvailableAction(0, NATIVE_ACTION_REFS[DW], DW, True, 0, True)
        for hp, bosses, expected in ((350000, (), "HOLD"), (100000, (1,), "USE"), (100000, (0,), "USE")):
            confirmed = 0 in bosses
            observed = TrackAStateV1(actions=(action,), rage=35, now_ms=5000, melee_count=2, nearby_count=2,
                                     classification="WORLDBOSS" if confirmed else "ELITE",
                                     target_max_hp=hp, boss_indexes=bosses)
            self.assertEqual(native.propose(observed, None, "death_wish").mode, expected)
            s = snapshot(stance=2458, rage=35, sweepingStrikesCooldown=9, whirlwindCooldown=9,
                         deathWishCooldown=0, actionReady={}, targetMaxHealth=hp,
                         targetIsCatBossLike=observed.cat_is_boss, targetIsConfirmedBoss=confirmed,
                         activeBossPresent=bool(bosses), activeBossPresentKnown=not confirmed)
            t = Trace()
            d = t.resolve(s, {"declaredRoute": {"routeMode": "save_long_for_boss"}})
            self.assertEqual((d["macroMode"], d["action"]), (expected, DW if expected == "USE" else False))
            t.check()

    def test_universal_visible_boss_prevents_late_trash_hold_but_limits_pack_window(self):
        from types import SimpleNamespace
        from o2o_dps.sim_bridge import AvailableAction
        from o2o_dps.track_a_macro_v2 import MacroControllerV2, UNIVERSAL_TRACK_A_V2
        from o2o_dps.track_a_native_capabilities_v1 import NATIVE_ACTION_REFS, TrackAStateV1

        juju = "item.juju_flurry"
        native = MacroControllerV2(UNIVERSAL_TRACK_A_V2)
        native.begin_wave("pull", 0, 0, has_next_wave=True)
        action = AvailableAction(0, NATIVE_ACTION_REFS[juju], juju, True, 0, False)
        memory = SimpleNamespace(wave_ttk_ms=4000)
        for bosses, age, expected in (((1,), 4000, "USE"), ((1,), 5001, "DELEGATE"), ((), 4000, "HOLD")):
            observed = TrackAStateV1(actions=(action,), rage=35, now_ms=age, wave_age_ms=age,
                                     melee_count=3, nearby_count=3, boss_indexes=bosses)
            self.assertEqual(native.propose(observed, memory, "juju_flurry").mode, expected)
            s = snapshot(nowMs=age, stance=2458, rage=35, sweepingStrikesCooldown=9, whirlwindCooldown=9,
                         meleeCountLower=3, meleeCountUpper=3, actionReady={juju: True},
                         activeBossPresent=bool(bosses), activeBossPresentKnown=True,
                         waveAgeMs=age, waveAgeMsKnown=True, waveTtkMs=4000, waveTtkMsKnown=True)
            t = Trace()
            d = t.resolve(s, {"hasNextWave": True})
            self.assertEqual(d["macroMode"], expected)
            self.assertEqual("juju_flurry" in d["resourceMask"], expected == "HOLD")
            if expected == "USE":
                self.assertEqual(d["action"], juju)
            t.check()


def _hud_probe(body):
    """Exercise the installed Cat2 import, serializer and runner with the real Shadow card."""
    return _runtime_probe(_COMPARE + r"""
trace.Stop()
ctx.sweepingCost, Cat2.CurrentExecutionContext, Cat2.PlayerInformation = nil, nil, ctx.playerInformation
p.meleeCountLower, p.meleeCountUpper = 2, 2
function Cat2.GetTalentSummary()
    if dw then return 17, 34, 0 end
    return 21, 30, 0
end
function UnitClass() return "Warrior", "WARRIOR" end
function Cat2.TargetDistance() return true end
local castReady = true
function Cat2.SpellReady(name) return castReady and name == "血性狂暴" end
function CastSpellByName(name)
    assert(name == "血性狂暴")
    brain.ObserveCalibrationRecord({event="SPELL_CAST_EVENT", time=now, spellID=2687, castSucceeded=true})
end
Cat2.UI, Cat2.CardRegistry.Cards = {}, {card}
for _, file in ipairs({"Core/CardRegistry", "Core/Persistence", "Cards/Warrior/Slam", "Cards/Warrior/Bloodthirst",
                       "Cards/Warrior/Bloodrage", "UI/FlowEditor", "Core/ConfigurationRunner"}) do
    dofile(addon .. "../../Cat2/" .. file .. ".lua")
end
Cat2.UI.RestoreMinimizedWindow = nil
dofile(addon .. "TimerCalibrationDebug.lua")
BrainOfCat.TimerCalibrationDebug.Frame:UnregisterEvent("PLAYER_LOGIN")
dofile(addon .. "Cat2ZeroConfigBridge.lua")
brain.SetShadowTelemetryStatus(true)
local bridge, db = BrainOfCat.Cat2Bridge, BrainOfCatCharacterDB
local stream, filename = brain.ContinuousShadowStream, "BrainOfCatTrackAShadowStream.jsonl"
local boc, track = SlashCmdList.BRAINOFCATCAT2BRIDGE, SlashCmdList.BOCTRACKA
local dedicated, legacy = "BrainOfCat TrackA Shadow", "BrainOfCat Shadow"
local quota = {schemaVersion=4, count=12, target=12, completed=true, lastDecisionId="fury"}
db.shadowSmokeV2 = quota
local source = {id=1, name="我的双手狂暴", steps={
    {id="warrior_slam", enabled=0, minimizedVisible=1, optionValues={minimumSwingTime=2.5}},
    {id="warrior_bloodrage", enabled=1, minimizedVisible=0, optionValues={maximumRage=42}},
}}
local function shadow(id, name)
    return {id=id, name=name, steps={
        {id=card.id, enabled=1, minimizedVisible=1, optionValues={liveMode=false}}, source.steps[2]}}
end
local chat, lines, reads, saves, imports, ran, macro = {}, {}, 0, 0, 0
function DEFAULT_CHAT_FRAME:AddMessage(text) table.insert(chat, text) end
function WriteCustomFile(name, row, mode)
    assert(name == filename and mode == "a")
    table.insert(lines, row)
end
function ReadCustomFile(name)
    assert(name == filename)
    reads = reads + 1
    return table.concat(lines)
end
function GetMacroInfo(i) if i == 1 and macro then return "BoC Brain", 1, macro end end
function CreateMacro(name, icon, body)
    assert(name == "BoC Brain" and not macro)
    macro = body
    return 1
end
local apply, save, execute = Cat2.UI.ApplyImportedConfiguration, Cat2.SaveConfigurationData, Cat2.ExecuteConfiguration
function Cat2.UI.ApplyImportedConfiguration(profile, overwrite)
    assert(overwrite == nil and profile.name == dedicated)
    imports = imports + 1
    return apply(profile, overwrite)
end
function Cat2.SaveConfigurationData(repo)
    assert(repo == Cat2.RuntimeConfigurations)
    saves = saves + 1
    return save(repo)
end
function Cat2.ExecuteConfiguration(name)
    ran = name
    return execute(name)
end
local function contains(text, token)
    assert(string.find(text, token, 1, true), token .. " missing in " .. text)
end
local function login(profiles, activeId)
    local ids = {}
    for i, profile in ipairs(profiles) do
        assert(i == profile.id)
        table.insert(ids, i)
    end
    save({profiles=profiles, profileOrder=ids, activeProfileId=activeId or 1, nextProfileId=table.getn(ids)+1})
    emit("PLAYER_LOGIN")
    assert(imports == 0 and saves == 0)
    return bridge.ProgressPanel, Cat2.RuntimeConfigurations
end
local function confirm()
    local entry = logs[table.getn(logs)]
    now = now + 0.013
    assert(brain.ObserveCalibrationRecord({event="SPELL_GO_SELF", time=now, spellID=2687}) == entry.decisionId)
    assert(entry.shadowSample.trackAExportEligible and not entry.shadowSample.counted)
    castReady = false
end
local function startDummy()
    local panel = login({source})
    boc("tracka")
    boc("macro")
    assert(macro == "/boc run")
    emit("PLAYER_REGEN_DISABLED")
    local start = now
    boc("run")
    assert(ran == dedicated and trace.enabled and stream.seq == 1)
    confirm()
    return panel, start
end
-- Keep the addon's real widget construction and capture its visible properties.
local frame = CreateFrame
UIParent = {}
function CreateFrame(kind, name)
    local f = frame()
    if name then _G[name] = f end
    for _, k in ipairs({"SetOwner", "SetFrameStrata", "SetWidth", "SetHeight", "SetPoint", "SetBackdrop",
            "SetBackdropColor", "SetJustifyH", "SetStatusBarTexture", "SetAllPoints", "SetTexture"}) do
        f[k] = function() end
    end
    function f:Show() self.visible = true end
    function f:CreateTexture() return CreateFrame() end
    function f:CreateFontString() return CreateFrame() end
    function f:SetText(text) self.text = text end
    function f:SetMinMaxValues(low, high) self.low, self.high = low, high end
    function f:SetValue(value) self.value = value end
    function f:SetStatusBarColor(r, g, b) self.color = {r, g, b} end
    return f
end
local function installPairExporter()
    math.huge = math.huge or 1 / 0
    quota.count, quota.completed = 5, false
    local writes, append = {}, WriteCustomFile
    function WriteCustomFile(name, row, mode)
        if name == "BrainOfCatShadowPairs.jsonl" then table.insert(writes, row)
        else append(name, row, mode) end
    end
    local logger = {}
    function logger.BeginShadowOutcomeSession()
        logger.shadowOutcomeSessionActive = true
        brain.SetShadowTelemetryStatus(true)
        return true
    end
    function logger.EndShadowOutcomeSession()
        logger.shadowOutcomeSessionActive = false
        return true
    end
    BrainOfCat.CalibrationLogger = logger
    brain.SetShadowTelemetryStatus(false)
    dofile(addon .. "ShadowPairExport.lua")
    return writes, logger
end
""" + body, fresh_stream=True)


class TrackAGuidedHudTests(unittest.TestCase):
    def test_delayed_login_observations_refresh_pending_hud_and_welcome_once(self):
        for event in ("PLAYER_ENTERING_WORLD", "UNIT_INVENTORY_CHANGED", "SPELLS_CHANGED", "CHARACTER_POINTS_CHANGED"):
            with self.subTest(event=event):
                _hud_probe("""
local readyEvent = """ + _lua(event) + """
dofile(addon .. "../../Cat2/Core/CatLib.lua")
local itemInfo, bookReady = GetItemInfo, false
function GetItemInfo() end
function GetSpellName(i) if bookReady and i == 1 then return "横扫攻击", "" end end
macro = "/boc run"
local panel = login({source, shadow(2, legacy)})
local function pending()
    assert(brain.GetTrackFingerprint().track == "unknown" and panel.visible and panel.progress.value == 0)
    contains(panel.header.text, "正在识别专精与武器")
    contains(panel.detail.text, "/boc status")
    assert(not string.find(panel.header.text .. panel.progressText.text .. panel.detail.text, "12/12", 1, true))
end
pending()
assert(not bridge.Run() and not ran)
if readyEvent == "UNIT_INVENTORY_CHANGED" then bookReady = true else GetItemInfo = itemInfo end
emit("PLAYER_ENTERING_WORLD")
pending()
GetItemInfo, bookReady = itemInfo, true
emit(readyEvent, "player")
assert(brain.GetTrackFingerprint().track == "track_a")
contains(panel.header.text, "阶段 1/4")
contains(panel.header.text, "/boc tracka")
GetItemInfo = nil
emit("UNIT_INVENTORY_CHANGED", "player")
pending()
GetItemInfo = itemInfo
emit("SPELLS_CHANGED")
emit("CHARACTER_POINTS_CHANGED")
contains(panel.header.text, "阶段 1/4")
local _, welcomes = string.gsub(table.concat(chat), "Track A 阶段 1/4", "")
assert(welcomes == 1 and imports == 0 and saves == 0 and not ran)
same(quota, {schemaVersion=4, count=12, target=12, completed=true, lastDecisionId="fury"}, "Fury quota")
""")

    def test_pending_login_defers_fury_export_until_track_b_resolves(self):
        for manual_refresh in (False, True):
            with self.subTest(manual_refresh=manual_refresh):
                _hud_probe("""
local writes, logger = installPairExporter()
local itemInfo = GetItemInfo
dw, GetItemInfo = true, nil
local panel = login({shadow(1, legacy)})
contains(panel.header.text, "正在识别专精与武器")
assert(table.getn(writes) == 0 and not logger.shadowOutcomeSessionActive)
GetItemInfo = itemInfo
if """ + _lua(manual_refresh) + """ then boc("status") end
emit("UNIT_INVENTORY_CHANGED", "player")
emit("SPELLS_CHANGED")
contains(panel.header.text, "阶段 1/3")
contains(panel.progressText.text, "5/12")
assert(table.getn(writes) == 1 and logger.shadowOutcomeSessionActive)
""")

    def test_incomplete_fury_export_session_stays_isolated_on_track_a_only(self):
        _hud_probe("""
local writes, logger = installPairExporter()
local panel, start = startDummy()
now = start + 30
boc("run")
assert(db.trackAShadowSmokeV1.completed and logger.shadowOutcomeSessionActive)
emit("PLAYER_LOGOUT")
assert(not logger.shadowOutcomeSessionActive and table.getn(writes) == 0)
same(db.shadowSmokeV2, {schemaVersion=4, count=5, target=12, completed=false, lastDecisionId="fury"}, "Fury")
""")
        _hud_probe("""
dw = true
local writes, logger = installPairExporter()
local panel = login({shadow(1, legacy)})
assert(logger.shadowOutcomeSessionActive and table.getn(writes) == 1)
contains(writes[1], "session_start")
contains(panel.header.text, "阶段 1/3")
contains(panel.progressText.text, "5/12")
emit("PLAYER_LOGOUT")
assert(not logger.shadowOutcomeSessionActive)
""")

    def test_login_clone_preserves_steps_and_original_and_guides_macro_and_costs(self):
        _hud_probe("""
assert(bridge.TrackAProfileName == dedicated and bridge.TrackASmokeTargetSeconds == 30)
-- Keep a disabled card and remove both stale Brain steps, including a Live one.
source.steps[1].enabled, source.steps[2].enabled = 1, 0
table.insert(source.steps, shadow(2, "copy").steps[1])
table.insert(source.steps, shadow(3, "copy").steps[1])
source.steps[4].optionValues.liveMode = true
local panel, repo = login({source})
assert(panel.visible and panel.progress.value == 0 and table.getn(chat) == 1)
contains(chat[1], "1/4")
contains(chat[1], "/boc tracka")
contains(chat[1], "/boctracka cost20")
contains(panel.header.text, "Track A 阶段 1/4")
contains(panel.header.text, "/boc tracka")
contains(panel.detail.text, source.name)
assert(not string.find(panel.progressText.text, "12/12", 1, true))
local original = repo.profiles[1]
boc("tracka")
assert(imports == 1 and saves == 1 and repo.activeProfileId == 2 and repo.profiles[1] == original)
same(Cat2CharacterDB.configurations.profiles[1], source, "unchanged saved source")
local cloned = repo.profiles[2]
assert(cloned.name == dedicated and table.getn(cloned.steps) == 3)
local expected = shadow(2, dedicated)
expected.steps[2], expected.steps[3] = source.steps[1], source.steps[2]
same(Cat2CharacterDB.configurations.profiles[2], expected, "saved clone")
for i = 1, 2 do
    assert(cloned.steps[i+1] ~= original.steps[i])
    assert(cloned.steps[i+1].optionValues ~= original.steps[i].optionValues)
end
contains(table.concat(chat), source.name)
contains(table.concat(chat), dedicated)
contains(panel.header.text, "阶段 2/4")
contains(panel.header.text, "/boc macro")
boc("tracka")
assert(imports == 1 and saves == 1 and repo.profiles[2] == cloned)
macro = "/say mine"
boc("macro")
assert(macro == "/say mine")
contains(panel.header.text, "阶段 2/4")
macro = nil
boc("macro")
assert(macro == "/boc run")
contains(panel.header.text, "阶段 3/4")
for _, cost in ipairs({20, 30}) do
    track("cost" .. cost)
    assert(db.sweepingStrikesCost == cost and snapshot().sweepingCost == cost)
    contains(chat[table.getn(chat)], "横扫耗怒已设为 " .. cost)
    contains(panel.detail.text, "横扫耗怒=" .. cost)
end
-- The only enabled downstream card is Slam, outside the DW list.
assert(bridge.Run() and ran == dedicated)
""")

    def test_clone_falls_back_in_profile_order_but_never_to_bridge_or_empty_profiles(self):
        _hud_probe("""
local empty = {id=1, name="配置1", steps={}}
local panel, repo = login({empty, shadow(2, legacy), {id=3, name="disabled", steps={source.steps[1]}}})
local ok, reason = bridge.CloneActiveCat2ForTrackA()
assert(not ok and reason == "no_source_cat2_profile" and saves == 0 and imports == 0)
contains(table.concat(chat), "Cat2 里还没有可用的 2H 狂暴配置")
repo.profiles[3].steps[1].enabled = 1
save(repo)
repo.activeProfileId = 2
assert(not bridge.CloneActiveCat2ForTrackA() and imports == 0 and saves == 0)
repo.activeProfileId = 1
boc("tracka")
assert(imports == 1 and saves == 1)
assert(repo.profiles[4].name == dedicated and repo.profiles[4].steps[2].id == "warrior_slam")
""")

    def test_run_prefers_dedicated_then_active_shadow_but_never_legacy(self):
        _hud_probe("""
local panel, repo = login({shadow(1, legacy), shadow(2, "我的2H"), shadow(3, dedicated)}, 2)
contains(chat[1], "2/4")
assert(bridge.Run() and ran == dedicated)
repo.profiles[3].name = "retired"
assert(bridge.Run() and ran == "我的2H")
repo.profiles[2].steps[2].enabled = 0
ran = nil
assert(not bridge.Run() and not ran)
repo.activeProfileId = 1
assert(not bridge.Run() and not ran)
assert(imports == 0 and saves == 0)
""")

    def test_existing_macro_and_fury_quota_do_not_admit_or_clone_legacy_profile(self):
        _hud_probe("""
macro = "/boc run"
local old = shadow(2, legacy)
table.insert(old.steps, {id="warrior_bloodthirst", enabled=1, minimizedVisible=1, optionValues={}})
-- Saved by an older bridge before smoke evidence was bound to a profile.
db.trackAShadowSmokeV1 = {schemaVersion=1, targetSeconds=30, completed=true, readBackVerified=true,
    elapsedSeconds=30, decisionRows=241, confirmedRows=1}
local panel, repo = login({source, old})
contains(chat[1], "1/4")
contains(panel.header.text, "阶段 1/4")
contains(panel.header.text, "/boc tracka")
contains(panel.detail.text, source.name)
boc("run")
assert(not ran and not trace.enabled and stream.seq == 0 and not db.trackAShadowSmokeV1.completed)
repo.activeProfileId = 2
boc("run")
boc("tracka")
assert(not ran and imports == 0 and saves == 0 and not repo.profiles[3])
contains(panel.header.text, "阶段 1/4")
repo.activeProfileId = 1
boc("tracka")
assert(imports == 1 and saves == 1 and repo.profiles[3].name == dedicated)
same(Cat2CharacterDB.configurations.profiles[2], old, "DW preserved")
contains(panel.header.text, "阶段 3/4")
assert(not db.trackAShadowSmokeV1.completed and not db.trackAShadowSmokeV1.readBackVerified)
assert(bridge.Run() and ran == dedicated and quota.completed and quota.count == 12)
""")

    def test_bloodthirst_disqualifies_even_renamed_shadow_and_disabled_card(self):
        _hud_probe("""
local profile = shadow(1, "我的2H")
table.insert(profile.steps, {id="warrior_bloodthirst", enabled=0, minimizedVisible=1, optionValues={}})
local panel, repo = login({profile})
contains(panel.header.text, "阶段 1/4")
assert(not bridge.Run() and not ran)
boc("tracka")
assert(imports == 0 and saves == 0)
repo.profiles[1].name = dedicated
assert(not bridge.Run() and not ran)
""")

    def test_new_dedicated_profile_cannot_reuse_user_profile_verified_pull(self):
        _hud_probe("""
macro = "/boc run"
local panel, repo = login({shadow(1, "我的2H")})
emit("PLAYER_REGEN_DISABLED")
boc("run")
confirm()
now = now + 30
boc("run")
local previous = db.trackAShadowSmokeV1
assert(previous.completed and previous.profileName == "我的2H" and previous.profileId == 1)
contains(panel.header.text, "阶段 4/4")
boc("tracka")
boc("run")
track("status")
contains(panel.header.text, "阶段 3/4")
assert(ran == dedicated and not db.trackAShadowSmokeV1.completed and reads == 1)
assert(not db.trackAShadowSmokeV1.readBackVerified)
""")

    def test_status_rechecks_the_selected_profile_before_reporting_a_pass(self):
        _hud_probe("""
macro = "/boc run"
local panel, repo = login({shadow(1, "双手一"), shadow(2, "双手二")})
emit("PLAYER_REGEN_DISABLED")
boc("run")
confirm()
now = now + 30
boc("run")
assert(db.trackAShadowSmokeV1.completed)
repo.activeProfileId = 2
track("status")
contains(chat[table.getn(chat)], "验收=待完成")
contains(panel.header.text, "阶段 3/4")
assert(not db.trackAShadowSmokeV1.completed and reads == 1)
""")

    def test_external_legacy_confirmation_cannot_verify_the_dedicated_profile(self):
        for pending in (False, True):
            with self.subTest(pending=pending):
                _hud_probe("""
macro = "/boc run"
local panel = login({shadow(1, legacy), shadow(2, dedicated)})
emit("PLAYER_REGEN_DISABLED")
trace.Start()
assert(Cat2.ExecuteConfiguration(legacy))
local itemInfo = GetItemInfo
if """ + _lua(pending) + """ then
    GetItemInfo = nil
    emit("UNIT_INVENTORY_CHANGED", "player")
end
confirm()
GetItemInfo = itemInfo
emit("UNIT_INVENTORY_CHANGED", "player")
now = now + 30
boc("run")
assert(ran == dedicated and stream.encounterConfirmedCount == 1 and reads == 0)
assert(not db.trackAShadowSmokeV1.completed)
contains(panel.header.text, "阶段 3/4")
""")

    def test_saved_completion_requires_matching_profile_id_and_name(self):
        for name, profile_id in (("BrainOfCat Shadow", 1), ("BrainOfCat TrackA Shadow", 2)):
            with self.subTest(name=name, profile_id=profile_id):
                _hud_probe("""
macro = "/boc run"
db.trackAShadowSmokeV1 = {schemaVersion=1, targetSeconds=30, completed=true, readBackVerified=true,
    elapsedSeconds=30, decisionRows=241, confirmedRows=1,
    profileName=""" + _lua(name) + ", profileId=" + str(profile_id) + """}
local panel = login({shadow(1, dedicated)})
contains(panel.header.text, "阶段 3/4")
assert(not db.trackAShadowSmokeV1.completed and not db.trackAShadowSmokeV1.readBackVerified)
""")

    def test_refuse_existing_live_shadow_without_overwrite_or_execution(self):
        _hud_probe("""
local unsafe = shadow(2, dedicated)
unsafe.steps[1].optionValues.liveMode = true
local panel, repo = login({source, unsafe})
local ok, reason = bridge.CloneActiveCat2ForTrackA()
assert(not ok and reason == "bridge_live_mode_refused")
assert(not bridge.Run() and not ran and imports == 0 and saves == 0)
same(Cat2CharacterDB.configurations.profiles[2], unsafe, "unchanged unsafe profile")
-- The runner resolves the first name in profileOrder. Never approve a later
-- safe profile if that name would actually execute a Live step.
repo.profiles[2].name = "same"
repo.profiles[3] = shadow(3, "same")
repo.activeProfileId = 3
table.insert(repo.profileOrder, 3)
assert(not bridge.Run() and not ran)
""")

    def test_clone_refuses_missing_third_party_card_without_touching_saved_profiles(self):
        _hud_probe("""
table.insert(source.steps, {id="third_party_warrior_card", enabled=1, minimizedVisible=1, optionValues={threshold=30}})
local profiles = {source, shadow(2, "备用")}
local panel, repo = login(profiles)
local saved = Cat2CharacterDB.configurations
local expected = {schemaVersion=1, profiles=profiles, profileOrder={1,2}, activeProfileId=1, nextProfileId=3}
same(saved, expected, "before clone")
local placeholder = repo.profiles[1].steps[3]
assert(placeholder.isMissing and placeholder.enabled == 0 and placeholder.minimizedVisible == 0)
boc("tracka")
contains(chat[table.getn(chat)], "缺失卡片")
local ok, reason = bridge.CloneActiveCat2ForTrackA()
assert(not ok and reason == "persisted_profile_has_missing_card_or_mismatch")
assert(imports == 0 and saves == 0 and repo.activeProfileId == 1 and not repo.profiles[3])
assert(Cat2CharacterDB.configurations == saved)
same(saved, expected, "after refusal")
""")

    def test_clone_checks_serialization_of_every_existing_profile(self):
        _hud_probe("""
local profiles = {source, shadow(2, "备用")}
local panel, repo = login(profiles)
local step = repo.profiles[2].steps[2]
for key, value in pairs({id="warrior_slam", enabled=0, minimizedVisible=1,
        optionValues={maximumRage=41}, isMissing=true}) do
    local original = step[key]
    step[key] = value
    local ok, reason = bridge.CloneActiveCat2ForTrackA()
    assert(not ok and reason == "persisted_profile_has_missing_card_or_mismatch", key)
    assert(imports == 0 and saves == 0 and not repo.profiles[3])
    same(Cat2CharacterDB.configurations.profiles, profiles, key)
    step[key] = original
end
""")

    def test_clone_rejects_altered_import_before_save_and_reports_save_failure(self):
        _hud_probe("""
local panel, repo = login({source})
local import = Cat2.UI.ApplyImportedConfiguration
function Cat2.UI.ApplyImportedConfiguration(profile, overwrite)
    assert(import(profile, overwrite))
    repo.profiles[repo.activeProfileId].steps[3].optionValues.maximumRage = 27
    return true
end
local ok, reason = bridge.CloneActiveCat2ForTrackA()
assert(not ok and reason and imports == 1 and saves == 0)
assert(not bridge.Run() and not ran)
same(Cat2CharacterDB.configurations.profiles[1], source, "source after altered import")
assert(not Cat2CharacterDB.configurations.profiles[2])
""")
        _hud_probe("""
login({source})
function Cat2.SaveConfigurationData(repo)
    saves = saves + 1
    return false
end
local ok, reason = bridge.CloneActiveCat2ForTrackA()
assert(not ok and reason == "cat2_public_save_failed" and imports == 1 and saves == 1)
assert(not bridge.Run() and not ran)
same(Cat2CharacterDB.configurations.profiles[1], source, "source after save failure")
assert(not Cat2CharacterDB.configurations.profiles[2])
""")

    def test_auto_verify_on_press_and_retain_evidence_until_reset(self):
        text = _hud_probe("""
BrainOfCat.ShadowCheckpoint = {SessionId="checkpoint-hud", OnDecisionState=function() end}
local panel, start = startDummy()
local bar = panel.progress
for i = 1, 599 do
    now = start + i / 20
    boc("run")
end
assert(bar.low == 0 and bar.high == 30 and bar.value == 29 and reads == 0)
same(bar.color, {0.22, 0.72, 0.86}, "in progress")
contains(panel.progressText.text, "木桩 29/30秒 · 落盘 576行 · 因果 1条 · 截断=否")
now = start + 30
boc("run")
local smoke = db.trackAShadowSmokeV1
assert(smoke.schemaVersion == 1 and smoke.targetSeconds == 30 and math.abs(smoke.elapsedSeconds - 30) < 0.001)
assert(smoke.completed and smoke.completedAt and smoke.completionAnnounced and smoke.readBackVerified)
assert(smoke.profileName == dedicated and smoke.profileId == 2)
assert(smoke.encounterId == stream.encounterId and not smoke.openerTruncated and not smoke.lastVerifyError)
assert(smoke.decisionRows == 601 and smoke.confirmedRows == 1 and reads == 1)
assert(stream.pendingFlushCount == 0 and table.getn(stream.confirmations) == 0)
contains(panel.header.text, "阶段 4/4")
contains(panel.header.text, "30秒木桩验收通过")
contains(panel.detail.text, filename)
contains(panel.progressText.text, "验收通过 · 落盘 601行 · 因果 1条 · 截断=否")
assert(bar.value == 30 and bar.high == 30)
same(bar.color, {0.18, 0.78, 0.42}, "complete")
emit("PLAYER_REGEN_ENABLED")
emit("PLAYER_REGEN_DISABLED")
boc("run")
assert(smoke.decisionRows == 601 and smoke.confirmedRows == 1 and reads == 1 and trace.enabled)
local _, announcements = string.gsub(table.concat(chat), "30秒木桩验收通过", "")
assert(announcements == 1)
assert(db.shadowSmokeV2 == quota)
same(quota, {schemaVersion=4, count=12, target=12, completed=true, lastDecisionId="fury"}, "Fury quota")
track("reset_smoke")
assert(not db.trackAShadowSmokeV1.completed and bar.value == 0)
contains(panel.header.text, "阶段 3/4")
io.write(table.concat(lines))
""")
        docs = [json.loads(line) for line in text.splitlines()]
        self.assertEqual({d["sessionId"] for d in docs}, {"checkpoint-hud"})
        self.assertEqual([d["seq"] for d in docs if d["kind"] == "track_a_shadow_decision"], list(range(1, 602)))
        confirmed, = [d for d in docs if d["kind"] == "track_a_shadow_confirmed"]
        self.assertEqual(confirmed["decisionId"], docs[0]["decisionId"])
        self.assertTrue(confirmed["row"]["observedActualOutcome"]["causalValidated"])
        self.assertEqual(docs[-1]["reason"], "dummy_smoke_verify")

    def test_final_confirmation_and_combat_exit_each_trigger_verification(self):
        _hud_probe("""
macro = "/boc run"
local panel = login({shadow(1, dedicated)})
contains(chat[1], "3/4")
emit("PLAYER_REGEN_DISABLED")
now = now + 29.99
boc("run")
assert(not db.trackAShadowSmokeV1.completed)
confirm()
assert(db.trackAShadowSmokeV1.completed and reads == 1)
contains(panel.header.text, "阶段 4/4")
""")
        _hud_probe("""
local panel, start = startDummy()
now = start + 30
emit("PLAYER_REGEN_ENABLED")
assert(db.trackAShadowSmokeV1.completed and reads == 1)
contains(panel.header.text, "阶段 4/4")
""")

    def test_timer_completes_between_presses_and_reset_requires_new_pull(self):
        _hud_probe("""
local panel, start = startDummy()
-- Dispatch the actual frame callbacks while the last /boc run is idle.
for tick = 1, 124 do
    now = start + tick / 4
    for _, f in ipairs(frames) do
        if f.update and f ~= BrainOfCat.TimerCalibrationDebug.Frame then
            this, arg1 = f, 0.25
            f.update()
            this, arg1 = nil, nil
        end
    end
    if tick < 120 then assert(reads == 0) end
    if tick == 116 then assert(panel.progress.value >= 28 and panel.progress.value <= 29) end
end
assert(db.trackAShadowSmokeV1.completed and reads == 1 and stream.seq == 1)
track("reset_smoke")
boc("run")
emit("PLAYER_REGEN_ENABLED")
assert(not db.trackAShadowSmokeV1.completed and panel.progress.value == 0 and reads == 1)
castReady = true
emit("PLAYER_REGEN_DISABLED")
start = now
boc("run")
confirm()
now = start + 30
boc("run")
local smoke = db.trackAShadowSmokeV1
assert(smoke.completed and reads == 2 and smoke.decisionRows == 2 and smoke.confirmedRows == 1)
""")

    def test_truncated_or_unconfirmed_encounter_cannot_pass(self):
        _hud_probe("""
stream.capacity = 1
local panel, start = startDummy()
now = start + 31
boc("run")
assert(stream.openerTruncated and not db.trackAShadowSmokeV1.completed and reads == 0)
contains(panel.detail.text, "开场已截断")
emit("PLAYER_REGEN_ENABLED")
emit("PLAYER_REGEN_DISABLED")
now = now + 31
boc("run")
assert(not stream.openerTruncated and not db.trackAShadowSmokeV1.completed and reads == 0)
contains(panel.progressText.text, "因果 0条")
""")

    def test_short_combat_cannot_pass_while_idle(self):
        _hud_probe("""
local panel, start = startDummy()
now = start + 3
emit("PLAYER_REGEN_ENABLED")
now, p.inCombat = start + 45, false
boc("run")
assert(not db.trackAShadowSmokeV1.completed and reads == 0)
""")

    def test_only_pre_exit_decisions_can_confirm_after_combat_ends(self):
        _hud_probe("""
macro, castReady = "/boc run", false
login({shadow(1, dedicated)})
emit("PLAYER_REGEN_DISABLED")
boc("run")
now = now + 31
emit("PLAYER_REGEN_ENABLED")
assert(not db.trackAShadowSmokeV1.completed and reads == 0)
-- A new press can still reach the sink while Cat2's snapshot says inCombat.
castReady = true
now = now + 0.1
boc("run")
local entry = logs[table.getn(logs)]
now = now + 0.013
assert(brain.ObserveCalibrationRecord({event="SPELL_GO_SELF", time=now, spellID=2687}) == entry.decisionId)
assert(not db.trackAShadowSmokeV1.completed and reads == 0)
""")
        _hud_probe("""
macro = "/boc run"
login({shadow(1, dedicated)})
emit("PLAYER_REGEN_DISABLED")
now = now + 30
boc("run")
emit("PLAYER_REGEN_ENABLED")
assert(not db.trackAShadowSmokeV1.completed)
confirm()
assert(db.trackAShadowSmokeV1.completed and reads == 1)
""")

    def test_disk_error_blocks_completion_and_missing_reader_is_disclosed(self):
        _hud_probe("""
local panel, start = startDummy()
function WriteCustomFile() return false, "disk full" end
now = start + 30
boc("run")
assert(not db.trackAShadowSmokeV1.completed and reads == 0)
contains(panel.header.text, "落盘失败")
contains(panel.detail.text, filename)
contains(panel.detail.text, "disk full")
""")
        _hud_probe("""
local panel, start = startDummy()
ReadCustomFile = nil
now = start + 30
boc("run")
local smoke = db.trackAShadowSmokeV1
assert(smoke.completed and smoke.readBackVerified == false and smoke.decisionRows == 2)
assert(smoke.confirmedRows == 1 and stream.exportedCount == 2 and not stream.lastExportError)
contains(panel.detail.text .. table.concat(chat), "回读")
track("status")
contains(chat[table.getn(chat)], "未回读")
""")

    def test_incomplete_jsonl_cannot_complete_dummy_smoke(self):
        for fault in ("partial_previous_line", "cut_confirmation"):
            with self.subTest(fault=fault):
                _hud_probe("""
local fault = """ + _lua(fault) + r"""
local panel, start = startDummy()
local read, corrupted = ReadCustomFile
function ReadCustomFile(name)
    local data = read(name)
    if fault == "partial_previous_line" then
        corrupted = '{"deci' .. data
    else
        local pos = assert(string.find(data, '"kind":"track_a_shadow_confirmed"', 1, true))
        local newline = assert(string.find(data, "\n", pos, true))
        assert(string.sub(data, newline - 1, newline - 1) == "}")
        corrupted = string.sub(data, 1, newline - 2)
    end
    return corrupted
end
now = start + 30
boc("run")
local smoke = db.trackAShadowSmokeV1
assert(corrupted and reads == 1 and smoke.confirmedRows == 1 and smoke.lastVerifyError)
assert(smoke.readBackVerified == false and not smoke.completed and not smoke.completionAnnounced)
contains(panel.header.text, "阶段 3/4")
contains(panel.detail.text, "自检未通过")
""")

    def test_verify_scopes_rows_and_rejects_corrupt_or_unreadable_disk(self):
        _hud_probe(r"""
local panel, start = startDummy()
now = start + 1
boc("run")
local verify, id = brain.VerifyTrackAShadowExportForEncounter, stream.encounterId
local ok, summary = verify(id)
assert(ok and summary.readBackVerified and summary.encounterId == id and summary.contiguous)
assert(summary.decisionRows == 2 and summary.confirmedRows == 1 and not summary.openerTruncated)
assert(summary.firstSeq == 1 and summary.lastSeq == 2)
local first, second, confirmed = lines[1], lines[2], lines[3]
local function changed(row, before, after)
    local result, count = string.gsub(row, before, after)
    assert(count > 0)
    return result
end
local foreign = changed(confirmed, '"sessionId":"[^"]+"', '"sessionId":"other"')
local other = changed(confirmed, '"encounterId":1', '"encounterId":11')
local contents = foreign .. other .. table.concat(lines)
function ReadCustomFile() return contents end
ok, summary = verify(id)
assert(ok and summary.decisionRows == 2 and summary.confirmedRows == 1)
local quoted = '{"note":["}\\\"[",{"nested":"}"}],' .. string.sub(first, 2)
contents = string.gsub(quoted .. second .. confirmed, "\n", "\r\n")
assert(verify(id))
for _, bad in ipairs({
    "", confirmed, first .. second .. foreign .. other,
    '{}' .. first .. second .. confirmed,
    '{"note":[1},' .. string.sub(first, 2) .. second .. confirmed,
    '{"note":tru,' .. string.sub(first, 2) .. second .. confirmed,
    first .. second .. confirmed .. '{"encounterId":1,"kind":',
    first .. confirmed,
    first .. second .. changed(confirmed, '"decisionId":"[^"]+"', '"decisionId":"wrong"'),
    first .. changed(second, '"seq":2,"sessionId"', '"seq":7,"sessionId"') .. confirmed,
    first .. first .. confirmed,
    first .. changed(second, '"seq":2', '"seq":3') .. confirmed,
    first .. changed(second, '"seq":2', '"seq":2.5') .. confirmed,
    first .. changed(second, '"openerTruncated":false', '"openerTruncated":true') .. confirmed,
    first .. changed(second, '"encounterStartedAt":[0-9.]+', '"encounterStartedAt":0') .. confirmed,
    first .. changed(second, '"encounterStartedAt":[0-9.]+,', '') .. confirmed,
}) do
    contents = bad
    local accepted, reason = verify(id)
    assert(not accepted and reason)
end
function ReadCustomFile() error("unreadable") end
assert(not verify(id))
now = start + 30
boc("run")
assert(not db.trackAShadowSmokeV1.completed and db.trackAShadowSmokeV1.lastVerifyError)
contains(panel.detail.text, "自检未通过")
""")

    def test_verified_character_login_and_fury_login_use_separate_guides(self):
        _hud_probe("""
macro, db.sweepingStrikesCost = "/boc run", 20
db.trackAShadowSmokeV1 = {schemaVersion=1, targetSeconds=30, completed=true, completedAt=10,
    profileName=dedicated, profileId=1, completionAnnounced=true, encounterId=2, elapsedSeconds=30, decisionRows=600,
    confirmedRows=8, openerTruncated=false, readBackVerified=true}
local panel = login({shadow(1, dedicated)})
contains(panel.header.text, "Track A UTK 实战 Shadow 就绪")
contains(panel.header.text, "横扫=20怒")
contains(chat[1], "4/4")
assert(table.getn(chat) == 1 and not string.find(chat[1], "cost20", 1, true))
""")
        _hud_probe("""
dw = true
local panel = login({shadow(1, legacy)})
assert(panel.header.text == "采集已完成 · 因果动作序列 12/12")
assert(panel.detail.text == "CustomData 已即时落盘；后台已可导入。")
assert(panel.progress.value == 12 and panel.progress.high == 12 and not db.trackAShadowSmokeV1)
assert(panel.progressText.text == "已确认实际动作 12/12")
assert(bridge.Run() and ran == legacy and not trace.enabled)
""")
