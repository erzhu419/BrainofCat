-- Opt-in black-box tracing for the actual Cat, Cat2, and Contra entry points.
-- This module never calls an expert on its own. It only observes calls made by
-- the operator while tracing is enabled, then forwards them to the saved code.
local trace = {}
BrainOfCat.ExpertTrace = trace

trace.enabled = false
trace.MaxEntries = 2000
trace.currentEntry = nil
trace.currentSinkAction = nil
trace.entryBindings = {}
trace.sinkBindings = {}
trace.policyBindings = {}
trace.entryWrappedCount = 0
trace.sinkWrappedCount = 0
trace.policyWrappedCount = 0
trace.cat2Binding = nil
trace.contraSlashWasPresent = false
trace.contraSlashOriginal = nil

local contraFuryPolicyNames = {
    "Contra_SSKBZ_A",
    "Contra_SSKBZ_B",
    "Contra_SSKBZ_C",
    "Contra_SSKBZ_D",
    "Contra_SSKBZ_E",
    "Contra_SCKBZ_A",
    "Contra_SCKBZ_B",
    "Contra_SCKBZ_C",
    "Contra_SCKBZ_D",
    "Contra_SCKBZ_E",
}

local function PrintMessage(message)
    DEFAULT_CHAT_FRAME:AddMessage("|cff6bc7e0BrainOfCat ExpertTrace:|r " .. message)
end

local function EnsureTraceDatabase()
    if type(BrainOfCatCharacterDB) ~= "table" then
        BrainOfCatCharacterDB = {}
    end
    BrainOfCatCharacterDB.schemaVersion = 1
    if type(BrainOfCatCharacterDB.expertTraces) ~= "table" then
        BrainOfCatCharacterDB.expertTraces = {
            schemaVersion = 1,
            entries = {},
            count = 0,
            nextIndex = 1,
            nextSequence = 1,
        }
    end

    local database = BrainOfCatCharacterDB.expertTraces
    database.schemaVersion = 1
    database.maxEntries = trace.MaxEntries
    if type(database.entries) ~= "table" then
        database.entries = {}
    end
    database.count = tonumber(database.count) or 0
    database.nextIndex = tonumber(database.nextIndex) or 1
    database.nextSequence = tonumber(database.nextSequence) or 1
    return database
end

local function AppendTrace(record)
    local database = EnsureTraceDatabase()
    local writeIndex = database.nextIndex
    record.sequence = database.nextSequence
    database.entries[writeIndex] = record

    writeIndex = writeIndex + 1
    if writeIndex > trace.MaxEntries then
        writeIndex = 1
    end
    database.nextIndex = writeIndex
    database.nextSequence = database.nextSequence + 1
    if database.count < trace.MaxEntries then
        database.count = database.count + 1
    end
end

local function CaptureState()
    local context = Cat2.CurrentExecutionContext
    if type(context) ~= "table" then
        if type(Cat2.RefreshPlayerTemporaryInformation) == "function" then
            Cat2.RefreshPlayerTemporaryInformation()
        end
        context = { playerInformation = Cat2.PlayerInformation }
    end
    return BrainOfCat.PolicyBrain.BuildState(context)
end

local function BeginEntry(expertName, entryName, request)
    local previousEntry = trace.currentEntry
    local stateCaptured, stateOrError = pcall(CaptureState)
    local record = {
        time = GetTime(),
        expert = expertName,
        entry = entryName,
        request = request,
        state = {},
        actions = {},
        nextActionSequence = 1,
    }
    if stateCaptured then
        record.state = stateOrError
        if record.state.classFile == "WARRIOR" then
            local brain = BrainOfCat.PolicyBrain
            local decisionId, sessionId = brain.AllocateDecisionId()
            local candidateProposal, candidateError =
                brain.PrepareInactiveFuryShadow(record.state, nil)
            record.shadowReservation = {
                decisionId = decisionId,
                runtimeSessionId = sessionId,
                candidateProposal = candidateProposal,
                candidateError = candidateError,
            }
        end
    else
        record.stateError = string.sub(tostring(stateOrError), 1, 300)
    end
    if expertName == "Contra" and record.state.classFile == "WARRIOR" then
        record.policyFamily = "warrior_fury"
        record.policyEntered = false
    end
    trace.currentEntry = record
    return record, previousEntry
