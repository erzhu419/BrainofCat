local frames, now, level, dw = {}, 100, 62, false
function CreateFrame()
    local f = {registered = {}}
    function f:RegisterEvent(name) self.registered[name] = true end
    function f:UnregisterEvent(name) self.registered[name] = nil end
    function f:SetScript(name, fn)
        if name == "OnUpdate" then self.update = fn
        else assert(name == "OnEvent") self.run = fn end
    end
    table.insert(frames, f)
    return f
end
local function emit(name, a, b)
    event, arg1, arg2 = name, a, b
    local handled = false
    for i = 1, table.getn(frames) do
        local f = frames[i]
        if f.registered[name] then f.run() handled = true end
    end
    assert(handled, name)
    event, arg1, arg2 = nil, nil, nil
end

function GetTime() return now end
function UnitLevel() return level end
function UnitXP() return 0 end
function UnitAttackSpeed() return 4 end
function GetInventoryItemLink(unit, slot)
    if slot == 16 or (dw and slot == 17) then return "|Hitem:123:0:0:0|h[hand]|h" end
end
function GetItemInfo()
    return "hand", "", 1, 1, "Weapon", "", 1, dw and "INVTYPE_WEAPON" or "INVTYPE_2HWEAPON"
end
Cat2 = {SuperWoW = true}
function Cat2.ScanNearbyEnemies() return 5 end
function Cat2.GetSpellID(name)
    if name == "Bloodthirst" then return dw and 1 or 0 end
    if name == "Sweeping Strikes" then return dw and 0 or 1 end
    if name == "Death Wish" or name == "Recklessness" or name == "Whirlwind" then return 2 end
    return 0
end
function Cat2.GetSpellCooldown() return 0 end
function Cat2.GetMainHandTime() return now - 99 end
function Cat2.GetMainHandLeft() return 103 - now end

local slots = {[1]=25286, [2]=78, [3]=45961, [172]=20569}
local current, scans, samples = {}, 0, 0
function GetActionText(i)
    scans = scans + 1
    if slots[i] == "macro" then return "Cleave" end
    if slots[i] then return nil, "Rank 1", slots[i] end
end
function IsCurrentAction(i) samples = samples + 1 return current[i] end
SlashCmdList, DEFAULT_CHAT_FRAME = {}, {AddMessage=function() end}
dofile(addon .. "Runtime.lua")
local brain = BrainOfCat.PolicyBrain
local function queue(expected)
    local kind, known = brain.ProbeQueuedSwing()
    assert(kind == expected and known == (expected ~= "UNKNOWN"), tostring(kind))
end
queue("NONE")
assert(scans >= 172)
scans, samples, current[2] = 0, 0, 1
queue("HEROIC_STRIKE")
assert(scans >= 4 and scans < 10 and samples == 4)
current[172] = true
queue("UNKNOWN")
current[2] = nil
queue("CLEAVE")
current = {[3]=1}
queue("UNKNOWN")
current, slots[172], scans = {}, nil, 0
emit("ACTIONBAR_SLOT_CHANGED", 172)
queue("UNKNOWN")
assert(scans < 10)
slots[172] = "macro"
emit("ACTIONBAR_SLOT_CHANGED", 172)
queue("UNKNOWN")
slots[172] = {}
emit("ACTIONBAR_SLOT_CHANGED", 172)
queue("UNKNOWN")
slots[172] = 20569
emit("ACTIONBAR_SLOT_CHANGED", 172)
queue("NONE")
slots[172] = nil
queue("UNKNOWN")  -- missed event detected by revalidation
queue("UNKNOWN")  -- settle the cache before a second missed event
slots[172], current[172], brain.actionBarCacheVerifyEvery = 20569, 1, 1
local mismatch = brain.actionBarCacheMismatchCount
queue("CLEAVE")
assert(brain.actionBarCacheMismatchCount == mismatch + 1)
brain.actionBarCacheVerifyEvery, current = 0, {}
for _, name in ipairs({"ACTIONBAR_SLOT_CHANGED", "ACTIONBAR_PAGE_CHANGED", "UPDATE_BONUS_ACTIONBAR",
    "UPDATE_SHAPESHIFT_FORMS", "SPELLS_CHANGED", "UPDATE_MACROS", "PLAYER_ENTERING_WORLD"}) do
    local generation = brain.actionBarCacheGeneration
    scans = 0
    emit(name, 0)
    queue("NONE")
    assert(scans >= 172 and brain.actionBarCacheGeneration > generation, name)
end
scans = 0
brain.InvalidateActionBarCache("profile")
queue("NONE")
assert(scans >= 172)

local p = {targetGUID="target1", targetExists=true, targetCanAttack=true, targetClassification="elite",
    inCombat=true, powerType=1, targetHealth=50, targetMaxHealth=100, targetPercentHealth=50, buff={}}
