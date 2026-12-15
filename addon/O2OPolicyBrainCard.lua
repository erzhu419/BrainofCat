-- Cat2 discovers this external card through its public registration API.
local card = {
    id = "warrior_o2o_policy_brain",
    name = "O2O DPS Brain 狂暴战",
    description = "默认 Shadow；开启 Live 后按本轮快照执行动态动作序列",
    details = "双手狂暴战按当前观测逐步决策。双持狂暴战使用独立基线。默认只记录建议，开启 Live 后才会提交动作。",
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

local function clockUs()
    if type(debugprofilestop) == "function" then return debugprofilestop() * 1000 end
    return GetTime() * 1000000
end

function card.Execute(context, step)
    local started = clockUs()
    local brain, A = BrainOfCat.PolicyBrain, BrainOfCat.TrackAPolicyBrain
    local decisionId, runtimeSessionId, state, reservation
    local trace = BrainOfCat.ExpertTrace
    if trace and type(trace.GetCurrentDecisionId) == "function" then
        decisionId, runtimeSessionId = trace.GetCurrentDecisionId()
        local entry = trace.currentEntry
        if decisionId and entry and entry.state then
            state, reservation = brain.CopyState(entry.state), entry.shadowReservation
        end
    end
    if type(decisionId) ~= "string" or decisionId == "" then
        decisionId, runtimeSessionId = brain.AllocateDecisionId()
    end
    state = state or brain.BuildState(context)
    state.decisionId = decisionId
    state.pressId = context.pressId or decisionId
    local liveMode = context:GetStepOption(step, "liveMode") == true
    local mode = liveMode and "live" or "shadow"
    local track = state.track
    local pairing = {
        decisionId = decisionId, runtimeSessionId = runtimeSessionId,
        substep = context.substep or 1, sinkActions = {},
    }
    local valid, liveTrack, reason = brain.ValidateDecisionState(state, context)
    A.ObserveTrack(liveTrack, pairing)
    local proposal, proposalError, candidateProposal, candidateError
    if not valid then
        pairing.requestedPolicyId = track == "track_a" and A.Policy.policy_id
            or (track == "track_b" and "fury_warrior_rule_baseline_v1") or "unknown_track"
        pairing.decision = {outcome = "DELEGATE", delegateReason = reason}
        candidateError = reason
    elseif track == "track_a" then
        pairing.requestedPolicyId, pairing.policyHash = A.Policy.policy_id, A.Policy.policy_hash
        local ok, d = pcall(A.Decide, state, context, pairing)
        if ok then
            pairing.decision = d
            proposal = A.AsProposal(d)
            if not liveMode then
                -- Cat abstention is a decision. Missing inputs or an earlier
                -- unresolved submission cannot arm a fresh Shadow sample.
                if d.outcome == "PENDING" then
                    candidateError = "pending_proposal"
                elseif d.delegateReason and d.delegateReason ~= "cat" then
                    candidateError = d.delegateReason
                elseif A.RequiredObservationsKnown(state, true) then
                    candidateProposal = proposal
                else
                    candidateError = "incomplete_observations"
                end
            end
        else
            proposalError = tostring(d)
        end
    elseif track == "track_b" then
        -- A missing independent offhand clock never authorizes a residual.
        -- The DW baseline needs neither that clock nor any queue hit bonus.
        pairing.requestedPolicyId = "fury_warrior_rule_baseline_v1"
        state.offhandTimingMissing = state.offhandSwingKnown ~= true
        local dw = brain.CopyState(state)
        dw.nearbyEnemies, dw.nearbyEnemiesKnown = state.meleeCountLower, state.meleeCountLowerKnown
        dw.fieldMeta.nearbyEnemies = dw.fieldMeta.meleeCountLower
        proposal, proposalError = brain.Propose(pairing.requestedPolicyId, dw, context)
        if proposal and not (dw.nearbyEnemiesKnown and (dw.nearbyEnemies >= 2
            or (dw.nearbyEnemies == 1 and dw.meleeCountUpperKnown and dw.meleeCountUpper == 1))) then
            proposal.queue = {}
        end
        if proposal and state.offhandTimingMissing then
            local action = proposal.queue[1] or proposal.gcd[1]
            pairing.decision = {outcome = "DELEGATE", action = action, baseAction = action,
                delegateReason = "offhand_timing_missing"}
        end
    else
        -- Mixed talents or an unobserved hand leave the configured expert in control.
        pairing.requestedPolicyId = "unknown_track"
        pairing.decision = {outcome = "DELEGATE", delegateReason = "unknown_track"}
        proposal = {policyId = pairing.requestedPolicyId, off_gcd = {}, queue = {}, gcd = {}}
    end
    if valid and track == "track_b" then
        if reservation and brain.FuryObservationsReady(state) then
            candidateProposal, candidateError = reservation.candidateProposal, reservation.candidateError
        else
            candidateProposal, candidateError = brain.PrepareInactiveFuryShadow(state, context)
        end
    end
    local stopped, attempts, executionError = false, {}, nil
    if liveMode and proposal then
        valid, liveTrack, reason = brain.ValidateDecisionState(state, context)
        if not valid then
            A.ObserveTrack(liveTrack, pairing)
            pairing.decision = {outcome = "DELEGATE", delegateReason = reason}
            proposal, candidateProposal, candidateError = nil, nil, reason
        elseif track == "track_a" then
            stopped, attempts, executionError = A.ExecuteDecision(context, state, proposal, pairing)
        elseif track == "track_b" then
            stopped, attempts, executionError, pairing.sinkActions, pairing.rejectionReason =
                brain.ExecuteProposal(context, proposal, decisionId, state)
            if pairing.rejectionReason then
                pairing.receipt = "rejected"
                pairing.decision = {outcome = "DELEGATE", delegateReason = pairing.rejectionReason}
                proposal, candidateProposal, candidateError = nil, nil, pairing.rejectionReason
            end
        end
    end
    pairing.proposalError = proposalError
    pairing.candidateProposal = candidateProposal
    pairing.candidateError = candidateError
    pairing.traceEntry = trace and trace.currentEntry
    pairing.runtimeUs = math.max(0, math.floor(clockUs() - started + 0.5))
    local record = brain.RecordDecision(context, state, proposal, mode,
        attempts, stopped, executionError, pairing)
    if trace and type(trace.LinkCurrentDecision) == "function" then
        trace.LinkCurrentDecision(record.decisionId)
    end
    if executionError then error(executionError) end
    return liveMode and stopped == true
end

Cat2.RegisterCard(card)
