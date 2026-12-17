local _, ns = ...

--[[
Which dungeons to run for a spec's best picks: what the Dungeons tab draws (UI\Dungeons.lua), as plain tables.

  Dungeons.For(state)    state: the window's { class, spec, list }
      {
        runs      = { run, ... }     the runs that hold a piece, the ones with the most left to get first
        runsByKey = { [key] = run }  those, and the runs of the pieces the option "dungeonUpgrades" left out
        sheet     = { cell, ... }    the best pick of every slot, in the order of the game's character sheet
        rows      = { piece, ... }   every piece listed, slot by slot in that order, a slot's alternatives
                                     after its best pick(s): the lines of the grid
        elsewhere = { { category, count }, ... }   where the best picks no dungeon holds come from; with the
                                     option "dungeonUpgrades", those the player does not have
        need, got                    best picks left to get in a dungeon, and already the player's
        dungeons                     runs with something left to get
        hidden                       the pieces the option "dungeonUpgrades" left out
      }
      a run     { key, instance, wing, name, short, color = { r, g, b }, entries, total, need, got, alts, noWing }
                    total     the pieces it holds, best picks and alternatives alike: what its line shows
                    need, got, alts   its best picks left to get, the ones the player has, its alternatives
                    noWing    true for the pieces of a dungeon run wing by wing that the data places in none of
                              its wings (a drop with no boss named): the dungeon's name alone would pass for a wing
      an entry  { piece, drops, percent, quest }   a piece in one run; a run's best picks come before its
                    alternatives
                    drops     the piece's sources in that run (Sources.Runs)
                    percent   the chance that a run gives the piece, from its bosses' rates; nil when a rate
                              is not known, and for a quest's reward
                    quest     the quest's title when the piece is a quest's reward: one run is enough
                    short     a few letters for a narrow place ("UBRS", "DM North")
      a piece   { id, slot, rank, best, owned, moot, source, runs, order, first }
                    best      a best pick; false for an alternative
                    owned     the player has it: worn, in the bags or in the bank (Sources.Owned)
                    moot      an alternative the player has better than: see below
                    source    where it comes from (Sources.Describe), for the tooltip
                    runs      { [run key] = entry }, nil for a piece of elsewhere
                    order     the keys of runs, the run of the source the addon says for the piece first
                    first     true for the first line of its slot, among the lines that are shown
      a cell    a piece, or { slot, rank, twoHand } for a slot the list leaves empty

A run is a dungeon, or the wing of one that is run on its own. The alternatives come with the option
"listAlts", as in the other tabs; they count in nothing: the numbers are the best picks'. The weapons of
the style that lost (Ladders: other) are omitted. Hand-added and named-list items are tracked goals.

An alternative is moot once the player has, of its list and its slot, as many pieces ranked before it as
the slot wears: one, two for the rings and the trinkets. The best pick in hand makes every alternative of
the slot moot; the first alternative in hand, the ones after it. What counts is what the list ranks: not a
hand-added item, nor a piece whose worth depends on the fight (flag x, a tank's Threat or Mitigation
option), and such an option is never moot. An alternative two tracked lists hold is moot when it is in
both. The view dims a moot piece.

With the option "dungeonUpgrades", only what would be an upgrade is listed: a moot alternative and a piece
the player has are in no run and in no line (rows), nor in the count of what comes from elsewhere. The set
(sheet) keeps what the player has, with its runs, and need and got stay the best picks': got counts a piece
that is left out.

Nothing here says how many runs it takes: a drop rate is a boss's, and who wins the roll is nobody's to say.
]]

local Dungeons = {}
ns.Dungeons = Dungeons

-- Slot order and number of positions on the character sheet.
local SHEET = {
    { "head", 1 }, { "neck", 1 }, { "shoulder", 1 }, { "back", 1 }, { "chest", 1 }, { "wrist", 1 },
    { "hands", 1 }, { "waist", 1 }, { "legs", 1 }, { "feet", 1 },
    { "finger", 2 }, { "trinket", 2 },
    { "main", 1 }, { "off", 1 }, { "ranged", 1 },
}

