-- Appended to the real ExpertTrace setup by _runtime_probe.
trace.Stop()
live = true
local serial, lastMemory = 0, nil
local resolve = ctrl.Resolve
function ctrl.Resolve(state, memory, permissions)
    lastMemory = memory
    return resolve(state, memory, permissions)
end
local function press(time)
    now, serial = time, serial + 1
    ctx.pressId = "receipt-" .. serial
    local row, stopped = run()
    local record = logs[table.getn(logs)]
    assert(stopped and record.decisionId == row.decisionId)
    assert(record.resolvedProposalId == row.resolvedProposalId and record.resolvedStatus == row.resolvedStatus)
    assert((record.rejectionReason or false) == row.rejectionReason)
    return row
end

-- Rejection, expiration and acceptance all survive a new pending submission.
local p1 = press(now)
assert(p1.submittedAction == "warrior.sweeping_strikes" and p1.receipt == "pending")
assert(ctrl.OnReceipt(p1.proposalId, p1.submittedAction, false, "deny_test"))
local p2 = press(now + 0.25)
assert(p2.proposalId ~= p1.proposalId and p2.receipt == "pending")
assert(p2.resolvedProposalId == p1.proposalId and p2.resolvedStatus == "rejected")
assert(p2.rejectionReason == "deny_test" and not p2.submissionRejectionReason)
local p3 = press(now + 1.5)
assert(p3.proposalId ~= p2.proposalId and p3.receipt == "pending")
assert(p3.resolvedProposalId == p2.proposalId and p3.resolvedStatus == "expired")
assert(p3.rejectionReason == "expired_or_invalidated")

ctx.meleeCountLower, ctx.meleeCountUpper = 1, 1
p.power, p.stance = 15, 2458
function Cat2.GetSpellCooldown() return 9 end
function Cat2.GetMainHandTime() return 2 end
function Cat2.GetMainHandLeft() return 2 end
local item, slot, count, start, duration, uses, equipped
local oldInventory = GetInventoryItemLink
function GetInventoryItemLink(unit, index)
    if index == 13 and equipped then return "|Hitem:" .. equipped .. ":0|h[Trinket]|h" end
    return oldInventory(unit, index)
end
function GetContainerNumSlots(bag) if bag == 0 then return 2 end return 0 end
function GetContainerItemLink(bag, index)
    if item and slot == index and count > 0 then return "|Hitem:" .. item .. ":0|h[Item]|h" end
end
function GetContainerItemInfo(bag, index)
    if index == slot then return "icon", count end
end
function GetContainerItemCooldown() return start, duration, 1 end
function GetInventoryItemCooldown() return start, duration, 1 end
local function cast(spell, id)
    arg5 = id
    emit("SPELL_CAST_EVENT", 1, spell)
    arg5 = nil
end
function UseContainerItem(bag, index)
    assert(bag == 0 and index == slot)
    uses = uses + 1
    return true
end
function UseInventoryItem(index)
    assert(index == 13)
    uses = uses + 1
    return true
end
local function first(id, action)
    item, slot, count, start, duration, uses, equipped = id, 1, 3, 0, 0, 0, nil
    if action == "trinket.13" then equipped, item = id, nil end
    emit("PLAYER_TARGET_CHANGED")
    emit("PLAYER_REGEN_DISABLED")
    emit("BAG_UPDATE")
    local row = press(now + 400)
    assert(uses == 1 and row.submittedAction == action, tostring(row.candidateAction))
    assert(row.receipt == "pending")
    return row, now
end
local function waiting(row, time)
    local nextRow = press(time)
    assert(nextRow.outcome == "PENDING" and nextRow.proposalId == row.proposalId)
    assert(not nextRow.submittedAction and not nextRow.resolvedProposalId)
