local _, ns = ...
local L = ns.L

--[[
The best enchants, armor kits and scopes per spec (Data\Enchants.lua).

  Enchants.For(class, spec, phase, allowed)
                                     groups with ids (best first, up to PER_KEY) and unranked options. The
                                     phase defaults to ns.Phase. An optional allowed(id) filters both lists.
  Enchants.Info(id)                  { id, kind = "spell"|"item", number, name, effect, where, origin } or nil,
                                     plus what the "where" sentence says: profession, skill, recipe, seller,
                                     drop, trainer, scroll; or category, detail, place for an item to apply
                                     that a quest, a boss or a vendor gives
  Enchants.Kind(info)                "Enchanting (300)"; "Quest"; "Enchant" or "Item to apply" when the
                                     sentence names neither a profession nor a source
  Enchants.Detail(info)              "Formula sold by Alynsia (Redridge Mountains), or a scroll";
                                     "Libram of Protection - Dire Maul"
  Enchants.Category(info)            the source category whose picture goes with it (Sources.Icon)
  Enchants.Where(info)               the source in a sentence, for a tooltip
  Enchants.Name(info)                the game's name for it, in its language; the data's until the game knows it
  Enchants.ShortName(info)           what sets it apart, for a small space: "Greater Stats"
  Enchants.Icon(info)                its picture, or nil
  Enchants.SlotOf(key)               the gear slot an enchant key goes with (w2h -> main, shield -> off...)
  Enchants.KeyOf(slot, id, twoHand)  the enchant key of an item worn in a slot, or nil when the game does not
                                     know the item or nothing goes on it (a wand, a relic)

An id is "s<spell id>" for an enchant, "i<item id>" for something applied
from the bags. The name, the effect and the source sentence are ForeverDB's,
in English; the window asks the game for the name in its own language, and
puts the sentence in a few words of its own. The sentence of an item to apply
that ForeverDB's data has no source for is read in QuestieDB by the generator
(_build/questie.py), with the label t.
]]

local Enchants = {}
ns.Enchants = Enchants

-- Permanent effect IDs in worn item links, from WoWSims Forever 07648faf assets/database/db.json.
local EFFECT_IDS = {
    i10546 = 663, i10548 = 664, i11645 = 1506, i11647 = 1508, i15564 = 8490,
    i18283 = 2523, i18329 = 2543, i18330 = 2544, i18331 = 2545, i19782 = 2583,
    i19784 = 2585, i19785 = 2586, i19787 = 2588, i19788 = 2589, i19789 = 2590,
    i20076 = 2605, i20077 = 2606, i20078 = 2604, i2313 = 8481, i23545 = 2721,
    i23547 = 2715, i23548 = 2717, i23549 = 2716, i252436 = 8482, i252437 = 8483,
    i252452 = 8485, i252453 = 8486, i252462 = 8489, i252463 = 8488, i252487 = 8492,
    i252488 = 8491, i273592 = 7603, i273593 = 7645, i273597 = 7656, i279258 = 8719,
    i279272 = 8720, i4265 = 8484, i4405 = 30, i4406 = 32, i4407 = 33,
    i6043 = 34, i8173 = 8487, s1213622 = 7646, s1213626 = 7647, s1219577 = 7659,
    s1219578 = 7660, s1219579 = 7661, s1219580 = 7662, s1219581 = 7663, s1219587 = 7667,
    s1220623 = 7664, s1220624 = 7665, s1248458 = 246, s1248459 = 8208, s1248460 = 8204,
    s1248497 = 904, s1248498 = 8209, s1248500 = 1887, s1248510 = 2618, s1248511 = 2563,
    s1248599 = 7656, s1248636 = 8212, s1248640 = 2563, s1248645 = 8213, s1248665 = 8214,
    s1248668 = 8215, s1248757 = 8216, s1248760 = 8721, s1248805 = 8217, s1249019 = 856,
    s1249057 = 8218, s1249058 = 8219, s1249059 = 904, s1249060 = 925, s1328948 = 8737,
    s13378 = 66, s13380 = 851, s13419 = 247, s13421 = 744, s13485 = 255,
    s13503 = 241, s13529 = 1897, s13536 = 823, s13607 = 843, s13622 = 8734,
    s13626 = 847, s13631 = 852, s13635 = 848, s13637 = 8204, s13640 = 850,
    s13644 = 254, s13648 = 852, s13659 = 851, s13661 = 856, s13663 = 857,
    s13687 = 8203, s13689 = 863, s13693 = 943, s13695 = 8205, s13700 = 866,
    s13746 = 884, s13815 = 1887, s13817 = 929, s13836 = 852, s13858 = 908,
    s13887 = 927, s13890 = 911, s13905 = 907, s13917 = 913, s13931 = 923,
    s13935 = 904, s13937 = 963, s13939 = 927, s13941 = 928, s13943 = 805,
    s13948 = 931, s20010 = 1885, s20012 = 8206, s20013 = 8207, s20015 = 1889,
    s20016 = 1890, s20017 = 1886, s20020 = 929, s20023 = 1887, s20024 = 851,
    s20025 = 1891, s20026 = 1892, s20028 = 1893, s20030 = 1896, s20031 = 1897,
    s20034 = 1900, s21931 = 2443, s22749 = 2504, s22750 = 2505, s23799 = 2563,
    s23800 = 2564, s23802 = 2566, s23803 = 2567, s23804 = 2568, s25073 = 2614,
    s25074 = 2615, s25078 = 2616, s25079 = 2617, s25080 = 2564, s25086 = 2622,
    s27837 = 2646, s7418 = 41, s7428 = 924, s7443 = 24, s7457 = 66,
    s7745 = 805, s7748 = 242, s7766 = 243, s7771 = 783, s7776 = 246,
    s7779 = 247, s7782 = 248, s7788 = 250, s7793 = 723, s7857 = 254,
}

