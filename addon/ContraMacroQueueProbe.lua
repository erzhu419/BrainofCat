-- Development-only observation of the Contra_new dual-wield B macro ordering.
-- The existing /boccal press key is the only path that issues spells here.
local probe = {}
BrainOfCat.ContraMacroQueueProbe = probe

probe.Schema = "brainofcat_contra_macro_queue_probe/v1"
probe.WW = { [1680] = true }
probe.Cleave = {
    [845] = true, [7369] = true, [11608] = true,
    [11609] = true, [20569] = true, [20571] = true,
}
probe.ObservationSeconds = 5
probe.MaxBAttempts = 6
probe.LoginReady = false

function probe.State()
    if type(BrainOfCatCharacterDB) ~= "table" then
        BrainOfCatCharacterDB = {}
    end
    if type(BrainOfCatCharacterDB.contraMacroQueueProbe) ~= "table" then
        BrainOfCatCharacterDB.contraMacroQueueProbe = {
            schema = probe.Schema, status = "idle",
        }
    end
    return BrainOfCatCharacterDB.contraMacroQueueProbe
end

function probe.Print(message)
    if DEFAULT_CHAT_FRAME then
        DEFAULT_CHAT_FRAME:AddMessage(
            "|cff6bc7e0BrainOfCat Contra 探针：|r" .. tostring(message)
        )
    end
end

function probe.Guide(message)
    local tasks = BrainOfCat.CalibrationTasks
    local state = probe.State()
    local stage = state.phase or state.status or "idle"
    local signature = stage .. "|" .. tostring(message)
    local now = GetTime()
    if probe.LastGuideSignature == signature
        and now - (probe.LastGuideAt or 0) < 2 then
        return
    end
    probe.LastGuideSignature = signature
    probe.LastGuideAt = now
    if tasks and type(tasks.ShowGuide) == "function" then
        tasks.ShowGuide(
            "BrainOfCat · Contra_new 宏排队探针",
            "单目标木桩 · " .. stage .. " · 按键次数="
                .. tostring(state.pressCount or 0),
            message
        )
    end
    probe.Print(message)
end

function probe.Marker(eventName, details)
    local logger = BrainOfCat.CalibrationLogger
    if not logger or type(logger.RecordMarker) ~= "function" then
        return nil
    end
    details = details or {}
    details.schema = probe.Schema
    details.runId = probe.State().runId
    details.phase = probe.State().phase
    details.wallClock = type(date) == "function"
        and date("%Y-%m-%d %H:%M:%S") or nil
    return logger.RecordMarker(eventName, details)
end

function probe.Context()
    local state = probe.State()
    if state.status ~= "running" then
        return nil
    end
    return {
        taskRunId = state.runId,
        taskId = "contra_new_dual_wield_b_queue_probe_v1",
        completionKind = "client_macro_queue_reentry",
        trial = (state.phase == "a_observe" or state.phase == "a_ready")
            and 1 or 2,
        requiredTrials = 2,
    }
end

function probe.CleaveAction()
    if type(GetActionTexture) ~= "function"
        or type(IsCurrentAction) ~= "function" then
        return nil, nil
    end
    local index = 1
    while index <= 72 do
        local texture = GetActionTexture(index)
        if texture and string.find(texture, "Warrior_Cleave", 1, true) then
            local raw = IsCurrentAction(index)
            -- Match Contra_new's exact comparison; retain the raw result
            -- because client builds may expose a truthy non-numeric value.
            return index, raw == 1, raw
        end
        index = index + 1
    end
    return nil, nil
end

function probe.TargetGUID()
    if type(UnitExists) ~= "function" then
        return nil
    end
    local exists, guid = UnitExists("target")
    if exists and not guid and type(UnitGUID) == "function" then
        guid = UnitGUID("target")
    end
    return exists and guid or nil
end

