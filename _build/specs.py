"""What the lists change in ForeverDB's specs: the tanks' weights, and a Feral Druid that is a cat.

ForeverDB's data has three tank specs (role "Tank"): Protection Paladin, Protection Warrior and the Druid's
Feral Combat, which its weights, its enchants and its coach all treat as a bear. Two things are laid over them
(fdb.load, so the build and the tests rank the same database).

1. A tank's weights are completed (complete). ForeverDB's PvE profiles of the tanks weigh no weapon damage at
   all, so a weapon was ranked on its stamina and hit alone and a caster's blade stood among a Warrior's main
   hands. A weight ForeverDB gives is never changed; one it does not give takes what the game's own conversions
   say it is worth by the weights the profile does have:
     attack power   = (strength - 0.05 * block value) / 2
                                            a point of Strength is 2 attack power for the three classes, and
                                            0.05 block value, which is taken off first where the profile weighs it
     weapon damage  = attack power * the attack power a point of damage per second is worth (DPS_IN_ATTACK_POWER)
                                            14 for a white swing: 14 attack power add 1 damage per second to it, and
                                            in Forever a Druid's paw is built from its weapon's damage per second
                                            too. That is the most it can be: attack power also feeds abilities a
                                            weapon's damage does not. Where WoWSims Forever publishes weights for
                                            the spec, the ratio between its two weights is used instead: 5.3 for the
                                            Protection Warrior (14.0 for the bear, the same; none for the Paladin)
     agility        = dodge * 12 * the dodge a point of Agility gives, in percent, + armor * 2
                                            12 dodge rating are 1% dodge, a point of Agility is 2 armor
     spell damage   = spell power           spell power is spell damage and healing: to a tank's threat they are
                                            the same thing (ForeverDB's Paladin weighs the one and not the other)
   The conversions are WoWSims Forever's at commit 21377c070b: 2 attack power per Strength in sim/druid/druid.go,
   sim/paladin/paladin.go and sim/warrior/warrior.go, the block value and the armor in sim/core/character.go, 14
   attack power per damage per second in sim/core/constants.go, the dodge in sim/core/base_stats.go
   (dodgePerAgility), the ratings in sim/core/base_stats_auto_gen.go, the paw in sim/druid/forms.go and
   docs/evidence/EV-0041. The weights do not count an item's proc or on-use effect. corrections.complete_shields
   supplies the intrinsic block value in addition to the equip bonus of shields.

2. The Feral Druid is two specs (split_feral). ForeverDB's stays what it is, the bear, under the name
   "Feral (Bear)" and its number. A new spec, "Feral (Cat)", takes the next number: its PvE weights are the damage
   per second a point of each stat adds to a cat, as WoWSims Forever publishes them (CAT_PVE), its PvP weights
   are ForeverDB's Feral ones, which are one profile for both forms, and its enchants are ForeverDB's, ranked on
   the cat's weights (enchants_for). Only two weapons carry attack power "in Cat, Bear and Dire Bear forms" in
   WoWSims Forever's item database, both from raids. The corrected items carry stat 40, weighted like attack
   power only by the bear and cat.

3. Each spec is listed its own class's Zul'Gurub enchant only (own_enchants). ForeverDB's lists
   give the head and leg enchants of that raid's class quests to several classes each (the Rogue's Death's
   Embrace to the Druid, the Warrior's Presence of Might to the Paladin); WoWSims Forever's item database binds
   each to one class (CLASS_ENCHANTS), as Classic does.

4. An item whose worth to a role is mostly an effect is not given a figure it does not have (unvalued).
   corrections/effects.json names them by hand (for the tanks: The Lion Horn of Stormwind, whose 8 defense score
   half of the best trinket and whose armor proc scores nothing, Mark of Tyranny, Arena Grand Master, Quel'Serrar
   and Force Reactive Disk). In the lists of that role that are ranked on the
   weights, such an item has no score and stands level with the best picks, flag x: it is never a best pick
   itself, the addon shows it as their equal and prints no figure.

5. The PvP weight of Stamina follows the hotfixes of 2026-12-01 (pvp_stamina). Blizzard's notes (STAMINA_SOURCE):
   a point of Stamina above the first 20 gives 15 health, 10 before. ForeverDB's data of 2026-12-02 still has the
   weights it had before. Each spec's PvP Stamina weight is multiplied by the health a point now gives over the
   health it gave, 15 / 10 = 1.5: the addon's author chose that factor on 2026-12-02. A lower one, 1.5 * health
   before / health after (1.10 to 1.18, since every pool grew by about a third while damage did not), was measured
   and set aside; docs/audit-forever/endurance-jcj-2026-12-02.md keeps it. A spec whose weight in the data is not the
   one recorded here (PVP_STAMINA_BEFORE) keeps the data's: ForeverDB may revise its own weights, and the patch must
   not be counted twice.

6. The tanks' PvE weight of Stamina follows the same hotfixes, by less (tank_stamina): times 1.25, the addon's
   author's choice of 2026-12-02. The full 1.5 put Stamina above Defense and dodge: on the lists of what can be had
   before the raids it took the Protection Warrior's two Defense rings (12 Defense, 6 dodge) and the bear's and the
   Protection Paladin's dodge cloak for Stamina and armor. At 1.25 one ring of the Warrior's changes (3 Defense,
   6 dodge) and the cloak stays. Armor, Defense and dodge are worth more on a larger pool too, which is why the
   health a point gives is not the whole factor. The other roles' PvE weights are left alone: the author holds
   Stamina of no use to them there. Mark of Tyranny's health counts at the 15 a point gives now
   (tank_trinket_bonuses).
"""
from __future__ import annotations

