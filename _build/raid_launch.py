"""Merge the first Forever raid discoveries into the catalogue and eligible class pools."""
from functools import lru_cache
import json
from pathlib import Path

import corrections


@lru_cache(maxsize=1)
def read():
    return json.loads((Path(__file__).parent / "corrections/raid_launch.json").read_text(encoding="utf-8"))


def source_origin(evidence):
    """Keep counted drops, unquantified database records, and guide attributions distinct."""
    if "wowhead" in evidence or "wowhead-counted" in evidence:
        return "w"
    if any(key in evidence for key in ("f1", "flp", "wowhead-tooltip", "wowhead-npc", "player-report")):
        return "s"
    return "c"


def _sources(item, discoveries, raid=True):
    """Keep alternative acquisition routes. Prefer a live observation to a legacy row for the same boss."""
    for row in discoveries:
        encounter = ["d", str(row["instance"]), row["encounter"]]
        evidence = row["evidence"]
        label = source_origin(evidence)
        previous = next((s for s in item["sources"] if s[:3] == encounter), None)
        if previous is None:
            item["sources"].append([*encounter, "", "1" if raid else "0", label])
        elif (previous[-1] in ("k", "c") and label != "c") or (previous[-1] == "s" and label == "w"):
            previous[:] = [*encounter, "", "1" if raid else "0", label]
        if label != "c" and "s" not in item["flags"]:
            item["flags"] += "s"
    item["groups"] = (item["groups"] - {"u"}) | {"r" if raid else "d"}


def _gear(row, native, newer):
    measured = row["gear"]
    stats = {int(stat): value for stat, value in measured["stats"].items()}
    if not native or not newer:
        return {**(native or {}), "dps": 0.0, "armor": 0, "wand": measured["kind"] == "2.19",
                **measured, "stats": stats}

    # A new export date alone does not mean this item's tooltip was reread.
    # Preserve only omissions documented at capture; a new native value wins.
    result = {**native, "stats": native["stats"].copy()}
    for stat in row.get("nativeMissingStats", ()):
        if stat not in result["stats"]:
            result["stats"][stat] = stats[stat]
            if stat == 50 and result["armor"] >= stats[stat] and result["armor"] != measured.get("armor", 0):
                # The native armor total includes bonus armor until it is reported separately.
                result["armor"] -= stats[stat]
    if "weapon_hit" in measured and abs(native["dps"] - measured["dps"]) <= 0.051:
        if native.get("weapon_hit", measured["weapon_hit"]) == measured["weapon_hit"]:
            result["weapon_hit"] = measured["weapon_hit"]
            result["dps"] = measured["dps"]
    return result


def apply(db):
    snapshot = read()
    for number, name in snapshot["instances"].items():
        if int(number) in (2981, 3052):
            db.instances.setdefault(int(number), [name, "raid", "2482", "", "", "Mount Hyjal"])

    # Match the slot and proficiencies used by the existing class pools.
    # Class relic pools are completed after the native gear has been processed.
    pools = {}
    for cls, data in db.classes.items():
        for pool, entries in data["pools"].items():
            kinds = {corrections._kind(db.gear[i]) for i, _ in entries if i in db.gear}
            pools[cls, pool] = kinds, {i for i, _ in entries}
    for cls, kind in (("DRUID", "4.8"), ("PALADIN", "4.7"), ("SHAMAN", "4.9")):
        pools[cls, "ranged"][0].add((28, kind))

    for number, row in snapshot["items"].items():
        item_id = int(number)
        item = db.items.setdefault(item_id, dict(name=row["name"], groups=frozenset(), flags="",
                                                 twin=None, side="", limit=None, sources=[]))
        if not item["sources"]:
            item.pop("phase", None)
        if row.get("dungeonSources"):
            _sources(item, row["dungeonSources"], raid=False)
        _sources(item, row["sources"])
        if "gear" not in row:
            continue
        if row.get("new") and "n" not in item["flags"]:
            item["flags"] += "n"
        if row.get("unique") and "U" not in item["flags"]:
            item["flags"] += "U"
        if row.get("uniqueCategory") == "Gift of the Wild Gods":
            # The two Wild God trinkets share client equip-limit category 721.
            item["limit"] = "721"

        gear = _gear(row, db.gear.get(item_id), db.meta["version"][:10] > row.get("asOf", snapshot["asOf"]))
        db.gear[item_id] = gear
        if row.get("classes"):
            db.game_classes[item_id] = frozenset(cls.upper() for cls in row["classes"])
        allowed = db.game_classes.get(item_id)
        kind = corrections._kind(gear)
        for (cls, pool), (kinds, present) in pools.items():
            if kind in kinds and item_id not in present and (not allowed or cls in allowed):
                db.classes[cls]["pools"][pool].append((item_id, gear["req"]))
                present.add(item_id)
    return {int(number) for number in snapshot["items"]}
