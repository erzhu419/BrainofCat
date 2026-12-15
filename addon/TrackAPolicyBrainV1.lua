-- Cat2 adapter. GeneratedTrackAPolicyV1 attaches the pure controller here.
BrainOfCat.TrackAPolicyBrain = BrainOfCat.TrackAPolicyBrain or {}
local A = BrainOfCat.TrackAPolicyBrain
local brain = BrainOfCat.PolicyBrain

-- Personal and shared cooldowns in seconds, from trinket_cooldowns_v1.
-- Badge of the Swarmguard has no offensive trinket lock.
local trinkets = {
    [21670] = {180, 0}, [22954] = {120, 15}, [20130] = {360, 60},
    [23041] = {120, 20}, [21180] = {120, 20}, [23570] = {120, 20},
}
local consumables = {
    [12450] = "item.juju_flurry",
    [10646] = "item.goblin_sapper_charge",
    [13442] = "item.mighty_rage_potion",
}

local function itemId(api, owner, slot)
    if type(api) ~= "function" then return nil end
    local ok, link = pcall(api, owner, slot)
    if not ok or type(link) ~= "string" then return nil end
    local _, _, id = string.find(link, "item:([0-9]+)")
    return tonumber(id)
end

local function cooldown(api, owner, slot, now)
    if type(api) ~= "function" then return false end
    local ok, start, duration, enabled = pcall(api, owner, slot)
    if not ok or (enabled ~= 1 and enabled ~= true)
        or type(start) ~= "number" or type(duration) ~= "number"
        or start < 0 or duration < 0 then return false end
    return duration == 0 or start + duration <= now, start, duration
end

-- Cache location only. Recheck item identity and cooldown at observation and
-- submission, without traversing every bag on each keypress.
local locations
if type(CreateFrame) == "function" then
    local bagFrame = CreateFrame("Frame")
    bagFrame:RegisterEvent("BAG_UPDATE")
    bagFrame:RegisterEvent("PLAYER_ENTERING_WORLD")
    bagFrame:SetScript("OnEvent", function() locations = nil end)
end

local function bagLocations()
    local found = {}
    if type(GetContainerNumSlots) ~= "function" then return found end
    for bag = 0, 4 do
        local ok, count = pcall(GetContainerNumSlots, bag)
        if ok and type(count) == "number" then
            for slot = 1, count do
                local id = itemId(GetContainerItemLink, bag, slot)
                if consumables[id] then found[id] = {bag, slot} end
            end
        end
    end
    return found
end

local function consumableReady(id, loc, now)
    if not loc then return false end
    if itemId(GetContainerItemLink, loc[1], loc[2]) ~= id then
        locations = nil
        return false
    end
    return cooldown(GetContainerItemCooldown, loc[1], loc[2], now)
end

function A.ObserveCapabilities(state, context)
    local s = brain.CopyState(state)
    local now = s.observedAt or s.capturedAt or GetTime()
    s.actionReady = s.actionReady or {}
    s.equipped = s.equipped or {}
    local lock = s.trinketLockUntilMs or 0
    for slot = 13, 14 do
        local id = itemId(GetInventoryItemLink, "player", slot)
        s.equipped[tostring(slot)] = id
        local clock = trinkets[id]
        local ready, start, duration = cooldown(GetInventoryItemCooldown, "player", slot, now)
        if clock and clock[2] > 0 and duration == clock[1] then
            lock = math.max(lock, (start + clock[2]) * 1000)
        end
        s.actionReady["trinket." .. slot] = clock ~= nil and ready
    end
    if lock > now * 1000 then
        s.trinketLockUntilMs = lock
        for slot = 13, 14 do
            local clock = trinkets[s.equipped[tostring(slot)]]
            if clock and clock[2] > 0 then s.actionReady["trinket." .. slot] = false end
        end
    end
    locations = locations or bagLocations()
    local observed = locations
    s.itemLocations = {}
    for id, key in pairs(consumables) do
        local loc = observed[id]
        s.actionReady[key] = consumableReady(id, loc, now)
        if s.actionReady[key] then s.itemLocations[key] = {loc[1], loc[2]} end
    end
    return s
end

