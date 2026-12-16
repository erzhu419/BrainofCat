-- Bootstrap a visible Cat2 configuration only for the exact first-run case.
-- Cat2 remains the owner of configuration restoration, persistence, execution,
-- and protected action calls; this addon never writes Cat2CharacterDB directly.
BrainOfCat = BrainOfCat or {}
BrainOfCat.Cat2Bridge = BrainOfCat.Cat2Bridge or {}

local bridge = BrainOfCat.Cat2Bridge
bridge.ProfileName = "BrainOfCat Shadow"
bridge.CardId = "warrior_o2o_policy_brain"
bridge.FuryActionCardIds = {
    "common_auto_attack",
    "warrior_berserker_stance",
    "warrior_bloodrage",
    "warrior_execute",
    "warrior_bloodthirst",
    "warrior_whirlwind",
    "warrior_heroic_strike_alt",
}
bridge.MacroName = "BoC Brain"
bridge.MacroBody = "/boc run"
bridge.ShadowPolicyId = "fury_combined_candidate_shadow_v1"
bridge.TrackAShadowPolicyId = "track_a_cat_shadow_v1"
bridge.Ready = false
bridge.CreatedThisSession = false
bridge.CompletedThisSession = false
bridge.ProfileId = nil
bridge.StatusReason = "not_initialized"
bridge.ShadowSmokeContractVersion = 4
bridge.ShadowSmokeTarget = 12
bridge.ProgressPanel = nil
bridge.CausalTraceOwned = false

local RefreshProgressPanel

local function PrintMessage(message)
    if DEFAULT_CHAT_FRAME and DEFAULT_CHAT_FRAME.AddMessage then
        DEFAULT_CHAT_FRAME:AddMessage("|cff6bc7e0BrainOfCat：|r" .. tostring(message))
    end
end

local function Trim(text)
    text = tostring(text or "")
    local firstIndex = 1
    local lastIndex = string.len(text)
    while firstIndex <= lastIndex do
        local character = string.sub(text, firstIndex, firstIndex)
        if character ~= " " and character ~= "\t" then
            break
        end
        firstIndex = firstIndex + 1
    end
    while lastIndex >= firstIndex do
        local character = string.sub(text, lastIndex, lastIndex)
        if character ~= " " and character ~= "\t" then
            break
        end
        lastIndex = lastIndex - 1
    end
    return string.lower(string.sub(text, firstIndex, lastIndex))
end

local function SetStatus(ready, reason, profileId, created)
    bridge.Ready = ready == true
    bridge.StatusReason = reason or "unknown"
    bridge.ProfileId = profileId
    bridge.CreatedThisSession = created == true
end

local function IsTargetShadowDecision(entry)
    local candidate = type(entry) == "table" and entry.candidateShadow or nil
    return type(entry) == "table" and tonumber(entry.schemaVersion) == 2
        and type(candidate) == "table"
        and candidate.requestedPolicyId == bridge.ShadowPolicyId
        and candidate.policyId == bridge.ShadowPolicyId
        and candidate.executed == false
end

local function RemoveLegacyUnconfirmedShadowDecisions()
    local entries = type(BrainOfCatCharacterDB) == "table"
        and BrainOfCatCharacterDB.entries or nil
    if type(entries) ~= "table" then
        return 0
    end
    local kept = {}
    local removed = 0
    local entryIndex = 1
    local entryTotal = table.getn(entries)
    while entryIndex <= entryTotal do
        local entry = entries[entryIndex]
        local sample = type(entry) == "table" and entry.shadowSample or nil
        if IsTargetShadowDecision(entry)
            and (type(sample) ~= "table"
                or sample.status ~= "confirmed"
                or sample.materialized ~= true
                or sample.counted ~= true) then
            removed = removed + 1
        else
            table.insert(kept, entry)
        end
        entryIndex = entryIndex + 1
    end
    BrainOfCatCharacterDB.entries = kept
    return removed
end

