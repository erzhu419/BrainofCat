
-- Pure controller kernel. The compiler supplies only validated policy data
-- and native action identities. There is no game API or execution path here.
BrainOfCat = BrainOfCat or {}
BrainOfCat.TrackAPolicyBrain = BrainOfCat.TrackAPolicyBrain or {}
local A = BrainOfCat.TrackAPolicyBrain
A.Policy = policy
local WW, SS, BR = "warrior.whirlwind", "warrior.sweeping_strikes", "warrior.bloodrage"
local SLAM, EXECUTE, HAM = "warrior.slam", "warrior.execute", "warrior.hamstring"
local BATTLE, BERSERKER = "warrior.battle_stance", "warrior.berserker_stance"
local CLEAVE, HS = "warrior.cleave", "warrior.heroic_strike"

local function copy(src)
    local t = {}
    for k, v in pairs(src) do
        if type(v) == "table" then t[k] = copy(v) else t[k] = v end
    end
    return t
end

local function known(s, key, afterMs)
    if s.nowMsKnown == false or s[key .. "Known"] ~= true or s[key] == nil then return false end
    if key == "targetMaxHealth" and (s[key] <= 100 or s.targetHealthUnits == "percent"
        or s.targetMaxHealthEstimated) then return false end
    local meta = s.fieldMeta and s.fieldMeta[key]
    if meta and meta.known ~= true then return false end
    -- A cached field always keeps its own observation time. Standalone
    -- observations without separate metadata are sampled at nowMs.
    local source = meta or s
    local stamp = source.observedAtMs
    if stamp == nil and type(source.observedAt) == "number" then
        stamp = math.floor(source.observedAt * 1000 + 0.5)
    end
    if stamp == nil and not meta and s.observedAt == nil then stamp = s.nowMs end
    return type(stamp) == "number" and stamp <= s.nowMs and s.nowMs - stamp <= 500
        and (afterMs == nil or stamp > afterMs)
end

function A.RequiredObservationsKnown(s, forExport)
    for _, key in ipairs(required) do
        if not known(s, key) then return false, key end
    end
    for _, key in ipairs({"meleeCountLower", "sweepingCost", "inCombat", "slamCastState"}) do
        if (forExport or s[key .. "Known"] ~= nil) and not known(s, key) then return false, key end
    end
    if forExport then
        if s.observationsComplete == false or not known(s, "targetMeleeRange") then return false end
        if s.meleeCountLower < 2 then
            return s.meleeCountLower == 1 and known(s, "meleeCountUpper") and s.meleeCountUpper == 1
        end
    end
    return true
end

local function seen(m, action)
    local used = m.seenActions
    return used[action] or (queues[action] and (used[HS] or used[CLEAVE] or used.cancel_queue))
end

local function waveAge(s)
    for _, key in ipairs({"waveAgeMs", "encounterAgeMs", "combatAgeMs"}) do
        if known(s, key) and s[key] >= 0 then return s[key] end
    end
    return nil
end

local function targetAge(s)
    -- Legacy snapshots carried a single clock. A missing target observation
    -- in a new snapshot cannot borrow the encounter's age.
    if s.targetCombatAgeMsKnown ~= nil or s.targetCombatAgeMs ~= nil then
        if known(s, "targetCombatAgeMs") then return s.targetCombatAgeMs end
    elseif s.combatAgeMsKnown then return s.combatAgeMs end
    return -1
end

local function allowed(grants, key)
    return grants[key] ~= false
end

local function validTarget(key)
    return type(key) == "string" and string.find(key, "^target:[a-zA-Z0-9]+$") ~= nil
end

local function exitOption(m, now, finishedSlam)
    m.activeOption, m.optionPhase, m.lastExitMs = false, "", now
    m.optionEnteredMs, m.optionDeadlineMs = 0, 0
    m.finishedSlam = finishedSlam or false
end

-- Accepted actions and acknowledged waits advance the same option machine.
local function advanceOption(m, variant, phase, now, deadline)
    if not phase or phase == "exit" then
        exitOption(m, now)
    else
        if not m.activeOption then
            m.optionEnteredMs, m.optionDeadlineMs = now, deadline
        end
        m.activeOption, m.optionPhase = variant, phase
    end
end

