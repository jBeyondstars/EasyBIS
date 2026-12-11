"""Pieces with a random suffix ("Master's Hat of Frozen Wrath"): which ones each can roll, what each is worth, and the
one a list ranks the piece with.

ForeverDB's Gear.lua holds the plain piece, whose suffix is what it is worn for: Master's Cloak is 39 armor and
nothing else there, scores nothing and is in no list. On 2026-11-30 foreverchanges.pro's level 60 pages ranked 37 such
pieces Easy BIS had nowhere, 15 of them first of a slot.

How the game names a suffix
---------------------------
Certain, from links the user's own characters saw in the game (63 of them in WTF on 2026-11-30, in the saved variables
of Auctionator and others): on Forever a suffix is a bonus id of the item's link, as on retail, not the suffix field of
the Classic clients, which is always empty:
    item:10267::::::::60:1487::1:1:12726::::::     [Masterwork Cape of the Wolf]
    item : id : enchant : 4 gems : suffix : unique : level : spec : modifiers : context : how many bonuses : bonus...
A link made by hand needs the bonus and nothing else, "item:<id>::::::::::::1:<bonus>": Auctionator makes that very link
on Forever for a piece the player does not own, and reads the suffixed name from C_Item.GetItemNameByID. So the client
builds the name without the server, once it has the plain item's data.

Certain too: which bonuses a piece can roll. The game's API does not say it, but the client's tables do, and WoWSims
Forever (MIT License) extracts them into its database ("randomSuffixOptions" of an item, the name of each bonus under
"randomSuffixes"). All 63 links above agree with it, the bonus being one the piece is listed for and the name the one
listed; so does the number of suffixes foreverchanges.pro writes next to a piece (41 for Master's Cloak, 24 for Master's
Hat, 35 for Opal Ring). collect_rolls copies those ids, and none of the stats: corrections/random_rolls.json.

Assumed until the game answers: that C_TooltipInfo.GetHyperlink shows the suffix's lines, and C_Item.GetItemStats counts
its stats, for such a link when the player does not own the piece. Both hold on retail, whose item code this is. The
tool says which of these it is:
    - "random suffixes: 12195 read now on 399 pieces", more or less: it holds. import_suffixes does the rest, and takes
      from the tooltip's lines what the stat table does not say.
    - 0 read: the game ignores a bonus on a link made by hand. suffixFailed in the saved variable then holds the link and
      what the game showed for it. What is left is to read the pieces on sale at the auction house, whose links the game
      makes itself.
    - "you have 5 pieces..., 3 with the same stats": the player's own links carry more than the bonus (the modifier 28
      of a dropped piece, the context). Where the stats differ, the link made by hand is not the piece players wear, and
      import_suffixes refuses the capture. suffixCheck holds both.

What is read
------------
Every piece of that table of required level FLOOR or more, or of rare quality or better from RARE_FLOOR (Runed Ring and
Vice Grips ask for 45), in ForeverDB's data or not: 399 pieces, 12,195 suffixes. That covers the 37, the pooled pieces
ForeverDB flags as random and the ones it pools without saying so. A green of a lower level is under the cap's greens
of its own slot with the same suffix. The lone piece ForeverDB flags above that level and the table does not know is
Volcanic Hammer (12792): no suffix of it is known, none is read.
The plain capture goes on as it was: the suffixes have their own table in the saved variable, each piece with the build
it was read in, and /ebiscapture suffixes reads nothing else (capture_addon/Capture.lua).

How a list ranks them
---------------------
One entry per piece, scored with the suffix the spec's weights like best, and carrying that suffix. An entry per suffix
would fill a slot's six alternatives with one hat, and the addon counts, hides and marks entries by item id. dressed()
is the choice, by the list's own score; a piece no suffix makes better stays plain. What the suffix adds is the game's
stats with it less the game's stats without it, laid over the piece as the build ranks it, so that the corrections of
the plain piece hold.
On a simulated list a roll with a native WoWSims measurement ("randomSuffix" on the equipped item) carries its
measured score for that profile and faction. For the first such trials see corrections/tearfall_raid.json. Other
rolls stay estimates (flag g): their weighted score is capped at the slot's floor, and they cannot be a best pick.
The AoE lists have their own measured candidates.

Where it comes from: apply() adds the pieces ForeverDB lacks (Opal Ring, Prismatic Pendant, High Councillor's Scepter)
with the slot, the kind and the level the game gives, to the pools that hold their kind of piece. A green that binds
when equipped and has no known source is a world drop, which is what every one of them ForeverDB has a source for is: it
takes that source with the label of one that is not Forever's, and is no longer flagged u. A rare one is a boss's: without
a source it stays flagged u and counts last, as the pieces corrections.align adds.

How the addon has it
--------------------
Data/Lists.lua    an entry has a seventh field, the bonus id it was scored with: id:score*10:flags:twin:limit:rank:suffix
                  (with flag r). Ladders.lua gives it to the pick as pick.suffix.
Data/Names.lua    ns.data.suffixes = { [12758] = "of Frozen Wrath" }, the English names, for an item not loaded yet
Data/Items.lua    unchanged.
Items.Name(id, suffix) is the game's name for the link, in its language, or "English name of Frozen Wrath".
The rows, the character sheet and the chat lists show that name and that tooltip; a row's tooltip adds that the suffix
is random and that this is the one to look for. A tooltip elsewhere says BIS for the piece with that suffix, or for the
plain piece, and not for the same piece with another one.

    python build.py --import-rolls FILE       FILE: WoWSims Forever's assets/database/db.json
    python build.py --import-suffixes [FILE]  what /ebiscapture read (no FILE: the newest saved variable of WTF)
"""
from __future__ import annotations

