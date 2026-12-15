-- Live, bounded diagnostics for TimerCalibrationCampaign.  This module only
-- observes/wraps exported timer functions; it never changes calibration gates
-- or issues gameplay actions.
local timerDebug = {}

BrainOfCat.TimerCalibrationDebug = timerDebug

timerDebug.Schema = "brainofcat_timer_live_debug/v1"
timerDebug.ExportName = "BrainOfCatTimerDebug"
timerDebug.TraceLimit = 256
timerDebug.ExportTraceLimit = 48
timerDebug.ErrorLimit = 32
timerDebug.ExportByteLimit = 96000
timerDebug.ExportInterval = 2.0
timerDebug.HeartbeatInterval = 1.0
timerDebug.InErrorHandler = false
timerDebug.WrappersInstalled = false
timerDebug.ErrorHandlerInstalled = false
timerDebug.LastExportAt = 0
timerDebug.PendingPublish = nil
timerDebug.HeartbeatElapsed = 0
timerDebug.LastCombatStatus = nil
timerDebug.LastEventTraceAt = {}

function timerDebug.Timer()
    return BrainOfCat and BrainOfCat.TimerCalibrationCampaign or nil
end

function timerDebug.State()
    local timer = timerDebug.Timer()
    if timer and type(timer.Database) == "function" then
        return timer.Database()
    end
    if type(BrainOfCatCharacterDB) ~= "table" then
        BrainOfCatCharacterDB = {}
    end
    if type(BrainOfCatCharacterDB.timerCalibrationCampaign) ~= "table" then
        BrainOfCatCharacterDB.timerCalibrationCampaign = {
            schemaVersion = 1,
            campaignId = "warrior_fury_timer_campaign_v1",
            status = "idle",
        }
    end
    return BrainOfCatCharacterDB.timerCalibrationCampaign
end

function timerDebug.EnsureStorage()
    local state = timerDebug.State()
    if type(state.debugTrace) ~= "table" then
        state.debugTrace = {}
    end
    if type(state.debugErrors) ~= "table" then
        state.debugErrors = {}
    end
    state.debugTraceSequence = tonumber(state.debugTraceSequence) or 0
    state.debugExportRevision = tonumber(state.debugExportRevision) or 0
    return state
end

function timerDebug.WallClock()
    if type(date) == "function" then
        local succeeded, value = pcall(date, "%Y-%m-%d %H:%M:%S")
        if succeeded and type(value) == "string" then
            return value
        end
    end
    return "MISSING_WALL_CLOCK"
end

function timerDebug.ServerClock()
    if type(GetGameTime) == "function" then
        local succeeded, hour, minute = pcall(GetGameTime)
        if succeeded then
            return {
                hour = tonumber(hour),
                minute = tonumber(minute),
            }
        end
    end
    return { status = "MISSING_API" }
end

function timerDebug.Truncate(value, maximum)
    local text = tostring(value or "")
    local limit = tonumber(maximum) or 512
    if string.len(text) <= limit then
        return text
    end
    return string.sub(text, 1, limit) .. "..."
end

function timerDebug.Ascii(value, maximum)
    local text = timerDebug.Truncate(value, maximum or 240)
    text = string.gsub(text, "[^A-Za-z0-9_.:%-]", "_")
    if text == "" then
        return "-"
    end
    return text
end

function timerDebug.JsonString(value)
    local text = tostring(value or "")
    text = string.gsub(text, "\\", "\\\\")
    text = string.gsub(text, '"', '\\"')
    text = string.gsub(text, "\n", "\\n")
    text = string.gsub(text, "\r", "\\r")
    text = string.gsub(text, "\t", "\\t")
    text = string.gsub(text, "[%c]", " ")
    return '"' .. text .. '"'
end

function timerDebug.JsonEncode(value, seen, depth)
    local valueType = type(value)
    if valueType == "nil" then
        return "null"
    elseif valueType == "boolean" then
        return value and "true" or "false"
    elseif valueType == "number" then
        if value ~= value or value == math.huge or value == -math.huge then
            return "null"
        end
        return tostring(value)
    elseif valueType == "string" then
        return timerDebug.JsonString(value)
    elseif valueType ~= "table" then
        return timerDebug.JsonString(tostring(value))
    end

    local active = seen or {}
    local level = tonumber(depth) or 0
    if active[value] then
        return timerDebug.JsonString("<cycle>")
    end
    if level >= 10 then
        return timerDebug.JsonString("<max-depth>")
    end
    active[value] = true

    local count = 0
    local maximum = 0
    local array = true
    for key in pairs(value) do
        count = count + 1
        if type(key) ~= "number" or key < 1
            or math.floor(key) ~= key then
            array = false
        elseif key > maximum then
            maximum = key
        end
    end
    if maximum ~= count then
        array = false
    end

    local pieces = {}
    if array then
        local index = 1
        while index <= maximum do
            table.insert(
                pieces,
                timerDebug.JsonEncode(value[index], active, level + 1)
            )
            index = index + 1
        end
        active[value] = nil
        return "[" .. table.concat(pieces, ",") .. "]"
    end

    local keys = {}
    for key in pairs(value) do
        if type(key) == "string" or type(key) == "number" then
            table.insert(keys, tostring(key))
        end
    end
    table.sort(keys)
    local keyIndex = 1
    while keyIndex <= table.getn(keys) do
        local key = keys[keyIndex]
        local rawValue = value[key]
        if rawValue == nil then
            rawValue = value[tonumber(key)]
        end
        table.insert(
            pieces,
            timerDebug.JsonString(key) .. ":"
                .. timerDebug.JsonEncode(rawValue, active, level + 1)
        )
        keyIndex = keyIndex + 1
    end
    active[value] = nil
    return "{" .. table.concat(pieces, ",") .. "}"
end

function timerDebug.Substep(state)
    if type(state) ~= "table" then
        return nil, nil
    end
    local timer = timerDebug.Timer()
    if not timer then
        return nil, nil
    end
    if state.stage == timer.StageSwing and type(state.stageB) == "table" then
        return state.stageB.substep, nil
    elseif state.stage == timer.StageHaste and type(state.stageC) == "table" then
        return state.stageC.substep, nil
    elseif state.stage == timer.StageQueue and type(state.stageD) == "table" then
        return state.stageD.substep, state.stageD.subtest
    elseif state.stage == timer.StageRestore
        and type(state.stageRestore) == "table" then
        return state.stageRestore.substep, nil
    elseif state.stage == timer.StageTimer then
        return state.attempt and "observe_timer_chain" or "timer_action_press", nil
    end
    return nil, nil
end

function timerDebug.TargetSnapshot()
    local exists, guid = UnitExists("target")
    local result = {
        exists = exists and true or false,
        guid = guid,
    }
    if result.exists then
        result.name = UnitName("target")
        if type(UnitCanAttack) == "function" then
            result.canAttack = UnitCanAttack("player", "target") and true or false
        end
        result.health = UnitHealth("target")
        result.maximumHealth = UnitHealthMax("target")
    end
    return result
end

function timerDebug.AttackSnapshot()
    local timer = timerDebug.Timer()
    if timer and type(timer.AttackSnapshot) == "function" then
        local succeeded, snapshot = pcall(timer.AttackSnapshot)
        if succeeded and type(snapshot) == "table" then
            return snapshot
        end
        return { status = "ERROR", error = tostring(snapshot) }
    end
    return { status = "MISSING_API" }
end

function timerDebug.AddWaiting(gate, condition, label)
    if condition then
        table.insert(gate.waitingFor, label)
    end
end

