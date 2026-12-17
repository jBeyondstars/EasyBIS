"""Rank ForeverDB's gear pools into best-in-slot ladders.

The scoring and the eligibility rules follow ForeverDB's addon (GearFinder.lua
GF.candidates, Auto.lua ns.gearScore), which is GPL-3.0 with an attribution
term. One choice differs from the addon's defaults and follows the
foreverdb.net/bis pages instead: items with no known source stay in, flagged,
so the addon can hide them.

One choice differs from the site: a PvP-rank reward (source group "p") is
ranked in the PvE list as well, on its stats like any other item. A rank 14
weapon can be the best PvE weapon there is; what a list is for does not say
what an item is worth. The site's pages leave those out of PvE:
full_ladder(..., rank_rewards=False) is the site's rule, kept to check the
ranking against the site (tests/compare_site.py).

The addon can leave the PvP rewards out again, of either list, with an option
it keeps per list: out of the PvE list and in the PvP list until the player
says otherwise. Every entry says whether it is one (pvp_reward), which is
wider than the site's rule: the Premier sets and the battlegrounds' rewards
count too.

One more choice differs from the site, for now: a Hunter's lists leave out what
is held in the off hand, until the game confirms what those pieces give a
Hunter. It is the developer's decision, and full_ladder's one line to remove.
"""
from __future__ import annotations

from dataclasses import dataclass, replace
from functools import lru_cache
import json
from pathlib import Path
from itertools import islice, product

import caster_gear
import enchantments
import feral_gear
import hunter_bm
import phases
import audited_gear
import pvp_insignia
import random_suffix
import raid_estimates
import raid_budgets
import raid_measured
import ranks
import reputations
import relics
import simulated
import tank_options
import situational_gear
import raid_dps_outfits
import specs

# Easy BIS slot -> the ForeverDB pools it reads. Rings and trinkets fill two slots from one pool.
SLOTS = (
    ("head", ("head",)), ("neck", ("neck",)), ("shoulder", ("shoulder",)), ("back", ("back",)),
    ("chest", ("chest",)), ("wrist", ("wrist",)), ("hands", ("hands",)), ("waist", ("waist",)),
    ("legs", ("legs",)), ("feet", ("feet",)), ("finger", ("finger",)), ("trinket", ("trinket",)),
    ("main", ("mh", "2h")), ("off", ("oh",)), ("ranged", ("ranged",)),
)
PAIRED = frozenset(("finger", "trinket"))
MODES = {"pve": "raid", "pvp": "pvp"}  # Easy BIS list -> ForeverDB weight profile
# Legacy sources are preserved in the unmodified site comparison. Live rankings use Forever acquisition routes.
DISQUALIFIED_ITEMS = audited_gear.CLASSIC_DUNGEON_REWARDS | audited_gear.CLASSIC_RANK_ARMOR | {9449}
STAFF_OF_JORDAN = 873
HAND_OF_JUSTICE = 11815
HEART_OF_WYRMTHALAK = 22321
KING_MOSHS_TOOTH = 286613
LEI_OF_THE_LIFEGIVER = 19312
MILLIS_LEXICON = 18536
SOURCE_GROUPS = frozenset("qQvcdrwRpex")  # ForeverDB's source groups, minus "u" (no known source)
PVP_RANK_GROUP = ranks.RANK_GROUP
# What else is a PvP reward, besides the PvP-rank rewards: what the honor quartermasters and the
# battlegrounds' supply officers sell, by the npc id the data gives them, what a battleground's faction
# gives, and Forever's Premier sets. The quartermasters sell 80 Premier pieces in the data, which has no
# source for the 450 others: the name says what they are.
PVP_VENDORS = {
    12777: "Captain Dirgehammer", 12781: "Master Sergeant Biggins", 12782: "Captain O'Neal",    # Stormwind
    12805: "Officer Areyn",
    14581: "Sergeant Thunderhorn", 12792: "Lady Palanseer", 12793: "Brave Stonehide",           # Orgrimmar
    12799: "Sergeant Ba'sha",
    15127: "Samuel Hawke", 15126: "Rutherford Twing",              # Arathi Basin
    14753: "Illiyana Moonblaze", 14754: "Kelm Hargunth",           # Warsong Gulch
    13217: "Thanthaldis Snowgleam", 13219: "Jekyll Flandring",     # Alterac Valley
    32333: 'Captain "Dapper" Danik Blackshaft', 32334: "Nixi Fireclaw",   # the Dalaran crater (QuestieDB 1.1.7)
}
# The League of Arathor, The Defilers, Frostwolf Clan, Stormpike Guard, Warsong Outriders, Silverwing Sentinels
PVP_FACTIONS = frozenset((509, 510, 729, 730, 889, 890))
# Alterac Valley quest rewards: the insignia upgrades, Korrak, and Hero of the Stormpike/Frostwolf.
# These sources are recorded as quests, without a quartermaster or a reputation source.
PVP_QUESTS = frozenset((*range(7161, 7173), 7181, 7202, 8271, 8272))
PVP_SET = ranks.PREMIER
# Conditional gear that stays outside the ordinary pre-raid ranking.
PRERAID_OPTIONS = {
    ("WARRIOR", 1, "pvp", "main"): (12583,),
    ("PALADIN", 3, "pvp", "main"): (12583,),
    ("HUNTER", 3, "pvp", "main"): (12583, 13348),
    ("PRIEST", 3, "pvp", "finger"): (19325,),
}
PVP_REWARDS = {"pve": False, "pvp": True}  # whether a list counts them until the player says otherwise
ALTERNATIVES = 2      # picks shown after the best one(s), until the player asks for more
MAX_ALTERNATIVES = 6  # ... up to this many: what the data files keep of a ladder

HEALING = 41
SPELL_DAMAGE = (42, 45, 84, 85, 86, 87, 88, 89)
HIT = 31
INV_SHIELD, INV_ONE_HAND, INV_OFF_HAND, INV_TWO_HAND, INV_THROWN, INV_HELD = 14, 13, 22, 17, 25, 23
RANGED_INV = (15, 25, 26)
MELEE = "Melee DPS"
DAGGER = "2.15"   # item class.subclass
# The specs whose PvP list holds daggers only, by slot: Mutilate asks for one in each hand (WoWSims Forever,
# sim/rogue/talents_assassination.go). Backstab and Ambush ask for one in the main hand (backstab.go, ambush.go),
# and Subtlety's own talents feed them: Improved Ambush, Opportunity, Ghostly Strike's Ambush out of Stealth.
# Hemorrhage takes any weapon, but the stat weights that rank a PvP list cannot see what a mace gives up, so
# Subtlety's main hand holds daggers too. No Subtlety ability asks for one in the off hand: it stays open.
DAGGERS_ONLY = {("ROGUE", "assassination"): ("main", "off"), ("ROGUE", "subtlety"): ("main",)}

# Same vendor and reputation within each faction. The Arathi belts here are the
# level-48 versions, which do not belong to the separate leather and mail sets.
HEAVIER_ARMOR = {
    "shoulder": {271953: 271954, 271955: 271956, 272103: 272104, 272105: 272106},
    "waist": {20115: 20088, 20193: 20151},
}

# What the addon can filter on at run time: faction, items with no known source, items seen in Forever only,
# the content phase the list stops at, whether the PvP rewards count in the list (the addon's default:
# they do in the PvP list and not in the PvE one, PVP_REWARDS), and the PvP rank the week's cap allows
# (None: the list does not follow the cap).
RANK_CAPS = (None, *ranks.filter_caps())
FILTERS = tuple(product(("a", "h"), (False, True), (False, True), phases.PHASES, (True, False), RANK_CAPS))