local ctx = {playerInformation={basic={classFile="WARRIOR"}, temporary=p}}
local function snapshot() return brain.BuildState(ctx) end
local a = snapshot()
assert(a.rageKnown == false and a.gcdKnown == false and a.stanceKnown == false)
assert(a.targetMaxHealthKnown == false and a.targetPercentHealthKnown and not a.targetIsCatBossLike)
assert(a.meleeCountLower < 2 and a.meleeCountUpper ~= 1)
p.targetMaxHealth, p.targetMaxHealthKnown = 500000, false
assert(not snapshot().targetIsCatBossLike)
p.targetMaxHealthKnown, p.targetHealthUnits = true, "percent"
assert(not snapshot().targetIsCatBossLike)
p.targetHealthUnits, p.targetMaxHealthEstimated = nil, true
assert(not snapshot().targetIsCatBossLike)
p.targetMaxHealthEstimated = nil
p.gcd, p.power, p.stance, ctx.sweepingCost = 0, 25, 2457, 0
p.targetMaxHealth, p.targetMaxHealthKnown, p.targetHealth = 300000, true, 150000
ctx.meleeCountLower, ctx.meleeCountUpper = 1, 2
local s = snapshot()
assert(s.rageKnown and s.gcdKnown and s.stanceKnown and s.stance == 2457 and s.sweepingCost == 30)
assert(s.targetMaxHealthKnown and not s.targetIsCatBossLike and not s.targetIsConfirmedBoss)
assert(s.meleeCountLower == 1 and s.meleeCountUpper == 2)
assert(s.deathWishCooldownKnown and s.recklessnessCooldownKnown and s.sweepingStrikesCooldownKnown)
local copy = brain.CopyState(s)
assert(copy.fieldMeta.rage.observedAt == now and copy.fieldMeta.rage.known and copy.fieldMeta.rage.source)
copy.fieldMeta.rage.known = false
assert(s.fieldMeta.rage.known and copy.targetEpoch == s.targetEpoch and copy.rage == s.rage)
p.targetMaxHealth, p.targetHealth, ctx.sweepingCost = 373728, 186864, 20
s = snapshot()
assert(s.targetIsCatBossLike and not s.targetIsConfirmedBoss and s.sweepingCost == 20)
ctx.activeBossPresent = true
assert(snapshot().activeBossPresent and not snapshot().targetIsConfirmedBoss)
ctx.activeBossPresent, ctx.confirmedBossIds = nil, {target1=true}
assert(snapshot().targetIsConfirmedBoss)
ctx.confirmedBossIds, level = nil, -1
assert(snapshot().targetIsConfirmedBoss)
level, p.targetClassification = 62, "worldboss"
assert(snapshot().targetIsConfirmedBoss)
emit("PLAYER_TARGET_CHANGED")
assert(snapshot().targetEpoch > s.targetEpoch)
s, p.targetGUID = snapshot(), "target2"
assert(snapshot().targetEpoch > s.targetEpoch)

brain.OnSlamCastEvent("PENDING", 45961, nil, "target2", "player")
assert(snapshot().slamCastState == "pending")
brain.OnSlamCastEvent("SPELL_GO_SELF", 45961, nil, "other", "player")
brain.OnSlamCastEvent("SPELL_GO_SELF", 45961, nil, "target2", "party1")
assert(snapshot().slamCastState == "pending")
emit("SPELLCAST_START", "Slam", 1500)
s = snapshot()
assert(s.slamCastState == "started" and s.slamRemainingMsKnown and s.slamRemainingMs == 1500)
now = 100.25
emit("SPELLCAST_DELAYED", 100)
s = snapshot()
assert(s.slamCastState == "delayed" and math.abs(s.slamRemainingMs - 1350) <= 1)
assert(s.mainHandSwingRemainingKnown and s.mainHandSwingRemaining == 2.75)
emit("SPELLCAST_STOP")
assert(snapshot().slamCastState ~= "completed")
now = 101.6
brain.OnSlamCastEvent("SPELL_GO_SELF", 45961, nil, "target2", "player")
assert(snapshot().slamCastState == "completed")
emit("SPELLCAST_START", "Slam", 1500)
emit("SPELLCAST_FAILED")
assert(snapshot().slamCastState == "failed")
emit("SPELLCAST_START", "Slam", 1500)
emit("SPELLCAST_INTERRUPTED")
assert(snapshot().slamCastState == "canceled")

local function fingerprint() return brain.GetTrackFingerprint(snapshot(), ctx) end
local first = fingerprint()
assert(first.track == "track_a" and first.weaponMode == "2h" and first.hasSweepingStrikes and not first.hasBloodthirst)
emit("UNIT_INVENTORY_CHANGED", "target")
assert(fingerprint().equipmentEpoch == first.equipmentEpoch)
emit("SPELLCAST_START", "Slam", 1500)
current[2], dw = 1, true
emit("UNIT_INVENTORY_CHANGED", "player")
emit("SPELLS_CHANGED")
local second = fingerprint()
assert(second.track == "track_b" and second.weaponMode == "dw" and second.hasBloodthirst and not second.hasSweepingStrikes)
assert(second.offhandSwingKnown == false and second.equipmentEpoch > first.equipmentEpoch)
assert(snapshot().slamCastState ~= "started")
ctx.offhandSwingKnown, ctx.offhandSwingRemaining = true, 1.5
now = now + 0.01
ctx.offhandSwingObservedAt = now
assert(fingerprint().offhandSwingKnown)
current[2], dw = nil, false
emit("PLAYER_EQUIPMENT_CHANGED", 17)
emit("SPELLS_CHANGED")
local third = fingerprint()
assert(third.track == "track_a" and third.equipmentEpoch > second.equipmentEpoch)
local oldLink = GetInventoryItemLink
GetInventoryItemLink = nil
assert(fingerprint().track == "unknown")
GetInventoryItemLink, ctx.weaponMode = oldLink, "dw"
assert(fingerprint().track == "unknown")

