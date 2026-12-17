"""Compare the weighted lists in a second Lua state, leaving installed files alone."""

import csv
from collections import Counter
from unittest.mock import patch

from raid_fix_stats import WORK, HERE, DOC, apply, saved, sim
import test_addon
import ladders
import luaout
import hunter_weave


def generate(db):
    WORK.mkdir(exist_ok=True, parents=True)
    apply(db, saved())
    tables = ladders.build_all(db)
    original = {
        int(line.split("|")[0])
        for line in (HERE.parent / "Data/Items.lua")
        .read_text(encoding="utf-8")
        .splitlines()
        if line.split("|")[0].isdigit()
    }
    for name, body in [
        ("Lists.lua", luaout.lists_file(db, tables, hunter_weave.load(db))),
        ("Items.lua", luaout.items_file(db, tables, original)),
    ]:
        (WORK / name).write_text(body, encoding="utf-8")


def views(db, locale, candidate):
    paths = test_addon.toc_files()
    if candidate:
        paths = [
            WORK / p.name
            if p.parent.name == "Data" and p.name in ("Lists.lua", "Items.lua")
            else p
            for p in paths
        ]
    with patch.object(test_addon, "toc_files", return_value=paths):
        game = test_addon.Game(
            locale=locale, saved="EasyBISDB={altCount=6,availableNow=true}"
        )
    game.lua.globals().GetCurrentRegion = lambda: 3
    game.stub.serverTime = 1794369600 + 4 * 604800 + 5 * 86400
    game.stub.untilReset = 2 * 86400
    ns = game.ns
    if ns.Filter().rankCap != 11:
        raise ValueError("Check EU cap")
    result = {}
    for phase in (0, 1):
        ns.SetPhase(ns, phase)
        for side in "ah":
            ns.SetSide(ns, side)
            for cls in ns.CLASSES.values():
                for spec, info in db.classes[cls]["specs"].items():
                    for mode in ("pvp", "pve"):
                        if (
                            mode == "pve"
                            and info["role"] not in ("Healer", "Tank")
                            and (cls, spec) != ("HUNTER", 3)
                        ):
                            continue
                        tab = ns.Ladders.For(cls, spec, mode)
                        for slot in ns.SLOTS.values():
                            picks = tab[slot].healingBest or tab[slot].best
                            ids = tuple(p.id for p in picks.values())
                            if any(not ns.Items.Get(i) for i in ids):
                                raise ValueError((cls, spec, side, slot, ids))
                            result[phase, mode, cls, spec, side, slot] = ids
    return result


def compare(db):
    counts = Counter()
    before = views(db, "frFR", False)
    after = views(db, "frFR", True)
    if after != views(db, "enUS", True) or before.keys() != after.keys():
        raise ValueError("Inconsistent profiles or localization")
    rows = []
    for key, ids in sorted(before.items()):
        phase, mode, cls, spec, side, slot = key
        if ids == after[key]:
            continue
        if not phase:
            raise ValueError(("Pre-raid changed", key, ids, after[key]))
        info = db.classes[cls]["specs"][spec]
        role = (
            "JcJ"
            if mode == "pvp"
            else {"Healer": "Soins", "Melee DPS": "DPS mêlée", "Tank": "Tank"}[
                info["role"]
            ]
        )
        counts[role] += 1
        rows.append(
            [
                role,
                cls,
                info["name"],
                "Alliance" if side == "a" else "Horde",
                slot,
                " + ".join(map(str, ids)),
                " + ".join(map(str, after[key])),
                "Ordre seul" if sorted(ids) == sorted(after[key]) else "Remplacement",
            ]
        )
    print("Comparisons", len(before), "changes", counts, flush=True)
    with (DOC / "correctif-raid-2026-12-15-ponderations.csv").open(
        "w", encoding="utf-8-sig", newline=""
    ) as out:
        writer = csv.writer(out, delimiter=";", lineterminator="\n")
        writer.writerow(
            [
                "Liste ou rôle",
                "Classe",
                "Spécialisation",
                "Faction",
                "Emplacement",
                "ID actuels",
                "ID candidats",
                "Écart",
            ]
        )
        writer.writerows(rows)


if __name__ == "__main__":
    db = sim.fdb.load(HERE / "cache/ForeverDB")
    generate(db)
    compare(db)