@dataclass(frozen=True)
class Entry:
    item_id: int     # the id in ForeverDB's pool
    score: float
    side: str        # "": both factions wear item_id; "a" or "h": only that faction does
    twin: int | None  # the same piece for the other faction
    seen: bool       # seen in Forever by ForeverDB players
    new: bool        # new in Forever
    unsourced: bool  # no known source
    unique: bool
    two_hand: bool
    random: bool     # random bonus ("of the Bear")
    limit: str | None  # only one item of this category can be worn
    phase: int = phases.PRE_RAID  # the content phase it arrives with (phases.py)
    pvp: bool = False  # a PvP reward (pvp_reward): what the addon's option leaves out of a list
    rank: int = ranks.NO_RANK  # the PvP rank it needs (ranks.required)
    honor: bool = False  # a Premier piece: sold for honor, even when the data gives it no source
    placed: bool = False  # put at its rank from a close spec's measure (simulated.place): no score of its own
    level: bool = False  # most of its worth is an effect the weights cannot count (specs.unvalued): no score of its
    #                      own, it stands level with the best picks and is never one itself
    estimated: bool = False  # ranked by simulation on a score that is no full measure (SlotRanking.measured): the
    #                          simulator cannot wear it (a random bonus), or lacks its effect or its proc rate. It keeps
    #                          its rank, and the addon shows no score for it
    alternative_only: bool = False  # partial measurement in a faction-specific list
    pvp_utility: bool = False  # a situational option outside the ordinary alternatives limit
    paired_with: int | None = None  # the first ring or trinket held constant for a companion score
    model: str | None = None  # model or exclusion recorded for this faction and companion
    preraid_option: bool = False  # scored normally in later phases, situational in pre-raid
    situational_only: bool = False  # pre-raid rank relies on a condition or an explicit recommendation
    artisan_blocked: bool = False  # the selected outfit has filled its Artisan's Tier slots

    suffix: int | None = None  # the bonus id of the random suffix the piece was scored with (random_suffix.py)

    # Complete pre-raid sets beaten with this two-hander's recommended enchant.
    pre_raid_weapon_sets: tuple[tuple[str, int, int], ...] = ()
    mighty_healing: bool = False  # this score includes the two-handed +100 healing enchant
    weapon_set_side: str | None = None  # set only in the pre-raid view
    fourth_option: bool = False  # display this situational option fourth, including at the default list length
    recommended: bool = False  # ordered by its documented effect, without a numeric score
    set_id: int = 0
    set_bonuses: tuple = ()  # (threshold, weighted bonus in tenths), for stat-ranked armor only
    raid_estimate: bool = False  # eligible Phase 1 stat projection; omit numeric performance comparisons
    raid_measured: bool = False  # ordinal comparison on the same recorded Phase 1 outfit

    @property
    def stored(self) -> int:
        """The score as the data files hold it: tenths, rounded."""
        return round(self.score * 10)

    @property
    def unscored(self) -> bool:
        """Whether to omit the comparison score for this recommendation."""
        return self.raid_estimate or self.raid_measured or self.pvp_utility or not self._comparable_score

    @property
    def _comparable_score(self) -> bool:
        return not (self.placed or self.level or self.estimated or self.alternative_only or self.recommended)

    @property
    def can_be_best(self) -> bool:
        return (not self.artisan_blocked and self._comparable_score
                and (not self.pvp_utility or (not self.situational_only and self.stored > 0)))

    def shown(self, side: str) -> int | None:
        """The item a character of that faction wears for this entry."""
        if self.side in ("", side):
            return self.item_id
        return self.twin

    def passes(self, flt) -> bool:
        """flt: (faction, with the items of no known source, seen in Forever only, phase), then whether the
        PvP rewards count in the list, which they do when the filter does not say, and the rank the week's
        cap allows, None when the list does not follow it. A list that follows the cap counts the Premier
        pieces it allows, source known or not: the honor quartermasters sell them. A Classic rank reward
        no vendor sells (ranks.NOT_SOLD) counts only with the items of no known source."""
        side, with_unsourced, seen_only, phase, *rest = flt
        cap = rest[1] if len(rest) > 1 else None
        if self.shown(side) is None or self.phase > phase:
            return False
        if self.rank >= ranks.NOT_SOLD and not with_unsourced:
            return False
        if self.pvp and rest and not rest[0]:
            return False
        if cap is not None and self.rank > cap:
            return False
        if self.unsourced and not with_unsourced and not (cap is not None and self.honor):
            return False
        return self.seen or not seen_only


def score(db, item_id: int, weights: dict, cls: str, melee: bool = False, gear: dict | None = None,
          include_set: bool = True) -> float | None:
    """Weighted item stats. For a melee Hunter with corrected weights, value melee weapon DPS by the
    attack power that adds as much damage to white swings. Ranged weapons keep their published weight.
    `gear` is the piece with a random suffix, instead of the plain one."""
    gear = gear or db.gear.get(item_id)
    if gear is None:
        return None
    stats = gear["stats"]
    total = sum(weights[stat] * value for stat, value in stats.items() if stat in weights)
    total += weights.get("ranged_hit", 0) * specs.RANGED_HIT_PERCENT.get(item_id, 0)
    ranged = gear["inv"] in RANGED_INV
    if gear["dps"] > 0 and "dps" in weights and ranged == (cls == "HUNTER"):
        total += weights["dps"] * gear["dps"]
        if "weapon_hit" in weights and "weapon_hit" in gear:
            # Six seconds of white weapon damage plus one Mortal Strike. Normalization changes
            # the attack-power term of the strike; it leaves the weapon's own damage roll intact.
            low, high, _ = gear["weapon_hit"]
            total += weights["weapon_hit"] * ((low + high) / 2 - specs.TWO_HAND_NORMALIZED_SPEED * gear["dps"])
    elif gear["dps"] > 0 and melee and cls == "HUNTER" and not ranged:
        # ranged_power adds the ranged contribution to generic AP. Only its original melee part
        # applies here. This white-swing estimate cannot capture individual strikes or weapon speed.
        melee_power = weights[specs.ATTACK_POWER] - weights.get(specs.RANGED_ATTACK_POWER, 0)
        total += gear["dps"] * specs.ATTACK_POWER_PER_DPS * melee_power
    elif gear["wand"] and gear["dps"] and "wand" in weights:
        total += weights["wand"] * gear["dps"]
    # raid_launch separates bonus armor from base armor, including on rings.
    if "armor" in weights and 50 not in weights:
        total += weights["armor"] * (gear["armor"] + stats.get(50, 0))
    elif "armor" in weights:
        total += weights["armor"] * gear["armor"]
    extra = db.extra.get(item_id)
    if extra:
        if extra.get("hit") and HIT not in stats and HIT in weights:
            total += weights[HIT] * extra["hit"]
        if include_set:
            for stat, value in extra.get("set", {}).items():
                if stat in weights:
                    total += weights[stat] * value
    return total


def pvp_reward(item: dict) -> bool:
    """Whether an item of the source list is a PvP reward: of a PvP rank, of the honor quartermasters, of a
    battleground, or a piece of the Premier sets."""
    if PVP_RANK_GROUP in item["groups"] or item["name"].startswith(PVP_SET):
        return True
    for source in item["sources"]:
        number = int(source[1]) if len(source) > 1 and source[1].isdigit() else None
        if (source[0] in ("V", "v") and number in PVP_VENDORS
                or source[0] == "r" and number in PVP_FACTIONS
                or source[0] == "q" and number in PVP_QUESTS):
            return True
    return False


