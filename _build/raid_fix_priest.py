"""Paired raw healing checks of attainable Conviction outfits on the hotfixed client data."""

from concurrent.futures import ThreadPoolExecutor
from copy import deepcopy
from hashlib import sha256
import json
from statistics import mean, stdev
import subprocess
from unittest.mock import patch

import raid_fix_healers as heal
import raid_fix_trials as rt
from raid_fix_stats import WORK
import test_addon
from raid_sim_profiles import player, SLOTS, gear_problem

OUT = WORK / "priest"
SPELLS = {1: {"spellId": 1316991, "tag": 1}, 2: {"spellId": 1240827}}
PROTOCOLS = {
    "témoin": (180, 0),
    "court": (60, 0),
    "soutenu": (180, 0),
    "2 soins": (180, 2),
    "soutien mana": (180, 0),
    "ouverture": (15, 0),
}
SEED = 121526


def prepared_game():
    paths = [
        WORK / p.name
        if p.parent.name == "Data" and p.name in ("Lists.lua", "Items.lua")
        else p
        for p in test_addon.toc_files()
    ]
    with patch.object(test_addon, "toc_files", return_value=paths):
        game = test_addon.Game(locale="enUS", saved="EasyBISDB={altCount=6}")
    game.ns.SetPhase(game.ns, 1)
    game.ns.SetPvPRewards(game.ns, "pve", False)
    return game


def equipment(ns, db, spec, side, weapon, native):
    ns.SetSide(ns, side)
    slots = ns.Ladders.For("PRIEST", spec, "pve")
    lookup = rt.focus.enchant_lookup(native["enchants"])
    enchants = {}
    for q in ns.Enchants.For("PRIEST", spec, 1).values():
        (effect,) = lookup[q.ids[1]]
        enchants[q.key] = effect
    gear = []
    for pos, slot in enumerate(SLOTS):
        pick = rt.focus.assigned(pos, slots)
        if slot == "main":
            pick = slots.main.healingBest[weapon]
        if slot == "off":
            pick = slots.off.healingBest[1] if weapon == 2 else None
        gear.append(rt.focus.item_piece(pick, pos, db, enchants, ()))
    if gear[14]["enchant"] != [8212, 8216][weapon - 1]:
        raise ValueError(gear)
    return gear


def variants(outfits, without_legs):
    for name, cap, n, dungeon in [
        ("0", 0, 0, 0),
        ("2", 0, 2, 0),
        ("4 raid", 0, 4, 0),
        ("4", 1, 4, 0),
        ("5 jambes", 1, 5, 0),
        ("5 double artisan", 2, 5, 0),
        ("6", 2, 6, 0),
        ("4 + 3 Vertueux", 1, 4, 3),
        ("8 Vertueux", 0, 0, 8),
        ("5 jambes + 3 Vertueux", 1, 5, 3),
        ("2 + 6 Vertueux", 0, 2, 6),
        ("0 + 3 Vertueux", 0, 0, 3),
        ("0 + 6 Vertueux", 0, 0, 6),
    ]:
        yield name, heal.best(outfits, cap, n, dungeon)
    yield "5 gants", heal.best(without_legs, 1, 5)
    yield "5 gants + 3 Vertueux", heal.best(without_legs, 1, 5, 3)


def scenario(parent, spec, side, gear, protocol, count, seed):
    seconds, jumps = PROTOCOLS[protocol]
    r = rt.raid_request(parent, f"PRIEST-{spec}-{side}", gear, count, seed)
    r["encounter"]["duration"] = seconds
    healer = player(r)
    if protocol == "soutien mana":
        r["raid"]["buffs"].update(arcaneIntellect=True, prayerOfSpirit=True)
        r["raid"]["parties"][0]["buffs"]["manaSpringTotem"] = 1
    if protocol != "témoin":
        spells = healer["rotation"]["priorityList"]
        action = deepcopy(spells[0])
        action["action"]["castSpell"]["spellId"] = SPELLS[spec]
        spells.insert(0, action)
    if jumps:
        healer["healerPriest"]["options"]["prayerOfMendingJumps"] = jumps
    return r