function A.NewMemory()
    return {
        macroCursor = {}, macroStock = copy(policy.macro_stock),
        activeOption = false, optionEnteredMs = 0, optionDeadlineMs = 0, optionPhase = "",
        lastExitMs = -1, finishedSlam = false, pendingProposal = false, waveId = false, waveStartMs = 0,
        encounterEpoch = false, waveClockKnown = false, openerDone = false,
        hasNextWave = false, serial = 0, targetEpoch = false, equipmentEpoch = false,
        trinketLockUntilMs = 0, pressId = false, seenActions = {},
    }
end

function A.Commit(memory, proposalId, receipt)
    local m = copy(memory)
    local p = m.pendingProposal
    if not p or proposalId ~= p.proposalId or not receipt
        or (receipt.proposalId ~= nil and receipt.proposalId ~= proposalId)
        or (receipt.action ~= nil and receipt.action ~= p.action) then return m end
    if receipt.accepted == false then m.pendingProposal = false end
    if receipt.accepted ~= true then return m end
    m.pendingProposal = false
    if seen(m, p.action) then return m end
    m.seenActions[p.action] = true
    if p.action == BERSERKER then m.openerDone = true end
    local r = p.resource
    if r then
        m.macroCursor[r] = (m.macroCursor[r] or 0) + 1
        if m.macroStock[r] then m.macroStock[r] = m.macroStock[r] - 1 end
    end
    if p.lockMs > 0 then m.trinketLockUntilMs = p.submittedAtMs + p.lockMs end
    if p.variant then advanceOption(m, p.variant, p.phase, p.atMs, p.deadline) end
    return m
end

function A.Reconcile(memory, s)
    local m, now = copy(memory), s.nowMs
    local wave = 1
    if s.waveId ~= nil then wave = s.waveId
    elseif s.waveIndex ~= nil then wave = s.waveIndex
    elseif s.checkpointPullId ~= nil then wave = s.checkpointPullId end
    local changed, equipmentChanged = false, false
    for _, k in ipairs({"targetEpoch", "equipmentEpoch"}) do
        if s[k] ~= nil then
            if m[k] ~= false and m[k] ~= s[k] then
                changed = true
                if k == "equipmentEpoch" then equipmentChanged = true end
            end
            m[k] = s[k]
        end
    end
    local encounter, age = s.encounterEpoch or m.encounterEpoch, waveAge(s)
    if wave ~= m.waveId or encounter ~= m.encounterEpoch then
        changed = m.waveId ~= false or changed
        -- A new wave starts with fresh option offers, including on this tick.
        exitOption(m, -1)
        m.encounterEpoch, m.waveStartMs, m.waveClockKnown, m.openerDone = encounter, now, false, false
        m.waveId, m.macroCursor, m.hasNextWave = wave, {}, false
    end
    if age and (not m.waveClockKnown or now - age < m.waveStartMs) then
        m.waveStartMs, m.waveClockKnown = now - age, true
    end
    if m.waveClockKnown and (now - m.waveStartMs >= policy.macro_windows_ms.s5_opener
        or (s.inCombat and known(s, "stance") and s.stance == 2458)) then m.openerDone = true end
    -- Invalidate old cast evidence on target switches. Committed stance,
    -- queue and Slam options recheck the new observation before acting.
    if m.activeOption and (equipmentChanged or (changed and (m.pendingProposal or m.activeOption == "O4"))) then
        exitOption(m, now)
    end
    -- A changed epoch or a reversed clock breaks the association itself.
    -- Otherwise a matching receipt or fresh cast evidence beats the timeout.
    local status, reason
    if m.pendingProposal then
        if changed or now < m.pendingProposal.submittedAtMs then
            m.pendingProposal = false
            status, reason = "expired", "expired_or_invalidated"
        elseif s.receipt then
            m = A.Commit(m, s.receipt.proposalId, s.receipt)
            if not m.pendingProposal and s.receipt.accepted == false then
                status, reason = "rejected", s.receipt.reason or "rejected"
            end
        end
    end
    local p = m.pendingProposal
    if p then
        local key, submitted = p.action, p.submittedAtMs
        local advanced = p.slamGeneration ~= false and (s.slamEventGeneration or -1) > p.slamGeneration
        -- A newer cast event can occur within the same millisecond.
        local afterCast = advanced and submitted - 1 or submitted
        local slamEvent = key == SLAM and known(s, "slamCastState", afterCast)
            and (p.slamGeneration == false or advanced)
        if (stances[key] and known(s, "stance", submitted) and s.stance == stances[key])
            or (queues[key] and known(s, "queuedSwing", submitted) and s.queuedSwing == queues[key])
            or (slamEvent and (s.slamCastState == "started" or s.slamCastState == "delayed"
                or s.slamCastState == "completed"))
            or (key == "stop_cast" and (s.slamCastState == "canceled" or s.slamCastState == "idle")
                and s.slamRemainingMs == 0 and known(s, "slamCastState", afterCast)
                and known(s, "slamRemainingMs", afterCast))
            or (buffs[key] and known(s, buffs[key], submitted) and s[buffs[key]] == true)
            or (clocks[key] and known(s, clocks[key], submitted) and s[clocks[key]] > 1.5) then
            m = A.Commit(m, p.proposalId, {accepted = true})
        elseif slamEvent and (s.slamCastState == "failed" or s.slamCastState == "canceled") then
            m.pendingProposal = false
            status, reason = "rejected", s.slamCastState
        elseif now - submitted >= 1500 then
            m.pendingProposal = false
            status, reason = "expired", "expired_or_invalidated"
        end
    end
    -- The adapter may reconcile before Resolve. Carry Phase 2's one
    -- immediate re-entry opportunity through both calls.
    if m.activeOption == "O2" and known(s, "slamRemainingMs") then
        -- Observed pushback can extend a cast past the fallback deadline.
        if s.slamRemainingMs == 0 then exitOption(m, now, true) end
    elseif m.activeOption and now > m.optionDeadlineMs + 1500 then
        exitOption(m, now)
    end
    if memory.pendingProposal and not status then
        status = m.pendingProposal and "pending" or "accepted"
    end
    return m, status, reason
