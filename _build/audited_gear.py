"""Forever dungeon-set IDs, set thresholds and catalogue records from the equipment audit."""
import json
from collections import Counter
from dataclasses import replace
from functools import lru_cache
from itertools import combinations
from pathlib import Path

_DATA = json.loads((Path(__file__).with_name("corrections") / "audited_gear.json").read_text(encoding="utf-8"))
DUNGEON_ITEMS = {int(i): tuple(row) for i, row in _DATA["dungeon2"].items()}
CATALOG_ADDITIONS = {int(i): row for i, row in _DATA["foreverdb20261203"].items()}
RETAINED_ITEMS = {int(i): row for i, row in _DATA["verifiedRetained"].items()}
CLASSIC_RANK_ARMOR = frozenset(i for ids in _DATA["classicRankArmor"].values() for i in ids)
SET_OF = {i: int(group) for group, row in _DATA["sets"].items() for i in row["items"]}
BONUSES = {int(group): {int(count): {int(stat): value for stat, value in stats.items()}
                        for count, stats in row["bonuses"].items()} for group, row in _DATA["sets"].items()}
# Only the healing priest PvE lists have been reviewed for Conviction. Utility
# and cooldowns belong to the separate casting scenarios, never to the EP score.
CONVICTION = frozenset((273924, 273925, 273926, 273927, 280912, 280913, 280914, 280915, 280917, 280918))
BONUSES[2104] = {2: {6: 10}, 4: {41: 26, 42: 9}}
# The native encounter measures each winning outfit against an exact equipped reference.
_RAID_TRIALS = json.loads((Path(__file__).with_name("corrections") / "audited_raid_sets.json").read_text(
    encoding="utf-8"))["trials"]


@lru_cache(maxsize=None)
def raid_trials(cls, spec):
    return [row for row in _RAID_TRIALS if row["profile"] == f"{cls} {spec}"]


TRINKETS = (268873, 19287, 19288, 19289, 19290)
VENDORS = (("v", "230317", "Mokvar", "1454", "34.96", "38.26", "", "h", "t"),
           ("v", "230319", "Deliana", "1455", "43.56", "52.65", "", "a", "t"))

# The live dungeon-upgrade quests (e.g. wowhead.com/forever/quest=84200 and 84207)
# replaced the Classic turn-ins. These are the item IDs of their nine original eight-piece sets.
CLASSIC_DUNGEON_REWARDS = frozenset((
    *range(21994, 22002), *range(22002, 22010),                           # Warrior, Rogue
    22010, 22011, 22013, 22015, 22016, 22017, 22060, 22061,              # Hunter
    *range(22062, 22070), *range(22070, 22078), *range(22078, 22086),    # Mage, Warlock, Priest
    *range(22086, 22094), *range(22095, 22103), *range(22106, 22114),    # Paladin, Shaman, Druid
))
# Quest IDs in hand-in order for each faction, including Alliance Shaman and Horde Paladin.
# The client quest cache confirms the rewards. Multi-role classes can receive pieces in a choice of boxes.
DUNGEON_QUESTS = {
    "DRUID":   ((84147, 84163, 84179, 84195), (84155, 84171, 84187, 84203)),
    "HUNTER":  ((84148, 84164, 84180, 84196), (84156, 84172, 84188, 84204)),
    "MAGE":    ((84149, 84165, 84181, 84197), (84157, 84173, 84189, 84205)),
    "PALADIN": ((84150, 84166, 84182, 84198), (97411, 97412, 97413, 97414)),
    "PRIEST":  ((84151, 84167, 84183, 84199), (84158, 84174, 84190, 84206)),
    "ROGUE":   ((84152, 84168, 84184, 84200), (84159, 84175, 84191, 84207)),
    "SHAMAN":  ((97447, 97448, 97449, 97450), (84160, 84176, 84192, 84208)),
    "WARLOCK": ((84153, 84169, 84185, 84201), (84161, 84177, 84193, 84209)),
    "WARRIOR": ((84154, 84170, 84186, 84202), (84162, 84178, 84194, 84210)),
}
_QUEST_STEP = {9: 0, 6: 1, 10: 1, 3: 2, 7: 2, 8: 2, 1: 3, 5: 3, 20: 3}
_QUEST_NAMES = ("An Earnest Proposition", "Just Compensation", "Anthion's Parting Words", "Saving the Best for Last")
DUNGEON_OWNERS = {1667: "DRUID", 1669: "HUNTER", 1671: "MAGE", 1673: "PALADIN", 1675: "PRIEST",
                  1676: "ROGUE", 1679: "SHAMAN", 1681: "WARLOCK", 1778: "WARRIOR"}


