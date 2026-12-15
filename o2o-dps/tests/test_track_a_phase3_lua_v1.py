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
    spec = dict(SPEC, option_rules=[], macro_rules=[], s5_opener_stance_first=False)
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


def _runtime_probe(body):
    """Start a fresh real ExpertTrace wrapper just before its first evaluation."""
    if not LUA:
        raise unittest.SkipTest("set LUA50 to run the Lua runtime probes")
    setup, marker, _ = MOCK.read_text(encoding="utf-8").partition("local row, stopped = traced()")
    assert marker and setup.rstrip().endswith("trace.Start()")
    code = setup + "local ctrl, logs = BrainOfCat.TrackAPolicyBrain, brain.GetLogEntries()\n" + body
    _validate(code)
    _run(code)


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
assert(row.proposalId ~= first.proposalId and castCount == 2 and not row.rejectionReason)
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
        self.assertEqual((d["outcome"], d["action"]), ("HOLD", DW))
        self.assertEqual(set(d["resourceMask"]), {"bloodrage", "mighty_rage_potion"})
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
assert(row.receipt == "accepted" and row.proposalId ~= id and not row.rejectionReason)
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
                     waveTtkMsKnown=True, waveTtkMs=2500, hasNextWave=True)
        self.assertEqual(t.resolve(s)["action"], DW)
        t.commit(False)
        d = t.resolve(s, {"declaredRoute": {"hasNextWave": True}})
        self.assertEqual((d["outcome"], d["optionVariant"], d["action"]), ("HOLD", "O5", WW))
        self.assertNotIn("bloodrage", d["resourceMask"])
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
                         queuedSwing=kind, waveTtkMsKnown=True, waveTtkMs=2500)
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
local ordinary, missingBoth
function UnitXP(command, player, unit, mode)
    if missingBoth and not mode then return nil end
    if unit == "second" and not mode then return ordinary end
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
-- Recover a known upper bound only once both GUIDs have distances.
now, ordinary = 1120.10, 9
local row, stopped = traced()
assert(frozen.meleeCountUpperKnown and frozen.meleeCountUpper == 1)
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