ctx.weaponMode = nil
-- Re-equipping a 2H cannot reuse the previous DW swing anchor.
do
    local priorTime, priorLeft = Cat2.GetMainHandTime, Cat2.GetMainHandLeft
    local anchor = now
    function Cat2.GetMainHandTime() return now - anchor end
    function Cat2.GetMainHandLeft() return 2 - (now - anchor) end
    dw = true
    emit("UNIT_INVENTORY_CHANGED", "player")
    assert(not snapshot().mainHandSwingRemainingKnown and not snapshot().offhandSwingKnown)
    now = now + 0.1
    anchor, ctx.offhandSwingObservedAt = now, now
    assert(snapshot().mainHandSwingRemainingKnown and snapshot().offhandSwingKnown)
    now, dw = now + 1.5, false
    emit("PLAYER_EQUIPMENT_CHANGED", 16)
    assert(Cat2.GetMainHandLeft() == 0.5 and not snapshot().mainHandSwingRemainingKnown)
    now = now + 0.25
    assert(not snapshot().mainHandSwingRemainingKnown)
    anchor = now
    assert(snapshot().mainHandSwingRemainingKnown)
    Cat2.GetMainHandTime, Cat2.GetMainHandLeft = priorTime, priorLeft
end

do
    local originalScan = Cat2.ScanNearbyEnemies
    ctx.waveIndex = 0
    assert(snapshot().waveIndex == 0)
    ctx.waveIndex = nil
    ctx.meleeCountLower, ctx.meleeCountUpper = nil, nil
    function Cat2.ScanNearbyEnemies() return 1 end
    local one = snapshot()
    assert(one.meleeCountLower == 1 and one.meleeCountUpperKnown and one.meleeCountUpper == 1)
    p.targetIsDead = true
    assert(not snapshot().meleeCountUpperKnown)
    p.targetIsDead = false
    function Cat2.ScanNearbyEnemies() return 1, 1, {other=true} end
    assert(not snapshot().meleeCountUpperKnown)
    Cat2.ScanNearbyEnemies = nil
    one = snapshot()
    assert(one.meleeCountLower == 1 and one.meleeCountUpper == nil and not one.meleeCountUpperKnown)
    Cat2.ScanNearbyEnemies = originalScan

    local ranks = {31, 20, 0}
    function GetNumTalents(tab) return 1 end
    function GetTalentInfo(tab, index) return "Talent", nil, 1, 1, ranks[tab] end
    assert(snapshot().track == "unknown")
    ranks = {21, 30, 0}
    assert(snapshot().track == "track_a")
    GetTalentInfo, GetNumTalents = nil, nil
    function Cat2.GetTalentSummary() return {arms=31, fury=20, protection=0} end
    assert(snapshot().track == "unknown")
    function Cat2.GetTalentSummary() return 17, 34, 0 end
    dw = true
    assert(snapshot().track == "track_b")
    dw, Cat2.GetTalentSummary = false, nil

    ctx.sweepingCost = nil
    assert(snapshot().sweepingCost == 30)
    BrainOfCatCharacterDB = BrainOfCatCharacterDB or {}
    BrainOfCatCharacterDB.sweepingStrikesCost = 20
    assert(snapshot().sweepingCost == 20)
    brain.CalibratedSweepingStrikesCost = 30
    assert(snapshot().sweepingCost == 30)
    brain.CalibratedSweepingStrikesCost, BrainOfCatCharacterDB.sweepingStrikesCost = nil, nil
    ctx.sweepingCost = 20
end

assert(brain.ContinuousShadowStream.capacity == 4096)
brain.ContinuousShadowStream.capacity = 3
local pair = {candidateProposal={policyId=brain.InactiveFuryShadowPolicyId}}
local function press() return brain.RecordDecision(ctx, s, nil, "shadow", {}, false, nil, pair) end
local r1, r2 = press(), press()
assert(table.getn(brain.GetLogEntries()) == 1 and r2.shadowSample.coalescedMacroEvaluations == 2)
local rows = brain.ExportContinuousShadowStream()
assert(table.getn(rows) == 2 and rows[1].decisionId == r1.decisionId and rows[2].decisionId == r2.decisionId)
for _, key in ipairs({"seq", "sessionId", "pullId", "decisionId", "substep", "policyId", "policyHash", "track",
    "observationTimestamp", "knownMask", "observationAgeMs", "baseAction", "macroMode", "optionVariant",
    "outcome", "candidateAction", "delegateReason", "submittedAction", "receipt", "rejectionReason",
    "queueBefore", "queueAfter", "targetEpoch", "equipmentEpoch", "runtimeUs", "droppedRecordCount"}) do
    assert(rows[1][key] ~= nil, key)
