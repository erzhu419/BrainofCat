-- Explicitly controlled calibration logger plus a compact always-on Shadow
-- outcome observer for the Turtle WoW 1.12 event surface. Both are read-only:
-- neither invokes a spell, item, action, or policy card.
local logger = {}
BrainOfCat.CalibrationLogger = logger

logger.enabled = false
-- One complete dummy campaign is kept in a single SavedVariables write so the
-- player does not have to reload between tasks.
logger.MaxEntries = 15000
logger.registeredEvents = {}
logger.nampowerDetected = false
logger.nampowerVersion = nil
logger.typedCalibrationSupported = false
logger.typedOutcomeEventsRegistered = false
logger.storageWarningShown = false
logger.shadowOutcomeSessionActive = false
logger.shadowOutcomeSessionReason = "inactive"
logger.StaticProfileExportFileName = "BrainOfCatStaticProfiles.jsonl"
logger.LastStaticProfileExportError = nil

local coreEvents = {
    "PLAYER_REGEN_DISABLED",
    "PLAYER_REGEN_ENABLED",
    "PLAYER_ENTER_COMBAT",
    "PLAYER_LEAVE_COMBAT",
    "PLAYER_TARGET_CHANGED",
    "UNIT_ENERGY",
    "UNIT_RAGE",
    "UNIT_INVENTORY_CHANGED",
    "PLAYER_LOGOUT",
    "SPELL_UPDATE_COOLDOWN",
    "SPELLCAST_START",
    "SPELLCAST_DELAYED",
    "SPELLCAST_STOP",
    "SPELLCAST_FAILED",
    "SPELLCAST_INTERRUPTED",
    "SPELLCAST_CHANNEL_START",
    "SPELLCAST_CHANNEL_UPDATE",
    "SPELLCAST_CHANNEL_STOP",
    "START_AUTOREPEAT_SPELL",
    "STOP_AUTOREPEAT_SPELL",
    "UNIT_CASTEVENT",
}

local fallbackEvents = {
    "RAW_COMBATLOG",
}

-- Argument layouts are documented by the installed NampowerSettings helper.
-- Raid-wide OTHER damage streams are deliberately omitted from calibration.
local nampowerEvents = {
    "SPELL_CAST_EVENT",
    "SPELL_QUEUE_EVENT",
    "SPELL_START_SELF",
    "SPELL_GO_SELF",
    "SPELL_FAILED_SELF",
    "SPELL_DELAYED_SELF",
    "SPELL_CHANNEL_START",
    "SPELL_CHANNEL_UPDATE",
    "SPELL_DAMAGE_EVENT_SELF",
    "SPELL_MISS_SELF",
    "AUTO_ATTACK_SELF",
    "SPELL_ENERGIZE_BY_SELF",
    "SPELL_ENERGIZE_ON_SELF",
    "UNIT_RAGE_GUID",
    "AURA_CAST_ON_SELF",
    "AURA_CAST_ON_OTHER",
    "BUFF_ADDED_SELF",
    "BUFF_REMOVED_SELF",
    "DEBUFF_ADDED_SELF",
    "DEBUFF_REMOVED_SELF",
    "BUFF_ADDED_OTHER",
    "BUFF_REMOVED_OTHER",
    "DEBUFF_ADDED_OTHER",
    "DEBUFF_REMOVED_OTHER",
    "BUFF_UPDATE_DURATION_SELF",
    "DEBUFF_UPDATE_DURATION_SELF",
}

local nampowerTelemetryCVars = {
    "NP_EnableAuraCastEvents",
    "NP_EnableAutoAttackEvents",
    "NP_EnableSpellStartEvents",
    "NP_EnableSpellGoEvents",
    "NP_EnableSpellEnergizeEvents",
}

local eventFrame = CreateFrame("Frame")
local previousTelemetryCVars = {}
local RestoreTelemetryCVars

local function EnsureCalibrationDatabase()
    if type(BrainOfCatCharacterDB) ~= "table" then
        BrainOfCatCharacterDB = {}
    end
    BrainOfCatCharacterDB.schemaVersion = 1
    if type(BrainOfCatCharacterDB.calibration) ~= "table" then
        BrainOfCatCharacterDB.calibration = {}
    end

    local calibration = BrainOfCatCharacterDB.calibration
    calibration.schemaVersion = 1
    calibration.maxEntries = logger.MaxEntries
    if type(calibration.entries) ~= "table" then
        calibration.entries = {}
    end
    calibration.count = tonumber(calibration.count) or 0
    calibration.nextIndex = tonumber(calibration.nextIndex) or 1
    calibration.nextSequence = tonumber(calibration.nextSequence) or 1
    calibration.droppedRecords = tonumber(calibration.droppedRecords) or 0
    return calibration
end

local function CopyAuraNames(values)
    local names = {}
    if type(values) ~= "table" then
        return names
    end
    for name in pairs(values) do
        if type(name) == "string" and name ~= "" then
            table.insert(names, name)
        end
    end
    table.sort(names)
    return names
end

local function CaptureCooldown(spellID, fallbackName)
    local spellName = fallbackName
    if type(GetSpellRecField) == "function" then
        local succeeded, resolvedName = pcall(GetSpellRecField, spellID, "name")
        if succeeded and type(resolvedName) == "string" and resolvedName ~= "" then
            spellName = resolvedName
        end
    end
    if type(spellName) ~= "string" or spellName == "" then
        return nil
    end

    -- Vanilla GetSpellCooldown takes a spellbook slot, not a DBC spell ID.
    -- Different ranks can briefly expose different cooldown values after a
    -- cast, so keep the longest remaining value across the learned ranks.
    if type(GetSpellName) == "function" and type(GetSpellCooldown) == "function" then
        local maximumRemaining = nil
        local spellIndex = 1
        while true do
            local learnedName = GetSpellName(spellIndex, "spell")
            if not learnedName then
                break
            end
            if learnedName == spellName then
                local startTime, duration = GetSpellCooldown(spellIndex, "spell")
                if type(startTime) == "number" and type(duration) == "number" then
                    local remaining = duration - (GetTime() - startTime)
                    if remaining < 0 then
                        remaining = 0
                    end
                    if maximumRemaining == nil or remaining > maximumRemaining then
                        maximumRemaining = remaining
                    end
                end
            end
            spellIndex = spellIndex + 1
        end
        if maximumRemaining ~= nil then
            return maximumRemaining
        end
    end

    if type(Cat2.GetSpellCooldown) ~= "function" then
        return nil
    end

    local succeeded, remaining = pcall(Cat2.GetSpellCooldown, spellName)
    if succeeded and type(remaining) == "number" then
        return remaining
    end
    return nil
end

local function CaptureTrackedCooldowns()
    local result = {}
    local tasks = BrainOfCat.CalibrationTasks
    if type(tasks) ~= "table" or type(tasks.GetTrackedCooldowns) ~= "function" then
        return result
    end

    local tracked = tasks.GetTrackedCooldowns()
    if type(tracked) ~= "table" then
        return result
    end
    local trackedIndex = 1
    local trackedTotal = table.getn(tracked)
    while trackedIndex <= trackedTotal do
        local descriptor = tracked[trackedIndex]
        if type(descriptor) == "table" and descriptor.key and descriptor.spellID then
            result[descriptor.key] = CaptureCooldown(descriptor.spellID, descriptor.name)
        end
        trackedIndex = trackedIndex + 1
    end
    return result
end