end

-- WarriorEvil with the pinned Phase 1 Cat profile. A ready check is distinct
-- from a priority reservation (notably WW < 1500 ms and Battle rage pooling).
local function cat(s, ready, cost, blocked, grants)
    if s.physicalRetargetKnown == true and s.physicalRetarget then
        return s.physicalRetarget
    end
    local function choose(key)
        if ready(key) then return key end
        return nil
    end
    local rage = s.rage
    local battle, berserker = s.stance == 2457, s.stance == 2458
    local close = s.targetMeleeRangeKnown == true and s.targetMeleeRange == true
    local aoe = s.meleeCountLower >= 2
    local single = s.meleeCountLower == 1 and s.meleeCountUpper == 1
    local execute = s.targetPercentHealth < 20
    local early = execute and s.targetIsCatBossLike == false
    local soon = s.whirlwindCooldown < 1.5
    local ww = soon and close and berserker and rage >= (s.whirlwindCost or 25)
    local sweep = aoe and not blocked("sweeping_strikes")
        and s.sweepingStrikesCooldownKnown == true and s.sweepingStrikesCooldown == 0
        and s.sweepingActiveKnown == true and s.sweepingActive == false
        and (battle or not s.inCombat or (rage >= cost and rage < 50))

    if s.slamRemainingMs > 0 then
        if allowed(grants, "stop_cast") and ((sweep and not battle) or (aoe and ww) or early) then
            return "stop_cast"
        end
        return nil
    end
    if s.inCombat then
        if close then
            if targetAge(s) > 3000 then
                if ready("trinket.13") then return "trinket.13" end
                if ready("trinket.14") then return "trinket.14" end
            end
            if ready("item.juju_flurry") then return "item.juju_flurry" end
            if ready("item.mighty_rage_potion") then return "item.mighty_rage_potion" end
            if ready("item.goblin_sapper_charge") then return "item.goblin_sapper_charge" end
            if (rage >= 10 or (s.dreadnaughtPieceCount or 0) >= 2)
                and ready("warrior.death_wish") then return "warrior.death_wish" end
        end
        if ready("warrior.recklessness") then return "warrior.recklessness" end
    end
    if battle and rage > 4 and ready("warrior.overpower") then return "warrior.overpower" end
    if sweep then
        if not battle then return choose("warrior.battle_stance") end
        if rage >= cost then return choose("warrior.sweeping_strikes") end
        if s.inCombat then return choose("warrior.bloodrage") end
        return nil
    end
    if s.battleShoutActiveKnown == true and s.battleShoutActive == false
        and rage > 9 and ready("warrior.battle_shout") then return "warrior.battle_shout" end
    if not berserker and s.inCombat then return choose("warrior.berserker_stance") end
    if s.inCombat and close and berserker and soon and rage < 25
        and ready("warrior.bloodrage") then return "warrior.bloodrage" end

    local cleave, heroic = s.cleaveCost or 20, s.heroicStrikeCost or 12
    local threshold = 15 + (aoe and cleave or heroic)
    if soon then threshold = threshold + (s.whirlwindCost or 25) end
    if (s.queuedSwing == "CLEAVE" or s.queuedSwing == "HEROIC_STRIKE")
        and s.queueActive ~= false then
        local queued = s.queuedSwing == "CLEAVE" and cleave or heroic
        if rage < 15 + queued and rage <= threshold then
            if allowed(grants, "cancel_queue") then return "cancel_queue" end
            return nil
        end
    end
    if (aoe or single) and s.queuedSwing == "KEEP" and not execute and rage > threshold then
        local strike = aoe and "warrior.cleave" or "warrior.heroic_strike"
        if ready(strike) then return strike end
    end
    if aoe and ww then return choose("warrior.whirlwind") end
    if early then return choose("warrior.execute") end

    local flurry = s.flurryActiveKnown == true and s.flurryActive == true
    local remaining = s.mainHandSwingRemainingKnown == true and s.mainHandSwingRemaining
    local slam = close and berserker and rage >= 15 and remaining and ready("warrior.slam")
    if flurry and remaining and remaining >= 2 then
        if slam then return "warrior.slam" end
        return nil
    end
    if ww then return choose("warrior.whirlwind") end
    if execute and rage >= (s.executeCost or 13) then return choose("warrior.execute") end
    if s.flurryActiveKnown ~= true then return nil end
    if flurry then
        if slam and remaining >= 0.9 then return "warrior.slam" end
        return nil
    end
    if rage > 9 and s.whirlwindCooldown >= 1.4 and ready("warrior.hamstring") then
        return "warrior.hamstring"
    end
    if slam and remaining > 1.8 then return "warrior.slam" end
    return nil
