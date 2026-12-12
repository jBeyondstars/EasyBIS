"""Translate the December raid tooltips and reconcile them with WoWSims Forever."""
from collections import defaultdict
from copy import deepcopy


# ForeverDB inventory types -> WoWSims ItemType, WeaponType, HandType and RangedWeaponType.
SLOTS = {1: 1, 2: 2, 3: 3, 16: 4, 5: 5, 20: 5, 9: 6, 10: 7, 6: 8, 7: 9, 8: 10,
         11: 11, 12: 12, 13: 13, 14: 13, 17: 13, 21: 13, 22: 13, 23: 13,
         15: 14, 25: 14, 26: 14, 28: 14}
WEAPONS = {"2.0": 1, "2.1": 1, "2.15": 2, "2.13": 3, "2.4": 4, "2.5": 4,
           "4.0": 5, "2.6": 6, "4.6": 7, "2.10": 8, "2.7": 9, "2.8": 9}
HANDS = {21: 1, 13: 2, 22: 3, 14: 3, 23: 3, 17: 4}
RANGED = {"2.2": 1, "2.18": 2, "2.3": 3, "2.16": 4, "2.19": 5, "4.8": 6, "4.7": 7, "4.9": 8}
CLASSES = {"WARRIOR": 1, "PALADIN": 2, "HUNTER": 3, "ROGUE": 4, "PRIEST": 5,
           "SHAMAN": 7, "MAGE": 8, "WARLOCK": 9, "DRUID": 11}

# Each tuple lists the native stats affected. General spell power and general AP
# supply two independent native stats, exactly as they do in this engine's own DB.
STATS = {4: (0,), 3: (1,), 7: (2,), 5: (3,), 41: (4,), 42: (5,), 45: (4, 5),
         89: (6,), 85: (7,), 87: (8,), 84: (9,), 86: (10,), 88: (11,),
         47: (12,), 6: (13,), 38: (14, 15), 39: (15,), 40: (16,), 31: (17,),
         32: (18,), 36: (19,), 37: (21,), 12: (22,), 15: (23,), 48: (24,),
         13: (25,), 14: (26,), 50: (28,), 43: (31,), 56: (32,), 51: (33,),
         52: (34,), 55: (35,), 54: (36,), 83: (37,), 46: (39,), 124: (32, 33, 34, 35, 36)}
# Conditional attack power (125..131) and spell damage (133..139).
MOB_TYPES = {125: 6, 126: 4, 127: 2, 128: 8, 129: 3, 130: 5, 131: 1}
# The item grants a proficiency bonus to attacks with the named weapon type.
WEAPON_SKILLS = {100: 3, 103: 5}  # One-handed maces and one-handed swords.
CASTER_WEAPONS = {228166, 278209, 278221, 278229, 278551, 278664, 278668, 279513}
VERIFIED_REVISION = "362ce26ac4fd1389f65feac5bfdb630131fbfbd9"
DECEMBER_11_REVISION = "9a96feab5829b3d4a6e62441902de39b2b4b1259"

# Verified Go registrations at the pinned revision. ItemEffects alone is UI metadata.
# A replacement describes the remaining limit of a partially implemented effect.
NATIVE_EFFECTS = {
    17064: (1305426, "Dragonkin kill mana return", None),
    17067: (17490, "Summoned skeleton", "Secondary equip effect is missing from the native grimoire"),
    17068: (1305398, "Shadow Bolt proc", None),
    17075: (1305394, "Execute damage proc", None),
    18202: (22639, "Bleed and slow proc", "Native bleed is implemented; movement slow is not modelled"),
    18203: (22640, "Attack speed proc", None),
    278208: (1308118, "Healing received cooldown", None),
    278218: (1306682, "Rumination retry proc", "Rumination miss and proc-chaining behaviour is unverified"),
    278238: (1306650, "Spell mana cost reduction", None),
    278264: (1306681, "Off-hand hit bonus", None),
    278299: (1298505, "Threat reduction", None),
    278440: (1307208, "Conditional Stormstrike cooldown", None),
    278963: (1308939, "Conditional Flame Shock extension", "Native Flame Shock extension has an unverified duration cap"),
    280206: (1307940, "Holy damage proc with creature bonuses", None),
}
AREA_BONUSES = {
    278253: (6, {"31": 10}, "Wasteland mana regeneration"),
    278450: (7, {"4": 18, "5": 6}, "Haunted area spell and healing bonus"),
    278656: (3, {"4": 21, "5": 21}, "Snowy area spell power"),
    278920: (2, {"23": 5}, "Mountainous area block bonus"),
}

# Additional Go registrations and native area stats checked against the December 11 hotfix.
DECEMBER_11_EFFECTS = {
    278219: (1306765, "Storm Shot proc", None),
    278278: (1306786, "Holy Strike cooldown reduction on Judgement against Beasts",
             "Native cooldown reduction includes Swift Judgement without an in-game confirmation"),
    278929: (1298502, "Reduced threat", None),
    279493: (1292684, "Increased threat", None),
}
DECEMBER_11_AREAS = {
    278268: (2, {"4": 18, "5": 6}, "Mountainous healing and damage bonus"),
    278433: (7, {"14": 12, "15": 12}, "Additional Haunted-area attack power"),
}