import json
import re
from pathlib import Path
from dataclasses import dataclass, field

import pvp_insignia
import shockadin

TANK = "Tank"
EFFECTS_FILE = Path(__file__).resolve().parent / "corrections" / "effects.json"
CLASSES_FILE = EFFECTS_FILE.with_name("classes.json")
HUNTER = "HUNTER"
MORTAL_STRIKE_COOLDOWN = 6.0
TWO_HAND_NORMALIZED_SPEED = 3.3
RANGED_ATTACK_POWER = 39
# Separate from hit rating: only attacks with ranged weapons benefit. These are the five items in
# the Hunter's pools with PseudoStatRangedHitPercent in WoWSims Forever 21377c070b, db.json.
RANGED_HIT_PERCENT = {13255: 3, 17754: 1, 18296: 1, 18388: 1, 22207: 1}
STRENGTH, AGILITY, STAMINA, INTELLECT, SPIRIT = 4, 3, 7, 5, 6
BLOCK_RATING = 15
DEFENSE, DODGE, HIT, CRIT, HASTE, EXPERTISE, ATTACK_POWER, RANGED_ATTACK_POWER = 12, 13, 31, 32, 36, 37, 38, 39
SPELL_DAMAGE, SPELL_POWER, BLOCK_VALUE = 42, 45, 48
FERAL_ATTACK_POWER = 40
HUMANOID_ATTACK_POWER = 125
HEALING, MANA_PER_5, HOLY_DAMAGE = 41, 43, 84

ATTACK_POWER_PER_STRENGTH = 2
BLOCK_VALUE_PER_STRENGTH = 0.05
ATTACK_POWER_PER_DPS = 14   # a white swing's
# The attack power a point of a weapon's damage per second is worth, where WoWSims Forever 21377c070b publishes
# weights for the tank: MainHandDps over AttackPower. ui/specs/warrior/protection/presets.ts: 1.45 / 0.27 and
# 1.42 / 0.27 (its two builds), 5.3 between them; ui/specs/druid/feral_ep.ts (BearEp): 3.093 / 0.2209, 14.0.
DPS_IN_ATTACK_POWER = {"WARRIOR": 5.3, "DRUID": 14.0}
# Protection paladin main hand, WoWSims Forever a73af71451, Sageblade, 2,000 pre-raid boss fights of 180 s.
# +40 spell damage (generic or Holy) added 31.46/31.23 threat/s for Alliance/Horde.
# +10 main-hand DPS added 17.45/17.26. One spell damage is thus worth about 0.45 weapon DPS in threat.
PALADIN_SPELL_DAMAGE_IN_WEAPON_DPS = 0.45
ARMOR_PER_AGILITY = 2
RATING_PER_PERCENT = {DODGE: 12, HIT: 10, CRIT: 14, HASTE: 10}
DODGE_PERCENT_PER_AGILITY = {"DRUID": 0.05, "PALADIN": 0.0506, "WARRIOR": 0.05}