function timerDebug.TimerGate(state, snapshot)
    local timer = timerDebug.Timer()
    local descriptor, key = timer.CurrentSpellDescriptor(state)
    local progress = state.spells and state.spells[key] or {}
    local timerSnapshot = descriptor and timer.TimerSnapshot(descriptor) or nil
    local remaining = descriptor and timer.TimerRemaining(descriptor, timerSnapshot) or nil
    local attempt = state.attempt
    local baselineReady = descriptor and timer.TimerBaselineReady(
        descriptor, timerSnapshot, attempt
    ) or false
    local gate = {
        name = "timer_transition_chain",
        expected = {
            targetReady = true,
            minimumRage = descriptor and descriptor.rage or nil,
            timerAtOrBelow = timer.ZeroTolerance,
            clientCastSeen = true,
            startSeen = true,
            serverGoSeen = true,
            cooldownEventSeen = true,
            baselineReady = true,
            firstNonzeroSeen = true,
            retryRequired = descriptor and descriptor.retryRequired == true or false,
            retryWindowReady = descriptor
                and descriptor.retryRequired == true or false,
            retryRequested = descriptor and descriptor.retryRequired == true or false,
            retryFailureSeen = descriptor and descriptor.retryRequired == true or false,
            retryNoExtension = descriptor and descriptor.retryRequired == true or false,
            monotonicToZero = true,
        },
        observed = {
            spellKey = key,
            spellName = descriptor and descriptor.name or nil,
            completed = progress.completed,
            required = timer.RequiredChains,
            attempt = attempt and attempt.attempt or nil,
            timerRemaining = remaining,
            timerSnapshot = timerSnapshot,
            clientCastSeen = attempt and attempt.clientCastSeen == true or false,
            startSeen = attempt and attempt.startSeen == true or false,
            serverGoSeen = attempt and attempt.goSeen == true or false,
            cooldownEventSeen = attempt and attempt.cooldownEventSeen == true or false,
            baselineReady = baselineReady,
            firstNonzeroSeen = attempt and attempt.firstNonzeroAt ~= nil or false,
            retryRequired = attempt and attempt.retryRequired == true or false,
            retryWindowReady = attempt
                and attempt.retryWindowReady == true or false,
            retryRequested = attempt and attempt.retryRequested == true or false,
            retryFailureSeen = attempt and attempt.retryFailureSeen == true or false,
            retryNoExtension = attempt and attempt.retryNoExtension == true or false,
            monotonicToZero = attempt and attempt.monotonic == true or false,
        },
        waitingFor = {},
    }
    snapshot.spell = gate.observed.spellName
    snapshot.trial = (tonumber(progress.completed) or 0) + 1
    snapshot.timer = timerSnapshot
    if not attempt then
        timerDebug.AddWaiting(
            gate,
            not snapshot.target.exists or snapshot.target.canAttack == false,
            "attackable_target"
        )
        timerDebug.AddWaiting(
            gate,
            (tonumber(snapshot.rage) or 0) < (descriptor and descriptor.rage or 0),
            "minimum_rage"
        )
        timerDebug.AddWaiting(
            gate,
            remaining and remaining > timer.ZeroTolerance,
            "timer_zero"
        )
        if table.getn(gate.waitingFor) == 0 then
            table.insert(gate.waitingFor, "hardware_press_to_request_spell")
        end
    else
        timerDebug.AddWaiting(gate, not attempt.clientCastSeen, "SPELL_CAST_EVENT_success")
        timerDebug.AddWaiting(gate, not attempt.startSeen, "SPELL_START_SELF")
        timerDebug.AddWaiting(gate, not attempt.goSeen, "SPELL_GO_SELF")
        timerDebug.AddWaiting(gate, not attempt.cooldownEventSeen, "SPELL_UPDATE_COOLDOWN")
        if not attempt.firstNonzeroAt and not baselineReady then
            table.insert(gate.waitingFor, "stable_long_cooldown_baseline")
        elseif not attempt.firstNonzeroAt then
            table.insert(gate.waitingFor, "timer_first_nonzero")
        end
        if attempt.retryRequired and attempt.firstNonzeroAt
            and not attempt.retryWindowReady then
            table.insert(gate.waitingFor, "gcd_zero_for_cooldown_retry")
        elseif attempt.retryRequired and attempt.retryWindowReady
            and not attempt.retryRequested then
            table.insert(gate.waitingFor, "hardware_press_for_active_retry")
        elseif attempt.retryRequired and attempt.retryRequested then
            timerDebug.AddWaiting(gate, not attempt.retryFailureSeen, "retry_failure_event")
            timerDebug.AddWaiting(gate, not attempt.retryNoExtension, "retry_no_extension")
            timerDebug.AddWaiting(gate, remaining and remaining > timer.ZeroTolerance, "timer_zero")
        elseif attempt.firstNonzeroAt then
            timerDebug.AddWaiting(gate, remaining and remaining > timer.ZeroTolerance, "timer_zero")
        end
        if not attempt.goSeen then
            snapshot.deadline = (tonumber(attempt.requestAt) or GetTime()) + 2
        elseif not attempt.firstNonzeroAt then
            snapshot.deadline = (tonumber(attempt.goAt) or GetTime())
                + timer.FirstNonzeroTimeout
        elseif attempt.retryRequested and not attempt.retryNoExtension then
            snapshot.deadline = (tonumber(attempt.retryRequestedAt) or GetTime()) + 1
        end
    end
    snapshot.gate = gate
end

function timerDebug.SwingGate(state, snapshot)
    local timer = timerDebug.Timer()
    local stage = state.stageB or {}
    local mainID = timer.ItemID(timer.InventoryLink(16))
    local offID = timer.ItemID(timer.InventoryLink(17))
    local flurryVisible = timer.FindFlurry()
    local gate = {
        name = "dual_wield_intervals",
        expected = {
            mainHandItemID = timer.CalibrationMainHandItemID,
            offHandItemID = timer.CalibrationOffHandItemID,
            flurryActive = false,
            mainIntervals = timer.RequiredIntervals,
            offIntervals = timer.RequiredIntervals,
            postRestartMain = true,
            postRestartOff = true,
        },
        observed = {
            mainHandItemID = mainID,
            offHandItemID = offID,
            lockedMainSpeed = stage.lockedMainSpeed,
            lockedOffSpeed = stage.lockedOffSpeed,
            currentMainSpeed = snapshot.attack.mainHandSpeed,
            currentOffSpeed = snapshot.attack.offHandSpeed,
            flurryVisible = flurryVisible == true,
            flurryActive = stage.flurryActive == true,
            pauseReason = stage.pauseReason,
            collectionStarted = stage.collectionStarted == true,
            mainIntervals = stage.mainIntervals,
            offIntervals = stage.offIntervals,
            lastMainAnchor = stage.lastMainAnchor,
            lastOffAnchor = stage.lastOffAnchor,
            postRestartMain = stage.postRestartMain == true,
            postRestartOff = stage.postRestartOff == true,
        },
        waitingFor = {},
    }
    timerDebug.AddWaiting(gate, mainID ~= timer.CalibrationMainHandItemID, "calibration_main_hand")
    timerDebug.AddWaiting(gate, offID ~= timer.CalibrationOffHandItemID, "calibration_off_hand")
    timerDebug.AddWaiting(gate, flurryVisible or stage.flurryActive, "flurry_removed")
    if stage.lockedMainSpeed and snapshot.attack.mainHandSpeed
        and math.abs(stage.lockedMainSpeed - snapshot.attack.mainHandSpeed) > 0.02 then
        table.insert(gate.waitingFor, "baseline_main_hand_speed")
    end
    if stage.lockedOffSpeed and snapshot.attack.offHandSpeed
        and math.abs(stage.lockedOffSpeed - snapshot.attack.offHandSpeed) > 0.02 then
        table.insert(gate.waitingFor, "baseline_off_hand_speed")
    end
    if stage.substep == "collect" then
        timerDebug.AddWaiting(
            gate,
            not snapshot.target.exists or snapshot.target.canAttack == false,
            "attackable_target"
        )
        timerDebug.AddWaiting(gate, not stage.collectionStarted, "hardware_press_start_auto_attack")
        timerDebug.AddWaiting(gate, (tonumber(stage.mainIntervals) or 0) < timer.RequiredIntervals, "UNIT_CASTEVENT_6603_MAINHAND_intervals")
        timerDebug.AddWaiting(gate, (tonumber(stage.offIntervals) or 0) < timer.RequiredIntervals, "UNIT_CASTEVENT_6603_OFFHAND_intervals")
    elseif stage.substep == "stop_pending" then
        table.insert(gate.waitingFor, "hardware_press_stop_auto_attack")
    elseif stage.substep == "start_pending" then
        table.insert(gate.waitingFor, "hardware_press_restart_auto_attack")
    elseif stage.substep == "verify_restart" then
        timerDebug.AddWaiting(gate, not stage.postRestartMain, "post_restart_MAINHAND_anchor")
        timerDebug.AddWaiting(gate, not stage.postRestartOff, "post_restart_OFFHAND_anchor")
    end
    snapshot.gate = gate
end

function timerDebug.HasteGate(state, snapshot)
    local timer = timerDebug.Timer()
    local stage = state.stageC or {}
    local liveFlurry, _, liveSpellID, liveStacks = timer.FindFlurry()
    local restored, mainSpeed, offSpeed = timer.HasteSpeedsRestored(stage)
    local gate = {
        name = "flurry_haste_rescale",
        expected = {
            criticalWhiteSeen = true,
            flurryAddedSeen = true,
            flurryRemovedSeen = true,
            mainJoinedFlurry = true,
            mainLeftFlurry = true,
            offJoinedFlurry = true,
            offLeftFlurry = true,
            postRemovalMain = true,
            postRemovalOff = true,
            speedsRestored = true,
        },
        observed = {
            autoAttackConfirmed = stage.autoAttackConfirmed == true,
            criticalWhiteSeen = stage.criticalWhiteSeen == true,
            criticalWhiteSequence = stage.criticalWhiteSequence,
            flurryAddedSeen = stage.addedSeen == true,
            flurryAddedSequence = stage.addedSequence,
            flurryRemovedSeen = stage.removedSeen == true,
            flurryRemovedSequence = stage.removedSequence,
            liveFlurry = liveFlurry == true,
            liveFlurrySpellID = liveSpellID,
            liveFlurryStacks = liveStacks,
            mainJoinedFlurry = stage.mainJoinedFlurry == true,
            mainLeftFlurry = stage.mainLeftFlurry == true,
            offJoinedFlurry = stage.offJoinedFlurry == true,
            offLeftFlurry = stage.offLeftFlurry == true,
            mainBoundaryCount = stage.mainBoundaryCount,
            offBoundaryCount = stage.offBoundaryCount,
            postRemovalMain = stage.postRemovalMain == true,
            postRemovalOff = stage.postRemovalOff == true,
            baselineMainSpeed = stage.baselineMainSpeed,
            baselineOffSpeed = stage.baselineOffSpeed,
            currentMainSpeed = mainSpeed,
            currentOffSpeed = offSpeed,
            speedsRestored = restored == true,
            resyncDiscardCurrentFlurry = stage.resyncDiscardCurrentFlurry == true,
        },
        waitingFor = {},
    }
    timerDebug.AddWaiting(gate, not stage.autoAttackConfirmed, "hardware_press_confirm_auto_attack")
    timerDebug.AddWaiting(
        gate,
        not snapshot.target.exists or snapshot.target.canAttack == false,
        "attackable_target"
    )
    timerDebug.AddWaiting(gate, not stage.criticalWhiteSeen, "AUTO_ATTACK_SELF_critical")
    timerDebug.AddWaiting(gate, not stage.addedSeen, "BUFF_ADDED_SELF_flurry")
    timerDebug.AddWaiting(gate, not stage.mainJoinedFlurry, "MAINHAND_anchor_crossing_flurry_add")
    timerDebug.AddWaiting(gate, not stage.offJoinedFlurry, "OFFHAND_anchor_crossing_flurry_add")
    timerDebug.AddWaiting(gate, not stage.removedSeen, "BUFF_REMOVED_SELF_flurry_or_live_scan")
    timerDebug.AddWaiting(gate, not stage.mainLeftFlurry, "MAINHAND_anchor_crossing_flurry_remove")
    timerDebug.AddWaiting(gate, not stage.offLeftFlurry, "OFFHAND_anchor_crossing_flurry_remove")
    timerDebug.AddWaiting(gate, not stage.postRemovalMain, "post_removal_MAINHAND_anchor")
    timerDebug.AddWaiting(gate, not stage.postRemovalOff, "post_removal_OFFHAND_anchor")
    timerDebug.AddWaiting(gate, not restored, "baseline_attack_speeds_restored")
    snapshot.gate = gate
