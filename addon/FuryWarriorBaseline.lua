-- Replaceable Fury Warrior initialization policy.
-- These rules are hand-authored and are not a trained or validated improvement.
local brain = BrainOfCat.PolicyBrain
local policyId = "fury_warrior_rule_baseline_v1"

local function FuryWarriorRuleBaseline(state)
    local proposal = {
        policyKind = "hand_authored_baseline_not_trained",
        queue = {},
        gcd = {},
    }

    if type(state) ~= "table" or state.classFile ~= "WARRIOR" then
        return proposal
    end
    if not brain.FuryObservationsReady(state) then
        return nil, "invalid_fury_observation"
    end
    if not state.targetExists or not state.targetCanAttack or state.targetIsDead then
        return proposal
    end

    local rage = tonumber(state.rage) or 0
    local targetPercentHealth = tonumber(state.targetPercentHealth) or 100

    if rage >= 50 then
        if state.nearbyEnemiesKnown and (tonumber(state.nearbyEnemies) or 0) >= 2 then
            table.insert(proposal.queue, "warrior_cleave")
        else
            table.insert(proposal.queue, "warrior_heroic_strike")
        end
    end

    -- Target cards remain authoritative for stance, range, cooldown, talents,
    -- resources, casting, and their strict true-to-stop contract.
    if targetPercentHealth < 19.9 and rage >= 15 then
        table.insert(proposal.gcd, "warrior_execute")
    end
    if rage >= 30 then
        table.insert(proposal.gcd, "warrior_bloodthirst")
    end
    if rage >= 20 then
        table.insert(proposal.gcd, "warrior_whirlwind")
    end

    return proposal
end

brain.FuryWarriorRuleBaseline = FuryWarriorRuleBaseline
brain.RegisterPolicy(policyId, FuryWarriorRuleBaseline)
brain.FuryPolicyId = brain.FuryPolicyId or policyId
