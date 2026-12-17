local _, ns = ...
local L = ns.L

--[[
Item tooltips say which classes and specs want the item:

    Easy BIS
    (icon) Shaman Enhancement            BiS
    (icon) Warrior Arms, Fury            BiS PvE · Alt 3 PvP
    (icon) Hunter                        Alt 2 PvE

A line per class and status. The spec names are left out when every spec of
the class is on the line. An AoE/Dung membership or a numbered alternative
names each applicable list explicitly. Otherwise PvE and PvP are named when
the two lists disagree. "Alt" is a pick within the "alternatives per slot"
limit. The second ring or trinket counts within that limit, as do weapons
of the other style. An alternative that scores as much as the best pick
reads "BiS". "Added" is an
item the player put in that spec's list by hand (Custom.lua), when the data
does not pick it. The lists are the ones of the character's content phase
(ns.Phase).

A piece the lists pick with a random suffix says so on the plain piece and on
the piece with that suffix, not on the same piece with another one.

  Tooltip.BuildLines(id, link)   { { left, right, r, g, b }, ... }, also used by /easybis item
                                 link: the item's, when its random suffix counts
]]

local Tooltip = {}
ns.Tooltip = Tooltip

-- A delayed leave can arrive after a Blizzard menu has taken the tooltip.
function Tooltip.HideOwned(owner)
    if owner and not (GameTooltip.IsForbidden and GameTooltip:IsForbidden()) and GameTooltip:GetOwner() == owner then
        GameTooltip:Hide()
    end
end

local BIS_COLOR = "|cffffd100"
local ALT_COLOR = "|cffc0c0c0"
local SEPARATOR = " |cff808080·|r "

-- How much a spec wants an item for a list: the highest of its hits counts.
local ADDED, ALT, RECOMMENDED, BIS = 1, 2, 3, 4
local THREAT, MITIGATION = 5, 6
local STANDALONE, SET = 7, 8

local function RankLabel(status)
    local rank = status.rank
    if status.healingChoice then return BIS_COLOR .. ns.Ladders.HealingLabel(status.healingChoice) .. "|r" end
    if rank == SET then return BIS_COLOR .. L.RANK_BIS_SET .. "|r" end
    if rank == STANDALONE then return BIS_COLOR .. L.RANK_BIS_STANDALONE .. "|r" end
    if rank == THREAT then return BIS_COLOR .. L.RANK_THREAT .. "|r" end
    if rank == MITIGATION then return BIS_COLOR .. L.RANK_MITIGATION .. "|r" end
    if rank == BIS then return BIS_COLOR .. (ns.Ladders.RaidRank(status, true) or L.RANK_BIS) .. "|r" end
    if rank == RECOMMENDED then return BIS_COLOR .. L.RANK_RECOMMENDED .. "|r" end
    if rank == ALT then
        if status.accessibleOnly then return ALT_COLOR .. L.PRE_RAID_PAIR .. "|r" end
        local position = status.position and " " .. status.position or ""
        local enchant = status.healingEnchant == "regen" and " · " .. L.HEAL_INSIGHT_NAME or ""
        return ALT_COLOR .. (ns.Ladders.RaidRank(status, false) or L.RANK_ALT) .. position .. enchant .. "|r"
    end
    return ns.COLOR .. L.RANK_CUSTOM .. "|r"
end

local function RankText(status)
    local label = RankLabel(status)
    return status.rollName and (label .. " (" .. status.rollName .. ")") or label
end