end

function timerDebug.QueueGate(state, snapshot)
    local timer = timerDebug.Timer()
    local stage = state.stageD or {}
    local remaining = snapshot.attack.mainHandRemaining
    local rageCost = timer.HeroicStrikeRageCost()
    local gate = {
        name = "heroic_strike_queue",
        expected = {
            minimumRage = rageCost,
            earlyMainHandRemaining = timer.QueueEarlyMinimum,
            queueAccepted = true,
            cancelActionSlotWasCurrent = true,
            cancelRequestPath = "ClearTarget_TargetUnit_same_guid",
            cancelClearTargetIssued = true,
            cancelTargetCleared = true,
            cancelTargetUnitIssued = true,
            cancelTargetRestored = true,
            boundedNoGoResult = true,
            nextMainHandWhite = true,
            offHandContinued = true,
        },
        observed = {
            subtest = stage.subtest,
            substep = stage.substep,
            rage = snapshot.rage,
            mainHandRemaining = remaining,
            cancelAttempt = stage.cancelAttempt,
            cancelQueueAccepted = stage.cancelQueueAccepted == true,
            cancelQueueAcceptedSequence = stage.cancelQueueAcceptedSequence,
            cancelSecondRequestSequence = stage.cancelSecondRequestSequence,
            cancelActionSlot = stage.cancelActionSlot,
            cancelActionSlotWasCurrent = stage.cancelActionSlotWasCurrent == true,
            cancelRequestPath = stage.cancelRequestPath,
            cancelTargetBeforeGUID = stage.cancelTargetBeforeGUID,
            cancelTargetAfterClearGUID = stage.cancelTargetAfterClearGUID,
            cancelTargetAfterRetargetGUID =
                stage.cancelTargetAfterRetargetGUID,
            cancelClearTargetIssued = stage.cancelClearTargetIssued == true,
            cancelTargetCleared = stage.cancelTargetCleared == true,
            cancelTargetUnitIssued = stage.cancelTargetUnitIssued == true,
            cancelTargetRestored = stage.cancelTargetRestored == true,
            cancelRestartAttackRequested =
                stage.cancelRestartAttackRequested == true,
            cancelNoGoWindowPassed = stage.cancelNoGoWindowPassed == true,
            cancelServerGoSeen = stage.cancelServerGoSeen == true,
            cancelResultSeen = stage.cancelResultSeen == true,
            cancelMainWhiteSeen = stage.cancelMainWhiteSeen == true,
            cancelMainWhiteSequence = stage.cancelMainWhiteSequence,
            cancelOffHandContinued = stage.cancelOffHandContinued == true,
            cancelOffHandSequence = stage.cancelOffHandSequence,
            lastCancelFailureReason = stage.lastCancelFailureReason,
            lastCancelTrial = stage.lastCancelTrial,
            targetSwitchStatus = stage.targetSwitchStatus,
            targetA = stage.targetA,
            targetB = stage.targetB,
            targetChangedSequence = stage.targetChangedSequence,
            targetGoTargetGUID = stage.targetGoTargetGUID,
            targetResultTargetGUID = stage.targetResultTargetGUID,
        },
        waitingFor = {},
    }
    if stage.substep == "cancel_queue_press" or stage.substep == "target_queue_press" then
        timerDebug.AddWaiting(
            gate,
            not snapshot.target.exists or snapshot.target.canAttack == false,
            "attackable_target"
        )
        timerDebug.AddWaiting(
            gate,
            (tonumber(snapshot.rage) or 0) < rageCost,
            "minimum_rage"
        )
        timerDebug.AddWaiting(gate, remaining == nil, "Cat2_main_hand_remaining")
        timerDebug.AddWaiting(gate, remaining and remaining < timer.QueueEarlyMinimum, "early_queue_window")
        if table.getn(gate.waitingFor) == 0 then
            table.insert(gate.waitingFor, "hardware_press_queue_heroic_strike")
        end
    elseif stage.substep == "cancel_wait_accept" then
        table.insert(gate.waitingFor, "SPELL_CAST_EVENT_success_castType_2")
        gate.expected.acceptanceTimeout = "DIAGNOSTIC_ONLY_3_SECONDS"
    elseif stage.substep == "cancel_second_press" then
        table.insert(
            gate.waitingFor,
            "hardware_press_ClearTarget_TargetUnit_same_guid"
        )
    elseif stage.substep == "cancel_observe" then
        timerDebug.AddWaiting(
            gate, not stage.cancelTargetCleared, "target_cleared"
        )
        timerDebug.AddWaiting(
            gate, not stage.cancelTargetRestored, "same_guid_retargeted"
        )
        timerDebug.AddWaiting(
            gate,
            not stage.cancelNoGoWindowPassed,
            "next_MAINHAND_6603_without_prior_HS_GO_or_result"
        )
        timerDebug.AddWaiting(gate, not stage.cancelMainWhiteSeen, "next_MAINHAND_white")
        timerDebug.AddWaiting(gate, not stage.cancelOffHandContinued, "OFFHAND_continues")
        snapshot.deadline = stage.cancelObservationTimeout or stage.cancelDeadline
    elseif stage.substep == "target_wait_accept" then
        table.insert(gate.waitingFor, "SPELL_CAST_EVENT_success_castType_2_on_target_A")
        gate.expected.acceptanceTimeout = "DIAGNOSTIC_ONLY_3_SECONDS"
    elseif stage.substep == "target_switch_press" then
        table.insert(gate.waitingFor, "hardware_press_TargetUnit_target_B")
    elseif stage.substep == "target_wait_change" then
        table.insert(gate.waitingFor, "PLAYER_TARGET_CHANGED_to_target_B")
        gate.expected.targetChangeTimeout = "DIAGNOSTIC_ONLY_3_SECONDS"
    elseif stage.substep == "target_wait_outcome" then
        table.insert(gate.waitingFor, "HS_GO_or_result_or_next_MAINHAND_white")
        snapshot.deadline = stage.targetOutcomeDeadline
    end
    snapshot.gate = gate
end

function timerDebug.RestoreGate(state, snapshot)
    local timer = timerDebug.Timer()
    local restore = state.stageRestore or {}
    local mainID = timer.ItemID(timer.InventoryLink(16))
    local offID = timer.ItemID(timer.InventoryLink(17))
    local gate = {
        name = "restore_original_loadout",
        expected = {
            mainHandItemID = state.originalMainHandItemID,
            offHandItemID = state.originalOffHandItemID,
            loadoutRestored = true,
        },
        observed = {
            substep = restore.substep,
            mainHandItemID = mainID,
            offHandItemID = offID,
            loadoutRestored = state.loadoutRestored == true,
        },
        waitingFor = {},
    }
    if restore.substep == "stop_attack" then
        table.insert(gate.waitingFor, "hardware_press_stop_auto_attack")
    else
        timerDebug.AddWaiting(gate, mainID ~= state.originalMainHandItemID, "restore_original_main_hand")
        timerDebug.AddWaiting(gate, offID ~= state.originalOffHandItemID, "restore_original_off_hand")
        if table.getn(gate.waitingFor) == 0 then
            table.insert(gate.waitingFor, "hardware_press_verify_restore")
        end
    end
    snapshot.gate = gate
end

function timerDebug.BuildSnapshot(reason)
    local timer = timerDebug.Timer()
    local state = timerDebug.EnsureStorage()
    local substep, subtest = timerDebug.Substep(state)
    local snapshot = {
        wallClock = timerDebug.WallClock(),
        serverClock = timerDebug.ServerClock(),
        getTime = GetTime(),
        campaignId = state.campaignId,
        campaignRunId = state.campaignRunId,
        campaignMode = state.campaignMode,
        sourceCampaignRunId = state.sourceCampaignRunId,
        runCounter = state.runCounter,
        startedAt = state.startedAt,
        status = state.status,
        stage = state.stage,
        substep = substep,
        subtest = subtest,
        reason = reason,
        rage = tonumber(UnitMana("player")) or 0,
        target = timerDebug.TargetSnapshot(),
        attack = timerDebug.AttackSnapshot(),
        lastEvent = state.debugLastEvent,
        lastMarker = state.debugLastMarker,
        lastPress = state.debugLastPress,
        lastChatReason = state.debugLastChatReason,
        ignoredEventCount = state.debugIgnoredEventCount,
    }
    if not timer then
        snapshot.gate = {
            name = "timer_module",
            expected = { loaded = true },
            observed = { loaded = false },
            waitingFor = { "TimerCalibrationCampaign_loaded" },
        }
    elseif state.stage == timer.StageTimer then
        timerDebug.TimerGate(state, snapshot)
    elseif state.stage == timer.StageSwing then
        timerDebug.SwingGate(state, snapshot)
    elseif state.stage == timer.StageHaste then
        timerDebug.HasteGate(state, snapshot)
    elseif state.stage == timer.StageQueue then
        timerDebug.QueueGate(state, snapshot)
    elseif state.stage == timer.StageRestore then
        timerDebug.RestoreGate(state, snapshot)
    else
        snapshot.gate = {
            name = "campaign_status",
            expected = { runningOrTerminal = true },
            observed = { status = state.status },
            waitingFor = state.status == "idle" and { "slash_boccal_timer" } or {},
        }
    end
    if snapshot.gate and not snapshot.reason
        and table.getn(snapshot.gate.waitingFor or {}) > 0 then
        snapshot.reason = snapshot.gate.waitingFor[1]
    end
    return snapshot
