local _, ns = ...
local L = ns.L

--[[
What the window lists, as plain tables: the frames only draw them.

  Rows.Items(state, withAlts, list)  rows, facets. Omit withAlts to follow the browser option, list to use state.list.
      state    { class, spec, list, slot, source, zone, reputation }   slot, source, zone and reputation are nil
               for "all"; reputation "ok": what is within the player's reach, "todo": what is still to earn
      a row    { kind = "item", id, slot, bis, tie, gap, ratio, source, other, custom, reputation, why }
                   reputation   what the item asks for (Reputation.Requirement), or nil
                   gap      percent behind the best (0 or less); nil for an item added by hand
                   ratio    its score as a share of the best's (0 to 1), for the score bar; nil likewise
                   tie      true for an alternative that shares a best pick's rank
                   other    true for a weapon of the style that is not the best one (see below)
                   custom   true for an item the player added by hand (Custom.lua): no score
                   estimated  true for an alternative whose score is no full measure (flag g): it keeps its
                            place, and has no gap and no ratio, so the window shows nothing for its score
                   level    true for an item whose effect the weights cannot count (flag x): no score of its
                            own, so it has no gap, ratio or measured tie
                   placed   true for an item the data placed from a close spec's simulation (flag e): no
                            score of its own, so no gap and no ratio either
               { kind = "note", slot, text }   a line of plain text between rows
      facets   { sources = { [category] = true }, zones = { [name] = true } }: what the Source and
               Zone filters can offer for this spec, list and slot
  Rows.Enchants(state)   rows
      a row    { kind = "enchant", key, bis, enchant, reputation }
  Rows.Consumables(state)   the compatible set in use order, or the rankings of the selected categories
      state    { class, spec, list, consumableView, category, raidBuffs }   category is nil for "all"
      a row    { kind = "consumable", key, id, consumable, bis, twin, tie, gap, ratio, unranked }
                   gap, ratio  as for an item, against the best of the category
                   unranked    true for what is listed without a rank
                   twin        true for the sharp or blunt version of the row before it; of the best, it is the best too
  Rows.Grouped(rows, list)  the same rows with a { kind = "header", group, text, scored } row before each slot's
                         rows, so the window can set the slots apart
  Rows.Character(state)  cells: the best pick of every slot, in the order of the game's character sheet
      a cell   { place = "left"|"right"|"bottom", slot, rank, id, source, ties, enchant, twoHand, reputation }
                   rank      1, or 2 for the second ring and the second trinket
                   id        nil when the list has nothing for the slot
                   ties      the other items that share this pick's best rank: { id, ... }
                   enchant   the best enchant of the phase that goes on the item (Enchants.Info), or nil
                   twoHand   true for the off hand a two-hander leaves empty
               Items added by hand have no score: they stay in the list and are not on the sheet.

With the option "listAlts" off, only the best picks and the hand-added items
are listed.

Weapons: when a two-hander is the best pick, the main hand goes on with the
best one-handers and the off hand lists what goes with them, each under a note;
when a one-hander is, the main hand goes on with the best two-handers. Their
gap compares whole sets: a one-hander with the best off hand, or an off hand
with the best one-hander, against the two-hander; a two-hander against the
best main hand and off hand together.

A gap is a gap in score for that slot, not in damage or healing done.
]]

local Rows = {}
ns.Rows = Rows

local function Gap(score, reference)
    if not reference or reference <= 0 then return 0 end
    return math.floor((score - reference) / reference * 100 + 0.5)
end

local function Ratio(score, reference)
    if not reference or reference <= 0 then return 1 end
    return math.max(0, math.min(1, score / reference))
end