local function StatusText(status, lists)
    local first, second = status[lists[1]], status[lists[2]]
    if not (status.aoe or status.weave) and not (first and first.position or second and second.position) then
        local label = first and RankText(first)
        if not lists[2] or (label and second and label == RankText(second)) then
            return label
        end
    end
    local parts = {}
    for _, list in ipairs(lists) do
        if status[list] ~= nil then
            local label = (status.aoe or status.weave) and list == "pve" and L.LIST_RAID or ns.ListName(list)
            parts[#parts + 1] = RankText(status[list]) .. " " .. label
        end
    end
    if status.weave then parts[#parts + 1] = RankText(status.weave) .. " " .. L.LIST_WEAVE end
    if status.aoe then parts[#parts + 1] = RankText(status.aoe) .. " AoE/Dung" end
    return parts[1] and table.concat(parts, SEPARATOR) or nil
end

-- For each spec and list, keep the best status and then the highest-ranked alternative.
local function TrackStatus(perSpec, hit, rank, showPositions, rollName)
    local list = hit.list or "aoe"
    local position = rank == ALT and showPositions and not hit.accessibleOnly and hit.position or nil
    perSpec[hit.class] = perSpec[hit.class] or {}
    local status = perSpec[hit.class][hit.spec] or {}
    perSpec[hit.class][hit.spec] = status
    local previous = status[list]
    if not previous or rank > previous.rank
        or (rank == previous.rank and position and (not previous.position or position < previous.position)) then
        status[list] = { rank = rank, position = position, rollName = rollName, accessibleOnly = hit.accessibleOnly,
            raidEstimate = hit.raidEstimate, raidMeasured = hit.raidMeasured, raidTie = hit.raidTie, healingChoice = hit.healingChoice,
            healingEnchant = hit.healingEnchant }
    end
end

function Tooltip.BuildLines(id, link)
    local suffix = link and ns.Items.SuffixOf(link)
    local hits = ns.Index.ForItem(id)
    local aoeHits = ns:ListShown("aoe") and ns.Index.AoeForItem(id)
    if not hits and not aoeHits then return {} end

    local lists = {}
    for _, list in ipairs(ns.LISTS) do
        if ns:ListShown(list) then lists[#lists + 1] = list end
    end

    local onlyClass = ns:GetOption("onlyMyClass") and ns.PlayerClass() or nil
    local withAlternatives = ns:GetOption("alternatives")
    local showPositions = ns:GetOption("altTooltipRanks")

    local perSpec, memberships = {}, {}
    for _, hit in ipairs(hits or {}) do
        local rank = hit.custom and ADDED or hit.recommended and RECOMMENDED or hit.bis and BIS or ALT
        if hit.bisContext then rank = hit.bisContext == "set" and SET or STANDALONE end
        if hit.option then rank = hit.option.sign == 1 and THREAT or MITIGATION end
        local shown = ns:ListShown(hit.list) and (not onlyClass or hit.class == onlyClass)
            and (not suffix or not hit.suffix or hit.suffix == suffix)
        if shown and hit.listName then
            local r, g, b = ns.ClassColor(hit.class)
            local icon = ns.ClassIcon(hit.class)
            local classSpec = ns.ClassName(hit.class) .. " " .. ns.SpecName(ns.Index.SpecName(hit.class, hit.spec))
            memberships[#memberships + 1] = {
                left = (icon ~= "" and icon .. " " or "") .. classSpec,
                right = hit.listName, r = r, g = g, b = b,
            }
        elseif shown and (rank ~= ALT or (withAlternatives and not hit.beyondAltLimit)) then
            local rollName = not suffix and hit.suffix and ns.Items.Name(id, hit.suffix) or nil
            TrackStatus(perSpec, hit, rank, showPositions, rollName)
        end
    end

    for _, hit in ipairs(aoeHits or {}) do
        if (not onlyClass or hit.class == onlyClass) and (hit.bis or hit.bisContext or withAlternatives) then
            local rank = hit.bis and BIS or ALT
            if hit.bisContext then rank = hit.bisContext == "set" and SET or STANDALONE end
            TrackStatus(perSpec, hit, rank, showPositions)
        end
    end

    local lines = {}
    for _, class in ipairs(ns.CLASSES) do
        local specs = perSpec[class]
        if specs then
            -- specs with the same status share a line, in the order the specs are shown
            local groups, byText = {}, {}
            for _, spec in ipairs(ns.Index.SpecOrder(class)) do
                local text = specs[spec] and StatusText(specs[spec], lists)
                if text then
                    local group = byText[text]
                    if not group then
                        group = { text = text, names = {} }
                        byText[text] = group
                        groups[#groups + 1] = group
                    end
                    group.names[#group.names + 1] = ns.SpecName(ns.Index.SpecName(class, spec))
                end
            end
            local r, g, b = ns.ClassColor(class)
            local icon = ns.ClassIcon(class)
            for _, group in ipairs(groups) do
                local left = (icon ~= "" and icon .. " " or "") .. ns.ClassName(class)
                if #group.names < ns.Index.SpecCount(class) then
                    left = left .. " " .. table.concat(group.names, ", ")
                end
                lines[#lines + 1] = { left = left, right = group.text, r = r, g = g, b = b }
            end
        end
    end
    for _, line in ipairs(memberships) do lines[#lines + 1] = line end
    return lines
end

local function Decorate(tooltip, id, link)
    if type(id) ~= "number" or not ns:GetOption("tooltip") then return end
    -- Restricted content hands out secret values, which must not be used as table keys.
    if issecretvalue and issecretvalue(id) then return end
    if tooltip.IsForbidden and tooltip:IsForbidden() then return end

    if issecretvalue and issecretvalue(link) then link = nil end
    if not link and tooltip.GetItem then
        local ok, _, displayed = pcall(tooltip.GetItem, tooltip)
        if ok and type(displayed) == "string" and not (issecretvalue and issecretvalue(displayed))
            and tonumber(displayed:match("item:(%d+)")) == id then link = displayed end
    end
    local lines = Tooltip.BuildLines(id, link)
    local cost = not Tooltip.skipPvPCost and ns.Sources.PvPCost(id)
    if not lines[1] and not cost then return end
    tooltip:AddLine(" ")
    tooltip:AddLine(ns.COLOR .. L.ADDON_TITLE .. "|r")
    for _, line in ipairs(lines) do
        tooltip:AddDoubleLine(line.left, line.right, line.r, line.g, line.b, 1, 1, 1)
    end
    if cost then
        for _, costLine in ipairs(ns.Sources.CostLines(cost)) do
            tooltip:AddLine(costLine, 1, 0.82, 0, true)
        end
    end
end

local errorReported = false

-- A tooltip must never break because of Easy BIS: report the first error, then stay quiet.
local function SafeDecorate(tooltip, id, link)
    local ok, message = pcall(Decorate, tooltip, id, link)
    if ok or errorReported then return end
    errorReported = true
    ns:Print(tostring(message))
end

local function Install()
    if TooltipDataProcessor and TooltipDataProcessor.AddTooltipPostCall and Enum and Enum.TooltipDataType
        and Enum.TooltipDataType.Item then
        TooltipDataProcessor.AddTooltipPostCall(Enum.TooltipDataType.Item, function(tooltip, data)
            SafeDecorate(tooltip, data and data.id, data and data.hyperlink)
        end)
        return
    end
    -- Older tooltip API
    for _, name in ipairs({ "GameTooltip", "ItemRefTooltip", "ShoppingTooltip1", "ShoppingTooltip2" }) do
        local tooltip = _G[name]
        if tooltip and tooltip.HookScript then
            tooltip:HookScript("OnTooltipSetItem", function(self)
                local _, link = self:GetItem()
                SafeDecorate(self, link and tonumber(link:match("item:(%d+)")), link)
            end)
        end
    end
end

Install()