end

local function FinishEntry(record, previousEntry, errorMessage)
    trace.currentEntry = previousEntry
    local reservation = record.shadowReservation
    record.shadowReservation = nil
    if type(record.childDecisionId) == "string" and record.decisionId == nil then
        record.decisionId = record.childDecisionId
    end
    record.childDecisionId = nil
    record.nextActionSequence = nil
    if errorMessage ~= nil then
        record.errored = true
        record.error = string.sub(tostring(errorMessage), 1, 300)
    else
        record.completed = true
    end
    AppendTrace(record)

    local brain = BrainOfCat.PolicyBrain
    if type(record.decisionId) == "string" and record.decisionId ~= "" then
        brain.AttachExpertTrace(record.decisionId, record)
    elseif record.state.classFile == "WARRIOR"
        and (record.expert ~= "Contra" or record.policyEntered == true) then
        brain.RecordExternalExpertDecision(record, reservation)
    end
    if type(record.decisionId) == "string" then
        -- A parent with its own decision cannot finalize this child's ID.
        if previousEntry and (not previousEntry.decisionId or previousEntry.decisionId == record.decisionId) then
            previousEntry.childDecisionId = record.decisionId
        elseif type(brain.FinalizeExternalExpertDecision) == "function" then
            brain.FinalizeExternalExpertDecision(record.decisionId)
        end
    end
end

local function RecordAction(apiName, arguments, channel)
    local record = trace.currentEntry
    if not trace.enabled or type(record) ~= "table" then
        return
    end
    local action = {
        seq = record.nextActionSequence,
        api = apiName,
        args = arguments,
        channel = channel,
        issuedAt = GetTime(),
    }
    local brain = BrainOfCat.PolicyBrain
    if type(brain) == "table"
        and type(brain.AllocateCausalOrdinal) == "function" then
        action.issuedOrdinal = brain.AllocateCausalOrdinal()
    end
    if type(record.childDecisionId) == "string" and record.decisionId == nil then
        record.decisionId = record.childDecisionId
    end
    if type(record.decisionId) == "string" then
        action.decisionId = record.decisionId
    elseif type(record.shadowReservation) == "table" then
        action.decisionId = record.shadowReservation.decisionId
    end
    table.insert(record.actions, action)
    record.nextActionSequence = record.nextActionSequence + 1
    if type(brain) == "table"
        and type(brain.AttachExternalExpertSinkIntent) == "function" then
        local attached = brain.AttachExternalExpertSinkIntent(
            record,
            record.shadowReservation,
            action
        )
        if type(attached) == "table" then
            record.decisionId = attached.decisionId
            action.decisionId = attached.decisionId
        end
    end
    return action
end

function trace.GetCurrentSinkIntent()
    if trace.enabled ~= true then
        return nil
    end
    return trace.currentSinkAction
end

local function FinishSinkCall(action, previousSink, succeeded, result)
    trace.currentSinkAction = previousSink
    local brain = BrainOfCat.PolicyBrain
    local callError = nil
    if not succeeded then
        callError = result
    end
    if type(action) == "table" and type(brain) == "table"
        and type(brain.FinalizeExternalExpertSinkIntent) == "function" then
        brain.FinalizeExternalExpertSinkIntent(
            action.decisionId,
            action.seq,
            callError,
            action.generation
        )
    end
    if not succeeded then
        error(result)
    end
    return result
end

function trace.GetCurrentDecisionId()
    local record = trace.currentEntry
    if not trace.enabled or type(record) ~= "table"
        or type(record.shadowReservation) ~= "table" then
        return nil, nil
    end
    return record.shadowReservation.decisionId,
        record.shadowReservation.runtimeSessionId