local spells = {
    ["warrior.cleave"] = {"顺劈斩", "Cleave"},
    ["warrior.heroic_strike"] = {"英勇打击", "Heroic Strike"},
    ["warrior.sweeping_strikes"] = {"横扫攻击", "Sweeping Strikes"},
    ["warrior.slam"] = {"猛击", "Slam"},
    ["warrior.battle_stance"] = {"战斗姿态", "Battle Stance"},
    ["warrior.berserker_stance"] = {"狂暴姿态", "Berserker Stance"},
    ["warrior.battle_shout"] = {"战斗怒吼", "Battle Shout"},
    ["warrior.bloodrage"] = {"血性狂暴", "Bloodrage"},
    ["warrior.berserker_rage"] = {"狂暴之怒", "Berserker Rage"},
    ["warrior.death_wish"] = {"死亡之愿", "Death Wish"},
    ["warrior.recklessness"] = {"鲁莽", "Recklessness"},
    ["warrior.overpower"] = {"压制", "Overpower"},
    ["warrior.hamstring"] = {"断筋", "Hamstring"},
    ["warrior.execute"] = {"斩杀", "Execute"},
    ["warrior.whirlwind"] = {"旋风斩", "Whirlwind"},
}

-- Runtime already records spell, cast control and target sinks. Item calls
-- are made directly here so they need no temporary global API replacements.
local function useItem(request)
    local state, key = request.state, request.action
    if not state.actionReady or not state.actionReady[key] then return end
    local slot = key == "trinket.13" and 13 or key == "trinket.14" and 14
    if slot then
        local id = state.equipped and state.equipped[tostring(slot)]
        if trinkets[id] and itemId(GetInventoryItemLink, "player", slot) == id
            and cooldown(GetInventoryItemCooldown, "player", slot, GetTime())
            and type(UseInventoryItem) == "function" then
            UseInventoryItem(slot)
            request.item = {api = "UseInventoryItem", args = {arg1 = slot, itemId = id}}
        end
        return
    end
    local loc = state.itemLocations and state.itemLocations[key]
    for id, action in pairs(consumables) do
        if key == action and type(UseContainerItem) == "function"
            and consumableReady(id, loc, GetTime()) then
            UseContainerItem(loc[1], loc[2])
            request.item = {api = "UseContainerItem", args = {arg1 = loc[1], arg2 = loc[2], itemId = id}}
        end
    end
end

local function dispatch(request)
    local key, state = request.action, request.state
    local names = spells[key]
    if names and type(Cat2.Cast) == "function" then
        local english = type(GetLocale) == "function" and GetLocale() ~= "zhCN"
        if type(GetLocale) ~= "function" and type(Cat2.GetSpellID) == "function" then
            local ok, id = pcall(Cat2.GetSpellID, names[2])
            english = ok and (tonumber(id) or 0) > 0
        end
        request.spell = english and names[2] or names[1]
        Cat2.Cast(request.spell)
    elseif key == "stop_cast" and type(SpellStopCasting) == "function" then
        SpellStopCasting()
    elseif key == "cancel_queue" then
        local cleared, after = brain.CancelQueuedSwing(state.queuedSwing, state.targetGUID)
        request.queueAfter = after
        if not cleared then request.rejectionReason = "queue_not_cleared" end
    elseif string.sub(key, 1, 7) == "target:" then
        local unit = string.sub(key, 8)
        if ((state.physicalRetargetKnown and state.physicalRetarget == key) or state.o4Target == key)
            and type(TargetUnit) == "function" and brain.CanRetarget(request.context, unit, state.targetGUID) then
            TargetUnit(unit)
        else
            request.rejectionReason = "invalid_retarget"
        end
    else
        useItem(request)
    end
end

-- No card can act outside the one synchronous submission that requested it.
-- An internal category keeps these out of the Cat2 user-editable card list.
local cards, active = {}, nil
local function register(key, suffix)
    local id = "warrior_o2o_" .. suffix
    cards[key] = id
    if not Cat2 or type(Cat2.RegisterCard) ~= "function" then return end
    Cat2.RegisterCard({
        id = id, name = "O2O " .. key, category = "internal", sort = 95,
        Execute = function(context)
            local request = active
            if not request or request.context ~= context or request.card ~= id or request.used then
                return false
            end
            local valid, track, reason = brain.ValidateDecisionState(request.state, context)
            if not valid then
                request.invalidTrack, request.rejectionReason = track, reason or "invalid_snapshot"
                return false
            end
            if request.pending then
                request.pending.submittedAtMs = math.floor(GetTime() * 1000 + 0.5)
            end
            request.used = true
            dispatch(request)
            if request.rejectionReason then return false end
            return request.channel == "gcd" or request.channel == "control" or request.channel == "target"
        end,
    })
end
for key in pairs(spells) do register(key, string.sub(key, 9)) end
for _, key in pairs(consumables) do register(key, string.sub(key, 6)) end
register("trinket.13", "trinket_13")
register("trinket.14", "trinket_14")
register("cancel_queue", "track_a_cancel_queue")
register("stop_cast", "stop_cast")
register("target", "retarget")

local function cardFor(decision)
    local key = decision.action
    if type(key) ~= "string" or decision.outcome == "WAIT" or decision.outcome == "PENDING" then
        return nil
    end
    if string.sub(key, 1, 7) == "target:" then return cards.target end
    return cards[key]
