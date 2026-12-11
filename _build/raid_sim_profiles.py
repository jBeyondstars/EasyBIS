"""Reproduce the recorded single-boss profiles, including healing and tank protocols."""
from copy import deepcopy
import json
from pathlib import Path


BUILD = Path(__file__).resolve().parent
ARCHIVE = BUILD.parent / "docs/audit-forever/protocole-buffs-raid.zip"
SLOTS = ("head", "neck", "shoulder", "back", "chest", "wrist", "hands", "waist", "legs",
         "feet", "finger", "finger", "trinket", "trinket", "main", "off", "ranged")
TANKS = {("DRUID", 2): ("bear", "hands", 19049), ("PALADIN", 2): ("pal", "back", 18511),
         ("WARRIOR", 3): ("war", "back", 18511)}
HEALERS = {("DRUID", 3): ("restorationDruid", 25297), ("PALADIN", 1): ("holyPaladin", 25292),
           ("PRIEST", 1): ("healerPriest", 25314), ("PRIEST", 2): ("healerPriest", 25314),
           ("SHAMAN", 3): ("restorationShaman", 25357)}


def player(request):
    return request["raid"]["parties"][0]["players"][0]


def read_request(archive, member):
    return json.loads(archive.read("requests/" + member + ".json"))


def make_profile(archive, cls, index, side, preset):
    key = cls, index
    heal_spell = None
    if key in TANKS:
        prefix, slot, item = TANKS[key]
        member = f"tank/{prefix}-{side}-{slot}/{item}"
        request = read_request(archive, member)
        role = "tank"
    elif key in HEALERS:
        spec_key, heal_spell = HEALERS[key]
        member = f"tank/war-{side}-back/18511"
        request = read_request(archive, member)
        tank = player(request)
        healer = deepcopy(preset["player"])
        for field in tuple(healer):
            if field not in ("class", "talentsString", "reactionTimeMs", "channelClipDelayMs", "distanceFromTarget"):
                del healer[field]
        healer[spec_key] = {"options": {"classOptions": {}}}
        healer.update(name=f"{cls}-{index} healing", race=preset["races"][side], equipment={"items": [{} for _ in SLOTS]},
                      buffs=deepcopy(tank.get("buffs", {})),
                      rotation={"type": "TypeAPL", "priorityList": [{"action": {"castSpell": {
                          "spellId": {"spellId": heal_spell}, "target": {"type": "Player", "index": 1}}}}]})
        request["raid"]["parties"][0]["players"] = [healer, tank]
        request["raid"]["tanks"] = [{"type": "Player", "index": 1}]
        role = "healer"
    elif key == ("DRUID", 4):
        member = f"cat/cat-{side}-off/empty"
        request = read_request(archive, member)
        role = "dps"
    else:
        member = f"dps/{cls}-{2 if key == ('HUNTER', 4) else index}"
        request = read_request(archive, member)
        if key == ("HUNTER", 4):
            hunter = player(request)
            hunter.update(deepcopy(preset["player"]))
            hunter["rotation"] = json.loads((BUILD / "aoe" / preset["dungeonRotation"]).read_text())
        role = "dps"
    player(request)["race"] = preset["races"][side]
    request["encounter"]["duration"] = 180
    request["encounter"]["durationVariation"] = 0
    request.pop("type", None)
    return request, {"role": role, "member": member, "healSpell": heal_spell,
                     "petRequired": key == ("HUNTER", 1), "survivalRanged": key == ("HUNTER", 4)}


def get_presets():
    profiles = {}
    for path in (BUILD / "aoe").glob("*.json"):
        row = json.loads(path.read_text(encoding="utf-8"))
        if "player" in row:
            profiles[row["class"], row["spec"]] = row
    profiles["HUNTER", 4] = profiles["HUNTER", 3]
    return profiles


def gear_problem(gear, db, side, artisan_limit=1):
    unique = set()
    limits = {}
    for piece in gear:
        item = db.items.get(piece.get("id"), {})
        if item.get("side") and item["side"] != side:
            return f"wrong faction: {piece['id']}"
        if "U" in item.get("flags", ""):
            if piece["id"] in unique:
                return f"duplicate unique item: {piece['id']}"
            unique.add(piece["id"])
        limit = item.get("limit")
        if limit:
            limits[limit] = limits.get(limit, 0) + 1
            if limits[limit] > (artisan_limit if limit == "ArtisansTier" else 1):
                return f"unique-equipped category: {limit}"
    if db.gear.get(gear[14].get("id"), {}).get("inv") == 17 and gear[15].get("id"):
        return "off-hand paired with a two-handed weapon"
    return None


def change_item(gear, position, item, db, side, alternatives, artisan_limit=1):
    """Keep the other slot fixed when legal. Record the entire set when a weapon needs a partner."""
    trial = deepcopy(gear)
    old = trial[position]
    trial[position] = {"id": item}
    old_kind = db.gear.get(old.get("id"), {}).get("inv")
    new_kind = db.gear.get(item, {}).get("inv")
    if old.get("enchant") and (position not in (14, 15, 16) or old_kind == new_kind):
        trial[position]["enchant"] = old["enchant"]
    if position == 14 and new_kind == 17:
        trial[15] = {}
    if position == 15 and db.gear.get(trial[14].get("id"), {}).get("inv") == 17:
        main = next((i for i in alternatives.get("main", ()) if db.gear.get(i, {}).get("inv") in (13, 21)), None)
        if not main:
            return trial, "no eligible one-handed reference for the off-hand"
        trial[14] = {"id": main}
    if position == 14 and old_kind == 17 and new_kind != 17 and not trial[15].get("id"):
        off = next((i for i in alternatives.get("off", ()) if i != item), None)
        if off:
            trial[15] = {"id": off}
    return trial, gear_problem(trial, db, side, artisan_limit)