def measure(job):
    spec, protocol, req = job
    raw = json.dumps(req, sort_keys=True)
    key = sha256(raw.encode()).hexdigest()
    inp = OUT / (key + ".in.json")
    out = OUT / (key + ".json")
    if not out.exists():
        inp.write_text(raw, encoding="utf-8")
        subprocess.run(
            [
                str(WORK / "pack.exe"),
                "sim",
                "--infile",
                str(inp),
                "--outfile",
                str(out),
            ],
            check=True,
            capture_output=True,
        )
    result = json.loads(out.read_bytes())
    n = req["simOptions"]["iterations"]
    if (
        result.get("error")
        or result["iterationsDone"] != n
        or abs(result["avgIterationDuration"] - req["encounter"]["duration"]) > 1e-6
    ):
        raise ValueError((key, str(result.get("error"))[:240]))
    p = result["raidMetrics"]["parties"][0]["players"][0]
    hps = p["hps"]["allValues"]
    spell = SPELLS[spec]
    casts = (
        sum(
            t["casts"]
            for a in p["actions"]
            if a["id"].get("spellId") == spell["spellId"]
            and a["id"]["tag"] == spell.get("tag", 0)
            for t in a["targets"]
        )
        / n
    )
    if len(hps) != n or min(hps) <= 0 or (casts > 0) != (protocol != "témoin"):
        raise ValueError((key, casts))
    return hps, casts, p["secondsOomAvg"]


def main(review=False):
    count, seed = (8000, 912151) if review else (2000, SEED)
    OUT.mkdir(exist_ok=True)
    parent = rt.tier.read_parent()
    db = heal.database()
    members = heal.members(db)
    native = rt.sim.pack.read(WORK / "db.json")
    known = {i["id"] for i in native["items"]}
    game = prepared_game()
    rows = []
    with ThreadPoolExecutor(max_workers=5) as pool:
        for spec in (1, 2):
            for side in "ah":
                outfits = heal.solve(db, members, "PRIEST", spec, side)
                without_legs = heal.solve(
                    db, members, "PRIEST", spec, side, exclude=(273924,)
                )
                for weapon in (1, 2):
                    base = equipment(game.ns, db, spec, side, weapon, native)
                    cases = {}
                    for label, o in variants(outfits, without_legs):
                        if review and label not in (
                            "0",
                            "4",
                            "5 gants",
                            "5 jambes + 3 Vertueux",
                            "2 + 6 Vertueux",
                            "0 + 6 Vertueux",
                            "8 Vertueux",
                        ):
                            continue
                        gear = deepcopy(base)
                        for slot, i in zip(heal.ag.ARMOR, o.items, strict=True):
                            gear[SLOTS.index(slot)]["id"] = i
                        if gear_problem(gear, db, side, o.crafts) or any(
                            t and t["id"] not in known for t in gear
                        ):
                            raise ValueError(gear)
                        cases[label] = (o, gear)
                    for protocol in PROTOCOLS:
                        if review and protocol not in ("soutenu", "2 soins"):
                            continue
                        if spec == 1 and protocol == "2 soins":
                            continue
                        jobs = [
                            (
                                spec,
                                protocol,
                                scenario(
                                    parent, spec, side, gear, protocol, count, seed
                                ),
                            )
                            for _, gear in cases.values()
                        ]
                        data = dict(zip(cases, pool.map(measure, jobs), strict=True))
                        for label, (sample, casts, oom) in data.items():
                            o, gear = cases[label]
                            row = [
                                "Discipline" if spec == 1 else "Sacré",
                                "Alliance" if side == "a" else "Horde",
                                "Bâton" if weapon == 1 else "Clairvoyance",
                                protocol,
                                PROTOCOLS[protocol][0],
                                count,
                                seed,
                                label,
                                o.count,
                                o.crafts,
                                round(mean(sample), 2),
                                round(casts, 2),
                                round(oom, 2),
                            ]
                            for ref in ("0", "4", "0 + 6 Vertueux", "5 gants"):
                                diffs = [
                                    a - b
                                    for a, b in zip(sample, data[ref][0], strict=True)
                                ]
                                row.extend(
                                    [
                                        round(mean(diffs), 2),
                                        round(1.96 * stdev(diffs) / count**0.5, 2),
                                    ]
                                )
                            rows.append(
                                row + [" ".join(str(t.get("id", 0)) for t in gear)]
                            )
                        print(
                            spec,
                            side,
                            weapon,
                            protocol,
                            [(k, round(mean(s), 1)) for k, (s, _, _) in data.items()],
                            flush=True,
                        )
    heal.write(
        "pretre-controle" if review else "pretre",
        [
            "Spécialisation",
            "Faction",
            "Armes",
            "Combat",
            "Secondes",
            "Essais",
            "Graine",
            "Tenue",
            "T1",
            "Artisan",
            "HPS bruts",
            "Lancements prioritaires",
            "Secondes sans mana",
            "Δ vs 0",
            "± 95 % vs 0",
            "Δ vs 4",
            "± 95 % vs 4",
            "Δ vs 0 + 6 Vertueux",
            "± 95 % vs 0 + 6 Vertueux",
            "Δ vs 5 gants",
            "± 95 % vs 5 gants",
            "ID en ordre WoWSims",
        ],
        rows,
    )


if __name__ == "__main__":
    main()
    main(review=True)
