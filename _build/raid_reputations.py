"""Raid reputation rewards and quests checked from 2026-12-10 through 2026-12-18."""

# https://www.wowhead.com/forever/guide/reputation/the-watchers-quests-quartermaster-rewards
# https://legacyofwarcraft.com/db/forever/quest/97235.html (choose one ring at Friendly)
# https://www.wowhead.com/forever/item=277519 (the jewel upgrades your existing ring)
# https://www.wowhead.com/forever/item=280579 (Exalted, level 60 and Journeyman Riding)
WATCHER_RINGS = {
    4: (275968, 275969, 275970, 275971),
    5: (275972, 275973, 275974, 275975),
    6: (275976, 275977, 275979, 275980),
    7: (275981, 275982, 275983, 275984),
}
# https://www.wowhead.com/forever/news/how-to-open-the-locked-doors-in-barrow-deeps-to-fight-final-raid-bosses-384168
# Quest 96265 starts the chain. Thera awards the key on 96266 after the five shards and the Honored filigree.
BROOCH = 277136
BROOCH_QUEST = 96266
FIRST_ONES_FREE = 97266
SECRET_OF_THE_DEEPS = "Secret of the Barrow Deeps"
# https://forever.warcraftdb.com/api/data/node/quest/99602 (one guaranteed bag and 200 Guardians)
# https://us.forums.blizzard.com/en/wow/t/wow-forever-hotfixes-december-15-2026/2403040/1
WILD_KING_QUEST = 99602
BIG_BAUBLE_BAG = 294110
# https://forever.warcraftdb.com/api/data/node/quest/96344
FRIENDLY_ADVICE = 96344
SEAL_OF_ARMORCRAFTING = 274020
VENDORS = {
    266861: ["Nelanna Keeneye", "1452", "52.8", "40.4"],
    255151: ["Rhylin Stonethorn", "2482", "70.6", "51.2"],
    264797: ["Aisarra Nightmeadow", "2482", "71.0", "51.2"],
    268606: ["Thera Duskwhisper", "1452", "52.9", "40.4"],
}
# General rewards shown on the reputation track, outside the specialization's gear rankings.
# https://www.method.gg/wow-forever/guardians-of-hyjal-reputation-guide-and-all-item-rewards-in-wow-forever
REWARDS = {
    274025: ("Guardians of Hyjal Tabard", 2765, 7, 255151),
    274379: ("Rousing Seed Pod", 2765, 6, 255151),
    277153: ("Intricate Filigree", 2819, 5, 266861),
    277519: ("Nelanna's Enchanted Jewel", 2819, 5, 266861),
    280579: ("Gray Warden Saber Mount", 2819, 7, 266861),
}
# Aisarra offers one choice per profession quest at Friendly. Skill 300 is required to
# learn the chosen recipe. These choices do not grant reputation.
# https://www.wowhead.com/forever/guide/reputation/guardians-of-hyjal-quests-quartermaster-rewards
# https://www.wowhead.com/forever/quest=96414/choice-ammunition
# https://www.wowhead.com/forever/quest=96422/dust-to-dust
# https://www.wowhead.com/forever/quest=96404/a-useful-concoction
# https://www.curseforge.com/wow/addons/important-npcs/files/10273745 (Friendly, December 13)
PROFESSION_QUESTS = {
    96404: ("A Useful Concoction", "Alchemy", {
        274277: "Recipe: Flask of Natural Accuracy",
        274278: "Recipe: Flask of Natural Aggression",
        274279: "Recipe: Flask of Natural Precision",
        274280: "Recipe: Flask of Natural Swiftness",
    }),
    96414: ("Choice Ammunition", "Engineering", {
        274389: "Schematic: Swiftfeather Arrow",
        274390: "Schematic: Swiftstrike Shot",
    }),
    96422: ("Dust to Dust", "Enchanting", {
        274391: "Formula: Enchant Off Hand - Superior Intellect",
        274392: "Formula: Enchant Off Hand - Excellent Spirit",
        274395: "Formula: Enchant Shield - Excellent Stamina",
        274400: "Formula: Enchant Shield - Critical Strike",
    }),
}
QUEST_RECIPES = {number for _, _, choices in PROFESSION_QUESTS.values() for number in choices}
# On December 18, all four reward-from-q rows and Aisarra's quest-start/end rows list both factions.
# Spell IDs and the separate (PTR-only) application items, as shown on the item tooltips.
HYJAL_ENCHANTS = {
    "s1219577": (274391, 273598),
    "s1219578": (274392, 273599),
    "s1219581": (274395, 273602),
    "s1220623": (274400, 273605),
}
# Finished piece -> recipe item. Only the leg recipes have a verified Friendly requirement.
# https://www.wowhead.com/forever/npc=264797/aisarra-nightmeadow
LEG_RECIPES = {
    "Tailoring": [(273940, 274008, "Demonheart Leggings"), (273924, 273992, "Leggings of Conviction"),
                  (273904, 273972, "Manaflare Pants"), (273920, 273988, "Pants of Conviction")],
    "Blacksmithing": [(273908, 273976, "Justice Leggings"), (273916, 273984, "Justice Legguards"),
                      (273912, 273980, "Justice Legplates"), (273948, 274016, "Legguards of Glory"),
                      (273944, 274012, "Legplates of Glory")],
    "Leatherworking": [(273928, 273996, "Grimstitch Pants"), (273888, 273956, "Grovekeeper Kilt"),
                       (273896, 273964, "Grovekeeper Leggings"), (273892, 273960, "Grovekeeper Legguards"),
                       (273884, 273952, "Grovekeeper Trousers"), (276538, 276542, "Spiritcaller Kilt"),
                       (273932, 274000, "Spiritcaller Leggings"), (273936, 274004, "Spiritcaller Pants"),
                       (273900, 273968, "Wildstalker's Legguards")],
}
TRACK_REWARDS = frozenset(REWARDS).union(QUEST_RECIPES, {BROOCH})
CATALOG_ITEMS = TRACK_REWARDS.union(
    {BIG_BAUBLE_BAG, SEAL_OF_ARMORCRAFTING}, *WATCHER_RINGS.values(),
    (piece for rows in LEG_RECIPES.values() for piece, _, _ in rows)
)
# https://www.wowhead.com/forever/quest=97267 (one turn-in)
# https://foreverdb.wiki/faction/2765-guardians-of-hyjal/ (five outdoor and three raid quests)
# https://www.wowhead.com/forever/quest=93314 (also rewards the Cenarion Circle)
QUESTS = {
    2819: {"Unsullied Owl Statuette": 1500},
    2765: {"The Gods of the Summit": 200, "The Darkness Below": 200, "The Wild King Must Die": 200,
           "Paying Back the Pact": 150, "Ve'han's Fall": 150, "Work Well Done": 150, "Return to Jereman": 150,
           "Challenger of the Gods": 50},
    609: {"The Gods of the Summit": 200},
}
RAID_QUESTS = {"The Gods of the Summit", "The Darkness Below", "The Wild King Must Die", "Unsullied Owl Statuette"}
# https://www.wowhead.com/forever/quest=97235/a-ring-of-gems
QUEST_TURN_INS = {97235: (12655, 8)}


