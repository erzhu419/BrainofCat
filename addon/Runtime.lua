-- BrainOfCat O2O PolicyBrain runtime.
-- Execution is reachable only through the registered Cat2 configuration card below.
-- Event handlers only maintain observations and compact saved data. There is
-- no timer or background casting path.
BrainOfCat = BrainOfCat or {}
BrainOfCat.Name = "BrainOfCat"
BrainOfCat.Version = "0.1.0"
BrainOfCat.PolicyBrain = BrainOfCat.PolicyBrain or {}

local brain = BrainOfCat.PolicyBrain
brain.Policies = brain.Policies or {}
brain.MaxLogEntries = 200
brain.InactiveFuryShadowPolicyId =
    brain.InactiveFuryShadowPolicyId or "fury_combined_candidate_shadow_v1"
brain.ObservedOutcomeWindowSeconds = 6
brain.ServerObservedFallbackWindowSeconds = 1.5
brain.MaxCompactOutcomeEvents = 32
brain.ShadowTelemetryAvailable = false
brain.ShadowTelemetryReason = "not_initialized"
brain.ShadowTelemetryNampowerVersion = nil
brain.ShadowTelemetryRegisteredEventCount = 0
brain.ShadowTelemetryMissingCVars = {}
brain.CausalContractVersion = 4
brain.NextCausalOrdinal = brain.NextCausalOrdinal or 1

function brain.AllocateCausalOrdinal()
    local ordinal = tonumber(brain.NextCausalOrdinal) or 1
    brain.NextCausalOrdinal = ordinal + 1
    return ordinal
end

function brain.QueueLaneForCode(queueEventCode)
    local code = tonumber(queueEventCode)
    if code == 0 or code == 1 then
        return "on_swing"
    elseif code == 2 or code == 3 then
        return "normal"
    elseif code == 4 or code == 5 then
        return "non_gcd"
    end
    return nil
end

function brain.QueueCodeIsQueued(queueEventCode)
    local code = tonumber(queueEventCode)
    return code == 0 or code == 2 or code == 4
end

function brain.QueueCodeIsPopped(queueEventCode)
    local code = tonumber(queueEventCode)
    return code == 1 or code == 3 or code == 5
end

function brain.CastTypeMatchesQueueLane(castType, queueLane)
    local numericCastType = tonumber(castType)
    if queueLane == "on_swing" then
        return numericCastType == 2
    elseif queueLane == "normal" then
        return numericCastType == 0 or numericCastType == 3
            or numericCastType == 4
    elseif queueLane == "non_gcd" then
        return numericCastType == 1 or numericCastType == 5
    end
    return false
end

local runtimeSessionInitialized = false
local runtimeSessionId = nil

-- A completed calibration campaign can leave its protected 15k-record ring in
-- SavedVariables after the Windows watcher has already imported it. On this
-- client that 74 MB table can prevent this addon's SavedVariables file from
-- being rewritten even though other addons save normally. Compact only the
-- exact persisted terminal handshake: the campaign has survived its export
-- reload, explicitly acknowledges that reload, and the ring is internally a
-- complete full ring. Shadow decisions and their smoke progress live in
-- separate root fields and are deliberately untouched.
local function CompactExportedFullCalibrationRing()
    local database = BrainOfCatCharacterDB
    local calibration = type(database) == "table" and database.calibration or nil
    local campaign = type(database) == "table"
        and database.calibrationCampaign or nil
    if type(calibration) ~= "table" or type(campaign) ~= "table"
        or campaign.status ~= "exported_reload_seen"
        or campaign.exportReloadSeen ~= true
        or type(campaign.campaignRunId) ~= "string"
        or campaign.campaignRunId == "" then
        return false
    end

    local entries = calibration.entries
    local count = tonumber(calibration.count)
    local maxEntries = tonumber(calibration.maxEntries)
    local nextIndex = tonumber(calibration.nextIndex)
    local nextSequence = tonumber(calibration.nextSequence)
    if type(entries) ~= "table" or not count or not maxEntries
        or count ~= maxEntries or table.getn(entries) ~= count
        or not nextIndex or nextIndex < 1 or nextIndex > count
        or not nextSequence or nextSequence <= count then
        return false
    end

    calibration.entries = {}
    calibration.count = 0
    calibration.nextIndex = 1
    calibration.droppedRecords = 0
    -- Keep nextSequence unchanged so later calibration records retain a
    -- monotonic boundary relative to the already imported evidence.
    brain.ExportedCalibrationCompactedThisSession = true
    brain.ExportedCalibrationCompactedRecordCount = count
    return true
end

local calibrationCompactionFrame = CreateFrame("Frame")
calibrationCompactionFrame:RegisterEvent("PLAYER_LOGIN")
calibrationCompactionFrame:SetScript("OnEvent", function()
    if event ~= "PLAYER_LOGIN" then
        return
    end
    calibrationCompactionFrame:UnregisterEvent("PLAYER_LOGIN")
    if CompactExportedFullCalibrationRing() and DEFAULT_CHAT_FRAME then
        DEFAULT_CHAT_FRAME:AddMessage(
            "|cff6bc7e0BrainOfCat：|r已释放已导出历史，直接重新采集0/60，不需此刻额外reload。"
        )
    end
end)

local bloodrageSpellNames = { "血性狂暴", "Bloodrage" }
local bloodthirstSpellNames = { "嗜血", "Bloodthirst" }
local whirlwindSpellNames = { "旋风斩", "Whirlwind" }
local sweepingSpellNames = { "横扫攻击", "Sweeping Strikes" }
local deathWishSpellNames = { "死亡之愿", "Death Wish" }
local recklessnessSpellNames = { "鲁莽", "Recklessness" }
local berserkerRageSpellNames = { "狂暴之怒", "Berserker Rage" }

-- These aliases come from the Turtle calibration contracts.  They are used
-- only to associate an already submitted expert action with later telemetry;
-- they never choose or execute an action.
local warriorOutcomeSpellFamilies = {
    {
        family = "bloodthirst",
        names = { "嗜血", "Bloodthirst" },
        ids = { 23881, 23892, 23893, 23894 },
    },
    {
        family = "whirlwind",
        names = { "旋风斩", "Whirlwind" },
        ids = { 1680 },
    },
    {
        family = "execute",
        names = { "斩杀", "Execute" },
        ids = { 5308, 20658, 20660, 20661, 20662, 20647 },
    },
    {
        family = "heroic_strike",
        names = { "英勇打击", "Heroic Strike" },
        ids = { 78, 284, 285, 1608, 11564, 11565, 11566, 11567, 25286 },
    },
    {
        family = "cleave",
        names = { "顺劈斩", "Cleave" },
        ids = { 845, 7369, 11608, 11609, 20569, 20571 },
    },
    {
        family = "auto_attack",
        names = { "攻击", "Attack", "Auto Attack" },
        ids = { 6603 },
    },
    {
        family = "bloodrage",
        names = { "血性狂暴", "Bloodrage" },
        ids = { 2687 },
    },
    {
        family = "sweeping_strikes",
        names = { "横扫攻击", "Sweeping Strikes" },
        ids = { 12292 },
    },
}

local function ProbeSpellCooldown(spellNames)
    if type(Cat2) ~= "table"
        or type(Cat2.GetSpellID) ~= "function"
        or type(Cat2.GetSpellCooldown) ~= "function" then
        return nil, false
    end

    local nameIndex = 1
    local nameTotal = table.getn(spellNames)
    while nameIndex <= nameTotal do
        local spellName = spellNames[nameIndex]
        local idSucceeded, rawSpellId = pcall(Cat2.GetSpellID, spellName)
        local spellId = tonumber(rawSpellId)
        if idSucceeded and spellId and spellId > 0 then
            local cooldownSucceeded, rawCooldown =
                pcall(Cat2.GetSpellCooldown, spellName)
            local cooldown = tonumber(rawCooldown)
            if cooldownSucceeded and cooldown and cooldown >= 0 then
                return cooldown, true
            end
            return nil, false
        end
        nameIndex = nameIndex + 1
    end
    return nil, false
end

local equipmentChangedAt, playerGUID
local mainHandEvent, offhandEvent

local function ProbeMainHandSwingRemaining(inCombat)
    if not inCombat
        or type(Cat2) ~= "table"
        or type(Cat2.GetMainHandLeft) ~= "function"
        or type(Cat2.GetMainHandTime) ~= "function"
        or type(UnitAttackSpeed) ~= "function" then
        return nil, false
    end

    local now = type(GetTime) == "function" and GetTime()
    local remainingSucceeded, rawRemaining = pcall(Cat2.GetMainHandLeft)
    local elapsedSucceeded, rawElapsed = pcall(Cat2.GetMainHandTime)
    local speedSucceeded, rawMainSpeed = pcall(UnitAttackSpeed, "player")
    local remaining = tonumber(rawRemaining)
    local elapsed = tonumber(rawElapsed)
    local mainSpeed = tonumber(rawMainSpeed)
    if not remainingSucceeded or not elapsedSucceeded or not speedSucceeded
        or not remaining or remaining < 0
        or not elapsed or elapsed < 0
        or not mainSpeed or mainSpeed <= 0 then
        return nil, false
    end

    -- Cat2.GetMainHandTime measures elapsed time since BeginHit. A weapon
    -- change leaves that private anchor intact. In the same clock tick only
    -- an actual player MAINHAND event can establish event order.
    if equipmentChangedAt then
        if not now or elapsed > now - equipmentChangedAt
            or (elapsed == now - equipmentChangedAt and not mainHandEvent) then
            return nil, false
        end
    end

    -- Cat2 initializes its private swing anchor to zero. A positive remainder,
    -- or an elapsed value close to the equipped weapon speed, proves that a
    -- real main-hand event has initialized it. Otherwise zero is ambiguous.
    if remaining > 0 or elapsed <= mainSpeed + 0.5 then
        return remaining, true
    end
    return nil, false
end

local function ProbeTargetLevel(targetExists, cachedLevel)
    if targetExists then
        local level = tonumber(cachedLevel)
        if type(UnitLevel) == "function" then
            local succeeded, rawLevel = pcall(UnitLevel, "target")
            if succeeded and tonumber(rawLevel) then level = tonumber(rawLevel) end
        end
        if level and (level > 0 or level == -1) then return level, true end
    end
    return nil, false
end

-- Only cast ranks can identify a client receipt. Result IDs also identify
-- Slam for swing exclusion and the subsequent cast observations.
brain.SlamSpellIds = {
    [1464] = true, [8820] = true, [11604] = true, [11605] = true,
    [45961] = true,
}
local slamIds = {
    [45963] = true, [45964] = true, [45599] = true, [45960] = true, [53214] = true,
}
for id in pairs(brain.SlamSpellIds) do slamIds[id] = true end

-- Only action identities are cached. No IsCurrentAction result is retained
-- between decisions. A macro label alone is not a spell binding.
local swingKinds = {}
for _, family in ipairs(warriorOutcomeSpellFamilies) do
    if family.family == "heroic_strike" or family.family == "cleave" then
        for _, id in ipairs(family.ids) do
            swingKinds[id] = string.upper(family.family)
        end
    end
end
for id in pairs(slamIds) do swingKinds[id] = "UNKNOWN" end
local swingNames = {
    ["英勇打击"] = "HEROIC_STRIKE", ["Heroic Strike"] = "HEROIC_STRIKE",
    ["顺劈斩"] = "CLEAVE", ["Cleave"] = "CLEAVE",
    ["猛击"] = "UNKNOWN", ["Slam"] = "UNKNOWN",
}
local actionBarCache = { dirty = true, presses = 0 }
brain.actionBarCacheGeneration = 0
brain.actionBarCacheMismatchCount = 0
brain.actionBarCacheVerifyEvery = 0

local function SlotIdentity(slot, page)
    local ok, actionText, rank, rawSpellId = pcall(GetActionText, slot)
    local spellId = tonumber(rawSpellId)
    local kind = swingKinds[spellId]
    local label = swingNames[actionText]
    if ok and not kind and not label then return nil end
    if label and label ~= kind then kind = "UNKNOWN" end
    return {
        slot = slot, page = page, bindingGeneration = brain.actionBarCacheGeneration,
        actionText = actionText, spellId = spellId, rank = rank,
        queueKind = kind or "UNKNOWN", readable = ok,
    }
end

local function SameBinding(left, right)
    if not left or not right then return left == right end
    return left.actionText == right.actionText and left.rank == right.rank
        and left.spellId == right.spellId and left.readable == right.readable
end

local function ScanActionBar(page, verify)
    local slots, mismatch = {}, false
    brain.actionBarCacheGeneration = brain.actionBarCacheGeneration + 1
    for slot = 1, 172 do
        slots[slot] = SlotIdentity(slot, page)
        if verify and not SameBinding(slots[slot], actionBarCache.slots[slot]) then
            mismatch = true
        end
    end
    if mismatch then
        brain.actionBarCacheMismatchCount = brain.actionBarCacheMismatchCount + 1
    end
    actionBarCache.slots = slots
    actionBarCache.page = page
    actionBarCache.dirty = false
end

function brain.InvalidateActionBarCache(reason)
    brain.actionBarCacheGeneration = brain.actionBarCacheGeneration + 1
    actionBarCache.dirty = true
    actionBarCache.reason = reason
end

local actionBarFrame = CreateFrame("Frame")
for _, name in ipairs({
    "ACTIONBAR_SLOT_CHANGED", "ACTIONBAR_PAGE_CHANGED", "UPDATE_BONUS_ACTIONBAR",
    "UPDATE_SHAPESHIFT_FORMS", "UPDATE_SHAPESHIFT_FORM", "SPELLS_CHANGED",
    "UPDATE_MACROS", "PLAYER_ENTERING_WORLD", "UPDATE_BINDINGS",
}) do
    pcall(actionBarFrame.RegisterEvent, actionBarFrame, name)
end
actionBarFrame:SetScript("OnEvent", function()
    local slot = tonumber(arg1)
    if event == "ACTIONBAR_SLOT_CHANGED" and slot and slot >= 1
        and slot <= 172 and slot == math.floor(slot) and not actionBarCache.dirty
        and type(GetActionText) == "function" then
        brain.actionBarCacheGeneration = brain.actionBarCacheGeneration + 1
        actionBarCache.slots[slot] = SlotIdentity(slot, actionBarCache.page)
    else
        -- Coalesce a burst of invalidations into one scan at the next press.
        brain.InvalidateActionBarCache(event)
    end
end)

local function ProbeQueuedSwing()
    if type(GetActionText) ~= "function" or type(IsCurrentAction) ~= "function" then
        return "UNKNOWN", false
    end
    local page
    if type(GetActionBarPage) == "function" then
        local ok, value = pcall(GetActionBarPage)
        if ok then page = value end
    end
    local refresh = actionBarCache.dirty or actionBarCache.page ~= page
    local every = tonumber(brain.actionBarCacheVerifyEvery) or 0
    actionBarCache.presses = actionBarCache.presses + 1
    local verify = not refresh and every >= 1 and math.mod(actionBarCache.presses, every) == 0
    if refresh or verify then ScanActionBar(page, verify) end

    local sawHeroicStrike, sawCleave, ambiguous = false, false, false
    local currentQueue
    for slot, identity in pairs(actionBarCache.slots) do
        if not refresh and not verify then
            local latest = SlotIdentity(slot, page)
            if not SameBinding(latest, identity) then
                -- A missed event may also mean a new binding elsewhere.
                brain.InvalidateActionBarCache("identity_changed")
                ambiguous = true
            end
        end
        local queueKind = identity.queueKind
        if queueKind == "HEROIC_STRIKE" then sawHeroicStrike = true end
        if queueKind == "CLEAVE" then sawCleave = true end
        local ok, value = pcall(IsCurrentAction, slot)
        if not ok or not identity.readable then
            ambiguous = true
        elseif value == true or value == 1 then
            if queueKind == "UNKNOWN" or currentQueue and currentQueue ~= queueKind then
                ambiguous = true
            else
                currentQueue = queueKind
            end
        elseif value and value ~= 0 then
            ambiguous = true
        end
    end
    if ambiguous then return "UNKNOWN", false end
    if currentQueue then return currentQueue, true end
    if sawHeroicStrike and sawCleave then return "NONE", true end
    return "UNKNOWN", false
end
brain.ProbeQueuedSwing = ProbeQueuedSwing

local function CountTableEntries(values)
    if type(values) ~= "table" then
        return 0
    end
    local count = 0
    for _ in pairs(values) do
        count = count + 1
    end
    return count
end

local function CopyActionIds(actions)
    local result = {}
    if type(actions) ~= "table" then
        return result
    end
    local actionIndex = 1
    local actionTotal = table.getn(actions)
    while actionIndex <= actionTotal do
        local cardId = actions[actionIndex]
        if type(cardId) == "string" and cardId ~= "" then
            table.insert(result, cardId)
        end
        actionIndex = actionIndex + 1
    end
    return result
end

local function CopyNumbers(values)
    local result = {}
    if type(values) ~= "table" then
        return result
    end
    local valueIndex = 1
    local valueTotal = table.getn(values)
    while valueIndex <= valueTotal do
        local value = tonumber(values[valueIndex])
        if value then
            table.insert(result, value)
        end
        valueIndex = valueIndex + 1
    end
    return result
end

local function CopyAttempts(attempts)
    local result = {}
    if type(attempts) ~= "table" then
        return result
    end
    local attemptIndex = 1
    local attemptTotal = table.getn(attempts)
    while attemptIndex <= attemptTotal do
        local attempt = attempts[attemptIndex]
        if type(attempt) == "table" then
            table.insert(result, {
                stage = attempt.stage,
                cardId = attempt.cardId,
                registered = attempt.registered == true,
                attempted = attempt.attempted == true,
                stopped = attempt.stopped == true,
                error = attempt.error,
            })
        end
        attemptIndex = attemptIndex + 1
    end
    return result
end

local function CopyProposal(proposal)
    return {
        policyId = proposal and proposal.policyId,
        policyKind = proposal and proposal.policyKind,
        off_gcd = proposal and CopyActionIds(proposal.off_gcd) or {},
        queue = proposal and CopyActionIds(proposal.queue) or {},
        gcd = proposal and CopyActionIds(proposal.gcd) or {},
    }
end

local function CopyObservation(value)
    if type(value) ~= "table" then return value end
    local copy = {}
    for name, child in pairs(value) do copy[name] = CopyObservation(child) end
    return copy
end

local function CopyState(state)
    state = type(state) == "table" and state or {}
    local result = {
        classFile = state.classFile,
        level = state.level,
        inCombat = state.inCombat,
        health = state.health,
        maximumHealth = state.maximumHealth,
        percentHealth = state.percentHealth,
        power = state.power,
        maximumPower = state.maximumPower,
        powerType = state.powerType,
        rage = state.rage,
        maximumRage = state.maximumRage,
        energy = state.energy,
        maximumEnergy = state.maximumEnergy,
        mana = state.mana,
        maximumMana = state.maximumMana,
        gcd = state.gcd,
        bloodrageCooldown = state.bloodrageCooldown,
        bloodrageCooldownKnown = state.bloodrageCooldownKnown,
        bloodthirstCooldown = state.bloodthirstCooldown,
        bloodthirstCooldownKnown = state.bloodthirstCooldownKnown,
        whirlwindCooldown = state.whirlwindCooldown,
        whirlwindCooldownKnown = state.whirlwindCooldownKnown,
        mainHandSwingRemaining = state.mainHandSwingRemaining,
        mainHandSwingRemainingKnown = state.mainHandSwingRemainingKnown,
        queuedSwing = state.queuedSwing,
        queuedSwingKnown = state.queuedSwingKnown,
        buffCount = state.buffCount,
        targetExists = state.targetExists,
        targetGUID = state.targetGUID,
        targetName = state.targetName,
        targetLevel = state.targetLevel,
        targetLevelKnown = state.targetLevelKnown,
        targetClassification = state.targetClassification,
        targetCanAttack = state.targetCanAttack,
        targetIsDead = state.targetIsDead,
        targetInCombat = state.targetInCombat,
        targetHealth = state.targetHealth,
        targetPercentHealth = state.targetPercentHealth,
        targetIsBoss = state.targetIsBoss,
        targetMeleeDistance = state.targetMeleeDistance,
        targetMeleeRange = state.targetMeleeRange,
        targetAOEDistance = state.targetAOEDistance,
        targetContraAOERange = state.targetContraAOERange,
        checkpointSessionId = state.checkpointSessionId,
        checkpointPullId = state.checkpointPullId,
        targetBuffCount = state.targetBuffCount,
        nearbyEnemies = state.nearbyEnemies,
        nearbyEnemiesKnown = state.nearbyEnemiesKnown,
    }
    -- Keep the legacy projection and detach the extended observation, including
    -- nested field metadata, from both the controller and the persisted log.
    for name, value in pairs(state) do
        if result[name] == nil then result[name] = CopyObservation(value) end
    end
    return result
end
brain.CopyState = CopyState

local function CopyArguments(arguments)
    local result = {}
    if type(arguments) ~= "table" then
        return result
    end
    local key, value
    for key, value in pairs(arguments) do
        local valueType = type(value)
        if valueType == "string" or valueType == "number" or valueType == "boolean" then
            result[key] = value
        end
    end
    return result
end

local function CopySinkActions(actions)
    local result = {}
    if type(actions) ~= "table" then
        return result
    end
    local actionIndex = 1
    local actionTotal = table.getn(actions)
    while actionIndex <= actionTotal do
        local action = actions[actionIndex]
        if type(action) == "table" then
            table.insert(result, {
                seq = tonumber(action.seq) or actionIndex,
                decisionId = action.decisionId,
                api = action.api,
                args = CopyArguments(action.args),
                channel = action.channel,
                issuedAt = tonumber(action.issuedAt),
                issuedOrdinal = tonumber(action.issuedOrdinal),
                generation = action.generation,
            })
        end
        actionIndex = actionIndex + 1
    end
    return result
end

local function FindSpellFamilyByName(spellName)
    if type(spellName) ~= "string" or spellName == "" then
        return nil
    end
    local familyIndex = 1
    local familyTotal = table.getn(warriorOutcomeSpellFamilies)
    while familyIndex <= familyTotal do
        local family = warriorOutcomeSpellFamilies[familyIndex]
        local nameIndex = 1
        local nameTotal = table.getn(family.names)
        while nameIndex <= nameTotal do
            if string.find(spellName, family.names[nameIndex], 1, true) then
                return family
            end
            nameIndex = nameIndex + 1
        end
        familyIndex = familyIndex + 1
    end
    return nil
end

local function FindSpellFamilyById(spellId)
    local numericSpellId = tonumber(spellId)
    if not numericSpellId then
        return nil
    end
    local familyIndex = 1
    local familyTotal = table.getn(warriorOutcomeSpellFamilies)
    while familyIndex <= familyTotal do
        local family = warriorOutcomeSpellFamilies[familyIndex]
        local idIndex = 1
        local idTotal = table.getn(family.ids)
        while idIndex <= idTotal do
            if tonumber(family.ids[idIndex]) == numericSpellId then
                return family
            end
            idIndex = idIndex + 1
        end
        familyIndex = familyIndex + 1
    end
    return nil
end

