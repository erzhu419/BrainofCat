-- Fury timer calibration campaign kept outside CalibrationTasks.lua so the
-- Vanilla outer-chunk local and closure-upvalue limits remain unchanged.
-- All protected actions are issued only from timer.Press(), reached through
-- the existing hardware macro body: /boccal press.
local timer = {}

BrainOfCat.TimerCalibrationCampaign = timer

timer.SchemaVersion = 1
timer.CampaignID = "warrior_fury_timer_campaign_v1"
timer.StageTimer = "timer_transitions"
timer.StageSwing = "dual_wield_intervals"
timer.StageHaste = "flurry_haste_rescale"
timer.StageQueue = "heroic_strike_queue_target"
timer.StageRestore = "restore_original_loadout"
timer.RequiredChains = 3
timer.RequiredIntervals = 3
timer.PollInterval = 0.10
timer.MonotonicTolerance = 0.08
timer.ZeroTolerance = 0.03
timer.RetryEndTolerance = 0.15
timer.SilentRetryObservationSeconds = 0.35
timer.FirstNonzeroTimeout = 0.75
timer.LongCooldownMinimum = 2.0
timer.QueueEarlyMinimum = 1.20
timer.QueueObservationMaximum = 4.50
timer.QueueOutcomeTimeout = 6.00
timer.SpellOrder = { "sunder", "bloodthirst" }
timer.Spells = {
    sunder = {
        key = "sunder",
        name = "破甲攻击",
        rage = 15,
        timerKind = "gcd_only",
        retryRequired = false,
        ids = { [7386] = true, [7405] = true, [8380] = true,
            [11596] = true, [11597] = true },
    },
    bloodthirst = {
        key = "bloodthirst",
        name = "嗜血",
        rage = 30,
        timerKind = "gcd_and_cooldown",
        retryRequired = true,
        ids = { [23881] = true, [23892] = true, [23893] = true,
            [23894] = true },
    },
}
timer.FlurrySpellIDs = {
    [12966] = true, [12967] = true, [12968] = true,
    [12969] = true, [12970] = true,
}
timer.FlurryTexture = "Ability_GhoulFrenzy"
timer.CalibrationMainHandItemID = 18832
timer.CalibrationOffHandItemID = 19866
timer.HeroicStrikeSpellIDs = {
    [78] = true, [284] = true, [285] = true, [1608] = true,
    [11564] = true, [11565] = true, [11566] = true,
    [11567] = true, [25286] = true,
}
timer.HeroicStrikeTextureFragment = "Ability_Rogue_Ambush"
timer.SpellbookSlots = {}

function timer.Print(text)
    if DEFAULT_CHAT_FRAME and type(DEFAULT_CHAT_FRAME.AddMessage) == "function" then
        DEFAULT_CHAT_FRAME:AddMessage(
            "|cff6bc7e0BrainOfCat 标定：|r" .. tostring(text)
        )
    end
    local timerDebug = BrainOfCat and BrainOfCat.TimerCalibrationDebug
    if type(timer.RefreshGuide) == "function"
        and not (timerDebug and timerDebug.InDebugPrint == true) then
        timer.RefreshGuide(text)
    end
end

function timer.Database()
    if type(BrainOfCatCharacterDB) ~= "table" then
        BrainOfCatCharacterDB = {}
    end
    BrainOfCatCharacterDB.schemaVersion = 1
    if type(BrainOfCatCharacterDB.timerCalibrationCampaign) ~= "table" then
        BrainOfCatCharacterDB.timerCalibrationCampaign = {
            schemaVersion = timer.SchemaVersion,
            campaignId = timer.CampaignID,
            status = "idle",
        }
    end
    local state = BrainOfCatCharacterDB.timerCalibrationCampaign
    state.schemaVersion = timer.SchemaVersion
    state.campaignId = timer.CampaignID
    return state
end

function timer.GuideStateKey(state)
    local values = {
        tostring(state.status),
        tostring(state.stage),
        tostring(state.spellIndex),
    }
    if state.stage == timer.StageTimer then
        local descriptor, key = timer.CurrentSpellDescriptor(state)
        local progress = state.spells and state.spells[key] or {}
        local attempt = state.attempt
        table.insert(values, tostring(descriptor and descriptor.name))
        table.insert(values, tostring(progress.completed or 0))
        table.insert(values, tostring(attempt and attempt.attempt))
        table.insert(values, tostring(attempt and attempt.firstNonzeroAt ~= nil))
        table.insert(values, tostring(attempt and attempt.retryWindowReady == true))
        table.insert(values, tostring(attempt and attempt.retryRequested == true))
    elseif state.stage == timer.StageSwing then
        local stage = state.stageB or {}
        table.insert(values, tostring(stage.substep))
        table.insert(values, tostring(stage.collectionStarted == true))
        table.insert(values, tostring(stage.mainIntervals or 0))
        table.insert(values, tostring(stage.offIntervals or 0))
        table.insert(values, tostring(stage.postRestartMain == true))
        table.insert(values, tostring(stage.postRestartOff == true))
    elseif state.stage == timer.StageHaste then
        local stage = state.stageC or {}
        table.insert(values, tostring(stage.substep))
        table.insert(values, tostring(stage.autoAttackConfirmed == true))
        table.insert(values, tostring(stage.criticalWhiteSeen == true))
        table.insert(values, tostring(stage.addedSeen == true))
        table.insert(values, tostring(stage.removedSeen == true))
        table.insert(values, tostring(stage.mainBoundaryCount or 0))
        table.insert(values, tostring(stage.offBoundaryCount or 0))
        table.insert(values, tostring(stage.postRemovalMain == true))
        table.insert(values, tostring(stage.postRemovalOff == true))
    elseif state.stage == timer.StageQueue then
        local stage = state.stageD or {}
        table.insert(values, tostring(stage.subtest))
        table.insert(values, tostring(stage.substep))
        table.insert(values, tostring(stage.cancelAttempt or 0))
        table.insert(values, tostring(stage.cancelCompleted == true))
        table.insert(values, tostring(stage.targetSwitchStatus))
    elseif state.stage == timer.StageRestore then
        local stage = state.stageRestore or {}
        table.insert(values, tostring(stage.substep))
        table.insert(values, tostring(state.loadoutRestored == true))
    end
    return table.concat(values, "|")
end

function timer.GuideText(state, instruction)
    if state.recoveryOnly and state.status == "awaiting_export_reload" then
        return "BrainOfCat Timer v1 阶段 D 修复已完成",
            "D/4 已补采 · 原武器已恢复 · 等待最终保存",
            instruction or "现在只输入一次 /reload；Windows 会把本次 D/4 修复日志与前一份 A-C 冻结 bundle 合并。"
    elseif state.recoveryOnly and state.status == "exported_reload_seen" then
        return "BrainOfCat Timer v1 阶段 D 修复已写盘",
            "D/4 已补采 · 最终 /reload 已完成",
            instruction or "Windows 后台正在合并前一份 A-C bundle 与本次 D/4 修复数据；游戏内无需再操作。"
    elseif state.status == "awaiting_export_reload" then
        return "BrainOfCat Timer v1 四阶段已完成",
            "4/4 · 原武器已恢复 · 等待最终保存",
            instruction or "现在只输入一次 /reload；不要继续按宏。数据写盘后由 Windows 后台自动导入。"
    elseif state.status == "exported_reload_seen" then
        return "BrainOfCat Timer v1 已写盘",
            "4/4 · 最终 /reload 已完成",
            instruction or "Windows 后台正在自动导入和解码；游戏内无需再操作。"
    elseif state.status == "aborted" then
        return "BrainOfCat Timer v1 已中止",
            "现有日志已保留 · 原武器已恢复",
            instruction or "需要重新采集时，选中木桩后输入 /boccal timer。"
    elseif state.status ~= "running" then
        return "BrainOfCat Timer v1 四阶段标定已就绪",
            "模块已加载 · 0/4 · A计时链 → B双持间隔 → C乱舞重标度 → D英勇打击队列",
            instruction or "选中木桩输入 /boccal timer，随后只用 BoC标定 宏；提示挂机/不要按就停手，提示下一次按键再按。\nB 阶段自动换标定双持，收尾自动恢复原武器；中途不 /reload，最终只 /reload 一次。"
    end

    if state.stage == timer.StageTimer then
        local descriptor, key = timer.CurrentSpellDescriptor(state)
        local progress = state.spells and state.spells[key] or {}
        local attempt = state.attempt
        local action = instruction
        if not action and attempt then
            if attempt.retryRequired and attempt.retryWindowReady
                and not attempt.retryRequested then
                action = "GCD 已归零且嗜血仍在冷却；现在按一次，只做 cooldown-active 失败重试。"
            elseif attempt.retryRequested then
                action = "失败重试已提交；停止按键，等待拒绝证据并让 timer 自动归零。"
            elseif attempt.retryRequired and attempt.firstNonzeroAt then
                action = "嗜血 6 秒冷却已建立；先停手，等待 GCD 归零后顶部再提示按键。"
            elseif attempt.firstNonzeroAt then
                action = "已观察到 GCD timer；停止按键，等待自动归零并计数。"
            else
                action = "动作已提交；停止按键，等待 cast、START、GO、cooldown 与首次非零 timer。"
            end
        elseif not action then
            action = "选中木桩；怒气足够且 timer 归零后按一次 BoC标定，开始第 "
                .. tostring((tonumber(progress.completed) or 0) + 1) .. "/"
                .. tostring(timer.RequiredChains) .. " 条链。"
        end
        return "BrainOfCat Timer v1 · 阶段 A/4 计时链",
            tostring(descriptor and descriptor.name or "当前技能") .. " "
                .. tostring(progress.completed or 0) .. "/"
                .. tostring(timer.RequiredChains)
                .. " · 观察中=" .. tostring(attempt ~= nil),
            action
    elseif state.stage == timer.StageSwing then
        local stage = state.stageB or {}
        local action = instruction
        if not action and stage.substep == "collect" then
            action = stage.collectionStarted
                and "挂机收集主副手连续间隔，不要继续按键；若提示乱舞/攻速污染，再按一次取消。"
                or "下一次按键开启自动攻击；随后挂机，主副手间隔会自动记录。"
        elseif not action and stage.substep == "stop_pending" then
            action = "主副手各 3 个间隔已完成；下一次按键只停止自动攻击。"
        elseif not action and stage.substep == "start_pending" then
            action = "下一次按键只重新开启自动攻击。"
        elseif not action and stage.substep == "verify_restart" then
            action = "自动攻击已重启；停止按键，等待主手和副手各一个新锚点。"
        end
        return "BrainOfCat Timer v1 · 阶段 B/4 双持间隔",
            "主手 " .. tostring(stage.mainIntervals or 0) .. "/"
                .. tostring(timer.RequiredIntervals) .. " · 副手 "
                .. tostring(stage.offIntervals or 0) .. "/"
                .. tostring(timer.RequiredIntervals) .. " · "
                .. tostring(stage.substep or "准备"),
            action or "按顶部当前步骤继续。"
    elseif state.stage == timer.StageHaste then
        local stage = state.stageC or {}
        local action = instruction
        if not action and not stage.autoAttackConfirmed then
            action = "下一次按键只确认自动攻击开启；随后挂机等待完整自然乱舞周期。"
        elseif not action and stage.substep == "reload_wait_live_flurry_end" then
            action = "等待 /reload 前残留的乱舞自然结束；结束后按一次，再采全新周期。"
        elseif not action and stage.substep == "wait_flurry_exhaustion" then
            action = "保持挂机，不要按键也不要取消乱舞；等待乱舞自然耗尽。"
        elseif not action and stage.substep == "wait_post_removal_swings" then
            action = "保持挂机；等待乱舞移除后的主手、副手锚点。"
        elseif not action and stage.substep == "wait_speed_restore" then
            action = "保持挂机；等待主副手攻速恢复基线。"
        elseif not action then
            action = "保持自动攻击挂机；等待白字暴击、乱舞加入、耗尽和攻速恢复，不要继续按键。"
        end
        return "BrainOfCat Timer v1 · 阶段 C/4 乱舞重标度",
            "暴击=" .. tostring(stage.criticalWhiteSeen == true)
                .. " · 加入/移除=" .. tostring(stage.addedSeen == true)
                .. "/" .. tostring(stage.removedSeen == true)
                .. " · 边界 MH/OH=" .. tostring(stage.mainBoundaryCount or 0)
                .. "/" .. tostring(stage.offBoundaryCount or 0),
            action
    elseif state.stage == timer.StageQueue then
        local stage = state.stageD or {}
        local action = instruction
        if not action and stage.substep == "cancel_queue_press" then
            action = "保持至少 " .. tostring(timer.HeroicStrikeRageCost())
                .. " 怒气；主手进入 early queue 窗口后按一次，提交英勇打击。"
        elseif not action and stage.substep == "cancel_wait_accept" then
            action = "queue 已提交；停止按键，等待 on-swing 接受。"
        elseif not action and stage.substep == "cancel_second_press" then
            action = "queue 已接受；下一次按键会按 Cat/Cat2 实际路径清目标并立即选回同一目标，取消英勇打击。"
        elseif not action and stage.substep == "cancel_observe" then
            action = "停止按键；等待下一主手明确成为 6603 白字（此前无 HS GO/result）及副手继续。"
        elseif not action and stage.substep == "target_queue_press" then
            action = "可选 D2：保持目标 A；下一次按键对 A early queue。"
        elseif not action and stage.substep == "target_wait_accept" then
            action = "停止按键，等待目标 A 上的 queue 接受。"
        elseif not action and stage.substep == "target_switch_press" then
            action = "下一次按键只从目标 A 切换到目标 B。"
        elseif not action and stage.substep == "target_wait_change" then
            action = "停止按键，等待目标切换事件。"
        elseif not action and stage.substep == "target_wait_outcome" then
            action = "停止按键；等待下一主手并自动判断 queue 的最终目标/清除规则。"
        end
        return state.recoveryOnly
                and "BrainOfCat Timer v1 · 阶段 D/4 修复采集"
                or "BrainOfCat Timer v1 · 阶段 D/4 英勇打击队列",
            tostring(stage.subtest == "target_switch" and "D2 目标切换" or "D1 queue→cancel")
                .. " · " .. tostring(stage.substep or "准备")
                .. " · cancel=" .. tostring(stage.cancelCompleted == true),
            action or "按顶部当前步骤继续。"
    elseif state.stage == timer.StageRestore then
        local restore = state.stageRestore or {}
        local action = instruction
        if not action and restore.substep == "stop_attack" then
            action = "下一次按键只停止自动攻击；之后继续用同一键恢复原武器。"
        elseif not action then
            action = "继续按同一个 BoC标定 键，逐件恢复并核对原武器；完成后只 /reload 一次。"
        end
        return state.recoveryOnly
                and "BrainOfCat Timer v1 · 阶段 D 修复收尾"
                or "BrainOfCat Timer v1 · 收尾恢复装备",
            (state.recoveryOnly and "阶段 D 补采完成 · "
                or "四阶段采集完成 · ")
                .. tostring(restore.substep or "核对")
                .. " · 已恢复=" .. tostring(state.loadoutRestored == true),
            action
    end

    return "BrainOfCat Timer v1",
        "状态=" .. tostring(state.status) .. " · 阶段=" .. tostring(state.stage),
        instruction or "输入 /boccal timerstatus 查看状态。"
end

function timer.RefreshGuide(instruction, force)
    local tasks = BrainOfCat and BrainOfCat.CalibrationTasks or nil
    if type(tasks) ~= "table" or type(tasks.ShowGuide) ~= "function" then
        return false
    end
    local state = timer.Database()
    local stateKey = timer.GuideStateKey(state)
    if type(instruction) == "string" and instruction ~= "" then
        timer.GuideInstruction = instruction
        timer.GuideInstructionStateKey = stateKey
    elseif timer.GuideInstructionStateKey == stateKey then
        instruction = timer.GuideInstruction
    else
        timer.GuideInstruction = nil
        timer.GuideInstructionStateKey = nil
    end
    local title, progress, action = timer.GuideText(state, instruction)
    local signature = tostring(title) .. "\031" .. tostring(progress)
        .. "\031" .. tostring(action)
    if not force and signature == timer.LastGuideSignature then
        return false
    end
    tasks.ShowGuide(title, progress, action)
    timer.LastGuideSignature = signature
    return true
end

function timer.HideGuide()
    local tasks = BrainOfCat and BrainOfCat.CalibrationTasks or nil
    if type(tasks) ~= "table" or type(tasks.HideGuide) ~= "function" then
        return false
    end
    tasks.HideGuide()
    timer.LastGuideSignature = nil
    return true
end

function timer.IsActive()
    return timer.Database().status == "running"
end

function timer.OwnsPress()
    local status = timer.Database().status
    return status == "running" or status == "awaiting_export_reload"
end

function timer.NewRunID(state)
    state.runCounter = (tonumber(state.runCounter) or 0) + 1
    return "timer-campaign-" .. tostring(UnitName("player") or "player")
        .. "-" .. tostring(math.floor(GetTime() * 1000))
        .. "-" .. tostring(state.runCounter)
end

function timer.NewRecoveryRunID(state)
    state.runCounter = (tonumber(state.runCounter) or 0) + 1
    return "timer-recovery-" .. tostring(UnitName("player") or "player")
        .. "-" .. tostring(math.floor(GetTime() * 1000))
        .. "-" .. tostring(state.runCounter)
end

function timer.CurrentTargetGUID()
    local exists, guid = UnitExists("target")
    if exists and not guid and type(UnitGUID) == "function" then
        guid = UnitGUID("target")
    end
    return exists and guid or nil
end

function timer.TargetReady()
    local guid = timer.CurrentTargetGUID()
    if not guid then
        timer.Print("请先选中一个可攻击的训练假人，再按 BoC标定。")
        return false
    end
    if type(UnitCanAttack) == "function"
        and not UnitCanAttack("player", "target") then
        timer.Print("当前目标不可攻击；请选中训练假人。")
        return false
    end
    return true
end

function timer.SpellMatches(descriptor, spellID)
    return descriptor and descriptor.ids[tonumber(spellID)] == true
end

function timer.CurrentSpellDescriptor(state)
    local key = timer.SpellOrder[tonumber(state.spellIndex) or 1]
    return timer.Spells[key], key
end

function timer.RawSpellbookCooldown(spellName)
    local selected = {
        spellName = spellName,
        provenance = "OBSERVED_GAME_API_GETSPELLCOOLDOWN",
    }
    if type(GetSpellName) ~= "function" or type(GetSpellCooldown) ~= "function" then
        selected.status = "MISSING_API"
        return selected
    end
    local bookType = BOOKTYPE_SPELL or "spell"
    local cachedSlot = tonumber(timer.SpellbookSlots[spellName])
    if cachedSlot then
        local cachedName, cachedRank = GetSpellName(cachedSlot, bookType)
        if cachedName == spellName then
            local startTime, duration, enabled =
                GetSpellCooldown(cachedSlot, bookType)
            if type(startTime) == "number" and type(duration) == "number" then
                local remaining = duration - (GetTime() - startTime)
                if remaining < 0 then
                    remaining = 0
                end
                selected.status = "OBSERVED"
                selected.spellbookSlot = cachedSlot
                selected.rank = cachedRank
                selected.start = startTime
                selected.duration = duration
                selected.enabled = enabled
                selected.enabledStatus = enabled == nil and "MISSING_FROM_API"
                    or "OBSERVED"
                selected.remaining = remaining
                return selected
            end
        end
        timer.SpellbookSlots[spellName] = nil
    end
    local index = 1
    while index <= 1024 do
        local learnedName, learnedRank = GetSpellName(index, bookType)
        if not learnedName then
            break
        end
        if learnedName == spellName then
            local startTime, duration, enabled = GetSpellCooldown(index, bookType)
            if type(startTime) == "number" and type(duration) == "number" then
                local remaining = duration - (GetTime() - startTime)
                if remaining < 0 then
                    remaining = 0
                end
                if selected.remaining == nil or remaining > selected.remaining
                    or (remaining == selected.remaining
                        and duration > (selected.duration or 0)) then
                    selected.status = "OBSERVED"
                    selected.spellbookSlot = index
                    selected.rank = learnedRank
                    selected.start = startTime
                    selected.duration = duration
                    selected.enabled = enabled
                    selected.enabledStatus = enabled == nil and "MISSING_FROM_API"
                        or "OBSERVED"
                    selected.remaining = remaining
                end
            end
        end
        index = index + 1
    end
    if selected.status == nil then
        selected.status = "MISSING_SPELLBOOK_ENTRY"
    else
        timer.SpellbookSlots[spellName] = selected.spellbookSlot
    end
    return selected