def _fits_style(pool: str, inv: int, style: str, dual_wields: bool) -> bool:
    if pool == "2h":
        return not (style == "shield" or (style == "dw" and dual_wields))
    if pool == "mh":
        return style != "2h"
    if pool == "oh":
        if style == "2h":
            return False
        if style == "shield":
            return inv == INV_SHIELD
        if style == "dw":
            return inv in (INV_ONE_HAND, INV_OFF_HAND)
    return True


def slot_ranking(db, cls: str, spec: int, mode: str, slot: str) -> simulated.SlotRanking | None:
    """The measured scores used in this cap-level EasyBIS slot, including the cat’s calibrated gear."""
    if not simulated.IN_USE or not getattr(db, "simulated", None):
        return None
    if mode == "pve" and db.classes[cls]["specs"][spec]["role"] == "Healer":
        return None
    return simulated.ranking(db, cls, spec, mode, slot) or feral_gear.ranking(db, cls, spec, mode, slot)


@lru_cache(maxsize=1)
def _enchanted_weapon_sets():
    folder = Path(__file__).parent / "corrections"
    balance = json.loads((folder / "balance_weapon_sets.json").read_text(encoding="utf-8"))
    casters = json.loads((folder / "caster_weapon_sets.json").read_text(encoding="utf-8"))
    return {"DRUID-1": balance["by_side"], **casters["specs"]}


class ProtectionPaladinWeapons(list):
    """Keep weighted scores and prefer Arbiter's Blade to the two physical alternatives in pre-raid."""

    def __init__(self, entries):
        super().__init__(entries)
        self.pre_raid = [entry for entry in entries if entry.phase == phases.PRE_RAID]
        first_physical = next((i for i, e in enumerate(self.pre_raid) if e.item_id in (279261, 279259)), len(self.pre_raid))
        arbiter = next((i for i, e in enumerate(self.pre_raid) if e.item_id == 11784), -1)
        if arbiter > first_physical:
            self.pre_raid.insert(first_physical, self.pre_raid.pop(arbiter))


class ArmsHelms(list):
    """Keep the raid ranking and recommend one costly hit helm to craft for pre-raid Arms."""

    def __init__(self, entries):
        super().__init__(entries)
        self.pre_raid = [entry for entry in entries if entry.phase == phases.PRE_RAID]
        helms = {entry.item_id: entry for entry in self.pre_raid}
        lionheart, stalwart = helms.get(12640), helms.get(250599)
        if lionheart and stalwart and lionheart.score > stalwart.score:
            # Keep Stalwart if it offers a route to hit for someone who cannot get Lionheart.
            if all(not stalwart.passes(flt) or lionheart.passes(flt)
                   for flt in FILTERS if flt[3] == phases.PRE_RAID):
                self.pre_raid = [entry for entry in self.pre_raid if entry != stalwart]


def _healing_role_key(stats, bonus, weights, role):
    healing = stats.get(HEALING, 0) + stats.get(specs.SPELL_POWER, 0)
    if healing <= 0:
        return None
    intellect = stats.get(specs.INTELLECT, 0) + bonus.get(specs.INTELLECT, 0)
    if role == "throughput":
        crit = stats.get(specs.CRIT, 0) + stats.get(caster_gear.SPELL_CRIT_RATING, 0)
        secondary = weights.get(specs.CRIT, 0) * crit + weights.get(specs.HASTE, 0) * stats.get(specs.HASTE, 0)
        return healing + bonus.get(HEALING, 0), secondary, intellect
    spirit = stats.get(specs.SPIRIT, 0) + bonus.get(specs.SPIRIT, 0)
    regen = (weights.get(specs.MANA_PER_5, 0) * stats.get(specs.MANA_PER_5, 0)
             + weights.get(specs.SPIRIT, 0) * spirit)
    return round(regen, 6), healing, intellect


def _healing_role_choices(db, weights, slot, entries, preferred_regen=None):
    """Best enchanted setups on permanent stats. The Insight proc has no assumed uptime.

    Both roles require healing or spell power on the item. Regen compares the profile's
    weighted MP5 and Spirit, then healing and Intellect. The held-item Wisdom formula
    has observed vendors. The +12 Spirit formula has no confirmed source.
    """
    ranked = {"regen": []}
    if slot == "main":
        ranked["throughput"] = []
    for entry in entries:
        if entry.phase > 1:
            continue
        gear = db.gear[entry.item_id]
        role = "throughput" if entry.two_hand else "regen"
        if slot == "off" and gear["inv"] not in (INV_HELD, INV_SHIELD):
            continue
        if slot == "main":
            spell = "s1248636" if entry.two_hand else "s1248757"
        else:
            spell = "s20016" if gear["inv"] == INV_SHIELD else "s1219579"
        if spell != "s1248757" and spell not in db.enchant_info:
            continue
        phase = max(entry.phase, phases.enchant_phase(db, spell))
        if phase > 1:
            continue
        bonus = specs.enchant_stats(db.enchant_info[spell][1]) if spell in db.enchant_info else {}
        # Inspect actual documented suffixes independently of the ordinary healer ranking.
        rolls = getattr(db, "suffixes", None)
        bonuses = rolls.adds.get(entry.item_id, {}) if rolls else {}
        variants = sorted(bonuses) if bonuses else (None,)
        if entry.random and not bonuses:
            continue
        for suffix in variants:
            worn = random_suffix.dressed(db, entry.item_id, gear, None, suffix)[0] if suffix else gear
            key = _healing_role_key(worn["stats"], bonus or {}, weights, role)
            if key is None:
                continue
            # The context order conveys the recommendation. An item score would mix units.
            pick = replace(entry, score=0, suffix=suffix, phase=phase, mighty_healing=role == "throughput",
                           raid_estimate=False, raid_measured=False)
            # Priest healing recommendations use the preferred piece in each hand with Insight.
            ranked[role].append(((role == "regen" and pick.item_id == preferred_regen, *key), pick))
    result = {}
    for role, choices in ranked.items():
        ordered = [pick for _, pick in sorted(choices, key=lambda pair: pair[0], reverse=True)]
        # Only the winner of each supported filter is used. Retain its exact suffix.
        needed = {next((e for e in ordered if e.passes(flt)), None) for flt in FILTERS if flt[3] in (0, 1)}
        result[role] = [e for e in ordered if e in needed]
    return result