end
assert(rows[2].outcome == "NOOP" and rows[2].knownMask.rage and rows[2].targetEpoch == s.targetEpoch)
pair.decision, pair.substep = {outcome="PENDING"}, 2
press()
pair.decision, pair.rejectionReason = {outcome="DELEGATE"}, "test"
press()
rows = brain.ExportContinuousShadowStream()
assert(table.getn(rows) == 3 and rows[1].seq == 2 and rows[3].seq == 4 and rows[3].droppedRecordCount == 1)
assert(rows[2].outcome == "PENDING" and rows[2].substep == 2 and rows[3].rejectionReason == "test")
rows[2].outcome = "edited"
assert(brain.ExportContinuousShadowStream()[2].outcome == "PENDING")
assert(rows[3].receipt == "rejected" and rows[3].outcome == "DELEGATE")
brain.ContinuousShadowStream.capacity = 2
brain.RecordContinuousShadowEvent({outcome="WAIT"})
rows = brain.ExportContinuousShadowStream()
assert(table.getn(rows) == 2 and rows[1].seq == 4 and rows[2].seq == 5 and rows[2].droppedRecordCount == 3)
assert(rows[2].outcome == "WAIT")

-- Legacy coalescing is local to one policy, track, pull and pair of epochs.
do
    local state, pairing = brain.CopyState(s), brain.CopyState(pair)
    pairing.requestedPolicyId, state.track, state.checkpointPullId = "dw", "track_b", "pull1"
    local function record()
        return brain.RecordDecision(ctx, state, nil, "shadow", {}, false, nil, pairing)
    end
    local start = table.getn(brain.GetLogEntries())
    record()
    state.track = "track_a"
    record()
    state.track = "track_b"
    record()
    pairing.requestedPolicyId = "another"
    record()
    state.checkpointPullId = "pull2"
    record()
    state.targetEpoch = state.targetEpoch + 1
    record()
    state.equipmentEpoch = state.equipmentEpoch + 1
    record()
    assert(record().shadowSample.coalescedMacroEvaluations == 2)
    assert(table.getn(brain.GetLogEntries()) == start + 7)
end

do
    p.targetMaxHealth, p.targetHealth = 100000, 50000
    for _, kind in ipairs({"rareelite", "RAREELITE"}) do
        p.targetClassification = kind
        assert(snapshot().targetIsCatBossLike and not snapshot().targetIsConfirmedBoss)
    end
    p.targetClassification = "elite"
    for _, name in ipairs({"克尔苏加德", "拉格纳罗斯"}) do
        p.targetName = name
        assert(snapshot().targetIsCatBossLike and not snapshot().targetIsConfirmedBoss)
    end
    p.targetName = nil
    assert(not snapshot().targetIsCatBossLike)
    emit("PLAYER_REGEN_DISABLED")
    now = now + 12
    assert(snapshot().combatAgeMs == 12000)
    emit("PLAYER_TARGET_CHANGED")
    local swapped = snapshot()
    assert(swapped.targetCombatAgeMs == 0 and swapped.combatAgeMs == 12000 and swapped.targetAcquiredAt == now)
    now, p.targetGUID = now + 4, "target3"
    assert(snapshot().combatAgeMs == 16000 and snapshot().targetCombatAgeMs == 0 and snapshot().targetAcquiredAt == now)
    p.targetClassification, p.targetMaxHealth, p.targetHealth = "worldboss", 373728, 186864
end

-- Run the real card, including the sink wrappers. Shadow must stay silent and
-- every live attempt must be tied to a single controller proposal.
ctx.weaponMode, ctx.offhandSwingKnown = nil, nil
ctx.meleeCountLower, ctx.meleeCountUpper = 2, 2
ctx.actionReady = {["warrior.battle_stance"]=true, ["warrior.berserker_stance"]=true,
    ["warrior.cleave"]=true, ["warrior.slam"]=true}
p.power, p.stance = 25, 2457
local registry, castCount, lastCast, live = {}, 0, nil, false
Cat2.CardRegistry = {ById=registry}
function Cat2.RegisterCard(card) assert(not registry[card.id]) registry[card.id] = card end
function Cat2.ExecuteCardById(id, context) return registry[id].Execute(context) == true end
function CastSpellByName(name) castCount, lastCast = castCount + 1, name end
function Cat2.Cast(name) CastSpellByName(name) end
function ctx:GetStepOption(step, option) assert(option == "liveMode") return live end
function GetLocale() return "enUS" end
for _, file in ipairs({"O2OWarriorActionCards", "FuryWarriorBaseline", "GeneratedPolicy",
    "FuryCombinedCandidateShadowV1", "TrackAPolicyBrainV1", "GeneratedTrackAPolicyV1", "O2OPolicyBrainCard"}) do
    dofile(addon .. file .. ".lua")
end
local card = registry.warrior_o2o_policy_brain
assert(card.optionSchema[1].default == false)
local function run()
    local stopped = card.Execute(ctx, {})
    local events = brain.ExportContinuousShadowStream()
    return events[table.getn(events)], stopped
end
local frozen, captured, beforePolicy
Cat2.CurrentExecutionContext = ctx
function Cat2.ExecuteConfiguration(name)
    frozen, captured = BrainOfCat.ExpertTrace.currentEntry.state, scans
    if beforePolicy then beforePolicy() end
    return true, 1, 0, card.Execute(ctx, {}), {}