end

function trace.LinkCurrentDecision(decisionId)
    local record = trace.currentEntry
    if not trace.enabled or type(record) ~= "table"
        or type(decisionId) ~= "string" or decisionId == "" then
        return false
    end
    record.decisionId = decisionId
    local actionIndex = 1
    local actionTotal = table.getn(record.actions)
    while actionIndex <= actionTotal do
        record.actions[actionIndex].decisionId = decisionId
        actionIndex = actionIndex + 1
    end
    return true
end

local function Arguments0()
    return {}
end

local function Arguments1(first)
    local arguments = {}
    if first ~= nil then
        arguments.arg1 = first
    end
    return arguments
end

local function Arguments2(first, second)
    local arguments = Arguments1(first)
    if second ~= nil then
        arguments.arg2 = second
    end
    return arguments
end

-- The three legacy expert functions and Contra handler have one supported
-- input and no return values in the loaded source. Their fixed wrapper avoids
-- claiming transparent support for arbitrary Lua varargs.
local function InstallVoidEntry(globalName, expertName)
    local original = _G[globalName]
    if type(original) ~= "function" then
        return false
    end

    local wrapper = function(first)
        local record, previousEntry = BeginEntry(
            expertName,
            globalName,
            Arguments1(first)
        )
        local succeeded, result = pcall(original, first)
        if succeeded then
            FinishEntry(record, previousEntry, nil)
        else
            FinishEntry(record, previousEntry, result)
            error(result)
        end
    end

    trace.entryBindings[globalName] = {
        original = original,
        wrapper = wrapper,
    }
    _G[globalName] = wrapper
    trace.entryWrappedCount = trace.entryWrappedCount + 1
    return true
end

-- Cat2.ExecuteConfiguration has one input and exactly five documented returns.
-- A true return is execution control information only; it is not cast success.
local function InstallCat2Entry()
    if type(Cat2.ExecuteConfiguration) ~= "function" then
        return false
    end

    local original = Cat2.ExecuteConfiguration
    local wrapper = function(configurationName)
        local record, previousEntry = BeginEntry(
            "Cat2",
            "Cat2.ExecuteConfiguration",
            Arguments1(configurationName)
        )
        local succeeded, found, executedTotal, failedTotal, stopped, failedNames = pcall(
            original,
            configurationName
        )
        if not succeeded then
            FinishEntry(record, previousEntry, found)
            error(found)
        end

        record.returned = found == true
        record.stopped = stopped == true
        record.executedTotal = executedTotal
        record.failedTotal = failedTotal
        FinishEntry(record, previousEntry, nil)
        return found, executedTotal, failedTotal, stopped, failedNames
    end

    trace.cat2Binding = {
        original = original,
        wrapper = wrapper,
    }
    Cat2.ExecuteConfiguration = wrapper
    trace.entryWrappedCount = trace.entryWrappedCount + 1
    return true
end

local function SaveSinkBinding(apiName, original, wrapper)
    trace.sinkBindings[apiName] = {
        original = original,
        wrapper = wrapper,
    }
    _G[apiName] = wrapper
    trace.sinkWrappedCount = trace.sinkWrappedCount + 1
end

local function InstallCastSpellByName()
    local original = CastSpellByName
    if type(original) ~= "function" then
        return
    end
    local wrapper = function(spellName, onSelf)
        local action = RecordAction(
            "CastSpellByName",
            Arguments2(spellName, onSelf),
            "cast"
        )
        local previousSink = trace.currentSinkAction
        trace.currentSinkAction = action
        local succeeded, result = pcall(original, spellName, onSelf)
        return FinishSinkCall(action, previousSink, succeeded, result)
    end
    SaveSinkBinding("CastSpellByName", original, wrapper)
end