local function EnsureShadowSmokeState()
    if type(BrainOfCatCharacterDB) ~= "table" then
        BrainOfCatCharacterDB = {}
    end
    local smoke = BrainOfCatCharacterDB.shadowSmokeV2
    if type(smoke) ~= "table"
        or smoke.schemaVersion ~= bridge.ShadowSmokeContractVersion then
        local previousPairCount = type(smoke) == "table"
            and math.floor(tonumber(smoke.count) or 0) or 0
        local legacy = BrainOfCatCharacterDB.shadowSmokeV1
        local legacyPressCount = type(legacy) == "table"
            and math.floor(tonumber(legacy.count) or 0) or 0
        local legacyDecisionRecords = RemoveLegacyUnconfirmedShadowDecisions()
        smoke = {
            schemaVersion = bridge.ShadowSmokeContractVersion,
            count = 0,
            target = bridge.ShadowSmokeTarget,
            lastDecisionId = nil,
            completed = false,
            completionAnnounced = false,
            countContract = "complete_client_accepted_causal_action_sequence_v4",
            previousPairCountPreservedInJournal = previousPairCount,
            legacyPressCountDiscarded = legacyPressCount,
            legacyDecisionRecordsDiscarded = legacyDecisionRecords,
        }
        BrainOfCatCharacterDB.shadowSmokeV2 = smoke
        BrainOfCatCharacterDB.shadowSmokeV1 = nil
        if legacyPressCount > 0 or legacyDecisionRecords > 0 then
            bridge.LegacySmokeResetThisSession = true
            bridge.LegacyPressCountDiscarded = legacyPressCount
            bridge.LegacyDecisionRecordsDiscarded = legacyDecisionRecords
        end
        if previousPairCount > 0 then
            bridge.CausalSmokeResetThisSession = true
            bridge.PreviousPairCountPreservedInJournal = previousPairCount
        end
    end
    smoke.target = bridge.ShadowSmokeTarget
    smoke.count = math.floor(tonumber(smoke.count) or 0)
    if smoke.count < 0 then
        smoke.count = 0
    elseif smoke.count > smoke.target then
        smoke.count = smoke.target
    end
    smoke.completed = smoke.count >= smoke.target
    return smoke
end

local function IsTrackA()
    local brain = BrainOfCat.PolicyBrain
    local fingerprint = brain and type(brain.GetTrackFingerprint) == "function" and brain.GetTrackFingerprint()
    return fingerprint and fingerprint.track == "track_a"
end

local function EnsureCausalTrace(smoke)
    if type(smoke) == "table" and smoke.completed == true then
        return true, "collection_complete"
    end
    local expertTrace = BrainOfCat and BrainOfCat.ExpertTrace or nil
    if type(expertTrace) ~= "table" then
        return false, "ExpertTrace_missing"
    end
    if expertTrace.enabled == true then
        return true, "already_enabled"
    end
    if type(expertTrace.Start) ~= "function" then
        return false, "ExpertTrace_Start_missing"
    end
    local succeeded, startError = pcall(expertTrace.Start)
    if not succeeded or expertTrace.enabled ~= true then
        return false, succeeded and "ExpertTrace_not_enabled" or tostring(startError)
    end
    bridge.CausalTraceOwned = true
    return true, "auto_enabled"
end

local function StopOwnedCausalTrace()
    if bridge.CausalTraceOwned ~= true then
        return
    end
    local expertTrace = BrainOfCat and BrainOfCat.ExpertTrace or nil
    if type(expertTrace) == "table" and expertTrace.enabled == true
        and type(expertTrace.Stop) == "function" then
        pcall(expertTrace.Stop)
    end
    bridge.CausalTraceOwned = false
end

function bridge.OutcomeSequenceIsCausal(outcome, decisionId)
    local actions = type(outcome) == "table" and outcome.actions or nil
    local brain = BrainOfCat and BrainOfCat.PolicyBrain or nil
    if type(outcome) ~= "table" or outcome.status ~= "complete"
        or outcome.causalValidated ~= true
        or (tonumber(outcome.materializedActionCount) or 0) < 1
        or (tonumber(outcome.unsupportedSinkCount) or 0) ~= 0
        or type(actions) ~= "table" or table.getn(actions) == 0
        or type(brain) ~= "table"
        or type(brain.OutcomeActionIsCausallyExplained) ~= "function" then
        return false
    end
    for _, action in pairs(actions) do
        if type(action) ~= "table" or type(action.decisionId) ~= "string"
            or action.decisionId ~= decisionId
            or tonumber(action.sinkSeq) == nil
            or type(action.generation) ~= "string"
            or tonumber(action.issuedOrdinal) == nil
            or not brain.OutcomeActionIsCausallyExplained(action) then
            return false
        end
    end
    return true
end

local function SinkActionsMatchDecision(sinks, decisionId)
    for _, sink in pairs(sinks) do
        if type(sink) ~= "table" or sink.decisionId ~= decisionId then
            return false
        end
    end
    return true
end

function bridge.IsTrackAShadowExportEligible(entry)
    local candidate = type(entry) == "table" and entry.candidateShadow or nil
    local controller = BrainOfCat.TrackAPolicyBrain
    return type(candidate) == "table" and entry.mode == "shadow"
        and entry.policyKind == "track_a_stateful_v1"
        and type(entry.state) == "table" and entry.state.track == "track_a"
        and entry.state.decisionId == entry.decisionId
        and type(entry.state.nowMs) == "number"
        and (not entry.delegateReason or entry.delegateReason == "cat")
        and type(controller) == "table" and type(controller.RequiredObservationsKnown) == "function"
        and controller.RequiredObservationsKnown(entry.state, true)
        and entry.policyId == bridge.TrackAShadowPolicyId
        and candidate.requestedPolicyId == bridge.TrackAShadowPolicyId
        and candidate.policyId == bridge.TrackAShadowPolicyId
        and bridge.ShadowPairIsConfirmed(entry)
        and entry.shadowSample.actionDecisionId == entry.decisionId
        and SinkActionsMatchDecision(entry.expertActual.sinkActions, entry.decisionId)