DRUID, FERAL = "DRUID", "feral"       # the class, and the slug ForeverDB gives its Feral Combat spec
BEAR_NAME, CAT_NAME, CAT_SLUG = "Feral (Bear)", "Feral (Cat)", "feral-cat"
# CatEp of ui/specs/druid/feral_ep.ts, WoWSims Forever 21377c070b (MIT License): "Cat is DPS per stat", measured on
# its reference build at 7 to 8% hit. The stats ForeverDB's data has; the weapon's damage per second is its
# PseudoStatMainHandDps.
CAT_SOURCE = "WoWSims Forever 21377c070b, ui/specs/druid/feral_ep.ts (CatEp)"
CAT_PVE = {STRENGTH: 0.594, AGILITY: 0.655, ATTACK_POWER: 0.244, FERAL_ATTACK_POWER: 0.244, HIT: 0.521, CRIT: 0.506, HASTE: 0.393,
           EXPERTISE: 0.490, "dps": 2.142}
CAT_ROLE = "Melee DPS"

# WoWSims Forever 07648faf, ui/specs/hunter/dps/presets.ts, TurretEpWeights.
# This ranged preset was measured on Marksmanship. It estimates item stats for
# SV Turret (builds/sv.siml), which also shoots at 12 yards without melee swings.
SURVIVAL_TURRET = {AGILITY: 1, INTELLECT: 0.64, RANGED_ATTACK_POWER: 0.34, HIT: 1.26,
                   CRIT: 0.87, HASTE: 0.75, MANA_PER_5: 0.41, "dps": 3.29}

# The head and leg enchants of Zul'Gurub's class quests, by the item that applies them, and the one class each is
# for: classAllowlist of the enchants of WoWSims Forever's item database (assets/database/db.json, 21377c070b).
CLASS_ENCHANTS = {"i19782": "WARRIOR", "i19783": "PALADIN", "i19784": "ROGUE", "i19785": "HUNTER", "i19786": "SHAMAN",
                  "i19787": "MAGE", "i19788": "WARLOCK", "i19789": "PRIEST", "i19790": "DRUID"}


@dataclass
class Report:
    completed: dict = field(default_factory=dict)   # (class, spec, profile) -> {stat: the weight it was given}
    humanoid_power: set = field(default_factory=set)  # (class, spec) with a conditional PvP weight added here
    bear: tuple | None = None                       # (class, spec) of ForeverDB's Feral Combat
    cat: tuple | None = None                        # (class, spec) of the cat added next to it
    shockadin: tuple | None = None                  # (class, spec) of the Shockadin added to the Paladin
    ranged: dict = field(default_factory=dict)      # (class, spec, profile) of a Hunter -> the weight its attack
    #                                                 power got, the ranged attack power's added
    unbound: dict = field(default_factory=dict)     # (class, spec) -> the other classes' enchants its
    #                                                 lists no longer hold
    stamina: dict = field(default_factory=dict)     # (class, spec) -> (the data's PvP Stamina weight, the one given)
    tank_stamina: dict = field(default_factory=dict)  # (class, spec, PvE profile) of a tank -> the same two weights


def load_effects(path=EFFECTS_FILE) -> dict:
    """{item id: the roles whose weights cannot say what it is worth}, as corrections/effects.json holds them."""
    path = Path(path)
    if not path.exists():
        return {}
    return {int(item_id): frozenset(record["roles"])
            for item_id, record in json.loads(path.read_text(encoding="utf-8")).get("items", {}).items()}


def load_effects_but(path=EFFECTS_FILE) -> dict:
    """{item id: the specs of its roles it is not for, by slug} ("but" in corrections/effects.json): Hand of Justice
    is a melee damage dealer's and adds 5 DPS to a Shockadin, measured, where its best trinkets add 9."""
    path = Path(path)
    if not path.exists():
        return {}
    return {int(item_id): frozenset(record["but"])
            for item_id, record in json.loads(path.read_text(encoding="utf-8")).get("items", {}).items() if record.get("but")}


def load_placed(path=EFFECTS_FILE) -> dict:
    """{item id: the item it follows}: the items placed by hand in the lists ranked by simulation (the "placed" part of
    corrections/effects.json)."""
    path = Path(path)
    if not path.exists():
        return {}
    return {int(item_id): int(record["after"])
            for item_id, record in json.loads(path.read_text(encoding="utf-8")).get("placed", {}).items()}