local function BuildOutcomeActions(sinkActions)
    local result = {}
    local actionIndex = 1
    local actionTotal = type(sinkActions) == "table" and table.getn(sinkActions) or 0
    while actionIndex <= actionTotal do
        local sink = sinkActions[actionIndex]
        local spellName = sink and sink.args and sink.args.arg1
        local family = FindSpellFamilyByName(spellName)
        -- AttackTarget/6603 has no proven SPELL_CAST_EVENT C1 anchor on this
        -- client. White swings remain lower-confidence telemetry and are not
        -- eligible as a v4 exact expert action generation.
        if family and family.family ~= "auto_attack" then
            table.insert(result, {
                sinkSeq = sink.seq,
                decisionId = sink.decisionId,
                api = sink.api,
                spellName = spellName,
                family = family.family,
                expectedSpellIds = CopyNumbers(family.ids),
                status = "intent",
                issuedAt = tonumber(sink.issuedAt),
                issuedOrdinal = tonumber(sink.issuedOrdinal),
                generation = sink.generation,
                clientCastCount = 0,
                clientAccepted = false,
                clientRejected = false,
                queueEventCount = 0,
                queuePopCount = 0,
                serverGoCount = 0,
                resultCount = 0,
                missCount = 0,
                failedCount = 0,
                damage = 0,
            })
        end
        actionIndex = actionIndex + 1
    end
    return result
end

local function LoggerIsEnabled()
    local logger = BrainOfCat.CalibrationLogger
    return type(logger) == "table" and logger.enabled == true
end

local function ShadowTelemetrySnapshot()
    if LoggerIsEnabled() then
        local logger = BrainOfCat.CalibrationLogger
        local typedAvailable = logger.typedCalibrationSupported == true
            and logger.typedOutcomeEventsRegistered == true
        local reason = "full_logger_typed_available"
        if logger.typedCalibrationSupported ~= true then
            reason = "full_logger_typed_calibration_unavailable"
        elseif logger.typedOutcomeEventsRegistered ~= true then
            reason = "full_logger_typed_outcome_registration_incomplete"
        end
        return {
            available = typedAvailable,
            source = "calibration_logger",
            reason = reason,
            nampowerVersion = logger.nampowerVersion,
            registeredEventCount =
                table.getn(logger.registeredEvents or {}),
            missingCVars = {},
        }
    end
    return {
        available = brain.ShadowTelemetryAvailable == true,
        source = "always_on_typed",
        reason = brain.ShadowTelemetryReason,
        nampowerVersion = brain.ShadowTelemetryNampowerVersion,
        registeredEventCount = brain.ShadowTelemetryRegisteredEventCount or 0,
        missingCVars = CopyActionIds(brain.ShadowTelemetryMissingCVars),
    }
end

local function BuildObservedOutcome(state, sinkActions, executed)
    local actions = BuildOutcomeActions(sinkActions)
    local telemetry = ShadowTelemetrySnapshot()
    local status = "not_observed"
    local endReason = "active_not_executed"
    if executed then
        if table.getn(actions) > 0 then
            if telemetry.available then
                status = "pending"
                endReason = nil
            else
                status = "telemetry_unavailable"
                endReason = "telemetry_unavailable"
            end
        elseif type(sinkActions) == "table" and table.getn(sinkActions) > 0 then
            status = "no_combat_spell_sink"
            endReason = "no_supported_spell_sink"
        else
            status = "no_sink_action"
            endReason = "no_sink_action"
        end
    end
    return {
        observedOnly = true,
        attribution = "expert_actual_only_not_candidate_counterfactual",
        status = status,
        endReason = endReason,
        windowSeconds = brain.ObservedOutcomeWindowSeconds,
        rageAtDecision = state and state.rage,
        rageLast = state and state.rage,
        targetHealthAtDecision = state and state.targetHealth,
        targetHealthLast = state and state.targetHealth,
        actions = actions,
        unsupportedSinkCount = 0,
        unsupportedSinks = {},
        eventSequences = {},
        compactEvents = {},
        telemetry = telemetry,
        queueEventCount = 0,
        queuePopCount = 0,
        serverGoCount = 0,
        resultCount = 0,
        missCount = 0,
        failedCount = 0,
        damage = 0,
    }
end

local function ClosePendingOutcome(record, reason)
    local sample = type(record) == "table" and record.shadowSample or nil
    if type(sample) == "table"
        and (sample.status == "pending" or sample.status == "bound") then
        sample.status = "expired"
        sample.endReason = reason
    end
    local outcome = type(record) == "table" and record.observedActualOutcome
    if type(outcome) ~= "table" or outcome.endReason ~= nil then
        return
    end
    if outcome.status == "pending" then
        outcome.status = "truncated"
    elseif outcome.status == "observed" then
        outcome.status = "observed_truncated"
    else
        return
    end
    outcome.endReason = reason
end

local function InitializeRuntimeSession(database)
    if runtimeSessionInitialized then
        return
    end
    local sessionSequence = tonumber(database.nextRuntimeSessionSequence) or 1
    runtimeSessionId = "boc-session-" .. tostring(sessionSequence)
    database.nextRuntimeSessionSequence = sessionSequence + 1
    runtimeSessionInitialized = true

    local recordIndex = 1
    local recordTotal = table.getn(database.entries)
    while recordIndex <= recordTotal do
        ClosePendingOutcome(database.entries[recordIndex], "reload_interrupted")
        recordIndex = recordIndex + 1
    end
end

local function EnsureLogDatabase()
    if type(BrainOfCatCharacterDB) ~= "table" then
        BrainOfCatCharacterDB = {}
    end
    BrainOfCatCharacterDB.schemaVersion = 1
    BrainOfCatCharacterDB.maxEntries = brain.MaxLogEntries
    if type(BrainOfCatCharacterDB.entries) ~= "table" then
        BrainOfCatCharacterDB.entries = {}
    end
    BrainOfCatCharacterDB.nextDecisionSequence =
        tonumber(BrainOfCatCharacterDB.nextDecisionSequence) or 1
    while table.getn(BrainOfCatCharacterDB.entries) > brain.MaxLogEntries do
        table.remove(BrainOfCatCharacterDB.entries, 1)
    end
    InitializeRuntimeSession(BrainOfCatCharacterDB)
    return BrainOfCatCharacterDB
end

function brain.AllocateDecisionId()
    local database = EnsureLogDatabase()
    local sequence = database.nextDecisionSequence
    database.nextDecisionSequence = sequence + 1
    return "boc-decision-" .. tostring(sequence), runtimeSessionId
end

function brain.SetShadowTelemetryStatus(available, reason, details)
    details = type(details) == "table" and details or {}
    brain.ShadowTelemetryAvailable = available == true
    brain.ShadowTelemetryReason = reason or (available and "available" or "unavailable")
    brain.ShadowTelemetryNampowerVersion = details.nampowerVersion
    brain.ShadowTelemetryRegisteredEventCount =
        tonumber(details.registeredEventCount) or 0
    brain.ShadowTelemetryMissingCVars = CopyActionIds(details.missingCVars)

    local entries = EnsureLogDatabase().entries
    local recordIndex = 1
    local recordTotal = table.getn(entries)
    while recordIndex <= recordTotal do
        local record = entries[recordIndex]
        local outcome = type(record) == "table" and record.observedActualOutcome
        if type(outcome) == "table" and record.runtimeSessionId == runtimeSessionId then
            local telemetry = ShadowTelemetrySnapshot()
            outcome.telemetry = telemetry
            if table.getn(outcome.actions or {}) > 0 then
                if telemetry.available
                    and outcome.status == "telemetry_unavailable" then
                    outcome.status = "pending"
                    outcome.endReason = nil
                elseif not telemetry.available
                    and (outcome.status == "pending" or outcome.status == "observed") then
                    outcome.status = "telemetry_unavailable"
                    outcome.endReason = "telemetry_unavailable"
                end
            end
        end
        recordIndex = recordIndex + 1
    end
end

function brain.RegisterPolicy(policyId, resolver)
    if type(policyId) ~= "string" or policyId == "" or type(resolver) ~= "function" then
        return false
    end
    brain.Policies[policyId] = resolver
    return true
end

-- All event times and fieldMeta observations use GetTime seconds. Only
-- fields named *Ms are converted to integer milliseconds.
local function ObservationTime()
    if type(GetTime) == "function" then return GetTime() or 0 end
    return 0
end

local function Milliseconds(seconds)
    return math.floor(seconds * 1000 + 0.5)
end

local targetEpoch, equipmentEpoch = 0, 0
local targetObserved, lastTargetGUID, combatStartedAt, targetAcquiredAt
local encounterEpoch, waveStartedAt, observedWave = 0, nil, nil
local recentLivingEnemies, lastScanAt, scanUncertaintyUntil = {}
brain.slamEventGeneration = 0
local slam = { state = "idle" }

local function ResetMeleeScan()
    recentLivingEnemies, lastScanAt, scanUncertaintyUntil = {}, nil, nil
end

local function ChangeEpoch(target)
    if target then
        targetEpoch = targetEpoch + 1
        targetAcquiredAt = ObservationTime()
        targetObserved, lastTargetGUID = false, nil
    else
        equipmentEpoch = equipmentEpoch + 1
        equipmentChangedAt, mainHandEvent, offhandEvent = ObservationTime(), false, false
    end
    -- Never associate an old cast with a new target or weapon.
    if slam.active then
        slam = { state = "unknown", expires = ObservationTime() + 1.5 }
    else
        slam = { state = "idle" }
    end
end

-- ClearTarget can precede PLAYER_TARGET_CHANGED or suppress it when the
-- original GUID is restored in the same frame. Retire the snapshot now.
function brain.InvalidateTarget()
    ChangeEpoch(true)
end

local function ExpireSlam(now)
    if slam.expires and now > slam.expires then
        if slam.active and slam.state ~= "unknown" then
            slam = { state = "unknown", expires = now + 1.5 }
        else
            slam = { state = "idle" }
        end
    end
end

-- Vanilla cast events are local to the player. Extension events must also
-- match a Slam identity, target and bounded receipt window. A stop by itself
-- does not prove completion. No transition starts the GCD or a swing timer.
function brain.OnSlamCastEvent(name, spell, durationMs, targetGUID, sourceUnit)
    local now = ObservationTime()
    ExpireSlam(now)
    if sourceUnit and sourceUnit ~= "player" then return end
    if targetGUID == "" then targetGUID = nil end
    if targetGUID and lastTargetGUID and targetGUID ~= lastTargetGUID then return end
    if name == "SPELLCAST_DELAYED" and durationMs == nil then
        durationMs, spell = spell, nil
    end
    if name == "SPELLCAST_FAILED" and spell == "" then spell = nil end
    local identified = spell == "Slam" or spell == "猛击" or slamIds[tonumber(spell)]
    if spell and not identified then
        if name == "SPELLCAST_START" and slam.active then
            slam = { state = "unknown", expires = now + 1.5 }
        end
        return
    end
    if identified or slam.active then brain.slamEventGeneration = brain.slamEventGeneration + 1 end
    if name == "PENDING" or name == "SPELLCAST_START" then
        if not identified then return end
        if name == "PENDING" and slam.active then return end
        slam = {
            state = name == "PENDING" and "pending" or "started",
            targetGUID = targetGUID or lastTargetGUID, active = true,
            expires = now + 1.5,
        }
        local ms = tonumber(durationMs)
        if name == "SPELLCAST_START" and ms and ms > 0 then
            slam.endsAt = now + ms / 1000
            slam.expires = slam.endsAt + 1.5
        end
    elseif targetGUID and slam.targetGUID and targetGUID ~= slam.targetGUID then
        return
    elseif (name == "SPELLCAST_FAILED" or name == "SPELL_FAILED_SELF") and (identified or slam.active) then
        slam = { state = "failed", expires = now + 1.5 }
    elseif not slam.active then
        return
    elseif name == "SPELLCAST_DELAYED" and slam.endsAt then
        local ms = tonumber(durationMs)
        if ms and ms >= 0 then
            slam.state = "delayed"
            slam.endsAt = slam.endsAt + ms / 1000
            slam.expires = slam.endsAt + 1.5
        end
    elseif name == "SPELLCAST_STOP" then
        slam.state, slam.endsAt, slam.expires = "unknown", nil, now + 1.5
    elseif name == "SPELL_GO_SELF" and identified then
        slam = { state = "completed", expires = now + 1.5 }
    elseif name == "SPELLCAST_INTERRUPTED" then
        slam = { state = "canceled", expires = now + 1.5 }
    end
end

local function ObserveSlam(state)
    ExpireSlam(state.observedAt)
    state.slamCastState = slam.state
    state.slamEventGeneration = brain.slamEventGeneration
    state.slamCastStateKnown = slam.state ~= "unknown"
    state.slamRemainingMsKnown = false
    if slam.endsAt and slam.endsAt > state.observedAt then
        state.slamRemainingMs = math.max(1, Milliseconds(slam.endsAt - state.observedAt))
        state.slamRemainingMsKnown = true
    elseif not slam.active and slam.state ~= "unknown" then
        state.slamRemainingMs = 0
        state.slamRemainingMsKnown = true
    end
end
brain.ObserveSlam = ObserveSlam

local function AutoFlushTrackA(reason)
    local stream = brain.ContinuousShadowStream
    if type(WriteCustomFile) == "function"
        and (stream.pendingFlushCount > 0 or table.getn(stream.confirmations) > 0) then
        brain.FlushTrackAShadowStream(reason, false)
    end
end

local observationFrame = CreateFrame("Frame")
for _, name in ipairs({
    "PLAYER_TARGET_CHANGED", "UNIT_INVENTORY_CHANGED", "PLAYER_EQUIPMENT_CHANGED",
    "PLAYER_REGEN_DISABLED", "PLAYER_REGEN_ENABLED", "PLAYER_ENTERING_WORLD", "PLAYER_LOGOUT",
    "UNIT_CASTEVENT",
    "SPELLCAST_START", "SPELLCAST_DELAYED", "SPELLCAST_STOP", "SPELLCAST_FAILED",
    "SPELLCAST_INTERRUPTED", "SPELL_CAST_EVENT", "SPELL_GO_SELF", "SPELL_FAILED_SELF",
}) do
    -- Some clients lack the equipment and typed spell events.
    pcall(observationFrame.RegisterEvent, observationFrame, name)
end
observationFrame:SetScript("OnEvent", function()
    if event == "PLAYER_TARGET_CHANGED" then
        ChangeEpoch(true)
    elseif event == "PLAYER_EQUIPMENT_CHANGED" then
        ChangeEpoch(false)
    elseif event == "UNIT_INVENTORY_CHANGED" then
        if arg1 == "player" then ChangeEpoch(false) end
    elseif event == "UNIT_CASTEVENT" then
        if playerGUID and arg1 == playerGUID then
            if arg3 == "MAINHAND" then mainHandEvent = true end
            if arg3 == "OFFHAND" then offhandEvent = true end
        end
    elseif event == "PLAYER_REGEN_DISABLED" then
        encounterEpoch = encounterEpoch + 1
        combatStartedAt = ObservationTime()
        waveStartedAt, observedWave = combatStartedAt, nil
        local stream = brain.ContinuousShadowStream
        stream.encounterId, stream.encounterStartedAt = encounterEpoch, combatStartedAt
        stream.encounterSeqStart, stream.encounterEndedAt = nil, nil
        stream.encounterConfirmedCount, stream.encounterExportedCount = 0, 0
        stream.encounterFirstExportedSeq, stream.encounterLastExportedSeq = nil, nil
        stream.encounterContiguous = true
        stream.encounterDroppedCount, stream.openerTruncated = 0, false
    elseif event == "PLAYER_LOGOUT" then
        AutoFlushTrackA("player_logout")
    elseif event == "PLAYER_REGEN_ENABLED" or event == "PLAYER_ENTERING_WORLD" then
        if combatStartedAt then brain.ContinuousShadowStream.encounterEndedAt = ObservationTime() end
        if event == "PLAYER_REGEN_ENABLED" then AutoFlushTrackA("combat_end") end
        combatStartedAt, waveStartedAt, observedWave = nil, nil, nil
        ResetMeleeScan()
        if event == "PLAYER_ENTERING_WORLD" then targetAcquiredAt = nil end
        slam = { state = "idle" }
    elseif event == "SPELL_CAST_EVENT" then
        if not brain.SlamSpellIds[tonumber(arg2)] then return end
        if arg1 == 1 then
            brain.OnSlamCastEvent("PENDING", arg2, nil, arg4, "player")
        elseif arg1 == 0 then
            -- Even a failure before START advances the generation, preventing
            -- the synchronous caller from installing synthetic pending state.
            brain.OnSlamCastEvent("SPELLCAST_FAILED", arg2, nil, arg4, "player")
        end
    elseif event == "SPELL_GO_SELF" then
        brain.OnSlamCastEvent(event, arg2, nil, arg4, "player")
    elseif event == "SPELL_FAILED_SELF" then
        if brain.SlamSpellIds[tonumber(arg1)] then brain.OnSlamCastEvent(event, arg1, arg2) end
    else
        brain.OnSlamCastEvent(event, arg1, arg2)
    end
end)

local function LearnedSpell(names)
    if not Cat2 or type(Cat2.GetSpellID) ~= "function" then return nil end
    local observed = false
    for _, name in ipairs(names) do
        local ok, id = pcall(Cat2.GetSpellID, name)
        if ok and tonumber(id) then
            if tonumber(id) > 0 then return true end
            observed = true
        end
    end
    if observed then return false end
    return nil
end

local function EquipLocation(link)
    if type(link) ~= "string" or type(GetItemInfo) ~= "function" then return nil end
    local _, _, id = string.find(link, "item:([0-9]+)")
    local ok, name, item, quality, level, class, subclass, stack, equip, alternate =
        pcall(GetItemInfo, tonumber(id) or link)
    if ok then
        if type(equip) == "string" then return equip end
        if type(alternate) == "string" then return alternate end
    end
    return nil
end

local function EquippedWeaponMode()
    -- Empty slot 17 does not establish a two-hander. A shield or a
    -- missing main hand does not establish dual wield.
    if type(GetInventoryItemLink) ~= "function" then return "unknown" end
    local mainOk, main = pcall(GetInventoryItemLink, "player", 16)
    local offOk, off = pcall(GetInventoryItemLink, "player", 17)
    if not mainOk or not offOk or not main then return "unknown" end
    local mh, oh = EquipLocation(main), EquipLocation(off)
    if mh == "INVTYPE_2HWEAPON" and not off then return "2h" end
    if (mh == "INVTYPE_WEAPON" or mh == "INVTYPE_WEAPONMAINHAND")
        and (oh == "INVTYPE_WEAPON" or oh == "INVTYPE_WEAPONOFFHAND") then
        return "dw"
    end
    return "unknown"
end

local function FirstValue(primary, secondary, key)
    if primary and primary[key] ~= nil then return primary[key] end
    if secondary then return secondary[key] end
    return nil
end

local function TalentPoints(tab)
    if type(GetTalentTabInfo) == "function" then
        local ok, name, icon, spent = pcall(GetTalentTabInfo, tab)
        if ok and type(spent) == "number" and spent >= 0 then return spent end
    end
    if type(GetTalentInfo) ~= "function" then return nil end
    local count
    if type(GetNumTalents) == "function" then
        local ok, total = pcall(GetNumTalents, tab)
        if not ok or type(total) ~= "number" or total < 0 or total ~= math.floor(total) then return nil end
        count = total
    end
    local points = 0
    for i = 1, count or 64 do
        local ok, name, icon, tier, column, rank = pcall(GetTalentInfo, tab, i)
        if not ok then return nil end
        if not count and i > 1 and not name and rank == nil then return points end
        if type(rank) ~= "number" or rank < 0 then return nil end
        points = points + rank
    end
    if count then return points end
    return nil
end

local function TalentAllocation(context)
    local arms, fury, protection = TalentPoints(1), TalentPoints(2), TalentPoints(3)
    local conflict = false
    local function include(a, f, p)
        if type(a) == "table" then
            a, f, p = a.arms or a[1], a.fury or a[2], a.protection or a[3]
        elseif type(a) == "string" and string.find(a, "/") then
            local _, _, first, second, third = string.find(a, "^([^/]*)/([^/]*)/([^/]*)$")
            a, f, p = first, second, third
        end
        a, f, p = tonumber(a), tonumber(f), tonumber(p)
        if (a and arms and arms ~= a) or (f and fury and fury ~= f)
            or (p and protection and protection ~= p) then conflict = true end
        arms, fury, protection = arms or a, fury or f, protection or p
    end
    if not (arms and fury and protection) then
        local info = context and context.playerInformation or Cat2 and Cat2.PlayerInformation
        include(info and info.basic and info.basic.talentSummary)
        if Cat2 and type(Cat2.GetTalentSummary) == "function" then
            local ok, a, f, p = pcall(Cat2.GetTalentSummary)
            if ok then include(a, f, p) end
        end
    end
    -- Unknown tabs leave the spell signature usable. Every measured tab
    -- must fit the same build, even when the total cannot be reconstructed.
    local function fits(a, f)
        return not conflict and (not arms or arms == a) and (not fury or fury == f)
            and (not protection or protection == 0)
    end
    local allocation
    if arms and fury and protection and not conflict then
        allocation = arms .. "/" .. fury .. "/" .. protection
    end
    return allocation, fits(21, 30), fits(17, 34)
end

function brain.GetTrackFingerprint(state, context)
    state = state or {}
    local sweep = FirstValue(state, context, "hasSweepingStrikes")
    local thirst = FirstValue(state, context, "hasBloodthirst")
    local mode = FirstValue(state, context, "weaponMode") or EquippedWeaponMode()
    if sweep == nil then sweep = LearnedSpell(sweepingSpellNames) end
    if thirst == nil then thirst = LearnedSpell(bloodthirstSpellNames) end
    local sweepKnown = type(sweep) == "boolean" and FirstValue(state, context, "hasSweepingStrikesKnown") ~= false
    local thirstKnown = type(thirst) == "boolean" and FirstValue(state, context, "hasBloodthirstKnown") ~= false
    local track = "unknown"
    local allocation, fitsA, fitsB = TalentAllocation(context)
    if (mode ~= "dw" and mode ~= "2h") or FirstValue(state, context, "weaponModeKnown") == false then
        mode = "unknown"
    end
    if (not state.classFile or state.classFile == "WARRIOR")
        and sweepKnown and thirstKnown then
        if mode == "2h" and sweep == true and thirst == false and fitsA then
            track = "track_a"
        elseif mode == "dw" and thirst == true and sweep == false and fitsB then
            track = "track_b"
        end
    end
    return {
        track = track, weaponMode = mode,
        talentAllocation = allocation, talentAllocationKnown = allocation ~= nil,
        hasSweepingStrikes = sweep == true, hasSweepingStrikesKnown = sweepKnown,
        hasBloodthirst = thirst == true, hasBloodthirstKnown = thirstKnown,
        weaponModeKnown = mode ~= "unknown",
        offhandSwingKnown = mode == "dw" and FirstValue(state, context, "offhandSwingKnown") == true,
        equipmentEpoch = FirstValue(state, context, "equipmentEpoch") or equipmentEpoch,
    }
end