end

function timer.TimerSnapshot(descriptor)
    local snapshot = {
        capturedAt = GetTime(),
        targetGUID = timer.CurrentTargetGUID(),
        spell = descriptor and descriptor.name or nil,
    }
    snapshot.spellbook = timer.RawSpellbookCooldown(descriptor.name)
    snapshot.cat2GCD = {
        provenance = "RECONSTRUCTED_CAT2_TIMER",
        status = "MISSING_API",
    }
    if type(Cat2) == "table" and type(Cat2.GetLeftGCD) == "function" then
        local succeeded, value = pcall(Cat2.GetLeftGCD)
        if succeeded and type(value) == "number" then
            snapshot.cat2GCD.status = "RECONSTRUCTED"
            snapshot.cat2GCD.remaining = value
        end
    end
    snapshot.cat2SpellCooldown = {
        provenance = "RECONSTRUCTED_CAT2_HELPER",
        status = "MISSING_API",
    }
    if type(Cat2) == "table" and type(Cat2.GetSpellCooldown) == "function" then
        local succeeded, value = pcall(Cat2.GetSpellCooldown, descriptor.name)
        if succeeded and type(value) == "number" then
            snapshot.cat2SpellCooldown.status = "RECONSTRUCTED"
            snapshot.cat2SpellCooldown.remaining = value
        end
    end
    return snapshot
end

function timer.TimerRemaining(descriptor, snapshot)
    local spellbook = snapshot and snapshot.spellbook
        and tonumber(snapshot.spellbook.remaining) or 0
    local gcd = snapshot and snapshot.cat2GCD
        and tonumber(snapshot.cat2GCD.remaining) or 0
    if descriptor.timerKind == "gcd_only" then
        return math.max(spellbook, gcd)
    end
    local cat2Spell = snapshot and snapshot.cat2SpellCooldown
        and tonumber(snapshot.cat2SpellCooldown.remaining) or 0
    return math.max(spellbook, cat2Spell, gcd)
end

function timer.TimerBaselineReady(descriptor, snapshot, attempt)
    if not descriptor then
        return false
    end
    if descriptor.timerKind == "gcd_only" then
        return true
    end
    if not attempt or not attempt.goSeen then
        return false
    end
    local spellbookRemaining = snapshot and snapshot.spellbook
        and tonumber(snapshot.spellbook.remaining) or 0
    local spellbookDuration = snapshot and snapshot.spellbook
        and tonumber(snapshot.spellbook.duration) or 0
    local cat2SpellRemaining = snapshot and snapshot.cat2SpellCooldown
        and tonumber(snapshot.cat2SpellCooldown.remaining) or 0
    return (spellbookDuration > timer.LongCooldownMinimum
            and spellbookRemaining > timer.ZeroTolerance)
        or cat2SpellRemaining > timer.LongCooldownMinimum
end

function timer.AttackSnapshot()
    local now = GetTime()
    local mainSpeed, offSpeed = nil, nil
    if type(UnitAttackSpeed) == "function" then
        mainSpeed, offSpeed = UnitAttackSpeed("player")
    end
    local mainRemaining = nil
    if type(Cat2) == "table" and type(Cat2.GetMainHandLeft) == "function" then
        local succeeded, value = pcall(Cat2.GetMainHandLeft)
        if succeeded and type(value) == "number" then
            mainRemaining = value
        end
    end
    return {
        capturedAt = now,
        mainHandSpeed = mainSpeed,
        offHandSpeed = offSpeed,
        mainHandRemaining = mainRemaining,
        mainHandRemainingProvenance = "RECONSTRUCTED_CAT2_TIMER",
        mainHandNextDeadline = mainRemaining and now + mainRemaining or nil,
        mainHandNextDeadlineProvenance = mainRemaining
            and "RECONSTRUCTED_CAT2_TIMER_PLUS_CAPTURE_TIME" or "MISSING",
        offHandRemaining = nil,
        offHandRemainingProvenance = "MISSING_UNTIL_FIRST_OFFHAND_ANCHOR",
        offHandNextDeadline = nil,
        offHandNextDeadlineProvenance =
            "MISSING_UNTIL_FIRST_OFFHAND_ANCHOR",
    }
end

function timer.FindFlurry()
    if type(UnitBuff) ~= "function" then
        return false, nil, nil, nil
    end
    local slot = 1
    while slot <= 40 do
        local texture, stacks, _, spellID = UnitBuff("player", slot)
        if not texture then
            break
        end
        local textureMatches = type(texture) == "string"
            and string.find(texture, timer.FlurryTexture, 1, true) ~= nil
        if timer.FlurrySpellIDs[tonumber(spellID)] or textureMatches then
            return true, slot, tonumber(spellID), tonumber(stacks)
        end
        slot = slot + 1
    end
    return false, nil, nil, nil
end

function timer.VerifiedFlurryCancelHandle(stage, liveLuaSlot)
    local luaSlot = tonumber(stage.pendingHasteAuraLuaSlot)
    local cancelSlot = tonumber(stage.pendingHasteCancelSlot)
    if not luaSlot or not cancelSlot or type(UnitBuff) ~= "function" then
        return nil, luaSlot, nil, nil
    end
    if liveLuaSlot and luaSlot ~= tonumber(liveLuaSlot) then
        return nil, luaSlot, nil, nil
    end
    local texture, _, _, spellID = UnitBuff("player", luaSlot)
    local textureMatches = type(texture) == "string"
        and string.find(texture, timer.FlurryTexture, 1, true) ~= nil
    if not timer.FlurrySpellIDs[tonumber(spellID)] and not textureMatches then
        return nil, luaSlot, texture, tonumber(spellID)
    end
    return cancelSlot, luaSlot, texture, tonumber(spellID)
end

function timer.AttackSpeedsMatch(stage)
    if type(UnitAttackSpeed) ~= "function" then
        return false, nil, nil
    end
    local mainSpeed, offSpeed = UnitAttackSpeed("player")
    if not stage.lockedMainSpeed or not stage.lockedOffSpeed then
        return true, mainSpeed, offSpeed
    end
    local mainMatches = mainSpeed
        and math.abs(mainSpeed - stage.lockedMainSpeed) <= 0.02
    local offMatches = offSpeed
        and math.abs(offSpeed - stage.lockedOffSpeed) <= 0.02
    return mainMatches and offMatches, mainSpeed, offSpeed
end

function timer.ResetSwingContinuity(stage)
    stage.lastMainAnchor = nil
    stage.lastOffAnchor = nil
end

function timer.CancelSwingStageHasteFromPress(state)
    local stage = state.stageB
    local flurryVisible, flurrySlot, flurrySpellID, flurryStacks = timer.FindFlurry()
    local cancelSlot, verifiedLuaSlot, verifiedTexture, verifiedSpellID =
        timer.VerifiedFlurryCancelHandle(stage, flurryVisible and flurrySlot or nil)
    local cancelSpellID = flurryVisible and flurrySpellID
        or stage.pendingHasteAuraSpellID
    local typedFlurryActive = stage.flurryActive == true
        or timer.FlurrySpellIDs[tonumber(stage.pendingHasteAuraSpellID)] == true
    if not cancelSlot and not flurryVisible and not typedFlurryActive then
        return false
    end
    local directAttempted = false
    local directSucceeded = false
    local directError = nil
    if cancelSlot and type(CancelPlayerBuff) == "function" then
        directAttempted = true
        directSucceeded, directError = pcall(CancelPlayerBuff, cancelSlot)
    end
    local visibleAfterDirect = timer.FindFlurry()
    local directActuallyRemoved = directAttempted and not visibleAfterDirect
    local fallbackAttempted = false
    local fallbackSucceeded = false
    local fallbackError = nil
    if (visibleAfterDirect or typedFlurryActive) and type(Cat2) == "table"
        and type(Cat2.CancelBuffByName) == "function" then
        fallbackAttempted = true
        fallbackSucceeded, fallbackError = pcall(Cat2.CancelBuffByName, "乱舞")
    end
    local visibleAfterFallback = timer.FindFlurry()
    local attempted = directAttempted or fallbackAttempted
    local confirmed = attempted and not visibleAfterFallback
    if confirmed then
        stage.flurryActive = false
    end
    timer.Marker(
        "CALIBRATION_BUFF_CANCEL_REQUESTED",
        "dual_wield_speed_buff_cancel_requested",
        {
            buffSpellID = cancelSpellID,
            buffStacks = flurryStacks,
            cancelAuraSlot = cancelSlot,
            verifiedAuraLuaSlot = verifiedLuaSlot,
            verifiedAuraTexture = verifiedTexture,
            verifiedAuraSpellID = verifiedSpellID,
            actionRequestPath = directAttempted and "CancelPlayerBuff"
                or (fallbackAttempted and "Cat2.CancelBuffByName" or nil),
            cancelAttempted = attempted,
            directCancelAttempted = directAttempted,
            directCancelReturnedWithoutError = directSucceeded,
            directCancelError = directError and tostring(directError) or nil,
            visibleAfterDirectCancel = visibleAfterDirect == true,
            directActuallyRemoved = directActuallyRemoved == true,
            nameFallbackAttempted = fallbackAttempted,
            nameFallbackReturnedWithoutError = fallbackSucceeded,
            nameFallbackError = fallbackError and tostring(fallbackError) or nil,
            visibleAfterNameFallback = visibleAfterFallback == true,
            cancellationConfirmedByLiveScan = confirmed,
            finalRemoved = confirmed,
            hardwareTriggered = true,
        }
    )
    timer.ResetSwingContinuity(stage)
    timer.Print("阶段 B：本次按键只取消乱舞/攻速污染；等待移除及速度恢复后再按一次继续。")
    return attempted
end

function timer.SwingEnvironmentClean(state)
    local stage = state.stageB
    local flurryVisible = timer.FindFlurry()
    if not flurryVisible then
        stage.flurryActive = false
    end
    local speedsMatch, mainSpeed, offSpeed = timer.AttackSpeedsMatch(stage)
    if flurryVisible or stage.flurryActive == true then
        stage.pauseReason = "flurry_active"
        return false, stage.pauseReason, mainSpeed, offSpeed
    end
    if not speedsMatch then
        stage.pauseReason = "attack_speed_changed"
        return false, stage.pauseReason, mainSpeed, offSpeed
    end
    stage.pauseReason = nil
    stage.pendingHasteAuraLuaSlot = nil
    stage.pendingHasteCancelSlot = nil
    stage.pendingHasteAuraSpellID = nil
    return true, nil, mainSpeed, offSpeed
end

function timer.ObserveSwingAuraEvent(state, eventName, record)
    local stage = state.stageB
    if not stage then
        return
    end
    local spellID = tonumber(record and record.spellID)
    local isFlurry = timer.FlurrySpellIDs[spellID] == true
    if isFlurry then
        local liveVisible = timer.FindFlurry()
        if eventName == "BUFF_ADDED_SELF" then
            stage.flurryActive = true
            stage.pendingHasteAuraLuaSlot = record.auraLuaSlot
            stage.pendingHasteCancelSlot = record.auraSlot
            stage.pendingHasteAuraSpellID = spellID
        elseif eventName == "BUFF_REMOVED_SELF" then
            stage.flurryActive = liveVisible
                or (tonumber(record.stackCount) or 0) > 0
            if not stage.flurryActive then
                stage.pendingHasteAuraLuaSlot = nil
                stage.pendingHasteCancelSlot = nil
                stage.pendingHasteAuraSpellID = nil
            end
        end
    elseif eventName == "BUFF_ADDED_SELF" then
        local speedsMatch = timer.AttackSpeedsMatch(stage)
        if not speedsMatch then
            stage.pendingHasteAuraLuaSlot = record.auraLuaSlot
            stage.pendingHasteCancelSlot = record.auraSlot
            stage.pendingHasteAuraSpellID = spellID
        end
    end
    local clean, reason, mainSpeed, offSpeed = timer.SwingEnvironmentClean(state)
    if not clean then
        timer.ResetSwingContinuity(stage)
        timer.Marker(
            "CALIBRATION_SWING_ENVIRONMENT_PAUSED",
            "dual_wield_speed_environment_paused",
            {
                reason = reason,
                sourceEvent = eventName,
                sourceSequence = record and record.sequence or nil,
                buffSpellID = spellID,
                buffStacks = record and record.stackCount or nil,
                auraLuaSlot = record and record.auraLuaSlot or nil,
                auraSlot = record and record.auraSlot or nil,
                mainHandSpeed = mainSpeed,
                offHandSpeed = offSpeed,
            }
        )
        timer.Print("阶段 B：检测到乱舞/攻速变化；本段摆动不计数。按 BoC标定取消污染。")
    elseif stage.pauseReason == nil then
        timer.Marker(
            "CALIBRATION_SWING_ENVIRONMENT_RESUMED",
            "dual_wield_speed_environment_resumed",
            {
                sourceEvent = eventName,
                sourceSequence = record and record.sequence or nil,
                mainHandSpeed = mainSpeed,
                offHandSpeed = offSpeed,
            }
        )
    end
end

function timer.Marker(eventName, phase, extra)
    local logger = BrainOfCat.CalibrationLogger
    if type(logger) ~= "table" or type(logger.RecordMarker) ~= "function" then
        timer.RefreshGuide(nil)
        return nil
    end
    local state = timer.Database()
    local details = {
        schemaVersion = timer.SchemaVersion,
        phase = phase,
        campaignId = timer.CampaignID,
        campaignRunId = state.campaignRunId,
        status = state.status,
        stage = state.stage,
        spellIndex = state.spellIndex,
    }
    if type(extra) == "table" then
        for key, value in pairs(extra) do
            details[key] = value
        end
    end
    local record = logger.RecordMarker(eventName, details)
    timer.RefreshGuide(nil)
    return record
end

function timer.GetRecordContext()
    local state = timer.Database()
    if state.status ~= "running" then
        return nil
    end
    local trial = 1
    local requiredTrials = timer.RequiredIntervals
    local taskID = "warrior_fury_timer_dual_wield_v1"
    local completionKind = "dual_wield_swing_intervals"
    local campaignStep = 2
    if state.stage == timer.StageTimer then
        local descriptor, key = timer.CurrentSpellDescriptor(state)
        local progress = state.spells and state.spells[key] or nil
        trial = (progress and tonumber(progress.completed) or 0) + 1
        requiredTrials = timer.RequiredChains
        taskID = "warrior_fury_" .. tostring(key) .. "_timer_v1"
        completionKind = descriptor and descriptor.timerKind or "timer_transition"
        campaignStep = 1
    elseif state.stage == timer.StageHaste then
        taskID = "warrior_fury_flurry_haste_rescale_v1"
        completionKind = "flurry_haste_rescale"
        campaignStep = 3
    elseif state.stage == timer.StageQueue then
        taskID = "warrior_fury_heroic_strike_queue_v1"
        completionKind = "heroic_strike_queue_cancel_target"
        campaignStep = 4
    elseif state.stage == timer.StageRestore then
        taskID = "warrior_fury_timer_loadout_restore_v1"
        completionKind = "loadout_restore"
        campaignStep = 4
    end
    return {
        taskRunId = state.campaignRunId .. "-task-" .. taskID,
        taskId = taskID,
        completionKind = completionKind,
        trial = trial,
        requiredTrials = requiredTrials,
        campaignId = timer.CampaignID,
        campaignRunId = state.campaignRunId,
        campaignStep = campaignStep,
        campaignTaskCount = 4,
    }
end

function timer.GetTrackedCooldowns()
    if not timer.IsActive() or timer.Database().stage ~= timer.StageTimer then
        return {}
    end
    return {
        { key = "sunder", spellID = 11597, name = "破甲攻击" },
        { key = "bloodthirst", spellID = 23894, name = "嗜血" },
    }
end

function timer.ResetTimerAttempt(state)
    state.attempt = nil
    state.pollElapsed = 0
end

function timer.BeginTimerAttempt(state, descriptor, key)
    local progress = state.spells[key]
    local attemptNumber = (tonumber(progress.attempts) or 0) + 1
    progress.attempts = attemptNumber
    local snapshot = timer.TimerSnapshot(descriptor)
    local marker = timer.Marker(
        "CALIBRATION_TIMER_ACTION_REQUESTED",
        "timer_action_requested",
        {
            spellKey = key,
            spellName = descriptor.name,
            attempt = attemptNumber,
            chain = (tonumber(progress.completed) or 0) + 1,
            targetGUID = timer.CurrentTargetGUID(),
            castRequestPath = "CastSpellByName",
            timerSnapshot = snapshot,
        }
    )
    state.attempt = {
        spellKey = key,
        attempt = attemptNumber,
        requestAt = GetTime(),
        requestSequence = marker and marker.sequence or nil,
        targetGUID = timer.CurrentTargetGUID(),
        clientCastSeen = false,
        startSeen = false,
        goSeen = false,
        cooldownEventSeen = false,
        monotonic = true,
        retryRequired = descriptor.retryRequired == true,
    }
    timer.Print("阶段 A：已提交 " .. descriptor.name
        .. " 第 " .. tostring((progress.completed or 0) + 1)
        .. "/" .. tostring(timer.RequiredChains)
        .. " 条链；等待 Cast/START/GO/cooldown 与 timer 归零。")
    CastSpellByName(descriptor.name)
end

function timer.RequestActiveTimerRetry(state, descriptor)
    local attempt = state.attempt
    if type(CastSpellByNameNoQueue) ~= "function" then
        timer.RejectTimerAttempt(state, "CastSpellByNameNoQueue_missing")
        return false
    end
    local snapshot = timer.TimerSnapshot(descriptor)
    local remaining = timer.TimerRemaining(descriptor, snapshot)
    local gcdRemaining = snapshot and snapshot.cat2GCD
        and tonumber(snapshot.cat2GCD.remaining) or 0
    if not attempt.retryWindowReady
        or gcdRemaining > timer.ZeroTolerance then
        timer.Print("阶段 A：嗜血冷却已建立，但 GCD 尚未归零；先停手，等待顶部提示再按。")
        return false
    end
    if remaining <= timer.SilentRetryObservationSeconds + timer.ZeroTolerance then
        timer.RejectTimerAttempt(state, "retry_window_expired")
        return false
    end
    local marker = timer.Marker(
        "CALIBRATION_TIMER_ACTIVE_RETRY_REQUESTED",
        "timer_active_retry_requested",
        {
            spellKey = attempt.spellKey,
            spellName = descriptor.name,
            attempt = attempt.attempt,
            castRequestPath = "CastSpellByNameNoQueue",
            retryBeforeRemaining = remaining,
            remainingBeforeRetry = remaining,
            retryBeforeEnd = GetTime() + remaining,
            retryWindowReady = attempt.retryWindowReady == true,
            cat2GCDRemaining = gcdRemaining,
            elapsedFromAction = GetTime()
                - (attempt.requestAt or GetTime()),
            elapsedFromServerGo = GetTime()
                - (attempt.goAt or GetTime()),
            timerSnapshot = snapshot,
        }
    )
    attempt.retryRequested = true
    attempt.retryRequestedAt = GetTime()
    attempt.retryRequestSequence = marker and marker.sequence or nil
    attempt.retryBeforeRemaining = remaining
    attempt.retryBeforeEnd = attempt.retryRequestedAt + remaining
    attempt.retryBeforeGCDRemaining = gcdRemaining
    attempt.retryFailureSeen = false
    attempt.retryNoExtension = false
    timer.Print("阶段 A：timer 内 NoQueue 重试已提交；等待显式失败或静默拦截，并确认原 timer 未延长。")
    CastSpellByNameNoQueue(descriptor.name)
    return true
end