end

local function readiness(s, m, grants, cost, mask)
    local readyMap, locks = s.actionReady or {}, {}
    local lock = math.max(m.trinketLockUntilMs, s.trinketLockUntilMs or 0)
    for slot = 13, 14 do
        local item = s.equipped and s.equipped[tostring(slot)]
        if item then locks["trinket." .. slot] = trinkets[tostring(item)] end
    end
    local function blocked(r)
        return mask[r] or grants[r] == false or grants[actionKeys[r]] == false or (m.macroStock[r] or 1) <= 0
    end
    local function ready(key)
        local r = resources[key]
        if (r and blocked(r)) or not allowed(grants, key) or readyMap[key] == false then return false end
        if melee[key] and not (s.targetMeleeRangeKnown and s.targetMeleeRange == true) then return false end
        if channels[key] == "gcd" and s.gcd > 0 then return false end
        local clock = clocks[key]
        if clock then
            if not known(s, clock) or s[clock] ~= 0 then return false end
        elseif readyMap[key] ~= true then return false end
        if string.sub(key, 1, 8) == "trinket." then
            return locks[key] and (locks[key] == 0 or s.nowMs >= lock)
        elseif key == SS then
            return s.meleeCountLower >= 1 and s.stance == 2457 and s.rage >= cost
                and s.sweepingActiveKnown and not s.sweepingActive
        elseif key == WW then
            return s.meleeCountLower >= 1 and s.stance == 2458 and s.rage >= (s.whirlwindCost or 25)
        elseif key == "warrior.death_wish" then
            return s.rage >= 10 or (s.dreadnaughtPieceCount or 0) >= 2
        elseif key == "warrior.recklessness" or key == "warrior.berserker_rage" then
            return s.stance == 2458
        elseif stances[key] then return s.stance ~= stances[key]
        elseif key == HS or key == CLEAVE then
            local price = key == CLEAVE and (s.cleaveCost or 20) or (s.heroicStrikeCost or 12)
            return s.queuedSwing == "KEEP" and s.rage >= price
        elseif key == SLAM then
            return s.rage >= 15
        end
        return key ~= EXECUTE or (s.targetPercentHealth <= 20 and s.rage >= (s.executeCost or 13))
    end
    return ready, blocked, locks
end

local function matches(rule, features, upper)
    for _, term in ipairs(rule.predicates) do
        local key, op, threshold = term[1], term[2], term[3]
        local value = features[key]
        if key == "melee_count" and op == "<=" then value = upper end
        if value == nil or (op == "<=" and value > threshold)
            or (op == ">=" and value < threshold) then return false end
    end
    return true
end

local function bit(value)
    if value then return 1 end
    return 0
end