local candidateSpells = {
    ["warrior.battle_stance"] = { "战斗姿态", "Battle Stance" },
    ["warrior.berserker_stance"] = { "狂暴姿态", "Berserker Stance" },
    ["warrior.execute"] = { "斩杀", "Execute" },
    ["warrior.slam"] = { "猛击", "Slam" },
    ["warrior.battle_shout"] = { "战斗怒吼", "Battle Shout" },
    ["warrior.hamstring"] = { "断筋", "Hamstring" },
    ["warrior.cleave"] = { "顺劈斩", "Cleave" },
    ["warrior.heroic_strike"] = { "英勇打击", "Heroic Strike" },
    ["warrior.overpower"] = { "压制", "Overpower" },
}

local targetedMeleeActions = {
    "warrior.execute", "warrior.slam", "warrior.cleave", "warrior.heroic_strike",
    "warrior.hamstring", "warrior.sunder", "warrior.sunder_armor", "warrior.overpower",
}

local function ObserveReadiness(state, supplied)
    local ready = {}
    if state.classFile == "WARRIOR" then
        if state.berserkerRageCooldownKnown then
            ready["warrior.berserker_rage"] = state.berserkerRageCooldown == 0
        end
        for key, names in pairs(candidateSpells) do
            local remaining, known = ProbeSpellCooldown(names)
            if known then ready[key] = remaining == 0 end
        end
        if ready["warrior.overpower"] then
            ready["warrior.overpower"] = nil
            if type(Cat2.WarriorOverpower) == "function" then
                local ok, active = pcall(Cat2.WarriorOverpower)
                if ok then ready["warrior.overpower"] = active == true end
            end
        end
    end
    if type(supplied) == "table" then
        for key, value in pairs(supplied) do
            if type(value) == "boolean" then ready[key] = value end
        end
    end
    -- Cooldown and injected readiness cannot authorize an illegal hit.
    local physical = state.targetExists and state.targetCanAttack
        and not state.targetIsDead and not state.targetPhysicalImmune
    local close = state.targetMeleeRangeKnown and state.targetMeleeRange == true
    if not physical or not close then
        for _, key in ipairs(targetedMeleeActions) do ready[key] = false end
    end
    if not physical or not (close or (state.meleeCountLowerKnown and state.meleeCountLower >= 1)) then
        ready["warrior.whirlwind"], ready["warrior.sweeping_strikes"] = false, false
    end
    state.actionReady = ready
end

local stanceIds = { [1] = 2457, [2] = 71, [3] = 2458, [2457] = 2457, [71] = 71, [2458] = 2458 }
local function ObserveStance(value)
    if value == nil and type(GetShapeshiftFormInfo) == "function" then
        for i = 1, 3 do
            local ok, texture, name, active = pcall(GetShapeshiftFormInfo, i)
            if ok and (active == 1 or active == true) then return stanceIds[i] end
        end
    end
    if value == nil and type(GetShapeshiftForm) == "function" then
        local ok, index = pcall(GetShapeshiftForm)
        if ok then value = index end
    end
    return stanceIds[tonumber(value)]
end

local function Nonnegative(value)
    return type(value) == "number" and value >= 0 and value - value == 0
end

local function ProbeMeleeDistance(context, temporary)
    if type(UnitXP) ~= "function" or temporary.targetMeleeRangeKnown == false
        or temporary.targetMeleeDistanceKnown == false
        or (context and (context.targetMeleeRangeKnown == false
            or context.targetMeleeDistanceKnown == false)) then return nil end
    local ok, distance = pcall(UnitXP, "distanceBetween", "player", "target", "meleeAutoAttack")
    if ok and Nonnegative(distance) then return distance end
    return nil
end

-- Installed Cat2's damage-school library has no physical school. For a
-- different unit require affirmative evidence keyed by its live GUID.
local function PhysicalImmunity(context, temporary, guid)
    local supplied = context and context.physicalImmuneByGUID
    local observed = temporary.physicalImmuneByGUID
    local a, b
    if type(supplied) == "table" then a = supplied[guid] end
    if type(observed) == "table" then b = observed[guid] end
    if a == true or a == 1 or b == true or b == 1 then return true end
    if a == false or a == 0 or b == false or b == 0 then return false end
    return nil
end

local function TargetPhysicalImmune(context, temporary)
    local immune = context and context.targetPhysicalImmune
    return immune == true or immune == 1 or temporary.targetPhysicalImmune == true
        or temporary.targetPhysicalImmune == 1
        or PhysicalImmunity(context, temporary, temporary.targetGUID) == true
end

function brain.CanRetarget(context, unit, expectedGUID)
    if type(UnitExists) ~= "function" or type(UnitCanAttack) ~= "function"
        or type(UnitIsDead) ~= "function" then return false end
    local current, currentGUID = UnitExists("target")
    local exists, guid = UnitExists(unit)
    if not current or current == 0 or not currentGUID or currentGUID == "" or currentGUID ~= expectedGUID
        or not exists or exists == 0 or not guid or guid == "" or guid == currentGUID then return false end
    local info = context.playerInformation or Cat2.PlayerInformation
    local attackable = UnitCanAttack("player", unit)
    return attackable and attackable ~= 0 and not UnitIsDead(unit)
        and info and info.temporary and PhysicalImmunity(context, info.temporary, guid) == false
end

local catBossNames = { ["克尔苏加德"] = true, ["拉格纳罗斯"] = true }

local function ObserveTarget(state, context, temporary)
    local observed = state.targetExists and temporary.initialized ~= false
    local maximum = FirstValue(context, temporary, "targetMaxHealth")
    local validated = FirstValue(context, temporary, "targetMaxHealthKnown")
    local source = "context.targetMaxHealth"
    if observed and maximum == nil and type(UnitHealthMax) == "function" then
        local ok, raw = pcall(UnitHealthMax, "target")
        if ok then
            source = "UnitHealthMax"
            maximum = tonumber(raw)
            validated = validated ~= false and Nonnegative(temporary.targetHealth)
                and maximum ~= nil and temporary.targetHealth <= maximum
        end
    end
    -- An unvalidated estimate or a percent denominator cannot qualify for
    -- an absolute HP threshold.
    state.targetMaxHealthKnown = observed and validated == true and Nonnegative(maximum)
        and maximum > 100 and FirstValue(context, temporary, "targetHealthUnits") ~= "percent"
        and FirstValue(context, temporary, "targetMaxHealthEstimated") ~= true
    state.targetMaxHealth = state.targetMaxHealthKnown and maximum or 0
    state.targetHealthKnown = observed and Nonnegative(temporary.targetHealth)
        and state.targetMaxHealthKnown and temporary.targetHealth <= maximum
        and temporary.targetHealthKnown ~= false
    state.targetPercentHealthKnown = observed and Nonnegative(temporary.targetPercentHealth)
        and temporary.targetPercentHealth <= 100 and temporary.targetPercentHealthKnown ~= false
    if state.targetHealthKnown and temporary.targetPercentHealth == nil
        and temporary.targetPercentHealthKnown ~= false then
        state.targetPercentHealth = state.targetHealth / maximum * 100
        state.targetPercentHealthKnown = true
    end
    local ids = FirstValue(context, temporary, "confirmedBossIds") or brain.ConfirmedBossIds
    local npc = FirstValue(context, temporary, "targetId")
    local listed = type(ids) == "table" and (ids[state.targetGUID] or ids[npc]) == true
    local classification = type(state.targetClassification) == "string"
        and string.upper(state.targetClassification) or ""
    state.targetIsConfirmedBoss = observed and (classification == "WORLDBOSS"
        or state.targetLevel == -1 or listed
        or FirstValue(context, temporary, "targetIsConfirmedBoss") == true)
    state.targetIsConfirmedBossKnown = observed and (state.targetIsConfirmedBoss
        or (state.targetClassification ~= nil and state.targetLevelKnown))
    state.targetIsCatBossLike = state.targetIsConfirmedBoss
        or (observed and (classification == "RAREELITE" or catBossNames[state.targetName] == true))
        or (state.targetMaxHealthKnown and state.targetMaxHealth > 300000)
    state.targetIsCatBossLikeKnown = state.targetIsCatBossLike
        or (state.targetIsConfirmedBossKnown and state.targetMaxHealthKnown)
    local active = FirstValue(context, temporary, "activeBossPresent")
    state.activeBossPresent = active == true or (state.targetIsConfirmedBoss
        and state.targetCanAttack and not state.targetIsDead)
    state.activeBossPresentKnown = state.activeBossPresent or type(active) == "boolean"
    state.targetPhysicalImmune = TargetPhysicalImmune(context, temporary)
    state.physicalRetarget = FirstValue(context, temporary, "physicalRetarget")
    state.physicalRetargetKnown = (type(state.physicalRetarget) == "string"
        and string.find(state.physicalRetarget, "^target:.+") ~= nil)
        or (observed and state.targetCanAttack and not state.targetIsDead
        and not state.targetPhysicalImmune)
    return source
end

local function InactiveEnemy(guid)
    local ok, dead = pcall(UnitIsDead, guid)
    if ok and (dead == true or dead == 1) then return true end
    local found, exists = pcall(UnitExists, guid)
    if not found or not exists or exists == 0 then return false end
    local checked, attackable = pcall(UnitCanAttack, "player", guid)
    return checked and (attackable == false or attackable == 0)
end

-- A large hitbox can put a secondary in melee beyond the scanner's radius.
local function DistantEnemy(guid)
    local ok, distance = pcall(UnitXP, "distanceBetween", "player", guid)
    local measured, melee = pcall(UnitXP, "distanceBetween", "player", guid, "meleeAutoAttack")
    return ok and Nonnegative(distance) and distance >= 7
        and measured and Nonnegative(melee) and melee > 0
end

-- Cat2 counts a GUID on eviction, then omits it until the next 200 ms
-- nameplate poll. Remember adds even on scans that already prove a pack.
local function SingleTargetScan(state, units, total, living)
    local now, guid = state.observedAt, state.targetGUID
    if lastScanAt and now < lastScanAt then ResetMeleeScan() end
    if not state.nearbyEnemiesKnown then return false end
    local single = units == nil or (type(units) == "table" and units[guid]
        and CountTableEntries(units) == 1)
    local accounted = state.nearbyEnemies
    if type(living) == "table" then
        accounted = 0
        single = single and living[guid]
        for other, alive in pairs(living) do
            if alive then
                accounted = accounted + 1
                if other ~= guid then
                    recentLivingEnemies[other] = now
                    if not DistantEnemy(other) then single = false end
                end
            end
        end
        single = single and (total == nil or total == accounted)
    else
        single = single and living == nil and (total == nil or total == 1)
        living = nil
    end

    local missing, uncertain = 0, false
    for other, seen in pairs(recentLivingEnemies) do
        if other == guid or now - seen > 0.50 then
            recentLivingEnemies[other] = nil
        elseif not living or not living[other] then
            -- Only a newly missing GUID can explain this scan's eviction.
            if seen == lastScanAt and now - seen <= 0.20 then missing = missing + 1 end
            if InactiveEnemy(other) then
                recentLivingEnemies[other] = nil
            elseif not DistantEnemy(other) then
                uncertain = true
            end
        end
    end
    -- Unidentified evictions cannot be resolved by probing a known GUID.
    if total and total > accounted + missing then scanUncertaintyUntil = now + 0.30 end
    lastScanAt = now
    return single, uncertain or (scanUncertaintyUntil and now < scanUncertaintyUntil)
end

local function ObserveMelee(state, context, temporary, units, total, living)
    local lower = FirstValue(context, temporary, "meleeCountLower")
    local upper = FirstValue(context, temporary, "meleeCountUpper")
    if Nonnegative(lower) and lower == math.floor(lower)
        and (upper == nil or (Nonnegative(upper) and upper == math.floor(upper) and upper >= lower)) then
        state.meleeCountSource = FirstValue(context, temporary, "meleeCountSource") or "supplied_bounds"
    else
        -- Recheck candidates from Cat2's seven-yard scan in melee mode.
        upper = nil
        lower = 0
        local source = "unknown"
        if state.targetMeleeRange and state.targetCanAttack and not state.targetIsDead
            and not state.targetPhysicalImmune then
            lower, source = 1, "target_melee"
        end
        if type(units) == "table" and type(UnitXP) == "function" then
            local count = 0
            for guid, included in pairs(units) do
                if included and (guid ~= state.targetGUID or not state.targetPhysicalImmune) then
                    local ok, distance = pcall(UnitXP, "distanceBetween", "player", guid, "meleeAutoAttack")
                    if ok and distance == 0 then count = count + 1 end
                end
            end
            lower, source = math.max(count, lower), "Cat2.ScanNearbyEnemies+UnitXP"
        end
        state.meleeCountSource = source
    end
    -- Current contradictions invalidate even supplied bounds. Only inferred
    -- bounds depend on the scan history.
    local single, uncertain = SingleTargetScan(state, units, total, living)
    if upper == 1 and state.nearbyEnemiesKnown and not single then
        upper = nil
    elseif upper == nil and lower <= 1 and single and not uncertain and state.nearbyEnemies == 1
        and FirstValue(context, temporary, "nearbyEnemiesKnown") ~= false
        and FirstValue(context, temporary, "meleeCountUpperKnown") ~= false
        and temporary.initialized ~= false and state.targetExists and state.targetCanAttack
        and not state.targetIsDead and not state.targetPhysicalImmune then
        upper = 1
    end
    state.meleeCountLower, state.meleeCountUpper = lower, upper
    state.meleeCountLowerKnown = state.meleeCountSource ~= "unknown"
    state.meleeCountUpperKnown = upper ~= nil
end

local observationSources = {
    nowMs = "GetTime", weaponMode = "equipped_hands",
    targetLevel = "UnitLevel", targetMeleeRange = "UnitXP", stance = "GetShapeshiftForm",
    targetEpoch = "PLAYER_TARGET_CHANGED+GUID", equipmentEpoch = "inventory_events",
    mainHandSwingRemaining = "Cat2.GetMainHandLeft+GetMainHandTime",
    offhandSwingRemaining = "offhand_clock", offhandSwing = "offhand_clock",
    queuedSwing = "GetActionText+IsCurrentAction", nearbyEnemies = "Cat2.ScanNearbyEnemies",
    slamCastState = "cast_events", slamRemainingMs = "cast_events",
    encounterEpoch = "PLAYER_REGEN_DISABLED", encounterAgeMs = "combat_entry",
    combatAgeMs = "combat_entry", waveAgeMs = "combat_entry+wave",
    targetCombatAgeMs = "combat_entry+target_epoch", talentAllocation = "talent_summary",
    brotherhoodPieceCount = "GetInventoryItemLink", dreadnaughtPieceCount = "GetInventoryItemLink",
    hasSweepingStrikes = "Cat2.GetSpellID", hasBloodthirst = "Cat2.GetSpellID",
    targetIsConfirmedBoss = "classification+level+boss_list",
    targetIsCatBossLike = "confirmed_boss+classification+name+absolute_hp", activeBossPresent = "visible_boss",
}

local function FieldMetadata(state, temporary, context, hpSource)
    local metadata = {}
    local refreshed = tonumber(temporary.lastRefreshTime) or state.observedAt
    for flag, value in pairs(state) do
        if string.sub(flag, -5) == "Known" then
            local key = string.sub(flag, 1, -6)
            local source = state[key .. "Source"] or observationSources[key]
            if key == "stance" and temporary.stance ~= nil then source = nil end
            if string.sub(key, -8) == "Cooldown" then source = "Cat2.GetSpellCooldown" end
            if key == "targetMaxHealth" then source = hpSource end
            if key == "meleeCountLower" or key == "meleeCountUpper" then source = state.meleeCountSource end
            if context and context[key] ~= nil and key ~= "gcd" and key ~= "rage"
                and key ~= "targetPercentHealth" then source = "context" end
            if FirstValue(context, temporary, flag) == false then
                value = false
                state[flag] = false
            end
            metadata[key] = {
                known = value == true,
                observedAt = source and state.observedAt or refreshed,
                source = source or "Cat2.PlayerInformation",
            }
        end
    end
    state.fieldMeta = metadata
end

local function ObserveCombatClocks(state, context, temporary)
    state.encounterEpoch, state.encounterEpochKnown = encounterEpoch, true
    local age = FirstValue(context, temporary, "encounterAgeMs") or FirstValue(context, temporary, "combatAgeMs")
    if state.inCombat and combatStartedAt then
        age = Milliseconds(state.observedAt - combatStartedAt)
    elseif state.inCombatKnown and not state.inCombat then
        age = 0
    end
    state.encounterAgeMs, state.encounterAgeMsKnown = age, Nonnegative(age)
    state.combatAgeMs, state.combatAgeMsKnown = age, state.encounterAgeMsKnown
    local wave = state.waveId or state.waveIndex
    if state.inCombat and wave ~= nil then
        if observedWave ~= nil and observedWave ~= wave then waveStartedAt = state.observedAt end
        observedWave = wave
    end
    local waveAge = FirstValue(context, temporary, "waveAgeMs")
    if waveAge == nil and state.inCombat and waveStartedAt then
        waveAge = Milliseconds(state.observedAt - waveStartedAt)
    end
    state.waveAgeMs = waveAge or age
    state.waveAgeMsKnown = Nonnegative(state.waveAgeMs)
    -- Only Cat's trinket gate depends on the acquisition time of this GUID.
    state.targetAcquiredAt = targetAcquiredAt
    local targetAge = FirstValue(context, temporary, "targetCombatAgeMs") or age
    if state.inCombat and targetAcquiredAt then
        local elapsed = Milliseconds(state.observedAt - targetAcquiredAt)
        targetAge = math.min(elapsed, tonumber(targetAge) or elapsed, tonumber(age) or elapsed)
    end
    state.targetCombatAgeMs, state.targetCombatAgeMsKnown = targetAge, Nonnegative(targetAge)
end

-- Brotherhood membership is slot-specific, as in the historical build.
local brotherhood = {[1]=47270, [2]=47275, [3]=47271, [5]=47272, [7]=47273, [8]=47274}
local gear = {}
local function ObserveSets(state)
    if gear.epoch ~= equipmentEpoch or gear.api ~= GetInventoryItemLink then
        local pieces, dread, known = 0, 0, type(GetInventoryItemLink) == "function"
        if known then
            for slot = 1, 19 do
                local ok, link = pcall(GetInventoryItemLink, "player", slot)
                if not ok then known = false
                elseif link then
                    local _, _, raw = string.find(tostring(link), "item:([0-9]+)")
                    local id = tonumber(raw)
                    if not id then known = false
                    elseif brotherhood[slot] == id then pieces = pieces + 1
                    elseif id >= 47261 and id <= 47269 then dread = dread + 1 end
                end
            end
        end
        gear = {epoch=known and equipmentEpoch, api=GetInventoryItemLink,
            pieces=pieces, dread=dread, known=known}
    end
    state.brotherhoodPieceCount, state.brotherhoodPieceCountKnown = gear.pieces, gear.known
    state.dreadnaughtPieceCount, state.dreadnaughtPieceCountKnown = gear.dread, gear.known
end

local function TalentRank(tab, index, maximum)
    local ok, rank
    if type(GetTalentInfo) == "function" then
        local name, icon, tier, column
        ok, name, icon, tier, column, rank = pcall(GetTalentInfo, tab, index)
    elseif Cat2 and type(Cat2.IsTalentLearned) == "function" then
        ok, rank = pcall(Cat2.IsTalentLearned, tab, index)
    end
    if ok and Nonnegative(rank) and rank <= maximum and rank == math.floor(rank) then return rank end
end

local function ObserveCosts(state, context, temporary)
    ObserveSets(state)
    local discount = state.brotherhoodPieceCount >= 3 and 5 or 0
    local hsRank, executeRank = TalentRank(1, 1, 3), TalentRank(2, 13, 2)
    local base = FirstValue(context, temporary, "baseHsCost")
    local hsSource = "baseHsCost"
    if not Nonnegative(base) or base < 12 or base > 15 then
        base = 15 - (hsRank or (state.track == "track_a" and 3 or 0))
        hsSource = hsRank and "Improved Heroic Strike" or "build_default"
    end
    local function price(key, value, source)
        local explicit = FirstValue(context, temporary, key)
        if explicit ~= nil then value, source = explicit, "Cat2.PlayerInformation" end
        local known = Nonnegative(value) and value > 0 and FirstValue(context, temporary, key .. "Known") ~= false
        state[key], state[key .. "Known"], state[key .. "Source"] = known and value or nil, known, source
    end
    price("whirlwindCost", 25 - discount, "base+Brotherhood")
    price("heroicStrikeCost", base - discount, hsSource .. "+Brotherhood")
    price("cleaveCost", 20, "base")
    price("executeCost", 15 - (executeRank == 2 and 5 or executeRank == 1 and 2 or 0),
        executeRank and "Improved Execute" or "base")
    local cost = FirstValue(context, temporary, "sweepingCost")
    local source = "Cat2.PlayerInformation"
    if cost == nil then cost, source = brain.CalibratedSweepingStrikesCost, "calibrated" end
    if cost == nil and type(BrainOfCatCharacterDB) == "table" then
        cost, source = BrainOfCatCharacterDB.sweepingStrikesCost, "BrainOfCatCharacterDB"
    end
    local controller = BrainOfCat.TrackAPolicyBrain
    if cost == nil and controller and controller.Policy then
        cost, source = controller.Policy.sweeping_cost_default, "policy_configuration"
    end
    state.sweepingCostSource = source
    state.sweepingCost = cost == 20 and 20 or 30
    state.sweepingCostKnown = (cost == nil or cost == 0 or cost == 20 or cost == 30)
        and FirstValue(context, temporary, "sweepingCostKnown") ~= false
end

local function ObserveWarrior(state, context, temporary)
    state.stance = ObserveStance(FirstValue(context, temporary, "stance"))
    state.stanceKnown = state.stance ~= nil
    ObserveCombatClocks(state, context, temporary)
    state.sweepingStrikesCooldown, state.sweepingStrikesCooldownKnown = ProbeSpellCooldown(sweepingSpellNames)
    state.deathWishCooldown, state.deathWishCooldownKnown = ProbeSpellCooldown(deathWishSpellNames)
    state.recklessnessCooldown, state.recklessnessCooldownKnown = ProbeSpellCooldown(recklessnessSpellNames)
    state.berserkerRageCooldown, state.berserkerRageCooldownKnown = ProbeSpellCooldown(berserkerRageSpellNames)
    local buffs = temporary.buff
    local known = type(buffs) == "table" and temporary.initialized ~= false
    state.sweepingActiveKnown, state.flurryActiveKnown, state.battleShoutActiveKnown = known, known, known
    state.sweepingActive = known and (buffs["横扫攻击"] or buffs["Sweeping Strikes"]) and true or false
    state.flurryActive = known and (buffs["乱舞"] or buffs["Flurry"]) and true or false
    state.battleShoutActive = known and (buffs["战斗怒吼"] or buffs["Battle Shout"]) and true or false
    ObserveSlam(state)
    ObserveReadiness(state, FirstValue(context, temporary, "actionReady"))
    state.weaponMode = FirstValue(context, temporary, "weaponMode")
    state.weaponModeKnown = FirstValue(context, temporary, "weaponModeKnown")
    state.hasSweepingStrikes = FirstValue(context, temporary, "hasSweepingStrikes")
    state.hasBloodthirst = FirstValue(context, temporary, "hasBloodthirst")
    state.hasSweepingStrikesKnown = FirstValue(context, temporary, "hasSweepingStrikesKnown")
    state.hasBloodthirstKnown = FirstValue(context, temporary, "hasBloodthirstKnown")
    local offhand = FirstValue(context, temporary, "offhandSwingRemaining")
    local offhandAt = FirstValue(context, temporary, "offhandSwingObservedAt")
    local fresh = not equipmentChangedAt or offhandEvent == true
    if offhandAt ~= nil then
        fresh = Nonnegative(offhandAt) and offhandAt <= state.observedAt
            and (not equipmentChangedAt or offhandAt > equipmentChangedAt)
    end
    state.offhandSwingKnown = fresh and Nonnegative(offhand)
        and FirstValue(context, temporary, "offhandSwingKnown") == true
    local fingerprint = brain.GetTrackFingerprint(state, context)
    for key, value in pairs(fingerprint) do state[key] = value end
    if state.classFile == "WARRIOR" then ObserveCosts(state, context, temporary) end
    state.offhandSwingRemainingKnown = state.offhandSwingKnown
    if state.offhandSwingKnown then state.offhandSwingRemaining = offhand end