def _healer_weapon_ladder(db, cls, spec, slot, entries):
    weights = db.classes[cls]["specs"][spec]["weights"]["raid"]
    enchants = db.enchants.get(cls, {}).get((spec, "raid"), {})
    priest = cls == "PRIEST" and spec in (1, 2)
    if priest:
        db = raid_budgets.reviewed(db)
    preferred_regen = None
    progression = entries
    if priest and slot == "main":
        preferred_regen = 278551  # Matron's Call
    elif priest and slot == "off":
        preferred_regen = LEI_OF_THE_LIFEGIVER
        entries = [e for e in entries if e.item_id != MILLIS_LEXICON]
        # Include the Alterac reputation reward in the default pre-raid and raid PvE lists.
        # Its vendor and faction requirements remain in the item catalogue.
        progression = [replace(e, pvp=False) if e.item_id == LEI_OF_THE_LIFEGIVER else e for e in entries]

    def for_phase(phase, candidates):
        bonuses = {}
        for key in ("w2h", "w1h", "held", "shield"):
            for enchant, required in enchants.get(key, ()):
                if (required <= db.meta["cap"] and enchant in db.enchant_info
                        and enchant not in enchantments.UNAVAILABLE and phases.enchant_phase(db, enchant) <= phase):
                    stats = specs.enchant_stats(db.enchant_info[enchant][1])
                    if stats is None:
                        continue
                    bonuses[key] = enchant, sum(weights.get(stat, 0) * amount for stat, amount in stats.items())
                    break
        enchanted = []
        for entry in candidates:
            if entry.phase > phase:
                continue
            if slot == "off":
                key = "shield" if db.gear[entry.item_id]["inv"] == INV_SHIELD else "held"
            else:
                key = "w2h" if entry.two_hand else "w1h"
            enchant, bonus = bonuses.get(key, (None, 0))
            enchanted.append(replace(entry, score=entry.score + bonus, mighty_healing=enchant == "s1248636"))
        return sorted(enchanted, key=lambda e: -e.score)

    result = OptionLadder(for_phase(phases.LATER, entries))
    result.pre_raid = for_phase(phases.PRE_RAID, progression)
    result.raid = for_phase(1, progression)
    result.healing_roles = _healing_role_choices(db, weights, slot, progression, preferred_regen)
    if priest and slot == "main":
        # These progression goals deliberately span weapon styles. Keep their order
        # outside the numeric two-hand vs. one-hand comparison and the two BiS goals.
        by_item = {entry.item_id: entry for entry in result.raid}
        result.healing_roles["raid-alternatives"] = [
            replace(by_item[item], score=0, raid_estimate=False, raid_measured=False)
            for item in (812, 13360, 22406) if item in by_item]
    return result


def full_ladder(db, cls: str, spec: int, mode: str, slot: str, level: int | None = None,
                rank_rewards: bool = True) -> list[Entry]:
    ours = rank_rewards and level in (None, db.meta["cap"])
    unsimulated = raid_estimates.pending(db, cls, spec, dict(SLOTS)[slot], mode) if ours else ()
    staged = _full_ladder(db, cls, spec, mode, slot, level, rank_rewards)
    if not unsimulated:
        return staged
    # New raid drops no simulation covers must not move the picks measured without them.
    entries = _full_ladder(db, cls, spec, mode, slot, level, rank_rewards, unsimulated)
    return raid_estimates.add_pending(entries, kept_ladder(slot, entries), kept_ladder(slot, staged), unsimulated)


def _full_ladder(db, cls, spec, mode, slot, level, rank_rewards, without=()) -> list[Entry]:
    weighed = {}
    entries = _ranked_ladder(db, cls, spec, mode, slot, level, rank_rewards, weighed, without)
    if not rank_rewards or (level is not None and level != db.meta["cap"]):
        return entries
    healing = mode == "pve" and db.classes[cls]["specs"][spec]["role"] == "Healer"
    if mode == "pve" and not healing and not (slot == "ranged" and cls in relics.CLASSES):
        raid_estimates.apply(db, cls, spec, slot, entries, weighed, slot_ranking(db, cls, spec, mode, slot))
    if healing and slot in ("main", "off"):
        entries = _healer_weapon_ladder(db, cls, spec, slot, entries)
    if slot == "ranged" and cls in relics.CLASSES:
        return _retain_outfit_items(cls, spec, mode, slot, relics.ranking(db, cls, spec, mode, entries))
    if slot in HEAVIER_ARMOR:
        variants = HEAVIER_ARMOR[slot]
        entries[:] = _prefer_heavier_armor(entries, variants)
        if hasattr(entries, "contexts"):
            entries.contexts = {key: _prefer_heavier_armor(rows, variants) for key, rows in entries.contexts.items()}
    options = []
    option_ids = situational_gear.item_ids(cls, spec, mode, slot)
    if slot == "trinket" and (cls == "HUNTER" or db.classes[cls]["specs"][spec]["role"] in {MELEE, "Tank"}):
        # The proc works with melee and ranged attacks and deals triple damage against Orcs.
        option_ids += (HEART_OF_WYRMTHALAK,)
    for item_id in option_ids:
        if (cls, spec, item_id) == ("DRUID", 2, 11810):
            # The bear has a dedicated fourth-place pre-raid recommendation.
            continue
        item = db.items.get(item_id)
        gear = db.gear.get(item_id)
        if not item or not gear or gear["req"] > db.meta["cap"]:
            continue
        flags = item["flags"]
        options.append(Entry(item_id=item_id, score=0, side=item["side"], twin=item["twin"],
                             seen="s" in flags, new="n" in flags, unique="U" in flags, random="r" in flags,
                             unsourced=not bool(item["groups"] & SOURCE_GROUPS), two_hand=False, limit=item["limit"],
                             phase=phases.item_phase(item), pvp=pvp_reward(item), rank=ranks.required(item, gear),
                             honor=ranks.sold_for_honor(item), pvp_utility=True))
    if options:
        entries = _annotatable(entries)
        entries.options = options
    trials = audited_gear.raid_trials(cls, spec) if mode == "pve" and not healing else ()
    if trials and (slot == "shoulder" or any(slot in trial["pieces"] for trial in trials)):
        entries = _annotatable(entries)
        if slot == "shoulder":
            entries.raid_trials = trials
        entries.trial_items = {trial["pieces"][slot] for trial in trials if slot in trial["pieces"]}
    if mode == "pve" and not healing:
        entries = raid_measured.apply(db, cls, spec, slot, entries)
    return _retain_outfit_items(cls, spec, mode, slot, entries)


def _retain_outfit_items(cls, spec, mode, slot, entries):
    trials = raid_dps_outfits.catalog().get((cls, spec), ()) if mode == "pve" else ()
    ties = raid_dps_outfits.equivalences().get((cls, spec), ()) if mode == "pve" else ()
    if trials or ties:
        entries = _annotatable(entries)
        if slot == "head":
            entries.dps_outfits = trials
            entries.dps_equivalences = ties
        ids = {w[i][0] for t in trials for i in raid_dps_outfits.POSITIONS[slot] for w in (t.reference, t.winner)}
        ids.update(item for t in ties if t.position in raid_dps_outfits.POSITIONS[slot] for item, _ in t.alternatives)
        retained = set(ids)
        for rows in (entries, *getattr(entries, "contexts", {}).values(), *getattr(entries, "raid_contexts", {}).values()):
            retained.update(e.item_id for e in rows if e.twin in ids)
        entries.trial_items = getattr(entries, "trial_items", set()) | retained
    return entries


def _prefer_heavier_armor(entries: list[Entry], variants: dict[int, int]) -> list[Entry]:
    by_id = {item_id: entry for entry in entries for item_id in (entry.item_id, entry.twin) if item_id}
    eligibility = ("seen", "unsourced", "phase", "pvp", "rank", "honor", "preraid_option", "situational_only")

    def replaced(entry: Entry) -> bool:
        for side in ("a", "h"):
            item_id = entry.shown(side)
            if item_id is None:
                continue
            replacement_id = variants.get(item_id)
            heavier = by_id.get(replacement_id)
            if (heavier is None or heavier.shown(side) != replacement_id or heavier.stored < entry.stored
                    or (heavier.unscored and not entry.unscored)
                    or any(getattr(heavier, key) != getattr(entry, key) for key in eligibility)):
                return False
        return True

    return [entry for entry in entries if entry.item_id not in variants or not replaced(entry)]