def include_catalogue(db):
    # The published catalogue rotates its selection as new observations arrive. Merge the
    # December additions into the pinned import without deleting previously identified gear.
    for item_id, source in (CATALOG_ADDITIONS | RETAINED_ITEMS).items():
        if item_id in db.items:
            if item_id in RETAINED_ITEMS and "s" not in db.items[item_id]["flags"]:
                db.items[item_id]["flags"] += "s"
            continue
        gear = db.gear[item_id]
        gear.update(source.get("gearChanges", {}))
        db.items[item_id] = {key: value for key, value in source.items() if key not in ("pools", "gearChanges", "poolLevel")}
        db.items[item_id]["groups"] = frozenset(source["groups"])
        db.items[item_id]["sources"] = [list(row) for row in source["sources"]]
        for slot, classes in source["pools"].items():
            for cls in classes:
                pool = db.classes[cls]["pools"].setdefault(slot, [])
                if all(i != item_id for i, _ in pool):
                    pool.append((item_id, source.get("poolLevel", gear["req"])))


def include(db):
    include_catalogue(db)
    # Each class-specific Royal Seal of Eldre'Thalas has level-60 wearers in the Forever armory.
    for item_id in range(18465, 18474):
        item = db.items.get(item_id)
        if item and "s" not in item["flags"]:
            item["flags"] += "s"
    # The Horde reputation requirement is in the client. A purchase of either exact belt
    # has yet to be observed in Rutherford Twing's inventory on Forever.
    for item_id in (20177, 20179):
        item = db.items.get(item_id)
        if item and item["sources"] == [["r", "510", "5", "The Defilers", "f"]]:
            item["sources"] = [["r", "510", "5", "The Defilers", "c"]]
    for item_id, (cls, slot, name) in DUNGEON_ITEMS.items():
        gear = db.gear[item_id]
        item = db.items.setdefault(item_id, dict(name=name, groups=frozenset("v"), side="", flags="",
                                                 twin=None, limit=None, sources=[list(src) for src in VENDORS]))
        # All eight Darkmantle IDs and the other catalogue additions were worn in the Forever armory.
        if "s" not in item["flags"]:
            item["flags"] += "s"
        db.class_only[item_id] = {cls}
        pool = db.classes[cls]["pools"].setdefault(slot, [])
        if all(i != item_id for i, _ in pool):
            pool.append((item_id, gear["req"]))
    for group, owner in DUNGEON_OWNERS.items():
        for item_id in _DATA["sets"][str(group)]["items"]:
            db.class_only[item_id] = {owner}
            item = db.items.get(item_id)
            if item is None:
                continue
            step = _QUEST_STEP[db.gear[item_id]["inv"]]
            quests = [["q", str(stages[step]), _QUEST_NAMES[step], "58", side, "f"]
                      for side, stages in zip(("a", "h"), DUNGEON_QUESTS[owner])]
            item["sources"] = quests + [source for source in item["sources"] if source[0] != "q"]
            item["groups"] = item["groups"] | {"q"}


ARMOR = ("head", "shoulder", "chest", "wrist", "hands", "waist", "legs", "feet")