import json
import re
from collections import Counter
from dataclasses import dataclass, field
from pathlib import Path

import capture
import corrections
import phases
import simulated

CORRECTIONS = Path(__file__).resolve().parent / "corrections"
ROLLS = CORRECTIONS / "random_rolls.json"
FILE = CORRECTIONS / "random_suffix.json"
FORMAT = 1        # of a piece's suffixes in the saved variable (Capture.lua's SUFFIX_FORMAT)
FLOOR = 50        # required level from which a piece is read: the one the capture reads unlisted pieces from
RARE_FLOOR = 45   # the same for a piece of rare quality or better
RARE = 3
GREEN = 2
BINDS_WHEN_EQUIPPED = 2
SOURCE_LABEL = "k"   # ForeverDB's own label for Classic data

ROLLS_ABOUT = ("The bonus ids (random suffixes) each piece can roll, and the English name of each, as WoWSims Forever "
               "(https://github.com/wowsims/forever, MIT License) extracts them from the client's tables. Ids and names "
               "only: what a suffix adds is read in the game. Written by `python build.py --import-rolls`: do not edit.")
ABOUT = ("What each random suffix adds to a piece, read in the game by /ebiscapture (the stats with it less the stats "
         "without it, by ForeverDB's stat ids). Written by `python build.py --import-suffixes`: do not edit.")

_PIECE = re.compile(rf'\["?s(\d+)"?\]\s*=\s*{capture._STRING}', re.S)

# The inventory types of the pieces with a suffix, as the game's item table names them and as ForeverDB numbers them.
INVENTORY = {
    "INVTYPE_HEAD": 1, "INVTYPE_NECK": 2, "INVTYPE_SHOULDER": 3, "INVTYPE_CHEST": 5, "INVTYPE_WAIST": 6,
    "INVTYPE_LEGS": 7, "INVTYPE_FEET": 8, "INVTYPE_WRIST": 9, "INVTYPE_HAND": 10, "INVTYPE_FINGER": 11,
    "INVTYPE_TRINKET": 12, "INVTYPE_WEAPON": 13, "INVTYPE_SHIELD": 14, "INVTYPE_RANGED": 15, "INVTYPE_CLOAK": 16,
    "INVTYPE_2HWEAPON": 17, "INVTYPE_ROBE": 20, "INVTYPE_WEAPONMAINHAND": 21, "INVTYPE_WEAPONOFFHAND": 22,
    "INVTYPE_HOLDABLE": 23, "INVTYPE_THROWN": 25, "INVTYPE_RANGEDRIGHT": 26,
}