def load_class_only(path=CLASSES_FILE) -> dict:
    """item -> the classes that can wear it, for the pooled items the game restricts to some (corrections/classes.json).
    ForeverDB sorts its pools by armor type: without this a Rogue's tier piece is listed for a Druid."""
    path = Path(path)
    if not path.exists():
        return {}
    items = json.loads(path.read_text(encoding="utf-8"))["items"]
    return {int(item_id): frozenset(entry["classes"]) for item_id, entry in items.items()}


def load_class_unknown(path=CLASSES_FILE) -> frozenset:
    """The pooled items whose classes are not known: the simulator's database does not have them (classes.json)."""
    path = Path(path)
    return frozenset(json.loads(path.read_text(encoding="utf-8")).get("unknown", ())) if path.exists() else frozenset()


def ranged_power(db, report: Report) -> None:
    """Count an item's attack power as the ranged attack power it also is, in a Hunter's weights. ForeverDB weighed
    "ranged attack power" and gave "attack power" next to nothing, or nothing: a Drake Fang Talisman's 56 scored 0.
    Its data of 2026-11-30 gives each Hunter spec of its own the sum this made of the earlier ones (0.1 and 0.45 became
    0.55): an attack power that counts for at least its ranged part is left as the data has it, or it would count
    twice."""
    for number, spec in db.classes.get(HUNTER, {}).get("specs", {}).items():
        for profile, weights in spec["weights"].items():
            if spec["role"] == "Ranged DPS" and HIT in weights:
                weights["ranged_hit"] = weights[HIT] * RATING_PER_PERCENT[HIT]
            if weights.get(ATTACK_POWER, 0) < weights.get(RANGED_ATTACK_POWER, 0):
                weights[ATTACK_POWER] = round(weights.get(ATTACK_POWER, 0) + weights[RANGED_ATTACK_POWER], 3)
                report.ranged[HUNTER, number, profile] = weights[ATTACK_POWER]


# Average armor from the Lion Horn (725 armor on proc) against a frontal boss swinging every 2 s.
# The tank's avoidance changes its uptime. These are rounded means measured on both factions.
TANK_HORN_ARMOR = {("DRUID", 2): 193, ("PALADIN", 2): 172, ("WARRIOR", 3): 171}


def tank_trinket_bonuses(cls: str, spec: int, weights: dict) -> dict:
    """Contributions above passive defense and dodge, for the level-60 PvE tank lists."""
    armor = TANK_HORN_ARMOR.get((cls, spec))
    if armor is None:
        return {}
    # Mark of Tyranny gives 620 maximum health for 15 s every 5 min. A point of Stamina gives 15 health since the
    # hotfixes of 2026-12-01 (HEALTH_PER_STAMINA): its health is worth fewer points than it was.
    mark_stamina = (620 / HEALTH_PER_STAMINA[1]) * (15 / 300)
    bonuses = {14557: armor * weights.get("armor", 0), 13966: mark_stamina * weights.get(STAMINA, 0)}
    # Arena Grand Master's absorb can win on a short fight. Its nine-minute cooldown reverses
    # that comparison against Grip in the long tests, so it remains a situational alternative.
    if cls != "DRUID":
        # Defender's Grip Stabilizer gives 8% block for 15 s every 6 min. One percent takes 5 block rating.
        bonuses[272440] = 8 * 5 * (15 / 360) * weights.get(BLOCK_RATING, 0)
    return bonuses


def unvalued(db, cls: str, spec: int) -> frozenset:
    """The items a spec's weights cannot value: most of their worth to its role is an effect (db.effects). In a list
    ranked on the weights they get no score and stand level with the best picks (ladders.full_ladder)."""
    role, slug = db.classes[cls]["specs"][spec]["role"], db.classes[cls]["specs"][spec].get("slug")
    left_out = getattr(db, "effects_but", None) or {}   # item -> the specs of the role it is not for, by slug
    return frozenset(item_id for item_id, roles in (getattr(db, "effects", None) or {}).items()
                     if role in roles and slug not in left_out.get(item_id, ()))