def apply_sources(db):
    """Keep more detailed upstream routes and preserve each ring's independent seen-in-game flag."""
    for standing, rings in WATCHER_RINGS.items():
        for number in rings:
            item = db.items.get(number)
            gate = ["r", "2819", str(standing), "The Watchers", "f"]
            if not item:
                continue
            if standing == 4:
                # The first ring costs only the quest's eight bars. The separate vendor route requires Honored.
                # https://www.wowhead.com/forever/item=275968/initiates-signet-of-ferocity
                known = item["sources"]
                quest = next((s for s in known if s[:2] == ["q", "97235"]), [])
                vendor = next((s for s in known if s[:2] == ["V", "266861"]), ["V", "266861", "", "", "f"])
                route = ["q", "97235", "A Ring of Gems", "60", "", quest[5] if quest else "f", *VENDORS[266861][1:], "f"]
                other = [s for s in known if s != quest and s != vendor and s != gate]
                item["sources"] = [route, vendor, gate, *other]
                item["groups"] = (item["groups"] - {"u"}) | {"q", "v", "e"}
            elif item["sources"] == [gate]:
                item["sources"] = [[*gate[:-1], "277519", gate[-1]]]
    for number, (name, faction, standing, vendor) in REWARDS.items():
        item = db.items.setdefault(number, {"name": name, "side": "", "twin": None, "limit": None, "flags": "n",
                                             "sources": [], "groups": frozenset("u")})
        if not item["sources"]:
            item["groups"] = frozenset("ve")
            item["sources"] = [["V", str(vendor), "", "", "f"],
                               ["r", str(faction), str(standing),
                                "The Watchers" if faction == 2819 else "Guardians of Hyjal", "f"]]
        if faction == 2819:
            item["phase"] = 1  # buying or using the reward requires reputation earned in Barrow Deeps
    for number, detail in VENDORS.items():
        db.vendors.setdefault(number, detail)

    def quest_reward(number, name, quest, title, npc=None, gate=None, level=""):
        item = db.items.setdefault(number, {"name": name, "side": "", "twin": None, "limit": None,
                                            "flags": "n", "groups": frozenset(), "sources": []})
        previous = [s for s in item["sources"] if s != gate and s[:2] != ["q", str(quest)]]
        location = VENDORS[npc][1:] if npc else ("", "", "")
        route = ["q", str(quest), title, level, "", "f", *location, "f"]
        item["groups"] = (item["groups"] - {"u"}) | ({"q", "e"} if gate else {"q"})
        item["sources"] = [route, *previous, *([gate] if gate else [])]
        if not previous:
            item["phase"] = 1

    quest_reward(BROOCH, "Brooch of the Wardens", BROOCH_QUEST, SECRET_OF_THE_DEEPS,
                 268606, ["r", "2819", "5", "The Watchers", "f"])
    quest_reward(277519, "Nelanna's Enchanted Jewel", FIRST_ONES_FREE, "First One's Free",
                 266861, ["r", "2819", "5", "The Watchers", "f"], level="60")
    quest_reward(BIG_BAUBLE_BAG, "Big Bauble Bag", WILD_KING_QUEST, "The Wild King Must Die", level="60")
    quest_reward(SEAL_OF_ARMORCRAFTING, "Seal of Armorcrafting", FRIENDLY_ADVICE, "Friendly Advice",
                 264797, ["r", "2765", "4", "Guardians of Hyjal", "f"], level="60")
    for quest, (title, _, choices) in PROFESSION_QUESTS.items():
        for number, name in choices.items():
            quest_reward(number, name, quest, title, 264797, ["r", "2765", "4", "Guardians of Hyjal", "f"])