end

function timerDebug.MinimalSnapshot(reason)
    local state = timerDebug.State()
    local substep, subtest = timerDebug.Substep(state)
    return {
        wallClock = timerDebug.WallClock(),
        getTime = GetTime(),
        campaignId = state.campaignId,
        campaignRunId = state.campaignRunId,
        campaignMode = state.campaignMode,
        sourceCampaignRunId = state.sourceCampaignRunId,
        runCounter = state.runCounter,
        startedAt = state.startedAt,
        status = state.status,
        stage = state.stage,
        substep = substep,
        subtest = subtest,
        reason = reason,
    }
end

function timerDebug.SafeSnapshot(reason)
    local succeeded, snapshot = pcall(timerDebug.BuildSnapshot, reason)
    if succeeded and type(snapshot) == "table" then
        return snapshot
    end
    local minimal = timerDebug.MinimalSnapshot(reason)
    minimal.snapshotError = tostring(snapshot)
    return minimal
end

function timerDebug.AppendTrace(entry)
    local state = timerDebug.EnsureStorage()
    state.debugTraceSequence = state.debugTraceSequence + 1
    entry.sequence = state.debugTraceSequence
    if not entry.time then
        entry.time = GetTime()
    end
    if not entry.wallClock then
        entry.wallClock = timerDebug.WallClock()
    end
    table.insert(state.debugTrace, entry)
    while table.getn(state.debugTrace) > timerDebug.TraceLimit do
        table.remove(state.debugTrace, 1)
    end
    state.debugLastTrace = {
        sequence = entry.sequence,
        kind = entry.kind,
        name = entry.name,
        time = entry.time,
    }
    return entry
end

function timerDebug.RecordTrace(kind, name, reason, source, snapshot, includeSnapshot)
    local state = timerDebug.EnsureStorage()
    local currentSnapshot = snapshot or timerDebug.MinimalSnapshot(reason)
    local entry = {
        kind = kind,
        name = name,
        reason = reason,
        calibrationSequence = source and source.calibrationSequence or nil,
        source = source,
        status = currentSnapshot.status,
        stage = currentSnapshot.stage,
        substep = currentSnapshot.substep,
        subtest = currentSnapshot.subtest,
    }
    if snapshot and includeSnapshot ~= false then
        entry.snapshot = snapshot
    end
    timerDebug.AppendTrace(entry)
    local signature = tostring(currentSnapshot.status) .. "|"
        .. tostring(currentSnapshot.stage) .. "|"
        .. tostring(currentSnapshot.substep) .. "|"
        .. tostring(currentSnapshot.subtest)
    if state.debugStageSignature ~= signature then
        state.debugStageSignature = signature
        state.debugStageSince = GetTime()
        state.debugLastTimeoutAt = nil
    end
    return entry
end

function timerDebug.ObservedSource(eventName, record)
    local castSucceeded = nil
    if record then
        castSucceeded = record.castSucceeded
    end
    return {
        event = eventName,
        calibrationSequence = record and record.sequence or nil,
        eventTime = record and record.time or nil,
        spellID = record and record.spellID or nil,
        castKind = record and record.castKind or nil,
        castSucceeded = castSucceeded,
        castType = record and record.castType or nil,
        queueEventCode = record and record.queueEventCode or nil,
        targetGUID = record and record.targetGUID or nil,
        hitInfo = record and record.hitInfo or nil,
        amount = record and record.amount or nil,
    }
end

function timerDebug.FlurryRecordMatches(record)
    local timer = timerDebug.Timer()
    local spellID = tonumber(record and record.spellID)
    if not spellID then
        return true
    end
    return timer and timer.FlurrySpellIDs
        and timer.FlurrySpellIDs[spellID] == true
end

function timerDebug.AutoAttackRecordMatches(record)
    local spellID = tonumber(record and record.spellID)
    return spellID == nil or spellID == 6603
end

function timerDebug.IsRelevantObservedEvent(eventName, record, state)
    local timer = timerDebug.Timer()
    if not timer or not state or state.status ~= "running" then
        return false
    end
    if state.stage == timer.StageTimer then
        if eventName == "SPELL_UPDATE_COOLDOWN" then
            return true
        end
        if eventName ~= "SPELL_CAST_EVENT"
            and eventName ~= "SPELL_START_SELF"
            and eventName ~= "SPELL_GO_SELF"
            and eventName ~= "SPELL_FAILED_SELF" then
            return false
        end
        local descriptor = timer.CurrentSpellDescriptor(state)
        return descriptor ~= nil
            and timer.SpellMatches(descriptor, record and record.spellID)
    elseif state.stage == timer.StageSwing then
        if eventName == "UNIT_CASTEVENT" then
            return timerDebug.AutoAttackRecordMatches(record)
        end
        return (eventName == "BUFF_ADDED_SELF"
                or eventName == "BUFF_REMOVED_SELF")
            and timerDebug.FlurryRecordMatches(record)
    elseif state.stage == timer.StageHaste then
        if eventName == "AUTO_ATTACK_SELF" then
            return true
        elseif eventName == "UNIT_CASTEVENT" then
            return timerDebug.AutoAttackRecordMatches(record)
        end
        return (eventName == "BUFF_ADDED_SELF"
                or eventName == "BUFF_REMOVED_SELF")
            and timerDebug.FlurryRecordMatches(record)
    elseif state.stage == timer.StageQueue then
        if eventName == "AUTO_ATTACK_SELF"
            or eventName == "PLAYER_TARGET_CHANGED" then
            return true
        elseif eventName == "UNIT_CASTEVENT" then
            return timerDebug.AutoAttackRecordMatches(record)
        elseif eventName == "SPELL_CAST_EVENT"
            or eventName == "SPELL_QUEUE_EVENT"
            or eventName == "SPELL_FAILED_SELF"
            or eventName == "SPELL_GO_SELF"
            or eventName == "SPELL_DAMAGE_EVENT_SELF"
            or eventName == "SPELL_MISS_SELF" then
            return timer.HeroicStrikeMatches(record)
        end
    end
    return false
end

function timerDebug.ShouldTraceObservedEvent(eventName, state)
    if eventName ~= "SPELL_UPDATE_COOLDOWN" then
        return true
    end
    local key = tostring(state.stage) .. "|" .. tostring(eventName)
    local now = GetTime()
    local previous = tonumber(timerDebug.LastEventTraceAt[key]) or 0
    if now - previous < 0.25 then
        return false
    end
    timerDebug.LastEventTraceAt[key] = now
    return true
end

function timerDebug.IsNoisyMarker(eventName)
    return eventName == "CALIBRATION_TIMER_POLL"
        or eventName == "CALIBRATION_TIMER_EVENT_SNAPSHOT"
end

function timerDebug.CopyTail(values, maximum)
    local result = {}
    if type(values) ~= "table" then
        return result
    end
    local total = table.getn(values)
    local start = total - (tonumber(maximum) or total) + 1
    if start < 1 then
        start = 1
    end
    local index = start
    while index <= total do
        table.insert(result, values[index])
        index = index + 1
    end
    return result
end

function timerDebug.IsTerminal(state)
    local status = state and state.status
    return status == "awaiting_export_reload"
        or status == "exported_reload_seen"
        or status == "aborted"
end

function timerDebug.BuildDocument(reason, traceMaximum, suppliedSnapshot)
    local state = timerDebug.EnsureStorage()
    local snapshot = suppliedSnapshot or timerDebug.SafeSnapshot(reason)
    local trace = timerDebug.CopyTail(state.debugTrace, traceMaximum)
    local errors = timerDebug.CopyTail(state.debugErrors, 8)
    return {
        schema = timerDebug.Schema,
        schemaVersion = 1,
        revision = state.debugExportRevision,
        exportedAt = {
            getTime = GetTime(),
            wallClock = timerDebug.WallClock(),
            serverClock = timerDebug.ServerClock(),
        },
        reason = reason,
        campaignId = state.campaignId,
        campaignRunId = state.campaignRunId,
        campaignMode = state.campaignMode,
        sourceCampaignRunId = state.sourceCampaignRunId,
        runCounter = state.runCounter,
        startedAt = state.startedAt,
        status = state.status,
        terminal = timerDebug.IsTerminal(state),
        terminalEvent = state.debugTerminalEvent,
        stage = snapshot.stage,
        substep = snapshot.substep,
        subtest = snapshot.subtest,
        debugSequence = state.debugTraceSequence,
        calibrationSequence = state.debugLastCalibrationSequence,
        traceFirstSequence = trace[1] and trace[1].sequence or nil,
        traceLastSequence = trace[table.getn(trace)]
            and trace[table.getn(trace)].sequence or nil,
        snapshot = snapshot,
        combatLogging = state.debugCombatLogging or timerDebug.LastCombatStatus,
        readiness = state.debugReadiness,
        trace = trace,
        debugErrors = errors,
    }
end

function timerDebug.ExportNow(reason, force, suppliedSnapshot)
    local state = timerDebug.EnsureStorage()
    if type(ExportFile) ~= "function" then
        state.debugLastExportError = "ExportFile_missing"
        return false, state.debugLastExportError
    end
    local now = GetTime()
    if not force and now - (tonumber(timerDebug.LastExportAt) or 0)
        < timerDebug.ExportInterval then
        timerDebug.PendingPublish = reason or "pending"
        return true, "throttled"
    end
    state.debugExportRevision = state.debugExportRevision + 1
    local traceMaximum = timerDebug.ExportTraceLimit
    local document = timerDebug.BuildDocument(
        reason, traceMaximum, suppliedSnapshot
    )
    local payload = timerDebug.JsonEncode(document)
    if string.len(payload) > timerDebug.ExportByteLimit then
        document.trace = {}
        document.debugErrors = timerDebug.CopyTail(state.debugErrors, 2)
        document.truncatedForExportLimit = true
        payload = timerDebug.JsonEncode(document)
    end
    if string.len(payload) > timerDebug.ExportByteLimit then
        state.debugLastExportError = "diagnostic_document_exceeds_limit"
        state.debugLastExportBytes = string.len(payload)
        return false, state.debugLastExportError
    end
    local succeeded, exportResult = pcall(
        ExportFile, timerDebug.ExportName, payload
    )
    state.debugLastExportAt = now
    state.debugLastExportWallClock = timerDebug.WallClock()
    state.debugLastExportBytes = string.len(payload)
    state.debugLastExportReason = reason
    state.debugLastExportSucceeded = succeeded == true
    state.debugLastExportError = succeeded and nil or tostring(exportResult)
    if succeeded then
        timerDebug.LastExportAt = now
        timerDebug.PendingPublish = nil
    end
    return succeeded, exportResult