-- High-frequency events use direct, lightweight API reads. In particular this
-- avoids PolicyBrain.BuildState, whose nearby-enemy scan is unsuitable here.
local function CaptureLightState()
    local state = { capturedAt = GetTime() }
    local _, classFile = UnitClass("player")
    local _, playerGUID = UnitExists("player")
    local targetExists, targetGUID = UnitExists("target")
    local power, secondaryPower = UnitMana("player")
    local maximumPower, secondaryMaximumPower = UnitManaMax("player")

    state.classFile = classFile
    state.playerGUID = playerGUID
    state.playerLevel = UnitLevel("player")
    state.inCombat = UnitAffectingCombat("player") and true or false
    state.health = UnitHealth("player") or 0
    state.maximumHealth = UnitHealthMax("player") or 0
    state.power = power or 0
    state.secondaryPower = secondaryPower
    state.maximumPower = maximumPower or 0
    state.secondaryMaximumPower = secondaryMaximumPower
    state.powerType = UnitPowerType("player") or 0
    if state.powerType == 1 then
        state.rage = state.power
        state.maximumRage = state.maximumPower
        -- Nampower exposes the underlying UnitFields values without the
        -- client's integer display rounding.  On Vanilla rage is stored in
        -- tenths, so this preserves the precision needed to identify the
        -- Turtle rage formula.  These are known-valid Nampower field names;
        -- do not wrap GetUnitField in pcall because Nampower repairs the Lua
        -- state inside the direct call path.
        if type(GetUnitField) == "function" then
            local rawRage = tonumber(GetUnitField("player", "power2"))
            local rawMaximumRage = tonumber(GetUnitField("player", "maxPower2"))
            if rawRage and rawMaximumRage then
                state.rageRaw = rawRage
                state.maximumRageRaw = rawMaximumRage
                if state.maximumRage and state.maximumRage > 0 then
                    state.rageRawScale = rawMaximumRage / state.maximumRage
                end
                if state.rageRawScale == 10 then
                    state.rageRawTenths = rawRage
                    state.maximumRageRawTenths = rawMaximumRage
                end
            end
        end
    elseif state.powerType == 3 then
        state.energy = state.power
        state.maximumEnergy = state.maximumPower
    elseif state.powerType == 0 then
        state.mana = state.power
        state.maximumMana = state.maximumPower
    end
    if type(UnitAttackPower) == "function" then
        local succeeded, baseAttackPower, positiveAttackPower, negativeAttackPower = pcall(
            UnitAttackPower,
            "player"
        )
        if succeeded and type(baseAttackPower) == "number" then
            positiveAttackPower = tonumber(positiveAttackPower) or 0
            negativeAttackPower = tonumber(negativeAttackPower) or 0
            state.attackPower = {
                base = baseAttackPower,
                positive = positiveAttackPower,
                negative = negativeAttackPower,
                effective = baseAttackPower + positiveAttackPower + negativeAttackPower,
            }
        end
    end
    if type(Cat2.GetLeftGCD) == "function" then
        state.gcd = Cat2.GetLeftGCD()
    end

    state.targetExists = targetExists and true or false
    state.targetGUID = targetGUID
    if state.targetExists then
        state.targetName = UnitName("target")
        state.targetLevel = UnitLevel("target")
        state.targetClassification = UnitClassification("target")
        state.targetHealth = UnitHealth("target") or 0
        state.targetMaximumHealth = UnitHealthMax("target") or 0
    end

    if type(UnitAttackSpeed) == "function" then
        state.mainHandSpeed, state.offHandSpeed = UnitAttackSpeed("player")
    end
    if type(Cat2.GetMainHandLeft) == "function" then
        local succeeded, remaining = pcall(Cat2.GetMainHandLeft)
        if succeeded and type(remaining) == "number" then
            state.cat2MainHandRemaining = remaining
        end
    end
    if type(GetPlayerMapPosition) == "function" then
        local succeeded, mapX, mapY = pcall(GetPlayerMapPosition, "player")
        if succeeded then
            state.mapX = mapX
            state.mapY = mapY
        end
    end
    state.moving = Cat2.PlayerIsMoving == true

    if state.targetExists and type(UnitXP) == "function" then
        local succeeded, distance = pcall(
            UnitXP,
            "distanceBetween",
            "player",
            "target",
            "meleeAutoAttack"
        )
        if succeeded and type(distance) == "number" then
            state.targetMeleeDistance = distance
        end
    end
    if type(GetNetStats) == "function" then
        local succeeded, bandwidthIn, bandwidthOut, latencyHome, latencyWorld = pcall(GetNetStats)
        if succeeded then
            state.bandwidthIn = bandwidthIn
            state.bandwidthOut = bandwidthOut
            state.latencyHomeMilliseconds = latencyHome
            state.latencyWorldMilliseconds = latencyWorld
            state.latencyMilliseconds = latencyWorld or latencyHome
        end
    end
    if type(GetShapeshiftForm) == "function" then
        local succeeded, stanceIndex = pcall(GetShapeshiftForm)
        if succeeded then
            state.stanceIndex = stanceIndex
        end
    end

    state.cooldowns = CaptureTrackedCooldowns()
    state.fieldProvenance = {
        power = "OBSERVED_GAME_API",
        rage = "OBSERVED_GAME_API",
        attackPower = "OBSERVED_GAME_API",
        playerLevel = "OBSERVED_GAME_API",
        gcd = "RECONSTRUCTED_CAT2_TIMER",
        mainHandSpeed = "OBSERVED_GAME_API",
        offHandSpeed = "OBSERVED_GAME_API",
        cat2MainHandRemaining = "RECONSTRUCTED_CAT2_TIMER",
        mapPosition = "OBSERVED_NORMALIZED_MAP_PROXY",
        moving = "INFERRED_MAP_DELTA",
        targetMeleeDistance = "OBSERVED_UNITXP",
        latencyMilliseconds = "OBSERVED_GAME_API",
        cooldowns = "OBSERVED_SPELLBOOK_API",
    }
    return state
end

local tooltipScanner = nil
local tooltipScannerAttempted = false
local tooltipScannerName = "BrainOfCatCalibrationScanTooltip"

local function SafeTooltipCall(tooltip, methodName, arguments)
    if not tooltip then
        return false
    end
    local method = tooltip[methodName]
    if type(method) ~= "function" then
        return false
    end
    if type(arguments) == "table" then
        return pcall(method, tooltip, unpack(arguments))
    end
    return pcall(method, tooltip)
end

local function GetTooltipScanner()
    if tooltipScanner then
        return tooltipScanner
    end
    if tooltipScannerAttempted or type(CreateFrame) ~= "function" then
        return nil
    end
    tooltipScannerAttempted = true
    local succeeded, created = pcall(
        CreateFrame,
        "GameTooltip",
        tooltipScannerName,
        UIParent,
        "GameTooltipTemplate"
    )
    if not succeeded or not created then
        return nil
    end
    tooltipScanner = created
    SafeTooltipCall(tooltipScanner, "SetOwner", { UIParent or WorldFrame, "ANCHOR_NONE" })
    SafeTooltipCall(tooltipScanner, "Hide")
    return tooltipScanner
end

local function GetTooltipRegion(name)
    if type(getglobal) == "function" then
        local succeeded, region = pcall(getglobal, name)
        if succeeded then
            return region
        end
    end
    if type(_G) == "table" then
        return _G[name]
    end
    return nil
end

local function ReadTooltipText(tooltip)
    local lines = {}
    local succeeded, lineTotal = SafeTooltipCall(tooltip, "NumLines")
    if not succeeded or type(lineTotal) ~= "number" then
        return ""
    end
    local lineIndex = 1
    while lineIndex <= lineTotal do
        local leftRegion = GetTooltipRegion(tooltipScannerName .. "TextLeft" .. tostring(lineIndex))
        local rightRegion = GetTooltipRegion(tooltipScannerName .. "TextRight" .. tostring(lineIndex))
        local leftSucceeded, leftText = SafeTooltipCall(leftRegion, "GetText")
        local rightSucceeded, rightText = SafeTooltipCall(rightRegion, "GetText")
        if not leftSucceeded or type(leftText) ~= "string" or leftText == "" then
            leftText = nil
        end
        if not rightSucceeded or type(rightText) ~= "string" or rightText == "" then
            rightText = nil
        end
        if leftText and rightText and leftText ~= rightText then
            table.insert(lines, leftText .. "\t" .. rightText)
        elseif leftText then
            table.insert(lines, leftText)
        elseif rightText then
            table.insert(lines, rightText)
        end
        lineIndex = lineIndex + 1
    end
    return table.concat(lines, "\n")
end

local function ResetTooltipTextRegions(tooltip)
    -- Turtle can retain right-column font-string text across ClearLines().
    -- Clear both reusable columns first so a static-profile item cannot
    -- inherit a previous item's subtype, armor class, or speed.
    local lineIndex = 1
    while lineIndex <= 40 do
        local leftRegion = GetTooltipRegion(
            tooltipScannerName .. "TextLeft" .. tostring(lineIndex)
        )
        local rightRegion = GetTooltipRegion(
            tooltipScannerName .. "TextRight" .. tostring(lineIndex)
        )
        SafeTooltipCall(leftRegion, "SetText", { "" })
        SafeTooltipCall(rightRegion, "SetText", { "" })
        lineIndex = lineIndex + 1
    end
    SafeTooltipCall(tooltip, "Hide")
    SafeTooltipCall(tooltip, "ClearLines")
