-- Cat2 discovers this external card through its public registration API.
local card = {
    id = "warrior_o2o_policy_brain",
    name = "O2O DPS Brain 狂暴战",
    description = "默认 Shadow；开启 Live 后按本轮快照执行动态动作序列",
    details = "读取本轮 PlayerInformation 快照并生成 Off-GCD、Queue、GCD 三阶段动作序列。Live 模式关闭时只记录而不调用动作卡；开启后才在本次按键中调用 Cat2 已注册卡片。当前狂暴战规则只是可替换的手写基线，不是训练结果，也不代表已经优于 Cat、Cat2 或 Contra。",
    sort = 80,
    category = "class",
    classes = {
        WARRIOR = 2,
    },
    icons = {
        "Interface\\Icons\\Spell_Nature_BloodLust",
        "Interface\\Icons\\Ability_Rogue_Ambush",
        "Interface\\Icons\\Ability_Whirlwind",
    },
    unique = true,
    canStopSequence = true,
    optionSchema = {
        {
            key = "liveMode",
            type = "boolean",
            label = "Live 模式",
            shortLabel = "Live",
            default = false,
        },
    },
}

function card.RefreshRuntimeData()
end

function card.Execute(context, step)
    local brain = BrainOfCat.PolicyBrain
    local state = brain.BuildState(context)
    local policyId = brain.FuryPolicyId or "fury_warrior_rule_baseline_v1"
    local decisionId, runtimeSessionId
    local expertTrace = BrainOfCat.ExpertTrace
    if type(expertTrace) == "table"
        and type(expertTrace.GetCurrentDecisionId) == "function" then
        decisionId, runtimeSessionId = expertTrace.GetCurrentDecisionId()
    end
    if type(decisionId) ~= "string" or decisionId == "" then
        decisionId, runtimeSessionId = brain.AllocateDecisionId()
    end
    local proposal, proposalError = brain.Propose(policyId, state, context)
    local candidateProposal, candidateError =
        brain.PrepareInactiveFuryShadow(state, context)
    local liveMode = context:GetStepOption(step, "liveMode") == true
    local mode = liveMode and "live" or "shadow"
    local pairing = {
        decisionId = decisionId,
        runtimeSessionId = runtimeSessionId,
        requestedPolicyId = policyId,
        proposalError = proposalError,
        candidateProposal = candidateProposal,
        candidateError = candidateError,
        sinkActions = {},
    }

    if not proposal then
        local failedRecord = brain.RecordDecision(
            context,
            state,
            nil,
            mode,
            {},
            false,
            nil,
            pairing
        )
        if type(expertTrace) == "table"
            and type(expertTrace.LinkCurrentDecision) == "function" then
            expertTrace.LinkCurrentDecision(failedRecord.decisionId)
        end
        error(proposalError)
    end

    if not liveMode then
        local shadowRecord = brain.RecordDecision(
            context,
            state,
            proposal,
            mode,
            {},
            false,
            nil,
            pairing
        )
        if type(expertTrace) == "table"
            and type(expertTrace.LinkCurrentDecision) == "function" then
            expertTrace.LinkCurrentDecision(shadowRecord.decisionId)
        end
        return false
    end

    local stopped, attempts, executionError, sinkActions =
        brain.ExecuteProposal(context, proposal, decisionId)
    pairing.sinkActions = sinkActions
    local liveRecord = brain.RecordDecision(
        context,
        state,
        proposal,
        mode,
        attempts,
        stopped,
        executionError,
        pairing
    )
    if type(expertTrace) == "table"
        and type(expertTrace.LinkCurrentDecision) == "function" then
        expertTrace.LinkCurrentDecision(liveRecord.decisionId)
    end
    if executionError then
        error(executionError)
    end
    return stopped == true
end

Cat2.RegisterCard(card)