-- A colour and a short name per run. The wings of one dungeon keep to one family of colours; gold and the
-- colours of the item qualities are left alone.
local RUNS = {
    ["229:u"] = { "UBRS", 0.89, 0.32, 0.24 },
    ["229:l"] = { "LBRS", 0.94, 0.56, 0.18 },
    ["229"] = { "BRS", 0.91, 0.44, 0.23 },
    ["230"] = { "BRD", 0.73, 0.56, 0.32 },
    ["329:l"] = { "Strat Live", 0.90, 0.42, 0.64 },
    ["329:u"] = { "Strat UD", 0.56, 0.49, 0.90 },
    ["329"] = { "Strat", 0.72, 0.45, 0.79 },
    ["289"] = { "Scholo", 0.21, 0.70, 0.67 },
    ["429:e"] = { "DM East", 0.53, 0.77, 0.25 },
    ["429:w"] = { "DM West", 0.18, 0.64, 0.37 },
    ["429:n"] = { "DM North", 0.76, 0.81, 0.23 },
    ["429"] = { "DM", 0.44, 0.72, 0.30 },
    ["349"] = { "Mara", 0.35, 0.66, 0.91 },
    ["2974"] = { "Blackmaw", 0.66, 0.49, 0.36 },
    ["3001"] = { "Shaper's", 0.35, 0.78, 0.84 },
    ["109"] = { "ST", 0.42, 0.62, 0.50 },
    ["209"] = { "ZF", 0.85, 0.75, 0.48 },
    ["2994"] = { "Alcaz", 0.50, 0.58, 0.67 },
    ["70"] = { "Ulda", 0.60, 0.56, 0.50 },
    ["3039"] = { "Krol'dok", 0.66, 0.68, 0.74 },
    ["2970"] = { "Drowned", 0.24, 0.53, 0.80 },
    ["189:g"] = { "SM GY", 0.60, 0.30, 0.30 },
    ["189:l"] = { "SM Lib", 0.75, 0.33, 0.33 },
    ["189:a"] = { "SM Arm", 0.85, 0.38, 0.36 },
    ["189:c"] = { "SM Cath", 0.93, 0.47, 0.44 },
    ["189"] = { "SM", 0.80, 0.36, 0.35 },
    ["129"] = { "RFD", 0.55, 0.62, 0.42 },
    ["47"] = { "RFK", 0.66, 0.60, 0.38 },
    ["90"] = { "Gnomer", 0.45, 0.70, 0.60 },
    ["2959"] = { "Dalaran", 0.62, 0.52, 0.86 },
    ["2998"] = { "Excavation", 0.72, 0.62, 0.44 },
    ["48"] = { "BFD", 0.30, 0.50, 0.72 },
    ["33"] = { "SFK", 0.50, 0.50, 0.66 },
    ["34"] = { "Stockade", 0.58, 0.58, 0.62 },
    ["36"] = { "Deadmines", 0.70, 0.52, 0.40 },
    ["43"] = { "WC", 0.40, 0.68, 0.45 },
    ["2999"] = { "Lordaeron", 0.52, 0.60, 0.52 },
    ["389"] = { "RFC", 0.80, 0.45, 0.30 },
    ["3065"] = { "Thanes", 0.78, 0.66, 0.42 },
}
-- A run this table does not know (a dungeon a later version of the data brings) takes one of these.
local SPARE = { { 0.55, 0.60, 0.70 }, { 0.70, 0.58, 0.50 }, { 0.50, 0.68, 0.62 }, { 0.68, 0.55, 0.68 } }