function timer.ObserveTimerEvent(state, descriptor, eventName, record)
    local attempt = state.attempt
    if not attempt then
        return
    end
    local snapshot = timer.TimerSnapshot(descriptor)
    local remaining = timer.TimerRemaining(descriptor, snapshot)
    local baselineReady = timer.TimerBaselineReady(
        descriptor, snapshot, attempt
    )
    local now = GetTime()
    timer.Marker(
        "CALIBRATION_TIMER_EVENT_SNAPSHOT",
        "timer_event_snapshot",
        {
            spellKey = attempt.spellKey,
            attempt = attempt.attempt,
            sourceEvent = eventName,
            sourceSequence = record and record.sequence or nil,
            timerRemaining = remaining,
            baselineReady = baselineReady,
            timerSnapshot = snapshot,
        }
    )
    if remaining > timer.ZeroTolerance and not attempt.firstNonzeroAt
        and not baselineReady then
        if not attempt.baselineDeferredAt then
            attempt.baselineDeferredAt = now
            timer.Marker(
                "CALIBRATION_TIMER_BASELINE_DEFERRED",
                "timer_baseline_deferred",
                {
                    spellKey = attempt.spellKey,
                    attempt = attempt.attempt,
                    sourceEvent = eventName,
                    sourceSequence = record and record.sequence or nil,
                    baselineReady = false,
                    timerRemaining = remaining,
                    elapsedFromAction = now
                        - (attempt.requestAt or now),
                    elapsedFromServerGo = attempt.goAt
                        and now - attempt.goAt or nil,
                    timerSnapshot = snapshot,
                }
            )
        end
        return
    end
    if remaining > timer.ZeroTolerance and not attempt.firstNonzeroAt
        and baselineReady then
        attempt.firstNonzeroAt = now
        attempt.firstNonzeroEvent = eventName
        attempt.firstNonzeroSequence = record and record.sequence or nil
        attempt.lastRemaining = remaining
        timer.Marker(
            "CALIBRATION_TIMER_FIRST_NONZERO",
            "timer_first_nonzero",
            {
                spellKey = attempt.spellKey,
                attempt = attempt.attempt,
                sourceEvent = eventName,
                sourceSequence = record and record.sequence or nil,
                timerRemaining = remaining,
                baselineReady = true,
                elapsedFromAction = now
                    - (attempt.requestAt or now),
                elapsedFromServerGo = attempt.goAt
                    and now - attempt.goAt or nil,
                timerSnapshot = snapshot,
            }
        )
        if attempt.retryRequired then
            timer.Print("阶段 A：嗜血正式 6 秒冷却已建立；先停手，等待 GCD 归零后顶部再提示下一次按键。")
        else
            timer.Print("阶段 A：已找到 GCD timer；停止按键，等待自动归零并计数。")
        end
    end
end

function timer.AcceptTimerChain(state, descriptor, key)
    local attempt = state.attempt
    local progress = state.spells[key]
    progress.completed = (tonumber(progress.completed) or 0) + 1
    timer.Marker(
        "CALIBRATION_TIMER_CHAIN_COMPLETED",
        "timer_chain_completed",
        {
            spellKey = key,
            spellName = descriptor.name,
            attempt = attempt.attempt,
            completedChains = progress.completed,
            requiredChains = timer.RequiredChains,
            clientCastSeen = attempt.clientCastSeen,
            startSeen = attempt.startSeen,
            goSeen = attempt.goSeen,
            cooldownEventSeen = attempt.cooldownEventSeen,
            firstNonzeroEvent = attempt.firstNonzeroEvent,
            firstNonzeroSequence = attempt.firstNonzeroSequence,
            monotonicToZero = attempt.monotonic == true,
            retryRequired = attempt.retryRequired == true,
            retryWindowReady = attempt.retryWindowReady == true,
            retryRequested = attempt.retryRequested == true,
            retryFailureSeen = attempt.retryFailureSeen == true,
            retryClientRejected = attempt.retryClientRejected == true,
            retryServerFailed = attempt.retryServerFailed == true,
            retryNoExtension = attempt.retryNoExtension == true,
        }
    )
    timer.ResetTimerAttempt(state)
    if progress.completed >= timer.RequiredChains then
        if state.spellIndex < table.getn(timer.SpellOrder) then
            state.spellIndex = state.spellIndex + 1
            local nextDescriptor = timer.CurrentSpellDescriptor(state)
            timer.Print("阶段 A：" .. descriptor.name .. " 3/3 完成；下一次按键开始 "
                .. tostring(nextDescriptor.name) .. "。")
        else
            timer.EnterSwingStage(state)
        end
    else
        timer.Print("阶段 A：" .. descriptor.name .. " 已完成 "
            .. tostring(progress.completed) .. "/" .. tostring(timer.RequiredChains)
            .. "；下一次按键开始下一条链。")
    end
end

function timer.RejectTimerAttempt(state, reason)
    local attempt = state.attempt
    timer.Marker(
        "CALIBRATION_TIMER_CHAIN_INCOMPLETE",
        "timer_chain_incomplete",
        {
            reason = reason,
            spellKey = attempt and attempt.spellKey or nil,
            attempt = attempt and attempt.attempt or nil,
            clientCastSeen = attempt and attempt.clientCastSeen or false,
            startSeen = attempt and attempt.startSeen or false,
            goSeen = attempt and attempt.goSeen or false,
            cooldownEventSeen = attempt and attempt.cooldownEventSeen or false,
            firstNonzeroEvent = attempt and attempt.firstNonzeroEvent or nil,
            monotonicToZero = attempt and attempt.monotonic == true or false,
            retryRequired = attempt and attempt.retryRequired == true or false,
            retryWindowReady = attempt
                and attempt.retryWindowReady == true or false,
            retryRequested = attempt and attempt.retryRequested == true or false,
            retryFailureSeen = attempt and attempt.retryFailureSeen == true or false,
            retryNoExtension = attempt and attempt.retryNoExtension == true or false,
        }
    )
    timer.ResetTimerAttempt(state)
    timer.Print("阶段 A：本次链未计数（" .. tostring(reason)
        .. "）；下一次按键自动重试。")
end

function timer.PollTimerStage(elapsed)
    local state = timer.Database()
    local attempt = state.attempt
    if state.status ~= "running" or state.stage ~= timer.StageTimer
        or not attempt then
        return
    end
    state.pollElapsed = (tonumber(state.pollElapsed) or 0) + (tonumber(elapsed) or 0)
    if state.pollElapsed < timer.PollInterval then
        return
    end
    state.pollElapsed = 0
    local descriptor, key = timer.CurrentSpellDescriptor(state)
    if not attempt.goSeen then
        if GetTime() - (attempt.requestAt or GetTime()) > 2 then
            timer.RejectTimerAttempt(state, "server_go_timeout")
        end
        return
    end
    local snapshot = timer.TimerSnapshot(descriptor)
    local remaining = timer.TimerRemaining(descriptor, snapshot)
    local baselineReady = timer.TimerBaselineReady(
        descriptor, snapshot, attempt
    )
    if not attempt.firstNonzeroAt
        and GetTime() - (attempt.goAt or attempt.requestAt or GetTime())
            > timer.FirstNonzeroTimeout then
        timer.RejectTimerAttempt(state, "timer_never_became_nonzero")
        return
    end
    if remaining > timer.ZeroTolerance then
        if not attempt.firstNonzeroAt then
            if not baselineReady then
                return
            end
            attempt.firstNonzeroAt = GetTime()
            attempt.firstNonzeroEvent = "ONUPDATE_POLL"
            attempt.lastRemaining = remaining
            timer.Marker(
                "CALIBRATION_TIMER_FIRST_NONZERO",
                "timer_first_nonzero",
                {
                    spellKey = key,
                    attempt = attempt.attempt,
                    sourceEvent = "ONUPDATE_POLL",
                    timerRemaining = remaining,
                    baselineReady = true,
                    elapsedFromAction = GetTime()
                        - (attempt.requestAt or GetTime()),
                    elapsedFromServerGo = GetTime()
                        - (attempt.goAt or GetTime()),
                    timerSnapshot = snapshot,
                }
            )
            if attempt.retryRequired then
                timer.Print("阶段 A：嗜血正式 6 秒冷却已建立；先停手，等待 GCD 归零后顶部再提示下一次按键。")
            else
                timer.Print("阶段 A：已找到 GCD timer；停止按键，等待自动归零并计数。")
            end
        elseif attempt.lastRemaining
            and remaining > attempt.lastRemaining + timer.MonotonicTolerance then
            attempt.monotonic = false
            timer.Marker(
                "CALIBRATION_TIMER_MONOTONICITY_VIOLATION",
                "timer_monotonicity_violation",
                {
                    spellKey = key,
                    attempt = attempt.attempt,
                    previousRemaining = attempt.lastRemaining,
                    currentRemaining = remaining,
                    baselineReady = baselineReady,
                    elapsedFromAction = GetTime()
                        - (attempt.requestAt or GetTime()),
                    elapsedFromServerGo = GetTime()
                        - (attempt.goAt or GetTime()),
                    timerSnapshot = snapshot,
                }
            )
        end
        if not attempt.lastPollMarkerAt
            or GetTime() - attempt.lastPollMarkerAt >= 0.25 then
            attempt.lastPollMarkerAt = GetTime()
            timer.Marker(
                "CALIBRATION_TIMER_POLL",
                "timer_poll",
                {
                    spellKey = key,
                    attempt = attempt.attempt,
                    timerRemaining = remaining,
                    baselineReady = baselineReady,
                    timerSnapshot = snapshot,
                }
            )
        end
        attempt.lastRemaining = remaining
        local gcdRemaining = snapshot and snapshot.cat2GCD
            and tonumber(snapshot.cat2GCD.remaining) or 0
        if attempt.retryRequired and attempt.firstNonzeroAt
            and not attempt.retryRequested
            and not attempt.retryWindowReady
            and gcdRemaining <= timer.ZeroTolerance
            and remaining > timer.SilentRetryObservationSeconds
                + timer.ZeroTolerance then
            attempt.retryWindowReady = true
            attempt.retryWindowReadyAt = GetTime()
            timer.Marker(
                "CALIBRATION_TIMER_ACTIVE_RETRY_WINDOW_READY",
                "timer_active_retry_window_ready",
                {
                    spellKey = key,
                    attempt = attempt.attempt,
                    retryWindowReady = true,
                    timerRemaining = remaining,
                    cat2GCDRemaining = gcdRemaining,
                    elapsedFromAction = GetTime()
                        - (attempt.requestAt or GetTime()),
                    elapsedFromServerGo = GetTime()
                        - (attempt.goAt or GetTime()),
                    timerSnapshot = snapshot,
                }
            )
            timer.Print("阶段 A：GCD 已归零且嗜血冷却仍激活；现在按一次 BoC标定，只做 NoQueue cooldown-active 重试。")
        end
        if attempt.retryRequested and not attempt.retryNoExtension then
            local currentEnd = GetTime() + remaining
            local retryElapsed = GetTime()
                - (attempt.retryRequestedAt or GetTime())
            if attempt.retryUnexpectedClientSuccess
                or attempt.retryUnexpectedStart or attempt.retryUnexpectedGo then
                timer.RejectTimerAttempt(state, "active_retry_unexpected_success")
                return
            elseif currentEnd > (attempt.retryBeforeEnd or currentEnd)
                + timer.RetryEndTolerance then
                attempt.retryExtendedTimer = true
                timer.RejectTimerAttempt(state, "active_retry_extended_timer")
                return
            end
            if (attempt.retryFailureSeen and retryElapsed >= 0.20)
                or retryElapsed >= timer.SilentRetryObservationSeconds then
                if not attempt.retryFailureSeen then
                    attempt.retryFailureSeen = true
                    attempt.retryClientRejected = true
                    attempt.retrySilentClientRejected = true
                end
                attempt.retryNoExtension = true
                timer.Marker(
                    "CALIBRATION_TIMER_ACTIVE_RETRY_CONFIRMED",
                    "timer_active_retry_confirmed",
                    {
                        spellKey = key,
                        attempt = attempt.attempt,
                        retryClientRejected = attempt.retryClientRejected == true,
                        retryServerFailed = attempt.retryServerFailed == true,
                        retrySilentClientRejected =
                            attempt.retrySilentClientRejected == true,
                        retryEvidenceKind = attempt.retrySilentClientRejected
                            and "silent_client_block" or "explicit_failure_event",
                        retryElapsed = retryElapsed,
                        remainingBeforeRetry = attempt.retryBeforeRemaining,
                        remainingAfterObservation = remaining,
                        retryBeforeEnd = attempt.retryBeforeEnd,
                        currentTimerEnd = currentEnd,
                        timerEndDelta = currentEnd
                            - (attempt.retryBeforeEnd or currentEnd),
                        retryWindowReady = attempt.retryWindowReady == true,
                        cat2GCDRemaining = gcdRemaining,
                        timerSnapshot = snapshot,
                    }
                )
            end
        end
        return
    end
    if attempt.firstNonzeroAt and GetTime() - attempt.firstNonzeroAt >= 0.10 then
        timer.Marker(
            "CALIBRATION_TIMER_REACHED_ZERO",
            "timer_reached_zero",
            {
                spellKey = key,
                attempt = attempt.attempt,
                monotonicToZero = attempt.monotonic == true,
                retryWindowReady = attempt.retryWindowReady == true,
                timerSnapshot = snapshot,
            }
        )
        if attempt.retryRequired and not attempt.retryRequested then
            timer.RejectTimerAttempt(state, "active_retry_not_requested_before_zero")
        elseif attempt.clientCastSeen and attempt.startSeen and attempt.goSeen
            and attempt.cooldownEventSeen and attempt.monotonic == true
            and (not attempt.retryRequired
                or (attempt.retryFailureSeen and attempt.retryNoExtension)) then
            timer.AcceptTimerChain(state, descriptor, key)
        else
            timer.RejectTimerAttempt(state, "required_event_chain_incomplete")
        end
    end
end

function timer.InventoryLink(slot)
    if type(GetInventoryItemLink) ~= "function" then
        return nil
    end
    local succeeded, link = pcall(GetInventoryItemLink, "player", slot)
    return succeeded and link or nil
end

function timer.ItemID(itemLink)
    if type(itemLink) ~= "string" then
        return nil
    end
    local _, _, itemID = string.find(itemLink, "item:(%d+)")
    return tonumber(itemID)
end

function timer.FindBagItem(itemID)
    if type(GetContainerNumSlots) ~= "function"
        or type(GetContainerItemLink) ~= "function" then
        return nil, nil, nil
    end
    local bag = 0
    while bag <= 4 do
        local slot = 1
        local total = tonumber(GetContainerNumSlots(bag)) or 0
        while slot <= total do
            local link = GetContainerItemLink(bag, slot)
            if timer.ItemID(link) == tonumber(itemID) then
                return bag, slot, link
            end
            slot = slot + 1
        end
        bag = bag + 1
    end
    return nil, nil, nil
end

function timer.EquipBagItemFromPress(itemID, inventorySlot, reason)
    if type(CursorHasItem) == "function" and CursorHasItem() then
        timer.Print("鼠标上已有物品；先放回背包后再按 BoC标定。")
        return false
    end
    local bag, slot, link = timer.FindBagItem(itemID)
    if bag == nil or type(PickupContainerItem) ~= "function"
        or type(EquipCursorItem) ~= "function" then
        return false
    end
    timer.Marker(
        "CALIBRATION_EQUIPMENT_CHANGE_REQUESTED",
        reason,
        {
            itemID = itemID,
            itemLink = link,
            bag = bag,
            bagSlot = slot,
            inventorySlot = inventorySlot,
            hardwareTriggered = true,
        }
    )
    PickupContainerItem(bag, slot)
    EquipCursorItem(inventorySlot)
    return true
end

function timer.EnsureCalibrationDualWield(state)
    local mainID = timer.ItemID(timer.InventoryLink(16))
    local offID = timer.ItemID(timer.InventoryLink(17))
    if mainID ~= timer.CalibrationMainHandItemID then
        if timer.EquipBagItemFromPress(
            timer.CalibrationMainHandItemID, 16,
            "timer_calibration_main_hand_requested"
        ) then
            timer.Print("已请求装备标定主手；下一次按键继续装备副手。")
        else
            timer.Print("背包中找不到标定主手 item:18832；无法开始固定双持阶段。")
        end
        return false
    end
    if offID ~= timer.CalibrationOffHandItemID then
        if timer.EquipBagItemFromPress(
            timer.CalibrationOffHandItemID, 17,
            "timer_calibration_off_hand_requested"
        ) then
            timer.Print("已请求装备标定副手；下一次按键核对并开始双持采样。")
        else
            timer.Print("背包中找不到标定副手 item:19866；无法开始固定双持阶段。")
        end
        return false
    end
    state.calibrationLoadoutEquipped = true
    return true
end

function timer.OriginalLoadoutMatches(state)
    return timer.ItemID(timer.InventoryLink(16)) == state.originalMainHandItemID
        and timer.ItemID(timer.InventoryLink(17)) == state.originalOffHandItemID
end

function timer.RestoreOriginalLoadoutFromPress(state)
    local currentMain = timer.ItemID(timer.InventoryLink(16))
    local currentOff = timer.ItemID(timer.InventoryLink(17))
    if currentMain ~= state.originalMainHandItemID then
        if not state.originalMainHandItemID then
            timer.Print("无法恢复：campaign 开始时没有可识别的主手物品 ID。")
            return false
        end
        if timer.EquipBagItemFromPress(
            state.originalMainHandItemID, 16,
            "timer_original_main_hand_restore_requested"
        ) then
            timer.Print("已请求恢复原主手；下一次按键核对副手。")
        else
            timer.Print("背包中找不到原主手 item:"
                .. tostring(state.originalMainHandItemID) .. "。")
        end
        return false
    end
    if currentOff ~= state.originalOffHandItemID then
        if state.originalOffHandItemID then
            if timer.EquipBagItemFromPress(
                state.originalOffHandItemID, 17,
                "timer_original_off_hand_restore_requested"
            ) then
                timer.Print("已请求恢复原副手；下一次按键完成核对。")
            else
                timer.Print("背包中找不到原副手 item:"
                    .. tostring(state.originalOffHandItemID) .. "。")
            end
            return false
        end
        if type(CursorHasItem) ~= "function" or CursorHasItem()
            or type(PickupInventoryItem) ~= "function"
            or type(PutItemInBackpack) ~= "function"
            or type(EquipCursorItem) ~= "function" then
            timer.Print("恢复空副手需要空鼠标和一个背包空格。")
            return false
        end
        timer.Marker(
            "CALIBRATION_EQUIPMENT_CHANGE_REQUESTED",
            "timer_original_empty_off_hand_restore_requested",
            {
                fromItemID = currentOff,
                inventorySlot = 17,
                hardwareTriggered = true,
            }
        )
        PickupInventoryItem(17)
        PutItemInBackpack()
        if CursorHasItem() then
            if type(EquipCursorItem) == "function" then
                EquipCursorItem(17)
            end
            timer.Print("背包没有空格；副手已放回。腾出一格后继续。")
        else
            timer.Print("已请求恢复空副手；下一次按键完成核对。")
        end
        return false
    end
    return true
end

function timer.DualWieldReady(state)
    local mainLink = timer.InventoryLink(16)
    local offLink = timer.InventoryLink(17)
    local locked = state.stageB or state.queueLoadout
    if not mainLink or not offLink then
        timer.Print("当前阶段需要固定双持；请装备主手和副手武器。")
        return false
    end
    if type(locked) ~= "table" then
        timer.Print("固定双持锁定状态缺失；请停止并把此提示发给 Codex。")
        return false
    end
    if locked.mainHandLink and locked.mainHandLink ~= mainLink
        or locked.offHandLink and locked.offHandLink ~= offLink then
        timer.Print("当前采集已锁定主副手，检测到武器变化；请恢复开始时双持。")
        return false
    end
    locked.mainHandLink = mainLink
    locked.offHandLink = offLink
    return true
end

function timer.AttackActionState()
    if type(IsAttackAction) ~= "function"
        or type(IsCurrentAction) ~= "function" then
        return nil, nil
    end
    local slot = 1
    while slot <= 72 do
        if IsAttackAction(slot) then
            return slot, IsCurrentAction(slot) and true or false
        end
        slot = slot + 1
    end
    return nil, nil
end

function timer.StartAutoAttackFromPress()
    if not timer.TargetReady() then
        return false
    end
    local slot, current = timer.AttackActionState()
    if slot and type(UseAction) == "function" then
        if not current then
            UseAction(slot)
        end
        return true
    end
    if type(AttackTarget) == "function" then
        AttackTarget()
        return true
    end
    if type(Cat2) == "table" and type(Cat2.StartAttack) == "function" then
        Cat2.StartAttack()
        return true
    end
    timer.Print("找不到自动攻击入口；请把攻击放到动作条后再按键。")
    return false
end

function timer.StopAutoAttackFromPress()
    local slot, current = timer.AttackActionState()
    if slot and type(UseAction) == "function" then
        if current then
            UseAction(slot)
        end
        return true, current
    end
    if type(Cat2) == "table" and type(Cat2.StopAttack) == "function" then
        Cat2.StopAttack()
        return true, nil
    end
    return false, nil