end

-- ConfigurationRunner refreshes this context snapshot once before normal cards execute.
function brain.BuildState(context)
    local playerInformation = context and context.playerInformation or Cat2 and Cat2.PlayerInformation
    local basic = playerInformation and playerInformation.basic or {}
    local temporary = playerInformation and playerInformation.temporary or {}
    playerGUID = basic.guid
    local nearbyEnemies = nil
    local nearbyEnemiesKnown = false
    local nearbyUnits, totalEnemies, livingEnemies
    if targetObserved and lastTargetGUID ~= temporary.targetGUID then ChangeEpoch(true) end
    if not targetAcquiredAt and temporary.targetExists then targetAcquiredAt = ObservationTime() end
    targetObserved, lastTargetGUID = true, temporary.targetGUID
    local power = temporary.power or 0
    local maximumPower = temporary.maximumPower or 0
    local powerType = temporary.powerType
    local rage = nil
    local maximumRage = nil
    local energy = nil
    local maximumEnergy = nil
    local mana = nil
    local maximumMana = nil
    local bloodrageCooldown, bloodrageCooldownKnown =
        ProbeSpellCooldown(bloodrageSpellNames)
    local bloodthirstCooldown, bloodthirstCooldownKnown =
        ProbeSpellCooldown(bloodthirstSpellNames)
    local whirlwindCooldown, whirlwindCooldownKnown =
        ProbeSpellCooldown(whirlwindSpellNames)
    local mainHandSwingRemaining, mainHandSwingRemainingKnown =
        ProbeMainHandSwingRemaining(temporary.inCombat == true)
    local queuedSwing, queuedSwingKnown = brain.ProbeQueuedSwing()
    -- Both frozen policy schemas encode an observed empty queue as KEEP.
    -- This sentinel must never count as evidence of a successful cancel.
    if queuedSwing == "NONE" then queuedSwing = "KEEP" end
    local targetLevel, targetLevelKnown =
        ProbeTargetLevel(temporary.targetExists and true or false, temporary.targetLevel)

    -- WoW reports the active resource as a numeric power type. Keep the generic
    -- value for every class, and expose typed values only when they really are
    -- that resource. Shifted druids also retain the mana value Cat2 captures.
    if powerType == 1 then
        rage = power
        maximumRage = maximumPower
    elseif powerType == 3 then
        energy = power
        maximumEnergy = maximumPower
    elseif powerType == 0 then
        mana = power
        maximumMana = maximumPower
    end
    if basic.classFile == "DRUID" and powerType ~= 0 then
        mana = temporary.mana or 0
        maximumMana = temporary.maxMana or 0
    end

    if temporary.targetExists and Cat2 and Cat2.SuperWoW and type(Cat2.ScanNearbyEnemies) == "function" then
        local ok, scannedEnemies, total, visible, living = pcall(Cat2.ScanNearbyEnemies, 7)
        if ok and Nonnegative(scannedEnemies) and scannedEnemies == math.floor(scannedEnemies)
            and (total == nil or (Nonnegative(total) and total >= scannedEnemies and total == math.floor(total))) then
            nearbyEnemies = scannedEnemies
            nearbyEnemiesKnown = true
            nearbyUnits, totalEnemies, livingEnemies = visible, total, living
        end
    end

    local capturedAt = 0
    if type(GetTime) == "function" then
        capturedAt = GetTime() or 0
    end

    -- Contra's Raid-B reads two distinct UnitXP distance modes. Keep the
    -- decision-time observations separate; neither is distanceFromTarget.
    local targetMeleeDistance, targetMeleeRange, targetAOEDistance, targetContraAOERange
    if temporary.targetExists and type(UnitXP) == "function" then
        local melee = ProbeMeleeDistance(context, temporary)
        if melee ~= nil then
            targetMeleeDistance = melee
            targetMeleeRange = melee == 0
        end
        local aoeOK, aoe = pcall(
            UnitXP, "distanceBetween", "player", "target", "AOE")
        if aoeOK and type(aoe) == "number" and aoe >= 0 then
            targetAOEDistance = aoe
            targetContraAOERange = aoe + 1.6
        end
    end

    local state = {
        capturedAt = capturedAt,
        observedAt = capturedAt,
        observationsComplete = FirstValue(context, temporary, "observationsComplete"),
        nowMs = Milliseconds(capturedAt),
        nowMsKnown = type(GetTime) == "function",
        targetEpoch = targetEpoch,
        targetEpochKnown = true,
        equipmentEpoch = equipmentEpoch,
        equipmentEpochKnown = true,
        waveId = FirstValue(context, temporary, "waveId"),
        waveIndex = FirstValue(context, temporary, "waveIndex"),
        actionBarCacheGeneration = brain.actionBarCacheGeneration,
        actionBarCacheMismatchCount = brain.actionBarCacheMismatchCount,
        classFile = basic.classFile,
        level = basic.level,
        inCombat = temporary.inCombat == true,
        inCombatKnown = type(temporary.inCombat) == "boolean" and temporary.initialized ~= false,
        health = temporary.health or 0,
        maximumHealth = temporary.maximumHealth or 0,
        percentHealth = temporary.percentHealth or 0,
        power = power,
        maximumPower = maximumPower,
        powerType = powerType,
        rage = rage,
        rageKnown = powerType == 1 and Nonnegative(temporary.power) and temporary.initialized ~= false,
        maximumRage = maximumRage,
        energy = energy,
        maximumEnergy = maximumEnergy,
        mana = mana,
        maximumMana = maximumMana,
        gcd = temporary.gcd or 0,
        gcdKnown = Nonnegative(temporary.gcd) and temporary.initialized ~= false,
        bloodrageCooldown = bloodrageCooldown,
        bloodrageCooldownKnown = bloodrageCooldownKnown,
        bloodthirstCooldown = bloodthirstCooldown,
        bloodthirstCooldownKnown = bloodthirstCooldownKnown,
        whirlwindCooldown = whirlwindCooldown,
        whirlwindCooldownKnown = whirlwindCooldownKnown,
        mainHandSwingRemaining = mainHandSwingRemaining,
        mainHandSwingRemainingKnown = mainHandSwingRemainingKnown,
        queuedSwing = queuedSwing,
        queuedSwingKnown = queuedSwingKnown,
        buffCount = CountTableEntries(temporary.buff),
        targetExists = temporary.targetExists and true or false,
        targetGUID = temporary.targetGUID,
        targetName = temporary.targetName,
        targetLevel = targetLevel,
        targetLevelKnown = targetLevelKnown,
        targetClassification = temporary.targetClassification,
        targetCanAttack = temporary.targetCanAttack == true,
        targetIsDead = temporary.targetIsDead == true,
        targetInCombat = temporary.targetInCombat == true,
        targetHealth = temporary.targetHealth or 0,
        targetPercentHealth = temporary.targetPercentHealth or 0,
        targetIsBoss = temporary.targetIsBoss == true,
        targetMeleeDistance = targetMeleeDistance,
        targetMeleeRange = targetMeleeRange,
        targetMeleeRangeKnown = targetMeleeRange ~= nil,
        targetAOEDistance = targetAOEDistance,
        targetContraAOERange = targetContraAOERange,
        targetBuffCount = CountTableEntries(temporary.targetBuff),
        nearbyEnemies = nearbyEnemies,
        nearbyEnemiesKnown = nearbyEnemiesKnown,
    }
    local hpSource = ObserveTarget(state, context, temporary)
    ObserveMelee(state, context, temporary, nearbyUnits, totalEnemies, livingEnemies)
    ObserveWarrior(state, context, temporary)
    -- Optional measured inputs. Route topology is supplied only in permissions.
    for _, key in ipairs({"waveTtkMs", "projectedSlamHpPct"}) do
        local value = FirstValue(context, temporary, key)
        state[key .. "Known"] = FirstValue(context, temporary, key .. "Known") == true
            and Nonnegative(value)
        if state[key .. "Known"] then state[key] = value end
    end
    state.v30Active = FirstValue(context, temporary, "v30Active") == true
    state.sweepingConsumeWithoutSecondary = FirstValue(context, temporary, "sweepingConsumeWithoutSecondary")
    local controller = BrainOfCat.TrackAPolicyBrain
    if state.track == "track_a" and controller and controller.ObserveCapabilities then
        state = controller.ObserveCapabilities(state, context)
    end
    FieldMetadata(state, temporary, context, hpSource)
    local checkpoint = BrainOfCat.ShadowCheckpoint
    if type(checkpoint) == "table"
        and type(checkpoint.OnDecisionState) == "function" then
        checkpoint.OnDecisionState(state)
        -- The first combat decision can start the pull inside OnDecisionState.
        -- Attach its identity only after that call so the trace joins exactly.
        state.checkpointSessionId = checkpoint.SessionId
        state.checkpointPullId = checkpoint.PullId
    end
    return state
end

-- A trace preserves the time of capture. All consumers compare it and the
-- underlying field observations against the current game clock.
local freshnessLimit = 0.5

local function FreshAt(stamp, now)
    return type(stamp) == "number" and stamp <= now and now - stamp <= freshnessLimit
end

function brain.IsFreshObservation(state, key, now)
    if not state or state[key .. "Known"] ~= true or state[key] == nil then return false end
    local meta = state.fieldMeta and state.fieldMeta[key]
    now = now or ObservationTime()
    if meta then return meta.known == true and FreshAt(meta.observedAt, now) end
    return FreshAt(state.observedAt or state.capturedAt, now)
end

local function FreshWarriorInputs(state, now)
    return type(GetTime) == "function" and state.nowMsKnown ~= false
        and FreshAt(state.observedAt or state.capturedAt, now)
        and brain.IsFreshObservation(state, "gcd", now)
        and brain.IsFreshObservation(state, "rage", now)
        and brain.IsFreshObservation(state, "targetPercentHealth", now)
end

function brain.FuryObservationsReady(state)
    local now = ObservationTime()
    if state.track ~= "track_b" or not FreshWarriorInputs(state, now) or state.targetPhysicalImmune
        or not brain.IsFreshObservation(state, "targetMeleeRange", now) or state.targetMeleeRange ~= true
        or (state.targetPercentHealth < 20 and state.actionReady
            and state.actionReady["warrior.execute"] == false) then return false end
    for _, key in ipairs({"nearbyEnemies", "queuedSwing", "targetLevel", "bloodrageCooldown",
        "bloodthirstCooldown", "whirlwindCooldown", "meleeCountLower", "meleeCountUpper"}) do
        if state[key .. "Known"] and not brain.IsFreshObservation(state, key, now) then return false end
    end
    return true
end

local coreMarkers = {"initialized", "lastRefreshTime", "gcdKnown", "powerKnown", "rageKnown",
    "targetPercentHealthKnown", "targetHealthKnown"}

local function CoreMarkersValid(source, now, required)
    if not source then return not required end
    for _, key in ipairs(coreMarkers) do
        local value = source[key]
        if value == nil then
            if required and required[key] then return false end
        elseif key == "lastRefreshTime" then
            if not FreshAt(value, now) then return false end
        elseif value ~= true then
            return false
        end
    end
    return true
end

-- Recheck the source of the trace without refreshing it or changing its
-- timestamps. Immunity and melee range depend on the track's retarget rules.
local function LiveCoreWarriorInputs(state, context, temporary, now, required)
    if temporary and (not temporary.targetExists or temporary.targetExists == 0
        or not temporary.targetCanAttack or temporary.targetCanAttack == 0 or temporary.targetIsDead) then
        return false, "target_legality_changed"
    end
    if not temporary or temporary.powerType ~= 1
        or temporary.targetGUID ~= state.targetGUID
        or not Nonnegative(temporary.power) or not Nonnegative(temporary.gcd)
        or (state.targetHealthKnown and not Nonnegative(temporary.targetHealth))
        or not Nonnegative(temporary.targetPercentHealth) or temporary.targetPercentHealth > 100
        or not CoreMarkersValid(temporary, now, required and required.temporaryMarkers)
        or not CoreMarkersValid(context, now, required and required.contextMarkers) then
        return false, "missing_or_stale_observation"
    end
    return true
end

local function LiveFuryInputs(state, context, now)
    local info = context and context.playerInformation or Cat2 and Cat2.PlayerInformation
    local temporary = info and info.temporary
    return LiveCoreWarriorInputs(state, context, temporary, now)
        and not TargetPhysicalImmune(context, temporary)
        and ProbeMeleeDistance(context, temporary) == 0
end

function brain.ValidateDecisionState(state, context)
    if type(state) ~= "table" then return false, "unknown", "invalid_snapshot" end
    local info = context and context.playerInformation or Cat2 and Cat2.PlayerInformation
    local temporary = info and info.temporary
    -- Never feed the old hand or signature spell flags back into this probe.
    local live = brain.GetTrackFingerprint({classFile = info and info.basic and info.basic.classFile},
        {playerInformation = info})
    local targetChanged = temporary and state.targetGUID ~= temporary.targetGUID
    if state.targetGUID and type(UnitExists) == "function" then
        local exists, guid = UnitExists("target")
        targetChanged = targetChanged or not exists or exists == 0 or (guid and guid ~= state.targetGUID)
    end
    local now = ObservationTime()
    state.nowMs = Milliseconds(now)
    if live.track ~= state.track then return false, live.track, "track_changed" end
    if state.targetEpoch ~= targetEpoch or state.equipmentEpoch ~= equipmentEpoch or targetChanged
        or state.encounterEpoch ~= encounterEpoch then
        return false, live.track, "epoch_changed"
    end
    if state.track == "track_b" then
        if not brain.FuryObservationsReady(state) or not LiveFuryInputs(state, context, now) then
            return false, live.track, "missing_or_stale_observation"
        end
        return true, live.track
    end
    if not FreshWarriorInputs(state, now) then
        return false, live.track, "missing_or_stale_observation"
    end
    local valid, reason = LiveCoreWarriorInputs(state, context, temporary, now)
    if not valid then return false, live.track, reason end
    if TargetPhysicalImmune(context, temporary) ~= state.targetPhysicalImmune then
        return false, live.track, "target_legality_changed"
    end
    if state.targetMeleeRange == true and not (state.physicalRetargetKnown and state.physicalRetarget) then
        if not brain.IsFreshObservation(state, "targetMeleeRange", now)
            or ProbeMeleeDistance(context, temporary) ~= 0 then
            return false, live.track, "melee_range_invalid"
        end
    end
    return true, live.track
end

-- A recent trace can still be wrong by the time Cat2 reaches the client.
-- Check the selected action again at each concrete sink, including queues.
local liveRules = {
    ["warrior.sweeping_strikes"] = {cost="sweepingCost", stance=2457},
    ["warrior.whirlwind"] = {cost="whirlwindCost", stance=2458, gcd=true},
    ["warrior.execute"] = {cost="executeCost", gcd=true, melee=true},
    ["warrior.slam"] = {cost=15, gcd=true, melee=true},
    ["warrior.cleave"] = {cost="cleaveCost", queue=true, melee=true},
    ["warrior.heroic_strike"] = {cost="heroicStrikeCost", queue=true, melee=true},
    ["warrior.death_wish"] = {cost=10, gcd=true},
    ["warrior.recklessness"] = {stance=2458, gcd=true},
    ["warrior.berserker_rage"] = {stance=2458, gcd=true},
    ["warrior.battle_stance"] = {switch=2457},
    ["warrior.berserker_stance"] = {switch=2458},
    ["warrior.battle_shout"] = {cost=10, gcd=true},
    ["warrior.overpower"] = {cost=5, stance=2457, gcd=true, melee=true},
    ["warrior.hamstring"] = {cost=10, gcd=true, melee=true},
    ["warrior.bloodthirst"] = {cost=30, gcd=true, melee=true},
}

function brain.ValidateLiveAction(state, context, key)
    local valid, track, reason = brain.ValidateDecisionState(state, context)
    if not valid then return false, track, reason end
    if type(key) == "string" and string.sub(key, 1, 7) == "target:" then return true, track end
    local info = context and context.playerInformation or Cat2.PlayerInformation
    local player = info.temporary
    local stance = ObserveStance(player.stance)
    local melee = ProbeMeleeDistance(context, player)
    local queue, known = brain.ProbeQueuedSwing()
    local expected = state.queuedSwing == "KEEP" and "NONE" or state.queuedSwing
    if not known or queue ~= expected then return false, track, "queue_changed" end
    if not stance or player.stanceKnown == false then return false, track, "unknown_stance" end
    if TargetPhysicalImmune(context, player) or not player.targetExists or not player.targetCanAttack
        or player.targetIsDead then return false, track, "target_legality_changed" end
    local rule = liveRules[key]
    if not rule then return true, track end
    if (rule.stance and stance ~= rule.stance) or stance == rule.switch then
        return false, track, "invalid_stance"
    end
    if rule.gcd and player.gcd ~= 0 then return false, track, "gcd_active" end
    if rule.melee and melee ~= 0 then return false, track, "melee_range_invalid" end
    if rule.queue and queue ~= "NONE" then return false, track, "queue_occupied" end
    if key == "warrior.execute" and (player.targetPercentHealth >= 20 or stance == 71) then
        return false, track, "execute_unavailable"
    end
    local cost = rule.cost
    -- Track A waives the Death Wish rage threshold with two Dreadnaught
    -- pieces. ValidateDecisionState already checked the equipment epoch.
    if key == "warrior.death_wish" and track == "track_a" and (state.dreadnaughtPieceCount or 0) >= 2 then
        cost = 0
    elseif type(cost) == "string" then
        local prices = {track=track}
        ObserveCosts(prices, context, player)
        if not prices[cost .. "Known"] then return false, track, "unknown_cost" end
        cost = prices[cost]
    end
    if cost and player.power < cost then return false, track, "insufficient_rage" end
    return true, track
end

function brain.Propose(policyId, state, context)
    local resolver = brain.Policies[policyId]
    if type(resolver) ~= "function" then
        return nil, "BrainOfCat policy is not registered: " .. tostring(policyId)
    end
    -- Direct policy calls can also receive an earlier trace with a live context.
    if context and type(state) == "table" and state.track == "track_b"
        and not LiveFuryInputs(state, context, ObservationTime()) then
        return nil, "invalid_fury_observation"
    end

    local succeeded, rawProposal, reason = pcall(resolver, state, context)
    if not succeeded then
        return nil, tostring(rawProposal)
    end
    if type(rawProposal) ~= "table" then
        return nil, reason or "BrainOfCat policy returned no proposal: " .. tostring(policyId)
    end

    return {
        policyId = policyId,
        policyKind = rawProposal.policyKind,
        off_gcd = CopyActionIds(rawProposal.off_gcd),
        queue = CopyActionIds(rawProposal.queue),
        gcd = CopyActionIds(rawProposal.gcd),
    }, nil
end

local function ExecuteStage(context, stage, cardIds, attempts, capture)
    if type(cardIds) ~= "table" then
        return false, nil
    end
    local actionIndex = 1
    local actionTotal = table.getn(cardIds)
    while actionIndex <= actionTotal and not capture.rejectionReason do
        local cardId = cardIds[actionIndex]
        local registry = Cat2.CardRegistry and Cat2.CardRegistry.ById
        local registered = registry and registry[cardId] ~= nil
        local attempt = {
            stage = stage,
            cardId = cardId,
            registered = registered and true or false,
            attempted = false,
            stopped = false,
        }
        table.insert(attempts, attempt)

        if registered then
            attempt.attempted = true
            -- Track A supplies its exact action. Fury uses public Cat2 card IDs.
            capture.action = capture.requestedAction or ("warrior." .. string.sub(cardId, 9))
            local succeeded, stoppedOrError = pcall(Cat2.ExecuteCardById, cardId, context)
            if not succeeded then
                attempt.error = string.sub(tostring(stoppedOrError), 1, 300)
                return false, attempt.error
            end
            attempt.stopped = not capture.rejectionReason and stoppedOrError == true
                or capture.rejectionReason ~= nil and table.getn(capture.actions) > 0
            if attempt.stopped then
                return true, nil
            end
        end
        actionIndex = actionIndex + 1
    end
    return false, nil
end

local function AppendCapturedSink(capture, apiName, arguments, channel)
    table.insert(capture.actions, {
        seq = capture.nextSequence,
        decisionId = capture.decisionId,
        api = apiName,
        args = arguments,
        channel = channel,
    })
    capture.nextSequence = capture.nextSequence + 1
end