local function options(s, m, base, swing)
    if m.activeOption then return {m.activeOption} end
    local f = {
        rage = s.rage, melee_count = s.meleeCountLower, target_hp_pct = s.targetPercentHealth,
        berserker = bit(s.stance == 2458), ww_cd_ms = s.whirlwindCooldown * 1000,
        gcd_remaining_ms = s.gcd * 1000, wave_age_ms = s.nowMs - m.waveStartMs,
        queued = bit(s.queuedSwing ~= "KEEP"), base_slam = bit(base == SLAM),
        base_queue = bit(base == HS or base == CLEAVE), base_wait = bit(not base),
        base_major = bit(resources[base] and base ~= BR), mh_swing_remaining_ms = swing,
    }
    if known(s, "targetMaxHealth") then f.target_max_hp = s.targetMaxHealth end
    if known(s, "targetIsConfirmedBoss") then f.is_boss = bit(s.targetIsConfirmedBoss) end
    if s.flurryActiveKnown then f.flurry = bit(s.flurryActive) end
    local variants, ordinary, first = {}, nil, nil
    for _, rule in ipairs(policy.option_rules) do
        if matches(rule, f, s.meleeCountUpper) then
            table.insert(variants, rule.option_id)
            if rule.option_id == "O3" and not ordinary then ordinary = table.getn(variants) end
            if rule.option_id == "O3_WW_FIRST" and not first then first = table.getn(variants) end
        end
    end
    if policy.o3_ww_first_tiebreak and ordinary and first then
        table.remove(variants, first)
        if first < ordinary then ordinary = ordinary - 1 end
        table.insert(variants, ordinary, "O3_WW_FIRST")
    end
    return variants
end

local function sweepingStep(s, m, v, cost, base, ready, blocked, finish, swing, canCleave, route)
    local active = m.activeOption
    local deadline = active and m.optionDeadlineMs or s.nowMs + 3000
    local bridge = s.inCombat and ready(BR)
    local retained = s.stance == 2457 and s.rage or math.min(25, s.rage)
    local path = retained >= cost or bridge
        or (s.queuedSwing == "KEEP" and swing and swing <= deadline - s.nowMs)
    local precast = policy.allow_1t_precast and route.precast == true and s.v30Active
        and s.sweepingConsumeWithoutSecondary == false and s.rage <= 35
    local allowed = not blocked("sweeping_strikes") and s.sweepingStrikesCooldownKnown
        and s.sweepingStrikesCooldown == 0 and s.sweepingActiveKnown and not s.sweepingActive
        and (s.meleeCountLower >= 2 or precast) and s.nowMs <= deadline
    if active and m.optionPhase == "cleave" and not blocked("sweeping_strikes") and s.nowMs <= deadline
        and s.queuedSwing == "CLEAVE" and s.queueActive ~= false
        and (not known(s, "lastMhSwingMs") or s.lastMhSwingMs <= m.optionEnteredMs) then
        if base == BATTLE or base == "cancel_queue" or base == HS then base = nil end
        return finish(base, v, "cleave", deadline)
    end
    if active and (not allowed or not path or m.optionPhase == "return") then
        if s.stance ~= 2457 then return finish(base, v) end
        if ready(BERSERKER) then return finish(BERSERKER, v) end
        return finish(base, v, "return", deadline)
    end
    if not allowed or not path or (not active and v == "O3_WW_FIRST" and not ready(WW)) then
        return nil
    end
    if not active and ready(WW) and (v == "O3_WW_FIRST" or (s.meleeCountLower >= 2 and s.rage >= 40)) then
        return finish(WW, v, "", deadline)
    end
    if canCleave and s.stance ~= 2457 and s.rage > 50 and s.whirlwindCooldown > 0 and swing <= 600 then
        return finish(CLEAVE, v, "cleave", deadline)
    end
    if ready(SS) then return finish(SS, v, "return", deadline) end
    if ready(BATTLE) then return finish(BATTLE, v, m.optionPhase, deadline) end
    if s.stance == 2457 and s.rage < cost and bridge then return finish(BR, v, m.optionPhase, deadline) end
    if base == HS or base == CLEAVE or base == BERSERKER then base = nil end
    return finish(base, v, m.optionPhase, deadline)
end


