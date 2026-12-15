-- BrainOfCat O2O PolicyBrain runtime.
-- Execution is reachable only through the registered Cat2 configuration card below.
-- Apart from one PLAYER_LOGIN data-compaction frame, this module creates no
-- timer or background casting path.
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

-- These aliases come from the Turtle calibration contracts.  They are used
-- only to associate an already submitted expert action with later telemetry;
-- they never select or execute an action.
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

local function ProbeMainHandSwingRemaining(inCombat)
    if not inCombat
        or type(Cat2) ~= "table"
        or type(Cat2.GetMainHandLeft) ~= "function"
        or type(Cat2.GetMainHandTime) ~= "function"
        or type(UnitAttackSpeed) ~= "function" then
        return nil, false
    end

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

    -- Cat2 initializes its private swing anchor to zero. A positive remainder,
    -- or an elapsed value close to the equipped weapon speed, proves that a
    -- real main-hand event has initialized it. Otherwise zero is ambiguous.
    if remaining > 0 or elapsed <= mainSpeed + 0.5 then
        return remaining, true
    end
    return nil, false
end

local function ProbeTargetLevel(targetExists)
    if not targetExists or type(UnitLevel) ~= "function" then
        return nil, false
    end
    local succeeded, rawLevel = pcall(UnitLevel, "target")
    local level = tonumber(rawLevel)
    if succeeded and level and level > 0 then
        return level, true
    end
    -- Vanilla reports skull/unknown target levels as a negative sentinel.
    return nil, false
end

local function ClassifyQueuedSwingAction(actionText, rawSpellId)
    local spellId = tonumber(rawSpellId)
    if spellId == 25286 or actionText == "英勇打击"
        or actionText == "Heroic Strike" then
        return "HEROIC_STRIKE"
    end
    if spellId == 20569 or actionText == "顺劈斩"
        or actionText == "Cleave" then
        return "CLEAVE"
    end
    if spellId == 45961 or actionText == "猛击"
        or actionText == "Slam" then
        return "UNKNOWN"
    end
    return nil
end

local function ProbeQueuedSwing()
    if type(GetActionText) ~= "function"
        or type(IsCurrentAction) ~= "function" then
        return "UNKNOWN", false
    end

    local sawHeroicStrike = false
    local sawCleave = false
    local currentQueue = nil
    local slot = 1
    while slot <= 172 do
        local textSucceeded, actionText, _, rawSpellId =
            pcall(GetActionText, slot)
        if not textSucceeded then
            return "UNKNOWN", false
        end
        local queueKind = ClassifyQueuedSwingAction(actionText, rawSpellId)
        if queueKind then
            if queueKind == "HEROIC_STRIKE" then
                sawHeroicStrike = true
            elseif queueKind == "CLEAVE" then
                sawCleave = true
            end

            local currentSucceeded, currentValue = pcall(IsCurrentAction, slot)
            if not currentSucceeded then
                return "UNKNOWN", false
            end
            local isCurrent = currentValue == true or currentValue == 1
            if isCurrent then
                if queueKind == "UNKNOWN"
                    or currentQueue and currentQueue ~= queueKind then
                    return "UNKNOWN", false
                end
                currentQueue = queueKind
            end
        end
        slot = slot + 1
    end

    if currentQueue then
        return currentQueue, true
    end
    -- KEEP means no next-swing replacement is active. Only claim it when both
    -- supported replacements are observable on the action bar; otherwise a
    -- queued spell could be invisible to this read-only probe.
    if sawHeroicStrike and sawCleave then
        return "KEEP", true
    end
    return "UNKNOWN", false
end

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

local function CopyState(state)
    state = type(state) == "table" and state or {}
    return {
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
end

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

-- ConfigurationRunner refreshes this context snapshot once before normal cards execute.
function brain.BuildState(context)
    local playerInformation = context and context.playerInformation or Cat2.PlayerInformation
    local basic = playerInformation and playerInformation.basic or {}
    local temporary = playerInformation and playerInformation.temporary or {}
    local nearbyEnemies = nil
    local nearbyEnemiesKnown = false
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
    local queuedSwing, queuedSwingKnown = ProbeQueuedSwing()
    local targetLevel, targetLevelKnown =
        ProbeTargetLevel(temporary.targetExists and true or false)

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

    if temporary.targetExists and Cat2.SuperWoW and type(Cat2.ScanNearbyEnemies) == "function" then
        local scannedEnemies = Cat2.ScanNearbyEnemies(7)
        if type(scannedEnemies) == "number" then
            nearbyEnemies = scannedEnemies
            nearbyEnemiesKnown = true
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
        local meleeOK, melee = pcall(
            UnitXP, "distanceBetween", "player", "target", "meleeAutoAttack")
        if meleeOK and type(melee) == "number" and melee >= 0 then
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
        classFile = basic.classFile,
        level = basic.level,
        inCombat = temporary.inCombat == true,
        health = temporary.health or 0,
        maximumHealth = temporary.maximumHealth or 0,
        percentHealth = temporary.percentHealth or 0,
        power = power,
        maximumPower = maximumPower,
        powerType = powerType,
        rage = rage,
        maximumRage = maximumRage,
        energy = energy,
        maximumEnergy = maximumEnergy,
        mana = mana,
        maximumMana = maximumMana,
        gcd = temporary.gcd or 0,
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
        targetAOEDistance = targetAOEDistance,
        targetContraAOERange = targetContraAOERange,
        targetBuffCount = CountTableEntries(temporary.targetBuff),
        nearbyEnemies = nearbyEnemies,
        nearbyEnemiesKnown = nearbyEnemiesKnown,
    }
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