# The tooltip's lines (English), for what the game's stat table does not say of a suffix.
_N = r"(\d+)"
_NAMED = {"Agility": 3, "Strength": 4, "Intellect": 5, "Spirit": 6, "Stamina": 7, "Armor": "armor",
          "Fire Resistance": 51, "Frost Resistance": 52, "Shadow Resistance": 54, "Nature Resistance": 55,
          "Arcane Resistance": 56}
_SCHOOLS = {"Holy": 84, "Fire": 85, "Nature": 86, "Frost": 87, "Shadow": 88, "Arcane": 89}
_PLAIN = re.compile(rf"^\+{_N} ({'|'.join(_NAMED)})$")
_SCHOOL = re.compile(rf"^Equip: Increases damage done by ({'|'.join(_SCHOOLS)}) spells and effects by up to {_N}\.$")
_OTHERS = (
    (re.compile(rf"^Equip: \+{_N} Attack Power\.$"), (38,)),
    (re.compile(rf"^Equip: \+{_N} Ranged Attack Power\.$"), (39,)),
    (re.compile(rf"^Equip: Increased Defense \+{_N}\.$"), (12,)),
    (re.compile(rf"^Equip: Restores {_N} Mana per 5 sec\.$"), (43,)),
    (re.compile(rf"^Equip: Restores {_N} Health per 5 sec\.$"), (46,)),
    (re.compile(rf"^Equip: Increases damage and healing done by magical spells and effects by up to {_N}\.$"), (45,)),
    (re.compile(rf"^Equip: Increases healing done by up to {_N} and damage done by up to {_N} "
                r"for all magical spells and effects\.$"), (41, 42)),
    (re.compile(rf"^Equip: Increases healing done by (?:magical )?spells and effects by up to {_N}\.$"), (41,)),
)
_LOOKS_LIKE_A_STAT = re.compile(r"^(\+\d|Equip: (\+|Increase|Improve|Restore))")
# the resistances come under two keys of the stat table; the second one serves when the first is missing
_RESISTANCES = {"RESISTANCE2_NAME": 51, "RESISTANCE3_NAME": 55, "RESISTANCE4_NAME": 52, "RESISTANCE5_NAME": 54,
                "RESISTANCE6_NAME": 56}


# -- which suffixes a piece can roll -----------------------------------------------------------------------

@dataclass(frozen=True)
class Rolls:
    bonuses: dict = field(default_factory=dict)   # item -> (bonus id, ...)
    names: dict = field(default_factory=dict)     # bonus id -> "of the Tiger"


def collect_rolls(database: dict) -> Rolls:
    """The pieces worth reading of WoWSims Forever's db.json, with the bonus ids each can roll."""
    bonuses = {}
    for item in database["items"]:
        options = item.get("randomSuffixOptions")
        level = item.get("reqLvl", 0)
        if options and (level >= FLOOR or level >= RARE_FLOOR and item.get("quality", 0) >= RARE):
            bonuses[item["id"]] = tuple(sorted(options))
    used = {bonus for options in bonuses.values() for bonus in options}
    return Rolls(bonuses, {suffix["id"]: suffix["name"] for suffix in database["randomSuffixes"] if suffix["id"] in used})


def groups(rolls: Rolls) -> list[tuple]:
    """[((item, ...), (bonus, ...))]: the pieces that can roll the same suffixes together, in item order."""
    found = {}
    for item_id in sorted(rolls.bonuses):
        found.setdefault(rolls.bonuses[item_id], []).append(item_id)
    return sorted((tuple(items), bonuses) for bonuses, items in found.items())


