#!/usr/bin/env python3
"""Run diagnostic probes on a trusted BrainofCat checkout, outside the game.

python brainofcat_m3_probes.py /path/to/BrainofCat --lua /path/to/lua
Uses only Python's standard library and the specified Lua interpreter.
Each case starts a clean instance of the repository's mocked Cat2 fixture.
Observational output only. Exit status indicates execution errors, not Live clearance.
"""
import argparse
from hashlib import sha256
from pathlib import Path
import shutil
import subprocess
import tempfile

COMPAT = """
addon = "addon/"
math.mod = math.mod or math.fmod
if not table.getn then
 function table.getn(t)
  local n = 0
  while t[n+1] ~= nil do n = n+1 end
  return n
 end
end
"""
ITEM = """
trace.Stop()
live = true
local used
function GetContainerNumSlots(bag) if bag == 0 then return 1 end return 0 end
function GetContainerItemLink() return "|Hitem:12450:0|h[Juju]|h" end
function GetContainerItemCooldown()
 if used then return used, 60, 1 end
 return 0, 0, 1
end
local function success()
 arg5 = 12450
 emit("SPELL_CAST_EVENT", 1, 16322)
 arg5 = nil
end
function UseContainerItem(bag, slot)
 used = now
 if synchronous then success() end
end
emit("BAG_UPDATE")
ctx.pressId, ctx.meleeCountLower, ctx.meleeCountUpper = "one", 1, 1
p.power, p.stance = 15, 2458
function Cat2.GetSpellCooldown() return 9 end
function Cat2.GetMainHandTime() return 2 end
function Cat2.GetMainHandLeft() return 2 end
local t0 = now
local row = run()
assert(row.submittedAction == "item.juju_flurry")
print("item at t=0", row.submittedAction, row.receipt)
if not synchronous then now=t0+0.05 success() end
for _, ms in ipairs({200,400,750,1000,1250,1500}) do
 now, ctx.pressId = t0+ms/1000, tostring(ms)
 local r, stopped = run()
 print(ms, r.outcome, r.submittedAction, stopped)
 if r.submittedAction then break end
end
"""
CASES = {
 "Shadow control": """
local r, stopped = traced()
print(_VERSION, r.candidateAction, r.submittedAction, stopped, castCount)
assert(not stopped and castCount==0 and not r.submittedAction)
""",
 "Restored target differs": """
local q,unit = "CLEAVE","A"
brain.ProbeQueuedSwing=function() return q,true end
function UnitExists() return true,unit end
function ClearTarget() unit=nil q="KEEP" end
function TargetUnit(guid) unit="B" end
local ok, after = brain.CancelQueuedSwing("CLEAVE","A")
print("reported success, queue, restored GUID",ok,after,unit)
""",
 "Rage drops between trace and card": """
live = true
beforePolicy = function() assert(frozen.rage==25) p.power=0 end
local r, stopped = traced()
print("rage at capture and evaluation, action, cast calls",frozen.rage,p.power,r.submittedAction,castCount)
""",
 "Juju synchronous control": "local synchronous=true\n" + ITEM,
 "Juju successful event 50 ms later": "local synchronous=false\n" + ITEM,
 "Rejected P1 and new P2 share a press": """
trace.Stop()
live=true
ctx.pressId="p1"
local first=run()
assert(first.submittedAction=="warrior.sweeping_strikes" and first.receipt=="pending")
BrainOfCat.TrackAPolicyBrain.OnReceipt(first.proposalId,first.submittedAction,false,"deny_test")
now,ctx.pressId=now+0.25,"p2"
run()
local events=brain.ExportContinuousShadowStream()
for i=table.getn(events)-1,table.getn(events) do
 local r=events[i]
 print("stream row",r.proposalId,r.receipt,r.rejectionReason,r.resolvedProposalId,r.resolvedStatus)
end
""",
 "SS at 25 rage, v30Active alone and explicit override": """
trace.Stop()
ctx.v30Active,ctx.sweepingCost=true,nil
local function observe()
 local s=snapshot()
 local r=run()
 print("effective price, known, candidate, option",s.sweepingCost,s.sweepingCostKnown,r.candidateAction,r.optionVariant)
end
observe()
ctx.sweepingCost=20
observe()
""",
 "Same fight, boss to add to boss": """
trace.Stop()
p.power,p.stance,p.targetClassification=65,2457,"worldboss"
ctx.meleeCountLower,ctx.meleeCountUpper=1,1
emit("PLAYER_REGEN_DISABLED")
emit("PLAYER_TARGET_CHANGED")
now=now+45
local boss=p.targetGUID
local function observe()
 local st=snapshot()
 local r=run()
 print("combatAgeMs, mode, candidate",st.combatAgeMs,r.macroMode,r.candidateAction)
end
observe()
p.targetGUID,p.targetClassification="add","elite"
emit("PLAYER_TARGET_CHANGED")
snapshot()
now=now+1
p.targetGUID,p.targetClassification=boss,"worldboss"
emit("PLAYER_TARGET_CHANGED")
now=now+1
observe()
""",
 "N_trash loadout, WW threshold": """
trace.Stop()
local ids={55113,47275,55108,0,55513,55357,47273,47274,47264,21581,47269,23038,23570,55131,55515,55127,0,55510,5976}
function GetInventoryItemLink(unit,slot)
 local id=ids[slot]
 if id and id>0 then return "|Hitem:"..id..":0:0:0|h[gear]|h" end
end
p.power,p.stance,p.targetClassification=22,2458,"elite"
p.targetMaxHealth,p.targetHealth=196682,98341
ctx.meleeCountLower,ctx.meleeCountUpper,ctx.sweepingCost=2,2,20
function Cat2.GetSpellCooldown(name)
 if name == "Death Wish" or name == "Recklessness" then return 8 end
 return 0
end
local A=BrainOfCat.TrackAPolicyBrain
local s=A.ObserveCapabilities(snapshot(),ctx)
local function observe()
 local d=A.Resolve(s,A.NewMemory(),{})
 print("WW, HS, Dreadnaught, option, action",s.whirlwindCost,s.heroicStrikeCost,s.dreadnaughtPieceCount,d.optionVariant,d.action)
end
observe()
s.whirlwindCost=20
observe()
""",
}

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("repo", type=Path)
    parser.add_argument("--lua",default="lua")
    args=parser.parse_args()
    lua=shutil.which(args.lua)
    if not lua:
        parser.error("Specify --lua with the path to a Lua interpreter")
    lua=str(Path(lua).absolute())
    root=args.repo.resolve()
    fixture=root/'o2o-dps/tests/track_a_phase3_runtime_v1.lua'
    setup, marker, _=fixture.read_text(encoding='utf-8').partition("local row, stopped = traced()")
    if not marker or not setup.rstrip().endswith("trace.Start()"):
        parser.error("Fixture structure has changed, inspect setup before running")
    for name in ("Runtime.lua","GeneratedTrackAPolicyV1.lua"):
        print(name,sha256((root/"addon"/name).read_bytes()).hexdigest(),flush=True)
    with tempfile.TemporaryDirectory() as tmp:
        script=Path(tmp)/'m3_probe.lua'
        for title, body in CASES.items():
            print("\n"+title,flush=True)
            script.write_text(COMPAT+setup+"\n"+body,encoding="utf-8")
            subprocess.run([lua,str(script)],cwd=root,timeout=20,check=True)
if __name__=="__main__":
    main()