end

-- Count eligibility separately. A Track A pair must never advance or close
-- the Fury CustomData session, or claim a successful durable export.
local function CountTrackAEligiblePair(entry)
    local sample = entry.shadowSample
    if sample.trackAExportEligible then return false end
    BrainOfCatCharacterDB = BrainOfCatCharacterDB or {}
    local counter = BrainOfCatCharacterDB.trackAShadowExportV1
    if type(counter) ~= "table" or counter.policyId ~= bridge.TrackAShadowPolicyId then
        counter = {policyId = bridge.TrackAShadowPolicyId, count = 0}
        BrainOfCatCharacterDB.trackAShadowExportV1 = counter
    end
    if counter.lastDecisionId == entry.decisionId
        and counter.lastRuntimeSessionId == entry.runtimeSessionId then return false end
    sample.trackAExportEligible = true
    counter.lastDecisionId, counter.lastRuntimeSessionId = entry.decisionId, entry.runtimeSessionId
    counter.count = (tonumber(counter.count) or 0) + 1
    return true
end

function bridge.OnActualActionMaterialized(entry)
    if bridge.IsTrackAShadowExportEligible(entry) then return CountTrackAEligiblePair(entry) end
    local candidate = type(entry) == "table" and entry.candidateShadow or nil
    if type(candidate) ~= "table"
        or type(entry.state) ~= "table" or entry.state.track ~= "track_b"
        or candidate.requestedPolicyId ~= bridge.ShadowPolicyId
        or candidate.policyId ~= bridge.ShadowPolicyId
        or not bridge.ShadowPairIsConfirmed(entry)
    then
        return false
    end

    local sample, decisionId = entry.shadowSample, entry.decisionId
    local smoke = EnsureShadowSmokeState()
    if decisionId == smoke.lastDecisionId or smoke.count >= smoke.target then
        return false
    end
    local previousCount = smoke.count
    sample.counted = true
    sample.countedAt = GetTime()
    local exporter = BrainOfCat and BrainOfCat.ShadowPairExport or nil
    local exported, exportError = false, "ShadowPairExport_missing"
    if type(exporter) == "table" and type(exporter.Record) == "function" then
        exported, exportError = exporter.Record(
            entry,
            previousCount + 1,
            smoke.target
        )
    end
    if not exported then
        sample.counted = false
        sample.countedAt = nil
        smoke.lastExportError = tostring(exportError or "unknown_export_error")
        smoke.lastExportFailedAt = GetTime()
        RefreshProgressPanel()
        return false
    end
    smoke.lastExportError = nil
    smoke.lastExportedDecisionId = decisionId
    smoke.lastDecisionId = decisionId
    smoke.count = smoke.count + 1
    smoke.completed = smoke.count >= smoke.target
    if previousCount < smoke.target and smoke.completed then
        bridge.CompletedThisSession = true
        StopOwnedCausalTrace()
    end
    if bridge.CompletedThisSession and smoke.completionAnnounced ~= true then
        smoke.completionAnnounced = true
        PrintMessage(
            "已确认完整因果动作序列 " .. tostring(smoke.count) .. "/"
            .. tostring(smoke.target)
            .. "，且已即时写入 CustomData；停止按键，无需 /reload。"
        )
    end
    RefreshProgressPanel()
    return true
end

function bridge.ShadowPairIsConfirmed(entry)
    if type(entry) ~= "table" or tonumber(entry.schemaVersion) ~= 2 then return false end
    local candidate, sample = entry.candidateShadow, entry.shadowSample
    local actual, outcome, decisionId = entry.expertActual, entry.observedActualOutcome, entry.decisionId
    if type(candidate) ~= "table"
        or candidate.proposalAvailable ~= true
        or candidate.executed ~= false
        or type(sample) ~= "table"
        or tonumber(sample.contractVersion) ~= 4
        or sample.status ~= "confirmed"
        or sample.materialized ~= true
        or sample.counted == true
        or type(actual) ~= "table"
        or actual.attribution ~= "expert_sink_causal_v4"
        or type(actual.sinkActions) ~= "table"
        or table.getn(actual.sinkActions or {}) == 0
        or not bridge.OutcomeSequenceIsCausal(outcome, decisionId)
        or type(outcome.telemetry) ~= "table"
        or outcome.telemetry.available ~= true
        or type(decisionId) ~= "string" or decisionId == ""
    then
        return false
    end
    return true