def save_rolls(rolls: Rolls, commit: str, path=ROLLS) -> None:
    rows = [f'  {{"bonuses": {json.dumps(bonuses)}, "items": {json.dumps(items)}}}' for items, bonuses in groups(rolls)]
    names = [f'  "{bonus}": {json.dumps(rolls.names[bonus])}' for bonus in sorted(rolls.names)]
    text = ("{\n" + f' "about": {json.dumps(ROLLS_ABOUT)},\n "wowsims": {json.dumps(commit)},\n'
            + ' "rolls": [\n' + ",\n".join(rows) + "\n ],\n" + ' "names": {\n' + ",\n".join(names) + "\n }\n}\n")
    Path(path).write_bytes(text.encode("utf-8"))


def load_rolls(path=ROLLS) -> Rolls:
    path = Path(path)
    if not path.exists():
        return Rolls()
    data = json.loads(path.read_text(encoding="utf-8"))
    return Rolls({item_id: tuple(row["bonuses"]) for row in data["rolls"] for item_id in row["items"]},
                 {int(bonus): name for bonus, name in data["names"].items()})


def tool_lines(rolls: Rolls, after: int) -> list[str]:
    """What the tool's Ids.lua says of the suffixes: the pieces, and after how many plain items they are read."""
    return [f"-- The random suffixes of {len(rolls.bonuses)} pieces, {sum(map(len, rolls.bonuses.values()))} in all, "
            "read after that many items of the list above: item ids|bonus ids (random_suffix.py).",
            f"ns.suffixesAfter = {after}",
            "ns.suffixes = [==[",
            *(f"{' '.join(map(str, items))}|{' '.join(map(str, bonuses))}" for items, bonuses in groups(rolls)),
            "]==]"]


# -- what the game said ------------------------------------------------------------------------------------

def _tooltip(lines: list[str]) -> tuple[list[str], dict]:
    """A saved tooltip's lines, without its markup and its "#" lines, and its stat table."""
    shown, stats = [], {}
    for line in lines:
        if line.startswith("#stats"):
            stats = {key: float(value) for key, value in re.findall(r"(\w+)=(-?[\d.]+)", line)}
        elif not line.startswith("#"):
            text = capture._MARKUP.sub("", line).strip()
            if text:
                shown.append(text)
    return shown, stats


def _whole(text: str) -> int | None:
    return int(float(text)) if re.fullmatch(r"-?\d+(\.\d+)?", text) else None


def parse(text: str) -> dict:
    """{item: {"game": "version.build", "locale", "date", "quality", "level", "req", "slot", "class", "subclass",
    "binding", "lines", "stats", "suffixes": {bonus: (lines, stats)}, "silent": [bonus]}}: the pieces of a saved
    variable's text (capture_addon/Capture.lua), {} without any."""
    pieces = {}
    for match in _PIECE.finditer(text):
        head, *lines = capture._unescape(match.group(2)).split("\n")
        fields = head.split("|")
        if len(fields) != 5 or fields[0] != str(FORMAT):
            raise ValueError(f"unknown suffix format {fields[0]!r}: install the tool again (build.py --capture-tool)")
        piece = {"game": f"{fields[1]}.{fields[2]}", "locale": fields[3], "date": fields[4][:10], "silent": [],
                 "quality": None, "level": None, "req": 0, "slot": "", "class": None, "subclass": None, "binding": None}
        sections = [(None, [])]
        for line in lines:
            mark = re.fullmatch(r"#suffix (\d+)", line)
            if mark:
                sections.append((int(mark.group(1)), []))
            elif line.startswith("#silent "):
                piece["silent"] = [int(bonus) for bonus in line.split()[1:]]
            elif line.startswith("#base "):
                quality, level, req, slot, kind, subclass, binding = (line[len("#base "):].split("\t") + [""] * 7)[:7]
                piece.update({"quality": _whole(quality), "level": _whole(level), "req": _whole(req) or 0, "slot": slot,
                              "class": _whole(kind), "subclass": _whole(subclass), "binding": _whole(binding)})
            else:
                sections[-1][1].append(line)
        piece["lines"], piece["stats"] = _tooltip(sections[0][1])
        piece["suffixes"] = {bonus: _tooltip(section) for bonus, section in sections[1:]}
        pieces[int(match.group(1))] = piece
    return pieces


