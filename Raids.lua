local _, ns = ...

local Raids = {}
ns.Raids = Raids

-- Group size and colour of the opening raids. The items and encounters come
-- from the catalogue, including sources listed after a vendor or another raid.
local RAIDS = {
    [3052] = { size = 10, color = { 0.41, 0.72, 0.56 } },
    [2981] = { size = 20, color = { 0.54, 0.64, 0.89 } },
    [249]  = { size = 40, color = { 0.89, 0.40, 0.32 } },
}

-- The launch inventory includes Forever observations (w, s) and provisional
-- encounter attributions (c). Legacy Classic records alone are outside it.
local EVIDENCE = { c = 1, s = 2, w = 3 }

-- Returns every distinct raid/encounter route available in the selected phase.
-- Applying the phase per route matters for gear already sold before the opening.
function Raids.Drops(id)
    local item = ns.Items.Get(id)
    if not item then return nil end
    local phases, phase = ns.data.raidPhases, ns.Phase()
    local drops, byRoute = {}, {}
    for _, source in ipairs(item.sources) do
        local instance = source.kind == "d" and tonumber(source[2])
        local opens = RAIDS[instance] and phases and phases[instance]
        local origin = source.label
        if opens and opens <= phase and EVIDENCE[origin] then
            local encounter = source[3] or ""
            local key = instance .. ":" .. encounter
            local drop = byRoute[key]
            if not drop then
                drop = { run = tostring(instance), instance = instance, encounter = encounter,
                    boss = ns.RaidEncounterName(encounter) }
                byRoute[key] = drop
                drops[#drops + 1] = drop
            end
            if not drop.origin or EVIDENCE[origin] > EVIDENCE[drop.origin] then
                drop.origin = origin
                local percent = tonumber(source[4])
                drop.percent = percent and percent > 0 and percent or nil
            end
        end
    end
    return drops[1] and drops or nil
end

local function RaidRun(first)
    local raid = RAIDS[first.instance]
    return { name = ns.Sources.RunName(first.instance), color = raid.color, size = raid.size, encounters = {} }
end

local LAST = { Trash = 1, [""] = 2 }

-- Each encounter lists the very same goals and alternatives as the raid, in
-- character-sheet order within each rank. A second route never adds a target
-- to the totals for that piece or makes its other encounter look confirmed.
local function GroupEncounters(run)
    local byEncounter = {}
    for _, entry in ipairs(run.entries) do
        for _, drop in ipairs(entry.drops) do
            local group = byEncounter[drop.encounter]
            if not group then
                group = { key = drop.encounter, name = drop.boss, entries = {} }
                byEncounter[drop.encounter] = group
                run.encounters[#run.encounters + 1] = group
            end
            group.entries[#group.entries + 1] = { piece = entry.piece, drops = { drop }, percent = drop.percent }
        end
    end
    table.sort(run.encounters, function(a, b)
        local left, right = LAST[a.key] or 0, LAST[b.key] or 0
        if left ~= right then return left < right end
        if a.name ~= b.name then return a.name < b.name end
        return a.key < b.key
    end)
end

function Raids.For(state)
    local model, count, hidden = ns.Dungeons.ForRuns(state, Raids.Drops, RaidRun, ns:GetOption("raidUpgrades"), true)
    model.raids, model.hiddenRaid = count, hidden
    for _, run in ipairs(model.runs) do GroupEncounters(run) end
    return model
end