def complete(weights: dict, cls: str) -> dict:
    """What a tank's weights lack, from the ones they have: {stat: weight}. Nothing ForeverDB gives is changed."""
    added = {}
    have = lambda stat: weights.get(stat, added.get(stat, 0))
    if ATTACK_POWER not in weights and have(STRENGTH):
        power = have(STRENGTH) - BLOCK_VALUE_PER_STRENGTH * have(BLOCK_VALUE)
        added[ATTACK_POWER] = round(power / ATTACK_POWER_PER_STRENGTH, 3)
    if "dps" not in weights and have(ATTACK_POWER):
        added["dps"] = round(have(ATTACK_POWER) * DPS_IN_ATTACK_POWER.get(cls, ATTACK_POWER_PER_DPS), 3)
    if SPELL_DAMAGE not in weights and have(SPELL_POWER):
        added[SPELL_DAMAGE] = have(SPELL_POWER)
    if AGILITY not in weights and cls in DODGE_PERCENT_PER_AGILITY and (have(DODGE) or have("armor")):
        dodge = have(DODGE) * RATING_PER_PERCENT[DODGE] * DODGE_PERCENT_PER_AGILITY[cls]
        added[AGILITY] = round(dodge + have("armor") * ARMOR_PER_AGILITY, 3)
    return added


def split_feral(db, report: Report) -> None:
    """Name ForeverDB's Feral Combat the bear it is, and add the cat as the Druid's next spec."""
    specs = db.classes.get(DRUID, {}).get("specs", {})
    bear = next((number for number, spec in specs.items() if spec["slug"] == FERAL and spec["role"] == TANK), None)
    if bear is None or any(spec["slug"] == CAT_SLUG for spec in specs.values()):
        return   # ForeverDB changed its Feral spec, or the cat is there already: nothing more is split
    cat = max(specs) + 1
    specs[bear]["name"] = BEAR_NAME
    pvp = dict(specs[bear]["weights"].get("pvp", {}))
    specs[cat] = {"name": CAT_NAME, "role": CAT_ROLE, "style": specs[bear]["style"], "slug": CAT_SLUG,
                  "weights": {"lvl": dict(CAT_PVE), "raid": dict(CAT_PVE), "pvp": pvp}, "added": True}
    db.classes[DRUID]["order"] = [number for spec in sorted(specs) if spec != cat
                                  for number in ((cat, spec) if spec == bear else (spec,))]
    per_spec = db.enchants.get(DRUID)
    if per_spec is not None:
        for profile in ("lvl", "raid"):
            per_spec[(cat, profile)] = enchants_for(db, DRUID, specs[cat]["weights"][profile])
    report.bear, report.cat = (DRUID, bear), (DRUID, cat)


def split_survival(db) -> None:
    hunters = db.classes.get(HUNTER, {}).get("specs", {})
    if any(spec["slug"] == "survival-ranged" for spec in hunters.values()):
        return
    melee = next((i for i, spec in hunters.items() if spec["slug"] == "survival" and spec["role"] == "Melee DPS"), None)
    if melee is None:
        return
    ranged = max(hunters) + 1
    # Preserve saved choices and single-target simulations under the original ID.
    # The dungeon archive was recorded on SV Turret under that same ID.
    hunters[melee].update(name="Survival (Melee)", dungeon_profile=None)
    weights = {}
    for profile, previous in hunters[melee]["weights"].items():
        weights[profile] = dict(SURVIVAL_TURRET)
        if profile != "raid":
            weights[profile].update({stat: previous[stat] for stat in (STAMINA, "armor") if stat in previous})
        if profile == "pvp":
            weights[profile].update({AGILITY: 1.10, RANGED_ATTACK_POWER: 0.40, INTELLECT: 0.17, "armor": 0})
    hunters[ranged] = {"name": "Survival (Ranged)", "slug": "survival-ranged", "role": "Ranged DPS", "style": "any",
                       "added": True, "weights": weights, "dungeon_profile": melee}
    per_spec = db.enchants.setdefault(HUNTER, {})
    marks = next((i for i, spec in hunters.items() if spec["slug"] == "marksmanship"), None)
    for profile, stats in weights.items():
        if profile == "pvp":
            continue
        enchanted = enchants_for(db, HUNTER, {**stats, ATTACK_POWER: stats[RANGED_ATTACK_POWER]})
        # Scopes include ranged weapon damage, which the plain stat parser cannot read.
        if scopes := per_spec.get((marks, profile), {}).get("rng"):
            enchanted["rng"] = list(scopes)
        per_spec[ranged, profile] = enchanted