end

local function FindBrainStep(profile)
    if type(profile) ~= "table" or type(profile.steps) ~= "table" then
        return nil
    end
    local stepIndex = 1
    local stepTotal = table.getn(profile.steps)
    while stepIndex <= stepTotal do
        local step = profile.steps[stepIndex]
        if type(step) == "table" and step.id == bridge.CardId then
            return step, stepIndex
        end
        stepIndex = stepIndex + 1
    end
    return nil
end

local function IsFuryActionCardId(cardId)
    local actionIndex = 1
    local actionTotal = table.getn(bridge.FuryActionCardIds)
    while actionIndex <= actionTotal do
        if bridge.FuryActionCardIds[actionIndex] == cardId then
            return true
        end
        actionIndex = actionIndex + 1
    end
    return false
end

local function FindEnabledFuryActionAfter(profile, brainIndex)
    if type(profile) ~= "table" or type(profile.steps) ~= "table"
        or type(brainIndex) ~= "number" then
        return nil
    end
    local stepIndex = brainIndex + 1
    local stepTotal = table.getn(profile.steps)
    while stepIndex <= stepTotal do
        local step = profile.steps[stepIndex]
        if type(step) == "table" and step.enabled ~= 0
            and IsFuryActionCardId(step.id) then
            return step
        end
        stepIndex = stepIndex + 1
    end
    return nil
end

local function InspectBridgeProfile(profile)
    local brainStep, brainIndex = FindBrainStep(profile)
    if not brainStep then
        return false, "bridge_profile_missing_brain"
    end
    if brainIndex ~= 1 or brainStep.enabled == 0 then
        return false, "bridge_brain_not_first_enabled_step"
    end
    if type(brainStep.optionValues) == "table"
        and brainStep.optionValues.liveMode == true then
        return false, "bridge_live_mode_refused"
    end
    if not FindEnabledFuryActionAfter(profile, brainIndex) then
        return false, "bridge_profile_missing_fury_action"
    end
    return true, "existing_bridge_profile"
end

local function FindBridgeProfile()
    if type(Cat2) ~= "table"
        or type(Cat2.FindConfigurationByName) ~= "function" then
        return nil
    end
    local succeeded, profile = pcall(
        Cat2.FindConfigurationByName,
        bridge.ProfileName
    )
    if not succeeded or type(profile) ~= "table" then
        return nil
    end
    return profile
end

local function SavedConfigurationFieldExists()
    return type(Cat2CharacterDB) == "table"
        and Cat2CharacterDB.configurations ~= nil
end

local function PublicCat2APIAvailable()
    return type(Cat2) == "table"
        and type(Cat2.EnsureConfigurationDataLoaded) == "function"
        and type(Cat2.FindConfigurationByName) == "function"
        and type(Cat2.ExecuteConfiguration) == "function"
        and type(Cat2.SaveConfigurationData) == "function"
        and type(Cat2.UI) == "table"
        and type(Cat2.UI.ApplyImportedConfiguration) == "function"
end

local function RuntimeIsUntouchedSyntheticDefault()
    local repository = Cat2.RuntimeConfigurations
    if type(repository) ~= "table"
        or type(repository.profileOrder) ~= "table"
        or type(repository.profiles) ~= "table"
        or table.getn(repository.profileOrder) ~= 1 then
        return nil
    end
    local profileId = repository.profileOrder[1]
    local profile = repository.profiles[profileId]
    if profileId ~= repository.activeProfileId
        or type(profile) ~= "table"
        or profile.name ~= "配置1"
        or type(profile.steps) ~= "table"
        or table.getn(profile.steps) ~= 0 then
        return nil
    end
    return profileId
end

local function VerifySavedProfile(profileId)
    local database = Cat2CharacterDB
    local saved = type(database) == "table" and database.configurations or nil
    local profile = type(saved) == "table" and type(saved.profiles) == "table"
        and saved.profiles[profileId] or nil
    local steps = type(profile) == "table" and profile.steps or nil
    local brainStep = type(steps) == "table" and steps[1] or nil
    if not (type(saved) == "table"
        and saved.schemaVersion == 1
        and type(saved.profileOrder) == "table"
        and table.getn(saved.profileOrder) == 1
        and saved.profileOrder[1] == profileId
        and saved.activeProfileId == profileId
        and type(profile) == "table"
        and profile.name == bridge.ProfileName
        and type(steps) == "table"
        and table.getn(steps) == table.getn(bridge.FuryActionCardIds) + 1
        and type(brainStep) == "table"
        and brainStep.id == bridge.CardId
        and brainStep.enabled == 1
        and type(brainStep.optionValues) == "table"
        and brainStep.optionValues.liveMode == false) then
        return false
    end
    local actionIndex = 1
    local actionTotal = table.getn(bridge.FuryActionCardIds)
    while actionIndex <= actionTotal do
        local step = steps[actionIndex + 1]
        if type(step) ~= "table"
            or step.id ~= bridge.FuryActionCardIds[actionIndex]
            or step.enabled ~= 1
            or type(step.optionValues) ~= "table" then
            return false
        end
        if step.id == "warrior_bloodrage"
            and step.optionValues.maximumRage ~= 30 then
            return false
        end
        if step.id == "warrior_heroic_strike_alt"
            and step.optionValues.rageThreshold ~= 50 then
            return false
        end
        actionIndex = actionIndex + 1
    end
    return true