function probe.Ready(minimumRage, requireWWReady)
    local targetGUID = probe.TargetGUID()
    if not targetGUID or (type(UnitCanAttack) == "function"
        and not UnitCanAttack("player", "target")) then
        probe.Guide("先选中可攻击的训练假人，再按原来的 BoC标定 键。")
        return false
    end
    local timer = BrainOfCat.TimerCalibrationCampaign
    if timer and type(timer.StartAutoAttackFromPress) == "function" then
        timer.StartAutoAttackFromPress()
    end
    if type(GetShapeshiftForm) == "function"
        and GetShapeshiftForm() ~= 3 then
        probe.Marker("CALIBRATION_CONTRA_PROBE_STANCE_REQUEST", {
            targetGUID = targetGUID, action = "狂暴姿态",
            hardwareTriggered = true,
        })
        CastSpellByName("狂暴姿态")
        probe.Guide("已请求狂暴姿态；下一次按键继续，之前的按键不算测试。")
        return false
    end
    local rage = type(UnitMana) == "function"
        and tonumber(UnitMana("player")) or 0
    if rage < minimumRage then
        probe.Guide("当前怒气=" .. tostring(rage) .. "；需要至少 "
            .. tostring(minimumRage) .. "。保持平砍积累后再按。")
        return false
    end
    local slot, current, rawCurrent = probe.CleaveAction()
    if not slot then
        probe.Guide("请把顺劈斩放到动作条 1–72，再按同一键。")
        return false
    end
    if current or rawCurrent == true then
        probe.Guide("顺劈斩已在等待下一次主手挥击；等这笔排队执行后再按，避免污染新试验。")
        return false
    end
    if requireWWReady then
        local timer = BrainOfCat.TimerCalibrationCampaign
        local cooldown = timer and timer.RawSpellbookCooldown
            and timer.RawSpellbookCooldown("旋风斩") or nil
        if not cooldown or cooldown.status ~= "OBSERVED" then
            probe.Guide("旋风斩技能书冷却不可读；本轮不提交动作。")
            return false
        end
        if (tonumber(cooldown.remaining) or 0) > 0.05 then
            probe.Guide("等待旋风斩冷却 "
                .. string.format("%.2f", cooldown.remaining)
                .. " 秒，再按同一键。")
            return false
        end
    end
    return true
end

function probe.Start()
    local state = probe.State()
    if state.status == "running" then
        probe.Guide("探针已运行；按原 BoC标定 键继续。")
        return false
    elseif state.status == "awaiting_export_reload" then
        probe.Guide("探针已完成，先输入一次 /reload 保存证据；不要重开。")
        return false
    end
    local timer = BrainOfCat.TimerCalibrationCampaign
    local tasks = BrainOfCat.CalibrationTasks
    if timer and type(timer.OwnsPress) == "function" and timer.OwnsPress()
        or tasks and type(probe.OriginalIsActive) == "function"
            and probe.OriginalIsActive() then
        probe.Print("另一个标定任务仍占用按键；先完成它，不覆盖旧进度。")
        return false
    end
    local logger = BrainOfCat.CalibrationLogger
    if not logger then
        probe.Print("CalibrationLogger 未加载；请先检查 Lua 错误。")
        return false
    end
    if not logger.enabled then
        logger.Start()
    end
    if not logger.typedCalibrationSupported then
        probe.Print("需要 Nampower typed 事件；未启动探针。")
        return false
    end
    local timerDebug = BrainOfCat.TimerCalibrationDebug
    local combatLogReady, combatLogStatus = nil, nil
    if timerDebug and type(timerDebug.EnableCombatLogging) == "function" then
        combatLogReady, combatLogStatus = timerDebug.EnableCombatLogging(
            "contra_macro_queue_probe_start"
        )
    end
    state.runCounter = (tonumber(state.runCounter) or 0) + 1
    state.runId = "contra-probe-" .. tostring(UnitName("player") or "player")
        .. "-" .. tostring(math.floor(GetTime() * 1000))
        .. "-" .. tostring(state.runCounter)
    state.schema = probe.Schema
    state.status = "running"
    state.phase = "a_ready"
    state.pressCount = 0
    state.events = {}
    state.a = {}
    state.b = {}
    state.bAttempts = {}
    state.bAttemptCount = 0
    state.startedAt = GetTime()
    local marker = probe.Marker("CALIBRATION_CONTRA_PROBE_STARTED", {
        sourceRef = "Contra_new/Contra_Scrip_Warrior.lua:1304-1310",
        actionOrder = "WW_then_Cleave",
        fidelity = "equivalent_client_actions_not_full_Contra_macro",
        combatLogEnabled = combatLogReady == true,
        combatLogError = combatLogStatus and combatLogStatus.error or nil,
    })
    state.startSequence = marker and marker.sequence or nil
    probe.Guide("A/2：保持单目标木桩自动攻击。怒气够且旋风斩就绪时，按一次原 BoC标定 键；系统同次提交旋风斩→顺劈斩。")
    return true