local function InstallQueueSpellByName()
    local original = QueueSpellByName
    if type(original) ~= "function" then
        return
    end
    local wrapper = function(spellName)
        local action = RecordAction(
            "QueueSpellByName",
            Arguments1(spellName),
            "queue"
        )
        local previousSink = trace.currentSinkAction
        trace.currentSinkAction = action
        local succeeded, result = pcall(original, spellName)
        return FinishSinkCall(action, previousSink, succeeded, result)
    end
    SaveSinkBinding("QueueSpellByName", original, wrapper)
end

local function InstallUseInventoryItem()
    local original = UseInventoryItem
    if type(original) ~= "function" then
        return
    end
    local wrapper = function(slot)
        local action = RecordAction(
            "UseInventoryItem",
            Arguments1(slot),
            "inventory"
        )
        local previousSink = trace.currentSinkAction
        trace.currentSinkAction = action
        local succeeded, result = pcall(original, slot)
        return FinishSinkCall(action, previousSink, succeeded, result)
    end
    SaveSinkBinding("UseInventoryItem", original, wrapper)
end

local function InstallUseContainerItem()
    local original = UseContainerItem
    if type(original) ~= "function" then
        return
    end
    local wrapper = function(bag, slot)
        local action = RecordAction(
            "UseContainerItem",
            Arguments2(bag, slot),
            "container"
        )
        local previousSink = trace.currentSinkAction
        trace.currentSinkAction = action
        local succeeded, result = pcall(original, bag, slot)
        return FinishSinkCall(action, previousSink, succeeded, result)
    end
    SaveSinkBinding("UseContainerItem", original, wrapper)
end

local function InstallUseAction()
    local original = UseAction
    if type(original) ~= "function" then
        return
    end
    local wrapper = function(slot)
        local action = RecordAction("UseAction", Arguments1(slot), "action")
        local previousSink = trace.currentSinkAction
        trace.currentSinkAction = action
        local succeeded, result = pcall(original, slot)
        return FinishSinkCall(action, previousSink, succeeded, result)
    end
    SaveSinkBinding("UseAction", original, wrapper)
end

local function InstallCastShapeshiftForm()
    local original = CastShapeshiftForm
    if type(original) ~= "function" then
        return
    end
    local wrapper = function(formIndex)
        local action = RecordAction(
            "CastShapeshiftForm",
            Arguments1(formIndex),
            "form"
        )
        local previousSink = trace.currentSinkAction
        trace.currentSinkAction = action
        local succeeded, result = pcall(original, formIndex)
        return FinishSinkCall(action, previousSink, succeeded, result)
    end
    SaveSinkBinding("CastShapeshiftForm", original, wrapper)
end

local function InstallSpellStopCasting()
    local original = SpellStopCasting
    if type(original) ~= "function" then
        return
    end
    local wrapper = function()
        local action = RecordAction(
            "SpellStopCasting",
            Arguments0(),
            "casting_control"
        )
        local previousSink = trace.currentSinkAction
        trace.currentSinkAction = action
        local succeeded, result = pcall(original)
        return FinishSinkCall(action, previousSink, succeeded, result)
    end
    SaveSinkBinding("SpellStopCasting", original, wrapper)
end

local function InstallTargetUnit()
    local original = TargetUnit
    if type(original) ~= "function" then
        return
    end
    local wrapper = function(unit)
        local action = RecordAction("TargetUnit", Arguments1(unit), "target")
        local previousSink = trace.currentSinkAction
        trace.currentSinkAction = action
        local succeeded, result = pcall(original, unit)
        return FinishSinkCall(action, previousSink, succeeded, result)
    end
    SaveSinkBinding("TargetUnit", original, wrapper)
end

local function InstallSpellTargetUnit()
    local original = SpellTargetUnit
    if type(original) ~= "function" then
        return
    end
    local wrapper = function(unit)
        local action = RecordAction(
            "SpellTargetUnit",
            Arguments1(unit),
            "spell_target"
        )
        local previousSink = trace.currentSinkAction
        trace.currentSinkAction = action
        local succeeded, result = pcall(original, unit)
        return FinishSinkCall(action, previousSink, succeeded, result)
    end
    SaveSinkBinding("SpellTargetUnit", original, wrapper)