def add_requirements(reading):
    """Supplement a saved Questie import. A future import that already has a quest counts it only once."""
    factions = dict(reading.get("factions", {}))
    for faction, quests in QUESTS.items():
        previous = factions.get(faction, {"quests": 0, "repeatable": 0, "once": {}, "methods": []})
        missing = {title: amount for title, amount in quests.items()
                   if not any(row[0] == title for row in previous["methods"])}
        factions[faction] = {**previous, "quests": previous["quests"] + len(missing),
                             "once": {side: previous["once"].get(side, 0) + sum(missing.values()) for side in "ah"},
                             "methods": previous["methods"] + [[title, amount, 0, "", 0, "", "", ""]
                                                               for title, amount in missing.items()]}
    items = dict(reading.get("items", {}))
    items[BROOCH] = [{"kind": "q", "side": "", "faction": 2819, "standing": 5,
                      "via": SECRET_OF_THE_DEEPS, "vendor": 268606}]
    for number, (_, faction, standing, vendor) in REWARDS.items():
        existing = items.get(number) or []
        if any(record["faction"] == faction and record["kind"] == "w" for record in existing):
            items[number] = [{"vendor": vendor, **record} if record["faction"] == faction
                             and record["kind"] == "w" else record for record in existing]
        else:
            items[number] = [*existing, {"kind": "w", "side": "", "faction": faction,
                                         "standing": standing, "vendor": vendor}]
    for standing, rings in WATCHER_RINGS.items():
        for number in rings:
            items.setdefault(number, [{"kind": "w", "side": "", "faction": 2819, "standing": standing}])
    for profession, recipes in LEG_RECIPES.items():
        prefix = "Plans" if profession == "Blacksmithing" else "Pattern"
        for piece, pattern, name in recipes:
            existing = items.get(piece, [])
            if not any(row["kind"] == "r" and row["faction"] == 2765 for row in existing):
                items[piece] = [*existing, {"kind": "r", "side": "", "faction": 2765, "standing": 4,
                                          "vendor": 264797, "recipe": pattern, "via": f"{prefix}: {name}",
                                          "profession": profession, "skill": 300}]
    for _, profession, choices in PROFESSION_QUESTS.values():
        for number, name in choices.items():
            items[number] = [{"kind": "r", "side": "", "faction": 2765, "standing": 4,
                              "vendor": 264797,
                              "profession": profession, "skill": 300, "recipe": number, "via": name}]
    enchants = dict(reading.get("enchants", {}))
    for spell, (formula, _) in HYJAL_ENCHANTS.items():
        enchants[spell] = {**items[formula][0], "scroll": False}
    return {**reading, "items": items, "enchants": enchants,
            "vendors": {**VENDORS, **reading.get("vendors", {})}, "factions": factions}