end

function timer.EnterSwingStage(state)
    state.stage = timer.StageSwing
    state.attempt = nil
    state.stageB = {
        substep = "collect",
        mainIntervals = 0,
        offIntervals = 0,
        lastMainAnchor = nil,
        lastOffAnchor = nil,
        postRestartMain = false,
        postRestartOff = false,
        flurryActive = false,
    }
    timer.Marker(
        "CALIBRATION_TIMER_STAGE_COMPLETED",
        "timer_stage_completed",
        { nextStage = timer.StageSwing }
    )
    timer.Print("阶段 A 全部完成。阶段 B：保持当前固定双持，下一次按键开启自动攻击；之后挂机收集主副手各 3 个连续间隔。")
end

function timer.IsNormalSwingAnchor(record)
    return record and tonumber(record.spellID) == 6603
        and (record.castKind == "MAINHAND" or record.castKind == "OFFHAND")
end

function timer.ObserveSwingAnchor(state, record)
    if not timer.IsNormalSwingAnchor(record) or not state.stageB then
        return
    end
    local stage = state.stageB
    local clean, reason, mainSpeed, offSpeed = timer.SwingEnvironmentClean(state)
    if not clean then
        timer.ResetSwingContinuity(stage)
        timer.Marker(
            "CALIBRATION_SWING_EXCLUDED",
            "dual_wield_swing_excluded",
            {
                reason = reason,
                sourceEvent = "UNIT_CASTEVENT",
                sourceSequence = record.sequence,
                castKind = record.castKind,
                spellID = record.spellID,
                mainHandSpeed = mainSpeed,
                offHandSpeed = offSpeed,
            }
        )
        return
    end
    local hand = record.castKind == "OFFHAND" and "off_hand" or "main_hand"
    local now = tonumber(record.time) or GetTime()
    local previous = hand == "off_hand" and stage.lastOffAnchor
        or stage.lastMainAnchor
    local interval = previous and now - previous or nil
    local snapshot = timer.AttackSnapshot()
    if hand == "off_hand" then
        if interval and stage.substep == "collect" then
            stage.offIntervals = (tonumber(stage.offIntervals) or 0) + 1
        end
        stage.lastOffAnchor = now
        snapshot.offHandNextDeadline = snapshot.offHandSpeed
            and now + snapshot.offHandSpeed or nil
        snapshot.offHandRemaining = snapshot.offHandSpeed
        snapshot.offHandRemainingProvenance =
            "RECONSTRUCTED_UNIT_CASTEVENT_OFFHAND_ANCHOR"
        if stage.substep == "verify_restart" then
            stage.postRestartOff = true
        end
    else
        if interval and stage.substep == "collect" then
            stage.mainIntervals = (tonumber(stage.mainIntervals) or 0) + 1
        end
        stage.lastMainAnchor = now
        snapshot.mainHandNextDeadline = snapshot.mainHandSpeed
            and now + snapshot.mainHandSpeed or nil
        if stage.substep == "verify_restart" then
            stage.postRestartMain = true
        end
    end
    timer.Marker(
        "CALIBRATION_SWING_ANCHOR",
        "dual_wield_swing_anchor",
        {
            sourceEvent = "UNIT_CASTEVENT",
            sourceSequence = record.sequence,
            sourceGUID = record.sourceGUID,
            targetGUID = record.targetGUID,
            spellID = record.spellID,
            castKind = record.castKind,
            castDurationMilliseconds = record.castDurationMilliseconds,
            hand = hand,
            interval = interval,
            mainIntervals = stage.mainIntervals,
            offIntervals = stage.offIntervals,
            requiredIntervals = timer.RequiredIntervals,
            attackSnapshot = snapshot,
        }
    )
    if stage.substep == "collect"
        and stage.mainIntervals >= timer.RequiredIntervals
        and stage.offIntervals >= timer.RequiredIntervals then
        stage.substep = "stop_pending"
        timer.Print("阶段 B：主副手各 3 个连续间隔已完成；下一次按键只停止自动攻击。")
    elseif stage.substep == "verify_restart"
        and stage.postRestartMain and stage.postRestartOff then
        timer.EnterHasteStage(state)
    end
end

function timer.PressTimerStage(state)
    if state.attempt then
        local descriptor = timer.Spells[state.attempt.spellKey]
        if state.attempt.retryRequired and state.attempt.retryWindowReady
            and state.attempt.firstNonzeroAt
            and not state.attempt.retryRequested then
            timer.RequestActiveTimerRetry(state, descriptor)
        elseif state.attempt.retryRequired and state.attempt.firstNonzeroAt
            and not state.attempt.retryRequested then
            timer.Print("阶段 A：嗜血冷却已建立，但 GCD 尚未归零；先停手，等待顶部提示再按。")
        elseif state.attempt.retryRequested then
            timer.Print("阶段 A：当前链仍在观察；失败重试已提交后只需等待 timer 自动归零。")
        elseif state.attempt.retryRequired then
            timer.Print("阶段 A：嗜血初始动作已提交；停止按键，等待正式 6 秒冷却基线建立。")
        else
            timer.Print("阶段 A：GCD 链正在自动观察；无需再按，等待 timer 归零。")
        end
        return
    end
    if not timer.TargetReady() then
        return
    end
    local descriptor, key = timer.CurrentSpellDescriptor(state)
    local rage = tonumber(UnitMana("player")) or 0
    if rage < descriptor.rage then
        timer.Print("阶段 A：" .. descriptor.name .. " 需要至少 "
            .. tostring(descriptor.rage) .. " 怒气；当前=" .. tostring(rage) .. "。")
        timer.StartAutoAttackFromPress()
        return
    end
    local snapshot = timer.TimerSnapshot(descriptor)
    if timer.TimerRemaining(descriptor, snapshot) > timer.ZeroTolerance then
        timer.Print("阶段 A：" .. descriptor.name .. " timer 尚未归零，继续等待。")
        return
    end
    timer.BeginTimerAttempt(state, descriptor, key)
end

function timer.PressSwingStage(state)
    local stage = state.stageB
    if not stage or not timer.EnsureCalibrationDualWield(state)
        or not timer.DualWieldReady(state) then
        return
    end
    if timer.CancelSwingStageHasteFromPress(state) then
        return
    end
    local clean, reason, mainSpeed, offSpeed = timer.SwingEnvironmentClean(state)
    if not clean then
        timer.Print("阶段 B：等待无乱舞且攻速恢复锁定值；reason="
            .. tostring(reason) .. "，speed=" .. tostring(mainSpeed)
            .. "/" .. tostring(offSpeed) .. "。")
        return
    end
    if not stage.lockedMainSpeed then
        stage.lockedMainSpeed = mainSpeed
        stage.lockedOffSpeed = offSpeed
        timer.Marker(
            "CALIBRATION_SWING_SPEED_LOCKED",
            "dual_wield_speed_locked",
            {
                mainHandSpeed = mainSpeed,
                offHandSpeed = offSpeed,
                flurryActive = false,
            }
        )
    end
    if stage.substep == "collect" then
        if stage.collectionStarted then
            timer.Print("阶段 B：正在挂机收集主副手连续间隔，无需重复按键。")
            return
        end
        if timer.StartAutoAttackFromPress() then
            stage.collectionStarted = true
            timer.Marker(
                "CALIBRATION_AUTO_ATTACK_START_REQUESTED",
                "dual_wield_collection_started",
                { attackSnapshot = timer.AttackSnapshot() }
            )
            timer.Print("阶段 B：自动攻击已开启；现在挂机，主副手间隔会自动记录。")
        end
    elseif stage.substep == "stop_pending" then
        local available, wasCurrent = timer.StopAutoAttackFromPress()
        if not available then
            timer.Print("阶段 B：无法调用停止自动攻击入口。")
            return
        end
        stage.substep = "start_pending"
        stage.stopRequestedAt = GetTime()
        timer.Marker(
            "CALIBRATION_AUTO_ATTACK_STOP_REQUESTED",
            "dual_wield_stop_requested",
            {
                attackWasCurrent = wasCurrent,
                attackSnapshot = timer.AttackSnapshot(),
            }
        )
        timer.Print("阶段 B：已停止自动攻击；下一次按键只重新开启自动攻击。")
    elseif stage.substep == "start_pending" then
        if timer.StartAutoAttackFromPress() then
            stage.substep = "verify_restart"
            stage.restartRequestedAt = GetTime()
            stage.postRestartMain = false
            stage.postRestartOff = false
            stage.lastMainAnchor = nil
            stage.lastOffAnchor = nil
            timer.Marker(
                "CALIBRATION_AUTO_ATTACK_RESTART_REQUESTED",
                "dual_wield_restart_requested",
                { attackSnapshot = timer.AttackSnapshot() }
            )
            timer.Print("阶段 B：自动攻击已重启；等待重启后的主手和副手各一个锚点后自动完成。")
        end
    else
        timer.Print("阶段 B：正在等待重启后的主副手锚点，无需继续按键。")
    end
end

function timer.IsOffHandHitInfo(hitInfo)
    local numeric = math.floor(tonumber(hitInfo) or 0)
    return math.mod(math.floor(numeric / 4), 2) == 1
end

function timer.IsCriticalHitInfo(hitInfo)
    local numeric = math.floor(tonumber(hitInfo) or 0)
    return math.mod(math.floor(numeric / 128), 2) == 1
end

function timer.ResetHasteMeasurementAfterLogin(state)
    local stage = state.stageC
    if not stage then
        return
    end
    local savedFlurryActive = stage.flurryActive == true
    local liveFlurry, _, liveSpellID, liveStacks = timer.FindFlurry()
    stage.substep = liveFlurry and "reload_wait_live_flurry_end"
        or "wait_natural_flurry"
    stage.flurryActive = liveFlurry == true
    stage.flurrySpellID = liveSpellID or stage.flurrySpellID
    stage.flurryStacks = liveStacks
    stage.criticalWhiteSeen = false
    stage.criticalWhiteSequence = nil
    stage.criticalWhiteHand = nil
    stage.criticalWhiteTargetGUID = nil
    stage.addedSeen = false
    stage.addedSequence = nil
    stage.removedSeen = false
    stage.removedSequence = nil
    stage.mainBoundaryCount = 0
    stage.offBoundaryCount = 0
    stage.mainJoinedFlurry = false
    stage.mainLeftFlurry = false
    stage.offJoinedFlurry = false
    stage.offLeftFlurry = false
    stage.postRemovalMain = false
    stage.postRemovalOff = false
    stage.lastMainAnchor = nil
    stage.lastOffAnchor = nil
    stage.pendingMainBoundaryPrediction = nil
    stage.pendingOffBoundaryPrediction = nil
    stage.lastSnapshot = timer.AttackSnapshot()
    stage.missingFlurryPolls = 0
    stage.livePollElapsed = 0
    stage.autoAttackConfirmed = false
    stage.resyncDiscardCurrentFlurry = liveFlurry == true
    timer.Marker(
        "CALIBRATION_HASTE_CONTINUITY_RESET",
        "flurry_haste_reload_continuity_reset",
        {
            savedFlurryActive = savedFlurryActive,
            liveFlurryActive = liveFlurry == true,
            liveFlurrySpellID = liveSpellID,
            liveFlurryStacks = liveStacks,
            partialCycleDiscarded = true,
            resumeNeedsFreshFlurryCycle = true,
            liveAuraDiscardedUntilRemoval = liveFlurry == true,
            boundaryContinuityRestartedFromNewAnchors = true,
            attackSnapshot = stage.lastSnapshot,
        }
    )
end

function timer.EnterHasteStage(state)
    local flurryVisible, _, flurrySpellID, flurryStacks = timer.FindFlurry()
    state.stage = timer.StageHaste
    local initialSnapshot = timer.AttackSnapshot()
    local previousMain = state.stageB and state.stageB.lastMainAnchor or nil
    local previousOff = state.stageB and state.stageB.lastOffAnchor or nil
    state.stageC = {
        substep = "wait_natural_flurry",
        flurryActive = flurryVisible == true,
        flurrySpellID = flurrySpellID,
        flurryStacks = flurryStacks,
        criticalWhiteSeen = false,
        addedSeen = false,
        removedSeen = false,
        mainBoundaryCount = 0,
        offBoundaryCount = 0,
        mainJoinedFlurry = false,
        mainLeftFlurry = false,
        offJoinedFlurry = false,
        offLeftFlurry = false,
        postRemovalMain = false,
        postRemovalOff = false,
        baselineMainSpeed = state.stageB and state.stageB.lockedMainSpeed or nil,
        baselineOffSpeed = state.stageB and state.stageB.lockedOffSpeed or nil,
        lastMainAnchor = previousMain and {
            time = previousMain,
            flurryActive = false,
            mainHandSpeed = initialSnapshot.mainHandSpeed,
            offHandSpeed = initialSnapshot.offHandSpeed,
        } or nil,
        lastOffAnchor = previousOff and {
            time = previousOff,
            flurryActive = false,
            mainHandSpeed = initialSnapshot.mainHandSpeed,
            offHandSpeed = initialSnapshot.offHandSpeed,
        } or nil,
        lastSnapshot = initialSnapshot,
    }
    timer.Marker(
        "CALIBRATION_HASTE_STAGE_STARTED",
        "flurry_haste_rescale_started",
        {
            previousStage = timer.StageSwing,
            flurryInitiallyActive = flurryVisible == true,
            flurrySpellID = flurrySpellID,
            flurryStacks = flurryStacks,
            baselineMainHandSpeed = state.stageC.baselineMainSpeed,
            baselineOffHandSpeed = state.stageC.baselineOffSpeed,
            attackSnapshot = state.stageC.lastSnapshot,
            cancellationForbidden = true,
        }
    )
    timer.Print("阶段 B 完成。阶段 C：保持双持自动攻击，不取消乱舞；等待白字暴击自然触发乱舞、耗尽并恢复。下一次按键只确认自动攻击开启。")
end

function timer.HasteSnapshot(stage, mainSpeedOverride, offSpeedOverride)
    local snapshot = timer.AttackSnapshot()
    local now = snapshot.capturedAt
    local mainSpeed = tonumber(mainSpeedOverride) or snapshot.mainHandSpeed
    local offSpeed = tonumber(offSpeedOverride) or snapshot.offHandSpeed
    snapshot.mainHandSpeed = mainSpeed
    snapshot.offHandSpeed = offSpeed
    if stage.lastMainAnchor and mainSpeed then
        snapshot.mainHandAnchorDeadlineCandidate =
            stage.lastMainAnchor.time + mainSpeed
        snapshot.mainHandAnchorRemainingCandidate = math.max(
            0, snapshot.mainHandAnchorDeadlineCandidate - now
        )
        snapshot.mainHandAnchorCandidateProvenance =
            "RECONSTRUCTED_ANCHOR_PLUS_SPEED_CANDIDATE_NOT_OBSERVED"
    end
    if stage.lastOffAnchor and offSpeed then
        snapshot.offHandAnchorDeadlineCandidate =
            stage.lastOffAnchor.time + offSpeed
        snapshot.offHandAnchorRemainingCandidate = math.max(
            0, snapshot.offHandAnchorDeadlineCandidate - now
        )
        snapshot.offHandRemaining = snapshot.offHandAnchorRemainingCandidate
        snapshot.offHandRemainingProvenance =
            "RECONSTRUCTED_UNIT_CASTEVENT_OFFHAND_ANCHOR_PLUS_SPEED"
        snapshot.offHandNextDeadline = snapshot.offHandAnchorDeadlineCandidate
        snapshot.offHandNextDeadlineProvenance =
            "RECONSTRUCTED_UNIT_CASTEVENT_OFFHAND_ANCHOR_PLUS_SPEED"
        snapshot.offHandAnchorCandidateProvenance =
            "RECONSTRUCTED_ANCHOR_PLUS_SPEED_CANDIDATE_NOT_OBSERVED"
    end
    return snapshot
end

function timer.OneHandRescalePrediction(anchor, boundaryTime, oldSpeed, newSpeed)
    local prediction = {
        provenance = "PROPORTIONAL_RESCALE_CANDIDATE_NOT_OBSERVED",
        boundaryTime = boundaryTime,
        oldSpeed = tonumber(oldSpeed),
        newSpeed = tonumber(newSpeed),
    }
    if not anchor or not prediction.oldSpeed or prediction.oldSpeed <= 0
        or not prediction.newSpeed or prediction.newSpeed <= 0 then
        prediction.status = "MISSING_ANCHOR_OR_SPEED"
        return prediction
    end
    prediction.status = "CANDIDATE"
    prediction.anchorTime = anchor.time
    prediction.oldScheduledDeadline = anchor.time + prediction.oldSpeed
    prediction.oldRemainingAtBoundary = math.max(
        0, prediction.oldScheduledDeadline - boundaryTime
    )
    prediction.proportionalRemainingCandidate =
        prediction.oldRemainingAtBoundary * prediction.newSpeed
        / prediction.oldSpeed
    prediction.proportionalDeadlineCandidate = boundaryTime
        + prediction.proportionalRemainingCandidate
    prediction.remainingBeforeBoundary = prediction.oldRemainingAtBoundary
    prediction.deadlineBeforeBoundary = prediction.oldScheduledDeadline
    prediction.rescaledRemainingAfterBoundary =
        prediction.proportionalRemainingCandidate
    prediction.rescaledDeadlineAfterBoundary =
        prediction.proportionalDeadlineCandidate
    prediction.recalibrationProvenance =
        "RECONSTRUCTED_PROPORTIONAL_RESCALE_AWAITING_NEXT_HAND_ANCHOR"
    return prediction
end

function timer.HasteBoundaryPredictions(stage, beforeSnapshot, afterSnapshot, boundaryTime)
    return {
        mainHand = timer.OneHandRescalePrediction(
            stage.lastMainAnchor, boundaryTime,
            beforeSnapshot and beforeSnapshot.mainHandSpeed,
            afterSnapshot and afterSnapshot.mainHandSpeed
        ),
        offHand = timer.OneHandRescalePrediction(
            stage.lastOffAnchor, boundaryTime,
            beforeSnapshot and beforeSnapshot.offHandSpeed,
            afterSnapshot and afterSnapshot.offHandSpeed
        ),
    }
end

function timer.HasteSpeedsRestored(stage)
    if type(UnitAttackSpeed) ~= "function" then
        return false, nil, nil
    end
    local mainSpeed, offSpeed = UnitAttackSpeed("player")
    local mainRestored = mainSpeed and stage.baselineMainSpeed
        and math.abs(mainSpeed - stage.baselineMainSpeed) <= 0.02
    local offRestored = offSpeed and stage.baselineOffSpeed
        and math.abs(offSpeed - stage.baselineOffSpeed) <= 0.02
    return mainRestored and offRestored, mainSpeed, offSpeed
end

function timer.HasteStageComplete(state)
    local stage = state.stageC
    if not stage or not stage.criticalWhiteSeen or not stage.addedSeen
        or not stage.removedSeen or not stage.mainJoinedFlurry
        or not stage.mainLeftFlurry or not stage.offJoinedFlurry
        or not stage.offLeftFlurry or not stage.postRemovalMain
        or not stage.postRemovalOff then
        return false
    end
    local restored, mainSpeed, offSpeed = timer.HasteSpeedsRestored(stage)
    if not restored then
        stage.substep = "wait_speed_restore"
        return false
    end
    timer.Marker(
        "CALIBRATION_HASTE_STAGE_COMPLETED",
        "flurry_haste_rescale_completed",
        {
            criticalWhiteSequence = stage.criticalWhiteSequence,
            flurryAddedSequence = stage.addedSequence,
            flurryRemovedSequence = stage.removedSequence,
            mainHandBoundaryCount = stage.mainBoundaryCount,
            offHandBoundaryCount = stage.offBoundaryCount,
            mainHandJoinedFlurry = stage.mainJoinedFlurry,
            mainHandLeftFlurry = stage.mainLeftFlurry,
            offHandJoinedFlurry = stage.offJoinedFlurry,
            offHandLeftFlurry = stage.offLeftFlurry,
            postRemovalMain = stage.postRemovalMain,
            postRemovalOff = stage.postRemovalOff,
            restoredMainHandSpeed = mainSpeed,
            restoredOffHandSpeed = offSpeed,
            cat2RemainingProvenance = "RECONSTRUCTED_CAT2_TIMER",
        }
    )
    timer.EnterQueueStage(state)
    return true
end

