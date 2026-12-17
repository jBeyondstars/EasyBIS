local ADDON, ns = ...

--[[
Easy BIS: best-in-slot gear lists for WoW Forever.
Data from ForeverDB.net (https://foreverdb.net), see NOTICE.txt.

This file holds what every other file needs: messages, internal callbacks,
the saved options and the player's class and faction.
]]

local GetMetadata = (C_AddOns and C_AddOns.GetAddOnMetadata) or GetAddOnMetadata
ns.version = (GetMetadata and GetMetadata(ADDON, "Version")) or "dev"

---------------------------------------------------------------------------
-- Messages
---------------------------------------------------------------------------

ns.COLOR = "|cff33d17a"
local PREFIX = ns.COLOR .. "Easy BIS|r: "

function ns:Print(message)
    DEFAULT_CHAT_FRAME:AddMessage(PREFIX .. message)
end

---------------------------------------------------------------------------
-- Internal callbacks
--   OPTION_CHANGED(key, value)   an option was switched, or the phase ("phase"), the number of
--                                alternatives ("altCount") or the faction of the lists ("side") was changed
--   CUSTOM_CHANGED()             an item was added to a list by hand, or taken out (Custom.lua)
--   LOGIN()                      the character is in the world
--   REPUTATION_CHANGED()         the game says the character's reputations changed (Reputation.lua)
---------------------------------------------------------------------------

local listeners = {}

function ns:On(event, callback)
    listeners[event] = listeners[event] or {}
    table.insert(listeners[event], callback)
end

function ns:Fire(event, ...)
    for _, callback in ipairs(listeners[event] or {}) do
        callback(...)
    end
end

---------------------------------------------------------------------------
-- Saved options (EasyBISDB, shared by every character)
---------------------------------------------------------------------------

local DEFAULTS = {
    tooltip = true,        -- BIS lines in item tooltips
    onlyMyClass = false,   -- tooltips: my class only
    alternatives = true,   -- tooltips: the alternatives too, not only the best picks
    altTooltipRanks = true, -- tooltips: show each alternative's position in its slot
    repCompact = true,     -- the window: a reputation's standing without its numbers
    dismissedNotices = {}, -- window notices dismissed for this account, keyed by notice
    unsourced = false,     -- count the items with no known source
    seenOnly = false,      -- count only the items ForeverDB players have seen in Forever
    availableNow = false,  -- the window's checkbox: count only what a player can get today
    raidBuffs = true,      -- assume raid buffs when choosing compatible consumables
    inMyBags = false,      -- mark compatible consumables carried by the player
    highlightEquipped = false,
    pvpRewards = { pve = false, pvp = true }, -- per list: count the PvP rewards (ranks, honor, battlegrounds)
    altCount = 2,          -- picks listed after the best one of a slot, second ring or trinket included
    minimap = true,        -- the button on the minimap
    minimapAngle = 215,    -- where it sits around the minimap, in degrees
    auctionTab = true,     -- the EasyBis tab of the auction house
    lists = { pve = true, pvp = true, aoe = true, weave = true }, -- tooltip visibility, also keyed by "gearN" for named lists
    compact = true,        -- the window: an item or a consumable on one line instead of two
    listAlts = true,       -- the window: the alternatives too, not only the best picks
    dungeonGrid = false,   -- the Dungeons tab: a line per piece and a column per dungeon, instead of a band per dungeon
    dungeonUpgrades = false, -- the Dungeons tab: leave out what the player has, and the alternatives it has better than
    raidGrid = false,      -- the Raids tab: show one row per piece
    raidUpgrades = false,  -- the Raids tab: show only upgrades
    window = {},           -- where the window was left: point, relativePoint, x, y
    windowHeight = 0,      -- its height once resized (0: not resized)
    gearLists = {},        -- named equipment lists, in tab order
    custom = {},           -- the items added by hand (Custom.lua)
}

local function Merge(target, source)
    for key, value in pairs(source) do
        if type(value) == "table" then
            if type(target[key]) ~= "table" then target[key] = {} end
            Merge(target[key], value)
        elseif target[key] == nil then
            target[key] = value
        end
    end
    return target
end

-- Until the saved variables are read, the defaults stand in.
ns.db = Merge({}, DEFAULTS)
-- Per character (EasyBISCharDB): the list mode, phase, and faction the lists are for.
ns.char = {}

-- Saved lists use stable IDs. Hunter 3 is the archived melee Survival profile.
function ns.ActiveSpec(class, spec)
    if class == "HUNTER" and spec == 3 then return 4 end
    return spec
end

local function InitDB()
    if type(EasyBISDB) ~= "table" then EasyBISDB = {} end
    -- version 1.1.0 kept one answer for both lists: it becomes the PvE list's
    if type(EasyBISDB.pvpRewards) == "boolean" then EasyBISDB.pvpRewards = { pve = EasyBISDB.pvpRewards } end
    -- The old PvE tooltip switch also hid AoE and all existing named lists.
    local lists = EasyBISDB.lists
    local migrateHiddenPvE = type(lists) == "table" and lists.pve == false and lists.aoe == nil
    ns.db = Merge(EasyBISDB, DEFAULTS)
    if migrateHiddenPvE then lists.aoe = false end
    -- Older characters saved "gearN" using the original array position.
    local last = ns.db.lastGearId or 0
    for i, gear in ipairs(ns.db.gearLists) do
        gear.id = gear.id or i
        if migrateHiddenPvE then lists["gear" .. gear.id] = false end
        last = math.max(last, gear.id)
    end
    ns.db.lastGearId = last
    if type(EasyBISCharDB) ~= "table" then EasyBISCharDB = {} end
    ns.char = EasyBISCharDB
    ns.char.class, ns.char.spec = nil, nil
end

function ns:GetOption(key)
    return self.db[key] == true
end

-- Switches an on/off option.
function ns:SetOption(key, value)
    value = value and true or false
    if type(DEFAULTS[key]) ~= "boolean" or self.db[key] == value then return end
    self.db[key] = value
    self:Fire("OPTION_CHANGED", key, value)
end

function ns:ListShown(list)
    return self.db.lists[list] ~= false
end

function ns:SetListShown(list, shown)
    if self:ListShown(list) == shown then return end
    self.db.lists[list] = shown
    self:Fire("OPTION_CHANGED", "lists", self.db.lists)
end

-- Whether a list ("pve", "pvp") counts the PvP rewards: the PvP list does and the PvE list does not, until
-- the player says otherwise for that list.
function ns:PvPRewards(list)
    return self.db.pvpRewards[list] == true
end

function ns:SetPvPRewards(list, value)
    value = value and true or false
    if DEFAULTS.pvpRewards[list] == nil or self.db.pvpRewards[list] == value then return end
    self.db.pvpRewards[list] = value
    self:Fire("OPTION_CHANGED", "pvpRewards", value)
end

-- How many picks a slot lists after its best one (the second ring or trinket among them): from
-- ns.ALTERNATIVES to what the data files keep of a ladder (Data\Meta.lua).
function ns.MaxAlternatives()
    local kept = ns.data and ns.data.meta and tonumber(ns.data.meta.alternatives)
    return math.max(ns.ALTERNATIVES, kept or ns.ALTERNATIVES)
end

function ns.Alternatives()
    local count = math.floor(tonumber(ns.db.altCount) or ns.ALTERNATIVES)
    return math.max(ns.ALTERNATIVES, math.min(count, ns.MaxAlternatives()))
end

-- A number out of the range is brought back into it.
function ns:SetAlternatives(count)
    count = math.floor(tonumber(count) or ns.ALTERNATIVES)
    count = math.max(ns.ALTERNATIVES, math.min(count, ns.MaxAlternatives()))
    if count == ns.Alternatives() and self.db.altCount == count then return end
    self.db.altCount = count
    self:Fire("OPTION_CHANGED", "altCount", count)
end

---------------------------------------------------------------------------
-- The player
---------------------------------------------------------------------------

function ns.PlayerClass()
    local _, token = UnitClass("player")
    return token
end

local function DominantTalentBranch()
    local configID
    local specs = C_SpecializationInfo
    if specs and specs.GetActiveSpecGroup and specs.GetCombatConfigIDForSpecGroup then
        local group = specs.GetActiveSpecGroup()
        if group then configID = specs.GetCombatConfigIDForSpecGroup(group) end
    end
    if not configID and C_ClassTalents and C_ClassTalents.GetActiveConfigID then
        configID = C_ClassTalents.GetActiveConfigID()
    end
    local config = configID and C_Traits.GetConfigInfo(configID)
    local treeID = config and config.treeIDs and config.treeIDs[1]
    if not treeID then return end

    -- Forever's talent window displays these groups in branch order.
    local groups = C_Traits.GetGroupDisplayInfoByTreeID(treeID)
    if not groups or #groups ~= 3 then return end
    local groupIDs, branchByGroup = {}, {}
    for branch, group in ipairs(groups) do
        groupIDs[branch] = group.groupID
        branchByGroup[group.groupID] = branch
    end

    local bestBranch, bestPoints = nil, 0
    for _, group in ipairs(C_Traits.GetGroupCurrencyInfo(configID, groupIDs) or {}) do
        local branch = branchByGroup[group.traitNodeGroupID]
        local currency = group.currencyInfos[1]
        if branch and currency then
            if currency.spent > bestPoints then
                bestBranch, bestPoints = branch, currency.spent
            elseif currency.spent == bestPoints then
                bestBranch = nil
            end
        end
    end
    return bestBranch
end

function ns.PlayerSpec(class)
    if not C_Traits then return end
    local ok, branch = pcall(DominantTalentBranch)
    if not ok or not branch then return end
    -- The shared Feral branch opens Easy BIS's cat profile.
    if class == "DRUID" and branch == 2 then return 4 end
    return ns.ActiveSpec(class, branch)
end

-- "a" or "h": the character's faction, as the game says.
function ns.CharacterSide()
    local faction = UnitFactionGroup and UnitFactionGroup("player")
    return faction == "Horde" and "h" or "a"
end

-- "a" or "h": the faction the lists are for, the character's until the player picks the other one. The lists
-- leave out the other faction's items, or show their twin; the tooltips and the reputations follow it too.
function ns.PlayerSide()
    local chosen = ns.char.side
    if chosen == "a" or chosen == "h" then return chosen end
    return ns.CharacterSide()
end

-- "a", "h", or nil for the character's own: picking the character's faction goes back to following it.
function ns:SetSide(side)
    if side ~= "a" and side ~= "h" or side == ns.CharacterSide() then side = nil end
    if side == self.char.side then return end
    local before = ns.PlayerSide()
    self.char.side = side
    if ns.PlayerSide() ~= before then self:Fire("OPTION_CHANGED", "side", ns.PlayerSide()) end
end

-- The content phase the lists stop at: 0 before the raids, 1 and up a phase, 9 everything the data
-- holds. Characters follow the game until they pick a phase. Available now caps that choice.
local function KnownPhase(phase)
    local meta = ns.data and ns.data.meta or {}
    for _, known in ipairs(meta.phases or {}) do
        if known == phase then return true end
    end
    return false
end

local function GamePhase()
    return ns.data and ns.data.meta and ns.data.meta.phase or 0
end

function ns.PhaseAvailable(phase)
    return not ns:GetOption("availableNow") or phase <= GamePhase()
end

function ns.Phase()
    if not KnownPhase(ns.char.phase) or not ns.PhaseAvailable(ns.char.phase) then return GamePhase() end
    return ns.char.phase
end

function ns:SetPhase(phase)
    if not KnownPhase(phase) or not ns.PhaseAvailable(phase) or phase == ns.Phase() then return end
    self.char.phase = phase
    self:Fire("OPTION_CHANGED", "phase", phase)
end

-- Fallback calendar for clients that do not report the weekly PvP cap (_build/ranks.py).
local WEEK = 7 * 24 * 60 * 60
local TOP_RANK = 14
local PVP_RANK_POINTS_FACTION_ID = 2800

-- The week of the season, from 1: how many weekly resets have passed since it began, plus one.
function ns.SeasonWeek()
    local start = ns.data and ns.data.meta and ns.data.meta.seasonStart
    if not start then return 1 end
    local now = GetServerTime()
    local left = C_DateAndTime and C_DateAndTime.GetSecondsUntilWeeklyReset
        and C_DateAndTime.GetSecondsUntilWeeklyReset()
    left = left or (WEEK - (now - start) % WEEK)
    return math.max(1, math.ceil((now + left - start) / WEEK))
end

-- The highest rank a player can have this week.
function ns.RankCap()
    -- Use the same weekly cap as Blizzard's PvP panel.
    local progression = C_MajorFactions and C_MajorFactions.GetMajorFactionProgressionInfo
        and C_MajorFactions.GetMajorFactionProgressionInfo(PVP_RANK_POINTS_FACTION_ID)
    local cap = progression and progression.currentWeekProgressiveMaxLevel
    if cap and cap > 0 and cap <= TOP_RANK then return cap end

    local meta = ns.data and ns.data.meta
    local europe = (GetCurrentRegion and GetCurrentRegion() == 3)
        or (GetCurrentRegionName and GetCurrentRegionName() == "EU")
    local caps = meta and (europe and meta.rankCapsEU or meta.rankCaps)
    if not caps then return TOP_RANK end
    return caps[math.min(ns.SeasonWeek(), #caps)]
end

-- What the lists are filtered on. Two characters with the same key see the same lists. What is available
-- now stops at the week's rank cap and the game's phase (ns.Phase), and leaves out the items of no known
-- source, whatever the options say.
function ns.Filter()
    local availableNow = ns:GetOption("availableNow")
    return {
        side = ns.PlayerSide(),
        unsourced = ns:GetOption("unsourced") and not availableNow,
        seenOnly = ns:GetOption("seenOnly"),
        rankCap = availableNow and ns.RankCap() or nil,
        pvpRewards = { pve = ns:PvPRewards("pve"), pvp = ns:PvPRewards("pvp") },
        phase = ns.Phase(),
        priestSets = ns.char.priestSets,
        tierChoices = ns.char.tierChoices or {},
        alternatives = ns.Alternatives(),
    }
end

-- The options (and the phase) that change what the lists hold: OPTION_CHANGED keys.
ns.FILTER_OPTIONS = { unsourced = true, seenOnly = true, availableNow = true, pvpRewards = true, phase = true, artisanLimit = true,
    side = true, priestSets = true, tierChoices = true,
    altCount = true }

---------------------------------------------------------------------------
-- Startup
---------------------------------------------------------------------------

local events = CreateFrame("Frame")
events:RegisterEvent("ADDON_LOADED")
events:RegisterEvent("PLAYER_LOGIN")
events:SetScript("OnEvent", function(self, event, arg1)
    if event == "ADDON_LOADED" and arg1 == ADDON then
        self:UnregisterEvent("ADDON_LOADED")
        InitDB()
    elseif event == "PLAYER_LOGIN" then
        self:UnregisterEvent("PLAYER_LOGIN")
        ns:Fire("LOGIN")
    end
end)