def thresholds(group, weights):
    return tuple((count, amount) for count, stats in sorted(BONUSES.get(group, {}).items())
                 if (amount := round(10 * sum(value * weights.get(stat, 0) for stat, value in stats.items()))) > 0)


@lru_cache(maxsize=4096)
def _outfit(base, families):
    """Choose disjoint subsets that pay a set threshold. Losses are relative to the best single piece.
    Every optimal outfit can be expressed this way: pieces above the last paid threshold may stay at
    their ordinary best. Non-positive gains cannot improve a disjoint allocation of slots.
    """
    plans = []
    for group, thresholds_, choices in families:
        options = []
        for count, _ in thresholds_:
            bonus = sum(value for n, value in thresholds_ if n <= count)
            for batch in combinations(choices, count):
                gain = bonus + sum(value - base[pos][1] for pos, _, value in batch)
                if gain > 0:
                    options.append((sum(1 << pos for pos, _, _ in batch), gain, batch))
        if options:
            plans.append(options)
    best_gain, best = 0, ()
    def search(index, mask, gain, batches):
        nonlocal best_gain, best
        if gain > best_gain:
            best_gain, best = gain, batches
        for n in range(index, len(plans)):
            for bits, more, batch in plans[n]:
                if not bits & mask:
                    search(n + 1, mask | bits, gain + more, (*batches, batch))
    search(0, 0, 0, ())
    picked = [i for i, _ in base]
    for batch in best:
        for pos, item, _ in batch:
            picked[pos] = item
    return tuple(picked)


def rank_sets(slots, comparisons=None):
    """Apply thresholds once per outfit, then compare each slot with the other pieces held fixed."""
    if not any(e.set_bonuses for sl in ARMOR for e in slots.get(sl, ())):
        return
    base, families, bonuses = [], {}, {}
    for pos, slot in enumerate(ARMOR):
        choices = [e for e in slots.get(slot, ()) if e.can_be_best and not e.unscored]
        first = choices[0] if choices else None
        base.append((first.item_id, first.stored) if first else (0, 0))
        groups = {}
        for e in choices:
            if e.set_bonuses and (e.set_id not in groups or groups[e.set_id].stored < e.stored):
                groups[e.set_id] = e
        for group, e in groups.items():
            families.setdefault(group, []).append((pos, e.item_id, e.stored))
            bonuses[group] = e.set_bonuses
    picked = _outfit(tuple(base), tuple((g, bonuses[g], tuple(families[g])) for g in sorted(families)))
    membership = {item: group for group, pieces in families.items() for _, item, _ in pieces}
    counts = Counter(membership.get(i) for i in picked)
    for pos, slot in enumerate(ARMOR):
        rows = slots.get(slot, [])
        own = membership.get(picked[pos])
        improved = []
        for index, e in enumerate(rows):
            if not e.set_bonuses or not e.can_be_best or e.unscored:
                continue
            count = counts[e.set_id] + (e.set_id != own)
            bonus = dict(e.set_bonuses).get(count, 0)
            if bonus:
                improved.append((index, replace(e, score=(e.stored + bonus) / 10)))
        if improved:
            singles = {e.item_id: e for e in rows} if comparisons is not None else None
            for index, e in improved:
                rows[index] = e
            # Reorder comparable armor only. Manual, situational rows retain their positions.
            eligible = [n for n, e in enumerate(rows) if e.can_be_best and not e.unscored]
            ranked = sorted((rows[n] for n in eligible), key=lambda e: (-e.stored, e.item_id != picked[pos]))
            for n, e in zip(eligible, ranked):
                rows[n] = e
            if singles is not None:
                winner = ranked[0]
                single = singles[base[pos][0]]
                if winner.stored > singles[winner.item_id].stored and singles[winner.item_id].stored < single.stored:
                    comparisons[slot] = (winner.item_id, single.item_id)
