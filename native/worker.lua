-- SPDX-License-Identifier: GPL-3.0-only
-- One export per process. Use the same calculator and slot predicates as
-- ItemsTab:AddItemTooltip. Never change the equipped items between requests.
package.path = "./?.lua;../runtime/lua/?.lua;../runtime/lua/?/init.lua"
package.cpath = ""
package.loadlib = nil
package.preload.ffi = function() error("disabled") end
os.execute, os.remove, os.rename, io.popen = nil, nil, nil, nil
arg = { [0] = "HeadlessWrapper.lua" }
print = function() end
-- The SimpleGraphic launcher's #@ header isn't Lua source.
function dofile(path)
    local f = assert(io.open(path, "rb"))
    local src = f:read("*a")
    f:close()
    return assert(loadstring(src:gsub("^#[^\n]*", ""), "@" .. path))()
end
local read = io.read
io.read = function() end -- Do not prompt for Enter on a startup error.
dofile("HeadlessWrapper.lua")
io.read = read
assert(build and not launch.promptMsg and latestTreeVersion == "1_0")
local json = require("dkjson")
local craftPlan = dofile("../craft.lua")
local function reply(value)
    io.stdout:write(json.encode(value), "\n")
    io.stdout:flush()
end

local stats = {
    "FullDPS", "CombinedDPS", "TotalDPS", "AverageHit", "TotalEHP", "Life",
    "Mana", "EnergyShield", "Armour", "Evasion", "BlockChance", "MovementSpeedMod",
    "SpiritUnreserved", "Spirit", "ManaUnreserved", "Str", "Dex", "Int",
    "ReqStr", "ReqDex", "ReqInt", "PhysicalMaximumHitTaken"
}
for _, element in ipairs({"Fire", "Cold", "Lightning", "Chaos"}) do
    for _, key in ipairs({element.."Resist", element.."ResistTotal",
            "Missing"..element.."Resist", element.."MaximumHitTaken"}) do
        table.insert(stats, key)
    end
end
local function snapshot(output)
    local values = { ChaosInoculation = output.ChaosInoculation or false }
    for _, stat in ipairs(stats) do
        local v = output[stat]
        if type(v) == "number" and math.abs(v) < math.huge then values[stat] = v end
    end
    if output.Minion then
        values.MinionDPS = output.Minion.CombinedDPS or output.Minion.TotalDPS
    end
    return values
end

local function skippedMod(item)
    for _, field in ipairs({"implicitModLines", "explicitModLines", "runeModLines", "enchantModLines"}) do
        for _, line in ipairs(item[field] or {}) do
            if line.extra and item:CheckModLineVariant(line) then
                -- Resolve advanced-copy rolls the same way PoB does for a tooltip.
                local text = line.line
                if line.range then
                    text = itemLib.applyRange(text, line.range, line.valueScalar, line.corruptedRange)
                end
                return text and #text <= 256 and text or "a modifier"
            end
        end
    end
end

local calc, weaponSet, baseline
local function loadExport(request)
    loadBuildFromXML(request.xml, "Local export")
    runCallback("OnFrame")
    assert(not launch.promptMsg and build.targetVersion == liveTargetVersion)
    assert(build.spec.treeVersion == latestTreeVersion)
    local tab, env = build.itemsTab, build.calcsTab.mainEnv
    weaponSet = env.weaponSet or tab.activeItemSet.weaponSet
    tab:UpdateSockets()
    for slot, id in pairs(request.equipped) do
        assert(tab.slots[slot] and tab.slots[slot].selItemId == id and tab.items[id])
    end
    local base
    calc, base = build.calcsTab:GetMiscCalculator()
    baseline = snapshot(base)
    local effect = env.player.mainSkill.activeEffect
    return {
        before = baseline, skill = effect.grantedEffect.name,
        level = build.characterLevel, weaponSet = weaponSet, tree = build.spec.treeVersion,
        class = build.spec.curClassName, itemSet = tab.activeItemSetId, disabled = effect.statSet.skillFlags.disable or false
    }
end

-- Ask PoB whether the off-hand still fits under this new main hand. A
-- shadow lookup keeps the export intact even when a keystone changes the rule.
local function dropsOffhand(tab, name, item)
    if not name:match("^Weapon 1") then return false end
    local off = name:gsub("^Weapon 1", "Weapon 2")
    local current = tab.items[tab.slots[off].selItemId]
    if not current then return false end
    local view = setmetatable({items = setmetatable({[-1] = item}, {__index = tab.items})},
                              {__index = tab})
    return not tab.IsItemValidForSlot(view, current, off, {[name] = {selItemId = -1}})