def parse_check(text: str) -> list[tuple]:
    """[(item string, name, its own stats, the stats of the link made by hand)] for the player's own pieces."""
    found = re.search(rf'\["?suffixCheck"?\]\s*=\s*{capture._STRING}', text, re.S)
    rows = [line.split("\t") for line in capture._unescape(found.group(1)).split("\n")] if found else []
    return [tuple(row) for row in rows if len(row) == 4]


def table_stats(stats: dict) -> dict:
    """The game's stat table by ForeverDB's stat ids, "armor" for the armor."""
    found = {}
    for key, stat in capture.GAME_KEYS.items():
        if stats.get(key):
            found[stat] = found.get(stat, 0) + stats[key]
    for key, stat in _RESISTANCES.items():
        if stats.get(key):
            found.setdefault(stat, stats[key])
    if stats.get(capture._ARMOR_KEY):
        found["armor"] = stats[capture._ARMOR_KEY]
    return found


def line_stats(lines: list[str]) -> tuple[dict, list[str]]:
    """(the stats the tooltip's lines say, by the same ids; the lines that look like a stat and were not understood).
    The piece's own "39 Armor" line is no bonus and is left out."""
    found, unread = Counter(), []
    for line in lines[1:]:
        left = line.split("\t", 1)[0]
        plain, school = _PLAIN.match(left), _SCHOOL.match(left)
        if plain:
            found[_NAMED[plain.group(2)]] += int(plain.group(1))
        elif school:
            found[_SCHOOLS[school.group(1)]] += int(school.group(2))
        else:
            for pattern, stats in _OTHERS:
                match = pattern.match(left)
                if match:
                    found.update(dict(zip(stats, map(int, match.groups()))))
                    break
            else:
                if _LOOKS_LIKE_A_STAT.match(left):
                    unread.append(left)
    return dict(found), unread


def _less(left: dict, right: dict) -> dict:
    """left - right, without the zeros, whole numbers as such."""
    keys = [*left, *(key for key in right if key not in left)]
    return {key: capture._number(left.get(key, 0) - right.get(key, 0)) for key in keys
            if abs(left.get(key, 0) - right.get(key, 0)) > 0.001}


def _split(stats: dict) -> dict:
    """Spell power as the healing and the spell damage it is, to compare two ways of writing the same bonus."""
    found = dict(stats)
    power = found.pop(corrections.SPELL_POWER, 0)
    for stat in (corrections.HEALING, corrections.SPELL_DAMAGE):
        if power:
            found[stat] = found.get(stat, 0) + power
    return found


@dataclass(frozen=True)
class Added:
    stats: dict                   # what the suffix adds
    from_lines: tuple = ()        # the stats of it the stat table does not say
    disagree: tuple = ()          # (stat, in the table, in the lines)
    unread: tuple = ()            # its tooltip lines and stat keys that were not understood


def added(piece: dict, bonus: int) -> Added:
    """What the suffix adds to the piece: what the game's stat table says, and what only the tooltip's lines do, in
    English. A generic attack power the table also gives as ranged attack power is one stat in ForeverDB's data."""
    lines, stats = piece["suffixes"][bonus]
    adds = _less(table_stats(stats), table_stats(piece["stats"])) if stats and piece["stats"] is not None else {}
    if 38 in adds and adds.get(39) == adds[38]:
        del adds[39]
    unread = [key for key in stats if key not in capture.GAME_KEYS and key not in capture._NOT_COMPARED
              and stats[key] != piece["stats"].get(key, 0)]
    from_lines, disagree = [], []
    if piece["locale"].startswith("en"):
        with_it, strange = line_stats(lines)
        without, known = line_stats(piece["lines"])
        shown = _less(with_it, without)
        unread += (Counter(strange) - Counter(known)).elements()
        table = _split(adds)
        for stat, value in shown.items():
            parts = (corrections.HEALING, corrections.SPELL_DAMAGE) if stat == corrections.SPELL_POWER else (stat,)
            if not any(part in table for part in parts):
                adds[stat] = value
                from_lines.append(stat)
            elif any(table.get(part) != value for part in parts):
                disagree.append((stat, tuple(table.get(part) for part in parts), value))
    return Added(adds, tuple(from_lines), tuple(disagree), tuple(unread))