def _reviewed_issues(item_id, native, issues, revision):
    replacements = {}
    effect = NATIVE_EFFECTS.get(item_id)
    if revision == DECEMBER_11_REVISION:
        effect = DECEMBER_11_EFFECTS.get(item_id, effect)
    if effect and any(e.get("buffId") == effect[0] for e in native.get("itemEffects", ())):
        replacements[effect[1]] = effect[2]
    if item_id == 17064 and native.get("setId") == 241:
        replacements["Item set bonuses"] = None
    elif item_id in (18202, 18203, 18204, 18205) and native.get("setId") == 261:
        replacements["Item set bonuses"] = "Spirit of Eskhandar: four-piece summon is not implemented"
    area = AREA_BONUSES.get(item_id)
    if revision == DECEMBER_11_REVISION:
        area = DECEMBER_11_AREAS.get(item_id, area)
    if area and {"areaType": area[0], "stats": area[1]} in native["scalingOptions"]["0"].get("areaStats", ()):
        replacements[area[2]] = None
    pseudo = native.get("pseudoStats", ())
    if item_id == 278477 and len(pseudo) > 37 and pseudo[37] == 1:
        replacements["Feral Combat skill"] = None
    result = [replacements.get(issue, issue) for issue in issues if replacements.get(issue, issue)]
    # The upstream UI distinguishes measured or datamined rates from provisional values.
    proc = native.get("procRate")
    if proc and proc.get("status") not in (1, 2):
        source = {3: "observed", 4: "TBC", 5: "Vanilla"}.get(proc.get("status"), "unknown")
        result.append(f"Native proc rate is provisional ({source})")
    return result


def simulation_item(item_id, native, snapshot, revision=None):
    """Return a SimItem and any reasons to withhold its result from promotion."""
    item_id = int(item_id)
    gear = snapshot["gear"]
    inv, kind = gear["inv"], gear["kind"]
    meta = snapshot.get("simulation", {})
    issues = list(meta.get("unmodelled", ()))
    if "ilvl" not in meta:
        issues.append("Raid tooltip has not been audited for this simulator")
    record = {"id": item_id, "name": snapshot["name"], "type": SLOTS[inv]}
    if inv in HANDS:
        record.update(weaponType=WEAPONS[kind], handType=HANDS[inv])
    elif record["type"] == 14:
        record["rangedWeaponType"] = RANGED[kind]
    elif kind in ("4.1", "4.2", "4.3", "4.4") and inv != 16:
        record["armorType"] = int(kind[-1])
    if snapshot.get("unique"):
        record["unique"] = True
    if snapshot.get("classes"):
        record["classAllowlist"] = [CLASSES[c.upper()] for c in snapshot["classes"]]

    stats = defaultdict(float)
    mobs = defaultdict(dict)
    skills = []
    for key, value in gear["stats"].items():
        stat = int(key)
        if stat in STATS:
            for dest in STATS[stat]:
                stats[str(dest)] += value
        elif stat in MOB_TYPES or stat - 8 in MOB_TYPES:
            attack = stat in MOB_TYPES
            mob = MOB_TYPES[stat if attack else stat - 8]
            for dest in (14, 15) if attack else (5,):
                mobs[mob][str(dest)] = value
        elif stat in WEAPON_SKILLS:
            skills.append({"skill": WEAPON_SKILLS[stat], "value": value})
        else:
            issues.append(f"Unmapped ForeverDB stat {stat}")
    if gear.get("armor"):
        stats["27"] = gear["armor"]
    props = {"stats": dict(stats)}
    if "ilvl" in meta:
        props["ilvl"] = meta["ilvl"]
    if mobs:
        props["mobTypeStats"] = [{"mobTypes": [mob], "stats": values} for mob, values in sorted(mobs.items())]
    if skills:
        props["weaponSkills"] = sorted(skills, key=lambda skill: skill["skill"])
    if "weapon_hit" in gear:
        low, high, speed = gear["weapon_hit"]
        record["weaponSpeed"] = speed
        props.update(weaponDamageMin=low, weaponDamageMax=high, unroundedDps=gear["dps"])
        if "spellSchool" in meta:
            record["spellSchool"] = meta["spellSchool"]
        if item_id in CASTER_WEAPONS and not native:
            issues.append("Caster weapon quality modifier unverified for Seal of Righteousness")
    record["scalingOptions"] = {"0": props}
    if native:
        # The CLI keeps the built-in version of an ID even if a player submits an override.
        original = native["scalingOptions"]["0"]
        expected = props.copy()
        if revision in (VERIFIED_REVISION, DECEMBER_11_REVISION):
            issues = _reviewed_issues(item_id, native, issues, revision)
            # The tooltip derives DPS from rounded endpoints. The DB retains the full
            # budget precision; both endpoints and the exact speed are still checked.
            if "unroundedDps" in expected and "unroundedDps" in original:
                if abs(expected["unroundedDps"] - original["unroundedDps"]) <= 1 / record["weaponSpeed"] + .01:
                    del expected["unroundedDps"]
        expected_fields = {k: v for k, v in record.items() if k != "scalingOptions"}
        # The December 11 client encodes the paladin restriction in the libram subtype itself.
        if (revision == DECEMBER_11_REVISION and item_id == 278278 and native.get("rangedWeaponType") == 7
                and "classAllowlist" not in native and expected_fields.get("classAllowlist") == [CLASSES["PALADIN"]]):
            del expected_fields["classAllowlist"]
        if any(original.get(k, {} if k == "stats" else None) != v for k, v in expected.items()) or any(
                native.get(k) != v for k, v in expected_fields.items()):
            issues.append("Built-in simulator item differs from the raid tooltip")
        # UIItem has source/quality/UI fields which SimItem protobuf cannot accept.
        fields = {"id", "name", "type", "armorType", "weaponType", "handType", "rangedWeaponType",
                  "qualityModifier", "weaponSpeed", "setName", "setId",
                  "scalingOptions", "itemEffects", "limitCategory", "unique", "pseudoStats",
                  "classAllowlist", "spellSchool"}
        record = {k: deepcopy(v) for k, v in native.items() if k in fields}
    return record, issues