end

function timerDebug.RequestPublish(reason, force)
    if force then
        return timerDebug.ExportNow(reason, true)
    end
    timerDebug.PendingPublish = reason or timerDebug.PendingPublish or "event"
    return true, "queued"
end

function timerDebug.CombatLine(prefix, fields)
    local pieces = { prefix }
    local order = {
        "run", "rc", "start", "seq", "gt", "stage", "sub",
        "event", "phase", "reason",
    }
    local index = 1
    while index <= table.getn(order) do
        local key = order[index]
        table.insert(pieces, key .. "=" .. timerDebug.Ascii(fields[key], 240))
        index = index + 1
    end
    return table.concat(pieces, "|")
end

function timerDebug.AddCombatLine(prefix, eventName, phase, reason, sequence)
    local state = timerDebug.State()
    local substep = timerDebug.Substep(state)
    local line = timerDebug.CombatLine(prefix, {
        run = state.campaignRunId or "pending",
        rc = state.runCounter,
        start = state.startedAt,
        seq = sequence,
        gt = string.format("%.3f", GetTime()),
        stage = state.stage,
        sub = substep,
        event = eventName,
        phase = phase,
        reason = reason,
    })
    if type(CombatLogAdd) ~= "function" then
        return false, "CombatLogAdd_missing", line
    end
    local succeeded, result = pcall(CombatLogAdd, line)
    return succeeded, result, line
end

function timerDebug.EnableCombatLogging(reason)
    local status = {
        requested = true,
        reason = reason,
        getTime = GetTime(),
        wallClock = timerDebug.WallClock(),
        apiAvailable = type(LoggingCombat) == "function",
    }
    if status.apiAvailable then
        local succeeded, result = pcall(LoggingCombat, true)
        status.callSucceeded = succeeded == true and result ~= false
        status.returnValue = result
        if not succeeded then
            status.error = tostring(result)
        elseif result == false then
            status.error = "LoggingCombat_returned_false"
        end
    else
        status.callSucceeded = false
        status.error = "LoggingCombat_missing"
    end
    timerDebug.LastCombatStatus = status
    local state = timerDebug.EnsureStorage()
    state.debugCombatLogging = status
    return status.callSucceeded, status
end

function timerDebug.Readiness()
    local state = timerDebug.EnsureStorage()
    local readiness = {
        checkedAt = GetTime(),
        wallClock = timerDebug.WallClock(),
        installed = timerDebug.WrappersInstalled == true,
        exportFileAvailable = type(ExportFile) == "function",
        loggingCombatAvailable = type(LoggingCombat) == "function",
        combatLogAddAvailable = type(CombatLogAdd) == "function",
        missing = {},
    }
    if not readiness.installed then
        table.insert(readiness.missing, "diagnostic_wrappers")
    end
    if not readiness.exportFileAvailable then
        table.insert(readiness.missing, "ExportFile")
    end
    if not readiness.loggingCombatAvailable then
        table.insert(readiness.missing, "LoggingCombat")
    end
    if not readiness.combatLogAddAvailable then
        table.insert(readiness.missing, "CombatLogAdd")
    end
    readiness.ready = table.getn(readiness.missing) == 0
    state.debugReadiness = readiness
    return readiness
end

function timerDebug.Print(text)
    if type(timerDebug.OriginalPrint) == "function" then
        timerDebug.InDebugPrint = true
        timerDebug.OriginalPrint(text)
        timerDebug.InDebugPrint = false
    elseif DEFAULT_CHAT_FRAME then
        DEFAULT_CHAT_FRAME:AddMessage("BrainOfCat Timer Debug: " .. tostring(text))
    end
end

function timerDebug.AfterChatReason(text)
    local state = timerDebug.State()
    if state.status ~= "running"
        and state.status ~= "awaiting_export_reload" then
        return
    end
    local message = timerDebug.Truncate(text, 1000)
    state.debugLastChatReason = {
        message = message,
        time = GetTime(),
    }
    timerDebug.RecordTrace(
        "CHAT_REASON", "timer_chat_reason", message,
        { message = message }
    )
    timerDebug.RequestPublish("chat_reason", false)
end

function timerDebug.FirstNonNil(primary, fallback)
    if primary ~= nil then
        return primary
    end
    return fallback
end

function timerDebug.MarkerDetails(extra)
    if type(extra) ~= "table" then
        return nil
    end
    local snapshot = type(extra.timerSnapshot) == "table"
        and extra.timerSnapshot or {}
    local spellbook = type(snapshot.spellbook) == "table"
        and snapshot.spellbook or {}
    local cat2GCD = type(snapshot.cat2GCD) == "table"
        and snapshot.cat2GCD or {}
    local cat2Spell = type(snapshot.cat2SpellCooldown) == "table"
        and snapshot.cat2SpellCooldown or {}
    local actionDescriptor = type(extra.actionDescriptor) == "table"
        and extra.actionDescriptor
        or (type(extra.cancelActionDescriptor) == "table"
            and extra.cancelActionDescriptor or {})
    local heroic = type(extra.heroicStrike) == "table"
        and extra.heroicStrike or nil
    local details = {
        spellKey = extra.spellKey,
        attempt = extra.attempt,
        baselineReady = extra.baselineReady,
        retryWindowReady = extra.retryWindowReady,
        timerRemaining = extra.timerRemaining,
        previousRemaining = extra.previousRemaining,
        currentRemaining = extra.currentRemaining,
        elapsedFromAction = extra.elapsedFromAction,
        elapsedFromServerGo = extra.elapsedFromServerGo,
        spellbookStart = spellbook.start,
        spellbookDuration = spellbook.duration,
        spellbookRemaining = spellbook.remaining,
        cat2GCDRemaining = extra.cat2GCDRemaining
            or cat2GCD.remaining,
        cat2SpellCooldownRemaining = cat2Spell.remaining,
        retryEvidenceKind = extra.retryEvidenceKind,
        retryElapsed = extra.retryElapsed,
        remainingBeforeRetry = extra.remainingBeforeRetry
            or extra.retryBeforeRemaining,
        remainingAfterObservation = extra.remainingAfterObservation,
        retryBeforeEnd = extra.retryBeforeEnd,
        timerEndDelta = extra.timerEndDelta,
        clientCastSeen = extra.clientCastSeen,
        startSeen = extra.startSeen,
        serverGoSeen = extra.serverGoSeen or extra.goSeen,
        cooldownEventSeen = extra.cooldownEventSeen,
        monotonicToZero = extra.monotonicToZero,
        retryRequired = extra.retryRequired,
        retryRequested = extra.retryRequested,
        retryFailureSeen = extra.retryFailureSeen,
        retryNoExtension = extra.retryNoExtension,
        nextStage = extra.nextStage,
        sourceGUID = extra.sourceGUID,
        targetGUID = extra.targetGUID,
        spellID = extra.spellID,
        castKind = extra.castKind,
        castDurationMilliseconds = extra.castDurationMilliseconds,
        hand = extra.hand,
        interval = extra.interval,
        mainIntervals = extra.mainIntervals,
        offIntervals = extra.offIntervals,
        requiredIntervals = extra.requiredIntervals,
        attackSnapshot = extra.attackSnapshot,
        boundary = extra.boundary,
        stackCount = extra.stackCount,
        critical = extra.critical,
        flurryActive = extra.flurryActive,
        flurryStacks = extra.flurryStacks,
        criticalWhiteSequence = extra.criticalWhiteSequence,
        flurryAddedSequence = extra.flurryAddedSequence,
        flurryRemovedSequence = extra.flurryRemovedSequence,
        mainHandBoundaryCount = extra.mainHandBoundaryCount,
        offHandBoundaryCount = extra.offHandBoundaryCount,
        mainHandJoinedFlurry = extra.mainHandJoinedFlurry,
        mainHandLeftFlurry = extra.mainHandLeftFlurry,
        offHandJoinedFlurry = extra.offHandJoinedFlurry,
        offHandLeftFlurry = extra.offHandLeftFlurry,
        postRemovalMain = extra.postRemovalMain,
        postRemovalOff = extra.postRemovalOff,
        beforeAttackSnapshot = extra.beforeAttackSnapshot,
        afterAttackSnapshot = extra.afterAttackSnapshot,
        proportionalRescaleCandidates = extra.proportionalRescaleCandidates,
        crossedAuraBoundary = extra.crossedAuraBoundary,
        boundaryPrediction = extra.boundaryPrediction,
        predictedRescaledRemaining = extra.predictedRescaledRemaining,
        predictedRescaledDeadline = extra.predictedRescaledDeadline,
        proportionalDeadlineError = extra.proportionalDeadlineError,
        observedNextHandAnchorTime = extra.observedNextHandAnchorTime,
        observedNextHandAnchorProvenance =
            extra.observedNextHandAnchorProvenance,
        restoredMainHandSpeed = extra.restoredMainHandSpeed,
        restoredOffHandSpeed = extra.restoredOffHandSpeed,
        subtest = extra.subtest,
        transaction = extra.transaction,
        rage = extra.rage,
        rageCost = extra.rageCost,
        earlyQueueMinimum = extra.earlyQueueMinimum,
        mainHandRemaining = extra.mainHandRemaining,
        sourceCampaignRunId = extra.sourceCampaignRunId,
        campaignMode = extra.campaignMode,
        recoveryLoadoutEvidence = extra.recoveryLoadoutEvidence,
        sourceEvidenceValidation = extra.sourceEvidenceValidation,
        loadoutRestored = extra.loadoutRestored,
        originalMainHandItemID = extra.originalMainHandItemID,
        originalOffHandItemID = extra.originalOffHandItemID,
        queueAccepted = extra.queueAccepted,
        secondRequestSeen = extra.secondRequestSeen,
        primaryQueueSequence = extra.primaryQueueSequence,
        secondRequestSequence = extra.secondRequestSequence,
        actionSlot = extra.actionSlot or extra.cancelActionSlot,
        actionSlotWasCurrent = timerDebug.FirstNonNil(
            extra.actionSlotWasCurrent,
            extra.cancelActionSlotWasCurrent
        ),
        actionSpellID = actionDescriptor.actionSpellID,
        actionText = actionDescriptor.actionText,
        actionTexture = actionDescriptor.actionTexture,
        actionMappingSource = actionDescriptor.mappingSource,
        cancelRequestPath = extra.cancelRequestPath
            or extra.castRequestPath,
        clearTargetIssued = timerDebug.FirstNonNil(
            extra.clearTargetIssued, extra.cancelClearTargetIssued
        ),
        targetCleared = timerDebug.FirstNonNil(
            extra.targetCleared, extra.cancelTargetCleared
        ),
        targetUnitIssued = timerDebug.FirstNonNil(
            extra.targetUnitIssued, extra.cancelTargetUnitIssued
        ),
        targetRestored = timerDebug.FirstNonNil(
            extra.targetRestored, extra.cancelTargetRestored
        ),
        restartAttackRequested = timerDebug.FirstNonNil(
            extra.restartAttackRequested,
            extra.cancelRestartAttackRequested
        ),
        targetBeforeGUID = extra.targetBeforeGUID
            or extra.cancelTargetBeforeGUID,
        targetAfterClearGUID = extra.targetAfterClearGUID
            or extra.cancelTargetAfterClearGUID,
        targetAfterRetargetGUID = extra.targetAfterRetargetGUID
            or extra.cancelTargetAfterRetargetGUID,
        queuePoppedSupport = extra.queuePoppedSupport,
        queuePoppedSequence = extra.queuePoppedSequence,
        queueEventCode = extra.queueEventCode,
        serverFailureSupport = extra.serverFailureSupport,
        unexpectedServerGo = extra.unexpectedServerGo,
        unexpectedResult = extra.unexpectedResult,
        boundedNoGoResult = extra.boundedNoGoResult,
        closeEvidence = extra.closeEvidence,
        nextMainHandWasWhite = extra.nextMainHandWasWhite,
        nextMainHandSequence = extra.nextMainHandSequence,
        offHandContinued = extra.offHandContinued,
        offHandSequence = extra.offHandSequence,
        heroicStrike = heroic and {
            cancelCompleted = heroic.cancelCompleted,
            earlyQueueMinimum = heroic.earlyQueueMinimum,
            primaryMainHandRemaining = heroic.primaryMainHandRemaining,
            cancelActionSlot = heroic.cancelActionSlot,
            cancelActionSlotWasCurrent = heroic.cancelActionSlotWasCurrent,
            cancelRequestPath = heroic.cancelRequestPath,
            cancelTargetCleared = heroic.cancelTargetCleared,
            cancelTargetRestored = heroic.cancelTargetRestored,
            cancelMechanismApplied = heroic.cancelMechanismApplied,
            strongCancelSupport = heroic.strongCancelSupport,
            boundedNoGoResult = heroic.boundedNoGoResult,
            unexpectedServerGo = heroic.unexpectedServerGo,
            unexpectedResult = heroic.unexpectedResult,
            nextMainHandWasWhite = heroic.nextMainHandWasWhite,
            offHandContinued = heroic.offHandContinued,
            targetSwitchStatus = heroic.targetSwitchStatus,
            targetSwitchRule = heroic.targetSwitchRule,
            targetSwitchHoldReason = heroic.targetSwitchHoldReason,
        } or nil,
    }
    if next(details) == nil then
        return nil
    end
    return details
