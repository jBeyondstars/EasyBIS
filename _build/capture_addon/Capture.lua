local _, ns = ...

--[[
Easy BIS capture: a developer's tool, not a part of the published addon.

ForeverDB's data lacks the healing and spell damage of most caster weapons
(Easy BIS, _build/corrections.py). This reads the tooltip of every item
listed in Ids.lua as the game shows it and keeps the text in
EasyBISCaptureDB, which `python -I _build/build.py --check-capture` compares
with the data and `--import-capture` turns into corrections. It is installed
next to Easy BIS by `python -I _build/build.py --capture-tool`, which also
writes Ids.lua.

  /ebiscapture          read the items not read yet (goes on where it stopped)
  /ebiscapture all      forget what was read and start again
  /ebiscapture suffixes read the random suffixes only, and leave the plain tooltips as they are
  /ebiscapture stop     stop
  /ebiscapture status   say where it is

The game gets an item's data from the server when it is asked for, and it
does not always answer: on 2026-11-15 two runs that asked for 8,600 items got
nothing back for half an hour, and a third, an hour later, got them all at 32
a second. The cause is not known. Nor does it ever answer for an item it
does not have, though the client's own table lists it: on 2026-11-18 and
2026-11-19 every capture stopped on such items, so Ids.lua puts the groups
they are in last (capture.ORDER). So only a few items are waited for at a
time, and a few asked for per second. When nothing has arrived for STALL
seconds the capture says so, waits and tries again; after GIVE_UP seconds of
silence it stops by itself. What was read is kept: /ebiscapture goes on from
there, later.

The saved variable is plain text, so the generator reads it without running it:
  EasyBISCaptureDB = {
      meta = "format|game version|build|locale|date",
      items = { [item id] = "line\nline\n...\n#use spell\tname\tdescription\n#stats KEY=value;KEY=value" },
      missing = "id id id",        -- the items of the list that were not read
      absent = "id id id",         -- of those, the ones the game's own item table does not list: not asked for
      sample = "asked:answered",   -- a few of the absent ones were asked for all the same, as a check
      log = "hour clock:read:asked:unanswered:quiet ...",   -- how the game answered, every LOG seconds
  }
A line is a tooltip line: its left text, then a tab and its right text when it
has one. The stats are the game's own item stat table (C_Item.GetItemStats).
The #use line is there for an item that casts a spell when used, when the game
says which: what a consumable does is that spell's description.

Opening the window of a vendor who takes something else than money keeps what
it shows, without a command. `python -I _build/build.py --import-prices` lays
that over _build/corrections/costs.json. In the same saved variable:
  vendors = { ["v<npc id>"] = "format|game version|build|locale|date|vendor's name\n<row>\n<row>..." }
A row is: item id, tab, name, tab, price in copper, tab, what else it costs, by
semicolons: i<item id>:<amount>, c<currency id>:<amount>, or n<name>:<amount>
when the game gives nothing but a name. A window may show a class only what it
can use, so the rows read in one game build add up from one window to the next.

A vendor's window also keeps the reputation each row asks of the buyer, once
one row asks for one: on Forever the Alterac and Warsong quartermasters ask for
a standing their pieces do not carry, and only the tooltip of the window's row
says it.
  asks = { ["a<npc id>"] = "format|game version|build|locale|date|vendor's name\n<row>\n<row>..." }
A row is: item id, tab, "<faction> - <standing>" as the tooltip writes it after
"Requires ", or nothing when it asks for none.

/ebiscapture also reads the random suffixes ("Master's Hat of Frozen Wrath") of
the pieces Ids.lua names with the bonus ids each can roll (ns.suffixes;
_build/random_suffix.py says where they come from). On Forever a suffix is a
bonus id of the item's link, the fourteenth field giving how many follow:
"item:<id>::::::::::::1:<bonus>". The game describes such a link once it has the
plain item's data, so a piece is asked for once and its suffixes are read from
the client. In the same saved variable, next to the items and apart from them:
  suffixes = { ["s<item id>"] = "format|game version|build|locale|date
      #base quality\titem level\trequired level\tslot (INVTYPE_...)\titem class\tsubclass\tbinding
      <the plain tooltip's lines>
      #stats KEY=value;KEY=value
      #suffix <bonus id>
      <the lines of the tooltip with that suffix>
      #stats KEY=value;KEY=value
      ...
      #silent <bonus id> <bonus id>" }    -- the ones the game showed no other name for
  suffixCheck = "<row>\n<row>..."   -- the pieces the player has with such a suffix: the item string of its own link,
      tab, its name, tab, its stats, tab, the stats of the link made here: the two have to be the same
  suffixFailed = "<link>\n<its lines>"   -- what the game showed for a link it did not take
]]

local FORMAT = 1
local VENDOR_FORMAT = 1
local SUFFIX_FORMAT = 1
local VENDOR_TRIES = 8    -- times a window is read again while the game fetches what it shows
local VENDOR_WAIT = 0.5   -- seconds between two of them
local STEP = 0.25     -- seconds between two steps
local WINDOW = 8      -- items asked for and not answered yet, at most
local ASKS = 3        -- items asked for per step, at most: 12 a second
local LOOK = 40       -- items looked at per step, at most: the ones the game has already are read at once
local TIMEOUT = 12    -- seconds an item is waited for before another takes its place
local STALL = 45      -- seconds without anything read after which the game is taken not to answer
local QUIET = { 15, 30, 60, 120 }   -- seconds waited before trying again, longer each time
local GIVE_UP = 300   -- seconds without anything read after which the capture stops
local RETRY = 200     -- items not answered for that are asked for once more at the end, when no more than this
local SAMPLE = 16     -- items the game's table does not list that are asked for all the same
local SAY = 30        -- seconds between two progress lines
local LOG = 10        -- seconds between two entries of the log
local SUFFIX_TRIES = 8 -- steps a piece's suffixes are read again while the game shows no name for some of them
local BURST = 120     -- suffixes read per step, at most
local SPELL_TRIES = 8 -- steps an item waits for the description of the spell it casts, at most: 2 seconds

local PREFIX = "|cff33ff99Easy BIS capture|r: "

local function Say(text)
    print(PREFIX .. text)
end

---------------------------------------------------------------------------
-- Reading one item
---------------------------------------------------------------------------

local GetInfo = (C_Item and C_Item.GetItemInfo) or GetItemInfo
local GetInstant = (C_Item and C_Item.GetItemInfoInstant) or GetItemInfoInstant
local IsCached = C_Item and C_Item.IsItemDataCachedByID

-- A piece of text the tooltip may hand out (the game hides some values in combat).
local function Text(value)
    if issecretvalue and issecretvalue(value) then return nil end
    if type(value) ~= "string" or value == "" then return nil end
    return (value:gsub("[\r\n\t]+", " "))
end

local function Join(left, right)
    left, right = Text(left), Text(right)
    if not left then return nil end
    return right and (left .. "\t" .. right) or left
end

local scanner

-- The tooltip's lines through a hidden tooltip, for a client without C_TooltipInfo.
local function ScannedLines(link)
    local lines = {}
    if not scanner then
        scanner = CreateFrame("GameTooltip", "EasyBISCaptureTooltip", nil, "GameTooltipTemplate")
    end
    scanner:SetOwner(WorldFrame, "ANCHOR_NONE")
    scanner:ClearLines()
    if not pcall(scanner.SetHyperlink, scanner, link) then return lines end
    for index = 1, scanner:NumLines() do
        local left = _G["EasyBISCaptureTooltipTextLeft" .. index]
        local right = _G["EasyBISCaptureTooltipTextRight" .. index]
        local line = Join(left and left:GetText(), right and right:GetText())
        if line then lines[#lines + 1] = line end
    end
    scanner:Hide()
    return lines
end

-- The lines one of C_TooltipInfo's functions gives for an item id or a link.
local function InfoLines(reader, what)
    local lines = {}
    local ok, data = pcall(reader, what)
    if ok and type(data) == "table" and type(data.lines) == "table" then
        for _, entry in ipairs(data.lines) do
            local line = Join(entry.leftText, entry.rightText)
            if line then lines[#lines + 1] = line end
        end
    end
    return lines
end

local function TooltipLines(id)
    if C_TooltipInfo and C_TooltipInfo.GetItemByID then return InfoLines(C_TooltipInfo.GetItemByID, id) end
    return ScannedLines("item:" .. id)
end

local function LinkLines(link)
    if C_TooltipInfo and C_TooltipInfo.GetHyperlink then return InfoLines(C_TooltipInfo.GetHyperlink, link) end
    return ScannedLines(link)
end

-- "KEY=value;KEY=value", the keys in order: the game's own stat table for an item's link.
local function Stats(link)
    local stats
    if C_Item and C_Item.GetItemStats then
        local ok, result = pcall(C_Item.GetItemStats, link)
        if ok and type(result) == "table" then stats = result end
    end
    if not stats and GetItemStats then
        local ok, result = pcall(GetItemStats, link)
        if ok and type(result) == "table" then stats = result end
    end
    local out = {}
    for key, value in pairs(stats or {}) do
        if type(key) == "string" and type(value) == "number" then
            out[#out + 1] = key .. "=" .. value
        end
    end
    table.sort(out)
    return table.concat(out, ";")
end

-- The item an entry of the list is about: an id below zero stands for the item's random suffixes.
local function Item(entry)
    return entry < 0 and -entry or entry
end

-- Whether the game's own item table lists the item. It answers at once, without the server.
local function Listed(id)
    if not GetInstant then return true end
    local ok, known = pcall(GetInstant, id)
    return not ok or known ~= nil
end

-- Whether the game has the item's data. GetItemInfo sends a request of its own for an item the
-- game does not have, so it is only used on an item that was asked for (`asked`).
local function Loaded(id, asked)
    if IsCached then
        local ok, cached = pcall(IsCached, id)
        if ok then return cached == true end
    end
    if asked and GetInfo then
        local ok, name = pcall(GetInfo, id)
        return ok and name ~= nil
    end
    return false
end

local function Ask(id)
    if C_Item and C_Item.RequestLoadItemDataByID then
        pcall(C_Item.RequestLoadItemDataByID, id)
    elseif GetInfo then
        pcall(GetInfo, id)
    end
end

local GetSpell = (C_Item and C_Item.GetItemSpell) or GetItemSpell
local Describe = (C_Spell and C_Spell.GetSpellDescription) or GetSpellDescription
local LoadSpell = C_Spell and C_Spell.RequestLoadSpellData
local spellTries = {}

-- The "#use" line of an item that casts a spell, or nil; and false while the description is on its way.
local function UseLine(id)
    if not GetSpell then return nil, true end
    local ok, name, spell = pcall(GetSpell, id)
    if not ok or type(spell) ~= "number" then return nil, true end
    local description
    if Describe then
        local done, text = pcall(Describe, spell)
        description = done and Text(text) or nil
    end
    if not description and Describe then
        spellTries[id] = (spellTries[id] or 0) + 1
        if spellTries[id] <= SPELL_TRIES then
            if LoadSpell then pcall(LoadSpell, spell) end
            return nil, false
        end
    end
    return "#use " .. spell .. "\t" .. (Text(name) or "") .. "\t" .. (description or ""), true
end

-- Keeps the item's tooltip; false while the game shows nothing but a name, or has not said yet what the
-- spell it casts does.
local function Read(id)
    local lines = TooltipLines(id)
    if #lines < 2 then return false end
    local use, ready = UseLine(id)
    if not ready then return false end
    if use then lines[#lines + 1] = use end
    EasyBISCaptureDB.items[id] = table.concat(lines, "\n") .. "\n#stats " .. Stats("item:" .. id)
    spellTries[id] = nil
    return true
end

-- "version|build|locale": the game a reading holds for.
local function GameLabel()
    local version, build = GetBuildInfo()
    return table.concat({ version or "?", build or "?", GetLocale and GetLocale() or "?" }, "|")
end

---------------------------------------------------------------------------
-- Reading the random suffixes of one item
---------------------------------------------------------------------------

local suffixes        -- [item id] = { bonus id, ... }, from Ids.lua
local suffixOrder     -- the item ids, in Ids.lua's order

-- Ids.lua writes a line per group of pieces that can roll the same ones: "id id id|bonus bonus bonus".
local function Suffixes()
    if suffixes then return suffixes, suffixOrder end
    suffixes, suffixOrder = {}, {}
    for pieces, rolls in (ns.suffixes or ""):gmatch("([%d ]+)|([%d ]+)") do
        local bonuses = {}
        for bonus in rolls:gmatch("%d+") do bonuses[#bonuses + 1] = tonumber(bonus) end
        for text in pieces:gmatch("%d+") do
            local id = tonumber(text)
            suffixes[id] = bonuses
            suffixOrder[#suffixOrder + 1] = id
        end
    end
    return suffixes, suffixOrder
end

local function SuffixLink(id, bonus)
    return "item:" .. id .. (":"):rep(12) .. "1:" .. bonus
end

-- Whether the saved variable holds every suffix of the piece, read in this game.
local function SuffixesHeld(id)
    local db = EasyBISCaptureDB
    local kept = type(db) == "table" and type(db.suffixes) == "table" and db.suffixes["s" .. id]
    if type(kept) ~= "string" or kept:match("^" .. SUFFIX_FORMAT .. "|([^|]*|[^|]*|[^|]*)|") ~= GameLabel() then
        return false
    end
    local held = {}
    for bonus in kept:gmatch("\n#suffix (%d+)") do held[tonumber(bonus)] = true end
    for bonus in (kept:match("\n#silent ([%d ]+)") or ""):gmatch("%d+") do held[tonumber(bonus)] = true end
    for _, bonus in ipairs(Suffixes()[id]) do
        if not held[bonus] then return false end
    end
    return true
end

-- What the game's item table says of a piece, which an item ForeverDB's data lacks has to take from here.
local function BaseLine(id)
    local quality, level, required, slot, class, subclass, binding, _
    if GetInfo then
        local ok, _, _, q, l, r, _, _, _, s, _, _, c, sub, b = pcall(GetInfo, id)
        if ok then quality, level, required, slot, class, subclass, binding = q, l, r, s, c, sub, b end
    end
    local function Value(value) return value ~= nil and tostring(value) or "" end
    return "#base " .. table.concat({ Value(quality), Value(level), Value(required), Value(slot), Value(class),
        Value(subclass), Value(binding) }, "\t")
end

local reading = {}   -- [item id] = { base, name, found = { [bonus] = text }, left = { bonus, ... }, again, tries, count }
local burst          -- suffixes that may still be read in this step

-- Keeps the piece's tooltip with each of its suffixes; false while some are still to read. A suffix the game
-- shows no other name for than the plain item's is read again for a while, then noted as silent.
-- The second value is how many it kept.
local function ReadSuffixes(id)
    local state = reading[id]
    if not state then
        local lines = TooltipLines(id)
        if #lines < 2 then return false end
        state = { name = lines[1], found = {}, left = {}, again = {}, tries = 0, count = 0,
            base = BaseLine(id) .. "\n" .. table.concat(lines, "\n") .. "\n#stats " .. Stats("item:" .. id) }
        for index, bonus in ipairs(Suffixes()[id]) do state.left[index] = bonus end
        reading[id] = state
    end
    while #state.left > 0 do
        if burst <= 0 then return false end
        burst = burst - 1
        local bonus = table.remove(state.left)
        local link = SuffixLink(id, bonus)
        local lines = LinkLines(link)
        if #lines >= 2 and lines[1] ~= state.name then
            state.found[bonus] = table.concat(lines, "\n") .. "\n#stats " .. Stats(link)
            state.count = state.count + 1
        else
            state.again[#state.again + 1] = bonus
            state.failed = link .. "\n" .. table.concat(lines, "\n")
        end
    end
    if #state.again > 0 and state.tries < SUFFIX_TRIES then
        state.tries = state.tries + 1
        state.left, state.again = state.again, {}
        return false
    end
    reading[id] = nil
    local db = EasyBISCaptureDB
    if state.failed then db.suffixFailed = state.failed end
    if state.count == 0 then return true, 0 end   -- nothing to keep: a later run asks again
    local parts = { SUFFIX_FORMAT .. "|" .. GameLabel() .. "|" .. date("%Y-%m-%d %H:%M"), state.base }
    for _, bonus in ipairs(Suffixes()[id]) do
        if state.found[bonus] then parts[#parts + 1] = "#suffix " .. bonus .. "\n" .. state.found[bonus] end
    end
    if #state.again > 0 then
        table.sort(state.again)
        parts[#parts + 1] = "#silent " .. table.concat(state.again, " ")
    end
    db.suffixes[("s%d"):format(id)] = table.concat(parts, "\n")
    return true, state.count
end

-- The links of the pieces the player wears or carries.
local function OwnLinks()
    local links = {}
    local function Add(reader, ...)
        local ok, link = pcall(reader, ...)
        if ok and type(link) == "string" then links[#links + 1] = link end
    end
    if GetInventoryItemLink then
        for slot = 1, 19 do Add(GetInventoryItemLink, "player", slot) end
    end
    local Slots = (C_Container and C_Container.GetContainerNumSlots) or GetContainerNumSlots
    local LinkOf = (C_Container and C_Container.GetContainerItemLink) or GetContainerItemLink
    if Slots and LinkOf then
        for bag = 0, 4 do
            for slot = 1, Slots(bag) or 0 do Add(LinkOf, bag, slot) end
        end
    end
    return links
end

-- The player's own pieces with a suffix of the list against the links made here: the stats have to be the same.
-- How many there are, and how many are.
local function CheckOwned()
    local rows, same = {}, 0
    for _, link in ipairs(OwnLinks()) do
        local text = link:match("(item:[%-%d:]+)")
        local fields, id = {}, text and tonumber(text:match("^item:(%d+)"))
        for field in ((text or "") .. ":"):gmatch("([^:]*):") do fields[#fields + 1] = field end
        for index = 1, tonumber(fields[14]) or 0 do
            local bonus = tonumber(fields[14 + index])
            for _, roll in ipairs(Suffixes()[id] or {}) do
                if roll == bonus then
                    -- without the enchant and the gems, which are not the piece's own
                    local bare = text:gsub("^(item:%d+):[^:]*:[^:]*:[^:]*:[^:]*:[^:]*", "%1:::::")
                    local own, made = Stats(bare), Stats(SuffixLink(id, bonus))
                    if own == made then same = same + 1 end
                    rows[#rows + 1] = table.concat({ text, link:match("%[(.-)%]") or "", own, made }, "\t")
                end
            end
        end
    end
    EasyBISCaptureDB.suffixCheck = table.concat(rows, "\n")
    return #rows, same
end

---------------------------------------------------------------------------
-- Going through the list, a few items at a time
---------------------------------------------------------------------------

-- Reads what an entry of the list stands for; false while the game has not said all of it.
local function ReadEntry(entry)
    if entry > 0 then return Read(entry) end
    return ReadSuffixes(-entry)
end

--[[ The capture under way:
  ids      the whole list, nil when only the suffixes are read
  absent   the ones the game's table does not list
  queue    what is gone through now, `next` the place in it, `stage` "list", "again" or "sample"
  out      { id, when asked } of the items asked for and waited for
  later    the items not answered for
  clock    seconds of capture, out of combat  wait     seconds to the next step
  heard    when something was last read (or the capture last started asking); answer: the same, kept
           through the waits, for GIVE_UP
  quiet    0 while the game answers, else the place in QUIET; hold: the clock at which to try again
  read, asked, lost   items read, asked for, not answered for
  pieces, variants    pieces whose suffixes were read (they count as read too), and how many suffixes; suffixed: whether
                      the list had any to read
An entry of the list is an item id, or the same id below zero: the piece's suffixes.
]]
local run
local driver = CreateFrame("Frame")
local SILENT = "stopped, the game does not answer"

local function Count(items)
    local count = 0
    for _ in pairs(items) do count = count + 1 end
    return count
end

local function Duration(seconds)
    if seconds > 90 then return math.ceil(seconds / 60) .. " minutes" end
    return math.ceil(seconds) .. " seconds"
end

local function Log()
    EasyBISCaptureDB.log = EasyBISCaptureDB.log .. (" %d:%d:%d:%d:%d"):format(
        math.floor(run.clock), run.read, run.asked, run.lost, run.quiet)
end

local function Finish(why)
    driver:SetScript("OnUpdate", nil)
    local db = EasyBISCaptureDB
    Log()
    if run.before then db.sample = #run.queue .. ":" .. (run.read - run.before) end
    if run.suffixed then
        local held, unheld = 0, 0
        for _, id in ipairs(select(2, Suffixes())) do
            if SuffixesHeld(id) then held = held + 1 else unheld = unheld + 1 end
        end
        Say(("random suffixes: %d read now on %d pieces; %d pieces in all, %d not read."):format(
            run.variants, run.pieces, held, unheld))
        local owned, same = CheckOwned()
        if owned > 0 then
            Say(("check: you have %d pieces with one of these suffixes, %d with the same stats as read here."):format(
                owned, same))
        end
    end
    if not run.ids then
        Say(why .. ": type /reload to save.")
        if why ~= "done" then Say("To go on: /ebiscapture suffixes again later.") end
        run = nil
        return
    end
    local missing = {}
    for _, id in ipairs(run.ids) do
        if not db.items[id] then missing[#missing + 1] = id end
    end
    table.sort(missing)
    db.missing = table.concat(missing, " ")
    Say(("%s: %d items read now, %d in all, %d not read."):format(
        why, run.read - run.pieces, Count(db.items), #missing))
    if why == SILENT then
        Say("What was read is kept. Type /reload to save. To go on: /ebiscapture again later.")
    else
        Say("Type /reload to save, then run: python -I _build/build.py --check-capture")
    end
    run = nil
end

-- The list is gone through: the items not answered for once more when they are few, then a few of
-- the items the game's table does not list, to learn whether that table can be trusted.
local function Next()
    if run.quiet > 0 then   -- the list ended while the game was not answering
        Finish(SILENT)
        return
    end
    if run.stage == "list" and #run.later > 0 and #run.later <= RETRY then
        run.stage = "again"
        run.queue, run.later, run.next = run.later, {}, 1
        Say(("%d items were not answered for: asking once more."):format(#run.queue))
    elseif run.stage ~= "sample" and #run.absent > 0 then
        run.stage = "sample"
        run.queue, run.next, run.before = {}, 1, run.read
        local count = math.min(SAMPLE, #run.absent)
        for index = 1, count do
            run.queue[index] = run.absent[math.floor((index - 1) * #run.absent / count) + 1]
        end
    else
        Finish("done")
        return
    end
    run.heard = run.clock
end

-- Reads an entry the game has the data of, and counts it.
local function Take(entry)
    local done, variants = ReadEntry(entry)
    if not done then return false end
    run.read = run.read + 1
    if entry < 0 then
        run.pieces, run.variants = run.pieces + 1, run.variants + variants
    end
    return true
end

local function Step()
    local now = run.clock
    burst = BURST
    -- what was asked for: read what has arrived, let go of what was waited for too long
    local waiting = {}
    for _, entry in ipairs(run.out) do
        local id = entry[1]
        if Loaded(Item(id), true) and Take(id) then
            run.heard, run.answer = now, now
            if run.quiet > 0 then
                run.quiet = 0
                Say("the game answers again.")
            end
        elseif now - entry[2] >= TIMEOUT then
            run.later[#run.later + 1] = id
            run.lost = run.lost + 1
        else
            waiting[#waiting + 1] = entry
        end
    end
    run.out = waiting

    if run.hold then
        if now < run.hold then return end
        run.hold, run.heard = nil, now
    end

    -- nothing has arrived for a while: wait before asking again, longer each time, then stop
    if run.stage ~= "sample" and now - run.heard >= STALL then
        local silence = math.floor(now - run.answer)
        local pause = QUIET[math.min(run.quiet + 1, #QUIET)]
        if silence + pause >= GIVE_UP then
            Finish(SILENT)
            return
        end
        for _, entry in ipairs(run.out) do run.later[#run.later + 1] = entry[1] end
        run.lost, run.out = run.lost + #run.out, {}
        run.quiet = math.min(run.quiet + 1, #QUIET)
        run.hold = now + pause
        Say(("the game has not answered for %d seconds (%d read so far): trying again in %d seconds."):format(
            silence, run.read, pause))
        return
    end

    local looked, asked = 0, 0
    while #run.out < WINDOW and asked < ASKS and looked < LOOK and run.next <= #run.queue do
        local id = run.queue[run.next]
        run.next = run.next + 1
        looked = looked + 1
        local loaded = Loaded(Item(id))
        if loaded and Take(id) then   -- the game had it already: nothing to ask for
            run.heard, run.answer = now, now
        else
            if not (loaded and id < 0) then Ask(Item(id)) end   -- suffixes still to read need nothing from the server
            asked = asked + 1
            run.asked = run.asked + 1
            run.out[#run.out + 1] = { id, now }
        end
    end
    if run.next > #run.queue and #run.out == 0 then Next() end
end

local function Progress()
    local now = run.clock
    local pace = (run.read - run.saidRead) / (now - run.said)   -- items a second since the last line
    local left = #run.queue - run.next + 1 + #run.out
    run.said, run.saidRead = now, run.read
    if pace > 0 then
        Say(("%d read, %d to go: %d a minute, about %s left."):format(
            run.read, left, math.floor(pace * 60 + 0.5), Duration(left / pace)))
    else
        Say(("%d read, %d to go: nothing came in the last %d seconds."):format(run.read, left, SAY))
    end
end

local function OnUpdate(_, elapsed)
    if InCombatLockdown and InCombatLockdown() then   -- the game hides tooltip values there
        if not run.combat then
            run.combat = true
            Say("in combat: waiting for its end.")
        end
        return
    end
    run.combat = nil
    if elapsed > 1 then elapsed = 1 end   -- a loading screen is not a silence of the game
    run.clock = run.clock + elapsed
    run.wait = run.wait - elapsed
    if run.wait > 0 then return end
    run.wait = STEP
    Step()
    if not run then return end
    if run.clock - run.logged >= LOG then
        run.logged = run.clock
        Log()
    end
    if run.clock - run.said >= SAY and not run.hold then Progress() end
end

local function Ids()
    local ids = {}
    for id in (ns.ids or ""):gmatch("%d+") do ids[#ids + 1] = tonumber(id) end
    return ids
end

-- The list: the plain tooltips still to read, with the suffixes still to read before the pieces the lists leave
-- out (ns.suffixesAfter), which the server may stay silent on.
-- The queue, the plain items the game's table does not list, how many plain tooltips are held, the plain list.
local function List(db, plain)
    local queue, absent, kept, ids = {}, {}, 0, plain and Ids() or {}
    local _, pieces = Suffixes()
    local placed = false
    local function AddSuffixes()
        placed = true
        for _, id in ipairs(pieces) do
            if Listed(id) and not SuffixesHeld(id) then queue[#queue + 1] = -id end
        end
    end
    for index, id in ipairs(ids) do
        if index > (ns.suffixesAfter or #ids) and not placed then AddSuffixes() end
        if db.items[id] then
            kept = kept + 1
        elseif Listed(id) then
            queue[#queue + 1] = id
        else
            absent[#absent + 1] = id
        end
    end
    if not placed then AddSuffixes() end
    return queue, absent, kept, ids
end

-- only: read the suffixes and nothing else. The plain tooltips, and what the saved variable says of them, stay as
-- they are, whatever build they were read in: each piece's suffixes carry their own.
local function Start(again, only)
    if run then
        Say("already reading. /ebiscapture stop to stop.")
        return
    end
    if InCombatLockdown and InCombatLockdown() then
        Say("not in combat: the game hides tooltip values there.")
        return
    end
    local game = GameLabel()
    local db = EasyBISCaptureDB
    local same = type(db) == "table" and type(db.items) == "table" and type(db.meta) == "string"
        and db.meta:match("^%d+|(.*)|[^|]*$") == game
    if only and type(db) ~= "table" then db = {} end
    if not only and (again or not same) then   -- another game build: its tooltips may have changed. What the vendors'
        -- windows showed stays, and the suffixes: each row is kept with the build it was read in.
        db = { items = {}, vendors = type(db) == "table" and db.vendors or nil,
               asks = type(db) == "table" and db.asks or nil,
               suffixes = not again and type(db) == "table" and db.suffixes or nil }
    end
    if type(db.items) ~= "table" then db.items = {} end
    if type(db.suffixes) ~= "table" then db.suffixes = {} end
    if not only then
        db.meta = table.concat({ FORMAT, game, date("%Y-%m-%d %H:%M") }, "|")
        db.missing = ""
    end
    db.log = (type(db.log) == "string" and #db.log < 20000 and (db.log .. "\n") or "") .. date("%H:%M")
    EasyBISCaptureDB = db

    local queue, absent, kept, ids = List(db, not only)
    reading, burst = {}, BURST
    -- the game's table is of no help in this game: every item is asked for. What was read already counts
    -- for the table, or a list that grew after a whole capture would ask again for what the game lacks.
    if #absent > #queue + kept then
        for _, id in ipairs(absent) do queue[#queue + 1] = id end
        absent = {}
    end
    local sorted = {}
    for index, id in ipairs(absent) do sorted[index] = id end
    table.sort(sorted)
    if not only then db.absent = table.concat(sorted, " ") end
    if #queue == 0 and only then
        Say(#select(2, Suffixes()) == 0 and "Ids.lua names no piece with a random suffix: install the tool again."
            or "the random suffixes of every piece the game lists are read already.")
        return
    end
    if #queue == 0 then
        Say(("every item of the list is read already%s. /ebiscapture all starts again."):format(
            #absent > 0 and (", but for " .. #absent .. " the game's item table does not list") or ""))
        return
    end
    local suffixed = false
    for _, entry in ipairs(queue) do suffixed = suffixed or entry < 0 end
    run = { ids = not only and ids or nil, suffixed = suffixed, pieces = 0, variants = 0, queue = queue, next = 1,
            out = {}, later = {}, absent = absent, stage = "list",
            clock = 0, wait = 0, heard = 0, answer = 0, quiet = 0, said = 0, saidRead = 0, logged = 0,
            read = 0, asked = 0, lost = 0 }
    Say(("reading %d items, a few at a time, about %s if the game answers well. A line says where it is "
        .. "every %d seconds. Stay out of combat."):format(#queue, Duration(#queue / ASKS * STEP), SAY))
    if #absent > 0 then
        Say(("%d more are not in the game's item table: they are not asked for."):format(#absent))
    end
    driver:SetScript("OnUpdate", OnUpdate)
end

---------------------------------------------------------------------------
-- What the vendors ask
---------------------------------------------------------------------------

local function VendorId()
    local guid = UnitGUID and UnitGUID("npc")
    if (issecretvalue and issecretvalue(guid)) or type(guid) ~= "string" then return nil end
    return guid:match("^Creature%-%d+%-%d+%-%d+%-%d+%-(%d+)%-")
end

local function MerchantItem(index)
    local id = GetMerchantItemID and GetMerchantItemID(index)
    if id then return id end
    local link = GetMerchantItemLink and GetMerchantItemLink(index)
    return type(link) == "string" and tonumber(link:match("item:(%d+)")) or nil
end

-- The row's name, its price in copper, and whether it costs something else than money.
local function MerchantRow(index)
    if C_MerchantFrame and C_MerchantFrame.GetItemInfo then
        local ok, info = pcall(C_MerchantFrame.GetItemInfo, index)
        if ok and type(info) == "table" then return info.name, info.price, info.hasExtendedCost end
    end
    if GetMerchantItemInfo then
        local name, _, price, _, _, _, _, extended = GetMerchantItemInfo(index)
        return name, price, extended
    end
end

-- One of the things a row costs, as the header of this file writes it; nil while the game has not said.
local function CostOf(index, slot)
    local _, amount, link, name = GetMerchantItemCostItem(index, slot)
    if type(amount) ~= "number" or amount <= 0 then return nil end
    local text = type(link) == "string" and link or ""
    local item, currency = text:match("item:(%d+)"), text:match("currency:(%d+)")
    if item then return ("i%s:%d"):format(item, amount) end
    if currency then return ("c%s:%d"):format(currency, amount) end
    name = Text(name)
    return name and ("n%s:%d"):format((name:gsub(";", " ")), amount) or nil
end

-- The row's item and its line; nil while the game has not said all of it.
local function VendorLine(index)
    local id = MerchantItem(index)
    local name, copper, extended = MerchantRow(index)
    name = Text(name)
    if not id or not name then return nil end
    local count = GetMerchantItemCostInfo and GetMerchantItemCostInfo(index) or 0
    if extended and count == 0 then return nil end
    local costs = {}
    for slot = 1, count do
        costs[slot] = CostOf(index, slot)
        if not costs[slot] then return nil end
    end
    return id, ("%d\t%s\t%d\t%s"):format(id, name, copper or 0, table.concat(costs, ";"))
end

-- The rows kept of a vendor, when they were read in this game.
local function KeptRows(text, game)
    local rows = {}
    if type(text) ~= "string" or text:match("^%d+|([^|]*|[^|]*|[^|]*)|") ~= game then return rows end
    for line in text:gmatch("\n([^\n]+)") do
        rows[tonumber(line:match("^%d+"))] = line
    end
    return rows
end

-- Reads the window and keeps it when something else than money pays for what it shows.
-- { shown = rows read, missing = rows the game has not said yet, kept = rows kept of the vendor, paid = kept or not }
local function ReadVendor(npc)
    local db = EasyBISCaptureDB
    local key, game = "v" .. npc, GameLabel()
    local rows = KeptRows(type(db) == "table" and type(db.vendors) == "table" and db.vendors[key], game)
    local read = { shown = 0, missing = 0, kept = 0, paid = false }
    for index = 1, GetMerchantNumItems() do
        local id, line = VendorLine(index)
        if id then
            rows[id] = line
            read.shown = read.shown + 1
        else
            read.missing = read.missing + 1
        end
    end
    local ids = {}
    for id, line in pairs(rows) do
        ids[#ids + 1] = id
        read.paid = read.paid or line:match("\t[icn][^\t]*$") ~= nil
    end
    read.kept = #ids
    if not read.paid then return read end
    table.sort(ids)
    local name = Text(UnitName and UnitName("npc")) or "?"
    local lines = { ("%d|%s|%s|%s"):format(VENDOR_FORMAT, game, date("%Y-%m-%d %H:%M"), name) }
    for _, id in ipairs(ids) do lines[#lines + 1] = rows[id] end
    if type(db) ~= "table" then db = {} end
    if type(db.vendors) ~= "table" then db.vendors = {} end
    db.vendors[key] = table.concat(lines, "\n")
    EasyBISCaptureDB = db
    read.name = name
    return read
end

-- The left lines of the tooltip the window shows for a row.
local function MerchantLines(index)
    local lines = {}
    if C_TooltipInfo and C_TooltipInfo.GetMerchantItem then
        local ok, data = pcall(C_TooltipInfo.GetMerchantItem, index)
        if ok and type(data) == "table" and type(data.lines) == "table" then
            for _, entry in ipairs(data.lines) do
                local line = Text(entry.leftText)
                if line then lines[#lines + 1] = line end
            end
        end
        return lines
    end
    if not scanner then
        scanner = CreateFrame("GameTooltip", "EasyBISCaptureTooltip", nil, "GameTooltipTemplate")
    end
    scanner:SetOwner(WorldFrame, "ANCHOR_NONE")
    scanner:ClearLines()
    if pcall(scanner.SetMerchantItem, scanner, index) then
        for line = 1, scanner:NumLines() do
            local left = _G["EasyBISCaptureTooltipTextLeft" .. line]
            local text = Text(left and left:GetText())
            if text then lines[#lines + 1] = text end
        end
    end
    scanner:Hide()
    return lines
end

-- Keeps the reputation each row of the window asks of the buyer, with the rows kept of that vendor in this
-- game: a vendor whose rows ask for none is kept only once one of them has. { read = rows read, asking = those
-- that ask for one, missing = rows the game has not said yet, kept = the window kept or not }
local function ReadAsks(npc)
    local db = EasyBISCaptureDB
    local key, game = "a" .. npc, GameLabel()
    local rows = KeptRows(type(db) == "table" and type(db.asks) == "table" and db.asks[key], game)
    local before = next(rows) ~= nil
    local read = { read = 0, asking = 0, missing = 0 }
    for index = 1, GetMerchantNumItems() do
        local id = MerchantItem(index)
        local lines = id and MerchantLines(index) or {}
        if #lines == 0 then
            read.missing = read.missing + 1
        else
            local asked = ""
            for _, line in ipairs(lines) do
                asked = line:match("^Requires (.+ %- %a+)$") or asked
            end
            rows[id] = id .. "\t" .. asked
            read.read = read.read + 1
            if asked ~= "" then read.asking = read.asking + 1 end
        end
    end
    if read.read == 0 or (read.asking == 0 and not before) then return read end
    read.kept = true
    local ids = {}
    for id in pairs(rows) do ids[#ids + 1] = id end
    table.sort(ids)
    read.name = Text(UnitName and UnitName("npc")) or "?"
    local lines = { ("%d|%s|%s|%s"):format(VENDOR_FORMAT, game, date("%Y-%m-%d %H:%M"), read.name) }
    for _, id in ipairs(ids) do lines[#lines + 1] = rows[id] end
    if type(db) ~= "table" then db = {} end
    if type(db.asks) ~= "table" then db.asks = {} end
    db.asks[key] = table.concat(lines, "\n")
    EasyBISCaptureDB = db
    return read
end

-- Whether the window leaves out part of what the vendor sells.
local function Filtered()
    if not GetMerchantFilter or not LE_LOOT_FILTER_ALL then return false end
    local ok, filter = pcall(GetMerchantFilter)
    return ok and filter ~= LE_LOOT_FILTER_ALL
end

local window   -- the vendor's window that is open: { npc, tries, timer, said }

local function ReportVendor(read)
    local filtered = Filtered()
    local said = table.concat({ read.kept, read.missing, tostring(filtered) }, ":")
    if window.said == said then return end
    window.said = said
    Say(("%s: the prices of %d items are kept."):format(read.name, read.kept))
    if read.missing > 0 then
        Say(("%d items of the window did not load: close it and open it again."):format(read.missing))
    end
    if filtered then Say("The window is filtered: choose All in its menu to read all this vendor sells.") end
    Say("Type /reload to save, then run: python -I _build/build.py --import-prices")
end

-- said: ReportVendor has already said what of the window did not load.
local function ReportAsks(asks, said)
    local now = table.concat({ asks.read, asks.asking, asks.missing }, ":")
    if window.saidAsks == now then return end
    window.saidAsks = now
    Say(("%s: %d items read in the window, %d of them ask for a reputation."):format(asks.name, asks.read, asks.asking))
    if not said and asks.missing > 0 then
        Say(("%d items of the window did not load: close it and open it again."):format(asks.missing))
    end
    if not said and Filtered() then
        Say("The window is filtered: choose All in its menu to read all this vendor sells.")
    end
    Say("Type /reload to save, then run: python -I _build/build.py --import-reputations")
end

local function LookAtVendor()
    if not window or window.timer then return end
    local read = ReadVendor(window.npc)
    local asks = ReadAsks(window.npc)
    if (read.missing > 0 or read.shown == 0 or asks.missing > 0) and window.tries < VENDOR_TRIES then
        local this = window
        this.tries, this.timer = this.tries + 1, true
        C_Timer.After(VENDOR_WAIT, function()
            this.timer = nil
            if window == this then LookAtVendor() end
        end)
        return
    end
    if read.missing == 0 and asks.missing == 0 then window.tries = 0 end
    if read.paid then ReportVendor(read) end
    if asks.kept then ReportAsks(asks, read.paid) end
end

local watcher = CreateFrame("Frame")
watcher:RegisterEvent("MERCHANT_SHOW")
watcher:RegisterEvent("MERCHANT_UPDATE")
watcher:RegisterEvent("MERCHANT_CLOSED")
watcher:SetScript("OnEvent", function(_, event)
    if event == "MERCHANT_CLOSED" then
        window = nil
        return
    end
    if event == "MERCHANT_SHOW" then
        local npc = VendorId()
        window = npc and { npc = npc, tries = 0 } or nil
    end
    LookAtVendor()
end)

SLASH_EASYBISCAPTURE1 = "/ebiscapture"
SlashCmdList["EASYBISCAPTURE"] = function(message)
    local command = (message or ""):lower():match("^%s*(%S*)")
    if command == "" then
        Start(false)
    elseif command == "all" then
        Start(true)
    elseif command == "suffixes" or command == "suffix" then
        Start(false, true)
    elseif command == "stop" then
        if run then Finish("stopped") else Say("not reading.") end
    elseif command == "status" then
        if run then
            Say(("%d read, %d to go, %d not answered for%s."):format(
                run.read, #run.queue - run.next + 1 + #run.out, #run.later,
                run.quiet > 0 and "; the game is not answering" or ""))
        else
            local db = EasyBISCaptureDB
            Say(("not reading. %d items kept from the last time."):format(
                type(db) == "table" and type(db.items) == "table" and Count(db.items) or 0))
        end
    else
        Say("/ebiscapture, /ebiscapture suffixes, /ebiscapture all, /ebiscapture stop, /ebiscapture status")
    end
end

ns.Capture = { Start = Start, Step = Step, Ids = Ids }   -- for the tests