end
local function accepted(row, time)
    local nextRow = press(time)
    assert(nextRow.proposalId ~= row.proposalId and nextRow.receipt == "pending")
    assert(nextRow.resolvedStatus == "accepted" and nextRow.resolvedProposalId == row.proposalId)
    assert(not nextRow.rejectionReason and nextRow.submittedAction == "warrior.slam")
    assert(not ctrl.OnReceipt(row.proposalId, row.submittedAction, true))
end

-- Receipt scenarios
-- A confirmed cooldown and duplicate client events still debit only once.
local row, t = first(12450, "item.juju_flurry")
cast(17528, 12450)
cast(16322, 13442)
waiting(row, t + 0.025)
now = t + 0.05
start, duration = now, 60
cast(16322, 12450)
cast(16322, 12450)
assert(not ctrl.OnReceipt(row.proposalId, row.submittedAction, false, "late_failure"))
accepted(row, t + 0.2)
assert(lastMemory.macroStock.juju_flurry == 2 and uses == 1)
cast(16322, 12450)

-- A prior cooldown, a future timestamp and a zero duration cannot prove
-- acceptance. A start equal to submission time can, even with no event.
row, t = first(12450, "item.juju_flurry")
start, duration = t - 0.001, 60
waiting(row, t + 0.05)
start = t + 2
waiting(row, t + 0.1)
start, duration = t, 0
waiting(row, t + 0.15)
duration = 60
accepted(row, t + 0.2)
assert(lastMemory.macroStock.juju_flurry == 1 and uses == 1)

-- Moving the stack is not a decrement. The next observed count is,
-- including when consumption triggers a player inventory epoch change.
row, t = first(12450, "item.juju_flurry")
slot = 2
emit("BAG_UPDATE")
waiting(row, t + 0.05)
count = 2
emit("BAG_UPDATE")
emit("UNIT_INVENTORY_CHANGED", "player")
accepted(row, t + 0.2)
assert(lastMemory.macroStock.juju_flurry == 0 and uses == 1)

-- No evidence through timeout. The first proposal's late, untagged
-- success cannot confirm an immediate retry. Its new cooldown can.
row, t = first(13442, "item.mighty_rage_potion")
waiting(row, t + 1.25)
local retry = press(t + 1.5)
assert(retry.resolvedStatus == "expired" and retry.resolvedProposalId == row.proposalId)
assert(retry.receipt == "pending" and uses == 2 and lastMemory.macroStock.mighty_rage_potion == 2)
cast(17528, 13442)
assert(not ctrl.OnReceipt(row.proposalId, row.submittedAction, true))
waiting(retry, t + 1.55)
start, duration = t + 1.55, 120
accepted(retry, t + 1.7)
assert(lastMemory.macroStock.mighty_rage_potion == 1)

-- Initiation alone cannot debit a stack. Check again on the next press.
row, t = first(13442, "item.mighty_rage_potion")
cast(17528)
waiting(row, t + 0.05)
count = 2
accepted(row, t + 0.2)
assert(lastMemory.macroStock.mighty_rage_potion == 0)
row, t = first(10646, "item.goblin_sapper_charge")
emit("SPELL_CAST_EVENT", 0, 13241)
start, duration = t, 300
cast(0, 10646)
emit("SPELL_CAST_EVENT", 0, 13241)
accepted(row, t + 0.2)
assert(lastMemory.macroStock.goblin_sapper_charge == 0)

-- The wrong trinket and a shared lock alone do not count as use.
row, t = first(23570, "trinket.13")
cast(28777, 23041)
start, duration = t, 20
waiting(row, t + 0.05)
cast(29602, 23570)
waiting(row, t + 0.10)
duration = 120
accepted(row, t + 0.2)
assert(lastMemory.trinketLockUntilMs == math.floor(t * 1000 + 0.5) + 20000)
row, t = first(23041, "trinket.13")
emit("SPELL_CAST_EVENT", 0, 28777)
start, duration = t, 120
accepted(row, t + 0.2)
