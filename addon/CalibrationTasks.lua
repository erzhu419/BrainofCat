-- Interactive calibration tasks with a hardware-triggered one-key macro path.
-- Attack casts and equipment changes occur only inside tasks.OneKey(). Typed
-- aura events may cancel transient player buffs, but never cast an attack.
local tasks = {}
BrainOfCat.CalibrationTasks = tasks

local logger = BrainOfCat.CalibrationLogger
local active = nil
local runCounter = 0
local lastCompletedIndex = 0
local StartCampaignStep

-- Earlier campaigns remain available as manual tasks.  The active one-key
-- campaign uses a new Phase 12 ID, so completed Phase 1-11 state cannot block it.
local bloodthirstArmorSamplesPerStratum = 4
local bloodthirstArmorSunderStackPlan = { 0, 1, 3, 5 }
local whiteRageArmorSamplesPerStratum = 6
local whiteRageArmorSunderStackPlan = { 0, 1, 3, 5 }
local phase7SamplesPerQuota = 4
local phase7TestMainHandItemID = 22806
local phase7TestMainHandBaseSpeed = 1.60
local phase8SamplesPerQuota = 2
local phase8SelectionRule = "clean_max_skill_weapon_speed_v1"
local phase8ExcludedMainHandItemIDs = { [5956] = true, [65008] = true, [22806] = true }
local phase9SamplesPerQuota = 2
local phase9TestMainHandItemID = 21679
local phase9TestMainHandBaseSpeed = 3.20
local phase9SelectionRule = "fixed_item_21679_max_two_hand_sword_skill_v1"
local phase10SamplesPerQuota = 3
local phase10SelectionRule = "fixed_item_21679_max_two_hand_sword_combat_gate_v1"
local phase11SamplesPerQuota = 2
local phase11TestMainHandItemID = 55504
local phase11TestMainHandBaseSpeed = 3.60
local phase11SelectionRule = "fixed_item_55504_max_two_hand_mace_external_holdout_v1"
local phase11KnownDamageProcSpellID = 51277
local phase12SamplesPerQuota = 3
local phase12BridgeSwordItemID = 17076
local phase12BridgeAxeItemID = 19353
local phase12DualMainHandItemID = 18832
local phase12DualOffHandItemID = 19866
local twoHandWhiteRageConfigs = {
    white_swing_rage_formula_holdout = {
        phaseLabel = "phase9",
        itemID = phase9TestMainHandItemID,
        itemName = "卡利姆多的复仇",
        baseSpeed = phase9TestMainHandBaseSpeed,
        skillFamily = "two_hand_sword",
        skillLabel = "双手剑",
        samplesPerQuota = phase9SamplesPerQuota,
        selectionRule = phase9SelectionRule,
        knownDamageProcSpellID = 26415,
        combatWarmup = false,
    },
    white_swing_rage_two_hand_identification = {
        phaseLabel = "phase10",
        itemID = phase9TestMainHandItemID,
        itemName = "卡利姆多的复仇",
        baseSpeed = phase9TestMainHandBaseSpeed,
        skillFamily = "two_hand_sword",
        skillLabel = "双手剑",
        samplesPerQuota = phase10SamplesPerQuota,
        selectionRule = phase10SelectionRule,
        knownDamageProcSpellID = 26415,
        combatWarmup = true,
    },
    white_swing_rage_two_hand_external_holdout = {
        phaseLabel = "phase11",
        itemID = phase11TestMainHandItemID,
        itemName = "破浪者之锚",
        baseSpeed = phase11TestMainHandBaseSpeed,
        skillFamily = "two_hand_mace",
        skillLabel = "双手锤",
        samplesPerQuota = phase11SamplesPerQuota,
        selectionRule = phase11SelectionRule,
        knownDamageProcSpellID = phase11KnownDamageProcSpellID,
        combatWarmup = true,
        candidateID = "phase11_simple_common_damage_base_speed_v1",
    },
    white_swing_rage_bridge_sword = {
        phaseLabel = "phase12_bridge_sword",
        itemID = phase12BridgeSwordItemID,
        itemName = "削骨之刃",
        baseSpeed = 3.40,
        skillFamily = "two_hand_sword",
        skillLabel = "双手剑",
        samplesPerQuota = phase12SamplesPerQuota,
        selectionRule = "fixed_item_17076_bridge_identification_internal_holdout_v1",
        combatWarmup = true,
        requireMaxSkill = false,
        lockSkill = false,
        modelUse = "first_two_identification_third_internal_holdout",
        knownProcAuraSpellID = 21153,
        knownProcAuraTexture = "Interface\\Icons\\Spell_Shadow_CurseOfSargeras",
        knownProcAuraDuration = 10,
    },
    white_swing_rage_bridge_axe = {
        phaseLabel = "phase12_bridge_axe",
        itemID = phase12BridgeAxeItemID,
        itemName = "龙爪巨斧",
        baseSpeed = 3.40,
        skillFamily = "two_hand_axe",
        skillLabel = "双手斧",
        samplesPerQuota = phase12SamplesPerQuota,
        selectionRule = "fixed_item_19353_bridge_identification_internal_holdout_v1",
        combatWarmup = true,
        requireMaxSkill = false,
        lockSkill = false,
        modelUse = "first_two_identification_third_internal_holdout",
    },
}
local bloodthirstArmorCampaign = {
    id = "warrior_fury_current_build_dummy_phase12",
    title = "狂暴战当前构筑单木桩可达机制标定",
    collectorRevision = 2,
    taskIDs = {
        "warrior_white_swing_rage_bridge_sword_phase12",
        "warrior_white_swing_rage_bridge_axe_phase12",
        "warrior_restore_calibration_weapon",
        "warrior_fury_dual_wield_mechanics_phase12",
        "warrior_fury_action_damage_avoidance_phase12",
        "warrior_fury_queue_execution_phase12",
        "warrior_fury_flurry_deep_wounds_phase12",
        "warrior_fury_movement_range_latency_phase12",
        "warrior_fury_self_buffs_stances_phase12",
        "warrior_fury_restore_loadout_phase12",
    },
}
tasks.phase12RepairBaseCampaignID = bloodthirstArmorCampaign.id
tasks.phase12RepairBaseCampaignRunID = "campaign-意踟躇-83939374-1"
tasks.phase12RepairCampaign = {
    id = "warrior_fury_current_build_dummy_phase12_repair_v2",
    title = "狂暴战 Phase12 最小证据修复",
    collectorRevision = 2,
    baseCampaignId = tasks.phase12RepairBaseCampaignID,
    baseCampaignRunId = tasks.phase12RepairBaseCampaignRunID,
    acceptedObservationCount = 19,
    taskIDs = {
        "warrior_white_swing_rage_bridge_sword_phase12_repair_v2",
        "warrior_white_swing_rage_bridge_axe_phase12_repair_v2",
        "warrior_restore_calibration_weapon_phase12_repair_v2",
        "warrior_fury_dual_wield_mechanics_phase12_repair_v2",
        "warrior_fury_action_damage_avoidance_phase12_repair_v2",
        "warrior_fury_queue_execution_phase12_repair_v2",
        "warrior_fury_movement_range_latency_phase12_repair_v2",
        "warrior_fury_restore_loadout_phase12_repair_v2",
    },
}

function tasks.CampaignDefinition(campaignID)
    if campaignID == tasks.phase12RepairCampaign.id then
        return tasks.phase12RepairCampaign
    elseif campaignID == bloodthirstArmorCampaign.id or campaignID == nil then
        return bloodthirstArmorCampaign
    end
    return nil
end

function tasks.IsRepairBaseEligible(campaign)
    return type(campaign) == "table"
        and campaign.campaignId == tasks.phase12RepairBaseCampaignID
        and campaign.campaignRunId == tasks.phase12RepairBaseCampaignRunID
        and campaign.status == "exported_reload_seen"
        and (tonumber(campaign.collectorRevision) or 0) < 2
end

function tasks.IsRepairRestartEligible(campaign)
    return type(campaign) == "table"
        and campaign.campaignId == tasks.phase12RepairCampaign.id
        and campaign.baseCampaignId == tasks.phase12RepairBaseCampaignID
        and campaign.baseCampaignRunId == tasks.phase12RepairBaseCampaignRunID
        and campaign.status == "aborted"
end

function tasks.AutoCampaignDefinition(campaign)
    if tasks.IsRepairBaseEligible(campaign) then
        return tasks.phase12RepairCampaign
    end
    if tasks.IsRepairRestartEligible(campaign) then
        return tasks.phase12RepairCampaign
    end
    local existingDefinition = type(campaign) == "table"
        and tasks.CampaignDefinition(campaign.campaignId) or nil
    if existingDefinition and (campaign.status == "running"
            or campaign.status == "awaiting_export_reload"
            or campaign.status == "exported_reload_seen") then
        return nil
    end
    return bloodthirstArmorCampaign
end

local function TwoHandWhiteRageConfig(kind)
    return twoHandWhiteRageConfigs[kind]
end

local function IsCombatWarmupWhiteRageKind(kind)
    local config = TwoHandWhiteRageConfig(kind)
    return config and config.combatWarmup == true or false
end

local function IsPhase11ExternalHoldoutKind(kind)
    return kind == "white_swing_rage_two_hand_external_holdout"
end

local function IsPhase12BridgeKind(kind)
    return kind == "white_swing_rage_bridge_sword"
        or kind == "white_swing_rage_bridge_axe"
end

local function BloodthirstArmorSunderStacks(trial)
    local trialIndex = math.floor(tonumber(trial) or 1)
    local stratumIndex = math.floor((trialIndex - 1) / bloodthirstArmorSamplesPerStratum) + 1
    return bloodthirstArmorSunderStackPlan[stratumIndex]
        or bloodthirstArmorSunderStackPlan[1]
end

local function BloodthirstArmorStratum(trial)
    return "sunder_" .. tostring(BloodthirstArmorSunderStacks(trial))
end

local function WhiteRageArmorSunderStacks(trial)
    local trialIndex = math.floor(tonumber(trial) or 1)
    local stratumIndex = math.floor((trialIndex - 1) / whiteRageArmorSamplesPerStratum) + 1
    return whiteRageArmorSunderStackPlan[stratumIndex]
        or whiteRageArmorSunderStackPlan[1]
end

local function WhiteRageArmorStratum(trial)
    return "sunder_" .. tostring(WhiteRageArmorSunderStacks(trial))
end

local function NewPhase7CoverageCounts()
    return {
        critical = 0,
        noncritical_flurry = 0,
        noncritical_no_flurry = 0,
    }
end

local function NewPhase8CoverageCounts()
    return {
        critical = 0,
        noncritical = 0,
    }
end

local function NewPhase9CoverageCounts()
    return {
        sunder0Critical = 0,
        sunder0Ordinary = 0,
        sunder5Critical = 0,
        sunder5Ordinary = 0,
    }
end

function tasks.NewPhase12BridgeCoverageCounts(task)
    local counts = NewPhase9CoverageCounts()
    local seed = task and task.repairCoverageSeed or nil
    if type(seed) == "table" then
        counts.sunder0Critical = tonumber(seed.sunder0Critical) or 0
        counts.sunder0Ordinary = tonumber(seed.sunder0Ordinary) or 0
        counts.sunder5Critical = tonumber(seed.sunder5Critical) or 0
        counts.sunder5Ordinary = tonumber(seed.sunder5Ordinary) or 0
    end
    return counts
end

local function Phase9SunderStacks(trial)
    if (tonumber(trial) or 1) <= phase9SamplesPerQuota * 2 then
        return 0
    end
    return 5
end

local function Phase9Stratum(trial)
    return "sunder_" .. tostring(Phase9SunderStacks(trial))
end

local function Phase10SunderStacks(trial)
    if (tonumber(trial) or 1) <= phase10SamplesPerQuota * 2 then
        return 0
    end
    return 5
end

local function Phase10Stratum(trial)
    return "sunder_" .. tostring(Phase10SunderStacks(trial))
end

local function Phase11SunderStacks(trial)
    if (tonumber(trial) or 1) <= phase11SamplesPerQuota * 2 then
        return 0
    end
    return 5
end

local function Phase11Stratum(trial)
    return "sunder_" .. tostring(Phase11SunderStacks(trial))
end

local function IsWhiteRageWeaponKind(kind)
    return kind == "white_swing_rage_weapon_speed"
        or kind == "white_swing_rage_low_damage_speed"
        or kind == "white_swing_rage_formula_holdout"
        or IsCombatWarmupWhiteRageKind(kind)
end

local function WhiteRageWeaponItemID(kind)
    local twoHandConfig = TwoHandWhiteRageConfig(kind)
    if twoHandConfig then
        return twoHandConfig.itemID
    end
    if kind == "white_swing_rage_low_damage_speed" then
        return active and active.testMainHandItemID or nil
    end
    return phase7TestMainHandItemID
end

local function WhiteRageWeaponBaseSpeed(kind)
    local twoHandConfig = TwoHandWhiteRageConfig(kind)
    if twoHandConfig then
        return twoHandConfig.baseSpeed
    end
    if kind == "white_swing_rage_low_damage_speed" then
        return active and active.testMainHandBaseSpeed or nil
    end
    return phase7TestMainHandBaseSpeed
end

-- Kept as a manual/reproducible task after its Phase 4 campaign was exported.
local bloodthirstAPSamplesPerStratum = 4

local function BloodthirstAPStratum(trial)
    if (tonumber(trial) or 1) <= bloodthirstAPSamplesPerStratum then
        return "no_battle_shout"
    end
    return "battle_shout_observed_delta"
end

local slamTrialModes = {
    "no_flurry_early",
    "no_flurry_late",
    "no_flurry_late",
    "flurry_early",
    "flurry_late",
    "flurry_late",
}

local function SlamTrialMode(trial)
    local trialIndex = math.floor(tonumber(trial) or 1)
    return slamTrialModes[trialIndex] or slamTrialModes[1]
end

-- Absorb the player's likely pre-existing 100 rage first. Execute consumes the
-- pool, so the remaining trials can then climb cleanly from 10 through 90.
local executeRageThresholds = { 100, 10, 20, 30, 40, 50, 60, 70, 80, 90 }
-- The retained live profile has produced roughly +42 rage on a 2H crit.  After
-- an actual capped observation, drain to 40 before resuming so the retry has
-- headroom.  Outside that recovery episode, only the real cap blocks arming.
local whiteRageSafeThreshold = 40
tasks.phase12SunderRequestTimeoutSeconds = 2
tasks.phase12SunderResourceTimeoutSeconds = 1
tasks.phase12SunderMinimumObservedRageDrop = 7

local function ExecuteRageThreshold(trial)
    local trialIndex = math.floor(tonumber(trial) or 1)
    return executeRageThresholds[trialIndex] or executeRageThresholds[1]
end

local taskOrder = {
    "warrior_white_swing_rage_two_hand_external_holdout",
    "warrior_white_swing_rage_two_hand_identification",
    "warrior_white_swing_rage_formula_holdout",
    "warrior_white_swing_rage_low_damage_speed",
    "warrior_restore_calibration_weapon",
    "warrior_white_swing_rage_weapon_speed",
    "warrior_white_swing_rage_armor_strata",
    "warrior_bloodthirst_armor_strata_damage",
    "warrior_bloodthirst_ap_strata_damage",
    "warrior_whirlwind_cooldown_transition",
    "warrior_cleave_queue_swing",
    "warrior_white_swing_rage_transition",
    "warrior_slam_timing_transition",
    "warrior_bloodthirst_transition",
    "warrior_heroic_strike_queue_swing",
    "warrior_bloodthirst_until_crit",
    "warrior_execute_transition",
    "warrior_target_armor_floor",
}

local taskCatalog = {
    warrior_white_swing_rage_two_hand_external_holdout = {
        id = "warrior_white_swing_rage_two_hand_external_holdout",
        title = "主手白字怒气公式 · 独立双手锤外部留出",
        classFile = "WARRIOR",
        environment = "同一安静的训练假人；保持自动攻击和战斗状态",
        preparation = "系统锁定破浪者之锚、现场满双手锤技能、固定 AP/目标；每轮第一个主手白字只用于暖机，随后在 0/5 层破甲采样。",
        actionText = "反复按 BoC标定 宏键；系统会在战斗中换装，确认进入战斗后自动降怒、补破甲并观察主手白字。",
        untilText = "0/5 层各收齐 2 暴击 + 2 普通，共 8 条；暖机、乱舞、偏斜、冰霜触发/附伤、异常回怒、替代挥击、封顶和环境漂移全部自动丢弃。",
        completionKind = "white_swing_rage_two_hand_external_holdout",
        requiredTrials = phase11SamplesPerQuota * 4,
        spellIDs = { 845, 7369, 11608, 11609, 20569 },
        resultSpellIDs = { 845, 7369, 11608, 11609, 20569, 20571 },
        cooldowns = {},
        externalHoldoutCandidateID = "phase11_simple_common_damage_base_speed_v1",
        fitPermitted = false,
        knownDamageProcSpellID = phase11KnownDamageProcSpellID,
    },
    warrior_white_swing_rage_two_hand_identification = {
        id = "warrior_white_swing_rage_two_hand_identification",
        title = "主手白字怒气公式 · 双手武器机制判别",
        classFile = "WARRIOR",
        environment = "同一安静的训练假人；保持自动攻击和战斗状态",
        preparation = "系统锁定卡利姆多的复仇、满双手剑技能、固定 AP/目标；每轮第一个主手白字只用于暖机，随后在 0/5 层破甲采样。",
        actionText = "反复按 BoC标定 宏键；系统先确认已进入战斗，再自动降怒、补破甲并观察主手白字。",
        untilText = "0/5 层各收齐 3 暴击 + 3 普通，共 12 条；暖机白字、非战斗白字、偏斜、附伤/闪电、替代挥击、封顶和环境漂移自动丢弃。",
        completionKind = "white_swing_rage_two_hand_identification",
        requiredTrials = phase10SamplesPerQuota * 4,
        spellIDs = { 845, 7369, 11608, 11609, 20569 },
        resultSpellIDs = { 845, 7369, 11608, 11609, 20569, 20571 },
        cooldowns = {},
        knownDamageProcSpellID = 26415,
    },
    warrior_white_swing_rage_formula_holdout = {
        id = "warrior_white_swing_rage_formula_holdout",
        title = "主手白字怒气公式 · 0/5 层破甲留出验证",
        classFile = "WARRIOR",
        environment = "同一安静的训练假人；保持自动攻击",
        preparation = "系统锁定卡利姆多的复仇、满双手剑技能、固定 AP/目标，并在 0 层与 5 层破甲各采集暴击和普通命中。",
        actionText = "反复按 BoC标定 宏键；系统自动降怒、补到 5 层破甲并观察下一次主手白字。",
        untilText = "0/5 层各收齐 2 暴击 + 2 普通，共 8 条；偏斜、附伤/闪电、替代挥击、封顶和环境漂移自动丢弃。",
        completionKind = "white_swing_rage_formula_holdout",
        requiredTrials = phase9SamplesPerQuota * 4,
        spellIDs = { 845, 7369, 11608, 11609, 20569 },
        resultSpellIDs = { 845, 7369, 11608, 11609, 20569, 20571 },
        cooldowns = {},
    },
    warrior_white_swing_rage_low_damage_speed = {
        id = "warrior_white_swing_rage_low_damage_speed",
        title = "主手白字怒气 · 动态干净武器判别",
        classFile = "WARRIOR",
        environment = "同一安静的训练假人；保持自动攻击",
        preparation = "系统自动从背包选择已满技能、速度 1.75–2.25、无元素附伤和击中触发的干净单手武器，并记录 Nampower 底层十分之一怒气。",
        actionText = "反复按 BoC标定 宏键；系统自动降怒、取消乱舞并观察下一次主手白字。",
        untilText = "自动收齐暴击、非暴击各 2 条；满怒、错误武器、目标漂移与同批额外伤害自动丢弃。",
        completionKind = "white_swing_rage_low_damage_speed",
        requiredTrials = phase8SamplesPerQuota * 2,
        spellIDs = { 845, 7369, 11608, 11609, 20569 },
        resultSpellIDs = { 845, 7369, 11608, 11609, 20569, 20571 },
        cooldowns = {},
    },
    warrior_white_swing_rage_weapon_speed = {
        id = "warrior_white_swing_rage_weapon_speed",
        title = "主手白字怒气 · 1.60 武器速度与精确怒气",
        classFile = "WARRIOR",
        environment = "同一安静的训练假人；保持自动攻击",
        preparation = "系统自动装备背包内的黑女巫的悔恨，锁定武器与目标，并直接记录 Nampower 底层十分之一怒气。",
        actionText = "反复按 BoC标定 宏键；系统自动降怒、控制乱舞覆盖并观察下一次主手白字。",
        untilText = "自动收齐暴击、乱舞中非暴击、无乱舞非暴击各 4 条；满怒、错误武器、目标漂移与同批额外伤害自动丢弃。",
        completionKind = "white_swing_rage_weapon_speed",
        requiredTrials = phase7SamplesPerQuota * 3,
        spellIDs = { 845, 7369, 11608, 11609, 20569 },
        resultSpellIDs = { 845, 7369, 11608, 11609, 20569, 20571 },
        cooldowns = {},
    },
    warrior_restore_calibration_weapon = {
        id = "warrior_restore_calibration_weapon",
        title = "自动恢复标定前主手武器",
        classFile = "WARRIOR",
        environment = "战斗中或脱战均可自动处理",
        preparation = "系统已记住标定开始时的原主手；无需手动翻背包。",
        actionText = "继续按同一个 BoC标定 宏键；系统会直接换回原主手，无需停止攻击或等待脱战。",
        untilText = "确认主手物品 ID 与基础速度都恢复后，才会完成整批并提示一次 /reload。",
        completionKind = "restore_calibration_weapon",
        requiredTrials = 1,
        spellIDs = {},
        resultSpellIDs = {},
        cooldowns = {},
    },
    warrior_white_swing_rage_armor_strata = {
        id = "warrior_white_swing_rage_armor_strata",
        title = "主手白字伤害到怒气 · 目标护甲四档",
        classFile = "WARRIOR",
        environment = "同一安静的团队副本训练假人；保持自动攻击",
        preparation = "固定装备、天赋、Buff 和目标；系统自动取消战斗怒吼，并锁定目标、AP、主手武器与每档实测护甲。",
        actionText = "反复按 BoC标定 宏键；系统自动采集 0/1/3/5 层破甲各 6 个未封顶主手白字及紧随其后的怒气更新。",
        untilText = "共 24 个有效样本；普通、偏斜和暴击都保留。满怒、替代挥击及目标/AP/武器/护甲/层数漂移自动丢弃并重试。",
        completionKind = "white_swing_rage_armor_strata",
        requiredTrials = whiteRageArmorSamplesPerStratum
            * table.getn(whiteRageArmorSunderStackPlan),
        spellIDs = { 845, 7369, 11608, 11609, 20569 },
        resultSpellIDs = { 845, 7369, 11608, 11609, 20569, 20571 },
        cooldowns = {},
    },
    warrior_bloodthirst_armor_strata_damage = {
        id = "warrior_bloodthirst_armor_strata_damage",
        title = "嗜血目标护甲四档普通命中",
        classFile = "WARRIOR",
        environment = "同一安静的团队副本训练假人；保持自动攻击",
        preparation = "固定装备、天赋、Buff 和目标；不要开启临时 AP 饰品/药水。系统自动取消战斗怒吼，并锁定目标、AP 与每档实测护甲。",
        actionText = "反复按 BoC标定 宏键；系统自动采集 0/1/3/5 层破甲各 4 个嗜血普通命中。",
        untilText = "每档 4 个有效样本；暴击、未命中、层数/AP/护甲漂移保留证据但不计数。最低护甲档只是 5 层破甲，不声称护甲为 0。",
        completionKind = "bloodthirst_armor_strata_damage",
        requiredTrials = bloodthirstArmorSamplesPerStratum
            * table.getn(bloodthirstArmorSunderStackPlan),
        spellIDs = { 23894 },
        cooldowns = {
            { key = "bloodthirst", spellID = 23894, name = "嗜血" },
        },
    },
    warrior_bloodthirst_ap_strata_damage = {
        id = "warrior_bloodthirst_ap_strata_damage",
        title = "嗜血 AP 双档普通命中伤害",
        classFile = "WARRIOR",
        environment = "同一单体木桩；保持自动攻击",
        preparation = "固定装备、天赋和目标；系统会锁定首个可用样本的目标 GUID 与目标护甲。",
        actionText = "反复按 BoC标定 宏键；前 4 个普通命中自动取消战斗怒吼，后 4 个自动施放战斗怒吼并锁定实测 AP 后施放嗜血。",
        untilText = "每个 AP 档收集 4 个嗜血普通命中；暴击、未命中及目标/护甲/AP 漂移保留证据但不计数。",
        completionKind = "bloodthirst_ap_strata_damage",
        requiredTrials = bloodthirstAPSamplesPerStratum * 2,
        spellIDs = { 23894 },
        cooldowns = {
            { key = "bloodthirst", spellID = 23894, name = "嗜血" },
        },
    },
    warrior_whirlwind_cooldown_transition = {
        id = "warrior_whirlwind_cooldown_transition",
        title = "Turtle 碾碎 2/3 的旋风斩冷却",
        classFile = "WARRIOR",
        environment = "单体木桩；保持自动攻击",
        preparation = "保持当前装备与天赋；系统会核对狂暴系第 11 项为碾碎 2/3，不在狂暴姿态时会先切姿态。",
        actionText = "反复按 BoC标定 宏键；每轮自动提交两次旋风斩，中间只等待真实技能书冷却。",
        untilText = "每轮观察两次成功 client cast、server GO、结果，以及首次 GO 后技能书原始 cooldown duration/remaining。",
        completionKind = "whirlwind_cooldown_transition",
        requiredTrials = 2,
        spellIDs = { 1680 },
        resultSpellIDs = { 1680 },
        cooldowns = {
            { key = "whirlwind", spellID = 1680, name = "旋风斩" },
        },
    },
    warrior_cleave_queue_swing = {
        id = "warrior_cleave_queue_swing",
        title = "Turtle 碾碎 2/3 的顺劈斩 next-swing",
        classFile = "WARRIOR",
        environment = "单体木桩；保持自动攻击",
        preparation = "系统会核对碾碎 2/3；每轮保留至少 18 怒气，只排队一次顺劈斩。",
        actionText = "反复按 BoC标定 宏键；系统会把顺劈斩排到下一次主手挥击。",
        untilText = "观察 on-swing queue、server GO、结果、18 怒气消耗与随后一次未排队主手白字后自动完成。",
        completionKind = "cleave_queue_swing",
        requiredTrials = 4,
        spellIDs = { 845, 7369, 11608, 11609, 20569 },
        resultSpellIDs = { 845, 7369, 11608, 11609, 20569, 20571 },
        cooldowns = {},
    },
    warrior_white_swing_rage_transition = {
        id = "warrior_white_swing_rage_transition",
        title = "主手白字伤害到怒气状态转移",
        classFile = "WARRIOR",
        environment = "单体木桩；保持自动攻击",
        preparation = "不要使用其他技能；怒气过高时同一个宏键会先用顺劈斩降怒，替代挥击不会计入白字样本。",
        actionText = "反复按 BoC标定 宏键；怒气安全后系统只观察下一次未排队主手白字。",
        untilText = "每轮记录 hand、hitInfo、damage、命中前怒气与随后 UNIT_RAGE；满怒或被 cap 截断的观测自动丢弃。",
        completionKind = "white_swing_rage_transition",
        requiredTrials = 6,
        spellIDs = { 845, 7369, 11608, 11609, 20569 },
        resultSpellIDs = { 845, 7369, 11608, 11609, 20569, 20571 },
        cooldowns = {},
    },
    warrior_slam_timing_transition = {
        id = "warrior_slam_timing_transition",
        title = "Turtle 猛击读条与挥击时序",
        classFile = "WARRIOR",
        environment = "单体木桩；保持自动攻击",
        preparation = "装备和天赋保持不变；系统会自动分别等待无乱舞/有乱舞与挥击时序窗口。",
        actionText = "只反复按 BoC标定 宏键；条件满足时系统自动施放猛击。",
        untilText = "每轮观察 client cast、START、server GO、伤害/未命中、怒气更新与下一次主手白字后自动完成。",
        completionKind = "slam_timing_transition",
        requiredTrials = 6,
        spellIDs = { 1464, 8820, 11604, 11605, 45961 },
        resultSpellIDs = { 45963, 45964, 45599, 45960, 53214, 1464, 8820, 11604, 11605, 45961 },
        cooldowns = {},
    },
    warrior_bloodthirst_transition = {
        id = "warrior_bloodthirst_transition",
        title = "嗜血确定性状态转移",
        classFile = "WARRIOR",
        environment = "单体木桩",
        preparation = "保持自动攻击；怒气至少 35、嗜血可用。等一次主手白字刚打出后立刻操作，本轮不要按其他技能。",
        actionText = "主手白字刚打出后，只按一次嗜血。",
        untilText = "系统观察到 client cast、server GO、嗜血 damage/miss，以及玩家怒气更新后自动完成本轮。",
        completionKind = "bloodthirst_transition",
        requiredTrials = 10,
        spellIDs = { 23894 },
        cooldowns = {
            { key = "bloodthirst", spellID = 23894, name = "嗜血" },
        },
    },
    warrior_heroic_strike_queue_swing = {
        id = "warrior_heroic_strike_queue_swing",
        title = "英勇打击 queue 到 next-swing",
        classFile = "WARRIOR",
        environment = "单体木桩",
        preparation = "开启自动攻击并保留充足怒气；本轮只排队一次英勇打击。",
        actionText = "在下一次主手挥击前按一次英勇打击，不要主动取消。",
        untilText = "系统必须看到 HS on-swing queued、同一 HS 的 server GO、伤害/未命中结果和玩家怒气更新；单独 popped 不算完成。",
        completionKind = "heroic_strike_queue_swing",
        requiredTrials = 10,
        spellIDs = { 11567, 25286 },
        cooldowns = {},
    },
    warrior_bloodthirst_until_crit = {
        id = "warrior_bloodthirst_until_crit",
        title = "嗜血直到暴击",
        classFile = "WARRIOR",
        environment = "单体木桩",
        preparation = "保持正常攻击，确保能持续获得怒气。",
        actionText = "每次嗜血冷却完成就施放，直到系统检测到嗜血暴击。",
        untilText = "SPELL_DAMAGE_EVENT_SELF 的 spellID=23894 且 hitInfo=2；检测后自动结束。",
        completionKind = "bloodthirst_crit",
        requiredTrials = 1,
        spellIDs = { 23894 },
        cooldowns = {
            { key = "bloodthirst", spellID = 23894, name = "嗜血" },
        },
    },
    warrior_execute_transition = {
        id = "warrior_execute_transition",
        title = "斩杀怒气到伤害状态转移",
        classFile = "WARRIOR",
        environment = "生命值不高于 20% 的单体木桩",
        preparation = "保持自动攻击；目标必须在斩杀线。本角色强化斩杀 2/2，先用 100 怒吸收初始怒气，再依次在 10、20……90 怒气施放。",
        actionText = "攒到本轮指定怒气阈值后，只按一次斩杀。",
        untilText = "系统观察 cast、server GO、damage/miss 与怒气更新后自动完成；miss 会等待结果后的返怒更新。",
        completionKind = "execute_transition",
        requiredTrials = 10,
        spellIDs = { 5308, 20658, 20660, 20661, 20662, 20647 },
        cooldowns = {
            { key = "execute", spellID = 20662, name = "斩杀" },
        },
    },
    warrior_target_armor_floor = {
        id = "warrior_target_armor_floor",
        title = "目标护甲下限分阶段实验",
        classFile = "WARRIOR",
        environment = "队伍/副本或配合实验；普通木桩通常不能完成",
        preparation = "固定装备、Buff、目标和物理测试动作；每阶段采集稳定伤害平台。",
        actionText = "按当前阶段提示布置破甲 Debuff，并重复同一物理测试动作。",
        untilText = "客户端不能可靠观察真实护甲为 0；每阶段稳定后输入 /boccal confirm，最终由 Windows 端伤害平台推断。",
        completionKind = "manual_stages",
        requiredTrials = 4,
        cooldowns = {},
        stages = {
            {
                preparation = "清除所有减甲 Debuff，固定装备/Buff/目标。",
                actionText = "采集无减甲 baseline 的同一物理攻击样本，稳定后 /boccal confirm。",
            },
            {
                preparation = "只施加 1 层破甲，其他条件保持不变。",
                actionText = "采集相同物理攻击样本，稳定后 /boccal confirm。",
            },
            {
                preparation = "维持 5 层破甲，其他条件保持不变。",
                actionText = "采集相同物理攻击样本，稳定后 /boccal confirm。",
            },
            {
                preparation = "在可复现的队伍/副本配置中施加计划测试的完整减甲组合。",
                actionText = "采集相同物理攻击样本，稳定后 /boccal confirm；这只标记阶段，不声称护甲已经为 0。",
            },
        },
    },
}

-- Phase 12 is deliberately a new campaign.  Phase 1-11 remain in taskCatalog
-- for manual reproduction, but none of them appears in this campaign list.
taskCatalog.warrior_white_swing_rage_bridge_sword_phase12 = {
    id = "warrior_white_swing_rage_bridge_sword_phase12",
    title = "白字怒气桥接 · 3.40 双手剑",
    classFile = "WARRIOR",
    environment = "同一安静训练假人；0/5 层破甲；保持自动攻击",
    preparation = "系统自动装备 item 17076，并记录现场双手剑技能；不要求为了标定再练技能。",
    actionText = "按提示完成武器/0或5层破甲布置；进入采样后不要连按，保持自动攻击即可连续收白字。",
    untilText = "0/5 层各 3 普通+3 暴击；乱舞/削骨特效期间自动暂停，缺怒气空间或换档时才提示按一次；最多观察120次有效候选主手挥击。",
    completionKind = "white_swing_rage_bridge_sword",
    requiredTrials = phase12SamplesPerQuota * 4,
    maximumAttempts = 120,
    spellIDs = { 845, 7369, 11608, 11609, 20569 },
    resultSpellIDs = { 845, 7369, 11608, 11609, 20569, 20571 },
    cooldowns = {},
    identificationPerCell = 2,
    internalHoldoutPerCell = 1,
    fitPermitted = false,
    identificationSamplesFitPermitted = true,
    internalHoldoutFitPermitted = false,
    knownProcAuraSpellID = 21153,
}

taskCatalog.warrior_white_swing_rage_bridge_axe_phase12 = {
    id = "warrior_white_swing_rage_bridge_axe_phase12",
    title = "白字怒气桥接 · 3.40 双手斧",
    classFile = "WARRIOR",
    environment = "同一安静训练假人；0/5 层破甲；保持自动攻击",
    preparation = "系统自动装备 item 19353，并记录现场双手斧技能；未满技能会作为实测输入，不会阻塞。",
    actionText = "按提示完成武器/0或5层破甲布置；进入采样后不要连按，保持自动攻击即可连续收白字。",
    untilText = "0/5 层各 3 普通+3 暴击；乱舞期间自动暂停，缺怒气空间或换档时才提示按一次；最多观察120次有效候选主手挥击。",
    completionKind = "white_swing_rage_bridge_axe",
    requiredTrials = phase12SamplesPerQuota * 4,
    maximumAttempts = 120,
    spellIDs = { 845, 7369, 11608, 11609, 20569 },
    resultSpellIDs = { 845, 7369, 11608, 11609, 20569, 20571 },
    cooldowns = {},
    identificationPerCell = 2,
    internalHoldoutPerCell = 1,
    fitPermitted = false,
    identificationSamplesFitPermitted = true,
    internalHoldoutFitPermitted = false,
}

local phase12ActionDamageTrials = {}
local phase12DamageSkills = {
    { id = "heroic_strike", name = "英勇打击", rage = 12, wait = 5 },
    { id = "cleave", name = "顺劈斩", rage = 18, wait = 5 },
    { id = "whirlwind", name = "旋风斩", rage = 25, wait = 4, stance = 3 },
    { id = "slam", name = "猛击", rage = 15, wait = 5 },
    { id = "bloodthirst", name = "嗜血", rage = 30, wait = 4 },
}
local phase12DamageSkillIndex = 1
while phase12DamageSkillIndex <= table.getn(phase12DamageSkills) do
    local phase12DamageAttempt = 1
    while phase12DamageAttempt <= 4 do
        local phase12DamageSkill = phase12DamageSkills[phase12DamageSkillIndex]
        table.insert(phase12ActionDamageTrials, {
            id = phase12DamageSkill.id .. "_attempt_" .. tostring(phase12DamageAttempt),
            label = phase12DamageSkill.name .. "固定尝试 " .. tostring(phase12DamageAttempt) .. "/4",
            action = "cast",
            spellName = phase12DamageSkill.name,
            minRage = phase12DamageSkill.rage,
            observeSeconds = phase12DamageSkill.wait,
            requiredStance = phase12DamageSkill.stance,
            executeTarget = phase12DamageSkill.execute,
            requestAutoAttack = true,
        })
        phase12DamageAttempt = phase12DamageAttempt + 1
    end
    phase12DamageSkillIndex = phase12DamageSkillIndex + 1
end

taskCatalog.warrior_fury_dual_wield_mechanics_phase12 = {
    id = "warrior_fury_dual_wield_mechanics_phase12",
    title = "双持独立挥击、怒气、乱舞与 HS 队列命中表",
    classFile = "WARRIOR",
    environment = "单体训练假人；系统自动装备 item 18832 主手 + 19866 副手",
    preparation = "不要手动换武器；系统记录 MH/OH hand、raw rage、乱舞层数和两套 swing timer。",
    actionText = "反复按同一个键；未排队窗口和 HS 已排队窗口会交替执行。",
    untilText = "8个固定观察窗后自动换回原主手；随机命中不足会明确标记 coverage_partial，不会永久等待。",
    completionKind = "fury_phase12_scripted",
    requiredTrials = 8,
    phase12Loadout = "dual_wield",
    spellIDs = { 11567, 25286 },
    resultSpellIDs = { 11567, 25286 },
    cooldowns = {},
    phase12Trials = {
        { id = "dual_unqueued_1", label = "未排队 MH/OH 窗口 1/3", action = "observe", observeSeconds = 8, requestAutoAttack = true },
        { id = "dual_unqueued_2", label = "未排队 MH/OH 窗口 2/3", action = "observe", observeSeconds = 8, requestAutoAttack = true },
        { id = "dual_unqueued_3", label = "未排队 MH/OH 窗口 3/3", action = "observe", observeSeconds = 8, requestAutoAttack = true },
        { id = "dual_hs_queued_1", label = "HS 排队时 OH outcome 1/3", action = "cast", spellName = "英勇打击", minRage = 12, observeSeconds = 7, requestAutoAttack = true },
        { id = "dual_hs_queued_2", label = "HS 排队时 OH outcome 2/3", action = "cast", spellName = "英勇打击", minRage = 12, observeSeconds = 7, requestAutoAttack = true },
        { id = "dual_hs_queued_3", label = "HS 排队时 OH outcome 3/3", action = "cast", spellName = "英勇打击", minRage = 12, observeSeconds = 7, requestAutoAttack = true },
        { id = "dual_hs_cancel", label = "双持 HS queue→cancel", action = "queue_cancel", spellName = "英勇打击", minRage = 12, observeSeconds = 5, requestAutoAttack = true },
        { id = "dual_hs_cleave_replace", label = "双持 HS→Cleave replacement", action = "queue_replace", spellName = "英勇打击", secondSpellName = "顺劈斩", minRage = 30, observeSeconds = 6, requestAutoAttack = true },
    },
}

taskCatalog.warrior_fury_action_damage_avoidance_phase12 = {
    id = "warrior_fury_action_damage_avoidance_phase12",
    title = "策略动作伤害、暴击与未命中固定尝试",
    classFile = "WARRIOR",
    environment = "单体训练假人；HS/Cleave/WW/Slam/BT",
    preparation = "系统使用 campaign 开始时的原双手武器；五个技能各固定4次，不追着随机 miss/crit 无限重试。斩杀复用既有实测，不在本批次重测。",
    actionText = "反复按键；系统等怒气/冷却后施放五个单木桩可达技能。",
    untilText = "20次固定尝试全部保留 ordinary/crit/miss/dodge/parry；未覆盖 outcome 标记 coverage_partial。",
    completionKind = "fury_phase12_scripted",
    requiredTrials = table.getn(phase12ActionDamageTrials),
    phase12Loadout = "original",
    spellIDs = { 11567, 25286, 845, 7369, 11608, 11609, 20569, 1680, 1464, 8820, 11604, 11605, 45961, 23894, 5308, 20658, 20660, 20661, 20662, 20647 },
    resultSpellIDs = { 11567, 25286, 845, 7369, 11608, 11609, 20569, 20571, 1680, 45963, 45964, 45599, 45960, 53214, 23894, 5308, 20658, 20660, 20661, 20662, 20647 },
    cooldowns = {},
    phase12Trials = phase12ActionDamageTrials,
}

taskCatalog.warrior_fury_queue_execution_phase12 = {
    id = "warrior_fury_queue_execution_phase12",
    title = "next-swing 队列执行边界",
    classFile = "WARRIOR",
    environment = "单体训练假人；保持自动攻击",
    preparation = "原双手武器；系统按 swing remaining 等 early/late 窗口，并在后续硬件按键做 cancel/replacement。",
    actionText = "只反复按同一个键；系统依次观察 early/late、取消、替换、低怒和姿态切换。",
    untilText = "early/late HS、cancel、HS→Cleave、低怒 fallback、姿态切换各一次；切目标机制改由既有 expert 证据承接。",
    completionKind = "fury_phase12_scripted",
    requiredTrials = 6,
    phase12Loadout = "original",
    spellIDs = { 11567, 25286, 845, 7369, 11608, 11609, 20569 },
    resultSpellIDs = { 11567, 25286, 845, 7369, 11608, 11609, 20569, 20571 },
    cooldowns = {},
    phase12Trials = {
        { id = "hs_early", label = "HS early queue", action = "cast", spellName = "英勇打击", minRage = 12, mainHandRemainingMin = 1.0, observeSeconds = 5, requestAutoAttack = true },
        { id = "hs_late", label = "HS late queue", action = "cast", spellName = "英勇打击", minRage = 12, mainHandRemainingMin = 0.10, mainHandRemainingMax = 0.45, observeSeconds = 5, requestAutoAttack = true },
        { id = "hs_cancel", label = "HS queue→cancel", action = "queue_cancel", spellName = "英勇打击", minRage = 12, observeSeconds = 5, requestAutoAttack = true },
        { id = "hs_cleave_replace", label = "HS→Cleave replacement", action = "queue_replace", spellName = "英勇打击", secondSpellName = "顺劈斩", minRage = 30, observeSeconds = 6, requestAutoAttack = true },
        { id = "hs_insufficient", label = "低怒 HS fallback", action = "insufficient_queue", spellName = "英勇打击", stanceName = "狂暴姿态", rageBelow = 12, observeSeconds = 5, requestAutoAttack = true },
        { id = "hs_stance_preserve", label = "HS queue 后切姿态", action = "queue_stance", spellName = "英勇打击", secondSpellName = "防御姿态", minRage = 20, observeSeconds = 5, requestAutoAttack = true },
    },
}

taskCatalog.warrior_fury_flurry_deep_wounds_phase12 = {
    id = "warrior_fury_flurry_deep_wounds_phase12",
    title = "乱舞三层、挥击重缩放与重伤刷新",
    classFile = "WARRIOR",
    environment = "单体训练假人；保持自动攻击",
    preparation = "系统观察白字/技能暴击、乱舞 gain/consume/refresh 和 Deep Wounds 12721；Death Wish 只激活一次。",
    actionText = "反复按键；大部分窗口只观察，Death Wish 窗口会由按键施放。",
    untilText = "8个有上限窗口；随机暴击不足以 coverage_partial 完成，不会卡死。",
    completionKind = "fury_phase12_scripted",
    requiredTrials = 8,
    phase12Loadout = "original",
    spellIDs = { 12328 },
    resultSpellIDs = { 12721 },
    cooldowns = {},
    phase12Trials = {
        { id = "flurry_dw_baseline_1", label = "乱舞/重伤 baseline 1/3", action = "observe", observeSeconds = 12, requestAutoAttack = true },
        { id = "flurry_dw_baseline_2", label = "乱舞/重伤 baseline 2/3", action = "observe", observeSeconds = 12, requestAutoAttack = true },
        { id = "flurry_dw_baseline_3", label = "乱舞/重伤 baseline 3/3", action = "observe", observeSeconds = 12, requestAutoAttack = true },
        { id = "death_wish_window", label = "Death Wish 前后重伤/伤害窗", action = "cast_once", spellName = "死亡之愿", spellID = 12328, minRage = 10, expectedRageCost = 10, expectedCooldownSeconds = 180, expectedAuraSeconds = 30, maximumCooldownWaitSeconds = 15, observeSeconds = 31, requestAutoAttack = true, campaignFlag = "deathWishUsed" },
        { id = "flurry_dw_post_death_wish", label = "Death Wish 结束后窗口", action = "observe", observeSeconds = 10, requestAutoAttack = true },
        { id = "flurry_refresh", label = "乱舞 refresh/三次消费窗口", action = "observe", observeSeconds = 15, requestAutoAttack = true },
        { id = "deep_wounds_refresh", label = "重伤首tick/间隔/6秒/refresh", action = "observe", observeSeconds = 15, requestAutoAttack = true },
        { id = "flurry_timer_rescale", label = "乱舞 gain 时剩余挥击重缩放", action = "observe", observeSeconds = 15, requestAutoAttack = true },
    },
}

taskCatalog.warrior_fury_movement_range_latency_phase12 = {
    id = "warrior_fury_movement_range_latency_phase12",
    title = "猛击移动、5/8码边界与延迟",
    classFile = "WARRIOR",
    environment = "训练假人；按游戏提示手动移动到指定状态",
    preparation = "插件不会替你移动；每次按键记录 moving、targetMeleeDistance 和 latency。",
    actionText = "按画面文字移动；满足条件后继续按同一个键施放。",
    untilText = "静止/移动 Slam、BT 5码内外、WW 8码内外；每站20次条件检查后 coverage_partial。",
    completionKind = "fury_phase12_scripted",
    requiredTrials = 6,
    phase12Loadout = "original",
    spellIDs = { 1464, 8820, 11604, 11605, 45961, 23894, 1680 },
    resultSpellIDs = { 45963, 45964, 45599, 45960, 53214, 23894, 1680 },
    cooldowns = {},
    phase12Trials = {
        { id = "slam_stationary", label = "静止猛击", action = "cast", spellName = "猛击", expectedOutcome = "success", expectedSpellIDs = { 1464, 8820, 11604, 11605, 45961, 45963, 45964, 45599, 45960, 53214 }, minRage = 15, moving = false, observeSeconds = 5, requestAutoAttack = true },
        { id = "slam_moving", label = "移动中猛击", instruction = "保持角色移动并按键；Turtle WoW 的猛击预期成功，记录完整 cast/GO/结果链。", action = "cast", spellName = "猛击", expectedOutcome = "success", expectedSpellIDs = { 1464, 8820, 11604, 11605, 45961, 45963, 45964, 45599, 45960, 53214 }, minRage = 15, moving = true, observeSeconds = 5, requestAutoAttack = true },
        { id = "bt_inside_5", label = "嗜血 5码内", instruction = "移动到紧贴目标（≤5码）后按键；预期对应嗜血成功。", action = "cast", spellName = "嗜血", expectedOutcome = "success", expectedSpellIDs = { 23894 }, minRage = 30, distanceMax = 5.0, observeSeconds = 4, requestAutoAttack = true },
        { id = "bt_outside_5", label = "嗜血 5码外", instruction = "怒气足够后移动到约5–8码并按键；预期对应嗜血距离失败。", action = "cast", spellName = "嗜血", expectedOutcome = "failure", expectedSpellIDs = { 23894 }, minRage = 30, distanceMin = 5.01, distanceMax = 8.0, accumulateRageInMelee = true, observeSeconds = 3, requestAutoAttack = false },
        { id = "ww_inside_8", label = "旋风斩 5–8码", instruction = "怒气足够后保持约5–8码并按键；预期对应旋风斩成功。", action = "cast", spellName = "旋风斩", expectedOutcome = "success", expectedSpellIDs = { 1680 }, minRage = 25, requiredStance = 3, distanceMin = 5.01, distanceMax = 8.0, accumulateRageInMelee = true, observeSeconds = 4, requestAutoAttack = false },
        { id = "ww_outside_8", label = "旋风斩 8码外", instruction = "怒气足够后移动到>8码并按键；旋风斩是自身中心 AoE，预期施法成功但当前目标命中数为 0。", action = "cast", spellName = "旋风斩", expectedOutcome = "cast_success_no_target", expectedSpellIDs = { 1680 }, minRage = 25, requiredStance = 3, distanceMin = 8.01, accumulateRageInMelee = true, observeSeconds = 3, requestAutoAttack = false },
    },
}

taskCatalog.warrior_fury_multi_target_phase12 = {
    id = "warrior_fury_multi_target_phase12",
    title = "顺劈二目标与旋风斩 1–4 目标",
    classFile = "WARRIOR",
    environment = "至少2个聚集的可攻击目标；没有环境可 /boccal skip",
    preparation = "手动选中聚怪中的一个目标；插件不会自动选怪。",
    actionText = "反复按键施放固定次数；如当前确实没有多目标环境，输入 /boccal skip。",
    untilText = "Cleave 3次、WW 4次；保留所有命中目标事件。",
    completionKind = "fury_phase12_scripted",
    requiredTrials = 7,
    phase12Loadout = "original",
    allowEnvironmentSkip = true,
    spellIDs = { 845, 7369, 11608, 11609, 20569, 1680 },
    resultSpellIDs = { 845, 7369, 11608, 11609, 20569, 20571, 1680 },
    cooldowns = {},
    phase12Trials = {
        { id = "cleave_two_targets_1", label = "Cleave 二目标 1/3", action = "cast", spellName = "顺劈斩", minRage = 18, observeSeconds = 6, requestAutoAttack = true },
        { id = "cleave_two_targets_2", label = "Cleave 二目标 2/3", action = "cast", spellName = "顺劈斩", minRage = 18, observeSeconds = 6, requestAutoAttack = true },
        { id = "cleave_two_targets_3", label = "Cleave 二目标 3/3", action = "cast", spellName = "顺劈斩", minRage = 18, observeSeconds = 6, requestAutoAttack = true },
        { id = "ww_targets_1", label = "WW 目标数 1/4", action = "cast", spellName = "旋风斩", minRage = 25, requiredStance = 3, observeSeconds = 4, requestAutoAttack = true },
        { id = "ww_targets_2", label = "WW 目标数 2/4", action = "cast", spellName = "旋风斩", minRage = 25, requiredStance = 3, observeSeconds = 4, requestAutoAttack = true },
        { id = "ww_targets_3", label = "WW 目标数 3/4", action = "cast", spellName = "旋风斩", minRage = 25, requiredStance = 3, observeSeconds = 4, requestAutoAttack = true },
        { id = "ww_targets_4", label = "WW 目标数 4/4", action = "cast", spellName = "旋风斩", minRage = 25, requiredStance = 3, observeSeconds = 4, requestAutoAttack = true },
    },
}

taskCatalog.warrior_fury_hostile_incoming_phase12 = {
    id = "warrior_fury_hostile_incoming_phase12",
    title = "受伤回怒、狂暴之怒、狂怒与 Recklessness 受伤窗",
    classFile = "WARRIOR",
    environment = "会主动攻击你的敌对小怪或决斗；没有环境可 /boccal skip",
    preparation = "让敌人持续攻击；插件不会自动选怪或发起决斗。",
    actionText = "按提示保持挨打并反复按键；技能只会在按键硬件路径施放。",
    untilText = "固定6个受伤窗口；Enrage 未随机触发会 coverage_partial，不会永久等待。",
    completionKind = "fury_phase12_scripted",
    requiredTrials = 6,
    phase12Loadout = "original",
    allowEnvironmentSkip = true,
    spellIDs = { 18499, 1719 },
    resultSpellIDs = {},
    cooldowns = {},
    phase12Trials = {
        { id = "incoming_rage_battle", label = "战斗姿态受伤回怒", action = "observe", stanceName = "战斗姿态", observeSeconds = 10 },
        { id = "incoming_rage_defensive", label = "防御姿态受伤回怒", action = "observe", stanceName = "防御姿态", observeSeconds = 10 },
        { id = "incoming_rage_berserker", label = "狂暴姿态受伤回怒", action = "observe", stanceName = "狂暴姿态", observeSeconds = 10 },
        { id = "berserker_rage_incoming", label = "狂暴之怒 +30%受伤回怒", action = "cast", spellName = "狂暴之怒", expectedIncomingRageMultiplier = 1.30, observeSeconds = 12 },
        { id = "enrage_window", label = "狂怒 aura/8秒/伤害窗口", action = "observe", observeSeconds = 15 },
        { id = "recklessness_incoming", label = "鲁莽受伤与暴击窗口", action = "cast_once", spellName = "鲁莽", spellID = 1719, expectedCooldownSeconds = 1800, expectedAuraSeconds = 15, maximumCooldownWaitSeconds = 15, observeSeconds = 16, campaignFlag = "recklessnessUsed", stanceName = "狂暴姿态" },
    },
}

taskCatalog.warrior_fury_self_buffs_stances_phase12 = {
    id = "warrior_fury_self_buffs_stances_phase12",
    title = "血性狂暴、Death Wish、鲁莽与三姿态",
    classFile = "WARRIOR",
    environment = "训练假人或脱战均可；不使用任何背包药水",
    preparation = "记录即时/周期怒气、CD/GCD、护甲/抗性/AP/伤害窗、25怒保留和姿态共享CD。",
    actionText = "反复按同一个键；鲁莽这里只测自身光环/CD/攻击侧，不把受击效果算成木桩证据。",
    untilText = "血性狂暴一次、三姿态切换、Death Wish 去重确认、鲁莽最多一次；长冷却超过15秒会明确 partial 推进，没有任何药水动作。",
    completionKind = "fury_phase12_scripted",
    requiredTrials = 8,
    phase12Loadout = "original",
    spellIDs = { 2687, 12328, 1719, 2457, 71, 2458 },
    resultSpellIDs = {},
    cooldowns = {},
    phase12Trials = {
        { id = "bloodrage", label = "血性狂暴即时+10ticks/CD/GCD", action = "cast_once", spellName = "血性狂暴", spellID = 2687, expectedImmediateRage = 10, expectedPeriodicTicks = 10, expectedCooldownSeconds = 60, expectedTriggersGCD = false, maximumCooldownWaitSeconds = 15, observeSeconds = 12, campaignFlag = "bloodrageUsed" },
        { id = "stance_battle", label = "切战斗姿态/25怒保留/共享CD", action = "stance", spellName = "战斗姿态", expectedRetainedRage = 25, expectedSharedCooldownSeconds = 1, observeSeconds = 2 },
        { id = "stance_defensive", label = "切防御姿态/25怒保留/共享CD", action = "stance", spellName = "防御姿态", expectedRetainedRage = 25, expectedSharedCooldownSeconds = 1, observeSeconds = 2 },
        { id = "stance_berserker", label = "切狂暴姿态/25怒保留/共享CD", action = "stance", spellName = "狂暴姿态", expectedRetainedRage = 25, expectedSharedCooldownSeconds = 1, observeSeconds = 2 },
        { id = "death_wish_dedup", label = "Death Wish 机制去重确认", action = "cast_once", spellName = "死亡之愿", spellID = 12328, minRage = 10, expectedRageCost = 10, expectedCooldownSeconds = 180, expectedAuraSeconds = 30, maximumCooldownWaitSeconds = 15, observeSeconds = 3, campaignFlag = "deathWishUsed" },
        { id = "recklessness_dedup", label = "鲁莽一次性机制去重确认", action = "cast_once", spellName = "鲁莽", spellID = 1719, expectedCooldownSeconds = 1800, expectedAuraSeconds = 15, maximumCooldownWaitSeconds = 15, observeSeconds = 3, campaignFlag = "recklessnessUsed", stanceName = "狂暴姿态" },
        { id = "stance_queue_swing", label = "姿态切换时 queue/swing 状态", action = "queue_stance", spellName = "英勇打击", secondSpellName = "战斗姿态", minRage = 20, observeSeconds = 5, requestAutoAttack = true },
        { id = "stance_final_berserker", label = "恢复狂暴姿态并记录角色表", action = "stance", spellName = "狂暴姿态", observeSeconds = 2 },
    },
}

taskCatalog.warrior_fury_restore_loadout_phase12 = {
    id = "warrior_fury_restore_loadout_phase12",
    title = "恢复标定前主副手与姿态",
    classFile = "WARRIOR",
    environment = "战斗中也可换武器；姿态只在按键路径恢复",
    preparation = "campaign 已保存开始时 MH/OH/姿态。",
    actionText = "继续按同一个键；系统逐项恢复并核对。",
    untilText = "主副手与姿态确认后整批结束，只提示一次 /reload。",
    completionKind = "fury_phase12_restore_loadout",
    requiredTrials = 1,
    spellIDs = { 2457, 71, 2458 },
    resultSpellIDs = {},
    cooldowns = {},
}

-- The repair campaign is a separately identified acquisition protocol.  It
-- reuses only the exact base run named above and collects the seven scripted
-- transactions plus twelve clean bridge cells that the strict replay could not
-- establish from the original export.  Independent task IDs keep the repair
-- provenance visible while baseTaskId/stage IDs provide deterministic joining.
function tasks.RegisterPhase12RepairTask(repairID, baseTaskID, stageIDs, extra)
    local baseTask = taskCatalog[baseTaskID]
    local repairTask = {}
    local key, value
    for key, value in pairs(baseTask) do
        repairTask[key] = value
    end
    repairTask.id = repairID
    repairTask.baseTaskId = baseTaskID
    repairTask.collectorRevision = 2
    repairTask.title = baseTask.title .. " · 最小修复"
    if type(stageIDs) == "table" then
        repairTask.phase12Trials = {}
        repairTask.repairStageIDs = stageIDs
        local wantedIndex = 1
        while wantedIndex <= table.getn(stageIDs) do
            local wantedID = stageIDs[wantedIndex]
            local sourceIndex = 1
            local sourceStage = nil
            while sourceIndex <= table.getn(baseTask.phase12Trials or {}) do
                if baseTask.phase12Trials[sourceIndex].id == wantedID then
                    sourceStage = baseTask.phase12Trials[sourceIndex]
                    break
                end
                sourceIndex = sourceIndex + 1
            end
            if sourceStage then
                table.insert(repairTask.phase12Trials, sourceStage)
            end
            wantedIndex = wantedIndex + 1
        end
        repairTask.requiredTrials = table.getn(repairTask.phase12Trials)
    end
    if type(extra) == "table" then
        for key, value in pairs(extra) do
            repairTask[key] = value
        end
    end
    taskCatalog[repairID] = repairTask
end

tasks.RegisterPhase12RepairTask(
    "warrior_white_swing_rage_bridge_sword_phase12_repair_v2",
    "warrior_white_swing_rage_bridge_sword_phase12",
    nil,
    {
        requiredTrials = 3,
        repairCoverageSeed = {
            sunder0Ordinary = 3,
            sunder0Critical = 1,
            sunder5Ordinary = 3,
            sunder5Critical = 2,
        },
        repairSunderPlan = { 0, 0, 5 },
    }
)
tasks.RegisterPhase12RepairTask(
    "warrior_white_swing_rage_bridge_axe_phase12_repair_v2",
    "warrior_white_swing_rage_bridge_axe_phase12",
    nil,
    {
        requiredTrials = 9,
        repairCoverageSeed = {
            sunder0Ordinary = 1,
            sunder0Critical = 1,
            sunder5Ordinary = 0,
            sunder5Critical = 1,
        },
        repairSunderPlan = { 0, 0, 0, 0, 5, 5, 5, 5, 5 },
    }
)
tasks.RegisterPhase12RepairTask(
    "warrior_restore_calibration_weapon_phase12_repair_v2",
    "warrior_restore_calibration_weapon"
)
tasks.RegisterPhase12RepairTask(
    "warrior_fury_dual_wield_mechanics_phase12_repair_v2",
    "warrior_fury_dual_wield_mechanics_phase12",
    { "dual_hs_cancel" }
)
tasks.RegisterPhase12RepairTask(
    "warrior_fury_action_damage_avoidance_phase12_repair_v2",
    "warrior_fury_action_damage_avoidance_phase12",
    { "whirlwind_attempt_4" }
)
tasks.RegisterPhase12RepairTask(
    "warrior_fury_queue_execution_phase12_repair_v2",
    "warrior_fury_queue_execution_phase12",
    { "hs_cancel" }
)
tasks.RegisterPhase12RepairTask(
    "warrior_fury_movement_range_latency_phase12_repair_v2",
    "warrior_fury_movement_range_latency_phase12",
    { "slam_moving", "bt_outside_5", "ww_inside_8", "ww_outside_8" }
)
tasks.RegisterPhase12RepairTask(
    "warrior_fury_restore_loadout_phase12_repair_v2",
    "warrior_fury_restore_loadout_phase12"
)

local phase12TaskOrderIndex = 1
while phase12TaskOrderIndex <= table.getn(bloodthirstArmorCampaign.taskIDs) do
    table.insert(taskOrder, bloodthirstArmorCampaign.taskIDs[phase12TaskOrderIndex])
    phase12TaskOrderIndex = phase12TaskOrderIndex + 1
end

local function PrintMessage(text)
    DEFAULT_CHAT_FRAME:AddMessage("|cff6bc7e0BrainOfCat 标定：|r" .. text)
end

local guideFrame = CreateFrame("Frame", "BrainOfCatCalibrationGuide", UIParent)
guideFrame:SetWidth(470)
guideFrame:SetHeight(158)
guideFrame:SetPoint("TOP", UIParent, "TOP", 0, -95)
guideFrame:SetFrameStrata("DIALOG")
guideFrame:SetBackdrop({
    bgFile = "Interface\\Tooltips\\UI-Tooltip-Background",
    edgeFile = "Interface\\Tooltips\\UI-Tooltip-Border",
    tile = true,
    tileSize = 16,
    edgeSize = 16,
    insets = { left = 4, right = 4, top = 4, bottom = 4 },
})
guideFrame:SetBackdropColor(0.02, 0.06, 0.09, 0.94)

local guideTitle = guideFrame:CreateFontString(nil, "OVERLAY", "GameFontNormalLarge")
guideTitle:SetPoint("TOPLEFT", guideFrame, "TOPLEFT", 15, -13)
guideTitle:SetPoint("TOPRIGHT", guideFrame, "TOPRIGHT", -15, -13)
guideTitle:SetJustifyH("LEFT")

local guideProgress = guideFrame:CreateFontString(nil, "OVERLAY", "GameFontHighlight")
guideProgress:SetPoint("TOPLEFT", guideTitle, "BOTTOMLEFT", 0, -8)
guideProgress:SetPoint("TOPRIGHT", guideTitle, "BOTTOMRIGHT", 0, -8)
guideProgress:SetJustifyH("LEFT")

local guideAction = guideFrame:CreateFontString(nil, "OVERLAY", "GameFontNormal")
guideAction:SetPoint("TOPLEFT", guideProgress, "BOTTOMLEFT", 0, -9)
guideAction:SetPoint("TOPRIGHT", guideProgress, "BOTTOMRIGHT", 0, -9)
guideAction:SetJustifyH("LEFT")
guideAction:SetJustifyV("TOP")
guideAction:SetHeight(78)
guideFrame:Hide()

local function ShowGuide(title, progress, actionText)
    guideTitle:SetText(title or "")
    guideProgress:SetText(progress or "")
    guideAction:SetText(actionText or "")
    guideFrame:Show()
end

-- The timer campaign is kept in a separate Lua chunk to avoid Vanilla's
-- local/upvalue limits.  Export the existing guide surface so that campaign can
-- reuse this one persistent top-of-screen frame instead of creating a second
-- overlay that competes with the Phase12 guide.
function tasks.ShowGuide(title, progress, actionText)
    ShowGuide(title, progress, actionText)
end

function tasks.HideGuide()
    guideFrame:Hide()
end

local function ShowReadyGuide()
    ShowGuide(
        "BrainOfCat Fury Phase12 单木桩标定已就绪",
        "当前2H Fury构筑 · 10个单木桩可达任务 · Phase1-11绝不重跑",
        "输入 /boccal macro，把“BoC标定”放进动作条；加载后只反复按这一个键。多目标、受击和斩杀沿用独立证据，不在本批次强测。"
    )
end

local function ShowRepairReadyGuide()
    ShowGuide(
        "BrainOfCat Phase12 最小修复已就绪",
        "只补 12 条桥接白字 + 7 个严格动作链；旧批次不会重跑",
        "选中单体训练假人后继续按原来的“BoC标定”键。桥接采样会自动挂机；移动/距离阶段按游戏内文字操作。"
    )
end

local function ShowExportGuide()
    local campaign = type(BrainOfCatCharacterDB) == "table"
        and BrainOfCatCharacterDB.calibrationCampaign or nil
    local partial = campaign and campaign.collectionPartial == true
    local definition = tasks.CampaignDefinition(campaign and campaign.campaignId)
        or bloodthirstArmorCampaign
    local taskCount = campaign and tonumber(campaign.taskCount)
        or table.getn(definition.taskIDs)
    local isRepair = definition.id == tasks.phase12RepairCampaign.id
    ShowGuide(
        partial and (isRepair and "Phase12 最小修复结束但仍有缺口"
                or "Fury Phase12 采集结束但有缺口")
            or (isRepair and "Phase12 最小修复采集已完成"
                or "Fury Phase12 单木桩可达标定已完成"),
        tostring(taskCount) .. "/" .. tostring(taskCount)
            .. (partial and " 个任务已结束；缺口已明确标记，原主副手与姿态已恢复"
                or " 个单木桩任务已结束；原主副手与姿态已恢复"),
        "现在只输入一次 /reload。数据写盘后由 Windows 后台自动导入和解码，无需回报聊天提示。"
    )
end

local function ShowExportedGuide()
    local campaign = type(BrainOfCatCharacterDB) == "table"
        and BrainOfCatCharacterDB.calibrationCampaign or nil
    local partial = campaign and campaign.collectionPartial == true
    local definition = tasks.CampaignDefinition(campaign and campaign.campaignId)
        or bloodthirstArmorCampaign
    local taskCount = campaign and tonumber(campaign.taskCount)
        or table.getn(definition.taskIDs)
    local isRepair = definition.id == tasks.phase12RepairCampaign.id
    ShowGuide(
        partial and (isRepair and "Phase12 最小修复仍有缺口且已写盘"
                or "Fury Phase12 缺口采集已写盘")
            or (isRepair and "Phase12 最小修复已写盘"
                or "Fury Phase12 单木桩可达标定已写盘"),
        tostring(taskCount) .. "/" .. tostring(taskCount)
            .. (partial and " 任务已结束但存在明确缺口；最终 /reload 已完成"
                or " 任务完成；最终 /reload 已完成"),
        "Windows 后台正在自动导入和解码。游戏内无需再操作，也无需把完成提示复制给 Codex。"
    )
end

local function EnsureCampaignDatabase()
    if type(BrainOfCatCharacterDB) ~= "table" then
        BrainOfCatCharacterDB = {}
    end
    BrainOfCatCharacterDB.schemaVersion = 1
    if type(BrainOfCatCharacterDB.calibrationCampaign) ~= "table" then
        BrainOfCatCharacterDB.calibrationCampaign = { schemaVersion = 1, status = "idle" }
    end
    local campaign = BrainOfCatCharacterDB.calibrationCampaign
    campaign.schemaVersion = 1
    return campaign
end

local function NewRunID(prefix)
    runCounter = runCounter + 1
    return tostring(prefix)
        .. "-" .. tostring(UnitName("player") or "player")
        .. "-" .. tostring(math.floor(GetTime() * 1000))
        .. "-" .. tostring(runCounter)
end

local function SaveActiveCampaignProgress()
    if not active or not active.campaignRunID then
        return
    end
    local campaign = EnsureCampaignDatabase()
    campaign.campaignId = active.campaignID
    campaign.campaignRunId = active.campaignRunID
    campaign.baseCampaignId = active.baseCampaignID
    campaign.baseCampaignRunId = active.baseCampaignRunID
    campaign.collectorRevision = active.collectorRevision
    campaign.status = "running"
    campaign.stepIndex = active.campaignStep
    campaign.taskCount = active.campaignTaskCount
    campaign.taskId = active.task.id
    campaign.taskRunId = active.runID
    campaign.trial = active.trial
    campaign.requiredTrials = active.requiredTrials
    campaign.plannedRageThreshold = active.plannedRageThreshold
    campaign.taskStartSequence = active.taskStartSequence
    campaign.trialStartSequence = active.trialStartSequence
    campaign.referenceTargetGUID = active.referenceTargetGUID
    campaign.referenceTargetArmor = active.referenceTargetArmor
    campaign.baselineAttackPower = active.baselineAttackPower
    campaign.buffedAttackPower = active.buffedAttackPower
    campaign.referenceAttackPower = active.referenceAttackPower
    campaign.baselineTargetArmor = active.baselineTargetArmor
    campaign.armorBySunderStacks = active.armorBySunderStacks
    campaign.referenceMainHandItemID = active.referenceMainHandItemID
    campaign.referenceMainHandItemLink = active.referenceMainHandItemLink
    campaign.referenceMainHandBaseSpeed = active.referenceMainHandBaseSpeed
    campaign.originalMainHandItemID = active.originalMainHandItemID
    campaign.originalMainHandItemLink = active.originalMainHandItemLink
    campaign.originalMainHandBaseSpeed = active.originalMainHandBaseSpeed
    campaign.originalOffHandItemID = active.originalOffHandItemID
    campaign.originalOffHandItemLink = active.originalOffHandItemLink
    campaign.originalOffHandBaseSpeed = active.originalOffHandBaseSpeed
    campaign.originalStanceIndex = active.originalStanceIndex
    campaign.testMainHandItemID = active.testMainHandItemID
    campaign.testMainHandItemLink = active.testMainHandItemLink
    campaign.testMainHandItemName = active.testMainHandItemName
    campaign.testMainHandBaseSpeed = active.testMainHandBaseSpeed
    campaign.testMainHandWeaponSkillName = active.testMainHandWeaponSkillName
    campaign.testMainHandWeaponSkillRank = active.testMainHandWeaponSkillRank
    campaign.testMainHandWeaponSkillMaximum = active.testMainHandWeaponSkillMaximum
    campaign.testMainHandSelectionRule = active.testMainHandSelectionRule
    campaign.testMainHandHasElementalDamage = active.testMainHandHasElementalDamage
    campaign.testMainHandHasChanceOnHit = active.testMainHandHasChanceOnHit
    campaign.knownDamageProcSpellID = active.knownDamageProcSpellID
        or active.task.knownDamageProcSpellID
    campaign.externalHoldoutCandidateID = active.externalHoldoutCandidateID
        or active.task.externalHoldoutCandidateID
    if active.fitPermitted ~= nil then
        campaign.fitPermitted = active.fitPermitted
    elseif active.task.fitPermitted ~= nil then
        campaign.fitPermitted = active.task.fitPermitted
    end
    campaign.phase7CoverageCounts = active.phase7CoverageCounts
    campaign.phase8CoverageCounts = active.phase8CoverageCounts
    campaign.phase9CoverageCounts = active.phase9CoverageCounts
    campaign.combatWarmupRequired = IsCombatWarmupWhiteRageKind(
        active.task.completionKind
    )
    campaign.combatWarmupSatisfied = active.combatWarmupSatisfied
    campaign.combatWarmupSequence = active.combatWarmupSequence
    campaign.equipPendingItemID = active.equipPendingItemID
    campaign.phase12ObservedSwings = active.phase12ObservedSwings
    campaign.phase12BridgePassiveEnabled = active.phase12BridgePassiveEnabled == true
    campaign.phase12BridgePassiveStratum = active.phase12BridgePassiveStratum
    campaign.phase12BridgeNeedsDrain = active.phase12BridgeNeedsDrain == true
    campaign.phase12BridgeAutoAttackPausedForDrain =
        active.phase12BridgeAutoAttackPausedForDrain == true
    campaign.phase12BridgeWaitReason = active.phase12BridgeWaitReason
    campaign.phase12BridgeProcAuraActive = active.phase12BridgeProcAuraActive == true
    campaign.phase12BridgeProcAuraStacks = active.phase12BridgeProcAuraStacks
    campaign.phase12BridgeProcAuraNotBefore = active.phase12BridgeProcAuraNotBefore
    campaign.phase12BridgeProcRemovalObserved =
        active.phase12BridgeProcRemovalObserved == true
    campaign.phase12StageID = active.phase12StageID
    campaign.phase12Substep = active.phase12Substep
    campaign.phase12StrictAttempt = active.phase12StrictAttempt
    campaign.phase12TaskIncomplete = active.phase12TaskIncomplete == true
    campaign.deathWishUsed = active.deathWishUsed == true
    campaign.recklessnessUsed = active.recklessnessUsed == true
    campaign.bloodrageUsed = active.bloodrageUsed == true
end

local function CampaignMarkerDetails(phase, extra)
    local campaign = EnsureCampaignDatabase()
    local definition = tasks.CampaignDefinition(campaign.campaignId)
        or bloodthirstArmorCampaign
    local details = {
        phase = phase,
        campaignId = campaign.campaignId or definition.id,
        campaignRunId = campaign.campaignRunId,
        campaignStep = campaign.stepIndex or 0,
        campaignTaskCount = table.getn(definition.taskIDs),
        baseCampaignId = campaign.baseCampaignId,
        baseCampaignRunId = campaign.baseCampaignRunId,
        collectorRevision = campaign.collectorRevision,
        repairAcceptedObservationCount = definition.acceptedObservationCount,
        taskId = campaign.taskId,
        taskRunId = campaign.taskRunId,
        trial = campaign.trial,
        requiredTrials = campaign.requiredTrials,
        testMainHandItemID = campaign.testMainHandItemID,
        testMainHandItemLink = campaign.testMainHandItemLink,
        testMainHandItemName = campaign.testMainHandItemName,
        testMainHandBaseSpeed = campaign.testMainHandBaseSpeed,
        testMainHandWeaponSkillName = campaign.testMainHandWeaponSkillName,
        testMainHandWeaponSkillRank = campaign.testMainHandWeaponSkillRank,
        testMainHandWeaponSkillMaximum = campaign.testMainHandWeaponSkillMaximum,
        testMainHandSelectionRule = campaign.testMainHandSelectionRule,
        testMainHandHasElementalDamage = campaign.testMainHandHasElementalDamage,
        testMainHandHasChanceOnHit = campaign.testMainHandHasChanceOnHit,
        knownDamageProcSpellID = campaign.knownDamageProcSpellID,
        externalHoldoutCandidateID = campaign.externalHoldoutCandidateID,
        fitPermitted = campaign.fitPermitted,
        holdoutUse = campaign.externalHoldoutCandidateID
            and "external_validation_only_no_refit" or nil,
        allValidSamplesExcludeSameBatchKnownDamageProc = campaign.knownDamageProcSpellID
            and true or nil,
        coverageSunder0Critical = campaign.phase9CoverageCounts
            and campaign.phase9CoverageCounts.sunder0Critical or nil,
        coverageSunder0Ordinary = campaign.phase9CoverageCounts
            and campaign.phase9CoverageCounts.sunder0Ordinary or nil,
        coverageSunder5Critical = campaign.phase9CoverageCounts
            and campaign.phase9CoverageCounts.sunder5Critical or nil,
        coverageSunder5Ordinary = campaign.phase9CoverageCounts
            and campaign.phase9CoverageCounts.sunder5Ordinary or nil,
        combatWarmupRequired = campaign.combatWarmupRequired,
        combatWarmupSatisfied = campaign.combatWarmupSatisfied,
        combatWarmupSequence = campaign.combatWarmupSequence,
        originalOffHandItemID = campaign.originalOffHandItemID,
        originalOffHandItemLink = campaign.originalOffHandItemLink,
        originalOffHandBaseSpeed = campaign.originalOffHandBaseSpeed,
        originalStanceIndex = campaign.originalStanceIndex,
        phase12ObservedSwings = campaign.phase12ObservedSwings,
        phase12BridgePassiveEnabled = campaign.phase12BridgePassiveEnabled,
        phase12BridgePassiveStratum = campaign.phase12BridgePassiveStratum,
        phase12BridgeNeedsDrain = campaign.phase12BridgeNeedsDrain,
        phase12BridgeAutoAttackPausedForDrain =
            campaign.phase12BridgeAutoAttackPausedForDrain,
        phase12BridgeWaitReason = campaign.phase12BridgeWaitReason,
        phase12BridgeProcAuraActive = campaign.phase12BridgeProcAuraActive,
        phase12BridgeProcAuraStacks = campaign.phase12BridgeProcAuraStacks,
        phase12BridgeProcAuraNotBefore = campaign.phase12BridgeProcAuraNotBefore,
        phase12BridgeProcRemovalObserved = campaign.phase12BridgeProcRemovalObserved,
        phase12StageID = campaign.phase12StageID,
        phase12Substep = campaign.phase12Substep,
        phase12StrictAttempt = campaign.phase12StrictAttempt,
        phase12TaskIncomplete = campaign.phase12TaskIncomplete,
        collectionPartial = campaign.collectionPartial,
        collectionStatus = campaign.collectionStatus,
        processedTasks = campaign.processedTasks,
        incompleteTaskIds = campaign.incompleteTaskIds,
        deathWishUsed = campaign.deathWishUsed,
        recklessnessUsed = campaign.recklessnessUsed,
        bloodrageUsed = campaign.bloodrageUsed,
    }
    if type(extra) == "table" then
        for key, value in pairs(extra) do
            details[key] = value
        end
    end
    return details
end

local function Trim(text)
    local result = text or ""
    while string.sub(result, 1, 1) == " " do
        result = string.sub(result, 2)
    end
    while string.len(result) > 0 and string.sub(result, string.len(result), string.len(result)) == " " do
        result = string.sub(result, 1, string.len(result) - 1)
    end
    return result
end

local function SplitFirst(text)
    local normalized = Trim(text)
    local spaceStart = string.find(normalized, " ", 1, true)
    if not spaceStart then
        return string.lower(normalized), ""
    end
    return string.lower(string.sub(normalized, 1, spaceStart - 1)), Trim(string.sub(normalized, spaceStart + 1))
end

local function MatchesSpell(task, spellID)
    local numericSpellID = tonumber(spellID)
    if not numericSpellID or type(task.spellIDs) ~= "table" then
        return false
    end
    local spellIndex = 1
    local spellTotal = table.getn(task.spellIDs)
    while spellIndex <= spellTotal do
        if numericSpellID == task.spellIDs[spellIndex] then
            return true
        end
        spellIndex = spellIndex + 1
    end
    return false
end

local function MatchesSpellIDs(spellIDs, spellID)
    local numericSpellID = tonumber(spellID)
    if not numericSpellID or type(spellIDs) ~= "table" then
        return false
    end
    local spellIndex = 1
    local spellTotal = table.getn(spellIDs)
    while spellIndex <= spellTotal do
        if numericSpellID == spellIDs[spellIndex] then
            return true
        end
        spellIndex = spellIndex + 1
    end
    return false
end

local function MatchesSlamResult(task, spellID)
    return MatchesSpellIDs(task.resultSpellIDs, spellID)
end

local function MatchesResult(task, spellID)
    if type(task.resultSpellIDs) == "table" then
        return MatchesSpellIDs(task.resultSpellIDs, spellID)
    end
    return MatchesSpell(task, spellID)
end

local function SlamModeNeedsFlurry(mode)
    return string.sub(mode or "", 1, 7) == "flurry_"
end

local function SlamModeIsEarly(mode)
    return string.sub(mode or "", -6) == "_early"
end

local function SlamModeText(mode)
    local auraText = SlamModeNeedsFlurry(mode) and "有乱舞" or "无乱舞"
    local timingText = SlamModeIsEarly(mode) and "白字刚打出" or "白字即将打出"
    return auraText .. " / " .. timingText
end

local function RefreshFlurryState()
    if type(Cat2.RefreshPlayerTemporaryInformation) == "function" then
        pcall(Cat2.RefreshPlayerTemporaryInformation)
    end
    local temporary = Cat2.PlayerInformation and Cat2.PlayerInformation.temporary or nil
    if type(temporary) == "table" and type(temporary.buff) == "table" then
        return temporary.buff["乱舞"] ~= nil
    end
    return active and active.flurryActive == true or false
end

local function CurrentFlurryStacks()
    if type(UnitBuff) ~= "function" then
        return nil
    end
    local index = 1
    while index <= 40 do
        local texture, count, _, spellID = UnitBuff("player", index)
        if not texture then
            return 0
        end
        if MatchesSpellIDs({ 12966, 12967, 12968, 12969, 12970 }, spellID)
            or (type(texture) == "string"
                and string.find(texture, "Ability_GhoulFrenzy", 1, true)) then
            local stacks = tonumber(count)
            if stacks and stacks > 0 then
                return stacks
            end
            return nil
        end
        index = index + 1
    end
    return 0
end

local mainHandTooltip = CreateFrame(
    "GameTooltip",
    "BrainOfCatCalibrationMainHandTooltip",
    nil,
    "GameTooltipTemplate"
)

local function ResetCalibrationTooltip()
    if not mainHandTooltip then
        return
    end
    -- Turtle can retain right-column font-string text across ClearLines().
    -- Clear the reusable regions before ClearLines so the next item cannot
    -- inherit an earlier weapon's subtype or speed.
    local lineIndex = 1
    while lineIndex <= 40 do
        local leftLine = getglobal(
            "BrainOfCatCalibrationMainHandTooltipTextLeft" .. tostring(lineIndex)
        )
        local rightLine = getglobal(
            "BrainOfCatCalibrationMainHandTooltipTextRight" .. tostring(lineIndex)
        )
        if leftLine and type(leftLine.SetText) == "function" then
            leftLine:SetText("")
        end
        if rightLine and type(rightLine.SetText) == "function" then
            rightLine:SetText("")
        end
        lineIndex = lineIndex + 1
    end
    mainHandTooltip:Hide()
    mainHandTooltip:ClearLines()
end

local function CurrentMainHandIdentity()
    if type(GetInventoryItemLink) ~= "function" then
        return nil, nil, nil
    end
    local succeeded, itemLink = pcall(GetInventoryItemLink, "player", 16)
    if not succeeded or type(itemLink) ~= "string" then
        return nil, itemLink, nil
    end
    local _, _, itemIDText = string.find(itemLink, "item:(%d+)")
    local itemID = tonumber(itemIDText)
    local baseSpeed = nil
    if mainHandTooltip and type(mainHandTooltip.SetInventoryItem) == "function" then
        ResetCalibrationTooltip()
        mainHandTooltip:SetOwner(UIParent, "ANCHOR_NONE")
        local tooltipSucceeded = pcall(mainHandTooltip.SetInventoryItem, mainHandTooltip, "player", 16)
        if tooltipSucceeded then
            local lineIndex = 1
            while lineIndex <= mainHandTooltip:NumLines() do
                local leftLine = getglobal("BrainOfCatCalibrationMainHandTooltipTextLeft" .. tostring(lineIndex))
                local rightLine = getglobal("BrainOfCatCalibrationMainHandTooltipTextRight" .. tostring(lineIndex))
                local leftText = leftLine and leftLine:GetText() or ""
                local rightText = rightLine and rightLine:GetText() or ""
                local _, _, speedText = string.find(rightText, "速度%s+(%d+%.?%d*)")
                if not speedText then
                    _, _, speedText = string.find(leftText, "速度%s+(%d+%.?%d*)")
                end
                if not speedText then
                    _, _, speedText = string.find(rightText, "Speed%s+(%d+%.?%d*)")
                end
                if not speedText then
                    _, _, speedText = string.find(leftText, "Speed%s+(%d+%.?%d*)")
                end
                if speedText then
                    baseSpeed = tonumber(speedText)
                    break
                end
                lineIndex = lineIndex + 1
            end
        end
    end
    return itemID, itemLink, baseSpeed
end

local function CurrentOffHandIdentity()
    if type(GetInventoryItemLink) ~= "function" then
        return nil, nil, nil
    end
    local succeeded, itemLink = pcall(GetInventoryItemLink, "player", 17)
    if not succeeded or type(itemLink) ~= "string" then
        return nil, itemLink, nil
    end
    local _, _, itemIDText = string.find(itemLink, "item:(%d+)")
    local _, offHandSpeed = nil, nil
    if type(UnitAttackSpeed) == "function" then
        _, offHandSpeed = UnitAttackSpeed("player")
    end
    return tonumber(itemIDText), itemLink, tonumber(offHandSpeed)
end

local function CaptureCalibrationBagTooltip(bag, slot)
    if not mainHandTooltip or type(mainHandTooltip.SetBagItem) ~= "function" then
        return ""
    end
    ResetCalibrationTooltip()
    mainHandTooltip:SetOwner(UIParent, "ANCHOR_NONE")
    local succeeded = pcall(mainHandTooltip.SetBagItem, mainHandTooltip, bag, slot)
    if not succeeded then
        return ""
    end
    local lines = {}
    local lineIndex = 1
    while lineIndex <= mainHandTooltip:NumLines() do
        local leftLine = getglobal("BrainOfCatCalibrationMainHandTooltipTextLeft" .. tostring(lineIndex))
        local rightLine = getglobal("BrainOfCatCalibrationMainHandTooltipTextRight" .. tostring(lineIndex))
        local leftText = leftLine and leftLine:GetText() or nil
        local rightText = rightLine and rightLine:GetText() or nil
        if type(leftText) == "string" and leftText ~= "" then
            table.insert(lines, leftText)
        end
        if type(rightText) == "string" and rightText ~= "" and rightText ~= leftText then
            table.insert(lines, rightText)
        end
        lineIndex = lineIndex + 1
    end
    mainHandTooltip:Hide()
    return table.concat(lines, "\n")
end

local function Phase8WeaponFamily(itemSubType, equipLoc, tooltipText)
    local subtype = string.lower(tostring(itemSubType or ""))
    local text = string.lower(tostring(tooltipText or ""))
    local oneHand = equipLoc == "INVTYPE_WEAPON" or equipLoc == "INVTYPE_WEAPONMAINHAND"
        or string.find(text, "单手", 1, true) or string.find(text, "主手", 1, true)
        or string.find(text, "one%-hand") or string.find(text, "main hand", 1, true)
    if not oneHand then
        return nil, false, false
    end
    if string.find(subtype, "剑", 1, true) or string.find(subtype, "sword", 1, true)
        or string.find(text, "单手%s*剑") or string.find(text, "one%-hand%s*sword") then
        return "sword", true, true
    elseif string.find(subtype, "斧", 1, true) or string.find(subtype, "axe", 1, true)
        or string.find(text, "单手%s*斧") or string.find(text, "one%-hand%s*axe") then
        return "axe", false, true
    elseif string.find(subtype, "锤", 1, true) or string.find(subtype, "mace", 1, true)
        or string.find(text, "单手%s*锤") or string.find(text, "one%-hand%s*mace") then
        return "mace", false, true
    elseif string.find(subtype, "匕首", 1, true) or string.find(subtype, "dagger", 1, true)
        or string.find(text, "匕首", 1, true) or string.find(text, "dagger", 1, true) then
        return "dagger", false, true
    elseif string.find(subtype, "拳", 1, true) or string.find(subtype, "fist", 1, true)
        or string.find(text, "拳套", 1, true) or string.find(text, "fist weapon", 1, true) then
        return "fist", false, true
    end
    return nil, false, true
end

local function CurrentFullWeaponSkill(family)
    if not family or type(GetNumSkillLines) ~= "function"
        or type(GetSkillLineInfo) ~= "function" then
        return nil, nil, nil
    end
    local skillIndex = 1
    local skillTotal = tonumber(GetNumSkillLines()) or 0
    while skillIndex <= skillTotal do
        local name, isHeader, _, rank, _, _, maximum = GetSkillLineInfo(skillIndex)
        local lowered = string.lower(tostring(name or ""))
        local matches = family == "sword" and (name == "单手剑" or lowered == "swords")
            or family == "two_hand_sword" and (name == "双手剑"
                or lowered == "two-handed swords" or lowered == "two handed swords")
            or family == "two_hand_axe" and (name == "双手斧"
                or lowered == "two-handed axes" or lowered == "two handed axes")
            or family == "axe" and (name == "单手斧" or lowered == "axes")
            or family == "mace" and (name == "单手锤" or lowered == "maces")
            or family == "two_hand_mace" and (name == "双手锤"
                or lowered == "two-handed maces" or lowered == "two handed maces")
            or family == "dagger" and (name == "匕首" or lowered == "daggers")
            or family == "fist" and (name == "拳套" or name == "徒手战斗"
                or lowered == "fist weapons" or lowered == "unarmed")
        if not isHeader and matches then
            local numericRank = tonumber(rank)
            local numericMaximum = tonumber(maximum)
            if numericRank and numericMaximum and numericRank >= numericMaximum then
                return name, numericRank, numericMaximum
            end
            return name, numericRank, numericMaximum
        end
        skillIndex = skillIndex + 1
    end
    return nil, nil, nil
end

local function ItemLinkEnchantID(itemLink)
    if type(itemLink) ~= "string" then
        return nil
    end
    local _, _, _, enchantIDText = string.find(
        itemLink, "|Hitem:(%-?%d+):(%-?%d+):"
    )
    return tonumber(enchantIDText)
end

local function SelectPhase8CleanWeapon()
    local best = nil
    local rejections = {}
    if type(GetContainerNumSlots) ~= "function"
        or type(GetContainerItemLink) ~= "function" then
        return nil, { "背包 API 不可用" }
    end
    local bag = 0
    while bag <= 4 do
        local slot = 1
        local slotTotal = tonumber(GetContainerNumSlots(bag)) or 0
        while slot <= slotTotal do
            local itemLink = GetContainerItemLink(bag, slot)
            if type(itemLink) == "string" then
                local _, _, itemIDText = string.find(itemLink, "item:(%d+)")
                local itemID = tonumber(itemIDText)
                local tooltipText = CaptureCalibrationBagTooltip(bag, slot)
                local infoSucceeded, itemName, _, _, _, _, _, itemSubType, _, equipLoc =
                    pcall(GetItemInfo, itemLink)
                if not infoSucceeded then
                    itemName, itemSubType, equipLoc = nil, nil, nil
                end
                local _, _, linkedName = string.find(itemLink, "%[([^%]]+)%]")
                itemName = itemName or linkedName or ("item " .. tostring(itemID or "未知"))
                local enchantID = ItemLinkEnchantID(itemLink)
                local family, sword, oneHand = Phase8WeaponFamily(itemSubType, equipLoc, tooltipText)
                if oneHand or phase8ExcludedMainHandItemIDs[itemID] then
                    local reasons = {}
                    local _, _, speedText = string.find(tooltipText, "速度%s+(%d+%.?%d*)")
                    if not speedText then
                        _, _, speedText = string.find(tooltipText, "[Ss]peed%s+(%d+%.?%d*)")
                    end
                    local baseSpeed = tonumber(speedText)
                    local _, _, minimumDamageText, maximumDamageText =
                        string.find(tooltipText, "(%d+)%s*%-%s*(%d+)%s*伤害")
                    if not minimumDamageText then
                        _, _, minimumDamageText, maximumDamageText =
                            string.find(tooltipText, "(%d+)%s*%-%s*(%d+)%s+[Dd]amage")
                    end
                    local minimumDamage = tonumber(minimumDamageText)
                    local maximumDamage = tonumber(maximumDamageText)
                    local hasElementalDamage = string.find(tooltipText, "自然伤害", 1, true)
                        or string.find(tooltipText, "火焰伤害", 1, true)
                        or string.find(tooltipText, "冰霜伤害", 1, true)
                        or string.find(tooltipText, "暗影伤害", 1, true)
                        or string.find(tooltipText, "奥术伤害", 1, true)
                        or string.find(tooltipText, "神圣伤害", 1, true)
                        or string.find(string.lower(tooltipText), "nature damage", 1, true)
                        or string.find(string.lower(tooltipText), "fire damage", 1, true)
                        or string.find(string.lower(tooltipText), "frost damage", 1, true)
                        or string.find(string.lower(tooltipText), "shadow damage", 1, true)
                        or string.find(string.lower(tooltipText), "arcane damage", 1, true)
                        or string.find(string.lower(tooltipText), "holy damage", 1, true)
                    local loweredTooltipText = string.lower(tooltipText)
                    local hasChanceOnHit = enchantID == 1900
                        or string.find(tooltipText, "击中时可能", 1, true)
                        or string.find(tooltipText, "十字军", 1, true)
                        or string.find(loweredTooltipText, "chance on hit", 1, true)
                        or string.find(loweredTooltipText, "crusader", 1, true)
                    local skillName, skillRank, skillMaximum = CurrentFullWeaponSkill(family)
                    if phase8ExcludedMainHandItemIDs[itemID] then
                        table.insert(reasons, "固定排除")
                    end
                    if not family then
                        table.insert(reasons, "无法识别单手武器技能")
                    elseif not skillName or not skillRank or not skillMaximum
                        or skillRank < skillMaximum then
                        table.insert(reasons, "对应武器技能未满")
                    end
                    if not baseSpeed then
                        table.insert(reasons, "无法读取基础速度")
                    elseif baseSpeed < 1.75 or baseSpeed > 2.25 then
                        table.insert(reasons, "速度不在 1.75–2.25")
                    end
                    if not minimumDamage or not maximumDamage then
                        table.insert(reasons, "无法读取物理伤害范围")
                    end
                    if hasElementalDamage then
                        table.insert(reasons, "带元素附伤")
                    end
                    if hasChanceOnHit then
                        table.insert(reasons, "带击中触发")
                    end
                    if table.getn(reasons) == 0 then
                        local candidate = {
                            bag = bag,
                            slot = slot,
                            testMainHandItemID = itemID,
                            testMainHandItemLink = itemLink,
                            testMainHandItemName = itemName,
                            testMainHandBaseSpeed = baseSpeed,
                            testMainHandWeaponSkillName = skillName,
                            testMainHandWeaponSkillRank = skillRank,
                            testMainHandWeaponSkillMaximum = skillMaximum,
                            testMainHandSelectionRule = phase8SelectionRule,
                            testMainHandHasElementalDamage = false,
                            testMainHandHasChanceOnHit = false,
                            testMainHandEnchantID = enchantID,
                            swordPriority = sword and 0 or 1,
                            speedDistance = math.abs(baseSpeed - 2.00),
                            averageDamage = (minimumDamage + maximumDamage) / 2,
                        }
                        if not best
                            or candidate.swordPriority < best.swordPriority
                            or (candidate.swordPriority == best.swordPriority
                                and candidate.speedDistance < best.speedDistance)
                            or (candidate.swordPriority == best.swordPriority
                                and candidate.speedDistance == best.speedDistance
                                and candidate.averageDamage < best.averageDamage)
                            or (candidate.swordPriority == best.swordPriority
                                and candidate.speedDistance == best.speedDistance
                                and candidate.averageDamage == best.averageDamage
                                and candidate.testMainHandItemID < best.testMainHandItemID) then
                            best = candidate
                        end
                    else
                        table.insert(rejections, itemName .. "(item " .. tostring(itemID or "未知")
                            .. ")：" .. table.concat(reasons, "、"))
                    end
                end
            end
            slot = slot + 1
        end
        bag = bag + 1
    end
    if not best and table.getn(rejections) == 0 then
        table.insert(rejections, "没有从背包 tooltip 识别出单手或主手武器")
    end
    return best, rejections
end

local function FindBagItemByID(wantedItemID)
    if type(GetContainerNumSlots) ~= "function"
        or type(GetContainerItemLink) ~= "function" then
        return nil, nil, nil
    end
    local bag = 0
    while bag <= 4 do
        local slot = 1
        local slotCount = tonumber(GetContainerNumSlots(bag)) or 0
        while slot <= slotCount do
            local itemLink = GetContainerItemLink(bag, slot)
            if type(itemLink) == "string" then
                local _, _, itemIDText = string.find(itemLink, "item:(%d+)")
                if tonumber(itemIDText) == wantedItemID then
                    return bag, slot, itemLink
                end
            end
            slot = slot + 1
        end
        bag = bag + 1
    end
    return nil, nil, nil
end

local function EquipBagItemAsMainHand(wantedItemID)
    local bag, slot, itemLink = FindBagItemByID(wantedItemID)
    if bag == nil or slot == nil then
        return false, "missing", nil
    end
    if type(CursorHasItem) == "function" and CursorHasItem() then
        return false, "cursor_busy", itemLink
    end
    if type(PickupContainerItem) ~= "function" or type(EquipCursorItem) ~= "function" then
        return false, "api_unavailable", itemLink
    end
    PickupContainerItem(bag, slot)
    EquipCursorItem(16)
    return true, "requested", itemLink
end

local function EquipBagItemAsOffHand(wantedItemID)
    local bag, slot, itemLink = FindBagItemByID(wantedItemID)
    if bag == nil or slot == nil then
        return false, "missing", nil
    end
    if type(CursorHasItem) == "function" and CursorHasItem() then
        return false, "cursor_busy", itemLink
    end
    if type(PickupContainerItem) ~= "function" or type(EquipCursorItem) ~= "function" then
        return false, "api_unavailable", itemLink
    end
    PickupContainerItem(bag, slot)
    EquipCursorItem(17)
    return true, "requested", itemLink
end

local function IsOffHandAutoAttack(hitInfo)
    local numericHitInfo = math.floor(tonumber(hitInfo) or 0)
    local shifted = math.floor(numericHitInfo / 4)
    return shifted - math.floor(shifted / 2) * 2 == 1
end

local function Remainder(value, divisor)
    return value - math.floor(value / divisor) * divisor
end

local function CurrentStage()
    if not active or type(active.task.stages) ~= "table" then
        return nil
    end
    return active.task.stages[active.trial]
end

local function CurrentRavagerRank()
    -- The installed Turtle talent layout exposes 碾碎/Ravager as Fury index
    -- 11. Prefer the native talent API and use Cat2's already-established
    -- lookup only when the native call is unavailable.
    if type(GetTalentInfo) == "function" then
        local succeeded, talentName, talentTexture, talentTier, talentColumn, currentRank = pcall(GetTalentInfo, 2, 11)
        if succeeded and type(currentRank) == "number" then
            return currentRank, "GetTalentInfo(2,11)", talentName
        end
    end
    if type(Cat2) == "table" and type(Cat2.IsTalentLearned) == "function" then
        local succeeded, currentRank = pcall(Cat2.IsTalentLearned, 2, 11)
        if succeeded and type(currentRank) == "number" then
            return currentRank, "Cat2.IsTalentLearned(2,11)", nil
        end
    end
    return nil, nil, nil
end

local function CurrentSpellbookCooldown(spellName)
    if type(GetSpellName) ~= "function" or type(GetSpellCooldown) ~= "function" then
        return nil, nil, nil, nil
    end
    local bookType = BOOKTYPE_SPELL or "spell"
    local selectedRemaining = nil
    local selectedStart = nil
    local selectedDuration = nil
    local selectedIndex = nil
    local spellIndex = 1
    while spellIndex <= 1024 do
        local learnedName = GetSpellName(spellIndex, bookType)
        if not learnedName then
            break
        end
        if learnedName == spellName then
            local startTime, duration = GetSpellCooldown(spellIndex, bookType)
            if type(startTime) == "number" and type(duration) == "number" then
                local remaining = duration - (GetTime() - startTime)
                if remaining < 0 then
                    remaining = 0
                end
                if selectedRemaining == nil or remaining > selectedRemaining
                    or (remaining == selectedRemaining
                        and (selectedDuration == nil or duration > selectedDuration)) then
                    selectedRemaining = remaining
                    selectedStart = startTime
                    selectedDuration = duration
                    selectedIndex = spellIndex
                end
            end
        end
        spellIndex = spellIndex + 1
    end
    return selectedRemaining, selectedStart, selectedDuration, selectedIndex
end

local function CurrentPlayerAttackPower()
    if type(UnitAttackPower) ~= "function" then
        return nil
    end
    local succeeded, base, positive, negative = pcall(UnitAttackPower, "player")
    if not succeeded or type(base) ~= "number" then
        return nil
    end
    return base + (tonumber(positive) or 0) + (tonumber(negative) or 0)
end

local function CurrentTargetIdentityAndArmor()
    local targetExists, targetGUID = UnitExists("target")
    if targetExists and not targetGUID and type(UnitGUID) == "function" then
        local guidSucceeded, observedGUID = pcall(UnitGUID, "target")
        if guidSucceeded then
            targetGUID = observedGUID
        end
    end
    if not targetExists or not targetGUID or type(UnitArmor) ~= "function" then
        return targetGUID, nil
    end
    local succeeded, _, effective, armor = pcall(UnitArmor, "target")
    if not succeeded then
        return targetGUID, nil
    end
    return targetGUID, tonumber(effective) or tonumber(armor)
end

local function CurrentTargetSunderStacks()
    if type(UnitDebuff) ~= "function" then
        return nil, nil, nil
    end
    if type(Cat2.GetDebuffApplications) == "function" then
        local succeeded, applications = pcall(
            Cat2.GetDebuffApplications,
            "Interface\\Icons\\Ability_Warrior_Sunder",
            "target"
        )
        if succeeded and type(applications) == "number" and applications > 0 then
            return applications, 11597, "Interface\\Icons\\Ability_Warrior_Sunder"
        end
    end
    local index = 1
    while index <= 40 do
        local texture, count, _, spellID = UnitDebuff("target", index)
        if not texture then
            return 0, nil, nil
        end
        if tonumber(spellID) == 11597
            or (type(texture) == "string"
                and string.find(texture, "Warrior_Sunder", 1, true)) then
            local stacks = tonumber(count) or 0
            if stacks < 1 then
                stacks = 1
            end
            return stacks, tonumber(spellID), texture
        end
        index = index + 1
    end
    return 0, nil, nil
end

local function VisibleKnownProcAura(wantedSpellID, wantedTexture, playerOnly)
    if not wantedSpellID then
        return false, 0, nil
    end
    local auraScans = {
        { api = UnitBuff, unit = "player", source = "UnitBuff(player)" },
        { api = UnitDebuff, unit = "player", source = "UnitDebuff(player)" },
    }
    if not playerOnly then
        auraScans[3] = { api = UnitDebuff, unit = "target", source = "UnitDebuff(target)" }
        auraScans[4] = { api = UnitBuff, unit = "target", source = "UnitBuff(target)" }
    end
    local scanIndex = 1
    while scanIndex <= table.getn(auraScans) do
        local scan = auraScans[scanIndex]
        local auraAPI = scan.api
        if type(auraAPI) == "function" then
            local index = 1
            while index <= 40 do
                local texture, count, _, spellID = auraAPI(scan.unit, index)
                if not texture then
                    break
                end
                local textureMatches = wantedTexture and type(texture) == "string"
                    and string.find(texture, wantedTexture, 1, true) ~= nil
                if tonumber(spellID) == tonumber(wantedSpellID) or textureMatches then
                    return true, tonumber(count) or 1, scan.source, index,
                        texture, tonumber(spellID)
                end
                index = index + 1
            end
        end
        scanIndex = scanIndex + 1
    end
    return false, 0, nil, nil, nil, nil
end

local function HasPlayerBattleShout()
    if type(Cat2.RefreshPlayerTemporaryInformation) == "function" then
        Cat2.RefreshPlayerTemporaryInformation()
    end
    local temporary = Cat2.PlayerInformation and Cat2.PlayerInformation.temporary or nil
    return type(temporary) == "table"
        and type(temporary.buff) == "table"
        and temporary.buff["战斗怒吼"] ~= nil
end

local function ResetTrialObservation()
    if not active then
        return
    end
    local preserveBridgeWarmup = IsPhase12BridgeKind(active.task.completionKind)
        and active.combatWarmupSatisfied == true
    local preservedBridgeWarmupSequence = preserveBridgeWarmup
        and active.combatWarmupSequence or nil
    active.actionSeen = false
    active.queueSeen = false
    active.queuePoppedSeen = false
    active.queueEvidence = nil
    active.serverGoSeen = false
    active.resultSeen = false
    active.resultEvent = nil
    active.resultSequence = nil
    active.resourceSeen = false
    active.resourceAfterResultSeen = false
    active.resourceAfterServerGoSeen = false
    active.resourceEvent = nil
    active.resourceSequence = nil
    active.preGoResourceSeen = false
    active.preGoResourceEvent = nil
    active.preGoResourceSequence = nil
    active.preGoRageAfter = nil
    active.rageBefore = nil
    active.rageAfter = nil
    active.rageAfterSource = nil
    active.resourceSnapshotSeen = false
    active.resourceSnapshotEvent = nil
    active.resourceSnapshotSequence = nil
    active.targetHealthBefore = nil
    active.targetMaximumHealthBefore = nil
    active.targetHealthPercent = nil
    active.executePhase = nil
    active.actionAttempt = 0
    active.actionStartSequence = nil
    active.actionSeenAt = nil
    active.damageAttempts = 0
    active.readyAfterSwing = false
    active.readyAfterSwingAt = nil
    active.attackRequested = false
    active.lastTargetPromptAt = nil
    active.lastSlamWaitPromptAt = nil
    active.lastSlamPendingPromptAt = nil
    active.slamTrialMode = active.task.completionKind == "slam_timing_transition"
        and SlamTrialMode(active.trial) or nil
    active.flurryActive = RefreshFlurryState()
    active.lastMainHandSequence = nil
    active.lastMainHandTime = nil
    active.preCastMainHandRemaining = nil
    active.preCastMainHandSpeed = nil
    active.preCastGCD = nil
    active.preCastMoving = nil
    active.preCastFlurryActive = nil
    active.slamStartSeen = false
    active.slamStartSequence = nil
    active.slamStartTime = nil
    active.slamCastTimeMilliseconds = nil
    active.slamCastDurationMilliseconds = nil
    active.slamDelayedMilliseconds = 0
    active.serverGoSequence = nil
    active.serverGoTime = nil
    active.resultSpellID = nil
    active.nextMainHandSeen = false
    active.nextMainHandSequence = nil
    active.nextMainHandTime = nil
    active.ravagerRank, active.ravagerRankSource, active.ravagerTalentName = CurrentRavagerRank()
    active.expectedRageCost = active.ravagerRank
        and (20 - active.ravagerRank) or nil
    active.lastPhase3PromptAt = nil
    active.lastPhase4PromptAt = nil
    active.lastPhase5PromptAt = nil
    active.lastPhase6PromptAt = nil
    active.lastDiagnosticDecision = nil
    active.lastDiagnosticCode = nil
    active.lastDiagnosticText = nil
    active.lastDiagnosticEvent = nil
    active.lastDiagnosticSequence = nil
    active.lastDiagnosticRepeatCount = nil
    active.lastDiagnosticTrial = nil
    active.lastDiagnosticPrintedSignature = nil
    active.lastDiagnosticPrintedAt = nil

    active.whirlwindPhase = active.task.completionKind == "whirlwind_cooldown_transition"
        and "first_ready" or nil
    active.firstActionSequence = nil
    active.firstServerGoSequence = nil
    active.firstServerGoTime = nil
    active.firstResultSequence = nil
    active.firstResultEvent = nil
    active.cooldownObservationSequence = nil
    active.cooldownObservationEvent = nil
    active.observedCooldownSeconds = nil
    active.cooldownStartTime = nil
    active.cooldownDurationSeconds = nil
    active.cooldownRemainingAtFirstGoSeconds = nil
    active.cooldownSpellbookIndex = nil
    active.secondActionSequence = nil
    active.secondServerGoSequence = nil
    active.secondServerGoTime = nil
    active.secondResultSequence = nil
    active.secondResultEvent = nil

    active.cleaveAwaitingNextMainHand = false
    active.cleaveRageCaptured = false

    active.whiteSamplingArmed = false
    active.whiteSamplePending = false
    active.whiteDrainPending = false
    active.whiteDrainQueueSeen = false
    active.whiteDrainPoppedSeen = false
    active.whiteDrainServerGoSeen = false
    active.whiteDrainResultSeen = false
    active.whiteDrainActionSequence = nil
    active.whiteDrainServerGoSequence = nil
    active.whiteDrainResultSequence = nil
    active.whiteDrainResourceSequence = nil
    active.whiteDrainRageBefore = nil
    active.whiteDrainRageAfter = nil
    active.phase12BridgeSunderRefreshPending = false
    active.phase12BridgeSunderRefreshRequestSequence = nil
    active.phase12BridgeSunderRefreshServerGoSequence = nil
    active.phase12BridgeSunderRefreshRequestAt = nil
    active.phase12BridgeSunderRefreshServerGoAt = nil
    active.phase12BridgeSunderRefreshRageBefore = nil
    active.phase12BridgeSunderRefreshRetryDue = false
    active.swingSequence = nil
    active.swingTime = nil
    active.swingInCombat = nil
    active.hand = nil
    active.hitInfo = nil
    active.damageAmount = nil
    active.subDamageCount = nil
    active.maximumRage = nil
    active.cappedObservation = false
    active.sampleMainHandSpeed = nil
    active.sampleMainHandBaseSpeed = nil
    active.sampleMainHandItemID = nil
    active.sampleMainHandItemLink = nil
    active.sampleFlurryActive = nil
    active.sampleFlurryStacks = nil
    active.whiteArmMainHandSpeed = nil
    active.whiteArmFlurryActive = nil
    active.whiteArmFlurryStacks = nil
    if IsCombatWarmupWhiteRageKind(active.task.completionKind) then
        active.combatWarmupSatisfied = preserveBridgeWarmup
        active.combatWarmupSequence = preservedBridgeWarmupSequence
        active.combatWarmupWaitMarkerSeen = preserveBridgeWarmup
        active.combatGateLastState = preserveBridgeWarmup and true or nil
    end
    active.phase7LastSpellDamageSequence = nil
    active.phase7LastSpellDamageTime = nil
    active.phase7LastSpellDamageID = nil
    active.phase7LastUnexpectedEnergizeSequence = nil
    active.phase7LastUnexpectedEnergizeTime = nil
    active.phase7LastUnexpectedEnergizeID = nil
    active.phase12BridgeAcceptancePending = nil
    active.phase12BridgeAcceptanceNotBefore = nil
    active.sampleQuota = nil
    active.rageBeforeRaw = nil
    active.rageAfterRaw = nil
    active.maximumRageRaw = nil
    active.rageRawScale = nil
    active.rageBeforeRawTenths = nil
    active.rageAfterRawTenths = nil
    active.maximumRageRawTenths = nil

    active.stratum = active.task.completionKind == "bloodthirst_ap_strata_damage"
        and BloodthirstAPStratum(active.trial) or nil
    if active.task.completionKind == "bloodthirst_armor_strata_damage" then
        active.stratum = BloodthirstArmorStratum(active.trial)
        active.plannedSunderStacks = BloodthirstArmorSunderStacks(active.trial)
    elseif active.task.completionKind == "white_swing_rage_armor_strata" then
        active.stratum = WhiteRageArmorStratum(active.trial)
        active.plannedSunderStacks = WhiteRageArmorSunderStacks(active.trial)
    elseif active.task.completionKind == "white_swing_rage_formula_holdout" then
        active.stratum = Phase9Stratum(active.trial)
        active.plannedSunderStacks = Phase9SunderStacks(active.trial)
    elseif active.task.completionKind == "white_swing_rage_two_hand_identification" then
        active.stratum = Phase10Stratum(active.trial)
        active.plannedSunderStacks = Phase10SunderStacks(active.trial)
    elseif active.task.completionKind == "white_swing_rage_two_hand_external_holdout" then
        active.stratum = Phase11Stratum(active.trial)
        active.plannedSunderStacks = Phase11SunderStacks(active.trial)
    elseif IsPhase12BridgeKind(active.task.completionKind) then
        local bridgeConfig = TwoHandWhiteRageConfig(active.task.completionKind)
        if type(active.task.repairSunderPlan) == "table"
            and active.task.repairSunderPlan[active.trial] ~= nil then
            active.plannedSunderStacks = active.task.repairSunderPlan[active.trial]
        else
            active.plannedSunderStacks = (tonumber(active.trial) or 1)
                <= (bridgeConfig and bridgeConfig.samplesPerQuota
                    or phase12SamplesPerQuota) * 2 and 0 or 5
        end
        active.stratum = "sunder_" .. tostring(active.plannedSunderStacks)
    else
        active.plannedSunderStacks = nil
    end
    active.observedSunderStacks = nil
    active.sunderRequestFromStacks = nil
    active.sunderRequestedAt = nil
    active.pendingArmorLockStacks = nil
    active.pendingArmorLockValue = nil
    active.pendingArmorLockAt = nil
    active.requestedAttackPower = nil
    active.requestedTargetArmor = nil
    active.requestedTargetGUID = nil
    active.sampleAttackPower = nil
    active.sampleTargetArmor = nil
    active.sampleTargetGUID = nil
    active.sampleDamage = nil
    active.sampleHitInfo = nil
    local phase12Stage = type(active.task.phase12Trials) == "table"
        and active.task.phase12Trials[active.trial] or nil
    active.phase12StageID = phase12Stage and phase12Stage.id or nil
    active.phase12Substep = nil
    active.phase12ActionRequestedAt = nil
    active.phase12ActionMarkerSequence = nil
    active.phase12SecondActionMarkerSequence = nil
    active.phase12FirstTargetGUID = nil
    active.phase12SecondTargetGUID = nil
    active.phase12PreconditionChecks = 0
    active.phase12StrictAttempt = 0
    active.phase12ObservedEventCount = 0
    active.phase12ObservedSwingCount = 0
    active.phase12ObservedMainHandCount = 0
    active.phase12ObservedOffHandCount = 0
    active.phase12ObservedOutcomeCount = 0
    active.phase12ObservedCriticalCount = 0
    active.phase12ObservedDeepWoundsCount = 0
    active.phase12ObservedFlurryAuraCount = 0
    active.phase12ObservedEnrageAuraCount = 0
    active.phase12ObservedIncomingCount = 0
    active.phase12ObservedRageCount = 0
    active.phase12ObservedServerGoCount = 0
    active.phase12ExpectedSuccessEventCount = 0
    active.phase12ExpectedFailureEventCount = 0
    active.phase12PrimaryCastSeen = false
    active.phase12PrimaryCastSequence = nil
    active.phase12PrimaryCastTargetGUID = nil
    active.phase12PrimaryQueueSeen = false
    active.phase12PrimaryQueueSequence = nil
    active.phase12PrimaryQueuePoppedSeen = false
    active.phase12PrimaryQueuePoppedSequence = nil
    active.phase12PrimaryServerGoSeen = false
    active.phase12PrimaryServerGoSequence = nil
    active.phase12PrimaryTargetsHit = nil
    active.phase12PrimaryTargetsMissed = nil
    active.phase12PrimaryResultSeen = false
    active.phase12PrimaryResultSequence = nil
    active.phase12PrimaryResultTargetGUID = nil
    active.phase12PrimaryFailureSeen = false
    active.phase12PrimaryFailureSequence = nil
    active.phase12SecondCastSeen = false
    active.phase12SecondCastSequence = nil
    active.phase12SecondQueueSeen = false
    active.phase12SecondQueueSequence = nil
    active.phase12SecondQueuePoppedSeen = false
    active.phase12SecondQueuePoppedSequence = nil
    active.phase12SecondServerGoSeen = false
    active.phase12SecondServerGoSequence = nil
    active.phase12SecondResultSeen = false
    active.phase12SecondResultSequence = nil
    active.phase12SecondResultTargetGUID = nil
    active.phase12SecondFailureSeen = false
    active.phase12SecondFailureSequence = nil
    active.phase12DeduplicatedPriorActivation = false
    active.phase12Coverage = nil
end

local function BeginTypedActionAttempt(record, preserveQueueObservation)
    local queueSeen = preserveQueueObservation and active.queueSeen or false
    local queuePoppedSeen = preserveQueueObservation and active.queuePoppedSeen or false
    local queueEvidence = preserveQueueObservation and active.queueEvidence or nil
    active.actionAttempt = active.actionAttempt + 1
    active.actionStartSequence = record.sequence
    active.actionSeenAt = record.time or GetTime()
    active.actionSeen = true
    active.queueSeen = queueSeen
    active.queuePoppedSeen = queuePoppedSeen
    active.queueEvidence = queueEvidence
    active.serverGoSeen = false
    active.resultSeen = false
    active.resultEvent = nil
    active.resultSequence = nil
    active.resourceSeen = false
    active.resourceAfterResultSeen = false
    active.resourceAfterServerGoSeen = false
    active.resourceEvent = nil
    active.resourceSequence = nil
    active.preGoResourceSeen = false
    active.preGoResourceEvent = nil
    active.preGoResourceSequence = nil
    active.preGoRageAfter = nil
    active.rageBefore = record.state and tonumber(record.state.rage) or nil
    active.rageAfter = nil
    active.rageAfterSource = nil
    active.resourceSnapshotSeen = false
    active.resourceSnapshotEvent = nil
    active.resourceSnapshotSequence = nil
    active.targetHealthBefore = record.state and tonumber(record.state.targetHealth) or nil
    active.targetMaximumHealthBefore = record.state
        and tonumber(record.state.targetMaximumHealth) or nil
    if active.targetHealthBefore and active.targetMaximumHealthBefore
        and active.targetMaximumHealthBefore > 0 then
        active.targetHealthPercent = 100
            * active.targetHealthBefore / active.targetMaximumHealthBefore
        active.executePhase = active.targetHealthPercent <= 20
    else
        active.targetHealthPercent = nil
        active.executePhase = nil
    end
end

local function ResetHeroicStrikeAttemptForRetry()
    active.actionSeen = false
    active.queueSeen = false
    active.queuePoppedSeen = false
    active.queueEvidence = nil
    active.serverGoSeen = false
    active.resultSeen = false
    active.resultEvent = nil
    active.resultSequence = nil
    active.resourceSeen = false
    active.resourceAfterResultSeen = false
    active.resourceEvent = nil
    active.resourceSequence = nil
    active.rageBefore = nil
    active.rageAfter = nil
    active.actionStartSequence = nil
end

local function PrintPrompt()
    if not active then
        return
    end
    local task = active.task
    local stage = CurrentStage()
    local preparation = stage and stage.preparation or task.preparation
    local actionText = stage and stage.actionText or task.actionText
    local campaignPrefix = ""
    if active.campaignRunID then
        campaignPrefix = "任务 " .. tostring(active.campaignStep)
            .. "/" .. tostring(active.campaignTaskCount) .. " · "
        if type(task.phase12Trials) == "table" then
            local phase12Stage = task.phase12Trials[active.trial]
            actionText = phase12Stage and (phase12Stage.instruction
                or (phase12Stage.label .. "；继续按同一个键，插件会等待条件、执行并观察。"))
                or "当前 scripted stage 缺失；下一按键将以 coverage_partial 结束。"
        elseif task.completionKind == "fury_phase12_restore_loadout" then
            actionText = "继续按同一个键；系统逐项恢复 campaign 开始时的主副手与姿态。"
        elseif task.completionKind == "whirlwind_cooldown_transition" then
            if active.whirlwindPhase == "first_ready" then
                actionText = "按同一个宏键提交本轮第一次旋风斩。"
            elseif active.whirlwindPhase == "first_pending" then
                actionText = "第一次旋风斩已提交；等待 GO、结果和技能书冷却证据。"
            elseif active.whirlwindPhase == "cooldown_wait" then
                actionText = "第一次证据完整；继续按同一个键，冷却结束时提交第二次旋风斩。"
            else
                actionText = "第二次旋风斩已提交；等待 GO 与结果。"
            end
        elseif task.completionKind == "cleave_queue_swing" and active.actionSeen then
            actionText = "顺劈斩已排队/提交；等待它替代主手挥击，并观察随后一次未排队主手白字。"
        elseif task.completionKind == "white_swing_rage_transition"
            or task.completionKind == "white_swing_rage_armor_strata"
            or IsWhiteRageWeaponKind(task.completionKind) then
            if active.whiteDrainPending then
                actionText = "降怒顺劈斩已排队；等待它打出。"
            elseif active.whiteSamplePending then
                actionText = "已看到主手白字；等待随后玩家怒气更新。"
            elseif active.whiteSamplingArmed then
                actionText = "怒气处于安全区；不要放技能，系统正在等下一次未排队主手白字。"
            else
                if task.completionKind == "white_swing_rage_armor_strata" then
                    actionText = "继续按同一个键；系统会先建立 "
                        .. tostring(active.plannedSunderStacks or 0)
                        .. " 层破甲档，再自动降怒或观察下一次主手白字。"
                elseif task.completionKind == "white_swing_rage_weapon_speed" then
                    local counts = active.phase7CoverageCounts or NewPhase7CoverageCounts()
                    actionText = "继续按同一个键；系统自动换装、降怒和控制乱舞。配额：暴击 "
                        .. tostring(counts.critical or 0) .. "/" .. tostring(phase7SamplesPerQuota)
                        .. "，乱舞非暴击 " .. tostring(counts.noncritical_flurry or 0)
                        .. "/" .. tostring(phase7SamplesPerQuota)
                        .. "，无乱舞非暴击 " .. tostring(counts.noncritical_no_flurry or 0)
                        .. "/" .. tostring(phase7SamplesPerQuota) .. "。"
                elseif task.completionKind == "white_swing_rage_low_damage_speed" then
                    local counts = active.phase8CoverageCounts or NewPhase8CoverageCounts()
                    actionText = "继续按同一个键；测试武器="
                        .. tostring(active.testMainHandItemName or active.testMainHandItemID)
                        .. "，基础速度=" .. tostring(active.testMainHandBaseSpeed)
                        .. "；系统在战斗中直接换装、自动降怒并取消乱舞。配额：暴击 "
                        .. tostring(counts.critical or 0) .. "/" .. tostring(phase8SamplesPerQuota)
                        .. "，非暴击 " .. tostring(counts.noncritical or 0)
                        .. "/" .. tostring(phase8SamplesPerQuota) .. "。"
                elseif task.completionKind == "white_swing_rage_formula_holdout" then
                    local counts = active.phase9CoverageCounts or NewPhase9CoverageCounts()
                    actionText = "继续按同一个键；当前 "
                        .. tostring(active.stratum or "sunder_0")
                        .. "，主手=" .. tostring(active.testMainHandItemName or phase9TestMainHandItemID)
                        .. "，基础速度=" .. tostring(active.testMainHandBaseSpeed or phase9TestMainHandBaseSpeed)
                        .. "。配额：0层 暴击 " .. tostring(counts.sunder0Critical or 0)
                        .. "/" .. tostring(phase9SamplesPerQuota)
                        .. "、普通 " .. tostring(counts.sunder0Ordinary or 0)
                        .. "/" .. tostring(phase9SamplesPerQuota)
                        .. "；5层 暴击 " .. tostring(counts.sunder5Critical or 0)
                        .. "/" .. tostring(phase9SamplesPerQuota)
                        .. "、普通 " .. tostring(counts.sunder5Ordinary or 0)
                        .. "/" .. tostring(phase9SamplesPerQuota) .. "。"
                elseif IsCombatWarmupWhiteRageKind(task.completionKind) then
                    local counts = active.phase9CoverageCounts or NewPhase9CoverageCounts()
                    local twoHandConfig = TwoHandWhiteRageConfig(task.completionKind)
                    local quota = twoHandConfig and twoHandConfig.samplesPerQuota
                        or phase10SamplesPerQuota
                    if not active.combatWarmupSequence then
                        actionText = "保持自动攻击；本轮第一个主手白字只做战斗暖机，绝不会计入样本。"
                    elseif not active.combatWarmupSatisfied then
                        actionText = "暖机白字已保留；等待进入战斗后继续按同一个键。"
                    elseif IsPhase12BridgeKind(task.completionKind)
                        and active.whiteSamplingArmed then
                        actionText = "白字连续采样已开启；保持自动攻击即可，不要继续按宏。"
                    elseif IsPhase12BridgeKind(task.completionKind)
                        and active.phase12BridgeNeedsDrain then
                        actionText = "怒气空间不足；现在按一次宏降怒，之后自动恢复采样。"
                    elseif IsPhase12BridgeKind(task.completionKind)
                        and active.phase12BridgeWaitReason == "flurry" then
                        actionText = "乱舞期间暂停；保持挂机，结束后自动恢复采样。"
                    elseif IsPhase12BridgeKind(task.completionKind)
                        and active.phase12BridgeWaitReason == "known_proc_21153" then
                        actionText = "削骨之刃特效期间暂停；保持挂机，完全移除后自动恢复。"
                    else
                        actionText = "继续按同一个键；当前 "
                            .. tostring(active.stratum or "sunder_0")
                            .. "，主手=" .. tostring(twoHandConfig and twoHandConfig.itemName or "双手武器")
                            .. "。配额：0层 暴击 " .. tostring(counts.sunder0Critical or 0)
                            .. "/" .. tostring(quota)
                            .. "、普通 " .. tostring(counts.sunder0Ordinary or 0)
                            .. "/" .. tostring(quota)
                            .. "；5层 暴击 " .. tostring(counts.sunder5Critical or 0)
                            .. "/" .. tostring(quota)
                            .. "、普通 " .. tostring(counts.sunder5Ordinary or 0)
                            .. "/" .. tostring(quota) .. "。"
                    end
                else
                    actionText = "继续按同一个键；怒气过高会先排队顺劈斩降怒，否则开始观察下一次主手白字。"
                end
            end
        elseif task.completionKind == "bloodthirst_ap_strata_damage" then
            if active.actionSeen then
                actionText = "嗜血已提交；等待 server GO 和伤害/未命中结果。"
            elseif active.stratum == "no_battle_shout" then
                actionText = "当前为无战斗怒吼 AP 档；继续按键，系统会先取消该 Buff 再等怒气/冷却施放嗜血。"
            else
                actionText = "当前为战斗怒吼实测 AP 档；继续按键，系统会先补 Buff 并锁定实测增量，再施放嗜血。"
            end
        elseif task.completionKind == "bloodthirst_armor_strata_damage" then
            if active.actionSeen then
                actionText = "嗜血已提交；等待 server GO 和伤害/未命中结果。"
            else
                actionText = "当前要求 "
                    .. tostring(active.plannedSunderStacks or 0)
                    .. " 层破甲；系统会自动补到该层数并采集普通嗜血命中。"
            end
        elseif task.completionKind == "restore_calibration_weapon" then
            actionText = "继续按同一个键；系统会直接换回 item="
                .. tostring(active.originalMainHandItemID or "未知") .. " 并自动核对。"
        elseif active.actionSeen then
            actionText = "本轮动作已提交；等待系统观察完整结果，不要重复按技能。"
        elseif task.completionKind == "execute_transition" then
            actionText = "目标保持在 20% 或以下；本轮攒到 "
                .. tostring(active.plannedRageThreshold or ExecuteRageThreshold(active.trial))
                .. " 怒气（当前 " .. tostring(UnitMana("player") or 0)
                .. "）后按 BoC标定 宏键施放斩杀。"
        elseif task.completionKind == "bloodthirst_transition" and active.readyAfterSwing then
            actionText = "主手白字已到；现在按一次 BoC标定 宏键施放嗜血。"
        elseif task.completionKind == "slam_timing_transition" then
            actionText = "当前模式：" .. SlamModeText(active.slamTrialMode)
                .. "。只反复按同一个 BoC标定 宏键；系统会自动等待乱舞和挥击窗口后施放猛击。"
        else
            actionText = "反复按同一个 BoC标定 宏键；系统会在条件满足时提交本轮动作。"
        end
    end
    ShowGuide(
        campaignPrefix .. task.title,
        "当前轮次 " .. tostring(active.trial) .. "/" .. tostring(active.requiredTrials),
        "准备：" .. preparation .. "\n动作：" .. actionText .. "\n直到：" .. task.untilText
    )
    PrintMessage(
        campaignPrefix .. "[" .. tostring(active.trial) .. "/" .. tostring(active.requiredTrials) .. "] "
        .. task.title .. "；环境：" .. task.environment
    )
    PrintMessage("准备：" .. preparation)
    PrintMessage("动作：" .. actionText)
    PrintMessage("直到：" .. task.untilText)
end

local function MarkerDetails(phase, extra)
    local stage = CurrentStage()
    local details = {
        phase = phase,
        taskRunId = active.runID,
        taskId = active.task.id,
        baseTaskId = active.task.baseTaskId,
        completionKind = active.task.completionKind,
        title = active.task.title,
        environment = active.task.environment,
        preparation = stage and stage.preparation or active.task.preparation,
        actionText = stage and stage.actionText or active.task.actionText,
        untilText = active.task.untilText,
        trial = active.trial,
        requiredTrials = active.requiredTrials,
        testMainHandItemID = active.testMainHandItemID,
        testMainHandItemLink = active.testMainHandItemLink,
        testMainHandItemName = active.testMainHandItemName,
        testMainHandBaseSpeed = active.testMainHandBaseSpeed,
        testMainHandWeaponSkillName = active.testMainHandWeaponSkillName,
        testMainHandWeaponSkillRank = active.testMainHandWeaponSkillRank,
        testMainHandWeaponSkillMaximum = active.testMainHandWeaponSkillMaximum,
        testMainHandSelectionRule = active.testMainHandSelectionRule,
        testMainHandHasElementalDamage = active.testMainHandHasElementalDamage,
        testMainHandHasChanceOnHit = active.testMainHandHasChanceOnHit,
        coverageSunder0Critical = active.phase9CoverageCounts
            and active.phase9CoverageCounts.sunder0Critical or nil,
        coverageSunder0Ordinary = active.phase9CoverageCounts
            and active.phase9CoverageCounts.sunder0Ordinary or nil,
        coverageSunder5Critical = active.phase9CoverageCounts
            and active.phase9CoverageCounts.sunder5Critical or nil,
        coverageSunder5Ordinary = active.phase9CoverageCounts
            and active.phase9CoverageCounts.sunder5Ordinary or nil,
        subDamageCount = active.subDamageCount,
        combatWarmupRequired = IsCombatWarmupWhiteRageKind(
            active.task.completionKind
        ) or nil,
        combatWarmupSatisfied = IsCombatWarmupWhiteRageKind(
            active.task.completionKind
        )
            and active.combatWarmupSatisfied == true or nil,
        combatWarmupSequence = IsCombatWarmupWhiteRageKind(
            active.task.completionKind
        )
            and active.combatWarmupSequence or nil,
        externalHoldoutCandidateID = active.externalHoldoutCandidateID
            or active.task.externalHoldoutCandidateID,
        holdoutUse = (active.externalHoldoutCandidateID
            or active.task.externalHoldoutCandidateID)
            and "external_validation_only_no_refit" or nil,
        fitPermitted = active.fitPermitted ~= nil
            and active.fitPermitted or active.task.fitPermitted,
        knownDamageProcSpellID = active.knownDamageProcSpellID
            or active.task.knownDamageProcSpellID,
        knownProcAuraSpellID = active.task.knownProcAuraSpellID
            or (TwoHandWhiteRageConfig(active.task.completionKind)
                and TwoHandWhiteRageConfig(active.task.completionKind).knownProcAuraSpellID),
        allValidSamplesExcludeSameBatchKnownDamageProc = (active.knownDamageProcSpellID
            or active.task.knownDamageProcSpellID)
            and true or nil,
        swingInCombat = active.swingInCombat,
        phase12StageID = active.phase12StageID,
        phase12Substep = active.phase12Substep,
        phase12ObservedEventCount = active.phase12ObservedEventCount,
        phase12ObservedSwingCount = active.phase12ObservedSwingCount,
        phase12ObservedMainHandCount = active.phase12ObservedMainHandCount,
        phase12ObservedOffHandCount = active.phase12ObservedOffHandCount,
        phase12ObservedOutcomeCount = active.phase12ObservedOutcomeCount,
        phase12ObservedCriticalCount = active.phase12ObservedCriticalCount,
        phase12ObservedDeepWoundsCount = active.phase12ObservedDeepWoundsCount,
        phase12ObservedFlurryAuraCount = active.phase12ObservedFlurryAuraCount,
        phase12ObservedEnrageAuraCount = active.phase12ObservedEnrageAuraCount,
        phase12ObservedIncomingCount = active.phase12ObservedIncomingCount,
        phase12ObservedServerGoCount = active.phase12ObservedServerGoCount,
        phase12ObservedSwings = active.phase12ObservedSwings,
        baseCampaignId = active.baseCampaignID,
        baseCampaignRunId = active.baseCampaignRunID,
        collectorRevision = active.collectorRevision,
        campaignMode = active.campaignMode,
        repairAcceptedObservationCount = active.repairAcceptedObservationCount,
        repairSunderPlan = active.task.repairSunderPlan,
        repairSeedSunder0Ordinary = active.task.repairCoverageSeed
            and active.task.repairCoverageSeed.sunder0Ordinary or nil,
        repairSeedSunder0Critical = active.task.repairCoverageSeed
            and active.task.repairCoverageSeed.sunder0Critical or nil,
        repairSeedSunder5Ordinary = active.task.repairCoverageSeed
            and active.task.repairCoverageSeed.sunder5Ordinary or nil,
        repairSeedSunder5Critical = active.task.repairCoverageSeed
            and active.task.repairCoverageSeed.sunder5Critical or nil,
        diagnosticDecision = active.lastDiagnosticDecision,
        diagnosticCode = active.lastDiagnosticCode,
        diagnosticText = active.lastDiagnosticText,
        diagnosticEvent = active.lastDiagnosticEvent,
        diagnosticSequence = active.lastDiagnosticSequence,
        diagnosticRepeatCount = active.lastDiagnosticRepeatCount,
    }
    if active.campaignRunID then
        details.campaignId = active.campaignID
        details.campaignRunId = active.campaignRunID
        details.campaignStep = active.campaignStep
        details.campaignTaskCount = active.campaignTaskCount
    end
    if active.plannedRageThreshold then
        details.plannedRageThreshold = active.plannedRageThreshold
    end
    if active.slamTrialMode then
        details.slamTrialMode = active.slamTrialMode
    end
    if active.ravagerRank ~= nil then
        details.ravagerRank = active.ravagerRank
        details.ravagerRankSource = active.ravagerRankSource
        details.ravagerTalentName = active.ravagerTalentName
    end
    if active.expectedRageCost ~= nil
        and (active.task.completionKind == "cleave_queue_swing"
            or active.task.completionKind == "white_swing_rage_transition"
            or active.task.completionKind == "white_swing_rage_armor_strata"
            or IsWhiteRageWeaponKind(active.task.completionKind)) then
        details.expectedRageCost = active.expectedRageCost
    end
    if active.stratum then
        details.stratum = active.stratum
    end
    if active.plannedSunderStacks ~= nil then
        details.plannedSunderStacks = active.plannedSunderStacks
    end
    if active.referenceAttackPower ~= nil then
        details.referenceAttackPower = active.referenceAttackPower
    end
    if active.baselineTargetArmor ~= nil then
        details.baselineTargetArmor = active.baselineTargetArmor
    end
    if active.referenceMainHandItemID ~= nil then
        details.referenceMainHandItemID = active.referenceMainHandItemID
        details.referenceMainHandItemLink = active.referenceMainHandItemLink
        details.referenceMainHandBaseSpeed = active.referenceMainHandBaseSpeed
    end
    if active.sampleQuota then
        details.sampleQuota = active.sampleQuota
    end
    if type(extra) == "table" then
        for key, value in pairs(extra) do
            details[key] = value
        end
    end
    return details
end

-- Diagnostics are table methods rather than module locals so the Vanilla Lua
-- chunk/local and closure/upvalue limits remain unchanged.  The ring is the
-- durable, compact answer to "why did that event not advance the trial?".
function tasks.ProgressDiagnosticReasonText(code, fallback)
    if fallback and fallback ~= "" then
        return fallback
    elseif code == "rage_capped_before_swing" then
        return "白字发生前已经满怒，无法测出完整回怒"
    elseif code == "rage_capped_after_swing" then
        return "白字后达到怒气上限，回怒被截断"
    elseif code == "no_positive_rage_delta" then
        return "白字后没有观察到正的怒气增量"
    elseif code == "coverage_quota_full" then
        return "该普通/暴击与破甲组合的配额已经满了"
    elseif code == "compound_white_swing_subdamage" then
        return "该白字包含复合附伤，不能作为干净样本"
    elseif code == "glancing_not_counted" then
        return "该白字是偏斜，本阶段只收普通命中或暴击"
    elseif code == "nonpositive_damage" then
        return "该主手事件没有正伤害"
    elseif code == "awaiting_typed_player_rage" then
        return "主手白字已捕获，正在等后续 typed UNIT_RAGE"
    elseif code == "awaiting_same_batch_settle" then
        return "怒气已捕获，等待同一战斗批次的附伤或光环事件收齐"
    elseif code == "previous_sample_waiting_resource" then
        return "上一刀仍在等怒气事件，因此这一刀不能启动新样本"
    elseif code == "previous_sample_waiting_same_batch_settle" then
        return "上一刀仍在同批事件收尾窗口，因此这一刀不能启动新样本"
    elseif code == "sampler_not_armed" then
        return "这刀发生时采样器尚未武装"
    elseif code == "flurry" then
        return "乱舞仍存在，当前白字不进入固定环境样本"
    elseif code == "transient_buff_20007" then
        return "神圣力量仍存在，攻击强度不符合锁定环境"
    elseif code == "known_proc_21153" then
        return "削骨之刃特效仍存在，当前白字不能作为干净样本"
    elseif code == "rage_drain_pending" or code == "battle_shout_drain" then
        return "正在建立安全怒气空间，当前白字不进入样本"
    elseif code == "sunder_refresh_pending" then
        return "正在等待破甲刷新事务完成"
    elseif code == "coverage_incremented" then
        return "样本已接受并增加对应配额"
    elseif code == "typed_evidence_timeout" then
        return "等待 typed 证据超时，已保留缺失项并解锁重试"
    elseif code == "result_before_server_go" then
        return "看到了结果事件，但当前事务还没有匹配的 server GO"
    elseif code == "missing_result_target_guid" then
        return "结果事件缺少目标 GUID，不能绑定到当前动作事务"
    elseif code == "result_target_mismatch" then
        return "结果事件目标与当前动作锁定目标不一致"
    elseif code == "client_cast_rejected" then
        return "客户端施法事件明确报告失败"
    elseif code == "server_cast_failed" then
        return "服务器明确拒绝了本次技能事务"
    elseif code == "flurry_active_at_swing" then
        return "白字发生时乱舞仍在，环境不符合当前样本档"
    elseif code == "successful_cast_after_swing" then
        return "白字到怒气更新之间出现了成功施法，怒气增量被污染"
    elseif code == "unexpected_energize_after_swing"
        or code == "unexpected_energize_before_swing" then
        return "白字同批出现额外回怒，无法分离白字自身怒气"
    elseif code == "combat_gate_failed_at_swing"
        or code == "combat_warmup_not_satisfied_at_swing" then
        return "该白字事件快照未通过战斗暖机条件"
    elseif code == "main_hand_base_speed_mismatch" then
        return "主手基础速度与当前测试武器不一致"
    elseif code == "miss_not_counted" then
        return "本次结果未命中，不计入有效样本"
    elseif code == "critical_hit_not_counted" then
        return "本阶段只收普通命中，本次暴击不计入"
    elseif code == "non_normal_hit_not_counted" then
        return "本次不是可用的普通命中结果"
    elseif string.find(code, "target_changed", 1, true) then
        return "当前目标与本轮锁定目标不一致"
    elseif string.find(code, "target_armor_changed", 1, true) then
        return "目标护甲在样本事务中发生变化"
    elseif string.find(code, "sunder_stack", 1, true) then
        return "破甲层数与本轮计划不一致"
    elseif string.find(code, "attack_power_changed", 1, true) then
        return "攻击强度与本轮锁定值不一致"
    elseif string.find(code, "main_hand_changed", 1, true) then
        return "主手武器与本轮锁定武器不一致"
    elseif string.find(code, "additional_spell_damage", 1, true)
        or string.find(code, "same_batch_spell_damage", 1, true) then
        return "白字同批出现额外法术伤害，不能作为干净样本"
    elseif string.find(code, "known_weapon_proc", 1, true) then
        return "白字同批触发了已知武器特效，不能作为干净样本"
    end
    return tostring(code or "未知原因")
end

function tasks.RecordDiagnostic(spec)
    if not active or type(spec) ~= "table" then
        return nil
    end
    local campaign = EnsureCampaignDatabase()
    if type(campaign.recentDiagnostics) ~= "table" then
        campaign.recentDiagnostics = {}
    end
    local diagnostics = campaign.recentDiagnostics
    local decision = tostring(spec.decision or "observed")
    local code = tostring(spec.code or "unspecified")
    local record = spec.record
    local eventName = spec.eventName or (record and record.event) or nil
    local triggerSequence = spec.triggerSequence
        or (record and record.sequence) or nil
    local diagnosticText = tasks.ProgressDiagnosticReasonText(code, spec.text)
    local signature = tostring(active.runID) .. ":" .. tostring(active.trial)
        .. ":" .. decision .. ":" .. code
    if spec.distinct == true then
        signature = signature .. ":" .. tostring(triggerSequence or GetTime())
    end
    local existingIndex = nil
    local index = 1
    while index <= table.getn(diagnostics) do
        if diagnostics[index] and diagnostics[index].signature == signature then
            existingIndex = index
            break
        end
        index = index + 1
    end
    local entry = nil
    if existingIndex then
        entry = table.remove(diagnostics, existingIndex)
        entry.repeatCount = (tonumber(entry.repeatCount) or 1) + 1
    else
        entry = {
            signature = signature,
            taskRunId = active.runID,
            taskId = active.task.id,
            trial = active.trial,
            decision = decision,
            code = code,
            repeatCount = 1,
        }
    end
    entry.time = GetTime()
    entry.text = diagnosticText
    entry.eventName = eventName
    entry.triggerSequence = triggerSequence
    entry.details = {}
    if type(spec.details) == "table" then
        for key, value in pairs(spec.details) do
            if type(value) ~= "table" and type(value) ~= "function"
                and type(value) ~= "userdata" and type(value) ~= "thread" then
                entry.details[key] = value
            end
        end
    end
    table.insert(diagnostics, entry)
    while table.getn(diagnostics) > 20 do
        table.remove(diagnostics, 1)
    end

    active.lastDiagnosticDecision = decision
    active.lastDiagnosticCode = code
    active.lastDiagnosticText = diagnosticText
    active.lastDiagnosticEvent = eventName
    active.lastDiagnosticSequence = triggerSequence
    active.lastDiagnosticRepeatCount = entry.repeatCount
    active.lastDiagnosticTrial = active.trial

    if spec.writeMarker == true and not entry.markerSequence then
        local markerDetails = {
            diagnosticDecision = decision,
            diagnosticCode = code,
            diagnosticText = diagnosticText,
            diagnosticEvent = eventName,
            diagnosticSequence = triggerSequence,
            diagnosticRepeatCount = entry.repeatCount,
        }
        for key, value in pairs(entry.details) do
            markerDetails[key] = value
        end
        local markerRecord = logger.RecordMarker(
            "CALIBRATION_DIAGNOSTIC",
            MarkerDetails("progress_diagnostic", markerDetails)
        )
        entry.markerSequence = markerRecord and markerRecord.sequence or nil
    end

    if spec.announce ~= false then
        local now = GetTime()
        local shouldPrint = active.lastDiagnosticPrintedSignature ~= signature
            or not active.lastDiagnosticPrintedAt
            or now - active.lastDiagnosticPrintedAt >= 2
        if shouldPrint then
            active.lastDiagnosticPrintedSignature = signature
            active.lastDiagnosticPrintedAt = now
            local label = decision == "accepted" and "已推进"
                or (decision == "pending" and "等待"
                or (decision == "rejected" and "未计入"
                or (decision == "incomplete" and "证据不完整" or "跳过")))
            local suffix = entry.repeatCount > 1
                and "（重复×" .. tostring(entry.repeatCount) .. "）" or ""
            local detailSuffix = ""
            if entry.details.coverageDimension then
                detailSuffix = detailSuffix .. "，coverage="
                    .. tostring(entry.details.coverageDimension) .. ":"
                    .. tostring(entry.details.coverageBefore) .. "→"
                    .. tostring(entry.details.coverageAfter)
            end
            if entry.details.rageBefore ~= nil or entry.details.rageAfter ~= nil then
                detailSuffix = detailSuffix .. "，rage="
                    .. tostring(entry.details.rageBefore) .. "→"
                    .. tostring(entry.details.rageAfter)
            end
            if entry.details.critical ~= nil then
                detailSuffix = detailSuffix .. "，critical="
                    .. tostring(entry.details.critical)
            end
            PrintMessage("诊断：" .. label .. "：" .. diagnosticText
                .. " [" .. code .. "]"
                .. (triggerSequence and "，seq=" .. tostring(triggerSequence) or "")
                .. detailSuffix
                .. suffix)
        end
    end
    return entry
end

function tasks.PrintDiagnostics(requestedCount)
    local campaign = EnsureCampaignDatabase()
    local diagnostics = campaign.recentDiagnostics
    if type(diagnostics) ~= "table" or table.getn(diagnostics) == 0 then
        PrintMessage("最近没有标定诊断记录。")
        return
    end
    local count = math.floor(tonumber(requestedCount) or 5)
    if count < 1 then
        count = 1
    elseif count > 10 then
        count = 10
    end
    local shown = 0
    local index = table.getn(diagnostics)
    while index >= 1 and shown < count do
        local entry = diagnostics[index]
        local details = entry.details or {}
        local context = ""
        if details.coverageDimension then
            context = context .. "，coverage=" .. tostring(details.coverageDimension)
                .. ":" .. tostring(details.coverageBefore)
                .. "→" .. tostring(details.coverageAfter)
        end
        if details.rageBefore ~= nil or details.rageAfter ~= nil then
            context = context .. "，rage=" .. tostring(details.rageBefore)
                .. "→" .. tostring(details.rageAfter)
        end
        if details.critical ~= nil then
            context = context .. "，critical=" .. tostring(details.critical)
        end
        PrintMessage("诊断 " .. tostring(shown + 1) .. "：task="
            .. tostring(entry.taskId) .. "，trial=" .. tostring(entry.trial)
            .. "，" .. tostring(entry.decision) .. "/" .. tostring(entry.code)
            .. "：" .. tostring(entry.text)
            .. (entry.triggerSequence and "，seq=" .. tostring(entry.triggerSequence) or "")
            .. ((tonumber(entry.repeatCount) or 1) > 1
                and "，重复×" .. tostring(entry.repeatCount) or "")
            .. context)
        shown = shown + 1
        index = index - 1
    end
end

local function StartTrial(restartedAfterReload, replacedTrialStartSequence)
    local restoredPhase12StrictAttempt = restartedAfterReload
        and tonumber(active.phase12StrictAttempt) or 0
    ResetTrialObservation()
    active.phase12StrictAttempt = restoredPhase12StrictAttempt or 0
    if active.task.completionKind == "execute_transition" then
        active.plannedRageThreshold = ExecuteRageThreshold(active.trial)
    else
        active.plannedRageThreshold = nil
    end
    local marker = logger.RecordMarker(
        "CALIBRATION_TRIAL_STARTED",
        MarkerDetails("trial_started", {
            telemetry = logger.GetTelemetryStatus(),
            restartedAfterReload = restartedAfterReload == true,
            replacedTrialStartSequence = replacedTrialStartSequence,
            phase12StrictAttempt = active.phase12StrictAttempt,
        })
    )
    active.trialStartSequence = marker.sequence
    SaveActiveCampaignProgress()
    PrintPrompt()
end

local function CompleteTrial(reason, triggerSequence, completionSource, trialIncomplete)
    if not active then
        return
    end
    if active.lastDiagnosticTrial ~= active.trial
        or active.lastDiagnosticDecision ~= "accepted" then
        tasks.RecordDiagnostic({
            decision = trialIncomplete == true and "incomplete" or "accepted",
            code = trialIncomplete == true and "trial_incomplete" or "trial_completed",
            text = reason,
            triggerSequence = triggerSequence,
            details = {
                completionSource = completionSource,
                progressChanged = trialIncomplete ~= true,
                actionSeen = active.actionSeen,
                serverGoSeen = active.serverGoSeen,
                resultSeen = active.resultSeen,
                resourceSeen = active.resourceSeen,
            },
            distinct = true,
            writeMarker = false,
            announce = true,
        })
    end
    -- Protect the active evidence before the completion marker itself needs a
    -- slot. The marker is intrinsically retained by the logger, and the second
    -- call below gives it the same explicit completed-trial retention label.
    logger.ProtectCompletedTrial(
        active.runID,
        active.trial,
        active.trialStartSequence
    )
    if trialIncomplete == true then
        active.phase12TaskIncomplete = true
    end
    local completionMarker = logger.RecordMarker(
        trialIncomplete == true and "CALIBRATION_TRIAL_INCOMPLETE"
            or "CALIBRATION_TRIAL_COMPLETED",
        MarkerDetails(trialIncomplete == true and "trial_incomplete"
            or "trial_completed", {
            reason = reason,
            triggerSequence = triggerSequence,
            trialStartSequence = active.trialStartSequence,
            completionSource = completionSource,
            trialIncomplete = trialIncomplete == true,
            damageAttempts = active.damageAttempts,
            actionAttempt = active.actionAttempt,
            actionStartSequence = active.actionStartSequence,
            actionSeen = active.actionSeen,
            phase12StageID = active.phase12StageID,
            phase12Substep = active.phase12Substep,
            phase12Coverage = active.phase12Coverage,
            phase12ObservedEventCount = active.phase12ObservedEventCount,
            phase12ObservedSwingCount = active.phase12ObservedSwingCount,
            phase12ObservedMainHandCount = active.phase12ObservedMainHandCount,
            phase12ObservedOffHandCount = active.phase12ObservedOffHandCount,
            phase12ObservedOutcomeCount = active.phase12ObservedOutcomeCount,
            phase12StrictAttempt = active.phase12StrictAttempt,
            phase12ActionMarkerSequence = active.phase12ActionMarkerSequence,
            phase12SecondActionMarkerSequence = active.phase12SecondActionMarkerSequence,
            phase12FirstTargetGUID = active.phase12FirstTargetGUID,
            phase12SecondTargetGUID = active.phase12SecondTargetGUID,
            phase12PrimaryCastSeen = active.phase12PrimaryCastSeen,
            phase12PrimaryCastSequence = active.phase12PrimaryCastSequence,
            phase12PrimaryCastTargetGUID = active.phase12PrimaryCastTargetGUID,
            phase12PrimaryQueueSeen = active.phase12PrimaryQueueSeen,
            phase12PrimaryQueueSequence = active.phase12PrimaryQueueSequence,
            phase12PrimaryQueuePoppedSeen = active.phase12PrimaryQueuePoppedSeen,
            phase12PrimaryQueuePoppedSequence = active.phase12PrimaryQueuePoppedSequence,
            phase12PrimaryServerGoSeen = active.phase12PrimaryServerGoSeen,
            phase12PrimaryServerGoSequence = active.phase12PrimaryServerGoSequence,
            phase12PrimaryTargetsHit = active.phase12PrimaryTargetsHit,
            phase12PrimaryTargetsMissed = active.phase12PrimaryTargetsMissed,
            phase12PrimaryResultSeen = active.phase12PrimaryResultSeen,
            phase12PrimaryResultSequence = active.phase12PrimaryResultSequence,
            phase12PrimaryResultTargetGUID = active.phase12PrimaryResultTargetGUID,
            phase12PrimaryFailureSeen = active.phase12PrimaryFailureSeen,
            phase12PrimaryFailureSequence = active.phase12PrimaryFailureSequence,
            phase12SecondCastSeen = active.phase12SecondCastSeen,
            phase12SecondCastSequence = active.phase12SecondCastSequence,
            phase12SecondQueueSeen = active.phase12SecondQueueSeen,
            phase12SecondQueueSequence = active.phase12SecondQueueSequence,
            phase12SecondQueuePoppedSeen = active.phase12SecondQueuePoppedSeen,
            phase12SecondQueuePoppedSequence = active.phase12SecondQueuePoppedSequence,
            phase12SecondServerGoSeen = active.phase12SecondServerGoSeen,
            phase12SecondServerGoSequence = active.phase12SecondServerGoSequence,
            phase12SecondResultSeen = active.phase12SecondResultSeen,
            phase12SecondResultSequence = active.phase12SecondResultSequence,
            phase12SecondResultTargetGUID = active.phase12SecondResultTargetGUID,
            phase12SecondFailureSeen = active.phase12SecondFailureSeen,
            phase12SecondFailureSequence = active.phase12SecondFailureSequence,
            queueSeen = active.queueSeen,
            queuePoppedSeen = active.queuePoppedSeen,
            queueEvidence = active.queueEvidence,
            serverGoSeen = active.serverGoSeen,
            resultSeen = active.resultSeen,
            resultEvent = active.resultEvent,
            resultSequence = active.resultSequence,
            resourceSeen = active.resourceSeen,
            resourceAfterResultSeen = active.resourceAfterResultSeen,
            resourceAfterServerGoSeen = active.resourceAfterServerGoSeen,
            resourceEvent = active.resourceEvent,
            resourceSequence = active.resourceSequence,
            preGoResourceSeen = active.preGoResourceSeen,
            preGoResourceEvent = active.preGoResourceEvent,
            preGoResourceSequence = active.preGoResourceSequence,
            preGoRageAfter = active.preGoRageAfter,
            rageBefore = active.rageBefore,
            rageAfter = active.rageAfter,
            rageAfterSource = active.rageAfterSource,
            rageDelta = active.rageBefore and active.rageAfter
                and active.rageAfter - active.rageBefore or nil,
            rageBeforeRaw = active.rageBeforeRaw,
            rageAfterRaw = active.rageAfterRaw,
            rageDeltaRaw = active.rageBeforeRaw and active.rageAfterRaw
                and active.rageAfterRaw - active.rageBeforeRaw or nil,
            maximumRageRaw = active.maximumRageRaw,
            rageRawScale = active.rageRawScale,
            rageBeforeRawTenths = active.rageBeforeRawTenths,
            rageAfterRawTenths = active.rageAfterRawTenths,
            rageDeltaRawTenths = active.rageBeforeRawTenths and active.rageAfterRawTenths
                and active.rageAfterRawTenths - active.rageBeforeRawTenths or nil,
            maximumRageRawTenths = active.maximumRageRawTenths,
            ravagerRank = active.ravagerRank,
            ravagerRankSource = active.ravagerRankSource,
            ravagerTalentName = active.ravagerTalentName,
            expectedRageCost = active.expectedRageCost,
            resourceSnapshotSeen = active.resourceSnapshotSeen,
            resourceSnapshotEvent = active.resourceSnapshotEvent,
            resourceSnapshotSequence = active.resourceSnapshotSequence,
            postGoRageSnapshotSequence = active.resourceSnapshotSeen
                and active.resourceSnapshotSequence or nil,
            resourceObservationSource = active.resourceAfterServerGoSeen
                and "resource_event"
                or (active.resourceSnapshotSeen and "state_snapshot" or nil),
            plannedRageThreshold = active.plannedRageThreshold,
            targetHealthBefore = active.targetHealthBefore,
            targetMaximumHealthBefore = active.targetMaximumHealthBefore,
            targetHealthPercent = active.targetHealthPercent,
            executePhase = active.executePhase,
            slamTrialMode = active.slamTrialMode,
            slamStartSeen = active.slamStartSeen,
            slamStartSequence = active.slamStartSequence,
            slamStartTime = active.slamStartTime,
            slamCastTimeMilliseconds = active.slamCastTimeMilliseconds,
            slamCastDurationMilliseconds = active.slamCastDurationMilliseconds,
            slamDelayedMilliseconds = active.slamDelayedMilliseconds,
            serverGoSequence = active.serverGoSequence,
            serverGoTime = active.serverGoTime,
            resultSpellID = active.resultSpellID,
            preCastMainHandRemaining = active.preCastMainHandRemaining,
            preCastMainHandSpeed = active.preCastMainHandSpeed,
            preCastGCD = active.preCastGCD,
            preCastMoving = active.preCastMoving,
            preCastFlurryActive = active.preCastFlurryActive,
            previousMainHandSequence = active.lastMainHandSequence,
            previousMainHandTime = active.lastMainHandTime,
            nextMainHandSeen = active.nextMainHandSeen,
            nextMainHandSequence = active.nextMainHandSequence,
            nextMainHandTime = active.nextMainHandTime,
            firstActionSequence = active.firstActionSequence,
            firstServerGoSequence = active.firstServerGoSequence,
            firstServerGoTime = active.firstServerGoTime,
            firstResultSequence = active.firstResultSequence,
            firstResultEvent = active.firstResultEvent,
            cooldownObservationSequence = active.cooldownObservationSequence,
            cooldownObservationEvent = active.cooldownObservationEvent,
            observedCooldownSeconds = active.observedCooldownSeconds,
            cooldownStartTime = active.cooldownStartTime,
            cooldownDurationSeconds = active.cooldownDurationSeconds,
            cooldownRemainingAtFirstGoSeconds = active.cooldownRemainingAtFirstGoSeconds,
            cooldownSpellbookIndex = active.cooldownSpellbookIndex,
            secondActionSequence = active.secondActionSequence,
            secondServerGoSequence = active.secondServerGoSequence,
            secondServerGoTime = active.secondServerGoTime,
            secondResultSequence = active.secondResultSequence,
            secondResultEvent = active.secondResultEvent,
            serverGoIntervalSeconds = active.firstServerGoTime and active.secondServerGoTime
                and active.secondServerGoTime - active.firstServerGoTime or nil,
            serverGoIntervalInterpretation = active.secondServerGoTime
                and "upper_bound_due_to_hardware_press" or nil,
            swingSequence = active.swingSequence,
            swingTime = active.swingTime,
            hand = active.hand,
            hitInfo = active.sampleHitInfo or active.hitInfo,
            damageAmount = active.damageAmount,
            rawTotalDamage = active.damageAmount,
            maximumRage = active.maximumRage,
            cappedObservation = active.cappedObservation,
            mainHandSpeed = active.sampleMainHandSpeed,
            mainHandBaseSpeed = active.sampleMainHandBaseSpeed,
            mainHandItemID = active.sampleMainHandItemID,
            mainHandItemLink = active.sampleMainHandItemLink,
            flurryActive = active.sampleFlurryActive,
            flurryStacks = active.sampleFlurryStacks,
            sampleQuota = active.sampleQuota,
            procSpellDamageSequence = active.phase7LastSpellDamageSequence,
            procSpellDamageID = active.phase7LastSpellDamageID,
            unexpectedEnergizeSequence = active.phase7LastUnexpectedEnergizeSequence,
            unexpectedEnergizeID = active.phase7LastUnexpectedEnergizeID,
            coverageCritical = active.phase8CoverageCounts
                and active.phase8CoverageCounts.critical
                or (active.phase7CoverageCounts
                    and active.phase7CoverageCounts.critical or nil),
            coverageNoncriticalFlurry = active.phase7CoverageCounts
                and active.phase7CoverageCounts.noncritical_flurry or nil,
            coverageNoncriticalNoFlurry = active.phase7CoverageCounts
                and active.phase7CoverageCounts.noncritical_no_flurry or nil,
            coverageNoncritical = active.phase8CoverageCounts
                and active.phase8CoverageCounts.noncritical or nil,
            attackPower = active.sampleAttackPower,
            targetArmor = active.sampleTargetArmor,
            targetGUID = active.sampleTargetGUID,
            damage = active.sampleDamage,
            stratum = active.stratum,
            baselineAttackPower = active.baselineAttackPower,
            buffedAttackPower = active.buffedAttackPower,
            observedAttackPowerDelta = active.baselineAttackPower
                and active.buffedAttackPower
                and active.buffedAttackPower - active.baselineAttackPower or nil,
            plannedSunderStacks = active.plannedSunderStacks,
            observedSunderStacks = active.observedSunderStacks,
            referenceAttackPower = active.referenceAttackPower,
            baselineTargetArmor = active.baselineTargetArmor,
            stratumTargetArmor = active.plannedSunderStacks ~= nil
                and active.armorBySunderStacks
                and active.armorBySunderStacks[tostring(active.plannedSunderStacks)] or nil,
            armorReductionFromBaseline = active.baselineTargetArmor
                and active.sampleTargetArmor
                and active.baselineTargetArmor - active.sampleTargetArmor or nil,
        })
    )
    completionMarker.marker.endSequence = completionMarker.sequence
    completionMarker.marker.gcdAtCompletion = completionMarker.state
        and completionMarker.state.gcd or nil
    completionMarker.marker.cooldownsAtCompletion = completionMarker.state
        and completionMarker.state.cooldowns or nil
    logger.ProtectCompletedTrial(
        active.runID,
        active.trial,
        active.trialStartSequence,
        completionMarker.sequence
    )
    PrintMessage("第 " .. tostring(active.trial)
        .. (trialIncomplete == true and " 轮有缺口：" or " 轮完成：") .. reason)

    if active.campaignRunID then
        local campaign = EnsureCampaignDatabase()
        campaign.lastCompletion = {
            taskId = active.task.id,
            taskRunId = active.runID,
            trial = active.trial,
            completionSequence = completionMarker.sequence,
            reason = reason,
            trialIncomplete = trialIncomplete == true,
            plannedRageThreshold = active.plannedRageThreshold,
            rageBefore = active.rageBefore,
            rageAfter = active.rageAfter,
            rageBeforeRaw = active.rageBeforeRaw,
            rageAfterRaw = active.rageAfterRaw,
            rageDeltaRaw = active.rageBeforeRaw and active.rageAfterRaw
                and active.rageAfterRaw - active.rageBeforeRaw or nil,
            rageRawScale = active.rageRawScale,
            rageBeforeRawTenths = active.rageBeforeRawTenths,
            rageAfterRawTenths = active.rageAfterRawTenths,
            rageDeltaRawTenths = active.rageBeforeRawTenths and active.rageAfterRawTenths
                and active.rageAfterRawTenths - active.rageBeforeRawTenths or nil,
            targetHealthPercent = active.targetHealthPercent,
            executePhase = active.executePhase,
            attackPower = active.sampleAttackPower,
            targetArmor = active.sampleTargetArmor,
            targetGUID = active.sampleTargetGUID,
            damage = active.sampleDamage,
            hitInfo = active.sampleHitInfo,
            mainHandSpeed = active.sampleMainHandSpeed,
            mainHandBaseSpeed = active.sampleMainHandBaseSpeed,
            mainHandItemID = active.sampleMainHandItemID,
            flurryActive = active.sampleFlurryActive,
            flurryStacks = active.sampleFlurryStacks,
            sampleQuota = active.sampleQuota,
            combatWarmupSatisfied = active.combatWarmupSatisfied,
            combatWarmupSequence = active.combatWarmupSequence,
            swingInCombat = active.swingInCombat,
            stratum = active.stratum,
            observedAttackPowerDelta = active.baselineAttackPower
                and active.buffedAttackPower
                and active.buffedAttackPower - active.baselineAttackPower or nil,
            plannedSunderStacks = active.plannedSunderStacks,
            observedSunderStacks = active.observedSunderStacks,
            referenceAttackPower = active.referenceAttackPower,
            baselineTargetArmor = active.baselineTargetArmor,
            stratumTargetArmor = active.plannedSunderStacks ~= nil
                and active.armorBySunderStacks
                and active.armorBySunderStacks[tostring(active.plannedSunderStacks)] or nil,
        }
    end

    if active.trial < active.requiredTrials then
        active.trial = active.trial + 1
        SaveActiveCampaignProgress()
        StartTrial()
        return
    end

    local taskWasIncomplete = active.phase12TaskIncomplete == true
        or completionSource == "environment_station_deferred"
    local taskCompletionMarker = logger.RecordMarker(
        taskWasIncomplete and "CALIBRATION_TASK_INCOMPLETE"
            or "CALIBRATION_TASK_COMPLETED",
        MarkerDetails(taskWasIncomplete and "collection_partial" or "completed", {
            taskStartSequence = active.taskStartSequence,
            completionSource = completionSource,
            taskIncomplete = taskWasIncomplete,
        })
    )
    taskCompletionMarker.marker.endSequence = taskCompletionMarker.sequence
    local completedID = active.task.id
    local orderIndex = active.orderIndex
    local campaignRunID = active.campaignRunID
    local campaignStep = active.campaignStep
    local campaignTaskCount = active.campaignTaskCount

    if campaignRunID then
        local campaign = EnsureCampaignDatabase()
        local campaignDefinition = tasks.CampaignDefinition(campaign.campaignId)
            or bloodthirstArmorCampaign
        if type(campaign.completedTaskIds) ~= "table" then
            campaign.completedTaskIds = {}
        end
        if type(campaign.incompleteTaskIds) ~= "table" then
            campaign.incompleteTaskIds = {}
        end
        campaign.processedTasks = campaignStep
        campaign.lastTaskTerminalSequence = taskCompletionMarker.sequence
        if taskWasIncomplete then
            campaign.collectionPartial = true
            campaign.collectionStatus = "collection_partial"
            campaign.incompleteTaskIds[campaignStep] = completedID
        else
            campaign.completedTaskIds[campaignStep] = completedID
            campaign.completedTasks = (tonumber(campaign.completedTasks) or 0) + 1
            campaign.lastTaskCompletionSequence = taskCompletionMarker.sequence
        end

        if campaignStep >= campaignTaskCount then
            local collectionPartial = campaign.collectionPartial == true
            local campaignCompletionMarker = logger.RecordMarker(
                collectionPartial and "CALIBRATION_CAMPAIGN_INCOMPLETE"
                    or "CALIBRATION_CAMPAIGN_COMPLETED",
                CampaignMarkerDetails(collectionPartial and "collection_partial"
                    or "completed", {
                    status = "awaiting_export_reload",
                    collectionStatus = collectionPartial and "collection_partial"
                        or "complete",
                    completedTasks = campaign.completedTasks,
                    processedTasks = campaign.processedTasks,
                    incompleteTaskIds = campaign.incompleteTaskIds,
                    taskCount = campaignTaskCount,
                    nextInstruction = "reload_once_for_automatic_import",
                    lastTaskTerminalSequence = taskCompletionMarker.sequence,
                })
            )
            campaign.status = "awaiting_export_reload"
            campaign.completionSequence = campaignCompletionMarker.sequence
            campaign.taskId = nil
            campaign.taskRunId = nil
            campaign.trial = nil
            campaign.requiredTrials = nil
            active = nil
            lastCompletedIndex = orderIndex
            logger.Stop()
            if collectionPartial then
                PrintMessage((campaignDefinition.baseCampaignId
                    and "Phase12 最小修复" or "Fury Phase12")
                    .. "采集已结束但存在明确缺口；没有把缺口标成完成。原主副手与姿态已经恢复。")
            else
                PrintMessage((campaignDefinition.baseCampaignId
                    and "Phase12 最小修复" or "Fury Phase12 单木桩可达标定")
                    .. "已完成，原主副手与姿态已经恢复。")
            end
            PrintMessage("现在只输入一次 /reload；Windows 后台会自动导入和解码，无需回报完成文字。")
            ShowExportGuide()
            return
        end

        active = nil
        lastCompletedIndex = orderIndex
        campaign.stepIndex = campaignStep + 1
        campaign.taskId = campaignDefinition.taskIDs[campaign.stepIndex]
        campaign.taskRunId = nil
        campaign.trial = 1
        campaign.requiredTrials = taskCatalog[campaign.taskId].requiredTrials
        PrintMessage((taskWasIncomplete and "任务采集结束但有缺口：" or "任务完成：")
            .. completedID .. "；自动进入下一任务。")
        StartCampaignStep(campaign.stepIndex)
        return
    end

    active = nil
    lastCompletedIndex = orderIndex
    PrintMessage((taskWasIncomplete and "任务采集结束但有缺口：" or "任务完成：")
        .. completedID .. "。Logger 保持开启；可输入 /boccal next。")
end

local function RawMessageHasCrit(record, requireBloodthirst)
    if type(record.rawMessage) ~= "string" then
        return false
    end
    local lowered = string.lower(record.rawMessage)
    local critical = string.find(lowered, "crit", 1, true)
        or string.find(record.rawMessage, "致命一击", 1, true)
        or string.find(record.rawMessage, "暴击", 1, true)
    if not critical then
        return false
    end
    if not requireBloodthirst then
        return true
    end
    return string.find(lowered, "bloodthirst", 1, true)
        or string.find(record.rawMessage, "嗜血", 1, true)
end

local function PlayerRageFromRecord(eventName, record)
    if eventName ~= "UNIT_RAGE" and eventName ~= "UNIT_RAGE_GUID" then
        return nil
    end
    local unit = record.unit or record.arg1
    local playerGUID = record.state and record.state.playerGUID or nil
    if eventName == "UNIT_RAGE_GUID" then
        if record.unitIsPlayer ~= true then
            return nil
        end
    elseif unit ~= "player" and (not playerGUID or unit ~= playerGUID) then
        return nil
    end
    return record.state and tonumber(record.state.rage) or nil
end

local function Phase3WaitMessage(text)
    local now = GetTime()
    if not active.lastPhase3PromptAt or now - active.lastPhase3PromptAt >= 2 then
        active.lastPhase3PromptAt = now
        PrintMessage(text)
    end
    guideAction:SetText(text .. "；继续反复按同一个 BoC标定 宏键。")
end

function tasks.SetPhase12BridgeGuide(text, actionText)
    local now = GetTime()
    if not active.lastPhase3PromptAt or now - active.lastPhase3PromptAt >= 2 then
        active.lastPhase3PromptAt = now
        PrintMessage(text)
    end
    guideAction:SetText(actionText or text)
end

function tasks.FinishPhase12BridgeAtAttemptLimit()
    if not active or not IsPhase12BridgeKind(active.task.completionKind)
        or active.phase12BridgeAttemptLimitCompleted then
        return false
    end
    local config = TwoHandWhiteRageConfig(active.task.completionKind)
    local quota = config and config.samplesPerQuota or phase12SamplesPerQuota
    local counts = active.phase9CoverageCounts or NewPhase9CoverageCounts()
    local coverageComplete = (tonumber(counts.sunder0Critical) or 0) >= quota
        and (tonumber(counts.sunder0Ordinary) or 0) >= quota
        and (tonumber(counts.sunder5Critical) or 0) >= quota
        and (tonumber(counts.sunder5Ordinary) or 0) >= quota
    if coverageComplete then
        -- Coverage is persisted before CompleteTrial.  If a UI reload or a
        -- runtime error lands in that narrow gap, reconcile the already-full
        -- grid instead of rejecting every later swing as quota_full forever.
        if active.whiteSamplePending == true
            or active.phase12BridgeAcceptancePending == true then
            return false
        end
        active.phase12Coverage = "complete"
        active.trial = active.requiredTrials
        CompleteTrial(
            "桥接白字四格配额已完整；恢复时补齐任务终态",
            nil,
            "phase12_coverage_reconciled"
        )
        return true
    end
    local maximumAttempts = tonumber(active.task.maximumAttempts) or 120
    if (tonumber(active.phase12ObservedSwings) or 0) < maximumAttempts then
        return false
    end
    active.phase12BridgeAttemptLimitCompleted = true
    active.phase12BridgePassiveEnabled = false
    active.whiteSamplingArmed = false
    logger.RecordMarker(
        "CALIBRATION_COVERAGE_PARTIAL",
        MarkerDetails("phase12_bridge_maximum_attempts_reached", {
            maximumAttempts = maximumAttempts,
            observedSwings = active.phase12ObservedSwings,
            coverage = counts,
        })
    )
    active.phase12Coverage = "coverage_partial"
    active.trial = active.requiredTrials
    CompleteTrial(
        "桥接白字达到固定" .. tostring(maximumAttempts)
            .. "次有效候选主手观察上限，缺格记为 coverage_partial",
        nil,
        "phase12_fixed_attempt_limit"
    )
    return true
end

function tasks.ResumePhase12BridgeAfterRejectedSample(reason)
    if not active or not IsPhase12BridgeKind(active.task.completionKind) then
        return false
    end
    if tasks.FinishPhase12BridgeAtAttemptLimit() then
        return true
    end
    tasks.TryArmPhase12BridgePassive(reason)
    return false
end

function tasks.RelockPhase12BridgeArmorBetweenSamples(
    targetGUID, targetArmor, sunderStacks, attackPower, reason
)
    if not active or not IsPhase12BridgeKind(active.task.completionKind)
        or active.whiteSamplingArmed == true
        or active.whiteSamplePending == true
        or active.phase12BridgeAcceptancePending == true
        or active.phase12BridgeAcceptanceFinalizing == true
        or targetGUID == nil or targetGUID ~= active.referenceTargetGUID
        or targetArmor == nil
        or tonumber(sunderStacks) ~= tonumber(active.plannedSunderStacks)
        or attackPower == nil or attackPower ~= active.referenceAttackPower
        or active.phase12BridgeProcAuraActive == true
        or active.phase12BridgeCrusaderAuraActive == true then
        return false
    end

    local config = TwoHandWhiteRageConfig(active.task.completionKind)
    local itemID, _, baseSpeed = CurrentMainHandIdentity()
    if not config or itemID == nil or itemID ~= active.referenceMainHandItemID
        or baseSpeed == nil or math.abs(baseSpeed - config.baseSpeed) > 0.01
        or RefreshFlurryState() then
        return false
    end
    if type(active.armorBySunderStacks) ~= "table" then
        return false
    end

    local stratumKey = tostring(active.plannedSunderStacks)
    local previousArmor = active.armorBySunderStacks[stratumKey]
    if previousArmor == nil then
        return false
    end
    if previousArmor == targetArmor then
        return true
    end

    active.armorBySunderStacks[stratumKey] = targetArmor
    if tonumber(active.plannedSunderStacks) == 0 then
        active.baselineTargetArmor = targetArmor
        active.referenceTargetArmor = targetArmor
    end
    logger.RecordMarker(
        "CALIBRATION_ARMOR_STRATUM_RELOCKED",
        MarkerDetails("phase12_bridge_armor_stratum_relocked", {
            reason = reason,
            targetGUID = targetGUID,
            previousTargetArmor = previousArmor,
            targetArmor = targetArmor,
            observedSunderStacks = sunderStacks,
            plannedSunderStacks = active.plannedSunderStacks,
            attackPower = attackPower,
            mainHandItemID = itemID,
            mainHandBaseSpeed = baseSpeed,
            betweenSamples = true,
        })
    )
    SaveActiveCampaignProgress()
    PrintMessage(
        "检测到同一破甲层数的护甲变化：" .. tostring(previousArmor)
            .. "→" .. tostring(targetArmor)
            .. "；Phase12 已在样本间自动重锁，单次白字到怒气更新期间仍要求护甲稳定。"
    )
    return true
end

function tasks.Phase12BridgeBuffTexture(spellID)
    local numericSpellID = tonumber(spellID)
    if numericSpellID == 20007 then
        return "Interface\\Icons\\Spell_Holy_BlessingOfStrength"
    elseif numericSpellID == 21153 then
        return "Interface\\Icons\\Spell_Shadow_CurseOfSargeras"
    elseif numericSpellID == 12966 or numericSpellID == 12967
        or numericSpellID == 12968 or numericSpellID == 12969
        or numericSpellID == 12970 then
        return "Interface\\Icons\\Ability_GhoulFrenzy"
    end
    return nil
end

function tasks.Phase12BridgeVerifiedBuffSlots(spellID, wantedTexture, eventRecord)
    if type(UnitBuff) ~= "function" then
        return nil, nil, nil, nil
    end
    local key = tostring(spellID)
    local luaSlot = eventRecord and tonumber(eventRecord.auraLuaSlot) or nil
    local cancelSlot = eventRecord and tonumber(eventRecord.auraSlot) or nil
    if type(active.phase12BridgeBuffSlots) ~= "table" then
        active.phase12BridgeBuffSlots = {}
    end
    local saved = active.phase12BridgeBuffSlots[key]
    if not luaSlot and type(saved) == "table" then
        luaSlot = tonumber(saved.luaSlot)
        cancelSlot = tonumber(saved.cancelSlot)
    end

    local function VerifySlot(candidateLuaSlot, candidateCancelSlot)
        if not candidateLuaSlot then
            return nil, nil, nil, nil
        end
        local texture, _, _, observedSpellID = UnitBuff("player", candidateLuaSlot)
        local textureMatches = wantedTexture and type(texture) == "string"
            and string.find(texture, wantedTexture, 1, true) ~= nil
        if tonumber(observedSpellID) ~= tonumber(spellID) and not textureMatches then
            return nil, nil, nil, nil
        end
        return candidateLuaSlot, candidateCancelSlot or candidateLuaSlot,
            texture, tonumber(observedSpellID)
    end

    local verifiedLuaSlot, verifiedCancelSlot, verifiedTexture, verifiedSpellID =
        VerifySlot(luaSlot, cancelSlot)
    if not verifiedLuaSlot then
        local visible, _, _, scannedLuaSlot, scannedTexture, scannedSpellID =
            VisibleKnownProcAura(spellID, wantedTexture, true)
        if visible then
            verifiedLuaSlot = scannedLuaSlot
            verifiedCancelSlot = scannedLuaSlot
            verifiedTexture = scannedTexture
            verifiedSpellID = scannedSpellID
        end
    end
    if verifiedLuaSlot then
        active.phase12BridgeBuffSlots[key] = {
            luaSlot = verifiedLuaSlot,
            cancelSlot = verifiedCancelSlot,
        }
    end
    return verifiedLuaSlot, verifiedCancelSlot, verifiedTexture, verifiedSpellID
end

function tasks.RequestPhase12BridgeBuffCancel(
    buffName, spellID, source, hardwareTriggered, eventRecord, wantedTexture
)
    if not active then
        return false, false
    end
    wantedTexture = wantedTexture or tasks.Phase12BridgeBuffTexture(spellID)
    if type(active.phase12BridgeBuffCancelLastAt) ~= "table" then
        active.phase12BridgeBuffCancelLastAt = {}
    end
    local key = tostring(spellID)
    local now = GetTime()
    local previous = tonumber(active.phase12BridgeBuffCancelLastAt[key])
    if not hardwareTriggered and previous and now - previous < 0.2 then
        local stillVisible = VisibleKnownProcAura(spellID, wantedTexture, true)
        return true, not stillVisible
    end
    active.phase12BridgeBuffCancelLastAt[key] = now
    local luaSlot, cancelSlot, verifiedTexture, verifiedSpellID =
        tasks.Phase12BridgeVerifiedBuffSlots(spellID, wantedTexture, eventRecord)
    local directAttempted = false
    local directReturnedWithoutError = false
    local directError = nil
    if cancelSlot and type(CancelPlayerBuff) == "function" then
        directAttempted = true
        directReturnedWithoutError, directError = pcall(CancelPlayerBuff, cancelSlot)
    end
    local stillVisibleAfterDirect = VisibleKnownProcAura(spellID, wantedTexture, true)
    local nameFallbackAttempted = false
    local nameFallbackReturnedWithoutError = false
    local nameFallbackError = nil
    if stillVisibleAfterDirect and type(Cat2) == "table"
        and type(Cat2.CancelBuffByName) == "function" then
        nameFallbackAttempted = true
        nameFallbackReturnedWithoutError, nameFallbackError =
            pcall(Cat2.CancelBuffByName, buffName)
    end
    local stillVisible = VisibleKnownProcAura(spellID, wantedTexture, true)
    local requestIssued = directAttempted or nameFallbackAttempted
    local cancellationConfirmed = not stillVisible
    if cancellationConfirmed and type(active.phase12BridgeBuffSlots) == "table" then
        active.phase12BridgeBuffSlots[key] = nil
    end
    logger.RecordMarker(
        "CALIBRATION_BUFF_CANCEL_REQUESTED",
        MarkerDetails("phase12_bridge_impact_buff_cancel_requested", {
            reason = source,
            buffName = buffName,
            buffSpellID = spellID,
            hardwareTriggered = hardwareTriggered == true,
            actionRequestPath = directAttempted and "CancelPlayerBuff"
                or (nameFallbackAttempted and "Cat2.CancelBuffByName" or nil),
            verifiedAuraLuaSlot = luaSlot,
            cancelAuraSlot = cancelSlot,
            verifiedAuraTexture = verifiedTexture,
            verifiedAuraSpellID = verifiedSpellID,
            directCancelAttempted = directAttempted,
            directCancelReturnedWithoutError = directReturnedWithoutError,
            directCancelError = directError and tostring(directError) or nil,
            nameFallbackAttempted = nameFallbackAttempted,
            nameFallbackReturnedWithoutError = nameFallbackReturnedWithoutError,
            nameFallbackError = nameFallbackError and tostring(nameFallbackError) or nil,
            cancelRequestIssued = requestIssued,
            cancellationConfirmedByLiveScan = cancellationConfirmed,
            plannedSunderStacks = active.plannedSunderStacks,
            rage = tonumber(UnitMana("player")),
        })
    )
    return requestIssued, cancellationConfirmed
end

function tasks.Phase12BridgePlayerAuraVisible(spellID, texture)
    return VisibleKnownProcAura(spellID, texture, true)
end

function tasks.Phase12BridgeFlurryVisible()
    return RefreshFlurryState()
end

function tasks.Phase12BridgeSunderRemaining()
    if not active or tonumber(active.plannedSunderStacks) ~= 5 then
        return nil
    end
    -- Cat2 starts its local 30-second timer when the cast is submitted, even
    -- when the server later reports miss/dodge/parry.  An explicitly failed
    -- refresh must therefore outrank Cat2's optimistic timer.
    if active.phase12BridgeSunderRefreshRetryDue == true then
        return 0
    end
    local catRemaining = nil
    if type(Cat2) == "table"
        and type(Cat2.GetSunderArmorRemaining) == "function" then
        local succeeded, remaining = pcall(Cat2.GetSunderArmorRemaining)
        if succeeded and tonumber(remaining) then
            catRemaining = math.max(0, tonumber(remaining))
            if catRemaining > 0 then
                return catRemaining
            end
        end
    end
    local confirmedAt = tonumber(active.phase12BridgeSunderConfirmedAt)
    if confirmedAt then
        return math.max(0, 30 - (GetTime() - confirmedAt))
    end
    -- A UI reload clears Cat2's local Sunder timer while the target can still
    -- visibly have five stacks.  Zero from that empty timer is "unknown", not
    -- proof that the debuff has expired; the live stack count remains the
    -- authority and the per-swing context gate will reject a real expiry.
    return nil
end

function tasks.Phase12BridgeMaximumRage()
    if type(UnitManaMax) == "function" then
        local maximumRage = tonumber(UnitManaMax("player"))
        if maximumRage and maximumRage > 0 then
            return maximumRage
        end
    end
    return 100
end

function tasks.Phase12BridgeRageIsCapped(rage)
    local observedRage = tonumber(rage)
    return observedRage ~= nil
        and observedRage >= tasks.Phase12BridgeMaximumRage()
end

function tasks.CancelPhase12BridgeImpactBuffsFromHardware(reason)
    if not active or not IsPhase12BridgeKind(active.task.completionKind) then
        return false
    end
    local config = TwoHandWhiteRageConfig(active.task.completionKind)
    local flurryVisible = RefreshFlurryState()
    local crusaderVisible = VisibleKnownProcAura(
        20007, tasks.Phase12BridgeBuffTexture(20007), true
    )
    local procVisible = VisibleKnownProcAura(
        config and config.knownProcAuraSpellID,
        config and config.knownProcAuraTexture,
        true
    )
    if not crusaderVisible then
        active.phase12BridgeCrusaderAuraActive = false
        active.phase12BridgeCrusaderCancelPending = false
    end
    local hasCrusader = crusaderVisible
    local hasKnownProc = procVisible or active.phase12BridgeProcAuraActive == true
    if not flurryVisible and not hasCrusader and not hasKnownProc then
        return false
    end
    active.whiteSamplingArmed = false
    if flurryVisible then
        tasks.RequestPhase12BridgeBuffCancel(
            "乱舞", 12970, reason, true, nil,
            tasks.Phase12BridgeBuffTexture(12970)
        )
        active.phase12BridgeFlurryCancelPending = true
    end
    if hasCrusader then
        tasks.RequestPhase12BridgeBuffCancel(
            "神圣力量", 20007, reason, true, nil,
            tasks.Phase12BridgeBuffTexture(20007)
        )
        active.phase12BridgeCrusaderCancelPending = true
    end
    if hasKnownProc then
        tasks.RequestPhase12BridgeBuffCancel(
            "削骨之刃", 21153, reason, true, nil,
            tasks.Phase12BridgeBuffTexture(21153)
        )
        active.phase12BridgeProcCancelPending = true
    end
    if hasKnownProc then
        active.phase12BridgeWaitReason = "known_proc_21153"
    elseif hasCrusader then
        active.phase12BridgeWaitReason = "transient_buff_20007"
    else
        active.phase12BridgeWaitReason = "flurry"
    end
    SaveActiveCampaignProgress()
    tasks.SetPhase12BridgeGuide(
        "已用本次按键取消影响白字标定的状态；没有降怒、排队 next-swing 或施放攻击技能。",
        "等待乱舞/神圣力量/削骨之刃移除；随后自动恢复，或再按一次重试取消。"
    )
    return true
end

function tasks.TryArmPhase12BridgePassive(reason, allowPreCombat, rageOverride)
    if not active or not IsPhase12BridgeKind(active.task.completionKind)
        or active.phase12BridgePassiveEnabled ~= true then
        return false
    end
    if tasks.FinishPhase12BridgeAtAttemptLimit() then
        return true
    end
    if active.whiteSamplingArmed then
        return true
    end
    if active.whiteSamplePending or active.whiteDrainPending
        or active.phase12BridgeSunderRefreshPending then
        return false
    end
    if tonumber(active.phase12BridgePassiveStratum)
        ~= tonumber(active.plannedSunderStacks) then
        active.phase12BridgeWaitReason = "stratum_setup"
        return false
    end

    local config = TwoHandWhiteRageConfig(active.task.completionKind)
    local procVisible, procStacks, procScanSource = VisibleKnownProcAura(
        config and config.knownProcAuraSpellID,
        config and config.knownProcAuraTexture,
        true
    )
    local procScanTime = GetTime()
    local procAuraDuration = config and tonumber(config.knownProcAuraDuration) or 10
    if procVisible then
        active.phase12BridgeProcAuraActive = true
        active.phase12BridgeProcAuraStacks = procStacks
        active.phase12BridgeProcScanSource = procScanSource
        active.phase12BridgeProcRemovalObserved = false
        if not active.phase12BridgeProcAuraNotBefore then
            active.phase12BridgeProcAuraNotBefore = procScanTime + procAuraDuration
        end
    elseif active.phase12BridgeProcAuraActive
        and (active.phase12BridgeProcRemovalObserved
            or (active.phase12BridgeProcAuraNotBefore
                and procScanTime >= active.phase12BridgeProcAuraNotBefore)) then
        local clearSource = active.phase12BridgeProcRemovalObserved
            and "explicit_removal_scan" or "duration_scan"
        active.phase12BridgeProcAuraActive = false
        active.phase12BridgeProcAuraStacks = 0
        active.phase12BridgeProcAuraNotBefore = nil
        active.phase12BridgeProcRemovalObserved = true
        if active.phase12BridgeWaitReason == "known_proc_21153" then
            active.phase12BridgeWaitReason = nil
        end
        logger.RecordMarker(
            "CALIBRATION_BRIDGE_PROC_AURA_STATE",
            MarkerDetails("phase12_bridge_proc_aura_removed", {
                procAuraSpellID = config and config.knownProcAuraSpellID,
                procAuraActive = false,
                source = clearSource,
                sourceEvent = clearSource,
                scanSource = procScanSource,
            })
        )
        SaveActiveCampaignProgress()
    end
    if active.phase12BridgeProcAuraActive then
        active.phase12BridgeWaitReason = "known_proc_21153"
        tasks.SetPhase12BridgeGuide(
            "削骨之刃 21153 特效仍在，整个持续期不收样本；插件已尝试自动取消。",
            "若特效仍显示，按一次 BoC标定 重试取消；该键不会施放攻击技能。"
        )
        return false
    end
    active.phase12BridgeProcCancelPending = false

    local crusaderVisible = VisibleKnownProcAura(
        20007, tasks.Phase12BridgeBuffTexture(20007), true
    )
    if crusaderVisible then
        active.phase12BridgeCrusaderAuraActive = true
    else
        active.phase12BridgeCrusaderAuraActive = false
        active.phase12BridgeCrusaderCancelPending = false
    end
    if active.phase12BridgeCrusaderAuraActive then
        active.phase12BridgeWaitReason = "transient_buff_20007"
        tasks.SetPhase12BridgeGuide(
            "检测到神圣力量 20007，AP 已偏离锁定值；插件已尝试自动取消。",
            "若神圣力量仍显示，按一次 BoC标定 重试取消；不会施放攻击技能。"
        )
        return false
    end

    if RefreshFlurryState() then
        active.phase12BridgeWaitReason = "flurry"
        tasks.SetPhase12BridgeGuide(
            "暴击样本已保留；插件已尝试自动取消乱舞，移除前暂停采样。",
            "若乱舞仍显示，按一次 BoC标定 重试取消；该键不会降怒或施放攻击技能。"
        )
        return false
    end
    active.phase12BridgeFlurryCancelPending = false

    local rage = tonumber(rageOverride) or tonumber(UnitMana("player")) or 0
    if active.phase12BridgeAutoAttackPausedForDrain == true then
        active.whiteSamplingArmed = false
        active.phase12BridgeNeedsDrain = rage > whiteRageSafeThreshold
        if active.phase12BridgeNeedsDrain then
            active.phase12BridgeWaitReason = "battle_shout_drain"
            tasks.SetPhase12BridgeGuide(
                "自动攻击保持暂停，当前怒气=" .. tostring(rage)
                    .. "；满怒恢复期要继续降到 "
                    .. tostring(whiteRageSafeThreshold) .. " 或以下。",
                "继续按 BoC标定消耗怒气；达到安全头寸后只恢复一次自动攻击。"
            )
        else
            active.phase12BridgeWaitReason = "auto_attack_resume_after_drain"
            tasks.SetPhase12BridgeGuide(
                "当前怒气=" .. tostring(rage)
                    .. "，已达到恢复阈值 "
                    .. tostring(whiteRageSafeThreshold)
                    .. "；自动攻击仍保持暂停。",
                "按一次 BoC标定恢复自动攻击，并在同一次按键中开启白字采样。"
            )
        end
        return false
    end
    if active.phase12BridgeNeedsDrain == true
        and rage > whiteRageSafeThreshold then
        active.whiteSamplingArmed = false
        active.phase12BridgeWaitReason = tonumber(active.plannedSunderStacks) == 5
            and "battle_shout_drain" or "rage_drain"
        return false
    end
    if tonumber(active.plannedSunderStacks) == 5 then
        local liveSunderStacks = CurrentTargetSunderStacks()
        local sunderRemaining = tasks.Phase12BridgeSunderRemaining()
        if liveSunderStacks == 5 and sunderRemaining ~= nil
            and sunderRemaining <= 5 then
            active.phase12BridgeNeedsDrain = tasks.Phase12BridgeRageIsCapped(rage)
            active.phase12BridgeWaitReason = "sunder_refresh"
            SaveActiveCampaignProgress()
            tasks.SetPhase12BridgeGuide(
                "五层破甲仅剩 " .. tostring(math.floor(sunderRemaining or 0))
                    .. " 秒；下一次按键用破甲攻击刷新，并同时消耗 10 怒气。",
                "按一次 BoC标定 刷新五层破甲；该次不会排队顺劈，随后自动复核并恢复白字采样。"
            )
            return false
        end
    end
    if tasks.Phase12BridgeRageIsCapped(rage) then
        local desiredDrainReason = tonumber(active.plannedSunderStacks) == 5
            and "battle_shout_drain" or "rage_drain"
        local shouldPromptDrain = active.phase12BridgeNeedsDrain ~= true
            or active.phase12BridgeWaitReason ~= desiredDrainReason
        active.phase12BridgeNeedsDrain = true
        active.phase12BridgeWaitReason = desiredDrainReason
        if shouldPromptDrain then
            SaveActiveCampaignProgress()
            if tonumber(active.plannedSunderStacks) == 5 then
                tasks.SetPhase12BridgeGuide(
                    "当前已满怒；这时白字回怒会被截断，不能作为公式样本。",
                    "按 BoC标定 用战斗怒吼安全降到 "
                        .. tostring(whiteRageSafeThreshold)
                        .. " 或以下；随后自动恢复白字采样。"
                )
            else
                tasks.SetPhase12BridgeGuide(
                    "当前已满怒；这时白字回怒会被截断，不能作为公式样本。",
                    "继续按 BoC标定 降到 "
                        .. tostring(whiteRageSafeThreshold)
                        .. " 或以下；随后自动恢复白字采样。"
                )
            end
        end
        return false
    end

    local playerInCombat = type(UnitAffectingCombat) == "function"
        and UnitAffectingCombat("player") and true or false
    local preCombatArmAllowed = allowPreCombat == true
        and active.combatWarmupSatisfied == true
        and active.attackRequested == true
    local combatGateReady = playerInCombat or preCombatArmAllowed
    local targetGUID, targetArmor = CurrentTargetIdentityAndArmor()
    local sunderStacks = CurrentTargetSunderStacks()
    local attackPower = CurrentPlayerAttackPower()
    local itemID, _, baseSpeed = CurrentMainHandIdentity()
    local expectedArmor = active.armorBySunderStacks
        and active.armorBySunderStacks[tostring(active.plannedSunderStacks)] or nil
    local environmentIdentityValid = combatGateReady
        and targetGUID ~= nil and targetGUID == active.referenceTargetGUID
        and sunderStacks == active.plannedSunderStacks
        and attackPower ~= nil and attackPower == active.referenceAttackPower
        and itemID ~= nil and itemID == active.referenceMainHandItemID
        and baseSpeed ~= nil and config
        and math.abs(baseSpeed - config.baseSpeed) <= 0.01
    if environmentIdentityValid and targetArmor ~= nil and expectedArmor ~= nil
        and targetArmor ~= expectedArmor
        and tasks.RelockPhase12BridgeArmorBetweenSamples(
            targetGUID, targetArmor, sunderStacks, attackPower,
            reason or "passive_rearm"
        ) then
        expectedArmor = targetArmor
    end
    local environmentValid = environmentIdentityValid
        and targetArmor ~= nil and expectedArmor ~= nil and targetArmor == expectedArmor
    if not environmentValid then
        active.phase12BridgeWaitReason = "environment_setup"
        tasks.SetPhase12BridgeGuide(
            "白字采样环境已变化；下一次按 BoC标定 会重新核对武器、目标、AP和破甲档。",
            "按一次 BoC标定 重建当前白字采样环境。"
        )
        return false
    end

    local mainHandSpeed = nil
    if type(UnitAttackSpeed) == "function" then
        mainHandSpeed = UnitAttackSpeed("player")
    end
    active.whiteArmMainHandSpeed = tonumber(mainHandSpeed)
    active.whiteArmFlurryActive = false
    active.whiteArmFlurryStacks = CurrentFlurryStacks()
    active.phase7LastSpellDamageSequence = nil
    active.phase7LastSpellDamageTime = nil
    active.phase7LastSpellDamageID = nil
    active.phase7LastUnexpectedEnergizeSequence = nil
    active.phase7LastUnexpectedEnergizeTime = nil
    active.phase7LastUnexpectedEnergizeID = nil
    active.phase12BridgeNeedsDrain = false
    active.phase12BridgeWaitReason = nil
    active.whiteSamplingArmed = true
    logger.RecordMarker(
        "CALIBRATION_BRIDGE_PASSIVE_ARMED",
        MarkerDetails("phase12_bridge_passive_armed", {
            reason = reason,
            plannedSunderStacks = active.plannedSunderStacks,
            rage = rage,
            mainHandSpeed = active.whiteArmMainHandSpeed,
            procAuraActive = false,
            passiveCollection = true,
            playerInCombat = playerInCombat,
            preCombatArmAllowed = preCombatArmAllowed,
        })
    )
    SaveActiveCampaignProgress()
    tasks.SetPhase12BridgeGuide(
        "白字采样已自动开启：当前 " .. tostring(active.plannedSunderStacks)
            .. " 层破甲、怒气=" .. tostring(rage) .. "。",
        "保持自动攻击，插件会连续等待普通/暴击并自动记录；现在无需按宏。"
    )
    return true
end

function tasks.ExpirePhase12BridgeSunderRefreshIfTimedOut(
    source, triggerRecord, rageOverride
)
    if not active or not IsPhase12BridgeKind(active.task.completionKind)
        or active.phase12BridgeSunderRefreshPending ~= true then
        return false
    end
    local serverGoAt = tonumber(active.phase12BridgeSunderRefreshServerGoAt)
    local startedAt = serverGoAt
        or tonumber(active.phase12BridgeSunderRefreshRequestAt)
    if not startedAt then
        return false
    end
    local timeoutSeconds = serverGoAt
        and tasks.phase12SunderResourceTimeoutSeconds
        or tasks.phase12SunderRequestTimeoutSeconds
    local elapsed = GetTime() - startedAt
    if elapsed <= timeoutSeconds then
        return false
    end
    local rage = tonumber(rageOverride) or tonumber(UnitMana("player")) or 0
    logger.RecordMarker(
        "CALIBRATION_SUNDER_REFRESH_INCOMPLETE",
        MarkerDetails("phase12_bridge_sunder_refresh_typed_resource_timeout", {
            reason = "typed_resource_timeout",
            source = source,
            triggerSequence = triggerRecord and triggerRecord.sequence or nil,
            actionStartSequence = active.phase12BridgeSunderRefreshRequestSequence,
            serverGoSequence = active.phase12BridgeSunderRefreshServerGoSequence,
            elapsedSeconds = elapsed,
            timeoutSeconds = timeoutSeconds,
            rageBefore = active.phase12BridgeSunderRefreshRageBefore,
            rageAfter = rage,
            plannedSunderStacks = active.plannedSunderStacks,
            pausedForDrain =
                active.phase12BridgeAutoAttackPausedForDrain == true,
        })
    )
    active.phase12BridgeSunderRefreshPending = false
    active.phase12BridgeSunderRefreshRequestSequence = nil
    active.phase12BridgeSunderRefreshServerGoSequence = nil
    active.phase12BridgeSunderRefreshRequestAt = nil
    active.phase12BridgeSunderRefreshServerGoAt = nil
    active.phase12BridgeSunderRefreshRageBefore = nil
    active.phase12BridgeSunderRefreshRetryDue = serverGoAt == nil
    if active.phase12BridgeAutoAttackPausedForDrain == true then
        active.phase12BridgeNeedsDrain = rage > whiteRageSafeThreshold
        active.phase12BridgeWaitReason = active.phase12BridgeNeedsDrain
            and "battle_shout_drain" or "auto_attack_resume_after_drain"
    else
        active.phase12BridgeNeedsDrain = false
        active.phase12BridgeWaitReason = "sunder_refresh"
    end
    SaveActiveCampaignProgress()
    tasks.SetPhase12BridgeGuide(
        "破甲事务在 " .. tostring(timeoutSeconds)
            .. " 秒内没有收到完整 GO→怒气链；这次已丢弃，不会把后续自然掉怒误算成破甲。",
        "继续按 BoC标定；系统会按当前怒气重新决定降怒、刷新破甲或恢复采样。"
    )
    return true
end

function tasks.ObservePhase12BridgeSunderRefresh(eventName, record)
    if not active or not IsPhase12BridgeKind(active.task.completionKind) then
        return false
    end
    local spellID = tonumber(record.spellID)
    if spellID == 11597 and eventName == "SPELL_GO_SELF" then
        local targetsHit = tonumber(record.targetsHit)
        local targetsMissed = tonumber(record.targetsMissed)
        if not targetsHit or targetsHit > 0 then
            active.phase12BridgeSunderConfirmedAt = GetTime()
        elseif targetsMissed and targetsMissed > 0 then
            active.phase12BridgeSunderConfirmedAt = nil
        end
    end
    if not active.phase12BridgeSunderRefreshPending then
        return false
    end
    if tasks.ExpirePhase12BridgeSunderRefreshIfTimedOut(
        "observed_event", record
    ) then
        return true
    end
    if spellID == 11597
        and (eventName == "SPELL_FAILED_SELF"
            or (eventName == "SPELL_CAST_EVENT" and record.castSucceeded == false)) then
        active.phase12BridgeSunderRefreshPending = false
        active.phase12BridgeSunderRefreshRequestSequence = nil
        active.phase12BridgeSunderRefreshServerGoSequence = nil
        active.phase12BridgeSunderRefreshRequestAt = nil
        active.phase12BridgeSunderRefreshServerGoAt = nil
        active.phase12BridgeSunderRefreshRageBefore = nil
        active.phase12BridgeSunderRefreshRetryDue = true
        active.phase12BridgeWaitReason = "sunder_refresh"
        SaveActiveCampaignProgress()
        tasks.SetPhase12BridgeGuide(
            "五层破甲刷新被拒绝；本次没有开启白字采样。",
            "按一次 BoC标定 重试破甲刷新；成功并完成怒气更新后自动继续。"
        )
        return true
    end
    if spellID == 11597 and eventName == "SPELL_GO_SELF" then
        local targetsHit = tonumber(record.targetsHit)
        local targetsMissed = tonumber(record.targetsMissed)
        if targetsHit and targetsHit <= 0 and targetsMissed and targetsMissed > 0 then
            active.phase12BridgeSunderRefreshPending = false
            active.phase12BridgeSunderRefreshRequestSequence = nil
            active.phase12BridgeSunderRefreshServerGoSequence = nil
            active.phase12BridgeSunderRefreshRequestAt = nil
            active.phase12BridgeSunderRefreshServerGoAt = nil
            active.phase12BridgeSunderRefreshRageBefore = nil
            active.phase12BridgeSunderRefreshRetryDue = true
            active.phase12BridgeWaitReason = "sunder_refresh"
            SaveActiveCampaignProgress()
            tasks.SetPhase12BridgeGuide(
                "破甲刷新未命中；该次不会污染下一白字。",
                "按一次 BoC标定 重试破甲刷新。"
            )
        else
            active.phase12BridgeSunderRefreshRetryDue = false
            active.phase12BridgeSunderRefreshServerGoSequence = record.sequence
            active.phase12BridgeSunderRefreshServerGoAt = GetTime()
        end
        return true
    end
    if eventName ~= "UNIT_RAGE" and eventName ~= "UNIT_RAGE_GUID" then
        return false
    end
    local rage = PlayerRageFromRecord(eventName, record)
    if rage == nil or not active.phase12BridgeSunderRefreshServerGoSequence
        or (tonumber(record.sequence) or 0)
            <= (tonumber(active.phase12BridgeSunderRefreshServerGoSequence) or 0) then
        return false
    end
    local rageBefore = tonumber(active.phase12BridgeSunderRefreshRageBefore)
    if active.phase12BridgeAutoAttackPausedForDrain == true
        and rageBefore ~= nil and rage >= rageBefore then
        -- A real trace showed Sunder restarting auto attack and a white-rage
        -- update winning this observer race (47 -> 55).  That is not a
        -- completed drain: discard the transaction and let the next hardware
        -- press verify/stop the live Attack action before retrying.
        logger.RecordMarker(
            "CALIBRATION_SUNDER_REFRESH_INTERFERED",
            MarkerDetails("phase12_bridge_sunder_refresh_interfered", {
                reason = "white_rage_interleaved_with_sunder",
                actionStartSequence = active.phase12BridgeSunderRefreshRequestSequence,
                serverGoSequence = active.phase12BridgeSunderRefreshServerGoSequence,
                resourceSequence = record.sequence,
                rageBefore = rageBefore,
                rageAfter = rage,
                plannedSunderStacks = active.plannedSunderStacks,
                pausedForDrain = true,
            })
        )
        active.phase12BridgeSunderRefreshPending = false
        active.phase12BridgeSunderRefreshRequestSequence = nil
        active.phase12BridgeSunderRefreshServerGoSequence = nil
        active.phase12BridgeSunderRefreshRequestAt = nil
        active.phase12BridgeSunderRefreshServerGoAt = nil
        active.phase12BridgeSunderRefreshRageBefore = nil
        active.phase12BridgeNeedsDrain = true
        active.phase12BridgeWaitReason = "battle_shout_drain"
        SaveActiveCampaignProgress()
        tasks.SetPhase12BridgeGuide(
            "检测到破甲期间夹入白字回怒（" .. tostring(rageBefore)
                .. "→" .. tostring(rage) .. "）；这次不算降怒完成。",
            "继续按 BoC标定：下一键会按动作栏真实状态重新停攻，再重试破甲。"
        )
        return true
    end
    local rageDrop = rageBefore and rageBefore - rage or nil
    if rageDrop == nil
        or rageDrop < tasks.phase12SunderMinimumObservedRageDrop then
        logger.RecordMarker(
            "CALIBRATION_SUNDER_REFRESH_RESOURCE_IGNORED",
            MarkerDetails("phase12_bridge_sunder_refresh_resource_too_small", {
                reason = "rage_drop_below_sunder_cost",
                actionStartSequence = active.phase12BridgeSunderRefreshRequestSequence,
                serverGoSequence = active.phase12BridgeSunderRefreshServerGoSequence,
                resourceSequence = record.sequence,
                rageBefore = rageBefore,
                rageAfter = rage,
                rageDrop = rageDrop,
                minimumObservedRageDrop =
                    tasks.phase12SunderMinimumObservedRageDrop,
                plannedSunderStacks = active.plannedSunderStacks,
            })
        )
        return true
    end
    logger.RecordMarker(
        "CALIBRATION_SUNDER_REFRESH_COMPLETED",
        MarkerDetails("phase12_bridge_sunder_refresh_completed", {
            actionStartSequence = active.phase12BridgeSunderRefreshRequestSequence,
            serverGoSequence = active.phase12BridgeSunderRefreshServerGoSequence,
            resourceSequence = record.sequence,
            rageBefore = active.phase12BridgeSunderRefreshRageBefore,
            rageAfter = rage,
            plannedSunderStacks = active.plannedSunderStacks,
            sunderRemaining = tasks.Phase12BridgeSunderRemaining(),
        })
    )
    active.phase12BridgeSunderRefreshPending = false
    active.phase12BridgeSunderRefreshRequestSequence = nil
    active.phase12BridgeSunderRefreshServerGoSequence = nil
    active.phase12BridgeSunderRefreshRequestAt = nil
    active.phase12BridgeSunderRefreshServerGoAt = nil
    active.phase12BridgeSunderRefreshRageBefore = nil
    active.phase12BridgeSunderRefreshRetryDue = false
    active.phase12BridgeNeedsDrain =
        active.phase12BridgeAutoAttackPausedForDrain == true
        and rage > whiteRageSafeThreshold
    if active.phase12BridgeNeedsDrain then
        active.phase12BridgeWaitReason = "battle_shout_drain"
    elseif active.phase12BridgeAutoAttackPausedForDrain == true then
        active.phase12BridgeWaitReason = "auto_attack_resume_after_drain"
    else
        active.phase12BridgeWaitReason = nil
    end
    SaveActiveCampaignProgress()
    tasks.TryArmPhase12BridgePassive(
        "sunder_refresh_completed",
        active.phase12BridgeAutoAttackPausedForDrain ~= true
    )
    if active and IsPhase12BridgeKind(active.task.completionKind)
        and active.phase12BridgeAutoAttackPausedForDrain == true
        and rage <= whiteRageSafeThreshold then
        tasks.SetPhase12BridgeGuide(
            "破甲刷新事务已完成：当前怒气=" .. tostring(rage)
                .. "，自动攻击仍保持暂停，避免下一刀抢先回怒。",
            "再按一次 BoC标定；该键会恢复自动攻击并在同一次按键中开启白字采样。"
        )
    end
    return true
end

local function Phase4WaitMessage(text)
    local now = GetTime()
    if not active.lastPhase4PromptAt or now - active.lastPhase4PromptAt >= 2 then
        active.lastPhase4PromptAt = now
        PrintMessage(text)
    end
    guideAction:SetText(text .. "；继续反复按同一个 BoC标定 宏键。")
end

local function Phase5WaitMessage(text)
    local now = GetTime()
    if not active.lastPhase5PromptAt or now - active.lastPhase5PromptAt >= 2 then
        active.lastPhase5PromptAt = now
        PrintMessage(text)
    end
    guideAction:SetText(text .. "；继续反复按同一个 BoC标定 宏键。")
end

local function ResetBloodthirstArmorAttemptForRetry()
    active.actionSeen = false
    active.actionStartSequence = nil
    active.actionSeenAt = nil
    active.serverGoSeen = false
    active.serverGoSequence = nil
    active.resultSeen = false
    active.resultEvent = nil
    active.resultSequence = nil
    active.requestedAttackPower = nil
    active.requestedTargetArmor = nil
    active.requestedTargetGUID = nil
    active.sampleAttackPower = nil
    active.sampleTargetArmor = nil
    active.sampleTargetGUID = nil
    active.sampleDamage = nil
    active.sampleHitInfo = nil
    active.observedSunderStacks = nil
end

local function RejectBloodthirstArmorSample(reason, eventName, record, sample)
    tasks.RecordDiagnostic({
        decision = "rejected",
        code = reason,
        eventName = eventName,
        record = record,
        details = {
            damageAmount = sample and sample.damage or nil,
            hitInfo = sample and sample.hitInfo or nil,
            attackPower = sample and sample.attackPower or nil,
            targetArmor = sample and sample.targetArmor or nil,
            observedSunderStacks = sample and sample.sunderStacks or nil,
            plannedSunderStacks = active.plannedSunderStacks,
        },
        distinct = true,
        writeMarker = false,
        announce = true,
    })
    logger.RecordMarker(
        "CALIBRATION_SAMPLE_REJECTED",
        MarkerDetails("bloodthirst_armor_sample_rejected", {
            reason = reason,
            resultEvent = eventName,
            triggerSequence = record and record.sequence or nil,
            attackPower = sample and sample.attackPower or nil,
            targetArmor = sample and sample.targetArmor or nil,
            targetGUID = sample and sample.targetGUID or nil,
            currentTargetGUID = sample and sample.currentTargetGUID or nil,
            damage = sample and sample.damage or nil,
            hitInfo = sample and sample.hitInfo or nil,
            observedSunderStacks = sample and sample.sunderStacks or nil,
            plannedSunderStacks = active.plannedSunderStacks,
            expectedAttackPower = active.referenceAttackPower,
            expectedTargetArmor = active.armorBySunderStacks
                and active.armorBySunderStacks[tostring(active.plannedSunderStacks)] or nil,
            baselineTargetArmor = active.baselineTargetArmor,
            referenceTargetGUID = active.referenceTargetGUID,
        })
    )
    ResetBloodthirstArmorAttemptForRetry()
    Phase5WaitMessage("本次嗜血不计样本：" .. reason)
end

local function ObserveBloodthirstArmorStrataDamage(eventName, record)
    if eventName == "SPELL_CAST_EVENT" and MatchesSpell(active.task, record.spellID) then
        if record.castSucceeded == true and not active.actionSeen then
            BeginTypedActionAttempt(record)
        elseif record.castSucceeded ~= true and active.requestedAttackPower ~= nil then
            RejectBloodthirstArmorSample("client_cast_rejected", eventName, record, {
                attackPower = active.requestedAttackPower,
                targetArmor = active.requestedTargetArmor,
                targetGUID = active.requestedTargetGUID,
                sunderStacks = active.plannedSunderStacks,
            })
        end
        return
    end

    if eventName == "SPELL_FAILED_SELF" and MatchesSpell(active.task, record.spellID) then
        if active.requestedAttackPower ~= nil or active.actionSeen then
            RejectBloodthirstArmorSample("server_cast_failed", eventName, record, {
                attackPower = active.requestedAttackPower,
                targetArmor = active.requestedTargetArmor,
                targetGUID = active.requestedTargetGUID,
                sunderStacks = active.plannedSunderStacks,
            })
        end
        return
    end

    if eventName == "SPELL_GO_SELF" and MatchesSpell(active.task, record.spellID)
        and active.actionSeen
        and record.sequence > (active.actionStartSequence or 0) then
        active.serverGoSeen = true
        active.serverGoSequence = record.sequence
        return
    end

    if (eventName ~= "SPELL_DAMAGE_EVENT_SELF" and eventName ~= "SPELL_MISS_SELF")
        or not MatchesSpell(active.task, record.spellID)
        or not active.actionSeen
        or record.sequence <= (active.actionStartSequence or 0) then
        return
    end

    active.damageAttempts = active.damageAttempts + 1
    active.resultSeen = true
    active.resultEvent = eventName
    active.resultSequence = record.sequence

    local currentTargetGUID, targetArmor = CurrentTargetIdentityAndArmor()
    local sunderStacks = CurrentTargetSunderStacks()
    local attackPower = record.state and record.state.attackPower
        and tonumber(record.state.attackPower.effective) or CurrentPlayerAttackPower()
    local targetGUID = record.targetGUID
    local damage = tonumber(record.amount)
    local hitInfo = tonumber(record.hitInfo)
    local sample = {
        attackPower = attackPower,
        targetArmor = targetArmor,
        targetGUID = targetGUID,
        currentTargetGUID = currentTargetGUID,
        damage = damage,
        hitInfo = hitInfo,
        sunderStacks = sunderStacks,
    }
    local expectedTargetArmor = active.armorBySunderStacks
        and active.armorBySunderStacks[tostring(active.plannedSunderStacks)] or nil

    if not active.serverGoSeen then
        RejectBloodthirstArmorSample("missing_server_go", eventName, record, sample)
    elseif not targetGUID or targetGUID ~= active.referenceTargetGUID
        or currentTargetGUID ~= active.referenceTargetGUID then
        RejectBloodthirstArmorSample("target_changed", eventName, record, sample)
    elseif sunderStacks ~= active.plannedSunderStacks then
        RejectBloodthirstArmorSample("sunder_stack_changed", eventName, record, sample)
    elseif targetArmor == nil or expectedTargetArmor == nil
        or targetArmor ~= expectedTargetArmor then
        RejectBloodthirstArmorSample("target_armor_changed", eventName, record, sample)
    elseif attackPower == nil or active.referenceAttackPower == nil
        or attackPower ~= active.referenceAttackPower then
        RejectBloodthirstArmorSample("attack_power_changed", eventName, record, sample)
    elseif eventName == "SPELL_MISS_SELF" then
        RejectBloodthirstArmorSample("miss_not_counted", eventName, record, sample)
    elseif hitInfo == 2 then
        RejectBloodthirstArmorSample("critical_hit_not_counted", eventName, record, sample)
    elseif hitInfo ~= 0 or damage == nil or damage <= 0 then
        RejectBloodthirstArmorSample("non_normal_hit_not_counted", eventName, record, sample)
    else
        active.sampleAttackPower = attackPower
        active.sampleTargetArmor = targetArmor
        active.sampleTargetGUID = targetGUID
        active.sampleDamage = damage
        active.sampleHitInfo = hitInfo
        active.observedSunderStacks = sunderStacks
        active.hitInfo = hitInfo
        active.damageAmount = damage
        logger.RecordMarker(
            "CALIBRATION_SAMPLE_ACCEPTED",
            MarkerDetails("bloodthirst_armor_sample_accepted", {
                attackPower = attackPower,
                targetArmor = targetArmor,
                targetGUID = targetGUID,
                damage = damage,
                hitInfo = hitInfo,
                stratum = active.stratum,
                plannedSunderStacks = active.plannedSunderStacks,
                observedSunderStacks = sunderStacks,
                baselineTargetArmor = active.baselineTargetArmor,
                stratumTargetArmor = expectedTargetArmor,
                armorReductionFromBaseline = active.baselineTargetArmor - targetArmor,
            })
        )
        CompleteTrial(
            "记录 " .. tostring(active.stratum)
                .. " 普通嗜血 damage=" .. tostring(damage)
                .. "，armor=" .. tostring(targetArmor),
            record.sequence,
            "automatic_typed_event"
        )
    end
end

local function ResetBloodthirstAPAttemptForRetry()
    active.actionSeen = false
    active.actionStartSequence = nil
    active.actionSeenAt = nil
    active.serverGoSeen = false
    active.serverGoSequence = nil
    active.resultSeen = false
    active.resultEvent = nil
    active.resultSequence = nil
    active.requestedAttackPower = nil
    active.requestedTargetArmor = nil
    active.requestedTargetGUID = nil
    active.sampleAttackPower = nil
    active.sampleTargetArmor = nil
    active.sampleTargetGUID = nil
    active.sampleDamage = nil
    active.sampleHitInfo = nil
end

local function RejectBloodthirstAPSample(reason, eventName, record, sample)
    tasks.RecordDiagnostic({
        decision = "rejected",
        code = reason,
        eventName = eventName,
        record = record,
        details = {
            damageAmount = sample and sample.damage or nil,
            hitInfo = sample and sample.hitInfo or nil,
            attackPower = sample and sample.attackPower or nil,
            targetArmor = sample and sample.targetArmor or nil,
        },
        distinct = true,
        writeMarker = false,
        announce = true,
    })
    logger.RecordMarker(
        "CALIBRATION_SAMPLE_REJECTED",
        MarkerDetails("bloodthirst_ap_sample_rejected", {
            reason = reason,
            resultEvent = eventName,
            triggerSequence = record and record.sequence or nil,
            attackPower = sample and sample.attackPower or nil,
            targetArmor = sample and sample.targetArmor or nil,
            targetGUID = sample and sample.targetGUID or nil,
            currentTargetGUID = sample and sample.currentTargetGUID or nil,
            damage = sample and sample.damage or nil,
            hitInfo = sample and sample.hitInfo or nil,
            missInfo = record and record.missInfo or nil,
            stratum = active.stratum,
            expectedAttackPower = active.stratum == "battle_shout_observed_delta"
                and active.buffedAttackPower or active.baselineAttackPower,
            observedAttackPowerDelta = active.baselineAttackPower
                and active.buffedAttackPower
                and active.buffedAttackPower - active.baselineAttackPower or nil,
            referenceTargetArmor = active.referenceTargetArmor,
            referenceTargetGUID = active.referenceTargetGUID,
        })
    )
    ResetBloodthirstAPAttemptForRetry()
    Phase4WaitMessage("本次嗜血不计样本：" .. reason)
end

local function ObserveBloodthirstAPStrataDamage(eventName, record)
    if eventName == "SPELL_CAST_EVENT" and MatchesSpell(active.task, record.spellID) then
        if record.castSucceeded == true and not active.actionSeen then
            BeginTypedActionAttempt(record)
        elseif record.castSucceeded ~= true and active.requestedAttackPower ~= nil then
            RejectBloodthirstAPSample("client_cast_rejected", eventName, record, {
                attackPower = active.requestedAttackPower,
                targetArmor = active.requestedTargetArmor,
                targetGUID = active.requestedTargetGUID,
            })
        end
        return
    end

    if eventName == "SPELL_FAILED_SELF" and MatchesSpell(active.task, record.spellID) then
        if active.requestedAttackPower ~= nil or active.actionSeen then
            RejectBloodthirstAPSample("server_cast_failed", eventName, record, {
                attackPower = active.requestedAttackPower,
                targetArmor = active.requestedTargetArmor,
                targetGUID = active.requestedTargetGUID,
            })
        end
        return
    end

    if eventName == "SPELL_GO_SELF" and MatchesSpell(active.task, record.spellID)
        and active.actionSeen
        and record.sequence > (active.actionStartSequence or 0) then
        active.serverGoSeen = true
        active.serverGoSequence = record.sequence
        return
    end

    if (eventName ~= "SPELL_DAMAGE_EVENT_SELF" and eventName ~= "SPELL_MISS_SELF")
        or not MatchesSpell(active.task, record.spellID)
        or not active.actionSeen
        or record.sequence <= (active.actionStartSequence or 0) then
        return
    end

    active.damageAttempts = active.damageAttempts + 1
    active.resultSeen = true
    active.resultEvent = eventName
    active.resultSequence = record.sequence

    local currentTargetGUID, targetArmor = CurrentTargetIdentityAndArmor()
    local attackPower = record.state and record.state.attackPower
        and tonumber(record.state.attackPower.effective) or CurrentPlayerAttackPower()
    local targetGUID = record.targetGUID
    local damage = tonumber(record.amount)
    local hitInfo = tonumber(record.hitInfo)
    local sample = {
        attackPower = attackPower,
        targetArmor = targetArmor,
        targetGUID = targetGUID,
        currentTargetGUID = currentTargetGUID,
        damage = damage,
        hitInfo = hitInfo,
    }
    local expectedAttackPower = active.stratum == "battle_shout_observed_delta"
        and active.buffedAttackPower or active.baselineAttackPower

    if not active.serverGoSeen then
        RejectBloodthirstAPSample("missing_server_go", eventName, record, sample)
    elseif not targetGUID or targetGUID ~= active.referenceTargetGUID
        or currentTargetGUID ~= active.referenceTargetGUID then
        RejectBloodthirstAPSample("target_changed", eventName, record, sample)
    elseif targetArmor == nil or targetArmor ~= active.referenceTargetArmor then
        RejectBloodthirstAPSample("target_armor_changed", eventName, record, sample)
    elseif attackPower == nil or expectedAttackPower == nil
        or attackPower ~= expectedAttackPower then
        RejectBloodthirstAPSample("attack_power_changed", eventName, record, sample)
    elseif eventName == "SPELL_MISS_SELF" then
        RejectBloodthirstAPSample("miss_not_counted", eventName, record, sample)
    elseif hitInfo == 2 then
        RejectBloodthirstAPSample("critical_hit_not_counted", eventName, record, sample)
    elseif hitInfo ~= 0 or damage == nil or damage <= 0 then
        RejectBloodthirstAPSample("non_normal_hit_not_counted", eventName, record, sample)
    else
        active.sampleAttackPower = attackPower
        active.sampleTargetArmor = targetArmor
        active.sampleTargetGUID = targetGUID
        active.sampleDamage = damage
        active.sampleHitInfo = hitInfo
        active.hitInfo = hitInfo
        active.damageAmount = damage
        logger.RecordMarker(
            "CALIBRATION_SAMPLE_ACCEPTED",
            MarkerDetails("bloodthirst_ap_sample_accepted", {
                attackPower = attackPower,
                targetArmor = targetArmor,
                targetGUID = targetGUID,
                damage = damage,
                hitInfo = hitInfo,
                stratum = active.stratum,
                observedAttackPowerDelta = active.baselineAttackPower
                    and active.buffedAttackPower
                    and active.buffedAttackPower - active.baselineAttackPower or nil,
            })
        )
        CompleteTrial(
            "记录 " .. tostring(active.stratum)
                .. " 普通嗜血 damage=" .. tostring(damage)
                .. "，AP=" .. tostring(attackPower),
            record.sequence,
            "automatic_typed_event"
        )
    end
end

local function ObservePlayerRage(eventName, record)
    if not active.actionSeen
        or record.sequence <= (active.actionStartSequence or 0) then
        return false
    end
    local observedRage = PlayerRageFromRecord(eventName, record)
    if observedRage == nil then
        return false
    end
    if active.task.completionKind == "slam_timing_transition"
        and not active.serverGoSequence then
        -- Some clients surface the power update before SPELL_GO_SELF. Keep it
        -- for order diagnostics, but do not present it as post-GO rage proof.
        active.preGoResourceSeen = true
        active.preGoResourceEvent = eventName
        active.preGoResourceSequence = record.sequence
        active.preGoRageAfter = observedRage
        return true
    end
    active.resourceSeen = true
    active.resourceEvent = eventName
    active.resourceSequence = record.sequence
    active.rageAfter = observedRage
    active.rageAfterSource = eventName
    if active.resultSequence and record.sequence > active.resultSequence then
        active.resourceAfterResultSeen = true
    end
    if active.serverGoSequence and record.sequence > active.serverGoSequence then
        active.resourceAfterServerGoSeen = true
    end
    return true
end

local function MaybeCompleteBloodthirstTransition(record)
    if active.actionSeen and active.serverGoSeen and active.resultSeen and active.resourceSeen then
        CompleteTrial(
            "观察到嗜血 client cast、server GO、结果事件与怒气更新",
            record.sequence,
            "automatic_typed_event"
        )
        return true
    end
    return false
end

local function ObserveBloodthirstTransition(eventName, record)
    if eventName == "AUTO_ATTACK_SELF" and not active.actionSeen then
        local mainHandRemaining = record.state
            and tonumber(record.state.cat2MainHandRemaining) or nil
        if mainHandRemaining == nil or mainHandRemaining <= 0.15 then
            active.readyAfterSwing = true
            active.readyAfterSwingAt = record.time or GetTime()
            PrintMessage("已看到主手白字；现在再按一次 BoC标定 宏键施放嗜血。")
            PrintPrompt()
        end
    elseif eventName == "SPELL_CAST_EVENT" and MatchesSpell(active.task, record.spellID) then
        if record.castSucceeded == true then
            BeginTypedActionAttempt(record)
        end
        MaybeCompleteBloodthirstTransition(record)
    elseif eventName == "SPELL_FAILED_SELF" and MatchesSpell(active.task, record.spellID) then
        tasks.RecordDiagnostic({
            decision = "rejected",
            code = "server_cast_failed",
            eventName = eventName,
            record = record,
            details = { spellID = record.spellID, spellResult = record.spellResult },
            distinct = true,
            writeMarker = true,
            announce = true,
        })
        ResetHeroicStrikeAttemptForRetry()
        active.readyAfterSwing = false
        active.readyAfterSwingAt = nil
        PrintPrompt()
    elseif eventName == "SPELL_GO_SELF" and MatchesSpell(active.task, record.spellID) then
        active.serverGoSeen = true
        MaybeCompleteBloodthirstTransition(record)
    elseif (eventName == "SPELL_DAMAGE_EVENT_SELF" or eventName == "SPELL_MISS_SELF")
        and MatchesSpell(active.task, record.spellID) then
        active.resultSeen = true
        active.resultEvent = eventName
        active.resultSequence = record.sequence
        MaybeCompleteBloodthirstTransition(record)
    elseif ObservePlayerRage(eventName, record) then
        MaybeCompleteBloodthirstTransition(record)
    elseif not logger.typedCalibrationSupported
        and eventName == "UNIT_CASTEVENT"
        and record.castKind == "CAST"
        and MatchesSpell(active.task, record.spellID) then
        CompleteTrial("降级：仅观察到 UNIT_CASTEVENT CAST", record.sequence, "automatic_fallback_event")
    end
end

local function MaybeCompleteExecuteTransition(record)
    local missNeedsRefund = active.resultEvent == "SPELL_MISS_SELF"
        and not active.resourceAfterResultSeen
    if active.actionSeen and active.serverGoSeen and active.resultSeen
        and active.resourceSeen and not missNeedsRefund then
        local reason = "观察到斩杀 client cast、server GO、结果事件与怒气更新"
        if active.resultEvent == "SPELL_MISS_SELF" then
            reason = reason .. "（包含 miss 后返怒）"
        end
        CompleteTrial(reason, record.sequence, "automatic_typed_event")
        return true
    end
    return false
end

local function ObserveExecuteTransition(eventName, record)
    if eventName == "SPELL_CAST_EVENT" and MatchesSpell(active.task, record.spellID) then
        if record.castSucceeded == true and not active.actionSeen then
            BeginTypedActionAttempt(record)
        end
        MaybeCompleteExecuteTransition(record)
    elseif eventName == "SPELL_FAILED_SELF" and MatchesSpell(active.task, record.spellID) then
        tasks.RecordDiagnostic({
            decision = "rejected",
            code = "server_cast_failed",
            eventName = eventName,
            record = record,
            details = { spellID = record.spellID, spellResult = record.spellResult },
            distinct = true,
            writeMarker = true,
            announce = true,
        })
        ResetHeroicStrikeAttemptForRetry()
        PrintPrompt()
    elseif eventName == "SPELL_GO_SELF" and MatchesSpell(active.task, record.spellID) then
        active.serverGoSeen = true
        MaybeCompleteExecuteTransition(record)
    elseif (eventName == "SPELL_DAMAGE_EVENT_SELF" or eventName == "SPELL_MISS_SELF")
        and MatchesSpell(active.task, record.spellID) then
        active.resultSeen = true
        active.resultEvent = eventName
        active.resultSequence = record.sequence
        MaybeCompleteExecuteTransition(record)
    elseif ObservePlayerRage(eventName, record) then
        MaybeCompleteExecuteTransition(record)
    elseif not logger.typedCalibrationSupported
        and eventName == "UNIT_CASTEVENT"
        and record.castKind == "CAST"
        and MatchesSpell(active.task, record.spellID) then
        CompleteTrial("降级：仅观察到斩杀 UNIT_CASTEVENT CAST", record.sequence, "automatic_fallback_event")
    end
end

local function MaybeCompleteHeroicStrike(record)
    if active.actionSeen and active.queueSeen and active.serverGoSeen
        and active.resultSeen and active.resourceSeen then
        CompleteTrial(
            "观察到 HS client on-swing 接受、server GO、结果事件与怒气更新",
            record.sequence,
            "automatic_typed_event"
        )
        return true
    end
    return false
end

local function ObserveHeroicStrike(eventName, record)
    if eventName == "SPELL_CAST_EVENT" and MatchesSpell(active.task, record.spellID) then
        if record.castSucceeded == true then
            if not active.actionSeen then
                -- Nampower's normal on-swing path emits a successful cast with
                -- CastType.ON_SWING (2), but no SPELL_QUEUE_EVENT(0). Preserve
                -- a queue event if the buffered path happened to arrive first.
                BeginTypedActionAttempt(record, true)
            end
            if tonumber(record.castType) == 2 then
                active.queueSeen = true
                active.queueEvidence = "spell_cast_event_on_swing"
            end
        end
        MaybeCompleteHeroicStrike(record)
    elseif eventName == "SPELL_QUEUE_EVENT" and MatchesSpell(active.task, record.spellID) then
        if record.queueEventCode == 0 then
            active.queueSeen = true
            active.queueEvidence = "nampower_on_swing_buffer"
        elseif record.queueEventCode == 1 then
            active.queuePoppedSeen = true
        end
        MaybeCompleteHeroicStrike(record)
    elseif eventName == "SPELL_FAILED_SELF" and MatchesSpell(active.task, record.spellID) then
        tasks.RecordDiagnostic({
            decision = "rejected",
            code = "server_cast_failed",
            eventName = eventName,
            record = record,
            details = { spellID = record.spellID, spellResult = record.spellResult },
            distinct = true,
            writeMarker = true,
            announce = true,
        })
        ResetHeroicStrikeAttemptForRetry()
        PrintMessage(
            "本次英勇打击被服务器拒绝（结果码 "
            .. tostring(record.spellResult or "未知")
            .. "）；继续按同一个宏键重试。"
        )
        PrintPrompt()
    elseif eventName == "SPELL_GO_SELF" and MatchesSpell(active.task, record.spellID) then
        active.serverGoSeen = true
        MaybeCompleteHeroicStrike(record)
    elseif (eventName == "SPELL_DAMAGE_EVENT_SELF" or eventName == "SPELL_MISS_SELF")
        and MatchesSpell(active.task, record.spellID) then
        active.resultSeen = true
        active.resultEvent = eventName
        active.resultSequence = record.sequence
        MaybeCompleteHeroicStrike(record)
    elseif ObservePlayerRage(eventName, record) then
        MaybeCompleteHeroicStrike(record)
    end
end

local function ObserveBloodthirstCrit(eventName, record)
    if eventName == "SPELL_CAST_EVENT" and MatchesSpell(active.task, record.spellID) then
        if record.castSucceeded == true then
            BeginTypedActionAttempt(record)
        end
    elseif eventName == "SPELL_DAMAGE_EVENT_SELF" and MatchesSpell(active.task, record.spellID) then
        active.damageAttempts = active.damageAttempts + 1
        if tonumber(record.hitInfo) == 2 then
            CompleteTrial(
                "第 " .. tostring(active.damageAttempts) .. " 次嗜血伤害为暴击",
                record.sequence,
                "automatic_typed_event"
            )
        else
            tasks.RecordDiagnostic({
                decision = "rejected",
                code = "noncritical_result",
                text = "本次嗜血有伤害但不是暴击，因此暴击任务不推进",
                eventName = eventName,
                record = record,
                details = {
                    damageAttempts = active.damageAttempts,
                    damageAmount = record.amount,
                    hitInfo = record.hitInfo,
                },
                distinct = true,
                writeMarker = true,
                announce = true,
            })
            if Remainder(active.damageAttempts, 5) == 0 then
                PrintMessage("已观察 " .. tostring(active.damageAttempts) .. " 次嗜血伤害，尚未暴击。")
            end
            active.actionSeen = false
        end
    elseif eventName == "SPELL_MISS_SELF" and MatchesSpell(active.task, record.spellID) then
        tasks.RecordDiagnostic({
            decision = "rejected",
            code = "miss_not_counted",
            text = "本次嗜血未命中，因此暴击任务不推进",
            eventName = eventName,
            record = record,
            details = { damageAttempts = active.damageAttempts, missInfo = record.missInfo },
            distinct = true,
            writeMarker = true,
            announce = true,
        })
        active.actionSeen = false
        PrintMessage("本次嗜血未命中；冷却结束后继续按同一个宏键。")
    elseif eventName == "SPELL_FAILED_SELF" and MatchesSpell(active.task, record.spellID) then
        tasks.RecordDiagnostic({
            decision = "rejected",
            code = "server_cast_failed",
            eventName = eventName,
            record = record,
            details = { spellID = record.spellID, spellResult = record.spellResult },
            distinct = true,
            writeMarker = true,
            announce = true,
        })
        active.actionSeen = false
    elseif not logger.typedCalibrationSupported
        and eventName == "RAW_COMBATLOG"
        and RawMessageHasCrit(record, true) then
        CompleteTrial("降级：战斗文本检测到嗜血暴击", record.sequence, "automatic_fallback_text")
    end
end

local function ResetSlamAttemptForRetry()
    active.actionSeen = false
    active.serverGoSeen = false
    active.serverGoSequence = nil
    active.serverGoTime = nil
    active.resultSeen = false
    active.resultEvent = nil
    active.resultSequence = nil
    active.resultSpellID = nil
    active.resourceSeen = false
    active.resourceAfterResultSeen = false
    active.resourceAfterServerGoSeen = false
    active.resourceEvent = nil
    active.resourceSequence = nil
    active.preGoResourceSeen = false
    active.preGoResourceEvent = nil
    active.preGoResourceSequence = nil
    active.preGoRageAfter = nil
    active.rageBefore = nil
    active.rageAfter = nil
    active.rageAfterSource = nil
    active.resourceSnapshotSeen = false
    active.resourceSnapshotEvent = nil
    active.resourceSnapshotSequence = nil
    active.actionStartSequence = nil
    active.actionSeenAt = nil
    active.lastSlamPendingPromptAt = nil
    active.preCastMainHandRemaining = nil
    active.preCastMainHandSpeed = nil
    active.preCastGCD = nil
    active.preCastMoving = nil
    active.preCastFlurryActive = nil
    active.slamStartSeen = false
    active.slamStartSequence = nil
    active.slamStartTime = nil
    active.slamCastTimeMilliseconds = nil
    active.slamCastDurationMilliseconds = nil
    active.slamDelayedMilliseconds = 0
    active.nextMainHandSeen = false
    active.nextMainHandSequence = nil
    active.nextMainHandTime = nil
end

-- Turtle does not guarantee a standalone UNIT_RAGE notification for every
-- successful Slam. Preserve the rage value already attached to post-cast
-- typed events as snapshot evidence, without claiming that a resource event
-- occurred. Prefer the first value that differs from rageBefore so a later
-- white hit cannot overwrite the observed Slam spend.
local function CaptureSlamRageSnapshot(eventName, record)
    if not active.serverGoSeen then
        return false
    end
    local snapshotRage = record.state and tonumber(record.state.rage) or nil
    if snapshotRage == nil then
        return false
    end
    local existingDiffers = active.rageAfter ~= nil
        and active.rageBefore ~= nil
        and active.rageAfter ~= active.rageBefore
    if active.resourceAfterServerGoSeen or existingDiffers then
        return false
    end
    active.resourceSnapshotSeen = true
    active.resourceSnapshotEvent = eventName
    active.resourceSnapshotSequence = record.sequence
    active.rageAfter = snapshotRage
    active.rageAfterSource = "event_state_snapshot:" .. tostring(eventName)
    return true
end

local function MaybeCompleteSlamTransition(record)
    local rageEvidenceSeen = active.resourceAfterServerGoSeen
        or (active.resourceSnapshotSeen and active.rageAfter ~= nil)
    if active.actionSeen and active.slamStartSeen and active.serverGoSeen
        and active.resultSeen and rageEvidenceSeen
        and active.nextMainHandSeen then
        local rageEvidenceText = active.resourceAfterServerGoSeen
            and "独立怒气事件" or "事件状态中的怒气快照"
        CompleteTrial(
            "观察到猛击 client cast、START、server GO、结果、"
                .. rageEvidenceText .. "与下一次主手白字",
            record.sequence,
            "automatic_typed_event"
        )
        return true
    end
    return false
end

local function ObserveSlamTransition(eventName, record)
    if (eventName == "BUFF_ADDED_SELF" or eventName == "BUFF_REMOVED_SELF")
        and MatchesSpellIDs({ 12966, 12967, 12968, 12969, 12970 }, record.spellID) then
        active.flurryActive = eventName == "BUFF_ADDED_SELF"
    end

    if eventName == "AUTO_ATTACK_SELF" and not IsOffHandAutoAttack(record.hitInfo) then
        if active.actionSeen and record.sequence > (active.actionStartSequence or 0) then
            if not active.nextMainHandSeen then
                active.nextMainHandSeen = true
                active.nextMainHandSequence = record.sequence
                active.nextMainHandTime = record.time
            end
            CaptureSlamRageSnapshot(eventName, record)
            MaybeCompleteSlamTransition(record)
        elseif not active.actionSeen then
            active.lastMainHandSequence = record.sequence
            active.lastMainHandTime = record.time
            active.readyAfterSwing = true
            active.readyAfterSwingAt = record.time or GetTime()
        end
    elseif eventName == "SPELL_CAST_EVENT" and MatchesSpell(active.task, record.spellID) then
        if record.castSucceeded == true and tonumber(record.castType) == 0
            and not active.actionSeen then
            BeginTypedActionAttempt(record)
            active.preCastMainHandRemaining = record.state
                and tonumber(record.state.cat2MainHandRemaining) or nil
            active.preCastMainHandSpeed = record.state
                and tonumber(record.state.mainHandSpeed) or nil
            active.preCastGCD = record.state and tonumber(record.state.gcd) or nil
            active.preCastMoving = record.state and record.state.moving == true or false
            active.preCastFlurryActive = RefreshFlurryState()
        end
        MaybeCompleteSlamTransition(record)
    elseif eventName == "SPELL_START_SELF" and MatchesSpell(active.task, record.spellID) then
        active.slamStartSeen = true
        active.slamStartSequence = record.sequence
        active.slamStartTime = record.time
        active.slamCastTimeMilliseconds = tonumber(record.castTimeMilliseconds)
        active.slamCastDurationMilliseconds = tonumber(record.castDurationMilliseconds)
        MaybeCompleteSlamTransition(record)
    elseif eventName == "SPELL_DELAYED_SELF" and active.actionSeen then
        active.slamDelayedMilliseconds = (active.slamDelayedMilliseconds or 0)
            + (tonumber(record.delayMilliseconds) or 0)
    elseif eventName == "SPELL_GO_SELF" and MatchesSpell(active.task, record.spellID) then
        active.serverGoSeen = true
        active.serverGoSequence = record.sequence
        active.serverGoTime = record.time
        CaptureSlamRageSnapshot(eventName, record)
        MaybeCompleteSlamTransition(record)
    elseif (eventName == "SPELL_DAMAGE_EVENT_SELF" or eventName == "SPELL_MISS_SELF")
        and MatchesSlamResult(active.task, record.spellID) then
        active.resultSeen = true
        active.resultEvent = eventName
        active.resultSequence = record.sequence
        active.resultSpellID = tonumber(record.spellID)
        CaptureSlamRageSnapshot(eventName, record)
        MaybeCompleteSlamTransition(record)
    elseif ObservePlayerRage(eventName, record) then
        MaybeCompleteSlamTransition(record)
    elseif eventName == "SPELL_FAILED_SELF" and MatchesSpell(active.task, record.spellID) then
        tasks.RecordDiagnostic({
            decision = "rejected",
            code = "server_cast_failed",
            eventName = eventName,
            record = record,
            details = { spellID = record.spellID, spellResult = record.spellResult },
            distinct = true,
            writeMarker = true,
            announce = true,
        })
        ResetSlamAttemptForRetry()
        PrintMessage("本次猛击被服务器拒绝；继续按同一个 BoC标定 宏键重试。")
        PrintPrompt()
    elseif (eventName == "SPELLCAST_FAILED" or eventName == "SPELLCAST_INTERRUPTED")
        and active.actionSeen then
        tasks.RecordDiagnostic({
            decision = "rejected",
            code = eventName == "SPELLCAST_INTERRUPTED"
                and "cast_interrupted" or "client_cast_rejected",
            eventName = eventName,
            record = record,
            details = { spellID = record.spellID },
            distinct = true,
            writeMarker = true,
            announce = true,
        })
        ResetSlamAttemptForRetry()
        PrintMessage("本次猛击失败或被打断；继续按同一个 BoC标定 宏键重试。")
        PrintPrompt()
    end
end

local function MaybeAdvanceWhirlwindTransition(record)
    if active.whirlwindPhase == "first_pending"
        and active.firstActionSequence
        and active.firstServerGoSequence
        and active.firstResultSequence
        and active.cooldownObservationSequence
        and active.cooldownDurationSeconds then
        active.whirlwindPhase = "cooldown_wait"
        Phase3WaitMessage(
            "第一次旋风斩证据完整；观测技能书 cooldown="
            .. tostring(active.cooldownDurationSeconds)
            .. " 秒，继续按键等待冷却结束"
        )
    end
    if active.secondActionSequence
        and active.secondServerGoSequence
        and active.secondResultSequence then
        CompleteTrial(
            "观察到两次旋风斩成功 GO；技能书 cooldown="
                .. tostring(active.cooldownDurationSeconds) .. " 秒",
            record.sequence,
            "automatic_typed_event"
        )
        return true
    end
    return false
end

local function CaptureWhirlwindCooldownObservation(eventName, record)
    if eventName ~= "SPELL_UPDATE_COOLDOWN"
        or not active.firstActionSequence
        or active.secondActionSequence then
        return false
    end
    local observed = record.state and record.state.cooldowns
        and tonumber(record.state.cooldowns.whirlwind) or nil
    if observed and observed > 5
        and (active.cooldownObservationEvent ~= "SPELL_UPDATE_COOLDOWN"
            or not active.observedCooldownSeconds
            or observed > active.observedCooldownSeconds) then
        -- This value and sequence deliberately come from the same stored row;
        -- the Windows analyzer can therefore cross-check exact provenance.
        active.observedCooldownSeconds = observed
        active.cooldownObservationSequence = record.sequence
        active.cooldownObservationEvent = eventName
    end
    local remaining, startTime, duration, spellbookIndex = CurrentSpellbookCooldown("旋风斩")
    if duration and duration > 5
        and (not active.cooldownDurationSeconds
            or duration > active.cooldownDurationSeconds) then
        active.cooldownStartTime = startTime
        active.cooldownDurationSeconds = duration
        active.cooldownSpellbookIndex = spellbookIndex
        if active.cooldownRemainingAtFirstGoSeconds == nil then
            active.cooldownRemainingAtFirstGoSeconds = remaining
        end
    end
    return active.cooldownObservationSequence ~= nil
end

local function ResetWhirlwindActionForRetry(secondAction)
    if secondAction then
        active.secondActionSequence = nil
        active.secondServerGoSequence = nil
        active.secondServerGoTime = nil
        active.secondResultSequence = nil
        active.secondResultEvent = nil
        active.whirlwindPhase = "cooldown_wait"
    else
        active.actionSeen = false
        active.actionStartSequence = nil
        active.actionSeenAt = nil
        active.firstActionSequence = nil
        active.firstServerGoSequence = nil
        active.firstServerGoTime = nil
        active.firstResultSequence = nil
        active.firstResultEvent = nil
        active.cooldownObservationSequence = nil
        active.cooldownObservationEvent = nil
        active.observedCooldownSeconds = nil
        active.cooldownStartTime = nil
        active.cooldownDurationSeconds = nil
        active.cooldownRemainingAtFirstGoSeconds = nil
        active.cooldownSpellbookIndex = nil
        active.whirlwindPhase = "first_ready"
    end
end

local function ObserveWhirlwindTransition(eventName, record)
    if eventName == "SPELL_CAST_EVENT" and MatchesSpell(active.task, record.spellID) then
        if record.castSucceeded == true then
            active.actionAttempt = active.actionAttempt + 1
            if active.whirlwindPhase == "first_ready" then
                active.actionSeen = true
                active.actionStartSequence = record.sequence
                active.actionSeenAt = record.time or GetTime()
                active.rageBefore = record.state and tonumber(record.state.rage) or nil
                active.firstActionSequence = record.sequence
                active.whirlwindPhase = "first_pending"
            elseif active.whirlwindPhase == "cooldown_wait" then
                active.secondActionSequence = record.sequence
                active.whirlwindPhase = "second_pending"
            end
        end
    elseif eventName == "SPELL_GO_SELF" and MatchesSpell(active.task, record.spellID) then
        if active.secondActionSequence then
            active.secondServerGoSequence = record.sequence
            active.secondServerGoTime = record.time
        elseif active.firstActionSequence then
            active.firstServerGoSequence = record.sequence
            active.firstServerGoTime = record.time
            active.serverGoSeen = true
            active.serverGoSequence = record.sequence
            active.serverGoTime = record.time
            local remaining, startTime, duration, spellbookIndex = CurrentSpellbookCooldown("旋风斩")
            active.cooldownRemainingAtFirstGoSeconds = remaining
            if not active.cooldownObservationSequence then
                local stateRemaining = record.state and record.state.cooldowns
                    and tonumber(record.state.cooldowns.whirlwind) or nil
                active.observedCooldownSeconds = stateRemaining or remaining
                if active.observedCooldownSeconds and active.observedCooldownSeconds > 5 then
                    active.cooldownObservationSequence = record.sequence
                    active.cooldownObservationEvent = eventName
                end
            end
            if duration and duration > 5 then
                active.cooldownStartTime = startTime
                active.cooldownDurationSeconds = duration
                active.cooldownSpellbookIndex = spellbookIndex
            end
        end
    elseif (eventName == "SPELL_DAMAGE_EVENT_SELF" or eventName == "SPELL_MISS_SELF")
        and MatchesResult(active.task, record.spellID) then
        if active.secondServerGoSequence and not active.secondResultSequence then
            active.secondResultSequence = record.sequence
            active.secondResultEvent = eventName
        elseif active.firstServerGoSequence and not active.firstResultSequence then
            active.firstResultSequence = record.sequence
            active.firstResultEvent = eventName
            active.resultSeen = true
            active.resultSequence = record.sequence
            active.resultEvent = eventName
        end
    elseif eventName == "SPELL_FAILED_SELF" and MatchesSpell(active.task, record.spellID) then
        local secondAction = active.secondActionSequence ~= nil
        tasks.RecordDiagnostic({
            decision = "rejected",
            code = "server_cast_failed",
            eventName = eventName,
            record = record,
            details = {
                spellID = record.spellID,
                spellResult = record.spellResult,
                castOrdinal = secondAction and 2 or 1,
            },
            distinct = true,
            writeMarker = true,
            announce = true,
        })
        ResetWhirlwindActionForRetry(secondAction)
        Phase3WaitMessage("本次旋风斩被服务器拒绝；本轮证据已保留，继续按键重试")
        return
    end
    CaptureWhirlwindCooldownObservation(eventName, record)
    MaybeAdvanceWhirlwindTransition(record)
end

local function ResetCleaveAttemptForRetry()
    ResetHeroicStrikeAttemptForRetry()
    active.serverGoSequence = nil
    active.serverGoTime = nil
    active.resultSpellID = nil
    active.nextMainHandSeen = false
    active.nextMainHandSequence = nil
    active.nextMainHandTime = nil
    active.cleaveAwaitingNextMainHand = false
    active.cleaveRageCaptured = false
end

local function MaybeCompleteCleaveTransition(record)
    if active.actionSeen and active.queueSeen and active.serverGoSeen
        and active.resultSeen and active.resourceSeen
        and active.nextMainHandSeen then
        CompleteTrial(
            "观察到顺劈斩 on-swing、GO、结果、怒气消耗与下一次未排队主手白字",
            record.sequence,
            "automatic_typed_event"
        )
        return true
    end
    return false
end

local function ObserveCleaveTransition(eventName, record)
    if eventName == "SPELL_CAST_EVENT" and MatchesSpell(active.task, record.spellID) then
        if record.castSucceeded == true then
            if not active.actionSeen then
                BeginTypedActionAttempt(record, true)
            end
            if tonumber(record.castType) == 2 then
                active.queueSeen = true
                active.queueEvidence = "spell_cast_event_on_swing"
            end
        end
    elseif eventName == "SPELL_QUEUE_EVENT" and MatchesSpell(active.task, record.spellID) then
        if record.queueEventCode == 0 then
            active.queueSeen = true
            active.queueEvidence = "nampower_on_swing_buffer"
        elseif record.queueEventCode == 1 then
            active.queuePoppedSeen = true
        end
    elseif eventName == "SPELL_FAILED_SELF" and MatchesSpell(active.task, record.spellID) then
        tasks.RecordDiagnostic({
            decision = "rejected",
            code = "server_cast_failed",
            eventName = eventName,
            record = record,
            details = { spellID = record.spellID, spellResult = record.spellResult },
            distinct = true,
            writeMarker = true,
            announce = true,
        })
        ResetCleaveAttemptForRetry()
        Phase3WaitMessage("本次顺劈斩被服务器拒绝；继续按键重新排队")
        return
    elseif eventName == "SPELL_GO_SELF" and MatchesSpell(active.task, record.spellID) then
        active.serverGoSeen = true
        active.serverGoSequence = record.sequence
        active.serverGoTime = record.time
        active.rageBefore = record.state and tonumber(record.state.rage) or active.rageBefore
        active.rageAfterSource = nil
        active.cleaveAwaitingNextMainHand = true
    elseif (eventName == "SPELL_DAMAGE_EVENT_SELF" or eventName == "SPELL_MISS_SELF")
        and MatchesResult(active.task, record.spellID) then
        active.resultSeen = true
        active.resultSequence = record.sequence
        active.resultEvent = eventName
        active.resultSpellID = tonumber(record.spellID)
    elseif eventName == "AUTO_ATTACK_SELF"
        and active.cleaveAwaitingNextMainHand
        and not IsOffHandAutoAttack(record.hitInfo) then
        local swingTime = tonumber(record.time) or GetTime()
        if active.serverGoTime and swingTime - active.serverGoTime > 0.5 then
            active.nextMainHandSeen = true
            active.nextMainHandSequence = record.sequence
            active.nextMainHandTime = record.time
        end
    else
        local observedRage = PlayerRageFromRecord(eventName, record)
        if observedRage ~= nil and active.actionSeen and active.serverGoSequence
            and record.sequence > active.serverGoSequence
            and not active.cleaveRageCaptured then
            active.resourceSeen = true
            active.resourceEvent = eventName
            active.resourceSequence = record.sequence
            active.rageAfter = observedRage
            active.rageAfterSource = eventName
            active.cleaveRageCaptured = true
            if active.resultSequence and record.sequence > active.resultSequence then
                active.resourceAfterResultSeen = true
            end
            active.resourceAfterServerGoSeen = true
        end
    end
    MaybeCompleteCleaveTransition(record)
end

local function ResetWhiteDrainObservation()
    active.whiteDrainPending = false
    active.whiteDrainQueueSeen = false
    active.whiteDrainPoppedSeen = false
    active.whiteDrainServerGoSeen = false
    active.whiteDrainResultSeen = false
    active.whiteDrainActionSequence = nil
    active.whiteDrainServerGoSequence = nil
    active.whiteDrainResultSequence = nil
    active.whiteDrainResourceSequence = nil
    active.whiteDrainRageBefore = nil
    active.whiteDrainRageAfter = nil
end

local function MaybeFinishWhiteDrain(record)
    if not active.whiteDrainPending
        or not active.whiteDrainQueueSeen
        or not active.whiteDrainServerGoSeen
        or not active.whiteDrainResultSeen
        or not active.whiteDrainResourceSequence then
        return false
    end
    local drainRageAfter = active.whiteDrainRageAfter
    logger.RecordMarker(
        "CALIBRATION_WHITE_RAGE_DRAIN_COMPLETED",
        MarkerDetails("white_rage_drain_completed", {
            actionStartSequence = active.whiteDrainActionSequence,
            queueSeen = active.whiteDrainQueueSeen,
            queuePoppedSeen = active.whiteDrainPoppedSeen,
            serverGoSequence = active.whiteDrainServerGoSequence,
            resultSequence = active.whiteDrainResultSequence,
            resourceSequence = active.whiteDrainResourceSequence,
            rageBefore = active.whiteDrainRageBefore,
            rageAfter = drainRageAfter,
            expectedRageCost = active.expectedRageCost,
        })
    )
    ResetWhiteDrainObservation()
    active.whiteSamplingArmed = drainRageAfter ~= nil
        and drainRageAfter <= whiteRageSafeThreshold
    if IsPhase12BridgeKind(active.task.completionKind) then
        active.whiteSamplingArmed = false
        active.phase12BridgeNeedsDrain = drainRageAfter == nil
            or drainRageAfter > whiteRageSafeThreshold
        if active.phase12BridgeNeedsDrain then
            active.phase12BridgeWaitReason = "rage_drain"
            SaveActiveCampaignProgress()
            tasks.SetPhase12BridgeGuide(
                "一次降怒后仍有 " .. tostring(drainRageAfter or "未知")
                    .. " 怒气；满怒恢复期需要继续降到 "
                    .. tostring(whiteRageSafeThreshold) .. " 或以下。",
                "再按一次 BoC标定 继续降怒；达到安全头寸后自动恢复采样。"
            )
            return true
        end
        active.phase12BridgeWaitReason = nil
        if tasks.TryArmPhase12BridgePassive("rage_drain_completed") then
            return true
        end
        return true
    end
    if IsWhiteRageWeaponKind(active.task.completionKind)
        and active.whiteSamplingArmed then
        -- Weapon-formula tasks snapshot speed and Flurry before the sampled swing.
        -- Require the next hardware press to take that snapshot instead of
        -- arming asynchronously at the drain resource event.
        active.whiteSamplingArmed = false
        Phase3WaitMessage("降怒完成，当前怒气=" .. tostring(drainRageAfter)
            .. "；继续按同一个键记录挥击前状态并开始采样")
        return true
    end
    if active.whiteSamplingArmed then
        Phase3WaitMessage("降怒完成，当前怒气=" .. tostring(drainRageAfter)
            .. "；现在只观察下一次未排队主手白字")
    else
        Phase3WaitMessage("一次降怒后仍有 " .. tostring(drainRageAfter or "未知")
            .. " 怒气；继续按键再降一次")
    end
    return true
end

local function ResetWhiteSampleForRetry()
    active.actionSeen = false
    active.actionStartSequence = nil
    active.actionSeenAt = nil
    active.resourceSeen = false
    active.resourceEvent = nil
    active.resourceSequence = nil
    active.rageBefore = nil
    active.rageAfter = nil
    active.rageAfterSource = nil
    active.whiteSamplePending = false
    active.swingSequence = nil
    active.swingTime = nil
    active.swingInCombat = nil
    active.hand = nil
    active.hitInfo = nil
    active.damageAmount = nil
    active.subDamageCount = nil
    active.maximumRage = nil
    active.cappedObservation = false
    active.sampleAttackPower = nil
    active.sampleTargetArmor = nil
    active.sampleTargetGUID = nil
    active.sampleDamage = nil
    active.sampleHitInfo = nil
    active.observedSunderStacks = nil
    active.sampleMainHandSpeed = nil
    active.sampleMainHandBaseSpeed = nil
    active.sampleMainHandItemID = nil
    active.sampleMainHandItemLink = nil
    active.sampleFlurryActive = nil
    active.sampleFlurryStacks = nil
    active.whiteArmMainHandSpeed = nil
    active.whiteArmFlurryActive = nil
    active.whiteArmFlurryStacks = nil
    active.phase7LastSpellDamageSequence = nil
    active.phase7LastSpellDamageTime = nil
    active.phase7LastSpellDamageID = nil
    active.phase7LastUnexpectedEnergizeSequence = nil
    active.phase7LastUnexpectedEnergizeTime = nil
    active.phase7LastUnexpectedEnergizeID = nil
    active.phase12BridgeAcceptancePending = nil
    active.phase12BridgeAcceptanceNotBefore = nil
    active.sampleQuota = nil
    active.rageBeforeRaw = nil
    active.rageAfterRaw = nil
    active.maximumRageRaw = nil
    active.rageRawScale = nil
    active.rageBeforeRawTenths = nil
    active.rageAfterRawTenths = nil
    active.maximumRageRawTenths = nil
end

local function SameBatchSpellDamageReason(spellID, timing)
    local numericSpellID = tonumber(spellID)
    local twoHandConfig = active and TwoHandWhiteRageConfig(active.task.completionKind) or nil
    if twoHandConfig and numericSpellID == twoHandConfig.knownDamageProcSpellID then
        return "known_weapon_damage_proc_" .. tostring(numericSpellID) .. "_" .. tostring(timing)
    end
    if numericSpellID == 26415 then
        return "weapon_lightning_26415_" .. tostring(timing)
    end
    return "additional_spell_damage_" .. tostring(timing)
end

local function RejectWhiteSample(reason, triggerRecord, capped)
    active.cappedObservation = capped == true
    tasks.RecordDiagnostic({
        decision = "rejected",
        code = reason,
        record = triggerRecord,
        details = {
            swingSequence = active.swingSequence,
            damageAmount = active.damageAmount,
            hitInfo = active.hitInfo,
            critical = Remainder(math.floor((tonumber(active.hitInfo) or 0) / 128), 2) == 1,
            glancing = Remainder(math.floor((tonumber(active.hitInfo) or 0) / 16384), 2) == 1,
            rageBefore = active.rageBefore,
            rageAfter = active.rageAfter,
            maximumRage = active.maximumRage,
            sampleQuota = active.sampleQuota,
            plannedSunderStacks = active.plannedSunderStacks,
            observedSunderStacks = active.observedSunderStacks,
            whiteSamplingArmed = active.whiteSamplingArmed,
            whiteSamplePending = active.whiteSamplePending,
            bridgeWaitReason = active.phase12BridgeWaitReason,
        },
        distinct = true,
        writeMarker = false,
        announce = true,
    })
    logger.RecordMarker(
        "CALIBRATION_WHITE_SWING_REJECTED",
        MarkerDetails("white_swing_rejected", {
            reason = reason,
            triggerSequence = triggerRecord and triggerRecord.sequence or nil,
            swingSequence = active.swingSequence,
            swingTime = active.swingTime,
            hand = active.hand,
            hitInfo = active.hitInfo,
            swingCritical = Remainder(
                math.floor((tonumber(active.hitInfo) or 0) / 128), 2
            ) == 1,
            swingGlancing = Remainder(
                math.floor((tonumber(active.hitInfo) or 0) / 16384), 2
            ) == 1,
            damageAmount = active.damageAmount,
            rawTotalDamage = active.damageAmount,
            subDamageCount = active.subDamageCount,
            rageBefore = active.rageBefore,
            rageAfter = active.rageAfter,
            rageBeforeRaw = active.rageBeforeRaw,
            rageAfterRaw = active.rageAfterRaw,
            rageDeltaRaw = active.rageBeforeRaw and active.rageAfterRaw
                and active.rageAfterRaw - active.rageBeforeRaw or nil,
            maximumRageRaw = active.maximumRageRaw,
            rageRawScale = active.rageRawScale,
            rageBeforeRawTenths = active.rageBeforeRawTenths,
            rageAfterRawTenths = active.rageAfterRawTenths,
            rageDeltaRawTenths = active.rageBeforeRawTenths and active.rageAfterRawTenths
                and active.rageAfterRawTenths - active.rageBeforeRawTenths or nil,
            maximumRageRawTenths = active.maximumRageRawTenths,
            resourceSequence = active.resourceSequence,
            maximumRage = active.maximumRage,
            cappedObservation = active.cappedObservation,
            attackPower = active.sampleAttackPower,
            targetArmor = active.sampleTargetArmor,
            targetGUID = active.sampleTargetGUID,
            observedSunderStacks = active.observedSunderStacks,
            plannedSunderStacks = active.plannedSunderStacks,
            stratumTargetArmor = active.plannedSunderStacks ~= nil
                and active.armorBySunderStacks
                and active.armorBySunderStacks[tostring(active.plannedSunderStacks)] or nil,
            mainHandSpeed = active.sampleMainHandSpeed,
            mainHandBaseSpeed = active.sampleMainHandBaseSpeed,
            mainHandItemID = active.sampleMainHandItemID,
            flurryActive = active.sampleFlurryActive,
            flurryStacks = active.sampleFlurryStacks,
            sampleQuota = active.sampleQuota,
            contaminationSpellDamageSequence = active.phase7LastSpellDamageSequence,
            contaminationSpellDamageID = active.phase7LastSpellDamageID,
            contaminationUnexpectedEnergizeSequence = active.phase7LastUnexpectedEnergizeSequence,
            contaminationUnexpectedEnergizeID = active.phase7LastUnexpectedEnergizeID,
            combatWarmupSatisfied = IsCombatWarmupWhiteRageKind(
                active.task.completionKind
            )
                and active.combatWarmupSatisfied == true or nil,
            combatWarmupSequence = IsCombatWarmupWhiteRageKind(
                active.task.completionKind
            )
                and active.combatWarmupSequence or nil,
            swingInCombat = active.swingInCombat,
            knownDamageProcSpellID = active.task.knownDamageProcSpellID,
            allValidSamplesExcludeSameBatchKnownDamageProc = active.task.knownDamageProcSpellID
                and true or nil,
        })
    )
    ResetWhiteSampleForRetry()
    active.whiteSamplingArmed = false
end

local function CaptureWhiteArmorSampleContext(record)
    local isArmorStrata = active.task.completionKind == "white_swing_rage_armor_strata"
    local isWeaponSpeed = IsWhiteRageWeaponKind(active.task.completionKind)
    local isLowDamage = active.task.completionKind == "white_swing_rage_low_damage_speed"
    local isFormulaHoldout = active.task.completionKind == "white_swing_rage_formula_holdout"
        or IsCombatWarmupWhiteRageKind(active.task.completionKind)
    if not isArmorStrata and not isWeaponSpeed then
        return true
    end
    local targetGUID, targetArmor = CurrentTargetIdentityAndArmor()
    local observedStacks = CurrentTargetSunderStacks()
    local attackPower = CurrentPlayerAttackPower()
    local itemID, itemLink, baseSpeed = CurrentMainHandIdentity()
    local expectedArmor = active.armorBySunderStacks
        and active.armorBySunderStacks[tostring(active.plannedSunderStacks)] or nil
    active.sampleAttackPower = attackPower
    active.sampleTargetArmor = targetArmor
    active.sampleTargetGUID = targetGUID
    active.sampleDamage = tonumber(record.amount)
    active.sampleHitInfo = tonumber(record.hitInfo)
    active.observedSunderStacks = observedStacks
    if isWeaponSpeed then
        active.sampleMainHandSpeed = active.whiteArmMainHandSpeed
    else
        active.sampleMainHandSpeed = record.state
            and tonumber(record.state.mainHandSpeed) or nil
    end
    active.sampleMainHandBaseSpeed = baseSpeed or active.referenceMainHandBaseSpeed
    active.sampleMainHandItemID = itemID
    active.sampleMainHandItemLink = itemLink
    if isWeaponSpeed then
        -- Preserve an explicit false captured before the swing.  The critical
        -- hit itself may apply Flurry before AUTO_ATTACK_SELF is delivered.
        active.sampleFlurryActive = active.whiteArmFlurryActive == true
        active.sampleFlurryStacks = active.whiteArmFlurryStacks
    else
        active.sampleFlurryActive = RefreshFlurryState()
        active.sampleFlurryStacks = CurrentFlurryStacks()
    end
    if isWeaponSpeed then
        local swingTime = tonumber(record.time) or GetTime()
        local recentSpellDamage = active.phase7LastSpellDamageTime
            and swingTime - active.phase7LastSpellDamageTime >= 0
            and swingTime - active.phase7LastSpellDamageTime <= 0.05
        local recentUnexpectedEnergize = active.phase7LastUnexpectedEnergizeTime
            and swingTime - active.phase7LastUnexpectedEnergizeTime >= 0
            and swingTime - active.phase7LastUnexpectedEnergizeTime <= 0.05
        -- These fields describe only the sampled swing batch.  Leaving an
        -- older Deep Wounds/proc or energize ID here makes the offline clean
        -- sample pass reject an otherwise unrelated later swing.
        if not recentSpellDamage then
            active.phase7LastSpellDamageSequence = nil
            active.phase7LastSpellDamageTime = nil
            active.phase7LastSpellDamageID = nil
        end
        if not recentUnexpectedEnergize then
            active.phase7LastUnexpectedEnergizeSequence = nil
            active.phase7LastUnexpectedEnergizeTime = nil
            active.phase7LastUnexpectedEnergizeID = nil
        end
        if (isLowDamage or isFormulaHoldout) and active.sampleFlurryActive then
            RejectWhiteSample("flurry_active_at_swing", record, false)
        elseif targetGUID ~= active.referenceTargetGUID then
            RejectWhiteSample("target_changed_at_swing", record, false)
        elseif isFormulaHoldout
            and (targetArmor == nil or expectedArmor == nil or targetArmor ~= expectedArmor) then
            RejectWhiteSample("target_armor_changed_at_swing", record, false)
        elseif isFormulaHoldout and observedStacks ~= active.plannedSunderStacks then
            RejectWhiteSample("sunder_stacks_changed_at_swing", record, false)
        elseif isFormulaHoldout and attackPower ~= active.referenceAttackPower then
            RejectWhiteSample("attack_power_changed_at_swing", record, false)
        elseif itemID == nil or itemID ~= active.referenceMainHandItemID then
            RejectWhiteSample("main_hand_changed_at_swing", record, false)
        elseif not baseSpeed
            or math.abs(baseSpeed - WhiteRageWeaponBaseSpeed(active.task.completionKind)) > 0.01 then
            RejectWhiteSample("main_hand_base_speed_mismatch", record, false)
        elseif recentSpellDamage then
            RejectWhiteSample(
                SameBatchSpellDamageReason(active.phase7LastSpellDamageID, "before_swing"),
                record,
                false
            )
        elseif recentUnexpectedEnergize then
            RejectWhiteSample("unexpected_energize_before_swing", record, false)
        else
            return true
        end
        if not IsPhase12BridgeKind(active.task.completionKind) then
            Phase3WaitMessage("本次主手白字同批存在额外事件或环境漂移，样本已丢弃；继续按键重试")
        end
        return false
    end
    if targetGUID ~= active.referenceTargetGUID then
        RejectWhiteSample("target_changed_at_swing", record, false)
    elseif targetArmor == nil or expectedArmor == nil or targetArmor ~= expectedArmor then
        RejectWhiteSample("target_armor_changed_at_swing", record, false)
    elseif observedStacks ~= active.plannedSunderStacks then
        RejectWhiteSample("sunder_stacks_changed_at_swing", record, false)
    elseif attackPower ~= active.referenceAttackPower then
        RejectWhiteSample("attack_power_changed_at_swing", record, false)
    elseif itemID == nil or itemID ~= active.referenceMainHandItemID then
        RejectWhiteSample("main_hand_changed_at_swing", record, false)
    else
        return true
    end
    Phase3WaitMessage("本次主手白字发生时环境已漂移，样本已丢弃；继续按键会自动重建当前护甲档")
    return false
end

local function WhiteArmorContextStillValid(record)
    local isArmorStrata = active.task.completionKind == "white_swing_rage_armor_strata"
    local isWeaponSpeed = IsWhiteRageWeaponKind(active.task.completionKind)
    local isFormulaHoldout = active.task.completionKind == "white_swing_rage_formula_holdout"
        or IsCombatWarmupWhiteRageKind(active.task.completionKind)
    if not isArmorStrata and not isWeaponSpeed then
        return true
    end
    local targetGUID, targetArmor = CurrentTargetIdentityAndArmor()
    local observedStacks = CurrentTargetSunderStacks()
    local attackPower = CurrentPlayerAttackPower()
    local itemID = CurrentMainHandIdentity()
    local expectedArmor = active.armorBySunderStacks
        and active.armorBySunderStacks[tostring(active.plannedSunderStacks)] or nil
    local reason = nil
    if targetGUID ~= active.sampleTargetGUID then
        reason = "target_changed_before_rage_update"
    elseif isWeaponSpeed and itemID ~= active.sampleMainHandItemID then
        reason = "main_hand_changed_before_rage_update"
    elseif isFormulaHoldout
        and (targetArmor ~= active.sampleTargetArmor or targetArmor ~= expectedArmor) then
        reason = "target_armor_changed_before_rage_update"
    elseif isFormulaHoldout
        and (observedStacks ~= active.observedSunderStacks
            or observedStacks ~= active.plannedSunderStacks) then
        reason = "sunder_stacks_changed_before_rage_update"
    elseif isFormulaHoldout and attackPower ~= active.sampleAttackPower then
        reason = "attack_power_changed_before_rage_update"
    elseif isArmorStrata
        and (targetArmor ~= active.sampleTargetArmor or targetArmor ~= expectedArmor) then
        reason = "target_armor_changed_before_rage_update"
    elseif isArmorStrata
        and (observedStacks ~= active.observedSunderStacks
            or observedStacks ~= active.plannedSunderStacks) then
        reason = "sunder_stacks_changed_before_rage_update"
    elseif isArmorStrata and attackPower ~= active.sampleAttackPower then
        reason = "attack_power_changed_before_rage_update"
    elseif isArmorStrata and itemID ~= active.sampleMainHandItemID then
        reason = "main_hand_changed_before_rage_update"
    end
    if not reason then
        return true
    end
    RejectWhiteSample(reason, record, false)
    if not IsPhase12BridgeKind(active.task.completionKind) then
        Phase3WaitMessage("白字到怒气更新之间环境发生漂移，样本已丢弃；继续按键重试")
    end
    return false
end

local function ObserveWhiteSwingRageTransition(eventName, record)
    if tasks.ObservePhase12BridgeSunderRefresh(eventName, record) then
        return
    end
    local isBridge = IsPhase12BridgeKind(active.task.completionKind)
    local twoHandConfig = TwoHandWhiteRageConfig(active.task.completionKind)
    local knownProcAuraSpellID = twoHandConfig and twoHandConfig.knownProcAuraSpellID
    local procAuraAdded = isBridge and knownProcAuraSpellID
        and tonumber(record.spellID) == tonumber(knownProcAuraSpellID)
        and (eventName == "AURA_CAST_ON_SELF"
            or eventName == "BUFF_ADDED_SELF"
            or eventName == "DEBUFF_ADDED_SELF"
            or eventName == "AURA_CAST_ON_OTHER"
            or eventName == "BUFF_ADDED_OTHER"
            or eventName == "DEBUFF_ADDED_OTHER")
    local procAuraRemoved = isBridge and knownProcAuraSpellID
        and tonumber(record.spellID) == tonumber(knownProcAuraSpellID)
        and (eventName == "BUFF_REMOVED_SELF"
            or eventName == "DEBUFF_REMOVED_SELF"
            or eventName == "BUFF_REMOVED_OTHER"
            or eventName == "DEBUFF_REMOVED_OTHER")
    local flurryAuraSpellID = tonumber(record.spellID)
    local flurryAuraEvent = flurryAuraSpellID == 12966
        or flurryAuraSpellID == 12967 or flurryAuraSpellID == 12968
        or flurryAuraSpellID == 12969 or flurryAuraSpellID == 12970
    local flurryAuraCast = isBridge and flurryAuraEvent
        and eventName == "AURA_CAST_ON_SELF"
    local flurryAuraAdded = isBridge and flurryAuraEvent
        and eventName == "BUFF_ADDED_SELF"
    local flurryAuraRemoved = isBridge and flurryAuraEvent
        and eventName == "BUFF_REMOVED_SELF"
    local crusaderAuraAdded = isBridge and flurryAuraSpellID == 20007
        and eventName == "BUFF_ADDED_SELF"
    local crusaderAuraRemoved = isBridge and flurryAuraSpellID == 20007
        and eventName == "BUFF_REMOVED_SELF"
    if procAuraAdded then
        active.phase12BridgeProcAuraActive = true
        active.phase12BridgeProcAuraStacks = tonumber(record.stackCount) or 1
        active.phase12BridgeProcAuraNotBefore = GetTime()
            + (tonumber(twoHandConfig.knownProcAuraDuration) or 10)
        active.phase12BridgeProcRemovalObserved = false
        active.phase12BridgeWaitReason = "known_proc_21153"
        logger.RecordMarker(
            "CALIBRATION_BRIDGE_PROC_AURA_STATE",
            MarkerDetails("phase12_bridge_proc_aura_active", {
                procAuraSpellID = knownProcAuraSpellID,
                procAuraStacks = active.phase12BridgeProcAuraStacks,
                procAuraNotBefore = active.phase12BridgeProcAuraNotBefore,
                sourceEvent = eventName,
                triggerSequence = record.sequence,
                procAuraActive = true,
            })
        )
        if active.whiteSamplePending then
            RejectWhiteSample(
                "known_weapon_proc_aura_" .. tostring(knownProcAuraSpellID)
                    .. "_same_batch",
                record,
                false
            )
            if tasks.ResumePhase12BridgeAfterRejectedSample(
                "known_weapon_proc_aura_21153_same_batch"
            ) then
                return
            end
        elseif active.whiteSamplingArmed then
            active.whiteSamplingArmed = false
            logger.RecordMarker(
                "CALIBRATION_WHITE_SWING_REJECTED",
                MarkerDetails("phase12_bridge_known_proc_aura_rejected", {
                    reason = "known_weapon_proc_aura_active",
                    procAuraSpellID = knownProcAuraSpellID,
                    procAuraStacks = active.phase12BridgeProcAuraStacks,
                    triggerSequence = record.sequence,
                })
            )
        end
        tasks.SetPhase12BridgeGuide(
            "检测到削骨之刃 21153 特效；触发批已拒绝，整个持续期暂停采样。",
            "插件会在 BUFF 出现后自动取消；若仍显示，按一次 BoC标定 重试。"
        )
        if eventName == "BUFF_ADDED_SELF" then
            active.phase12BridgeProcCancelPending =
                tasks.RequestPhase12BridgeBuffCancel(
                    "削骨之刃", 21153, "aura_event", false, record,
                    tasks.Phase12BridgeBuffTexture(21153)
                )
        end
        SaveActiveCampaignProgress()
    elseif procAuraRemoved then
        local procStillVisible, procStacks, procScanSource =
            tasks.Phase12BridgePlayerAuraVisible(
                knownProcAuraSpellID,
                twoHandConfig and twoHandConfig.knownProcAuraTexture
            )
        if procStillVisible then
            active.phase12BridgeProcAuraActive = true
            active.phase12BridgeProcAuraStacks = procStacks
            active.phase12BridgeProcRemovalObserved = false
        else
            active.phase12BridgeProcAuraActive = false
            active.phase12BridgeProcAuraStacks = 0
            active.phase12BridgeProcAuraNotBefore = nil
            active.phase12BridgeProcRemovalObserved = true
            active.phase12BridgeProcCancelPending = false
            if active.phase12BridgeWaitReason == "known_proc_21153" then
                active.phase12BridgeWaitReason = nil
            end
            logger.RecordMarker(
                "CALIBRATION_BRIDGE_PROC_AURA_STATE",
                MarkerDetails("phase12_bridge_proc_aura_removed", {
                    procAuraSpellID = knownProcAuraSpellID,
                    sourceEvent = eventName,
                    triggerSequence = record.sequence,
                    procAuraActive = false,
                    source = "explicit_removal_scan",
                    scanSource = procScanSource,
                })
            )
        end
        SaveActiveCampaignProgress()
    end
    if flurryAuraCast then
        -- Turtle emits AURA_CAST_ON_SELF before the critical AUTO_ATTACK_SELF.
        -- Keep that already-armed swing; BUFF_ADDED_SELF performs the pause.
        active.phase12BridgeFlurryAuraCastPending = true
    elseif flurryAuraAdded then
        active.flurryActive = true
        active.phase12BridgeFlurryAuraCastPending = false
        active.phase12BridgeFlurryCancelPending =
            tasks.RequestPhase12BridgeBuffCancel(
                "乱舞", flurryAuraSpellID, "aura_event", false, record,
                tasks.Phase12BridgeBuffTexture(flurryAuraSpellID)
            )
        if active.whiteSamplingArmed and not active.whiteSamplePending then
            active.whiteSamplingArmed = false
        end
        if active.phase12BridgeWaitReason ~= "known_proc_21153" then
            active.phase12BridgeWaitReason = "flurry"
        end
        SaveActiveCampaignProgress()
        tasks.SetPhase12BridgeGuide(
            "检测到乱舞；已尝试自动取消，移除前暂停桥接白字采样。",
            "若乱舞仍显示，按一次 BoC标定 重试取消；该键不会施放攻击技能。"
        )
        return
    elseif flurryAuraRemoved then
        local flurryStillVisible = tasks.Phase12BridgeFlurryVisible()
        active.flurryActive = flurryStillVisible
        if flurryStillVisible then
            if active.phase12BridgeWaitReason ~= "known_proc_21153"
                and active.phase12BridgeWaitReason ~= "transient_buff_20007" then
                active.phase12BridgeWaitReason = "flurry"
            end
        else
            active.phase12BridgeFlurryAuraCastPending = false
            active.phase12BridgeFlurryCancelPending = false
            if active.phase12BridgeWaitReason == "flurry" then
                active.phase12BridgeWaitReason = nil
            end
        end
    end
    if crusaderAuraAdded then
        active.phase12BridgeCrusaderAuraActive = true
        active.phase12BridgeCrusaderCancelPending =
            tasks.RequestPhase12BridgeBuffCancel(
                "神圣力量", 20007, "aura_event", false, record,
                tasks.Phase12BridgeBuffTexture(20007)
            )
        active.whiteSamplingArmed = false
        if active.phase12BridgeWaitReason ~= "known_proc_21153" then
            active.phase12BridgeWaitReason = "transient_buff_20007"
        end
        SaveActiveCampaignProgress()
        tasks.SetPhase12BridgeGuide(
            "神圣力量使 AP 偏离 "
                .. tostring(active.referenceAttackPower or "锁定值")
                .. "；已尝试自动取消，移除前不收样本。",
            "若神圣力量仍显示，按一次 BoC标定 重试取消；不会施放攻击技能。"
        )
        return
    elseif crusaderAuraRemoved then
        local crusaderStillVisible =
            tasks.Phase12BridgePlayerAuraVisible(20007, nil)
        active.phase12BridgeCrusaderAuraActive = crusaderStillVisible
        if not crusaderStillVisible then
            active.phase12BridgeCrusaderCancelPending = false
            if active.phase12BridgeWaitReason == "transient_buff_20007" then
                active.phase12BridgeWaitReason = nil
            end
        end
    end
    if eventName == "AUTO_ATTACK_SELF"
        and active.phase12BridgeFlurryAuraCastPending then
        active.phase12BridgeFlurryAuraCastPending = false
    end
    if isBridge and active.phase12BridgePassiveEnabled
        and active.phase12BridgeAutoAttackPausedForDrain == true
        and not active.whiteSamplingArmed
        and not active.whiteSamplePending
        and not active.whiteDrainPending
        and not active.phase12BridgeSunderRefreshPending
        and eventName == "AUTO_ATTACK_SELF"
        and not IsOffHandAutoAttack(record.hitInfo) then
        local observedRage = record.state and tonumber(record.state.rage) or nil
        if observedRage ~= nil
            and observedRage <= whiteRageSafeThreshold then
            -- StopAutoAttack is not authoritative on every Turtle client.  A
            -- real main-hand AUTO proves that Attack is still running; recover
            -- the stale paused marker and let this very swing enter the normal
            -- sampler instead of silently discarding it.
            active.phase12BridgeAutoAttackPausedForDrain = false
            active.phase12BridgeNeedsDrain = false
            active.phase12BridgeWaitReason = nil
            active.attackRequested = true
            logger.RecordMarker(
                "CALIBRATION_BRIDGE_AUTO_ATTACK_RECOVERED",
                MarkerDetails("phase12_bridge_auto_attack_observed_while_paused", {
                    triggerSequence = record.sequence,
                    rage = observedRage,
                    maximumRage = tasks.Phase12BridgeMaximumRage(),
                    plannedSunderStacks = active.plannedSunderStacks,
                    pausedForDrain = false,
                })
            )
            SaveActiveCampaignProgress()
            tasks.TryArmPhase12BridgePassive(
                "auto_attack_observed_while_paused", true, observedRage
            )
        end
    end
    if isBridge and active.phase12BridgePassiveEnabled
        and not active.whiteSamplingArmed
        and not active.whiteSamplePending
        and not active.whiteDrainPending
        and eventName == "AUTO_ATTACK_SELF"
        and (active.phase12BridgeWaitReason == "flurry"
            or active.phase12BridgeWaitReason == "known_proc_21153"
            or active.phase12BridgeWaitReason == "transient_buff_20007") then
        -- This swing is what told us the pause may have ended.  It was not
        -- armed beforehand, so always discard it and arm only for the next one.
        tasks.RecordDiagnostic({
            decision = "skipped",
            code = active.phase12BridgeWaitReason or "sampler_not_armed",
            record = record,
            details = {
                hitInfo = record.hitInfo,
                damageAmount = record.amount,
                critical = Remainder(
                    math.floor((tonumber(record.hitInfo) or 0) / 128), 2
                ) == 1,
                glancing = Remainder(
                    math.floor((tonumber(record.hitInfo) or 0) / 16384), 2
                ) == 1,
                whiteSamplingArmed = false,
                bridgeWaitReason = active.phase12BridgeWaitReason,
                plannedSunderStacks = active.plannedSunderStacks,
            },
            writeMarker = true,
            announce = true,
        })
        tasks.TryArmPhase12BridgePassive("passive_state_update")
        return
    end
    if isBridge and active.phase12BridgePassiveEnabled
        and not active.whiteSamplingArmed
        and not active.whiteSamplePending
        and not active.whiteDrainPending
        and not procAuraAdded
        and (procAuraRemoved
            or eventName == "BUFF_REMOVED_SELF"
            or eventName == "DEBUFF_REMOVED_SELF"
            or PlayerRageFromRecord(eventName, record) ~= nil) then
        if tasks.TryArmPhase12BridgePassive(
            procAuraRemoved and "known_proc_removed" or "passive_state_update"
        ) then
            return
        end
    end
    if active.whiteDrainPending then
        if eventName == "SPELL_CAST_EVENT" and MatchesSpell(active.task, record.spellID) then
            if record.castSucceeded == true then
                active.whiteDrainActionSequence = record.sequence
                active.whiteDrainRageBefore = record.state
                    and tonumber(record.state.rage) or nil
                if tonumber(record.castType) == 2 then
                    active.whiteDrainQueueSeen = true
                end
            end
        elseif eventName == "SPELL_QUEUE_EVENT" and MatchesSpell(active.task, record.spellID) then
            if record.queueEventCode == 0 then
                active.whiteDrainQueueSeen = true
            elseif record.queueEventCode == 1 then
                active.whiteDrainPoppedSeen = true
            end
        elseif eventName == "SPELL_FAILED_SELF" and MatchesSpell(active.task, record.spellID) then
            ResetWhiteDrainObservation()
            Phase3WaitMessage("降怒顺劈斩被拒绝；继续按键重试")
            return
        elseif eventName == "SPELL_GO_SELF" and MatchesSpell(active.task, record.spellID) then
            active.whiteDrainServerGoSeen = true
            active.whiteDrainServerGoSequence = record.sequence
            active.whiteDrainRageBefore = record.state
                and tonumber(record.state.rage) or active.whiteDrainRageBefore
        elseif (eventName == "SPELL_DAMAGE_EVENT_SELF" or eventName == "SPELL_MISS_SELF")
            and MatchesResult(active.task, record.spellID) then
            active.whiteDrainResultSeen = true
            active.whiteDrainResultSequence = record.sequence
        else
            local drainRage = PlayerRageFromRecord(eventName, record)
            if drainRage ~= nil and active.whiteDrainServerGoSeen
                and not active.whiteDrainResourceSequence then
                active.whiteDrainResourceSequence = record.sequence
                active.whiteDrainRageAfter = drainRage
            end
        end
        MaybeFinishWhiteDrain(record)
        return
    end

    local isWeaponSpeed = IsWhiteRageWeaponKind(active.task.completionKind)
    local isLowDamage = active.task.completionKind == "white_swing_rage_low_damage_speed"
    local isFormulaHoldout = active.task.completionKind == "white_swing_rage_formula_holdout"
        or IsCombatWarmupWhiteRageKind(active.task.completionKind)
    local isCombatWarmup = IsCombatWarmupWhiteRageKind(active.task.completionKind)
    local isPhase10 = active.task.completionKind == "white_swing_rage_two_hand_identification"
    local isPhase11 = IsPhase11ExternalHoldoutKind(active.task.completionKind)
    if isCombatWarmup and eventName == "AUTO_ATTACK_SELF"
        and not active.combatWarmupSequence then
        local warmupHand = IsOffHandAutoAttack(record.hitInfo) and "off_hand" or "main_hand"
        if warmupHand == "main_hand" then
            active.combatWarmupSequence = record.sequence
            active.combatWarmupSatisfied = record.state
                and record.state.inCombat == true or false
            active.whiteSamplingArmed = false
            active.whiteSamplePending = false
            SaveActiveCampaignProgress()
            logger.RecordMarker(
                "CALIBRATION_COMBAT_WARMUP",
                MarkerDetails((twoHandConfig and twoHandConfig.phaseLabel or "phase10")
                    .. "_combat_warmup_discarded", {
                    combatWarmupRequired = true,
                    combatWarmupSatisfied = active.combatWarmupSatisfied == true,
                    combatWarmupSequence = record.sequence,
                    swingInCombat = record.state and record.state.inCombat == true or false,
                    warmupDamageAmount = tonumber(record.amount),
                    rawTotalDamage = tonumber(record.amount),
                    subDamageCount = tonumber(record.subDamageCount),
                })
            )
            if isBridge then
                tasks.TryArmPhase12BridgePassive("combat_warmup_completed")
            else
                Phase3WaitMessage("本轮第一个主手白字已作为战斗暖机丢弃；继续按同一个键开始正式采样")
            end
        end
        return
    end
    if isWeaponSpeed and (active.whiteSamplingArmed or active.whiteSamplePending) then
        if eventName == "SPELL_DAMAGE_EVENT_SELF"
            and tonumber(record.spellID) ~= 12721 then
            -- Deep Wounds is caused by a critical swing but does not
            -- contribute to that swing's rage.  Its periodic tick may land
            -- between AUTO_ATTACK_SELF and UNIT_RAGE, so it is evidence to
            -- retain, not extra-damage contamination for the rage sample.
            active.phase7LastSpellDamageSequence = record.sequence
            active.phase7LastSpellDamageTime = tonumber(record.time) or GetTime()
            active.phase7LastSpellDamageID = tonumber(record.spellID)
            if active.whiteSamplePending
                and record.sequence > (active.swingSequence or 0) then
                RejectWhiteSample(
                    SameBatchSpellDamageReason(record.spellID, "after_swing"),
                    record,
                    false
                )
                if isBridge and tasks.ResumePhase12BridgeAfterRejectedSample(
                    "additional_spell_damage_after_swing"
                ) then
                    return
                end
                if isBridge and active.whiteSamplingArmed then
                    tasks.SetPhase12BridgeGuide(
                        "白字到怒气更新之间出现额外伤害，样本已丢弃；怒气更新后自动续采。",
                        "保持自动攻击；系统会在本批怒气更新后自动继续，无需按宏。"
                    )
                else
                    Phase3WaitMessage("白字到怒气更新之间出现额外伤害，样本已丢弃；继续按键重试")
                end
                return
            end
        elseif (eventName == "SPELL_ENERGIZE_BY_SELF"
                or eventName == "SPELL_ENERGIZE_ON_SELF")
            and tonumber(record.spellID) ~= 12964 then
            active.phase7LastUnexpectedEnergizeSequence = record.sequence
            active.phase7LastUnexpectedEnergizeTime = tonumber(record.time) or GetTime()
            active.phase7LastUnexpectedEnergizeID = tonumber(record.spellID)
            if active.whiteSamplePending
                and record.sequence > (active.swingSequence or 0) then
                RejectWhiteSample("unexpected_energize_after_swing", record, false)
                if isBridge and tasks.ResumePhase12BridgeAfterRejectedSample(
                    "unexpected_energize_after_swing"
                ) then
                    return
                end
                if isBridge and active.whiteSamplingArmed then
                    tasks.SetPhase12BridgeGuide(
                        "白字到怒气更新之间出现额外回怒，样本已丢弃；随后自动续采。",
                        "保持自动攻击；系统会自动恢复，无需按宏。"
                    )
                else
                    Phase3WaitMessage("白字到怒气更新之间出现额外回怒，样本已丢弃；继续按键重试")
                end
                return
            end
        elseif eventName == "SPELL_CAST_EVENT"
            and record.castSucceeded == true
            and active.whiteSamplePending
            and record.sequence > (active.swingSequence or 0) then
            RejectWhiteSample("successful_cast_after_swing", record, false)
            if isBridge and tasks.ResumePhase12BridgeAfterRejectedSample(
                "successful_cast_after_swing"
            ) then
                return
            end
            if isBridge and active.whiteSamplingArmed then
                tasks.SetPhase12BridgeGuide(
                    "白字到怒气更新之间出现额外施法，样本已丢弃；随后自动续采。",
                    "保持自动攻击；系统会自动恢复，无需按宏。"
                )
            else
                Phase3WaitMessage("白字到怒气更新之间出现额外施法，样本已丢弃；继续按键重试")
            end
            return
        end
    end

    if isBridge and eventName == "AUTO_ATTACK_SELF"
        and not IsOffHandAutoAttack(record.hitInfo)
        and not active.whiteSamplingArmed
        and not active.whiteSamplePending then
        local diagnosticCode = active.phase12BridgeWaitReason
            or (active.phase12BridgeSunderRefreshPending
                and "sunder_refresh_pending" or "sampler_not_armed")
        tasks.RecordDiagnostic({
            decision = "skipped",
            code = diagnosticCode,
            record = record,
            details = {
                hitInfo = record.hitInfo,
                damageAmount = record.amount,
                critical = Remainder(
                    math.floor((tonumber(record.hitInfo) or 0) / 128), 2
                ) == 1,
                glancing = Remainder(
                    math.floor((tonumber(record.hitInfo) or 0) / 16384), 2
                ) == 1,
                rageBefore = record.state and record.state.rage or nil,
                whiteSamplingArmed = active.whiteSamplingArmed,
                whiteSamplePending = active.whiteSamplePending,
                drainPending = active.whiteDrainPending,
                sunderRefreshPending = active.phase12BridgeSunderRefreshPending,
                bridgeWaitReason = active.phase12BridgeWaitReason,
                plannedSunderStacks = active.plannedSunderStacks,
            },
            writeMarker = true,
            announce = true,
        })
        return
    end

    if eventName == "AUTO_ATTACK_SELF" and active.whiteSamplingArmed
        and not active.whiteSamplePending then
        local hand = IsOffHandAutoAttack(record.hitInfo) and "off_hand" or "main_hand"
        if hand ~= "main_hand" then
            return
        end
        if isBridge then
            if tasks.FinishPhase12BridgeAtAttemptLimit() then
                return
            end
            active.phase12ObservedSwings =
                (tonumber(active.phase12ObservedSwings) or 0) + 1
            if Remainder(active.phase12ObservedSwings, 5) == 0 then
                SaveActiveCampaignProgress()
            end
        end
        active.swingInCombat = record.state and record.state.inCombat == true or false
        local damageAmount = tonumber(record.amount) or 0
        if damageAmount <= 0 then
            tasks.RecordDiagnostic({
                decision = "skipped",
                code = "nonpositive_damage",
                record = record,
                details = {
                    hitInfo = record.hitInfo,
                    damageAmount = damageAmount,
                    critical = Remainder(
                        math.floor((tonumber(record.hitInfo) or 0) / 128), 2
                    ) == 1,
                    glancing = Remainder(
                        math.floor((tonumber(record.hitInfo) or 0) / 16384), 2
                    ) == 1,
                    plannedSunderStacks = active.plannedSunderStacks,
                },
                writeMarker = true,
                announce = true,
            })
            if isBridge then
                if tasks.FinishPhase12BridgeAtAttemptLimit() then
                    return
                end
                tasks.SetPhase12BridgeGuide(
                    "本次主手白字没有正伤害，未计数；继续自动等待下一次。",
                    "保持自动攻击；系统继续等待有效普通/暴击，无需按宏。"
                )
            else
                Phase3WaitMessage("本次主手白字没有正伤害，不作为怒气样本；继续等待下一次")
            end
            return
        end
        local subDamageCount = tonumber(record.subDamageCount)
        if isWeaponSpeed
            and ((isFormulaHoldout and subDamageCount ~= 1)
                or (not isFormulaHoldout and subDamageCount and subDamageCount ~= 1)) then
            active.swingSequence = record.sequence
            active.swingTime = record.time
            active.hand = hand
            active.hitInfo = tonumber(record.hitInfo)
            active.damageAmount = damageAmount
            active.subDamageCount = subDamageCount
            RejectWhiteSample("compound_white_swing_subdamage", record, false)
            if isBridge and tasks.ResumePhase12BridgeAfterRejectedSample(
                "compound_white_swing_subdamage"
            ) then
                return
            end
            if isBridge and active.whiteSamplingArmed then
                tasks.SetPhase12BridgeGuide(
                    "本次白字包含复合附伤，样本已丢弃；怒气更新后自动续采。",
                    "保持自动攻击；系统自动等待下一次干净白字，无需按宏。"
                )
            else
                Phase3WaitMessage("本次白字包含复合附伤，样本已丢弃；继续等待下一次")
            end
            return
        end
        local numericHitInfo = math.floor(tonumber(record.hitInfo) or 0)
        local glancing = Remainder(math.floor(numericHitInfo / 16384), 2) == 1
        if isFormulaHoldout and glancing then
            active.swingSequence = record.sequence
            active.swingTime = record.time
            active.hand = hand
            active.hitInfo = numericHitInfo
            active.damageAmount = damageAmount
            active.subDamageCount = subDamageCount
            RejectWhiteSample("glancing_not_counted", record, false)
            if isBridge and tasks.ResumePhase12BridgeAfterRejectedSample(
                "glancing_not_counted"
            ) then
                return
            end
            if isBridge and active.whiteSamplingArmed then
                tasks.SetPhase12BridgeGuide(
                    "本次主手白字是偏斜，未计数；怒气更新后自动继续等普通/暴击。",
                    "保持自动攻击；插件会自动继续等待普通/暴击，无需按宏。"
                )
            else
                Phase3WaitMessage("本次主手白字是偏斜，已丢弃；继续等待暴击或普通命中")
            end
            return
        end
        if isCombatWarmup and (not active.combatWarmupSatisfied
            or not record.state or record.state.inCombat ~= true) then
            active.swingSequence = record.sequence
            active.swingTime = record.time
            active.hand = hand
            active.hitInfo = numericHitInfo
            active.damageAmount = damageAmount
            active.subDamageCount = subDamageCount
            RejectWhiteSample(active.combatWarmupSatisfied
                and "combat_gate_failed_at_swing"
                or "combat_warmup_not_satisfied_at_swing", record, false)
            if isBridge then
                if tasks.ResumePhase12BridgeAfterRejectedSample(
                    "combat_gate_failed_at_swing"
                ) then
                    return
                end
                tasks.SetPhase12BridgeGuide(
                    "本次白字快照不在战斗中，已丢弃；需要重新启动攻击。",
                    "按一次 BoC标定 重新启动攻击，之后自动续采。"
                )
            else
                Phase3WaitMessage("本次主手白字的事件快照不在战斗中，已丢弃；保持攻击并继续按键")
            end
            return
        end
        if not CaptureWhiteArmorSampleContext(record) then
            if isBridge and tasks.ResumePhase12BridgeAfterRejectedSample(
                "sample_context_rejected"
            ) then
                return
            end
            return
        end
        active.swingSequence = record.sequence
        active.swingTime = record.time
        active.hand = hand
        active.hitInfo = tonumber(record.hitInfo)
        active.damageAmount = damageAmount
        active.subDamageCount = subDamageCount
        active.rageBefore = record.state and tonumber(record.state.rage) or nil
        active.maximumRage = record.state and tonumber(record.state.maximumRage) or nil
        active.rageBeforeRaw = record.state and tonumber(record.state.rageRaw) or nil
        active.maximumRageRaw = record.state and tonumber(record.state.maximumRageRaw) or nil
        active.rageRawScale = record.state and tonumber(record.state.rageRawScale) or nil
        active.rageBeforeRawTenths = record.state
            and tonumber(record.state.rageRawTenths) or nil
        active.maximumRageRawTenths = record.state
            and tonumber(record.state.maximumRageRawTenths) or nil
        if active.maximumRage and active.rageBefore
            and active.rageBefore >= active.maximumRage then
            RejectWhiteSample("rage_capped_before_swing", record, true)
            if isBridge then
                if tasks.ResumePhase12BridgeAfterRejectedSample(
                    "rage_capped_before_swing"
                ) then
                    return
                end
            else
                Phase3WaitMessage("本次白字发生在满怒，已丢弃；继续按键会先自动降怒")
            end
            return
        end
        active.actionSeen = true
        active.actionStartSequence = record.sequence
        active.actionSeenAt = record.time or GetTime()
        active.whiteSamplePending = true
        active.whiteSamplingArmed = false
        tasks.RecordDiagnostic({
            decision = "pending",
            code = "awaiting_typed_player_rage",
            record = record,
            details = {
                swingSequence = active.swingSequence,
                damageAmount = active.damageAmount,
                hitInfo = active.hitInfo,
                critical = Remainder(math.floor((tonumber(active.hitInfo) or 0) / 128), 2) == 1,
                glancing = Remainder(math.floor((tonumber(active.hitInfo) or 0) / 16384), 2) == 1,
                rageBefore = active.rageBefore,
                maximumRage = active.maximumRage,
                plannedSunderStacks = active.plannedSunderStacks,
            },
            writeMarker = true,
            announce = false,
        })
        return
    end

    if active.whiteSamplePending then
        local bridgeAcceptanceReady = isBridge
            and active.phase12BridgeAcceptancePending == true
        if eventName == "AUTO_ATTACK_SELF"
            and not IsOffHandAutoAttack(record.hitInfo)
            and record.sequence > (active.swingSequence or 0)
            and (not bridgeAcceptanceReady
                or GetTime() < (active.phase12BridgeAcceptanceNotBefore or 0)) then
            tasks.RecordDiagnostic({
                decision = "stalled",
                code = bridgeAcceptanceReady
                    and "previous_sample_waiting_same_batch_settle"
                    or "previous_sample_waiting_resource",
                record = record,
                details = {
                    swingSequence = active.swingSequence,
                    resourceSequence = active.resourceSequence,
                    whiteSamplePending = active.whiteSamplePending,
                    acceptancePending = active.phase12BridgeAcceptancePending,
                },
                writeMarker = true,
                announce = true,
            })
        end
        local observedRage = nil
        if bridgeAcceptanceReady then
            if record.sequence <= (active.resourceSequence or 0)
                or GetTime() < (active.phase12BridgeAcceptanceNotBefore or 0) then
                return
            end
            observedRage = active.rageAfter
        else
            observedRage = PlayerRageFromRecord(eventName, record)
            if observedRage == nil or record.sequence <= (active.swingSequence or 0) then
                return
            end
        end
        if not WhiteArmorContextStillValid(record) then
            if isBridge and tasks.ResumePhase12BridgeAfterRejectedSample(
                "sample_context_changed_before_rage_update"
            ) then
                return
            end
            return
        end
        if not bridgeAcceptanceReady then
            active.resourceSeen = true
            active.resourceEvent = eventName
            active.resourceSequence = record.sequence
            active.rageAfter = observedRage
            active.rageAfterSource = eventName
            active.rageAfterRaw = record.state and tonumber(record.state.rageRaw) or nil
            active.rageAfterRawTenths = record.state
                and tonumber(record.state.rageRawTenths) or nil
            if not active.maximumRageRaw then
                active.maximumRageRaw = record.state
                    and tonumber(record.state.maximumRageRaw) or nil
            end
            if not active.maximumRageRawTenths then
                active.maximumRageRawTenths = record.state
                    and tonumber(record.state.maximumRageRawTenths) or nil
            end
            if not active.rageRawScale then
                active.rageRawScale = record.state
                    and tonumber(record.state.rageRawScale) or nil
            end
        end
        if active.maximumRage and observedRage >= active.maximumRage then
            RejectWhiteSample("rage_capped_after_swing", record, true)
            if isBridge then
                if tasks.ResumePhase12BridgeAfterRejectedSample(
                    "rage_capped_after_swing"
                ) then
                    return
                end
            else
                Phase3WaitMessage("白字后的怒气到达上限，增量可能被截断；样本已丢弃并会重新降怒")
            end
            return
        end
        if active.rageBefore == nil or observedRage <= active.rageBefore then
            RejectWhiteSample("no_positive_rage_delta", record, false)
            if isBridge then
                if tasks.ResumePhase12BridgeAfterRejectedSample(
                    "no_positive_rage_delta"
                ) then
                    return
                end
                if active.whiteSamplingArmed then
                    tasks.SetPhase12BridgeGuide(
                        "本次白字没有可用正怒气增量，未计数；已自动续采。",
                        "保持自动攻击；系统继续等待下一次有效白字，无需按宏。"
                    )
                end
            else
                Phase3WaitMessage("本次白字没有得到可用的正怒气增量；已丢弃并重试")
            end
            return
        end
        if isBridge and knownProcAuraSpellID then
            -- Turtle can publish UNIT_RAGE before the typed 21153 aura event
            -- from the same white swing.  Re-scan the live aura immediately
            -- before accepting so that proc-triggering swings never consume a
            -- clean cell ordinal or its internal-holdout slot.
            local procVisible, procStacks, procScanSource =
                tasks.Phase12BridgePlayerAuraVisible(
                    knownProcAuraSpellID,
                    twoHandConfig and twoHandConfig.knownProcAuraTexture
                )
            if procVisible or active.phase12BridgeProcAuraActive == true then
                active.phase12BridgeProcAuraActive = true
                active.phase12BridgeProcAuraStacks = procStacks
                active.phase12BridgeProcScanSource = procScanSource
                active.phase12BridgeProcRemovalObserved = false
                if not active.phase12BridgeProcAuraNotBefore then
                    active.phase12BridgeProcAuraNotBefore = GetTime()
                        + (tonumber(twoHandConfig.knownProcAuraDuration) or 10)
                end
                active.phase12BridgeWaitReason = "known_proc_21153"
                RejectWhiteSample(
                    "known_weapon_proc_aura_"
                        .. tostring(knownProcAuraSpellID)
                        .. "_live_scan_before_accept",
                    record,
                    false
                )
                SaveActiveCampaignProgress()
                tasks.ResumePhase12BridgeAfterRejectedSample(
                    "known_proc_aura_live_scan_before_accept"
                )
                return
            end
        end
        if isBridge and not bridgeAcceptanceReady then
            -- Keep the resource observation pending briefly.  Aura/damage
            -- events from the same Turtle combat batch can be delivered after
            -- UNIT_RAGE; those events must get a chance to reject the sample
            -- before it increments coverage or closes the trial.
            active.phase12BridgeAcceptancePending = true
            active.phase12BridgeAcceptanceNotBefore = GetTime() + 0.10
            tasks.RecordDiagnostic({
                decision = "pending",
                code = "awaiting_same_batch_settle",
                record = record,
                details = {
                    swingSequence = active.swingSequence,
                    resourceSequence = active.resourceSequence,
                    rageBefore = active.rageBefore,
                    rageAfter = active.rageAfter,
                    settleNotBefore = active.phase12BridgeAcceptanceNotBefore,
                },
                writeMarker = true,
                announce = false,
            })
            return
        end
        local coverageKey = nil
        local bridgeCleanSampleOrdinal = nil
        local bridgeModelUse = nil
        local bridgeFitPermitted = active.task.fitPermitted
        local bridgeHoldoutFitPermitted = nil
        if isWeaponSpeed then
            local hitInfo = math.floor(tonumber(active.hitInfo) or 0)
            local critical = Remainder(math.floor(hitInfo / 128), 2) == 1
            local sampleQuota = critical and "critical" or "noncritical"
            local coverageCounts = active.phase8CoverageCounts
            local quotaLimit = phase8SamplesPerQuota
            coverageKey = sampleQuota
            if isFormulaHoldout then
                sampleQuota = critical and "critical" or "ordinary"
                coverageCounts = active.phase9CoverageCounts
                quotaLimit = twoHandConfig and twoHandConfig.samplesPerQuota
                    or phase9SamplesPerQuota
                if active.plannedSunderStacks == 0 then
                    coverageKey = critical and "sunder0Critical" or "sunder0Ordinary"
                else
                    coverageKey = critical and "sunder5Critical" or "sunder5Ordinary"
                end
            elseif not isLowDamage then
                sampleQuota = "noncritical_no_flurry"
                if critical then
                    sampleQuota = "critical"
                elseif active.sampleFlurryActive then
                    sampleQuota = "noncritical_flurry"
                end
                coverageCounts = active.phase7CoverageCounts
                quotaLimit = phase7SamplesPerQuota
                coverageKey = sampleQuota
            else
                coverageKey = sampleQuota
            end
            active.sampleQuota = sampleQuota
            if type(coverageCounts) ~= "table" then
                if isFormulaHoldout then
                    active.phase9CoverageCounts = NewPhase9CoverageCounts()
                    coverageCounts = active.phase9CoverageCounts
                elseif isLowDamage then
                    active.phase8CoverageCounts = NewPhase8CoverageCounts()
                    coverageCounts = active.phase8CoverageCounts
                else
                    active.phase7CoverageCounts = NewPhase7CoverageCounts()
                    coverageCounts = active.phase7CoverageCounts
                end
            end
            if (tonumber(coverageCounts[coverageKey]) or 0) >= quotaLimit then
                RejectWhiteSample("coverage_quota_full", record, false)
                if isBridge then
                    if tasks.ResumePhase12BridgeAfterRejectedSample(
                        "coverage_quota_full"
                    ) then
                        return
                    end
                    if active.whiteSamplingArmed then
                        tasks.SetPhase12BridgeGuide(
                            "本次属于已满配额 " .. sampleQuota
                                .. "，未计数；已自动继续等待缺少的类型。",
                            "保持自动攻击；插件继续挂机等待缺少的普通/暴击，无需按宏。"
                        )
                    end
                else
                    Phase3WaitMessage("本次属于已满配额 " .. sampleQuota
                        .. "，已丢弃；系统继续等待缺少的类型")
                end
                return
            end
            coverageCounts[coverageKey] = (tonumber(coverageCounts[coverageKey]) or 0) + 1
            tasks.RecordDiagnostic({
                decision = "accepted",
                code = "coverage_incremented",
                record = record,
                triggerSequence = active.swingSequence,
                details = {
                    swingSequence = active.swingSequence,
                    resourceSequence = active.resourceSequence,
                    damageAmount = active.damageAmount,
                    hitInfo = active.hitInfo,
                    critical = Remainder(math.floor((tonumber(active.hitInfo) or 0) / 128), 2) == 1,
                    glancing = Remainder(math.floor((tonumber(active.hitInfo) or 0) / 16384), 2) == 1,
                    rageBefore = active.rageBefore,
                    rageAfter = active.rageAfter,
                    coverageDimension = coverageKey,
                    coverageBefore = (tonumber(coverageCounts[coverageKey]) or 1) - 1,
                    coverageAfter = tonumber(coverageCounts[coverageKey]) or 0,
                    plannedSunderStacks = active.plannedSunderStacks,
                },
                distinct = true,
                writeMarker = false,
                announce = true,
            })
            if isBridge then
                bridgeCleanSampleOrdinal = tonumber(coverageCounts[coverageKey]) or 0
                local identificationLimit =
                    tonumber(active.task.identificationPerCell) or 2
                if bridgeCleanSampleOrdinal <= identificationLimit then
                    bridgeModelUse = "identification"
                    bridgeFitPermitted = true
                else
                    bridgeModelUse = "internal_holdout"
                    bridgeFitPermitted = false
                end
                -- An explicit false must be stored.  The Lua idiom
                -- `isBridge and false or nil` always evaluates to nil.
                bridgeHoldoutFitPermitted = false
            end
            SaveActiveCampaignProgress()
        end
        active.cappedObservation = false
        if active.task.completionKind == "white_swing_rage_armor_strata"
            or isWeaponSpeed then
            local counts = isLowDamage
                and (active.phase8CoverageCounts or NewPhase8CoverageCounts())
                or (active.phase7CoverageCounts or NewPhase7CoverageCounts())
            local acceptedPhase = "white_swing_rage_armor_sample_accepted"
            if isFormulaHoldout then
                counts = active.phase9CoverageCounts or NewPhase9CoverageCounts()
                if isPhase11 then
                    acceptedPhase = "white_swing_rage_two_hand_external_holdout_sample_accepted"
                elseif isPhase10 then
                    acceptedPhase = "white_swing_rage_two_hand_identification_sample_accepted"
                elseif IsPhase12BridgeKind(active.task.completionKind) then
                    acceptedPhase = "white_swing_rage_bridge_sample_accepted"
                else
                    acceptedPhase = "white_swing_rage_formula_holdout_sample_accepted"
                end
            elseif isLowDamage then
                acceptedPhase = "white_swing_rage_low_damage_speed_sample_accepted"
            elseif isWeaponSpeed then
                acceptedPhase = "white_swing_rage_weapon_speed_sample_accepted"
            end
            logger.RecordMarker(
                "CALIBRATION_WHITE_SWING_ACCEPTED",
                MarkerDetails(acceptedPhase, {
                    swingSequence = active.swingSequence,
                    swingTime = active.swingTime,
                    resourceSequence = active.resourceSequence,
                    resourceEvent = active.resourceEvent,
                    hand = active.hand,
                    damageAmount = active.damageAmount,
                    rawTotalDamage = active.damageAmount,
                    subDamageCount = active.subDamageCount,
                    hitInfo = active.hitInfo,
                    swingCritical = Remainder(
                        math.floor((tonumber(active.hitInfo) or 0) / 128), 2
                    ) == 1,
                    swingGlancing = Remainder(
                        math.floor((tonumber(active.hitInfo) or 0) / 16384), 2
                    ) == 1,
                    rageBefore = active.rageBefore,
                    rageAfter = active.rageAfter,
                    rageDelta = active.rageAfter - active.rageBefore,
                    rageBeforeRaw = active.rageBeforeRaw,
                    rageAfterRaw = active.rageAfterRaw,
                    rageDeltaRaw = active.rageBeforeRaw and active.rageAfterRaw
                        and active.rageAfterRaw - active.rageBeforeRaw or nil,
                    maximumRageRaw = active.maximumRageRaw,
                    rageRawScale = active.rageRawScale,
                    rageBeforeRawTenths = active.rageBeforeRawTenths,
                    rageAfterRawTenths = active.rageAfterRawTenths,
                    rageDeltaRawTenths = active.rageBeforeRawTenths
                        and active.rageAfterRawTenths
                        and active.rageAfterRawTenths - active.rageBeforeRawTenths or nil,
                    maximumRageRawTenths = active.maximumRageRawTenths,
                    maximumRage = active.maximumRage,
                    cappedObservation = false,
                    attackPower = active.sampleAttackPower,
                    targetArmor = active.sampleTargetArmor,
                    targetGUID = active.sampleTargetGUID,
                    observedSunderStacks = active.observedSunderStacks,
                    plannedSunderStacks = active.plannedSunderStacks,
                    stratumTargetArmor = active.armorBySunderStacks
                        and active.armorBySunderStacks[tostring(active.plannedSunderStacks)] or nil,
                    armorReductionFromBaseline = active.baselineTargetArmor
                        and active.sampleTargetArmor
                        and active.baselineTargetArmor - active.sampleTargetArmor or nil,
                    mainHandSpeed = active.sampleMainHandSpeed,
                    mainHandBaseSpeed = active.sampleMainHandBaseSpeed,
                    mainHandItemID = active.sampleMainHandItemID,
                    mainHandItemLink = active.sampleMainHandItemLink,
                    flurryActive = active.sampleFlurryActive,
                    flurryStacks = active.sampleFlurryStacks,
                    sampleQuota = active.sampleQuota,
                    combatWarmupSatisfied = isCombatWarmup
                        and active.combatWarmupSatisfied == true or nil,
                    combatWarmupSequence = isCombatWarmup
                        and active.combatWarmupSequence or nil,
                    swingInCombat = isCombatWarmup and active.swingInCombat == true or nil,
                    procSpellDamageSequence = active.phase7LastSpellDamageSequence,
                    procSpellDamageID = active.phase7LastSpellDamageID,
                    knownDamageProcSpellID = active.task.knownDamageProcSpellID,
                    allValidSamplesExcludeSameBatchKnownDamageProc = active.task.knownDamageProcSpellID
                        and true or nil,
                    unexpectedEnergizeSequence = active.phase7LastUnexpectedEnergizeSequence,
                    unexpectedEnergizeID = active.phase7LastUnexpectedEnergizeID,
                    coverageCritical = counts.critical or 0,
                    coverageNoncritical = counts.noncritical,
                    coverageNoncriticalFlurry = counts.noncritical_flurry or 0,
                    coverageNoncriticalNoFlurry = counts.noncritical_no_flurry or 0,
                    coverageSunder0Critical = counts.sunder0Critical,
                    coverageSunder0Ordinary = counts.sunder0Ordinary,
                    coverageSunder5Critical = counts.sunder5Critical,
                    coverageSunder5Ordinary = counts.sunder5Ordinary,
                    bridgeCleanSampleOrdinal = bridgeCleanSampleOrdinal,
                    bridgeCleanWindowEndSequence = active.resourceSequence,
                    bridgeSettleMilliseconds = IsPhase12BridgeKind(
                        active.task.completionKind
                    ) and 100 or nil,
                    bridgeModelUse = bridgeModelUse,
                    fitPermitted = bridgeFitPermitted,
                    holdoutFitPermitted = bridgeHoldoutFitPermitted,
                    bridgeWeaponSkillName = IsPhase12BridgeKind(active.task.completionKind)
                        and active.testMainHandWeaponSkillName or nil,
                    bridgeWeaponSkillRank = IsPhase12BridgeKind(active.task.completionKind)
                        and active.testMainHandWeaponSkillRank or nil,
                    bridgeWeaponSkillMaximum = IsPhase12BridgeKind(active.task.completionKind)
                        and active.testMainHandWeaponSkillMaximum or nil,
                })
            )
        end
        if isBridge and tasks.FinishPhase12BridgeAtAttemptLimit() then
            return
        end
        local completedBridgeTaskID = isBridge and active.task.id or nil
        local completedBridgeRunID = isBridge and active.runID or nil
        local completedBridgeStratum = isBridge and active.plannedSunderStacks or nil
        CompleteTrial(
            "记录主手白字 damage=" .. tostring(active.damageAmount)
                .. "，怒气 " .. tostring(active.rageBefore)
                .. "→" .. tostring(active.rageAfter),
            record.sequence,
            "automatic_typed_event"
        )
        if completedBridgeTaskID and active
            and active.task.id == completedBridgeTaskID
            and active.runID == completedBridgeRunID then
            if tonumber(active.plannedSunderStacks)
                == tonumber(completedBridgeStratum) then
                active.phase12BridgePassiveEnabled = true
                active.phase12BridgePassiveStratum = completedBridgeStratum
                tasks.TryArmPhase12BridgePassive("accepted_sample")
            else
                active.phase12BridgePassiveEnabled = false
                active.phase12BridgePassiveStratum = nil
                active.phase12BridgeWaitReason = "stratum_setup"
                tasks.SetPhase12BridgeGuide(
                    "0 层白字配额已完成；下一阶段需要建立 5 层破甲档。",
                    "按 BoC标定 按提示补到 5 层破甲；完成布置后再次自动挂机采样。"
                )
            end
        end
    end
end

function tasks.OnObservedEvent(eventName, record)
    if not active then
        return
    end
    local completionKind = active.task.completionKind
    if type(active.task.phase12Trials) == "table" then
        tasks.ObserveFuryPhase12(eventName, record)
    elseif completionKind == "bloodthirst_armor_strata_damage" then
        ObserveBloodthirstArmorStrataDamage(eventName, record)
    elseif completionKind == "bloodthirst_ap_strata_damage" then
        ObserveBloodthirstAPStrataDamage(eventName, record)
    elseif completionKind == "whirlwind_cooldown_transition" then
        ObserveWhirlwindTransition(eventName, record)
    elseif completionKind == "cleave_queue_swing" then
        ObserveCleaveTransition(eventName, record)
    elseif completionKind == "white_swing_rage_transition"
        or completionKind == "white_swing_rage_armor_strata"
        or IsWhiteRageWeaponKind(completionKind) then
        ObserveWhiteSwingRageTransition(eventName, record)
    elseif completionKind == "bloodthirst_transition" then
        ObserveBloodthirstTransition(eventName, record)
    elseif completionKind == "heroic_strike_queue_swing" then
        ObserveHeroicStrike(eventName, record)
    elseif completionKind == "bloodthirst_crit" then
        ObserveBloodthirstCrit(eventName, record)
    elseif completionKind == "execute_transition" then
        ObserveExecuteTransition(eventName, record)
    elseif completionKind == "slam_timing_transition" then
        ObserveSlamTransition(eventName, record)
    end
end

function tasks.FinalizePhase12BridgeAcceptance(triggerSequence)
    if not active or not IsPhase12BridgeKind(active.task.completionKind)
        or active.whiteSamplePending ~= true
        or active.phase12BridgeAcceptancePending ~= true
        or active.phase12BridgeAcceptanceFinalizing == true
        or GetTime() < (active.phase12BridgeAcceptanceNotBefore or 0) then
        return false
    end
    local settlingActive = active
    settlingActive.phase12BridgeAcceptanceFinalizing = true
    ObserveWhiteSwingRageTransition(
        "CALIBRATION_BRIDGE_SETTLE_BOUNDARY",
        {
            sequence = tonumber(triggerSequence)
                or (tonumber(settlingActive.resourceSequence) or 0) + 1,
            time = GetTime(),
            state = {},
        }
    )
    if active == settlingActive then
        settlingActive.phase12BridgeAcceptanceFinalizing = nil
    end
    return true
end

-- Drive the 100 ms same-batch boundary independently of combat events.  The
-- callback only finalizes recorded observations; protected player actions
-- remain confined to the /boccal hardware path.
tasks.phase12BridgeAcceptanceFrame = tasks.phase12BridgeAcceptanceFrame
    or CreateFrame("Frame")
tasks.phase12BridgeAcceptanceFrame:SetScript("OnUpdate", function()
    if active and active.phase12BridgeAcceptancePending == true
        and active.phase12BridgeAcceptanceFinalizing ~= true
        and GetTime() >= (active.phase12BridgeAcceptanceNotBefore or 0) then
        tasks.FinalizePhase12BridgeAcceptance()
    end
end)

function tasks.GetRecordContext()
    if not active then
        return nil
    end
    local context = {
        taskRunId = active.runID,
        taskId = active.task.id,
        completionKind = active.task.completionKind,
        trial = active.trial,
        requiredTrials = active.requiredTrials,
    }
    if active.trialStartSequence then
        context.trialStartSequence = active.trialStartSequence
    end
    if active.campaignRunID then
        context.campaignId = active.campaignID
        context.campaignRunId = active.campaignRunID
        context.campaignStep = active.campaignStep
        context.campaignTaskCount = active.campaignTaskCount
    end
    if active.plannedRageThreshold then
        context.plannedRageThreshold = active.plannedRageThreshold
    end
    if active.slamTrialMode then
        context.slamTrialMode = active.slamTrialMode
    end
    if active.ravagerRank ~= nil then
        context.ravagerRank = active.ravagerRank
        context.ravagerRankSource = active.ravagerRankSource
    end
    if active.expectedRageCost ~= nil
        and (active.task.completionKind == "cleave_queue_swing"
            or active.task.completionKind == "white_swing_rage_transition") then
        context.expectedRageCost = active.expectedRageCost
    end
    if active.stratum then
        context.stratum = active.stratum
    end
    if active.plannedSunderStacks ~= nil then
        context.plannedSunderStacks = active.plannedSunderStacks
    end
    if IsCombatWarmupWhiteRageKind(active.task.completionKind) then
        context.combatWarmupRequired = true
        context.combatWarmupSatisfied = active.combatWarmupSatisfied == true
        context.combatWarmupSequence = active.combatWarmupSequence
        context.externalHoldoutCandidateID = active.task.externalHoldoutCandidateID
        context.fitPermitted = active.task.fitPermitted
        context.knownDamageProcSpellID = active.task.knownDamageProcSpellID
    end
    if active.phase12StageID then
        context.phase12StageId = active.phase12StageID
        context.phase12Substep = active.phase12Substep
    end
    return context
end

function tasks.IsActive()
    return active ~= nil
end

function tasks.GetTrackedCooldowns()
    if not active or type(active.task.cooldowns) ~= "table" then
        return {}
    end
    return active.task.cooldowns
end

function tasks.List()
    PrintMessage("首批 Fury 任务：")
    local orderIndex = 1
    local orderTotal = table.getn(taskOrder)
    while orderIndex <= orderTotal do
        local task = taskCatalog[taskOrder[orderIndex]]
        PrintMessage(tostring(orderIndex) .. ". " .. task.id .. " — " .. task.title .. " [" .. task.environment .. "]")
        orderIndex = orderIndex + 1
    end
end

local function StartTaskInternal(taskID, requestedTrials, campaignStep)
    if active then
        PrintMessage("已有任务运行中：" .. active.task.id .. "；先 /boccal abort。")
        return false
    end
    local task = taskCatalog[taskID]
    if not task then
        PrintMessage("未知任务：" .. tostring(taskID) .. "；输入 /boccal list。")
        return false
    end
    local _, classFile = UnitClass("player")
    if task.classFile and classFile ~= task.classFile then
        PrintMessage("任务需要职业 " .. task.classFile .. "，当前职业=" .. tostring(classFile) .. "。")
        return false
    end
    if task.completionKind == "white_swing_rage_low_damage_speed" and not campaignStep then
        PrintMessage("Phase8 测试武器必须先动态筛选；请直接按 BoC标定 宏键或输入 /boccal auto。")
        return false
    end
    if IsCombatWarmupWhiteRageKind(task.completionKind)
        and not campaignStep then
        PrintMessage("双手武器白字怒气验证必须由一键流程锁定武器、战斗暖机与四个配额；请直接按 BoC标定 宏键或输入 /boccal auto。")
        return false
    end

    local requiredTrials = tonumber(requestedTrials) or task.requiredTrials
    requiredTrials = math.floor(requiredTrials)
    if requiredTrials < 1 then
        PrintMessage("轮数必须大于 0。")
        return false
    end
    if type(task.stages) == "table" and requiredTrials > table.getn(task.stages) then
        requiredTrials = table.getn(task.stages)
    end

    if not logger.enabled then
        logger.Start()
    end
    local orderIndex = 1
    while orderIndex <= table.getn(taskOrder) and taskOrder[orderIndex] ~= taskID do
        orderIndex = orderIndex + 1
    end
    local campaign = campaignStep and EnsureCampaignDatabase() or nil
    local campaignDefinition = campaign and tasks.CampaignDefinition(campaign.campaignId)
        or nil
    active = {
        task = task,
        orderIndex = orderIndex,
        runID = NewRunID("task"),
        trial = 1,
        requiredTrials = requiredTrials,
        campaignID = campaign and campaign.campaignId or nil,
        campaignRunID = campaign and campaign.campaignRunId or nil,
        baseCampaignID = campaign and campaign.baseCampaignId or nil,
        baseCampaignRunID = campaign and campaign.baseCampaignRunId or nil,
        collectorRevision = campaign and campaign.collectorRevision or nil,
        campaignMode = campaign and campaign.campaignMode or nil,
        repairAcceptedObservationCount = campaign
            and campaign.repairAcceptedObservationCount or nil,
        campaignStep = campaignStep,
        campaignTaskCount = campaignStep and campaignDefinition
            and table.getn(campaignDefinition.taskIDs) or nil,
        originalMainHandItemID = campaign and campaign.originalMainHandItemID or nil,
        originalMainHandItemLink = campaign and campaign.originalMainHandItemLink or nil,
        originalMainHandBaseSpeed = campaign and campaign.originalMainHandBaseSpeed or nil,
        originalOffHandItemID = campaign and campaign.originalOffHandItemID or nil,
        originalOffHandItemLink = campaign and campaign.originalOffHandItemLink or nil,
        originalOffHandBaseSpeed = campaign and campaign.originalOffHandBaseSpeed or nil,
        originalStanceIndex = campaign and campaign.originalStanceIndex or nil,
        testMainHandItemID = campaign and campaign.testMainHandItemID or nil,
        testMainHandItemLink = campaign and campaign.testMainHandItemLink or nil,
        testMainHandItemName = campaign and campaign.testMainHandItemName or nil,
        testMainHandBaseSpeed = campaign and campaign.testMainHandBaseSpeed or nil,
        testMainHandWeaponSkillName = campaign and campaign.testMainHandWeaponSkillName or nil,
        testMainHandWeaponSkillRank = campaign and campaign.testMainHandWeaponSkillRank or nil,
        testMainHandWeaponSkillMaximum = campaign and campaign.testMainHandWeaponSkillMaximum or nil,
        testMainHandSelectionRule = campaign and campaign.testMainHandSelectionRule or nil,
        testMainHandHasElementalDamage = campaign
            and campaign.testMainHandHasElementalDamage or false,
        testMainHandHasChanceOnHit = campaign and campaign.testMainHandHasChanceOnHit or false,
        knownDamageProcSpellID = campaign and campaign.knownDamageProcSpellID
            or task.knownDamageProcSpellID,
        externalHoldoutCandidateID = campaign and campaign.externalHoldoutCandidateID
            or task.externalHoldoutCandidateID,
        fitPermitted = campaign and campaign.fitPermitted,
        phase7CoverageCounts = campaign and campaign.phase7CoverageCounts or nil,
        phase8CoverageCounts = campaign and campaign.phase8CoverageCounts or nil,
        phase9CoverageCounts = campaign and campaign.phase9CoverageCounts or nil,
        combatWarmupSatisfied = campaign and campaign.combatWarmupSatisfied or false,
        combatWarmupSequence = campaign and campaign.combatWarmupSequence or nil,
        equipPendingItemID = campaign and campaign.equipPendingItemID or nil,
        phase12ObservedSwings = campaign and campaign.phase12ObservedSwings or 0,
        phase12BridgePassiveEnabled = campaign
            and campaign.phase12BridgePassiveEnabled == true or false,
        phase12BridgePassiveStratum = campaign
            and campaign.phase12BridgePassiveStratum or nil,
        phase12BridgeNeedsDrain = campaign
            and campaign.phase12BridgeNeedsDrain == true or false,
        phase12BridgeAutoAttackPausedForDrain = campaign
            and campaign.phase12BridgeAutoAttackPausedForDrain == true or false,
        phase12BridgeWaitReason = campaign and campaign.phase12BridgeWaitReason or nil,
        phase12BridgeProcAuraActive = campaign
            and campaign.phase12BridgeProcAuraActive == true or false,
        phase12BridgeProcAuraStacks = campaign
            and campaign.phase12BridgeProcAuraStacks or 0,
        phase12BridgeProcAuraNotBefore = campaign
            and campaign.phase12BridgeProcAuraNotBefore or nil,
        phase12BridgeProcRemovalObserved = campaign
            and campaign.phase12BridgeProcRemovalObserved == true or false,
        deathWishUsed = campaign and campaign.deathWishUsed == true or false,
        recklessnessUsed = campaign and campaign.recklessnessUsed == true or false,
        bloodrageUsed = campaign and campaign.bloodrageUsed == true or false,
    }
    if campaign and IsPhase12BridgeKind(task.completionKind) then
        -- Campaign identity initially describes the sword step.  Rebind every
        -- bridge task to its own immutable weapon config before emitting any
        -- task/trial marker, otherwise the axe step inherits the sword name
        -- and selection rule even though the observed item ID/link are 19353.
        local bridgeConfig = TwoHandWhiteRageConfig(task.completionKind)
        local currentItemID, currentItemLink = CurrentMainHandIdentity()
        local _, _, bagItemLink = FindBagItemByID(bridgeConfig.itemID)
        local skillName, skillRank, skillMaximum =
            CurrentFullWeaponSkill(bridgeConfig.skillFamily)
        active.testMainHandItemID = bridgeConfig.itemID
        active.testMainHandItemLink = currentItemID == bridgeConfig.itemID
            and currentItemLink or bagItemLink
        active.testMainHandItemName = bridgeConfig.itemName
        active.testMainHandBaseSpeed = bridgeConfig.baseSpeed
        active.testMainHandWeaponSkillName = skillName
        active.testMainHandWeaponSkillRank = skillRank
        active.testMainHandWeaponSkillMaximum = skillMaximum
        active.testMainHandSelectionRule = bridgeConfig.selectionRule
        active.testMainHandHasElementalDamage = false
        active.testMainHandHasChanceOnHit = bridgeConfig.knownProcAuraSpellID ~= nil
            or bridgeConfig.knownDamageProcSpellID ~= nil
        active.knownDamageProcSpellID = bridgeConfig.knownDamageProcSpellID
    end
    if task.completionKind == "white_swing_rage_formula_holdout" and not campaign then
        active.testMainHandItemID = phase9TestMainHandItemID
        active.testMainHandItemName = "卡利姆多的复仇"
        active.testMainHandBaseSpeed = phase9TestMainHandBaseSpeed
        active.testMainHandSelectionRule = phase9SelectionRule
        active.testMainHandHasElementalDamage = false
        active.testMainHandHasChanceOnHit = true
    end
    if task.completionKind == "bloodthirst_armor_strata_damage"
        or task.completionKind == "white_swing_rage_armor_strata"
        or task.completionKind == "white_swing_rage_formula_holdout"
        or IsCombatWarmupWhiteRageKind(task.completionKind) then
        active.armorBySunderStacks = {}
    end
    if task.completionKind == "execute_transition" then
        active.plannedRageThreshold = ExecuteRageThreshold(1)
    end
    if task.completionKind == "white_swing_rage_weapon_speed"
        and type(active.phase7CoverageCounts) ~= "table" then
        active.phase7CoverageCounts = NewPhase7CoverageCounts()
    end
    if task.completionKind == "white_swing_rage_low_damage_speed"
        and type(active.phase8CoverageCounts) ~= "table" then
        active.phase8CoverageCounts = NewPhase8CoverageCounts()
    end
    if (task.completionKind == "white_swing_rage_formula_holdout"
            or IsCombatWarmupWhiteRageKind(task.completionKind))
        and type(active.phase9CoverageCounts) ~= "table" then
        active.phase9CoverageCounts = NewPhase9CoverageCounts()
    end
    if campaign and IsPhase12BridgeKind(task.completionKind)
        and campaign.taskRunId == nil then
        active.phase9CoverageCounts = tasks.NewPhase12BridgeCoverageCounts(task)
        active.phase12ObservedSwings = 0
        active.phase12BridgePassiveEnabled = false
        active.phase12BridgePassiveStratum = nil
        active.phase12BridgeNeedsDrain = false
        active.phase12BridgeAutoAttackPausedForDrain = false
        active.phase12BridgeWaitReason = nil
        active.phase12BridgeProcAuraActive = false
        active.phase12BridgeProcAuraStacks = 0
        active.phase12BridgeProcAuraNotBefore = nil
        active.phase12BridgeProcRemovalObserved = false
        active.combatWarmupSatisfied = false
        active.combatWarmupSequence = nil
        active.referenceTargetGUID = nil
        active.referenceTargetArmor = nil
        active.referenceAttackPower = nil
        active.baselineTargetArmor = nil
        active.referenceMainHandItemID = nil
        active.referenceMainHandItemLink = nil
        active.referenceMainHandBaseSpeed = nil
        campaign.phase9CoverageCounts = active.phase9CoverageCounts
        campaign.phase12ObservedSwings = 0
        campaign.phase12BridgePassiveEnabled = false
        campaign.phase12BridgePassiveStratum = nil
        campaign.phase12BridgeNeedsDrain = false
        campaign.phase12BridgeAutoAttackPausedForDrain = false
        campaign.phase12BridgeWaitReason = nil
        campaign.phase12BridgeProcAuraActive = false
        campaign.phase12BridgeProcAuraStacks = 0
        campaign.phase12BridgeProcAuraNotBefore = nil
        campaign.phase12BridgeProcRemovalObserved = false
        campaign.referenceTargetGUID = nil
        campaign.referenceTargetArmor = nil
        campaign.referenceAttackPower = nil
        campaign.baselineTargetArmor = nil
        campaign.referenceMainHandItemID = nil
        campaign.referenceMainHandItemLink = nil
        campaign.referenceMainHandBaseSpeed = nil
        campaign.combatWarmupSatisfied = false
        campaign.combatWarmupSequence = nil
    end
    SaveActiveCampaignProgress()
    local marker = logger.RecordMarker(
        "CALIBRATION_TASK_STARTED",
        MarkerDetails("started", { telemetry = logger.GetTelemetryStatus() })
    )
    active.taskStartSequence = marker.sequence
    SaveActiveCampaignProgress()
    StartTrial()
    if not logger.typedCalibrationSupported then
        PrintMessage("警告：完整 typed 标定需要 Nampower >=2.39；当前使用降级链，必要时用 /boccal confirm 人工标记。")
    end
    return true
end

function tasks.Start(taskID, requestedTrials)
    return StartTaskInternal(taskID, requestedTrials, nil)
end

StartCampaignStep = function(stepIndex)
    local campaign = EnsureCampaignDatabase()
    local definition = tasks.CampaignDefinition(campaign.campaignId)
    local taskID = definition and definition.taskIDs[stepIndex] or nil
    if not taskID then
        PrintMessage("自动流程步骤无效：" .. tostring(stepIndex) .. "。")
        return false
    end
    return StartTaskInternal(taskID, nil, stepIndex)
end

local oneKeyMacroName = "BoC标定"
local oneKeyMacroBody = "/boccal press"

local function FindOneKeyMacro()
    if type(GetMacroInfo) ~= "function" then
        return nil
    end
    if type(GetMacroIndexByName) == "function" then
        local macroIndex = tonumber(GetMacroIndexByName(oneKeyMacroName)) or 0
        if macroIndex > 0 then
            local _, _, _, isLocal = GetMacroInfo(macroIndex)
            return macroIndex, isLocal
        end
        return nil
    end
    local index = 1
    -- Vanilla reserves fixed account/character macro slots, so character
    -- macros need not be contiguous with the number of account macros.
    while index <= 36 do
        local name, _, _, isLocal = GetMacroInfo(index)
        if name == oneKeyMacroName then
            return index, isLocal
        end
        index = index + 1
    end
    return nil
end

local function EnsureOneKeyMacro(quiet)
    local macroIndex, isLocal = FindOneKeyMacro()
    if macroIndex and type(EditMacro) == "function" then
        local succeeded = pcall(EditMacro, macroIndex, oneKeyMacroName, 1, oneKeyMacroBody, isLocal)
        if succeeded then
            if not quiet then
                PrintMessage("已更新角色宏“" .. oneKeyMacroName .. "”；把它拖到动作条并反复按同一个键。")
            end
            return true, macroIndex
        end
    elseif not macroIndex and type(CreateMacro) == "function" then
        local succeeded, createdIndex = pcall(
            CreateMacro,
            oneKeyMacroName,
            1,
            oneKeyMacroBody,
            nil,
            true
        )
        if succeeded and type(createdIndex) == "number" and createdIndex > 0 then
            if not quiet then
                PrintMessage("已创建角色宏“" .. oneKeyMacroName .. "”；把它拖到动作条并反复按同一个键。")
            end
            return true, createdIndex
        end
    end
    PrintMessage("无法自动创建宏；请新建“" .. oneKeyMacroName .. "”，内容：" .. oneKeyMacroBody)
    return false, nil
end

function tasks.CreateMacro()
    local succeeded, macroIndex = EnsureOneKeyMacro(false)
    if succeeded and macroIndex and type(PickupMacro) == "function" then
        local pickedUp = pcall(PickupMacro, macroIndex)
        if pickedUp then
            PrintMessage("宏已放到鼠标上；现在点一个动作条空格，再给该格绑定一个键。")
            ShowGuide(
                "BoC标定 一键宏已就绪",
                "第 1 步：点一个动作条格子放下宏；第 2 步：给该格绑定一个键",
                "选中单体训练假人后反复按这个键。第一次按会启动当前可用的 Phase12 或最小修复流程；已保留证据不会重跑。"
            )
        end
    end
    return succeeded
end

function tasks.StartAuto()
    if active then
        if active.campaignRunID then
            PrintMessage("自动流程已经运行；反复按 BoC标定 宏键即可。")
            PrintPrompt()
            return true
        end
        PrintMessage("已有单任务运行中：" .. active.task.id .. "；先 /boccal abort。")
        return false
    end

    local _, classFile = UnitClass("player")
    if classFile ~= "WARRIOR" then
        PrintMessage("Fury 自动标定需要 WARRIOR，当前职业=" .. tostring(classFile) .. "。")
        return false
    end

    if type(logger) ~= "table" then
        PrintMessage("CalibrationLogger 未加载；请 /reload。若仍出现此提示，请把登录时的首条 Lua 错误发给 Codex。")
        return false
    end

    local existing = EnsureCampaignDatabase()
    local campaignDefinition = tasks.AutoCampaignDefinition(existing)
    if not campaignDefinition then
        if existing.status == "running" then
            PrintMessage("已有自动流程等待恢复；本次不会清日志或重开。请 /reload 恢复断点。")
            return false
        end
        PrintMessage(existing.collectionPartial == true
            and "当前采集已结束但存在明确缺口；不会把缺口当成完成或擅自重跑。"
            or "当前标定批次已结束；不会重跑。")
        if existing.status == "awaiting_export_reload" then
            ShowExportGuide()
        else
            ShowExportedGuide()
        end
        return false
    end
    local isRepair = campaignDefinition.baseCampaignId ~= nil
    if isRepair and not tasks.IsRepairBaseEligible(existing)
        and not tasks.IsRepairRestartEligible(existing) then
        PrintMessage("最小修复只允许接续已写盘的指定 Phase12 base run；本次不会清日志。")
        return false
    end

    local config = TwoHandWhiteRageConfig("white_swing_rage_bridge_sword")
    local originalMainHandItemID, originalMainHandItemLink, originalMainHandBaseSpeed =
        CurrentMainHandIdentity()
    local originalOffHandItemID, originalOffHandItemLink, originalOffHandBaseSpeed =
        CurrentOffHandIdentity()
    local originalStanceIndex = type(GetShapeshiftForm) == "function"
        and tonumber(GetShapeshiftForm()) or nil
    if tasks.IsRepairRestartEligible(existing) then
        originalMainHandItemID = existing.originalMainHandItemID
        originalMainHandItemLink = existing.originalMainHandItemLink
        originalMainHandBaseSpeed = existing.originalMainHandBaseSpeed
        originalOffHandItemID = existing.originalOffHandItemID
        originalOffHandItemLink = existing.originalOffHandItemLink
        originalOffHandBaseSpeed = existing.originalOffHandBaseSpeed
        originalStanceIndex = existing.originalStanceIndex
    end
    local _, _, swordLink = FindBagItemByID(phase12BridgeSwordItemID)
    local _, _, axeLink = FindBagItemByID(phase12BridgeAxeItemID)
    local _, _, dualMainLink = FindBagItemByID(phase12DualMainHandItemID)
    local _, _, dualOffLink = FindBagItemByID(phase12DualOffHandItemID)
    if originalMainHandItemID == phase12BridgeSwordItemID then
        swordLink = originalMainHandItemLink
    elseif originalMainHandItemID == phase12BridgeAxeItemID then
        axeLink = originalMainHandItemLink
    elseif originalMainHandItemID == phase12DualMainHandItemID then
        dualMainLink = originalMainHandItemLink
    end
    if originalOffHandItemID == phase12DualOffHandItemID then
        dualOffLink = originalOffHandItemLink
    end
    if not swordLink or not axeLink or not dualMainLink or not dualOffLink then
        PrintMessage("Phase12 缺少测试武器；需要 item 17076、19353、18832、19866 都在主副手或背包。"
            .. " 当前缺失=" .. (not swordLink and "17076 " or "")
            .. (not axeLink and "19353 " or "")
            .. (not dualMainLink and "18832 " or "")
            .. (not dualOffLink and "19866" or "") .. "。")
        return false
    end
    if not originalMainHandItemID then
        PrintMessage("无法读取 campaign 开始时的主手；为保证最终恢复，本次不会启动。")
        return false
    end
    local skillName, skillRank, skillMaximum = CurrentFullWeaponSkill(config.skillFamily)

    if logger.enabled then
        logger.Stop()
    end
    logger.Clear()
    BrainOfCatCharacterDB.calibrationCampaign = {
        schemaVersion = 1,
        campaignId = campaignDefinition.id,
        campaignRunId = NewRunID("campaign"),
        baseCampaignId = campaignDefinition.baseCampaignId,
        baseCampaignRunId = campaignDefinition.baseCampaignRunId,
        collectorRevision = campaignDefinition.collectorRevision,
        campaignMode = isRepair and "repair" or "full",
        repairAcceptedObservationCount = campaignDefinition.acceptedObservationCount,
        status = "running",
        stepIndex = 1,
        taskCount = table.getn(campaignDefinition.taskIDs),
        taskId = campaignDefinition.taskIDs[1],
        trial = 1,
        requiredTrials = taskCatalog[campaignDefinition.taskIDs[1]].requiredTrials,
        completedTasks = 0,
        completedTaskIds = {},
        processedTasks = 0,
        incompleteTaskIds = {},
        collectionPartial = false,
        collectionStatus = "collecting",
        phase12StrictAttempt = 0,
        phase12TaskIncomplete = false,
        originalMainHandItemID = originalMainHandItemID,
        originalMainHandItemLink = originalMainHandItemLink,
        originalMainHandBaseSpeed = originalMainHandBaseSpeed,
        originalOffHandItemID = originalOffHandItemID,
        originalOffHandItemLink = originalOffHandItemLink,
        originalOffHandBaseSpeed = originalOffHandBaseSpeed,
        originalStanceIndex = originalStanceIndex,
        testMainHandItemID = config.itemID,
        testMainHandItemLink = swordLink,
        testMainHandItemName = config.itemName,
        testMainHandBaseSpeed = config.baseSpeed,
        testMainHandWeaponSkillName = skillName,
        testMainHandWeaponSkillRank = skillRank,
        testMainHandWeaponSkillMaximum = skillMaximum,
        testMainHandSelectionRule = config.selectionRule,
        testMainHandHasElementalDamage = false,
        testMainHandHasChanceOnHit = true,
        knownDamageProcSpellID = config.knownDamageProcSpellID,
        externalHoldoutCandidateID = nil,
        fitPermitted = false,
        phase9CoverageCounts = NewPhase9CoverageCounts(),
        phase12ObservedSwings = 0,
        phase12BridgeAutoAttackPausedForDrain = false,
        deathWishUsed = false,
        recklessnessUsed = false,
        bloodrageUsed = false,
        deferredTaskIds = {},
        combatWarmupRequired = true,
        combatWarmupSatisfied = false,
        combatWarmupSequence = nil,
    }
    local campaign = EnsureCampaignDatabase()
    logger.Start()
    local marker = logger.RecordMarker(
        "CALIBRATION_CAMPAIGN_STARTED",
        CampaignMarkerDetails("started", {
            status = "running",
            taskCount = campaign.taskCount,
            campaignMode = campaign.campaignMode,
            repairAcceptedObservationCount = campaign.repairAcceptedObservationCount,
            telemetry = logger.GetTelemetryStatus(),
            originalMainHandItemID = originalMainHandItemID,
            originalMainHandItemLink = originalMainHandItemLink,
            originalMainHandBaseSpeed = originalMainHandBaseSpeed,
            originalOffHandItemID = originalOffHandItemID,
            originalOffHandItemLink = originalOffHandItemLink,
            originalOffHandBaseSpeed = originalOffHandBaseSpeed,
            originalStanceIndex = originalStanceIndex,
            testMainHandItemID = config.itemID,
            testMainHandItemLink = swordLink,
            testMainHandItemName = config.itemName,
            testMainHandBaseSpeed = config.baseSpeed,
            testMainHandWeaponSkillName = skillName,
            testMainHandWeaponSkillRank = skillRank,
            testMainHandWeaponSkillMaximum = skillMaximum,
            testMainHandSelectionRule = config.selectionRule,
            testMainHandHasElementalDamage = false,
            testMainHandHasChanceOnHit = true,
            knownDamageProcSpellID = config.knownDamageProcSpellID,
            externalHoldoutCandidateID = nil,
            fitPermitted = false,
            holdoutUse = "first_two_per_cell_identification_third_internal_holdout",
            identificationSamplesFitPermitted = true,
            internalHoldoutFitPermitted = false,
            allValidSamplesExcludeSameBatchKnownDamageProc = true,
            excludedPriorCampaigns = "phase1_phase2_phase3_phase4_phase5_phase6_phase7_phase8_phase9_phase10_phase11",
            bridgeSwordItemID = phase12BridgeSwordItemID,
            bridgeAxeItemID = phase12BridgeAxeItemID,
            dualMainHandItemID = phase12DualMainHandItemID,
            dualOffHandItemID = phase12DualOffHandItemID,
            battleShoutRemeasured = false,
            consumableActionsAllowed = false,
            respecRequiredRanksIncluded = false,
        })
    )
    campaign.startedSequence = marker.sequence
    PrintMessage((isRepair and "Phase12 最小修复" or "Phase12")
        .. "已锁定首把桥接武器" .. tostring(config.itemName) .. "(item "
        .. tostring(config.itemID) .. ")，基础速度=" .. tostring(config.baseSpeed)
        .. "，技能="
        .. tostring(skillName) .. " " .. tostring(skillRank) .. "/"
        .. tostring(skillMaximum) .. "。")
    PrintMessage((isRepair and "最小修复" or "单木桩流程") .. "已启动：共 "
        .. tostring(table.getn(campaignDefinition.taskIDs))
        .. (isRepair and " 个连续任务，只补12条桥接白字和7个动作链；"
            or " 个连续任务，绝不重跑 Phase1-11。多目标、受击和斩杀由独立证据承接；")
        .. "白字任务进入采样后只需挂机，其他阶段按游戏提示使用 BoC标定。")
    return StartCampaignStep(1)
end

local function RequestAutoAttack()
    local targetExists = UnitExists("target")
    local targetAttackable = targetExists
    if targetExists and type(UnitCanAttack) == "function" then
        targetAttackable = UnitCanAttack("player", "target")
    end
    if not targetExists or not targetAttackable then
        local now = GetTime()
        if not active.lastTargetPromptAt or now - active.lastTargetPromptAt >= 2 then
            active.lastTargetPromptAt = now
            PrintMessage("请先选择一个可攻击的木桩目标，再按 BoC标定 宏键。")
        end
        guideAction:SetText("先选择一个可攻击的木桩目标；选中后继续反复按 BoC标定 宏键。")
        return false
    end
    -- Cat2's cached combat flag follows enter/leave events, not the live
    -- Attack toggle.  After this calibration deliberately stops white swings
    -- while remaining in combat, its start helper can therefore be a no-op.
    -- Read and drive the real action button from this hardware callback,
    -- symmetrically with StopAutoAttackFromHardware().
    if type(IsAttackAction) == "function"
        and type(IsCurrentAction) == "function"
        and type(UseAction) == "function" then
        local actionSlot = 1
        while actionSlot <= 72 do
            if IsAttackAction(actionSlot) then
                local isCurrent = IsCurrentAction(actionSlot) and true or false
                if not isCurrent then
                    UseAction(actionSlot)
                end
                active.attackRequested = true
                PrintPrompt()
                return true
            end
            actionSlot = actionSlot + 1
        end
    end
    if active.attackRequested then
        return true
    end
    if type(AttackTarget) == "function" then
        AttackTarget()
        active.attackRequested = true
        PrintPrompt()
        return true
    elseif type(Cat2.StartAttack) == "function" then
        Cat2.StartAttack()
        active.attackRequested = true
        PrintPrompt()
        return true
    end
    PrintMessage("客户端没有可用的自动攻击入口；请先手动开启自动攻击。")
    return false
end

-- Called only from the /boccal hardware path.  Keeping the actual Cat2 call
-- here also prevents weapon-formula handlers from acquiring another upvalue.
local function StopAutoAttackFromHardware()
    -- Cat2.StopAttack() depends on Cat2.AutoAttack, which is updated by
    -- PLAYER_ENTER/LEAVE_COMBAT and can lag behind a hostile ability that has
    -- just restarted auto attack.  Contra's proven path reads the actual
    -- Attack action button instead, so prefer that observable state here.
    if type(IsAttackAction) == "function"
        and type(IsCurrentAction) == "function"
        and type(UseAction) == "function" then
        local actionSlot = 1
        while actionSlot <= 72 do
            if IsAttackAction(actionSlot) then
                local wasCurrent = IsCurrentAction(actionSlot) and true or false
                if wasCurrent then
                    UseAction(actionSlot)
                end
                active.attackRequested = false
                return true, wasCurrent
            end
            actionSlot = actionSlot + 1
        end
    end
    if type(Cat2) == "table" and type(Cat2.StopAttack) == "function" then
        Cat2.StopAttack()
        active.attackRequested = false
        return true, nil
    end
    return false, nil
end

local function CurrentMainHandRemaining()
    if type(Cat2.GetMainHandLeft) ~= "function" then
        return nil
    end
    local succeeded, remaining = pcall(Cat2.GetMainHandLeft)
    if succeeded and type(remaining) == "number" then
        return remaining
    end
    return nil
end

local function SlamWaitMessage(text)
    local now = GetTime()
    if not active.lastSlamWaitPromptAt or now - active.lastSlamWaitPromptAt >= 2 then
        active.lastSlamWaitPromptAt = now
        PrintMessage(text)
    end
    guideAction:SetText(text .. "；继续反复按同一个 BoC标定 宏键。")
end

local function SlamEvidenceFlag(seen)
    return seen and "有" or "缺"
end

local function SlamPendingEvidenceText()
    local rageEvidenceSeen = active.resourceAfterServerGoSeen
        or (active.resourceSnapshotSeen and active.rageAfter ~= nil)
    return "猛击已提交；等待证据：START=" .. SlamEvidenceFlag(active.slamStartSeen)
        .. "，GO=" .. SlamEvidenceFlag(active.serverGoSeen)
        .. "，结果=" .. SlamEvidenceFlag(active.resultSeen)
        .. "，怒气=" .. SlamEvidenceFlag(rageEvidenceSeen)
        .. "，下一主手=" .. SlamEvidenceFlag(active.nextMainHandSeen)
end

local function PreserveIncompleteSlamAttempt(reason)
    tasks.RecordDiagnostic({
        decision = "incomplete",
        code = reason,
        text = SlamPendingEvidenceText(),
        details = {
            slamStartSeen = active.slamStartSeen,
            serverGoSeen = active.serverGoSeen,
            resultSeen = active.resultSeen,
            resourceSeen = active.resourceAfterServerGoSeen
                or active.resourceSnapshotSeen,
            nextMainHandSeen = active.nextMainHandSeen,
        },
        distinct = true,
        writeMarker = false,
        announce = true,
    })
    logger.RecordMarker(
        "CALIBRATION_ATTEMPT_INCOMPLETE",
        MarkerDetails("slam_attempt_incomplete", {
            reason = reason,
            actionAttempt = active.actionAttempt,
            actionStartSequence = active.actionStartSequence,
            actionSeenAt = active.actionSeenAt,
            slamStartSeen = active.slamStartSeen,
            slamStartSequence = active.slamStartSequence,
            serverGoSeen = active.serverGoSeen,
            serverGoSequence = active.serverGoSequence,
            resultSeen = active.resultSeen,
            resultEvent = active.resultEvent,
            resultSequence = active.resultSequence,
            resultSpellID = active.resultSpellID,
            resourceSeen = active.resourceSeen,
            resourceEvent = active.resourceEvent,
            resourceSequence = active.resourceSequence,
            preGoResourceSeen = active.preGoResourceSeen,
            preGoResourceEvent = active.preGoResourceEvent,
            preGoResourceSequence = active.preGoResourceSequence,
            preGoRageAfter = active.preGoRageAfter,
            resourceSnapshotSeen = active.resourceSnapshotSeen,
            resourceSnapshotEvent = active.resourceSnapshotEvent,
            resourceSnapshotSequence = active.resourceSnapshotSequence,
            postGoRageSnapshotSequence = active.resourceSnapshotSeen
                and active.resourceSnapshotSequence or nil,
            resourceObservationSource = active.resourceAfterServerGoSeen
                and "resource_event"
                or (active.resourceSnapshotSeen and "state_snapshot" or nil),
            rageBefore = active.rageBefore,
            rageAfter = active.rageAfter,
            rageAfterSource = active.rageAfterSource,
            nextMainHandSeen = active.nextMainHandSeen,
            nextMainHandSequence = active.nextMainHandSequence,
        })
    )
end

local function HandlePendingSlamAttempt()
    local now = GetTime()
    if not active.actionSeenAt then
        active.actionSeenAt = now
    end
    local elapsed = now - active.actionSeenAt
    local evidenceText = SlamPendingEvidenceText()
    tasks.RecordDiagnostic({
        decision = "pending",
        code = "waiting_typed_evidence",
        text = evidenceText,
        details = {
            slamStartSeen = active.slamStartSeen,
            serverGoSeen = active.serverGoSeen,
            resultSeen = active.resultSeen,
            resourceSeen = active.resourceAfterServerGoSeen
                or active.resourceSnapshotSeen,
            nextMainHandSeen = active.nextMainHandSeen,
            elapsed = elapsed,
        },
        writeMarker = true,
        announce = false,
    })
    if elapsed >= 8 then
        PreserveIncompleteSlamAttempt("typed_evidence_timeout")
        ResetSlamAttemptForRetry()
        PrintMessage(evidenceText .. "；等待超过 8 秒，观测已保留，本轮自动解锁重试。")
        PrintPrompt()
        return false
    end
    if not active.lastSlamPendingPromptAt
        or now - active.lastSlamPendingPromptAt >= 2 then
        active.lastSlamPendingPromptAt = now
        PrintMessage(evidenceText .. "。")
    end
    guideAction:SetText(evidenceText .. "；不要重复施法，继续按宏键可查看进度。")
    return true
end

local function FindLearnedSlam()
    if type(GetSpellName) ~= "function" then
        return nil, nil
    end

    local bookType = BOOKTYPE_SPELL or "spell"
    local selectedIndex = nil
    local selectedRank = nil
    local spellIndex = 1
    while spellIndex <= 1024 do
        local spellName, spellRank = GetSpellName(spellIndex, bookType)
        if not spellName then
            break
        end
        if spellName == "猛击" then
            -- 技能书按等级排列；保留最后一个同名条目即当前最高已学等级。
            selectedIndex = spellIndex
            selectedRank = spellRank
        end
        spellIndex = spellIndex + 1
    end
    return selectedIndex, selectedRank
end

local function EnsurePhase3RavagerRank()
    local rank, source, talentName = CurrentRavagerRank()
    active.ravagerRank = rank
    active.ravagerRankSource = source
    active.ravagerTalentName = talentName
    active.expectedRageCost = rank and (20 - rank) or nil
    if rank == nil then
        Phase3WaitMessage("无法从天赋 API 读取狂暴系第 11 项；本次不会提交技能")
        return false
    end
    if rank ~= 2 then
        Phase3WaitMessage(
            "当前碾碎/Ravager 等级=" .. tostring(rank)
            .. "，本阶段要求 2/3；本次不会提交技能"
        )
        return false
    end
    return true
end

local function RecordBloodthirstArmorSetupRejection(reason, extra)
    local targetGUID = extra and extra.targetGUID or nil
    local targetArmor = extra and extra.targetArmor or nil
    local observedStacks = extra and extra.observedSunderStacks or nil
    local rejectionKey = tostring(reason)
        .. ":" .. tostring(targetGUID)
        .. ":" .. tostring(targetArmor)
        .. ":" .. tostring(observedStacks)
    local now = GetTime()
    if active.lastArmorSetupRejectionKey == rejectionKey
        and active.lastArmorSetupRejectionAt
        and now - active.lastArmorSetupRejectionAt < 2 then
        return
    end
    active.lastArmorSetupRejectionKey = rejectionKey
    active.lastArmorSetupRejectionAt = now
    local details = {
        reason = reason,
        targetGUID = targetGUID,
        targetArmor = targetArmor,
        observedSunderStacks = observedStacks,
        plannedSunderStacks = active.plannedSunderStacks,
        attackPower = extra and extra.attackPower or nil,
        expectedAttackPower = active.referenceAttackPower,
        expectedTargetArmor = active.armorBySunderStacks
            and active.armorBySunderStacks[tostring(active.plannedSunderStacks)] or nil,
        baselineTargetArmor = active.baselineTargetArmor,
        referenceTargetGUID = active.referenceTargetGUID,
        mainHandItemID = extra and extra.mainHandItemID or nil,
        expectedMainHandItemID = extra and extra.expectedMainHandItemID
            or active.referenceMainHandItemID,
    }
    tasks.RecordDiagnostic({
        decision = "rejected",
        code = reason,
        details = details,
        writeMarker = false,
        announce = true,
    })
    local markerPhase = "bloodthirst_armor_setup_rejected"
    if active.task.completionKind == "white_swing_rage_formula_holdout" then
        markerPhase = "white_swing_rage_formula_holdout_setup_rejected"
    elseif active.task.completionKind == "white_swing_rage_two_hand_identification" then
        markerPhase = "white_swing_rage_two_hand_identification_setup_rejected"
    elseif active.task.completionKind == "white_swing_rage_two_hand_external_holdout" then
        markerPhase = "white_swing_rage_two_hand_external_holdout_setup_rejected"
    elseif active.task.completionKind == "white_swing_rage_armor_strata" then
        markerPhase = "white_swing_rage_armor_setup_rejected"
    end
    logger.RecordMarker(
        "CALIBRATION_SAMPLE_REJECTED",
        MarkerDetails(markerPhase, details)
    )
end

local function PreviousBloodthirstArmorStack(stacks)
    local index = 1
    while index <= table.getn(bloodthirstArmorSunderStackPlan) do
        if bloodthirstArmorSunderStackPlan[index] == stacks then
            return bloodthirstArmorSunderStackPlan[index - 1]
        end
        index = index + 1
    end
    return nil
end

local function HandleWhiteRageSamplingOneKey(rage)
    local twoHandConfig = TwoHandWhiteRageConfig(active.task.completionKind)
    if IsPhase12BridgeKind(active.task.completionKind)
        and active.whiteSamplingArmed then
        tasks.SetPhase12BridgeGuide(
            "白字连续采样正在运行；本次按键不会施放技能或改变队列。",
            "保持自动攻击即可；等待普通/暴击自动记录，现在无需按宏。"
        )
        return
    end
    if twoHandConfig and twoHandConfig.combatWarmup then
        active.whiteSamplingArmed = false
        if not active.combatWarmupSequence then
            if not active.combatWarmupWaitMarkerSeen then
                active.combatWarmupWaitMarkerSeen = true
                logger.RecordMarker(
                    "CALIBRATION_COMBAT_GATE",
                    MarkerDetails(twoHandConfig.phaseLabel .. "_waiting_for_combat_warmup", {
                        combatWarmupRequired = true,
                        combatWarmupSatisfied = false,
                        swingInCombat = false,
                        combatGateSource = "UnitAffectingCombat+record.state.inCombat",
                    })
                )
            end
            if IsPhase12BridgeKind(active.task.completionKind) then
                tasks.SetPhase12BridgeGuide(
                    "保持自动攻击；本轮第一个主手白字只做暖机，之后会自动开始连续采样。",
                    "等待第一个主手白字完成暖机；之后自动挂机，无需按宏。"
                )
            else
                Phase3WaitMessage("保持自动攻击；本轮第一个主手白字只做暖机，绝不会计入 "
                    .. tostring(active.requiredTrials) .. " 个样本")
            end
            return
        end
        local playerInCombat = type(UnitAffectingCombat) == "function"
            and UnitAffectingCombat("player") and true or false
        if not playerInCombat then
            if active.combatGateLastState ~= false then
                active.combatGateLastState = false
                logger.RecordMarker(
                    "CALIBRATION_COMBAT_GATE",
                    MarkerDetails(twoHandConfig.phaseLabel .. "_waiting_for_combat_state", {
                        combatWarmupRequired = true,
                        combatWarmupSatisfied = false,
                        combatWarmupSequence = active.combatWarmupSequence,
                        swingInCombat = false,
                        combatGateSource = "UnitAffectingCombat",
                    })
                )
            end
            if IsPhase12BridgeKind(active.task.completionKind) then
                tasks.SetPhase12BridgeGuide(
                    "暖机白字已丢弃，但当前尚未进入战斗；保持自动攻击后会自动继续。",
                    "保持自动攻击并进入战斗；系统自动恢复，无需按宏。"
                )
            else
                Phase3WaitMessage("暖机白字已丢弃，但当前尚未进入战斗；保持自动攻击后继续按键")
            end
            return
        end
        if not active.combatWarmupSatisfied then
            active.combatWarmupSatisfied = true
            active.combatGateLastState = true
            SaveActiveCampaignProgress()
            logger.RecordMarker(
                "CALIBRATION_COMBAT_GATE",
                MarkerDetails(twoHandConfig.phaseLabel .. "_combat_gate_passed", {
                    combatWarmupRequired = true,
                    combatWarmupSatisfied = true,
                    combatWarmupSequence = active.combatWarmupSequence,
                    swingInCombat = true,
                    combatGateSource = "UnitAffectingCombat",
                })
            )
        end
    end
    if active.whiteDrainPending then
        if IsPhase12BridgeKind(active.task.completionKind) then
            tasks.SetPhase12BridgeGuide(
                "降怒顺劈斩已排队；等待 next-swing 结果与怒气更新。",
                "等待本次降怒完成；不要重复按宏，随后自动恢复采样。"
            )
        else
            Phase3WaitMessage("降怒顺劈斩已排队；等待 next-swing 结果与怒气更新")
        end
        return
    end
    if active.whiteSamplePending then
        if IsPhase12BridgeKind(active.task.completionKind) then
            tasks.SetPhase12BridgeGuide(
                "已看到主手白字；正在等待随后 UNIT_RAGE。",
                "等待怒气更新；无需按宏，完成后自动收下一刀。"
            )
        else
            Phase3WaitMessage("已看到主手白字；等待随后 UNIT_RAGE")
        end
        return
    end
    if IsPhase12BridgeKind(active.task.completionKind) then
        active.phase12BridgePassiveEnabled = true
        active.phase12BridgePassiveStratum = active.plannedSunderStacks
    end
    if IsPhase12BridgeKind(active.task.completionKind)
        and tonumber(active.plannedSunderStacks) == 5
        and (tasks.Phase12BridgeRageIsCapped(rage)
            or (active.phase12BridgeNeedsDrain == true
                and rage > whiteRageSafeThreshold)) then
        active.whiteSamplingArmed = false
        active.phase12BridgeNeedsDrain = true
        active.phase12BridgeWaitReason = "battle_shout_drain"
        SaveActiveCampaignProgress()
        tasks.SetPhase12BridgeGuide(
            "当前是五层破甲档且怒气=" .. tostring(rage)
                .. "；必须先保持停攻并安全降怒，不会排队顺劈。",
            "继续按 BoC标定；系统用战斗怒吼降怒，仅在五层临期时刷新破甲。"
        )
        return
    end
    if (IsPhase12BridgeKind(active.task.completionKind)
            and (tasks.Phase12BridgeRageIsCapped(rage)
                or (active.phase12BridgeNeedsDrain == true
                    and rage > whiteRageSafeThreshold)))
        or (not IsPhase12BridgeKind(active.task.completionKind)
            and rage > whiteRageSafeThreshold) then
        active.whiteSamplingArmed = false
        active.whiteDrainPending = true
        active.phase12BridgeNeedsDrain =
            IsPhase12BridgeKind(active.task.completionKind)
        active.phase12BridgeWaitReason = "rage_drain_pending"
        logger.RecordMarker(
            "CALIBRATION_ACTION_REQUESTED",
            MarkerDetails("white_rage_drain_requested", {
                reason = IsPhase12BridgeKind(active.task.completionKind)
                    and (tasks.Phase12BridgeRageIsCapped(rage)
                        and "rage_capped" or "rage_recovery_headroom")
                    or "rage_above_safe_threshold",
                rage = rage,
                safeThreshold = whiteRageSafeThreshold,
                expectedRageCost = active.expectedRageCost,
                castRequestPath = "CastSpellByName",
            })
        )
        CastSpellByName("顺劈斩")
        return
    end
    if IsPhase12BridgeKind(active.task.completionKind) then
        active.phase12BridgeNeedsDrain = false
        tasks.TryArmPhase12BridgePassive("hardware_setup_completed")
        return
    end
    if IsWhiteRageWeaponKind(active.task.completionKind) then
        local mainHandSpeed = nil
        if type(UnitAttackSpeed) == "function" then
            mainHandSpeed = UnitAttackSpeed("player")
        end
        active.whiteArmMainHandSpeed = tonumber(mainHandSpeed)
        active.whiteArmFlurryActive = RefreshFlurryState()
        active.whiteArmFlurryStacks = CurrentFlurryStacks()
        active.phase7LastSpellDamageSequence = nil
        active.phase7LastSpellDamageTime = nil
        active.phase7LastSpellDamageID = nil
        active.phase7LastUnexpectedEnergizeSequence = nil
        active.phase7LastUnexpectedEnergizeTime = nil
        active.phase7LastUnexpectedEnergizeID = nil
    end
    active.whiteSamplingArmed = true
    Phase3WaitMessage(
        "当前怒气 " .. tostring(rage) .. "，低于安全阈值 "
        .. tostring(whiteRageSafeThreshold)
        .. "；本次不施法，只等下一次未排队主手白字"
    )
end

-- Weapon-formula campaigns keep hardware actions in a table function so tasks.OneKey()
-- does not accumulate another large set of local upvalues on Vanilla Lua.
function tasks.HandlePhase7OneKey(rage)
    local kind = active.task.completionKind
    local currentItemID, currentItemLink, currentBaseSpeed = CurrentMainHandIdentity()
    local testItemID = WhiteRageWeaponItemID(kind)
    local testBaseSpeed = WhiteRageWeaponBaseSpeed(kind)
    local phaseName = active.campaignID
        == "warrior_white_swing_rage_two_hand_external_holdout_phase11"
        and "phase11"
        or (active.campaignID and tasks.CampaignDefinition(active.campaignID)
            and "phase12"
        or (active.campaignID == "warrior_white_swing_rage_clean_weapon_phase8"
            and "phase8" or "phase7"))

    if kind == "restore_calibration_weapon" then
        if currentItemID == active.originalMainHandItemID
            and (not active.originalMainHandBaseSpeed
                or (currentBaseSpeed
                    and math.abs(currentBaseSpeed - active.originalMainHandBaseSpeed) <= 0.01)) then
            active.sampleMainHandItemID = currentItemID
            active.sampleMainHandItemLink = currentItemLink
            active.sampleMainHandBaseSpeed = currentBaseSpeed
            active.equipPendingItemID = nil
            SaveActiveCampaignProgress()
            logger.RecordMarker(
                "CALIBRATION_WEAPON_RESTORE_CONFIRMED",
                MarkerDetails(phaseName .. "_original_weapon_restored", {
                    originalMainHandItemID = active.originalMainHandItemID,
                    originalMainHandItemLink = active.originalMainHandItemLink,
                    originalMainHandBaseSpeed = active.originalMainHandBaseSpeed,
                    restoredMainHandItemID = currentItemID,
                    restoredMainHandItemLink = currentItemLink,
                    restoredMainHandBaseSpeed = currentBaseSpeed,
                })
            )
            CompleteTrial(
                "已恢复标定前主手 item=" .. tostring(currentItemID)
                    .. "，基础速度=" .. tostring(currentBaseSpeed),
                nil,
                "automatic_hardware_verified"
            )
            return
        end
        local requested, reason, itemLink = EquipBagItemAsMainHand(active.originalMainHandItemID)
        if not requested then
            if reason == "missing" then
                Phase3WaitMessage("背包中没有找到标定前主手 item="
                    .. tostring(active.originalMainHandItemID) .. "；请勿移动或出售该武器")
            elseif reason == "cursor_busy" then
                Phase3WaitMessage("鼠标上正拿着物品；先放回背包，再按同一个键")
            else
                Phase3WaitMessage("当前客户端不能自动装备原主手；原因=" .. tostring(reason))
            end
            return
        end
        active.equipPendingItemID = active.originalMainHandItemID
        SaveActiveCampaignProgress()
        logger.RecordMarker(
            "CALIBRATION_WEAPON_SWAP_REQUESTED",
            MarkerDetails(phaseName .. "_restore_weapon_requested", {
                fromMainHandItemID = currentItemID,
                toMainHandItemID = active.originalMainHandItemID,
                toMainHandItemLink = itemLink,
                actionRequestPath = "PickupContainerItem+EquipCursorItem",
            })
        )
        Phase3WaitMessage("已请求换回原主手；下一次按键会核对物品 ID 与基础速度")
        return
    end

    if not IsWhiteRageWeaponKind(kind) then
        PrintMessage("武器判别一键处理器收到未知任务：" .. tostring(active.task.id))
        return
    end

    if currentItemID ~= testItemID then
        local requested, reason, itemLink = EquipBagItemAsMainHand(testItemID)
        if not requested then
            if reason == "missing" then
                Phase3WaitMessage("背包中没有找到测试武器 item=" .. tostring(testItemID))
            elseif reason == "cursor_busy" then
                Phase3WaitMessage("鼠标上正拿着物品；先放回背包，再按同一个键")
            else
                Phase3WaitMessage("当前客户端不能自动装备测试武器；原因=" .. tostring(reason))
            end
            return
        end
        active.equipPendingItemID = testItemID
        SaveActiveCampaignProgress()
        logger.RecordMarker(
            "CALIBRATION_WEAPON_SWAP_REQUESTED",
            MarkerDetails(phaseName .. "_test_weapon_requested", {
                fromMainHandItemID = currentItemID,
                toMainHandItemID = testItemID,
                toMainHandItemLink = itemLink,
                toMainHandBaseSpeed = testBaseSpeed,
                actionRequestPath = "PickupContainerItem+EquipCursorItem",
            })
        )
        Phase3WaitMessage("已在战斗中请求装备 " .. tostring(active.testMainHandItemName or itemLink)
            .. "（" .. tostring(testBaseSpeed) .. " 速度）；下一次按键会核对后开始采样")
        return
    end
    if not currentBaseSpeed
        or math.abs(currentBaseSpeed - testBaseSpeed) > 0.01 then
        Phase3WaitMessage("测试武器物品正确，但读到基础速度="
            .. tostring(currentBaseSpeed) .. "；等待物品信息稳定后重试")
        return
    end
    if active.referenceMainHandItemID ~= currentItemID or active.equipPendingItemID then
        active.referenceMainHandItemID = currentItemID
        active.referenceMainHandItemLink = currentItemLink
        active.referenceMainHandBaseSpeed = currentBaseSpeed
        active.testMainHandItemID = currentItemID
        active.testMainHandItemLink = currentItemLink
        active.testMainHandBaseSpeed = currentBaseSpeed
        active.equipPendingItemID = nil
        SaveActiveCampaignProgress()
        logger.RecordMarker(
            "CALIBRATION_WEAPON_SWAP_CONFIRMED",
            MarkerDetails(phaseName .. "_test_weapon_confirmed", {
                testMainHandItemID = currentItemID,
                testMainHandItemLink = currentItemLink,
                testMainHandBaseSpeed = currentBaseSpeed,
            })
        )
        PrintMessage("已确认测试主手 " .. tostring(active.testMainHandItemName or currentItemLink)
            .. "(item " .. tostring(currentItemID) .. ")，基础速度="
            .. tostring(currentBaseSpeed) .. "。")
    end

    if not RequestAutoAttack() or not EnsurePhase3RavagerRank() then
        return
    end
    local targetGUID = CurrentTargetIdentityAndArmor()
    if not targetGUID then
        Phase3WaitMessage("无法读取当前目标 GUID；本次不会进入白字采样")
        return
    end
    if active.referenceTargetGUID and targetGUID ~= active.referenceTargetGUID then
        Phase3WaitMessage("目标已改变；请重新选中本阶段开始时锁定的同一木桩")
        return
    end
    if not active.referenceTargetGUID then
        active.referenceTargetGUID = targetGUID
        SaveActiveCampaignProgress()
    end

    if not active.phase7RawProbeSeen then
        local probe = logger.RecordMarker(
            "CALIBRATION_RAW_RAGE_PROBE",
            MarkerDetails(phaseName .. "_raw_rage_probe", {
                expectedRawScale = 10,
                source = "Nampower.GetUnitField(power2,maxPower2)",
            })
        )
        active.phase7RawProbeSeen = true
        local observedScale = probe and probe.state
            and tonumber(probe.state.rageRawScale) or nil
        if observedScale == 10 then
            PrintMessage("已确认 Nampower 底层怒气精度=0.1。")
        else
            PrintMessage("Nampower 原始怒气比例=" .. tostring(observedScale)
                .. "；日志仍保留，后台会按实际比例判定。")
        end
    end

    if not active.whiteDrainPending and not active.whiteSamplePending
        and rage <= whiteRageSafeThreshold then
        local counts = active.phase7CoverageCounts or NewPhase7CoverageCounts()
        local mustCancelFlurry = kind == "white_swing_rage_low_damage_speed"
            or (tonumber(counts.noncritical_no_flurry) or 0) < phase7SamplesPerQuota
        if mustCancelFlurry and RefreshFlurryState() then
            if type(Cat2.CancelBuffByName) ~= "function" then
                Phase3WaitMessage("需要无乱舞样本，但当前没有可用的自动取消 Buff 入口")
                return
            end
            logger.RecordMarker(
                "CALIBRATION_ACTION_REQUESTED",
                MarkerDetails(phaseName .. "_flurry_cancel_requested", {
                    actionRequestPath = "Cat2.CancelBuffByName",
                    coverageNoncriticalNoFlurry = counts.noncritical_no_flurry or 0,
                })
            )
            Cat2.CancelBuffByName("乱舞")
            Phase3WaitMessage("已取消乱舞以补无乱舞样本；继续按同一个键")
            return
        end
    end
    HandleWhiteRageSamplingOneKey(rage)
end

-- Every action in this handler is reached from /boccal press, preserving the
-- Vanilla hardware-event requirement while keeping tasks.OneKey() compact.
local function HandleBloodthirstArmorOneKey(rage)
    local twoHandConfig = TwoHandWhiteRageConfig(active.task.completionKind)
    local isFormulaHoldout = active.task.completionKind == "white_swing_rage_formula_holdout"
        or twoHandConfig ~= nil
    local phaseLabel = twoHandConfig and twoHandConfig.phaseLabel or "phase9"
    local isWhiteRageArmor = active.task.completionKind == "white_swing_rage_armor_strata"
        or isFormulaHoldout
    if isFormulaHoldout then
        if type(active.task.repairSunderPlan) == "table"
            and active.task.repairSunderPlan[active.trial] ~= nil then
            active.plannedSunderStacks = active.task.repairSunderPlan[active.trial]
        else
            active.plannedSunderStacks = (tonumber(active.trial) or 1)
                <= twoHandConfig.samplesPerQuota * 2 and 0 or 5
        end
        active.stratum = "sunder_" .. tostring(active.plannedSunderStacks)
    elseif isWhiteRageArmor then
        active.plannedSunderStacks = WhiteRageArmorSunderStacks(active.trial)
        active.stratum = WhiteRageArmorStratum(active.trial)
    else
        active.plannedSunderStacks = BloodthirstArmorSunderStacks(active.trial)
        active.stratum = BloodthirstArmorStratum(active.trial)
    end
    if type(active.armorBySunderStacks) ~= "table" then
        active.armorBySunderStacks = {}
    end
    if IsPhase12BridgeKind(active.task.completionKind)
        and (active.whiteSamplePending == true
            or active.phase12BridgeAcceptancePending == true) then
        tasks.SetPhase12BridgeGuide(
            active.phase12BridgeAcceptancePending == true
                and "白字与怒气更新已收到，正在完成 100ms 同批结算；本次按键没有执行动作。"
                or "已捕获主手白字，正在等待对应怒气更新；本次按键没有执行动作。",
            "保持自动攻击并松开宏键；系统会自动记录或说明拒绝原因。"
        )
        return
    end
    if IsPhase12BridgeKind(active.task.completionKind)
        and tonumber(active.plannedSunderStacks) == 5
        and (tasks.Phase12BridgeRageIsCapped(rage)
            or (active.phase12BridgeAutoAttackPausedForDrain == true
                and rage > whiteRageSafeThreshold)) then
        local stopAvailable, stoppedCurrentAttack = StopAutoAttackFromHardware()
        if not stopAvailable then
            tasks.SetPhase12BridgeGuide(
                "五层档满怒恢复需要先暂停自动攻击，但当前没有可用的攻击动作栏/Cat2 入口。",
                "确认动作栏中有“攻击”按钮且 Cat2 已加载，再按一次 BoC标定。"
            )
            return
        end
        if active.phase12BridgeAutoAttackPausedForDrain ~= true then
            active.whiteSamplingArmed = false
            active.phase12BridgeNeedsDrain = true
            active.phase12BridgeAutoAttackPausedForDrain = true
            active.phase12BridgeWaitReason = "battle_shout_drain"
            logger.RecordMarker(
                "CALIBRATION_BRIDGE_AUTO_ATTACK_PAUSED",
                MarkerDetails("phase12_bridge_auto_attack_paused_for_drain", {
                    rage = rage,
                    safeThreshold = whiteRageSafeThreshold,
                    plannedSunderStacks = active.plannedSunderStacks,
                    stopAttackRequestPath = "IsAttackAction+UseAction_or_Cat2.StopAttack",
                    pausedForDrain = true,
                })
            )
            SaveActiveCampaignProgress()
            tasks.SetPhase12BridgeGuide(
                "当前怒气=" .. tostring(rage) .. "；已先暂停自动攻击，后续安全降怒不会再被白字回怒抵消。",
                "继续按 BoC标定：插件会保持停攻并用战斗怒吼降到 "
                    .. tostring(whiteRageSafeThreshold)
                    .. " 或以下，然后只恢复一次自动攻击。"
            )
            return
        end
        if stoppedCurrentAttack then
            logger.RecordMarker(
                "CALIBRATION_BRIDGE_AUTO_ATTACK_RESTOPPED",
                MarkerDetails("phase12_bridge_auto_attack_restopped_for_recovery", {
                    rage = rage,
                    safeThreshold = whiteRageSafeThreshold,
                    plannedSunderStacks = active.plannedSunderStacks,
                    stopAttackRequestPath = "IsAttackAction+UseAction",
                    pausedForDrain = true,
                })
            )
            SaveActiveCampaignProgress()
            tasks.SetPhase12BridgeGuide(
                "检测到自动攻击仍在运行；已通过动作栏真实状态关闭。",
                "继续按 BoC标定；后续优先用不启动攻击的战斗怒吼安全降怒。"
            )
            return
        end
    end
    if isFormulaHoldout then
        local testItemID = twoHandConfig.itemID
        local testItemName = twoHandConfig.itemName
        local testBaseSpeed = twoHandConfig.baseSpeed
        local skillFamily = twoHandConfig.skillFamily
        local skillLabel = twoHandConfig.skillLabel
        local currentItemID, currentItemLink, currentBaseSpeed = CurrentMainHandIdentity()
        if currentItemID ~= testItemID then
            local requested, reason, itemLink = EquipBagItemAsMainHand(testItemID)
            if not requested then
                if reason == "missing" then
                    Phase5WaitMessage("背包中没有找到" .. tostring(testItemName)
                        .. "(item " .. tostring(testItemID) .. ")")
                elseif reason == "cursor_busy" then
                    Phase5WaitMessage("鼠标上正拿着物品；先放回背包，再按同一个键")
                else
                    Phase5WaitMessage("当前客户端不能自动装备" .. tostring(testItemName)
                        .. "；原因=" .. tostring(reason))
                end
                return
            end
            active.equipPendingItemID = testItemID
            SaveActiveCampaignProgress()
            logger.RecordMarker(
                "CALIBRATION_WEAPON_SWAP_REQUESTED",
                MarkerDetails(phaseLabel .. "_test_weapon_requested", {
                    fromMainHandItemID = currentItemID,
                    toMainHandItemID = testItemID,
                    toMainHandItemLink = itemLink,
                    toMainHandBaseSpeed = testBaseSpeed,
                    actionRequestPath = "PickupContainerItem+EquipCursorItem",
                })
            )
            Phase5WaitMessage("已请求装备" .. tostring(testItemName) .. "；下一次按键核对后继续")
            return
        end
        if not currentBaseSpeed
            or math.abs(currentBaseSpeed - testBaseSpeed) > 0.01 then
            Phase5WaitMessage(tostring(testItemName) .. "基础速度读数=" .. tostring(currentBaseSpeed)
                .. "，等待物品信息稳定到 " .. tostring(testBaseSpeed))
            return
        end
        local skillName, skillRank, skillMaximum = CurrentFullWeaponSkill(skillFamily)
        if not skillName or not skillRank or not skillMaximum
            or (twoHandConfig.requireMaxSkill ~= false and skillRank < skillMaximum) then
            Phase5WaitMessage(tostring(skillLabel) .. "技能不可用于本阶段：" .. tostring(skillName or skillLabel)
                .. " " .. tostring(skillRank or "未知") .. "/" .. tostring(skillMaximum or "未知"))
            return
        end
        if twoHandConfig.lockSkill ~= false and active.testMainHandWeaponSkillName
            and (skillName ~= active.testMainHandWeaponSkillName
                or skillRank ~= active.testMainHandWeaponSkillRank
                or skillMaximum ~= active.testMainHandWeaponSkillMaximum) then
            Phase5WaitMessage(tostring(skillLabel) .. "技能已从锁定值漂移；恢复到 "
                .. tostring(active.testMainHandWeaponSkillRank) .. "/"
                .. tostring(active.testMainHandWeaponSkillMaximum) .. " 后继续")
            return
        end
        if active.referenceMainHandItemID ~= currentItemID or active.equipPendingItemID then
            active.referenceMainHandItemID = currentItemID
            active.referenceMainHandItemLink = currentItemLink
            active.referenceMainHandBaseSpeed = currentBaseSpeed
            active.testMainHandItemID = currentItemID
            active.testMainHandItemLink = currentItemLink
            active.testMainHandBaseSpeed = currentBaseSpeed
            active.testMainHandWeaponSkillName = skillName
            active.testMainHandWeaponSkillRank = skillRank
            active.testMainHandWeaponSkillMaximum = skillMaximum
            active.equipPendingItemID = nil
            SaveActiveCampaignProgress()
            logger.RecordMarker(
                "CALIBRATION_WEAPON_SWAP_CONFIRMED",
                MarkerDetails(phaseLabel .. "_test_weapon_confirmed", {
                    testMainHandItemID = currentItemID,
                    testMainHandItemLink = currentItemLink,
                    testMainHandBaseSpeed = currentBaseSpeed,
                    testMainHandWeaponSkillName = skillName,
                    testMainHandWeaponSkillRank = skillRank,
                    testMainHandWeaponSkillMaximum = skillMaximum,
                })
            )
            PrintMessage("已确认" .. tostring(testItemName) .. "，基础速度=" .. tostring(currentBaseSpeed)
                .. "，" .. tostring(skillName) .. " " .. tostring(skillRank)
                .. "/" .. tostring(skillMaximum) .. "。")
        end
    end
    if not isWhiteRageArmor and active.actionSeen then
        local elapsed = active.actionSeenAt and (GetTime() - active.actionSeenAt) or 0
        tasks.RecordDiagnostic({
            decision = "pending",
            code = "waiting_typed_evidence",
            text = "嗜血等待证据：GO=" .. (active.serverGoSeen and "有" or "缺")
                .. "，结果=" .. (active.resultSeen and "有" or "缺"),
            details = {
                serverGoSeen = active.serverGoSeen,
                resultSeen = active.resultSeen,
                elapsed = elapsed,
                plannedSunderStacks = active.plannedSunderStacks,
            },
            writeMarker = true,
            announce = false,
        })
        if elapsed < 8 then
            Phase5WaitMessage(
                "嗜血已提交；等待证据：GO="
                    .. (active.serverGoSeen and "有" or "缺")
                    .. "，结果=" .. (active.resultSeen and "有" or "缺")
            )
            return
        end
        tasks.RecordDiagnostic({
            decision = "incomplete",
            code = "typed_evidence_timeout",
            text = "嗜血等待超过8秒；缺失 GO="
                .. tostring(not active.serverGoSeen)
                .. "，结果=" .. tostring(not active.resultSeen),
            details = {
                serverGoSeen = active.serverGoSeen,
                resultSeen = active.resultSeen,
                actionStartSequence = active.actionStartSequence,
                plannedSunderStacks = active.plannedSunderStacks,
            },
            distinct = true,
            writeMarker = false,
            announce = true,
        })
        logger.RecordMarker(
            "CALIBRATION_ATTEMPT_INCOMPLETE",
            MarkerDetails("bloodthirst_armor_attempt_incomplete", {
                reason = "typed_evidence_timeout",
                actionAttempt = active.actionAttempt,
                actionStartSequence = active.actionStartSequence,
                serverGoSeen = active.serverGoSeen,
                serverGoSequence = active.serverGoSequence,
                resultSeen = active.resultSeen,
                resultEvent = active.resultEvent,
                resultSequence = active.resultSequence,
                requestedAttackPower = active.requestedAttackPower,
                requestedTargetArmor = active.requestedTargetArmor,
                requestedTargetGUID = active.requestedTargetGUID,
                plannedSunderStacks = active.plannedSunderStacks,
                stratum = active.stratum,
            })
        )
        ResetBloodthirstArmorAttemptForRetry()
        Phase5WaitMessage("嗜血证据等待超过 8 秒；本次已保留并自动解锁重试")
    end

    local procVisible, procStacks, procScanSource = VisibleKnownProcAura(
        twoHandConfig and twoHandConfig.knownProcAuraSpellID,
        twoHandConfig and twoHandConfig.knownProcAuraTexture,
        true
    )
    local procScanTime = GetTime()
    local procAuraDuration = twoHandConfig
        and tonumber(twoHandConfig.knownProcAuraDuration) or 10
    if procVisible then
        active.phase12BridgeProcAuraActive = true
        active.phase12BridgeProcAuraStacks = procStacks
        active.phase12BridgeProcScanSource = procScanSource
        active.phase12BridgeProcRemovalObserved = false
        if not active.phase12BridgeProcAuraNotBefore then
            active.phase12BridgeProcAuraNotBefore = procScanTime + procAuraDuration
        end
    elseif twoHandConfig and twoHandConfig.knownProcAuraSpellID
        and active.phase12BridgeProcAuraActive
        and (active.phase12BridgeProcRemovalObserved
            or (active.phase12BridgeProcAuraNotBefore
                and procScanTime >= active.phase12BridgeProcAuraNotBefore)) then
        local clearSource = active.phase12BridgeProcRemovalObserved
            and "explicit_removal_scan" or "duration_scan"
        active.phase12BridgeProcAuraActive = false
        active.phase12BridgeProcAuraStacks = 0
        active.phase12BridgeProcAuraNotBefore = nil
        active.phase12BridgeProcRemovalObserved = true
        if active.phase12BridgeWaitReason == "known_proc_21153" then
            active.phase12BridgeWaitReason = nil
        end
        logger.RecordMarker(
            "CALIBRATION_BRIDGE_PROC_AURA_STATE",
            MarkerDetails("phase12_bridge_proc_aura_removed", {
                procAuraSpellID = twoHandConfig.knownProcAuraSpellID,
                procAuraActive = false,
                source = clearSource,
                sourceEvent = clearSource,
                scanSource = procScanSource,
            })
        )
        SaveActiveCampaignProgress()
    end
    if IsPhase12BridgeKind(active.task.completionKind)
        and tasks.CancelPhase12BridgeImpactBuffsFromHardware(
            "hardware_impact_buff_fallback"
        ) then
        return
    end
    if twoHandConfig and twoHandConfig.knownProcAuraSpellID
        and active.phase12BridgeProcAuraActive then
        tasks.SetPhase12BridgeGuide("测试武器特效仍在："
            .. tostring(twoHandConfig.knownProcAuraSpellID)
            .. "，层数=" .. tostring(active.phase12BridgeProcAuraStacks or 0)
            .. "；不会锁定环境或收样本。",
            "保持自动攻击；测试武器特效完全移除且环境恢复后自动继续采样。")
        return
    end
    if IsPhase12BridgeKind(active.task.completionKind)
        and active.phase12BridgePassiveEnabled == true
        and (active.phase12BridgeWaitReason == "flurry"
            or active.phase12BridgeWaitReason == "known_proc_21153"
            or active.phase12BridgeWaitReason == "transient_buff_20007") then
        if tasks.CancelPhase12BridgeImpactBuffsFromHardware(
            "hardware_pause_buff_fallback"
        ) then
            return
        end
        if tasks.TryArmPhase12BridgePassive("hardware_pause_state_check") then
            return
        end
        if not active or not IsPhase12BridgeKind(active.task.completionKind) then
            return
        end
        if active.phase12BridgeWaitReason == "flurry"
            or active.phase12BridgeWaitReason == "known_proc_21153"
            or active.phase12BridgeWaitReason == "transient_buff_20007" then
            return
        end
    end
    if IsPhase12BridgeKind(active.task.completionKind)
        and active.whiteSamplingArmed then
        tasks.SetPhase12BridgeGuide(
            "白字连续采样正在运行；本次按键不会施放技能或改变队列。",
            "保持自动攻击即可；等待普通/暴击自动记录，现在无需按宏。"
        )
        return
    end
    if IsPhase12BridgeKind(active.task.completionKind)
        and active.phase12BridgeSunderRefreshPending == true then
        if tasks.ExpirePhase12BridgeSunderRefreshIfTimedOut(
            "hardware_pending_check", nil, rage
        ) then
            return
        end
        tasks.SetPhase12BridgeGuide(
            "破甲攻击已提交；正在等待服务器 GO 与对应怒气更新。",
            "不要重复施法；本次事务闭合或超时后，继续按同一个 BoC标定 键。"
        )
        return
    end
    if IsPhase12BridgeKind(active.task.completionKind)
        and active.phase12BridgeAutoAttackPausedForDrain == true then
        if HasPlayerBattleShout() then
            if type(Cat2.CancelBuffByName) ~= "function" then
                tasks.SetPhase12BridgeGuide(
                    "战斗怒吼已用于安全降怒，但 Cat2 没有可用的取消 Buff 入口。",
                    "确认 Cat2 已加载后再按 BoC标定；取消前不会恢复自动攻击。"
                )
                return
            end
            logger.RecordMarker(
                "CALIBRATION_ACTION_REQUESTED",
                MarkerDetails("phase12_bridge_battle_shout_drain_cancel_requested", {
                    rage = rage,
                    safeThreshold = whiteRageSafeThreshold,
                    plannedSunderStacks = active.plannedSunderStacks,
                    actionRequestPath = "Cat2.CancelBuffByName",
                    pausedForDrain = true,
                })
            )
            Cat2.CancelBuffByName("战斗怒吼")
            tasks.SetPhase12BridgeGuide(
                "已请求取消本次降怒用的战斗怒吼；自动攻击仍保持暂停。",
                "继续按 BoC标定；插件会复核 Buff 和怒气，再决定继续降怒或恢复采样。"
            )
            return
        end
        if rage > whiteRageSafeThreshold then
            local recoverySunderRemaining = tasks.Phase12BridgeSunderRemaining()
            if recoverySunderRemaining == nil or recoverySunderRemaining > 5 then
                local recoveryCooldownRemaining = CurrentSpellbookCooldown(
                    "战斗怒吼"
                )
                if recoveryCooldownRemaining
                    and recoveryCooldownRemaining > 0.05 then
                    tasks.SetPhase12BridgeGuide(
                        "等待战斗怒吼/GCD；当前 remaining="
                            .. tostring(math.floor(
                                recoveryCooldownRemaining * 100
                            ) / 100) .. " 秒。",
                        "GCD 结束后继续按 BoC标定；自动攻击保持暂停。"
                    )
                    return
                end
                active.whiteSamplingArmed = false
                active.phase12BridgeNeedsDrain = true
                active.phase12BridgeWaitReason = "battle_shout_drain"
                logger.RecordMarker(
                    "CALIBRATION_ACTION_REQUESTED",
                    MarkerDetails("phase12_bridge_battle_shout_drain_requested", {
                        rage = rage,
                        safeThreshold = whiteRageSafeThreshold,
                        plannedSunderStacks = active.plannedSunderStacks,
                        sunderRemaining = recoverySunderRemaining,
                        expectedRageCost = 10,
                        castRequestPath = "CastSpellByName",
                        pausedForDrain = true,
                    })
                )
                SaveActiveCampaignProgress()
                CastSpellByName("战斗怒吼")
                tasks.SetPhase12BridgeGuide(
                    "已用战斗怒吼安全消耗怒气；它不会重新开启自动攻击。",
                    "继续按 BoC标定；插件会取消怒吼并重复降怒，直到 "
                        .. tostring(whiteRageSafeThreshold) .. " 或以下。"
                )
                return
            end
        elseif rage <= whiteRageSafeThreshold then
            if not RequestAutoAttack() then
                return
            end
            active.phase12BridgeAutoAttackPausedForDrain = false
            active.phase12BridgeNeedsDrain = false
            active.phase12BridgeWaitReason = nil
            logger.RecordMarker(
                "CALIBRATION_BRIDGE_AUTO_ATTACK_RESUMED",
                MarkerDetails("phase12_bridge_auto_attack_resumed_after_drain", {
                    rage = rage,
                    safeThreshold = whiteRageSafeThreshold,
                    plannedSunderStacks = active.plannedSunderStacks,
                    startAttackRequestPath = "IsAttackAction+UseAction_or_AttackTarget_or_Cat2.StartAttack",
                    pausedForDrain = false,
                })
            )
            SaveActiveCampaignProgress()
            tasks.SetPhase12BridgeGuide(
                "降怒完成：当前怒气=" .. tostring(rage) .. "；已恢复自动攻击并开始复核采样环境。",
                "本次按键会继续完成环境复核并开启白字采样；随后保持自动攻击即可。"
            )
            -- UnitAffectingCombat can still be false in the same hardware
            -- stack that restarted Attack.  Arm the already-warmed bridge now
            -- so the first real in-combat swing is observed instead of being
            -- discarded and pushing rage above the threshold again.
            if tasks.TryArmPhase12BridgePassive(
                "hardware_resume_after_drain", true
            ) then
                return
            end
        end
    elseif not RequestAutoAttack() then
        return
    end
    if isWhiteRageArmor and not EnsurePhase3RavagerRank() then
        return
    end

    local targetGUID, targetArmor = CurrentTargetIdentityAndArmor()
    local sunderStacks = CurrentTargetSunderStacks()
    if not targetGUID then
        Phase5WaitMessage("无法读取当前目标 GUID；本次不会施放技能")
        return
    end
    if targetArmor == nil then
        Phase5WaitMessage("无法读取当前目标护甲；本次不会施放技能")
        return
    end
    if sunderStacks == nil then
        Phase5WaitMessage("无法读取目标破甲层数；本次不会施放技能")
        return
    end

    if active.referenceTargetGUID
        and targetGUID ~= active.referenceTargetGUID then
        RecordBloodthirstArmorSetupRejection("target_changed_before_cast", {
            targetGUID = targetGUID,
            targetArmor = targetArmor,
            observedSunderStacks = sunderStacks,
        })
        Phase5WaitMessage("目标已改变；请重新选中开始时锁定的同一木桩")
        return
    end
    if not active.referenceTargetGUID then
        if active.plannedSunderStacks ~= 0 or sunderStacks ~= 0 then
            RecordBloodthirstArmorSetupRejection("baseline_has_sunder", {
                targetGUID = targetGUID,
                targetArmor = targetArmor,
                observedSunderStacks = sunderStacks,
            })
            Phase5WaitMessage("baseline 要求 0 层破甲；请等目标破甲消失，或换干净木桩后重新开始")
            return
        end
        active.referenceTargetGUID = targetGUID
        SaveActiveCampaignProgress()
    end

    if HasPlayerBattleShout() then
        if type(Cat2.CancelBuffByName) ~= "function" then
            Phase5WaitMessage("当前有战斗怒吼，但 Cat2 没有可用的取消 Buff 入口")
            return
        end
        logger.RecordMarker(
            "CALIBRATION_ACTION_REQUESTED",
            MarkerDetails("bloodthirst_armor_battle_shout_cancel_requested", {
                targetGUID = targetGUID,
                targetArmor = targetArmor,
                observedSunderStacks = sunderStacks,
                plannedSunderStacks = active.plannedSunderStacks,
                actionRequestPath = "Cat2.CancelBuffByName",
            })
        )
        Cat2.CancelBuffByName("战斗怒吼")
        Phase5WaitMessage("已取消战斗怒吼；下次按键锁定固定 AP")
        return
    end

    local attackPower = CurrentPlayerAttackPower()
    if attackPower == nil then
        Phase5WaitMessage("无法读取当前攻击强度；本次不会施放技能")
        return
    end
    if active.referenceAttackPower == nil then
        if active.plannedSunderStacks ~= 0 or sunderStacks ~= 0 then
            Phase5WaitMessage("缺少 0 层破甲 baseline；请从第 1 轮开始")
            return
        end
        active.referenceAttackPower = attackPower
        SaveActiveCampaignProgress()
    elseif attackPower ~= active.referenceAttackPower then
        RecordBloodthirstArmorSetupRejection("attack_power_changed_before_cast", {
            targetGUID = targetGUID,
            targetArmor = targetArmor,
            observedSunderStacks = sunderStacks,
            attackPower = attackPower,
        })
        Phase5WaitMessage(
            "当前 AP=" .. tostring(attackPower)
                .. "，本阶段锁定 AP=" .. tostring(active.referenceAttackPower)
                .. "；恢复后再继续"
        )
        return
    end

    if isWhiteRageArmor then
        local mainHandItemID, mainHandItemLink, mainHandBaseSpeed = CurrentMainHandIdentity()
        if mainHandItemID == nil then
            Phase5WaitMessage("无法读取当前主手武器；本次不会进入白字采样")
            return
        end
        if active.referenceMainHandItemID == nil then
            active.referenceMainHandItemID = mainHandItemID
            active.referenceMainHandItemLink = mainHandItemLink
            active.referenceMainHandBaseSpeed = mainHandBaseSpeed
            SaveActiveCampaignProgress()
        elseif mainHandItemID ~= active.referenceMainHandItemID then
            RecordBloodthirstArmorSetupRejection("main_hand_changed_before_sample", {
                targetGUID = targetGUID,
                targetArmor = targetArmor,
                observedSunderStacks = sunderStacks,
                attackPower = attackPower,
                mainHandItemID = mainHandItemID,
                expectedMainHandItemID = active.referenceMainHandItemID,
            })
            Phase5WaitMessage(
                "当前主手 item=" .. tostring(mainHandItemID)
                    .. "，本阶段锁定 item=" .. tostring(active.referenceMainHandItemID)
                    .. "；换回原武器后继续"
            )
            return
        elseif active.referenceMainHandBaseSpeed == nil and mainHandBaseSpeed ~= nil then
            active.referenceMainHandBaseSpeed = mainHandBaseSpeed
            SaveActiveCampaignProgress()
        end
    end

    if sunderStacks > active.plannedSunderStacks then
        RecordBloodthirstArmorSetupRejection("sunder_stacks_above_planned", {
            targetGUID = targetGUID,
            targetArmor = targetArmor,
            observedSunderStacks = sunderStacks,
            attackPower = attackPower,
        })
        Phase5WaitMessage(
            "当前破甲 " .. tostring(sunderStacks) .. " 层，高于本轮要求 "
                .. tostring(active.plannedSunderStacks)
                .. " 层；等 30 秒过期，或换干净木桩后重新开始"
        )
        return
    end

    if sunderStacks < active.plannedSunderStacks then
        local currentLockedArmor = active.armorBySunderStacks[tostring(sunderStacks)]
        if currentLockedArmor and targetArmor ~= currentLockedArmor
            and not IsPhase12BridgeKind(active.task.completionKind) then
            RecordBloodthirstArmorSetupRejection("target_armor_changed_before_sunder", {
                targetGUID = targetGUID,
                targetArmor = targetArmor,
                observedSunderStacks = sunderStacks,
                attackPower = attackPower,
            })
            Phase5WaitMessage(
                "当前 " .. tostring(sunderStacks) .. " 层护甲=" .. tostring(targetArmor)
                    .. "，与已锁定值=" .. tostring(currentLockedArmor)
                    .. " 不同；等待其他减甲消失"
            )
            return
        end
        if active.sunderRequestFromStacks ~= nil then
            if sunderStacks ~= active.sunderRequestFromStacks then
                active.sunderRequestFromStacks = nil
                active.sunderRequestedAt = nil
            elseif active.sunderRequestedAt and GetTime() - active.sunderRequestedAt < 2 then
                Phase5WaitMessage("破甲攻击已提交；等待服务器更新层数和目标护甲")
                return
            else
                logger.RecordMarker(
                    "CALIBRATION_ATTEMPT_INCOMPLETE",
                    MarkerDetails("bloodthirst_armor_sunder_attempt_incomplete", {
                        reason = "sunder_stack_did_not_advance",
                        requestedFromStacks = active.sunderRequestFromStacks,
                        plannedSunderStacks = active.plannedSunderStacks,
                        targetGUID = targetGUID,
                        targetArmor = targetArmor,
                    })
                )
                active.sunderRequestFromStacks = nil
                active.sunderRequestedAt = nil
            end
        end
        local cooldownRemaining, _, cooldownDuration = CurrentSpellbookCooldown("破甲攻击")
        if cooldownRemaining and cooldownRemaining > 0.05 then
            Phase5WaitMessage(
                "等待破甲攻击/GCD；当前 remaining="
                    .. tostring(math.floor(cooldownRemaining * 100) / 100) .. " 秒"
            )
            return
        end
        if rage < 10 then
            Phase5WaitMessage("当前怒气 " .. tostring(rage) .. "；攒到 10 后自动补破甲")
            return
        end
        logger.RecordMarker(
            "CALIBRATION_ACTION_REQUESTED",
            MarkerDetails("bloodthirst_armor_sunder_requested", {
                fromSunderStacks = sunderStacks,
                plannedSunderStacks = active.plannedSunderStacks,
                attackPower = attackPower,
                targetArmor = targetArmor,
                targetGUID = targetGUID,
                cooldownRemaining = cooldownRemaining,
                cooldownDuration = cooldownDuration,
                castRequestPath = "CastSpellByName",
            })
        )
        active.sunderRequestFromStacks = sunderStacks
        active.sunderRequestedAt = GetTime()
        CastSpellByName("破甲攻击")
        Phase5WaitMessage(
            "已提交破甲攻击：" .. tostring(sunderStacks) .. "→目标 "
                .. tostring(active.plannedSunderStacks) .. " 层"
        )
        return
    end
    active.sunderRequestFromStacks = nil
    active.sunderRequestedAt = nil

    local stratumKey = tostring(active.plannedSunderStacks)
    local expectedTargetArmor = active.armorBySunderStacks[stratumKey]
    if expectedTargetArmor == nil then
        if active.pendingArmorLockStacks ~= active.plannedSunderStacks
            or active.pendingArmorLockValue ~= targetArmor then
            active.pendingArmorLockStacks = active.plannedSunderStacks
            active.pendingArmorLockValue = targetArmor
            active.pendingArmorLockAt = GetTime()
            logger.RecordMarker(
                "CALIBRATION_ARMOR_STRATUM_CANDIDATE",
                MarkerDetails(isWhiteRageArmor
                    and "white_swing_rage_armor_stratum_candidate"
                    or "bloodthirst_armor_stratum_candidate", {
                    attackPower = attackPower,
                    targetArmor = targetArmor,
                    targetGUID = targetGUID,
                    observedSunderStacks = sunderStacks,
                    plannedSunderStacks = active.plannedSunderStacks,
                })
            )
            Phase5WaitMessage(
                "首次观察 " .. tostring(sunderStacks) .. " 层护甲="
                    .. tostring(targetArmor) .. "；下一次按键复核后锁定"
            )
            return
        end
        if GetTime() - (active.pendingArmorLockAt or 0) < 0.2 then
            Phase5WaitMessage("等待目标护甲稳定 0.2 秒后锁定本档")
            return
        end
        local previousStack = isFormulaHoldout and active.plannedSunderStacks == 5
            and 0 or PreviousBloodthirstArmorStack(active.plannedSunderStacks)
        local previousArmor = previousStack ~= nil
            and active.armorBySunderStacks[tostring(previousStack)] or nil
        if previousArmor ~= nil and targetArmor >= previousArmor
            and not IsPhase12BridgeKind(active.task.completionKind) then
            RecordBloodthirstArmorSetupRejection("armor_not_reduced_at_higher_stack", {
                targetGUID = targetGUID,
                targetArmor = targetArmor,
                observedSunderStacks = sunderStacks,
                attackPower = attackPower,
            })
            active.pendingArmorLockValue = nil
            active.pendingArmorLockAt = nil
            Phase5WaitMessage(
                "破甲层数增加但护甲未低于上一档 " .. tostring(previousArmor)
                    .. "；等待状态稳定后重试"
            )
            return
        end
        active.armorBySunderStacks[stratumKey] = targetArmor
        if active.plannedSunderStacks == 0 then
            active.baselineTargetArmor = targetArmor
            active.referenceTargetArmor = targetArmor
        end
        logger.RecordMarker(
            "CALIBRATION_ARMOR_STRATUM_LOCKED",
            MarkerDetails(isWhiteRageArmor
                and "white_swing_rage_armor_stratum_locked"
                or "bloodthirst_armor_stratum_locked", {
                attackPower = attackPower,
                targetArmor = targetArmor,
                targetGUID = targetGUID,
                observedSunderStacks = sunderStacks,
                plannedSunderStacks = active.plannedSunderStacks,
                baselineTargetArmor = active.baselineTargetArmor,
                armorReductionFromBaseline = active.baselineTargetArmor
                    and active.baselineTargetArmor - targetArmor or 0,
            })
        )
        SaveActiveCampaignProgress()
        PrintMessage(
            "已锁定 " .. tostring(sunderStacks) .. " 层破甲档：armor="
                .. tostring(targetArmor) .. "，AP=" .. tostring(attackPower) .. "。"
        )
        expectedTargetArmor = targetArmor
    elseif targetArmor ~= expectedTargetArmor then
        if IsPhase12BridgeKind(active.task.completionKind)
            and tasks.RelockPhase12BridgeArmorBetweenSamples(
                targetGUID, targetArmor, sunderStacks, attackPower,
                "hardware_environment_recheck"
            ) then
            expectedTargetArmor = targetArmor
        else
            RecordBloodthirstArmorSetupRejection("target_armor_changed_before_cast", {
                targetGUID = targetGUID,
                targetArmor = targetArmor,
                observedSunderStacks = sunderStacks,
                attackPower = attackPower,
            })
            Phase5WaitMessage(
                "当前 " .. tostring(sunderStacks) .. " 层护甲=" .. tostring(targetArmor)
                    .. "，本档锁定值=" .. tostring(expectedTargetArmor)
                    .. "；等待其他减甲消失"
            )
            return
        end
    end

    if IsPhase12BridgeKind(active.task.completionKind) then
        active.phase12BridgePassiveEnabled = true
        active.phase12BridgePassiveStratum = active.plannedSunderStacks
    end

    if IsPhase12BridgeKind(active.task.completionKind)
        and tonumber(active.plannedSunderStacks) == 5 then
        if active.phase12BridgeSunderRefreshPending then
            tasks.SetPhase12BridgeGuide(
                "破甲攻击已提交；正在等待服务器 GO 与随后怒气更新。",
                "不要重复按宏；本次完成后系统会复核五层破甲、护甲、AP和武器。"
            )
            return
        end
        local sunderRemaining = tasks.Phase12BridgeSunderRemaining()
        local refreshReason = nil
        if sunderRemaining ~= nil and sunderRemaining <= 5 then
            refreshReason = "sunder_refresh_due"
        end
        if refreshReason then
            if active.phase12BridgeWaitReason ~= "sunder_refresh" then
                active.phase12BridgeWaitReason = "sunder_refresh"
                SaveActiveCampaignProgress()
            end
            local cooldownRemaining, _, cooldownDuration = CurrentSpellbookCooldown("破甲攻击")
            if cooldownRemaining and cooldownRemaining > 0.05 then
                tasks.SetPhase12BridgeGuide(
                    "等待破甲攻击/GCD；当前 remaining="
                        .. tostring(math.floor(cooldownRemaining * 100) / 100) .. " 秒。",
                    "冷却结束后按一次 BoC标定；不会排队顺劈。"
                )
                return
            end
            if rage < 10 then
                tasks.SetPhase12BridgeGuide(
                    "五层破甲需要刷新，但当前怒气=" .. tostring(rage) .. "，不足 10。",
                    "保持自动攻击攒到 10 怒气，再按一次 BoC标定；期间不会收白字样本。"
                )
                return
            end
            active.whiteSamplingArmed = false
            active.phase12BridgeSunderRefreshPending = true
            active.phase12BridgeSunderRefreshServerGoSequence = nil
            active.phase12BridgeSunderRefreshRequestAt = GetTime()
            active.phase12BridgeSunderRefreshServerGoAt = nil
            active.phase12BridgeSunderRefreshRageBefore = rage
            active.phase12BridgeWaitReason = "sunder_refresh_pending"
            local marker = logger.RecordMarker(
                "CALIBRATION_ACTION_REQUESTED",
                MarkerDetails("phase12_bridge_sunder_refresh_requested", {
                    reason = refreshReason,
                    rage = rage,
                    safeThreshold = whiteRageSafeThreshold,
                    expectedRageCost = 10,
                    plannedSunderStacks = active.plannedSunderStacks,
                    observedSunderStacks = sunderStacks,
                    sunderRemaining = sunderRemaining,
                    attackPower = attackPower,
                    targetArmor = targetArmor,
                    targetGUID = targetGUID,
                    cooldownRemaining = cooldownRemaining,
                    cooldownDuration = cooldownDuration,
                    castRequestPath = "CastSpellByName",
                })
            )
            active.phase12BridgeSunderRefreshRequestSequence = marker.sequence
            SaveActiveCampaignProgress()
            CastSpellByName("破甲攻击")
            if active.phase12BridgeAutoAttackPausedForDrain == true then
                -- A due Sunder refresh restarts Attack on this client, so keep
                -- the already-active recovery pause until headroom exists.
                StopAutoAttackFromHardware()
                logger.RecordMarker(
                    "CALIBRATION_BRIDGE_POST_SUNDER_ATTACK_STOPPED",
                    MarkerDetails("phase12_bridge_post_sunder_attack_stopped", {
                        rage = rage,
                        safeThreshold = whiteRageSafeThreshold,
                        plannedSunderStacks = active.plannedSunderStacks,
                        observedSunderStacks = sunderStacks,
                        stopAttackRequestPath = "IsAttackAction+UseAction_or_Cat2.StopAttack",
                        pausedForDrain = true,
                    })
                )
                tasks.SetPhase12BridgeGuide(
                    "已提交破甲攻击并再次关闭自动攻击：刷新五层、消耗 10 怒气；没有排队顺劈。",
                    "等待服务器 GO 与怒气更新；随后继续按同一个键，直到自动恢复采样。"
                )
            else
                logger.RecordMarker(
                    "CALIBRATION_BRIDGE_POST_SUNDER_ATTACK_RUNNING",
                    MarkerDetails("phase12_bridge_post_sunder_attack_running", {
                        rage = rage,
                        safeThreshold = whiteRageSafeThreshold,
                        plannedSunderStacks = active.plannedSunderStacks,
                        observedSunderStacks = sunderStacks,
                        attackRequested = active.attackRequested == true,
                        pausedForDrain = false,
                    })
                )
                tasks.SetPhase12BridgeGuide(
                    "已提交五层破甲刷新；当前怒气安全，自动攻击保持开启。",
                    "等待服务器 GO 与怒气更新；系统会在第一刀前自动开启采样。"
                )
            end
            return
        end
    end

    if isFormulaHoldout and not active.whiteDrainPending
        and not active.whiteSamplePending and rage <= whiteRageSafeThreshold
        and RefreshFlurryState() then
        if IsPhase12BridgeKind(active.task.completionKind) then
            tasks.CancelPhase12BridgeImpactBuffsFromHardware(
                "hardware_flurry_fallback"
            )
            return
        end
        if type(Cat2.CancelBuffByName) ~= "function" then
            Phase5WaitMessage("需要无乱舞留出样本，但当前没有可用的自动取消 Buff 入口")
            return
        end
        logger.RecordMarker(
            "CALIBRATION_ACTION_REQUESTED",
            MarkerDetails(phaseLabel .. "_flurry_cancel_requested", {
                actionRequestPath = "Cat2.CancelBuffByName",
                plannedSunderStacks = active.plannedSunderStacks,
            })
        )
        Cat2.CancelBuffByName("乱舞")
        Phase5WaitMessage("已取消乱舞；继续按同一个键采集当前护甲档")
        return
    end

    if isWhiteRageArmor then
        if IsPhase12BridgeKind(active.task.completionKind)
            and tasks.TryArmPhase12BridgePassive(
                "hardware_setup_completed", true
            ) then
            return
        end
        HandleWhiteRageSamplingOneKey(rage)
        return
    end

    local cooldownRemaining, _, cooldownDuration = CurrentSpellbookCooldown("嗜血")
    if cooldownRemaining and cooldownRemaining > 0.05 then
        Phase5WaitMessage(
            "等待嗜血冷却；当前 remaining="
                .. tostring(math.floor(cooldownRemaining * 100) / 100)
                .. " 秒，duration=" .. tostring(cooldownDuration or "未知")
        )
        return
    end
    if rage < 30 then
        Phase5WaitMessage("当前怒气 " .. tostring(rage) .. "；嗜血需要至少 30 怒气")
        return
    end

    active.requestedAttackPower = attackPower
    active.requestedTargetArmor = targetArmor
    active.requestedTargetGUID = targetGUID
    logger.RecordMarker(
        "CALIBRATION_ACTION_REQUESTED",
        MarkerDetails("bloodthirst_armor_action_requested", {
            attackPower = attackPower,
            targetArmor = targetArmor,
            targetGUID = targetGUID,
            stratum = active.stratum,
            plannedSunderStacks = active.plannedSunderStacks,
            observedSunderStacks = sunderStacks,
            baselineTargetArmor = active.baselineTargetArmor,
            armorReductionFromBaseline = active.baselineTargetArmor - targetArmor,
            cooldownRemaining = cooldownRemaining,
            cooldownDuration = cooldownDuration,
            castRequestPath = "CastSpellByName",
        })
    )
    CastSpellByName("嗜血")
end

-- This handler is called only from tasks.OneKey(), so every action below stays
-- on the /boccal press hardware stack. Keeping the Phase 4 path in its own
-- closure also leaves tasks.OneKey() below the Vanilla Lua 32-upvalue limit.
local function HandleBloodthirstAPOneKey(rage)
    if active.actionSeen then
        local elapsed = active.actionSeenAt and (GetTime() - active.actionSeenAt) or 0
        tasks.RecordDiagnostic({
            decision = "pending",
            code = "waiting_typed_evidence",
            text = "嗜血等待证据：GO=" .. (active.serverGoSeen and "有" or "缺")
                .. "，结果=" .. (active.resultSeen and "有" or "缺"),
            details = {
                serverGoSeen = active.serverGoSeen,
                resultSeen = active.resultSeen,
                elapsed = elapsed,
                stratum = active.stratum,
            },
            writeMarker = true,
            announce = false,
        })
        if elapsed < 8 then
            Phase4WaitMessage(
                "嗜血已提交；等待证据：GO="
                    .. (active.serverGoSeen and "有" or "缺")
                    .. "，结果=" .. (active.resultSeen and "有" or "缺")
            )
            return
        end
        tasks.RecordDiagnostic({
            decision = "incomplete",
            code = "typed_evidence_timeout",
            text = "嗜血等待超过8秒；缺失 GO="
                .. tostring(not active.serverGoSeen)
                .. "，结果=" .. tostring(not active.resultSeen),
            details = {
                serverGoSeen = active.serverGoSeen,
                resultSeen = active.resultSeen,
                actionStartSequence = active.actionStartSequence,
                stratum = active.stratum,
            },
            distinct = true,
            writeMarker = false,
            announce = true,
        })
        logger.RecordMarker(
            "CALIBRATION_ATTEMPT_INCOMPLETE",
            MarkerDetails("bloodthirst_ap_attempt_incomplete", {
                reason = "typed_evidence_timeout",
                actionAttempt = active.actionAttempt,
                actionStartSequence = active.actionStartSequence,
                serverGoSeen = active.serverGoSeen,
                serverGoSequence = active.serverGoSequence,
                resultSeen = active.resultSeen,
                resultEvent = active.resultEvent,
                resultSequence = active.resultSequence,
                requestedAttackPower = active.requestedAttackPower,
                requestedTargetArmor = active.requestedTargetArmor,
                requestedTargetGUID = active.requestedTargetGUID,
                stratum = active.stratum,
            })
        )
        ResetBloodthirstAPAttemptForRetry()
        Phase4WaitMessage("嗜血证据等待超过 8 秒；本次已保留并自动解锁重试")
    end

    if not RequestAutoAttack() then
        return
    end

    active.stratum = BloodthirstAPStratum(active.trial)
    local targetGUID, targetArmor = CurrentTargetIdentityAndArmor()
    if not targetGUID then
        Phase4WaitMessage("无法读取当前目标 GUID；本次不会施放技能")
        return
    end
    if targetArmor == nil then
        Phase4WaitMessage("无法读取当前目标护甲；本次不会施放技能")
        return
    end
    if active.referenceTargetGUID
        and targetGUID ~= active.referenceTargetGUID then
        logger.RecordMarker(
            "CALIBRATION_SAMPLE_REJECTED",
            MarkerDetails("bloodthirst_ap_setup_rejected", {
                reason = "target_changed_before_cast",
                targetGUID = targetGUID,
                targetArmor = targetArmor,
                stratum = active.stratum,
                referenceTargetGUID = active.referenceTargetGUID,
                referenceTargetArmor = active.referenceTargetArmor,
            })
        )
        Phase4WaitMessage("目标已改变；请重新选中锁定的同一木桩")
        return
    end
    if active.referenceTargetArmor
        and targetArmor ~= active.referenceTargetArmor then
        logger.RecordMarker(
            "CALIBRATION_SAMPLE_REJECTED",
            MarkerDetails("bloodthirst_ap_setup_rejected", {
                reason = "target_armor_changed_before_cast",
                targetGUID = targetGUID,
                targetArmor = targetArmor,
                stratum = active.stratum,
                referenceTargetGUID = active.referenceTargetGUID,
                referenceTargetArmor = active.referenceTargetArmor,
            })
        )
        Phase4WaitMessage(
            "目标护甲已从 " .. tostring(active.referenceTargetArmor)
                .. " 变为 " .. tostring(targetArmor)
                .. "；等待恢复锁定值后再继续"
        )
        return
    end

    local hasBattleShout = HasPlayerBattleShout()
    if active.stratum == "no_battle_shout" and hasBattleShout then
        if type(Cat2.CancelBuffByName) ~= "function" then
            Phase4WaitMessage("当前有战斗怒吼，但 Cat2 没有可用的取消 Buff 入口")
            return
        end
        logger.RecordMarker(
            "CALIBRATION_ACTION_REQUESTED",
            MarkerDetails("battle_shout_cancel_requested", {
                targetGUID = targetGUID,
                targetArmor = targetArmor,
                stratum = active.stratum,
                actionRequestPath = "Cat2.CancelBuffByName",
            })
        )
        Cat2.CancelBuffByName("战斗怒吼")
        Phase4WaitMessage("已取消战斗怒吼；下次按键核对无 Buff AP 档")
        return
    elseif active.stratum == "battle_shout_observed_delta" and not hasBattleShout then
        if rage < 10 then
            Phase4WaitMessage("当前怒气 " .. tostring(rage) .. "；战斗怒吼需要 10 怒气")
            return
        end
        logger.RecordMarker(
            "CALIBRATION_ACTION_REQUESTED",
            MarkerDetails("battle_shout_cast_requested", {
                targetGUID = targetGUID,
                targetArmor = targetArmor,
                stratum = active.stratum,
                castRequestPath = "CastSpellByName",
            })
        )
        CastSpellByName("战斗怒吼")
        Phase4WaitMessage("已提交战斗怒吼；下次按键锁定实测 AP 增量后再施放嗜血")
        return
    end

    local attackPower = CurrentPlayerAttackPower()
    if attackPower == nil then
        Phase4WaitMessage("无法读取当前攻击强度；本次不会施放嗜血")
        return
    end
    if not active.referenceTargetGUID then
        if active.stratum ~= "no_battle_shout" then
            Phase4WaitMessage("缺少无战斗怒吼 baseline；请从自动流程第 1 轮开始")
            return
        end
        active.referenceTargetGUID = targetGUID
        active.referenceTargetArmor = targetArmor
        active.baselineAttackPower = attackPower
        logger.RecordMarker(
            "CALIBRATION_AP_REFERENCE_LOCKED",
            MarkerDetails("bloodthirst_ap_reference_locked", {
                attackPower = attackPower,
                targetArmor = targetArmor,
                targetGUID = targetGUID,
                stratum = active.stratum,
            })
        )
        SaveActiveCampaignProgress()
        PrintMessage(
            "已锁定 baseline：AP=" .. tostring(attackPower)
                .. "，armor=" .. tostring(targetArmor)
                .. "。"
        )
    end

    if active.stratum == "battle_shout_observed_delta"
        and not active.buffedAttackPower then
        if attackPower <= active.baselineAttackPower then
            logger.RecordMarker(
                "CALIBRATION_SAMPLE_REJECTED",
                MarkerDetails("bloodthirst_ap_setup_rejected", {
                    reason = "battle_shout_did_not_raise_attack_power",
                    attackPower = attackPower,
                    targetArmor = targetArmor,
                    targetGUID = targetGUID,
                    stratum = active.stratum,
                    baselineAttackPower = active.baselineAttackPower,
                })
            )
            Phase4WaitMessage(
                "战斗怒吼存在，但 AP=" .. tostring(attackPower)
                    .. " 没有高于 baseline=" .. tostring(active.baselineAttackPower)
            )
            return
        end
        active.buffedAttackPower = attackPower
        logger.RecordMarker(
            "CALIBRATION_AP_STRATUM_LOCKED",
            MarkerDetails("battle_shout_observed_delta_locked", {
                attackPower = attackPower,
                baselineAttackPower = active.baselineAttackPower,
                observedAttackPowerDelta = attackPower - active.baselineAttackPower,
                targetArmor = targetArmor,
                targetGUID = targetGUID,
                stratum = active.stratum,
            })
        )
        SaveActiveCampaignProgress()
        PrintMessage(
            "已锁定战斗怒吼档：AP=" .. tostring(attackPower)
                .. "，实测增量="
                .. tostring(attackPower - active.baselineAttackPower) .. "。"
        )
    end

    local expectedAttackPower = active.stratum == "battle_shout_observed_delta"
        and active.buffedAttackPower or active.baselineAttackPower
    if attackPower ~= expectedAttackPower then
        logger.RecordMarker(
            "CALIBRATION_SAMPLE_REJECTED",
            MarkerDetails("bloodthirst_ap_setup_rejected", {
                reason = "attack_power_changed_before_cast",
                attackPower = attackPower,
                targetArmor = targetArmor,
                targetGUID = targetGUID,
                stratum = active.stratum,
                expectedAttackPower = expectedAttackPower,
            })
        )
        Phase4WaitMessage(
            "当前 AP=" .. tostring(attackPower)
                .. "，本档要求=" .. tostring(expectedAttackPower)
                .. "；本次不会施放嗜血"
        )
        return
    end

    local cooldownRemaining, _, cooldownDuration = CurrentSpellbookCooldown("嗜血")
    if cooldownRemaining and cooldownRemaining > 0.05 then
        Phase4WaitMessage(
            "等待嗜血冷却；当前 remaining="
                .. tostring(math.floor(cooldownRemaining * 100) / 100)
                .. " 秒，duration=" .. tostring(cooldownDuration or "未知")
        )
        return
    end
    if rage < 30 then
        Phase4WaitMessage("当前怒气 " .. tostring(rage) .. "；嗜血需要至少 30 怒气")
        return
    end

    active.requestedAttackPower = attackPower
    active.requestedTargetArmor = targetArmor
    active.requestedTargetGUID = targetGUID
    logger.RecordMarker(
        "CALIBRATION_ACTION_REQUESTED",
        MarkerDetails("bloodthirst_ap_action_requested", {
            attackPower = attackPower,
            targetArmor = targetArmor,
            targetGUID = targetGUID,
            stratum = active.stratum,
            cooldownRemaining = cooldownRemaining,
            cooldownDuration = cooldownDuration,
            castRequestPath = "CastSpellByName",
        })
    )
    CastSpellByName("嗜血")
end

-- Phase 12 scripted tasks are table-driven to keep tasks.OneKey() below the
-- Vanilla Lua 1.12 limit of 32 upvalues.  This handler is called only from the
-- /boccal press hardware stack; observers below only count evidence.
function tasks.Phase12WaitMessage(text)
    local now = GetTime()
    if not active.lastPhase12PromptAt or now - active.lastPhase12PromptAt >= 2 then
        active.lastPhase12PromptAt = now
        PrintMessage(text)
    end
    guideAction:SetText(text .. "；继续按同一个 BoC标定 键。")
end

function tasks.Phase12SpellNameMatchesID(spellName, spellID, includeResultAliases)
    local observedSpellID = tonumber(spellID)
    if not spellName or not observedSpellID then
        return false
    end
    if spellName == "英勇打击" then
        return MatchesSpellIDs({ 78, 284, 285, 1608, 11564, 11565, 11566, 11567, 25286 }, observedSpellID)
    elseif spellName == "顺劈斩" then
        return MatchesSpellIDs(includeResultAliases
            and { 845, 7369, 11608, 11609, 20569, 20571 }
            or { 845, 7369, 11608, 11609, 20569 }, observedSpellID)
    elseif spellName == "旋风斩" then
        return observedSpellID == 1680
    elseif spellName == "猛击" then
        if MatchesSpellIDs({ 1464, 8820, 11604, 11605, 45961 }, observedSpellID) then
            return true
        end
        return includeResultAliases == true
            and MatchesSpellIDs({ 45963, 45964, 45599, 45960, 53214 }, observedSpellID)
    elseif spellName == "嗜血" then
        return MatchesSpellIDs({ 23881, 23892, 23893, 23894 }, observedSpellID)
    elseif spellName == "血性狂暴" then
        return observedSpellID == 2687
    elseif spellName == "死亡之愿" then
        return observedSpellID == 12328
    elseif spellName == "鲁莽" then
        return observedSpellID == 1719
    elseif spellName == "狂暴之怒" then
        return observedSpellID == 18499
    elseif spellName == "战斗姿态" then
        return observedSpellID == 2457
    elseif spellName == "防御姿态" then
        return observedSpellID == 71
    elseif spellName == "狂暴姿态" then
        return observedSpellID == 2458
    end
    return false
end

function tasks.Phase12StageMatchesPrimarySpell(stage, spellID)
    if not stage or not tonumber(spellID) then
        return false
    end
    if tonumber(stage.spellID) == tonumber(spellID) then
        return true
    end
    return tasks.Phase12SpellNameMatchesID(stage.spellName, spellID, false)
end

function tasks.Phase12StageMatchesSpell(stage, spellID)
    if not stage or not tonumber(spellID) then
        return false
    end
    if type(stage.expectedSpellIDs) == "table"
        and MatchesSpellIDs(stage.expectedSpellIDs, spellID) then
        return true
    end
    if tonumber(stage.spellID) == tonumber(spellID) then
        return true
    end
    return tasks.Phase12SpellNameMatchesID(stage.spellName, spellID, true)
end

function tasks.Phase12StageMatchesSecondSpell(stage, spellID, includeResultAliases)
    return stage and tasks.Phase12SpellNameMatchesID(
        stage.secondSpellName, spellID, includeResultAliases == true
    ) or false
end

function tasks.Phase12StanceName(index)
    if tonumber(index) == 1 then
        return "战斗姿态"
    elseif tonumber(index) == 2 then
        return "防御姿态"
    elseif tonumber(index) == 3 then
        return "狂暴姿态"
    end
    return nil
end

function tasks.Phase12PlayerIsMoving()
    if type(PlayerIsMoving) == "function" then
        local succeeded, nativeMoving = pcall(PlayerIsMoving)
        if succeeded and (nativeMoving == 0 or nativeMoving == 1
            or type(nativeMoving) == "boolean") then
            local moving = nativeMoving == 1 or nativeMoving == true
            if type(Cat2) == "table" then
                Cat2.PlayerIsMoving = moving
            end
            return moving
        end
    end
    return type(Cat2) == "table" and Cat2.PlayerIsMoving == true or false
end

function tasks.Phase12CurrentDistance()
    if type(UnitXP) ~= "function" or not UnitExists("target") then
        return nil
    end
    local succeeded, distance = pcall(
        UnitXP,
        "distanceBetween",
        "player",
        "target",
        "meleeAutoAttack"
    )
    if succeeded and type(distance) == "number" then
        return distance
    end
    return nil
end

function tasks.Phase12RecordLoadoutMarker(phase, extra)
    logger.RecordMarker(
        "CALIBRATION_LOADOUT_TRANSITION",
        MarkerDetails(phase, extra)
    )
end

function tasks.Phase12EnsureWeaponLoadout(loadout)
    local mainID, mainLink, mainSpeed = CurrentMainHandIdentity()
    local offID, offLink, offSpeed = CurrentOffHandIdentity()
    local wantedMain = loadout == "dual_wield"
        and phase12DualMainHandItemID or active.originalMainHandItemID
    local wantedOff = loadout == "dual_wield"
        and phase12DualOffHandItemID or active.originalOffHandItemID
    if mainID ~= wantedMain then
        local requested, reason, itemLink = EquipBagItemAsMainHand(wantedMain)
        if not requested then
            tasks.Phase12WaitMessage("无法装备目标主手 item=" .. tostring(wantedMain)
                .. "，原因=" .. tostring(reason))
            return false
        end
        active.equipPendingItemID = wantedMain
        SaveActiveCampaignProgress()
        tasks.Phase12RecordLoadoutMarker("phase12_main_hand_swap_requested", {
            loadout = loadout,
            fromMainHandItemID = mainID,
            toMainHandItemID = wantedMain,
            toMainHandItemLink = itemLink,
            actionRequestPath = "PickupContainerItem+EquipCursorItem",
        })
        tasks.Phase12WaitMessage("已请求装备主手 item=" .. tostring(wantedMain)
            .. "；下一次按键核对")
        return false
    end
    if wantedOff and offID ~= wantedOff then
        local requested, reason, itemLink = EquipBagItemAsOffHand(wantedOff)
        if not requested then
            tasks.Phase12WaitMessage("无法装备目标副手 item=" .. tostring(wantedOff)
                .. "，原因=" .. tostring(reason))
            return false
        end
        active.equipPendingItemID = wantedOff
        SaveActiveCampaignProgress()
        tasks.Phase12RecordLoadoutMarker("phase12_off_hand_swap_requested", {
            loadout = loadout,
            mainHandItemID = mainID,
            fromOffHandItemID = offID,
            toOffHandItemID = wantedOff,
            toOffHandItemLink = itemLink,
            actionRequestPath = "PickupContainerItem+EquipCursorItem",
        })
        tasks.Phase12WaitMessage("已请求装备副手 item=" .. tostring(wantedOff)
            .. "；下一次按键核对")
        return false
    end
    if loadout ~= "dual_wield" and not wantedOff and offID then
        if (type(CursorHasItem) == "function" and CursorHasItem())
            or type(CursorHasItem) ~= "function"
            or type(PickupInventoryItem) ~= "function"
            or type(PutItemInBackpack) ~= "function"
            or type(EquipCursorItem) ~= "function" then
            tasks.Phase12WaitMessage("原配置没有副手，但当前副手仍装备；请先清空鼠标并保留一个背包空格")
            return false
        end
        PickupInventoryItem(17)
        PutItemInBackpack()
        if CursorHasItem() then
            -- PutItemInBackpack silently leaves the item on the cursor when the
            -- backpack is full.  Put it back instead of falsely confirming a
            -- restored empty off-hand while the weapon is still on the cursor.
            EquipCursorItem(17)
            tasks.Phase12WaitMessage("背包没有可用空格；副手已放回装备栏。腾出一格后继续按键")
            return false
        end
        active.equipPendingItemID = -17
        SaveActiveCampaignProgress()
        tasks.Phase12RecordLoadoutMarker("phase12_off_hand_unequip_requested", {
            loadout = loadout,
            fromOffHandItemID = offID,
            toOffHandItemID = nil,
            actionRequestPath = "PickupInventoryItem+PutItemInBackpack",
        })
        tasks.Phase12WaitMessage("已请求卸下副手以恢复原配置；下一次按键核对")
        return false
    end
    if loadout == "dual_wield" and offID ~= phase12DualOffHandItemID then
        tasks.Phase12WaitMessage("副手尚未稳定为 item=" .. tostring(phase12DualOffHandItemID))
        return false
    end
    if active.equipPendingItemID then
        active.equipPendingItemID = nil
        SaveActiveCampaignProgress()
        tasks.Phase12RecordLoadoutMarker("phase12_weapon_loadout_confirmed", {
            loadout = loadout,
            mainHandItemID = mainID,
            mainHandItemLink = mainLink,
            mainHandSpeed = mainSpeed,
            offHandItemID = offID,
            offHandItemLink = offLink,
            offHandSpeed = offSpeed,
        })
    end
    return true
end

tasks.phase12MaximumStrictAttempts = 3

function tasks.Phase12ResetCurrentAttempt()
    active.phase12Substep = nil
    active.phase12ActionRequestedAt = nil
    active.phase12ActionMarkerSequence = nil
    active.phase12SecondActionMarkerSequence = nil
    active.phase12FirstTargetGUID = nil
    active.phase12SecondTargetGUID = nil
    active.phase12PreconditionChecks = 0
    active.phase12ObservedEventCount = 0
    active.phase12ObservedSwingCount = 0
    active.phase12ObservedMainHandCount = 0
    active.phase12ObservedOffHandCount = 0
    active.phase12ObservedOutcomeCount = 0
    active.phase12ObservedCriticalCount = 0
    active.phase12ObservedDeepWoundsCount = 0
    active.phase12ObservedFlurryAuraCount = 0
    active.phase12ObservedEnrageAuraCount = 0
    active.phase12ObservedIncomingCount = 0
    active.phase12ObservedRageCount = 0
    active.phase12ObservedServerGoCount = 0
    active.phase12ExpectedSuccessEventCount = 0
    active.phase12ExpectedFailureEventCount = 0
    active.phase12PrimaryCastSeen = false
    active.phase12PrimaryCastSequence = nil
    active.phase12PrimaryCastTargetGUID = nil
    active.phase12PrimaryQueueSeen = false
    active.phase12PrimaryQueueSequence = nil
    active.phase12PrimaryQueuePoppedSeen = false
    active.phase12PrimaryQueuePoppedSequence = nil
    active.phase12PrimaryServerGoSeen = false
    active.phase12PrimaryServerGoSequence = nil
    active.phase12PrimaryTargetsHit = nil
    active.phase12PrimaryTargetsMissed = nil
    active.phase12PrimaryResultSeen = false
    active.phase12PrimaryResultSequence = nil
    active.phase12PrimaryResultTargetGUID = nil
    active.phase12PrimaryFailureSeen = false
    active.phase12PrimaryFailureSequence = nil
    active.phase12SecondCastSeen = false
    active.phase12SecondCastSequence = nil
    active.phase12SecondQueueSeen = false
    active.phase12SecondQueueSequence = nil
    active.phase12SecondQueuePoppedSeen = false
    active.phase12SecondQueuePoppedSequence = nil
    active.phase12SecondServerGoSeen = false
    active.phase12SecondServerGoSequence = nil
    active.phase12SecondResultSeen = false
    active.phase12SecondResultSequence = nil
    active.phase12SecondResultTargetGUID = nil
    active.phase12SecondFailureSeen = false
    active.phase12SecondFailureSequence = nil
    active.phase12DeduplicatedPriorActivation = false
    active.phase12Coverage = nil
end

function tasks.Phase12RetryOrAdvanceIncomplete(stage, reason)
    active.phase12StrictAttempt = (tonumber(active.phase12StrictAttempt) or 0) + 1
    active.phase12Coverage = "coverage_partial"
    tasks.RecordDiagnostic({
        decision = "incomplete",
        code = "phase12_evidence_incomplete",
        text = reason,
        details = {
            phase12StageID = stage and stage.id or active.phase12StageID,
            strictAttempt = active.phase12StrictAttempt,
            primaryCastSeen = active.phase12PrimaryCastSeen,
            primaryQueueSeen = active.phase12PrimaryQueueSeen,
            primaryQueuePoppedSeen = active.phase12PrimaryQueuePoppedSeen,
            primaryServerGoSeen = active.phase12PrimaryServerGoSeen,
            primaryTargetsHit = active.phase12PrimaryTargetsHit,
            primaryTargetsMissed = active.phase12PrimaryTargetsMissed,
            primaryResultSeen = active.phase12PrimaryResultSeen,
            primaryFailureSeen = active.phase12PrimaryFailureSeen,
            secondCastSeen = active.phase12SecondCastSeen,
            secondQueueSeen = active.phase12SecondQueueSeen,
            secondServerGoSeen = active.phase12SecondServerGoSeen,
            secondResultSeen = active.phase12SecondResultSeen,
        },
        distinct = true,
        writeMarker = false,
        announce = true,
    })
    logger.RecordMarker(
        "CALIBRATION_ATTEMPT_INCOMPLETE",
        MarkerDetails("phase12_strict_attempt_incomplete", {
            phase12StageID = stage and stage.id or active.phase12StageID,
            phase12StageLabel = stage and stage.label or nil,
            reason = reason,
            strictAttempt = active.phase12StrictAttempt,
            maximumStrictAttempts = tasks.phase12MaximumStrictAttempts,
            actionMarkerSequence = active.phase12ActionMarkerSequence,
            secondActionMarkerSequence = active.phase12SecondActionMarkerSequence,
            primaryCastSeen = active.phase12PrimaryCastSeen,
            primaryQueueSeen = active.phase12PrimaryQueueSeen,
            primaryQueuePoppedSeen = active.phase12PrimaryQueuePoppedSeen,
            primaryServerGoSeen = active.phase12PrimaryServerGoSeen,
            primaryResultSeen = active.phase12PrimaryResultSeen,
            primaryFailureSeen = active.phase12PrimaryFailureSeen,
            secondCastSeen = active.phase12SecondCastSeen,
            secondQueueSeen = active.phase12SecondQueueSeen,
            secondServerGoSeen = active.phase12SecondServerGoSeen,
            secondResultSeen = active.phase12SecondResultSeen,
        })
    )
    if active.phase12StrictAttempt >= tasks.phase12MaximumStrictAttempts then
        active.phase12TaskIncomplete = true
        SaveActiveCampaignProgress()
        CompleteTrial(
            reason .. "；严格重试达到 "
                .. tostring(tasks.phase12MaximumStrictAttempts) .. " 次，明确保留缺口",
            nil,
            "phase12_strict_attempts_exhausted",
            true
        )
        return false
    end
    local nextAttempt = active.phase12StrictAttempt + 1
    tasks.Phase12ResetCurrentAttempt()
    SaveActiveCampaignProgress()
    tasks.Phase12WaitMessage(
        (stage and stage.label or "当前阶段") .. " 证据不完整；保持当前阶段，下一按键开始严格重试 "
            .. tostring(nextAttempt) .. "/" .. tostring(tasks.phase12MaximumStrictAttempts)
    )
    return false
end

function tasks.Phase12CompleteCurrentTrial(stage, reason, coverage)
    if stage and stage.campaignFlag
        and active[stage.campaignFlag] ~= true then
        coverage = "coverage_partial"
    end
    active.phase12Coverage = coverage
    if coverage == "coverage_partial" then
        tasks.Phase12RetryOrAdvanceIncomplete(stage, reason)
        return
    end
    tasks.RecordDiagnostic({
        decision = "accepted",
        code = coverage == "deduplicated_prior_activation"
            and "phase12_stage_reused" or "phase12_stage_accepted",
        text = reason,
        details = {
            phase12StageID = stage and stage.id or active.phase12StageID,
            coverage = coverage,
            primaryCastSeen = active.phase12PrimaryCastSeen,
            primaryQueueSeen = active.phase12PrimaryQueueSeen,
            primaryQueuePoppedSeen = active.phase12PrimaryQueuePoppedSeen,
            primaryServerGoSeen = active.phase12PrimaryServerGoSeen,
            primaryResultSeen = active.phase12PrimaryResultSeen,
            primaryFailureSeen = active.phase12PrimaryFailureSeen,
            secondCastSeen = active.phase12SecondCastSeen,
            secondQueueSeen = active.phase12SecondQueueSeen,
            secondServerGoSeen = active.phase12SecondServerGoSeen,
            secondResultSeen = active.phase12SecondResultSeen,
        },
        distinct = true,
        writeMarker = false,
        announce = true,
    })
    logger.RecordMarker(
        coverage == "deduplicated_prior_activation"
            and "CALIBRATION_PHASE12_STAGE_REUSED"
            or "CALIBRATION_PHASE12_STAGE_OBSERVED",
        MarkerDetails("phase12_stage_finished", {
            phase12StageID = stage and stage.id or active.phase12StageID,
            phase12StageLabel = stage and stage.label or nil,
            coverage = coverage,
            reason = reason,
            observedEventCount = active.phase12ObservedEventCount,
            observedSwingCount = active.phase12ObservedSwingCount,
            observedMainHandCount = active.phase12ObservedMainHandCount,
            observedOffHandCount = active.phase12ObservedOffHandCount,
            observedOutcomeCount = active.phase12ObservedOutcomeCount,
            observedCriticalCount = active.phase12ObservedCriticalCount,
            observedDeepWoundsCount = active.phase12ObservedDeepWoundsCount,
            observedFlurryAuraCount = active.phase12ObservedFlurryAuraCount,
            observedEnrageAuraCount = active.phase12ObservedEnrageAuraCount,
            observedIncomingCount = active.phase12ObservedIncomingCount,
            observedServerGoCount = active.phase12ObservedServerGoCount,
            expectedOutcome = stage and stage.expectedOutcome or nil,
            expectedSuccessEventCount = active.phase12ExpectedSuccessEventCount,
            expectedFailureEventCount = active.phase12ExpectedFailureEventCount,
            primaryCastSeen = active.phase12PrimaryCastSeen,
            primaryQueueSeen = active.phase12PrimaryQueueSeen,
            primaryQueuePoppedSeen = active.phase12PrimaryQueuePoppedSeen,
            primaryServerGoSeen = active.phase12PrimaryServerGoSeen,
            primaryResultSeen = active.phase12PrimaryResultSeen,
            primaryFailureSeen = active.phase12PrimaryFailureSeen,
            secondCastSeen = active.phase12SecondCastSeen,
            secondQueueSeen = active.phase12SecondQueueSeen,
            secondServerGoSeen = active.phase12SecondServerGoSeen,
            secondResultSeen = active.phase12SecondResultSeen,
        })
    )
    CompleteTrial(reason, nil, "phase12_fixed_attempt_hardware_finalize")
end

function tasks.Phase12ManualConditionFailed(stage, message)
    active.phase12PreconditionChecks = (tonumber(active.phase12PreconditionChecks) or 0) + 1
    if active.phase12PreconditionChecks > 20 then
        tasks.Phase12CompleteCurrentTrial(
            stage,
            "环境条件20次检查仍不可观测，固定上限结束",
            "coverage_partial"
        )
        return false
    end
    tasks.RecordDiagnostic({
        decision = "pending",
        code = "phase12_manual_condition",
        text = message,
        details = {
            phase12StageID = stage and stage.id or active.phase12StageID,
            preconditionChecks = active.phase12PreconditionChecks,
        },
        writeMarker = true,
        announce = false,
    })
    tasks.Phase12WaitMessage(message)
    return false
end

function tasks.Phase12CheckManualConditions(stage)
    local moving = tasks.Phase12PlayerIsMoving()
    if stage.moving ~= nil and moving ~= stage.moving then
        return tasks.Phase12ManualConditionFailed(stage, stage.instruction or (stage.moving
            and "请保持角色移动后按键" or "请停下角色后按键"))
    end
    if stage.distanceMin or stage.distanceMax then
        local distance = tasks.Phase12CurrentDistance()
        if distance == nil then
            return tasks.Phase12ManualConditionFailed(stage,
                "暂时读不到目标距离；按提示调整位置后继续")
        end
        if stage.distanceMin and distance < stage.distanceMin then
            return tasks.Phase12ManualConditionFailed(stage,
                (stage.instruction or "请远离目标")
                    .. " 当前距离=" .. tostring(math.floor(distance * 10) / 10))
        end
        if stage.distanceMax and distance > stage.distanceMax then
            return tasks.Phase12ManualConditionFailed(stage,
                (stage.instruction or "请靠近目标")
                    .. " 当前距离=" .. tostring(math.floor(distance * 10) / 10))
        end
    end
    if stage.mainHandRemainingMin or stage.mainHandRemainingMax then
        local remaining = CurrentMainHandRemaining()
        if not remaining
            or (stage.mainHandRemainingMin and remaining < stage.mainHandRemainingMin)
            or (stage.mainHandRemainingMax and remaining > stage.mainHandRemainingMax) then
            return tasks.Phase12ManualConditionFailed(stage,
                "等待挥击窗口；当前主手剩余="
                    .. tostring(remaining and math.floor(remaining * 100) / 100 or "未知") .. "秒")
        end
    end
    if stage.executeTarget then
        local health = tonumber(UnitHealth("target")) or 0
        local maximum = tonumber(UnitHealthMax("target")) or 0
        local percent = maximum > 0 and 100 * health / maximum or 100
        if maximum <= 0 or percent > 20 then
            return tasks.Phase12ManualConditionFailed(stage,
                "斩杀固定尝试暂停：请换到生命≤20%的可攻击目标；当前="
                    .. tostring(math.floor(percent * 10) / 10) .. "%")
        end
    end
    return true
end

function tasks.Phase12RequestStageAction(stage, rage)
    local campaignFlagAlreadySet = stage.campaignFlag
        and active[stage.campaignFlag] == true
    if not campaignFlagAlreadySet then
        if stage.accumulateRageInMelee and stage.minRage
            and rage < stage.minRage then
            RequestAutoAttack()
            tasks.Phase12WaitMessage(stage.label .. " 需要至少 " .. tostring(stage.minRage)
                .. " 怒气；当前=" .. tostring(rage)
                .. "。请先回到近战范围自动攻击积怒，怒气足够后再按距离提示站位")
            return false
        end
        if not tasks.Phase12CheckManualConditions(stage) then
            return false
        end
        local stanceName = stage.stanceName or tasks.Phase12StanceName(stage.requiredStance)
        if stanceName and type(GetShapeshiftForm) == "function" then
            local currentStance = tonumber(GetShapeshiftForm())
            local wantedStance = stanceName == "战斗姿态" and 1
                or (stanceName == "防御姿态" and 2 or 3)
            if currentStance ~= wantedStance then
                logger.RecordMarker(
                    "CALIBRATION_ACTION_REQUESTED",
                    MarkerDetails("phase12_prerequisite_stance_requested", {
                        phase12StageID = stage.id,
                        fromStanceIndex = currentStance,
                        toStanceIndex = wantedStance,
                        spellName = stanceName,
                        castRequestPath = "CastSpellByName",
                    })
                )
                CastSpellByName(stanceName)
                tasks.Phase12WaitMessage("已切换" .. stanceName .. "；下一次按键执行 " .. stage.label)
                return false
            end
        end
        if stage.spellName and stage.action ~= "stance" then
            local remaining = CurrentSpellbookCooldown(stage.spellName)
            local maximumWait = tonumber(stage.maximumCooldownWaitSeconds)
            if remaining and maximumWait and remaining > maximumWait then
                tasks.Phase12CompleteCurrentTrial(
                    stage,
                    stage.spellName .. " 剩余冷却 "
                        .. tostring(math.floor(remaining * 10) / 10)
                        .. " 秒，超过本批次固定等待上限 "
                        .. tostring(maximumWait) .. " 秒",
                    "coverage_partial"
                )
                return false
            end
            if remaining and remaining > 0.05 then
                tasks.Phase12WaitMessage("等待 " .. stage.spellName .. " 冷却；remaining="
                    .. tostring(math.floor(remaining * 100) / 100) .. "秒")
                return false
            end
        end
        if stage.action == "insufficient_queue" and rage >= (stage.rageBelow or 12) then
            local drainRemaining = CurrentSpellbookCooldown("断筋")
            if drainRemaining and drainRemaining > 0.05 then
                tasks.Phase12WaitMessage("等待断筋 GCD 以继续降怒；remaining="
                    .. tostring(math.floor(drainRemaining * 100) / 100) .. "秒")
                return false
            end
            if not StopAutoAttackFromHardware() then
                tasks.Phase12WaitMessage("当前客户端无法自动停止攻击以建立低怒环境")
                return false
            end
            logger.RecordMarker(
                "CALIBRATION_ACTION_REQUESTED",
                MarkerDetails("phase12_low_rage_setup_requested", {
                    phase12StageID = stage.id,
                    rage = rage,
                    rageBelow = stage.rageBelow,
                    drainSpellName = "断筋",
                    stopAttackRequestPath = "Cat2.StopAttack",
                    castRequestPath = "CastSpellByName",
                })
            )
            CastSpellByName("断筋")
            tasks.Phase12WaitMessage("已停止白字并用断筋降怒到 " .. tostring(stage.rageBelow)
                .. " 以下；当前=" .. tostring(rage))
            return false
        end
        if stage.requestAutoAttack and not RequestAutoAttack() then
            return false
        end
        if stage.minRage and rage < stage.minRage then
            tasks.Phase12WaitMessage(stage.label .. " 需要至少 " .. tostring(stage.minRage)
                .. " 怒气；当前=" .. tostring(rage))
            return false
        end
    end
    local marker = logger.RecordMarker(
        campaignFlagAlreadySet and "CALIBRATION_ACTION_DEDUPLICATED"
            or "CALIBRATION_ACTION_REQUESTED",
        MarkerDetails("phase12_action_requested", {
            phase12StageID = stage.id,
            phase12StageLabel = stage.label,
            action = stage.action,
            spellName = stage.spellName,
            spellID = stage.spellID,
            secondSpellName = stage.secondSpellName,
            rage = rage,
            moving = tasks.Phase12PlayerIsMoving(),
            targetMeleeDistance = tasks.Phase12CurrentDistance(),
            expectedRageCost = stage.expectedRageCost,
            expectedImmediateRage = stage.expectedImmediateRage,
            expectedPeriodicTicks = stage.expectedPeriodicTicks,
            expectedCooldownSeconds = stage.expectedCooldownSeconds,
            expectedAuraSeconds = stage.expectedAuraSeconds,
            expectedTriggersGCD = stage.expectedTriggersGCD,
            expectedRetainedRage = stage.expectedRetainedRage,
            expectedSharedCooldownSeconds = stage.expectedSharedCooldownSeconds,
            expectedIncomingRageMultiplier = stage.expectedIncomingRageMultiplier,
            expectedOutcome = stage.expectedOutcome,
            deduplicatedPriorActivation = campaignFlagAlreadySet,
            strictAttempt = (tonumber(active.phase12StrictAttempt) or 0) + 1,
            castRequestPath = campaignFlagAlreadySet and nil or "CastSpellByName",
        })
    )
    active.phase12ActionMarkerSequence = marker and marker.sequence or nil
    active.phase12ActionRequestedAt = GetTime()
    active.actionAttempt = (tonumber(active.actionAttempt) or 0) + 1
    active.phase12DeduplicatedPriorActivation = campaignFlagAlreadySet == true
    active.phase12FirstTargetGUID = CurrentTargetIdentityAndArmor()
    if campaignFlagAlreadySet then
        active.phase12Coverage = "deduplicated_prior_activation"
    end
    if not campaignFlagAlreadySet then
        if stage.action == "observe" then
            -- No action; the marker opens the bounded observation window.
        elseif stage.action == "stance" then
            CastSpellByName(stage.spellName)
        else
            CastSpellByName(stage.spellName)
        end
    end
    if stage.action == "queue_cancel" or stage.action == "queue_replace"
        or stage.action == "queue_stance" or stage.action == "queue_target" then
        active.phase12Substep = "waiting_second_hardware_press"
    else
        active.phase12Substep = "observing"
    end
    SaveActiveCampaignProgress()
    tasks.Phase12WaitMessage("已开始 " .. stage.label .. "；继续按键查看/推进有界观察窗")
    return true
end

function tasks.Phase12HandleSecondQueuePress(stage)
    if GetTime() - (active.phase12ActionRequestedAt or 0) < 0.15 then
        tasks.Phase12WaitMessage("队列动作刚提交；至少等0.15秒再按一次完成第二步")
        return false
    end
    if stage.action == "queue_target" then
        local currentTargetGUID = CurrentTargetIdentityAndArmor()
        if currentTargetGUID == active.phase12FirstTargetGUID then
            active.phase12PreconditionChecks = (tonumber(active.phase12PreconditionChecks) or 0) + 1
            if active.phase12PreconditionChecks <= 20 then
                tasks.Phase12WaitMessage("现在手动选另一个可攻击目标，再按同一个键；插件不会替你选目标")
                return false
            end
            tasks.Phase12RetryOrAdvanceIncomplete(
                stage,
                "第二步目标在20次检查后仍未改变，队列事务无法绑定"
            )
            return false
        end
    end
    local secondTargetGUID = CurrentTargetIdentityAndArmor()
    local marker = logger.RecordMarker(
        "CALIBRATION_ACTION_REQUESTED",
        MarkerDetails("phase12_queue_second_step_requested", {
            phase12StageID = stage.id,
            queueAction = stage.action,
            firstSpellName = stage.spellName,
            secondSpellName = stage.secondSpellName or stage.spellName,
            firstTargetGUID = active.phase12FirstTargetGUID,
            secondTargetGUID = secondTargetGUID,
            castRequestPath = stage.action == "queue_target" and nil or "CastSpellByName",
        })
    )
    active.phase12SecondActionMarkerSequence = marker and marker.sequence or nil
    active.phase12SecondTargetGUID = secondTargetGUID
    if stage.action == "queue_cancel" then
        CastSpellByName(stage.spellName)
    elseif stage.action ~= "queue_target" then
        CastSpellByName(stage.secondSpellName)
    end
    active.phase12Substep = "observing"
    active.phase12ActionRequestedAt = GetTime()
    SaveActiveCampaignProgress()
    tasks.Phase12WaitMessage("队列第二步已提交；等待完整结果窗口")
    return true
end

function tasks.Phase12CurrentStanceMatches(spellName)
    if type(GetShapeshiftForm) ~= "function" then
        return false
    end
    local wanted = spellName == "战斗姿态" and 1
        or (spellName == "防御姿态" and 2
            or (spellName == "狂暴姿态" and 3 or nil))
    return wanted ~= nil and tonumber(GetShapeshiftForm()) == wanted
end

function tasks.Phase12StageSucceeded(stage)
    if not stage then
        return false, "脚本阶段缺失"
    end
    if active.phase12DeduplicatedPriorActivation == true then
        if stage.campaignFlag and active[stage.campaignFlag] == true then
            return true, "同一campaign内已有绑定的server GO，复用一次性激活证据"
        end
        return false, "去重标记没有对应的campaign激活证据"
    end

    local taskID = active.task.id
    local action = stage.action
    if action == "observe" then
        if taskID == "warrior_fury_dual_wield_mechanics_phase12" then
            return (tonumber(active.phase12ObservedMainHandCount) or 0) > 0
                    and (tonumber(active.phase12ObservedOffHandCount) or 0) > 0,
                "需要当前窗口内同时观察到主手与副手白字"
        elseif taskID == "warrior_fury_flurry_deep_wounds_phase12" then
            if stage.id == "deep_wounds_refresh" then
                return (tonumber(active.phase12ObservedDeepWoundsCount) or 0) > 0,
                    "需要当前窗口内的重伤 12721 事件"
            elseif stage.id == "flurry_refresh" or stage.id == "flurry_timer_rescale" then
                return (tonumber(active.phase12ObservedCriticalCount) or 0) > 0
                        and (tonumber(active.phase12ObservedFlurryAuraCount) or 0) > 0,
                    "需要同一窗口内的暴击与乱舞 aura 证据"
            end
            return (tonumber(active.phase12ObservedMainHandCount) or 0) > 0,
                "需要当前窗口内至少一次主手白字"
        elseif taskID == "warrior_fury_hostile_incoming_phase12" then
            local incoming = (tonumber(active.phase12ObservedIncomingCount) or 0) > 0
            if stage.id == "enrage_window" then
                return incoming and (tonumber(active.phase12ObservedEnrageAuraCount) or 0) > 0,
                    "需要同一窗口内的受击与狂怒 aura 证据"
            end
            return incoming, "需要当前窗口内明确的玩家受击事件"
        end
        return (tonumber(active.phase12ObservedSwingCount) or 0) > 0,
            "观察阶段需要当前窗口内至少一次白字"
    end

    if action == "insufficient_queue" or stage.expectedOutcome == "failure" then
        return active.phase12PrimaryFailureSeen == true,
            "需要与当前动作spellID匹配的客户端/服务端失败事件"
    elseif stage.expectedOutcome == "cast_success_no_target" then
        return active.phase12PrimaryCastSeen == true
                and active.phase12PrimaryServerGoSeen == true
                and tonumber(active.phase12PrimaryTargetsHit) == 0,
            "需要当前动作的cast/server GO以及GO事件中的targetsHit=0"
    elseif action == "queue_cancel" then
        return active.phase12SecondActionMarkerSequence ~= nil
                and active.phase12PrimaryQueueSeen == true
                and active.phase12PrimaryQueuePoppedSeen == true
                and (tonumber(active.phase12PrimaryQueuePoppedSequence) or 0)
                    > (tonumber(active.phase12SecondActionMarkerSequence) or 0)
                and active.phase12PrimaryServerGoSeen ~= true
                and active.phase12PrimaryResultSeen ~= true,
            "需要当前事务的queue accepted与第二步后的queue popped"
    elseif action == "queue_replace" then
        return active.phase12SecondActionMarkerSequence ~= nil
                and active.phase12PrimaryCastSeen == true
                and active.phase12PrimaryQueueSeen == true
                and active.phase12PrimaryServerGoSeen ~= true
                and active.phase12PrimaryResultSeen ~= true
                and active.phase12SecondCastSeen == true
                and active.phase12SecondQueueSeen == true
                and (tonumber(active.phase12SecondQueueSequence) or 0)
                    > (tonumber(active.phase12SecondActionMarkerSequence) or 0)
                and active.phase12SecondServerGoSeen == true
                and active.phase12SecondResultSeen == true
                and (tonumber(active.phase12SecondServerGoSequence) or 0)
                    > (tonumber(active.phase12SecondQueueSequence) or 0)
                and (tonumber(active.phase12SecondResultSequence) or 0)
                    > (tonumber(active.phase12SecondServerGoSequence) or 0),
            "需要当前事务中第一技能入队、第二技能替换入队并产生GO/结果"
    elseif action == "queue_stance" then
        return active.phase12SecondActionMarkerSequence ~= nil
                and active.phase12PrimaryQueueSeen == true
                and active.phase12SecondCastSeen == true
                and active.phase12SecondServerGoSeen == true
                and tasks.Phase12CurrentStanceMatches(stage.secondSpellName),
            "需要当前事务中next-swing入队并由第二步完成姿态切换"
    elseif action == "queue_target" then
        return active.phase12SecondActionMarkerSequence ~= nil
                and active.phase12PrimaryQueueSeen == true
                and active.phase12FirstTargetGUID ~= active.phase12SecondTargetGUID
                and active.phase12PrimaryResultSeen == true
                and active.phase12PrimaryResultTargetGUID == active.phase12SecondTargetGUID,
            "需要换目标后由同一next-swing事务在第二目标产生结果"
    elseif action == "stance" then
        return active.phase12PrimaryCastSeen == true
                and active.phase12PrimaryServerGoSeen == true
                and tasks.Phase12CurrentStanceMatches(stage.spellName),
            "需要当前姿态动作的cast、server GO与最终姿态一致"
    end

    if stage.spellName == "英勇打击" or stage.spellName == "顺劈斩" then
        local succeeded = active.phase12PrimaryCastSeen == true
            and active.phase12PrimaryQueueSeen == true
            and active.phase12PrimaryServerGoSeen == true
            and active.phase12PrimaryResultSeen == true
        if taskID == "warrior_fury_dual_wield_mechanics_phase12" then
            succeeded = succeeded
                and (tonumber(active.phase12ObservedOffHandCount) or 0) > 0
        end
        return succeeded,
            "需要当前next-swing事务的cast/queue/GO/结果"
    elseif action == "cast_once" then
        local succeeded = active.phase12PrimaryCastSeen == true
            and active.phase12PrimaryServerGoSeen == true
            and (not stage.campaignFlag or active[stage.campaignFlag] == true)
        if stage.id == "bloodrage" then
            succeeded = succeeded and (tonumber(active.phase12ObservedRageCount) or 0) > 0
        end
        return succeeded,
            "需要当前一次性动作的cast/server GO/campaign flag证据"
    elseif taskID == "warrior_fury_hostile_incoming_phase12" then
        return active.phase12PrimaryCastSeen == true
                and active.phase12PrimaryServerGoSeen == true
                and (tonumber(active.phase12ObservedIncomingCount) or 0) > 0,
            "需要当前动作的cast/GO以及动作后的受击证据"
    end

    return active.phase12PrimaryCastSeen == true
            and active.phase12PrimaryServerGoSeen == true
            and active.phase12PrimaryResultSeen == true,
        "需要与当前动作绑定的cast、server GO和damage/miss结果"
end

function tasks.Phase12HandleScriptedOneKey(rage)
    local stage = active.task.phase12Trials[active.trial]
    if not stage then
        active.trial = active.requiredTrials
        tasks.Phase12CompleteCurrentTrial(nil, "脚本阶段缺失，固定上限结束", "coverage_partial")
        return
    end
    if not tasks.Phase12EnsureWeaponLoadout(active.task.phase12Loadout or "original") then
        return
    end
    if active.phase12Substep == "waiting_second_hardware_press" then
        tasks.Phase12HandleSecondQueuePress(stage)
        return
    end
    if not active.phase12ActionRequestedAt then
        tasks.Phase12RequestStageAction(stage, rage)
        return
    end
    local elapsed = GetTime() - active.phase12ActionRequestedAt
    local observeSeconds = tonumber(stage.observeSeconds) or 3
    if elapsed < observeSeconds then
        tasks.Phase12WaitMessage(stage.label .. " 正在观察："
            .. tostring(math.floor(elapsed * 10) / 10) .. "/"
            .. tostring(observeSeconds) .. "秒；events="
            .. tostring(active.phase12ObservedEventCount or 0) .. "，swings="
            .. tostring(active.phase12ObservedSwingCount or 0))
        return
    end
    local succeeded, predicateReason = tasks.Phase12StageSucceeded(stage)
    tasks.Phase12CompleteCurrentTrial(
        stage,
        succeeded and (stage.label .. " 严格成功谓词满足")
            or (stage.label .. " 证据不完整：" .. tostring(predicateReason)),
        succeeded and (active.phase12Coverage or "observed") or "coverage_partial"
    )
end

function tasks.Phase12HandleRestoreOneKey()
    if not tasks.Phase12EnsureWeaponLoadout("original") then
        return
    end
    local currentStance = type(GetShapeshiftForm) == "function"
        and tonumber(GetShapeshiftForm()) or nil
    if active.originalStanceIndex and currentStance ~= active.originalStanceIndex then
        local stanceName = tasks.Phase12StanceName(active.originalStanceIndex)
        if not stanceName then
            tasks.Phase12WaitMessage("无法识别原姿态 index=" .. tostring(active.originalStanceIndex))
            return
        end
        logger.RecordMarker(
            "CALIBRATION_ACTION_REQUESTED",
            MarkerDetails("phase12_original_stance_restore_requested", {
                fromStanceIndex = currentStance,
                toStanceIndex = active.originalStanceIndex,
                spellName = stanceName,
                castRequestPath = "CastSpellByName",
            })
        )
        CastSpellByName(stanceName)
        tasks.Phase12WaitMessage("已请求恢复原姿态 " .. stanceName .. "；下一次按键核对")
        return
    end
    logger.RecordMarker(
        "CALIBRATION_LOADOUT_RESTORE_CONFIRMED",
        MarkerDetails("phase12_original_loadout_restored", {
            originalMainHandItemID = active.originalMainHandItemID,
            originalOffHandItemID = active.originalOffHandItemID,
            originalStanceIndex = active.originalStanceIndex,
            restoredStanceIndex = currentStance,
        })
    )
    CompleteTrial("原主副手与姿态已恢复", nil, "automatic_hardware_verified")
end

function tasks.HandleFuryPhase12OneKey(rage)
    if IsPhase12BridgeKind(active.task.completionKind) then
        if tasks.FinishPhase12BridgeAtAttemptLimit() then
            return true
        end
        return false
    end
    if active.task.completionKind == "fury_phase12_restore_loadout" then
        tasks.Phase12HandleRestoreOneKey()
        return
    end
    if type(active.task.phase12Trials) == "table" then
        tasks.Phase12HandleScriptedOneKey(rage)
        return
    end
    PrintMessage("Phase12 处理器收到未知任务：" .. tostring(active.task.id))
end

function tasks.Phase12ResultMatchesTransactionTarget(stage, record, secondTransaction)
    local observedTargetGUID = record and record.targetGUID or nil
    local expectedTargetGUID
    if stage and stage.action == "queue_target" then
        expectedTargetGUID = active.phase12SecondTargetGUID
    elseif secondTransaction then
        expectedTargetGUID = active.phase12SecondTargetGUID
            or active.phase12FirstTargetGUID
    else
        expectedTargetGUID = active.phase12PrimaryCastTargetGUID
            or active.phase12FirstTargetGUID
    end
    return observedTargetGUID ~= nil
        and expectedTargetGUID ~= nil
        and observedTargetGUID == expectedTargetGUID
end

function tasks.ObserveFuryPhase12(eventName, record)
    if not active or type(active.task.phase12Trials) ~= "table" then
        return
    end
    local sequence = tonumber(record and record.sequence) or 0
    local actionMarkerSequence = tonumber(active.phase12ActionMarkerSequence) or 0
    if actionMarkerSequence <= 0 or sequence <= actionMarkerSequence then
        return
    end

    local stage = active.task.phase12Trials[active.trial]
    if not stage then
        return
    end
    active.phase12ObservedEventCount = (tonumber(active.phase12ObservedEventCount) or 0) + 1

    local secondMarkerSequence = tonumber(active.phase12SecondActionMarkerSequence) or 0
    local afterSecondMarker = secondMarkerSequence > actionMarkerSequence
        and sequence > secondMarkerSequence
    local primarySpell = tasks.Phase12StageMatchesPrimarySpell(stage, record.spellID)
    local primaryResultSpell = tasks.Phase12StageMatchesSpell(stage, record.spellID)
    local secondSpell = tasks.Phase12StageMatchesSecondSpell(stage, record.spellID, false)
    local secondResultSpell = tasks.Phase12StageMatchesSecondSpell(stage, record.spellID, true)

    if eventName == "SPELL_CAST_EVENT" then
        if afterSecondMarker and secondSpell then
            if record.castSucceeded == true then
                active.phase12SecondCastSeen = true
                active.phase12SecondCastSequence = sequence
                if tonumber(record.castType) == 2 then
                    active.phase12SecondQueueSeen = true
                    if not active.phase12SecondQueueSequence then
                        active.phase12SecondQueueSequence = sequence
                    end
                end
            else
                active.phase12SecondFailureSeen = true
                active.phase12SecondFailureSequence = sequence
                tasks.RecordDiagnostic({
                    decision = "rejected",
                    code = "client_cast_rejected",
                    eventName = eventName,
                    record = record,
                    details = {
                        transaction = "second",
                        spellID = record.spellID,
                        castSucceeded = record.castSucceeded,
                        spellResult = record.spellResult,
                    },
                    distinct = true,
                    writeMarker = true,
                    announce = true,
                })
            end
        elseif primarySpell then
            if record.castSucceeded == true then
                if active.phase12PrimaryCastSeen ~= true then
                    active.phase12PrimaryCastSequence = sequence
                    active.phase12PrimaryCastTargetGUID = record.targetGUID
                        or active.phase12FirstTargetGUID
                end
                active.phase12PrimaryCastSeen = true
                if tonumber(record.castType) == 2 then
                    active.phase12PrimaryQueueSeen = true
                    if not active.phase12PrimaryQueueSequence then
                        active.phase12PrimaryQueueSequence = sequence
                    end
                end
            else
                active.phase12PrimaryFailureSeen = true
                active.phase12PrimaryFailureSequence = sequence
                active.phase12ExpectedFailureEventCount =
                    (tonumber(active.phase12ExpectedFailureEventCount) or 0) + 1
                tasks.RecordDiagnostic({
                    decision = "rejected",
                    code = "client_cast_rejected",
                    eventName = eventName,
                    record = record,
                    details = {
                        transaction = "primary",
                        spellID = record.spellID,
                        castSucceeded = record.castSucceeded,
                        spellResult = record.spellResult,
                        expectedOutcome = stage.expectedOutcome,
                    },
                    distinct = true,
                    writeMarker = true,
                    announce = stage.expectedOutcome ~= "failure",
                })
            end
        end
    elseif eventName == "SPELL_QUEUE_EVENT" then
        if afterSecondMarker and stage.action == "queue_cancel" and primarySpell then
            if tonumber(record.queueEventCode) == 1 then
                active.phase12PrimaryQueuePoppedSeen = true
                active.phase12PrimaryQueuePoppedSequence = sequence
            end
        elseif afterSecondMarker and secondSpell then
            if tonumber(record.queueEventCode) == 0 then
                active.phase12SecondQueueSeen = true
                active.phase12SecondQueueSequence = sequence
            elseif tonumber(record.queueEventCode) == 1 then
                active.phase12SecondQueuePoppedSeen = true
                active.phase12SecondQueuePoppedSequence = sequence
            end
        elseif primarySpell then
            if tonumber(record.queueEventCode) == 0 then
                active.phase12PrimaryQueueSeen = true
                active.phase12PrimaryQueueSequence = sequence
            elseif tonumber(record.queueEventCode) == 1 then
                active.phase12PrimaryQueuePoppedSeen = true
                active.phase12PrimaryQueuePoppedSequence = sequence
            end
        end
    elseif eventName == "SPELL_GO_SELF" then
        local secondCastSequence = tonumber(active.phase12SecondCastSequence) or 0
        local primaryCastSequence = tonumber(active.phase12PrimaryCastSequence) or 0
        if afterSecondMarker and secondResultSpell
            and active.phase12SecondCastSeen == true
            and sequence > secondCastSequence then
            active.phase12SecondServerGoSeen = true
            active.phase12SecondServerGoSequence = sequence
            active.phase12ObservedServerGoCount =
                (tonumber(active.phase12ObservedServerGoCount) or 0) + 1
            active.phase12ExpectedSuccessEventCount =
                (tonumber(active.phase12ExpectedSuccessEventCount) or 0) + 1
        elseif primaryResultSpell
            and active.phase12PrimaryCastSeen == true
            and sequence > primaryCastSequence then
            active.phase12PrimaryServerGoSeen = true
            active.phase12PrimaryServerGoSequence = sequence
            active.phase12PrimaryTargetsHit = tonumber(record.targetsHit)
            active.phase12PrimaryTargetsMissed = tonumber(record.targetsMissed)
            active.phase12ObservedServerGoCount =
                (tonumber(active.phase12ObservedServerGoCount) or 0) + 1
            active.phase12ExpectedSuccessEventCount =
                (tonumber(active.phase12ExpectedSuccessEventCount) or 0) + 1
            if stage.campaignFlag then
                active[stage.campaignFlag] = true
                SaveActiveCampaignProgress()
            end
        end
    elseif eventName == "SPELL_DAMAGE_EVENT_SELF" or eventName == "SPELL_MISS_SELF" then
        local secondGoSequence = tonumber(active.phase12SecondServerGoSequence) or 0
        local primaryGoSequence = tonumber(active.phase12PrimaryServerGoSequence) or 0
        if afterSecondMarker and secondResultSpell then
            if active.phase12SecondServerGoSeen ~= true
                or sequence <= secondGoSequence then
                tasks.RecordDiagnostic({
                    decision = "rejected",
                    code = "result_before_server_go",
                    eventName = eventName,
                    record = record,
                    details = {
                        transaction = "second",
                        spellID = record.spellID,
                        serverGoSeen = active.phase12SecondServerGoSeen,
                        serverGoSequence = active.phase12SecondServerGoSequence,
                    },
                    distinct = true,
                    writeMarker = true,
                    announce = true,
                })
            elseif record.targetGUID == nil then
                tasks.RecordDiagnostic({
                    decision = "rejected",
                    code = "missing_result_target_guid",
                    eventName = eventName,
                    record = record,
                    details = {
                        transaction = "second",
                        spellID = record.spellID,
                        expectedTargetGUID = active.phase12SecondTargetGUID
                            or active.phase12FirstTargetGUID,
                    },
                    distinct = true,
                    writeMarker = true,
                    announce = true,
                })
            elseif not tasks.Phase12ResultMatchesTransactionTarget(stage, record, true) then
                tasks.RecordDiagnostic({
                    decision = "rejected",
                    code = "result_target_mismatch",
                    eventName = eventName,
                    record = record,
                    details = {
                        transaction = "second",
                        spellID = record.spellID,
                        observedTargetGUID = record.targetGUID,
                        expectedTargetGUID = active.phase12SecondTargetGUID
                            or active.phase12FirstTargetGUID,
                    },
                    distinct = true,
                    writeMarker = true,
                    announce = true,
                })
            elseif sequence > secondGoSequence then
                active.phase12SecondResultSeen = true
                active.phase12SecondResultSequence = sequence
                active.phase12SecondResultTargetGUID = record.targetGUID
                active.phase12ObservedOutcomeCount =
                    (tonumber(active.phase12ObservedOutcomeCount) or 0) + 1
                active.phase12ExpectedSuccessEventCount =
                    (tonumber(active.phase12ExpectedSuccessEventCount) or 0) + 1
            end
        elseif primaryResultSpell then
            if active.phase12PrimaryServerGoSeen ~= true
                or sequence <= primaryGoSequence then
                tasks.RecordDiagnostic({
                    decision = "rejected",
                    code = "result_before_server_go",
                    eventName = eventName,
                    record = record,
                    details = {
                        transaction = "primary",
                        spellID = record.spellID,
                        serverGoSeen = active.phase12PrimaryServerGoSeen,
                        serverGoSequence = active.phase12PrimaryServerGoSequence,
                    },
                    distinct = true,
                    writeMarker = true,
                    announce = true,
                })
            elseif record.targetGUID == nil then
                tasks.RecordDiagnostic({
                    decision = "rejected",
                    code = "missing_result_target_guid",
                    eventName = eventName,
                    record = record,
                    details = {
                        transaction = "primary",
                        spellID = record.spellID,
                        expectedTargetGUID = active.phase12PrimaryCastTargetGUID
                            or active.phase12FirstTargetGUID,
                    },
                    distinct = true,
                    writeMarker = true,
                    announce = true,
                })
            elseif not tasks.Phase12ResultMatchesTransactionTarget(stage, record, false) then
                tasks.RecordDiagnostic({
                    decision = "rejected",
                    code = "result_target_mismatch",
                    eventName = eventName,
                    record = record,
                    details = {
                        transaction = "primary",
                        spellID = record.spellID,
                        observedTargetGUID = record.targetGUID,
                        expectedTargetGUID = active.phase12PrimaryCastTargetGUID
                            or active.phase12FirstTargetGUID,
                    },
                    distinct = true,
                    writeMarker = true,
                    announce = true,
                })
            elseif sequence > primaryGoSequence then
                active.phase12PrimaryResultSeen = true
                active.phase12PrimaryResultSequence = sequence
                active.phase12PrimaryResultTargetGUID = record.targetGUID
                active.phase12ObservedOutcomeCount =
                    (tonumber(active.phase12ObservedOutcomeCount) or 0) + 1
                active.phase12ExpectedSuccessEventCount =
                    (tonumber(active.phase12ExpectedSuccessEventCount) or 0) + 1
            end
        end
        if (active.phase12PrimaryResultSequence == sequence
                or active.phase12SecondResultSequence == sequence) then
            local hitInfo = math.floor(tonumber(record.hitInfo) or 0)
            if Remainder(math.floor(hitInfo / 128), 2) == 1 then
                active.phase12ObservedCriticalCount =
                    (tonumber(active.phase12ObservedCriticalCount) or 0) + 1
            end
        end
    elseif eventName == "SPELL_FAILED_SELF" then
        if afterSecondMarker and secondResultSpell then
            active.phase12SecondFailureSeen = true
            active.phase12SecondFailureSequence = sequence
            tasks.RecordDiagnostic({
                decision = "rejected",
                code = "server_cast_failed",
                eventName = eventName,
                record = record,
                details = {
                    transaction = "second",
                    spellID = record.spellID,
                    spellResult = record.spellResult,
                },
                distinct = true,
                writeMarker = true,
                announce = true,
            })
        elseif primaryResultSpell then
            active.phase12PrimaryFailureSeen = true
            active.phase12PrimaryFailureSequence = sequence
            active.phase12ExpectedFailureEventCount =
                (tonumber(active.phase12ExpectedFailureEventCount) or 0) + 1
            tasks.RecordDiagnostic({
                decision = "rejected",
                code = "server_cast_failed",
                eventName = eventName,
                record = record,
                details = {
                    transaction = "primary",
                    spellID = record.spellID,
                    spellResult = record.spellResult,
                    expectedOutcome = stage.expectedOutcome,
                },
                distinct = true,
                writeMarker = true,
                announce = stage.expectedOutcome ~= "failure",
            })
        end
    elseif eventName == "AUTO_ATTACK_SELF" then
        active.phase12ObservedSwingCount = (tonumber(active.phase12ObservedSwingCount) or 0) + 1
        if IsOffHandAutoAttack(record.hitInfo) then
            active.phase12ObservedOffHandCount =
                (tonumber(active.phase12ObservedOffHandCount) or 0) + 1
        else
            active.phase12ObservedMainHandCount =
                (tonumber(active.phase12ObservedMainHandCount) or 0) + 1
        end
        local hitInfo = math.floor(tonumber(record.hitInfo) or 0)
        if Remainder(math.floor(hitInfo / 128), 2) == 1 then
            active.phase12ObservedCriticalCount =
                (tonumber(active.phase12ObservedCriticalCount) or 0) + 1
        end
    elseif eventName == "UNIT_COMBAT" then
        local unit = record.unit or record.arg1
        local actionIsBound = stage.action == "observe"
            or active.phase12PrimaryServerGoSeen == true
        if actionIsBound and (unit == "player" or record.unitIsPlayer == true) then
            active.phase12ObservedIncomingCount =
                (tonumber(active.phase12ObservedIncomingCount) or 0) + 1
        end
    else
        local observedRage = PlayerRageFromRecord(eventName, record)
        if observedRage ~= nil and active.phase12PrimaryServerGoSeen == true
            and sequence > (tonumber(active.phase12PrimaryServerGoSequence) or 0) then
            active.phase12ObservedRageCount =
                (tonumber(active.phase12ObservedRageCount) or 0) + 1
        end
    end

    local spellID = tonumber(record.spellID)
    if spellID == 12721 then
        active.phase12ObservedDeepWoundsCount =
            (tonumber(active.phase12ObservedDeepWoundsCount) or 0) + 1
    elseif spellID == 12966 or spellID == 12967 or spellID == 12968
        or spellID == 12969 or spellID == 12970 then
        active.phase12ObservedFlurryAuraCount =
            (tonumber(active.phase12ObservedFlurryAuraCount) or 0) + 1
    elseif spellID == 12880 or spellID == 14201 or spellID == 14202
        or spellID == 14203 or spellID == 14204 then
        active.phase12ObservedEnrageAuraCount =
            (tonumber(active.phase12ObservedEnrageAuraCount) or 0) + 1
    end
end

function tasks.RecordLegacyActionRequest(kind, spellName, rage)
    tasks.RecordDiagnostic({
        decision = "pending",
        code = "action_requested",
        text = "已从硬件按键提交 " .. tostring(spellName) .. "；等待 typed 事件确认",
        details = {
            completionKind = kind,
            spellName = spellName,
            rage = rage,
            castRequestPath = "CastSpellByName",
        },
        distinct = true,
        writeMarker = false,
        announce = false,
    })
    local marker = logger.RecordMarker(
        "CALIBRATION_ACTION_REQUESTED",
        MarkerDetails("legacy_action_requested", {
            completionKind = kind,
            spellName = spellName,
            rage = rage,
            castRequestPath = "CastSpellByName",
        })
    )
    active.legacyActionRequestedAt = GetTime()
    active.legacyActionRequestSequence = marker and marker.sequence or nil
end

function tasks.RecordLegacyPendingDiagnostic(kind)
    local text = "技能事务仍未收齐证据"
    if kind == "bloodthirst_crit" then
        text = "嗜血已接受，正在等待本次伤害结果及暴击判定"
    elseif kind == "bloodthirst_transition" then
        text = "嗜血已接受；等待 cast/GO/结果/怒气："
            .. tostring(active.actionSeen) .. "/" .. tostring(active.serverGoSeen)
            .. "/" .. tostring(active.resultSeen) .. "/" .. tostring(active.resourceSeen)
    elseif kind == "execute_transition" then
        text = "斩杀已接受；等待 cast/GO/结果/怒气："
            .. tostring(active.actionSeen) .. "/" .. tostring(active.serverGoSeen)
            .. "/" .. tostring(active.resultSeen) .. "/" .. tostring(active.resourceSeen)
    elseif kind == "heroic_strike_queue_swing" then
        text = "英勇打击事务等待 cast/queue/GO/结果/怒气："
            .. tostring(active.actionSeen) .. "/" .. tostring(active.queueSeen)
            .. "/" .. tostring(active.serverGoSeen) .. "/"
            .. tostring(active.resultSeen) .. "/" .. tostring(active.resourceSeen)
    elseif kind == "cleave_queue_swing" then
        text = "顺劈斩事务等待 cast/queue/GO/结果/怒气/下一主手："
            .. tostring(active.actionSeen) .. "/" .. tostring(active.queueSeen)
            .. "/" .. tostring(active.serverGoSeen) .. "/"
            .. tostring(active.resultSeen) .. "/" .. tostring(active.resourceSeen)
            .. "/" .. tostring(active.nextMainHandSeen)
    elseif kind == "whirlwind_cooldown_transition" then
        text = "旋风斩事务等待 GO/结果/cooldown："
            .. tostring(active.serverGoSeen) .. "/" .. tostring(active.resultSeen)
            .. "/" .. tostring(active.cooldownObservationSequence ~= nil)
    end
    tasks.RecordDiagnostic({
        decision = "pending",
        code = "waiting_typed_evidence",
        text = text,
        details = {
            completionKind = kind,
            actionSeen = active.actionSeen,
            queueSeen = active.queueSeen,
            queuePoppedSeen = active.queuePoppedSeen,
            serverGoSeen = active.serverGoSeen,
            resultSeen = active.resultSeen,
            resourceSeen = active.resourceSeen,
            nextMainHandSeen = active.nextMainHandSeen,
            cooldownObservationSeen = active.cooldownObservationSequence ~= nil,
            actionStartSequence = active.actionStartSequence,
        },
        writeMarker = true,
        announce = true,
    })
end

function tasks.OneKey()
    if not active then
        local campaign = EnsureCampaignDatabase()
        local definition = tasks.CampaignDefinition(campaign.campaignId)
        if definition and not tasks.IsRepairBaseEligible(campaign)
            and (campaign.status == "awaiting_export_reload"
                or campaign.status == "exported_reload_seen") then
            if campaign.status == "awaiting_export_reload" then
                ShowExportGuide()
                PrintMessage(campaign.collectionPartial == true
                    and "采集已结束但存在明确缺口；现在只需一次 /reload。"
                    or "战斗阶段已完成；现在只需一次 /reload。")
            else
                ShowExportedGuide()
                PrintMessage(campaign.collectionPartial == true
                    and "带明确缺口的采集数据已经写盘；无需再操作。"
                    or "最终数据已经写盘；无需再操作。")
            end
            return
        end
        if not tasks.StartAuto() then
            return
        end
    end

    if not active or not active.campaignRunID then
        PrintMessage("一键宏只服务于 /boccal auto 自动流程。")
        return
    end
    local rage = tonumber(UnitMana("player")) or 0
    local kind = active.task.completionKind
    if kind == "fury_phase12_restore_loadout"
        or type(active.task.phase12Trials) == "table" then
        tasks.HandleFuryPhase12OneKey(rage)
        return
    elseif kind == "white_swing_rage_formula_holdout"
        or IsCombatWarmupWhiteRageKind(kind) then
        if IsPhase12BridgeKind(kind)
            and tasks.HandleFuryPhase12OneKey(rage) then
            return
        end
        HandleBloodthirstArmorOneKey(rage)
        return
    elseif IsWhiteRageWeaponKind(kind)
        or kind == "restore_calibration_weapon" then
        tasks.HandlePhase7OneKey(rage)
        return
    elseif kind == "bloodthirst_armor_strata_damage"
        or kind == "white_swing_rage_armor_strata" then
        HandleBloodthirstArmorOneKey(rage)
        return
    elseif kind == "bloodthirst_ap_strata_damage" then
        HandleBloodthirstAPOneKey(rage)
        return
    elseif kind == "slam_timing_transition" and active.actionSeen then
        if HandlePendingSlamAttempt() then
            return
        end
    elseif kind ~= "heroic_strike_queue_swing"
        and kind ~= "whirlwind_cooldown_transition"
        and kind ~= "cleave_queue_swing"
        and (active.actionSeen or active.queueSeen) then
        tasks.RecordLegacyPendingDiagnostic(kind)
        return
    end
    if kind == "whirlwind_cooldown_transition" then
        if not RequestAutoAttack() or not EnsurePhase3RavagerRank() then
            return
        end
        if type(GetShapeshiftForm) == "function" then
            local succeeded, stanceIndex = pcall(GetShapeshiftForm)
            if succeeded and tonumber(stanceIndex) ~= 3 then
                Phase3WaitMessage("当前不在狂暴姿态；本次按键只切换狂暴姿态，下次按键再施放旋风斩")
                CastSpellByName("狂暴姿态")
                return
            end
        end
        if active.whirlwindPhase == "first_pending"
            or active.whirlwindPhase == "second_pending" then
            tasks.RecordLegacyPendingDiagnostic(kind)
            Phase3WaitMessage("旋风斩已提交；等待 server GO 与结果事件")
            return
        end
        local cooldownRemaining, _, cooldownDuration = CurrentSpellbookCooldown("旋风斩")
        if cooldownRemaining and cooldownRemaining > 0.05 then
            Phase3WaitMessage(
                "等待旋风斩冷却；当前 remaining="
                .. tostring(math.floor(cooldownRemaining * 100) / 100)
                .. " 秒，duration=" .. tostring(cooldownDuration or "未知")
            )
            return
        end
        if rage < 25 then
            Phase3WaitMessage("当前怒气 " .. tostring(rage) .. "；旋风斩至少需要 25 怒气")
            return
        end
        local castOrdinal = active.whirlwindPhase == "cooldown_wait" and 2 or 1
        logger.RecordMarker(
            "CALIBRATION_ACTION_REQUESTED",
            MarkerDetails("whirlwind_action_requested", {
                castOrdinal = castOrdinal,
                cooldownRemaining = cooldownRemaining,
                cooldownDuration = cooldownDuration,
                castRequestPath = "CastSpellByName",
            })
        )
        CastSpellByName("旋风斩")
    elseif kind == "cleave_queue_swing" then
        if not RequestAutoAttack() or not EnsurePhase3RavagerRank() then
            return
        end
        if active.actionSeen then
            tasks.RecordLegacyPendingDiagnostic(kind)
            Phase3WaitMessage("顺劈斩已提交；等待 next-swing 与随后主手白字证据")
            return
        end
        if active.queueSeen and not active.queuePoppedSeen then
            tasks.RecordLegacyPendingDiagnostic(kind)
            Phase3WaitMessage("顺劈斩已在 on-swing buffer；等待服务器接受")
            return
        end
        if active.queueSeen and active.queuePoppedSeen then
            ResetCleaveAttemptForRetry()
        end
        local cleaveCost = active.expectedRageCost or 18
        if rage < cleaveCost then
            Phase3WaitMessage(
                "当前怒气 " .. tostring(rage) .. "；顺劈斩需要至少 "
                .. tostring(cleaveCost) .. " 怒气"
            )
            return
        end
        logger.RecordMarker(
            "CALIBRATION_ACTION_REQUESTED",
            MarkerDetails("cleave_action_requested", {
                expectedRageCost = cleaveCost,
                castRequestPath = "CastSpellByName",
            })
        )
        CastSpellByName("顺劈斩")
    elseif kind == "white_swing_rage_transition" then
        if not RequestAutoAttack() or not EnsurePhase3RavagerRank() then
            return
        end
        HandleWhiteRageSamplingOneKey(rage)
    elseif kind == "bloodthirst_transition" then
        if not RequestAutoAttack() then
            return
        end
        if active.readyAfterSwingAt and GetTime() - active.readyAfterSwingAt > 0.8 then
            active.readyAfterSwing = false
            active.readyAfterSwingAt = nil
        end
        if not active.readyAfterSwing then
            PrintMessage("等待下一次主手白字；继续按同一个宏键即可。")
            return
        end
        if rage < 35 then
            PrintMessage("当前怒气 " .. tostring(rage) .. "；至少 35 后继续按同一个宏键。")
            return
        end
        tasks.RecordLegacyActionRequest(kind, "嗜血", rage)
        CastSpellByName("嗜血")
    elseif kind == "heroic_strike_queue_swing" then
        if not RequestAutoAttack() then
            return
        end
        if active.actionSeen then
            tasks.RecordLegacyPendingDiagnostic(kind)
            return
        end
        if active.queueSeen and not active.queuePoppedSeen then
            tasks.RecordLegacyPendingDiagnostic(kind)
            return
        end
        if active.queueSeen and active.queuePoppedSeen then
            -- A buffered on-swing request was popped without a successful
            -- client cast. It is no longer queued, so the next hardware press
            -- may safely submit it again.
            ResetHeroicStrikeAttemptForRetry()
        end
        local heroicStrikeCost = 15
        if type(Cat2) == "table" and type(Cat2.IsTalentLearned) == "function" then
            local succeeded, talentRank = pcall(Cat2.IsTalentLearned, 1, 1)
            if succeeded and type(talentRank) == "number" then
                heroicStrikeCost = heroicStrikeCost - talentRank
            end
        end
        if rage < heroicStrikeCost then
            PrintMessage(
                "当前怒气 " .. tostring(rage) .. "；至少 "
                .. tostring(heroicStrikeCost) .. " 后继续按同一个宏键。"
            )
            return
        end
        tasks.RecordLegacyActionRequest(kind, "英勇打击", rage)
        CastSpellByName("英勇打击")
    elseif kind == "bloodthirst_crit" then
        if not RequestAutoAttack() then
            return
        end
        if rage < 30 then
            PrintMessage("当前怒气 " .. tostring(rage) .. "；至少 30 后继续按同一个宏键。")
            return
        end
        tasks.RecordLegacyActionRequest(kind, "嗜血", rage)
        CastSpellByName("嗜血")
    elseif kind == "slam_timing_transition" then
        if not RequestAutoAttack() then
            return
        end
        if rage < 15 then
            SlamWaitMessage("当前怒气 " .. tostring(rage) .. "；猛击需要至少 15 怒气")
            return
        end

        local mode = active.slamTrialMode or SlamTrialMode(active.trial)
        local flurryActive = RefreshFlurryState()
        active.flurryActive = flurryActive
        if SlamModeNeedsFlurry(mode) and not flurryActive then
            SlamWaitMessage("当前模式需要乱舞；保持自动攻击，等待白字暴击触发乱舞")
            return
        elseif not SlamModeNeedsFlurry(mode) and flurryActive then
            SlamWaitMessage("当前模式需要无乱舞；保持自动攻击，等待乱舞层数耗尽")
            return
        end

        if SlamModeIsEarly(mode) then
            local elapsed = active.lastMainHandTime and GetTime() - active.lastMainHandTime or nil
            if not elapsed or elapsed < 0 or elapsed > 0.35 then
                SlamWaitMessage("等待下一次主手白字刚打出的 0.35 秒窗口")
                return
            end
        else
            local mainHandRemaining = CurrentMainHandRemaining()
            if not mainHandRemaining then
                SlamWaitMessage("暂时读不到 Cat2 主手计时")
                return
            end
            if mainHandRemaining < 0.30 or mainHandRemaining > 0.70 then
                SlamWaitMessage(
                    "等待主手剩余 0.30–0.70 秒窗口；当前="
                    .. tostring(math.floor(mainHandRemaining * 100) / 100) .. " 秒"
                )
                return
            end
        end

        local slamSpellBookIndex, slamSpellBookRank = FindLearnedSlam()
        if not slamSpellBookIndex then
            SlamWaitMessage("技能书中没有找到已学习的猛击；本次没有提交施法")
            return
        end

        logger.RecordMarker(
            "CALIBRATION_ACTION_REQUESTED",
            MarkerDetails("slam_action_requested", {
                slamTrialMode = mode,
                flurryActive = flurryActive,
                mainHandRemaining = CurrentMainHandRemaining(),
                spellBookIndex = slamSpellBookIndex,
                spellBookRank = slamSpellBookRank,
                castRequestPath = "CastSpellByName",
            })
        )
        PrintMessage(
            "已提交猛击（技能书位置=" .. tostring(slamSpellBookIndex)
            .. "，等级=" .. tostring(slamSpellBookRank or "未知")
            .. "，入口=CastSpellByName）。"
        )
        -- Turtle/Nampower 的真实战士路径对猛击使用普通 CastSpellByName。
        -- 该调用仍只发生在 /boccal press 的硬件按键栈内，每次按键只提交一次。
        CastSpellByName("猛击")
    elseif kind == "execute_transition" then
        if not RequestAutoAttack() then
            return
        end
        local targetHealth = tonumber(UnitHealth("target")) or 0
        local targetMaximumHealth = tonumber(UnitHealthMax("target")) or 0
        if targetMaximumHealth <= 0 then
            PrintMessage("无法读取目标生命值；本轮不会施放斩杀。")
            return
        end
        local targetHealthPercent = 100 * targetHealth / targetMaximumHealth
        if targetHealthPercent > 20 then
            local now = GetTime()
            if not active.lastExecuteRangePromptAt
                or now - active.lastExecuteRangePromptAt >= 2 then
                active.lastExecuteRangePromptAt = now
                PrintMessage(
                    "目标当前 " .. tostring(math.floor(targetHealthPercent * 10) / 10)
                    .. "% 生命；降到 20% 或以下后继续按宏键。"
                )
            end
            guideAction:SetText(
                "目标当前 " .. tostring(math.floor(targetHealthPercent * 10) / 10)
                .. "% 生命，不在斩杀线；本轮不会施法。降到 20% 或以下后继续按同一个键。"
            )
            return
        end
        local plannedRage = active.plannedRageThreshold or ExecuteRageThreshold(active.trial)
        if rage < plannedRage then
            PrintMessage(
                "斩杀第 " .. tostring(active.trial) .. " 轮目标怒气="
                .. tostring(plannedRage) .. "，当前=" .. tostring(rage)
                .. "；继续自动攻击并按同一个宏键。"
            )
            return
        end
        tasks.RecordLegacyActionRequest(kind, "斩杀", rage)
        CastSpellByName("斩杀")
    else
        PrintMessage("当前任务不能由一键木桩宏执行：" .. tostring(active.task.id) .. "。")
    end
end

function tasks.Confirm()
    if not active then
        PrintMessage("当前没有运行中的任务。")
        return
    end
    CompleteTrial("玩家人工确认当前阶段", nil, "manual_confirm")
end

function tasks.SkipEnvironment()
    if not active then
        PrintMessage("当前没有运行中的环境站。")
        return false
    end
    if active.task.allowEnvironmentSkip ~= true then
        PrintMessage("当前任务不允许 skip；只有多目标/敌对受伤环境站可跳过。")
        return false
    end
    local campaign = EnsureCampaignDatabase()
    if type(campaign.deferredTaskIds) ~= "table" then
        campaign.deferredTaskIds = {}
    end
    campaign.deferredTaskIds[active.task.id] = true
    logger.RecordMarker(
        "CALIBRATION_TASK_DEFERRED",
        MarkerDetails("environment_station_deferred", {
            reason = "operator_environment_unavailable",
            allowEnvironmentSkip = true,
            deferredTaskId = active.task.id,
            deferredAtTrial = active.trial,
            environment = active.task.environment,
        })
    )
    active.phase12Coverage = "deferred"
    active.trial = active.requiredTrials
    CompleteTrial(
        "当前环境不可用，任务已明确 deferred；后续任务继续",
        nil,
        "environment_station_deferred",
        true
    )
    return true
end

function tasks.Abort()
    if not active then
        local campaign = EnsureCampaignDatabase()
        if campaign.status == "running" then
            campaign.status = "aborted"
            campaign.abortedWithoutActiveTask = true
            PrintMessage("已中止遗留的自动流程状态。")
            ShowReadyGuide()
        else
            PrintMessage("当前没有运行中的任务。")
        end
        return
    end
    logger.RecordMarker(
        "CALIBRATION_TASK_ABORTED",
        MarkerDetails("aborted", { taskStartSequence = active.taskStartSequence })
    )
    local abortedID = active.task.id
    local abortedCampaign = active.campaignRunID ~= nil
    if abortedCampaign then
        logger.RecordMarker(
            "CALIBRATION_CAMPAIGN_ABORTED",
            CampaignMarkerDetails("aborted", {
                status = "aborted",
                abortedTaskId = active.task.id,
                abortedTrial = active.trial,
            })
        )
        local campaign = EnsureCampaignDatabase()
        campaign.status = "aborted"
        campaign.abortedTaskId = active.task.id
        campaign.abortedTrial = active.trial
    end
    active = nil
    if abortedCampaign then
        logger.Stop()
        PrintMessage("已中止自动流程：" .. abortedID .. "。已采集日志保留；可重新 /boccal auto。")
        local campaign = EnsureCampaignDatabase()
        if tasks.IsRepairRestartEligible(campaign) then
            ShowRepairReadyGuide()
        else
            ShowReadyGuide()
        end
    else
        PrintMessage("已中止任务：" .. abortedID .. "。已采集日志保留，Logger 仍开启。")
    end
end

function tasks.Status()
    if not active then
        local campaign = EnsureCampaignDatabase()
        local definition = tasks.CampaignDefinition(campaign.campaignId)
        if not definition then
            PrintMessage(
                "Fury Phase12 单木桩流程尚未启动；旧 campaign="
                .. tostring(campaign.campaignId or "无")
                .. "。按 BoC标定会新开 Phase12，且不会重跑 Phase1-11。"
            )
            ShowReadyGuide()
            tasks.PrintDiagnostics(1)
            return
        end
        PrintMessage(
            "当前无任务；campaign=" .. tostring(campaign.status)
            .. "，成功任务=" .. tostring(campaign.completedTasks or 0)
            .. "，已处理=" .. tostring(campaign.processedTasks or 0)
            .. "/" .. tostring(campaign.taskCount or table.getn(definition.taskIDs))
            .. "，采集状态=" .. tostring(campaign.collectionStatus or "collecting")
            .. "，Logger=" .. (logger.enabled and "开启" or "关闭") .. "。"
        )
        if tasks.IsRepairBaseEligible(campaign)
            or tasks.IsRepairRestartEligible(campaign) then
            ShowRepairReadyGuide()
        elseif campaign.status == "awaiting_export_reload" then
            ShowExportGuide()
        elseif campaign.status == "exported_reload_seen" then
            ShowExportedGuide()
        else
            ShowReadyGuide()
        end
        tasks.PrintDiagnostics(1)
        return
    end
    local campaignText = ""
    if active.campaignRunID then
        campaignText = "，campaign=" .. tostring(active.campaignStep)
            .. "/" .. tostring(active.campaignTaskCount)
    end
    local taskDiagnostics = ""
    if active.task.completionKind == "white_swing_rage_formula_holdout"
        or IsCombatWarmupWhiteRageKind(active.task.completionKind) then
        local counts = active.phase9CoverageCounts or NewPhase9CoverageCounts()
        taskDiagnostics = "，coverage=" .. tostring(counts.sunder0Critical or 0)
            .. "/" .. tostring(counts.sunder0Ordinary or 0)
            .. "/" .. tostring(counts.sunder5Critical or 0)
            .. "/" .. tostring(counts.sunder5Ordinary or 0)
            .. "，quota=" .. tostring(active.sampleQuota)
            .. "，stratum=" .. tostring(active.stratum)
            .. "，sunder=" .. tostring(CurrentTargetSunderStacks())
            .. "/" .. tostring(active.plannedSunderStacks)
            .. "，armor=" .. tostring(active.sampleTargetArmor)
            .. "，mainHand=" .. tostring(active.referenceMainHandItemID)
            .. "，baseSpeed=" .. tostring(active.referenceMainHandBaseSpeed)
            .. "，candidate=" .. tostring(active.externalHoldoutCandidateID)
            .. "，knownProc=" .. tostring(active.knownDamageProcSpellID)
            .. "，whiteArmed=" .. tostring(active.whiteSamplingArmed)
            .. "，warmup=" .. tostring(active.combatWarmupSatisfied)
            .. "@" .. tostring(active.combatWarmupSequence)
            .. "，swingInCombat=" .. tostring(active.swingInCombat)
            .. "，drain=" .. tostring(active.whiteDrainPending)
            .. "，raw=" .. tostring(active.rageBeforeRaw)
            .. "→" .. tostring(active.rageAfterRaw)
    elseif active.task.completionKind == "white_swing_rage_low_damage_speed" then
        local counts = active.phase8CoverageCounts or NewPhase8CoverageCounts()
        taskDiagnostics = "，coverage=" .. tostring(counts.critical or 0)
            .. "/" .. tostring(counts.noncritical or 0)
            .. "，mainHand=" .. tostring(active.referenceMainHandItemID)
            .. "，baseSpeed=" .. tostring(active.referenceMainHandBaseSpeed)
            .. "，whiteArmed=" .. tostring(active.whiteSamplingArmed)
            .. "，drain=" .. tostring(active.whiteDrainPending)
            .. "，raw=" .. tostring(active.rageBeforeRaw)
            .. "→" .. tostring(active.rageAfterRaw)
            .. "，rawScale=" .. tostring(active.rageRawScale)
    elseif active.task.completionKind == "white_swing_rage_weapon_speed" then
        local counts = active.phase7CoverageCounts or NewPhase7CoverageCounts()
        taskDiagnostics = "，quota=" .. tostring(active.sampleQuota)
            .. "，coverage=" .. tostring(counts.critical or 0)
            .. "/" .. tostring(counts.noncritical_flurry or 0)
            .. "/" .. tostring(counts.noncritical_no_flurry or 0)
            .. "，mainHand=" .. tostring(active.referenceMainHandItemID)
            .. "，baseSpeed=" .. tostring(active.referenceMainHandBaseSpeed)
            .. "，whiteArmed=" .. tostring(active.whiteSamplingArmed)
            .. "，drain=" .. tostring(active.whiteDrainPending)
            .. "，raw=" .. tostring(active.rageBeforeRaw)
            .. "→" .. tostring(active.rageAfterRaw)
            .. "，rawScale=" .. tostring(active.rageRawScale)
    elseif active.task.completionKind == "restore_calibration_weapon" then
        taskDiagnostics = "，restoreItem=" .. tostring(active.originalMainHandItemID)
            .. "，restoreSpeed=" .. tostring(active.originalMainHandBaseSpeed)
            .. "，equipPending=" .. tostring(active.equipPendingItemID)
    elseif active.task.completionKind == "bloodthirst_armor_strata_damage"
        or active.task.completionKind == "white_swing_rage_armor_strata" then
        local currentSunderStacks = CurrentTargetSunderStacks()
        local lockedArmor = active.armorBySunderStacks
            and active.armorBySunderStacks[tostring(active.plannedSunderStacks)] or nil
        taskDiagnostics = "，stratum=" .. tostring(active.stratum)
            .. "，sunder=" .. tostring(currentSunderStacks)
            .. "/" .. tostring(active.plannedSunderStacks)
            .. "，referenceTarget=" .. tostring(active.referenceTargetGUID)
            .. "，referenceAP=" .. tostring(active.referenceAttackPower)
            .. "，baselineArmor=" .. tostring(active.baselineTargetArmor)
            .. "，lockedArmor=" .. tostring(lockedArmor)
            .. "，mainHand=" .. tostring(active.referenceMainHandItemID)
            .. "，whiteArmed=" .. tostring(active.whiteSamplingArmed)
            .. "，drain=" .. tostring(active.whiteDrainPending)
    elseif active.task.completionKind == "bloodthirst_ap_strata_damage" then
        taskDiagnostics = "，stratum=" .. tostring(active.stratum)
            .. "，referenceTarget=" .. tostring(active.referenceTargetGUID)
            .. "，referenceArmor=" .. tostring(active.referenceTargetArmor)
            .. "，baselineAP=" .. tostring(active.baselineAttackPower)
            .. "，buffedAP=" .. tostring(active.buffedAttackPower)
    elseif active.task.completionKind == "whirlwind_cooldown_transition" then
        taskDiagnostics = "，wwPhase=" .. tostring(active.whirlwindPhase)
            .. "，wwCD=" .. tostring(active.observedCooldownSeconds)
            .. "/" .. tostring(active.cooldownDurationSeconds)
            .. "，firstGO=" .. tostring(active.firstServerGoSequence)
            .. "，secondGO=" .. tostring(active.secondServerGoSequence)
    elseif active.task.completionKind == "cleave_queue_swing" then
        taskDiagnostics = "，cleaveCost=" .. tostring(active.expectedRageCost)
            .. "，nextMH=" .. tostring(active.nextMainHandSequence)
    elseif active.task.completionKind == "white_swing_rage_transition" then
        taskDiagnostics = "，whiteArmed=" .. tostring(active.whiteSamplingArmed)
            .. "，drain=" .. tostring(active.whiteDrainPending)
            .. "，swing=" .. tostring(active.swingSequence)
            .. "，hand=" .. tostring(active.hand)
    elseif type(active.task.phase12Trials) == "table" then
        taskDiagnostics = "，stage=" .. tostring(active.phase12StageID)
            .. "，substep=" .. tostring(active.phase12Substep)
            .. "，strictAttempt=" .. tostring(active.phase12StrictAttempt or 0)
            .. "，events=" .. tostring(active.phase12ObservedEventCount)
            .. "，swings=" .. tostring(active.phase12ObservedMainHandCount)
            .. "/" .. tostring(active.phase12ObservedOffHandCount)
            .. "，outcomes=" .. tostring(active.phase12ObservedOutcomeCount)
            .. "，tx=" .. tostring(active.phase12PrimaryCastSeen)
            .. "/" .. tostring(active.phase12PrimaryQueueSeen)
            .. "/" .. tostring(active.phase12PrimaryServerGoSeen)
            .. "/" .. tostring(active.phase12PrimaryResultSeen)
            .. "，coverage=" .. tostring(active.phase12Coverage)
    end
    if IsPhase12BridgeKind(active.task.completionKind) then
        taskDiagnostics = taskDiagnostics
            .. "，bridgeSwings=" .. tostring(active.phase12ObservedSwings)
            .. "/" .. tostring(active.task.maximumAttempts)
            .. "，drainPaused="
            .. tostring(active.phase12BridgeAutoAttackPausedForDrain == true)
            .. "，needsDrain=" .. tostring(active.phase12BridgeNeedsDrain == true)
            .. "，bridgeWait=" .. tostring(active.phase12BridgeWaitReason)
            .. "，whitePending=" .. tostring(active.whiteSamplePending == true)
            .. "，settlePending="
            .. tostring(active.phase12BridgeAcceptancePending == true)
            .. "，sunderPending="
            .. tostring(active.phase12BridgeSunderRefreshPending == true)
    end
    PrintMessage(
        "任务=" .. active.task.id
        .. "，run=" .. active.runID
        .. "，轮次=" .. tostring(active.trial) .. "/" .. tostring(active.requiredTrials)
        .. "，attempt=" .. tostring(active.actionAttempt)
        .. "，action=" .. tostring(active.actionSeen)
        .. "，queued=" .. tostring(active.queueSeen)
        .. "，popped=" .. tostring(active.queuePoppedSeen)
        .. "，serverGO=" .. tostring(active.serverGoSeen)
        .. "，result=" .. tostring(active.resultSeen)
        .. "，resource=" .. tostring(active.resourceSeen)
        .. "，preGoResource=" .. tostring(active.preGoResourceSeen)
        .. "，resourceSnapshot=" .. tostring(active.resourceSnapshotSeen)
        .. "，rageSource=" .. tostring(active.rageAfterSource)
        .. "，rage=" .. tostring(active.rageBefore) .. "→" .. tostring(active.rageAfter)
        .. "，slamStart=" .. tostring(active.slamStartSeen)
        .. "，nextMH=" .. tostring(active.nextMainHandSeen)
        .. "，damageAttempts=" .. tostring(active.damageAttempts)
        .. taskDiagnostics
        .. campaignText .. "。"
    )
    tasks.PrintDiagnostics(1)
    PrintPrompt()
end

function tasks.Next()
    if active then
        PrintMessage("当前任务仍在运行；先完成或 /boccal abort。")
        return
    end
    local nextIndex = lastCompletedIndex + 1
    if nextIndex < 1 then
        nextIndex = 1
    end
    if nextIndex > table.getn(taskOrder) then
        PrintMessage("首批任务已经全部完成。")
        return
    end
    tasks.Start(taskOrder[nextIndex])
end

local function ResumeCampaignAfterLogin()
    local campaign = EnsureCampaignDatabase()
    local definition = tasks.CampaignDefinition(campaign.campaignId)
    if not definition then
        tasks.HideGuide()
        return
    end
    if campaign.status == "awaiting_export_reload" then
        -- SavedVariables were written before this login event. Changing the
        -- in-memory state now acknowledges that the one required export reload
        -- has occurred; the written file still contains the completion marker.
        campaign.status = "exported_reload_seen"
        campaign.exportReloadSeen = true
        if tasks.IsRepairBaseEligible(campaign) then
            PrintMessage("旧 Phase12 已确认写盘；最小修复已就绪。按 BoC标定只补缺失证据。")
            tasks.HideGuide()
        else
            PrintMessage(campaign.collectionPartial == true
                and "带明确缺口的采集已完成最终 /reload；Windows 后台将自动导入和解码。"
                or "最终 /reload 已完成；Windows 后台将自动导入和解码。")
            tasks.HideGuide()
        end
        return
    end
    if campaign.status == "exported_reload_seen" then
        tasks.HideGuide()
        return
    end
    if campaign.status ~= "running" then
        tasks.HideGuide()
        return
    end

    local stepIndex = tonumber(campaign.stepIndex) or 1
    stepIndex = math.floor(stepIndex)
    local taskID = campaign.taskId or definition.taskIDs[stepIndex]
    local task = taskCatalog[taskID]
    if not task or not campaign.campaignRunId then
        campaign.status = "aborted"
        PrintMessage("无法恢复旧自动流程；已保留日志。输入 /boccal auto 重新开始。")
        ShowReadyGuide()
        return
    end

    local _, classFile = UnitClass("player")
    if task.classFile and classFile ~= task.classFile then
        campaign.status = "aborted"
        PrintMessage("恢复失败：任务需要 " .. task.classFile .. "，当前职业=" .. tostring(classFile) .. "。")
        ShowReadyGuide()
        return
    end

    logger.Start()
    local orderIndex = 1
    while orderIndex <= table.getn(taskOrder) and taskOrder[orderIndex] ~= taskID do
        orderIndex = orderIndex + 1
    end
    local trial = math.floor(tonumber(campaign.trial) or 1)
    local requiredTrials = math.floor(tonumber(campaign.requiredTrials) or task.requiredTrials)
    if trial < 1 then
        trial = 1
    elseif trial > requiredTrials then
        trial = requiredTrials
    end
    local replacedTrialStartSequence = campaign.trialStartSequence
    active = {
        task = task,
        orderIndex = orderIndex,
        runID = campaign.taskRunId or NewRunID("task-resumed"),
        trial = trial,
        requiredTrials = requiredTrials,
        taskStartSequence = campaign.taskStartSequence,
        campaignID = campaign.campaignId or definition.id,
        campaignRunID = campaign.campaignRunId,
        baseCampaignID = campaign.baseCampaignId,
        baseCampaignRunID = campaign.baseCampaignRunId,
        collectorRevision = campaign.collectorRevision,
        campaignMode = campaign.campaignMode,
        repairAcceptedObservationCount = campaign.repairAcceptedObservationCount,
        campaignStep = stepIndex,
        campaignTaskCount = table.getn(definition.taskIDs),
        referenceTargetGUID = campaign.referenceTargetGUID,
        referenceTargetArmor = campaign.referenceTargetArmor,
        baselineAttackPower = campaign.baselineAttackPower,
        buffedAttackPower = campaign.buffedAttackPower,
        referenceAttackPower = campaign.referenceAttackPower,
        baselineTargetArmor = campaign.baselineTargetArmor,
        armorBySunderStacks = type(campaign.armorBySunderStacks) == "table"
            and campaign.armorBySunderStacks or {},
        referenceMainHandItemID = campaign.referenceMainHandItemID,
        referenceMainHandItemLink = campaign.referenceMainHandItemLink,
        referenceMainHandBaseSpeed = campaign.referenceMainHandBaseSpeed,
        originalMainHandItemID = campaign.originalMainHandItemID,
        originalMainHandItemLink = campaign.originalMainHandItemLink,
        originalMainHandBaseSpeed = campaign.originalMainHandBaseSpeed,
        originalOffHandItemID = campaign.originalOffHandItemID,
        originalOffHandItemLink = campaign.originalOffHandItemLink,
        originalOffHandBaseSpeed = campaign.originalOffHandBaseSpeed,
        originalStanceIndex = campaign.originalStanceIndex,
        testMainHandItemID = campaign.testMainHandItemID,
        testMainHandItemLink = campaign.testMainHandItemLink,
        testMainHandItemName = campaign.testMainHandItemName,
        testMainHandBaseSpeed = campaign.testMainHandBaseSpeed,
        testMainHandWeaponSkillName = campaign.testMainHandWeaponSkillName,
        testMainHandWeaponSkillRank = campaign.testMainHandWeaponSkillRank,
        testMainHandWeaponSkillMaximum = campaign.testMainHandWeaponSkillMaximum,
        testMainHandSelectionRule = campaign.testMainHandSelectionRule,
        testMainHandHasElementalDamage = campaign.testMainHandHasElementalDamage,
        testMainHandHasChanceOnHit = campaign.testMainHandHasChanceOnHit,
        knownDamageProcSpellID = campaign.knownDamageProcSpellID
            or task.knownDamageProcSpellID,
        externalHoldoutCandidateID = campaign.externalHoldoutCandidateID
            or task.externalHoldoutCandidateID,
        fitPermitted = campaign.fitPermitted,
        phase7CoverageCounts = type(campaign.phase7CoverageCounts) == "table"
            and campaign.phase7CoverageCounts or nil,
        phase8CoverageCounts = type(campaign.phase8CoverageCounts) == "table"
            and campaign.phase8CoverageCounts or nil,
        phase9CoverageCounts = type(campaign.phase9CoverageCounts) == "table"
            and campaign.phase9CoverageCounts or nil,
        combatWarmupSatisfied = campaign.combatWarmupSatisfied == true,
        combatWarmupSequence = campaign.combatWarmupSequence,
        equipPendingItemID = campaign.equipPendingItemID,
        phase12ObservedSwings = tonumber(campaign.phase12ObservedSwings) or 0,
        phase12BridgePassiveEnabled = campaign.phase12BridgePassiveEnabled == true,
        phase12BridgePassiveStratum = campaign.phase12BridgePassiveStratum,
        phase12BridgeNeedsDrain = campaign.phase12BridgeNeedsDrain == true,
        phase12BridgeAutoAttackPausedForDrain =
            campaign.phase12BridgeAutoAttackPausedForDrain == true,
        phase12BridgeWaitReason = campaign.phase12BridgeWaitReason,
        -- A 10-second proc can expire while the UI reloads without emitting a
        -- removal event to the new Lua state.  The first live aura scan after
        -- resume is authoritative; do not resurrect the saved runtime latch.
        phase12BridgeProcAuraActive = false,
        phase12BridgeProcAuraStacks = 0,
        phase12BridgeProcAuraNotBefore = nil,
        phase12BridgeProcRemovalObserved = true,
        phase12StrictAttempt = tonumber(campaign.phase12StrictAttempt) or 0,
        phase12TaskIncomplete = campaign.phase12TaskIncomplete == true,
        deathWishUsed = campaign.deathWishUsed == true,
        recklessnessUsed = campaign.recklessnessUsed == true,
        bloodrageUsed = campaign.bloodrageUsed == true,
    }
    if task.completionKind == "execute_transition" then
        active.plannedRageThreshold = ExecuteRageThreshold(trial)
    end
    if task.completionKind == "white_swing_rage_weapon_speed"
        and type(active.phase7CoverageCounts) ~= "table" then
        active.phase7CoverageCounts = NewPhase7CoverageCounts()
    end
    if task.completionKind == "white_swing_rage_low_damage_speed"
        and type(active.phase8CoverageCounts) ~= "table" then
        active.phase8CoverageCounts = NewPhase8CoverageCounts()
    end
    if (task.completionKind == "white_swing_rage_formula_holdout"
            or IsCombatWarmupWhiteRageKind(task.completionKind))
        and type(active.phase9CoverageCounts) ~= "table" then
        if IsPhase12BridgeKind(task.completionKind) then
            active.phase9CoverageCounts = tasks.NewPhase12BridgeCoverageCounts(task)
        else
            active.phase9CoverageCounts = NewPhase9CoverageCounts()
        end
    end
    campaign.resumeCount = (tonumber(campaign.resumeCount) or 0) + 1
    logger.RecordMarker(
        "CALIBRATION_CAMPAIGN_RESUMED",
        CampaignMarkerDetails("resumed", {
            status = "running",
            restartCurrentTrial = true,
            replacedTrialStartSequence = replacedTrialStartSequence,
            resumeCount = campaign.resumeCount,
        })
    )
    StartTrial(true, replacedTrialStartSequence)
    PrintMessage(
        "已从断点恢复：任务 " .. tostring(stepIndex) .. "/"
        .. tostring(table.getn(definition.taskIDs)) .. "，轮次 "
        .. tostring(trial) .. "/" .. tostring(requiredTrials)
        .. "；当前未完成轮已干净重启。"
    )
end

local resumeFrame = CreateFrame("Frame")
resumeFrame:RegisterEvent("PLAYER_LOGIN")
resumeFrame:SetScript("OnEvent", function()
    if event == "PLAYER_LOGIN" then
        resumeFrame:UnregisterEvent("PLAYER_LOGIN")
        ResumeCampaignAfterLogin()
    end
end)

local function ParseStartArguments(arguments)
    local taskID, rest = SplitFirst(arguments)
    local trialText = SplitFirst(rest)
    return taskID, tonumber(trialText)
end

SLASH_BRAINOFCATCALIBRATIONTASKS1 = "/boccal"
SlashCmdList["BRAINOFCATCALIBRATIONTASKS"] = function(message)
    local command, arguments = SplitFirst(message)
    if command == "list" then
        tasks.List()
    elseif command == "start" then
        local taskID, requestedTrials = ParseStartArguments(arguments)
        tasks.Start(taskID, requestedTrials)
    elseif command == "status" then
        tasks.Status()
    elseif command == "diag" or command == "diagnose" then
        tasks.PrintDiagnostics(tonumber((SplitFirst(arguments))))
    elseif command == "confirm" or command == "done" then
        tasks.Confirm()
    elseif command == "abort" or command == "stop" then
        tasks.Abort()
    elseif command == "next" then
        tasks.Next()
    elseif command == "skip" then
        tasks.SkipEnvironment()
    elseif command == "auto" then
        tasks.StartAuto()
    elseif command == "macro" then
        tasks.CreateMacro()
    elseif command == "press" then
        tasks.OneKey()
    else
        PrintMessage("用法：/boccal macro | auto | press | status | diag [1-10] | skip | abort | list | start <task-id> [轮数] | confirm | next")
    end
end
