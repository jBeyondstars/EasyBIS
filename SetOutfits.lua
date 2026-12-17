-- Phase 1 comparisons are conditional on all 17 positions of the reviewed reference.
local _, ns = ...
local Outfits = {}
ns.Outfits = Outfits

local armor = { head = true, shoulder = true, chest = true, wrist = true, hands = true,
    waist = true, legs = true, feet = true }

local function Key(class, spec, mode)
    return mode .. ":" .. class .. ":" .. spec
end

-- Whether the trials compare the outfits with the whole standard list. Not beside a list they did not measure, nor
-- for the healers: theirs cover one weapon setup in one scenario, and that list also holds the mana regeneration one.
local function Compared(offer)
    return not offer.worn and offer.kind ~= "holy" and offer.kind ~= "resto"
end

-- Whether the off-set outfit replaces the standard list: it beats the best piece of each slot worn together, so that
-- list is no choice of its own.
function Outfits.Superseded(offer)
    return offer ~= nil and Compared(offer) and offer.plainGain > 0
end

-- What the list wears until the player picks an outfit: the best one measured.
function Outfits.Default(offer)
    local best, most = "standard", 0
    if not offer or not Compared(offer) then return best end
    for choice, gain in pairs({ plain = offer.plainGain, set = offer.set and offer.gain }) do
        if gain and gain > most then best, most = choice, gain end
    end
    return best
end

function Outfits.Choice(class, spec, mode, offer, saved)
    if not offer then return "standard" end
    local value = type(saved) == "table" and saved[Key(class, spec, mode)]
    if (value == "set" or value == "plain") and offer[value] then return value end
    if value == "standard" and not Outfits.Superseded(offer) then return value end
    return Outfits.Default(offer)
end

function Outfits.Select(class, spec, mode, value)
    if mode ~= "pve" and mode ~= "aoe" then return end
    if value ~= "standard" and value ~= "plain" and value ~= "set" then return end
    if type(ns.char.tierChoices) ~= "table" then ns.char.tierChoices = {} end
    ns.char.tierChoices[Key(class, spec, mode)] = value
    ns:Fire("OPTION_CHANGED", "tierChoices", ns.char.tierChoices)
end

-- A signature by slot: { [slot] = { { id, suffix }, ... } }, two pieces for rings and trinkets. An empty off hand
-- has the id 0. nil when it does not hold the 17 positions.
local function Parse(signature)
    local slots, parts = {}, signature:gmatch("[^,]+")
    for _, slot in ipairs(ns.SLOTS) do
        slots[slot] = {}
        for i = 1, ns.PAIRED[slot] and 2 or 1 do
            local id, suffix = (parts() or ""):match("^(%d+)~?(%d*)$")
            if not id then return end
            slots[slot][i] = { id = tonumber(id), suffix = tonumber(suffix) }
        end
    end
    if not parts() then return slots end
end

-- What a slot wears, whatever the order of its two rings.
local function Worn(pieces)
    local worn = {}
    for _, piece in ipairs(pieces) do worn[ns.Items.Ref(piece.id, piece.suffix)] = true end
    return worn
end