end
dofile(addon .. "ExpertTrace.lua")
local trace = BrainOfCat.ExpertTrace
local function traced()
    local before = brain.ContinuousShadowStream.seq
    local ok, total, failures, stopped = Cat2.ExecuteConfiguration("brain")
    assert(ok and total == 1 and failures == 0 and brain.ContinuousShadowStream.seq == before + 1)
    local events = brain.ExportContinuousShadowStream()
    local row = events[table.getn(events)]
    local db = BrainOfCatCharacterDB.expertTraces
    assert(db.entries[db.count].decisionId == row.decisionId)
    return row, stopped
end
trace.Start()
local row, stopped = traced()
assert(scans == captured and frozen.decisionId == nil and frozen.itemLocations ~= nil)
assert(row.track == "track_a" and row.candidateAction == "warrior.sweeping_strikes")
assert(row.outcome == "ACTION" and row.receipt == "none")
assert(not stopped and castCount == 0)
trace.Stop()
row = run()
assert(row.outcome == "ACTION" and not row.submittedAction and castCount == 0)
local logs = brain.GetLogEntries()
local recent = logs[table.getn(logs)]
assert(recent.mode == "shadow" and recent.proposal.off_gcd[1] == "warrior_o2o_sweeping_strikes")
assert(not recent.candidateShadow.executed and table.getn(recent.candidateShadow.proposal.gcd) == 0)
live = true
row, stopped = run()
assert(stopped and lastCast == "Sweeping Strikes" and castCount == 1 and row.receipt == "pending")
local id = row.proposalId
row, stopped = run()
assert(stopped and row.outcome == "PENDING" and castCount == 1)
local ctrl = BrainOfCat.TrackAPolicyBrain
assert(not ctrl.OnReceipt("other", "warrior.sweeping_strikes", true))
assert(ctrl.OnReceipt(id, "warrior.sweeping_strikes", false, "resisted"))
row, stopped = run()
assert(stopped and row.outcome == "ACTION" and row.submittedAction == "warrior.sweeping_strikes")
assert(castCount == 2 and row.proposalId ~= id and row.receipt == "pending" and row.rejectionReason == "resisted")
id = row.proposalId
now = now + 2
row, stopped = run()
assert(stopped and row.outcome == "ACTION" and row.submittedAction == "warrior.sweeping_strikes")
assert(castCount == 3 and row.proposalId ~= id and row.receipt == "pending" and row.rejectionReason == "expired_or_invalidated")
live, current[1], dw, p.power = false, 1, true, 35
emit("PLAYER_EQUIPMENT_CHANGED", 17)
emit("SPELLS_CHANGED")
row = run()
assert(row.track == "track_b" and row.candidateAction == "warrior_bloodthirst")
assert(row.delegateReason == "offhand_timing_missing" and row.invalidatedProposalId)
assert(row.queueBefore == "HEROIC_STRIKE" and castCount == 3)
assert(logs[table.getn(logs)].state.offhandTimingMissing)
current[1], dw, p.power = nil, false, 25
emit("PLAYER_EQUIPMENT_CHANGED", 17)
emit("SPELLS_CHANGED")
row = run()
assert(row.track == "track_a" and row.outcome ~= "PENDING" and castCount == 3)
assert(row.candidateAction == "warrior.sweeping_strikes")
-- Confirm queue submission even though its Cat2 sequence-stop bit is false.
now, live, p.power, p.stance = now + 1, true, 36, 2458
local oldCooldown = Cat2.GetSpellCooldown
function Cat2.GetSpellCooldown(name)
    if name == "Whirlwind" or name == "Sweeping Strikes" then return 5 end
    return 10
end
row, stopped = run()
assert(row.candidateAction == "warrior.cleave" and row.receipt == "pending")
assert(stopped and castCount == 4 and lastCast == "Cleave")
current[172] = 1
row = run()
assert(row.receipt == "pending" and castCount == 4)
now = now + 0.01
row = run()
assert(row.receipt == "accepted" and castCount == 4)
current[172] = nil
Cat2.GetSpellCooldown = oldCooldown
-- A typed receipt is independent of both the stop bit and the sink call.
local accepted = 0
function Cat2.Cast(name)
    CastSpellByName(name)
    emit("SPELL_CAST_EVENT", 1, 1719)
    emit("SPELL_CAST_EVENT", accepted, 12292)
end
ctx.substep, p.stance, p.power = 2, 2457, 20
row = run()
assert(row.substep == 2 and row.receipt == "rejected" and row.rejectionReason == "client_cast")
accepted = 1
row = run()
assert(row.receipt == "accepted" and row.candidateAction == "warrior.sweeping_strikes")
assert(castCount == 6)
now = now + 0.25
row = run()
assert(row.candidateAction == "warrior.berserker_stance" and row.receipt == "pending")
emit("PLAYER_TARGET_CHANGED")
ctx.meleeCountLower, ctx.meleeCountUpper, p.stance, p.power = 1, 1, 2458, 25
function Cat2.GetSpellCooldown(name)
    if name == "Whirlwind" then return 0.5 end
    return 9
end
-- The old stance proposal expires. The new target gets a fresh Cat decision.
row, stopped = run()
assert(stopped and row.receipt == "expired" and row.outcome == "DELEGATE" and row.delegateReason == "cat")
assert(not row.submittedAction and castCount == 7)
-- An intentional wait cannot execute the configured live baseline.
now = now + 1
row, stopped = run()
assert(stopped and row.outcome == "WAIT" and not row.submittedAction and castCount == 7)
live, now = false, now + 0.25
row, stopped = run()
assert(not stopped and row.outcome == "WAIT" and castCount == 7)