end

function probe.Press()
    local state = probe.State()
    if state.status ~= "running" then
        return false
    end
    if state.phase == "a_ready" then
        if not probe.Ready(43, true) then
            return true
        end
        state.pressCount = state.pressCount + 1
        state.phase = "a_observe"
        state.a = { pressedAt = GetTime(), rageBefore = UnitMana("player"),
            targetGUID = probe.TargetGUID() }
        local marker = probe.Marker("CALIBRATION_CONTRA_PROBE_A_REQUEST", {
            actionOrder = "WW_then_Cleave", hardwareTriggered = true,
            rage = state.a.rageBefore, targetGUID = state.a.targetGUID,
        })
        state.a.startSequence = marker and marker.sequence or nil
        state.a.wwCallAt = GetTime()
        CastSpellByName("旋风斩")
        state.a.cleaveCallAt = GetTime()
        CastSpellByName("顺劈斩")
        probe.Marker("CALIBRATION_CONTRA_PROBE_A_CALLS_RETURNED", {
            wwCallAt = state.a.wwCallAt,
            cleaveCallAt = state.a.cleaveCallAt,
        })
        probe.Guide("A/2 已提交；保持平砍，等待 5 秒自动采集 client、queue、server GO 与结果。")
        return true
    elseif state.phase == "b_queue_ready" then
        if (state.bAttemptCount or 0) >= probe.MaxBAttempts then
            probe.Finish("b_reentry_not_observed_after_six_attempts")
            return true
        end
        -- Contra_SCKBZ_B:1308 asks for Cleave at rage > 36.
        if not probe.Ready(37, false) then
            return true
        end
        if state.b.queuePressedAt then
            table.insert(state.bAttempts, state.b)
            state.b = {}
        end
        state.pressCount = state.pressCount + 1
        state.bAttemptCount = state.bAttemptCount + 1
        state.phase = "b_wait_accept"
        state.b.queuePressedAt = GetTime()
        state.b.rageBefore = UnitMana("player")
        local slot, current, rawCurrent = probe.CleaveAction()
        state.b.queueSlot = slot
        state.b.queueCurrentBefore = current
        state.b.queueCurrentRawBefore = rawCurrent
        local marker = probe.Marker("CALIBRATION_CONTRA_PROBE_B_QUEUE_REQUEST", {
            action = "Cleave_only", hardwareTriggered = true,
            slot = slot, currentBefore = current,
            currentRawBefore = rawCurrent,
            rage = state.b.rageBefore,
        })
        state.b.startSequence = marker and marker.sequence or nil
        state.bFirstSequence = state.bFirstSequence or state.b.startSequence
        if current then
            state.phase = "b_reentry_ready"
            state.b.priorQueueAlreadyCurrent = true
            state.b.queueAcceptedAt = GetTime()
            probe.Guide("B/2：顺劈已处于排队状态。立刻再按一次同一键，记录宏重入。")
            return true
        end
        CastSpellByName("顺劈斩")
        if state.phase == "b_wait_accept" then
            probe.Guide("B/2：等待顺劈队列 client 接受；游戏提示“立刻再按”时按同一键。")
        end
        return true
    elseif state.phase == "b_reentry_ready" then
        if state.b.queueExecutedBeforeReentry
            or state.b.queuePoppedBeforeReentry then
            state.b.reentryMissed = true
            state.phase = "b_queue_ready"
            probe.Guide("B/2 顺劈已在第二键前执行或弹出。下一键重新排队，再更快按第二键。")
            return true
        end
        state.pressCount = state.pressCount + 1
        state.phase = "b_observe"
        state.b.reentryAt = GetTime()
        state.b.elapsedFromQueuePress = state.b.reentryAt
            - (state.b.queuePressedAt or state.b.reentryAt)
        state.b.elapsedFromAccept = state.b.reentryAt
            - (state.b.queueAcceptedAt or state.b.reentryAt)
        local sourceRage = tonumber(UnitMana("player")) or 0
        local timer = BrainOfCat.TimerCalibrationCampaign
        local sourceSwing = timer and timer.QueueMainHandRemaining
            and timer.QueueMainHandRemaining() or nil
        local slot, current, rawCurrent = probe.CleaveAction()
        state.b.currentBeforeReentry = current
        state.b.currentRawBeforeReentry = rawCurrent
        state.b.slotBeforeReentry = slot
        probe.Marker("CALIBRATION_CONTRA_PROBE_B_REENTRY", {
            actionOrder = "WW_then_Cleave_if_not_current",
            fidelity = "equivalent_client_actions_not_full_Contra_macro",
            hardwareTriggered = true,
            queueCurrent = current,
            queueCurrentRaw = rawCurrent,
            slot = slot,
            elapsedFromQueuePress = state.b.elapsedFromQueuePress,
            elapsedFromClientAccept = state.b.elapsedFromAccept,
            rage = UnitMana("player"),
        })
        state.b.wwCallAt = GetTime()
        CastSpellByName("旋风斩")
        local afterSlot, afterCurrent, afterRawCurrent = probe.CleaveAction()
        state.b.currentAfterWW = afterCurrent
        state.b.currentRawAfterWW = afterRawCurrent
        state.b.slotAfterWW = afterSlot
        local cooldown = timer and timer.RawSpellbookCooldown
            and timer.RawSpellbookCooldown("旋风斩") or nil
        local rageAfterWW = tonumber(UnitMana("player")) or 0
        state.b.sourceCleaveGuard = sourceRage > 36
            or (cooldown and cooldown.status == "OBSERVED"
                and sourceSwing and cooldown.remaining > sourceSwing
                and sourceRage > 27)
        state.b.reentryRageBeforeWW = sourceRage
        state.b.reentryRageAfterWW = rageAfterWW
        state.b.reentryWWCooldownAfterCall = cooldown
            and cooldown.remaining or nil
        state.b.reentryMainHandRemaining = sourceSwing
        if state.b.sourceCleaveGuard and afterSlot and not afterCurrent then
            state.b.cleaveCallAt = GetTime()
            CastSpellByName("顺劈斩")
        else
            state.b.cleaveSkippedCurrent = afterCurrent == true
        end
        probe.Marker("CALIBRATION_CONTRA_PROBE_B_CALLS_RETURNED", {
            wwCallAt = state.b.wwCallAt,
            cleaveCallAt = state.b.cleaveCallAt,
            cleaveSkippedCurrent = state.b.cleaveSkippedCurrent,
            sourceCleaveGuard = state.b.sourceCleaveGuard,
            reentryRageBeforeWW = state.b.reentryRageBeforeWW,
            reentryRageAfterWW = state.b.reentryRageAfterWW,
            wwCooldownAfterCall = state.b.reentryWWCooldownAfterCall,
            mainHandRemaining = state.b.reentryMainHandRemaining,
            queueCurrentAfterWW = state.b.currentAfterWW,
            queueCurrentRawAfterWW = state.b.currentRawAfterWW,
        })
        probe.Guide("B/2 已重入；停止按键，保持自动攻击 5 秒，系统观察 queue 与 GO。")
        return true
    end
    probe.Guide("正在观察事件；暂时不用按键。")
    return true