-- Brain live execution temporarily observes the concrete public WoW sinks
-- used by Cat2 cards. The originals (including an enabled ExpertTrace wrapper)
-- remain in the call chain and are restored before ExecuteProposal returns.
local function BeginSinkCapture(decisionId, context, state, requestedAction)
    local capture = {
        requestedAction = requestedAction,
        decisionId = decisionId,
        nextSequence = 1,
        actions = {},
        bindings = {},
    }
    -- Cat2 may execute more than one card or change the target inside a
    -- card. Reject before recording a sink or invoking the original API.
    local function canSubmit()
        if capture.rejectionReason then return false end
        local valid, track, reason = brain.ValidateLiveAction(state, context, capture.action)
        if not valid then capture.rejectionReason = reason end
        return valid
    end

    if type(CastSpellByName) == "function" then
        local original = CastSpellByName
        local wrapper = function(spellName, onSelf)
            if not canSubmit() then return false end
            local arguments = { arg1 = spellName }
            if onSelf ~= nil then
                arguments.arg2 = onSelf
            end
            AppendCapturedSink(capture, "CastSpellByName", arguments, "cast")
            return original(spellName, onSelf)
        end
        capture.bindings.CastSpellByName = { original = original, wrapper = wrapper }
        CastSpellByName = wrapper
    end
    if type(QueueSpellByName) == "function" then
        local original = QueueSpellByName
        local wrapper = function(spellName)
            if not canSubmit() then return false end
            AppendCapturedSink(
                capture,
                "QueueSpellByName",
                { arg1 = spellName },
                "queue"
            )
            return original(spellName)
        end
        capture.bindings.QueueSpellByName = { original = original, wrapper = wrapper }
        QueueSpellByName = wrapper
    end
    if type(UseAction) == "function" then
        local original = UseAction
        local wrapper = function(slot, checkCursor, onSelf)
            if not canSubmit() then return false end
            local arguments = { arg1 = slot }
            if checkCursor ~= nil then
                arguments.arg2 = checkCursor
            end
            if onSelf ~= nil then
                arguments.arg3 = onSelf
            end
            AppendCapturedSink(capture, "UseAction", arguments, "action")
            return original(slot, checkCursor, onSelf)
        end
        capture.bindings.UseAction = { original = original, wrapper = wrapper }
        UseAction = wrapper
    end
    if type(CastShapeshiftForm) == "function" then
        local original = CastShapeshiftForm
        local wrapper = function(index)
            local rule = liveRules[capture.action]
            if not rule or not rule.switch or rule.switch ~= stanceIds[index] then
                capture.rejectionReason = "wrong_stance_action"
                return false
            end
            if not canSubmit() then return false end
            AppendCapturedSink(capture, "CastShapeshiftForm", {arg1 = index}, "stance")
            return original(index)
        end
        capture.bindings.CastShapeshiftForm = {original = original, wrapper = wrapper}
        CastShapeshiftForm = wrapper
    end
    if type(SpellStopCasting) == "function" then
        local original = SpellStopCasting
        local wrapper = function()
            if not canSubmit() then return false end
            AppendCapturedSink(capture, "SpellStopCasting", {}, "casting_control")
            return original()
        end
        capture.bindings.SpellStopCasting = { original = original, wrapper = wrapper }
        SpellStopCasting = wrapper
    end
    if type(ClearTarget) == "function" then
        local original = ClearTarget
        local wrapper = function()
            AppendCapturedSink(capture, "ClearTarget", {}, "target")
            return original()
        end
        capture.bindings.ClearTarget = { original = original, wrapper = wrapper }
        ClearTarget = wrapper
    end
    if type(TargetUnit) == "function" then
        local original = TargetUnit
        local wrapper = function(unit)
            AppendCapturedSink(capture, "TargetUnit", { arg1 = unit }, "target")
            return original(unit)
        end
        capture.bindings.TargetUnit = { original = original, wrapper = wrapper }
        TargetUnit = wrapper
    end
    if type(AttackTarget) == "function" then
        local original = AttackTarget
        local wrapper = function(unit)
            local arguments = {}
            if unit ~= nil then
                arguments.arg1 = unit
            end
            AppendCapturedSink(capture, "AttackTarget", arguments, "attack")
            return original(unit)
        end
        capture.bindings.AttackTarget = { original = original, wrapper = wrapper }
        AttackTarget = wrapper
    end
    return capture
end

local function EndSinkCapture(capture)
    local apiName, binding
    for apiName, binding in pairs(capture.bindings) do
        if _G[apiName] == binding.wrapper then
            _G[apiName] = binding.original
        end
    end
    return capture.actions
end

-- A strict true from any called card stops the plan. Off-GCD actions run first,
-- then next-swing queue management, then ordinary GCD proposals.
function brain.ExecuteProposal(context, proposal, decisionId, state, requestedAction)
    local attempts = {}
    local capture = BeginSinkCapture(decisionId, context, state, requestedAction)
    local stopped, executionError =
        ExecuteStage(context, "off_gcd", proposal.off_gcd, attempts, capture)
    if not stopped and not executionError then
        stopped, executionError = ExecuteStage(context, "queue", proposal.queue, attempts, capture)
    end
    if not stopped and not executionError then
        stopped, executionError = ExecuteStage(context, "gcd", proposal.gcd, attempts, capture)
    end
    local sinkActions = EndSinkCapture(capture)
    return stopped, attempts, executionError, sinkActions, capture.rejectionReason
end

function brain.PrepareInactiveFuryShadow(state, context)
    if type(state) ~= "table" or state.classFile ~= "WARRIOR" then
        return nil, "inactive Fury shadow is Warrior-only"
    end
    if state.track ~= "track_b" then
        return nil, "inactive Fury shadow requires Track B"
    end
    return brain.Propose(brain.InactiveFuryShadowPolicyId, state, context)
end

-- Session-local, independent of the SavedVariables checkpoint and smoke quotas.
-- Keep unmaterialized substeps even when the legacy log coalesces key repeats.
local defaultStreamCapacity = 4096
local trackASegmentSize = 64
local trackAFile = "BrainOfCatTrackAShadowStream.jsonl"
-- A transient failure at wrap must not destroy the very row being flushed.
-- Retain at most one extra segment outside the caller's ring for retry.
local retryRows = {}
brain.ContinuousShadowStream = {
    capacity = defaultStreamCapacity, entries = {}, head = 1, count = 0, seq = 0, droppedRecordCount = 0,
    encounterId = 0, encounterStartedAt = 0, encounterDroppedCount = 0, openerTruncated = false,
    encounterConfirmedCount = 0, encounterExportedCount = 0, encounterContiguous = true,
    fileName = trackAFile, exportedCount = 0, lastExportedSeq = 0, pendingFlushCount = 0,
    confirmations = {},
}

function brain.GetContinuousShadowStreamStatus()
    local stream = brain.ContinuousShadowStream
    return {
        capacity = stream.capacity, count = stream.count, seq = stream.seq,
        droppedRecordCount = stream.droppedRecordCount, encounterId = stream.encounterId,
        encounterStartedAt = stream.encounterStartedAt, encounterSeqStart = stream.encounterSeqStart,
        encounterEndedAt = stream.encounterEndedAt, encounterConfirmedCount = stream.encounterConfirmedCount,
        encounterExportedCount = stream.encounterExportedCount,
        encounterDroppedCount = stream.encounterDroppedCount, openerTruncated = stream.openerTruncated,
        fileName = trackAFile, exportedCount = stream.exportedCount, lastExportedSeq = stream.lastExportedSeq,
        pendingFlushCount = stream.pendingFlushCount, lastExportError = stream.lastExportError,
    }
end

local function StreamSlot(stream, seq)
    local oldest = stream.seq - stream.count + 1
    return 1 + math.mod(stream.head - 1 + (seq - oldest), stream.size)
end

function brain.ExportContinuousShadowStream()
    local stream = brain.ContinuousShadowStream
    local result = {}
    for seq = stream.seq - stream.count + 1, stream.seq do
        table.insert(result, CopyObservation(stream.entries[StreamSlot(stream, seq)]))
    end
    return result
end

-- The shared encoder tests numbers against both signs of math.huge, which
-- stock Lua 5.0.3 lacks. Restore the host math table even on encoder errors.
local function CallTrackAEncoder(fn, value)
    local huge = math.huge
    if huge == nil then math.huge = 1 / 0 end
    local ok, result = pcall(fn, value)
    if huge == nil then math.huge = nil end
    return ok, result
end

local function AppendTrackA(kind, document)
    document.schema = "brainofcat_track_a_shadow_stream/v1"
    document.schemaVersion, document.kind, document.fileName = 1, kind, trackAFile
    local ok, payload = CallTrackAEncoder(BrainOfCat.TimerCalibrationDebug.JsonEncode, document)
    if not ok then return tostring(payload) end
    if type(payload) ~= "string" or payload == "" then return "JsonEncode_empty" end
    local written, result, reason = pcall(WriteCustomFile, trackAFile, payload .. "\n", "a")
    if not written then return tostring(result) end
    if result == false or (result == nil and reason) then
        return tostring(reason or "WriteCustomFile_false")
    end
end

local function AppendTrackARow(kind, row)
    if row.track ~= "track_a" then return "track_a_required" end
    return AppendTrackA(kind, {
        sessionId = row.sessionId or runtimeSessionId or false, decisionId = row.decisionId or false,
        seq = row.seq, encounterId = row.encounterId, encounterStartedAt = row.encounterStartedAt,
        openerTruncated = row.openerTruncated, droppedRecordCount = row.droppedRecordCount,
        encounterDroppedCount = row.encounterDroppedCount, row = row,
    })
end

function brain.FlushTrackAShadowStream(reason, includeEventLog)
    local stream = brain.ContinuousShadowStream
    local function Failed(message)
        stream.lastExportError = message
        return false, message
    end
    if type(WriteCustomFile) ~= "function" then return Failed("WriteCustomFile_missing") end
    local encoder = BrainOfCat.TimerCalibrationDebug
    if type(encoder) ~= "table" or type(encoder.JsonEncode) ~= "function" then
        return Failed("JsonEncode_missing")
    end

    -- Advance only after each successful append. A failed line, including a
    -- confirmation or checkpoint, must never replay the successful prefix.
    local segment = stream.deferredSegment
    local prefixCount = segment and segment.count or 0
    local exported, firstSeq, lastSeq = 0, segment and segment.firstSeq
    local seq = math.max(stream.seq - stream.count, stream.lastExportedSeq) + 1
    local current = BrainOfCat.ExpertTrace and BrainOfCat.ExpertTrace.currentEntry
    while retryRows[1] or seq <= stream.seq do
        local row = retryRows[1] or stream.entries[StreamSlot(stream, seq)]
        -- A downstream card can still replace this slot. Keep the cursor before it.
        if row.expertTraceOpen == true or (current and current.decisionId and current.decisionId == row.decisionId) then
            if reason == "segment" or segment then
                -- Finish the same checkpoint after the trace closes, using the final row.
                stream.deferredSegment = {
                    decisionId = row.decisionId, firstSeq = firstSeq, count = prefixCount + exported,
                }
                return true, exported
            end
            break
        end
        if row.track == "track_a" then
            local err = AppendTrackARow("track_a_shadow_decision", row)
            if err then return Failed(err) end
            stream.lastExportedSeq = row.seq
            stream.lastExportedSessionId = row.sessionId or runtimeSessionId or false
            stream.exportedCount = stream.exportedCount + 1
            if row.encounterId == stream.encounterId then
                if stream.encounterLastExportedSeq and row.seq ~= stream.encounterLastExportedSeq + 1 then
                    stream.encounterContiguous = false
                end
                stream.encounterFirstExportedSeq = stream.encounterFirstExportedSeq or row.seq
                stream.encounterLastExportedSeq = row.seq
                stream.encounterExportedCount = stream.encounterExportedCount + 1
            end
            stream.pendingFlushCount = stream.pendingFlushCount - 1
            exported, firstSeq, lastSeq = exported + 1, firstSeq or row.seq, row.seq
        end
        if retryRows[1] then table.remove(retryRows, 1) else seq = seq + 1 end
    end
    stream.deferredSegment = nil
    while table.getn(stream.confirmations) > 0 do
        local row = stream.confirmations[1]
        local err = AppendTrackARow("track_a_shadow_confirmed", row)
        if err then return Failed(err) end
        table.remove(stream.confirmations, 1)
        if exported == 0 then firstSeq, lastSeq = firstSeq or row.seq, row.seq end
    end
    if firstSeq or (includeEventLog == true and stream.exportedCount > 0) then
        local err = AppendTrackA("flush_checkpoint", {
            sessionId = stream.lastExportedSessionId,
            reason = reason or "manual", exportedThisFlush = prefixCount + exported, totalExported = stream.exportedCount,
            firstSeq = firstSeq or stream.lastExportedSeq, lastSeq = lastSeq or stream.lastExportedSeq,
            encounterId = stream.encounterId, encounterStartedAt = stream.encounterStartedAt,
            openerTruncated = stream.openerTruncated, encounterDroppedCount = stream.encounterDroppedCount,
            droppedRecordCount = stream.droppedRecordCount,
        })
        if err then return Failed(err) end
    end
    local logger = BrainOfCat.CalibrationLogger
    -- The logger exposes a static profile export, but no event-ring flush.
    if includeEventLog == true and type(logger) == "table" and type(logger.ExportStaticProfile) == "function" then
        CallTrackAEncoder(logger.ExportStaticProfile, reason)
    end
    stream.lastExportError = nil
    return true, exported
end

function brain.ReadTrackAShadowStream()
    if type(ReadCustomFile) ~= "function" then return nil, "ReadCustomFile_missing" end
    local ok, contents, reason = pcall(ReadCustomFile, trackAFile)
    if not ok then return nil, tostring(contents) end
    if type(contents) ~= "string" then return nil, tostring(reason or "ReadCustomFile_failed") end
    return contents
end

local function JsonStringEnd(line, pos)
    while true do
        pos = string.find(line, '["\\\001-\031]', pos + 1)
        if not pos then return nil end
        local ch = string.sub(line, pos, pos)
        if ch == '"' then return pos end
        if ch ~= "\\" then return nil end
        pos = pos + 1
        if string.find(line, "^u[0-9a-fA-F][0-9a-fA-F][0-9a-fA-F][0-9a-fA-F]", pos) then
            pos = pos + 4
        elseif not string.find(line, '^["\\/bfnrt]', pos) then
            return nil
        end
    end
end

local function JsonNumberEnd(line, pos)
    local _, last = string.find(line, "^-?[0-9]+", pos)
    if not last or string.find(line, "^-?0[0-9]", pos) then return nil end
    if string.sub(line, last + 1, last + 1) == "." then
        _, last = string.find(line, "^[.][0-9]+", last + 1)
        if not last then return nil end
    end
    if string.find(line, "^[eE]", last + 1) then
        _, last = string.find(line, "^[eE][+-]?[0-9]+", last + 1)
    end
    return last
end

local function JsonTokenStart(line, pos)
    return string.find(line, "[^ \t\r]", pos) or (string.len(line) + 1)
end

-- Validate nested values without building a second copy of the exported row.
-- Only the outer object supplies fields used to verify the encounter.
local function JsonValueEnd(line, pos, depth, envelope)
    local ch = string.sub(line, pos, pos)
    if ch == '"' then return JsonStringEnd(line, pos) end
    if ch ~= "{" and ch ~= "[" then
        if string.sub(line, pos, pos + 3) == "true" or string.sub(line, pos, pos + 3) == "null" then
            return pos + 3
        end
        if string.sub(line, pos, pos + 4) == "false" then return pos + 4 end
        return JsonNumberEnd(line, pos)
    end
    -- JsonEncode stops at depth 10. Bound recursion on corrupt input too.
    if depth >= 10 then return nil end
    local closing = ch == "{" and "}" or "]"
    pos = JsonTokenStart(line, pos + 1)
    if string.sub(line, pos, pos) == closing then return pos end
    while true do
        local key
        if ch == "{" then
            if string.sub(line, pos, pos) ~= '"' then return nil end
            local last = JsonStringEnd(line, pos)
            if not last then return nil end
            if envelope then key = string.sub(line, pos + 1, last - 1) end
            pos = JsonTokenStart(line, last + 1)
            if string.sub(line, pos, pos) ~= ":" then return nil end
            pos = JsonTokenStart(line, pos + 1)
        end
        local last = JsonValueEnd(line, pos, depth + 1)
        if not last then return nil end
        if key and key ~= "row" then
            if envelope[key] then return nil end
            envelope[key] = string.sub(line, pos, last)
        end
        pos = JsonTokenStart(line, last + 1)
        local separator = string.sub(line, pos, pos)
        if separator == closing then return pos end
        if separator ~= "," then return nil end
        pos = JsonTokenStart(line, pos + 1)
    end
end

local function IsCompleteJsonObjectLine(line)
    local last = string.len(line)
    if string.sub(line, last, last) == "\r" then last = last - 1 end
    if string.sub(line, 1, 1) ~= "{" or string.sub(line, last, last) ~= "}"
        or string.find(line, "\000", 1, true) then return false end
    local envelope = {}
    return JsonValueEnd(line, 1, 0, envelope) == last, envelope
end

local function CheckTrackALine(line, session, summary, decisions)
    local valid, fields = IsCompleteJsonObjectLine(line)
    if not valid then return "malformed_json_object" end
    if fields.sessionId ~= session or tonumber(fields.encounterId) ~= summary.encounterId then return end
    local started = tonumber(fields.encounterStartedAt)
    if not started or (summary.encounterStartedAt and started ~= summary.encounterStartedAt) then
        return "encounter_start_mismatch"
    end
    summary.encounterStartedAt = started
    if fields.openerTruncated ~= "false" then return "opener_truncated" end
    local kind = fields.kind
    if kind == '"flush_checkpoint"' then return end
    if kind ~= '"track_a_shadow_decision"' and kind ~= '"track_a_shadow_confirmed"' then
        return "invalid_row_kind"
    end
    local rawSeq = fields.seq
    if not rawSeq or not string.find(rawSeq, "^[1-9][0-9]*$") then return "invalid_seq" end
    local seq = tonumber(rawSeq)
    local decisionId = fields.decisionId
    if kind == '"track_a_shadow_decision"' then
        if summary.lastSeq and seq ~= summary.lastSeq + 1 then return "noncontiguous_seq" end
        summary.firstSeq, summary.lastSeq = summary.firstSeq or seq, seq
        summary.decisionRows = summary.decisionRows + 1
        decisions[seq] = decisionId
    else
        if not decisionId or decisions[seq] ~= decisionId then return "unmatched_confirmation" end
        decisions[seq] = nil
        summary.confirmedRows = summary.confirmedRows + 1
    end
end

-- A partial write may end before sessionId. Find references to this
-- encounter without allocating a Lua string for every unrelated row.
local function FindEncounterReference(contents, pos, targetEncounterId)
    while true do
        local first, last = string.find(contents, '"encounterId"', pos, true)
        if not first then return nil end
        pos = last + 1
        local _, _, id = string.find(contents, '^[ \t\r]*:[ \t\r]*([0-9]+)', pos)
        if tonumber(id) == targetEncounterId then return first end
    end
end

function brain.VerifyTrackAShadowExportForEncounter(targetEncounterId)
    local stream = brain.ContinuousShadowStream
    if type(targetEncounterId) ~= "number" or targetEncounterId < 1 then return false, "missing_encounter" end
    local ok, reason = brain.FlushTrackAShadowStream("dummy_smoke_verify", true)
    if not ok then return false, reason end
    local current = targetEncounterId == stream.encounterId
    if current and stream.openerTruncated then return false, "opener_truncated" end
    if stream.pendingFlushCount > 0 then return false, "decision_pending" end
    local summary = {
        encounterId = targetEncounterId, decisionRows = 0, confirmedRows = 0,
        openerTruncated = false, contiguous = true, readBackVerified = false,
    }
    if current then
        -- Use the same precision as JsonEncode's numeric representation.
        summary.encounterStartedAt = tonumber(tostring(stream.encounterStartedAt))
    end
    if type(ReadCustomFile) ~= "function" then
        if not current or stream.exportedCount < 1 or stream.encounterExportedCount < 1
            or stream.lastExportError or stream.encounterConfirmedCount < 1
            or not stream.encounterContiguous then return false, "unverified_writes" end
        summary.decisionRows, summary.confirmedRows = stream.encounterExportedCount, stream.encounterConfirmedCount
        summary.firstSeq, summary.lastSeq = stream.encounterFirstExportedSeq, stream.encounterLastExportedSeq
        summary.note = "ReadCustomFile 不可用，仅核对写入结果，未回读"
        return true, summary
    end

    local contents, readError = brain.ReadTrackAShadowStream()
    if not contents or contents == "" then return false, readError or "empty_file" end
    local checkpoint = BrainOfCat.ShadowCheckpoint
    local sessionId = (checkpoint and checkpoint.SessionId) or runtimeSessionId or stream.lastExportedSessionId
    if not sessionId then return false, "missing_session" end
    local session = '"' .. sessionId .. '"'
    local decisions, pos = {}, 1
    local hit = FindEncounterReference(contents, pos, targetEncounterId)
    while hit do
        local nextLine = string.find(contents, "\n", pos, true) or (string.len(contents) + 1)
        if hit < nextLine then
            local err = CheckTrackALine(string.sub(contents, pos, nextLine - 1), session, summary, decisions)
            if err then return false, err end
            hit = FindEncounterReference(contents, nextLine + 1, targetEncounterId)
        end
        pos = nextLine + 1
    end
    if summary.decisionRows == 0 then return false, "missing_decisions" end
    if summary.confirmedRows == 0 then return false, "missing_confirmations" end
    if current and (summary.decisionRows ~= stream.encounterExportedCount
        or summary.confirmedRows ~= stream.encounterConfirmedCount
        or summary.firstSeq ~= stream.encounterFirstExportedSeq
        or summary.lastSeq ~= stream.encounterLastExportedSeq) then
        return false, "incomplete_readback"
    end
    summary.readBackVerified = true
    return true, summary
end

SLASH_BOCTRACKA1 = "/boctracka"
SlashCmdList = SlashCmdList or {}
SlashCmdList["BOCTRACKA"] = function(message)
    local stream = brain.ContinuousShadowStream
    local command, bridge = string.lower(message or ""), BrainOfCat.Cat2Bridge
    local text, prefix = nil, "BrainOfCat Track A "
    if command == "cost20" or command == "cost30" then
        BrainOfCatCharacterDB = BrainOfCatCharacterDB or {}
        local cost = command == "cost20" and 20 or 30
        BrainOfCatCharacterDB.sweepingStrikesCost = cost
        text, prefix = "Track A 横扫耗怒已设为 " .. cost .. "（已保存到角色配置）。", "BrainOfCat "
    elseif command == "reset_smoke" then
        BrainOfCatCharacterDB = BrainOfCatCharacterDB or {}
        BrainOfCatCharacterDB.trackAShadowSmokeV1 = nil
        if bridge and bridge.ResetTrackASmoke then bridge.ResetTrackASmoke() end
        text = "验收已重置，请在下一场对木桩连按 BoC Brain 30 秒。"
    elseif command == "flush" then
        local before = stream.exportedCount
        local ok, result = brain.FlushTrackAShadowStream("manual_slash", true)
        text = "flushed=" .. tostring(stream.exportedCount - before)
            .. " openerTruncated=" .. tostring(stream.openerTruncated)
        if not ok then text = text .. " lastExportError=" .. tostring(result) end
    end
    -- Recheck the selected Cat2 profile before reporting its saved result.
    local fingerprint = brain.GetTrackFingerprint()
    if bridge and bridge.RefreshShadowSmokeProgress and fingerprint and fingerprint.track == "track_a" then
        bridge.RefreshShadowSmokeProgress()
    end
    if not text then
        text = "capacity=" .. tostring(stream.capacity) .. " rows=" .. tostring(stream.count)
            .. " seq=" .. tostring(stream.seq) .. " droppedRecordCount=" .. tostring(stream.droppedRecordCount)
            .. " openerTruncated=" .. tostring(stream.openerTruncated) .. " exportedCount=" .. tostring(stream.exportedCount)
            .. " lastExportedSeq=" .. tostring(stream.lastExportedSeq) .. " fileName=" .. trackAFile
            .. " lastExportError=" .. tostring(stream.lastExportError)
        local smoke = BrainOfCatCharacterDB and BrainOfCatCharacterDB.trackAShadowSmokeV1
        if type(smoke) == "table" then
            text = text .. " 验收=" .. (smoke.completed and "通过" or "待完成")
                .. " 回读=" .. (smoke.readBackVerified and "已验证" or "未回读")
                .. " 因果=" .. tostring(smoke.confirmedRows) .. " 横扫=" .. tostring(BrainOfCatCharacterDB.sweepingStrikesCost or 30)
            if smoke.completed and not smoke.readBackVerified then
                text = text .. "（验收时 ReadCustomFile 不可用，仅核对写入结果）"
            end
            if smoke.lastVerifyError then text = text .. " 自检失败=" .. tostring(smoke.lastVerifyError) end
        end
    end
    if DEFAULT_CHAT_FRAME then DEFAULT_CHAT_FRAME:AddMessage(prefix .. text) end