-- Display order.
Enchants.KEYS = {
    "head", "neck", "shoulder", "back", "chest", "wrist", "hands", "legs", "feet",
    "w1h", "w2h", "shield", "held", "rng",
}

-- Enchants shown per key (the generator's ENCHANTS_PER_SLOT).
Enchants.PER_KEY = 3

local SLOT_OF = { w1h = "main", w2h = "main", shield = "off", held = "off", rng = "ranged" }
local UNKNOWN_WHERE = "where it comes from isn't known yet"

local GetInfo = (C_Item and C_Item.GetItemInfo) or GetItemInfo
local GetIcon = (C_Item and C_Item.GetItemIconByID) or GetItemIcon
local GetInstant = (C_Item and C_Item.GetItemInfoInstant) or GetItemInfoInstant

-- What is held in the off hand -> its enchant key.
local OFF_HAND = {
    INVTYPE_SHIELD = "shield", INVTYPE_HOLDABLE = "held", INVTYPE_WEAPON = "w1h", INVTYPE_WEAPONOFFHAND = "w1h",
}
local WEAPON_CLASS, WAND_SUBCLASS = 2, 19

function Enchants.SlotOf(key)
    return SLOT_OF[key] or key
end

-- The generator's rule (_build/luaout.py, _ENCHANT_GOES_ON), from what the game says of the item: armor
-- takes its slot's enchants, a weapon those of what it is. Bows, guns and crossbows take a scope; wands,
-- thrown weapons and relics take nothing.
function Enchants.KeyOf(slot, id, twoHand)
    if slot == "main" then return twoHand and "w2h" or "w1h" end
    if slot ~= "off" and slot ~= "ranged" then return slot end
    if not GetInstant then return nil end
    local _, _, _, equipLoc, _, classID, subclassID = GetInstant(id)
    if slot == "off" then return OFF_HAND[equipLoc or ""] end
    if equipLoc == "INVTYPE_RANGED" then return "rng" end
    if equipLoc == "INVTYPE_RANGEDRIGHT" and not (classID == WEAPON_CLASS and subclassID == WAND_SUBCLASS) then
        return "rng"
    end
    return nil
end

function Enchants.KeyName(key)
    local name = L["ENCH_" .. key]
    if name ~= "ENCH_" .. key then return name end
    return ns.SlotName(key)
end

---------------------------------------------------------------------------
-- The lists
---------------------------------------------------------------------------

local decoded = {}   -- [class][spec][key] = { E = ranked entries, U = unranked entries }

local function Decode(class)
    if decoded[class] then return decoded[class] end
    local perSpec = {}
    local text = ns.data and ns.data.enchants and ns.data.enchants[class] or ""
    for line in text:gmatch("[^\n]+") do
        local kind, spec, key, list = line:match("^([EU])\t(%d+)\t(%w+)\t(.*)$")
        if spec then
            spec = tonumber(spec)
            perSpec[spec] = perSpec[spec] or {}
            local entries = {}
            for token in list:gmatch("%S+") do
                -- "s20025", or "s20025:1" when it needs a raid of that phase
                local id, phase = token:match("^([si]%d+):?(%d*)$")
                if id then entries[#entries + 1] = { id = id, phase = tonumber(phase) or 0 } end
            end
            local group = perSpec[spec][key] or {}
            group[kind] = entries
            perSpec[spec][key] = group
        end
    end
    decoded[class] = perSpec
    return perSpec
end

local function Available(entries, phase, allowed, limit)
    local ids = {}
    for _, entry in ipairs(entries or {}) do
        if limit and #ids >= limit then break end
        if entry.phase <= phase and (not allowed or allowed(entry.id)) then ids[#ids + 1] = entry.id end
    end
    return ids
end

function Enchants.For(class, spec, phase, allowed)
    phase = phase or ns.Phase()
    local perKey = Decode(class)[spec] or {}
    local healer = false
    if phase <= 1 then
        for _, profile in ipairs(ns.Ladders.Specs(class)) do
            if profile.index == spec then
                healer = profile.role == "Healer"
                break
            end
        end
    end
    local list = {}
    for _, key in ipairs(Enchants.KEYS) do
        local entries = perKey[key]
        if entries then
            local ids = Available(entries.E, phase, allowed, Enchants.PER_KEY)
            local unranked = Available(entries.U, phase, allowed)
            local objective
            if healer and key == "w2h" and ids[1] == "s1248636" then
                objective = "throughput"
            elseif healer and key == "w1h" then
                for i, id in ipairs(unranked) do
                    if id == "s1248757" then
                        table.remove(unranked, i)
                        table.insert(ids, 1, id)
                        if #ids > Enchants.PER_KEY then table.remove(ids) end
                        objective = "regen"
                        break
                    end
                end
            end
            if ids[1] or unranked[1] then
                list[#list + 1] = { key = key, ids = ids, unranked = unranked, healingChoice = objective }
            end
        end
    end
    return list
end

---------------------------------------------------------------------------
-- One enchant
---------------------------------------------------------------------------

-- ForeverDB says where an enchant comes from in a sentence:
--   <Profession> <skill>: recipe <Formula|Pattern|...>: <name>[, sold by <who>][, drops in <where>]
--   <Profession> <skill>: from a trainer
-- with "; or Forever's scroll <name>" after it when a scroll does the same, or
--   where it comes from isn't known yet
-- The generator writes the sources it reads in QuestieDB (_build/questie.py) as
--   <what>: <name>            Quest: Libram of Voracity
--   <what>: <name> (<place>)  Quest: Libram of Protection (Dire Maul)
local PLACED = {
    ["Quest"] = "quest", ["Raid drop"] = "raid", ["Dungeon drop"] = "dungeon", ["Drop"] = "drop",
    ["Rare drop"] = "rare", ["Vendor"] = "vendor", ["Chest"] = "chest", ["Container"] = "container",
}

local function ReadWhere(record)
    local profession, skill, rest = record.where:match("^(%a+) (%d+): (.*)$")
    if not profession then
        local what, said = record.where:match("^(%a[%a ]*): (.+)$")
        if PLACED[what or ""] then
            local name, place = said:match("^(.+) %(([^()]+)%)$")
            record.category, record.detail, record.place = PLACED[what], name or said, place
        end
        return
    end
    record.profession, record.skill = profession, tonumber(skill)
    local alone = rest:match("^(.-); or Forever's scroll .*$")
    if alone then
        rest = alone
        record.scroll = true
    end
    rest = rest:match("^(.-); ") or rest
    if rest == "from a trainer" then
        record.trainer = true
        return
    end
    if rest == "learned with the profession" then
        record.learned = true
        return
    end
    local recipe, tail = rest:match("^recipe (%a+): (.*)$")
    if not recipe then return end
    record.recipe = recipe
    record.seller = tail:match(", sold by (.+)$")
    record.drop = tail:match(", drops in (.+)$")
    record.quest = tail:match(", from the quest (.+)$")
end

local info   -- [id] = line, split on first use

function Enchants.Info(id)
    if not info then
        info = {}
        for line in (ns.data and ns.data.enchantInfo or ""):gmatch("[^\n]+") do
            local key = line:match("^([^|]+)|")
            if key then info[key] = line end
        end
    end
    local line = info[id]
    if type(line) == "table" then return line end
    if not line then return nil end
    local _, name, effect, where, origin = line:match("^([^|]*)|([^|]*)|([^|]*)|([^|]*)|([^|]*)$")
    local kind, number = id:match("^([si])(%d+)$")
    local record = {
        id = id,
        effectId = EFFECT_IDS[id],
        kind = kind == "s" and "spell" or "item",
        number = tonumber(number),
        name = name or id,
        effect = effect or "",
        where = where or "",
        origin = origin,
    }
    ReadWhere(record)
    info[id] = record
    return record
end

function Enchants.Name(record)
    if record.kind == "spell" then
        if C_Spell and C_Spell.GetSpellName then
            local ok, name = pcall(C_Spell.GetSpellName, record.number)
            if ok and name then return name end
        end
        if GetSpellInfo then
            local ok, name = pcall(GetSpellInfo, record.number)
            if ok and type(name) == "string" then return name end
        end
    elseif GetInfo then
        local name = GetInfo(record.number)
        if name then return name end
    end
    return record.name
end

-- "Enchant Chest - Greater Stats" -> "Greater Stats"; in French the game writes "Enchantement de plastron
-- (Caractéristiques supérieures)" -> "Caractéristiques supérieures". A name built another way stays whole.
function Enchants.ShortName(record)
    local name = Enchants.Name(record)
    return name:match("^.- %- (.+)$") or name:match("%(([^()]+)%)%s*$") or name
end

function Enchants.Icon(record)
    if record.kind == "spell" then
        local get = (C_Spell and C_Spell.GetSpellTexture) or GetSpellTexture
        if get then
            local ok, icon = pcall(get, record.number)
            if ok and icon then return icon end
        end
        return nil
    end
    return GetIcon and GetIcon(record.number) or nil
end

function Enchants.Kind(record)
    if record.profession then
        return L.SRC_SKILL:format(ns.ProfessionName(record.profession), record.skill or 0)
    end
    if record.category then return ns.Sources.CategoryName(record.category) end
    return L["ENCH_" .. record.kind]
end

function Enchants.Category(record)
    return record.category or (record.profession and "crafted") or "unknown"
end

function Enchants.Detail(record)
    local text
    if record.category then
        return ns.Sources.Line({ detail = record.detail, zone = record.place, percent = "" })
    elseif record.trainer then
        text = L.ENCH_TRAINER
    elseif record.learned then
        text = L.ENCH_LEARNED
    elseif record.recipe then
        local recipe = L["RECIPE_" .. record.recipe]
        if recipe == "RECIPE_" .. record.recipe then recipe = record.recipe end
        if record.seller then
            text = L.ENCH_SOLD:format(recipe, record.seller)
        elseif record.drop then
            text = L.ENCH_DROPS:format(recipe, record.drop)
        elseif record.quest then
            text = L.ENCH_QUEST:format(recipe, record.quest)
        else
            text = L.ENCH_RECIPE:format(recipe)
        end
    elseif record.where == "" or record.where == UNKNOWN_WHERE then
        return L.SRC_unknown
    else
        return record.where   -- a sentence this file does not know: as ForeverDB wrote it
    end
    if record.scroll then text = text .. L.ENCH_OR_SCROLL end
    return text
end

-- A quest, a boss or a vendor is said as an item's source is; a profession's sentence stays ForeverDB's.
function Enchants.Where(record)
    if not record.category then return record.where end
    return L.TIP_SOURCE:format(Enchants.Kind(record) .. " - " .. Enchants.Detail(record))
end