end

function A.AsProposal(decision)
    local proposal = {
        policyId = A.Policy.policy_id, policyKind = "track_a_stateful_v1",
        off_gcd = {}, queue = {}, gcd = {},
    }
    local card = cardFor(decision)
    if card then
        local lane = decision.channel
        if lane == "control" or lane == "target" then lane = "off_gcd" end
        if type(proposal[lane]) == "table" then table.insert(proposal[lane], card) end
    end
    return proposal
end

local function matches(request, sink)
    if request.spell then
        return (sink.api == "CastSpellByName" or sink.api == "QueueSpellByName")
            and sink.args.arg1 == request.spell
    end
    if request.action == "stop_cast" then return sink.api == "SpellStopCasting" end
    if request.action == "cancel_queue" then return sink.api == "ClearTarget" end
    return request.item == sink or (sink.api == "TargetUnit"
        and request.action == "target:" .. tostring(sink.args.arg1))
end

-- Only the live card owns tentative memory and synchronous receipts.
local memory, lastTrack, receipt

function A.Submit(context, proposal, decision, decisionId, state)
    local card = cardFor(decision)
    if not card or active then return false, {}, nil, {}, false end
    if table.getn(proposal.off_gcd) + table.getn(proposal.queue) + table.getn(proposal.gcd) ~= 1
        or (proposal.off_gcd[1] or proposal.queue[1] or proposal.gcd[1]) ~= card then
        return false, {}, "Track A proposal does not match decision", {}, false
    end
    local request = {
        context = context, card = card, state = state or {},
        action = decision.action, channel = decision.channel,
        pending = decision.nextMemory and decision.nextMemory.pendingProposal,
    }
    local generation = brain.slamEventGeneration
    active = request
    local ok, stopped, attempts, err, sinks, rejected =
        pcall(brain.ExecuteProposal, context, proposal, decisionId, request.state)
    active = nil
    if not ok then return false, {}, tostring(stopped), {}, false end
    if rejected then request.rejectionReason = rejected end
    if request.item then
        local item = request.item
        item.channel, item.decisionId, item.seq = "item", decisionId, table.getn(sinks) + 1
        table.insert(sinks, item)
    end
    local submitted = false
    for i = 1, table.getn(sinks) do
        if request.used and not request.rejectionReason and matches(request, sinks[i]) then submitted = true end
    end
    -- A bare SPELLCAST_FAILED before START has no identity for the passive
    -- observer. The synchronous receipt ties it to this specific submission.
    if submitted and not err and request.action == "warrior.slam" and generation == brain.slamEventGeneration then
        local observed = receipt and receipt.accepted == false and "SPELLCAST_FAILED" or "PENDING"
        brain.OnSlamCastEvent(observed, "Slam", nil, request.state.targetGUID, "player")
    elseif submitted and not err and request.action == "stop_cast"
        and generation ~= brain.slamEventGeneration then
        -- An interrupt inside SpellStopCasting is a typed receipt, even
        -- when the millisecond clock has not advanced since submission.
        local current = {observedAt = GetTime()}
        brain.ObserveSlam(current)
        if current.slamRemainingMsKnown and current.slamRemainingMs == 0
            and (current.slamCastState == "canceled" or current.slamCastState == "idle") then
            A.OnReceipt(decision.proposalId, request.action, true, "slam_interrupted")
        end
    end
    return stopped, attempts, err, sinks, submitted, request
end

function A.OnReceipt(proposalId, action, accepted, reason)
    local pending = memory and memory.pendingProposal
    if not pending or pending.proposalId ~= proposalId or pending.action ~= action
        or receipt or type(accepted) ~= "boolean" then return false end
    receipt = {proposalId = proposalId, action = action, accepted = accepted, reason = reason}
    return true
end

-- Match only local receipts inside the active card's synchronous
-- call. Later unscoped casts could belong to another press. They need a
-- proposal ID or independent queue, stance, cast or cooldown evidence.
local spellActions = {
    [12328] = "warrior.death_wish", [1719] = "warrior.recklessness",
    [18499] = "warrior.berserker_rage", [12292] = "warrior.sweeping_strikes",
    [1680] = "warrior.whirlwind", [2687] = "warrior.bloodrage",
    [2457] = "warrior.battle_stance", [2458] = "warrior.berserker_stance",
    [11585] = "warrior.overpower",
    [25289] = "warrior.battle_shout", [25286] = "warrior.heroic_strike",
    [20569] = "warrior.cleave", [20662] = "warrior.execute", [7373] = "warrior.hamstring",
}
for id in pairs(brain.SlamSpellIds) do spellActions[id] = "warrior.slam" end
local receiptFrame = CreateFrame("Frame")
for _, name in ipairs({"SPELL_CAST_EVENT", "SPELL_FAILED_SELF", "SPELLCAST_FAILED"}) do
    pcall(receiptFrame.RegisterEvent, receiptFrame, name)