end

local function CaptureTooltipText(setters)
    local tooltip = GetTooltipScanner()
    if not tooltip then
        return ""
    end
    local setterIndex = 1
    local setterTotal = table.getn(setters)
    while setterIndex <= setterTotal do
        ResetTooltipTextRegions(tooltip)
        SafeTooltipCall(tooltip, "SetOwner", { UIParent or WorldFrame, "ANCHOR_NONE" })
        local callSucceeded, setSucceeded = pcall(setters[setterIndex], tooltip)
        if callSucceeded and setSucceeded then
            local readSucceeded, text = pcall(ReadTooltipText, tooltip)
            if readSucceeded and type(text) == "string" and text ~= "" then
                SafeTooltipCall(tooltip, "Hide")
                return text
            end
        end
        setterIndex = setterIndex + 1
    end
    SafeTooltipCall(tooltip, "Hide")
    SafeTooltipCall(tooltip, "ClearLines")
    return ""
end

local function CaptureTalentTooltip(tabIndex, talentIndex)
    return CaptureTooltipText({
        function(tooltip)
            local succeeded = SafeTooltipCall(tooltip, "SetTalent", { tabIndex, talentIndex })
            return succeeded
        end,
    })
end

local function CaptureSpellbookTooltip(spellIndex)
    local bookType = BOOKTYPE_SPELL or "spell"
    return CaptureTooltipText({
        function(tooltip)
            local succeeded = SafeTooltipCall(tooltip, "SetSpell", { spellIndex, bookType })
            return succeeded
        end,
        function(tooltip)
            local succeeded = SafeTooltipCall(tooltip, "SetSpellBookItem", { spellIndex, bookType })
            return succeeded
        end,
    })
end

local function CaptureEquipmentTooltip(slot, link)
    return CaptureTooltipText({
        function(tooltip)
            local succeeded = SafeTooltipCall(tooltip, "SetInventoryItem", { "player", slot })
            return succeeded
        end,
        function(tooltip)
            local succeeded = SafeTooltipCall(tooltip, "SetHyperlink", { link })
            return succeeded
        end,
    })
end

local function CaptureBagItemTooltip(bag, slot, link)
    return CaptureTooltipText({
        function(tooltip)
            local succeeded = SafeTooltipCall(tooltip, "SetBagItem", { bag, slot })
            return succeeded
        end,
        function(tooltip)
            local succeeded = SafeTooltipCall(tooltip, "SetHyperlink", { link })
            return succeeded
        end,
    })
end

local function CaptureItemInfo(link)
    local result = {}
    if type(GetItemInfo) ~= "function" then
        return result
    end
    local succeeded, name, resolvedLink, quality, itemLevel, requiredLevel,
        itemType, itemSubType, maximumStack, equipLoc, texture, sellPrice = pcall(GetItemInfo, link)
    if not succeeded then
        return result
    end
    result.name = name
    result.link = resolvedLink
    result.quality = quality
    result.itemLevel = itemLevel
    result.requiredLevel = requiredLevel
    result.itemType = itemType
    result.itemSubType = itemSubType
    result.maximumStack = maximumStack
    result.equipLoc = equipLoc
    result.texture = texture
    result.sellPrice = sellPrice
    return result
end

local function CaptureEquipment(includeTooltip)
    local equipment = {}
    if type(GetInventoryItemLink) ~= "function" then
        return equipment
    end
    local slot = 1
    while slot <= 19 do
        local link = GetInventoryItemLink("player", slot)
        if link then
            local entry = { slot = slot, link = link }
            if includeTooltip then
                entry.itemInfo = CaptureItemInfo(link)
                entry.tooltipText = CaptureEquipmentTooltip(slot, link)
            end
            table.insert(equipment, entry)
        end
        slot = slot + 1
    end
    return equipment
end

local function CaptureTalents(includeTooltip, includeUnlearned)
    local talents = {}
    if type(GetNumTalentTabs) ~= "function" or type(GetNumTalents) ~= "function" then
        return talents
    end
    local tabIndex = 1
    local tabTotal = GetNumTalentTabs() or 0
    while tabIndex <= tabTotal do
        local talentIndex = 1
        local talentTotal = GetNumTalents(tabIndex) or 0
        while talentIndex <= talentTotal do
            local name, _, tier, column, rank, maxRank = GetTalentInfo(tabIndex, talentIndex)
            if rank and (rank > 0 or includeUnlearned) then
                local entry = {
                    tab = tabIndex,
                    index = talentIndex,
                    name = name,
                    tier = tier,
                    column = column,
                    rank = rank,
                    maxRank = maxRank,
                }
                if includeTooltip then
                    entry.tooltipText = CaptureTalentTooltip(tabIndex, talentIndex)
                end
                table.insert(talents, entry)
            end
            talentIndex = talentIndex + 1
        end
        tabIndex = tabIndex + 1
    end
    return talents
end

local function CaptureCharacterIdentity()
    local raceName, raceFile = UnitRace("player")
    local className, classFile = UnitClass("player")
    local factionName, factionFile
    if type(UnitFactionGroup) == "function" then
        factionName, factionFile = UnitFactionGroup("player")
    end
    return {
        name = UnitName("player"),
        level = UnitLevel("player"),
        raceName = raceName,
        raceFile = raceFile,
        className = className,
        classFile = classFile,
        factionName = factionName,
        factionFile = factionFile,
        sex = type(UnitSex) == "function" and UnitSex("player") or nil,
    }
end

local function CaptureSpellbook()
    local spellbook = {}
    if type(GetSpellName) ~= "function" then
        return spellbook
    end
    local spellIndex = 1
    while spellIndex <= 1024 do
        local name, rank = GetSpellName(spellIndex, "spell")
        if not name then
            break
        end
        local texture
        if type(GetSpellTexture) == "function" then
            texture = GetSpellTexture(spellIndex, "spell")
        end
        table.insert(spellbook, {
            spellbookIndex = spellIndex,
            name = name,
            rank = rank,
            texture = texture,
            tooltipText = CaptureSpellbookTooltip(spellIndex),
        })
        spellIndex = spellIndex + 1
    end
    return spellbook
end

local function CaptureActionBarSpells()
    local actions = {}
    if type(GetActionText) ~= "function" then
        return actions
    end
    local slot = 1
    while slot <= 172 do
        local text, subText, spellID = GetActionText(slot)
        local texture = type(GetActionTexture) == "function" and GetActionTexture(slot) or nil
        if text or subText or spellID or texture then
            table.insert(actions, {
                slot = slot,
                text = text,
                subText = subText,
                spellID = spellID,
                texture = texture,
            })
        end
        slot = slot + 1
    end
    return actions
end

local function CaptureSkillLines()
    local skills = {}
    if type(GetNumSkillLines) ~= "function" or type(GetSkillLineInfo) ~= "function" then
        return skills
    end
    local skillIndex = 1
    local skillTotal = GetNumSkillLines() or 0
    while skillIndex <= skillTotal do
        local name, isHeader, isExpanded, rank, temporary, modifier, maximum =
            GetSkillLineInfo(skillIndex)
        table.insert(skills, {
            index = skillIndex,
            name = name,
            isHeader = isHeader and true or false,
            isExpanded = isExpanded and true or false,
            rank = rank,
            temporary = temporary,
            modifier = modifier,
            maximum = maximum,
        })
        skillIndex = skillIndex + 1
    end
    return skills
end

local function CaptureBagItems()
    local items = {}
    if type(GetContainerNumSlots) ~= "function" or type(GetContainerItemLink) ~= "function" then
        return items
    end
    local bag = 0
    while bag <= 4 do
        local slot = 1
        local slotTotal = GetContainerNumSlots(bag) or 0
        while slot <= slotTotal do
            local link = GetContainerItemLink(bag, slot)
            if link then
                local texture, count, locked, quality, readable
                if type(GetContainerItemInfo) == "function" then
                    texture, count, locked, quality, readable = GetContainerItemInfo(bag, slot)
                end
                table.insert(items, {
                    bag = bag,
                    slot = slot,
                    link = link,
                    itemInfo = CaptureItemInfo(link),
                    tooltipText = CaptureBagItemTooltip(bag, slot, link),
                    count = count,
                    quality = quality,
                    locked = locked and true or false,
                    readable = readable and true or false,
                    texture = texture,
                })
            end
            slot = slot + 1
        end
        bag = bag + 1
    end
    return items
