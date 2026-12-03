"""Pieces anyone can have, in the pools of every class that can wear them.

ForeverDB pools for a class what one of its specs would wear by ForeverDB's own weights. Easy BIS ranks on other
weights (the tanks'), for specs ForeverDB does not have (the cat, the Shockadin) and by simulation, so a piece
ForeverDB pooled for one class can be a good pick of another's: the Staff of Metanoia is pooled for the Priest and
not for the Druid or the Shaman who heal with it, and no list could show it to them.

A pool also says who can get a piece, which the game's tooltip does not always say: the second dungeon sets are a
class quest's rewards and carry no class line (read in the game, build 1.60.1.71139). So a piece is shared only when
every source the data gives it is open to whoever is there: a boss, a raid, a world drop, a rare, a container, a
craft, a reputation's reward. A quest's reward, a vendor's piece (the second dungeon sets are also sold) and a PvP
reward stay where ForeverDB put them. So do a
piece the game showed that ForeverDB does not list, which corrections.align placed already, and one whose classes
are not known (specs.load_class_unknown).

The weapons of the PvP ranks are shared too: they carry no class line and their vendor sells them to whoever can
wield them, when ForeverDB's data of 2026-11-30 keeps, for a class, one of the several that have the same stats (the
sword and not the axe nor the mace), which left no second one to a Warrior or a Rogue who wields two.

A shared piece goes to the pool of the same name of each class whose pool already holds its kind of piece
(corrections._kind: where it is worn and the game's kind of item), when the class's pools hold MIN_HELD pieces of
that kind at least: a stray entry is no proficiency. The classes the game restricts a piece to are checked where a
list is built (ladders, db.class_only), as for any pooled piece.

Found on 2026-11-30: of the pieces foreverchanges.pro's level 60 pages ranked and the lists lacked, some forty were
pooled by ForeverDB for another class only.
"""
from __future__ import annotations

from collections import Counter

import corrections
import specs

OPEN = frozenset("drwRxce")   # ForeverDB's source groups anyone can get a piece from (luaout.items_file's legend)
PVP_WEAPONS = frozenset(("mh", "2h", "oh", "ranged"))   # the pools whose PvP rewards are shared: weapons only
MIN_HELD = 10                # pieces of a kind a class's pools hold before that kind counts as one it wears


def share(db) -> dict:
    """Add the pieces open to all to the pools of the classes that can wear them; {item: [classes it was added
    to]}, kept as db.shared."""
    unknown = specs.load_class_unknown()
    held = {cls: Counter() for cls in db.classes}   # class -> the game's kind of item -> pieces its pools hold
    holds, present, homes = {}, {}, {}
    for cls, data in db.classes.items():
        for pool, entries in data["pools"].items():
            kinds = holds[(cls, pool)] = set()
            present[(cls, pool)] = {item_id for item_id, _ in entries}
            for item_id, level in entries:
                gear = db.gear.get(item_id)
                if gear is None:
                    continue
                kinds.add(corrections._kind(gear))
                held[cls][gear.get("kind")] += 1
                levels = homes.setdefault(item_id, {})
                levels[pool] = min(level, levels.get(pool, level))

    shared = {}
    for item_id, pools in sorted(homes.items()):
        item, gear = db.items.get(item_id), db.gear[item_id]
        if item is None or item.get("added") or item_id in unknown:
            continue
        if not item["groups"] or not item["groups"] <= OPEN | {"p"}:
            continue
        rank = "p" in item["groups"]
        if rank and not (gear["dps"] or gear.get("wand")):
            continue
        kind = corrections._kind(gear)
        for pool, level in sorted(pools.items()):
            if rank and pool not in PVP_WEAPONS:
                continue
            for cls, data in db.classes.items():
                if (cls, pool) not in holds or item_id in present[(cls, pool)]:
                    continue
                if kind not in holds[(cls, pool)] or held[cls][gear.get("kind")] < MIN_HELD:
                    continue
                data["pools"][pool].append((item_id, level))
                present[(cls, pool)].add(item_id)
                if cls not in shared.setdefault(item_id, []):   # a weapon may sit in two pools: main hand and off hand
                    shared[item_id].append(cls)
    db.shared = shared
    return shared