end

function probe.OnObservedEvent(eventName, record)
    local state = probe.State()
    if not probe.LoginReady or state.status ~= "running" or not record then
        return
    end
    local spellID = tonumber(record.spellID)
    local family = probe.WW[spellID] and "WW"
        or probe.Cleave[spellID] and "Cleave"
        or spellID == 6603 and "White" or nil
    if not family then
        return
    end
    if eventName ~= "SPELL_CAST_EVENT"
        and eventName ~= "SPELL_QUEUE_EVENT"
        and eventName ~= "SPELL_GO_SELF"
        and eventName ~= "SPELL_FAILED_SELF"
        and eventName ~= "SPELL_DAMAGE_EVENT_SELF"
        and eventName ~= "SPELL_MISS_SELF"
        and eventName ~= "AUTO_ATTACK_SELF"
        and eventName ~= "UNIT_CASTEVENT" then
        return
    end
    local eventRow = {
        sequence = record.sequence, time = record.time,
        phase = state.phase, event = eventName,
        family = family, spellID = spellID,
        castSucceeded = record.castSucceeded,
        castType = record.castType,
        castKind = record.castKind,
        queueEventCode = record.queueEventCode,
        targetGUID = record.targetGUID,
        amount = record.amount,
        spellResult = record.spellResult,
    }
    if table.getn(state.events) < 96 then
        table.insert(state.events, eventRow)
    end
    if state.phase == "b_wait_accept" and family == "Cleave"
        and eventName == "SPELL_CAST_EVENT" then
        if record.castSucceeded == true and tonumber(record.castType) == 2 then
            state.b.queueAcceptedAt = tonumber(record.time) or GetTime()
            state.b.acceptSequence = record.sequence
            state.phase = "b_reentry_ready"
            probe.Guide("B/2：顺劈 queue 已接受。请立刻再按一次同一键，测试宏重入。")
        elseif record.castSucceeded == false then
            state.b.clientRejected = true
            probe.Guide("B/2：顺劈 client 拒绝；等待本次观察结束后重试。")
        end
    elseif state.phase == "b_reentry_ready" and family == "Cleave"
        and (eventName == "SPELL_GO_SELF"
            or eventName == "SPELL_DAMAGE_EVENT_SELF"
            or eventName == "SPELL_MISS_SELF") then
        state.b.queueExecutedBeforeReentry = true
    elseif state.phase == "b_reentry_ready" and family == "Cleave"
        and eventName == "SPELL_QUEUE_EVENT"
        and (tonumber(record.queueEventCode) == 1
            or tonumber(record.queueEventCode) == 3
            or tonumber(record.queueEventCode) == 5) then
        state.b.queuePoppedBeforeReentry = true
    elseif state.phase == "b_observe" and family == "Cleave" then
        if eventName == "SPELL_GO_SELF" then
            state.b.cleaveGoAfterReentry = true
            state.b.cleaveGoSequence = record.sequence
        elseif eventName == "SPELL_QUEUE_EVENT"
            and (tonumber(record.queueEventCode) == 1
                or tonumber(record.queueEventCode) == 3
                or tonumber(record.queueEventCode) == 5) then
            state.b.queuePoppedAfterReentry = true
            state.b.queuePopSequence = record.sequence
        end
    end