end

-- Keep the original row reachable for delayed outcomes while the causal
-- record is alive, without putting the stream in SavedVariables.
local continuousRows = setmetatable({}, {__mode = "k"})
local confirmedDecisions = {}
function brain.ConfirmTrackAShadow(record)
    local row = continuousRows[record]
    if not row or row.track ~= "track_a" or row.decisionId ~= record.decisionId
        or not record.shadowSample.trackAExportEligible or confirmedDecisions[row.decisionId] then return end
    local stream = brain.ContinuousShadowStream
    if table.getn(stream.confirmations) >= defaultStreamCapacity then
        stream.lastExportError = "confirmation_buffer_full"
        return
    end
    confirmedDecisions[row.decisionId] = true
    local confirmed = CopyObservation(row)
    confirmed.expertActual = CopyObservation(record.expertActual)
    confirmed.observedActualOutcome = CopyObservation(record.observedActualOutcome)
    confirmed.shadowSample = CopyObservation(record.shadowSample)
    table.insert(stream.confirmations, confirmed)
    if row.encounterId == stream.encounterId then
        stream.encounterConfirmedCount = stream.encounterConfirmedCount + 1
        return true
    end
end

local function QueueTrackADecision(stream)
    stream.pendingFlushCount = stream.pendingFlushCount + 1
    if stream.pendingFlushCount >= trackASegmentSize then AutoFlushTrackA("segment") end
end

function brain.RecordContinuousShadowEvent(entry, record)
    local stream = brain.ContinuousShadowStream
    local capacity = math.max(1, math.floor(tonumber(stream.capacity) or defaultStreamCapacity))
    -- Shrinking and ordinary wrap both evict from the oldest end. Only an
    -- eviction from this encounter can truncate its opener.
    while stream.count >= capacity do
        local evicted = stream.entries[stream.head]
        if evicted.track == "track_a" and evicted.seq > stream.lastExportedSeq then
            AutoFlushTrackA("pre_eviction")
            if evicted.seq > stream.lastExportedSeq then
                if type(WriteCustomFile) == "function" and table.getn(retryRows) < trackASegmentSize then
                    table.insert(retryRows, evicted)
                else
                    stream.pendingFlushCount = stream.pendingFlushCount - 1
                end
            end
        end
        if evicted.encounterId == stream.encounterId then
            stream.encounterDroppedCount = stream.encounterDroppedCount + 1
            stream.openerTruncated = true
        end
        stream.head = 1 + math.mod(stream.head, stream.size)
        stream.count = stream.count - 1
        stream.droppedRecordCount = stream.droppedRecordCount + 1
    end
    if stream.size ~= capacity then
        local entries = {}
        for seq = stream.seq - stream.count + 1, stream.seq do
            table.insert(entries, stream.entries[StreamSlot(stream, seq)])
        end
        stream.entries, stream.head, stream.size = entries, 1, capacity
    end
    stream.count = stream.count + 1
    stream.seq = stream.seq + 1
    stream.encounterSeqStart = stream.encounterSeqStart or stream.seq
    local row = CopyObservation(entry)
    row.seq, row.droppedRecordCount = stream.seq, stream.droppedRecordCount
    row.encounterId, row.encounterStartedAt = stream.encounterId, stream.encounterStartedAt
    row.encounterDroppedCount, row.openerTruncated = stream.encounterDroppedCount, stream.openerTruncated
    -- Late outcomes keep the original decision's encounter. New presses
    -- between pulls must not supply proof for a fight that already ended.
    if row.track == "track_a" and stream.encounterEndedAt then
        row.encounterId, row.encounterStartedAt = 0, 0
        row.encounterDroppedCount, row.openerTruncated = 0, false
    end
    stream.entries[StreamSlot(stream, row.seq)] = row
    if record then continuousRows[record] = row end
    if row.track == "track_a" then QueueTrackADecision(stream) end
    return row.seq
end

local function RecordContinuousDecision(record, pairing, state, replay)
    local d = pairing.decision or {}
    local knownMask, age = {}, 0
    local now = type(GetTime) == "function" and GetTime() or record.capturedAt
    for key, meta in pairs(state.fieldMeta or {}) do
        knownMask[key] = meta.known == true
        if meta.known and meta.observedAt then
            age = math.max(age, now - meta.observedAt)
        end
    end
    local first = record.proposal.off_gcd[1] or record.proposal.queue[1] or record.proposal.gcd[1]
    local queue = state.queuedSwing or "UNKNOWN"
    local rejected = record.rejectionReason or record.error or pairing.proposalError
    local submitted = pairing.submittedAction
    if not submitted and record.expertActual.sinkActions[1]
        and not (record.mode == "live" and state.track == "track_a") then
        submitted = record.expertActual.sinkActions[1].args.arg1 or record.expertActual.sinkActions[1].api
    end
    local row = {
        sessionId = state.checkpointSessionId or record.runtimeSessionId,
        pullId = state.checkpointPullId or false, decisionId = record.decisionId,
        substep = pairing.substep or 1, proposalId = d.proposalId or false,
        invalidatedProposalId = pairing.invalidatedProposalId,
        resolvedProposalId = record.resolvedProposalId, resolvedStatus = record.resolvedStatus,
        resolvedReason = record.resolvedReason, submissionRejectionReason = record.submissionRejectionReason,
        policyId = record.policyId, policyHash = pairing.policyHash or "unknown",
        track = state.track or "unknown", observationTimestamp = record.capturedAt,
        knownMask = knownMask, observationAgeMs = math.floor(age * 1000 + 0.5),
        baseAction = d.baseAction or (not pairing.decision and first) or false,
        macroMode = d.macroMode or "DELEGATE", optionVariant = d.optionVariant or false,
        resourceMask = d.resourceMask or {}, outcome = d.outcome or (first and "ACTION") or "NOOP",
        candidateAction = d.action or first or false, delegateReason = d.delegateReason or false,
        submittedAction = submitted,
        receipt = pairing.receipt or (rejected and "rejected") or (submitted and "pending") or "none",
        rejectionReason = rejected or false, queueBefore = queue,
        queueAfter = pairing.queueAfter or (submitted and "UNKNOWN") or queue,
        targetEpoch = state.targetEpoch or 0, equipmentEpoch = state.equipmentEpoch or 0,
        runtimeUs = pairing.runtimeUs or false, offhandTimingMissing = state.offhandTimingMissing,
    }
    if record.mode == "shadow" and not submitted then row.submittedAction = false end
    if record.expertTraceOpen then row.expertTraceOpen = true end
    if replay then
        -- An updated evaluation owns the original slot. Never advance the
        -- ring or resurrect a row already evicted during a nested trace.
        local stream = brain.ContinuousShadowStream
        local previous = continuousRows[record]
        if not previous or previous.seq <= stream.seq - stream.count then return end
        row.seq, row.droppedRecordCount = previous.seq, previous.droppedRecordCount
        row.encounterId, row.encounterStartedAt = previous.encounterId, previous.encounterStartedAt
        row.encounterDroppedCount, row.openerTruncated = previous.encounterDroppedCount, previous.openerTruncated
        local replacement = CopyObservation(row)
        stream.entries[StreamSlot(stream, row.seq)] = replacement
        continuousRows[record] = replacement
        if row.seq > stream.lastExportedSeq and previous.track ~= row.track then
            if previous.track == "track_a" then stream.pendingFlushCount = stream.pendingFlushCount - 1 end
            if row.track == "track_a" then QueueTrackADecision(stream) end
        end
    else
        brain.RecordContinuousShadowEvent(row, record)
    end
end

local function IsPendingTargetShadowSample(record)
    local candidate = type(record) == "table" and record.candidateShadow or nil
    local sample = type(record) == "table" and record.shadowSample or nil
    local actual = type(record) == "table" and record.expertActual or nil
    return type(record) == "table" and record.mode == "shadow"
        and type(candidate) == "table"
        and candidate.requestedPolicyId == candidate.policyId
        and (candidate.policyId == brain.InactiveFuryShadowPolicyId
            or (record.policyKind == "track_a_stateful_v1" and candidate.policyId == record.policyId))
        and candidate.proposalAvailable == true
        and candidate.executed == false
        and type(sample) == "table" and sample.status == "pending"
        and sample.materialized ~= true and sample.counted ~= true
        and type(actual) == "table"
        and table.getn(actual.sinkActions or {}) == 0
        and table.getn(actual.serverObservedActions or {}) == 0
end

-- Hardware-key repeat can evaluate the same Cat2 profile many times before
-- the server produces one action. Keep only the newest still-unbound snapshot;
-- its compact counter preserves diagnostics without allowing empty presses to
-- evict the 60 event-confirmed pairs from the 200-entry ring.
local function CoalesceLatestPendingShadowPress(entries, record)
    if not IsPendingTargetShadowSample(record) then
        return
    end
    local latestIndex = table.getn(entries)
    if latestIndex < 1 then
        return
    end
    local previous = entries[latestIndex]
    if not IsPendingTargetShadowSample(previous) or previous.expertTraceOpen
        or previous.runtimeSessionId ~= record.runtimeSessionId
        or previous.policyId ~= record.policyId
        or previous.candidateShadow.policyId ~= record.candidateShadow.policyId
        or type(previous.state) ~= "table"
        or previous.state.track ~= record.state.track
        or previous.state.checkpointSessionId ~= record.state.checkpointSessionId
        or previous.state.checkpointPullId ~= record.state.checkpointPullId
        or previous.state.pullId ~= record.state.pullId
        or previous.state.targetEpoch ~= record.state.targetEpoch
        or previous.state.equipmentEpoch ~= record.state.equipmentEpoch then
        return
    end
    record.shadowSample.coalescedMacroEvaluations =
        (tonumber(previous.shadowSample.coalescedMacroEvaluations) or 1) + 1
    table.remove(entries, latestIndex)
end

-- Cat2 clears CurrentExecutionContext before ExpertTrace closes. Keep the
-- live inputs outside SavedVariables, with a separate source for each press.
local shadowSources = setmetatable({}, {__mode = "k"})

local function SuppliedMarkers(source)
    if not source then return nil end
    local supplied = {}
    for _, key in ipairs(coreMarkers) do
        if source[key] ~= nil then supplied[key] = true end
    end
    return supplied
end

local function ArmShadowValidation(sample, context)
    context = context or Cat2 and Cat2.CurrentExecutionContext
    local info = context and context.playerInformation or Cat2 and Cat2.PlayerInformation
    shadowSources[sample] = {
        context = context, usesContextInfo = context and context.playerInformation ~= nil,
        contextMarkers = SuppliedMarkers(context),
        temporaryMarkers = SuppliedMarkers(info and info.temporary),
    }
end

local function ValidatePendingShadow(record)
    local sample = record.shadowSample
    if not sample or sample.materialized or (sample.status ~= "pending" and sample.status ~= "bound") then
        return false
    end
    local source = shadowSources[sample]
    local context = source and source.context
    -- Read the original provider again. Losing its player information must
    -- not silently switch the sample to a different provider.
    local info = Cat2 and Cat2.PlayerInformation
    if source and source.usesContextInfo then info = context.playerInformation end
    local now = ObservationTime()
    local valid, reason = LiveCoreWarriorInputs(record.state, context, info and info.temporary, now, source)
    -- A delayed server result may outlive the decision freshness window.
    -- Require a fresh decision through submission and trace closure.
    if valid and (record.expertTraceFinalizedAt or FreshWarriorInputs(record.state, now)) then return true end
    sample.status = "invalidated"
    sample.blockedReason = reason or "missing_or_stale_observation"
    shadowSources[sample] = nil
    return false
end

local FindDecision

function brain.RecordDecision(context, state, proposal, mode, attempts, stopped, executionError, pairing)
    local database = EnsureLogDatabase()
    pairing = type(pairing) == "table" and pairing or {}
    local decisionId = pairing.decisionId
    local sessionId = pairing.runtimeSessionId
    if type(decisionId) ~= "string" or decisionId == "" then
        decisionId, sessionId = brain.AllocateDecisionId()
    end
    if type(sessionId) ~= "string" or sessionId == "" then
        sessionId = runtimeSessionId
    end

    local requestedPolicyId = pairing.requestedPolicyId
        or (proposal and proposal.policyId)
        or "unknown_active_policy"
    local proposalError = pairing.proposalError
    local candidateProposal = pairing.candidateProposal
    local candidateError = pairing.candidateError
    local copiedProposal = CopyProposal(proposal)
    local copiedAttempts = CopyAttempts(attempts)
    local copiedSinks = CopySinkActions(pairing.sinkActions)
    local executionRequested = mode == "live" and proposal ~= nil
    local record = {
        schemaVersion = 2,
        decisionId = decisionId,
        runtimeSessionId = sessionId,
        capturedAt = state and state.capturedAt or 0,
        profileId = context and context.profileId,
        profileName = context and context.profileName,
        mode = mode,
        -- Legacy aliases remain for existing consumers. The schema-v2 blocks
        -- below distinguish a proposed policy from the action actually seen.
        policyId = proposal and proposal.policyId or requestedPolicyId,
        policyKind = proposal and proposal.policyKind,
        proposalId = pairing.decision and pairing.decision.proposalId,
        delegateReason = pairing.decision and pairing.decision.delegateReason or false,
        submittedAction = pairing.submittedAction,
        receipt = pairing.receipt,
        resolvedProposalId = pairing.resolvedProposalId, resolvedStatus = pairing.resolvedStatus,
        resolvedReason = pairing.resolvedReason,
        rejectionReason = pairing.resolvedReason or pairing.rejectionReason,
        submissionRejectionReason = pairing.decision and pairing.decision.action and pairing.rejectionReason,
        state = CopyState(state),
        proposal = CopyProposal(proposal),
        attempts = CopyAttempts(attempts),
        stopped = stopped == true,
        error = executionError and string.sub(tostring(executionError), 1, 300) or nil,
        activePolicy = {
            requestedPolicyId = requestedPolicyId,
            policyId = proposal and proposal.policyId,
            policyKind = proposal and proposal.policyKind,
            proposalAvailable = proposal ~= nil,
            proposal = copiedProposal,
            proposalError = proposalError and string.sub(tostring(proposalError), 1, 300) or nil,
            executionRequested = executionRequested,
            attempts = copiedAttempts,
            stopped = stopped == true,
            executionError = executionError and string.sub(tostring(executionError), 1, 300) or nil,
        },
        expertActual = {
            observed = executionRequested,
            sourceKind = executionRequested and "brain_cat2" or "not_observed",
            proposalAvailable = executionRequested,
            proposal = executionRequested and CopyProposal(proposal) or CopyProposal(nil),
            executed = executionRequested,
            materialized = false,
            sinkActions = copiedSinks,
            serverObservedActions = {},
            expertTraceLinks = {},
        },
        candidateShadow = {
            requestedPolicyId = candidateProposal and candidateProposal.policyId or brain.InactiveFuryShadowPolicyId,
            policyId = candidateProposal and candidateProposal.policyId,
            policyKind = candidateProposal and candidateProposal.policyKind,
            proposalAvailable = candidateProposal ~= nil,
            proposal = CopyProposal(candidateProposal),
            proposalError = candidateError and string.sub(tostring(candidateError), 1, 300) or nil,
            executed = false,
        },
        shadowSample = {
            contractVersion = brain.CausalContractVersion,
            status = candidateProposal and "pending" or "ineligible",
            armedAt = state and state.capturedAt or 0,
            materialized = false,
            counted = false,
            coalescedMacroEvaluations = 1,
        },
        observedActualOutcome = BuildObservedOutcome(
            state,
            copiedSinks,
            executionRequested
        ),
    }

    -- ExpertTrace binds synchronous events before a sink returns. Complete
    -- that same record in place, retaining the original causal generations,
    -- event history and trace links instead of copying the sink a second time.
    local entry = pairing.traceEntry
    if entry then record.expertTraceOpen = true end
    local existing = entry and entry.decisionId == decisionId and FindDecision(decisionId)
    if existing and (existing.shadowSample.status == "invalidated"
        or record.candidateShadow.policyId == existing.candidateShadow.policyId) then
        record.shadowSample = existing.shadowSample
    elseif candidateProposal then
        ArmShadowValidation(record.shadowSample, context)
    end
    if existing then
        local replay = not existing.awaitingPolicy
        -- A PENDING replay has no new sink. Keep the proposal and receipt
        -- that actually submitted the action on this reserved decision.
        if replay and (existing.submittedAction or existing.attempts[1]) and not copiedSinks[1] then
            return existing
        end
        record.expertActual = existing.expertActual
        record.observedActualOutcome = existing.observedActualOutcome
        if executionRequested then
            record.expertActual.proposalAvailable = true
            record.expertActual.proposal = CopyProposal(proposal)
        end
        if replay then
            -- A stale re-evaluation may revoke a proposal. Clear optional
            -- fields that the replacement no longer has before copying it.
            existing.policyKind, existing.proposalId, existing.submittedAction = nil, nil, nil
            existing.receipt, existing.rejectionReason, existing.error = nil, nil, nil
            existing.resolvedProposalId, existing.resolvedStatus = nil, nil
            existing.resolvedReason, existing.submissionRejectionReason = nil, nil
        end
        for key, value in pairs(record) do existing[key] = value end
        existing.awaitingPolicy = nil
        RecordContinuousDecision(existing, pairing, state or {}, replay)
        return existing
    end
    if pairing.awaitingPolicy then
        record.awaitingPolicy = true
    else
        RecordContinuousDecision(record, pairing, state or {})
    end
    CoalesceLatestPendingShadowPress(database.entries, record)
    while table.getn(database.entries) >= brain.MaxLogEntries do
        table.remove(database.entries, 1)
    end
    table.insert(database.entries, record)
    return record
end

FindDecision = function(decisionId)
    if type(decisionId) ~= "string" or decisionId == "" then
        return nil
    end
    local entries = EnsureLogDatabase().entries
    local recordIndex = table.getn(entries)
    while recordIndex >= 1 do
        local record = entries[recordIndex]
        if type(record) == "table" and record.decisionId == decisionId then
            return record
        end
        recordIndex = recordIndex - 1
    end
    return nil
end

function brain.BeginExternalExpertDecision(traceRecord, reservation)
    if type(traceRecord) ~= "table" or type(traceRecord.state) ~= "table"
        or traceRecord.state.classFile ~= "WARRIOR" then
        return nil
    end
    reservation = type(reservation) == "table" and reservation or {}
    local decisionId = traceRecord.decisionId or traceRecord.childDecisionId
        or reservation.decisionId
    local existing = FindDecision(decisionId)
    if type(existing) == "table" then
        traceRecord.decisionId = existing.decisionId
        return existing
    end
    local expertName = traceRecord.expert or "unknown"
    local record = brain.RecordDecision(
        nil,
        traceRecord.state,
        nil,
        "live",
        {},
        false,
        nil,
        {
            decisionId = decisionId,
            runtimeSessionId = reservation.runtimeSessionId,
            awaitingPolicy = true,
            requestedPolicyId = "expert:" .. tostring(expertName),
            proposalError = "black-box expert proposal is unavailable; sink actions are observed",
            candidateProposal = reservation.candidateProposal,
            candidateError = reservation.candidateError,
            sinkActions = {},
        }
    )
    traceRecord.decisionId = record.decisionId
    return record
end

function brain.FindOutcomeActionBySink(record, sinkSeq, generation)
    local outcome = type(record) == "table" and record.observedActualOutcome or nil
    local actions = type(outcome) == "table" and outcome.actions or nil
    local actionIndex = 1
    local actionTotal = type(actions) == "table" and table.getn(actions) or 0
    while actionIndex <= actionTotal do
        if tonumber(actions[actionIndex].sinkSeq) == tonumber(sinkSeq)
            and (generation == nil
                or actions[actionIndex].generation == generation) then
            return actions[actionIndex]
        end
        actionIndex = actionIndex + 1
    end
    return nil
end

function brain.AttachExternalExpertSinkIntent(traceRecord, reservation, sink)
    if type(sink) ~= "table" then
        return nil
    end
    local record = brain.BeginExternalExpertDecision(traceRecord, reservation)
    if type(record) ~= "table" then
        return nil
    end
    ValidatePendingShadow(record)
    sink.decisionId = record.decisionId
    sink.generation = sink.generation
        or (record.decisionId .. ":sink-" .. tostring(sink.seq or 0)
            .. ":ord-" .. tostring(sink.issuedOrdinal or 0))
    if brain.FindOutcomeActionBySink(record, sink.seq, sink.generation) then
        return record
    end

    local copiedSinks = CopySinkActions({ sink })
    local copiedSink = copiedSinks[1]
    local actual = record.expertActual
    local outcome = record.observedActualOutcome
    record.expertTraceOpen = true
    actual.causalContractVersion = brain.CausalContractVersion
    actual.observed = true
    actual.sourceKind = "expert_trace"
    actual.attribution = "expert_sink_causal_v4"
    actual.proposalAvailable = false
    actual.proposal = CopyProposal(nil)
    actual.executed = false
    table.insert(actual.sinkActions, copiedSink)

    local actions = BuildOutcomeActions(copiedSinks)
    if table.getn(actions) > 0 then
        copiedSink.causalStatus = "tracked_generation"
        table.insert(outcome.actions, actions[1])
        outcome.status = outcome.telemetry.available and "pending"
            or "telemetry_unavailable"
        outcome.endReason = not outcome.telemetry.available and "telemetry_unavailable" or nil
        outcome.actionAttribution = "expert_sink_causal_v4"
        outcome.causalValidated = false
    else
        copiedSink.causalStatus = "unsupported_sink"
        outcome.unsupportedSinkCount =
            (tonumber(outcome.unsupportedSinkCount) or 0) + 1
        if type(outcome.unsupportedSinks) ~= "table" then
            outcome.unsupportedSinks = {}
        end
        table.insert(outcome.unsupportedSinks, {
            sinkSeq = copiedSink.seq,
            decisionId = copiedSink.decisionId,
            generation = copiedSink.generation,
            issuedOrdinal = copiedSink.issuedOrdinal,
            api = copiedSink.api,
        })
        if table.getn(outcome.actions or {}) == 0 then
            outcome.status = "no_combat_spell_sink"
            outcome.endReason = "no_supported_spell_sink"
            outcome.actionAttribution = "expert_sink_causal_v4"
        end
    end
    return record
end

function brain.FinalizeExternalExpertSinkIntent(
    decisionId,
    sinkSeq,
    callError,
    generation
)
    local record = FindDecision(decisionId)
    local action = brain.FindOutcomeActionBySink(record, sinkSeq, generation)
    if type(record) ~= "table" or type(action) ~= "table" then
        return false
    end
    if callError ~= nil then
        action.callError = string.sub(tostring(callError), 1, 300)
    end
    if action.status == "intent"
        or action.status == "client_rejected_wait_queue" then
        action.status = action.clientRejected and "client_rejected" or "unaccepted"
    end
    if type(brain.RefreshObservedOutcomeStatus) == "function" then
        brain.RefreshObservedOutcomeStatus(record)
    end
    return true