def own_enchants(db, report: Report) -> None:
    """Keep the Zul'Gurub enchants only for the class that can obtain them."""
    for cls, per_spec in db.enchants.items():
        for (number, _), per_slot in per_spec.items():
            for key, entries in per_slot.items():
                kept = [(enchant, level) for enchant, level in entries if CLASS_ENCHANTS.get(enchant, cls) == cls]
                if len(kept) != len(entries):
                    report.unbound.setdefault((cls, number), set()).update(
                        enchant for enchant, _ in entries if CLASS_ENCHANTS.get(enchant, cls) != cls)
                    per_slot[key] = kept


def apply(db) -> Report:
    """Complete the tanks' weights, enforce class enchant restrictions, then split the Feral Druid: the cat's
    PvP weights are the completed ones, and its enchants are ranked among the ones a Druid can have."""
    report = Report()
    pvp_insignia.include(db)
    db.effects = load_effects()
    db.effects_but = load_effects_but()
    db.placed = load_placed()
    db.class_only = load_class_only()
    # The class line the game's tooltip shows (corrections.align keeps it) outranks the simulator's database,
    # which is of an older build and lacks the pieces new in Forever.
    db.class_only.update(getattr(db, "game_classes", None) or {})
    for item_id, record in getattr(db, "verified_sources", {}).items():
        if "quest_classes" in record:
            allowed = frozenset(record["quest_classes"])
            db.class_only[item_id] = allowed & db.class_only.get(item_id, allowed)
    db.class_unknown = load_class_unknown()
    own_enchants(db, report)
    for cls, data in db.classes.items():
        for number, spec in data["specs"].items():
            if spec["role"] != TANK:
                continue
            for profile, weights in spec["weights"].items():
                added = complete(weights, cls)
                if added:
                    weights.update(added)
                    report.completed[cls, number, profile] = added
    split_survival(db)
    ranged_power(db, report)
    # Preserve the published DPS weight for a 3.3-second weapon. A two-hander with the same
    # DPS but a different base damage roll gains or loses that difference on one Mortal Strike.
    arms = db.classes.get("WARRIOR", {}).get("specs", {}).get(1)
    if arms and arms.get("slug") == "arms":
        pvp = arms["weights"]["pvp"]
        pvp["weapon_hit"] = pvp["dps"] / (MORTAL_STRIKE_COOLDOWN + TWO_HAND_NORMALIZED_SPEED)
    split_feral(db, report)
    for spec in db.classes.get(DRUID, {}).get("specs", {}).values():
        if spec.get("slug") in (FERAL, CAT_SLUG):
            for weights in spec["weights"].values():
                if ATTACK_POWER in weights:
                    weights[FERAL_ATTACK_POWER] = weights[ATTACK_POWER]
    paladin = db.classes.get(shockadin.PALADIN, {}).get("specs", {})
    if not any(spec.get("slug") == shockadin.SLUG for spec in paladin.values()):   # applying twice adds it once
        report.shockadin = shockadin.add(db, enchants_for)
    # On a humanoid opponent this bonus adds the same melee and ranged AP as ordinary attack power.
    # Forever's equipment data separates these points from the weapon's permanent stats.
    for cls, data in db.classes.items():
        for number, spec in data["specs"].items():
            pvp = spec["weights"].get("pvp", {})
            if ATTACK_POWER in pvp and HUMANOID_ATTACK_POWER not in pvp:
                pvp[HUMANOID_ATTACK_POWER] = pvp[ATTACK_POWER]
                report.humanoid_power.add((cls, number))
    pvp_stamina(db, report)   # last: the cat, the Survival at range and the Shockadin copy their Stamina above
    tank_stamina(db, report)
    return report


# -- PvP Stamina after the hotfixes of 2026-12-01 (5. of the module's notes) ----------------------------------------

STAMINA_SOURCE = ("WoW: Forever hotfixes of December 1, 2026, Classes and Player versus Player "
                  "(https://news.blizzard.com/en-us/article/24315281/wow-forever-hotfixes-december-1-2026)")