@dataclass
class Import:
    """What a capture said of the suffixes."""
    builds: list = field(default_factory=list)
    pieces: int = 0                               # pieces kept
    suffixes: int = 0                             # suffixes kept
    silent: int = 0                               # suffixes the game showed nothing for
    from_lines: int = 0                           # suffixes with a stat only the tooltip's lines say
    empty: list = field(default_factory=list)     # (item, bonus, name) of the ones nothing was understood of
    renamed: list = field(default_factory=list)   # (item, bonus, name in the game, name expected)
    disagree: list = field(default_factory=list)  # (item, bonus, name, stat, in the table, in the lines)
    unread: Counter = field(default_factory=Counter)
    owned: int = 0                                # the player's own pieces the links were checked against
    records: dict = field(default_factory=dict)


def read(text: str, rolls: Rolls) -> Import:
    """The suffixes of a saved variable's text. Raises ValueError when there is nothing to keep, or when the player's
    own pieces say that the links made by hand are not the pieces players wear."""
    pieces = parse(text)
    if not pieces:
        raise ValueError("no random suffix in this file: run /ebiscapture suffixes in the game, then /reload")
    result = Import(builds=sorted({piece["game"] for piece in pieces.values()}))
    checked = [row for row in parse_check(text) if row[2] or row[3]]   # both empty: the stat table says nothing
    result.owned = len(checked)
    differ = [row for row in checked if row[2] != row[3]]
    if differ:
        raise ValueError(f"{len(differ)} of the {len(checked)} pieces of the player with a suffix have other stats than "
                         f"the link made for them, for example {differ[0]}: nothing was kept")
    for item_id, piece in sorted(pieces.items()):
        if not piece["lines"] or not piece["suffixes"]:
            continue
        base = piece["lines"][0].split("\t", 1)[0]
        record = {"name": base, "build": piece["game"], "date": piece["date"],
                  **{key: piece[key] for key in ("quality", "req", "slot", "class", "subclass", "binding")},
                  "unique": any(line.split("\t", 1)[0] in ("Unique", "Unique-Equipped") for line in piece["lines"]),
                  "stats": {key: capture._number(value) for key, value in table_stats(piece["stats"]).items()},
                  "dps": capture._number(piece["stats"].get(capture._DPS_KEY, 0)), "suffixes": {}}
        result.silent += len(piece["silent"])
        for bonus in sorted(piece["suffixes"]):
            name = piece["suffixes"][bonus][0][0].split("\t", 1)[0]
            adds = added(piece, bonus)
            result.unread.update(re.sub(r"\d+", "N", line) for line in adds.unread)
            result.disagree += [(item_id, bonus, name, *row) for row in adds.disagree]
            expected = f"{base} {rolls.names[bonus]}" if bonus in rolls.names else None
            if piece["locale"].startswith("en") and expected and name != expected:
                result.renamed.append((item_id, bonus, name, expected))
            if not adds.stats:
                result.empty.append((item_id, bonus, name))
                continue
            result.from_lines += bool(adds.from_lines)
            record["suffixes"][bonus] = adds.stats
        if record["suffixes"]:
            result.records[item_id] = record
            result.pieces += 1
            result.suffixes += len(record["suffixes"])
    if not result.records:
        raise ValueError("no suffix of this capture adds a stat that was understood: nothing was kept")
    return result


def save(records: dict, path=FILE) -> None:
    """One piece per line, in id order."""
    rows = [f'  "{item_id}": ' + json.dumps({**records[item_id], "suffixes": dict(
        sorted(records[item_id]["suffixes"].items()))}, ensure_ascii=False) for item_id in sorted(records)]
    text = "{\n" + f' "about": {json.dumps(ABOUT)},\n' + ' "items": {\n' + ",\n".join(rows) + "\n }\n}\n"
    Path(path).write_bytes(text.encode("utf-8"))