-- A weapon of the other style and what it is weighed against: both as scores, and both in the tenths
-- the data holds (whole numbers, to tell a tie for sure).
local function OtherScores(slots, slot, pick)
    local main, off = slots.main, slots.off
    if pick.raidEstimate or pick.raidMeasured or main.best[1].raidEstimate or main.best[1].raidMeasured then return end
    if slots.twoHand then
        local partner
        if pick.partialSet ~= nil then
            partner = pick.partner
        else
            partner = ns.Ladders.Lead(slot == "main" and off.other or main.other)
        end
        if partner and (partner.raidEstimate or partner.raidMeasured) then return end
        return pick.score + (partner and partner.score or 0), main.best[1].score,
            pick.entry.score10 + (partner and partner.entry.score10 or 0), main.best[1].entry.score10
    end
    local offBest = off.best[1]
    if offBest and (offBest.raidEstimate or offBest.raidMeasured) then return end
    return pick.score, main.best[1].score + (offBest and offBest.score or 0),
        pick.entry.score10, main.best[1].entry.score10 + (offBest and offBest.entry.score10 or 0)
end

local function OtherNote(slots, slot)
    if slot == "off" then return L.LIST_WITH_ONE_HAND end
    return slots.twoHand and L.LIST_OR_ONE_HAND or L.LIST_OR_TWO_HAND
end

-- Whether a row passes the Reputation filter.
local function PassesReputation(row, wanted)
    if not wanted then return true end
    return ns.Reputation.Reachable(row.reputation) == (wanted == "ok")
end

