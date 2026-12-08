"""Compatibility of sustained, personal consumable buffs in WoW Forever.

groups() returns hard exclusions. shared_stats() names the effects for which only
the largest amount among the chosen elixirs, scrolls and Jujus contributes.
The keys are those used in a consumable reading's stats and extras. A Well Fed
meal, for instance, adds its full Strength to the largest Strength from that pool.

Sources checked on 2026-12-08:
https://www.wowhead.com/forever/guide/consumables-elixirs-stacking-overview-guide
https://www.icy-veins.com/wow-forever/enhancement-shaman-melee-dps-pve-consumables-consumables
https://www.curseforge.com/wow/addons/buffnag/files/10051468
https://www.icy-veins.com/wow-forever/frost-mage-ranged-dps-pve-consumables-consumables
https://github.com/wowsims/forever/blob/16b229439120e3e891e30a68e36168c9fc9c2c55/docs/evidence/EV-0185-elixir-stats-count-only-the-strongest-elixir.md
https://github.com/wowsims/forever/blob/16b229439120e3e891e30a68e36168c9fc9c2c55/docs/consumables.md

The character-sheet tests and the raid guide allow distinct attributes on two
crit elixirs, with just one crit bonus. WoWSims' equipment picker additionally
restricts the whole crit-elixir group to one item. Here that observed partial
overlap is represented per stat. The sim's strongest-only rule for scrolls
remains more conservative than one player's finding for Scroll of Intellect.
External raid buffs and class abilities depend on the actual party. Potions and
conjured items use cooldowns: they are separate decisions at a point in combat.
"""
from __future__ import annotations


# The supported elixirs' effects in the citation above and the game's captured
# tooltips. A new item needs its stacking/effect checked before joining a set.
_ELIXIRS = frozenset({
    6373, 9088, 9179, 9187, 9206, 9264, 12820, 13445, 13452, 13453, 13454,
    17708, 20004, 20007, 21546, 246948, 250328, 250329, 250332, 250333,
    250334, 250335, 250336, 250337, 250338, 250341, 250343, 250346,
    250347, 250348, 250349, 250350, 250351, 250354,
})
_JUJUS = frozenset({12451, 12458, 12460})
_SCROLLS = frozenset({4425, 4426, 10305, 10306, 10307, 10308, 10309, 10310})
_SHARED = _ELIXIRS | _JUJUS | _SCROLLS

# These five repeatable quest rewards compete for one buff. Spirit of Zanza
# also excludes that buff, but comes from the Zandalar Tribe.
BLASTED_LANDS_REWARDS = (8410, 8411, 8412, 8423, 8424)

# The groups reproduce the pinned database's first-aura groups for ordinary
# elixirs (e.g. 29/0 = Strength and 29/1 = Agility), and the raid guide's
# explicit overlaps for Phalanx and Wicked Regeneration. Crit on distinct
# attributes is handled by shared_stats instead. The two Firewaters share spell
# (17038); the raid guide groups them with Juju Might. Applying Juju Power
# removes Scroll of Strength in the in-game check recorded in EV-0185.
_EXCLUSIVE_ITEMS = {
    "strength-elixir": (9206, 13453, 250349, 250350),
    "agility-elixir": (9187, 250328),
    "intellect-elixir": (9179, 250354),
    "spirit-elixir": (250346, 250347),
    "healing-elixir": (250332, 250333),
    "health-elixir": (250329, 250334, 250335),
    "armor-elixir": (13445, 250329),
    "health-regen-elixir": (20004, 250336),
    "mana-regen-elixir": (20007, 250336, 250341),
    "agility-scroll": (4425, 10309),
    "attack-power-tonic": (12460, 12820, 246948),
    "strength-scroll-or-juju": (4426, 10310, 12451),
    "juju-or-greater-strength": (9206, 12451),
    "juju-or-grizzly": (12451, 250351),
    "blasted-lands": (*BLASTED_LANDS_REWARDS, 20079),
    "mage-familiar": (275069, 277483, 277493),
    "mage-staff-imbue": (277500, 277501, 277502),
    # Firestone and Spellstone use the Warlock's class imbue slot alongside Wizard Oil.
    # https://www.wowhead.com/forever/guide/classes/warlock/demonology/enchants-consumables-pve-dps
    "warlock-imbue": (13603, 13701),
    # These are the hands used in the single-target raid preset. A weapon
    # may also carry a sharpening stone or oil alongside its poison in Forever.
    "main-hand-poison": (8928,),
    "off-hand-poison": (8985,),
    "alcohol": (17048, 18269, 18284, 20709, 21114, 21151, 287972),
    "hit-food": (22237, 23327),
    "dragonbreath-chili": (12217,),
    "flask": (13506,),  # Flask of Petrification is catalogued as situational.
}
_GROUPS_BY_ITEM = {
    item: frozenset(group for group, members in _EXCLUSIVE_ITEMS.items() if item in members)
    for item in set().union(*_EXCLUSIVE_ITEMS.values())
}

# Oils and stones share a temporary-enchant slot on the same weapon. One slot
# here describes the selected weapon, not both hands. Class imbues and poisons
# can coexist with that slot in Forever, including the Mage's staff imbue.
_WEAPON_ENCHANTS = frozenset({
    2862, 2863, 2871, 3239, 3240, 3241, 3824, 3829, 7964, 7965, 12404, 12643, 18262,
    20744, 20745, 20746, 20747, 20748, 20749, 20750,
})


def groups(item: int, record: dict) -> frozenset[str] | None:
    """Whole-buff exclusions, an empty set for known compatible buffs, or None
    for an unknown rule or an item outside the sustained buff selection."""
    if item in _GROUPS_BY_ITEM:
        return _GROUPS_BY_ITEM[item]
    if record.get("category") == "flask":
        return frozenset({"flask"})
    if item in _WEAPON_ENCHANTS:
        return frozenset({"weapon"})
    if record.get("category") == "food" and "well fed" in record.get("text", "").lower():
        return frozenset({"well-fed"})
    if item in _SHARED:
        return frozenset()
    return None


def shared_stats(item: int, record: dict) -> frozenset[str]:
    """Stat keys that compete across eligible elixirs, scrolls and Jujus.

    All schools' damage, an individual school's damage, healing, flat health
    and Stamina have distinct keys in the captured readings.
    """
    if item not in _SHARED:
        return frozenset()
    return frozenset(str(stat) for block in ("stats", "extras") for stat in record.get(block, {}))