end
receiptFrame:SetScript("OnEvent", function()
    if not active or not active.used or not memory or not memory.pendingProposal then return end
    local key = active.action
    local accepted, reason = false, event
    if event == "SPELL_CAST_EVENT" then
        if arg4 and arg4 ~= "" and active.state.targetGUID and arg4 ~= active.state.targetGUID
            and (key == "warrior.execute" or key == "warrior.slam" or key == "warrior.overpower"
                or key == "warrior.hamstring") then return end
        local itemId = tonumber(arg5)
        local slot = key == "trinket.13" and "13" or key == "trinket.14" and "14"
        local matched = spellActions[tonumber(arg2)] == key or consumables[itemId] == key
            or (slot and itemId and active.state.equipped and active.state.equipped[slot] == itemId)
        if not matched or (arg1 ~= 1 and arg1 ~= 0) then return end
        accepted, reason = arg1 == 1, "client_cast"
    else
        if key ~= "warrior.slam" then return end
        if event == "SPELL_FAILED_SELF" and spellActions[tonumber(arg1)] ~= key then return end
        if event == "SPELLCAST_FAILED" and arg1 and arg1 ~= "" and arg1 ~= "Slam" and arg1 ~= "猛击"
            and spellActions[tonumber(arg1)] ~= key then return end
    end
    -- A synchronous failure supersedes an earlier client acceptance from
    -- this same call, before ExecuteDecision commits the receipt.
    if key == "warrior.slam" and not accepted and receipt and receipt.accepted then receipt = nil end
    A.OnReceipt(memory.pendingProposal.proposalId, key, accepted, reason)
end)

function A.ObserveTrack(track, pairing)
    if lastTrack == "track_a" and track ~= lastTrack and memory then
        if memory.pendingProposal then
            pairing.invalidatedProposalId = memory.pendingProposal.proposalId
        end
        -- Do not refill consumables or shorten shared trinket locks on a respec.
        local fresh = A.NewMemory()
        fresh.macroStock, fresh.trinketLockUntilMs = memory.macroStock, memory.trinketLockUntilMs
        fresh.pressId, fresh.seenActions = memory.pressId, memory.seenActions
        fresh.serial = memory.serial
        memory, receipt = fresh, nil
    end
    lastTrack = track
end

function A.Decide(state, context, pairing)
    memory = memory or A.NewMemory()
    local observation = state
    if memory.pendingProposal and (receipt or context.trackAReceipt) then
        observation = brain.CopyState(state)
        observation.receipt = receipt or context.trackAReceipt
    end
    receipt = nil
    -- Keep the previous submission's result even if this press delegates.
    -- Only an unresolved proposal can block the current decision.
    memory, pairing.receipt, pairing.rejectionReason = A.Reconcile(memory, observation)
    return A.Resolve(state, memory, context.trackAPermissions)
end

function A.ExecuteDecision(context, state, proposal, pairing)
    local d = pairing.decision
    if not d.action then
        -- An option wait completes this substep without a cast receipt.
        if d.optionVariant then memory = d.nextMemory end
        -- An evaluable Cat abstention ends the opportunity. Only missing
        -- observations hand the key back to the configured external expert.
        return d.outcome ~= "DELEGATE" or d.delegateReason == "cat", {}, nil
    end
    local previous = memory
    memory = d.nextMemory
    local _, attempts, err, sinks, submitted, request =
        A.Submit(context, proposal, d, pairing.decisionId, state)
    pairing.sinkActions = sinks
    pairing.queueAfter = request and request.queueAfter
    if submitted and not err then
        pairing.receipt, pairing.submittedAction, pairing.rejectionReason = "pending", d.action, nil
        if receipt then
            memory = A.Commit(memory, d.proposalId, receipt)
            pairing.receipt = receipt.accepted and "accepted" or "rejected"
            if not receipt.accepted then pairing.rejectionReason = receipt.reason end
            receipt = nil
        end
        if d.channel == "queue" and d.action ~= "cancel_queue" then
            pairing.queueAfter = brain.ProbeQueuedSwing()
        end
    else
        memory, receipt = previous, nil
        pairing.receipt = "rejected"
        pairing.rejectionReason = err or (request and request.rejectionReason) or "no_matching_sink"
        if request and request.invalidTrack then A.ObserveTrack(request.invalidTrack, pairing) end
        if d.action == "cancel_queue" or (request and request.rejectionReason) then
            return false, attempts, err
        end
    end
    -- The Cat2 stop bit controls sequence traversal, never acceptance.
    return true, attempts, err
end