local function AddItem(all, facets, slot, id, row)
    local source = ns.Sources.Describe(id)
    if row.custom and not source.cost and not ns.Items.Get(id) then source = ns.Sources.Manual() end
    facets.sources[source.category] = true
    for _, other in ipairs(source.alternatives or {}) do
        facets.sources[other.category] = true
        if other.zone then facets.zones[other.zone] = true end
    end
    if source.zone then facets.zones[source.zone] = true end
    row.kind, row.id, row.slot, row.source = "item", id, slot, source
    row.reputation = ns.Reputation.Requirement(id)
    all[#all + 1] = row
end

local function FilterItems(all, facets, state)
    if not state.source and not state.zone and not state.reputation then return all, facets end
    local rows = {}
    local function Matches(source)
        return (not state.source or source.category == state.source)
            and (not state.zone or source.zone == state.zone)
    end
    for _, row in ipairs(all) do
        if row.kind == "item" and PassesReputation(row, state.reputation) then
            if not Matches(row.source) then
                for _, other in ipairs(row.source.alternatives or {}) do
                    if Matches(other) then
                        row.primarySource, row.source = row.source, other
                        break
                    end
                end
            end
            if Matches(row.source) then rows[#rows + 1] = row end
        end
    end
    return rows, facets
end

function Rows.AoeComparison(class, spec)
    local key = class .. ":" .. spec .. ":" .. ns.PlayerSide()
    local aoe = ns.data.aoe
    local phase = ns.Phase() >= 1 and aoe.phase1 and aoe.phase1[key]
    if not phase then return aoe.lists[key] end
    local overrides = ns:GetOption("seenOnly") and phase.seen
        or (ns.Ladders.ArtisanLimit() == 2 and phase.unlocked)
    if not overrides or not next(overrides) then return ns.Outfits.Aoe(class, spec, phase.lists) end
    local slots = {}
    for slot, block in pairs(phase.lists) do slots[slot] = overrides[slot] or block end
    return ns.Outfits.Aoe(class, spec, slots)
end

function Rows.AoeList(class, spec)
    return (Rows.AoeComparison(class, spec))
end

-- Each slot is ranked after applying the source-evidence preference.
function Rows.AoePicks(tested, withAlternatives)
    local goals = tested.goals or 1
    local limit = goals + (tested.standalone and 1 or 0) + (withAlternatives and ns.Alternatives() or 0)
    local seenOnly = ns:GetOption("seenOnly")
    local index, shown = 0, 0
    return function()
        while shown < limit and index < #tested do
            index = index + 1
            local sample = tested[index]
            if not seenOnly or ns.Items.Get(sample[1]).flags:find("s", 1, true) then
                shown = shown + 1
                return shown, sample, shown <= goals
            end
        end
    end
end

-- Under the outfit cards the chosen card already says which set the list wears: its pieces are plain BiS
-- picks, and the best piece without the set is an alternative like the others, listed only with them.
-- row.setPiece keeps what the tooltip explains. Without cards (pre-raid) the labels stay. False: leave the row out.
local function UnderCards(state, row, withAlternatives)
    if not state.outfitCards or not row.bisContext then return true end
    local standalone = row.bisContext == "standalone"
    if standalone and not row.bis and not withAlternatives then return false end
    if not (standalone and row.bis) then row.setPiece = row.bisContext end
    row.bisContext = nil
    return true
end

function Rows.Aoe(state)
    local all, facets = {}, { sources = {}, zones = {} }
    local slots = Rows.AoeList(state.class, state.spec) or {}
    local withAlternatives = ns:GetOption("listAlts")
    for _, slot in ipairs(ns.SLOTS) do
        local tested = slots[slot]
        if tested and (not state.slot or state.slot == slot) then
            for _, sample, best in Rows.AoePicks(tested, withAlternatives) do
                local row = {
                    bis = best, bisContext = sample.bisContext,
                    why = ns.Notes.For(sample[1], state.class, state.spec, "aoe", slot),
                    gain = sample[2], se = sample[3], weaponPartner = sample.partner,
                    weaponPriority = sample.weaponPriority, weaponBasePoints = sample.weaponBasePoints,
                    weaponBonusPoints = sample.weaponBonusPoints, weaponRotationPoints = sample.weaponRotationPoints,
                    pointStat = tested.pointStat,
                    shortGain = sample.shortGain, routeGain = sample.routeGain,
                    shortAverageGain = sample.shortAverageGain, routeAverageGain = sample.routeAverageGain,
                    cooldownSeconds = sample.cooldownSeconds,
                    shortRank = sample.shortRank, routeRank = sample.routeRank,
                    shortBaseline = sample.shortBaseline or tested.shortBaseline,
                    routeBaseline = sample.routeBaseline or tested.routeBaseline,
                    routePackDamage = sample.routePackDamage,
                    routeBaselinePackDamage = sample.routeBaselinePackDamage or tested.routeBaselinePackDamage,
                    schools = sample.shortSchools, petPct = sample.shortPetPct,
                    passiveGain = sample.shortPassiveGain, activeGain = sample.shortActiveGain,
                    useAfter = sample.shortUseAfter, routeActivated = sample.routeActivated,
                    routeUsePack = sample.routeUsePack, routeUseAfter = sample.routeUseAfter,
                    pairedItem = sample.pairedItem or tested.pairedItem, comparisonItem = tested.comparisonItem,
                    referenceWeapons = tested.referenceWeapons, activatedWeapons = sample.shortActivated,
                }
                if UnderCards(state, row, withAlternatives) then AddItem(all, facets, slot, sample[1], row) end
            end
        end
    end
    return FilterItems(all, facets, state)
end

function Rows.Gear(state)
    local all, facets = {}, { sources = {}, zones = {} }
    local gear = ns.Custom.GearList(state.class, state.spec, state.itemList)
    for _, slot in ipairs(ns.SLOTS) do
        if not state.slot or state.slot == slot then
            for index, entry in ipairs(gear.slots[slot] or {}) do
                AddItem(all, facets, slot, entry.id, { custom = true, gearIndex = index, enchantId = entry.enchant })
            end
        end
    end
    return FilterItems(all, facets, state)
end

function Rows.Items(state, withAlts, list)
    local all, facets = {}, { sources = {}, zones = {} }
    list = list or state.list
    local weave = list == "weave"
    local slots = ns.Ladders.For(state.class, state.spec, list)
    if not slots then return all, facets end
    if withAlts == nil then withAlts = ns:GetOption("listAlts") end

    local byID
    local function Add(slot, id, row)
        local pick = byID[id]
        row.suffix = pick and pick.suffix
        row.bisContext = pick and pick.bisContext
        row.raidEstimate = pick and pick.raidEstimate
        row.raidMeasured = pick and pick.raidMeasured
        row.raidTie = pick and pick.raidTie
        row.healingChoice = pick and pick.healingChoice
        row.healingPartner = pick and pick.healingPartner
        local picks = slots[slot]
        if picks.standalone then
            if id == picks.standalone.id then row.bisContext = "standalone"
            elseif id == picks.best[1].id then row.bisContext = "set" end
        end
        if not weave then row.why = ns.Notes.For(id, state.class, state.spec, list, slot) end
        if slots.priestSet and row.bisContext == "set" then
            local note = ns.Ladders.PriestBonus(slots.priestSet)
            row.why = row.why and (note .. "\n" .. row.why) or note
        end
        if row.healingChoice then
            local note = ns.Ladders.HealingNote(row.healingChoice)
            row.enchantNote = note
            if row.healingPartner then
                note = note .. "\n" .. L.HEAL_PARTNER:format(ns.Items.Name(row.healingPartner))
            end
            row.why = row.why and (note .. "\n" .. row.why) or note
        elseif pick and pick.healingEnchant == "regen" then
            row.enchantNote = L.HEAL_ONE_HAND_INSIGHT
            row.why = row.why and (row.enchantNote .. "\n" .. row.why) or row.enchantNote
        end
        if pick and pick.accessiblePartner then
            local note = L.PRE_RAID_PAIR_NOTE:format(ns.Items.Name(pick.accessiblePartner))
            row.why = row.why and (row.why .. "\n" .. note) or note
            if pick.accessibleOnly then row.choiceLabel = L.PRE_RAID_PAIR end
        end
        if pick and pick.artisanLimit then
            local note = L.REP_ARTISAN_TWO
            if pick.artisanLimit == 1 then
                local reached = ns.Reputation.Status({ factionID = 2765, standing = 6 }) == "met"
                note = reached and L.REP_ARTISAN_BUY_SEED or L.REP_ARTISAN_NEED_SEED
            end
            row.why = row.why and (note .. "\n" .. row.why) or note
        end
        if slot == "main" and pick and not row.healingChoice and ns.Ladders.HasFlag(pick.entry, "t") then
            if ns.Ladders.HasFlag(pick.entry, "H") then
                row.enchantNote = L.TWO_HAND_HEALING_ENCHANT
            elseif slots.measuredWeaponSet and pick == picks.best[1] then
                row.enchantNote = L.TWO_HAND_SPELL_POWER_ENCHANT
            end
            if row.enchantNote then
                row.why = row.why and (row.enchantNote .. "\n" .. row.why) or row.enchantNote
            end
        end
        if UnderCards(state, row, withAlts) then AddItem(all, facets, slot, id, row) end
    end

    for _, slot in ipairs(ns.SLOTS) do
        if not state.slot or state.slot == slot then
            local picks = slots[slot]
            local top = picks.best[1]
            local listed = {}
            byID = {}
            for _, pick in ipairs(ns.Ladders.DisplayPicks(picks, withAlts)) do
                listed[pick.id] = true
                byID[pick.id] = pick
                local bis = pick == top or pick == picks.best[2]
                if picks.healingBest then
                    Add(slot, pick.id, { bis = pick.healingChoice ~= nil })
                elseif picks.outfit then
                    -- Whole-outfit trials do not measure individual slot gaps.
                    Add(slot, pick.id, { bis = bis })
                elseif pick.option then
                    Add(slot, pick.id, { bis = bis, option = pick.option })
                elseif pick.raidEstimate or pick.raidMeasured then
                    Add(slot, pick.id, { bis = bis or pick.raidTie, tie = pick.raidTie })
                elseif bis then
                    if ns.Ladders.HasFlag(pick.entry, "c") then
                        Add(slot, pick.id, { bis = true, recommended = not weave or nil })
                    else
                        Add(slot, pick.id, { bis = true, gap = 0, ratio = 1 })
                    end
                elseif pick.artisanLimit then
                    Add(slot, pick.id, { bis = false })
                elseif pick.stealthPeer then
                    Add(slot, pick.id, { bis = false, tie = pick == picks.coBest, stealth = true })
                elseif ns.Ladders.HasFlag(pick.entry, "x") then
                    Add(slot, pick.id, { bis = false, level = true })
                elseif ns.Ladders.HasFlag(pick.entry, "e") then
                    Add(slot, pick.id, { bis = false, placed = true })
                elseif ns.Ladders.HasFlag(pick.entry, "g") then
                    Add(slot, pick.id, { bis = false, estimated = true })
                elseif ns.Ladders.HasFlag(pick.entry, "c") or (top and ns.Ladders.HasFlag(top.entry, "c")) then
                    Add(slot, pick.id, { bis = false })
                else
                    local reference = pick.pairedWith and picks.best[2] or top
                    Add(slot, pick.id, {
                        bis = false, tie = ns.Ladders.IsTie(picks, pick) or nil,
                        gap = not (reference.raidEstimate or reference.raidMeasured) and Gap(pick.score, reference.score) or nil,
                        ratio = not (reference.raidEstimate or reference.raidMeasured) and Ratio(pick.score, reference.score) or nil,
                    })
                end
            end
            local other = ns.Ladders.OtherPicks(picks)
            if withAlts and other[1] then
                if not picks.healingBest then all[#all + 1] = { kind = "note", slot = slot, text = OtherNote(slots, slot) } end
                for _, pick in ipairs(other) do
                    listed[pick.id] = true
                    byID[pick.id] = pick
                    if picks.healingBest then
                        Add(slot, pick.id, { bis = false, other = true })
                    elseif ns.Ladders.HasFlag(pick.entry, "x") then
                        Add(slot, pick.id, { bis = false, other = true, level = true })
                    elseif ns.Ladders.HasFlag(pick.entry, "e") then
                        Add(slot, pick.id, { bis = false, other = true, placed = true })
                    elseif ns.Ladders.HasFlag(pick.entry, "g") or pick.partialSet then
                        Add(slot, pick.id, { bis = false, other = true, estimated = true })
                    elseif slots.measuredWeaponSet or picks.outfit then
                        -- The full enchanted sets decided the style. Individual slot scores use a different baseline.
                        Add(slot, pick.id, { bis = false, other = true })
                    else
                        local score, reference, score10, reference10 = OtherScores(slots, slot, pick)
                        Add(slot, pick.id, {
                            bis = false, other = true, tie = score and score10 == reference10 or nil,
                            gap = score and Gap(score, reference), ratio = score and Ratio(score, reference),
                        })
                    end
                end
            elseif not weave and slot == "off" and slots.twoHand and not (picks.healingBest and picks.healingBest[1]) then
                all[#all + 1] = { kind = "note", slot = slot, text = L.LIST_TWO_HAND }
            end
            if withAlts and picks.accessiblePair then
                local pick = picks.accessiblePair
                byID[pick.id], listed[pick.id] = pick, true
                Add(slot, pick.id, { bis = false, other = slots.twoHand or nil })
            end
            for _, id in ipairs(ns.Custom.List(state.class, state.spec, list, slot)) do
                if not listed[id] then   -- the data may list it by now, under another phase or option
                    listed[id] = true
                    Add(slot, id, { bis = false, custom = true })
                end
            end
        end
    end

    return FilterItems(all, facets, state)
end

-- Fold namesakes only after filtering. Each version keeps its own score, source and item link.
-- Leave player-added items, explicit role options and both pieces of a recommended pair visible.
function Rows.ItemVersions(rows, expanded)
    local groups, membership, distinct = {}, {}, {}
    for _, row in ipairs(rows) do
        local item = row.kind == "item" and not row.custom and not row.option and ns.Items.Get(row.id)
        if item then
            local key = table.concat({ row.slot, item.name, row.suffix or 0, row.other and 1 or 0,
                row.weaponPartner or 0 }, "|")
            local group = groups[key]
            if not group then
                group = { key = key, first = row, ids = {}, count = 0 }
                groups[key] = group
            elseif row.bis or row.bisContext then
                group.keepAll = true
            end
            if not group.ids[row.id] or row.bis or row.bisContext then
                group.ids[row.id] = true
                group.count = group.count + 1
                membership[row] = group
                distinct[#distinct + 1] = row
            end
        else
            distinct[#distinct + 1] = row
        end
    end
    local visible = {}
    for _, row in ipairs(distinct) do
        local group = membership[row]
        if not group or group.count == 1 or group.keepAll then
            visible[#visible + 1] = row
        elseif row == group.first or expanded[group.key] then
            local version = {}
            for k, v in pairs(row) do version[k] = v end
            version.versionExpanded = expanded[group.key]
            if row == group.first then
                version.versionKey, version.versionCount = group.key, group.count
            end
            visible[#visible + 1] = version
        end
    end
    return visible
end

function Rows.Grouped(rows, list)
    local grouped, last = {}, nil
    for _, row in ipairs(rows) do
        local enchant = row.kind == "enchant"
        local consumable = row.kind == "consumable" or (row.kind == "note" and row.key ~= nil)
        local group = (enchant or consumable) and row.key or row.slot
        if group ~= last then
            last = group
            grouped[#grouped + 1] = {
                kind = "header", group = group,
                scored = not (list == "weave" or enchant or consumable or row.gearIndex or row.gain) or nil,
                text = (consumable and ns.Consumables.KeyName(group))
                    or (enchant and ns.Enchants.KeyName(group)) or ns.SlotName(group),
            }
        end
        grouped[#grouped + 1] = row
    end
    return grouped
end

---------------------------------------------------------------------------
-- The character sheet
---------------------------------------------------------------------------

-- The game's character sheet without the shirt and the tabard: place, slot, rank.
local SHEET = {
    { "left", "head" }, { "left", "neck" }, { "left", "shoulder" }, { "left", "back" }, { "left", "chest" },
    { "left", "wrist" },
    { "right", "hands" }, { "right", "waist" }, { "right", "legs" }, { "right", "feet" },
    { "right", "finger", 1 }, { "right", "finger", 2 }, { "right", "trinket", 1 }, { "right", "trinket", 2 },
    { "bottom", "main" }, { "bottom", "off" }, { "bottom", "ranged" },
}

-- The alternatives that share a best pick's rank. When two rings or two trinkets score the same,
-- the second one carries them, so they are not counted twice.
local function Ties(picks, rank)
    if picks.outfit then return {} end
    local pick, ties = picks.best[rank], {}
    local second = picks.best[2]
    if rank == 1 and second and ns.Ladders.IsTie({ best = { pick } }, second) then return ties end
    for _, alt in ipairs((picks.coBest or picks.raidPeers) and ns.Ladders.DisplayAlts(picks, true) or picks.alts) do
        if ns.Ladders.IsTie({ best = { pick } }, alt) then ties[#ties + 1] = alt.id end
    end
    return ties
end

function Rows.Character(state)
    local cells = {}
    local slots = ns.Ladders.For(state.class, state.spec, state.list)
    if not slots then return cells end
    local enchants = {}
    for _, group in ipairs(ns.Enchants.For(state.class, state.spec)) do
        enchants[group.key] = ns.Enchants.Info(group.ids[1])
    end
    for _, place in ipairs(SHEET) do
        local slot, rank = place[2], place[3] or 1
        local picks = slots[slot]
        local pick = picks.best[rank]
        local cell = { kind = "cell", place = place[1], slot = slot, rank = rank, ties = {} }
        if pick then
            cell.id, cell.suffix = pick.id, pick.suffix
            cell.raidEstimate = pick.raidEstimate
            cell.raidMeasured = pick.raidMeasured
            cell.raidTie = pick.raidTie
            cell.option = pick.option
            cell.bisContext = pick.bisContext
            if pick.option or (rank == 1 and not (picks.best[2] and picks.best[2].option)) then
                cell.tankOptions = picks.options
            end
            cell.source = ns.Sources.Describe(pick.id)
            cell.reputation = ns.Reputation.Requirement(pick.id)
            cell.ties = Ties(picks, rank)
            local key = ns.Enchants.KeyOf(slot, pick.id, ns.Ladders.HasFlag(pick.entry, "t"))
            cell.enchant = key and enchants[key] or nil
        elseif slot == "off" and slots.twoHand then
            cell.twoHand = true
        end
        cells[#cells + 1] = cell
    end
    return cells
end

local BUFF_CHOICES = {
    stone = { note = L.CONS_SET_WEAPON, L.CONS_SET_SHARP, L.CONS_SET_BLUNT },
    oil = { note = L.CONS_SET_OIL, L.CONS_HEALING_OUTPUT, L.CONS_MANA_REGEN },
    blasted = {
        note = L.CONS_SET_BLASTED, [8424] = L.CONS_SPIRIT, [8423] = L.CONS_INTELLECT, [8411] = L.CONS_STAMINA,
    },
}

local function AddBuffChoices(rows, key, choices)
    local rule = #choices > 1 and BUFF_CHOICES[choices.kind or "stone"]
    if rule then rows[#rows + 1] = { kind = "note", key = key, text = rule.note } end
    for index, id in ipairs(choices) do
        local consumable = ns.Consumables.Info(id)
        if consumable then
            rows[#rows + 1] = {
                kind = "consumable", key = key, consumable = consumable, id = id,
                choiceLabel = rule and rule[choices.kind == "blasted" and id or index] or nil,
                choiceNote = rule and rule.note or nil,
            }
        end
    end
end

function Rows.Consumables(state)
    if state.consumableView == "set" then
        local rows, defensive = {}, {}
        for _, choices in ipairs(ns.Consumables.SetFor(state.class, state.spec, state.list, nil, state.raidBuffs)) do
            AddBuffChoices(choices.kind == "defensive" and defensive or rows, "set", choices)
        end
        if defensive[1] then
            rows[#rows + 1] = { kind = "header", group = "defensive", text = L.CONS_OPTIONAL_SURVIVAL }
            for _, row in ipairs(defensive) do rows[#rows + 1] = row end
        end
        if rows[1] then table.insert(rows, 1, { kind = "note", text = L.CONS_SET_NOTE }) end
        return rows
    end
    local rows = {}
    local withAlts = ns:GetOption("listAlts")
    for _, group in ipairs(ns.Consumables.For(state.class, state.spec, state.list)) do
        if not state.category or state.category == group.key then
            local top = group.ranked[1]
            local preferred = group.preferred and ns.Consumables.Info(group.preferred)
            local chosen = {}
            if group.oils then
                AddBuffChoices(rows, group.key, group.oils)
                for _, id in ipairs(group.oils) do chosen[id] = true end
            elseif preferred then
                chosen[preferred.id] = true
                rows[#rows + 1] = {
                    kind = "consumable", key = group.key, id = preferred.id, consumable = preferred, bis = true,
                    preferred = true,
                }
            end
            local comparable = not next(chosen)
            for index, entry in ipairs(group.ranked) do
                local consumable = ns.Consumables.Info(entry.id)
                local best = comparable and (index == 1 or (index == 2 and entry.twin == true))
                local tie = comparable and not best and entry.score == top.score
                if consumable and not chosen[entry.id] and (best or tie or withAlts) then
                    rows[#rows + 1] = {
                        kind = "consumable", key = group.key, id = entry.id, consumable = consumable,
                        bis = best, twin = entry.twin, tie = tie or nil,
                        gap = comparable and Gap(entry.score, top.score) or nil,
                        ratio = comparable and Ratio(entry.score, top.score) or nil,
                    }
                end
            end
            for _, id in ipairs(group.unranked) do
                local consumable = ns.Consumables.Info(id)
                if consumable and not chosen[id] and (comparable or withAlts) then
                    rows[#rows + 1] = {
                        kind = "consumable", key = group.key, id = id, consumable = consumable, unranked = true,
                    }
                end
            end
        end
    end
    if rows[1] then table.insert(rows, 1, { kind = "note", text = L.CONS_NOTE }) end
    return rows
end

function Rows.Enchants(state)
    local rows = {}
    local withAlts = ns:GetOption("listAlts")
    local function Allowed(id)
        return PassesReputation({ reputation = ns.Reputation.EnchantRequirement(id) }, state.reputation)
    end
    local function Add(id, key, best, unranked, healingChoice)
        local enchant = ns.Enchants.Info(id)
        if enchant then
            rows[#rows + 1] = { kind = "enchant", key = key, bis = best, unranked = unranked, enchant = enchant,
                healingChoice = healingChoice or nil,
                reputation = ns.Reputation.EnchantRequirement(id) }
        end
    end
    for _, group in ipairs(ns.Enchants.For(state.class, state.spec, nil, state.reputation and Allowed)) do
        if not state.slot or ns.Enchants.SlotOf(group.key) == state.slot then
            for index, id in ipairs(group.ids) do
                if index > 1 and not withAlts then break end
                Add(id, group.key, index == 1, false, index == 1 and group.healingChoice)
            end
            for _, id in ipairs(group.unranked) do Add(id, group.key, false, true) end
        end
    end
    return rows
end