end

-- PoB's slot picker allows a sceptre in either hand, including opposite
-- another sceptre. Only offer a replacement that leaves at most one.
local function doubleSceptre(tab, name, item)
    if item.type ~= "Sceptre" or not name:match("^Weapon [12]") then return false end
    local other = name:gsub("^Weapon ([12])", { ["1"]="Weapon 2", ["2"]="Weapon 1" })
    local peer = tab.slots[other]
    local equipped = peer and tab.items[peer.selItemId]
    return equipped and equipped.type == "Sceptre"
end

-- In this PoB revision CalcSetup's repItem path looks up oneHand in
-- weaponTypeInfo, which has no Sceptre entry. That loses even a legal
-- focus or shield. Let PoB calculate the equipped pair via a private view
-- of the slot instead. Keep the real build, item list and slots intact.
local function equippedMainHand(tab, name, item)
    local slot = setmetatable({selItemId = -1}, {__index = tab.slots[name]})
    local view = setmetatable({
        slots = setmetatable({[name] = slot}, {__index = tab.slots}),
        items = setmetatable({[-1] = item}, {__index = tab.items}),
        orderedSlots = {},
    }, {__index = tab})
    for i, existing in ipairs(tab.orderedSlots) do
        view.orderedSlots[i] = existing.slotName == name and slot or existing
    end
    local shadow = setmetatable({itemsTab = view}, {__index = build})
    local _, output = build.calcsTab.calcs.getMiscCalculator(shadow)
    return output
end

local function evaluate(raw, crafting)
    local tab = build.itemsTab
    local item = new("Item"):Item(raw)
    if not item.base then return { error = "unknown" } end
    -- These have a separate activation model in PoB, not a normal replacement.
    if item.type == "Charm" or item.type == "Flask" or item.base.subType == "Charm" then
        return { error = "unsupported" }
    end
    local slots, matching = {}, {}
    for name, slot in pairs(tab.slots) do
        if not slot.inactive and (not slot.weaponSet or slot.weaponSet == weaponSet)
                and (slot.weaponSet or slot.shown()) and tab:IsItemValidForSlot(item, name)
                and not doubleSceptre(tab, name, item) then
            table.insert(slots, name)
            local equipped = tab.items[slot.selItemId]
            if item.limit and (item.rarity == "UNIQUE" or item.rarity == "RELIC")
                    and equipped and equipped.name == item.name then
                table.insert(matching, name)
            end
        end
    end
    if #matching > 0 and #matching >= item.limit then slots = matching end
    if #slots == 0 then return { error = "slot" } end
    table.sort(slots)
    local swaps = {}
    local skipped = skippedMod(item)
    for _, name in ipairs(slots) do
        local current = tab.items[tab.slots[name].selItemId]
        local omitted = skipped or (current and skippedMod(current))
        -- XML can retain Unicode punctuation that Item() normalises on paste.
        local same = current and (current.raw == raw or current.raw == item.raw) or false
        local drops = dropsOffhand(tab, name, item)
        local after
        if same then
            after = baseline
        elseif item.type == "Sceptre" and name:match("^Weapon 1") and not drops then
            after = snapshot(equippedMainHand(tab, name, item))
        else
            after = snapshot(calc({repSlotName = name, repItem = item}, true))
        end
        table.insert(swaps, {
            slot = name, replacing = current and current.name or "Empty",
            after = after, dropsOffhand = drops, sameItem = same,
            partial = omitted ~= nil, skippedMod = omitted,
        })
    end
    local result = { name = item.name, requiredLevel = item.requirements.level or 0,
                     classRestriction = item.classRestriction, swaps = swaps }
    if crafting then
        local ok, plan = pcall(craftPlan, item, build.characterLevel)
        if ok then result.plan = plan end
    end
    return result
end

local ok, info = pcall(function() return loadExport(json.decode(read("*l"))) end)
if not ok then reply({ error = "build" }); return end
reply(info)
for line in io.lines() do
    local success, result = pcall(function()
        local request = json.decode(line)
        return evaluate(request.item, request.crafting)
    end)
    if not success then reply({ error = "calculation" }); return end
    reply(result)
end