def _ranked_ladder(db, cls: str, spec: int, mode: str, slot: str, level: int | None, rank_rewards: bool, weighed,
                   without=()):
    """Every pick for the slot, best first, with no faction or source filter applied.

    rank_rewards=False is foreverdb.net/bis's rule: the PvP-rank rewards are left out of the PvE list, and a
    Hunter's list keeps what is held in the off hand.
    """
    level = level or db.meta["cap"]
    data = db.classes[cls]
    spec_def = data["specs"][spec]
    profile = MODES[mode]
    weights = spec_def["weights"][profile]
    if slot == "trinket" and spec_def["role"] in {"Healer", "Caster DPS"} and 32 in weights:
        # These profiles get their crit value from spells. Never credit a melee crit for the Eye.
        weights = {caster_gear.SPELL_CRIT_RATING: weights[32], **weights}
    if mode == "pvp" and (level != db.meta["cap"] or not rank_rewards):
        weights = dict(weights)
        weights.pop("weapon_hit", None)
        if db.specs and (cls, spec) in db.specs.humanoid_power:
            weights.pop(specs.HUMANOID_ATTACK_POWER, None)
    groups = SOURCE_GROUPS if rank_rewards or mode != "pve" else SOURCE_GROUPS - {PVP_RANK_GROUP}
    # The external-site comparison uses ForeverDB's unmodified candidate pool.
    disqualified = {*(DISQUALIFIED_ITEMS if rank_rewards else ()), *without}
    healer, hunter = spec_def["role"] == "Healer", cls == "HUNTER"
    dual_wields = level >= db.dual_wield.get(cls, 99)
    min_score = data["min"].get(profile, 1)
    # The specs a simulator ranked (simulated.py). The site's rule and other levels stay on the weights.
    ours = rank_rewards and level == db.meta["cap"]
    priest_healing = ours and cls == "PRIEST" and healer and mode == "pve"
    if priest_healing:
        db = raid_budgets.reviewed(db)
    manual_options = PRERAID_OPTIONS.get((cls, spec, mode, slot), ()) if ours else ()
    pre_raid_options = situational_gear.target_options(weights, spec_def["role"]).union(manual_options) if ours else ()
    if (ours and cls == "PALADIN" and spec_def.get("slug") == "protection"
            and mode == "pve" and slot == "main" and "dps" in weights):
        spell = weights["dps"] * specs.PALADIN_SPELL_DAMAGE_IN_WEAPON_DPS
        weights = {**weights, specs.SPELL_POWER: spell, specs.SPELL_DAMAGE: spell, specs.HOLY_DAMAGE: spell}
    ranked = slot_ranking(db, cls, spec, mode, slot) if ours else None
    weighted_sets = ours and ranked is None
    trinkets = (getattr(db, "pre_raid_trinkets", {}).get((cls, spec), {})
                if ranked and mode == "pve" and slot == "trinket" else {})
    pre_measured = {int(item) for side in ("a", "h") for item, row in trinkets.get(slot, {}).get(side, {}).items()
                    if row[3] == "measured" and row[0] is not None}
    placed = getattr(db, "placed", None) or {}   # the items put by hand after another one (corrections/effects.json)
    class_only = getattr(db, "class_only", None) or {}   # the classes of an item the game restricts (corrections/classes.json)
    # In a PvP list, which no simulator ranks: a Survival Hunter fights in melee, so its weapon's damage counts, and
    # a Rogue's dagger abilities ask for a dagger (DAGGERS_ONLY).
    melee = ours and mode == "pvp" and hunter and spec_def["role"] == MELEE
    daggers = ours and mode == "pvp" and slot in DAGGERS_ONLY.get((cls, spec_def.get("slug")), ())
    # What the weights cannot value (specs.unvalued) is listed whatever they give it: it stands level with the best.
    level_ids = specs.unvalued(db, cls, spec) if ours and ranked is None else frozenset()
    bonuses = {}
    if ours and ranked is None and (mode, slot) == ("pve", "trinket"):
        bonuses = specs.tank_trinket_bonuses(cls, spec, weights)
        level_ids = level_ids.difference(bonuses)
    two_hand_scores = {}
    if (ours and simulated.IN_USE and (cls, spec_def.get("slug"), mode, slot)
            == ("DRUID", "feral-cat", "pve", "main")):
        anchor = score(db, 12583, weights, cls)
        if anchor is not None:
            two_hand_scores = feral_gear.calibrated_two_hand_scores(anchor, weights[specs.ATTACK_POWER])

    entries, seen_ids = [], set()
    for pool in dict(SLOTS)[slot]:
        # A spec that is not ForeverDB's may have candidates of its own next to the class's (shockadin.borrowed).
        for item_id, item_level in (*data["pools"].get(pool, ()), *spec_def.get("pools", {}).get(pool, ())):
            if item_level > level or item_id in seen_ids or item_id in disqualified:
                continue
            seen_ids.add(item_id)
            gear, item = db.gear.get(item_id), db.items.get(item_id)
            if gear is None or item is None:
                continue
            set_id = audited_gear.SET_OF.get(item_id, 0) if weighted_sets else 0
            if weighted_sets and priest_healing and item_id in audited_gear.CONVICTION:
                set_id = 2104
            if cls not in class_only.get(item_id, (cls,)):
                continue   # another class's piece: ForeverDB pools by armor type
            if daggers and gear["kind"] != DAGGER:
                continue
            suffix = None
            measured_bonus = ranked.suffixes.get(item_id) if ranked else None
            if ours:
                gear, suffix = random_suffix.dressed(db, item_id, gear,
                                                     lambda worn: score(db, item_id, weights, cls, melee, worn),
                                                     measured_bonus)
                if measured_bonus and suffix != measured_bonus:
                    continue  # never assign a measured roll's score to the base item
            stats = gear["stats"]
            if not _fits_style(pool, gear["inv"], spec_def["style"], dual_wields):
                continue
            if hunter and gear["inv"] == INV_THROWN:
                continue
            if hunter and rank_rewards and gear["inv"] == INV_HELD:
                continue
            if ours and hunter and item_id == STAFF_OF_JORDAN:
                # Shared hit can score this caster staff even though its spell power
                # provides no Hunter weapon damage.
                continue
            if ours and hunter and item_id == HAND_OF_JUSTICE and spec_def["role"] == "Ranged DPS":
                continue   # The extra attack requires a melee hit.
            if ours and item_id == KING_MOSHS_TOOTH and cls == "ROGUE" and spec_def["slug"] == "combat":
                continue   # The beast bonus should not surface this low-ranked dagger.
            if (not healer and HEALING in stats and not any(stat in stats for stat in SPELL_DAMAGE)
                    and not (specs.FERAL_ATTACK_POWER in stats and specs.FERAL_ATTACK_POWER in weights)):
                continue
            sourced = bool(item["groups"] & groups)
            if not sourced and "u" not in item["groups"]:
                continue
            value = (score(db, item_id, weights, cls, melee, gear, include_set=not set_id) or 0.0) + bonuses.get(item_id, 0)
            value = two_hand_scores.get(item_id, value)
            armour_only = gear["armor"] > 0 and not gear["dps"] and not stats
            # A list ranked by simulation also holds what the weights give nothing and the simulator measures: a
            # trinket that is all proc, a weapon a Hunter only holds. The weights say what to list only where they rank.
            measured = ranked is not None and (ranked.scores.get(item_id, 0) > 0 or item_id in placed)
            if not (value >= min_score or (value > 0 and armour_only) or measured or item_id in level_ids
                    or item_id in pre_measured):
                continue
            flags = item["flags"]
            twin = item["twin"]
            if twin in disqualified or cls not in class_only.get(twin, (cls,)):
                twin = None
            weighed[item_id] = value
            estimated_roll = suffix is not None and suffix != measured_bonus
            if ranked:
                value = random_suffix.estimate(ranked, item_id, value) if estimated_roll else ranked.value(item_id, value)
            entries.append(Entry(
                item_id=item_id, suffix=suffix, score=value,
                set_id=set_id, set_bonuses=audited_gear.thresholds(set_id, weights),
                side=item["side"], twin=twin,
                seen="s" in flags, new="n" in flags, unique="U" in flags,
                unsourced=not sourced or (rank_rewards and reputations.unconfirmed_watcher_ring(item)),
                two_hand=gear["inv"] == INV_TWO_HAND, random="r" in flags or suffix is not None, limit=item["limit"],
                phase=phases.item_phase(item), pvp=pvp_reward(item),
                preraid_option=ours and item_id in pre_raid_options,
                situational_only=(item_id in manual_options or item_id in pre_raid_options and bool(
                    stats.get(specs.HUMANOID_ATTACK_POWER) and weights.get(specs.HUMANOID_ATTACK_POWER))),
                rank=ranks.required(item, gear), honor=ranks.sold_for_honor(item),
                estimated=ranked is not None and (estimated_roll or not ranked.measured(item_id))))

    # A few twin pairs have both ids in the pool: keep the Alliance one, which names the other as its twin.
    ids = {entry.item_id for entry in entries}
    entries = [entry for entry in entries if not (entry.side == "h" and entry.twin in ids)]
    entries.sort(key=lambda entry: (-entry.score, -weighed[entry.item_id], entry.item_id))
    if rank_rewards and level == db.meta["cap"]:
        entries = simulated.place(entries, simulated.placements(db, cls, spec, mode, slot))
        if ranked is None:
            entries = level_with_the_best(entries, level_ids)
        else:
            entries = after_their_anchor(entries, placed)
    if ours and mode == "pvp" and slot == "trinket" and pvp_insignia.ALLIANCE in db.items:
        entries = [entry for entry in entries if entry.item_id not in (pvp_insignia.ALLIANCE, pvp_insignia.HORDE)]
        entries.append(Entry(item_id=pvp_insignia.ALLIANCE, side="a", twin=pvp_insignia.HORDE, score=0,
                             seen=True, new=True, unique=True, two_hand=False, random=False, unsourced=False,
                             limit=None, pvp=True, rank=pvp_insignia.RANK, honor=True, pvp_utility=True))
    if ranked and mode == "pve" and slot == "main":
        rules = _enchanted_weapon_sets().get(f"{cls}-{spec}", {})
        enchants = db.enchants.get(cls, {}).get((spec, "raid"), {}).get("w2h", [])
        spell = "s1219580"  # Spellblasting
        if rules and any(key == spell and required <= level for key, required in enchants) and phases.enchant_phase(db, spell) == phases.PRE_RAID:
            wins = [(side, staff, one, off) for side, tests in rules.items()
                    for staff, one, off, gain, error in tests if gain > 2 * error]
            entries = [replace(e, pre_raid_weapon_sets=tuple(
                (side, one, off) for side, staff, one, off in wins if e.shown(side) == staff
            )) if e.two_hand else e for e in entries]
    if ranked and (cls, spec, mode, slot) == ("DRUID", 4, "pve", "trinket"):
        return feral_gear.PreRaidTrinkets(entries)
    if ours and ranked is None and (cls, spec, mode, slot) == ("DRUID", 2, "pve", "trinket"):
        return feral_gear.BearTrinkets(entries)
    if ours and (cls, spec, mode, slot) == ("PALADIN", 2, "pve", "main"):
        return ProtectionPaladinWeapons(entries)
    if ours and (cls, spec, mode, slot) == ("WARRIOR", 1, "pve", "head"):
        return ArmsHelms(entries)
    if ranked and (cls, spec, mode) == ("HUNTER", 1, "pve") and slot in hunter_bm.SLOTS:
        return hunter_bm.contextual_ladder(entries, slot, weighed)
    if ranked and mode == "pve":
        calibrated = db.simulated.by_faction.get((cls, spec), {})
        pre_contexts = hunter_bm.rank_contexts(entries, slot, weighed, trinkets).contexts if trinkets else None
        if slot in calibrated:
            result = hunter_bm.rank_contexts(entries, slot, weighed, calibrated, ranked.suffixes)
            if placed and any(entry.placed for entry in entries):
                result.contexts = {key: after_their_anchor(rows, placed) for key, rows in result.contexts.items()}
            entries = result
        if pre_contexts:
            entries = _annotatable(entries)
            entries.pre_contexts = pre_contexts
    return entries


