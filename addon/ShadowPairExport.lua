-- Immediate, append-only export for event-confirmed Cat2 Shadow pairs.
-- BrainOfCat's historical SavedVariables file can no longer be relied upon to
-- rotate after it grew very large. Nampower writes each small JSON envelope
-- directly to WoW/CustomData, so a confirmed action is durable without reload.
local exporter = {}

BrainOfCat.ShadowPairExport = exporter

exporter.Schema = "brainofcat_shadow_pair_export/v1"
exporter.SchemaVersion = 1
exporter.FileName = "BrainOfCatShadowPairs.jsonl"
exporter.SessionID = nil
exporter.CharacterKey = nil
exporter.Ready = false
exporter.LastError = nil
exporter.LastExportedDecisionId = nil
exporter.ExportedCount = 0
exporter.SessionActive = false
exporter.SessionEndReason = nil
exporter.LastRestoreError = nil

local function SafePart(value)
    local text = tostring(value or "unknown")
    text = string.gsub(text, "[^A-Za-z0-9_%-]", "_")
    if text == "" then
        return "unknown"
    end
    return text
end

local function WallClock()
    if type(date) == "function" then
        local succeeded, value = pcall(date, "%Y-%m-%d %H:%M:%S")
        if succeeded and type(value) == "string" then
            return value
        end
    end
    return "MISSING_WALL_CLOCK"
end

local function BuildIdentity()
    local character = type(UnitName) == "function" and UnitName("player") or nil
    local realm = type(GetRealmName) == "function" and GetRealmName() or nil
    exporter.CharacterKey = SafePart(realm) .. "/" .. SafePart(character)
    local stamp = nil
    if type(date) == "function" then
        local succeeded, value = pcall(date, "%Y%m%dT%H%M%S")
        if succeeded then
            stamp = value
        end
    end
    if not stamp and type(time) == "function" then
        local succeeded, value = pcall(time)
        if succeeded then
            stamp = tostring(value)
        end
    end
    stamp = SafePart(stamp or "unknown_time")
    local tick = math.floor((tonumber(GetTime()) or 0) * 1000)
    exporter.SessionID = "shadow-" .. stamp .. "-" .. tostring(tick)
        .. "-" .. exporter.CharacterKey
end

local function Encode(document)
    local timerDebug = BrainOfCat and BrainOfCat.TimerCalibrationDebug or nil
    if type(timerDebug) ~= "table" or type(timerDebug.JsonEncode) ~= "function" then
        return nil, "JsonEncode_missing"
    end
    local succeeded, payload = pcall(timerDebug.JsonEncode, document)
    if not succeeded then
        return nil, tostring(payload)
    end
    if type(payload) ~= "string" or payload == "" then
        return nil, "JsonEncode_empty"
    end
    return payload, nil
end

local function AppendEnvelope(kind, record, ordinal, target)
    if type(WriteCustomFile) ~= "function" then
        return false, "WriteCustomFile_missing"
    end
    local document = {
        schema = exporter.Schema,
        schemaVersion = exporter.SchemaVersion,
        kind = kind,
        exportSessionId = exporter.SessionID,
        characterKey = exporter.CharacterKey,
        exportedAt = {
            getTime = GetTime(),
            wallClock = WallClock(),
        },
        ordinal = ordinal,
        target = target,
        completed = tonumber(ordinal) ~= nil and tonumber(target) ~= nil
            and tonumber(ordinal) >= tonumber(target) or false,
        record = record,
    }
    local payload, encodeError = Encode(document)
    if not payload then
        return false, encodeError
    end
    local succeeded, writeError = pcall(
        WriteCustomFile,
        exporter.FileName,
        payload .. "\n",
        "a"
    )
    if not succeeded then
        return false, tostring(writeError)
    end
    return true, nil
end

local function BeginOutcomeSession()
    local logger = BrainOfCat and BrainOfCat.CalibrationLogger or nil
    if type(logger) ~= "table"
        or type(logger.BeginShadowOutcomeSession) ~= "function" then
        return false, "shadow_outcome_session_api_missing"
    end
    local succeeded, sessionError = logger.BeginShadowOutcomeSession()
    exporter.SessionActive = succeeded == true
    exporter.SessionEndReason = nil
    if succeeded then
        exporter.LastRestoreError = nil
    end
    return succeeded, sessionError
end