end

local function RegisteredCardMissing()
    local cards = type(Cat2.CardRegistry) == "table"
        and Cat2.CardRegistry.ById or nil
    if type(cards) ~= "table" or type(cards[bridge.CardId]) ~= "table" then
        return bridge.CardId
    end
    local actionIndex = 1
    local actionTotal = table.getn(bridge.FuryActionCardIds)
    while actionIndex <= actionTotal do
        local cardId = bridge.FuryActionCardIds[actionIndex]
        if type(cards[cardId]) ~= "table" then
            return cardId
        end
        actionIndex = actionIndex + 1
    end
    return nil
end

local function BuildImportedSteps()
    local steps = {
        {
            id = bridge.CardId,
            enabled = 1,
            minimizedVisible = 1,
            optionValues = {
                -- This bridge is Shadow-only. Candidate proposals are
                -- observed, never sent to Cat2's action sink by this route.
                liveMode = false,
            },
        },
    }
    local actionIndex = 1
    local actionTotal = table.getn(bridge.FuryActionCardIds)
    while actionIndex <= actionTotal do
        local cardId = bridge.FuryActionCardIds[actionIndex]
        local optionValues = {}
        if cardId == "warrior_bloodrage" then
            optionValues.maximumRage = 30
        elseif cardId == "warrior_heroic_strike_alt" then
            optionValues.rageThreshold = 50
        end
        table.insert(steps, {
            id = cardId,
            enabled = 1,
            minimizedVisible = 1,
            optionValues = optionValues,
        })
        actionIndex = actionIndex + 1
    end
    return steps
end

function bridge.EnsureZeroConfiguration(announce)
    local _, classFile = UnitClass("player")
    if classFile ~= "WARRIOR" then
        SetStatus(false, "not_warrior", nil, false)
        return false, "not_warrior"
    end
    if not PublicCat2APIAvailable() then
        SetStatus(false, "cat2_public_api_unavailable", nil, false)
        if announce then
            PrintMessage("Cat2 公共配置执行 API 尚不可用；没有写入任何配置。")
        end
        return false, "cat2_public_api_unavailable"
    end

    local loaded, loadError = pcall(Cat2.EnsureConfigurationDataLoaded)
    if not loaded then
        SetStatus(false, "cat2_configuration_load_failed", nil, false)
        if announce then
            PrintMessage("Cat2 配置加载失败：" .. tostring(loadError))
        end
        return false, "cat2_configuration_load_failed"
    end

    -- A previously auto-created profile, or a user-maintained profile with
    -- the same visible name and Brain card, remains fully user-owned. Do not
    -- rewrite its steps or options on later logins.
    local existingProfile = FindBridgeProfile()
    if existingProfile then
        local existingReady, existingReason = InspectBridgeProfile(existingProfile)
        SetStatus(existingReady, existingReason, existingProfile.id, false)
        return existingReady, existingReason
    end

    -- The mere presence of Cat2's persisted configurations field is the
    -- preservation boundary. Empty, unfamiliar, or damaged repositories are
    -- not silently repaired by BrainOfCat.
    if SavedConfigurationFieldExists() then
        SetStatus(false, "existing_cat2_configuration_preserved", nil, false)
        return false, "existing_cat2_configuration_preserved"
    end

    local missingCardId = RegisteredCardMissing()
    if missingCardId then
        SetStatus(false, "required_card_not_registered", nil, false)
        if announce then
            PrintMessage(
                "Cat2 必需卡片尚未注册：" .. tostring(missingCardId)
                .. "；没有写入任何配置。"
            )
        end
        return false, "required_card_not_registered"
    end

    -- Cat2 creates this exact in-memory repository when there is no saved
    -- configuration. Refuse any other runtime shape, even though the saved
    -- configurations field is absent, so session edits are never overwritten.
    local syntheticProfileId = RuntimeIsUntouchedSyntheticDefault()
    if not syntheticProfileId then
        SetStatus(false, "runtime_configuration_not_untouched_default", nil, false)
        return false, "runtime_configuration_not_untouched_default"
    end

    local importedProfile = {
        name = bridge.ProfileName,
        classFile = "WARRIOR",
        steps = BuildImportedSteps(),
    }
    local applied, applyResult, applyError = pcall(
        Cat2.UI.ApplyImportedConfiguration,
        importedProfile,
        syntheticProfileId
    )
    if not applied or applyResult ~= true then
        SetStatus(false, "cat2_public_apply_failed", nil, false)
        if announce then
            PrintMessage(
                "Cat2 公共配置写入失败："
                .. tostring(applyError or applyResult)
            )
        end
        return false, "cat2_public_apply_failed"
    end

    -- ApplyImportedConfiguration restores the runtime step but does not save
    -- it. Persist through Cat2's public serializer so Cat2CharacterDB keeps its
    -- normal schema and never receives function references.
    local saved, saveError = pcall(
        Cat2.SaveConfigurationData,
        Cat2.RuntimeConfigurations
    )
    if not saved or not VerifySavedProfile(syntheticProfileId) then
        SetStatus(false, "cat2_public_save_failed", nil, false)
        if announce then
            PrintMessage(
                "Cat2 配置未能按正常 schema 持久化：" .. tostring(saveError)
            )
        end
        return false, "cat2_public_save_failed"
    end

    SetStatus(true, "created_shadow_profile", syntheticProfileId, true)
    if announce then
        PrintMessage(
            "Cat2 原本没有配置，已创建可见配置“"
            .. bridge.ProfileName
            .. "”：Brain Shadow 在首位，后接 7 张 Cat2 Fury 动作卡。"
        )
        PrintMessage(
            "输入 /boc macro 创建一键宏；该配置可在 Cat2 界面编辑或删除。"
        )
    end
    return true, "created_shadow_profile"