end

function timerDebug.AfterMarker(eventName, phase, extra, record)
    if (eventName == "CALIBRATION_TIMER_CAMPAIGN_STARTED"
        or eventName == "CALIBRATION_STAGE_D_RECOVERY_STARTED")
        and type(timerDebug.PendingStartStorage) == "table" then
        timerDebug.RestoreDebugStorage(timerDebug.PendingStartStorage)
        timerDebug.PendingStartStorage = nil
        timerDebug.LastEventTraceAt = {}
    end
    local state = timerDebug.EnsureStorage()
    local sequence = record and record.sequence or nil
    local reason = type(extra) == "table" and extra.reason or nil
    state.debugLastCalibrationSequence = sequence
        or state.debugLastCalibrationSequence
    if timerDebug.IsNoisyMarker(eventName) then
        state.debugIgnoredMarkerCount =
            (tonumber(state.debugIgnoredMarkerCount) or 0) + 1
        return
    end
    local markerDetails = timerDebug.MarkerDetails(extra)
    state.debugLastMarker = {
        event = eventName,
        phase = phase,
        reason = reason,
        sourceEvent = type(extra) == "table" and extra.sourceEvent or nil,
        sourceSequence = type(extra) == "table" and extra.sourceSequence or nil,
        details = markerDetails,
        sequence = sequence,
        time = record and record.time or GetTime(),
    }
    if eventName == "CALIBRATION_CAMPAIGN_COMPLETED"
        or eventName == "CALIBRATION_STAGE_D_RECOVERY_COMPLETED"
        or eventName == "CALIBRATION_TIMER_CAMPAIGN_ABORTED" then
        state.debugTerminalEvent = eventName
    end
    local source = {
        calibrationSequence = sequence,
        markerTime = record and record.time or nil,
        phase = phase,
        reason = reason,
        sourceEvent = type(extra) == "table" and extra.sourceEvent or nil,
        sourceSequence = type(extra) == "table" and extra.sourceSequence or nil,
        details = markerDetails,
    }
    timerDebug.RecordTrace("MARKER", eventName, reason, source)
    timerDebug.AddCombatLine(
        "BOC_TIMER", eventName, phase, reason, sequence
    )
    local terminal = eventName == "CALIBRATION_CAMPAIGN_COMPLETED"
        or eventName == "CALIBRATION_STAGE_D_RECOVERY_COMPLETED"
        or eventName == "CALIBRATION_TIMER_CAMPAIGN_ABORTED"
    timerDebug.RequestPublish("marker:" .. tostring(eventName), terminal)
end

function timerDebug.BeforeStart()
    local readiness = timerDebug.Readiness()
    timerDebug.RecordTrace(
        "START_READINESS", "timer_start_readiness",
        readiness.ready and "ready" or "missing_required_api",
        { missing = readiness.missing }
    )
    if not readiness.ready then
        timerDebug.Print("Timer v1 未启动：实时诊断缺少 "
            .. table.concat(readiness.missing, ",") .. "。")
        timerDebug.RequestPublish("start_readiness_failed", true)
        return false
    end
    local loggingReady, loggingStatus = timerDebug.EnableCombatLogging("timer_start")
    readiness.loggingCombatCallSucceeded = loggingReady == true
    readiness.loggingCombatError = loggingStatus.error
    local anchorReady, anchorError = timerDebug.AddCombatLine(
        "BOC_TIMER", "START_READINESS", "start_readiness", nil, nil
    )
    readiness.combatLogAddCallSucceeded = anchorReady == true
    readiness.combatLogAddError = anchorReady and nil or tostring(anchorError)
    local exportReady, exportError = timerDebug.ExportNow(
        "start_readiness_probe", true
    )
    readiness.exportFileCallSucceeded = exportReady == true
    readiness.exportFileError = exportReady and nil or tostring(exportError)
    readiness.ready = loggingReady and anchorReady and exportReady
    if not readiness.ready then
        timerDebug.Print("Timer v1 未启动：诊断写入探针失败；LoggingCombat="
            .. tostring(loggingReady) .. "，CombatLogAdd="
            .. tostring(anchorReady) .. "，ExportFile="
            .. tostring(exportReady) .. "。")
        timerDebug.RecordTrace(
            "START_BLOCKED", "timer_start_diagnostic_probe_failed",
            "diagnostic_probe_failed", readiness
        )
        timerDebug.RequestPublish("start_diagnostic_probe_failed", true)
        return false
    end
    return true
end

function timerDebug.AfterStart(result)
    local state = timerDebug.EnsureStorage()
    state.debugCombatLogging = timerDebug.LastCombatStatus
    timerDebug.RecordTrace(
        "START_RESULT", "timer_start_result",
        result and "started" or "campaign_start_rejected",
        { returned = result }
    )
    timerDebug.RequestPublish("timer_start_result", true)
    if result then
        timerDebug.Print("Timer v1 实时诊断 JSON 与原生 WoWCombatLog 已开启；后续卡点会自动记录，无需人工复述。")
    end
end

function timerDebug.CaptureDebugStorage()
    local state = timerDebug.EnsureStorage()
    return {
        debugTrace = {},
        debugErrors = {},
        debugTraceSequence = 0,
        debugErrorSequence = 0,
        debugExportRevision = 0,
        debugReadiness = state.debugReadiness,
        debugCombatLogging = state.debugCombatLogging,
        debugBaudObservedCount = state.debugBaudObservedCount,
    }
end

function timerDebug.RestoreDebugStorage(saved)
    if type(saved) ~= "table" then
        return
    end
    local state = timerDebug.State()
    for key, value in pairs(saved) do
        state[key] = value
    end
    timerDebug.EnsureStorage()