HEALTH_PER_STAMINA = (10, 15)   # before and after the hotfixes, per point of Stamina above the first 20
# The PvP Stamina weight each spec had before the hotfixes: ForeverDB's, in its data up to 2026-12-02.5bdca88c (the
# cat copies the bear's, the Survival at range the Survival's, the Shockadin shockadin.FOREVERDB_PVP_STAMINA).
PVP_STAMINA_BEFORE = {
    ("DRUID", "balance"): 1.0, ("DRUID", "feral-cat"): 1.1, ("DRUID", "feral"): 1.1, ("DRUID", "restoration"): 1.0,
    ("HUNTER", "beast-mastery"): 0.8, ("HUNTER", "marksmanship"): 0.75, ("HUNTER", "survival"): 0.9,
    ("HUNTER", "survival-ranged"): 0.9,
    ("MAGE", "arcane"): 1.0, ("MAGE", "fire"): 1.0, ("MAGE", "frost"): 1.0,
    ("PALADIN", "holy"): 1.0, ("PALADIN", "protection"): 1.3, ("PALADIN", "retribution"): 1.0,
    ("PALADIN", "shockadin"): 1.0,
    ("PRIEST", "discipline"): 1.0, ("PRIEST", "holy"): 1.0, ("PRIEST", "shadow"): 1.0,
    ("ROGUE", "assassination"): 0.9, ("ROGUE", "combat"): 0.9, ("ROGUE", "subtlety"): 1.0,
    ("SHAMAN", "elemental"): 1.1, ("SHAMAN", "enhancement"): 1.0, ("SHAMAN", "restoration"): 1.1,
    ("WARLOCK", "affliction"): 1.1, ("WARLOCK", "demonology"): 1.3, ("WARLOCK", "destruction"): 1.0,
    ("WARRIOR", "arms"): 0.9, ("WARRIOR", "fury"): 0.9, ("WARRIOR", "protection"): 1.0,
}


def stamina_factor(cls: str, slug: str) -> float:
    """What the hotfixes of 2026-12-01 multiply a spec's PvP Stamina weight by: the health a point gives now over
    the health it gave, the same for every spec."""
    return HEALTH_PER_STAMINA[1] / HEALTH_PER_STAMINA[0]


def pvp_stamina(db, report: Report) -> None:
    """Give each spec the PvP Stamina weight of after the hotfixes of 2026-12-01, where the data still has the one
    of before (PVP_STAMINA_BEFORE). Three decimals: 0.75 becomes 1.125."""
    for cls, data in db.classes.items():
        for number, spec in data["specs"].items():
            key, pvp = (cls, spec.get("slug")), spec["weights"].get("pvp")
            if not pvp or key not in PVP_STAMINA_BEFORE or pvp.get(STAMINA) != PVP_STAMINA_BEFORE[key]:
                continue
            report.stamina[cls, number] = (pvp[STAMINA], round(pvp[STAMINA] * stamina_factor(*key), 3))
            pvp[STAMINA] = report.stamina[cls, number][1]


# -- The tanks' PvE Stamina after the same hotfixes (6. of the module's notes) --------------------------------------

TANK_STAMINA_FACTOR = 1.25   # the addon's author, 2026-12-02: 1.5 was too much against Defense and dodge
PVE_PROFILES = ("lvl", "raid")
# The PvE Stamina weight each tank had before the hotfixes: ForeverDB's, in its data up to 2026-12-02.5bdca88c.
TANK_STAMINA_BEFORE = {("DRUID", "feral"): 1.0, ("PALADIN", "protection"): 1.0, ("WARRIOR", "protection"): 1.0}


def tank_stamina(db, report: Report) -> None:
    """Give each tank the PvE Stamina weight of after the hotfixes of 2026-12-01, where the data still has the one
    of before (TANK_STAMINA_BEFORE): a weight ForeverDB revised is kept, and applying twice counts once."""
    for cls, data in db.classes.items():
        for number, spec in data["specs"].items():
            before = TANK_STAMINA_BEFORE.get((cls, spec.get("slug")))
            if before is None or spec.get("role") != TANK:
                continue
            for profile in PVE_PROFILES:
                weights = spec["weights"].get(profile)
                if weights and weights.get(STAMINA) == before:
                    weights[STAMINA] = round(before * TANK_STAMINA_FACTOR, 3)
                    report.tank_stamina[cls, number, profile] = (before, weights[STAMINA])


def order(db, cls: str) -> list:
    """A class's specs in the order the addon lists them: ForeverDB's, the cat before the bear."""
    data = db.classes[cls]
    return list(data.get("order") or sorted(data["specs"]))


# -- enchants for a spec ForeverDB has no ranking for -------------------------------------------------------------

_STAT_WORDS = {"agility": AGILITY, "strength": STRENGTH, "stamina": STAMINA, "intellect": INTELLECT, "spirit": SPIRIT,
               "attack power": ATTACK_POWER, "ranged attack power": RANGED_ATTACK_POWER, "defense": DEFENSE,
               "armor": "armor", "spell power": SPELL_POWER}