def _by_id(stored: dict) -> dict:
    return {int(key) if key.isdigit() else key: value for key, value in stored.items()}


def load(path=FILE) -> dict:
    """{item: record} as the file holds them; {} without the file, and every list is as it was."""
    path = Path(path)
    if not path.exists():
        return {}
    records = json.loads(path.read_text(encoding="utf-8"))["items"]
    return {int(item_id): {**record, "stats": _by_id(record["stats"]),
                           "suffixes": {int(bonus): _by_id(adds) for bonus, adds in record["suffixes"].items()}}
            for item_id, record in records.items()}


def import_suffixes(saved_file, path=FILE, rolls_path=ROLLS) -> Import:
    """Merge a capture into the corrections file: a piece read again replaces what was kept for it."""
    result = read(Path(saved_file).read_text(encoding="utf-8", errors="replace"), load_rolls(rolls_path))
    save({**load(path), **result.records}, path)
    return result


def find_saved(game_dir) -> Path | None:
    """The newest saved variable of this game folder that holds a piece's suffixes."""
    found = sorted(Path(game_dir).glob(f"WTF/Account/*/SavedVariables/{capture.SAVED}"),
                   key=lambda path: path.stat().st_mtime, reverse=True)
    return next((path for path in found
                 if _PIECE.search(path.read_text(encoding="utf-8", errors="replace"))), None)


def report(result: Import) -> list[str]:
    """What an import says."""
    lines = [f"Random suffixes read in game build {', '.join(result.builds)}: {result.suffixes} suffixes of "
             f"{result.pieces} pieces kept; {result.silent} the game showed nothing for."]
    if result.owned:
        lines.append(f"  {result.owned} pieces of the player with a suffix have the stats of the link made for them.")
    else:
        lines.append("  The player has no piece with one of these suffixes: the links were checked against none.")
    if result.from_lines:
        lines.append(f"  {result.from_lines} suffixes have a stat only the tooltip's lines say.")
    for found, text in ((result.disagree, "stats differ between the table and the lines (the table is kept)"),
                        (result.empty, "suffixes add nothing that was understood"),
                        (result.renamed, "suffixes have another name in the game than expected")):
        if found:
            lines.append(f"  {len(found)} {text}, for example {found[0]}.")
    lines += [f"  Not understood ({count} times): {template}" for template, count in result.unread.most_common(5)]
    return lines


# -- the database the build ranks --------------------------------------------------------------------------

@dataclass
class Dressing:
    """What the suffixes change in the database; kept as db.suffixes, None without a capture of them."""
    adds: dict = field(default_factory=dict)      # item -> {bonus: {stat: value}}
    names: dict = field(default_factory=dict)     # bonus -> "of Frozen Wrath"
    created: list = field(default_factory=list)   # pieces ForeverDB's data had no gear for
    placed: list = field(default_factory=list)    # pieces no pool held
    world: list = field(default_factory=list)     # pieces of no known source taken as world drops
    worn: dict = field(default_factory=dict)      # (item, bonus) -> the gear with that suffix, made when asked for


def _create(record: dict) -> dict | None:
    """The gear record of a piece ForeverDB's data lacks; None for one that is not worn."""
    inv = INVENTORY.get(record["slot"])
    if inv is None or record["class"] is None or record["subclass"] is None:
        return None
    return {"inv": inv, "kind": f"{record['class']}.{record['subclass']}", "req": record["req"],
            "stats": {stat: value for stat, value in record["stats"].items() if stat != "armor"},
            "dps": float(record["dps"] or 0), "armor": float(record["stats"].get("armor", 0)),
            "wand": (record["class"], record["subclass"]) == (2, 19)}


def _is_world_drop(record: dict, item: dict) -> bool:
    return (record["quality"] == GREEN and record["binding"] == BINDS_WHEN_EQUIPPED
            and (item["groups"] <= {"u"} or bool(item.get("added"))))