end

function timerDebug.AfterResume()
    local state = timerDebug.EnsureStorage()
    state.debugCombatLogging = timerDebug.LastCombatStatus
    timerDebug.RecordTrace("RESUME", "timer_resume_after_login", nil, nil)
    timerDebug.RequestPublish("timer_resume_after_login", true)
end

function timerDebug.AfterObservedEvent(eventName, record, before, relevantBefore)
    local state = timerDebug.EnsureStorage()
    if relevantBefore ~= true then
        state.debugIgnoredEventCount =
            (tonumber(state.debugIgnoredEventCount) or 0) + 1
        state.debugLastIgnoredEvent = {
            event = eventName,
            sequence = record and record.sequence or nil,
            time = record and record.time or GetTime(),
        }
        return
    end
    state.debugLastEvent = {
        event = eventName,
        sequence = record and record.sequence or nil,
        time = record and record.time or GetTime(),
        spellID = record and record.spellID or nil,
        castKind = record and record.castKind or nil,
    }
    if not timerDebug.ShouldTraceObservedEvent(eventName, state) then
        return
    end
    local source = timerDebug.ObservedSource(eventName, record)
    source.beforeStage = before and before.stage or nil
    source.beforeSubstep = before and before.substep or nil
    local after = timerDebug.MinimalSnapshot(nil)
    timerDebug.RecordTrace("EVENT", eventName, nil, source, after, false)
    local castSucceeded = nil
    if record then
        castSucceeded = record.castSucceeded
    end
    timerDebug.AddCombatLine(
        "BOC_TIMER_EVENT", eventName, "typed_event",
        "spellID_" .. tostring(record and record.spellID or "nil")
            .. "_castKind_" .. tostring(record and record.castKind or "nil")
            .. "_castSucceeded_"
            .. tostring(castSucceeded),
        record and record.sequence or nil
    )
    timerDebug.RequestPublish("event:" .. tostring(eventName), false)
end

function timerDebug.PressEnter()
    local snapshot = timerDebug.MinimalSnapshot("hardware_press_enter")
    timerDebug.RecordTrace(
        "PRESS_ENTER", "boccal_press", snapshot.reason,
        { hardwareTriggered = true }, snapshot, false
    )
    timerDebug.RequestPublish("press_enter", false)
    return snapshot
end

function timerDebug.PressExit(before)
    local state = timerDebug.EnsureStorage()
    local after = timerDebug.MinimalSnapshot(nil)
    local changed = before.status ~= after.status
        or before.stage ~= after.stage
        or before.substep ~= after.substep
        or before.subtest ~= after.subtest
    local chatReason = state.debugLastChatReason
    local reason = changed and "state_transition" or "no_state_transition"
    if not changed and chatReason
        and GetTime() - (tonumber(chatReason.time) or 0) <= 1.0 then
        reason = chatReason.message
    end
    local entry = timerDebug.RecordTrace(
        "PRESS_EXIT", "boccal_press", reason,
        {
            hardwareTriggered = true,
            stateChanged = changed,
            beforeStatus = before.status,
            beforeStage = before.stage,
            beforeSubstep = before.substep,
            beforeSubtest = before.subtest,
        },
        after, false
    )
    state.debugLastPress = {
        time = GetTime(),
        sequence = entry and entry.sequence or nil,
        stateChanged = changed,
        beforeStage = before.stage,
        beforeSubstep = before.substep,
        afterStage = after.stage,
        afterSubstep = after.substep,
        reason = reason,
    }
    timerDebug.RequestPublish("press_exit", false)
end

function timerDebug.AppendError(errorEntry)
    local state = timerDebug.EnsureStorage()
    table.insert(state.debugErrors, errorEntry)
    while table.getn(state.debugErrors) > timerDebug.ErrorLimit do
        table.remove(state.debugErrors, 1)
    end
end

function timerDebug.CaptureError(message, source, suppliedStack)
    local state = timerDebug.EnsureStorage()
    local stack = suppliedStack
    if not stack and type(debugstack) == "function" then
        local succeeded, value = pcall(debugstack, 3)
        if succeeded then
            stack = value
        end
    end
    local snapshot = timerDebug.MinimalSnapshot("lua_error")
    local errorEntry = {
        sequence = (tonumber(state.debugErrorSequence) or 0) + 1,
        time = GetTime(),
        wallClock = timerDebug.WallClock(),
        source = source or "geterrorhandler",
        message = timerDebug.Truncate(message, 2000),
        stack = timerDebug.Truncate(stack, 6000),
        campaignId = state.campaignId,
        campaignRunId = state.campaignRunId,
        status = snapshot.status,
        stage = snapshot.stage,
        substep = snapshot.substep,
        subtest = snapshot.subtest,
    }
    state.debugErrorSequence = errorEntry.sequence
    timerDebug.AppendError(errorEntry)
    timerDebug.AppendTrace({
        kind = "ERROR",
        name = "lua_error",
        reason = errorEntry.message,
        status = snapshot.status,
        stage = snapshot.stage,
        substep = snapshot.substep,
        subtest = snapshot.subtest,
        snapshot = snapshot,
        source = {
            errorSequence = errorEntry.sequence,
            errorSource = errorEntry.source,
        },
    })
    timerDebug.AddCombatLine(
        "BOC_TIMER_ERROR", "LUA_ERROR", "error_handler",
        errorEntry.message, errorEntry.sequence
    )
    pcall(timerDebug.ExportNow, "lua_error", true)
end

function timerDebug.ErrorHandler(message)
    if timerDebug.InErrorHandler then
        if timerDebug.PreviousErrorHandler
            and timerDebug.PreviousErrorHandler ~= timerDebug.ErrorHandler then
            pcall(timerDebug.PreviousErrorHandler, message)
        end
        return
    end
    timerDebug.InErrorHandler = true
    pcall(timerDebug.CaptureError, message, "geterrorhandler", nil)
    if timerDebug.PreviousErrorHandler
        and timerDebug.PreviousErrorHandler ~= timerDebug.ErrorHandler then
        pcall(timerDebug.PreviousErrorHandler, message)
    end
    if type(BaudErrorList) == "table" then
        timerDebug.State().debugBaudObservedCount = table.getn(BaudErrorList)
    end
    timerDebug.InErrorHandler = false
end

function timerDebug.AbsorbBaudErrors()
    if type(BaudErrorList) ~= "table" then
        return 0
    end
    local state = timerDebug.EnsureStorage()
    local total = table.getn(BaudErrorList)
    local observed = tonumber(state.debugBaudObservedCount) or 0
    if total < observed then
        observed = 0
    end
    local start = observed + 1
    if start < total - 7 then
        start = total - 7
    end
    local imported = 0
    local index = start
    while index <= total do
        local item = BaudErrorList[index]
        if type(item) == "table" and item.Error then
            timerDebug.CaptureError(
                item.Error,
                "BaudErrorList",
                item.Stack
            )
            imported = imported + 1
        end
        index = index + 1
    end
    state.debugBaudObservedCount = total
    return imported
end

function timerDebug.InstallErrorHandler()
    if type(geterrorhandler) ~= "function"
        or type(seterrorhandler) ~= "function" then
        return false
    end
    local succeeded, current = pcall(geterrorhandler)
    if not succeeded then
        return false
    end
    if current ~= timerDebug.ErrorHandler then
        timerDebug.PreviousErrorHandler = current
    end
    local installed = pcall(seterrorhandler, timerDebug.ErrorHandler)
    timerDebug.ErrorHandlerInstalled = installed == true
    pcall(timerDebug.AbsorbBaudErrors)
    return installed
end

function timerDebug.TimeoutSeconds(snapshot)
    local timer = timerDebug.Timer()
    if not timer or snapshot.status ~= "running" then
        return nil
    end
    if snapshot.stage == timer.StageTimer then
        return 3
    elseif snapshot.stage == timer.StageSwing then
        return 10
    elseif snapshot.stage == timer.StageHaste then
        return 15
    elseif snapshot.stage == timer.StageQueue then
        if snapshot.substep == "cancel_wait_accept"
            or snapshot.substep == "target_wait_accept"
            or snapshot.substep == "target_wait_change" then
            return 3
        end
        return 10
    elseif snapshot.stage == timer.StageRestore then
        return 10
    end
    return nil
end

function timerDebug.CheckTimeout(suppliedSnapshot)
    local state = timerDebug.EnsureStorage()
    local snapshot = suppliedSnapshot or timerDebug.SafeSnapshot(nil)
    local threshold = timerDebug.TimeoutSeconds(snapshot)
    if not threshold then
        return
    end
    local since = tonumber(state.debugStageSince) or GetTime()
    local elapsed = GetTime() - since
    if elapsed < threshold then
        return
    end
    if state.debugLastTimeoutAt
        and GetTime() - state.debugLastTimeoutAt < threshold then
        return
    end
    state.debugLastTimeoutAt = GetTime()
    local reason = "no_stage_transition_for_" .. tostring(threshold) .. "s"
    snapshot.reason = reason
    snapshot.waitElapsed = elapsed
    timerDebug.RecordTrace(
        "TIMEOUT", "gate_wait_timeout_diagnostic", reason,
        { diagnosticOnly = true, threshold = threshold, elapsed = elapsed },
        snapshot
    )
    timerDebug.AddCombatLine(
        "BOC_TIMER", "GATE_WAIT_TIMEOUT", "diagnostic_timeout",
        reason, state.debugTraceSequence
    )
    timerDebug.RequestPublish("gate_wait_timeout", false)
end

function timerDebug.InstallSlash()
    if not SlashCmdList then
        return false
    end
    local current = SlashCmdList["BRAINOFCATCALIBRATIONTASKS"]
    if current == timerDebug.SlashHandler then
        return true
    end
    timerDebug.PreviousSlashHandler = current
    SlashCmdList["BRAINOFCATCALIBRATIONTASKS"] = timerDebug.SlashHandler
    return true
