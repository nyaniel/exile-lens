-- Generate a deterministic planner ID lookup from the exact engine we ship.
local json = dofile("../runtime/lua/dkjson.lua")
local tree = dofile("TreeData/1_0/tree.lua")
local rows = {}
local function add(...)
    rows[#rows + 1] = json.encode({...})
end
for _, class in pairs(tree.classes) do
    for _, asc in pairs(class.ascendancies) do
        if asc.internalId and asc.name then
            add("class", asc.internalId, class.integerId, class.name, asc.name)
        end
    end
end
for _, node in pairs(tree.nodes) do
    if node.stringId and node.skill then
        add("node", node.stringId, node.skill, node.isAttribute or false, node.ascendancyName ~= nil)
    end
end
for key, gem in pairs(dofile("Data/Gems.lua")) do
    if gem.gameId and gem.name then
        add("gem", gem.gameId, key, gem.name, gem.naturalMaxLevel or 20)
    end
end
for _, quest in ipairs(dofile("Data/QuestRewards.lua")) do
    if quest.useConfig ~= false and quest.Stat then
        add("quest", "quest"..quest.Description..quest.Area..quest.Info, quest.Act, quest.AreaLevel)
    end
end
table.sort(rows)
print("["..table.concat(rows, ",\n").."]")