end

function probe.Finish(incompleteReason)
    local state = probe.State()
    local logger = BrainOfCat.CalibrationLogger
    local terminalEvent = incompleteReason
        and "CALIBRATION_CONTRA_PROBE_INCOMPLETE"
        or "CALIBRATION_CONTRA_PROBE_COMPLETED"
    local marker = probe.Marker(terminalEvent, {
        a = state.a, b = state.b, priorBAttempts = state.bAttempts,
        eventCount = table.getn(state.events),
        incompleteReason = incompleteReason,
        expectedEvidence = "typed_client_queue_GO_result_and_two_press_timing",
    })
    if logger and type(logger.ProtectCompletedTrial) == "function" then
        logger.ProtectCompletedTrial(
            state.runId, 2, state.bFirstSequence or state.a.endSequence,
            marker and marker.sequence or nil
        )
    end
    state.status = "awaiting_export_reload"
    state.phase = incompleteReason and "incomplete" or "complete"
    state.incompleteReason = incompleteReason
    probe.Guide(incompleteReason
        and "本轮 6 次仍未采到队列重入；原因已记录。现在 /reload 保存日志，后端会诊断。"
        or "采集窗口结束。现在只输入一次 /reload 保存日志；无需继续按宏。")
end

function probe.Poll()
    local state = probe.State()
    if not probe.LoginReady or state.status ~= "running" then
        return
    end
    local now = GetTime()
    if state.phase == "a_observe" and now - state.a.pressedAt
        >= probe.ObservationSeconds then
        local marker = probe.Marker("CALIBRATION_CONTRA_PROBE_A_WINDOW_END", {
            a = state.a, eventCount = table.getn(state.events),
        })
        state.a.endSequence = marker and marker.sequence or nil
        local logger = BrainOfCat.CalibrationLogger
        if logger and type(logger.ProtectCompletedTrial) == "function" then
            logger.ProtectCompletedTrial(
                state.runId, 1, state.a.startSequence, state.a.endSequence
            )
        end
        state.phase = "b_queue_ready"
        probe.Guide("A/2 已记录。B/2：旋风斩可在冷却中；怒气至少 37 后按一次同一键，仅排顺劈。")
    elseif state.phase == "b_wait_accept"
        and now - state.b.queuePressedAt >= 1.5 then
        state.b.acceptTimeout = true
        state.phase = "b_queue_ready"
        probe.Guide("B/2 没看到顺劈 client 接受；请等怒气与挥击窗口合适后再按，失败原因已记日志。")
    elseif state.phase == "b_reentry_ready"
        and (state.b.queueExecutedBeforeReentry
            or state.b.queuePoppedBeforeReentry) then
        state.b.reentryMissed = true
        state.phase = "b_queue_ready"
        probe.Guide("B/2 排队在重入前已执行或弹出；再按同一键重试一次，需更快按第二下。")
    elseif state.phase == "b_observe"
        and now - state.b.reentryAt >= probe.ObservationSeconds then
        probe.Finish()
    end