function timer.ObserveHasteAutoResult(state, record)
    local stage = state.stageC
    if not stage then
        return
    end
    local snapshot = timer.HasteSnapshot(stage)
    local hand = timer.IsOffHandHitInfo(record.hitInfo)
        and "off_hand" or "main_hand"
    local critical = timer.IsCriticalHitInfo(record.hitInfo)
    if critical then
        stage.criticalWhiteSeen = true
        stage.criticalWhiteSequence = record.sequence
        stage.criticalWhiteHand = hand
        stage.criticalWhiteTargetGUID = record.targetGUID
    end
    timer.Marker(
        "CALIBRATION_HASTE_AUTO_RESULT",
        "flurry_haste_white_result",
        {
            sourceSequence = record.sequence,
            targetGUID = record.targetGUID,
            hand = hand,
            hitInfo = record.hitInfo,
            amount = record.amount,
            critical = critical,
            flurryActive = stage.flurryActive == true,
            flurryStacks = stage.flurryStacks,
            attackSnapshot = snapshot,
        }
    )
    stage.lastSnapshot = snapshot
end

function timer.ObserveHasteAuraEvent(state, eventName, record)
    local stage = state.stageC
    local spellID = tonumber(record and record.spellID)
    if not stage or not timer.FlurrySpellIDs[spellID] then
        return
    end
    local wasActive = stage.flurryActive == true
    local liveVisible, _, liveSpellID, liveStacks = timer.FindFlurry()
    local eventStacks = tonumber(record.stackCount) or 0
    local nowActive = wasActive
    if eventName == "BUFF_ADDED_SELF" then
        nowActive = true
    elseif eventName == "BUFF_REMOVED_SELF" then
        if eventStacks <= 0 then
            nowActive = false
        else
            nowActive = liveVisible == true or eventStacks > 0
        end
    end
    stage.flurryActive = nowActive
    stage.flurrySpellID = liveSpellID or spellID
    stage.flurryStacks = liveStacks or eventStacks
    if stage.resyncDiscardCurrentFlurry then
        if nowActive then
            return
        end
        stage.resyncDiscardCurrentFlurry = nil
        stage.substep = "wait_natural_flurry"
        stage.flurryStacks = nil
        stage.criticalWhiteSeen = false
        stage.criticalWhiteSequence = nil
        stage.criticalWhiteHand = nil
        stage.criticalWhiteTargetGUID = nil
        stage.addedSeen = false
        stage.addedSequence = nil
        stage.removedSeen = false
        stage.removedSequence = nil
        stage.mainBoundaryCount = 0
        stage.offBoundaryCount = 0
        stage.mainJoinedFlurry = false
        stage.mainLeftFlurry = false
        stage.offJoinedFlurry = false
        stage.offLeftFlurry = false
        stage.postRemovalMain = false
        stage.postRemovalOff = false
        stage.lastMainAnchor = nil
        stage.lastOffAnchor = nil
        stage.pendingMainBoundaryPrediction = nil
        stage.pendingOffBoundaryPrediction = nil
        stage.lastSnapshot = timer.AttackSnapshot()
        stage.autoAttackConfirmed = false
        timer.Marker(
            "CALIBRATION_HASTE_RELOAD_AURA_RESYNC",
            "flurry_haste_reload_live_aura_discarded",
            {
                sourceEvent = eventName,
                sourceSequence = record.sequence,
                spellID = spellID,
                syntheticLiveRecheck = record.syntheticLiveRecheck == true,
                freshCycleRequired = true,
                attackSnapshot = stage.lastSnapshot,
            }
        )
        timer.Print("阶段 C：/reload 时已有的乱舞已结束；该残缺周期不计数。再按一次确认自动攻击，等待全新的白字暴击周期。")
        return
    end
    if wasActive == nowActive then
        return
    end
    local prior = stage.lastSnapshot or {}
    local beforeSnapshot = timer.HasteSnapshot(
        stage, prior.mainHandSpeed, prior.offHandSpeed
    )
    local afterSnapshot = timer.HasteSnapshot(stage)
    local boundaryTime = tonumber(record.time) or GetTime()
    local predictions = timer.HasteBoundaryPredictions(
        stage, beforeSnapshot, afterSnapshot, boundaryTime
    )
    local boundary = nowActive and "added" or "removed"
    if nowActive then
        stage.addedSeen = true
        stage.addedSequence = record.sequence
        stage.substep = "wait_flurry_exhaustion"
    else
        stage.removedSeen = true
        stage.removedSequence = record.sequence
        stage.substep = "wait_post_removal_swings"
    end
    timer.Marker(
        "CALIBRATION_HASTE_AURA_BOUNDARY",
        "flurry_haste_aura_boundary",
        {
            sourceEvent = eventName,
            sourceSequence = record.sequence,
            boundary = boundary,
            spellID = spellID,
            stackCount = record.stackCount,
            auraLuaSlot = record.auraLuaSlot,
            auraSlot = record.auraSlot,
            liveSpellID = liveSpellID,
            liveStacks = liveStacks,
            syntheticLiveRecheck = record.syntheticLiveRecheck == true,
            criticalWhiteSequence = stage.criticalWhiteSequence,
            beforeAttackSnapshot = beforeSnapshot,
            afterAttackSnapshot = afterSnapshot,
            proportionalRescaleCandidates = predictions,
            cancellationForbidden = true,
        }
    )
    stage.pendingMainBoundaryPrediction = predictions.mainHand
    stage.pendingOffBoundaryPrediction = predictions.offHand
    stage.lastSnapshot = afterSnapshot
end

function timer.ObserveHasteSwingAnchor(state, record)
    if not timer.IsNormalSwingAnchor(record) or not state.stageC then
        return
    end
    local stage = state.stageC
    local hand = record.castKind == "OFFHAND" and "off_hand" or "main_hand"
    local now = tonumber(record.time) or GetTime()
    local previous = hand == "off_hand" and stage.lastOffAnchor
        or stage.lastMainAnchor
    local currentActive = stage.flurryActive == true
    local interval = previous and now - previous.time or nil
    local boundary = nil
    if previous and previous.flurryActive ~= currentActive then
        boundary = currentActive and "joined_flurry" or "left_flurry"
        if hand == "off_hand" then
            stage.offBoundaryCount = stage.offBoundaryCount + 1
            if currentActive then
                stage.offJoinedFlurry = true
            else
                stage.offLeftFlurry = true
            end
        else
            stage.mainBoundaryCount = stage.mainBoundaryCount + 1
            if currentActive then
                stage.mainJoinedFlurry = true
            else
                stage.mainLeftFlurry = true
            end
        end
    end
    if stage.removedSeen and not currentActive
        and tonumber(record.sequence) > (tonumber(stage.removedSequence) or 0) then
        if hand == "off_hand" then
            stage.postRemovalOff = true
        else
            stage.postRemovalMain = true
        end
    end
    local snapshot = timer.AttackSnapshot()
    local prediction = hand == "off_hand"
        and stage.pendingOffBoundaryPrediction
        or stage.pendingMainBoundaryPrediction
    local predictionError = prediction
        and prediction.proportionalDeadlineCandidate
        and now - prediction.proportionalDeadlineCandidate or nil
    local anchor = {
        time = now,
        sequence = record.sequence,
        flurryActive = currentActive,
        mainHandSpeed = snapshot.mainHandSpeed,
        offHandSpeed = snapshot.offHandSpeed,
    }
    if hand == "off_hand" then
        stage.lastOffAnchor = anchor
    else
        stage.lastMainAnchor = anchor
    end
    snapshot = timer.HasteSnapshot(stage)
    timer.Marker(
        "CALIBRATION_HASTE_SWING_ANCHOR",
        "flurry_haste_swing_anchor",
        {
            sourceSequence = record.sequence,
            sourceGUID = record.sourceGUID,
            targetGUID = record.targetGUID,
            castKind = record.castKind,
            hand = hand,
            interval = interval,
            crossedAuraBoundary = boundary,
            flurryActive = currentActive,
            flurryStacks = stage.flurryStacks,
            mainHandBoundaryCount = stage.mainBoundaryCount,
            offHandBoundaryCount = stage.offBoundaryCount,
            mainHandJoinedFlurry = stage.mainJoinedFlurry,
            mainHandLeftFlurry = stage.mainLeftFlurry,
            offHandJoinedFlurry = stage.offJoinedFlurry,
            offHandLeftFlurry = stage.offLeftFlurry,
            attackSnapshot = snapshot,
            boundaryPrediction = prediction,
            predictedRescaledRemaining = prediction
                and prediction.rescaledRemainingAfterBoundary or nil,
            predictedRescaledDeadline = prediction
                and prediction.rescaledDeadlineAfterBoundary or nil,
            proportionalDeadlineError = predictionError,
            observedNextHandAnchorTime = now,
            observedNextHandAnchorProvenance = "OBSERVED_UNIT_CASTEVENT_6603",
        }
    )
    if hand == "off_hand" then
        stage.pendingOffBoundaryPrediction = nil
    else
        stage.pendingMainBoundaryPrediction = nil
    end
    stage.lastSnapshot = snapshot
    timer.HasteStageComplete(state)
end

function timer.PollHasteStage(elapsed)
    local state = timer.Database()
    local stage = state.stageC
    if state.status ~= "running" or state.stage ~= timer.StageHaste
        or not stage or not stage.flurryActive then
        return
    end
    stage.livePollElapsed = (tonumber(stage.livePollElapsed) or 0)
        + (tonumber(elapsed) or 0)
    if stage.livePollElapsed < timer.PollInterval then
        return
    end
    stage.livePollElapsed = 0
    local visible = timer.FindFlurry()
    if visible then
        stage.missingFlurryPolls = 0
        return
    end
    stage.missingFlurryPolls = (tonumber(stage.missingFlurryPolls) or 0) + 1
    if stage.missingFlurryPolls < 2 then
        return
    end
    stage.missingFlurryPolls = 0
    timer.ObserveHasteAuraEvent(state, "BUFF_REMOVED_SELF", {
        spellID = stage.flurrySpellID or 12970,
        stackCount = 0,
        syntheticLiveRecheck = true,
    })
end

function timer.PressHasteStage(state)
    local stage = state.stageC
    if not stage or not timer.EnsureCalibrationDualWield(state) then
        return
    end
    if not timer.DualWieldReady(state) then
        return
    end
    if not stage.autoAttackConfirmed then
        if timer.StartAutoAttackFromPress() then
            stage.autoAttackConfirmed = true
            timer.Marker(
                "CALIBRATION_AUTO_ATTACK_START_REQUESTED",
                "flurry_haste_auto_attack_confirmed",
                {
                    cancellationForbidden = true,
                    attackSnapshot = timer.AttackSnapshot(),
                }
            )
            timer.Print("阶段 C：自动攻击已确认；现在挂机等自然白字暴击、乱舞加入和耗尽，不要继续按键。")
        end
    else
        timer.Print("阶段 C：正在自动观察乱舞加入/移除边界；不要取消乱舞，保持挂机。")
    end
end

function timer.HeroicStrikeMatches(record)
    return record and timer.HeroicStrikeSpellIDs[tonumber(record.spellID)] == true
end

function timer.FindCurrentHeroicStrikeAction()
    if type(IsCurrentAction) ~= "function"
        or type(GetActionTexture) ~= "function" then
        return nil, { reason = "missing_action_bar_api" }
    end
    local slot = 1
    while slot <= 172 do
        local currentValue = IsCurrentAction(slot)
        local current = currentValue == 1 or currentValue == true
        if current then
            local actionText, actionSubText, actionSpellID = nil, nil, nil
            if type(GetActionText) == "function" then
                actionText, actionSubText, actionSpellID = GetActionText(slot)
            end
            local texture = GetActionTexture(slot)
            local spellMatches =
                timer.HeroicStrikeSpellIDs[tonumber(actionSpellID)] == true
            local nameMatches = actionText == "英勇打击"
            local textureMatches = type(texture) == "string"
                and string.find(
                    texture, timer.HeroicStrikeTextureFragment, 1, true
                ) ~= nil
            local mappingMatched = spellMatches or nameMatches
            if mappingMatched then
                return slot, {
                    reason = "current_heroic_strike_action_found",
                    actionSlot = slot,
                    actionText = actionText,
                    actionSubText = actionSubText,
                    actionSpellID = tonumber(actionSpellID),
                    actionTexture = texture,
                    spellIDMatched = spellMatches,
                    localizedNameMatched = nameMatches,
                    textureMatched = textureMatches,
                    mappingMatched = true,
                    mappingSource = spellMatches and "action_spell_id"
                        or "localized_action_name",
                    isCurrentAction = true,
                }
            end
        end
        slot = slot + 1
    end
    return nil, {
        reason = "no_current_heroic_strike_action",
        searchedSlots = 172,
        requiredTextureFragment = timer.HeroicStrikeTextureFragment,
    }
end

function timer.SequenceAfter(record, sequence)
    if not record then
        return false
    end
    if not sequence then
        return true
    end
    return (tonumber(record.sequence) or 0) > (tonumber(sequence) or 0)
end

function timer.EnterQueueStage(state, previousStage)
    state.stage = timer.StageQueue
    state.stageD = {
        subtest = "cancel",
        substep = "cancel_queue_press",
        cancelAttempt = 0,
        cancelCompleted = false,
        targetSwitchStatus = "PENDING",
    }
    timer.Marker(
        "CALIBRATION_QUEUE_STAGE_STARTED",
        "heroic_strike_queue_stage_started",
        {
            previousStage = previousStage or timer.StageHaste,
            cancelEvidenceContract =
                "current_HS_slot_then_ClearTarget_TargetUnit_same_guid_then_bounded_no_GO_result_and_next_MH_white_and_OH_continues",
            castSpellByNameCancelForbidden = true,
            queueCodeOneIsAuxiliaryOnly = true,
            targetSwitchOptional = true,
        }
    )
    if state.recoveryOnly then
        timer.Print("已从冻结 bundle 的断点进入阶段 D1 修复采集：先做英勇打击 early queue；queue 接受后，下一硬件按键按 Cat/Cat2 的清目标→选回同一目标路径取消。保持至少 "
            .. tostring(timer.HeroicStrikeRageCost()) .. " 怒气。")
    else
        timer.Print("阶段 C 完成。阶段 D1：先做英勇打击 early queue；queue 接受后，下一硬件按键按 Cat/Cat2 的清目标→选回同一目标路径取消。保持自动攻击和至少 "
            .. tostring(timer.HeroicStrikeRageCost())
            .. " 怒气。下一次按键开始排队。")
    end
end

function timer.QueueMainHandRemaining()
    local snapshot = timer.AttackSnapshot()
    return tonumber(snapshot.mainHandRemaining), snapshot
end

function timer.HeroicStrikeRageCost()
    local rank = 0
    if type(Cat2) == "table"
        and type(Cat2.IsTalentLearned) == "function" then
        local succeeded, observed = pcall(Cat2.IsTalentLearned, 1, 1)
        if succeeded then
            rank = tonumber(observed) or 0
        end
    elseif type(MPIsTalentLearned) == "function" then
        local succeeded, observed = pcall(MPIsTalentLearned, 1, 1)
        if succeeded then
            rank = tonumber(observed) or 0
        end
    end
    if rank < 0 or rank > 3 then
        rank = 0
    end
    return 15 - rank
end

function timer.ResetQueueCancelTrial(state, reason, record)
    local stage = state.stageD
    stage.lastCancelFailureReason = reason
    stage.lastCancelTrial = {
        attempt = stage.cancelAttempt,
        queueAccepted = stage.cancelQueueAccepted == true,
        cancelRequestPath = stage.cancelRequestPath,
        targetCleared = stage.cancelTargetCleared == true,
        targetRestored = stage.cancelTargetRestored == true,
        queuePopped = stage.cancelQueuePopped == true,
        serverGoSeen = stage.cancelServerGoSeen == true,
        resultSeen = stage.cancelResultSeen == true,
        mainWhiteSeen = stage.cancelMainWhiteSeen == true,
        offHandSeen = stage.cancelOffHandContinued == true,
        sourceSequence = record and record.sequence or nil,
    }
    timer.Marker(
        "CALIBRATION_QUEUE_TRIAL_INCOMPLETE",
        "heroic_strike_cancel_incomplete",
        {
            reason = reason,
            sourceEvent = record and record.event or nil,
            sourceSequence = record and record.sequence or nil,
            attempt = stage.cancelAttempt,
            queueAccepted = stage.cancelQueueAccepted == true,
            secondRequestSeen = stage.cancelSecondRequestSequence ~= nil,
            clientCancelSupport = stage.cancelClientRejected == true,
            queuePoppedSupport = stage.cancelQueuePopped == true,
            serverFailureSupport = stage.cancelServerFailed == true,
            cancelActionSlot = stage.cancelActionSlot,
            cancelActionSlotWasCurrent = stage.cancelActionSlotWasCurrent == true,
            cancelRequestPath = stage.cancelRequestPath,
            cancelTargetBeforeGUID = stage.cancelTargetBeforeGUID,
            cancelTargetAfterClearGUID = stage.cancelTargetAfterClearGUID,
            cancelTargetAfterRetargetGUID = stage.cancelTargetAfterRetargetGUID,
            cancelClearTargetIssued = stage.cancelClearTargetIssued == true,
            cancelTargetCleared = stage.cancelTargetCleared == true,
            cancelTargetUnitIssued = stage.cancelTargetUnitIssued == true,
            cancelTargetRestored = stage.cancelTargetRestored == true,
            cancelRestartAttackRequested =
                stage.cancelRestartAttackRequested == true,
            cancelMechanismApplied = stage.cancelActionSlotWasCurrent == true
                and stage.cancelClearTargetIssued == true
                and stage.cancelTargetCleared == true
                and stage.cancelTargetUnitIssued == true
                and stage.cancelTargetRestored == true,
            strongCancelSupport = stage.cancelActionSlotWasCurrent == true
                and stage.cancelClearTargetIssued == true
                and stage.cancelTargetCleared == true
                and stage.cancelTargetUnitIssued == true
                and stage.cancelTargetRestored == true
                and stage.cancelNoGoWindowPassed == true
                and not stage.cancelServerGoSeen
                and not stage.cancelResultSeen
                and stage.cancelMainWhiteSeen == true
                and stage.cancelOffHandContinued == true,
            queueCodeOneIsAuxiliaryOnly = true,
            unexpectedServerGo = stage.cancelServerGoSeen == true,
            unexpectedResult = stage.cancelResultSeen == true,
        }
    )
    stage.substep = "cancel_queue_press"
    stage.cancelQueueRequestSequence = nil
    stage.cancelQueueAccepted = nil
    stage.cancelQueueAcceptedSequence = nil
    stage.cancelSecondRequestSequence = nil
    stage.cancelSecondRequestedAt = nil
    stage.cancelDeadline = nil
    stage.cancelDeadlineElapsed = nil
    stage.cancelObservationTimeout = nil
    stage.cancelClientRejected = nil
    stage.cancelQueuePopped = nil
    stage.cancelServerFailed = nil
    stage.cancelActionSlot = nil
    stage.cancelActionSlotWasCurrent = nil
    stage.cancelActionDescriptor = nil
    stage.cancelRequestPath = nil
    stage.cancelTargetBeforeGUID = nil
    stage.cancelTargetAfterClearGUID = nil
    stage.cancelTargetAfterRetargetGUID = nil
    stage.cancelClearTargetIssued = nil
    stage.cancelTargetCleared = nil
    stage.cancelTargetUnitIssued = nil
    stage.cancelTargetRestored = nil
    stage.cancelRestartAttackRequested = nil
    stage.cancelServerGoSeen = nil
    stage.cancelResultSeen = nil
    stage.cancelMainWhiteSeen = nil
    stage.cancelOffHandContinued = nil
    stage.cancelNoGoWindowPassed = nil
    timer.Print("阶段 D1：本次 cancel 链未计数（" .. tostring(reason)
        .. "）；下一次按键重新 early queue。")
end