end

function bridge.Run()
    local ready = bridge.EnsureZeroConfiguration(false)
    if not ready then
        PrintMessage(
            "未执行：" .. tostring(bridge.StatusReason)
            .. "。输入 /boc status 查看；已有 Cat2 配置绝不会被自动覆盖。"
        )
        RefreshProgressPanel()
        return false
    end

    local traceReady, traceReason
    if IsTrackA() then
        -- Track A needs causal sinks independently of the Fury smoke quota.
        traceReady, traceReason = EnsureCausalTrace()
    else
        local smoke = EnsureShadowSmokeState()
        traceReady, traceReason = EnsureCausalTrace(smoke)
    end
    if not traceReady then
        PrintMessage(
            "未执行：无法建立本次按键到实际动作的精确链路="
            .. tostring(traceReason) .. "。"
        )
        RefreshProgressPanel()
        return false
    end

    -- ExecuteCardById requires ConfigurationRunner's private context and is
    -- therefore not a valid top-level entry. Keep the full public Cat2 runner
    -- in the hardware-triggered /boc macro call chain.
    local succeeded, found, executedTotal, failedTotal = pcall(
        Cat2.ExecuteConfiguration,
        bridge.ProfileName
    )
    if not succeeded then
        PrintMessage("Cat2 执行配置失败：" .. tostring(found))
        RefreshProgressPanel()
        return false
    end
    if not found then
        SetStatus(false, "bridge_profile_not_found", nil, false)
        PrintMessage("Cat2 找不到配置“" .. bridge.ProfileName .. "”。")
        RefreshProgressPanel()
        return false
    end
    if tonumber(failedTotal) and tonumber(failedTotal) > 0 then
        PrintMessage(
            "Cat2 已进入配置，但 " .. tostring(failedTotal)
            .. "/" .. tostring(executedTotal or 0) .. " 张卡片失败。"
        )
        RefreshProgressPanel()
        return false
    end
    RefreshProgressPanel()
    return true
end

function bridge.PrintStatus()
    local profile = FindBridgeProfile()
    local step, brainIndex = FindBrainStep(profile)
    local actionStep = FindEnabledFuryActionAfter(profile, brainIndex)
    local liveMode = type(step) == "table"
        and type(step.optionValues) == "table"
        and step.optionValues.liveMode == true
    PrintMessage(
        "Cat2接线=" .. (bridge.Ready and "就绪" or "未就绪")
        .. "，状态=" .. tostring(bridge.StatusReason)
        .. "，配置=" .. tostring(profile and profile.name or "无")
        .. "，Brain=" .. (step and "存在" or "无")
        .. "，后续Fury动作=" .. (actionStep and "存在" or "无")
        .. "，Live=" .. (liveMode and "开启（用户设置）" or "关闭") .. "。"
    )
    RefreshProgressPanel()
end