-- P0-01 and P0-11. The real trace reserves a decision before Cat2 enters
-- the card, and observes the synchronous sink before the card can return.
do
    ctx.meleeCountLower, ctx.meleeCountUpper = 2, 2
    p.stance, p.power, live = 2457, 25, true
    Cat2.GetSpellCooldown = oldCooldown
    local originalCast, observed = CastSpellByName
    function CastSpellByName(name)
        originalCast(name)
        observed = {event="SPELL_CAST_EVENT", time=now, spellID=12292, castSucceeded=true, castType=1}
        brain.ObserveCalibrationRecord(observed)
    end
    function Cat2.Cast(name) CastSpellByName(name) end
    brain.SetShadowTelemetryStatus(true)
    trace.Start()
    for _, change in ipairs({
        function() now = now + 2 end,
        function() dw = true end,
        function() UnitExists = function() return true, "different-target" end end,
        function() emit("PLAYER_TARGET_CHANGED") end,
        function() emit("PLAYER_EQUIPMENT_CHANGED", 16) end,
        function()
            dw, now = true, now + 2
            emit("PLAYER_TARGET_CHANGED")
            emit("UNIT_INVENTORY_CHANGED", "player")
        end,
    }) do
        beforePolicy = change
        row, stopped = traced()
        assert(not stopped and row.outcome == "DELEGATE" and not row.submittedAction and castCount == 7)
        assert(logs[table.getn(logs)].shadowSample.status == "ineligible")
        dw, UnitExists = false, nil
    end
    beforePolicy = nil
    local originalProposal = ctrl.AsProposal
    function ctrl.AsProposal(d)
        emit("PLAYER_TARGET_CHANGED")
        return originalProposal(d)
    end
    row, stopped = traced()
    assert(not stopped and row.delegateReason == "epoch_changed" and castCount == 7)
    ctrl.AsProposal = originalProposal
    local before = table.getn(logs)
    row, stopped = traced()
    assert(stopped and row.submittedAction == "warrior.sweeping_strikes" and castCount == 8)
    assert(row.receipt == "pending" and table.getn(logs) == before + 1)
    local record = logs[before + 1]
    assert(record.policyId == "track_a_cat_shadow_v1" and record.decisionId == row.decisionId)
    assert(record.proposalId == row.proposalId and record.receipt == row.receipt)
    assert(record.expertTraceOpen == false and table.getn(record.expertActual.expertTraceLinks) == 1)
    assert(table.getn(record.expertActual.sinkActions) == 1 and observed.actionDecisionId == row.decisionId)
    local sink = record.expertActual.sinkActions[1]
    local action = record.observedActualOutcome.actions[1]
    assert(sink.generation and action.generation == sink.generation and action.clientAccepted)
    assert(brain.ObserveCalibrationRecord({event="SPELL_GO_SELF", spellID=12292, time=now}) == row.decisionId)
    assert(record.observedActualOutcome.causalValidated and action.status == "go_no_result")
    beforePolicy = function() now = now + 2 end
    row, stopped = traced()
    assert(not stopped and not row.submittedAction and castCount == 8)
    beforePolicy = nil
    row = traced()
    assert(row.submittedAction == "warrior.sweeping_strikes" and row.proposalId ~= record.proposalId)
    assert(row.receipt == "pending" and castCount == 9)
    trace.Stop()
    CastSpellByName = originalCast
    Cat2.CurrentExecutionContext = nil
end

