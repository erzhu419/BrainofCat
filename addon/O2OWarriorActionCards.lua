-- Internal Cat2 action cards used by compiled O2O warrior proposals.
-- They are registered through Cat2's public API; Cat2 source remains unchanged.

local cancelQueueCard = {
    id = "warrior_o2o_cancel_queue",
    name = "O2O 取消下一次挥击技能",
    description = "供 O2O 策略取消当前英勇打击/顺劈斩队列",
    details = "调用 Cat2 的下一次挥击取消接口。由 O2O PolicyBrain 的 Off-GCD 阶段直接使用。",
    sort = 93,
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

function cancelQueueCard.Execute()
    if type(Cat2.WarriorCancelHeroic) == "function" then
        Cat2.WarriorCancelHeroic()
    end
    return false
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