function brain.Propose(policyId, state, context)
    local resolver = brain.Policies[policyId]
    if type(resolver) ~= "function" then
        return nil, "BrainOfCat policy is not registered: " .. tostring(policyId)
    end

    local succeeded, rawProposal = pcall(resolver, state, context)
    if not succeeded then
        return nil, tostring(rawProposal)
    end
    if type(rawProposal) ~= "table" then
        return nil, "BrainOfCat policy returned no proposal: " .. tostring(policyId)
    end

    return {
        policyId = policyId,
        policyKind = rawProposal.policyKind,
        off_gcd = CopyActionIds(rawProposal.off_gcd),
        queue = CopyActionIds(rawProposal.queue),
        gcd = CopyActionIds(rawProposal.gcd),
    }, nil
end

local function ExecuteStage(context, stage, cardIds, attempts)
    if type(cardIds) ~= "table" then
        return false, nil
    end
    local actionIndex = 1
    local actionTotal = table.getn(cardIds)
    while actionIndex <= actionTotal do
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
            local succeeded, stoppedOrError = pcall(Cat2.ExecuteCardById, cardId, context)
            if not succeeded then
                attempt.error = string.sub(tostring(stoppedOrError), 1, 300)
                return false, attempt.error
            end
            attempt.stopped = stoppedOrError == true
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
local function BeginSinkCapture(decisionId)
    local capture = {
        decisionId = decisionId,
        nextSequence = 1,
        actions = {},
        bindings = {},
    }

    if type(CastSpellByName) == "function" then
        local original = CastSpellByName
        local wrapper = function(spellName, onSelf)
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
    if type(SpellStopCasting) == "function" then
        local original = SpellStopCasting
        local wrapper = function()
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
function brain.ExecuteProposal(context, proposal, decisionId)
    local attempts = {}
    local capture = BeginSinkCapture(decisionId)
    local stopped, executionError =
        ExecuteStage(context, "off_gcd", proposal.off_gcd, attempts)
    if not stopped and not executionError then
        stopped, executionError = ExecuteStage(context, "queue", proposal.queue, attempts)
    end
    if not stopped and not executionError then
        stopped, executionError = ExecuteStage(context, "gcd", proposal.gcd, attempts)
    end
    local sinkActions = EndSinkCapture(capture)
    return stopped, attempts, executionError, sinkActions
end

function brain.PrepareInactiveFuryShadow(state, context)
    if type(state) ~= "table" or state.classFile ~= "WARRIOR" then
        return nil, "inactive Fury shadow is Warrior-only"
    end
    return brain.Propose(brain.InactiveFuryShadowPolicyId, state, context)
end

local function IsPendingTargetShadowSample(record)
    local candidate = type(record) == "table" and record.candidateShadow or nil
    local sample = type(record) == "table" and record.shadowSample or nil
    local actual = type(record) == "table" and record.expertActual or nil
    return type(record) == "table" and record.mode == "shadow"
        and type(candidate) == "table"
        and candidate.requestedPolicyId == brain.InactiveFuryShadowPolicyId
        and candidate.policyId == brain.InactiveFuryShadowPolicyId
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
    if not IsPendingTargetShadowSample(previous)
        or previous.runtimeSessionId ~= record.runtimeSessionId then
        return
    end
    record.shadowSample.coalescedMacroEvaluations =
        (tonumber(previous.shadowSample.coalescedMacroEvaluations) or 1) + 1
    table.remove(entries, latestIndex)
end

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
            requestedPolicyId = brain.InactiveFuryShadowPolicyId,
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

    CoalesceLatestPendingShadowPress(database.entries, record)
    while table.getn(database.entries) >= brain.MaxLogEntries do
        table.remove(database.entries, 1)
    end
    table.insert(database.entries, record)
    return record
end

local function FindDecision(decisionId)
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
        outcome.endReason = outcome.telemetry.available and nil
            or "telemetry_unavailable"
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
        and sample.materialized ~= true and allTerminal then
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
        if action.family == "bloodrage"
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
    if type(sample) ~= "table" or sample.materialized == true
        or sample.status == "ineligible" or sample.status == "expired"
        or sample.status == "failed" then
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
    record.expertTraceFinalizedAt = type(GetTime) == "function" and GetTime() or 0
    brain.RefreshObservedOutcomeStatus(record)
    local outcome = record.observedActualOutcome
    local sample = record.shadowSample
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
