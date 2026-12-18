local _, ns = ...

--[[
Reads the lists (Data\Lists.lua) and turns a slot's ladder into its best
pick(s) and their alternatives, for one faction and the current options.

A ladder is every pick of a slot, best first. What a character sees of it
depends on the filter: the faction, whether items with no known source count,
whether only items seen in Forever count, whether the PvP rewards count in the
list (each list has its own answer), the PvP rank the week's cap allows, the
content phase the list stops at, and how many alternatives a slot lists.

  Ladders.Specs(class)               { { index, name, role, style }, ... } in the order the data lists them,
                                     which is the order to show them in: the Druid's Feral (Cat), spec 4,
                                     stands before Feral (Bear), spec 2
  Ladders.For(class, spec, list)     { [slot] = { best = {...}, alts = {...}, other = {...} }, twoHand = bool }
      a pick is { id = item for this faction, score = number, entry = its ladder entry }
      other: for the two weapon slots, the weapons of the style that lost (one-handers and their
      off hands when a two-hander is best, two-handers otherwise), offered as alternatives
  Ladders.IsTie(picks, pick)         whether an alternative shares a best pick's rank
  Ladders.Lead(picks)                the first pick that can be a best pick (not a placed one, flag e, nor one
                                     whose effect the weights cannot count, flag x)
  Ladders.Unscored(entry)            whether an entry lacks a comparable score (e, x, g, b, c)

The rules are the generator's (_build/ladders.py: picks, weapon_lists,
other_weapons); the tests check both give the same picks.
]]

local Ladders = {}
ns.Ladders = Ladders

---------------------------------------------------------------------------
-- Decoding
---------------------------------------------------------------------------

-- "id:score*10:flags:twin:limit:rank:suffix", the empty fields at the end left out.
local function ParseEntry(text)
    local id, score, flags, twin, limit, rank, suffix =
        text:match("^(%d+):(%d+):?([%a%d]*):?(%d*):?([%a%d]*):?(%d*):?(%d*)$")
    if not id then return nil end
    return {
        id = tonumber(id),
        score10 = tonumber(score),
        flags = flags,
        side = flags:match("^[ah]") or "",
        phase = tonumber(flags:match("%d")) or 0,
        twin = tonumber(twin),
        limit = limit ~= "" and limit or nil,
        rank = tonumber(rank) or 0,
        suffix = tonumber(suffix),   -- the random suffix it was scored with, as Items.Ref takes it
    }
end

-- flags: s seen in Forever, n new in Forever, u no known source, U unique, t two-hander, r random bonus,
-- p a PvP reward, v a Premier piece (sold for honor, even when the data gives it no source), e placed from a
-- close spec's simulation; x situational effect beyond the stat weights; g estimated simulation score;
-- b incomplete faction-specific measurement, j situational option outside the alternatives limit, f show that option fourth,
-- k situational only in pre-raid, q its rank depends on a condition or an explicit recommendation.
-- H includes Mighty Healing Power, z uses a raid stat estimate, y an observed ordering on a raid profile.
-- A digit gives the content phase the item needs (entry.phase, 0 without one).
function Ladders.HasFlag(entry, letter)
    return entry.flags:find(letter, 1, true) ~= nil
end