end

function brain.AttachExpertTrace(decisionId, traceRecord)
    local record = FindDecision(decisionId)
    if type(record) ~= "table" or type(traceRecord) ~= "table" then
        return false
    end
    local actual = record.expertActual
    if type(actual) ~= "table" then
        return false
    end

    table.insert(actual.expertTraceLinks, {
        sequence = traceRecord.sequence,
        expert = traceRecord.expert,
        entry = traceRecord.entry,
        actionCount = table.getn(traceRecord.actions or {}),
        completed = traceRecord.completed == true,
        errored = traceRecord.errored == true,
        policyFamily = traceRecord.policyFamily,
        policyEntered = traceRecord.policyEntered,
        policyFunction = traceRecord.policyFunction,
    })

    -- A live Brain policy already has a narrower sink capture around only its
    -- own cards. In shadow mode, the enclosing opt-in expert trace is the only
    -- observed actual action source and therefore supplies the sink sequence.
    if not actual.observed then
        local sinks = CopySinkActions(traceRecord.actions)
        actual.observed = true
        actual.sourceKind = "expert_trace"
        actual.attribution = "expert_sink_causal_v4"
        actual.proposalAvailable = false
        actual.proposal = CopyProposal(nil)
        -- A completed Cat2 runner call is control-flow evidence, not evidence
        -- that a card submitted an action. Only a concrete captured sink may
        -- claim execution; empty repeated macro calls remain coalescible.
        actual.executed = false
        actual.sinkActions = sinks
        record.observedActualOutcome = BuildObservedOutcome(
            record.state,
            sinks,
            actual.executed
        )
        record.observedActualOutcome.actionAttribution = "expert_sink_causal_v4"
        record.observedActualOutcome.causalValidated = false
    end
    return true
end

function brain.RecordExternalExpertDecision(traceRecord, reservation)
    local record = brain.BeginExternalExpertDecision(traceRecord, reservation)
    if type(record) ~= "table" then
        return nil
    end
    traceRecord.decisionId = record.decisionId
    brain.AttachExpertTrace(record.decisionId, traceRecord)
    return record
end

local function SpellIdMatches(expectedSpellIds, observedSpellId)
    local numericObserved = tonumber(observedSpellId)
    if not numericObserved or type(expectedSpellIds) ~= "table" then
        return false
    end
    local idIndex = 1
    local idTotal = table.getn(expectedSpellIds)
    while idIndex <= idTotal do
        if tonumber(expectedSpellIds[idIndex]) == numericObserved then
            return true
        end
        idIndex = idIndex + 1
    end
    return false
end

local function ActionAcceptsEvent(action, eventName, eventRecord)
    local status = action.status
    if eventName == "UNIT_CASTEVENT" then
        return action.family == "auto_attack" and status == "pending"
            and tonumber(eventRecord.spellID) == 6603
            and (eventRecord.castKind == "MAINHAND"
                or eventRecord.castKind == "OFFHAND")
    end
    if eventName == "AUTO_ATTACK_SELF" then
        return action.family == "auto_attack"
            and (status == "pending" or status == "server_go")
    end
    if eventName == "SPELL_QUEUE_EVENT" then
        local queueEventCode = tonumber(eventRecord.queueEventCode)
        local queueLane = brain.QueueLaneForCode(queueEventCode)
        if brain.QueueCodeIsQueued(queueEventCode) then
            -- Nampower can auto-retry a server-side self failure by enqueuing
            -- the same generation without another expert sink call.
            return status == "server_failed_wait_retry"
                and (queueLane == "normal" or queueLane == "non_gcd")
        elseif queueEventCode == 1 then
            return status == "queued" and action.queueLane == queueLane
        elseif queueEventCode == 3 or queueEventCode == 5 then
            return (status == "queued" or status == "submitted_wait_pop")
                and action.queueLane == queueLane
        end
        return false
    end
    if eventName == "SPELL_CAST_EVENT" then
        if eventRecord.castSucceeded ~= true then
            return status == "queued" or status == "popped_wait_cast"
        end
        if status == "popped_wait_cast" then
            return action.queueLane == "on_swing"
                and brain.CastTypeMatchesQueueLane(
                    eventRecord.castType,
                    action.queueLane
                )
        elseif status == "queued" then
            return (action.queueLane == "normal"
                    or action.queueLane == "non_gcd")
                and brain.CastTypeMatchesQueueLane(
                    eventRecord.castType,
                    action.queueLane
                )
        end
        return false
    end
    if eventName == "SPELL_GO_SELF" then
        return status == "submitted"
            or (status == "server_go" and action.family == "execute")
    end
    if eventName == "SPELL_FAILED_SELF" then
        return status == "submitted"
    end
    if eventName == "SPELL_DAMAGE_EVENT_SELF" or eventName == "SPELL_MISS_SELF" then
        if status == "server_go" then
            return true
        end
        if status == "result"
            and (action.family == "whirlwind" or action.family == "cleave") then
            local eventTime = tonumber(eventRecord and eventRecord.time)
            local previousTime = tonumber(action.lastEventAt)
            return eventTime and previousTime and eventTime - previousTime <= 0.3
        end
        return false
    end
    return false
end

local function OutcomeTargetMatches(record, action, eventName, eventRecord)
    if eventName ~= "SPELL_DAMAGE_EVENT_SELF" and eventName ~= "SPELL_MISS_SELF"
        and eventName ~= "UNIT_CASTEVENT"
        and eventName ~= "AUTO_ATTACK_SELF" then
        return true
    end
    if action.family == "whirlwind" or action.family == "cleave" then
        return true
    end
    local expectedTarget = record.state and record.state.targetGUID
    local observedTarget = eventRecord.targetGUID
    if type(expectedTarget) == "string" and expectedTarget ~= ""
        and type(observedTarget) == "string" and observedTarget ~= "" then
        return expectedTarget == observedTarget
    end
    return true
end

-- Only synchronous client-side events may use the currently executing sink.
-- Later events must advance an already identified generation; they may never
-- attach to the newest decision merely because it is close in time.
function brain.FindCurrentSinkOutcomeAction(eventName, eventRecord)
    if eventName ~= "SPELL_CAST_EVENT" and eventName ~= "SPELL_QUEUE_EVENT" then
        return nil, nil
    end
    if eventName == "SPELL_QUEUE_EVENT"
        and not brain.QueueCodeIsQueued(eventRecord.queueEventCode) then
        return nil, nil
    end
    local expertTrace = BrainOfCat.ExpertTrace
    local sink = type(expertTrace) == "table"
        and type(expertTrace.GetCurrentSinkIntent) == "function"
        and expertTrace.GetCurrentSinkIntent() or nil
    if type(sink) ~= "table" or type(sink.decisionId) ~= "string" then
        return nil, nil
    end
    local record = FindDecision(sink.decisionId)
    local action = brain.FindOutcomeActionBySink(
        record,
        sink.seq,
        sink.generation
    )
    if type(record) ~= "table" or type(action) ~= "table"
        or action.generation ~= sink.generation
        or not SpellIdMatches(action.expectedSpellIds, eventRecord.spellID) then
        return nil, nil
    end
    return record, action
end

function brain.MarkQueuedActionSuperseded(record, action, replacingAction, reason)
    if type(record) ~= "table" or type(action) ~= "table"
        or action.status ~= "queued" then
        return false
    end
    action.status = "superseded"
    action.causalRejectedReason = reason or "queue_generation_superseded"
    action.supersededAtOrdinal = replacingAction
        and replacingAction.issuedOrdinal or nil
    action.supersededByDecisionId = replacingAction
        and replacingAction.decisionId or nil
    action.supersededBySinkSeq = replacingAction
        and replacingAction.sinkSeq or nil
    action.supersededByGeneration = replacingAction
        and replacingAction.generation or nil
    local sample = record.shadowSample
    if type(sample) == "table" and sample.materialized ~= true then
        sample.blockedReason = action.causalRejectedReason
    end
    return true
end

function brain.ApplyDirectQueueSupersession(entries, record, action, eventRecord)
    local lane = brain.QueueLaneForCode(eventRecord.queueEventCode)
    if not lane then
        return
    end
    local queuedCount = 0
    local oldestRecord = nil
    local oldestAction = nil
    local oldestOrdinal = nil
    local recordIndex = 1
    local recordTotal = table.getn(entries)
    while recordIndex <= recordTotal do
        local candidateRecord = entries[recordIndex]
        local outcome = type(candidateRecord) == "table"
            and candidateRecord.observedActualOutcome or nil
        local actionIndex = 1
        local actionTotal = type(outcome) == "table"
            and table.getn(outcome.actions or {}) or 0
        while actionIndex <= actionTotal do
            local candidate = outcome.actions[actionIndex]
            if candidate ~= action and candidate.status == "queued"
                and candidate.queueLane == lane
                and candidateRecord.runtimeSessionId == runtimeSessionId then
                if lane ~= "non_gcd" or candidate.family == action.family then
                    brain.MarkQueuedActionSuperseded(
                        candidateRecord,
                        candidate,
                        action,
                        lane == "non_gcd"
                            and "non_gcd_same_spell_replaced"
                            or "single_slot_queue_replaced"
                    )
                    if type(brain.RefreshObservedOutcomeStatus) == "function" then
                        brain.RefreshObservedOutcomeStatus(candidateRecord)
                    end
                elseif lane == "non_gcd" then
                    queuedCount = queuedCount + 1
                    local ordinal = tonumber(candidate.queueQueuedOrdinal)
                        or tonumber(candidate.issuedOrdinal) or 0
                    if oldestOrdinal == nil or ordinal < oldestOrdinal then
                        oldestOrdinal = ordinal
                        oldestRecord = candidateRecord
                        oldestAction = candidate
                    end
                end
            end
            actionIndex = actionIndex + 1
        end
        recordIndex = recordIndex + 1
    end
    if lane == "non_gcd" and queuedCount >= 6 and oldestAction then
        brain.MarkQueuedActionSuperseded(
            oldestRecord,
            oldestAction,
            action,
            "non_gcd_fifo_silent_eviction"
        )
        if type(brain.RefreshObservedOutcomeStatus) == "function" then
            brain.RefreshObservedOutcomeStatus(oldestRecord)
        end
    end
end

function brain.ApplyRejectedOnSwingSupersession(entries, action, eventRecord)
    if tonumber(eventRecord.castType) ~= 2 or eventRecord.castSucceeded == true then
        return
    end
    local recordIndex = 1
    local recordTotal = table.getn(entries)
    while recordIndex <= recordTotal do
        local candidateRecord = entries[recordIndex]
        local outcome = type(candidateRecord) == "table"
            and candidateRecord.observedActualOutcome or nil
        local actionIndex = 1
        local actionTotal = type(outcome) == "table"
            and table.getn(outcome.actions or {}) or 0
        while actionIndex <= actionTotal do
            local candidate = outcome.actions[actionIndex]
            if candidate ~= action and candidate.status == "queued"
                and candidate.queueLane == "on_swing"
                and candidateRecord.runtimeSessionId == runtimeSessionId
                and SpellIdMatches(candidate.expectedSpellIds, eventRecord.spellID) then
                brain.MarkQueuedActionSuperseded(
                    candidateRecord,
                    candidate,
                    action,
                    "on_swing_target_params_overwritten"
                )
                if type(brain.RefreshObservedOutcomeStatus) == "function" then
                    brain.RefreshObservedOutcomeStatus(candidateRecord)
                end
            end
            actionIndex = actionIndex + 1
        end
        recordIndex = recordIndex + 1
    end
end

local function AllOutcomeActionsTerminal(actions)
    if type(actions) ~= "table" or table.getn(actions) == 0 then
        return false
    end
    local actionIndex = 1
    local actionTotal = table.getn(actions)
    while actionIndex <= actionTotal do
        local status = actions[actionIndex].status
        if status == "result" then
            local expectedResults = tonumber(actions[actionIndex].expectedResults)
            if not expectedResults
                and (actions[actionIndex].family == "whirlwind"
                    or actions[actionIndex].family == "cleave") then
                return false
            end
            if expectedResults
                and actions[actionIndex].resultCount < expectedResults then
                return false
            end
        elseif status ~= "failed" and status ~= "go_no_result"
            and status ~= "client_rejected" and status ~= "unaccepted"
            and status ~= "superseded" and status ~= "queue_canceled" then
            return false
        end
        actionIndex = actionIndex + 1
    end
    return true
end

function brain.OutcomeActionIsCausallyExplained(action)
    if type(action) ~= "table" then
        return false
    end
    local issued = tonumber(action.issuedOrdinal)
    if not issued or action.callError ~= nil then
        return false
    end
    if action.status == "client_rejected" then
        return action.clientAccepted ~= true and action.callError == nil
            and tonumber(action.clientRejectedOrdinal)
            and tonumber(action.clientRejectedOrdinal) > issued
    end
    if action.status == "unaccepted" or action.status == "superseded"
        or action.status == "queue_canceled" then
        return false
    end
    local accepted = tonumber(action.clientAcceptedOrdinal)
    if action.clientAccepted ~= true or not accepted or accepted <= issued then
        return false
    end
    local ready = accepted
    if action.queueLane == "on_swing" then
        local queued = tonumber(action.queueQueuedOrdinal)
        local popped = tonumber(action.queuePopOrdinal)
        if not queued or not popped or queued <= issued or popped <= queued
            or accepted <= popped then
            return false
        end
        ready = accepted
    elseif action.queueLane == "normal" or action.queueLane == "non_gcd" then
        local queued = tonumber(action.queueQueuedOrdinal)
        local popped = tonumber(action.queuePopOrdinal)
        if not queued or not popped or queued <= issued or accepted <= queued
            or popped <= accepted then
            return false
        end
        if tonumber(action.serverAutoRetryCount) then
            local failed = tonumber(action.failureOrdinal)
            local retried = tonumber(action.serverAutoRetryQueuedOrdinal)
            if not failed or not retried or retried <= failed then
                return false
            end
        end
        ready = popped
    end
    if action.status == "failed" then
        local failed = tonumber(action.failureOrdinal)
        return failed and failed > ready
    end
    local serverGo = tonumber(action.serverGoOrdinal)
    if not serverGo or serverGo <= ready then
        return false
    end
    if action.status == "go_no_result" then
        return true
    elseif action.status == "result" then
        local result = tonumber(action.resultFirstOrdinal)
        return result and result > serverGo
    end
    return false
end

function brain.RefreshObservedOutcomeStatus(record)
    local outcome = type(record) == "table" and record.observedActualOutcome or nil
    local actions = type(outcome) == "table" and outcome.actions or nil
    if type(outcome) ~= "table" or type(actions) ~= "table"
        or table.getn(actions) == 0 then
        return false
    end
    if type(outcome.telemetry) == "table"
        and outcome.telemetry.available ~= true then
        outcome.status = "telemetry_unavailable"
        outcome.endReason = "telemetry_unavailable"
        outcome.causalValidated = false
        return false
    end
    local allTerminal = AllOutcomeActionsTerminal(actions)
    local allExplained = allTerminal
        and (tonumber(outcome.unsupportedSinkCount) or 0) == 0
    local acceptedCount = 0
    local materializedCount = 0
    local actionIndex = 1
    local actionTotal = table.getn(actions)
    while actionIndex <= actionTotal do
        local action = actions[actionIndex]
        if action.clientAccepted == true then
            acceptedCount = acceptedCount + 1
        end
        if action.status == "result" or action.status == "go_no_result" then
            materializedCount = materializedCount + 1
        end
        if allTerminal and not brain.OutcomeActionIsCausallyExplained(action) then
            allExplained = false
        end
        actionIndex = actionIndex + 1
    end
    outcome.acceptedActionCount = acceptedCount
    outcome.materializedActionCount = materializedCount
    outcome.causalValidated = allTerminal and allExplained
    if allTerminal then
        if outcome.causalValidated then
            outcome.status = "complete"
            outcome.endReason = "all_actions_terminal_causal"
        else
            outcome.status = "causal_rejected"
            outcome.endReason = "one_or_more_sink_generations_unexplained"
        end
    else
        outcome.status = table.getn(outcome.compactEvents or {}) > 0
            and "observed" or "pending"
        outcome.endReason = nil
    end
    local sample = record.shadowSample
    if record.expertTraceOpen ~= true and type(sample) == "table"
        and sample.materialized ~= true and sample.status ~= "invalidated" and allTerminal then
        if not outcome.causalValidated then
            sample.status = "failed"
            sample.blockedReason = outcome.endReason
        elseif materializedCount < 1 then
            sample.status = "failed"
            sample.blockedReason = "no_server_materialized_accepted_action"
        end
    end
    return outcome.causalValidated
end

local function AppendCompactOutcomeEvent(outcome, eventRecord)
    if type(outcome.compactEvents) ~= "table" then
        outcome.compactEvents = {}
    end
    local compact = {
        time = tonumber(eventRecord.time) or 0,
        event = eventRecord.event,
        causalOrdinal = tonumber(eventRecord.causalOrdinal),
        actionDecisionId = eventRecord.actionDecisionId,
        actionSinkSeq = tonumber(eventRecord.actionSinkSeq),
        actionGeneration = eventRecord.actionGeneration,
        sinkSeq = tonumber(eventRecord.sinkSeq),
        generation = eventRecord.generation,
        telemetrySource = eventRecord.telemetrySource
            or (eventRecord.sequence and "calibration_logger" or "always_on_typed"),
        sequence = tonumber(eventRecord.sequence),
        itemID = tonumber(eventRecord.itemID),
        spellID = tonumber(eventRecord.spellID),
        sourceGUID = eventRecord.sourceGUID,
        targetGUID = eventRecord.targetGUID,
        castKind = eventRecord.castKind,
        castSucceeded = eventRecord.castSucceeded,
        castType = tonumber(eventRecord.castType),
        queueEventCode = eventRecord.queueEventCode,
        targetsHit = tonumber(eventRecord.targetsHit),
        targetsMissed = tonumber(eventRecord.targetsMissed),
        spellResult = eventRecord.spellResult,
        failedByServer = eventRecord.failedByServer,
        amount = tonumber(eventRecord.amount),
        mitigation = tonumber(eventRecord.mitigation),
        hitInfo = eventRecord.hitInfo,
        victimState = eventRecord.victimState,
        missInfo = eventRecord.missInfo,
        rage = eventRecord.state and eventRecord.state.rage,
        targetHealth = eventRecord.state and eventRecord.state.targetHealth,
    }
    table.insert(outcome.compactEvents, compact)
    while table.getn(outcome.compactEvents) > brain.MaxCompactOutcomeEvents do
        table.remove(outcome.compactEvents, 1)
    end
end