end

function probe.Status()
    local state = probe.State()
    probe.Guide("状态=" .. tostring(state.status)
        .. "；阶段=" .. tostring(state.phase)
        .. "；已采事件=" .. tostring(state.events
            and table.getn(state.events) or 0)
        .. "。" )
end

function probe.Abort()
    local state = probe.State()
    if state.status ~= "running" then
        probe.Print("没有运行中的探针。")
        return
    end
    probe.Marker("CALIBRATION_CONTRA_PROBE_ABORTED", {
        reason = "user_requested", eventCount = table.getn(state.events),
    })
    state.status = "aborted"
    state.phase = "aborted"
    local tasks = BrainOfCat.CalibrationTasks
    if tasks and type(tasks.HideGuide) == "function" then
        tasks.HideGuide()
    end
    probe.Print("已中止；此前证据保留。")
end

function probe.InstallHooks()
    local tasks = BrainOfCat.CalibrationTasks
    if not tasks or probe.HooksInstalled then
        return
    end
    probe.OriginalOneKey = tasks.OneKey
    probe.OriginalContext = tasks.GetRecordContext
    probe.OriginalIsActive = tasks.IsActive
    probe.OriginalObserved = tasks.OnObservedEvent
    tasks.OneKey = function()
        if probe.State().status == "running" then
            return probe.Press()
        elseif probe.State().status == "awaiting_export_reload" then
            probe.Guide("探针已完成；现在只输入一次 /reload 保存日志。")
            return true
        end
        return probe.OriginalOneKey()
    end
    tasks.GetRecordContext = function()
        return probe.Context() or probe.OriginalContext()
    end
    tasks.IsActive = function()
        return probe.State().status == "running"
            or probe.OriginalIsActive()
    end
    tasks.OnObservedEvent = function(eventName, record)
        probe.OnObservedEvent(eventName, record)
        return probe.OriginalObserved(eventName, record)
    end
    probe.HooksInstalled = true
end

SLASH_BRAINOFCATCONTRAQUEUEPROBE1 = "/bocprobe"
SlashCmdList["BRAINOFCATCONTRAQUEUEPROBE"] = function(message)
    local command = string.lower(tostring(message or ""))
    command = string.gsub(command, "^%s+", "")
    command = string.gsub(command, "%s+$", "")
    if command == "start" then
        probe.Start()
    elseif command == "status" then
        probe.Status()
    elseif command == "abort" then
        probe.Abort()
    else
        probe.Print("用法：/bocprobe start | status | abort；按键仍用原 BoC标定 宏。")
    end
end

probe.Frame = CreateFrame("Frame", "BrainOfCatContraMacroQueueProbeFrame")
probe.Frame:RegisterEvent("PLAYER_LOGIN")
probe.Frame:SetScript("OnEvent", function()
    if event == "PLAYER_LOGIN" then
        probe.Frame:UnregisterEvent("PLAYER_LOGIN")
        probe.LoginReady = true
        local state = probe.State()
        if state.status == "running" then
            state.status = "interrupted_by_reload"
            state.phase = "interrupted"
            probe.Guide("中途 /reload 打断探针，已有日志保留。输入 /bocprobe start 重新采集。")
        elseif state.status == "awaiting_export_reload" then
            state.status = "exported_reload_seen"
            probe.Guide("探针日志已由 /reload 写盘；游戏内无需再按键。")
        end
    end
end)
probe.Frame:SetScript("OnUpdate", function()
    probe.Poll()
end)
probe.InstallHooks()