def after_their_anchor(entries: list[Entry], placed: dict) -> list[Entry]:
    """The ladder with each item placed by hand (db.placed) right after the item it follows, with that item's score
    for the ladder to stay in order, and flagged: no score of its own, never a best pick. Without the item it
    follows, the ladder does not hold it."""
    for item_id, anchor in placed.items():
        entry = next((e for e in entries if e.item_id == item_id), None)
        if entry is None:
            continue
        entries = [e for e in entries if e.item_id != item_id]
        at = next((i for i, e in enumerate(entries) if e.item_id == anchor), None)
        if at is not None:
            entries.insert(at + 1, replace(entry, score=entries[at].score, placed=True, estimated=False))
    return entries


def level_with_the_best(entries: list[Entry], unvalued) -> list[Entry]:
    """The ladder with the items the weights cannot value (specs.unvalued) moved to its head, in the order they
    had, each with the first score for the ladder to stay in order, and flagged: that score is not its own."""
    moved = [entry for entry in entries if entry.item_id in unvalued]
    if not moved or len(moved) == len(entries):
        return entries
    rest = [entry for entry in entries if entry.item_id not in unvalued]
    return [replace(entry, score=rest[0].score, level=True) for entry in moved] + rest


def lead(entries: list[Entry]) -> Entry | None:
    """The first entry that can be a best pick: one with no score of its own never is, unless the list has
    nothing else."""
    first = next((entry for entry in entries if entry.can_be_best), None)
    if first:
        return first
    first = next((entry for entry in entries if not entry.pvp_utility and not entry.artisan_blocked), None)
    if first and not (first.estimated or first.alternative_only):
        return first


def first_with_options(entries: list[Entry], count: int) -> list[Entry]:
    """Keep the first ordinary entries and every situational option, in ladder order."""
    selected = []
    for entry in entries:
        if entry.pvp_utility:
            selected.append(entry)
        elif count > 0:
            selected.append(entry)
            count -= 1
    return selected


def picks(slot: str, visible: list[Entry], alternatives: int = ALTERNATIVES) -> tuple[list[Entry], list[Entry]]:
    """(best, alternatives) among the entries a character can see; alternatives: how many it asks for.

    Rings and trinkets have two best picks: the second is the next one that can
    be worn with the first (not from the same "only one of these" category).
    That second pick is one of the alternatives asked for: a slot lists the
    best pick and at most `alternatives` items after it, whatever the slot.
    """
    first = lead(visible)
    best = [first] if first else []
    if first and slot in PAIRED:
        second = next((e for e in visible if e is not first and e.can_be_best
                       and not (first.limit and e.limit == first.limit)), None)
        if second:
            best.append(second)
    chosen = {entry.item_id for entry in best}  # spares a comparison of every field, on every filter
    others = first_with_options([entry for entry in visible if entry.item_id not in chosen or entry not in best],
                                alternatives - max(0, len(best) - 1))
    fourth = next((entry for entry in others if entry.fourth_option), None)
    if fourth:
        others.remove(fourth)
        others.insert(3 - len(best), fourth)
    return [replace(e, pvp_utility=False) if e.pvp_utility else e for e in best], others


