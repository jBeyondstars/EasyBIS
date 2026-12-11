"""Reconcile three audited raid tooltips in new, fixed-gear DPS requests."""
from copy import deepcopy

from raid_launch import read
from raid_sim_items import DECEMBER_11_REVISION, simulation_item
from raid_sim_profiles import player


GRIPS = 278239
STAMINA = 2
WEAPON_MOBS = {278614: 5, 278668: 1}
WEAPON_STATS = {278614: {"14": 21, "15": 21}, 278668: {"5": 14}}


def correctable_grips(plan):
    pair = plan["hydration"].get(str(GRIPS))
    if not pair or plan["revision"] != DECEMBER_11_REVISION:
        return False
    native, issues = pair
    tooltip, unknown = simulation_item(GRIPS, None, read()["items"][str(GRIPS)])
    if unknown or issues != ["Built-in simulator item differs from the raid tooltip"]:
        return False
    if set(native) != {"id", "name", "type", "armorType", "scalingOptions"}:
        return False
    if any(native[k] != tooltip[k] for k in ("id", "name", "type", "armorType")):
        return False
    if set(native["scalingOptions"]) != {"0"}:
        return False
    props, expected = native["scalingOptions"]["0"], tooltip["scalingOptions"]["0"]
    stats = dict(expected["stats"])
    return (set(props) == {"ilvl", "stats", "randPropPoints", "hp5"} and props["ilvl"] == expected["ilvl"]
            and props["hp5"] == stats.get("39") and stats.pop(str(STAMINA), None) == -20
            and props["stats"] == stats)


def correctable_weapon(plan, item):
    pair = plan["hydration"].get(str(item))
    if item not in WEAPON_MOBS or not pair or plan["revision"] != DECEMBER_11_REVISION:
        return False
    native, issues = pair
    audited = read()["items"][str(item)]
    # Keep the built-in weapon quality and exact damage budget. Ask the same reconciler
    # used by the campaign whether the missing target bonus explains the entire mismatch.
    corrected = deepcopy(native)
    props = corrected["scalingOptions"]["0"]
    if ("mobTypeStats" in props or set(corrected) !=
            {"id", "name", "type", "weaponType", "handType", "weaponSpeed", "scalingOptions"}
            or issues != ["Built-in simulator item differs from the raid tooltip"]):
        return False
    props["mobTypeStats"] = [{"mobTypes": [WEAPON_MOBS[item]], "stats": WEAPON_STATS[item]}]
    return not simulation_item(item, corrected, audited, plan["revision"])[1]


def correct_request(request, plan):
    """Apply once after hydration. The caller retains the original item IDs in the evidence."""
    unit = player(request)
    gear = unit["equipment"]["items"]
    if gear[6].get("id") == GRIPS:
        if unit.get("enableItemSwap") or not correctable_grips(plan):
            raise ValueError("Grips require an audited fixed outfit and exactly the missing -20 Stamina")
        # WoWSims adds bonusStats to gear before applying stat dependencies.
        values = unit.setdefault("bonusStats", {}).setdefault("stats", [])
        values.extend([0] * max(0, 40 - len(values)))
        values[STAMINA] -= 20

    mobs = {t.get("mobType") for t in request["encounter"]["targets"]}
    mob_names = {1: "MobTypeBeast", 5: "MobTypeGiant"}
    for piece in gear[14:16]:
        item = piece.get("id")
        if item not in WEAPON_MOBS or not {WEAPON_MOBS[item], mob_names[WEAPON_MOBS[item]]} & mobs:
            continue
        if unit.get("enableItemSwap") or not correctable_weapon(plan, item):
            raise ValueError(f"Unverified conditional model for weapon {item}")
        # The built-in catalogue ignores overrides of existing IDs. Neither of these two
        # weapons has an ID-keyed Go effect, unique limit, set, or use action.
        alias = 900000000 + item
        record = deepcopy(plan["hydration"][str(item)][0])
        record["id"] = alias
        record["scalingOptions"]["0"]["mobTypeStats"] = [
            {"mobTypes": [WEAPON_MOBS[item]], "stats": dict(WEAPON_STATS[item])}]
        items = unit.setdefault("database", {}).setdefault("items", [])
        if any(row["id"] == alias and row != record for row in items):
            raise ValueError(f"Occupied conditional model ID {alias}")
        if not any(row["id"] == alias for row in items):
            items.append(record)
        piece["id"] = alias