end

local function CaptureCharacterStats()
    local result = { attributes = {} }
    if type(UnitStat) == "function" then
        local statIndex = 1
        while statIndex <= 5 do
            local base, effective, positive, negative = UnitStat("player", statIndex)
            result.attributes[statIndex] = {
                base = base,
                effective = effective,
                positive = positive,
                negative = negative,
            }
            statIndex = statIndex + 1
        end
    end
    if type(UnitDamage) == "function" then
        local low, high, offLow, offHigh, positive, negative, percent = UnitDamage("player")
        result.meleeDamage = {
            mainHandLow = low,
            mainHandHigh = high,
            offHandLow = offLow,
            offHandHigh = offHigh,
            positive = positive,
            negative = negative,
            percent = percent,
        }
    end
    if type(GetCritChance) == "function" then
        result.meleeCritChance = GetCritChance()
    end
    if type(GetBlockChance) == "function" then
        result.blockChance = GetBlockChance()
    end
    if type(GetDodgeChance) == "function" then
        result.dodgeChance = GetDodgeChance()
    end
    if type(GetParryChance) == "function" then
        result.parryChance = GetParryChance()
    end
    return result
end

local function CaptureBoundaryState()
    local state = CaptureLightState()
    local temporary = Cat2.PlayerInformation and Cat2.PlayerInformation.temporary or nil
    if type(Cat2.RefreshPlayerTemporaryInformation) == "function" then
        Cat2.RefreshPlayerTemporaryInformation()
        temporary = Cat2.PlayerInformation.temporary
    end
    if type(temporary) == "table" then
        state.playerAuras = CopyAuraNames(temporary.buff)
        state.targetAuras = CopyAuraNames(temporary.targetBuff)
    else
        state.playerAuras = {}
        state.targetAuras = {}
    end
    state.equipment = CaptureEquipment()
    state.talents = CaptureTalents()
    state.characterIdentity = CaptureCharacterIdentity()
    state.characterStats = CaptureCharacterStats()

    if state.targetExists and type(UnitArmor) == "function" then
        local succeeded, base, effective, armor, positive, negative = pcall(UnitArmor, "target")
        if succeeded and type(effective) == "number" then
            state.targetArmor = {
                base = base,
                effective = effective,
                armor = armor,
                positive = positive,
                negative = negative,
            }
        end
    end
    state.fieldProvenance.playerAuras = "OBSERVED_AURA_SCAN"
    state.fieldProvenance.targetAuras = "OBSERVED_AURA_SCAN"
    state.fieldProvenance.equipment = "OBSERVED_INVENTORY_LINK"
    state.fieldProvenance.talents = "OBSERVED_TALENT_API"
    state.fieldProvenance.characterIdentity = "OBSERVED_UNIT_API"
    state.fieldProvenance.characterStats = "OBSERVED_CHARACTER_SHEET_API"
    state.fieldProvenance.targetArmor = "OBSERVED_GAME_API_WHEN_AVAILABLE"
    return state
end

local function IsCalibrationMarker(eventName)
    return type(eventName) == "string"
        and string.sub(eventName, 1, 12) == "CALIBRATION_"
end

local function BelongsToCurrentTrial(record, currentContext)
    local context = record and record.task or nil
    if type(context) ~= "table" or type(currentContext) ~= "table" then
        return false
    end
    if context.taskRunId ~= currentContext.taskRunId
        or tonumber(context.trial) ~= tonumber(currentContext.trial) then
        return false
    end

    -- An incoming record has no sequence yet and belongs to the active trial.
    -- Stored records from a pre-reload partial attempt remain evictable until
    -- the fresh CALIBRATION_TRIAL_STARTED marker establishes a new boundary.
    local sequence = tonumber(record.sequence)
    if not sequence then
        return true
    end
    local trialStartSequence = tonumber(currentContext.trialStartSequence)
    return trialStartSequence and sequence >= trialStartSequence
end

local function IsProtectedRecord(record, currentContext)
    if not record then
        return false
    end
    return record.retention == "completed_trial"
        or record.event == "STATIC_PROFILE_CAPTURED"
        or IsCalibrationMarker(record.event)
        or BelongsToCurrentTrial(record, currentContext)
end

local function WarnStorageBlocked(calibration)
    calibration.droppedRecords = calibration.droppedRecords + 1
    if logger.storageWarningShown then
        return
    end
    logger.storageWarningShown = true
    DEFAULT_CHAT_FRAME:AddMessage(
        "|cff6bc7e0BrainOfCat Logger：|r基础容量已被已完成证据占满；"
            .. "已停止记录任务外事件，已完成数据不会被覆盖。"
    )
end

local function AppendRecord(record)
    local calibration = EnsureCalibrationDatabase()
    local writeIndex = calibration.nextIndex
    local currentContext = record.task
    local grewForProtectedEvidence = false
    if calibration.count >= logger.MaxEntries then
        local candidateIndex = writeIndex
        local inspected = 0
        local foundUnprotected = false
        while inspected < calibration.count do
            local candidate = calibration.entries[candidateIndex]
            if not IsProtectedRecord(candidate, currentContext) then
                writeIndex = candidateIndex
                foundUnprotected = true
                break
            end
            candidateIndex = candidateIndex + 1
            if candidateIndex > calibration.count then
                candidateIndex = 1
            end
            inspected = inspected + 1
        end
        if not foundUnprotected then
            if IsProtectedRecord(record, currentContext) then
                writeIndex = calibration.count + 1
                grewForProtectedEvidence = true
            else
                WarnStorageBlocked(calibration)
                return false
            end
        end
    end
    record.sequence = calibration.nextSequence
    calibration.entries[writeIndex] = record

    if grewForProtectedEvidence then
        calibration.count = calibration.count + 1
    elseif calibration.count < logger.MaxEntries then
        calibration.count = calibration.count + 1
    end
    writeIndex = writeIndex + 1
    local storageLimit = calibration.count
    if storageLimit < logger.MaxEntries then
        storageLimit = logger.MaxEntries
    end
    if writeIndex > storageLimit then
        writeIndex = 1
    end
    calibration.nextIndex = writeIndex
    calibration.nextSequence = calibration.nextSequence + 1
    return true
end

-- Once a trial has completed, keep its bounded event window intact while later
-- trials run. This prevents a long wait in a later trial from replacing the
-- earlier trial's cast/result evidence in the ring buffer.
function logger.ProtectCompletedTrial(taskRunID, trial, startSequence, endSequence)
    local calibration = EnsureCalibrationDatabase()
    local protectedCount = 0
    local boundedStart = tonumber(startSequence)
    local boundedEnd = tonumber(endSequence) or (calibration.nextSequence - 1)
    if not boundedStart or boundedEnd < boundedStart then
        return 0
    end
    local index = 1
    while index <= calibration.count do
        local record = calibration.entries[index]
        local context = record and record.task or nil
        local sequence = record and tonumber(record.sequence) or nil
        if context
            and context.taskRunId == taskRunID
            and tonumber(context.trial) == tonumber(trial)
            and sequence
            and sequence >= boundedStart
            and sequence <= boundedEnd then
            record.retention = "completed_trial"
            protectedCount = protectedCount + 1
        end
        index = index + 1
    end
    return protectedCount
end

local function AttachTaskContext(record)
    local tasks = BrainOfCat.CalibrationTasks
    if type(tasks) == "table" and type(tasks.GetRecordContext) == "function" then
        local context = tasks.GetRecordContext()
        if type(context) == "table" then
            record.task = context
        end
    end
end

local function AddGenericArguments(record, first, second, third, fourth, fifth, sixth, seventh, eighth, ninth)
    local arguments = { first, second, third, fourth, fifth, sixth, seventh, eighth, ninth }
    local argumentIndex = 1
    while argumentIndex <= 9 do
        if arguments[argumentIndex] ~= nil then
            record["arg" .. tostring(argumentIndex)] = arguments[argumentIndex]
        end
        argumentIndex = argumentIndex + 1
    end
end