-- { specs = { [index] = spec }, order = { index, ... }, lists = { [index] = { [list] = { [slot] = { entries } } } },
--   measured = { [index] = { [list] = "2026-11-21" } } }, or nil. order: the specs as the data lists them, which is
-- how they are shown. measured: the lists ranked by simulation, with the day they were measured; a list that is
-- not there is ranked on the stat weights.
function Ladders.Decode(class)
    local text = ns.data and ns.data.lists and ns.data.lists[class]
    if not text then return nil end
    local data = { class = class, specs = {}, order = {}, lists = {}, measured = {}, contexts = {}, weaponSets = {},
        rangedPairs = {}, tankDuels = {} }
    for line in text:gmatch("[^\n]+") do
        local kind, index, first, second, rest = line:match("^(%a)\t(%d+)\t([^\t]*)\t([^\t]*)\t?(.*)$")
        index = tonumber(index)
        if kind == "S" and index == ns.ActiveSpec(class, index) then
            if not data.specs[index] then data.order[#data.order + 1] = index end
            data.specs[index] = { index = index, name = first, role = second, style = rest }
        elseif kind == "G" then
            data.sets = data.sets or {}
            data.sets[index] = data.sets[index] or {}
            local groups = data.sets[index][first] or { byItem = {} }
            data.sets[index][first] = groups
            local thresholds, items = rest:match("^(%S+) (.+)$")
            local group = { thresholds = {}, bonuses = {} }
            for threshold, amount in thresholds:gmatch("(%d+):(%d+)") do
                local n = tonumber(threshold)
                group.thresholds[#group.thresholds + 1] = n
                group.bonuses[n] = tonumber(amount)
            end
            groups[#groups + 1] = group
            for id in items:gmatch("%d+") do groups.byItem[tonumber(id)] = group end
        elseif kind == "J" and first == "pve" then
            local signature, changes = rest:match("^(%S+) (.+)$")
            data.raidOutfits = data.raidOutfits or {}
            local sides = data.raidOutfits[index] or {}
            data.raidOutfits[index] = sides
            sides[second] = sides[second] or {}
            local swaps = {}
            for slot, id, gain in changes:gmatch("(%a+):(%d+):(%d+)") do
                swaps[slot] = { id = tonumber(id), gain = tonumber(gain) }
            end
            sides[second][signature] = swaps
        elseif kind == "Q" and first == "pve" then
            local reference, position, alternatives = rest:match("^(%S+) (%d+) (%S+)$")
            if reference then
                data.equivalences = data.equivalences or {}
                local sides = data.equivalences[index] or {}
                data.equivalences[index] = sides
                sides[second] = sides[second] or {}
                local byPosition = sides[second][reference] or {}
                sides[second][reference] = byPosition
                local group = {}
                for id in alternatives:gmatch("[^,]+") do group[#group + 1] = id end
                byPosition[tonumber(position)] = group
            end
        elseif kind == "O" and first == "pve" then
            local reference, winner, positions, provisional = rest:match("^(%S+) (%S+) (%S+)%s*(%S*)$")
            if reference then
                data.dpsOutfits = data.dpsOutfits or {}
                local sides = data.dpsOutfits[index] or {}
                data.dpsOutfits[index] = sides
                sides[second] = sides[second] or {}
                local ids, marked, estimates = {}, {}, {}
                for id in winner:gmatch("[^,]+") do ids[#ids + 1] = id end
                for pos in positions:gmatch("%d+") do marked[tonumber(pos) + 1] = true end
                for pos in provisional:gmatch("%d+") do estimates[tonumber(pos) + 1] = true end
                if #ids == 17 then sides[second][reference] = { key = winner, ids = ids, marked = marked, provisional = estimates } end
            end
        elseif kind == "T" and first == "pve" then
            local values = {}
            for value in rest:gmatch("%S+") do values[#values + 1] = tonumber(value) end
            if #values == 8 then
                data.tankDuels[index] = data.tankDuels[index] or {}
                data.tankDuels[index][second] = { threat = values[1], mitigation = values[2],
                    a = { values[3], values[4], values[5] }, h = { values[6], values[7], values[8] } }
            end
        elseif kind == "M" then
            data.measured[index] = data.measured[index] or {}
            data.measured[index][first] = second
        elseif kind == "W" then
            data.weaponSets[index] = data.weaponSets[index] or {}
            data.weaponSets[index][first] = data.weaponSets[index][first] or {}
            data.weaponSets[index][first][second] = true
        elseif kind == "R" then
            local pairs = {}
            for main, ranged in rest:gmatch("(%d+):(%d+)") do
                pairs[#pairs + 1] = { main = tonumber(main), ranged = tonumber(ranged) }
            end
            data.rangedPairs[index] = data.rangedPairs[index] or {}
            data.rangedPairs[index][first] = data.rangedPairs[index][first] or {}
            data.rangedPairs[index][first][second] = pairs
        elseif kind == "L" or kind == "F" then
            local context
            if kind == "F" then context, rest = rest:match("^([^\t]+)\t(.*)$") end
            local entries = {}
            for token in rest:gmatch("%S+") do
                entries[#entries + 1] = ParseEntry(token)
            end
            local target = context and data.contexts or data.lists
            target[index] = target[index] or {}
            target[index][first] = target[index][first] or {}
            if context then
                local slots = target[index][first]
                slots[second] = slots[second] or {}
                slots[second][context] = entries
                if second == "off" then
                    if context:match("^raid:[ah]:%d+$") then
                        slots[second].hasRaidWeaponContexts = true
                    elseif context ~= "situational" and context ~= "pre" and not context:match("^raid")
                        and not context:match("^healing:") then
                        slots[second].hasWeaponContexts = true
                    end
                end
            else
                target[index][first][second] = entries
            end
        end
    end
    return data
end

---------------------------------------------------------------------------
-- From a ladder to picks
---------------------------------------------------------------------------

-- The item a character of that faction wears for an entry, or nil.
local function Shown(entry, side)
    if entry.side == "" or entry.side == side then return entry.id end
    return entry.twin
end

-- filter.pvpRewards: whether the PvP rewards count, as { pve = bool, pvp = bool } or one answer for both
-- lists; they count when the filter does not say. filter.rankCap: the rank the week's cap allows, nil when
-- the list does not follow it. A list that follows it counts the Premier pieces it allows, source known or not.
-- A Classic rank reward no vendor of Forever sells (NOT_SOLD) counts only with the items of no known source.
local NOT_SOLD = 99  -- _build/ranks.py

local function Visible(entries, filter, list, extras)
    local rewards = filter.pvpRewards
    if type(rewards) == "table" then rewards = rewards[list == "weave" and "pve" or list] end
    local cap = filter.rankCap
    local visible, options, conditional, placed = {}, nil, {}, {}
    if filter.phase == 0 and extras then
        options = Visible(extras, filter, list)
        for _, pick in ipairs(options) do conditional[pick.id] = true end
    end
    for _, entry in ipairs(entries or {}) do
        local id = Shown(entry, filter.side)
        if id
            and entry.phase <= (filter.phase or 9)
            and (not cap or entry.rank <= cap)
            and (entry.rank < NOT_SOLD or filter.unsourced)
            and (filter.unsourced or not Ladders.HasFlag(entry, "u") or (cap and Ladders.HasFlag(entry, "v")))
            and (rewards ~= false or not Ladders.HasFlag(entry, "p"))
            and (not filter.seenOnly or Ladders.HasFlag(entry, "s")) then
            local pick = { id = id, score = entry.score10 / 10, entry = entry, suffix = entry.suffix,
                raidEstimate = Ladders.HasFlag(entry, "z") or nil, raidMeasured = Ladders.HasFlag(entry, "y") or nil }
            if filter.phase == 0 and (conditional[id] or Ladders.HasFlag(entry, "k")) then
                if entry.score10 > 0 and not Ladders.Unscored(entry) and not Ladders.HasFlag(entry, "q") then
                    pick.baseEntry = entry
                end
                pick.entry = setmetatable({ flags = entry.flags .. "xj" }, { __index = entry })
                placed[id] = true
            end
            visible[#visible + 1] = pick
        end
    end
    if options then
        for _, pick in ipairs(options) do
            if not placed[pick.id] then visible[#visible + 1] = pick end
        end
    end
    return visible
end

local function Context(slot, filter, companion)
    if not slot then return nil end
    local key = companion and (filter.side .. ":" .. companion) or filter.side
    if filter.phase == 0 then
        if slot["pre:" .. filter.side] then return slot["pre:" .. key] end
        if not companion and slot.pre then return slot.pre end
    elseif filter.phase == 1 then
        if slot["raid:" .. key] then return slot["raid:" .. key] end
        if not companion and slot.raid then return slot.raid end
    end
    return slot[key]
end

-- Whether an entry's score is a stand-in that keeps the ladder in order, not its own: placed from a close spec's
-- simulation (e), a situational effect (x), an incomplete simulation score (g or b), or an unscored recommendation (c).
function Ladders.Unscored(entry)
    return entry.flags:find("[exgbc]") ~= nil
end

-- A provisional raid estimate may lead its slot. It cannot supply a comparable
-- score for an armor set, a measured outfit swap or a tie.
local function HasComparableScore(entry)
    return not Ladders.Unscored(entry) and not entry.flags:find("[zy]")
end

function Ladders.RaidRank(pick, best)
    if pick.raidTie then return ns.L.RANK_BIS_RAID_TIE end
    if pick.raidMeasured then return best and ns.L.RANK_BIS or ns.L.RANK_RAID_MEASURED end
    if pick.raidEstimate then return best and ns.L.RANK_BIS_ESTIMATE or ns.L.RANK_RAID_ESTIMATE end
end

local function CanBeBest(pick)
    return not pick.artisanLimit and (pick.baseEntry ~= nil or not Ladders.Unscored(pick.entry))
end

-- The first pick that can be a best pick: one with no score of its own never is, unless the list has nothing else.
function Ladders.Lead(picks)
    local first
    for _, pick in ipairs(picks) do
        if CanBeBest(pick) then return pick end
        if not first and not pick.artisanLimit and not Ladders.HasFlag(pick.entry, "j") then first = pick end
    end
    if first and not first.entry.flags:find("[gb]") then return first end
end

-- Weighs the two weapon slots against each other. When the best two-hander
-- beats the best main hand plus the best off hand, the main hand lists
-- two-handers only and the off hand is empty (third value true). Otherwise the
-- main hand lists one-handers and the off hand leaves out the main hand's pick.
-- The fourth and fifth values are the style that lost, main hand and off hand:
-- the one-handers and the off hands that go with them, or the two-handers.
local function WeaponLists(main, off, side, measuredSets, forcedTwoHand)
    local two, one = {}, {}
    for _, pick in ipairs(main) do
        local list = Ladders.HasFlag(pick.entry, "t") and two or one
        list[#list + 1] = pick
    end
    local twoBest, oneBest = Ladders.Lead(two), Ladders.Lead(one)
    local others = {}
    if oneBest then
        for _, pick in ipairs(off) do
            if pick.entry.id ~= oneBest.entry.id then others[#others + 1] = pick end
        end
    end
    local offBest = Ladders.Lead(others)
    local measured = measuredSets and twoBest and oneBest and offBest
        and measuredSets[side .. ":" .. twoBest.id .. ":" .. oneBest.id .. ":" .. offBest.id]
    if twoBest and (forcedTwoHand or forcedTwoHand == nil and (not oneBest or measured
        or twoBest.entry.score10 >= oneBest.entry.score10 + (offBest and offBest.entry.score10 or 0))) then
        return two, {}, true, one, others, measured
    end
    if not oneBest then return main, off, false, {}, {} end
    return one, others, false, two, {}
end

local function First(picks, count)
    local first = {}
    for _, pick in ipairs(picks) do
        if Ladders.HasFlag(pick.entry, "j") then
            first[#first + 1] = pick
        elseif count > 0 then
            first[#first + 1] = pick
            count = count - 1
        end
    end
    return first
end

-- The same finite search as audited_gear._outfit. Only subsets that can pay their
-- threshold compete for a slot. The strongest eligible variant represents a set in each slot.
local armorSlots = { "head", "shoulder", "chest", "wrist", "hands", "waist", "legs", "feet" }

local function RankArmorSets(visible, groups, standalone)
    local base, choices, plans = {}, {}, {}
    for _, group in ipairs(groups) do choices[group] = {} end
    for pos, slot in ipairs(armorSlots) do
        local highest = {}
        for _, pick in ipairs(visible[slot]) do
            if CanBeBest(pick) and HasComparableScore(pick.entry) and not Ladders.HasFlag(pick.entry, "j") then
                base[pos] = base[pos] or pick
                local group = groups.byItem[pick.entry.id]
                if group and (not highest[group] or pick.entry.score10 > highest[group].entry.score10) then
                    highest[group] = pick
                end
            end
        end
        for group, pick in pairs(highest) do
            table.insert(choices[group], { pos = pos, pick = pick, diff = pick.entry.score10 - base[pos].entry.score10 })
        end
    end
    for _, group in ipairs(groups) do
        local options, bonus, pieces = {}, 0, choices[group]
        for _, count in ipairs(group.thresholds) do
            bonus = bonus + group.bonuses[count]
            local subset = {}
            local function choose(start, needed, gain)
                if needed == 0 then
                    if gain > 0 then
                        local copy = { gain = gain }
                        for i, piece in ipairs(subset) do copy[i] = piece end
                        options[#options + 1] = copy
                    end
                    return
                end
                for i = start, #pieces - needed + 1 do
                    subset[#subset + 1] = pieces[i]
                    choose(i + 1, needed - 1, gain + pieces[i].diff)
                    subset[#subset] = nil
                end
            end
            choose(1, count, bonus)
        end
        if #options > 0 then plans[#plans + 1] = options end
    end
    local bestGain, selected, assigned = 0, {}, {}
    local function search(start, gain)
        if gain > bestGain then
            bestGain = gain
            for pos = 1, #armorSlots do selected[pos] = assigned[pos] end
        end
        for i = start, #plans do
            for _, option in ipairs(plans[i]) do
                local free = true
                for _, piece in ipairs(option) do if assigned[piece.pos] then free = false; break end end
                if free then
                    for _, piece in ipairs(option) do assigned[piece.pos] = piece.pick end
                    search(i + 1, gain + option.gain)
                    for _, piece in ipairs(option) do assigned[piece.pos] = nil end
                end
            end
        end
    end
    search(1, 0)
    local counts = {}
    for pos = 1, #armorSlots do
        selected[pos] = selected[pos] or base[pos]
        local group = selected[pos] and groups.byItem[selected[pos].entry.id]
        if group then counts[group] = (counts[group] or 0) + 1 end
    end
    for pos, slot in ipairs(armorSlots) do
        local rows, comparable, indices, changed = visible[slot], {}, {}, false
        local own = selected[pos] and groups.byItem[selected[pos].entry.id]
        for i, pick in ipairs(rows) do
            if CanBeBest(pick) and HasComparableScore(pick.entry) and not Ladders.HasFlag(pick.entry, "j") then
                indices[#indices + 1] = i
                comparable[#comparable + 1] = pick
                local group = groups.byItem[pick.entry.id]
                local bonus = group and group.bonuses[(counts[group] or 0) + (group == own and 0 or 1)]
                if bonus then
                    pick.setBonus = bonus
                    local score10 = pick.entry.score10 + bonus
                    pick.entry = setmetatable({ score10 = score10 }, { __index = pick.entry })
                    pick.score = score10 / 10
                    changed = true
                end
            end
        end
        if changed then
            local order = {}
            for i, pick in ipairs(comparable) do order[pick] = i end
            table.sort(comparable, function(a, b)
                if a.entry.score10 ~= b.entry.score10 then return a.entry.score10 > b.entry.score10 end
                if a ~= b and (a == selected[pos] or b == selected[pos]) then return a == selected[pos] end
                return order[a] < order[b]
            end)
            for i, at in ipairs(indices) do rows[at] = comparable[i] end
            local winner, single = comparable[1], base[pos]
            if winner.setBonus and winner ~= single and winner.entry.score10 - winner.setBonus
                < single.entry.score10 - (single.setBonus or 0) then
                standalone[slot] = { winner = winner, single = single }
            end
        end
    end
end

-- Keep each weapon at its first appearance in the ranked pairs that pass the filters.
local function RangedPairs(visible, pairs)
    local melee, ranged = {}, {}
    for _, pick in ipairs(visible.main) do melee[pick.id] = pick end
    for _, pick in ipairs(visible.ranged) do ranged[pick.id] = pick end
    visible.main, visible.ranged = {}, {}
    local seen = {}
    local function Add(slot, pick)
        if seen[pick.id] then return end
        seen[pick.id] = true
        local picks = visible[slot]
        picks[#picks + 1] = pick
    end
    for _, pair in ipairs(pairs or {}) do
        local main, shot = melee[pair.main], ranged[pair.ranged]
        if main and shot then
            Add("main", main)
            Add("ranged", shot)
        end
    end
end

-- best, alternatives. Rings and trinkets have two best picks: the second is the
-- next one that can be worn with the first. That second pick is one of the count
-- asked for: a slot lists the best pick and at most count items after it. A placed
-- item (flag e) is never a best pick.
local function Picks(slot, visible, count, recommendations)
    local best, alts = {}, {}
    local first = Ladders.Lead(visible)
    best[1] = first
    if first and ns.PAIRED[slot] then
        for _, pick in ipairs(visible) do
            if pick ~= first and (CanBeBest(pick) or recommendations and Ladders.HasFlag(pick.entry, "c"))
                and not (first.entry.limit and pick.entry.limit == first.entry.limit) then
                best[2] = pick
                break
            end
        end
    end
    for _, pick in ipairs(best) do pick.entry = pick.baseEntry or pick.entry end
    count = count - math.max(0, #best - 1)
    local fourth
    for position, pick in ipairs(visible) do
        pick.position = position
        if Ladders.HasFlag(pick.entry, "f") then
            fourth = pick
        elseif Ladders.HasFlag(pick.entry, "j") then
            alts[#alts + 1] = pick
        elseif count > 0 and pick ~= best[1] and pick ~= best[2] then
            alts[#alts + 1] = pick
            count = count - 1
        end
    end
    if fourth then table.insert(alts, math.min(#alts + 1, 4 - #best), fourth) end
    return best, alts
end

-- Only describe a duel when both actual item IDs survive the filters and weapon style.
local function TankOptions(picks, visible, duel, side)
    local threat, mitigation
    for _, pick in ipairs(visible) do
        if pick.id == duel.threat then threat = pick end
        if pick.id == duel.mitigation then mitigation = pick end
    end
    if not threat or not mitigation or not duel[side] then return end
    threat.option = { label = ns.L.RANK_THREAT, rival = mitigation.id, delta = duel[side], sign = 1 }
    mitigation.option = { label = ns.L.RANK_MITIGATION, rival = threat.id, delta = duel[side], sign = -1 }
    if threat.entry.limit and threat.entry.limit == mitigation.entry.limit then
        threat.option.exclusive, mitigation.option.exclusive = true, true
    end
    picks.options = {}
    for _, pick in ipairs({ threat, mitigation }) do
        if pick ~= picks.best[1] and pick ~= picks.best[2] then
            picks.options[#picks.options + 1] = pick
        end
    end
end

-- Stealth can decide who opens a PvP fight. Compare the two eligible helms after set bonuses,
-- keeping their stat scores available for the outfit calculation.
local function CombatHelms(picks, visible)
    local darkmantle, warbear
    for _, pick in ipairs(visible) do
        if pick.id == 226829 then darkmantle = pick end
        if pick.id == 252485 then warbear = pick end
    end
    if not darkmantle or not warbear or darkmantle.position < warbear.position then return end
    darkmantle.stealthPeer = warbear
    if picks.best[1] == warbear then picks.coBest = darkmantle end
end

-- A measured option outside the ordinary best picks stays visible at any alternative count.
-- Keep the scored ladders intact for gear sets, ties and comparisons against the first pick.
local EMPTY = {}
function Ladders.BestPicks(picks)
    return picks.healingBest or picks.best
end

function Ladders.OtherPicks(picks)
    return picks.healingOther or picks.other
end

function Ladders.HealingLabel(choice)
    if choice == "throughput" then return ns.L.RANK_BIS_HEAL_THROUGHPUT end
    if choice == "regen" then return ns.L.RANK_BIS_HEAL_REGEN end
end

function Ladders.HealingNote(choice)
    if choice == "throughput" then return ns.L.HEAL_THROUGHPUT_NOTE end
    if choice == "regen" then return ns.L.HEAL_REGEN_NOTE end
end

function Ladders.DisplayAlts(picks, withAlts)
    if picks.raidPeers then
        if not withAlts then return picks.raidPeers end
        local out, seen = {}, {}
        for _, peer in ipairs(picks.raidPeers) do
            out[#out + 1] = peer
            seen[ns.Items.Ref(peer.id, peer.suffix)] = true
        end
        for _, pick in ipairs(picks.alts) do
            if not seen[ns.Items.Ref(pick.id, pick.suffix)] then out[#out + 1] = pick end
        end
        return out
    end
    if picks.healingAlts then return withAlts and picks.healingAlts or EMPTY end
    local pinned = picks.coBest or picks.artisanOption
    if pinned then
        if not withAlts then return { pinned } end
        if picks.alts[1] == pinned then return picks.alts end
        local out = { pinned }
        for _, pick in ipairs(picks.alts) do
            if pick ~= pinned then out[#out + 1] = pick end
        end
        return out
    end
    if not picks.options then return withAlts and picks.alts or EMPTY end
    if not withAlts then return picks.options end
    local out = {}
    for _, pick in ipairs(picks.options) do out[#out + 1] = pick end
    for _, pick in ipairs(picks.alts) do
        if not pick.option then
            -- The bear's situational trinket keeps its fourth slot when a duel adds an alternative.
            local position = #out + 1
            if Ladders.HasFlag(pick.entry, "f") then position = math.min(position, 4 - #picks.best) end
            table.insert(out, position, pick)
        end
    end
    return out
end

-- Preserve the order of the ordinary picks, inserting situational picks at their
-- positions among the displayed rows, even when this places them above a BiS pick.
-- Pieces tied with a BiS pick stay right after it.
function Ladders.DisplayPicks(picks, withAlts)
    if picks.healingBest then
        local displayed = {}
        for _, pick in ipairs(picks.healingBest) do displayed[#displayed + 1] = pick end
        for _, pick in ipairs(Ladders.DisplayAlts(picks, withAlts)) do displayed[#displayed + 1] = pick end
        return displayed
    end
    local ordinary, situational, tied, fourth = {}, {}, {}, nil
    for _, pick in ipairs(picks.best) do ordinary[#ordinary + 1] = pick end
    for _, pick in ipairs(Ladders.DisplayAlts(picks, withAlts)) do
        if pick.equivalentTo then
            tied[#tied + 1] = pick
        elseif Ladders.HasFlag(pick.entry, "f") then
            fourth = pick
        elseif Ladders.HasFlag(pick.entry, "j") then
            situational[#situational + 1] = pick
        else
            ordinary[#ordinary + 1] = pick
        end
    end
    -- A standalone BiS outside the alternative count is another displayed, ranked piece.
    -- Include it before placing situational rows so a lower-ranked option stays below it.
    local standalone = picks.standalone
    if standalone then
        local found = false
        for _, pick in ipairs(ordinary) do
            if pick == standalone then found = true; break end
        end
        if not found then ordinary[#ordinary + 1] = standalone end
    end
    local displayed = {}
    for _, pick in ipairs(ordinary) do displayed[#displayed + 1] = pick end
    for index, pick in ipairs(situational) do
        local position = index
        for _, other in ipairs(ordinary) do
            if other.position < pick.position then position = position + 1 end
        end
        table.insert(displayed, position, pick)
    end
    if fourth then table.insert(displayed, math.min(#displayed + 1, 4), fourth) end
    if #tied > 0 then
        local after = 0
        for position, pick in ipairs(displayed) do
            if pick == picks.best[#picks.best] then after = position end
        end
        for index, pick in ipairs(tied) do table.insert(displayed, after + index, pick) end
    end
    return displayed
end

function Ladders.BisLabel(context)
    if context == "set" then return ns.L.RANK_BIS_SET end
    if context == "standalone" then return ns.L.RANK_BIS_STANDALONE end
end

function Ladders.OptionNote(option)
    local delta, sign = option.delta, option.sign
    local function Signed(value)
        local text = ("%+.1f"):format(sign * value)
        if ns.locale == "frFR" then text = text:gsub("%.", ",") end
        return text
    end
    local note = ns.L.TANK_DUEL:format(ns.Items.Name(option.rival),
        Signed(delta[2]), Signed(delta[3]), Signed(delta[1]))
    return option.exclusive and (note .. " " .. ns.L.TANK_EXCLUSIVE) or note
end

local ARTISAN = "ArtisansTier"
local ARTISAN_SLOTS = { "shoulder", "hands", "legs", "feet" }

-- The Rousing Seed Pod's use spell 1293805 completes hidden quest 96411.
-- Reaching Revered or carrying the item alone does not unlock the second slot.
local function ArtisanLimit()
    local completed = C_QuestLog and C_QuestLog.IsQuestFlaggedCompleted or IsQuestFlaggedCompleted
    return completed and completed(96411) and 2 or 1
end
Ladders.ArtisanLimit = ArtisanLimit

-- Apply the measured swaps together only if the complete outfit can be worn.
local function ApplyRaidOutfit(result, visible, trials, count, standalone, artisanLimit)
    local ids = {}
    for _, slot in ipairs(ns.SLOTS) do
        local best = result[slot].best
        ids[#ids + 1] = best[1] and best[1].id or 0
        if ns.PAIRED[slot] then ids[#ids + 1] = best[2] and best[2].id or 0 end
    end
    local swaps = trials[table.concat(ids, ",")]
    if not swaps then return end
    local indices = {}
    for slot, swap in pairs(swaps) do
        local reference = result[slot].best[1]
        if not reference or not HasComparableScore(reference.entry) then return end
        for i, pick in ipairs(visible[slot]) do
            if pick.id == swap.id and CanBeBest(pick) and HasComparableScore(pick.entry) then
                indices[slot] = i
                break
            end
        end
        if not indices[slot] then return end
    end
    local crafted = 0
    for _, slot in ipairs(ARTISAN_SLOTS) do
        local pick = indices[slot] and visible[slot][indices[slot]] or result[slot].best[1]
        if pick and pick.entry.limit == ARTISAN then crafted = crafted + 1 end
    end
    if crafted > artisanLimit then return end
    for slot, i in pairs(indices) do
        local rows = visible[slot]
        local pick = table.remove(rows, i)
        local reference = result[slot].best[1]
        if reference ~= pick and swaps[slot].gain > 0 then
            standalone[slot] = { winner = pick, single = reference }
        end
        local score10 = reference.entry.score10 + swaps[slot].gain
        pick.entry = setmetatable({ score10 = score10 }, { __index = pick.entry })
        pick.score = score10 / 10
        table.insert(rows, 1, pick)
        result[slot].best, result[slot].alts = Picks(slot, rows, count)
    end
end

local function LimitArtisanPieces(result, visible, count, limit, standalone)
    local choices = {}
    for _, slot in ipairs(ARTISAN_SLOTS) do
        local best = result[slot].best[1]
        if best and best.entry.limit == ARTISAN then
            local usable = {}
            for _, pick in ipairs(visible[slot]) do
                if pick.entry.limit ~= ARTISAN then usable[#usable + 1] = pick end
            end
            local nextBest = Ladders.Lead(usable)
            choices[#choices + 1] = { slot = slot, substitute = nextBest, best = best,
                loss = nextBest and best.entry.score10 - nextBest.entry.score10 or math.huge }
        end
    end
    if #choices <= limit then return end
    -- Keep the slots with the largest loss when substituting a non-crafted piece.
    table.sort(choices, function(a, b)
        if a.loss ~= b.loss then return a.loss > b.loss end
        return a.slot < b.slot
    end)
    for i = limit + 1, #choices do
        local choice = choices[i]
        local picks = result[choice.slot]
        local rows = visible[choice.slot]
        local substitute = choice.substitute
        for _, pick in ipairs(rows) do
            if pick.entry.limit == ARTISAN then pick.artisanLimit = limit end
        end
        if substitute then
            local ordered = { substitute }
            for _, pick in ipairs(rows) do
                if pick ~= substitute then ordered[#ordered + 1] = pick end
            end
            rows = ordered
        end
        picks.best, picks.alts = Picks(choice.slot, rows, count)
        picks.artisanOption = choice.best
        if standalone[choice.slot] and standalone[choice.slot].single.entry.limit == ARTISAN then
            standalone[choice.slot] = nil
        end
    end
end

-- Native slot signatures include both ring and trinket positions, the empty
-- hand beside a staff, and the particular suffix of any random-enchantment item.
local function OutfitId(pick)
    if not pick then return "0" end
    return tostring(pick.id) .. (pick.suffix and pick.suffix ~= 0 and ("~" .. pick.suffix) or "")
end

local function OutfitSignature(result, limit)
    local ids, categories, unique = {}, {}, {}
    for _, slot in ipairs(ns.SLOTS) do
        for i = 1, ns.PAIRED[slot] and 2 or 1 do
            local pick = result[slot].best[i]
            if pick then
                if Ladders.HasFlag(pick.entry, "r") and (not pick.suffix or pick.suffix == 0) then return end
                if Ladders.HasFlag(pick.entry, "U") then
                    if unique[pick.id] then return end
                    unique[pick.id] = true
                end
                local category = pick.entry.limit
                if category then
                    categories[category] = (categories[category] or 0) + 1
                    if categories[category] > (category == ARTISAN and limit or 1) then return end
                end
            end
            ids[#ids + 1] = OutfitId(pick)
        end
    end
    return table.concat(ids, ","), ids
end

local function CopyPick(pick)
    local copy = {}
    for key, value in pairs(pick) do copy[key] = value end
    return copy
end

local function MarkMeasured(pick)
    pick.raidMeasured, pick.raidEstimate = true, nil
    pick.entry = setmetatable({ flags = pick.entry.flags:gsub("[zy]", "") .. "y" }, { __index = pick.entry })
end

-- Each substitution was measured with the other sixteen positions fixed.
-- Keep one equipped item per position while exposing all equivalent choices.
local function ApplyEquivalences(result, visible, contexts, filter, trials, limit)
    local rewards = filter.pvpRewards
    if type(rewards) == "table" then rewards = rewards.pve end
    if not trials or filter.phase ~= 1 or filter.unsourced or rewards ~= false then return end
    local signature = OutfitSignature(result, limit)
    local groups = signature and trials[signature]
    if not groups then return end
    local pos = 0
    for _, slot in ipairs(ns.SLOTS) do
        local picks = result[slot]
        for rank = 1, ns.PAIRED[slot] and 2 or 1 do
            pos = pos + 1
            local primary = picks.best[rank]
            if groups[pos] and primary then
                local partner = ns.PAIRED[slot] and picks.best[3 - rank] or slot == "off" and result.main.best[1]
                local scoped = partner and Context(contexts[slot], filter, partner.id)
                local pool = scoped and Visible(scoped, filter, "pve") or visible[slot]
                for _, expected in ipairs(groups[pos]) do
                    for _, candidate in ipairs(pool) do
                        if OutfitId(candidate) == expected and not Ladders.Unscored(candidate.entry)
                            and not Ladders.HasFlag(candidate.entry, "j") then
                            picks.best[rank] = candidate
                            local legal = OutfitSignature(result, limit)
                            picks.best[rank] = primary
                            if legal then
                                local peer = CopyPick(candidate)
                                MarkMeasured(peer)
                                if not primary.raidTie then MarkMeasured(primary) end
                                primary.raidTie, peer.raidTie = true, true
                                peer.equivalentTo, peer.position, peer.artisanLimit = primary, primary.position, nil
                                picks.raidPeers = picks.raidPeers or {}
                                picks.raidPeers[#picks.raidPeers + 1] = peer
                            end
                            break
                        end
                    end
                end
            end
        end
    end
end

local function OutfitRows(slot, pos, trial, pool, base, context, filter)
    local held = (slot == "off" and trial.ids[15]) or (ns.PAIRED[slot] and trial.ids[pos])
    held = held and tonumber(held:match("^%d+"))
    local firstRows, others = pool, pool
    local companionRows
    if held and held ~= 0 then
        firstRows = Visible(Context(context, filter) or base, filter, "pve")
        companionRows = Context(context, filter, held)
        others = companionRows and Visible(companionRows, filter, "pve") or firstRows
        if slot == "off" then firstRows = others end
    end
    local rows, selected = {}, {}
    for n = 0, ns.PAIRED[slot] and 1 or 0 do
        local expected = trial.ids[pos + n]
        if expected ~= "0" then
            local chosen
            for _, p in ipairs(n == 0 and firstRows or others) do
                -- A pending raid estimate can lead only on its exact replayed outfit.
                local replayed = trial.provisional[pos + n] and Ladders.HasFlag(p.entry, "z")
                    and Ladders.HasFlag(p.entry, "b") and not p.entry.flags:find("[exgc]")
                if OutfitId(p) == expected and (replayed or not Ladders.Unscored(p.entry))
                    and not Ladders.HasFlag(p.entry, "j") and not selected[expected] then
                    chosen = CopyPick(p)
                    break
                end
            end
            if not chosen then return end
            chosen.artisanLimit = nil
            chosen.bisContext = nil
            if ns.PAIRED[slot] then chosen.pairedWith = n == 1 and held or nil end
            if trial.marked[pos + n] then
                MarkMeasured(chosen)
            elseif trial.provisional[pos + n] then
                chosen.raidMeasured, chosen.raidEstimate = nil, true
                chosen.entry = setmetatable({flags = chosen.entry.flags:gsub("[bzy]", "") .. "z"}, {__index = chosen.entry})
            end
            rows[#rows + 1], selected[expected] = chosen, true
        end
    end
    for _, p in ipairs(others) do
        if not selected[OutfitId(p)] then
            local alt = CopyPick(p)
            if ns.PAIRED[slot] and companionRows then alt.pairedWith = held end
            rows[#rows + 1] = alt
        end
    end
    return rows
end

local function ApplyDpsOutfits(original, allRows, ladders, contexts, filter, trials, count, limit, standalone, groups)
    local rewards = filter.pvpRewards
    if type(rewards) == "table" then rewards = rewards.pve end
    -- The measured pool excluded PvP rewards and items without a known source.
    -- Opening either pool introduces untested rivals even if the current BiS stayed the same.
    if not trials or filter.phase ~= 1 or filter.unsourced or rewards ~= false then return original end
    local current, start = OutfitSignature(original, limit)
    local visited, result, previousMarks = {}, original, {}
    while current and trials[current] and not visited[current] do
        visited[current] = true
        local proof = trials[current]
        if visited[proof.key] and proof.key ~= current then break end
        local marked = {}
        if proof.key == current then
            for i in pairs(previousMarks) do marked[i] = true end
        end
        for i in pairs(proof.marked) do marked[i] = true end
        local trial = { ids = proof.ids, marked = marked, provisional = proof.provisional or EMPTY }
        local affected, position = {}, 1
        for _, slot in ipairs(ns.SLOTS) do
            for i = position, position + (ns.PAIRED[slot] and 1 or 0) do
                if start[i] ~= trial.ids[i] or marked[i] or trial.provisional[i] then affected[slot] = true end
            end
            position = position + (ns.PAIRED[slot] and 2 or 1)
        end
        if affected.main or affected.off then affected.main, affected.off = true, true end
        local projection, rows, valid = {}, {}, true
        for k, v in pairs(original) do projection[k] = v end
        position = 1
        for _, slot in ipairs(ns.SLOTS) do
            if affected[slot] then
                rows[slot] = OutfitRows(slot, position, trial, allRows[slot], ladders[slot], contexts[slot], filter)
                if not rows[slot] then valid = false; break end
            end
            position = position + (ns.PAIRED[slot] and 2 or 1)
        end
        if not valid then break end
        local otherMain, otherOff
        if affected.main then
            local wantTwo = rows.main[1] and Ladders.HasFlag(rows.main[1].entry, "t") or false
            rows.main, rows.off, projection.twoHand, otherMain, otherOff =
                WeaponLists(rows.main, rows.off, filter.side, nil, wantTwo)
            projection.measuredWeaponSet = nil
        end
        for slot in pairs(affected) do
            local best, alts = Picks(slot, rows[slot], count)
            projection[slot] = { best = best, alts = alts, other = {} }
        end
        if affected.main then
            projection.main.other, projection.off.other = First(otherMain, 1 + count), First(otherOff, 1 + count)
        end
        if OutfitSignature(projection, limit) ~= proof.key then break end
        result, current, previousMarks = projection, proof.key, marked
    end
    local changedSets = {}
    if groups then
        for _, slot in ipairs(armorSlots) do
            local a, b = original[slot].best[1], result[slot].best[1]
            if a and b and a.id ~= b.id then
                local old, new = groups.byItem[a.entry.id], groups.byItem[b.entry.id]
                if old then changedSets[old] = true end
                if new then changedSets[new] = true end
            end
        end
    end
    for slot, duel in pairs(standalone) do
        if result[slot] ~= original[slot] or groups and changedSets[groups.byItem[duel.winner.entry.id]] then
            standalone[slot] = nil
        end
    end
    return result
end

-- The picks of every slot for a spec and a list, from decoded data.
-- Offer a full pre-raid caster setup alongside the ranked choices. Both pieces
-- must pass the player's evidence filters; neither contributes a synthetic slot score.
local function AddAccessiblePair(result, entries, filter, list)
    if not entries or (filter.phase ~= 0 and filter.phase ~= 1) then return end
    local pair = Visible(entries, filter, list)
    if #pair ~= 2 then return end
    for i, slot in ipairs({ "main", "off" }) do
        local picks, existing = result[slot], nil
        for _, group in ipairs({ picks.best, picks.alts, picks.other }) do
            for _, pick in ipairs(group) do
                if pick.id == pair[i].id then existing = pick; break end
            end
            if existing then break end
        end
        if existing then
            existing.accessiblePartner = pair[3 - i].id
        else
            local pick = pair[i]
            pick.accessiblePartner, pick.accessibleOnly = pair[3 - i].id, true
            picks.accessiblePair = pick
        end
    end
end

-- These are two complete weapon configurations for different healing goals.
-- Leave the single outfit used by the paper doll and numeric weapon comparisons intact.
local function AddHealingChoices(result, contexts, filter)
    if filter.phase ~= 0 and filter.phase ~= 1 then return end
    local main, off = contexts.main or {}, contexts.off or {}
    local staff = Visible(main["healing:throughput"], filter, "pve")[1]
    local weapon = Visible(main["healing:regen"], filter, "pve")[1]
    local partner
    if weapon then
        for _, candidate in ipairs(Visible(off["healing:regen"], filter, "pve")) do
            if candidate.id ~= weapon.id and (not weapon.entry.limit or weapon.entry.limit ~= candidate.entry.limit) then
                partner = candidate
                break
            end
        end
    end
    if not staff and not partner then return end
    local goals = { main = {}, off = {} }
    if staff then
        staff.healingChoice = "throughput"
        goals.main[1] = staff
    end
    if partner then
        weapon.healingChoice, partner.healingChoice = "regen", "regen"
        weapon.healingPartner, partner.healingPartner = partner.id, weapon.id
        goals.main[#goals.main + 1], goals.off[1] = weapon, partner
    end
    for slot, best in pairs(goals) do
        local picks = result[slot]
        picks.healingBest, picks.healingAlts, picks.healingOther = best, {}, {}
        local listed = {}
        for position, pick in ipairs(best) do
            pick.position = position
            listed[pick.id] = true
        end
        local priorities = slot == "main" and filter.phase == 1 and Visible(main["healing:raid-alternatives"], filter, "pve") or {}
        for _, group in ipairs({ priorities, picks.best, picks.alts, picks.other }) do
            local dest = group == picks.other and picks.healingOther or picks.healingAlts
            for _, pick in ipairs(group) do
                if not listed[pick.id] and (dest == picks.healingOther or #dest < (filter.alternatives or ns.ALTERNATIVES)) then
                    if group == priorities and not Ladders.HasFlag(pick.entry, "t") then pick.healingEnchant = "regen" end
                    -- Healing choices have their own order, independent of the equipped weapon list.
                    local choice = pick
                    if dest == picks.healingAlts then
                        choice = CopyPick(pick)
                        choice.position = #best + #dest + 1
                    end
                    dest[#dest + 1], listed[pick.id] = choice, true
                end
            end
        end
    end
end

-- The priest trials compare complete loadouts, including weapons and both rings.
-- No fixed EP value is assigned to the fifth piece or the Virtuous mana proc.
local priestArmor = {
    noHead = { 278247, 280917, 280912, 278505, 280913, 278272, 280915, 280914 },
    noFeet = { 280918, 280917, 280912, 278505, 280913, 278272, 280915, 278455 },
    mixed = { 280918, 280917, 280912, 226949, 280913, 226948, 280915, 226952 },
    four = { 280918, 280917, 226945, 226949, 280913, 278272, 280915, 226952 },
    virtuous = { 226947, 280917, 226945, 226949, 280913, 226948, 226946, 226952 },
}

-- The same outfits serve both factions: each is the best measured there, or within half a percent of it.
local function PriestPlan(spec, choice)
    if spec ~= 1 and spec ~= 2 then return end
    if choice == "staff" then return spec == 1 and "noHead" or "noFeet", "throughput" end
    if choice == "insight" then return spec == 1 and "noHead" or "mixed", "regen" end
    if spec == 2 and choice == "shortStaff" then return "virtuous", "throughput" end
    if spec == 2 and choice == "shortInsight" then return "four", "regen" end
end

function Ladders.PriestChoice(spec, saved)
    local choice = type(saved) == "table" and saved[spec]
    return PriestPlan(spec, choice) and choice or "standard"
end

function Ladders.SetPriestChoice(spec, choice)
    if spec ~= 1 and spec ~= 2 then return end
    if choice ~= "standard" and not PriestPlan(spec, choice) then return end
    if Ladders.PriestChoice(spec, ns.char.priestSets) == choice then return end
    if type(ns.char.priestSets) ~= "table" then ns.char.priestSets = {} end
    ns.char.priestSets[spec] = choice ~= "standard" and choice or nil
    ns:Fire("OPTION_CHANGED", "priestSets", ns.char.priestSets)
end

local function PriestIds(spec, plan, style)
    local staff, disc = style == "throughput", spec == 1
    local a = priestArmor[plan]
    return { a[1], 20685, a[2], disc and 18510 or 278317, a[3], a[4], a[5], a[6], a[7], a[8],
        disc and 280213 or 275983, disc and 278519 or 280213, 18469, 272439,
        staff and 278664 or 278551, staff and 0 or 19312, 278667 }
end

-- What a choice wears, for its card: the plan, then its armor and weapons by slot. nil for "standard".
function Ladders.PriestLoadout(spec, choice)
    local plan, style = PriestPlan(spec, choice)
    if not plan then return nil end
    local ids, pieces = PriestIds(spec, plan, style), {}
    for index, slot in ipairs(armorSlots) do
        pieces[index] = { slot = slot, id = priestArmor[plan][index] }
    end
    pieces[#pieces + 1] = { slot = "main", id = ids[15] }
    if ids[16] ~= 0 then pieces[#pieces + 1] = { slot = "off", id = ids[16] } end
    return plan, pieces
end

-- What its sets give that outfit, for the tooltip of its card and of its pieces.
function Ladders.PriestBonus(plan)
    local L = ns.L
    if plan == "four" then return L.PRIEST_FOUR elseif plan == "virtuous" then return L.PRIEST_SIX end
    return plan == "mixed" and L.PRIEST_FIVE .. " " .. L.PRIEST_THREE or L.PRIEST_FIVE
end

local function PriestOutfit(spec, plan, style, visible, ladders, contexts, filter)
    -- This is an explicit loadout. Expanding the alternative pool does not
    -- invalidate it. Each of its items must still pass the active filters.
    local staff = style == "throughput"
    local ids = PriestIds(spec, plan, style)
    for i, id in ipairs(ids) do ids[i] = tostring(id) end
    local trial = { ids = ids, marked = EMPTY, provisional = EMPTY }
    local count = filter.alternatives or ns.ALTERNATIVES
    local result = { priestSet = plan, twoHand = staff }
    local position = 1
    for _, slot in ipairs(ns.SLOTS) do
        local pool = visible[slot]
        local picks = { best = {}, alts = {}, other = {}, outfit = true }
        result[slot] = picks
        if slot == "main" or slot == "off" then
            -- Use the same enchanted contexts as the ordinary two healing goals.
            if slot == "main" or not staff then
                local context = contexts[slot] and contexts[slot]["healing:" .. style]
                local pick
                for _, candidate in ipairs(Visible(context, filter, "pve")) do
                    if OutfitId(candidate) == ids[position] then
                        pick = candidate
                        break
                    end
                end
                if not pick then return end
                pick.healingChoice = style
                if not staff then pick.healingPartner = slot == "main" and 19312 or 278551 end
                picks.best[1] = pick
                for _, other in ipairs(pool) do
                    if #picks.alts >= count then break end
                    if other.id ~= pick.id and (slot == "off" or Ladders.HasFlag(other.entry, "t") == staff) then
                        picks.alts[#picks.alts + 1] = other
                    end
                end
            end
            picks.healingBest, picks.healingAlts, picks.healingOther = picks.best, picks.alts, picks.other
        else
            local rows = OutfitRows(slot, position, trial, pool, ladders[slot], contexts[slot], filter)
            if not rows then return end
            picks.best, picks.alts = Picks(slot, rows, count)
        end
        position = position + (ns.PAIRED[slot] and 2 or 1)
    end
    if OutfitSignature(result, ArtisanLimit()) ~= table.concat(ids, ",") then return end
    result.main.healingEnchant = staff or nil
    for _, slot in ipairs(armorSlots) do
        local picks, single = result[slot], Ladders.Lead(visible[slot])
        local winner = picks.best[1]
        if single and single.id ~= winner.id then
            -- Reuse the copy already in the alternatives to avoid a second row.
            for _, alt in ipairs(picks.alts) do
                if alt.id == single.id then single = alt end
            end
            picks.standalone, single.bisContext = single, "standalone"
            winner.bisContext = "set"
        end
    end
    return result
end

function Ladders.Compute(data, spec, list, filter)
    local ladders = data.lists[spec] and data.lists[spec][list] or {}
    local specContexts = data.contexts and data.contexts[spec]
    local contexts = specContexts and specContexts[list] or {}
    local offSets = contexts.off
    local contextualOff = offSets and (offSets.hasWeaponContexts or (filter.phase == 1 and offSets.hasRaidWeaponContexts))
    local visible = {}
    for _, slot in ipairs(ns.SLOTS) do
        local context = contexts[slot]
        local entries = Context(context, filter)
        -- A contextual off-hand needs a matching main hand. The base rows use a different reference.
        if not entries and not (context and context.hasWeaponContexts) then entries = ladders[slot] end
        local extras = context and context.situational
        visible[slot] = Visible(entries, filter, list, extras)
        if context and ns.PAIRED[slot] then
            local first = Ladders.Lead(visible[slot])
            local paired = first and Context(context, filter, first.id)
            if paired then
                local companions = Visible(paired, filter, list, extras)
                for _, pick in ipairs(companions) do pick.pairedWith = first.id end
                table.insert(companions, 1, first)
                visible[slot] = companions
            end
        end
    end
    local unavailable
    if data.class == "PRIEST" and list == "pve" and filter.phase == 1 then
        local plan, style = PriestPlan(spec, Ladders.PriestChoice(spec, filter.priestSets))
        if plan then
            local outfit = PriestOutfit(spec, plan, style, visible, ladders, contexts, filter)
            if outfit then return outfit end
            unavailable = true
        end
    end
    local groups = data.sets and data.sets[spec] and data.sets[spec][list]
    local standalone = {}
    if groups then RankArmorSets(visible, groups, standalone) end
    if contextualOff then
        -- An off-hand gain depends on the hit and stats of this actual main hand.
        local one = {}
        for _, pick in ipairs(visible.main) do
            if not Ladders.HasFlag(pick.entry, "t") then one[#one + 1] = pick end
        end
        local first = Ladders.Lead(one)
        if first then
            local selected = Context(offSets, filter, first.id) or Context(offSets, filter)
            if selected then visible.off = Visible(selected, filter, list, offSets.situational) end
        end
    end
    local rangedSets = data.rangedPairs and data.rangedPairs[spec]
    local pairsBySide = rangedSets and rangedSets[list]
    if pairsBySide then RangedPairs(visible, pairsBySide[filter.side]) end
    local allMain, allOff = visible.main, visible.off
    local twoHand, otherMain, otherOff, measuredWeaponSet
    local measuredSets = filter.phase == 0 and data.weaponSets and data.weaponSets[spec]
    visible.main, visible.off, twoHand, otherMain, otherOff, measuredWeaponSet =
        WeaponLists(visible.main, visible.off, filter.side, measuredSets and measuredSets[list])

    local count = filter.alternatives or ns.ALTERNATIVES
    local result = { twoHand = twoHand, measuredWeaponSet = measuredWeaponSet, priestSetUnavailable = unavailable }
    local duels = list == "pve" and filter.phase == 0 and data.tankDuels and data.tankDuels[spec]
    for _, slot in ipairs(ns.SLOTS) do
        local best, alts = Picks(slot, visible[slot], count, pairsBySide ~= nil)
        result[slot] = { best = best, alts = alts, other = {} }
        if duels and duels[slot] then TankOptions(result[slot], visible[slot], duels[slot], filter.side) end
    end
    local raids = list == "pve" and data.raidOutfits and data.raidOutfits[spec]
    local artisanLimit = ArtisanLimit()
    if raids and raids[filter.side] then
        ApplyRaidOutfit(result, visible, raids[filter.side], count, standalone, artisanLimit)
    end
    if (filter.phase or 9) >= 1 then LimitArtisanPieces(result, visible, count, artisanLimit, standalone) end
    if data.class == "ROGUE" and spec == 2 and list == "pvp" then
        CombatHelms(result.head, visible.head)
    end
    result.main.other = First(otherMain, 1 + count)
    result.off.other = First(otherOff, 1 + count)
    local outfits = list == "pve" and data.dpsOutfits and data.dpsOutfits[spec]
    if outfits and outfits[filter.side] and data.specs[spec] and data.specs[spec].role:find("DPS", 1, true) then
        visible.main, visible.off = allMain, allOff
        result = ApplyDpsOutfits(result, visible, ladders, contexts, filter, outfits[filter.side], count, artisanLimit, standalone, groups)
        twoHand = result.twoHand
    end
    for slot, comparison in pairs(standalone) do
        local picks = result[slot]
        local best, single = picks.best[1], comparison.single
        if best == comparison.winner and not best.option and not single.option then
            picks.standalone = single
            best.bisContext, single.bisContext = "set", "standalone"
        end
    end
    local staff = twoHand and result.main.best[1] or result.main.other[1]
    result.main.healingEnchant = staff and Ladders.HasFlag(staff.entry, "H") or nil
    if contextualOff and twoHand then
        for _, pick in ipairs(result.main.other) do
            local context = Context(offSets, filter, pick.id) or Context(offSets, filter)
            pick.partialSet = context == nil
            if context then pick.partner = Ladders.Lead(Visible(context, filter, list)) end
        end
    end
    if list == "pve" then AddAccessiblePair(result, contexts.main and contexts.main.accessiblePair, filter, list) end
    if list == "pve" and data.specs[spec] and data.specs[spec].role == "Healer" then
        AddHealingChoices(result, contexts, filter)
    end
    local ties = list == "pve" and data.equivalences and data.equivalences[spec]
    if ties then ApplyEquivalences(result, visible, contexts, filter, ties[filter.side], artisanLimit) end
    if list == "pve" and filter.phase == 1 then
        return ns.Outfits.Raid(data.class, spec, filter, result, OutfitSignature, function(other)
            return Ladders.Compute(data, spec, list, other)
        end, function(slot, id)
            for _, entry in ipairs(ladders[slot] or {}) do
                if Shown(entry, filter.side) == id then return entry end
            end
        end)
    end
    return result
end

-- Comparable scores can tie. The Combat PvP stealth choice can also share its peer's rank.
-- picks: a slot of Compute's result. A placed item has no score of its own: it is nobody's equal. One whose effect
-- the weights cannot count (flag x) has no measured score either.
function Ladders.IsTie(picks, pick)
    if picks.healingBest or picks.outfit then return false end
    if pick.raidTie then
        for _, best in ipairs(picks.best) do
            if pick.equivalentTo == best then return true end
        end
        return false
    end
    if pick.artisanLimit or not HasComparableScore(pick.entry) then return false end
    for _, best in ipairs(picks.best) do
        if pick.stealthPeer == best then return true end
        if not best.raidTie and pick.pairedWith == best.pairedWith and HasComparableScore(best.entry)
            and pick.entry.score10 == best.entry.score10 then return true end
    end
    return false
end

---------------------------------------------------------------------------
-- One class at a time (the one being looked at)
---------------------------------------------------------------------------

local current = { class = nil, data = nil, results = {} }

local function Load(class)
    if current.class ~= class then
        current = { class = class, data = Ladders.Decode(class), results = {} }
    end
    return current.data
end

function Ladders.Specs(class)
    local data = Load(class)
    local specs = {}
    for _, index in ipairs(data and data.order or {}) do specs[#specs + 1] = data.specs[index] end
    return specs
end

-- The day the simulator measured that list ("2026-11-21"), nil for a list ranked on the stat weights.
function Ladders.Measured(class, spec, list)
    local data = Load(class)
    local lists = data and data.measured[spec]
    return lists and lists[list] or nil
end

function Ladders.HasList(class, spec, list)
    local data = Load(class)
    local modes = data and data.lists[spec]
    return modes ~= nil and modes[list] ~= nil
end

-- Whether the current options hide a piece of that choice, which then falls back on the standard list.
function Ladders.PriestBlocked(spec, choice)
    local filter = ns.Filter()
    filter.priestSets = { [spec] = choice }
    return Ladders.Compute(Load("PRIEST"), spec, "pve", filter).priestSetUnavailable == true
end

function Ladders.For(class, spec, list)
    local data = Load(class)
    if not data then return nil end
    local filter = ns.Filter()
    filter.offers = true   -- the outfits on offer too, even when the standard list is chosen
    local artisanLimit = ArtisanLimit()
    if current.rankCap ~= filter.rankCap or current.artisanLimit ~= artisanLimit then
        current.rankCap, current.artisanLimit, current.results = filter.rankCap, artisanLimit, {}
    end
    local key = spec .. ":" .. list
    if not current.results[key] then
        current.results[key] = Ladders.Compute(data, spec, list, filter)
    end
    return current.results[key]
end

ns:On("OPTION_CHANGED", function(key)
    if ns.FILTER_OPTIONS[key] then current.results = {} end
end)

local questEvents = CreateFrame("Frame")
local lastArtisanLimit = ArtisanLimit()
questEvents:RegisterEvent("QUEST_LOG_UPDATE")
questEvents:RegisterEvent("PLAYER_ENTERING_WORLD")
questEvents:SetScript("OnEvent", function()
    local limit = ArtisanLimit()
    if lastArtisanLimit ~= limit then
        lastArtisanLimit = limit
        ns:Fire("OPTION_CHANGED", "artisanLimit", limit)
    end
end)
