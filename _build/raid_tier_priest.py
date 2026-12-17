"""Healing priest outfits once every Conviction piece has a raid version (December 17).

raid_fix_priest.py compared them when the gloves and legs were crafted only. This replays its scenarios with
the six raid pieces: every way to leave one out of five, with and without Virtuous pieces. The outfits published
before stay in the comparison under "publié".
"""

import csv
from concurrent.futures import ThreadPoolExecutor
from copy import deepcopy
from statistics import mean, stdev

import raid_fix_healers as heal
import raid_fix_priest as priest
import raid_fix_trials as rt
import test_addon
from raid_sim_profiles import SLOTS, gear_problem

REPORT = "t1-pretre-2026-12-17"
PIECES = dict(tête=280918, épaules=280917, robe=280912, mains=280913, jambes=280915, pieds=280914)
CRAFTED = (273924, 273925, 273926, 273927)
REFERENCES = ("0", "4", "0 + 6 Vertueux", "publié")
# The armor the addon wore on December 16, in its slot order.
GLOVES = (280918, 280917, 280912, 278505, 273925, 278272, 18386, 280914)
MIXED = (280918, 280917, 280912, 226949, 226950, 226948, 273924, 280914)
VIRTUOUS = (226947, 226951, 226945, 278505, 226950, 278272, 226946, 226952)
SHORT = (280918, 280917, 226945, 226949, 226950, 226948, 226946, 226952)


def published(spec, side, weapon, protocol):
    if protocol == "2 soins":
        return SHORT
    if weapon == 2:
        return VIRTUOUS if spec == 1 else GLOVES
    return MIXED if spec == 2 and side == "a" else GLOVES


def variants(db, members, spec, side):
    everything = heal.solve(db, members, "PRIEST", spec, side, exclude=CRAFTED)
    for label, count, dungeon in (
            ("0", 0, 0), ("2", 2, 0), ("4", 4, 0), ("6", 6, 0), ("4 + 3 Vertueux", 4, 3), ("8 Vertueux", 0, 8),
            ("2 + 6 Vertueux", 2, 6), ("0 + 3 Vertueux", 0, 3), ("0 + 6 Vertueux", 0, 6)):
        yield label, heal.best(everything, 0, count, dungeon)
    for slot, item in PIECES.items():
        outfits = heal.solve(db, members, "PRIEST", spec, side, exclude=(*CRAFTED, item))
        yield f"5 sans {slot}", heal.best(outfits, 0, 5)
        yield f"5 sans {slot} + 3 Vertueux", heal.best(outfits, 0, 5, 3)


def main(finalists=None):
    count, seed = (8000, 912171) if finalists else (2000, 121726)
    priest.OUT.mkdir(exist_ok=True)
    parent = rt.tier.read_parent()
    db = heal.database()
    members = heal.members(db)
    native = rt.sim.pack.read(priest.WORK / "db.json")
    known = {i["id"] for i in native["items"]}
    ns = test_addon.Game(locale="enUS", saved="EasyBISDB={altCount=6}").ns
    ns.SetPhase(ns, 1)
    ns.SetPvPRewards(ns, "pve", False)
    rows, kept = [], {}
    with ThreadPoolExecutor(max_workers=4) as pool:
        for spec in (1, 2):
            for side in "ah":
                armors = {label: o.items for label, o in variants(db, members, spec, side) if o}
                for weapon in (1, 2):
                    base = priest.equipment(ns, db, spec, side, weapon, native)
                    for protocol, (seconds, _) in priest.PROTOCOLS.items():
                        if spec == 1 and protocol == "2 soins" or finalists and protocol not in ("soutenu", "2 soins"):
                            continue
                        cases = {}
                        for label, armor in (armors | {"publié": published(spec, side, weapon, protocol)}).items():
                            if finalists and label not in (*REFERENCES, *finalists[spec, side, weapon, protocol]):
                                continue
                            gear = deepcopy(base)
                            for slot, item in zip(heal.ag.ARMOR, armor, strict=True):
                                gear[SLOTS.index(slot)]["id"] = item
                            if gear_problem(gear, db, side, 1) or any(t and t["id"] not in known for t in gear):
                                raise ValueError((label, gear))
                            cases[label] = gear
                        jobs = [(spec, protocol, priest.scenario(parent, spec, side, gear, protocol, count, seed))
                                for gear in cases.values()]
                        data = dict(zip(cases, pool.map(priest.measure, jobs), strict=True))
                        order = sorted(data, key=lambda k: -mean(data[k][0]))
                        kept[spec, side, weapon, protocol] = order[:5]
                        for label, (sample, casts, oom) in data.items():
                            ids = [t.get("id", 0) for t in cases[label]]
                            row = ["Discipline" if spec == 1 else "Sacré", "Alliance" if side == "a" else "Horde",
                                   "Bâton" if weapon == 1 else "Clairvoyance", protocol, seconds, count, seed, label,
                                   sum(i in members and members[i] == 2104 for i in ids), sum(i in CRAFTED for i in ids),
                                   round(mean(sample), 2), round(casts, 2), round(oom, 2)]
                            for ref in REFERENCES:
                                diffs = [a - b for a, b in zip(sample, data[ref][0], strict=True)]
                                row += [round(mean(diffs), 2), round(1.96 * stdev(diffs) / count**0.5, 2)]
                            rows.append(row + [" ".join(map(str, ids))])
                        print(spec, side, weapon, protocol, [(k, round(mean(data[k][0]), 1)) for k in order[:6]],
                              "publié", round(mean(data["publié"][0]), 1), flush=True)
    header = ["Spécialisation", "Faction", "Armes", "Combat", "Secondes", "Essais", "Graine", "Tenue", "T1", "Artisan",
              "HPS bruts", "Lancements prioritaires", "Secondes sans mana"]
    for ref in REFERENCES:
        header += [f"Δ vs {ref}", f"± 95 % vs {ref}"]
    with (heal.fix.DOC / f"{REPORT}{'-controle' if finalists else ''}.csv").open(
            "w", encoding="utf-8-sig", newline="") as stream:
        writer = csv.writer(stream, delimiter=";", lineterminator="\n")
        writer.writerow([*header, "ID en ordre WoWSims"])
        writer.writerows(rows)
    return kept


if __name__ == "__main__":
    main(main())