local function UpdateOutcomeFromEvent(record, action, eventName, eventRecord)
    local outcome = record.observedActualOutcome
    local eventTime = tonumber(eventRecord.time) or 0
    local eventOrdinal = tonumber(eventRecord.causalOrdinal)
    eventRecord.actionDecisionId = record.decisionId
    eventRecord.actionSinkSeq = action.sinkSeq
    eventRecord.actionGeneration = action.generation
    eventRecord.sinkSeq = action.sinkSeq
    eventRecord.generation = action.generation
    AppendCompactOutcomeEvent(outcome, eventRecord)
    if eventName == "SPELL_CAST_EVENT" then
        action.clientCastCount = (action.clientCastCount or 0) + 1
        action.clientCastType = tonumber(eventRecord.castType)
        action.clientCastOrdinal = eventOrdinal
        action.clientCastAt = eventTime
        if eventRecord.castSucceeded == true then
            action.clientAccepted = true
            action.clientAcceptedOrdinal = eventOrdinal
            action.clientAcceptedAt = eventTime
            if action.status == "queued"
                and (action.queueLane == "normal"
                    or action.queueLane == "non_gcd") then
                -- Normal/non-GCD auto execution emits C1 before Q3/Q5.
                action.status = "submitted_wait_pop"
            else
                -- Immediate casts and on-swing Q1 -> C1 are now eligible for
                -- a later server GO. C1 alone is never materialization.
                action.status = "submitted"
            end
            local actual = record.expertActual
            if type(actual) == "table" then
                actual.executed = true
                actual.clientAcceptedActionCount =
                    (tonumber(actual.clientAcceptedActionCount) or 0) + 1
            end
        else
            action.clientRejected = true
            action.clientRejectedOrdinal = eventOrdinal
            action.clientRejectedAt = eventTime
            if action.status == "queued" or action.status == "popped_wait_cast" then
                action.status = "queue_canceled"
                action.causalRejectedReason = "queued_execution_client_rejected"
            else
                -- Q0/Q2/Q4 may still arrive synchronously before the wrapped
                -- API returns, so finalization is deliberately deferred.
                action.status = "client_rejected_wait_queue"
            end
        end
    elseif eventName == "UNIT_CASTEVENT" then
        action.serverGoCount = action.serverGoCount + 1
        outcome.serverGoCount = outcome.serverGoCount + 1
        action.status = "server_go"
        action.hand = eventRecord.castKind == "OFFHAND"
            and "off_hand" or "main_hand"
    elseif eventName == "AUTO_ATTACK_SELF" then
        action.resultCount = action.resultCount + 1
        outcome.resultCount = outcome.resultCount + 1
        local amount = tonumber(eventRecord.amount) or 0
        action.damage = action.damage + amount
        outcome.damage = outcome.damage + amount
        local hitInfo = math.floor(tonumber(eventRecord.hitInfo) or 0)
        local victimState = tonumber(eventRecord.victimState)
        local missed = math.mod(math.floor(hitInfo / 16), 2) == 1
            or victimState == 2 or victimState == 3
        if missed then
            action.missCount = action.missCount + 1
            outcome.missCount = outcome.missCount + 1
        end
        action.status = "result"
        action.hand = math.mod(math.floor(hitInfo / 4), 2) == 1
            and "off_hand" or "main_hand"
        action.hitInfo = hitInfo
        action.victimState = victimState
    elseif eventName == "SPELL_QUEUE_EVENT" then
        action.queueEventCount = action.queueEventCount + 1
        outcome.queueEventCount = outcome.queueEventCount + 1
        local queueCode = tonumber(eventRecord.queueEventCode)
        local queueLane = brain.QueueLaneForCode(queueCode)
        action.queueLane = queueLane or action.queueLane
        if brain.QueueCodeIsQueued(queueCode) then
            if action.status == "server_failed_wait_retry" then
                action.serverAutoRetryCount =
                    (tonumber(action.serverAutoRetryCount) or 0) + 1
                action.serverAutoRetryQueuedOrdinal = eventOrdinal
            end
            action.queueAccepted = true
            action.queueQueuedOrdinal = eventOrdinal
            action.queueQueuedAt = eventTime
            action.status = "queued"
        elseif queueCode == 1 then
            action.queuePopCount = (action.queuePopCount or 0) + 1
            outcome.queuePopCount = (outcome.queuePopCount or 0) + 1
            action.queuePopOrdinal = eventOrdinal
            action.queuePopAt = eventTime
            action.status = "popped_wait_cast"
        elseif queueCode == 3 or queueCode == 5 then
            action.queuePopCount = (action.queuePopCount or 0) + 1
            outcome.queuePopCount = (outcome.queuePopCount or 0) + 1
            action.queuePopOrdinal = eventOrdinal
            action.queuePopAt = eventTime
            if action.status == "submitted_wait_pop" then
                action.status = "submitted"
            else
                -- A Q3/Q5 without the preceding C1 is dequeue/cancellation,
                -- not proof that the queued spell executed.
                action.status = "queue_canceled"
                action.causalRejectedReason = "queue_pop_without_client_acceptance"
            end
        else
            action.status = "queue_canceled"
            action.causalRejectedReason = "unsupported_queue_event_code"
        end
    elseif eventName == "SPELL_GO_SELF" then
        action.serverGoCount = action.serverGoCount + 1
        outcome.serverGoCount = outcome.serverGoCount + 1
        action.serverGoOrdinal = eventOrdinal
        action.serverGoAt = eventTime
        local rawTargetsHit = tonumber(eventRecord.targetsHit)
        local rawTargetsMissed = tonumber(eventRecord.targetsMissed)
        local targetsHit = rawTargetsHit or 0
        local targetsMissed = rawTargetsMissed or 0
        local expectedResults = targetsHit + targetsMissed
        if expectedResults > 0 then
            action.expectedResults = expectedResults
        end
        if action.family == "bloodrage" or action.family == "sweeping_strikes"
            or ((rawTargetsHit or rawTargetsMissed) and expectedResults == 0) then
            action.status = "go_no_result"
        else
            action.status = "server_go"
        end
    elseif eventName == "SPELL_FAILED_SELF" then
        action.failedCount = action.failedCount + 1
        outcome.failedCount = outcome.failedCount + 1
        action.status = eventRecord.failedByServer == true
            and "server_failed_wait_retry" or "failed"
        action.failureOrdinal = eventOrdinal
        action.failureAt = eventTime
        action.failedByServer = eventRecord.failedByServer == true
        action.spellResult = eventRecord.spellResult
    elseif eventName == "SPELL_DAMAGE_EVENT_SELF" then
        action.resultCount = action.resultCount + 1
        outcome.resultCount = outcome.resultCount + 1
        local amount = tonumber(eventRecord.amount) or 0
        action.damage = action.damage + amount
        outcome.damage = outcome.damage + amount
        action.resultFirstOrdinal = action.resultFirstOrdinal or eventOrdinal
        action.resultLastOrdinal = eventOrdinal
        action.status = "result"
    elseif eventName == "SPELL_MISS_SELF" then
        action.resultCount = action.resultCount + 1
        action.missCount = action.missCount + 1
        outcome.resultCount = outcome.resultCount + 1
        outcome.missCount = outcome.missCount + 1
        action.resultFirstOrdinal = action.resultFirstOrdinal or eventOrdinal
        action.resultLastOrdinal = eventOrdinal
        action.status = "result"
        action.missInfo = eventRecord.missInfo
    end

    if eventName == "SPELL_GO_SELF" or eventName == "SPELL_DAMAGE_EVENT_SELF"
        or eventName == "SPELL_MISS_SELF" or eventName == "UNIT_CASTEVENT"
        or eventName == "AUTO_ATTACK_SELF" then
        outcome.lastMaterializingSinkSeq = action.sinkSeq
        outcome.lastMaterializingGeneration = action.generation
        outcome.lastMaterializingEvent = {
            time = eventTime,
            event = eventName,
            causalOrdinal = eventOrdinal,
            spellID = tonumber(eventRecord.spellID),
            sourceGUID = eventRecord.sourceGUID,
            targetGUID = eventRecord.targetGUID,
            castKind = eventRecord.castKind,
            amount = tonumber(eventRecord.amount),
            hitInfo = tonumber(eventRecord.hitInfo),
            victimState = tonumber(eventRecord.victimState),
            actionDecisionId = record.decisionId,
            actionSinkSeq = action.sinkSeq,
            actionGeneration = action.generation,
            state = {
                rage = eventRecord.state and eventRecord.state.rage,
                targetHealth = eventRecord.state
                    and eventRecord.state.targetHealth,
            },
        }
    end

    action.lastEventAt = eventTime
    action.observedSpellId = tonumber(eventRecord.spellID)
    outcome.lastEventAt = eventTime
    outcome.rageLast = eventRecord.state and eventRecord.state.rage or outcome.rageLast
    outcome.targetHealthLast = eventRecord.state
        and eventRecord.state.targetHealth or outcome.targetHealthLast
    if tonumber(eventRecord.sequence) then
        table.insert(outcome.eventSequences, tonumber(eventRecord.sequence))
        while table.getn(outcome.eventSequences) > 16 do
            table.remove(outcome.eventSequences, 1)
        end
    end
    brain.RefreshObservedOutcomeStatus(record)
end

local function UpdateShadowSampleFromEvent(record, action, eventName, eventRecord)
    local sample = type(record) == "table" and record.shadowSample or nil
    if type(sample) ~= "table" or not ValidatePendingShadow(record) then
        return false
    end

    local eventTime = tonumber(eventRecord.time) or 0
    sample.contractVersion = brain.CausalContractVersion
    sample.actionFamily = action and action.family or sample.actionFamily
    sample.spellID = tonumber(eventRecord.spellID) or sample.spellID
    sample.targetGUID = eventRecord.targetGUID or sample.targetGUID
    sample.actionDecisionId = eventRecord.actionDecisionId
        or sample.actionDecisionId
    sample.actionSinkSeq = tonumber(eventRecord.actionSinkSeq)
        or sample.actionSinkSeq
    sample.actionGeneration = eventRecord.actionGeneration
        or sample.actionGeneration
    if eventName == "SPELL_QUEUE_EVENT" then
        if brain.QueueCodeIsQueued(eventRecord.queueEventCode)
            and sample.status == "pending" then
            sample.status = "bound"
            sample.boundAt = eventTime
            sample.boundEvent = eventName
        end
        return false
    end
    if eventName == "SPELL_CAST_EVENT" then
        if eventRecord.castSucceeded == true then
            sample.status = "bound"
            sample.boundAt = sample.boundAt or eventTime
            sample.boundEvent = sample.boundEvent or eventName
            sample.clientAcceptedAt = eventTime
        end
        return false
    elseif eventName == "SPELL_FAILED_SELF" then
        sample.status = "bound"
        sample.failedAt = eventTime
        sample.failedSpellResult = eventRecord.spellResult
    end

    local materialized = eventName == "SPELL_GO_SELF"
        or eventName == "SPELL_DAMAGE_EVENT_SELF"
        or eventName == "SPELL_MISS_SELF"
        or eventName == "UNIT_CASTEVENT"
        or eventName == "AUTO_ATTACK_SELF"
    if not materialized then
        return false
    end

    -- Export one complete action sequence, not the first event from it. A
    -- single Cat2 press can submit an off-GCD action and a GCD action together;
    -- exporting at the first GO would permanently omit the later result. The
    -- typed outcome stream updates observedActualOutcome before this function.
    local outcome = type(record) == "table" and record.observedActualOutcome or nil
    if record.expertTraceOpen == true then
        sample.status = "bound"
        sample.boundAt = sample.boundAt or eventTime
        sample.boundEvent = sample.boundEvent or eventName
        sample.blockedReason = "expert_trace_open"
        return false
    end
    if type(outcome) ~= "table" or outcome.status ~= "complete"
        or outcome.causalValidated ~= true
        or (tonumber(outcome.materializedActionCount) or 0) < 1 then
        sample.status = "bound"
        sample.boundAt = sample.boundAt or eventTime
        sample.boundEvent = sample.boundEvent or eventName
        if type(outcome) == "table" and type(outcome.telemetry) == "table"
            and outcome.telemetry.available ~= true then
            sample.blockedReason = "outcome_telemetry_unavailable"
        elseif type(outcome) == "table" and outcome.status == "causal_rejected" then
            sample.blockedReason = outcome.endReason
        end
        return false
    end

    shadowSources[sample] = nil
    sample.status = "confirmed"
    sample.materialized = true
    sample.blockedReason = nil
    sample.boundAt = sample.boundAt or eventTime
    sample.confirmedAt = eventTime
    sample.confirmedEvent = eventName
    sample.outcomeKind = eventName == "SPELL_GO_SELF" and "server_go"
        or eventName == "SPELL_DAMAGE_EVENT_SELF" and "damage"
        or eventName == "SPELL_MISS_SELF" and "miss"
        or eventName == "UNIT_CASTEVENT" and "white_swing_anchor"
        or "white_swing_outcome"
    sample.amount = tonumber(eventRecord.amount)
    sample.hitInfo = tonumber(eventRecord.hitInfo)
    sample.victimState = tonumber(eventRecord.victimState)
    if eventName == "UNIT_CASTEVENT" then
        sample.hand = eventRecord.castKind == "OFFHAND"
            and "off_hand" or "main_hand"
    elseif eventName == "AUTO_ATTACK_SELF" then
        local hitInfo = math.floor(tonumber(eventRecord.hitInfo) or 0)
        sample.hand = math.mod(math.floor(hitInfo / 4), 2) == 1
            and "off_hand" or "main_hand"
    end

    local actual = record.expertActual
    if type(actual) == "table" then
        actual.executed = true
        actual.materialized = true
        actual.materializedAt = eventTime
        actual.materializedEvent = eventName
        actual.materializedSpellID = tonumber(eventRecord.spellID)
        actual.materializedTargetGUID = eventRecord.targetGUID
        sample.actionAttribution = actual.attribution
    end
    eventRecord.materializedDecisionId = record.decisionId
    local bridge = BrainOfCat.Cat2Bridge
    if type(bridge) == "table"
        and type(bridge.OnActualActionMaterialized) == "function" then
        bridge.OnActualActionMaterialized(record)
    end
    return true
end

function brain.FinalizeExternalExpertDecision(decisionId)
    local record = FindDecision(decisionId)
    if type(record) ~= "table" then
        return false
    end
    record.expertTraceOpen = false
    if record.awaitingPolicy then
        -- No Brain card ran. The enclosing expert owns this decision.
        record.awaitingPolicy = nil
        RecordContinuousDecision(record, {}, record.state)
    end
    ValidatePendingShadow(record)
    local sample = record.shadowSample
    record.expertTraceFinalizedAt = type(GetTime) == "function" and GetTime() or 0
    brain.RefreshObservedOutcomeStatus(record)
    local row = continuousRows[record]
    if row then row.expertTraceOpen = nil end
    local segment = brain.ContinuousShadowStream.deferredSegment
    if segment and segment.decisionId == decisionId then
        AutoFlushTrackA("segment")
    end
    if sample and sample.status == "invalidated" then return true end
    local outcome = record.observedActualOutcome
    local actionTotal = type(outcome) == "table"
        and table.getn(outcome.actions or {}) or 0
    if actionTotal == 0 then
        return true
    end
    if type(outcome.telemetry) == "table"
        and outcome.telemetry.available ~= true then
        if type(sample) == "table" and sample.materialized ~= true then
            sample.blockedReason = "outcome_telemetry_unavailable"
        end
        return true
    end
    if outcome.status == "causal_rejected" then
        if type(sample) == "table" and sample.materialized ~= true then
            sample.status = "failed"
            sample.blockedReason = outcome.endReason
        end
        return true
    end
    if outcome.status == "complete"
        and (tonumber(outcome.materializedActionCount) or 0) < 1 then
        if type(sample) == "table" and sample.materialized ~= true then
            sample.status = "failed"
            sample.blockedReason = "no_server_materialized_accepted_action"
        end
        return true
    end
    local terminalEvent = outcome.lastMaterializingEvent
    local terminalAction = brain.FindOutcomeActionBySink(
        record,
        outcome.lastMaterializingSinkSeq,
        outcome.lastMaterializingGeneration
    )
    if outcome.status == "complete" and outcome.causalValidated == true
        and type(terminalEvent) == "table" and type(terminalAction) == "table" then
        UpdateShadowSampleFromEvent(
            record,
            terminalAction,
            terminalEvent.event,
            terminalEvent
        )
    end
    return true
end

local function EstablishServerObservedIntervalAction(record, eventName, eventRecord)
    if type(record) ~= "table" or type(record.state) ~= "table"
        or record.state.classFile ~= "WARRIOR" then
        return false
    end
    if eventName == "SPELL_QUEUE_EVENT"
        and tonumber(eventRecord.queueEventCode) ~= 0 then
        return false
    end
    if eventName ~= "SPELL_QUEUE_EVENT" and eventName ~= "SPELL_GO_SELF"
        and eventName ~= "SPELL_DAMAGE_EVENT_SELF"
        and eventName ~= "SPELL_MISS_SELF"
        and eventName ~= "UNIT_CASTEVENT"
        and eventName ~= "AUTO_ATTACK_SELF" then
        return false
    end
    local family = FindSpellFamilyById(eventRecord.spellID)
    if not family then
        return false
    end
    if eventName == "UNIT_CASTEVENT" then
        local playerGUID = eventRecord.state and eventRecord.state.playerGUID
        if family.family ~= "auto_attack"
            or (eventRecord.castKind ~= "MAINHAND"
                and eventRecord.castKind ~= "OFFHAND")
            or (type(playerGUID) == "string" and playerGUID ~= ""
                and eventRecord.sourceGUID ~= playerGUID) then
            return false
        end
    elseif eventName == "AUTO_ATTACK_SELF" and family.family ~= "auto_attack" then
        return false
    end
    -- A next-swing GO can occur several decisions after the queue request. If
    -- no earlier code-0 queue event established the action, assigning that GO
    -- to the latest interval would be a guess.
    if eventName == "SPELL_GO_SELF"
        and (family.family == "heroic_strike" or family.family == "cleave") then
        return false
    end
    if not OutcomeTargetMatches(record, { family = family.family }, eventName, eventRecord) then
        return false
    end

    local outcome = record.observedActualOutcome
    if type(outcome) ~= "table" then
        return false
    end

    local actual = record.expertActual
    if type(actual) ~= "table" then
        return false
    end
    if actual.attribution == "expert_sink_causal_v4"
        or outcome.actionAttribution == "expert_sink_causal_v4" then
        return false
    end
    local extendExisting = table.getn(outcome.actions or {}) > 0
    if extendExisting then
        if actual.serverObserved ~= true
            or outcome.actionAttribution
                ~= "server_observed_interval_lower_confidence" then
            return false
        end
        local existingIndex = 1
        local existingTotal = table.getn(outcome.actions)
        while existingIndex <= existingTotal do
            if outcome.actions[existingIndex].family == family.family then
                return false
            end
            existingIndex = existingIndex + 1
        end
    elseif outcome.status ~= "not_observed" and outcome.status ~= "no_sink_action"
        and outcome.status ~= "no_combat_spell_sink"
        and outcome.status ~= "telemetry_unavailable" then
        return false
    end
    if type(actual.serverObservedActions) ~= "table" then
        actual.serverObservedActions = {}
    end
    local observedAction = {
        seq = table.getn(actual.serverObservedActions) + 1,
        decisionId = record.decisionId,
        time = tonumber(eventRecord.time) or 0,
        event = eventName,
        spellID = tonumber(eventRecord.spellID),
        family = family.family,
        targetGUID = eventRecord.targetGUID,
        castKind = eventRecord.castKind,
        queueEventCode = eventRecord.queueEventCode,
        amount = tonumber(eventRecord.amount),
        hitInfo = tonumber(eventRecord.hitInfo),
        victimState = tonumber(eventRecord.victimState),
        attribution = "server_observed_interval_lower_confidence",
    }
    table.insert(actual.serverObservedActions, observedAction)
    actual.observed = true
    actual.serverObserved = true
    actual.attribution = "server_observed_interval_lower_confidence"
    if actual.sourceKind == "brain_cat2" then
        actual.sourceKind = "brain_cat2_and_server_observed_interval"
    elseif actual.sourceKind == "expert_trace" then
        actual.sourceKind = "expert_trace_and_server_observed_interval"
    else
        actual.sourceKind = "server_observed_interval"
        actual.proposalAvailable = false
        actual.proposal = CopyProposal(nil)
    end
    if eventName == "SPELL_GO_SELF" then
        actual.executed = true
    end

    if not extendExisting then
        record.observedActualOutcome = BuildObservedOutcome(record.state, {}, true)
        outcome = record.observedActualOutcome
        outcome.actions = {}
    end
    outcome.status = "pending"
    outcome.endReason = nil
    outcome.actionAttribution = "server_observed_interval_lower_confidence"
    local outcomeAction = {
        api = "server_observed_interval",
        family = family.family,
        expectedSpellIds = CopyNumbers(family.ids),
        status = "pending",
        queueEventCount = 0,
        queuePopCount = 0,
        serverGoCount = 0,
        resultCount = 0,
        missCount = 0,
        failedCount = 0,
        damage = 0,
    }
    table.insert(outcome.actions, outcomeAction)
    UpdateOutcomeFromEvent(record, outcomeAction, eventName, eventRecord)
    UpdateShadowSampleFromEvent(record, outcomeAction, eventName, eventRecord)
    return true
end

local function FindMatchingOutcomeAction(entries, eventName, eventRecord, eventTime)
    local matchedRecord = nil
    local matchedAction = nil
    local matchCount = 0
    local recordIndex = table.getn(entries)
    while recordIndex >= 1 do
        local record = entries[recordIndex]
        local outcome = type(record) == "table" and record.observedActualOutcome
        local age = eventTime - (tonumber(record and record.capturedAt) or eventTime)
        if type(outcome) == "table" and record.runtimeSessionId == runtimeSessionId
            and (outcome.endReason == nil
                or outcome.endReason == "telemetry_unavailable")
            and age >= 0 then
            if age > brain.ObservedOutcomeWindowSeconds then
                ClosePendingOutcome(record, "window_expired")
            else
                local actionIndex = table.getn(outcome.actions)
                while actionIndex >= 1 do
                    local action = outcome.actions[actionIndex]
                    if SpellIdMatches(action.expectedSpellIds, eventRecord.spellID)
                        and ActionAcceptsEvent(action, eventName, eventRecord)
                        and OutcomeTargetMatches(record, action, eventName, eventRecord) then
                        matchedRecord = record
                        matchedAction = action
                        matchCount = matchCount + 1
                    end
                    actionIndex = actionIndex - 1
                end
            end
        end
        recordIndex = recordIndex - 1
    end
    if matchCount == 1 then
        return matchedRecord, matchedAction, false
    end
    return nil, nil, matchCount > 1
end

function brain.ObserveCalibrationRecord(eventRecord)
    if type(eventRecord) ~= "table" then
        return nil
    end
    local eventName = eventRecord.event
    if eventName ~= "SPELL_CAST_EVENT"
        and eventName ~= "SPELL_QUEUE_EVENT" and eventName ~= "SPELL_GO_SELF"
        and eventName ~= "SPELL_FAILED_SELF"
        and eventName ~= "SPELL_DAMAGE_EVENT_SELF"
        and eventName ~= "SPELL_MISS_SELF"
        and eventName ~= "UNIT_CASTEVENT"
        and eventName ~= "AUTO_ATTACK_SELF" then
        return nil
    end

    local database = EnsureLogDatabase()
    local entries = database.entries
    eventRecord.causalOrdinal = tonumber(eventRecord.causalOrdinal)
        or brain.AllocateCausalOrdinal()
    local eventTime = tonumber(eventRecord.time) or 0
    local latestIndex = table.getn(entries)
    local intervalRecord = nil
    while latestIndex >= 1 do
        local latest = entries[latestIndex]
        local age = eventTime - (tonumber(latest and latest.capturedAt) or eventTime)
        local sample = type(latest) == "table" and latest.shadowSample or nil
        local canEstablish = type(sample) ~= "table" or sample.status == "pending"
        if type(latest) == "table" and latest.runtimeSessionId == runtimeSessionId
            and canEstablish
            and age >= 0 and age <= brain.ObservedOutcomeWindowSeconds then
            eventRecord.intervalDecisionId = latest.decisionId
            intervalRecord = latest
            break
        end
        latestIndex = latestIndex - 1
    end

    local record, action = brain.FindCurrentSinkOutcomeAction(
        eventName,
        eventRecord
    )
    if type(record) == "table" and type(action) == "table" then
        if eventName == "SPELL_CAST_EVENT" then
            brain.ApplyRejectedOnSwingSupersession(entries, action, eventRecord)
        elseif eventName == "SPELL_QUEUE_EVENT" then
            brain.ApplyDirectQueueSupersession(
                entries,
                record,
                action,
                eventRecord
            )
        end
        UpdateOutcomeFromEvent(record, action, eventName, eventRecord)
        UpdateShadowSampleFromEvent(record, action, eventName, eventRecord)
        return record.decisionId
    end
    if eventName == "SPELL_CAST_EVENT"
        or (eventName == "SPELL_QUEUE_EVENT"
            and brain.QueueCodeIsQueued(eventRecord.queueEventCode)) then
        local expertTrace = BrainOfCat.ExpertTrace
        local currentSink = type(expertTrace) == "table"
            and type(expertTrace.GetCurrentSinkIntent) == "function"
            and expertTrace.GetCurrentSinkIntent() or nil
        if type(currentSink) == "table" then
            eventRecord.causalRejectedReason =
                "current_sink_not_supported_or_spell_mismatch"
            return nil
        end
    end

    local ambiguous = false
    record, action, ambiguous = FindMatchingOutcomeAction(
        entries,
        eventName,
        eventRecord,
        eventTime
    )
    if type(record) == "table" and type(action) == "table" then
        if eventName == "SPELL_QUEUE_EVENT"
            and brain.QueueCodeIsQueued(eventRecord.queueEventCode) then
            brain.ApplyDirectQueueSupersession(
                entries,
                record,
                action,
                eventRecord
            )
        end
        UpdateOutcomeFromEvent(record, action, eventName, eventRecord)
        UpdateShadowSampleFromEvent(record, action, eventName, eventRecord)
        return record.decisionId
    end
    if ambiguous then
        eventRecord.causalRejectedReason = "multiple_lifecycle_candidates"
        return nil
    end
    if type(intervalRecord) == "table" then
        local intervalAge = eventTime
            - (tonumber(intervalRecord.capturedAt) or eventTime)
        if intervalAge >= 0
            and intervalAge <= brain.ServerObservedFallbackWindowSeconds
            and EstablishServerObservedIntervalAction(
                intervalRecord,
                eventName,
                eventRecord
            ) then
            eventRecord.actionDecisionId = intervalRecord.decisionId
            return intervalRecord.decisionId
        end
    end
    return nil
end

function brain.CloseRuntimeSession(reason)
    ResetMeleeScan()
    local entries = EnsureLogDatabase().entries
    local recordIndex = 1
    local recordTotal = table.getn(entries)
    while recordIndex <= recordTotal do
        local record = entries[recordIndex]
        if type(record) == "table" and record.runtimeSessionId == runtimeSessionId then
            ClosePendingOutcome(record, reason or "session_closed")
        end
        recordIndex = recordIndex + 1
    end
end

function brain.GetLogEntries()
    return EnsureLogDatabase().entries
end

function brain.ClearLogEntries()
    EnsureLogDatabase().entries = {}
end