# What a caster's enchants add to those: a school's damage, the damage and the healing of spells written apart or
# together ("+18 Spell Damage and Healing" is one stat, spell power: named before the sentence is cut at its
# "and"), and mana regeneration ("5 mana per 5 sec.").
_SPELL_WORDS = {"holy damage": HOLY_DAMAGE, "damage spells": SPELL_DAMAGE, "healing spells": HEALING,
                "healing": HEALING, "mana regen": MANA_PER_5}
_TOGETHER = ("spell damage and healing", "healing and spell damage")
_MANA = re.compile(r"^(\d+) mana per 5 sec$")
_PERCENT_WORDS = {"dodge": DODGE, "hit": HIT, "critical strike": CRIT, "critical strike chance": CRIT, "haste": HASTE}
_ALL_STATS = (STRENGTH, AGILITY, STAMINA, INTELLECT, SPIRIT)
_AMOUNT_LAST = re.compile(r"^([a-z ]+?) \+(\d+)(%?)$")     # "Agility +15", "Dodge +1%"
_AMOUNT_FIRST = re.compile(r"^\+(\d+)(%?) ([a-z ]+)$")     # "+9 Agility", "+1% Critical Strike"


def enchant_stats(effect: str) -> dict | None:
    """The stats of an enchant, read in ForeverDB's sentence for it ("Attack Power +28/Dodge +1%"); None when a part
    of it is not a plain stat this module knows (Crusader, Living Stats, weapon damage, attack speed): what such an
    enchant is worth to a spec is not known here, and it is left out rather than guessed."""
    stats = {}
    effect = effect.lower()
    for words in _TOGETHER:
        effect = effect.replace(words, "spell power")
    for part in re.split(r"/|,| and ", effect):
        part = part.strip().rstrip(".")
        mana = _MANA.match(part)
        if mana:
            stats[MANA_PER_5] = stats.get(MANA_PER_5, 0) + int(mana.group(1))
            continue
        found = _AMOUNT_LAST.match(part)
        if found:
            name, amount, percent = found.group(1), int(found.group(2)), found.group(3)
        else:
            found = _AMOUNT_FIRST.match(part)
            if not found:
                return None
            amount, percent, name = int(found.group(1)), found.group(2), found.group(3)
        if name == "all stats" and not percent:
            keys, per_point = _ALL_STATS, 1
        elif percent and name in _PERCENT_WORDS:
            keys, per_point = (_PERCENT_WORDS[name],), RATING_PER_PERCENT[_PERCENT_WORDS[name]]
        elif not percent and name in _STAT_WORDS:
            keys, per_point = (_STAT_WORDS[name],), 1
        elif not percent and name in _SPELL_WORDS:
            keys, per_point = (_SPELL_WORDS[name],), 1
        else:
            return None
        for key in keys:
            stats[key] = stats.get(key, 0) + amount * per_point
    return stats


def enchants_for(db, cls: str, weights: dict) -> dict:
    """{slot key: [(enchant, level)], best first} for a spec ForeverDB ranks no enchant for: every enchant its lists
    hold for a slot key, whatever the class (they are one vocabulary for all, but for the enchants of another
    class, CLASS_ENCHANTS), ranked on the spec's weights. One whose effect is not plain stats, or is worth nothing
    to the spec, is left out."""
    seen = {}   # slot key -> {enchant: (level, its first place in ForeverDB's lists)}
    for per_spec in db.enchants.values():
        for (_, profile), per_slot in sorted(per_spec.items()):
            if profile != "raid":
                continue
            for key, entries in per_slot.items():
                known = seen.setdefault(key, {})
                for place, (enchant, level) in enumerate(entries):
                    if CLASS_ENCHANTS.get(enchant, cls) != cls:
                        continue
                    old = known.get(enchant)
                    known[enchant] = (min(level, old[0]), min(place, old[1])) if old else (level, place)
    ranked = {}
    for key, known in seen.items():
        scored = []
        for enchant, (level, place) in known.items():
            stats = enchant_stats((db.enchant_info.get(enchant) or ["", ""])[1])
            value = sum(weights.get(stat, 0) * amount for stat, amount in (stats or {}).items())
            if value > 0:
                scored.append((-round(value, 3), place, enchant, level))
        if scored:
            ranked[key] = [(enchant, level) for _, _, enchant, level in sorted(scored)]
    return ranked