def apply(db, records: dict | None = None, rolls: Rolls | None = None) -> Dressing | None:
    """Give the pieces read in the game their suffixes, a place in the pools, and a source when they had none."""
    records = load() if records is None else records
    db.suffixes = None
    if not records:
        return None
    rolls = load_rolls() if rolls is None else rolls
    done = db.suffixes = Dressing(names=dict(rolls.names))
    holds = {(cls, pool): {corrections._kind(db.gear[item_id]) for item_id, _ in entries if item_id in db.gear}
             for cls, data in db.classes.items() for pool, entries in data["pools"].items()}
    pooled = {item_id for data in db.classes.values() for entries in data["pools"].values() for item_id, _ in entries}
    for item_id, record in sorted(records.items()):
        gear = db.gear.get(item_id)
        if gear is None:
            gear = _create(record)
            if gear is None:
                continue
            db.gear[item_id] = gear
            done.created.append(item_id)
        if item_id not in pooled:
            for (cls, pool), kinds in holds.items():
                if corrections._kind(gear) in kinds:
                    db.classes[cls]["pools"][pool].append((item_id, gear["req"]))
            done.placed.append(item_id)
        # An item of the data keeps its flags: the AoE archives hold measures of pieces ForeverDB does not flag as
        # random, and leave out the ones it does. The entry of a list says it is random by its suffix (ladders.py).
        item = db.items.setdefault(item_id, {
            "name": record["name"], "groups": frozenset("u"), "flags": "Ur" if record.get("unique") else "r", "side": "",
            "twin": None, "limit": None, "sources": [], "phase": phases.LATER, "added": True})
        if _is_world_drop(record, item):
            item["groups"] = frozenset("w")
            item["sources"] = [["w", "0", "0", SOURCE_LABEL], *item["sources"]]
            item.pop("phase", None)
            item.pop("added", None)
            done.world.append(item_id)
        done.adds[item_id] = record["suffixes"]
    return done


def _wear(gear: dict, adds: dict) -> dict:
    stats = dict(gear["stats"])
    for stat, value in adds.items():
        if stat != "armor":
            stats[stat] = stats.get(stat, 0) + value
    return {**gear, "stats": stats, "armor": gear["armor"] + adds.get("armor", 0)}


def dressed(db, item_id: int, gear: dict, value, measured_bonus=None) -> tuple[dict, int | None]:
    """Use the exact measured roll when specified, otherwise the best weighted roll (lowest id among equals).
    Return the plain gear and None when the required roll is missing or no roll improves the weighted score."""
    done = getattr(db, "suffixes", None)
    adds = done.adds.get(item_id) if done else None
    if not adds:
        return gear, None
    if measured_bonus is not None:
        if measured_bonus in adds:
            return _wear(gear, adds[measured_bonus]), measured_bonus
        return gear, None
    best, worn, suffix = value(gear) or 0.0, gear, None
    for bonus in sorted(adds):
        if (item_id, bonus) not in done.worn:   # made late: the corrections that come after apply() count
            done.worn[item_id, bonus] = _wear(gear, adds[bonus])
        score = value(done.worn[item_id, bonus]) or 0.0
        if score > best + 1e-9:
            best, worn, suffix = score, done.worn[item_id, bonus], bonus
    return worn, suffix


def estimate(ranked, item_id: int, weight: float) -> float:
    """The score of a piece with its suffix in a list ranked by simulation: its weighted score at the slot's scale, no
    more than the slot's floor, and no less than what the file holds for the plain piece."""
    return max(ranked.scores.get(item_id, 0.0), simulated.rounded(min(weight * ranked.scale, ranked.floor)))


def names_lines(db) -> list[str]:
    """What Data/Names.lua says of the suffixes; nothing without any."""
    done = getattr(db, "suffixes", None)
    if not done:
        return []
    # Other possible rolls must be recognizable too: a tooltip without a recognized
    # suffix represents the plain item and can show recommendations for any roll.
    return ["", "-- Random suffixes by the bonus id of the item's link: English name",
            "ns.data.suffixes = {", *(f'[{bonus}]="{name}",' for bonus, name in sorted(done.names.items())), "}"]
