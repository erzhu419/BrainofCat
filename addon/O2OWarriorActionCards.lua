-- Internal Cat2 action cards used by compiled O2O warrior proposals.
-- They are registered through Cat2's public API; Cat2 source remains unchanged.

local brain = BrainOfCat.PolicyBrain

-- Use Cat2's clear/restore sequence only for a currently bound HS or Cleave.
-- The third result records target mutation independently of success.
function brain.CancelQueuedSwing(expectedKind, expectedGUID)
    local before, known = brain.ProbeQueuedSwing()
    if not known or (before ~= "HEROIC_STRIKE" and before ~= "CLEAVE")
        or (expectedKind and before ~= expectedKind)
        or type(UnitExists) ~= "function" or type(ClearTarget) ~= "function"
        or type(TargetUnit) ~= "function" then
        return false, before, false
    end
    local exists, guid = UnitExists("target")
    if not exists or exists == 0 or not guid or guid == "" or (expectedGUID and expectedGUID ~= guid) then
        return false, before, false
    end
    local cleared = pcall(ClearTarget)
    brain.InvalidateTarget()
    local targeted = pcall(TargetUnit, guid)
    local probed, after, observed = pcall(brain.ProbeQueuedSwing)
    local checked, present, restored = pcall(UnitExists, "target")
    if not probed then after = "UNKNOWN" end
    if not targeted or not checked or not present or present == 0 or restored ~= guid then
        return false, after, true, "target_not_restored"
    end
    if not cleared or not observed or after ~= "NONE" then
        return false, after, true, "queue_not_cleared"
    end
    if type(Cat2.StartAttack) == "function" then pcall(Cat2.StartAttack) end
    return true, after, true
end

local cancelQueueCard = {
    id = "warrior_o2o_cancel_queue",
    name = "O2O 取消下一次挥击技能",
    description = "供 O2O 策略取消当前英勇打击/顺劈斩队列",
    details = "按缓存动作栏确认英勇打击或顺劈斩后取消队列，并恢复原目标。",
    sort = 93,
    canStopSequence = true,
    category = "class",
    classes = {
        WARRIOR = 2,
    },
    icons = {
        "Interface\\Icons\\Ability_Warrior_Riposte",
    },
}

function cancelQueueCard.RefreshRuntimeData()
end

function cancelQueueCard.Execute(context)
    local info = context and context.playerInformation or Cat2.PlayerInformation
    local player = info and info.temporary
    local _, _, mutated = brain.CancelQueuedSwing(nil, player and player.targetGUID)
    return mutated
end

Cat2.RegisterCard(cancelQueueCard)

local cleave40Card = {
    id = "warrior_o2o_cleave_40",
    name = "O2O 顺劈斩（40怒气）",
    description = "有有效敌对目标且怒气至少 40 时施放顺劈斩",
    details = "固定 40 怒气门槛的 O2O 下一次挥击动作。由编译策略直接使用，不读取流程参数。",
    sort = 94,
    exclusiveGroup = "warrior_heroic_strike_cleave",
    category = "class",
    classes = {
        WARRIOR = 2,
    },
    icons = {
        "Interface\\Icons\\Ability_Warrior_Cleave",
    },
}

function cleave40Card.RefreshRuntimeData()
end

function cleave40Card.Execute(context)
    local playerInformation = context and context.playerInformation
        or Cat2.PlayerInformation
    local player = playerInformation and playerInformation.temporary
    if not player
        or not player.targetExists
        or not player.targetCanAttack
        or player.targetIsDead
        or (tonumber(player.power) or 0) < 40 then
        return false
    end

    if type(Cat2.Cast) == "function" then
        Cat2.Cast("顺劈斩")
    end
    return false
end

Cat2.RegisterCard(cleave40Card)