do
    -- P0-07. Load the installed helper and first reproduce its rank gate.
    function UnitClass() return "Warrior", "WARRIOR" end
    dofile(addon .. "../../Cat2/Core/CatEvent-Warrior.lua")
    live, dw, now, level = true, false, now + 1, 62
    p = {targetGUID="low-rank", targetExists=true, targetCanAttack=true, targetClassification="elite",
        inCombat=true, powerType=1, power=10, stance=2458, gcd=0, buff={},
        targetMaxHealthKnown=true, targetMaxHealth=50000, targetHealth=30000, targetPercentHealth=60}
    ctx = {playerInformation={basic={classFile="WARRIOR"}, temporary=p}, GetStepOption=ctx.GetStepOption,
        meleeCountLower=1, meleeCountUpper=1, actionReady={["warrior.slam"]=true, ["warrior.execute"]=true}}
    function Cat2.GetSpellCooldown() return 9 end
    ctrl.ObserveTrack("track_b", {})
    emit("PLAYER_TARGET_CHANGED")
    slots[2], slots[172] = 78, 845
    emit("ACTIONBAR_SLOT_CHANGED", 2)
    emit("ACTIONBAR_SLOT_CHANGED", 172)
    local clears, starts, clearWorks = 0, 0, false
    function UnitExists(unit) return true, p.targetGUID end
    function ClearTarget()
        clears = clears + 1
        if clearWorks then current = {} end
    end
    function TargetUnit(guid) assert(guid == p.targetGUID) end
    function Cat2.StartAttack() starts = starts + 1 end
    for _, slot in ipairs({2, 172}) do
        current = {[slot]=1}
        local before = slot == 2 and "HEROIC_STRIKE" or "CLEAVE"
        queue(before)
        assert(not Cat2.WarriorHeroicAction())
        clearWorks, scans, clears, starts = false, 0, 0, 0
        row, stopped = run()
        assert(stopped and row.candidateAction == "cancel_queue" and row.receipt == "rejected")
        assert(row.rejectionReason == "queue_not_cleared" and row.queueAfter == before)
        assert(clears == 1 and starts == 0)
        clearWorks = true
        row, stopped = run()
        assert(stopped and row.submittedAction == "cancel_queue" and row.queueAfter == "NONE" and row.receipt == "accepted")
        assert(clears == 2 and starts == 1 and scans < 50)
        now = now + 0.01
        row = run()
        assert(row.receipt == "none" and not row.submittedAction)
        current[slot], scans = 1, 0
        assert(registry.warrior_o2o_cancel_queue.Execute(ctx))
        queue("NONE")
        assert(clears == 3 and starts == 2 and scans < 50)
    end

    -- P0-10. A client rejection before START must allow an immediate retry.
    local rejects, interrupts = 0, 0
    function Cat2.Cast(name)
        CastSpellByName(name)
        if name == "Slam" then
            rejects = rejects + 1
            emit("SPELL_CAST_EVENT", 0, 45961)
        elseif name == "Execute" then
            emit("SPELL_CAST_EVENT", 1, 20662)
        end
    end
    p.power = 20
    for i = 1, 2 do
        now = now + 0.05
        row = run()
        assert(row.submittedAction == "warrior.slam" and row.receipt == "rejected" and rejects == i)
        assert(snapshot().slamRemainingMs == 0 and snapshot().slamCastState ~= "pending")
    end
    function SpellStopCasting()
        interrupts = interrupts + 1
        emit("SPELLCAST_INTERRUPTED")
    end
    emit("SPELLCAST_START", "Slam", 1500)
    p.targetHealth, p.targetPercentHealth = 5000, 10
    row = run()
    assert(row.submittedAction == "stop_cast" and row.receipt == "accepted" and interrupts == 1)
    assert(snapshot().slamCastState == "canceled" and snapshot().slamRemainingMs == 0)
    assert(not ctrl.OnReceipt(row.proposalId, "stop_cast", true))
    now = now + 0.05
    row = run()
    assert(row.submittedAction == "warrior.execute" and row.receipt == "accepted" and lastCast == "Execute")
    -- A delayed interrupt frees the next press too, without a PENDING-only turn.
    function SpellStopCasting() interrupts = interrupts + 1 end
    emit("SPELLCAST_START", "Slam", 1500)
    row = run()
    assert(row.submittedAction == "stop_cast" and row.receipt == "pending" and interrupts == 2)
    now = now + 0.05
    emit("SPELLCAST_INTERRUPTED")
    row = run()
    assert(row.submittedAction == "warrior.execute" and row.receipt == "accepted")
end

do
    -- P1-04. Validate a full causal sequence without consuming Fury quota.
    SlashCmdList = SlashCmdList or {}
    dofile(addon .. "Cat2ZeroConfigBridge.lua")
    local bridge = BrainOfCat.Cat2Bridge
    local legacy = {schemaVersion=4, count=5, target=12, lastDecisionId="fury"}
    BrainOfCatCharacterDB.shadowSmokeV2 = legacy
    local entry = {
        schemaVersion=2, mode="shadow", policyKind="track_a_stateful_v1", state=snapshot(),
        decisionId="pair-a", runtimeSessionId="session", policyId=bridge.TrackAShadowPolicyId,
        candidateShadow={requestedPolicyId=bridge.TrackAShadowPolicyId, policyId=bridge.TrackAShadowPolicyId,
            proposalAvailable=true, executed=false},
        expertActual={attribution="expert_sink_causal_v4", sinkActions={{api="CastSpellByName", decisionId="pair-a"}}},
        shadowSample={contractVersion=4, status="confirmed", materialized=true, counted=false, actionDecisionId="pair-a"},
        observedActualOutcome={status="complete", causalValidated=true, materializedActionCount=1,
            unsupportedSinkCount=0, telemetry={available=true}, actions={{decisionId="pair-a", sinkSeq=1,
                generation="pair-a-1", issuedOrdinal=1, clientAccepted=true, clientAcceptedOrdinal=2,
                serverGoOrdinal=3, status="go_no_result"}}},
    }
    entry.state.decisionId = entry.decisionId
    entry.observedActualOutcome.actions[1].clientAccepted = false
    assert(not bridge.OnActualActionMaterialized(entry))
    entry.observedActualOutcome.actions[1].clientAccepted = true
    entry.state.track = "track_b"
    assert(not bridge.IsTrackAShadowExportEligible(entry))
    entry.state.track = "track_a"
    assert(bridge.IsTrackAShadowExportEligible(entry) and bridge.OnActualActionMaterialized(entry))
    assert(not bridge.OnActualActionMaterialized(entry))
    assert(BrainOfCatCharacterDB.trackAShadowExportV1.count == 1)
    assert(entry.shadowSample.trackAExportEligible and not entry.shadowSample.counted)
    assert(BrainOfCatCharacterDB.shadowSmokeV2 == legacy and legacy.count == 5 and legacy.lastDecisionId == "fury")
end