function timer.RequestHeroicQueue(state, mode)
    if not timer.TargetReady() then
        return false
    end
    local rage = tonumber(UnitMana("player")) or 0
    local rageCost = timer.HeroicStrikeRageCost()
    if rage < rageCost then
        timer.Print("阶段 D：当前天赋下英勇打击需要至少 "
            .. tostring(rageCost)
            .. " 怒气；保持自动攻击，怒气够后再按。")
        timer.StartAutoAttackFromPress()
        return false
    end
    local remaining, snapshot = timer.QueueMainHandRemaining()
    if remaining == nil then
        timer.Print("阶段 D：Cat2 主手 remaining 不可用，无法证明 early queue。")
        return false
    end
    if remaining < timer.QueueEarlyMinimum then
        timer.Print("阶段 D：等待主手剩余至少 "
            .. tostring(timer.QueueEarlyMinimum) .. " 秒再按；当前="
            .. tostring(remaining) .. "。")
        return false
    end
    local stage = state.stageD
    local marker = timer.Marker(
        "CALIBRATION_HS_QUEUE_REQUESTED",
        mode == "cancel" and "heroic_strike_cancel_primary_requested"
            or "heroic_strike_target_primary_requested",
        {
            transaction = "primary",
            subtest = mode,
            targetGUID = timer.CurrentTargetGUID(),
            rage = rage,
            rageCost = rageCost,
            earlyQueueMinimum = timer.QueueEarlyMinimum,
            mainHandRemaining = remaining,
            mainHandRemainingProvenance = "RECONSTRUCTED_CAT2_TIMER",
            attackSnapshot = snapshot,
            castRequestPath = "CastSpellByName",
            hardwareTriggered = true,
        }
    )
    if mode == "cancel" then
        stage.cancelAttempt = (tonumber(stage.cancelAttempt) or 0) + 1
        stage.cancelQueueRequestSequence = marker and marker.sequence or nil
        stage.cancelQueueRequestAt = GetTime()
        stage.cancelPrimaryMainHandRemaining = remaining
        stage.cancelTargetA = timer.CurrentTargetGUID()
        stage.substep = "cancel_wait_accept"
    else
        stage.targetQueueRequestSequence = marker and marker.sequence or nil
        stage.targetQueueRequestAt = GetTime()
        stage.targetA = timer.CurrentTargetGUID()
        stage.substep = "target_wait_accept"
    end
    CastSpellByName("英勇打击")
    return true
end

function timer.RequestHeroicCancel(state)
    local stage = state.stageD
    local actionSlot, actionDescriptor = timer.FindCurrentHeroicStrikeAction()
    local targetBefore = timer.CurrentTargetGUID()
    if not actionSlot or not targetBefore
        or type(ClearTarget) ~= "function"
        or type(TargetUnit) ~= "function" then
        timer.Marker(
            "CALIBRATION_HS_CANCEL_ACTION_SLOT_MISSING",
            "heroic_strike_cancel_prerequisite_missing",
            {
                primaryQueueSequence = stage.cancelQueueAcceptedSequence,
                actionDescriptor = actionDescriptor,
                targetBeforeGUID = targetBefore,
                clearTargetAvailable = type(ClearTarget) == "function",
                targetUnitAvailable = type(TargetUnit) == "function",
                cancelRequestIssued = false,
                castSpellByNameFallbackForbidden = true,
                hardwareTriggered = true,
            }
        )
        timer.Print("阶段 D1：queue 已接受，但缺少当前高亮的英勇打击动作条格、当前目标或目标切换 API；本次不执行取消。确认目标与动作条后再按 BoC标定。")
        return false
    end
    local remaining, snapshot = timer.QueueMainHandRemaining()
    local window = (tonumber(remaining) or 3.0) + 0.35
    if window < 0.80 then
        window = 0.80
    elseif window > timer.QueueObservationMaximum then
        window = timer.QueueObservationMaximum
    end
    local marker = timer.Marker(
        "CALIBRATION_HS_CANCEL_REQUESTED",
        "heroic_strike_cancel_second_requested",
        {
            transaction = "second_cancel",
            primaryQueueSequence = stage.cancelQueueAcceptedSequence,
            targetGUID = timer.CurrentTargetGUID(),
            mainHandRemaining = remaining,
            mainHandRemainingProvenance = "RECONSTRUCTED_CAT2_TIMER",
            attackSnapshot = snapshot,
            boundedNoResultWindow = window,
            castRequestPath = "ClearTarget_TargetUnit_same_guid",
            cancelRequestPath = "ClearTarget_TargetUnit_same_guid",
            actionSlot = actionSlot,
            actionDescriptor = actionDescriptor,
            actionSlotWasCurrent = actionDescriptor.isCurrentAction == true,
            targetBeforeGUID = targetBefore,
            hardwareTriggered = true,
        }
    )
    stage.cancelSecondRequestSequence = marker and marker.sequence or nil
    stage.cancelSecondRequestedAt = GetTime()
    stage.cancelDeadline = stage.cancelSecondRequestedAt + window
    stage.cancelObservationTimeout = stage.cancelDeadline + timer.QueueOutcomeTimeout
    stage.cancelActionSlot = actionSlot
    stage.cancelActionSlotWasCurrent = actionDescriptor.isCurrentAction == true
    stage.cancelActionDescriptor = actionDescriptor
    stage.cancelRequestPath = "ClearTarget_TargetUnit_same_guid"
    stage.cancelTargetBeforeGUID = targetBefore
    stage.cancelClearTargetIssued = true
    stage.substep = "cancel_observe"
    ClearTarget()
    stage.cancelTargetAfterClearGUID = timer.CurrentTargetGUID()
    stage.cancelTargetCleared = stage.cancelTargetAfterClearGUID == nil
    stage.cancelTargetUnitIssued = true
    TargetUnit(targetBefore)
    stage.cancelTargetAfterRetargetGUID = timer.CurrentTargetGUID()
    stage.cancelTargetRestored =
        stage.cancelTargetAfterRetargetGUID == targetBefore
    stage.cancelRestartAttackRequested = timer.StartAutoAttackFromPress() == true
    timer.Marker(
        "CALIBRATION_HS_CANCEL_RETARGET_APPLIED",
        "heroic_strike_cancel_retarget_applied",
        {
            attempt = stage.cancelAttempt,
            primaryQueueSequence = stage.cancelQueueAcceptedSequence,
            secondRequestSequence = stage.cancelSecondRequestSequence,
            cancelRequestPath = stage.cancelRequestPath,
            actionSlot = actionSlot,
            actionSlotWasCurrent = stage.cancelActionSlotWasCurrent == true,
            targetBeforeGUID = targetBefore,
            targetAfterClearGUID = stage.cancelTargetAfterClearGUID,
            targetAfterRetargetGUID = stage.cancelTargetAfterRetargetGUID,
            clearTargetIssued = stage.cancelClearTargetIssued == true,
            targetCleared = stage.cancelTargetCleared == true,
            targetUnitIssued = stage.cancelTargetUnitIssued == true,
            targetRestored = stage.cancelTargetRestored == true,
            restartAttackRequested =
                stage.cancelRestartAttackRequested == true,
        }
    )
    if not stage.cancelTargetRestored then
        timer.ResetQueueCancelTrial(
            state, "same_target_not_restored_after_cancel_request"
        )
        return false
    end
    timer.Print("阶段 D1：已按 Cat/Cat2 路径清目标并选回同一目标；不要再按，等待下一主手明确为 6603 白字（此前无 HS GO/result）及副手继续。")
    return true
end

function timer.FindAdjacentTargetPair()
    if type(Cat2) ~= "table" or type(Cat2.ScanNearbyEnemies) ~= "function" then
        return nil, nil, "missing_scan_api"
    end
    local count, _, list = Cat2.ScanNearbyEnemies(5)
    if tonumber(count) ~= 2 or type(list) ~= "table" then
        return nil, nil, "requires_exactly_two_adjacent_attackable_targets"
    end
    local current = timer.CurrentTargetGUID()
    if not current or list[current] ~= true then
        return nil, nil, "current_target_not_in_adjacent_pair"
    end
    local other = nil
    for guid in pairs(list) do
        if guid ~= current then
            other = guid
        end
    end
    if not other then
        return nil, nil, "second_target_missing"
    end
    return current, other, nil
end

function timer.HoldOptionalTargetSwitch(state, reason)
    local stage = state.stageD
    stage.targetSwitchStatus = "EXTERNAL_HOLD"
    stage.targetSwitchHoldReason = reason
    timer.Marker(
        "CALIBRATION_EXTERNAL_HOLD",
        "heroic_strike_target_switch_external_hold",
        {
            holdScope = "optional_target_switch",
            reason = reason,
            cancelSubtestCompleted = stage.cancelCompleted == true,
            campaignContinues = true,
        }
    )
    timer.Print("阶段 D2：现场不满足恰好两个相邻可攻击目标，记为 EXTERNAL_HOLD；不阻塞木桩主流程，进入装备恢复。")
    timer.EnterRestoreStage(state)
end

function timer.PrepareTargetSwitch(state)
    local stage = state.stageD
    local first, second, reason = timer.FindAdjacentTargetPair()
    if not first then
        timer.HoldOptionalTargetSwitch(state, reason)
        return false
    end
    stage.subtest = "target_switch"
    stage.substep = "target_queue_press"
    stage.targetA = first
    stage.targetB = second
    stage.targetSwitchStatus = "RUNNING"
    timer.Marker(
        "CALIBRATION_HS_TARGET_PAIR_READY",
        "heroic_strike_target_pair_ready",
        {
            targetA = first,
            targetB = second,
            exactAdjacentTargetCount = 2,
        }
    )
    timer.Print("阶段 D2：检测到恰好两个相邻目标。当前 A；下一次按键对 A early queue，接受后再按一次只切到 B。")
    return true
end

function timer.FinishQueueCancel(state)
    local stage = state.stageD
    stage.cancelCompleted = true
    timer.Marker(
        "CALIBRATION_HS_CANCEL_COMPLETED",
        "heroic_strike_cancel_completed",
        {
            attempt = stage.cancelAttempt,
            primaryQueueSequence = stage.cancelQueueAcceptedSequence,
            secondRequestSequence = stage.cancelSecondRequestSequence,
            clientCancelSupport = stage.cancelClientRejected == true,
            queuePoppedSupport = stage.cancelQueuePopped == true,
            serverFailureSupport = stage.cancelServerFailed == true,
            cancelActionSlot = stage.cancelActionSlot,
            cancelActionSlotWasCurrent = stage.cancelActionSlotWasCurrent == true,
            cancelActionDescriptor = stage.cancelActionDescriptor,
            cancelRequestPath = stage.cancelRequestPath,
            cancelTargetBeforeGUID = stage.cancelTargetBeforeGUID,
            cancelTargetAfterClearGUID = stage.cancelTargetAfterClearGUID,
            cancelTargetAfterRetargetGUID = stage.cancelTargetAfterRetargetGUID,
            cancelClearTargetIssued = stage.cancelClearTargetIssued == true,
            cancelTargetCleared = stage.cancelTargetCleared == true,
            cancelTargetUnitIssued = stage.cancelTargetUnitIssued == true,
            cancelTargetRestored = stage.cancelTargetRestored == true,
            cancelRestartAttackRequested =
                stage.cancelRestartAttackRequested == true,
            cancelMechanismApplied = stage.cancelActionSlotWasCurrent == true
                and stage.cancelClearTargetIssued == true
                and stage.cancelTargetCleared == true
                and stage.cancelTargetUnitIssued == true
                and stage.cancelTargetRestored == true,
            strongCancelSupport = stage.cancelActionSlotWasCurrent == true
                and stage.cancelClearTargetIssued == true
                and stage.cancelTargetCleared == true
                and stage.cancelTargetUnitIssued == true
                and stage.cancelTargetRestored == true
                and stage.cancelNoGoWindowPassed == true
                and not stage.cancelServerGoSeen
                and not stage.cancelResultSeen
                and stage.cancelMainWhiteSeen == true
                and stage.cancelOffHandContinued == true,
            queueCodeOneIsAuxiliaryOnly = true,
            boundedNoGoResult = stage.cancelNoGoWindowPassed == true,
            nextMainHandWasWhite = stage.cancelMainWhiteSeen == true,
            offHandContinued = stage.cancelOffHandContinued == true,
            nextMainHandSequence = stage.cancelMainWhiteSequence,
            offHandSequence = stage.cancelOffHandSequence,
            nextMainHandEvidence = stage.cancelMainHandEvidence
                or "AUTO_ATTACK_SELF",
            offHandEvidence = stage.cancelOffHandEvidence
                or "AUTO_ATTACK_SELF",
        }
    )
    timer.PrepareTargetSwitch(state)
end

function timer.MaybeFinishQueueCancel(state)
    local stage = state.stageD
    local cancelMechanismApplied = stage.cancelActionSlotWasCurrent == true
        and stage.cancelClearTargetIssued == true
        and stage.cancelTargetCleared == true
        and stage.cancelTargetUnitIssued == true
        and stage.cancelTargetRestored == true
    if stage.cancelNoGoWindowPassed and cancelMechanismApplied
        and not stage.cancelServerGoSeen and not stage.cancelResultSeen
        and stage.cancelMainWhiteSeen and stage.cancelOffHandContinued then
        timer.FinishQueueCancel(state)
        return true
    end
    return false
end

function timer.FinishTargetSwitch(state, rule, record, finalTargetGUID)
    local stage = state.stageD
    stage.targetSwitchStatus = "COMPLETED"
    stage.targetSwitchRule = rule
    stage.targetFinalGUID = finalTargetGUID
    timer.Marker(
        "CALIBRATION_HS_TARGET_SWITCH_RULE",
        "heroic_strike_target_switch_rule_observed",
        {
            targetA = stage.targetA,
            targetB = stage.targetB,
            targetChangedSequence = stage.targetChangedSequence,
            queueAcceptedSequence = stage.targetQueueAcceptedSequence,
            finalRule = rule,
            finalActionTargetGUID = finalTargetGUID,
            sourceEvent = record and record.event or nil,
            sourceSequence = record and record.sequence or nil,
            serverGoTargetGUID = stage.targetGoTargetGUID,
            resultTargetGUID = stage.targetResultTargetGUID,
        }
    )
    timer.EnterRestoreStage(state)
end

function timer.ResetTargetSwitchTrial(state, reason, record)
    local stage = state.stageD
    timer.Marker(
        "CALIBRATION_QUEUE_TRIAL_INCOMPLETE",
        "heroic_strike_target_switch_incomplete",
        {
            reason = reason,
            sourceEvent = record and record.event or nil,
            sourceSequence = record and record.sequence or nil,
            targetA = stage.targetA,
            targetB = stage.targetB,
            queueAcceptedSequence = stage.targetQueueAcceptedSequence,
            serverGoTargetGUID = stage.targetGoTargetGUID,
            resultTargetGUID = stage.targetResultTargetGUID,
        }
    )
    stage.substep = "target_queue_press"
    stage.targetQueueRequestSequence = nil
    stage.targetQueueAccepted = nil
    stage.targetQueueAcceptedSequence = nil
    stage.targetQueueAcceptedGUID = nil
    stage.targetSwitchRequestSequence = nil
    stage.targetChangedSequence = nil
    stage.targetChangedAt = nil
    stage.targetOutcomeDeadline = nil
    stage.targetGoSequence = nil
    stage.targetGoTargetGUID = nil
    stage.targetResultSequence = nil
    stage.targetResultTargetGUID = nil
    timer.Print("阶段 D2：本次目标切换链未计数（" .. tostring(reason)
        .. "）；保持 A 为当前目标，下一次按键重新 early queue。")
end

function timer.ObserveQueueSwingAnchor(state, record)
    local stage = state.stageD
    if not timer.IsNormalSwingAnchor(record) then
        return
    end
    local offHand = record.castKind == "OFFHAND"
    if stage.subtest == "cancel" and stage.cancelSecondRequestSequence
        and timer.SequenceAfter(record, stage.cancelSecondRequestSequence) then
        if offHand then
            stage.cancelOffHandContinued = true
            stage.cancelOffHandSequence = record.sequence
            stage.cancelOffHandEvidence = "UNIT_CASTEVENT_6603_OFFHAND"
        else
            stage.cancelMainWhiteSeen = true
            stage.cancelMainWhiteSequence = record.sequence
            stage.cancelMainWhiteTargetGUID = record.targetGUID
            stage.cancelMainHandEvidence = "UNIT_CASTEVENT_6603_MAINHAND_NO_HS_GO_RESULT"
            if not stage.cancelServerGoSeen and not stage.cancelResultSeen then
                stage.cancelNoGoWindowPassed = true
                timer.Marker(
                    "CALIBRATION_HS_CANCEL_WINDOW_CLOSED",
                    "heroic_strike_cancel_closed_by_next_mainhand_white",
                    {
                        secondRequestSequence =
                            stage.cancelSecondRequestSequence,
                        sourceSequence = record.sequence,
                        closeEvidence =
                            "next_MAINHAND_6603_without_prior_HS_GO_or_result",
                        cancelRequestPath = stage.cancelRequestPath,
                        queuePoppedSupport =
                            stage.cancelQueuePopped == true,
                        serverGoSeen = false,
                        resultSeen = false,
                        boundedNoGoResult = true,
                    }
                )
            end
        end
        timer.Marker(
            "CALIBRATION_HS_CANCEL_SWING_ANCHOR",
            "heroic_strike_cancel_swing_anchor",
            {
                sourceSequence = record.sequence,
                castKind = record.castKind,
                targetGUID = record.targetGUID,
                mainHandAnchorSeen = stage.cancelMainWhiteSeen == true,
                offHandAnchorSeen = stage.cancelOffHandContinued == true,
                boundedNoGoResult = stage.cancelNoGoWindowPassed == true,
            }
        )
        timer.MaybeFinishQueueCancel(state)
    elseif stage.subtest == "target_switch" and stage.targetChangedSequence
        and timer.SequenceAfter(record, stage.targetChangedSequence)
        and not offHand and not stage.targetGoSequence then
        timer.FinishTargetSwitch(
            state, "queue_cleared_on_target_change_next_MH_6603",
            record, record.targetGUID
        )
    end
end

function timer.ObserveQueueCast(state, record)
    local stage = state.stageD
    if not timer.HeroicStrikeMatches(record) then
        return
    end
    local castType = tonumber(record.castType)
    if stage.substep == "cancel_wait_accept"
        and timer.SequenceAfter(record, stage.cancelQueueRequestSequence) then
        if record.castSucceeded == true and castType == 2 then
            stage.cancelQueueAccepted = true
            stage.cancelQueueAcceptedSequence = record.sequence
            stage.substep = "cancel_second_press"
            timer.Marker(
                "CALIBRATION_HS_QUEUE_ACCEPTED",
                "heroic_strike_cancel_primary_accepted",
                {
                    transaction = "primary",
                    subtest = "cancel",
                    sourceSequence = record.sequence,
                    castType = castType,
                    targetGUID = record.targetGUID,
                    acceptanceEvidence = "SPELL_CAST_EVENT_success_on_swing",
                }
            )
            timer.Print("阶段 D1：queue 已接受；下一次按键只 cancel。")
        elseif record.castSucceeded == false then
            timer.ResetQueueCancelTrial(state, "primary_client_rejected", record)
        end
    elseif stage.substep == "cancel_observe"
        and timer.SequenceAfter(record, stage.cancelSecondRequestSequence) then
        if record.castSucceeded == false and castType == 2 then
            stage.cancelClientRejected = true
            stage.cancelClientRejectedSequence = record.sequence
        elseif record.castSucceeded == true then
            stage.cancelSecondUnexpectedSuccess = true
        end
    elseif stage.substep == "target_wait_accept"
        and timer.SequenceAfter(record, stage.targetQueueRequestSequence) then
        if record.castSucceeded == true and castType == 2 then
            stage.targetQueueAccepted = true
            stage.targetQueueAcceptedSequence = record.sequence
            stage.targetQueueAcceptedGUID = record.targetGUID
            stage.substep = "target_switch_press"
            timer.Marker(
                "CALIBRATION_HS_QUEUE_ACCEPTED",
                "heroic_strike_target_primary_accepted",
                {
                    transaction = "primary",
                    subtest = "target_switch",
                    sourceSequence = record.sequence,
                    castType = castType,
                    targetA = stage.targetA,
                    castTargetGUID = record.targetGUID,
                    acceptanceEvidence = "SPELL_CAST_EVENT_success_on_swing",
                }
            )
            timer.Print("阶段 D2：A 上 queue 已接受；下一次按键只切换到 B。")
        elseif record.castSucceeded == false then
            stage.substep = "target_queue_press"
            timer.Print("阶段 D2：A 上 queue 未接受；下一次按键重试。")
        end
    end
end