local function AddTypedFields(record, eventName, first, second, third, fourth, fifth, sixth, seventh, eighth, ninth)
    if eventName == "UNIT_CASTEVENT" then
        record.sourceGUID = first
        record.targetGUID = second
        record.castKind = third
        record.spellID = fourth
        record.castDurationMilliseconds = fifth
    elseif eventName == "RAW_COMBATLOG" then
        record.rawEvent = first
        record.rawMessage = second
    elseif eventName == "SPELLCAST_START" then
        record.spellName = first
        record.castTimeMilliseconds = second
    elseif eventName == "SPELL_CAST_EVENT" then
        record.castSucceeded = first == 1
        record.spellID = second
        record.castType = third
        record.targetGUID = fourth
        record.itemID = fifth
    elseif eventName == "SPELL_QUEUE_EVENT" then
        record.queueEventCode = first
        record.spellID = second
    elseif eventName == "SPELL_START_SELF" then
        record.itemID = first
        record.spellID = second
        record.sourceGUID = third
        record.targetGUID = fourth
        record.castFlags = fifth
        record.castTimeMilliseconds = sixth
        record.castDurationMilliseconds = seventh
        record.spellType = eighth
        record.corpseOwnerGUID = ninth
    elseif eventName == "SPELL_GO_SELF" then
        record.itemID = first
        record.spellID = second
        record.sourceGUID = third
        record.targetGUID = fourth
        record.castFlags = fifth
        record.targetsHit = sixth
        record.targetsMissed = seventh
        record.corpseOwnerGUID = eighth
    elseif eventName == "SPELL_FAILED_SELF" then
        record.spellID = first
        record.spellResult = second
        record.failedByServer = third == 1
    elseif eventName == "SPELL_DELAYED_SELF" then
        record.sourceGUID = first
        record.delayMilliseconds = second
    elseif eventName == "SPELL_CHANNEL_START" or eventName == "SPELL_CHANNEL_UPDATE" then
        record.spellID = first
        record.targetGUID = second
        record.channelMilliseconds = third
    elseif eventName == "SPELL_DAMAGE_EVENT_SELF" then
        record.targetGUID = first
        record.sourceGUID = second
        record.spellID = third
        record.amount = fourth
        record.mitigation = fifth
        record.hitInfo = sixth
        record.spellSchool = seventh
        record.effectAura = eighth
    elseif eventName == "SPELL_MISS_SELF" then
        record.sourceGUID = first
        record.targetGUID = second
        record.spellID = third
        record.missInfo = fourth
    elseif eventName == "AUTO_ATTACK_SELF" then
        record.sourceGUID = first
        record.targetGUID = second
        record.spellID = 6603
        record.amount = third
        record.hitInfo = fourth
        record.victimState = fifth
        record.subDamageCount = sixth
        record.blockedAmount = seventh
        record.absorbedAmount = eighth
        record.resistedAmount = ninth
    elseif eventName == "SPELL_ENERGIZE_BY_SELF" or eventName == "SPELL_ENERGIZE_ON_SELF" then
        record.targetGUID = first
        record.sourceGUID = second
        record.spellID = third
        record.powerType = fourth
        record.amount = fifth
        record.periodic = sixth == 1
    elseif eventName == "AURA_CAST_ON_SELF" or eventName == "AURA_CAST_ON_OTHER" then
        record.spellID = first
        record.sourceGUID = second
        record.targetGUID = third
        record.auraEffect = fourth
        record.auraEffectName = fifth
    elseif string.find(eventName, "BUFF_ADDED", 1, true)
        or string.find(eventName, "BUFF_REMOVED", 1, true)
        or string.find(eventName, "DEBUFF_ADDED", 1, true)
        or string.find(eventName, "DEBUFF_REMOVED", 1, true) then
        record.auraGUID = first
        record.auraLuaSlot = second
        record.spellID = third
        record.stackCount = fourth
        record.auraLevel = fifth
        record.auraSlot = sixth
    elseif eventName == "BUFF_UPDATE_DURATION_SELF" or eventName == "DEBUFF_UPDATE_DURATION_SELF" then
        record.auraSlot = first
        record.auraDurationMilliseconds = second
        record.auraExpirationMilliseconds = third
    elseif eventName == "UNIT_ENERGY" or eventName == "UNIT_RAGE" then
        record.unit = first
    elseif eventName == "UNIT_RAGE_GUID" then
        record.unit = first
        record.unitIsPlayer = second == 1
        record.unitIsTarget = third == 1
    elseif eventName == "UNIT_COMBAT" then
        record.unit = first
        record.combatAction = second
        record.critical = third == "CRITICAL"
        record.amount = fourth
        record.spellSchool = fifth
    end
end

local function ShouldCaptureEvent(eventName, first, second, third)
    local _, playerGUID = UnitExists("player")
    local _, currentTargetGUID = UnitExists("target")
    if eventName == "AURA_CAST_ON_OTHER" then
        return currentTargetGUID and third == currentTargetGUID
    end
    if string.find(eventName, "BUFF_ADDED_OTHER", 1, true)
        or string.find(eventName, "BUFF_REMOVED_OTHER", 1, true)
        or string.find(eventName, "DEBUFF_ADDED_OTHER", 1, true)
        or string.find(eventName, "DEBUFF_REMOVED_OTHER", 1, true) then
        return currentTargetGUID and first == currentTargetGUID
    end
    if eventName == "UNIT_CASTEVENT" then
        return first == playerGUID or (currentTargetGUID and first == currentTargetGUID)
    end
    if eventName == "UNIT_RAGE_GUID" then
        return second == 1
    end
    if eventName == "UNIT_ENERGY"
        or eventName == "UNIT_RAGE"
        or eventName == "UNIT_INVENTORY_CHANGED" then
        return first == "player"
            or first == "target"
            or first == playerGUID
            or (currentTargetGUID and first == currentTargetGUID)
    end
    return true
end

local function CaptureEvent(eventName, first, second, third, fourth, fifth, sixth, seventh, eighth, ninth)
    if not ShouldCaptureEvent(eventName, first, second, third) then
        return nil
    end
    local record = {
        time = GetTime(),
        event = eventName,
        state = CaptureLightState(),
    }
    AddGenericArguments(record, first, second, third, fourth, fifth, sixth, seventh, eighth, ninth)
    AddTypedFields(record, eventName, first, second, third, fourth, fifth, sixth, seventh, eighth, ninth)
    AttachTaskContext(record)
    local stored = AppendRecord(record)
    if not stored then
        return nil
    end

    local brain = BrainOfCat.PolicyBrain
    if type(brain) == "table"
        and type(brain.ObserveCalibrationRecord) == "function" then
        brain.ObserveCalibrationRecord(record)
    end
    local checkpoint = BrainOfCat.ShadowCheckpoint
    if type(checkpoint) == "table"
        and type(checkpoint.OnObservedEvent) == "function" then
        checkpoint.OnObservedEvent(record)
    end

    local tasks = BrainOfCat.CalibrationTasks
    if type(tasks) == "table" and type(tasks.OnObservedEvent) == "function" then
        tasks.OnObservedEvent(eventName, record)
    end
    return record
end

function logger.RecordMarker(eventName, details)
    local record = {
        time = GetTime(),
        event = eventName,
        state = CaptureBoundaryState(),
        marker = type(details) == "table" and details or {},
    }
    AttachTaskContext(record)
    AppendRecord(record)
    return record
end

function logger.RecordStaticProfile(reason)
    local state = CaptureBoundaryState()
    state.equipment = CaptureEquipment(true)
    state.talents = CaptureTalents(true)
    state.talentDefinitions = CaptureTalents(false, true)
    if type(GetBuildInfo) == "function" then
        local clientVersion, clientBuild, clientBuildDate, interfaceVersion = GetBuildInfo()
        state.clientBuild = {
            version = clientVersion,
            build = clientBuild,
            date = clientBuildDate,
            interface = interfaceVersion,
        }
    end
    state.spellbook = CaptureSpellbook()
    state.actionBarSpells = CaptureActionBarSpells()
    state.skillLines = CaptureSkillLines()
    state.bagItems = CaptureBagItems()
    state.fieldProvenance.equipment = "OBSERVED_INVENTORY_LINK_ITEMINFO_TOOLTIP"
    state.fieldProvenance.talents = "OBSERVED_TALENT_API_TOOLTIP"
    state.fieldProvenance.talentDefinitions = "OBSERVED_FULL_TALENT_TREE_API"
    state.fieldProvenance.clientBuild = "OBSERVED_GETBUILDINFO_API"
    state.fieldProvenance.spellbook = "OBSERVED_SPELLBOOK_API_TOOLTIP"
    state.fieldProvenance.actionBarSpells = "OBSERVED_ACTION_BAR_API"
    state.fieldProvenance.skillLines = "OBSERVED_SKILL_API"
    state.fieldProvenance.bagItems = "OBSERVED_CONTAINER_ITEMINFO_TOOLTIP"
    local record = {
        time = GetTime(),
        event = "STATIC_PROFILE_CAPTURED",
        state = state,
        marker = {
            schemaVersion = 2,
            reason = reason or "logger_start",
        },
    }
    AttachTaskContext(record)
    AppendRecord(record)
    return record