local function queueStep(s, m, base, ready, finish, grants, swing, ww, wwCost, pack, reserve, canCleave)
    local active = m.activeOption == "O1"
    if not active and resources[base] then return nil end
    local cleave, heroic = s.cleaveCost or 20, s.heroicStrikeCost or 12
    local filler = base == BATTLE or base == HAM or base == HS or base == CLEAVE
    if not pack then
        if ww <= 750 and s.rage < wwCost + heroic and (not base or filler) and (base ~= HS or s.rage < 55) then
            if ready(WW) then return finish(WW, "O1") end
            return finish(nil, "O1")
        end
        if active then return finish(base, "O1") end
        return nil
    end
    local cancel = s.queuedSwing ~= "KEEP" and s.queueActive ~= false and swing
        and s.rage < reserve + (s.queuedSwing == "CLEAVE" and cleave or heroic)
    if ready(WW) then return finish(WW, "O1") end
    if not (active or canCleave or cancel or base == BATTLE or base == CLEAVE or base == HS
        or (ww <= 1500 and (base == SLAM or base == HAM))) then return nil end
    if ww <= 1500 then
        if cancel then
            if allowed(grants, "cancel_queue") then return finish("cancel_queue", "O1", "", s.nowMs + 250) end
            return finish(nil, "O1")
        end
        if ready(BERSERKER) then return finish(BERSERKER, "O1", "", s.nowMs + 250) end
        if base == BATTLE or base == SLAM or base == HAM then return finish(nil, "O1") end
    end
    if canCleave and (not base or filler) then return finish(CLEAVE, "O1") end
    if (base == CLEAVE or base == HS) and s.rage < reserve + (base == CLEAVE and cleave or heroic) then
        return finish(nil, "O1")
    end
    return finish(base, "O1")
end


local function optionStep(s, m, d, base, cost, ready, blocked, finish, route, grants, uses)
    local swing
    if s.mainHandSwingRemainingKnown then swing = s.mainHandSwingRemaining * 1000 end
    local ww, wwCost = s.whirlwindCooldown * 1000, s.whirlwindCost or 25
    local hp, casting = s.targetPercentHealth, s.slamRemainingMs > 0
    local reserve = math.max(15, hp <= 22 and (s.executeCost or 13) or 0)
    if ww <= math.max(1500, swing or 0) then reserve = math.max(reserve, wwCost) end
    local pack = s.meleeCountLower >= 2
    local canCleave = pack and not seen(m, CLEAVE) and ready(CLEAVE) and swing
        and s.rage >= reserve + (s.cleaveCost or 20)
    for _, v in ipairs(options(s, m, base, swing)) do
        if v == "WAIT" then return finish(nil, v) end
        -- O5 checks the post-macro choice against the same native LONG
        -- resources as the declared boss reservation.
        if v == "O5" and m.hasNextWave and known(s, "waveTtkMs") and s.waveTtkMs > 0
            and s.waveTtkMs <= 5000 and not casting and longResources[resources[base]] then
            for held in pairs(longResources) do d.resourceMask[held] = true end
            d.macroMode = "HOLD"
            local alternative
            for _, key in ipairs(uses) do
                if ready(key) then alternative = key break end
            end
            alternative = alternative or cat(s, ready, cost, blocked, grants)
            if alternative == "cancel_queue" then alternative = nil end
            local result = finish(alternative, v)
            result.outcome = "HOLD"
            return result
        elseif v == "O2" then
            local emergency = hp <= 2 or (ready(EXECUTE) and s.slamRemainingMs - s.gcd * 1000 > 300)
            if casting and (m.activeOption or emergency or base == "stop_cast" or (pack and ready(WW))) then
                if allowed(grants, "stop_cast") and (emergency or (pack and ready(WW))) then
                    return finish("stop_cast", v)
                end
                return finish(nil, v, "", s.nowMs + 4000)
            end
            if not casting and not pack and ready(SLAM) then
                if base == SLAM and (ready(EXECUTE) or ready(WW)) then
                    return finish(ready(EXECUTE) and EXECUTE or WW, v)
                end
                local durable = s.targetIsCatBossLike or (known(s, "targetMaxHealth") and s.targetMaxHealth >= 25000)
                if base == SLAM or ((not base or base == HAM) and ww > 500 and hp > 20.5 and durable) then
                    local projected = known(s, "projectedSlamHpPct") and s.projectedSlamHpPct or hp
                    if base == SLAM and projected <= 20 then return finish(nil, v) end
                    if base ~= SLAM and projected <= 20.5 then return finish(base, v) end
                    return finish(SLAM, v, "", s.nowMs + 4000)
                end
            end
        elseif not casting then
            if v == "O3" or v == "O3_WW_FIRST" then
                local result = sweepingStep(s, m, v, cost, base, ready, blocked, finish, swing, canCleave, route)
                if result then return result end
            elseif v == "O1" then
                local result = queueStep(s, m, base, ready, finish, grants, swing, ww, wwCost, pack, reserve, canCleave)
                if result then return result end
            elseif v == "O4" and policy.allow_o4 and pack and hp > 20 and not ready(WW)
                and not resources[base] and known(s, "o4Target") and validTarget(s.o4Target)
                and s.o4ReturnVisible and s.o4InRange
                and known(s, "o4ProjectedHealth") and s.o4ProjectedHealth > 600
                and s.o4ExecuteEligible and s.targetGUID then
                return finish(s.o4Target, v)
            end
        end
    end
    return finish(base)