local function Look(key, instance, name)
    local known = RUNS[key]
    if known then return known[1], { known[2], known[3], known[4] } end
    return name, SPARE[instance % #SPARE + 1]
end

-- The chance that a run gives the piece: one of its bosses at least. nil when a rate is not known.
local function Percent(drops)
    local miss = 1
    for _, drop in ipairs(drops) do
        if not drop.percent then return nil end
        miss = miss * (1 - math.min(100, drop.percent) / 100)
    end
    return (1 - miss) * 100
end

function Dungeons.Lists(state)
    local lists = { { key = "pve", name = ns.L.LIST_RAID } }
    if ns.Ladders.HasList(state.class, state.spec, "weave") then
        lists[#lists + 1] = { key = "weave", name = ns.L.LIST_WEAVE }
    end
    if ns.Rows.AoeList(state.class, state.spec) then
        lists[#lists + 1] = { key = "aoe", name = ns.L.LIST_AOE }
    end
    lists[#lists + 1] = { key = "pvp", name = ns.ListName("pvp") }
    for _, gear in ipairs(ns.db.gearLists) do
        if gear.class == state.class and gear.spec == state.spec then
            lists[#lists + 1] = { key = "gear" .. gear.id, name = gear.name, gear = gear }
        end
    end
    return lists
end

function Dungeons.Selection(state)
    local saved = ns.char.dungeonLists
    return saved and saved[state.class .. ":" .. state.spec] or { [state.list] = true }
end

function Dungeons.ToggleList(state, key)
    local selection = Dungeons.Selection(state)
    selection[key] = not selection[key] or nil
    ns.char.dungeonLists = ns.char.dungeonLists or {}
    ns.char.dungeonLists[state.class .. ":" .. state.spec] = selection
end

-- Combine goals by slot. Preserve two copies requested by one loadout, and promote
-- an alternative to a goal when another selected list calls for that item.
local function TrackedSlots(state, withAlts, otherWeapons)
    local slots, count = {}, 0
    local goalCopies, seenAlt = {}, {}
    for _, slot in ipairs(ns.SLOTS) do slots[slot] = { best = {}, alts = {} } end
    local selection = Dungeons.Selection(state)
    for _, list in ipairs(Dungeons.Lists(state)) do
        if selection[list.key] then
            local ladder, aoe
            if list.key == "aoe" then aoe = ns.Rows.AoeList(state.class, state.spec)
            elseif not list.gear then ladder = ns.Ladders.For(state.class, state.spec, list.key) end
            if ladder or aoe or list.gear then count = count + 1 end
            if count == 1 then
                slots.twoHand = ladder and ladder.twoHand
                if aoe and aoe.main and aoe.main.goals and aoe.main[1] then
                    slots.twoHand = aoe.main[1].partner == 0
                end
            else slots.twoHand = nil end
            local copies = {}
            for _, slot in ipairs(ns.SLOTS) do
                local merged, slotGoals = slots[slot], {}
                -- ahead: the pieces the player has among those this list ranks before the one being added
                local room, ahead = ns.PAIRED[slot] and 2 or 1, 0
                -- The picks of a slot are added best first. unranked: a piece the list gives no place of its own.
                local function Add(id, best, unranked, entry)
                    local suffix = entry and entry.suffix
                    local option = entry and entry.option
                    local key = ns.Items.Ref(id, suffix)
                    local pick = { id = id, suffix = suffix, list = list.key, option = option, bisContext = entry and entry.bisContext,
                        raidEstimate = entry and entry.raidEstimate, raidMeasured = entry and entry.raidMeasured, raidTie = entry and entry.raidTie,
                        healingChoice = entry and entry.healingChoice, healingPartner = entry and entry.healingPartner }
                    if best then
                        slotGoals[id] = true
                        copies[key] = (copies[key] or 0) + 1
                        if copies[key] > (goalCopies[key] or 0) then
                            pick.copy = copies[key]
                            goalCopies[key] = copies[key]
                            table.insert(merged.best, pick)
                        end
                    else
                        local beaten = not option and ahead >= room
                        local seen = seenAlt[key]
                        if not seen then
                            pick.beaten = beaten
                            seenAlt[key] = pick
                            table.insert(merged.alts, pick)
                        elseif not beaten then
                            seen.beaten = false   -- this list still has a use for it
                        end
                    end
                    if not unranked and (best or not option) and ns.Sources.Owned(id, best and copies[key] or nil, suffix) then
                        ahead = ahead + 1
                    end
                end
                if list.gear then
                    for _, entry in ipairs(list.gear.slots[slot] or {}) do Add(entry.id, true) end
                elseif aoe then
                    for _, sample, best in ns.Rows.AoePicks(aoe[slot] or {}, withAlts) do Add(sample[1], best, nil, sample) end
                elseif ladder then
                    local picks = ladder[slot]
                    local goals = ns.Ladders.BestPicks(picks)
                    for _, pick in ipairs(goals) do
                        local goal = pick
                        if pick.raidTie and not ns.Sources.Owned(pick.id, nil, pick.suffix) then
                            for _, peer in ipairs(picks.raidPeers) do
                                if peer.equivalentTo == pick and ns.Sources.Owned(peer.id, nil, peer.suffix) then
                                    goal = peer
                                    break
                                end
                            end
                        end
                        Add(goal.id, true, false, goal)
                    end
                    -- Either item fills the same gear goal, including when alternatives are hidden.
                    if picks.raidPeers then
                        for _, pick in ipairs(ns.Ladders.DisplayPicks(picks, false)) do
                            if pick.raidTie and not slotGoals[pick.id] then Add(pick.id, false, true, pick) end
                        end
                    end
                    for _, id in ipairs(ns.Custom.List(state.class, state.spec, list.key, slot)) do
                        if not slotGoals[id] then Add(id, true, true) end
                    end
                    if not withAlts and picks.outfit and picks.standalone then
                        Add(picks.standalone.id, false, false, picks.standalone)
                    end
                    if withAlts then
                        for _, pick in ipairs(ns.Ladders.DisplayPicks(picks, true)) do
                            if pick ~= goals[1] and pick ~= goals[2] and not pick.raidTie then
                                Add(pick.id, false, ns.Ladders.HasFlag(pick.entry, "x"), pick)
                            end
                        end
                        if otherWeapons then
                            -- Owning a one-hander says nothing about an alternative two-handed loadout.
                            ahead = 0
                            for _, pick in ipairs(ns.Ladders.OtherPicks(picks)) do
                                Add(pick.id, false, true, pick)
                            end
                        end
                    end
                end
            end
        end
    end
    return slots, count, goalCopies
end

local function DungeonRun(first)
    local name = ns.Sources.RunName(first.instance, first.wing)
    local short, color = Look(first.run, first.instance, name)
    return { name = name, short = short, color = color, wing = first.wing,
        noWing = first.wing == nil and ns.Sources.HasWings(first.instance) or nil }
end

-- Dungeons and raids follow the same lists, copies, alternatives and inventory.
-- Each provides its own routes for one item and the display information for one run.
-- Returns the model, number of runs with a goal left, and number of hidden pieces with a route.
function Dungeons.ForRuns(state, dropsFor, newRun, upgradesOnly, otherWeapons)
    local model = { runs = {}, runsByKey = {}, sheet = {}, rows = {}, elsewhere = {}, need = 0, got = 0, hidden = 0 }
    local runCount, hiddenInRuns = 0, 0
    local slots, tracked, goalCopies = TrackedSlots(state, ns:GetOption("listAlts"), otherWeapons)
    model.tracked = tracked
    if tracked == 0 then return model, 0, 0 end
    local byKey, counts = model.runsByKey, {}

    -- aside: a piece the option leaves out. It knows its runs, for the set, and is in none of their lines.
    local function Place(piece, aside)
        local drops = dropsFor(piece.id)
        if not drops then return end
        local perRun, order = {}, {}
        for _, drop in ipairs(drops) do
            if not perRun[drop.run] then
                perRun[drop.run] = {}
                order[#order + 1] = drop.run
            end
            table.insert(perRun[drop.run], drop)
        end
        piece.runs, piece.order = {}, order
        for _, key in ipairs(order) do
            local first = perRun[key][1]
            local run = byKey[key]
            if not run then
                run = newRun(first)
                run.key, run.instance = key, first.instance
                run.entries, run.need, run.got, run.alts = {}, 0, 0, 0
                byKey[key] = run
            end
            local entry = { piece = piece, drops = perRun[key], quest = first.quest }
            entry.percent = not first.quest and Percent(perRun[key]) or nil
            piece.runs[key] = entry
            if not aside then
                if not run.entries[1] then model.runs[#model.runs + 1] = run end
                run.entries[#run.entries + 1] = entry
                if not piece.best then
                    run.alts = run.alts + 1
                elseif piece.owned then
                    run.got = run.got + 1
                else
                    run.need = run.need + 1
                end
            end
        end
    end

    local function Piece(slot, rank, pick, best)
        return { id = pick.id, suffix = pick.suffix, slot = slot, rank = rank, best = best, option = pick.option, list = pick.list,
            bisContext = pick.bisContext, raidEstimate = pick.raidEstimate, raidMeasured = pick.raidMeasured, raidTie = pick.raidTie,
            healingChoice = pick.healingChoice, healingPartner = pick.healingPartner,
            owned = ns.Sources.Owned(pick.id, pick.copy, pick.suffix),
            source = ns.Items.Get(pick.id) and ns.Sources.Describe(pick.id) or ns.Sources.Manual() }
    end

    local function Hidden(inRun)
        model.hidden = model.hidden + 1
        if inRun then hiddenInRuns = hiddenInRuns + 1 end
    end

    local function Slot(slot, capacity)
        local picks = slots[slot]
        local lines = 0
        local function Line(piece)
            piece.first = lines == 0
            lines = lines + 1
            model.rows[#model.rows + 1] = piece
        end
        for rank = 1, math.max(capacity, #picks.best) do
            local pick = picks.best[rank]
            if pick then
                local piece = Piece(slot, rank, pick, true)
                local aside = upgradesOnly and piece.owned
                Place(piece, aside)
                model.sheet[#model.sheet + 1] = piece
                if aside then Hidden(piece.runs) else Line(piece) end
                if not piece.runs then
                    if not aside then
                        local category = piece.source.category
                        local entry = counts[category] or { category = category, count = 0, list = piece.list }
                        entry.count = entry.count + 1
                        counts[category] = entry
                    end
                elseif piece.owned then
                    model.got = model.got + 1
                else
                    model.need = model.need + 1
                end
            else
                table.insert(model.sheet, { slot = slot, rank = rank, twoHand = slot == "off" and slots.twoHand or nil })
            end
        end
        local rank = 0
        for _, alt in ipairs(picks.alts) do
            -- a goal of another list has its line among the best picks
            if not goalCopies[ns.Items.Ref(alt.id, alt.suffix)] then
                local piece = Piece(slot, rank + 1, alt, false)
                if upgradesOnly and (alt.beaten or piece.owned) then
                    Hidden(dropsFor(piece.id))
                else
                    rank = rank + 1
                    piece.moot = alt.beaten
                    Place(piece)
                    Line(piece)
                end
            end
        end
    end

    for _, place in ipairs(SHEET) do Slot(place[1], place[2]) end

    for _, run in ipairs(model.runs) do
        if run.need > 0 then runCount = runCount + 1 end
        run.total = #run.entries
        -- the best picks before the alternatives, each in the order of the character sheet
        local ordered = {}
        for _, best in ipairs({ true, false }) do
            for _, entry in ipairs(run.entries) do
                if entry.piece.best == best then ordered[#ordered + 1] = entry end
            end
        end
        run.entries = ordered
    end
    table.sort(model.runs, function(a, b)
        if a.need ~= b.need then return a.need > b.need end
        if a.got ~= b.got then return a.got > b.got end
        if a.alts ~= b.alts then return a.alts > b.alts end
        return a.name < b.name
    end)
    for _, category in ipairs(ns.Sources.CATEGORIES) do
        if counts[category] then
            model.elsewhere[#model.elsewhere + 1] = counts[category]
        end
    end
    return model, runCount, hiddenInRuns
end

function Dungeons.For(state)
    local model, count = Dungeons.ForRuns(state, ns.Sources.Runs, DungeonRun, ns:GetOption("dungeonUpgrades"))
    model.dungeons = count
    return model
end