end

function logger.ExportStaticProfile(reason)
    local record = logger.RecordStaticProfile(reason or "automatic_player_login")
    if type(WriteCustomFile) ~= "function" then
        logger.LastStaticProfileExportError = "WriteCustomFile_missing"
        return false, logger.LastStaticProfileExportError
    end
    local timerDebug = BrainOfCat and BrainOfCat.TimerCalibrationDebug or nil
    if type(timerDebug) ~= "table" or type(timerDebug.JsonEncode) ~= "function" then
        logger.LastStaticProfileExportError = "JsonEncode_missing"
        return false, logger.LastStaticProfileExportError
    end
    record.exportTransport = "nampower_customdata_jsonl"
    local encoded, payload = pcall(timerDebug.JsonEncode, record)
    if not encoded or type(payload) ~= "string" or payload == "" then
        logger.LastStaticProfileExportError = encoded and "JsonEncode_empty"
            or tostring(payload)
        return false, logger.LastStaticProfileExportError
    end
    local written, writeError = pcall(
        WriteCustomFile,
        logger.StaticProfileExportFileName,
        payload .. "\n",
        "a"
    )
    if not written then
        logger.LastStaticProfileExportError = tostring(writeError)
        return false, logger.LastStaticProfileExportError
    end
    logger.LastStaticProfileExportError = nil
    return true, nil
end

eventFrame:SetScript("OnEvent", function()
    if logger.enabled then
        CaptureEvent(event, arg1, arg2, arg3, arg4, arg5, arg6, arg7, arg8, arg9)
    end
    if event == "PLAYER_LOGOUT" then
        local brain = BrainOfCat.PolicyBrain
        if type(brain) == "table"
            and type(brain.CloseRuntimeSession) == "function" then
            brain.CloseRuntimeSession("player_logout")
        end
        RestoreTelemetryCVars()
    end
end)

local function PrintMessage(text)
    DEFAULT_CHAT_FRAME:AddMessage("|cff6bc7e0BrainOfCat Logger：|r" .. text)
end

logger.PrintMessage = PrintMessage

local function RememberAndEnableTelemetryCVars()
    previousTelemetryCVars = {}
    if type(GetCVar) ~= "function" or type(SetCVar) ~= "function" then
        return
    end
    local cvarIndex = 1
    local cvarTotal = table.getn(nampowerTelemetryCVars)
    while cvarIndex <= cvarTotal do
        local cvarName = nampowerTelemetryCVars[cvarIndex]
        local readSucceeded, previousValue = pcall(GetCVar, cvarName)
        local writeSucceeded = pcall(SetCVar, cvarName, "1")
        if readSucceeded and writeSucceeded then
            previousTelemetryCVars[cvarName] = previousValue
        end
        cvarIndex = cvarIndex + 1
    end
end

RestoreTelemetryCVars = function()
    if type(SetCVar) ~= "function" then
        previousTelemetryCVars = {}
        return
    end
    for cvarName, previousValue in pairs(previousTelemetryCVars) do
        if previousValue ~= nil then
            pcall(SetCVar, cvarName, previousValue)
        end
    end
    previousTelemetryCVars = {}
end

local function RegisterEventList(eventNames)
    local eventIndex = 1
    local eventTotal = table.getn(eventNames)
    while eventIndex <= eventTotal do
        local eventName = eventNames[eventIndex]
        local succeeded = pcall(eventFrame.RegisterEvent, eventFrame, eventName)
        if succeeded then
            table.insert(logger.registeredEvents, eventName)
        end
        eventIndex = eventIndex + 1
    end
end

local function LoggerHasRegisteredEvents(eventNames)
    local requiredIndex = 1
    local requiredTotal = table.getn(eventNames)
    while requiredIndex <= requiredTotal do
        local requiredName = eventNames[requiredIndex]
        local found = false
        local registeredIndex = 1
        local registeredTotal = table.getn(logger.registeredEvents)
        while registeredIndex <= registeredTotal do
            if logger.registeredEvents[registeredIndex] == requiredName then
                found = true
                break
            end
            registeredIndex = registeredIndex + 1
        end
        if not found then
            return false
        end
        requiredIndex = requiredIndex + 1
    end
    return true
end

local function VersionAtLeast(major, minor, patch, requiredMajor, requiredMinor, requiredPatch)
    if type(major) ~= "number" or type(minor) ~= "number" or type(patch) ~= "number" then
        return false
    end
    if major ~= requiredMajor then
        return major > requiredMajor
    end
    if minor ~= requiredMinor then
        return minor > requiredMinor
    end
    return patch >= requiredPatch
end

-- Always-on Shadow telemetry is deliberately separate from the calibration
-- logger. It registers only the own-player cast/outcome events plus the
-- login/logout lifecycle and never writes the 15000-row calibration ring. An
-- explicit Shadow export session relies on registration for Nampower 4.5+;
-- older typed-event versions temporarily enable only the real AutoAttack/Go
-- compatibility CVars and restore them at session end. Damage and miss events
-- have no dedicated CVars. When the full logger is enabled its handler is the
-- sole PolicyBrain event source, so the same game event cannot be counted twice.
local shadowOutcomeFrame = CreateFrame("Frame")
local shadowTypedEvents = {
    "UNIT_CASTEVENT",
    "SPELL_CAST_EVENT",
    "SPELL_QUEUE_EVENT",
    "SPELL_START_SELF",
    "SPELL_GO_SELF",
    "SPELL_FAILED_SELF",
    "SPELL_DAMAGE_EVENT_SELF",
    "SPELL_MISS_SELF",
    "AUTO_ATTACK_SELF",
}
local shadowRequiredCVars = {
    "NP_EnableAutoAttackEvents",
    "NP_EnableSpellGoEvents",
}
local shadowOutcomeSessionCVars = {
    "NP_EnableAutoAttackEvents",
    "NP_EnableSpellGoEvents",
}
local shadowOutcomePreviousCVars = {}
local shadowRegisteredEvents = {}
local shadowPlayerLoginSeen = false

local function RegisterShadowEvent(eventName)
    if shadowRegisteredEvents[eventName] == true then
        return true
    end
    local succeeded = pcall(
        shadowOutcomeFrame.RegisterEvent,
        shadowOutcomeFrame,
        eventName
    )
    if succeeded then
        shadowRegisteredEvents[eventName] = true
    end
    return succeeded
end

local function ProbeShadowNampower()
    if type(GetNampowerVersion) ~= "function" then
        return false, nil, "nampower_unavailable"
    end
    local succeeded, major, minor, patch = pcall(GetNampowerVersion)
    if not succeeded then
        return false, nil, "nampower_version_unreadable"
    end
    local version = tostring(major) .. "." .. tostring(minor) .. "." .. tostring(patch)
    if not VersionAtLeast(major, minor, patch, 2, 39, 0) then
        return false, version, "nampower_typed_version_unsupported"
    end
    return true, version, nil,
        VersionAtLeast(major, minor, patch, 4, 5, 0)
end

local function RegisterShadowTypedEvents()
    local supported = ProbeShadowNampower()
    if not supported then
        return
    end
    local eventIndex = 1
    local eventTotal = table.getn(shadowTypedEvents)
    while eventIndex <= eventTotal do
        RegisterShadowEvent(shadowTypedEvents[eventIndex])
        eventIndex = eventIndex + 1
    end
end