end

local function macro(s, m, route, grants, mask, ready, blocked)
    local casting = s.slamRemainingMs > 0
    local age, windows = s.nowMs - m.waveStartMs, policy.macro_windows_ms
    local universal = policy.macro_template == "UNIVERSAL_TRACK_A_V2"
    local save = policy.declared_route_template == "SAVE_LONG_FOR_BOSS"
        and (route.routeMode or grants.routeMode) == "save_long_for_boss"
    local confirmed = known(s, "targetIsConfirmedBoss") and s.targetIsConfirmedBoss == true
    local visibleBoss = confirmed or (known(s, "activeBossPresent") and s.activeBossPresent == true)
    local boss = visibleBoss or s.targetIsCatBossLike == true
    local single = s.meleeCountLower == 1 and s.meleeCountUpperKnown and s.meleeCountUpper == 1
    local battle = universal and single and s.stance == 2457 and not m.openerDone
        and m.waveClockKnown and age >= 0 and age <= windows.battle_opener
    local s5 = policy.s5_opener_stance_first and confirmed and single and s.inCombat
        and m.waveClockKnown and age >= 0 and age < windows.s5_opener and not m.openerDone
    if battle or s5 then mask.bloodrage, mask.mighty_rage_potion = true, true end
    if s5 then mask.death_wish = true end
    local late = universal and m.hasNextWave and not boss and known(s, "waveTtkMs")
        and s.waveTtkMs > 0 and s.waveTtkMs <= windows.late_trash
    local pack = universal and s.meleeCountLower >= 3
        and (not boss or (m.waveClockKnown and age >= 0 and age <= windows.boss_pack))
    local uses = {}
    -- Ordered native nominations. A hold masks the resource in both the
    -- expert and its options, even when no other resource is usable.
    for _, r in ipairs(macroPriority) do
        if (save and longResources[r] and not visibleBoss) or (late and routeBurst[r]) then
            mask[r] = true
        elseif not casting and ((save and longResources[r] and visibleBoss) or (pack and packBurst[r])) then
            table.insert(uses, actionKeys[r])
        end
    end
    for _, rule in ipairs(policy.macro_rules) do
        local r = rule.resource
        if not blocked(r) and (not rule.route or rule.route == route.id)
            and (not rule.occurrence or rule.occurrence == (m.macroCursor[r] or 0))
            and (not rule.expires_ms or age < rule.expires_ms) then
            local delayed = age < (rule.delay_ms or 0)
                and (not rule.trigger_min_targets or s.meleeCountLower < rule.trigger_min_targets)
            if delayed or rule.mode == "HOLD" then mask[r] = true
            elseif rule.mode == "USE" and not casting and (r ~= "sweeping_strikes" or s.meleeCountLower >= 2) then
                table.insert(uses, actionKeys[r])
            end
        end
    end
    if (battle or s5) and not casting and ready(BERSERKER) then return BERSERKER, uses end
    for _, key in ipairs(uses) do
        if ready(key) then return key, uses end
    end
    return nil, uses, pack and not casting and not blocked("sweeping_strikes")
end