end

function timerDebug.SlashHandler(message)
    local timer = timerDebug.Timer()
    local command = timer and timer.FirstWord
        and timer.FirstWord(message) or tostring(message or "")
    if command == "timerdebug" then
        local readiness = timerDebug.Readiness()
        timerDebug.RecordTrace(
            "MANUAL_DEBUG", "timerdebug_command",
            readiness.ready and "manual_snapshot" or "missing_required_api",
            { readiness = readiness }
        )
        local succeeded, result = timerDebug.ExportNow(
            "manual_timerdebug", true
        )
        timerDebug.Print("Timer debug：ready=" .. tostring(readiness.ready)
            .. "，export=" .. tostring(succeeded)
            .. "，trace=" .. tostring(timerDebug.State().debugTraceSequence)
            .. (succeeded and "。" or "，error=" .. tostring(result) .. "。"))
        return succeeded
    end
    if type(timerDebug.PreviousSlashHandler) == "function" then
        return timerDebug.PreviousSlashHandler(message)
    end
end

function timerDebug.InstallWrappers()
    local timer = timerDebug.Timer()
    if not timer or timerDebug.WrappersInstalled then
        return false
    end
    timerDebug.OriginalMarker = timer.Marker
    timerDebug.OriginalPrint = timer.Print
    timerDebug.OriginalStart = timer.Start
    timerDebug.OriginalStartStageDRecovery = timer.StartStageDRecovery
    timerDebug.OriginalResumeAfterLogin = timer.ResumeAfterLogin
    timerDebug.OriginalPress = timer.Press
    timerDebug.OriginalOnObservedEvent = timer.OnObservedEvent

    timer.Marker = function(eventName, phase, extra)
        local record = timerDebug.OriginalMarker(eventName, phase, extra)
        local succeeded, errorMessage = pcall(
            timerDebug.AfterMarker, eventName, phase, extra, record
        )
        if not succeeded then
            pcall(timerDebug.CaptureError, errorMessage, "marker_wrapper", nil)
        end
        return record
    end
    timer.Print = function(text)
        timerDebug.OriginalPrint(text)
        if not timerDebug.InDebugPrint then
            local succeeded, errorMessage = pcall(
                timerDebug.AfterChatReason, text
            )
            if not succeeded then
                pcall(timerDebug.CaptureError, errorMessage, "print_wrapper", nil)
            end
        end
    end
    timer.Start = function()
        if not timerDebug.BeforeStart() then
            return false
        end
        timerDebug.PendingStartStorage = timerDebug.CaptureDebugStorage()
        local result = timerDebug.OriginalStart()
        if timerDebug.PendingStartStorage then
            timerDebug.RestoreDebugStorage(timerDebug.PendingStartStorage)
            timerDebug.PendingStartStorage = nil
        end
        local succeeded, errorMessage = pcall(timerDebug.AfterStart, result)
        if not succeeded then
            pcall(timerDebug.CaptureError, errorMessage, "start_wrapper", nil)
        end
        return result
    end
    timer.StartStageDRecovery = function(sourceRunId, mainHandItemID,
        offHandItemID)
        if not timerDebug.BeforeStart() then
            return false
        end
        timerDebug.PendingStartStorage = timerDebug.CaptureDebugStorage()
        local result = timerDebug.OriginalStartStageDRecovery(
            sourceRunId, mainHandItemID, offHandItemID
        )
        if timerDebug.PendingStartStorage then
            timerDebug.RestoreDebugStorage(timerDebug.PendingStartStorage)
            timerDebug.PendingStartStorage = nil
        end
        local succeeded, errorMessage = pcall(timerDebug.AfterStart, result)
        if not succeeded then
            pcall(
                timerDebug.CaptureError, errorMessage,
                "stage_d_recovery_start_wrapper", nil
            )
        end
        return result
    end
    timer.ResumeAfterLogin = function()
        local readiness = timerDebug.Readiness()
        if not readiness.ready then
            timerDebug.Print("Timer debug 严重错误：Resume 诊断缺少 "
                .. table.concat(readiness.missing, ",") .. "。")
            timerDebug.RecordTrace(
                "RESUME_READINESS_FAILED",
                "timer_resume_missing_required_api",
                "missing_required_api",
                { readiness = readiness }
            )
        end
        local loggingReady, loggingStatus = timerDebug.EnableCombatLogging(
            "resume_after_login"
        )
        if not loggingReady then
            timerDebug.Print("Timer debug 严重错误：Resume 无法开启 LoggingCombat："
                .. tostring(loggingStatus.error) .. "。")
        end
        local anchorReady, anchorError = timerDebug.AddCombatLine(
            "BOC_TIMER", "RESUME_READINESS", "resume_readiness",
            readiness.ready and nil or "missing_required_api", nil
        )
        if not anchorReady then
            timerDebug.Print("Timer debug 严重错误：Resume 无法写 CombatLogAdd："
                .. tostring(anchorError) .. "。")
        end
        timerDebug.OriginalResumeAfterLogin()
        local succeeded, errorMessage = pcall(timerDebug.AfterResume)
        if not succeeded then
            pcall(timerDebug.CaptureError, errorMessage, "resume_wrapper", nil)
        end
    end
    timer.Press = function()
        local before = timerDebug.PressEnter()
        local result = timerDebug.OriginalPress()
        local succeeded, errorMessage = pcall(timerDebug.PressExit, before)
        if not succeeded then
            pcall(timerDebug.CaptureError, errorMessage, "press_wrapper", nil)
        end
        return result
    end
    timer.OnObservedEvent = function(eventName, record)
        local beforeState = timerDebug.State()
        local relevant = timerDebug.IsRelevantObservedEvent(
            eventName, record, beforeState
        )
        local before = relevant
            and timerDebug.MinimalSnapshot("before_observed_event") or nil
        local result = timerDebug.OriginalOnObservedEvent(eventName, record)
        local succeeded, errorMessage = pcall(
            timerDebug.AfterObservedEvent, eventName, record, before, relevant
        )
        if not succeeded then
            pcall(timerDebug.CaptureError, errorMessage, "event_wrapper", nil)
        end
        return result
    end
    timerDebug.WrappersInstalled = true
    timerDebug.InstallSlash()
    return true
end

function timerDebug.OnLogin()
    timerDebug.InstallWrappers()
    timerDebug.InstallSlash()
    timerDebug.InstallErrorHandler()
    local readiness = timerDebug.Readiness()
    local loggingReady, loggingStatus = timerDebug.EnableCombatLogging(
        "debug_player_login_handshake"
    )
    local anchorReady, anchorError = timerDebug.AddCombatLine(
        "BOC_TIMER", "LOGIN_HANDSHAKE", "reload_handshake", nil, nil
    )
    readiness.loggingCombatCallSucceeded = loggingReady == true
    readiness.loggingCombatError = loggingStatus.error
    readiness.combatLogAddCallSucceeded = anchorReady == true
    readiness.combatLogAddError = anchorReady and nil or tostring(anchorError)
    readiness.ready = readiness.ready and loggingReady and anchorReady
    if not readiness.ready then
        timerDebug.Print("Timer debug 严重错误：/rl 诊断握手失败；LoggingCombat="
            .. tostring(loggingReady) .. "，CombatLogAdd="
            .. tostring(anchorReady) .. "。")
    end
    timerDebug.RecordTrace(
        "LOGIN", "timer_debug_player_login",
        readiness.ready and "reload_handshake_ready"
            or "reload_handshake_missing_required_api",
        { readiness = readiness }
    )
    timerDebug.RequestPublish("timer_debug_player_login", true)
end

function timerDebug.OnWorld()
    local state = timerDebug.State()
    if state.status == "running" then
        timerDebug.EnableCombatLogging("player_entering_world")
        timerDebug.RequestPublish("player_entering_world", false)
    end
end

function timerDebug.OnUpdate(elapsed)
    timerDebug.HeartbeatElapsed = timerDebug.HeartbeatElapsed
        + (tonumber(elapsed) or 0)
    if timerDebug.HeartbeatElapsed < timerDebug.HeartbeatInterval then
        return
    end
    timerDebug.HeartbeatElapsed = 0
    local state = timerDebug.State()
    pcall(timerDebug.AbsorbBaudErrors)
    if state.status ~= "running" and not timerDebug.PendingPublish then
        return
    end
    local now = GetTime()
    if now - (tonumber(timerDebug.LastExportAt) or 0)
        < timerDebug.ExportInterval then
        return
    end
    local reason = timerDebug.PendingPublish or "running_heartbeat"
    local snapshot = timerDebug.SafeSnapshot(reason)
    if state.status == "running" then
        state.debugLastHeartbeatAt = now
        state.debugLastHeartbeatSnapshot = snapshot
        pcall(timerDebug.CheckTimeout, snapshot)
        reason = timerDebug.PendingPublish or reason
    end
    timerDebug.ExportNow(reason, false, snapshot)
end

timerDebug.Frame = CreateFrame("Frame", "BrainOfCatTimerCalibrationDebugFrame")
timerDebug.Frame:RegisterEvent("PLAYER_LOGIN")
timerDebug.Frame:RegisterEvent("PLAYER_ENTERING_WORLD")
timerDebug.Frame:RegisterEvent("PLAYER_LOGOUT")
timerDebug.Frame:SetScript("OnEvent", function()
    if event == "PLAYER_LOGIN" then
        timerDebug.OnLogin()
    elseif event == "PLAYER_ENTERING_WORLD" then
        timerDebug.OnWorld()
    elseif event == "PLAYER_LOGOUT" then
        timerDebug.RequestPublish("player_logout", true)
    end
end)
timerDebug.Frame:SetScript("OnUpdate", function()
    timerDebug.OnUpdate(arg1)
end)

timerDebug.InstallWrappers()
timerDebug.InstallErrorHandler()