local function FindMacro()
    if type(GetMacroInfo) ~= "function" then
        return nil, nil
    end
    if type(GetMacroIndexByName) == "function" then
        local macroIndex = tonumber(GetMacroIndexByName(bridge.MacroName)) or 0
        if macroIndex > 0 then
            local _, _, body = GetMacroInfo(macroIndex)
            return macroIndex, body
        end
        return nil, nil
    end
    local macroIndex = 1
    while macroIndex <= 36 do
        local name, _, body = GetMacroInfo(macroIndex)
        if name == bridge.MacroName then
            return macroIndex, body
        end
        macroIndex = macroIndex + 1
    end
    return nil, nil
end

local function EnsureProgressPanel()
    if bridge.ProgressPanel then
        return bridge.ProgressPanel
    end
    if type(CreateFrame) ~= "function" or not UIParent then
        return nil
    end

    local frame = CreateFrame(
        "Frame",
        "BrainOfCatShadowSmokeProgressFrame",
        UIParent
    )
    frame:SetFrameStrata("HIGH")
    frame:SetWidth(400)
    frame:SetHeight(72)
    -- CalibrationGuide starts at -95 and is 158 px tall. Keep this compact
    -- smoke panel above it so both remain readable if the old guide is shown.
    frame:SetPoint("TOP", UIParent, "TOP", 0, -12)
    frame:SetBackdrop({
        bgFile = "Interface\\Tooltips\\UI-Tooltip-Background",
        edgeFile = "Interface\\Tooltips\\UI-Tooltip-Border",
        tile = true,
        tileSize = 16,
        edgeSize = 12,
        insets = { left = 3, right = 3, top = 3, bottom = 3 },
    })
    frame:SetBackdropColor(0.02, 0.04, 0.06, 0.92)

    local header = frame:CreateFontString(nil, "OVERLAY", "GameFontNormal")
    header:SetPoint("TOPLEFT", frame, "TOPLEFT", 12, -8)
    header:SetPoint("TOPRIGHT", frame, "TOPRIGHT", -12, -8)
    header:SetJustifyH("LEFT")

    local progress = CreateFrame("StatusBar", nil, frame)
    progress:SetPoint("TOPLEFT", frame, "TOPLEFT", 12, -27)
    progress:SetPoint("TOPRIGHT", frame, "TOPRIGHT", -12, -27)
    progress:SetHeight(17)
    progress:SetStatusBarTexture("Interface\\TargetingFrame\\UI-StatusBar")
    progress:SetStatusBarColor(0.22, 0.72, 0.86)

    local background = progress:CreateTexture(nil, "BACKGROUND")
    background:SetAllPoints(progress)
    background:SetTexture(0.08, 0.12, 0.15, 0.95)

    local progressText = progress:CreateFontString(
        nil,
        "OVERLAY",
        "GameFontHighlightSmall"
    )
    progressText:SetPoint("CENTER", progress, "CENTER", 0, 0)

    local detail = frame:CreateFontString(
        nil,
        "OVERLAY",
        "GameFontHighlightSmall"
    )
    detail:SetPoint("BOTTOMLEFT", frame, "BOTTOMLEFT", 12, 7)
    detail:SetPoint("BOTTOMRIGHT", frame, "BOTTOMRIGHT", -12, 7)
    detail:SetJustifyH("LEFT")

    frame.header = header
    frame.progress = progress
    frame.progressText = progressText
    frame.detail = detail
    bridge.ProgressPanel = frame
    return frame
end

RefreshProgressPanel = function()
    local frame = EnsureProgressPanel()
    if not frame then
        return
    end
    local smoke
    if IsTrackA() then
        -- Display existing Fury progress without initializing or migrating it.
        smoke = BrainOfCatCharacterDB and BrainOfCatCharacterDB.shadowSmokeV2
        if type(smoke) ~= "table" or smoke.schemaVersion ~= bridge.ShadowSmokeContractVersion then
            smoke = {}
        end
        smoke = {count = tonumber(smoke.count) or 0, target = bridge.ShadowSmokeTarget,
            completed = smoke.completed, lastExportError = smoke.lastExportError}
    else
        smoke = EnsureShadowSmokeState()
    end

    frame.progress:SetMinMaxValues(0, smoke.target)
    frame.progress:SetValue(smoke.count)
    frame.progressText:SetText(
        "已确认实际动作 " .. tostring(smoke.count) .. "/"
        .. tostring(smoke.target)
    )
    if not bridge.Ready then
        frame.header:SetText("BrainOfCat 接线未就绪 · 输入 /boc status")
        frame.detail:SetText(
            "状态=" .. tostring(bridge.StatusReason)
            .. "；未就绪时不会引导创建宏或开始采集。"
        )
    elseif smoke.lastExportError then
        frame.header:SetText("即时落盘失败 · 当前动作未计数")
        frame.detail:SetText(
            "Nampower CustomData 写入失败=" .. tostring(smoke.lastExportError)
            .. "；修复前不要继续采集。"
        )
    elseif smoke.completed and bridge.CompletedThisSession then
        frame.header:SetText("阶段 3/3 · 已完成，停止按键")
        frame.detail:SetText(
            tostring(smoke.count) .. "/" .. tostring(smoke.target)
            .. " 均有客户端接受→服务器结果的同代因果链，并已即时落盘；无需 /reload。"
        )
    elseif smoke.completed then
        frame.header:SetText(
            "采集已完成 · 因果动作序列 " .. tostring(smoke.count)
            .. "/" .. tostring(smoke.target)
        )
        frame.detail:SetText("CustomData 已即时落盘；后台已可导入。")
    else
        local macroIndex, macroBody = FindMacro()
        local macroReady = macroIndex ~= nil and macroBody == bridge.MacroBody
        if not macroReady then
            frame.header:SetText("阶段 1/3 · 创建并放置一键宏：/boc macro")
            frame.detail:SetText(
                "宏就绪后选中单体木桩；按宏本身永远不计数。"
            )
        else
            frame.header:SetText("阶段 2/3 · 对木桩连续按 BoC Brain")
            frame.detail:SetText(
                "仅同次按键 exact sink 的完整 typed 结果 +1；空按与白字不会计数。"
            )
        end
    end
    frame:Show()