end

local function InstallClearTarget()
    local original = ClearTarget
    if type(original) ~= "function" then
        return
    end
    local wrapper = function()
        local action = RecordAction("ClearTarget", Arguments0(), "target")
        local previousSink = trace.currentSinkAction
        trace.currentSinkAction = action
        local succeeded, result = pcall(original)
        return FinishSinkCall(action, previousSink, succeeded, result)
    end
    SaveSinkBinding("ClearTarget", original, wrapper)
end

-- Contra passes "target" in some reachable paths while Cat2 calls with no
-- value, so the fixed one-argument form preserves both observed uses.
local function InstallAttackTarget()
    local original = AttackTarget
    if type(original) ~= "function" then
        return
    end
    local wrapper = function(unit)
        local action = RecordAction("AttackTarget", Arguments1(unit), "attack")
        local previousSink = trace.currentSinkAction
        trace.currentSinkAction = action
        local succeeded, result = pcall(original, unit)
        return FinishSinkCall(action, previousSink, succeeded, result)
    end
    SaveSinkBinding("AttackTarget", original, wrapper)
end

local function InstallSinks()
    InstallCastSpellByName()
    InstallQueueSpellByName()
    InstallUseInventoryItem()
    InstallUseContainerItem()
    InstallUseAction()
    InstallCastShapeshiftForm()
    InstallSpellStopCasting()
    InstallTargetUnit()
    InstallSpellTargetUnit()
    InstallClearTarget()
    InstallAttackTarget()
end

local function InstallEntries()
    InstallVoidEntry("MPCat", "Cat")
    InstallVoidEntry("MPFuryDPS", "Cat")
    InstallVoidEntry("MPEvilDPS", "Cat")
    InstallCat2Entry()

    trace.contraSlashWasPresent = false
    trace.contraSlashOriginal = nil
    local contraInstalled = InstallVoidEntry("Contra_MacroHandler", "Contra")
    if contraInstalled and type(SlashCmdList) == "table" then
        local binding = trace.entryBindings["Contra_MacroHandler"]
        if SlashCmdList["CONTRAMACRO"] ~= nil then
            trace.contraSlashWasPresent = true
            trace.contraSlashOriginal = SlashCmdList["CONTRAMACRO"]
        end
        -- The loaded Contra source binds this slash key to its global handler.
        -- Rebind only that exact relationship, then restore the saved value.
        if SlashCmdList["CONTRAMACRO"] == binding.original then
            SlashCmdList["CONTRAMACRO"] = binding.wrapper
        end
    end
end

-- The deployed Contra handler can return before it reaches a Fury rotation.
-- Mark the concrete two-hand and dual-wield Fury functions so a recorded
-- handler call is not mistaken for an expert decision when an access/profile
-- gate stopped it first.
local function CreateContraPolicyMarker(globalName, original)
    return function()
        local record = trace.currentEntry
        if trace.enabled and type(record) == "table" and record.expert == "Contra" then
            record.policyFamily = "warrior_fury"
            record.policyEntered = true
            record.policyFunction = globalName
        end
        return original()
    end
end

local function InstallContraPolicyMarkers()
    local policyIndex = 1
    local policyTotal = table.getn(contraFuryPolicyNames)
    while policyIndex <= policyTotal do
        local globalName = contraFuryPolicyNames[policyIndex]
        local original = _G[globalName]
        if type(original) == "function" then
            local wrapper = CreateContraPolicyMarker(globalName, original)
            trace.policyBindings[globalName] = {
                original = original,
                wrapper = wrapper,
            }
            _G[globalName] = wrapper
            trace.policyWrappedCount = trace.policyWrappedCount + 1
        end
        policyIndex = policyIndex + 1
    end
end