def _weapon_styles(main: list[Entry], off: list[Entry]):
    """Score the same distinct main-hand and off-hand picks that the addon offers together."""
    two = [entry for entry in main if entry.two_hand]
    one = [entry for entry in main if not entry.two_hand]
    two_best, one_best = lead(two), lead(one)
    others = [entry for entry in off if entry.item_id != one_best.item_id] if one_best else []
    off_best = lead(others)
    side = two_best.weapon_set_side if two_best else None
    measured = bool(side and one_best and off_best and
                    (side, one_best.shown(side), off_best.shown(side)) in two_best.pre_raid_weapon_sets)
    forced = getattr(main, "outfit_two_hand", None)
    if two_best and (forced if forced is not None else
                     not one_best or measured or two_best.stored >= one_best.stored + (off_best.stored if off_best else 0)):
        return (two, []), (one, others)
    if not one_best:
        return (main, off), ([], [])
    return (one, others), (two, [])


def weapon_lists(main: list[Entry], off: list[Entry]) -> tuple[list[Entry], list[Entry]]:
    """Main-hand and off-hand lists for the higher scoring weapon style."""
    return _weapon_styles(main, off)[0]


def other_weapons(main: list[Entry], off: list[Entry]) -> tuple[list[Entry], list[Entry]]:
    """The weapons of the style weapon_lists set aside, to offer as alternatives: (main hand, off hand).

    When the two-handers win: the one-handers, and the off hands that go with
    them (the best one-hander itself left out, as in weapon_lists). When the
    one-handers win: the two-handers, and no off hand. A spec that only has one
    of the two styles has nothing else to offer.
    """
    return _weapon_styles(main, off)[1]


def _needed(slot: str, visible: list[Entry]) -> list[Entry]:
    """What the addon reads of a slot's ladder under one filter (see picks and weapon_lists), with as many
    alternatives as a player can ask for: what he sees with fewer is the start of it."""
    best, alternatives = picks(slot, visible, MAX_ALTERNATIVES)
    needed = best + alternatives
    if slot == "main":
        for two_hand in (True, False):
            style = [entry for entry in visible if entry.two_hand == two_hand]
            needed.extend(first_with_options(style, 1 + MAX_ALTERNATIVES))  # also offered when this style loses
            first = lead(style)
            if first:
                needed.append(first)
    elif slot == "off":
        # A main-hand pick can remove either a displayed alternative or the first measured off-hand.
        needed = first_with_options(visible, 2 + MAX_ALTERNATIVES)
        needed.extend([entry for entry in visible if entry.can_be_best][:2])
    elif slot in ARTISAN_SLOTS and best and best[0].limit == "ArtisansTier":
        # A second crafted BiS in another slot can force this substitution at any alternative count.
        substitute = lead([entry for entry in visible if entry.limit != "ArtisansTier"])
        if substitute:
            needed.append(substitute)
    return needed


def _contexts(entries, phase):
    if phase == 1 and hasattr(entries, "raid_contexts"):
        return {**getattr(entries, "contexts", {}), **entries.raid_contexts}
    if phase == phases.PRE_RAID and hasattr(entries, "pre_contexts"):
        return entries.pre_contexts
    return getattr(entries, "contexts", {})


def visible(entries: list[Entry], flt, companion: int | None = None) -> list[Entry]:
    """Ordered entries for a filter and its equipped companion, if one was measured."""
    pre_raid = flt[3] == phases.PRE_RAID
    extra = [e for e in getattr(entries, "options", ()) if pre_raid and e.passes(flt)]
    conditional = {e.shown(flt[0]) for e in extra}
    contexts = _contexts(entries, flt[3])
    if contexts:
        entries = contexts.get((flt[0], companion), ())
    elif pre_raid and hasattr(entries, "pre_raid"):
        entries = entries.pre_raid
    elif flt[3] == 1 and hasattr(entries, "raid"):
        entries = entries.raid
    eligible = [replace(e, weapon_set_side=flt[0]) if e.pre_raid_weapon_sets and pre_raid else e
                for e in entries if e.passes(flt)]
    if not pre_raid:
        return eligible
    ranked = {e.shown(flt[0]) for e in eligible}
    return [replace(e, pvp_utility=True) if e.preraid_option or e.shown(flt[0]) in conditional else e
            for e in eligible] + [e for e in extra if e.shown(flt[0]) not in ranked]


ARTISAN_SLOTS = ("shoulder", "hands", "legs", "feet")


def visible_slots(slots: dict, flt, artisan_limit=1, standalone=None) -> dict:
    """Visible entries before the comparison of one-handed and two-handed sets."""
    result = {slot: visible(entries, flt) for slot, entries in slots.items()}
    comparisons = {} if standalone is not None else None
    audited_gear.rank_sets(result, comparisons)
    for slot in PAIRED:
        ladder = slots.get(slot)
        contexts = _contexts(ladder, flt[3])
        if not contexts:
            continue
        first = lead(result[slot])
        if first and (flt[0], first.shown(flt[0])) in contexts:
            held = first.shown(flt[0])
            companions = visible(ladder, flt, held)
            result[slot] = [first, *(e if e.paired_with == held else replace(e, paired_with=held)
                                     for e in companions)]
    off_contexts = _contexts(slots.get("off"), flt[3])
    if off_contexts:
        main = lead([entry for entry in result.get("main", ()) if not entry.two_hand])
        main_id = main.shown(flt[0]) if main else None
        if main_id and (flt[0], main_id) in off_contexts:
            result["off"] = visible(slots["off"], flt, main_id)
    trials = getattr(slots.get("shoulder"), "raid_trials", ())
    if trials and all(slot in result for slot, _ in SLOTS):
        _measured_armor(result, flt[0], trials, artisan_limit, comparisons)
    if flt[3] >= 1:
        choices = []
        for slot in ARTISAN_SLOTS:
            rows = result.get(slot, [])
            best = lead(rows)
            if best and best.limit == "ArtisansTier":
                substitute = lead([e for e in rows if e.limit != "ArtisansTier"])
                loss = best.stored - substitute.stored if substitute else float("inf")
                choices.append((-loss, slot, substitute))
        for _, slot, substitute in sorted(choices)[artisan_limit:]:
            result[slot] = ([substitute] if substitute else []) + [
                replace(e, artisan_blocked=True) if e.limit == "ArtisansTier" else e
                for e in result[slot] if e is not substitute]
    if comparisons:
        for slot, (winner, single) in comparisons.items():
            best = lead(result[slot])
            if best and best.item_id == winner:
                item = next((e for e in result[slot] if e.item_id == single and e.can_be_best), None)
                if item:
                    standalone[slot] = item
    return raid_dps_outfits.project(slots, result, flt, artisan_limit, standalone)


