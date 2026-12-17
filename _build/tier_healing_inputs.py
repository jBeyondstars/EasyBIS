"""Export corrected healing inputs for tier_restoration.mjs."""

import tier_campaign as t
import raid_fix_healers as h

db = h.database()
ts = t.catalog(db)
roles = t.rt.tier.read_parent()["profiles"]
out = dict(items={}, profiles={})
buffs = {
    "graceOfAirTotem": "grace_of_air",
    "leaderOfThePack": "leader_of_the_pack",
    "markOfTheWild": "mark_of_the_wild",
    "powerWordFortitude": "power_word_fortitude",
    "strengthOfEarthTotem": "strength_of_earth",
    "windfuryTotem": "windfury_totem",
}
for cls in ("DRUID", "SHAMAN"):
    for side in "ah":
        name = f"{cls}-3-{side}"
        raid = roles[name]["request"]["raid"]
        cases = {}
        for k, g in t.sim.pack.read(t.ROOT / "roles" / (name + ".json"))[
            "gear"
        ].items():
            assert g[14]["enchant"] == 8212
            for pos, item in enumerate(g):
                if item:
                    out["items"][item["id"]] = dict(
                        name=db.items[item["id"]]["name"],
                        stats=db.gear[item["id"]]["stats"],
                        pos=pos,
                    )
            gear = t.ids(g)
            cases[k] = dict(
                gear=gear,
                sets=[
                    sum(i in ts for i in gear),
                    sum(t.ag.SET_OF.get(i) in t.ag.DUNGEON_OWNERS for i in gear),
                ],
            )
        out["profiles"][name] = dict(
            cases=cases,
            buffs=[buffs[k] for k, v in raid["buffs"].items() if v],
            race=raid["parties"][0]["players"][0]["race"][4:].replace(
                "NightElf", "Night Elf"
            ),
        )
t.save(t.ROOT / "restoration.json", out)