function timer.ObserveQueueCode(state, record)
    local stage = state.stageD
    if not timer.HeroicStrikeMatches(record) then
        return
    end
    local code = tonumber(record.queueEventCode)
    if stage.substep == "cancel_observe"
        and timer.SequenceAfter(record, stage.cancelSecondRequestSequence)
        and code == 1 then
        stage.cancelQueuePopped = true
        stage.cancelQueuePoppedSequence = record.sequence
    elseif stage.substep == "cancel_wait_accept" and code == 0 then
        stage.cancelPrimaryQueueCodeSeen = true
    elseif stage.substep == "target_wait_accept" and code == 0 then
        stage.targetPrimaryQueueCodeSeen = true
    end
end

function timer.ObserveQueueFailure(state, record)
    local stage = state.stageD
    if not timer.HeroicStrikeMatches(record) then
        return
    end
    if stage.substep == "cancel_observe"
        and timer.SequenceAfter(record, stage.cancelSecondRequestSequence) then
        stage.cancelServerFailed = true
        stage.cancelServerFailureSequence = record.sequence
    elseif stage.substep == "cancel_wait_accept" then
        timer.ResetQueueCancelTrial(state, "primary_server_failed", record)
    elseif stage.substep == "target_wait_accept" then
        stage.substep = "target_queue_press"
        timer.Print("阶段 D2：A 上 queue 被服务器拒绝；下一次按键重试。")
    end
end

function timer.ObserveQueueGo(state, record)
    local stage = state.stageD
    if not timer.HeroicStrikeMatches(record) then
        return
    end
    if stage.subtest == "cancel" and stage.cancelQueueAccepted then
        stage.cancelServerGoSeen = true
        stage.cancelServerGoSequence = record.sequence
        if stage.cancelSecondRequestSequence then
            timer.ResetQueueCancelTrial(
                state, "queued_attack_executed_after_cancel_request", record
            )
        else
            timer.ResetQueueCancelTrial(
                state, "queued_attack_executed_before_cancel_request", record
            )
        end
    elseif stage.subtest == "target_switch" and stage.targetQueueAccepted then
        if not stage.targetChangedSequence then
            stage.targetGoTargetGUID = record.targetGUID
            timer.ResetTargetSwitchTrial(
                state, "queued_attack_executed_before_target_switch", record
            )
        elseif timer.SequenceAfter(record, stage.targetChangedSequence) then
            stage.targetGoSequence = record.sequence
            stage.targetGoTargetGUID = record.targetGUID
        end
    end
end

function timer.ObserveQueueResult(state, eventName, record)
    local stage = state.stageD
    if not timer.HeroicStrikeMatches(record) then
        return
    end
    if stage.subtest == "cancel" and stage.cancelQueueAccepted then
        stage.cancelResultSeen = true
        stage.cancelResultSequence = record.sequence
        if stage.cancelSecondRequestSequence then
            timer.ResetQueueCancelTrial(
                state, "queued_result_observed_after_cancel_request", record
            )
        else
            timer.ResetQueueCancelTrial(
                state, "queued_result_observed_before_cancel_request", record
            )
        end
    elseif stage.subtest == "target_switch" and stage.targetQueueAccepted then
        if not stage.targetChangedSequence then
            stage.targetResultTargetGUID = record.targetGUID
            timer.ResetTargetSwitchTrial(
                state, "queued_result_before_target_switch", record
            )
        elseif timer.SequenceAfter(record, stage.targetChangedSequence) then
            stage.targetResultSequence = record.sequence
            stage.targetResultTargetGUID = record.targetGUID
            local rule = "unexpected_target_guid"
            if record.targetGUID == stage.targetB then
                rule = "queue_follows_current_target_B"
            elseif record.targetGUID == stage.targetA then
                rule = "queue_remains_bound_to_request_target_A"
            end
            timer.FinishTargetSwitch(state, rule, record, record.targetGUID)
        end
    end
end

function timer.ObserveQueueAutoResult(state, record)
    local stage = state.stageD
    local offHand = timer.IsOffHandHitInfo(record.hitInfo)
    if stage.subtest == "cancel" and stage.cancelSecondRequestSequence
        and timer.SequenceAfter(record, stage.cancelSecondRequestSequence) then
        if offHand then
            stage.cancelOffHandContinued = true
            stage.cancelOffHandSequence = record.sequence
            stage.cancelOffHandEvidence = "AUTO_ATTACK_SELF"
        else
            stage.cancelMainWhiteSeen = true
            stage.cancelMainWhiteSequence = record.sequence
            stage.cancelMainWhiteTargetGUID = record.targetGUID
            stage.cancelMainHandEvidence = "AUTO_ATTACK_SELF"
        end
        timer.MaybeFinishQueueCancel(state)
    elseif stage.subtest == "target_switch" and stage.targetChangedSequence
        and timer.SequenceAfter(record, stage.targetChangedSequence)
        and not offHand and not stage.targetGoSequence then
        timer.FinishTargetSwitch(
            state, "queue_cleared_on_target_change_next_MH_white",
            record, record.targetGUID
        )
    end
end

function timer.ObserveTargetChanged(state, record)
    local stage = state.stageD
    if not stage or stage.substep ~= "target_wait_change" then
        return
    end
    local observed = record and record.state and record.state.targetGUID
        or timer.CurrentTargetGUID()
    stage.targetChangedSequence = record and record.sequence or nil
    stage.targetObservedAfterChange = observed
    if observed ~= stage.targetB then
        timer.HoldOptionalTargetSwitch(state, "target_switch_did_not_select_B")
        return
    end
    stage.substep = "target_wait_outcome"
    stage.targetChangedAt = tonumber(record and record.time) or GetTime()
    stage.targetOutcomeDeadline = stage.targetChangedAt + timer.QueueOutcomeTimeout
    timer.Marker(
        "CALIBRATION_HS_TARGET_CHANGED",
        "heroic_strike_target_changed_to_B",
        {
            sourceSequence = record and record.sequence or nil,
            targetA = stage.targetA,
            targetB = stage.targetB,
            observedTargetGUID = observed,
            queueAcceptedSequence = stage.targetQueueAcceptedSequence,
        }
    )
    timer.Print("阶段 D2：已切到 B；等待下一主手，自动判断 queue 的最终目标/清除规则。")
end

function timer.PressQueueStage(state)
    local stage = state.stageD
    if not stage or not timer.EnsureCalibrationDualWield(state)
        or not timer.DualWieldReady(state) then
        return
    end
    if stage.substep == "cancel_queue_press" then
        timer.StartAutoAttackFromPress()
        timer.RequestHeroicQueue(state, "cancel")
    elseif stage.substep == "cancel_second_press" then
        timer.RequestHeroicCancel(state)
    elseif stage.substep == "target_queue_press" then
        timer.StartAutoAttackFromPress()
        timer.RequestHeroicQueue(state, "target_switch")
    elseif stage.substep == "target_switch_press" then
        local marker = timer.Marker(
            "CALIBRATION_HS_TARGET_SWITCH_REQUESTED",
            "heroic_strike_target_switch_requested",
            {
                targetA = stage.targetA,
                targetB = stage.targetB,
                queueAcceptedSequence = stage.targetQueueAcceptedSequence,
                actionRequestPath = "TargetUnit",
                hardwareTriggered = true,
            }
        )
        stage.targetSwitchRequestSequence = marker and marker.sequence or nil
        stage.substep = "target_wait_change"
        TargetUnit(stage.targetB)
    else
        timer.Print("阶段 D：当前正在等待事件，暂时无需继续按键；substep="
            .. tostring(stage.substep) .. "。")
    end
end

function timer.PollQueueStage()
    local state = timer.Database()
    if state.status ~= "running" or state.stage ~= timer.StageQueue
        or not state.stageD then
        return
    end
    local stage = state.stageD
    local now = GetTime()
    if stage.substep == "cancel_observe" and stage.cancelDeadline
        and now >= stage.cancelDeadline
        and not stage.cancelDeadlineElapsed then
        stage.cancelDeadlineElapsed = true
        timer.Marker(
            "CALIBRATION_HS_CANCEL_WINDOW_ELAPSED",
            "heroic_strike_cancel_timer_window_elapsed_diagnostic",
            {
                secondRequestSequence = stage.cancelSecondRequestSequence,
                clientCancelSupport = stage.cancelClientRejected == true,
                queuePoppedSupport = stage.cancelQueuePopped == true,
                serverFailureSupport = stage.cancelServerFailed == true,
                cancelRequestPath = stage.cancelRequestPath,
                actionSlotWasCurrent =
                    stage.cancelActionSlotWasCurrent == true,
                clearTargetIssued = stage.cancelClearTargetIssued == true,
                targetCleared = stage.cancelTargetCleared == true,
                targetUnitIssued = stage.cancelTargetUnitIssued == true,
                targetRestored = stage.cancelTargetRestored == true,
                targetBeforeGUID = stage.cancelTargetBeforeGUID,
                targetAfterClearGUID = stage.cancelTargetAfterClearGUID,
                targetAfterRetargetGUID =
                    stage.cancelTargetAfterRetargetGUID,
                serverGoSeen = stage.cancelServerGoSeen == true,
                resultSeen = stage.cancelResultSeen == true,
                boundedNoGoResult = stage.cancelNoGoWindowPassed == true,
                completionEvidencePending =
                    not stage.cancelNoGoWindowPassed,
            }
        )
    end
    if stage.substep == "cancel_observe" and stage.cancelObservationTimeout
        and now >= stage.cancelObservationTimeout then
        timer.ResetQueueCancelTrial(state, "cancel_evidence_timeout")
    elseif stage.substep == "target_wait_outcome" and stage.targetOutcomeDeadline
        and now >= stage.targetOutcomeDeadline then
        if stage.targetGoTargetGUID then
            timer.FinishTargetSwitch(
                state, "server_GO_target_without_result",
                nil, stage.targetGoTargetGUID
            )
        else
            timer.HoldOptionalTargetSwitch(state, "target_outcome_timeout")
        end
    end
end

function timer.EnterRestoreStage(state)
    state.stage = timer.StageRestore
    state.stageRestore = { substep = "stop_attack" }
    timer.Marker(
        "CALIBRATION_LOADOUT_RESTORE_STARTED",
        "timer_original_loadout_restore_started",
        {
            originalMainHandItemID = state.originalMainHandItemID,
            originalOffHandItemID = state.originalOffHandItemID,
            currentMainHandItemID = timer.ItemID(timer.InventoryLink(16)),
            currentOffHandItemID = timer.ItemID(timer.InventoryLink(17)),
            loadoutReferenceKind = state.recoveryOnly
                and state.recoveryLoadoutEvidence or "campaign_start_snapshot",
        }
    )
    if state.recoveryOnly then
        timer.Print("阶段 D 修复采集完成。下一次按键只停止自动攻击；再按同一键恢复先前 COMBATANT_INFO 中的参考武器，核对后提示最终 /reload。")
    else
        timer.Print("采集阶段完成。下一次按键只停止自动攻击；再按同一键逐件恢复开始前武器，核对后自动提示最终 /reload。")
    end
end

function timer.PressRestoreStage(state)
    local restore = state.stageRestore
    if restore.substep == "stop_attack" then
        timer.StopAutoAttackFromPress()
        restore.substep = "restore_weapons"
        timer.Print("自动攻击已停止；下一次按键开始恢复原武器。")
        return
    end
    if not timer.RestoreOriginalLoadoutFromPress(state) then
        return
    end
    if not timer.OriginalLoadoutMatches(state) then
        timer.Print("原武器尚未完全恢复；继续按同一个键。")
        return
    end
    state.loadoutRestored = true
    timer.Marker(
        "CALIBRATION_LOADOUT_RESTORED",
        "timer_original_loadout_restored",
        {
            originalMainHandItemID = state.originalMainHandItemID,
            originalOffHandItemID = state.originalOffHandItemID,
            restoredMainHandItemID = timer.ItemID(timer.InventoryLink(16)),
            restoredOffHandItemID = timer.ItemID(timer.InventoryLink(17)),
        }
    )
    if state.abortAfterRestore then
        timer.FinishAbort(state)
    else
        timer.Complete(state)
    end
end

function timer.Press()
    local state = timer.Database()
    if state.status == "awaiting_export_reload" then
        if state.recoveryOnly then
            timer.Print("阶段 D 修复采集及参考武器恢复已完成；现在只输入一次 /reload，交给 Windows 与明确引用的 A-C source run 合并。")
        else
            timer.Print("四阶段采集及原武器恢复已完成；现在只输入一次 /reload 保存并交给 Windows 后台。")
        end
        timer.RefreshGuide(nil)
        return
    elseif state.status == "exported_reload_seen" then
        timer.Print("Timer v1 数据已经写盘，无需再按。")
        timer.RefreshGuide(nil)
        return
    elseif state.status ~= "running" then
        timer.Print("Timer v1 尚未启动；输入 /boccal timer。")
        timer.RefreshGuide(nil)
        return
    end
    if state.stage == timer.StageTimer then
        timer.PressTimerStage(state)
    elseif state.stage == timer.StageSwing then
        timer.PressSwingStage(state)
    elseif state.stage == timer.StageHaste then
        timer.PressHasteStage(state)
    elseif state.stage == timer.StageQueue then
        timer.PressQueueStage(state)
    elseif state.stage == timer.StageRestore then
        timer.PressRestoreStage(state)
    end
    timer.RefreshGuide(nil)
end

function timer.OnObservedEvent(eventName, record)
    local state = timer.Database()
    if state.status ~= "running" then
        return false
    end
    if state.stage == timer.StageTimer and state.attempt then
        local descriptor = timer.Spells[state.attempt.spellKey]
        local matches = timer.SpellMatches(descriptor, record and record.spellID)
        if eventName == "SPELL_CAST_EVENT" and matches then
            if state.attempt.retryRequested
                and (not state.attempt.retryRequestSequence
                    or tonumber(record.sequence) > state.attempt.retryRequestSequence) then
                if record.castSucceeded == false then
                    state.attempt.retryClientRejected = true
                    state.attempt.retryFailureSeen = true
                    state.attempt.retryClientCastSequence = record.sequence
                else
                    state.attempt.retryUnexpectedClientSuccess = true
                end
            elseif record.castSucceeded == true then
                state.attempt.clientCastSeen = true
                state.attempt.clientCastSequence = record.sequence
                state.attempt.clientCastTargetGUID = record.targetGUID
            else
                timer.RejectTimerAttempt(state, "client_cast_rejected")
                return true
            end
        elseif eventName == "SPELL_START_SELF" and matches then
            if state.attempt.retryRequested
                and (not state.attempt.retryRequestSequence
                    or tonumber(record.sequence) > state.attempt.retryRequestSequence) then
                state.attempt.retryUnexpectedStart = true
            else
                state.attempt.startSeen = true
                state.attempt.startSequence = record.sequence
            end
        elseif eventName == "SPELL_GO_SELF" and matches then
            if state.attempt.retryRequested
                and (not state.attempt.retryRequestSequence
                    or tonumber(record.sequence) > state.attempt.retryRequestSequence) then
                state.attempt.retryUnexpectedGo = true
            else
                state.attempt.goSeen = true
                state.attempt.goAt = tonumber(record.time) or GetTime()
                state.attempt.goSequence = record.sequence
                state.attempt.goTargetGUID = record.targetGUID
            end
        elseif eventName == "SPELL_FAILED_SELF" and matches
            and state.attempt.retryRequested then
            state.attempt.retryServerFailed = true
            state.attempt.retryFailureSeen = true
            state.attempt.retryServerFailureSequence = record.sequence
        elseif eventName == "SPELL_UPDATE_COOLDOWN" then
            state.attempt.cooldownEventSeen = true
            if not state.attempt.cooldownEventSequence then
                state.attempt.cooldownEventSequence = record.sequence
            end
        end
        if matches or eventName == "SPELL_UPDATE_COOLDOWN" then
            timer.ObserveTimerEvent(state, descriptor, eventName, record)
        end
    elseif state.stage == timer.StageSwing
        and eventName == "UNIT_CASTEVENT" then
        timer.ObserveSwingAnchor(state, record)
    elseif state.stage == timer.StageSwing
        and (eventName == "BUFF_ADDED_SELF"
            or eventName == "BUFF_REMOVED_SELF") then
        timer.ObserveSwingAuraEvent(state, eventName, record)
    elseif state.stage == timer.StageHaste and eventName == "AUTO_ATTACK_SELF" then
        timer.ObserveHasteAutoResult(state, record)
    elseif state.stage == timer.StageHaste
        and (eventName == "BUFF_ADDED_SELF"
            or eventName == "BUFF_REMOVED_SELF") then
        timer.ObserveHasteAuraEvent(state, eventName, record)
    elseif state.stage == timer.StageHaste and eventName == "UNIT_CASTEVENT" then
        timer.ObserveHasteSwingAnchor(state, record)
    elseif state.stage == timer.StageQueue and eventName == "SPELL_CAST_EVENT" then
        timer.ObserveQueueCast(state, record)
    elseif state.stage == timer.StageQueue and eventName == "SPELL_QUEUE_EVENT" then
        timer.ObserveQueueCode(state, record)
    elseif state.stage == timer.StageQueue and eventName == "SPELL_FAILED_SELF" then
        timer.ObserveQueueFailure(state, record)
    elseif state.stage == timer.StageQueue and eventName == "SPELL_GO_SELF" then
        timer.ObserveQueueGo(state, record)
    elseif state.stage == timer.StageQueue
        and (eventName == "SPELL_DAMAGE_EVENT_SELF"
            or eventName == "SPELL_MISS_SELF") then
        timer.ObserveQueueResult(state, eventName, record)
    elseif state.stage == timer.StageQueue and eventName == "AUTO_ATTACK_SELF" then
        timer.ObserveQueueAutoResult(state, record)
    elseif state.stage == timer.StageQueue and eventName == "UNIT_CASTEVENT" then
        timer.ObserveQueueSwingAnchor(state, record)
    elseif state.stage == timer.StageQueue and eventName == "PLAYER_TARGET_CHANGED" then
        timer.ObserveTargetChanged(state, record)
    end
    return true
end

function timer.HeroicStrikeSummary(state)
    local stage = state.stageD or {}
    return {
        cancelCompleted = stage.cancelCompleted == true,
        earlyQueueMinimum = timer.QueueEarlyMinimum,
        primaryMainHandRemaining = stage.cancelPrimaryMainHandRemaining,
        cancelActionSlot = stage.cancelActionSlot,
        cancelActionSlotWasCurrent =
            stage.cancelActionSlotWasCurrent == true,
        cancelRequestPath = stage.cancelRequestPath,
        cancelTargetBeforeGUID = stage.cancelTargetBeforeGUID,
        cancelTargetAfterClearGUID = stage.cancelTargetAfterClearGUID,
        cancelTargetAfterRetargetGUID = stage.cancelTargetAfterRetargetGUID,
        cancelClearTargetIssued = stage.cancelClearTargetIssued == true,
        cancelTargetCleared = stage.cancelTargetCleared == true,
        cancelTargetUnitIssued = stage.cancelTargetUnitIssued == true,
        cancelTargetRestored = stage.cancelTargetRestored == true,
        cancelRestartAttackRequested =
            stage.cancelRestartAttackRequested == true,
        cancelMechanismApplied = stage.cancelActionSlotWasCurrent == true
            and stage.cancelClearTargetIssued == true
            and stage.cancelTargetCleared == true
            and stage.cancelTargetUnitIssued == true
            and stage.cancelTargetRestored == true,
        strongCancelSupport = stage.cancelActionSlotWasCurrent == true
            and stage.cancelClearTargetIssued == true
            and stage.cancelTargetCleared == true
            and stage.cancelTargetUnitIssued == true
            and stage.cancelTargetRestored == true
            and stage.cancelNoGoWindowPassed == true
            and not stage.cancelServerGoSeen
            and not stage.cancelResultSeen
            and stage.cancelMainWhiteSeen == true
            and stage.cancelOffHandContinued == true,
        boundedNoGoResult = stage.cancelNoGoWindowPassed == true,
        unexpectedServerGo = stage.cancelServerGoSeen == true,
        unexpectedResult = stage.cancelResultSeen == true,
        castSpellByNameCancelForbidden = true,
        sameSpellUseActionCancelForbidden = true,
        queueCodeOneIsAuxiliaryOnly = true,
        nextMainHandWasWhite = stage.cancelMainWhiteSeen == true,
        offHandContinued = stage.cancelOffHandContinued == true,
        targetSwitchStatus = stage.targetSwitchStatus,
        targetSwitchRule = stage.targetSwitchRule,
        targetSwitchHoldReason = stage.targetSwitchHoldReason,
        finalActionTargetGUID = stage.targetFinalGUID,
    }
end