function A.Resolve(snapshot, memory, permissions)
    local s, grants, mask = {}, permissions or {}, {}
    for key, value in pairs(snapshot) do s[key] = value end
    local d = {
        outcome = "DELEGATE", proposalId = false, action = false, channel = false, macroMode = "DELEGATE",
        optionVariant = false, resourceMask = mask, delegateReason = false, baseAction = false,
    }
    if not s.nowMs or s.nowMsKnown == false or (s.track and s.track ~= "track_a") then
        d.nextMemory = copy(memory)
        d.delegateReason = "missing_clock_or_track"
        return d
    end
    local m, route = A.Reconcile(memory, s), grants.declaredRoute or {}
    d.nextMemory = m
    if m.pendingProposal then
        d.outcome, d.proposalId = "PENDING", m.pendingProposal.proposalId
        return d
    end
    local press = s.pressId or s.decisionId or s.nowMs
    if press ~= m.pressId then m.pressId, m.seenActions = press, {} end
    m.hasNextWave = route.hasNextWave == true or (route.hasNextWave == nil and grants.hasNextWave == true)
    local complete, missing = A.RequiredObservationsKnown(s)
    if not complete then
        d.delegateReason = "unknown_" .. missing
        return d
    end
    if s.meleeCountUpperKnown ~= nil and not known(s, "meleeCountUpper") then
        s.meleeCountUpper = nil
    end
    if not known(s, "targetIsCatBossLike") then s.targetIsCatBossLike = nil end
    local n = s.meleeCountLower or 0
    local single = n == 1 and s.meleeCountUpper == 1
    if s.targetExists ~= true or s.targetCanAttack ~= true or s.targetIsDead ~= false
        or (s.queuedSwing ~= "KEEP" and s.queuedSwing ~= "CLEAVE" and s.queuedSwing ~= "HEROIC_STRIKE")
        or not (single or n >= 2) or (s.meleeCountUpper and s.meleeCountUpper < n)
        or s.slamCastState == "pending" or s.slamCastState == "unknown" then
        d.delegateReason = "uncertain_target_or_cast"
        return d
    end
    for _, key in ipairs({"sweepingActive", "battleShoutActive", "flurryActive", "combatAgeMs",
        "sweepingStrikesCooldown", "targetMeleeRange", "mainHandSwingRemaining", "physicalRetarget"}) do
        s[key .. "Known"] = known(s, key)
    end
    if s.physicalRetargetKnown and not validTarget(s.physicalRetarget) then
        d.delegateReason = "invalid_target"
        return d
    end
    if s.targetPhysicalImmune and not s.physicalRetargetKnown then
        d.delegateReason = "physical_immunity"
        return d
    end
    local cost = s.sweepingCost or policy.sweeping_cost_default
    if cost == 0 then cost = 30 end
    if (cost ~= 20 and cost ~= 30) or s.sweepingCostKnown == false then
        d.delegateReason = "unknown_sweepingCost"
        return d
    end
    local ready, blocked, locks = readiness(s, m, grants, cost, mask)
    local base = cat(s, ready, cost, blocked, grants)
    d.baseAction = base or false
    local function finish(action, variant, phase, deadline)
        d.optionVariant = variant or false
        if action and (not allowed(grants, action) or seen(m, action)) then
            d.outcome = "WAIT"
            return d
        end
        d.action = action or false
        d.channel = channels[action] or (action and "target") or false
        if variant then d.outcome = action and "ACTION" or "WAIT"
        elseif d.macroMode == "USE" then d.outcome = "ACTION"
        elseif next(mask) then d.outcome = "HOLD"
        else d.delegateReason = "cat" end
        if action then
            m.serial = m.serial + 1
            d.proposalId = policy.policy_id .. "/" .. tostring(s.decisionId or press) .. "/" .. m.serial
            m.pendingProposal = {
                proposalId = d.proposalId, action = action, atMs = s.nowMs,
                submittedAtMs = s.nowMs,
                slamGeneration = s.slamEventGeneration or false,
                variant = d.optionVariant, phase = phase or "exit", deadline = deadline or 0,
                resource = resources[action] or false, lockMs = locks[action] or 0,
            }
        elseif variant then
            advanceOption(m, variant, phase, s.nowMs, deadline)
        end
        return d
    end
    if s.physicalRetargetKnown and s.physicalRetarget then return finish(base) end
    local use, uses, prep = macro(s, m, route, grants, mask, ready, blocked)
    if use then
        d.macroMode, base = "USE", use
    elseif next(mask) then
        d.macroMode = "HOLD"
        base = cat(s, ready, cost, blocked, grants)
    end
    if not base and prep and s.sweepingStrikesCooldownKnown and s.sweepingStrikesCooldown == 0
        and s.sweepingActiveKnown and not s.sweepingActive then
        if ready(BATTLE) then base = BATTLE
        elseif s.stance == 2457 and s.inCombat and s.rage < cost and ready(BR) then base = BR end
    end
    -- HOLD only removes its named resources. Options see the same
    -- remaining approvals and vetoes as the masked Cat chooser.
    local finishedSlam = m.finishedSlam
    m.finishedSlam = false
    if not m.activeOption and not finishedSlam and m.lastExitMs == s.nowMs then return finish(base) end
    return optionStep(s, m, d, base, cost, ready, blocked, finish, route, grants, uses)
end
