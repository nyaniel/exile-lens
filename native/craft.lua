-- SPDX-License-Identifier: GPL-3.0-only
-- Select illustrative, naturally spawning single-stat affixes from this PoB
-- revision. Weights indicate eligibility here, never a probability.
local groups = {
    "IncreasedLife", "MovementVelocity", "LocalPhysicalDamage", "LocalPhysicalDamagePercent",
    "LocalLightningDamage", "LocalColdDamage", "LocalFireDamage", "LocalIncreasedAttackSpeed",
    "PhysicalDamage", "LightningDamage", "ColdDamage", "FireDamage", "IncreasedAttackSpeed",
    "DamageWithBowSkills", "IncreasedWeaponElementalDamagePercent", "GlobalIncreaseProjectileSkillGemLevel",
    "GlobalIncreaseProjectileSkillGemLevelWeapon", "SpellDamage", "IncreasedCastSpeed",
    "GlobalIncreaseSpellSkillGemLevel", "GlobalIncreaseMinionSpellSkillGemLevel", "AllResistances",
    "FireResistance", "LightningResistance", "ColdResistance", "ChaosResistance",
    "EnergyShield", "LocalEnergyShield", "LocalEvasionRating", "LocalPhysicalDamageReductionRating",
    "LocalBaseArmourAndEvasionRating", "LocalBaseArmourAndEnergyShield", "LocalBaseEvasionRatingAndEnergyShield",
    "LightningDamagePercentage", "ColdDamagePercentage", "FireDamagePercentage", "IncreasedAccuracy",
    "LocalAccuracyRating", "LocalCriticalStrikeChance", "CriticalStrikeChance", "AttackCriticalStrikeChance",
    "CriticalStrikeMultiplier", "AttackCriticalStrikeMultiplier", "Strength", "Dexterity", "Intelligence",
}
local wanted = {}
for _, g in ipairs(groups) do wanted[g] = true end

-- Plain magic names identify the affixes even without the advanced headers.
-- Use a name only if it maps to a single natural mod group on this base.
local function byName(item, name, side)
    local found
    for _, mod in pairs(item.affixes) do
        if mod.affix == name and mod.type == side and mod.level <= item.itemLevel
                and item:GetModSpawnWeight(mod) > 0 then
            if found and found.group ~= mod.group then return end
            found = mod
        end
    end
    return found
end

local qualityTypes = { Bow=true, Crossbow=true, Spear=true, Warstaff=true, Dagger=true,
    ["One Hand Mace"]=true, ["Two Hand Mace"]=true, ["One Hand Sword"]=true,
    ["Two Hand Sword"]=true, ["One Hand Axe"]=true, ["Two Hand Axe"]=true,
    Helmet=true, Gloves=true, Boots=true, Shield=true, ["Body Armour"]=true }

return function(item, level)
    if item.rarity ~= "MAGIC" and item.rarity ~= "RARE" then return end
    if not item.affixes or item.type == "Jewel" or item.type == "Transcendent Limb" then return end
    local magic = item.rarity == "MAGIC"
    local out = { rarity = item.rarity, base = item.baseName, ilvl = item.itemLevel }
    local function stop(reason)
        out.reason = reason
        return out
    end
    if item.corrupted or item.sanctified or item.mirrored then return stop("locked") end
    if qualityTypes[item.type] and item.base.quality == 20 and item.quality and item.quality < 20 then
        out.quality = item.quality
    end
    if not item.itemLevel or item.itemLevel < 1 or item.itemLevel > 100 then return stop("details") end
    if item.prefixes.limit or item.suffixes.limit then return stop("special") end
    local used, tags, affixes = {}, {}, {}
    local counts = {Prefix=0, Suffix=0}
    local function take(mod, side)
        if not mod or not mod.group or mod.type ~= side or used[mod.group] then return false end
        used[mod.group] = true
        counts[side] = counts[side] + 1
        for _, tag in ipairs(mod.tags or {}) do tags[tag] = true end
        table.insert(affixes, {name=mod.affix, side=side, group=mod.group})
        return true
    end
    if item.crafted then
        for _, side in ipairs({"Prefix", "Suffix"}) do
            local list = side == "Prefix" and item.prefixes or item.suffixes
            for _, entry in ipairs(list) do
                if entry.fractured then return stop("special") end
                if entry.modId ~= "None" and not take(item.affixes[entry.modId], side) then
                    return stop("details")
                end
            end
        end
        for _, line in ipairs(item.explicitModLines) do
            if line.fractured or line.desecrated or line.custom then return stop("special") end
            if not (line.prefix or line.suffix) then return stop("details") end
        end
    elseif magic then
        for _, side in ipairs({"Prefix", "Suffix"}) do
            local name = (item["name"..side] or ""):match("^%s*(.-)%s*$")
            if name ~= "" and not take(byName(item, name, side), side) then return stop("details") end
        end
        if #affixes ~= #item.explicitModLines then return stop("details") end
    else
        return stop("details")
    end
    local cap = magic and 1 or 3
    if #affixes == 0 or counts.Prefix > cap or counts.Suffix > cap then return stop("details") end
    out.affixes, out.prefixes, out.suffixes = affixes, counts.Prefix, counts.Suffix
    out.openPrefixes, out.openSuffixes = cap - counts.Prefix, cap - counts.Suffix
    out.advanced = item.crafted or false
    -- A full magic item gains rare capacity on a Regal upgrade.
    local full = #affixes == cap * 2
    if full and not magic then return out end
    local best = {}
    for id, mod in pairs(item.affixes) do
        local group = mod.group
        if wanted[group] and not used[group] and #mod == 1 and mod.level <= item.itemLevel
                and math.floor(mod.level * 0.8) <= level and counts[mod.type]
                and (full or counts[mod.type] < cap) and item:GetModSpawnWeight(mod, tags) > 0 then
            local prev = best[group]
            if not prev or mod.level > prev.level or (mod.level == prev.level and id < prev.id) then
                best[group] = {id=id, level=mod.level, group=group, side=mod.type, name=mod.affix,
                               line=itemLib.applyRange(mod[1], 0.5)}
            end
        end
    end
    out.examples = {}
    for _, group in ipairs(groups) do
        if best[group] then table.insert(out.examples, best[group]) end
    end
    return out
end