-- The pieces that choice swaps in, in the order of the slots: { { slot, id, suffix }, ... }. offer.worn, what the
-- list on screen wears, replaces the reference for an outfit beside another standard list. from: the outfit to
-- compare with, in place of the standard list.
function Outfits.Changes(offer, choice, from)
    local reference, changes = Parse(from and offer[from] or offer.ref), {}
    local outfit = Parse(offer[choice])
    for _, slot in ipairs(ns.SLOTS) do
        local worn = not from and offer.worn and offer.worn[slot] or Worn(reference[slot])
        for _, piece in ipairs(outfit[slot]) do
            if piece.id ~= 0 and not worn[ns.Items.Ref(piece.id, piece.suffix)] then
                changes[#changes + 1] = { slot = slot, id = piece.id, suffix = piece.suffix }
            end
        end
    end
    return changes
end

-- The piece that stands for the set: its first one, the helm when the set has it.
function Outfits.Emblem(offer)
    local count = 0
    for part in offer.set:gmatch("[^,]+") do
        count = count + 1
        if count <= 10 and offer.marked[ns.SLOTS[count]] then return tonumber(part:match("^%d+")) end
    end
end

-- Whether the list counts the PvP rewards.
local function Rewards(filter)
    local rewards = filter.pvpRewards
    if type(rewards) == "table" then rewards = rewards.pve end
    return rewards ~= false
end

local function Plan(plans, filter)
    if filter.phase ~= 1 or filter.seenOnly or not filter.side or not plans then return end
    return plans.both or plans[ns.Ladders.ArtisanLimit()]
end

local function Offer(class, spec, mode, filter)
    if not filter.side then return end
    return Plan(ns.data.tierOutfits[Key(class, spec, mode) .. ":" .. filter.side], filter)
end

-- With the PvP rewards the standard list follows the rank the week allows. The same outfits were measured against
-- each of those lists (plan.refs, their own gains): nil for a list that was not measured.
local function RewardOffer(class, spec, filter, current)
    if not current or not filter.side or filter.unsourced or not Rewards(filter) then return end
    local plan = Plan(ns.data.tierRewards[class .. ":" .. spec .. ":" .. filter.side], filter)
    local gain = plan and plan.refs[current]
    if not gain then return end
    return setmetatable({ ref = current, plainGain = plan.plainGain - gain, gain = plan.gain and plan.gain - gain },
        { __index = plan })
end

-- Parse the complete outfit before replacing any row. The AoE trials kept the weapons and jewelry fixed.
local function OutfitRows(signature, reference, aoe)
    local slots, crafts = Parse(signature), 0
    if not slots then return end
    for slot, pieces in pairs(slots) do
        for _, piece in ipairs(pieces) do
            local item = ns.Items.Get(piece.id)
            if piece.id == 0 then
                if slot ~= "off" and slot ~= "ranged" then return end
            elseif not item or item.flags:find("u") or (aoe and piece.suffix) then return end
            if ns.data.tierCrafts[piece.id] then crafts = crafts + 1 end
        end
        for i, piece in ipairs(pieces) do
            local old = reference[slot][i]
            if piece.id ~= old.id or piece.suffix ~= old.suffix then
                if aoe and not armor[slot] then return end
                pieces.changed = true
            end
        end
    end
    if crafts <= ns.Ladders.ArtisanLimit() then return slots end
end

local function Rows(offer, aoe)
    local reference = Parse(offer.ref)
    local plain = reference and OutfitRows(offer.plain, reference, aoe)
    local set = plain and offer.set and OutfitRows(offer.set, reference, aoe)
    if plain and (not offer.set or set) then return { plain = plain, set = set } end
end

-- Whether a crafted piece can go in that slot of the outfit without going over the Artisan's Tier limit.
local function RoomForCraft(outfit, slot)
    local crafts = 0
    for other, pieces in pairs(outfit) do
        for _, piece in ipairs(pieces) do
            if other ~= slot and ns.data.tierCrafts[piece.id] then crafts = crafts + 1 end
        end
    end
    return crafts < ns.Ladders.ArtisanLimit()
end

-- Tier and dungeon rewards can be absent from a trimmed single-slot ranking.
-- Never attach an old marginal score, gap or tie to an outfit comparison.
local function Piece(row, context, listed)
    local entry = { id = row.id, flags = (listed or ns.Items.Get(row.id)).flags,
        limit = ns.data.tierCrafts[row.id] and "ArtisansTier" or listed and listed.limit or nil }
    return { id = row.id, suffix = row.suffix, entry = entry, bisContext = context, position = 1 }
end

-- With no set on offer, the off-set outfit is simply the best: nothing to tell it from.
local function Context(offer, choice, slot)
    if choice == "plain" then return offer.set and "standalone" or nil end
    if offer.marked[slot] then return "set" end
end

-- Items with no known source, or PvP rewards no trial counted, can give the standard list other pieces: the outfits
-- stay on offer, taken from the list they were measured against. Their gains over the standard list are then
-- unknown (offer.worn, what that list wears, tells such an offer).
local function Beside(class, spec, filter, result, measure)
    if filter.beside or not (filter.unsourced or Rewards(filter)) then return result end
    -- No outfit was measured against this list: it stays until the player picks one.
    local saved = type(filter.tierChoices) == "table" and filter.tierChoices[Key(class, spec, "pve")]
    local offer = Offer(class, spec, "pve", filter)
    local picked = offer and (saved == "plain" or saved == "set") and offer[saved]
    if not picked and not filter.offers then return result end
    local base = {}
    for key, value in pairs(filter) do base[key] = value end
    base.pvpRewards, base.unsourced, base.beside = { pve = false, pvp = false }, false, result
    if not picked then base.tierChoices = nil end
    local measured = measure(base)
    if not measured.tierOffer then return result end
    local worn = {}
    for _, slot in ipairs(ns.SLOTS) do
        worn[slot] = {}
        for _, group in ipairs({ "best", "healingBest" }) do
            for _, pick in ipairs(result[slot][group] or {}) do worn[slot][ns.Items.Ref(pick.id, pick.suffix)] = true end
        end
    end
    local target = measured.tierChoice and measured or result
    target.tierOffer = setmetatable({ worn = worn }, { __index = measured.tierOffer })
    return target
end

-- The pieces of the standard list, PvP rewards included, as the alternatives of a slot the outfit fixes.
local function Others(best, sources, count, position)
    local others, seen = {}, {}
    for _, pick in ipairs(best) do seen[ns.Items.Ref(pick.id, pick.suffix)] = true end
    for _, group in ipairs(sources) do
        for _, original in ipairs(group) do
            local ref = ns.Items.Ref(original.id, original.suffix)
            if #others < count and not seen[ref] and not original.option then
                seen[ref] = true
                local pick = {}
                for key, value in pairs(original) do pick[key] = value end
                pick.raidMeasured, pick.raidEstimate, pick.raidTie, pick.bisContext = nil, nil, nil, nil
                pick.position = position + #others + 1
                others[#others + 1] = pick
            end
        end
    end
    return others
end

-- A slot the outfit fills with other weapons or jewelry than the standard list: the pieces that list wears become
-- its alternatives. A hand that changes of weapon style has them with the other style.
local function Swap(slot, pieces, old, same, count, entryOf)
    local picks = { best = {}, alts = {}, other = {}, outfit = true }
    for i, piece in ipairs(pieces) do
        if piece.id ~= 0 then
            picks.best[i] = Piece(piece, nil, entryOf(slot, piece.id))
            picks.best[i].position = i
        end
    end
    local own, other = { old.best, old.alts }, { old.other }
    local hand = slot == "main" or slot == "off"
    if hand and not same then own, other = other, own end
    picks.alts = Others(picks.best, own, count, #picks.best)
    if hand then picks.other = Others(picks.best, other, 1 + count, 0) end
    return picks
end

-- The pre-raid weapon pair of the standard list stays an option beside the weapons of an outfit.
local function KeepPair(projection, result)
    for _, slot in ipairs({ "main", "off" }) do
        local old, picks = result[slot], projection[slot]
        local pair = old.accessiblePair
        for _, group in ipairs({ old.best, old.alts, old.other }) do
            for _, pick in ipairs(group) do
                if not pair and pick.accessiblePartner then pair = pick end
            end
        end
        local listed = false
        for _, group in ipairs({ picks.best, picks.alts, picks.other }) do
            for _, pick in ipairs(group) do
                if pair and pick.id == pair.id then
                    pick.accessiblePartner, listed = pair.accessiblePartner, true
                end
            end
        end
        if pair and not listed then
            picks.accessiblePair = { id = pair.id, suffix = pair.suffix, entry = pair.entry,
                accessiblePartner = pair.accessiblePartner, accessibleOnly = true }
        end
    end
end

-- measure(filter): the same list under another filter. entryOf(slot, id): what the data lists that item as, if it does.
function Outfits.Raid(class, spec, filter, result, signature, measure, entryOf)
    if filter.phase ~= 1 then return result end
    local projection = {}
    for key, value in pairs(result) do projection[key] = value end
    if result.main.healingBest then
        local staff = result.main.healingBest[1]
        if not staff or staff.healingChoice ~= "throughput" then return result end
        projection.twoHand = true
        projection.main = { best = { staff }, alts = {}, other = {}, healingEnchant = true }
        projection.off = { best = {}, alts = {}, other = {} }
    end
    local limit = ns.Ladders.ArtisanLimit()
    local current = signature(projection, limit)
    local offer = RewardOffer(class, spec, filter, current) or Offer(class, spec, "pve", filter)
    if not offer then return result end
    if current ~= offer.ref then return Beside(class, spec, filter, result, measure) end
    local rows = Rows(offer)
    if not rows then return result end
    -- A filter that tells nothing of the choices asks for the standard list.
    local choice = filter.tierChoices and Outfits.Choice(class, spec, "pve", offer, filter.tierChoices) or "standard"
    if choice == "standard" then
        result.tierOffer = offer
        return result
    end
    local count = filter.alternatives or ns.ALTERNATIVES
    if rows[choice].main.changed or rows[choice].off.changed then
        projection.twoHand = rows[choice].off[1].id == 0
        -- A two-hander is told by its flag, which the data of an unlisted item does not hold.
        local listed = entryOf
        entryOf = function(slot, id)
            local entry = listed(slot, id)
            if slot ~= "main" or not projection.twoHand then return entry end
            entry = entry or ns.Items.Get(id)
            return entry.flags:find("t", 1, true) and entry or { flags = entry.flags .. "t", limit = entry.limit }
        end
    end
    local same = (result.twoHand and true or false) == (projection.twoHand and true or false)
    for slot, pieces in pairs(rows[choice]) do
        if armor[slot] then
            local row = pieces[1]
            local context = Context(offer, choice, slot)
            local picks = { best = { Piece(row, context) }, alts = {}, other = {}, outfit = true }
            local single = rows.plain[slot][1]
            if context == "set" and row.id ~= single.id then picks.standalone = Piece(single, "standalone") end
            local old = (filter.beside or result)[slot]
            local craft = RoomForCraft(rows[choice], slot)
            local counted = 0
            for _, group in ipairs({ old.best, old.alts }) do
                for _, p in ipairs(group) do
                    -- Flag j: listed beside the alternatives asked for, here as in the standard list.
                    local beside = ns.Ladders.HasFlag(p.entry, "j")
                    if (beside or counted < count) and p.id ~= row.id and (not picks.standalone or p.id ~= single.id)
                        and (not p.entry.limit or craft and p.entry.limit == "ArtisansTier") and not p.option then
                        picks.alts[#picks.alts + 1] = Piece(p)
                        if not beside then counted = counted + 1 end
                    end
                end
            end
            if picks.standalone then table.insert(picks.alts, 1, picks.standalone) end
            projection[slot] = picks
        elseif pieces.changed then
            projection[slot] = Swap(slot, pieces, result[slot], same, count, entryOf)
        else
            -- A tie measured with the old armor does not establish a tie with this outfit.
            local source = projection[slot]
            local picks = { outfit = true, healingEnchant = source.healingEnchant }
            for _, group in ipairs({ "best", "alts", "other" }) do
                picks[group] = {}
                for i, original in ipairs(source[group]) do
                    local pick = {}
                    for k, v in pairs(original) do pick[k] = v end
                    pick.raidMeasured, pick.raidEstimate, pick.raidTie = nil, nil, nil
                    picks[group][i] = pick
                end
            end
            projection[slot] = picks
        end
    end
    if signature(projection, limit) ~= offer[choice] then return result end
    if filter.beside then
        local listed = filter.beside
        -- A hand the standard list fills with the other weapon style goes with the other style.
        same = (listed.twoHand and true or false) == (projection.twoHand and true or false)
        for _, slot in ipairs(ns.SLOTS) do
            local hand = slot == "main" or slot == "off"
            if not armor[slot] and not listed.main.healingBest then
                local picks, old = projection[slot], listed[slot]
                local own, other = { old.best, old.alts }, { old.other }
                if hand and not same then own, other = other, own end
                picks.alts = Others(picks.best, own, count, #picks.best)
                if hand then picks.other = Others(picks.best, other, 1 + count, 0) end
            end
        end
    end
    if not result.main.healingBest then KeepPair(projection, filter.beside or result) end
    projection.tierOffer, projection.tierChoice = offer, choice
    return projection
end

function Outfits.Aoe(class, spec, slots)
    local offer = Offer(class, spec, "aoe", ns.Filter())
    if not offer then return slots end
    local reference = {}
    for _, slot in ipairs(ns.SLOTS) do
        local block = slots[slot]
        for i = 1, ns.PAIRED[slot] and 2 or 1 do
            local sample = block and i <= (block.goals or 1) and block[i]
            reference[#reference + 1] = tostring(sample and sample[1] or 0)
        end
    end
    if table.concat(reference, ",") ~= offer.ref then return slots end
    local rows = Rows(offer, true)
    if not rows then return slots end
    local choice = Outfits.Choice(class, spec, "aoe", offer, ns.char.tierChoices)
    if choice == "standard" then return slots, offer end
    local projection = {}
    for slot, block in pairs(slots) do
        if not armor[slot] then
            local fixed = { goals = block.goals }
            for i, sample in ipairs(block) do fixed[i] = { sample[1], partner = sample.partner } end
            projection[slot] = fixed
        end
    end
    for slot in pairs(armor) do
        local row = rows[choice][slot][1]
        local context = Context(offer, choice, slot)
        local block = { { row.id, bisContext = context } }
        local single = rows.plain[slot][1].id
        if context == "set" and row.id ~= single then
            block[2] = { single, bisContext = "standalone" }
            block.standalone = true
        end
        local craft = RoomForCraft(rows[choice], slot)
        for _, sample in ipairs(slots[slot] or {}) do
            local id = sample[1]
            if id ~= row.id and (not block.standalone or id ~= single) and (craft or not ns.data.tierCrafts[id]) then
                block[#block + 1] = { id }
            end
        end
        projection[slot] = block
    end
    return projection, offer
end