local function RefreshShadowTelemetryStatus()
    local supported, version, reason, registrationEnablesEvents =
        ProbeShadowNampower()
    local missingEvents = {}
    local missingCVars = {}
    if supported then
        RegisterShadowTypedEvents()
        local eventIndex = 1
        local eventTotal = table.getn(shadowTypedEvents)
        while eventIndex <= eventTotal do
            local eventName = shadowTypedEvents[eventIndex]
            if shadowRegisteredEvents[eventName] ~= true then
                table.insert(missingEvents, eventName)
            end
            eventIndex = eventIndex + 1
        end

        if not registrationEnablesEvents and type(GetCVar) ~= "function" then
            reason = "cvar_api_unavailable"
        elseif not registrationEnablesEvents then
            local cvarIndex = 1
            local cvarTotal = table.getn(shadowRequiredCVars)
            while cvarIndex <= cvarTotal do
                local cvarName = shadowRequiredCVars[cvarIndex]
                local readSucceeded, value = pcall(GetCVar, cvarName)
                if not readSucceeded or tonumber(value) ~= 1 then
                    table.insert(missingCVars, cvarName)
                end
                cvarIndex = cvarIndex + 1
            end
        end
    end

    if not shadowPlayerLoginSeen and not reason then
        reason = "awaiting_player_login"
    elseif table.getn(missingEvents) > 0 then
        reason = "typed_event_registration_failed"
    elseif table.getn(missingCVars) > 0 and not reason then
        reason = "typed_event_cvars_disabled"
    end
    local available = supported and shadowPlayerLoginSeen
        and table.getn(missingEvents) == 0
        and table.getn(missingCVars) == 0
        and reason == nil

    logger.shadowTelemetryAvailable = available == true
    logger.shadowTypedRegistrationSupported = supported
        and table.getn(missingEvents) == 0
    logger.shadowTelemetryReason = available and "available" or reason
    logger.shadowTelemetryNampowerVersion = version
    logger.shadowTelemetryRegisteredEventCount = 0
    logger.shadowOutcomeSessionManagedCVarCount =
        registrationEnablesEvents and 0
        or table.getn(shadowOutcomeSessionCVars)
    for _ in pairs(shadowRegisteredEvents) do
        logger.shadowTelemetryRegisteredEventCount =
            logger.shadowTelemetryRegisteredEventCount + 1
    end

    local brain = BrainOfCat.PolicyBrain
    if type(brain) == "table"
        and type(brain.SetShadowTelemetryStatus) == "function" then
        brain.SetShadowTelemetryStatus(
            available,
            logger.shadowTelemetryReason,
            {
                nampowerVersion = version,
                registeredEventCount = logger.shadowTelemetryRegisteredEventCount,
                missingCVars = missingCVars,
            }
        )
    end
end

local function RestoreShadowOutcomeCVarValues(values)
    local restored = true
    local needsRestore = false
    for _, previousValue in pairs(values or {}) do
        if previousValue ~= nil then
            needsRestore = true
            break
        end
    end
    if not needsRestore then
        return true
    end
    if type(SetCVar) ~= "function" then
        return false
    end
    for cvarName, previousValue in pairs(values or {}) do
        if previousValue ~= nil then
            local succeeded = pcall(SetCVar, cvarName, previousValue)
            if not succeeded then
                restored = false
            end
        end
    end
    return restored
end

function logger.BeginShadowOutcomeSession()
    -- The exporter invokes this from PLAYER_LOGIN. Set the lifecycle marker
    -- here as well so readiness does not depend on frame dispatch order.
    shadowPlayerLoginSeen = true
    if logger.shadowOutcomeSessionActive == true then
        RegisterShadowTypedEvents()
        RefreshShadowTelemetryStatus()
        if logger.shadowTelemetryAvailable == true then
            return true, nil
        end
        return false, logger.shadowTelemetryReason
    end

    local supported, _, supportReason, registrationEnablesEvents =
        ProbeShadowNampower()
    if not supported then
        RefreshShadowTelemetryStatus()
        return false, supportReason
    end
    if not registrationEnablesEvents
        and (type(GetCVar) ~= "function" or type(SetCVar) ~= "function") then
        RefreshShadowTelemetryStatus()
        return false, "cvar_api_unavailable"
    end

    RegisterShadowTypedEvents()
    local remembered = {}
    local cvarIndex = 1
    local cvarTotal = registrationEnablesEvents and 0
        or table.getn(shadowOutcomeSessionCVars)
    while cvarIndex <= cvarTotal do
        local cvarName = shadowOutcomeSessionCVars[cvarIndex]
        local readSucceeded, previousValue = pcall(GetCVar, cvarName)
        if not readSucceeded then
            RestoreShadowOutcomeCVarValues(remembered)
            RefreshShadowTelemetryStatus()
            return false, "shadow_outcome_cvar_read_failed:" .. cvarName
        end
        remembered[cvarName] = previousValue
        local writeSucceeded = pcall(SetCVar, cvarName, "1")
        if not writeSucceeded then
            RestoreShadowOutcomeCVarValues(remembered)
            RefreshShadowTelemetryStatus()
            return false, "shadow_outcome_cvar_write_failed:" .. cvarName
        end
        cvarIndex = cvarIndex + 1
    end

    shadowOutcomePreviousCVars = remembered
    logger.shadowOutcomeSessionActive = true
    logger.shadowOutcomeSessionReason = "active"
    RefreshShadowTelemetryStatus()
    if logger.shadowTelemetryAvailable ~= true then
        local unavailableReason = logger.shadowTelemetryReason
            or "shadow_telemetry_unavailable"
        RestoreShadowOutcomeCVarValues(shadowOutcomePreviousCVars)
        shadowOutcomePreviousCVars = {}
        logger.shadowOutcomeSessionActive = false
        logger.shadowOutcomeSessionReason = unavailableReason
        RefreshShadowTelemetryStatus()
        return false, unavailableReason
    end
    return true, nil
end

function logger.EndShadowOutcomeSession(reason)
    if logger.shadowOutcomeSessionActive ~= true then
        RefreshShadowTelemetryStatus()
        return true, nil
    end
    local restored = RestoreShadowOutcomeCVarValues(
        shadowOutcomePreviousCVars
    )
    shadowOutcomePreviousCVars = {}
    logger.shadowOutcomeSessionActive = false
    logger.shadowOutcomeSessionReason = reason or "ended"
    RefreshShadowTelemetryStatus()
    if not restored then
        return false, "shadow_outcome_cvar_restore_failed"
    end
    return true, nil
end

local function CaptureShadowOutcomeState()
    local state = {}
    local powerType = UnitPowerType("player") or 0
    local power = UnitMana("player") or 0
    local _, playerGUID = UnitExists("player")
    local targetExists, targetGUID = UnitExists("target")
    state.powerType = powerType
    if powerType == 1 then
        state.rage = power
    end
    state.playerGUID = playerGUID
    state.targetGUID = targetGUID
    if targetExists then
        state.targetHealth = UnitHealth("target") or 0
    end
    return state
end

local function CaptureShadowTypedEvent(eventName, first, second, third, fourth, fifth, sixth, seventh, eighth, ninth)
    local record = {
        time = GetTime(),
        event = eventName,
        telemetrySource = "always_on_typed",
        state = CaptureShadowOutcomeState(),
    }
    AddTypedFields(
        record,
        eventName,
        first,
        second,
        third,
        fourth,
        fifth,
        sixth,
        seventh,
        eighth,
        ninth
    )
    local brain = BrainOfCat.PolicyBrain
    if type(brain) == "table"
        and type(brain.ObserveCalibrationRecord) == "function" then
        brain.ObserveCalibrationRecord(record)
    end
    local checkpoint = BrainOfCat.ShadowCheckpoint
    if type(checkpoint) == "table"
        and type(checkpoint.OnObservedEvent) == "function" then
        checkpoint.OnObservedEvent(record)
    end
end

shadowOutcomeFrame:SetScript("OnEvent", function()
    if event == "PLAYER_LOGIN" then
        shadowPlayerLoginSeen = true
        RefreshShadowTelemetryStatus()
    elseif event == "PLAYER_LOGOUT" then
        if not logger.enabled then
            local brain = BrainOfCat.PolicyBrain
            if type(brain) == "table"
                and type(brain.CloseRuntimeSession) == "function" then
                brain.CloseRuntimeSession("player_logout")
            end
        end
    elseif not logger.enabled and logger.shadowTypedRegistrationSupported then
        CaptureShadowTypedEvent(
            event,
            arg1,
            arg2,
            arg3,
            arg4,
            arg5,
            arg6,
            arg7,
            arg8,
            arg9
        )
    end
end)