function exporter.EndSession(reason)
    if exporter.SessionActive ~= true then
        return true, nil
    end
    local logger = BrainOfCat and BrainOfCat.CalibrationLogger or nil
    local succeeded, restoreError = false,
        "shadow_outcome_session_api_missing"
    if type(logger) == "table"
        and type(logger.EndShadowOutcomeSession) == "function" then
        succeeded, restoreError = logger.EndShadowOutcomeSession(reason)
    end
    exporter.SessionActive = false
    exporter.SessionEndReason = reason or "ended"
    exporter.LastRestoreError = succeeded and nil or restoreError
    exporter.Ready = false
    return succeeded, restoreError
end

function exporter.Initialize()
    local smoke = type(BrainOfCatCharacterDB) == "table"
        and BrainOfCatCharacterDB.shadowSmokeV2 or nil
    local bridge = BrainOfCat and BrainOfCat.Cat2Bridge or nil
    local target = type(smoke) == "table" and tonumber(smoke.target) or nil
    if not target and type(bridge) == "table" then
        target = tonumber(bridge.ShadowSmokeTarget)
    end
    target = target or 60
    local count = type(smoke) == "table" and tonumber(smoke.count) or 0
    local completed = type(smoke) == "table"
        and (smoke.completed == true or count >= target)
    if completed then
        exporter.Ready = false
        exporter.LastError = nil
        exporter.SessionActive = false
        exporter.SessionEndReason = "already_completed"
        if type(bridge) == "table"
            and type(bridge.RefreshShadowSmokeProgress) == "function" then
            bridge.RefreshShadowSmokeProgress()
        end
        return true, nil
    end

    if not exporter.SessionID then
        BuildIdentity()
    end
    local sessionReady, sessionError = BeginOutcomeSession()
    local succeeded, writeError = false, sessionError
    if sessionReady then
        succeeded, writeError = AppendEnvelope(
            "session_start",
            nil,
            0,
            target
        )
    end
    if not succeeded and exporter.SessionActive then
        exporter.EndSession("initialization_failed")
    end
    exporter.Ready = succeeded == true
    exporter.LastError = succeeded and nil or writeError
    if type(smoke) == "table" then
        if succeeded then
            smoke.lastExportError = nil
            smoke.lastExportFailedAt = nil
        else
            smoke.lastExportError = tostring(writeError)
            smoke.lastExportFailedAt = GetTime()
        end
    end
    if type(bridge) == "table"
        and type(bridge.RefreshShadowSmokeProgress) == "function" then
        bridge.RefreshShadowSmokeProgress()
    end
    return succeeded, writeError
end

function exporter.Record(entry, ordinal, target)
    local sample = type(entry) == "table" and entry.shadowSample or nil
    local decisionId = type(entry) == "table" and entry.decisionId or nil
    if type(entry) ~= "table" or type(entry.state) ~= "table" or entry.state.track ~= "track_b" then
        return false, "fury_track_unverified"
    end
    if type(sample) ~= "table" or sample.status ~= "confirmed"
        or sample.materialized ~= true or sample.counted ~= true
        or type(decisionId) ~= "string" or decisionId == "" then
        return false, "record_not_counted_and_confirmed"
    end
    if exporter.SessionActive ~= true then
        return false, "shadow_outcome_session_inactive"
    end
    if not exporter.SessionID then
        BuildIdentity()
    end
    sample.exportSessionId = exporter.SessionID
    sample.exportTransport = "nampower_customdata_jsonl"
    sample.exportedAt = GetTime()
    local succeeded, writeError = AppendEnvelope(
        "shadow_pair",
        entry,
        ordinal,
        target
    )
    exporter.Ready = succeeded == true
    exporter.LastError = succeeded and nil or writeError
    if succeeded then
        exporter.LastExportedDecisionId = decisionId
        exporter.ExportedCount = exporter.ExportedCount + 1
        if tonumber(ordinal) ~= nil and tonumber(target) ~= nil
            and tonumber(ordinal) >= tonumber(target) then
            exporter.EndSession("target_reached")
        end
    else
        sample.exportedAt = nil
    end
    return succeeded, writeError
end

local loginFrame = CreateFrame("Frame", "BrainOfCatShadowPairExportFrame")
loginFrame:RegisterEvent("PLAYER_LOGIN")
loginFrame:RegisterEvent("PLAYER_LOGOUT")
loginFrame:SetScript("OnEvent", function()
    if event == "PLAYER_LOGIN" then
        loginFrame:UnregisterEvent("PLAYER_LOGIN")
        exporter.Initialize()
    elseif event == "PLAYER_LOGOUT" then
        exporter.EndSession("player_logout")
    end
end)