do
    -- P0-08. Missing and stale Cat2 fields must disarm both DW and Shadow.
    live, dw = false, true
    ctx.meleeCountLower, ctx.meleeCountUpper = 2, 2
    p.power, p.gcd, p.targetPercentHealth = 15, 0, 10
    emit("PLAYER_EQUIPMENT_CHANGED", 17)
    local function invalid()
        local state = snapshot()
        assert(not brain.PrepareInactiveFuryShadow(state, ctx))
        assert(not brain.Propose("fury_warrior_rule_baseline_v1", state, ctx))
        row = run()
        local entry = logs[table.getn(logs)]
        assert(not row.candidateAction and not entry.candidateShadow.proposalAvailable)
        assert(entry.shadowSample.status == "ineligible" and not entry.activePolicy.proposalAvailable)
    end
    for _, key in ipairs({"targetPercentHealthKnown", "rageKnown", "gcdKnown"}) do
        p[key] = false
        invalid()
        p[key] = nil
    end
    p.gcd, p.targetHealth, p.targetPercentHealth = nil, nil, nil
    invalid()
    p.gcd, p.targetPercentHealth, p.power, p.lastRefreshTime = 0, 55, 70, now - 9
    ctx.gcd, ctx.rage, ctx.targetPercentHealth = 0, 70, 55
    invalid()
    ctx.gcd, ctx.rage, ctx.targetPercentHealth = nil, nil, nil
    p.lastRefreshTime = now
    row = run()
    assert(row.candidateAction == "warrior_cleave" and logs[table.getn(logs)].candidateShadow.proposalAvailable)
    local stale = snapshot()
    now = now + 0.51
    assert(not brain.PrepareInactiveFuryShadow(stale, ctx))
    assert(not brain.Propose("fury_warrior_rule_baseline_v1", stale, ctx))
    p.lastRefreshTime = nil

    -- P0-09. Two nearby enemies do not make an out-of-reach Execute legal.
    dw, live = false, true
    emit("PLAYER_EQUIPMENT_CHANGED", 16)
    local range, casts = UnitXP, castCount
    function UnitXP() return 4 end
    p.power, p.targetPercentHealth = 15, 10
    assert(not snapshot().actionReady["warrior.execute"])
    row = run()
    assert(not row.submittedAction and row.candidateAction ~= "warrior.execute" and casts == castCount)
    UnitXP, Cat2.GetSpellCooldown = range, oldCooldown
    p.targetPhysicalImmune, p.power, p.stance, p.targetPercentHealth = true, 35, 2457, 60
    assert(not snapshot().actionReady["warrior.sweeping_strikes"])
    row = run()
    assert(not row.candidateAction and not row.submittedAction and casts == castCount)
    p.targetPhysicalImmune = nil
end

-- P0-03. The stack decrements synchronously while the cooldown still
-- reads ready. Repeated evaluations must not spend a second Juju.
do
    local count = 0
    function GetContainerNumSlots(bag) if bag == 0 then return 1 end return 0 end
    function GetContainerItemLink() return "|Hitem:12450:0|h[Juju]|h" end
    function GetContainerItemInfo() return "icon", 3 - count end
    function GetContainerItemCooldown() return 0, 0, 1 end
    function UseContainerItem(bag, slot)
        count = count + 1
        arg5 = 12450
        emit("SPELL_CAST_EVENT", 1, 16322)
        arg5 = nil
    end
    emit("BAG_UPDATE")
    ctx.pressId, ctx.meleeCountLower, ctx.meleeCountUpper = "one", 1, 1
    p.power, p.stance = 15, 2458
    function Cat2.GetSpellCooldown() return 9 end
    row = run()
    assert(row.receipt == "accepted" and row.submittedAction == "item.juju_flurry")
    for i = 1, 3 do
        row = run()
        assert(not row.submittedAction and count == 1)
    end
    ctx.pressId, now = "two", now + 0.2
    row = run()
    assert(row.submittedAction ~= "item.juju_flurry" and count == 1)
    ctx.pressId, now = "three", now + 60
    row = run()
    assert(row.receipt == "accepted" and count == 2)
end

do
    -- Check the actual checkpoint output before JSON encoding.
    dofile(addon .. "ShadowCheckpoint.lua")
    local checkpoint = BrainOfCat.ShadowCheckpoint
    checkpoint.SessionId, checkpoint.PullId = "session", "pull"
    local gcd
    BrainOfCat.TimerCalibrationDebug = {JsonEncode=function(doc)
        gcd = doc.fields["timers.gcd_remaining_ms"]
        return "{}"
    end}
    function WriteCustomFile() return true end
    for _, known in ipairs({false, true}) do
        now = now + 6
        checkpoint.OnDecisionState({inCombat=true, observedAt=now, gcdKnown=known, gcd=0})
        assert(checkpoint.Flush())
        if known then assert(gcd.value == 0 and gcd.quality == "PARTIAL")
        else assert(gcd.value == nil and gcd.quality == "MISSING") end
    end
end

Cat2, GetActionText, IsCurrentAction, UnitXP, GetInventoryItemLink = nil, nil, nil, nil, nil
local missing = brain.BuildState({})
assert(missing.track == "unknown" and not missing.queuedSwingKnown and not missing.targetPercentHealthKnown)
assert(not missing.gcdKnown and not missing.rageKnown and not missing.sweepingStrikesCooldownKnown)