RegisterShadowEvent("PLAYER_LOGIN")
RegisterShadowEvent("PLAYER_LOGOUT")
RegisterShadowTypedEvents()
RefreshShadowTelemetryStatus()

function logger.GetTelemetryStatus()
    local cvars = {}
    if type(GetCVar) == "function" then
        local cvarIndex = 1
        local cvarTotal = table.getn(nampowerTelemetryCVars)
        while cvarIndex <= cvarTotal do
            local cvarName = nampowerTelemetryCVars[cvarIndex]
            local succeeded, value = pcall(GetCVar, cvarName)
            if succeeded then
                cvars[cvarName] = value
            end
            cvarIndex = cvarIndex + 1
        end
    end
    return {
        nampowerDetected = logger.nampowerDetected,
        nampowerVersion = logger.nampowerVersion,
        typedCalibrationSupported = logger.typedCalibrationSupported,
        typedOutcomeEventsRegistered =
            logger.typedOutcomeEventsRegistered == true,
        shadowTelemetryAvailable = logger.shadowTelemetryAvailable == true,
        shadowTypedRegistrationSupported =
            logger.shadowTypedRegistrationSupported == true,
        shadowTelemetryReason = logger.shadowTelemetryReason,
        shadowTelemetryNampowerVersion = logger.shadowTelemetryNampowerVersion,
        shadowTelemetryRegisteredEventCount =
            logger.shadowTelemetryRegisteredEventCount or 0,
        shadowOutcomeSessionActive =
            logger.shadowOutcomeSessionActive == true,
        shadowOutcomeSessionReason = logger.shadowOutcomeSessionReason,
        shadowOutcomeSessionManagedCVarCount =
            logger.shadowOutcomeSessionManagedCVarCount or 0,
        cvars = cvars,
        registeredEventCount = table.getn(logger.registeredEvents),
    }
end

function logger.Start()
    if logger.enabled then
        PrintMessage("已经开启。")
        return true
    end

    logger.nampowerDetected = type(GetNampowerVersion) == "function"
    logger.nampowerVersion = nil
    logger.typedCalibrationSupported = false
    logger.typedOutcomeEventsRegistered = false
    local typedVersionSupported = false
    if logger.nampowerDetected then
        local succeeded, major, minor, patch = pcall(GetNampowerVersion)
        if succeeded then
            logger.nampowerVersion = tostring(major) .. "." .. tostring(minor) .. "." .. tostring(patch)
            typedVersionSupported = VersionAtLeast(major, minor, patch, 2, 39, 0)
        end
        RememberAndEnableTelemetryCVars()
    end

    logger.registeredEvents = {}
    RegisterEventList(coreEvents)
    if logger.nampowerDetected then
        RegisterEventList(nampowerEvents)
    end
    logger.typedOutcomeEventsRegistered = typedVersionSupported
        and LoggerHasRegisteredEvents(shadowTypedEvents)
    logger.typedCalibrationSupported = typedVersionSupported
    if not logger.typedCalibrationSupported then
        RegisterEventList(fallbackEvents)
    end
    logger.enabled = true
    RefreshShadowTelemetryStatus()
    logger.RecordStaticProfile("logger_start")

    local sourceText
    if logger.typedCalibrationSupported then
        sourceText = "Nampower=" .. tostring(logger.nampowerVersion) .. "，typed 链可用"
    elseif logger.nampowerDetected then
        sourceText = "Nampower=" .. tostring(logger.nampowerVersion or "版本未知")
            .. "；typed 标定要求 >=2.39，已启用降级链"
    else
        sourceText = "未检测到 Nampower；只能记录降级事件链"
    end
    PrintMessage(
        "已开启；已记录角色静态快照；注册 "
            .. tostring(table.getn(logger.registeredEvents)) .. " 个事件，" .. sourceText .. "。"
    )
    return true
end

function logger.Stop()
    local tasks = BrainOfCat.CalibrationTasks
    if type(tasks) == "table" and type(tasks.IsActive) == "function" and tasks.IsActive() then
        PrintMessage("标定任务仍在运行；请先 /boccal abort，再停止 Logger。")
        return false
    end
    logger.enabled = false
    local eventIndex = 1
    local eventTotal = table.getn(logger.registeredEvents)
    while eventIndex <= eventTotal do
        eventFrame:UnregisterEvent(logger.registeredEvents[eventIndex])
        eventIndex = eventIndex + 1
    end
    logger.registeredEvents = {}
    logger.typedCalibrationSupported = false
    logger.typedOutcomeEventsRegistered = false
    RestoreTelemetryCVars()
    RefreshShadowTelemetryStatus()
    PrintMessage("已关闭并注销全部校准事件。")
    return true
end

function logger.Clear()
    local tasks = BrainOfCat.CalibrationTasks
    if type(tasks) == "table" and type(tasks.IsActive) == "function" and tasks.IsActive() then
        PrintMessage("标定任务仍在运行；请先 /boccal abort，再清空日志。")
        return false
    end
    local calibration = EnsureCalibrationDatabase()
    calibration.entries = {}
    calibration.count = 0
    calibration.nextIndex = 1
    calibration.nextSequence = 1
    calibration.droppedRecords = 0
    logger.storageWarningShown = false
    PrintMessage("已清空校准日志。")
    return true
end

function logger.Status()
    local calibration = EnsureCalibrationDatabase()
    local stateText = logger.enabled and "开启" or "关闭"
    local nampowerText = logger.nampowerDetected
        and tostring(logger.nampowerVersion or "已检测")
        or "未检测"
    PrintMessage(
        "状态=" .. stateText
        .. "，已保存 " .. tostring(calibration.count) .. " / " .. tostring(logger.MaxEntries)
        .. " 条，Nampower=" .. nampowerText
        .. "，typed=" .. tostring(logger.typedCalibrationSupported)
        .. "，typed outcome="
        .. tostring(logger.typedOutcomeEventsRegistered == true)
        .. "，任务外丢弃=" .. tostring(calibration.droppedRecords)
        .. "，已注册事件=" .. tostring(table.getn(logger.registeredEvents)) .. "。"
        .. " ShadowTelemetry="
        .. tostring(logger.shadowTelemetryAvailable == true)
        .. "(" .. tostring(logger.shadowTelemetryReason or "unknown") .. ")。"
    )
end

local function NormalizeCommand(message)
    local command = string.lower(message or "")
    while string.sub(command, 1, 1) == " " do
        command = string.sub(command, 2)
    end
    while string.len(command) > 0 and string.sub(command, string.len(command), string.len(command)) == " " do
        command = string.sub(command, 1, string.len(command) - 1)
    end
    return command
end

SLASH_BRAINOFCATCALIBRATIONLOGGER1 = "/boclog"
SlashCmdList["BRAINOFCATCALIBRATIONLOGGER"] = function(message)
    local command = NormalizeCommand(message)
    if command == "start" then
        logger.Start()
    elseif command == "stop" then
        logger.Stop()
    elseif command == "status" then
        logger.Status()
    elseif command == "clear" then
        logger.Clear()
    else
        PrintMessage("用法：/boclog start | stop | status | clear")
    end
end

-- Capture the complete client talent-position table once per login and write
-- it immediately through Nampower. SavedVariables are only flushed on the next
-- reload/logout, which would otherwise turn this one static observation into a
-- two-reload manual step. PLAYER_LOGIN is used because all addon files,
-- including TimerCalibrationDebug.JsonEncode, have loaded by then.
local staticProfileExportFrame = CreateFrame(
    "Frame",
    "BrainOfCatStaticProfileExportFrame"
)
staticProfileExportFrame:RegisterEvent("PLAYER_LOGIN")
staticProfileExportFrame:SetScript("OnEvent", function()
    staticProfileExportFrame:UnregisterEvent("PLAYER_LOGIN")
    local succeeded, exportError = logger.ExportStaticProfile(
        "automatic_player_login"
    )
    if not succeeded then
        PrintMessage("静态角色快照即时写入失败=" .. tostring(exportError))
    else
        PrintMessage("静态角色快照已即时写入；无需再次 /reload。")
    end
end)