end

function bridge.RefreshShadowSmokeProgress()
    RefreshProgressPanel()
end

function bridge.CreateMacro()
    local macroIndex, existingBody = FindMacro()
    if macroIndex and existingBody ~= bridge.MacroBody then
        PrintMessage(
            "已有同名宏“" .. bridge.MacroName
            .. "”，内容不同；为避免覆盖，请手工新建宏：" .. bridge.MacroBody
        )
        RefreshProgressPanel()
        return false
    end
    if not macroIndex and type(CreateMacro) == "function" then
        local created, createdIndex = pcall(
            CreateMacro,
            bridge.MacroName,
            1,
            bridge.MacroBody,
            nil,
            true
        )
        if created then
            macroIndex = tonumber(createdIndex)
        end
    end
    if not macroIndex then
        PrintMessage("无法创建角色宏；请新建“" .. bridge.MacroName
            .. "”，内容：" .. bridge.MacroBody)
        RefreshProgressPanel()
        return false
    end
    PrintMessage("一键宏“" .. bridge.MacroName .. "”已就绪，内容："
        .. bridge.MacroBody .. "。")
    PrintMessage(
        "首次接线验证：选中单体木桩，正常连续按该宏 30–40 秒；"
        .. "每条服务器确认动作会即时落盘并由后台导入，结束后无需 /reload。"
        .. "Candidate 仍只做 Shadow，不会施法。"
    )
    if type(PickupMacro) == "function" then
        local pickedUp = pcall(PickupMacro, macroIndex)
        if pickedUp then
            PrintMessage("宏已放到鼠标上；点一个动作条空格即可。")
        end
    end
    RefreshProgressPanel()
    return true
end

local loginFrame = CreateFrame("Frame")
loginFrame:RegisterEvent("PLAYER_LOGIN")
loginFrame:SetScript("OnEvent", function()
    if event == "PLAYER_LOGIN" then
        loginFrame:UnregisterEvent("PLAYER_LOGIN")
        bridge.EnsureZeroConfiguration(true)
        if bridge.LegacySmokeResetThisSession == true then
            PrintMessage(
                "已切换为实际动作计数并归零；丢弃旧按键计数="
                .. tostring(bridge.LegacyPressCountDiscarded or 0)
                .. "、未确认记录="
                .. tostring(bridge.LegacyDecisionRecordsDiscarded or 0)
                .. "。按宏本身不再增加进度。"
            )
        end
        if bridge.CausalSmokeResetThisSession == true then
            PrintMessage(
                "首轮 " .. tostring(bridge.PreviousPairCountPreservedInJournal or 0)
                .. " 条接线样本已保留；现开始 0/"
                .. tostring(bridge.ShadowSmokeTarget)
                .. " 的精确因果/完整结果短验收。"
            )
        end
        RefreshProgressPanel()
    end
end)

SLASH_BRAINOFCATCAT2BRIDGE1 = "/boc"
SlashCmdList["BRAINOFCATCAT2BRIDGE"] = function(message)
    local command = Trim(message)
    if command == "" or command == "run" then
        bridge.Run()
    elseif command == "status" then
        bridge.EnsureZeroConfiguration(false)
        bridge.PrintStatus()
    elseif command == "macro" then
        bridge.CreateMacro()
    elseif command == "install" then
        bridge.EnsureZeroConfiguration(true)
    else
        PrintMessage("用法：/boc | /boc run | /boc macro | /boc status")
    end
end