def _measured_armor(result, side, trials, artisan_limit, comparisons=None):
    # Ring partners and the winning weapon style are part of the simulator's reference.
    worn = dict(result)
    worn["main"], worn["off"] = weapon_lists(worn["main"], worn["off"])
    signature = []
    for slot, _ in SLOTS:
        n = 2 if slot in PAIRED else 1
        ids = [e.shown(side) for e in picks(slot, worn[slot], 0)[0]]
        signature.extend((ids + [0] * n)[:n])
    for trial in trials:
        if trial["side"] != side or trial["reference"] != signature:
            continue
        swaps = {}
        for slot, item in trial["pieces"].items():
            rows = result[slot]
            candidate = next((e for e in rows if e.shown(side) == item and e.can_be_best and not e.unscored), None)
            if candidate is None or lead(rows).unscored:
                break
            gain = round(trial["swaps"][slot][0] * 10)
            swaps[slot] = [replace(candidate, score=(lead(rows).stored + gain) / 10),
                           *(entry for entry in rows if entry is not candidate)]
        else:
            projected = [lead(swaps.get(slot, result[slot])) for slot in ARTISAN_SLOTS]
            if sum(bool(e and e.limit == "ArtisansTier") for e in projected) <= artisan_limit:
                if comparisons is not None:
                    for slot, rows in swaps.items():
                        single = lead(result[slot])
                        winner = rows[0]
                        if winner.item_id != single.item_id and trial["swaps"][slot][0] > 0:
                            comparisons[slot] = (winner.item_id, single.item_id)
                result.update(swaps)
            return


class OptionLadder(list):
    """Ordinary entries with additional pre-raid recommendations."""


def _annotatable(entries):
    return OptionLadder(entries) if type(entries) is list else entries


def kept_ladder(slot: str, ladder: list[Entry], retained=()) -> list[Entry]:
    """The part of the ladder the addon needs, whatever it filters on."""
    retained = set(retained) | getattr(ladder, "trial_items", set())
    raid_contexts = {}
    if hasattr(ladder, "raid_contexts"):
        raid_contexts = _keep_contexts(slot, ladder.raid_contexts, retained=retained, only_phase=1)
        retained.update(e.item_id for rows in raid_contexts.values() for e in rows)
    kept = _kept_ladder(slot, ladder, retained)
    if hasattr(ladder, "dps_outfits"):
        kept = _annotatable(kept)
        kept.dps_outfits = ladder.dps_outfits
        kept.dps_equivalences = getattr(ladder, "dps_equivalences", ())
    if hasattr(ladder, "healing_roles"):
        kept.healing_roles = ladder.healing_roles
    if raid_contexts:
        kept = _annotatable(kept)
        kept.raid_contexts = raid_contexts
    if hasattr(ladder, "raid_trials"):
        kept = _annotatable(kept)
        kept.raid_trials = ladder.raid_trials
    if hasattr(ladder, "pre_contexts"):
        kept = _annotatable(kept)
        kept.pre_contexts = _keep_contexts(slot, ladder.pre_contexts, pre_raid=True,
                                          options=getattr(ladder, "options", ()), retained=retained)
    if hasattr(ladder, "options"):
        kept = _annotatable(kept)
        kept.options = ladder.options
    return kept


def _keep_contexts(slot, source, pre_raid=False, options=(), retained=(), only_phase=None):
    contexts = {}
    for key, candidates in source.items():
        keep = {entry for entry in candidates if entry.preraid_option or entry.item_id in retained
                or (only_phase == 1 and entry.phase <= 1 and entry.set_bonuses)}
        for flt in FILTERS:
            if only_phase is not None and flt[3] != only_phase:
                continue
            if flt[0] != key[0] or (pre_raid and flt[3] != phases.PRE_RAID):
                continue
            conditional = _ranked_options(options, flt)
            eligible = [entry for entry in candidates if entry.passes(flt) and not (
                flt[3] == phases.PRE_RAID and (entry.preraid_option or entry.shown(flt[0]) in conditional))]
            if only_phase == 1:
                # The Artisan's Tier cap can require the best non-set substitute.
                keep.update(_needed(slot, eligible))
                if slot in audited_gear.ARMOR:
                    # A set can displace an ordinary item below several ordinal-only rows.
                    # Keep its scored alternatives for the same outfit search after export.
                    scored = (e for e in eligible if e.can_be_best and not e.unscored)
                    keep.update(islice(scored, 1 + MAX_ALTERNATIVES))
            keep.update(entry for entry in candidates if entry.passes(flt) and entry.shown(flt[0]) in conditional)
            groups = ([e for e in eligible if e.two_hand], [e for e in eligible if not e.two_hand]) \
                if slot == "main" else (eligible,)
            for group in groups:
                best, alts = picks(slot, group, MAX_ALTERNATIVES)
                keep.update(best + alts)
                if slot in ("main", "off"):
                    keep.update(group[:1 + MAX_ALTERNATIVES])
        contexts[key] = [entry for entry in candidates if entry in keep]
    return contexts


def _kept_ladder(slot, ladder, retained):
    if isinstance(ladder, hunter_bm.ContextLadder):
        # Older clients read only L rows. Keep every entry their original order needs,
        # as well as all new entries selected by any supported faction or weapon.
        contexts = _keep_contexts(slot, ladder.contexts, options=getattr(ladder, "options", ()), retained=retained)
        ids = {entry.item_id for entry in kept_ladder(slot, list(ladder), retained)}
        ids.update(e.item_id for rows in contexts.values() for e in rows)
        return hunter_bm.ContextLadder([entry for entry in ladder if entry.item_id in ids], contexts)
    if hasattr(ladder, "pre_raid"):
        ids = {e.item_id for flt in FILTERS for e in _needed(slot, visible(ladder, flt))}
        ids.update(retained)
        if isinstance(ladder, ProtectionPaladinWeapons):
            for side in ("a", "h"):
                # The pre-raid editor displays ten weapons per faction.
                ids.update(e.item_id for e in visible(ladder, (side, False, False, phases.PRE_RAID, False))[:10])
        kept = type(ladder)([e for e in ladder if e.item_id in ids])
        if not hasattr(kept, "pre_raid"):
            kept.pre_raid = [e for e in ladder.pre_raid if e.item_id in ids]
        if hasattr(ladder, "raid"):
            kept.raid = [e for e in ladder.raid if e.item_id in ids]
        return kept
    keep = {entry for entry in ladder if entry.preraid_option}
    for flt in FILTERS:
        conditional = _ranked_options(getattr(ladder, "options", ()), flt)
        eligible = [entry for entry in ladder if entry.passes(flt)]
        keep.update(entry for entry in eligible if entry.shown(flt[0]) in conditional)
        keep.update(_needed(slot, [entry for entry in eligible if not (
            flt[3] == phases.PRE_RAID and (entry.preraid_option or entry.shown(flt[0]) in conditional))]))
    return [entry for entry in ladder if entry in keep or entry.item_id in retained or entry.set_bonuses]


def _ranked_options(options, flt):
    """Additional pre-raid options still need their ordinary row when it gives them a rank."""
    return {entry.shown(flt[0]) for entry in options if flt[3] == phases.PRE_RAID and entry.passes(flt)}


def build_all(db) -> dict:
    """{class: {spec: {mode: {slot: [Entry]}}}} with the kept ladders."""
    out = {}
    for cls, data in db.classes.items():
        out[cls] = {}
        for spec in sorted(data["specs"]):
            duels = tank_options.DUELS.get((cls, spec), {})
            out[cls][spec] = {
                mode: {slot: kept_ladder(slot, full_ladder(db, cls, spec, mode, slot),
                                         duels.get(slot, ())[:2] if mode == "pve" else ()) for slot, _ in SLOTS}
                for mode in MODES}
    return out