local function RestoreEntries()
    local entryName, binding
    for entryName, binding in pairs(trace.entryBindings) do
        _G[entryName] = binding.original
    end
    if trace.cat2Binding ~= nil then
        Cat2.ExecuteConfiguration = trace.cat2Binding.original
    end

    local contraBinding = trace.entryBindings["Contra_MacroHandler"]
    if contraBinding ~= nil and type(SlashCmdList) == "table" then
        if trace.contraSlashWasPresent then
            SlashCmdList["CONTRAMACRO"] = trace.contraSlashOriginal
        else
            SlashCmdList["CONTRAMACRO"] = nil
        end
    end
end

local function RestoreSinks()
    local apiName, binding
    for apiName, binding in pairs(trace.sinkBindings) do
        _G[apiName] = binding.original
    end
end


local function RestoreContraPolicyMarkers()
    local globalName, binding
    for globalName, binding in pairs(trace.policyBindings) do
        _G[globalName] = binding.original
    end
end

function trace.Start()
    if trace.enabled then
        PrintMessage("already running")
        return
    end

    trace.entryBindings = {}
    trace.sinkBindings = {}
    trace.policyBindings = {}
    trace.entryWrappedCount = 0
    trace.sinkWrappedCount = 0
    trace.policyWrappedCount = 0
    trace.cat2Binding = nil
    trace.currentEntry = nil
    trace.currentSinkAction = nil
    trace.enabled = true
    InstallSinks()
    InstallEntries()
    InstallContraPolicyMarkers()
    PrintMessage(
        "started; entries=" .. tostring(trace.entryWrappedCount)
        .. ", sinks=" .. tostring(trace.sinkWrappedCount)
        .. ", Contra Fury policies=" .. tostring(trace.policyWrappedCount)
    )
end

function trace.Stop()
    if not trace.enabled then
        PrintMessage("already stopped")
        return
    end

    RestoreContraPolicyMarkers()
    RestoreEntries()
    RestoreSinks()
    trace.enabled = false
    trace.currentEntry = nil
    trace.currentSinkAction = nil
    trace.entryBindings = {}
    trace.sinkBindings = {}
    trace.policyBindings = {}
    trace.cat2Binding = nil
    trace.entryWrappedCount = 0
    trace.sinkWrappedCount = 0
    trace.policyWrappedCount = 0
    trace.contraSlashWasPresent = false
    trace.contraSlashOriginal = nil
    PrintMessage("stopped; original entry, sink, and Contra policy functions restored")
end

function trace.Clear()
    local database = EnsureTraceDatabase()
    database.entries = {}
    database.count = 0
    database.nextIndex = 1
    database.nextSequence = 1
    PrintMessage("trace ring cleared")
end

function trace.Status()
    local database = EnsureTraceDatabase()
    local stateText = trace.enabled and "running" or "stopped"
    PrintMessage(
        stateText .. "; records=" .. tostring(database.count)
        .. " / " .. tostring(trace.MaxEntries)
        .. ", entries=" .. tostring(trace.entryWrappedCount)
        .. ", sinks=" .. tostring(trace.sinkWrappedCount)
        .. ", Contra Fury policies=" .. tostring(trace.policyWrappedCount)
    )
end

local function NormalizeCommand(message)
    local command = string.lower(message or "")
    while string.sub(command, 1, 1) == " " do
        command = string.sub(command, 2)
    end
    while string.sub(command, string.len(command), string.len(command)) == " " do
        command = string.sub(command, 1, string.len(command) - 1)
    end
    return command
end

SLASH_BRAINOFCATEXPERTTRACE1 = "/bocexpert"
SlashCmdList["BRAINOFCATEXPERTTRACE"] = function(message)
    local command = NormalizeCommand(message)
    if command == "start" then
        trace.Start()
    elseif command == "stop" then
        trace.Stop()
    elseif command == "status" then
        trace.Status()
    elseif command == "clear" then
        trace.Clear()
    else
        PrintMessage("usage: /bocexpert start | stop | status | clear")
    end
end
