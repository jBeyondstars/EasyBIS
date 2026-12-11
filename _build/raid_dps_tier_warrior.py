"""Use the raid-supplied major armor debuff in Arms/Fury APLs without recasting Sunder."""
from raid_sim_profiles import player


SIGNATURE_SPELL = {"WARRIOR-1": 21553, "WARRIOR-2": 23894}
SUNDER_GROUPS = {"Sunder Armor", "Sunder Armor: Refresh"}


def correct_rotation(request, profile):
    if profile.rsplit("-", 1)[0] not in SIGNATURE_SPELL:
        return
    effects = request["raid"].get("debuffs", {})
    if effects.get("exposeArmor") is not True or effects.get("sunderArmor") is not True:
        raise ValueError(f"{profile}: the paired raid-supplied major armor debuffs are required")
    rotation = player(request)["rotation"]
    groups = {g["name"]: g["actions"] for g in rotation["groups"] if g["name"] in SUNDER_GROUPS}
    if set(groups) != SUNDER_GROUPS or any(
        entry["action"].get("castSpell", {}).get("spellId", {}).get("spellId") != 11597
        for entries in groups.values() for entry in entries
    ):
        raise ValueError(f"{profile}: the Sunder group implementation changed")
    entries = rotation["priorityList"]
    refs = [row["action"].get("groupReference", {}).get("groupName") for row in entries]
    if not any(name in SUNDER_GROUPS for name in refs):
        return
    if any(refs.count(group) != 1 for group in SUNDER_GROUPS):
        raise ValueError(f"{profile}: expected one cast reference for each Sunder group")
    rotation["priorityList"] = [row for row, name in zip(entries, refs, strict=True) if name not in SUNDER_GROUPS]


def active_rotation(profile, native):
    spell = SIGNATURE_SPELL.get(profile.rsplit("-", 1)[0])
    if spell is None:
        return True
    actions = native["raidMetrics"]["parties"][0]["players"][0]["actions"]
    return any(action["id"].get("spellId") == spell and any(
        row.get("casts", 0) > 0 and row.get("damage", 0) > 0 for row in action["targets"]
    ) for action in actions)