function timer.CompleteRecovery(state)
    state.status = "awaiting_export_reload"
    state.completedAt = GetTime()
    timer.Marker(
        "CALIBRATION_STAGE_D_RECOVERY_COMPLETED",
        "stage_d_recovery_completed",
        {
            recoveryOnly = true,
            campaignMode = state.campaignMode,
            sourceCampaignRunId = state.sourceCampaignRunId,
            recoverySourceSelection = state.recoverySourceSelection,
            sourceEvidenceBoundary =
                "claimed_stages_A_to_C_in_explicit_source_run",
            sourceEvidenceValidation = "WINDOWS_MERGE_PENDING",
            recoveryLoadoutEvidence = state.recoveryLoadoutEvidence,
            heroicStrike = timer.HeroicStrikeSummary(state),
            loadoutRestored = state.loadoutRestored == true,
            originalMainHandItemID = state.originalMainHandItemID,
            originalOffHandItemID = state.originalOffHandItemID,
            mergeRequired = true,
            nextInstruction = "reload_once_then_merge_frozen_A_C_with_recovery_D",
        }
    )
    local logger = BrainOfCat.CalibrationLogger
    if type(logger) == "table"
        and type(logger.RecordStaticProfile) == "function" then
        logger.RecordStaticProfile("timer_campaign_v1_stage_d_recovery_complete")
    end
    timer.Print("阶段 D 修复采集和原武器恢复已完成。现在只输入一次 /reload；Windows 后台会与前一份 A-C 冻结 bundle 合并。")
    timer.RefreshGuide(nil)
end

function timer.Complete(state)
    if state.recoveryOnly then
        return timer.CompleteRecovery(state)
    end
    state.status = "awaiting_export_reload"
    state.completedAt = GetTime()
    timer.Marker(
        "CALIBRATION_CAMPAIGN_COMPLETED",
        "campaign_completed",
        {
            timerChains = {
                sunder = state.spells.sunder.completed,
                bloodthirst = state.spells.bloodthirst.completed,
            },
            swingIntervals = {
                mainHand = state.stageB.mainIntervals,
                offHand = state.stageB.offIntervals,
            },
            stopStartCompleted = state.stageB.postRestartMain == true
                and state.stageB.postRestartOff == true,
            hasteRescale = {
                criticalWhiteSeen = state.stageC.criticalWhiteSeen == true,
                flurryAddedSeen = state.stageC.addedSeen == true,
                flurryRemovedSeen = state.stageC.removedSeen == true,
                mainHandBoundaryCount = state.stageC.mainBoundaryCount,
                offHandBoundaryCount = state.stageC.offBoundaryCount,
                mainHandJoinedFlurry = state.stageC.mainJoinedFlurry == true,
                mainHandLeftFlurry = state.stageC.mainLeftFlurry == true,
                offHandJoinedFlurry = state.stageC.offJoinedFlurry == true,
                offHandLeftFlurry = state.stageC.offLeftFlurry == true,
                postRemovalMain = state.stageC.postRemovalMain == true,
                postRemovalOff = state.stageC.postRemovalOff == true,
            },
            heroicStrike = timer.HeroicStrikeSummary(state),
            loadoutRestored = state.loadoutRestored == true,
            originalMainHandItemID = state.originalMainHandItemID,
            originalOffHandItemID = state.originalOffHandItemID,
            nextInstruction = "reload_once_for_automatic_import",
        }
    )
    local logger = BrainOfCat.CalibrationLogger
    if type(logger) == "table" and type(logger.RecordStaticProfile) == "function" then
        logger.RecordStaticProfile("timer_campaign_v1_complete")
    end
    timer.Print("Timer v1 四阶段完成：GCD/CD、双持间隔、乱舞重标度、HS cancel；双目标规则为 "
        .. tostring(state.stageD.targetSwitchStatus) .. "，原武器已恢复。现在只输入一次 /reload。")
    timer.RefreshGuide(nil)
end

function timer.Start()
    local existingState = timer.Database()
    if existingState.status == "awaiting_export_reload" then
        timer.Print("Timer v1 已完成但尚未保存；请先输入一次 /reload，不能开始新一轮。")
        return false
    end
    if timer.IsActive() then
        timer.Print("Timer v1 已在运行；继续按 BoC标定。")
        return false
    end
    if timer.Originals and type(timer.Originals.IsActive) == "function"
        and timer.Originals.IsActive() then
        timer.Print("旧标定流程仍在运行；先完成或 /boccal abort。")
        return false
    end
    local _, classFile = UnitClass("player")
    if classFile ~= "WARRIOR" then
        timer.Print("Timer v1 仅用于战士；当前职业=" .. tostring(classFile) .. "。")
        return false
    end
    local logger = BrainOfCat.CalibrationLogger
    if type(logger) ~= "table" or type(logger.Start) ~= "function" then
        timer.Print("CalibrationLogger 未加载；请把登录时首条 Lua 错误发给 Codex。")
        return false
    end
    if type(logger.Clear) == "function" and not logger.Clear() then
        timer.Print("无法为 Timer v1 清空上一批已导出日志；未启动。")
        return false
    end
    logger.Start()
    if logger.typedCalibrationSupported ~= true then
        timer.Print("Timer v1 需要 Nampower typed 事件；当前不支持，未启动。")
        return false
    end
    local runCounter = tonumber(existingState.runCounter) or 0
    BrainOfCatCharacterDB.timerCalibrationCampaign = {
        schemaVersion = timer.SchemaVersion,
        campaignId = timer.CampaignID,
        status = "running",
        runCounter = runCounter,
        startedAt = GetTime(),
        stage = timer.StageTimer,
        originalMainHandItemID = timer.ItemID(timer.InventoryLink(16)),
        originalOffHandItemID = timer.ItemID(timer.InventoryLink(17)),
        originalMainHandLink = timer.InventoryLink(16),
        originalOffHandLink = timer.InventoryLink(17),
        spellIndex = 1,
        spells = {
            sunder = { completed = 0, attempts = 0 },
            bloodthirst = { completed = 0, attempts = 0 },
        },
    }
    local state = timer.Database()
    state.campaignRunId = timer.NewRunID(state)
    if type(logger.RecordStaticProfile) == "function" then
        logger.RecordStaticProfile("timer_campaign_v1_start")
    end
    timer.Marker(
        "CALIBRATION_TIMER_CAMPAIGN_STARTED",
        "campaign_started",
        {
            stageCount = 4,
            requiredChainsPerSpell = timer.RequiredChains,
            requiredIntervalsPerHand = timer.RequiredIntervals,
            calibrationMainHandItemID = timer.CalibrationMainHandItemID,
            calibrationOffHandItemID = timer.CalibrationOffHandItemID,
            originalMainHandItemID = state.originalMainHandItemID,
            originalOffHandItemID = state.originalOffHandItemID,
            telemetry = logger.GetTelemetryStatus and logger.GetTelemetryStatus() or nil,
        }
    )
    timer.Print("Timer v1 已启动：共四阶段，先采集破甲攻击 3 条链；始终按同一个 BoC标定 宏键。提示挂机时停手，提示下一次按键时再按；B 阶段自动换标定双持，收尾自动恢复原武器；阶段间不 /reload，最终只保存一次。")
    timer.RefreshGuide(nil)
    return true
end

function timer.StartStageDRecovery(sourceCampaignRunId, originalMainHandItemID,
    originalOffHandItemID)
    local existingState = timer.Database()
    if timer.IsActive() or existingState.status == "awaiting_export_reload" then
        timer.Print("Timer v1 已在运行或等待最终保存；不能再启动阶段 D 修复。")
        return false
    end
    if timer.Originals and type(timer.Originals.IsActive) == "function"
        and timer.Originals.IsActive() then
        timer.Print("旧标定流程仍在运行；先完成或中止旧流程。")
        return false
    end
    local _, classFile = UnitClass("player")
    if classFile ~= "WARRIOR" then
        timer.Print("阶段 D 修复仅用于战士；当前职业="
            .. tostring(classFile) .. "。")
        return false
    end
    local source = tostring(sourceCampaignRunId or "")
    local originalMain = tonumber(originalMainHandItemID)
    local originalOff = tonumber(originalOffHandItemID)
    if source == "" or not originalMain or originalMain <= 0 then
        timer.Print("阶段 D 修复参数不完整。格式：/boccal timerd <sourceRunId> <原主手itemID> <原副手itemID；空副手填0>。")
        return false
    end
    if originalOff == 0 then
        originalOff = nil
    end
    local currentMain = timer.ItemID(timer.InventoryLink(16))
    local currentOff = timer.ItemID(timer.InventoryLink(17))
    if currentMain ~= timer.CalibrationMainHandItemID
        or currentOff ~= timer.CalibrationOffHandItemID then
        timer.Print("阶段 D 修复只接续仍装备标定双持的断点；当前主/副手="
            .. tostring(currentMain) .. "/" .. tostring(currentOff)
            .. "，期望=" .. tostring(timer.CalibrationMainHandItemID)
            .. "/" .. tostring(timer.CalibrationOffHandItemID) .. "。")
        return false
    end
    local logger = BrainOfCat.CalibrationLogger
    if type(logger) ~= "table" or type(logger.Start) ~= "function"
        or type(logger.Clear) ~= "function" then
        timer.Print("CalibrationLogger 未加载；阶段 D 修复未启动。")
        return false
    end
    if not logger.Clear() then
        timer.Print("无法清空已冻结来源之外的旧日志；阶段 D 修复未启动。")
        return false
    end
    logger.Start()
    if logger.typedCalibrationSupported ~= true then
        timer.Print("阶段 D 修复需要 Nampower typed 事件；当前不支持。")
        return false
    end
    local runCounter = tonumber(existingState.runCounter) or 0
    BrainOfCatCharacterDB.timerCalibrationCampaign = {
        schemaVersion = timer.SchemaVersion,
        campaignId = timer.CampaignID,
        campaignMode = "stage_d_recovery",
        recoveryOnly = true,
        sourceCampaignRunId = source,
        recoverySourceSelection = "explicit_source_run_id",
        recoveryLoadoutEvidence =
            "operator_supplied_explicit_item_ids",
        status = "running",
        runCounter = runCounter,
        startedAt = GetTime(),
        stage = timer.StageQueue,
        originalMainHandItemID = originalMain,
        originalOffHandItemID = originalOff,
        queueLoadout = {
            mainHandLink = timer.InventoryLink(16),
            offHandLink = timer.InventoryLink(17),
        },
    }
    local state = timer.Database()
    state.campaignRunId = timer.NewRecoveryRunID(state)
    if type(logger.RecordStaticProfile) == "function" then
        logger.RecordStaticProfile("timer_campaign_v1_stage_d_recovery_start")
    end
    timer.Marker(
        "CALIBRATION_STAGE_D_RECOVERY_STARTED",
        "stage_d_recovery_started",
        {
            campaignMode = state.campaignMode,
            sourceCampaignRunId = state.sourceCampaignRunId,
            sourceReferenceProvided = true,
            sourceEvidenceValidation = "WINDOWS_MERGE_PENDING",
            recoveryLoadoutEvidence = state.recoveryLoadoutEvidence,
            sourceEvidenceBoundary = "stages_A_to_C_only",
            recoveryEvidenceBoundary = "stage_D_and_loadout_restore_only",
            originalMainHandItemID = state.originalMainHandItemID,
            originalOffHandItemID = state.originalOffHandItemID,
            currentMainHandItemID = currentMain,
            currentOffHandItemID = currentOff,
        }
    )
    timer.EnterQueueStage(state, "frozen_source_stages_A_to_C")
    timer.RefreshGuide(nil)
    return true
end

function timer.Status()
    local state = timer.Database()
    if state.stage == timer.StageTimer then
        local descriptor, key = timer.CurrentSpellDescriptor(state)
        local progress = state.spells and state.spells[key] or {}
        timer.Print("Timer v1 状态=" .. tostring(state.status)
            .. "，阶段 A，技能=" .. tostring(descriptor and descriptor.name)
            .. "，完成=" .. tostring(progress.completed or 0)
            .. "/" .. tostring(timer.RequiredChains)
            .. "，观察中=" .. tostring(state.attempt ~= nil) .. "。")
    elseif state.stage == timer.StageSwing then
        local stage = state.stageB or {}
        timer.Print("Timer v1 状态=" .. tostring(state.status)
            .. "，阶段 B，MH=" .. tostring(stage.mainIntervals or 0)
            .. "/" .. tostring(timer.RequiredIntervals)
            .. "，OH=" .. tostring(stage.offIntervals or 0)
            .. "/" .. tostring(timer.RequiredIntervals)
            .. "，substep=" .. tostring(stage.substep) .. "。")
    elseif state.stage == timer.StageHaste then
        local stage = state.stageC or {}
        timer.Print("Timer v1 状态=" .. tostring(state.status)
            .. "，阶段 C，crit=" .. tostring(stage.criticalWhiteSeen == true)
            .. "，add/remove=" .. tostring(stage.addedSeen == true)
            .. "/" .. tostring(stage.removedSeen == true)
            .. "，MH/OH boundary=" .. tostring(stage.mainBoundaryCount or 0)
            .. "/" .. tostring(stage.offBoundaryCount or 0) .. "。")
    elseif state.stage == timer.StageQueue then
        local stage = state.stageD or {}
        timer.Print("Timer v1 状态=" .. tostring(state.status)
            .. "，阶段 D，subtest=" .. tostring(stage.subtest)
            .. "，substep=" .. tostring(stage.substep)
            .. "，cancel=" .. tostring(stage.cancelCompleted == true)
            .. "，target=" .. tostring(stage.targetSwitchStatus) .. "。")
    elseif state.stage == timer.StageRestore then
        timer.Print("Timer v1 状态=" .. tostring(state.status)
            .. "，恢复原武器中；继续按同一个键。")
    else
        timer.Print("Timer v1 状态=" .. tostring(state.status) .. "。")
    end
    timer.RefreshGuide(nil)
end

function timer.FinishAbort(state)
    state.status = "aborted"
    state.abortedAt = GetTime()
    timer.Marker(
        "CALIBRATION_TIMER_CAMPAIGN_ABORTED",
        "campaign_aborted",
        {
            preservedLog = true,
            loadoutRestored = timer.OriginalLoadoutMatches(state),
            originalMainHandItemID = state.originalMainHandItemID,
            originalOffHandItemID = state.originalOffHandItemID,
        }
    )
    timer.Print("Timer v1 已中止；现有日志保留，原武器已恢复。")
    timer.RefreshGuide(nil)
end

function timer.Abort()
    local state = timer.Database()
    if state.status ~= "running" then
        timer.Print("Timer v1 当前没有运行中的流程。")
        return false
    end
    timer.Marker(
        "CALIBRATION_TIMER_CAMPAIGN_ABORT_REQUESTED",
        "campaign_abort_requested",
        {
            preservedLog = true,
            loadoutRestoreRequired = not timer.OriginalLoadoutMatches(state),
        }
    )
    if not timer.OriginalLoadoutMatches(state) then
        state.abortAfterRestore = true
        timer.EnterRestoreStage(state)
        timer.Print("Timer v1 已请求中止；继续按 BoC标定，先安全恢复原武器。")
        return true
    end
    timer.FinishAbort(state)
    return true
end

function timer.ResumeAfterLogin()
    local state = timer.Database()
    if state.status == "awaiting_export_reload" then
        state.status = "exported_reload_seen"
        state.exportReloadSeen = true
        if state.recoveryOnly then
            timer.Print("阶段 D 修复的最终 /reload 已完成；Windows 后台可校验并合并 source/recovery 两个 run。")
        else
            timer.Print("Timer v1 最终 /reload 已完成；Windows 后台可导入。")
        end
        timer.HideGuide()
        return
    end
    if state.status ~= "running" then
        timer.HideGuide()
        return
    end
    local logger = BrainOfCat.CalibrationLogger
    if type(logger) == "table" and type(logger.Start) == "function" then
        logger.Start()
    end
    state.resumeCount = (tonumber(state.resumeCount) or 0) + 1
    if state.stage == timer.StageTimer then
        timer.ResetTimerAttempt(state)
    elseif state.stage == timer.StageSwing and state.stageB then
        state.stageB.lastMainAnchor = nil
        state.stageB.lastOffAnchor = nil
        state.stageB.collectionStarted = false
        if state.stageB.substep ~= "collect" then
            state.stageB.substep = "collect"
            state.stageB.postRestartMain = false
            state.stageB.postRestartOff = false
        end
    elseif state.stage == timer.StageHaste and state.stageC then
        timer.ResetHasteMeasurementAfterLogin(state)
    elseif state.stage == timer.StageQueue and state.stageD then
        if not state.stageD.cancelCompleted then
            timer.ResetQueueCancelTrial(state, "reload_interrupted_queue_trial")
        elseif state.stageD.targetSwitchStatus == "RUNNING" then
            timer.HoldOptionalTargetSwitch(state, "reload_interrupted_optional_target_switch")
        end
    end
    timer.Marker(
        "CALIBRATION_TIMER_CAMPAIGN_RESUMED",
        "campaign_resumed",
        {
            resumeCount = state.resumeCount,
            unfinishedObservationRestarted = true,
        }
    )
    timer.Print("Timer v1 从断点恢复；未完成的单条链/摆动间隔已干净重启。继续按 BoC标定。")
    timer.RefreshGuide(nil)
end

function timer.FirstWord(message)
    local text = string.lower(tostring(message or ""))
    local _, _, word = string.find(text, "^%s*(%S+)")
    return word or ""
end

function timer.RecoveryArguments(message)
    local _, _, source, mainText, offText = string.find(
        tostring(message or ""),
        "^%s*%S+%s+(%S+)%s+(%d+)%s+(%d+)%s*$"
    )
    return source, tonumber(mainText), tonumber(offText)
end

function timer.InstallHooks()
    local tasks = BrainOfCat.CalibrationTasks
    if type(tasks) ~= "table" or timer.HooksInstalled then
        return false
    end
    timer.Originals = {
        GetRecordContext = tasks.GetRecordContext,
        IsActive = tasks.IsActive,
        GetTrackedCooldowns = tasks.GetTrackedCooldowns,
        OnObservedEvent = tasks.OnObservedEvent,
        OneKey = tasks.OneKey,
        Slash = SlashCmdList and SlashCmdList["BRAINOFCATCALIBRATIONTASKS"] or nil,
    }
    tasks.GetRecordContext = function()
        local context = timer.GetRecordContext()
        if context then
            return context
        end
        return timer.Originals.GetRecordContext()
    end
    tasks.IsActive = function()
        return timer.IsActive() or timer.Originals.IsActive()
    end
    tasks.GetTrackedCooldowns = function()
        local tracked = timer.GetTrackedCooldowns()
        if table.getn(tracked) > 0 then
            return tracked
        end
        return timer.Originals.GetTrackedCooldowns()
    end
    tasks.OnObservedEvent = function(eventName, record)
        if timer.IsActive() then
            return timer.OnObservedEvent(eventName, record)
        end
        return timer.Originals.OnObservedEvent(eventName, record)
    end
    tasks.OneKey = function()
        if timer.OwnsPress() then
            return timer.Press()
        end
        return timer.Originals.OneKey()
    end
    SlashCmdList["BRAINOFCATCALIBRATIONTASKS"] = function(message)
        local command = timer.FirstWord(message)
        if command == "timer" then
            return timer.Start()
        elseif command == "timerd" then
            local source, mainID, offID = timer.RecoveryArguments(message)
            return timer.StartStageDRecovery(source, mainID, offID)
        elseif command == "timerstatus" then
            return timer.Status()
        elseif command == "timerabort" then
            return timer.Abort()
        elseif command == "status" and timer.OwnsPress() then
            return timer.Status()
        elseif (command == "abort" or command == "stop")
            and timer.IsActive() then
            return timer.Abort()
        end
        return timer.Originals.Slash(message)
    end
    timer.HooksInstalled = true
    return true
end

timer.Frame = CreateFrame("Frame", "BrainOfCatTimerCalibrationFrame")
timer.Frame:RegisterEvent("PLAYER_LOGIN")
timer.Frame:SetScript("OnEvent", function()
    if event == "PLAYER_LOGIN" then
        timer.Frame:UnregisterEvent("PLAYER_LOGIN")
        timer.ResumeAfterLogin()
    end
end)
timer.Frame:SetScript("OnUpdate", function()
    timer.PollTimerStage(arg1)
    timer.PollHasteStage(arg1)
    timer.PollQueueStage()
end)

timer.InstallHooks()
