-- Independent control: run under stock LuaJIT on test fixtures only. Actually
-- equip the item in the normal items UI, then read the main panel outputs.
local json = require("dkjson")
local jobs = json.decode(io.read("*l"))
print = function() end
function dofile(path)
    local file = assert(io.open(path, "rb"))
    local code = file:read("*a")
    file:close()
    return assert(loadstring(code:gsub("^#[^\n]*", ""), "@" .. path))()
end
dofile("HeadlessWrapper.lua")
assert(build and not launch.promptMsg)
local results = {}
for i, job in ipairs(jobs) do
    newBuild()
    loadBuildFromXML(job.xml, "Reference")
    runCallback("OnFrame")
    if job.item then
        local tab = build.itemsTab
        local item = new("Item"):Item(job.item)
        assert(item.base)
        tab:AddItem(item, true)
        tab.slots[job.slot]:SetSelItemId(item.id)
        tab:PopulateSlots()
        build.buildFlag = true
        runCallback("OnFrame")
        runCallback("OnFrame")
        assert(tab.slots[job.slot].selItemId == item.id)
    end
    assert(not launch.promptMsg)
    local output = build.calcsTab.mainOutput
    local row = {}
    for k, v in pairs(output) do
        if type(v) == "number" and math.abs(v) < math.huge then row[k] = v end
    end
    if output.Minion then row.MinionDPS = output.Minion.CombinedDPS or output.Minion.TotalDPS end
    results[i] = row
end
io.write(json.encode(results), "\n")
