"""Solve the phase-one armor problem for healers without touching installed data."""

import csv
from dataclasses import dataclass

import raid_fix_stats as fix
import audited_gear as ag
import ladders

SETS = {"PRIEST": 2104, "PALADIN": 2107, "SHAMAN": 2109, "DRUID": 2112}
# 1300954 and 1301085 for Conviction. Utility and cooldowns have no EP price.
STATIC = {2: {6: 10}, 4: {41: 26, 42: 9}}
LABELS = ["Tête", "Épaules", "Torse", "Poignets", "Mains", "Taille", "Jambes", "Pieds"]


@dataclass(frozen=True)
class Outfit:
    items: tuple
    points: int
    crafts: int
    count: int
    dungeon: int
    paid: int


def database():
    db = fix.sim.fdb.load(fix.HERE / "cache/ForeverDB")
    fix.apply(db, fix.saved())
    return db


def members(db):
    native = fix.sim.pack.read(fix.WORK / "db.json")["items"]
    result = {}
    rewards = set(
        map(
            int,
            fix.sim.pack.read(fix.HERE / "corrections/raid_tier_quests.json")[
                "rewards"
            ],
        )
    )
    for cls, group in SETS.items():
        ids = {
            x["id"] for x in native if x.get("setId") == group and x["id"] in db.items
        }
        crafts = {i for i in ids if db.items[i]["limit"] == "ArtisansTier"}
        if len(ids) != 10 or len(crafts) != 4 or ids - crafts != ids & rewards:
            raise ValueError(f"Check access to {group}")
        result.update(dict.fromkeys(ids, group))
    return result


def solve(db, ids, cls, spec, side, exclude=(), seen=False, phase=1):
    """Keep the highest subtotal at each exact vector of set counts and craft usage."""
    weights = db.classes[cls]["specs"][spec]["weights"]["raid"]
    tier = SETS[cls]
    dungeon = next(k for k, v in ag.DUNGEON_OWNERS.items() if v == cls)
    bonus = {
        tier: tuple(
            (n, round(10 * sum(weights.get(k, 0) * v for k, v in stats.items())))
            for n, stats in STATIC.items()
        )
    }
    flt = (side, False, seen, phase, False, 11)
    slots = {}
    for slot in ag.ARMOR:
        entries = ladders.visible(ladders.full_ladder(db, cls, spec, "pve", slot), flt)
        options = {}
        for e in entries:
            if not e.can_be_best or e.unscored or e.item_id in exclude:
                continue
            group = ids.get(e.item_id, e.set_id if e.set_bonuses else 0)
            if group and group != tier:
                bonus[group] = e.set_bonuses
            if e.limit not in (None, "ArtisansTier"):
                raise ValueError(e)
            if group == tier and db.extra.get(e.item_id, {}).get("set"):
                raise ValueError(e)
            key = group, int(e.limit == "ArtisansTier")
            if key not in options or options[key].stored < e.stored:
                options[key] = e
        slots[slot] = options
    groups = sorted(bonus)
    states = {(0, (0,) * len(groups)): (0, ())}
    for options in slots.values():
        nxt = {}
        for (used, counts), (score, items) in states.items():
            for (group, cost), e in options.items():
                if used + cost > 2:
                    continue
                key = (
                    used + cost,
                    tuple(n + (g == group) for g, n in zip(groups, counts)),
                )
                value = score + e.stored
                if key not in nxt or nxt[key][0] < value:
                    nxt[key] = (value, items + (e.shown(side),))
        states = nxt
    outfits = []
    for (used, counts), (score, items) in states.items():
        amounts = dict(zip(groups, counts))
        paid = sum(v for g, c in amounts.items() for n, v in bonus[g] if n <= c)
        outfits.append(
            Outfit(
                items, score + paid, used, amounts[tier], amounts.get(dungeon, 0), paid
            )
        )
    return outfits


def best(outfits, limit=1, count=None, dungeon=0):
    return max(
        (
            o
            for o in outfits
            if o.crafts <= limit
            and (count is None or o.count == count)
            and o.dungeon >= dungeon
        ),
        key=lambda o: (o.points, -o.crafts),
        default=None,
    )


def profiles(db):
    ids = members(db)
    for cls in SETS:
        for spec, info in db.classes[cls]["specs"].items():
            if info["role"] != "Healer":
                continue
            for side in "ah":
                yield cls, spec, side, solve(db, ids, cls, spec, side)


def write(name, header, rows):
    with (fix.DOC / f"correctif-raid-2026-12-15-{name}.csv").open(
        "w", encoding="utf-8-sig", newline=""
    ) as stream:
        writer = csv.writer(stream, delimiter=";", lineterminator="\n")
        writer.writerow(header)
        writer.writerows(rows)


def main():
    db = database()
    rows = []
    for cls, spec, side, outfits in profiles(db):
        for cap in range(3):
            base = best(outfits, cap, 0)
            top = best(outfits, cap)
            print(
                cls,
                spec,
                side,
                cap,
                top.count,
                (top.points - base.points) / 10,
                top.items,
            )
            for count in range(5 + cap):
                for mixed in [0, 3] if cls == "PRIEST" and count == 4 else [0]:
                    o = best(outfits, cap, count, mixed)
                    if o is None:
                        raise ValueError((cls, count, cap))
                    rows.append(
                        [
                            cls,
                            db.classes[cls]["specs"][spec]["name"],
                            "Alliance" if side == "a" else "Horde",
                            cap,
                            o.crafts,
                            SETS[cls],
                            o.count,
                            o.dungeon,
                            "oui" if mixed else "non",
                            o.paid / 10,
                            o.points / 10,
                            (o.points - base.points) / 10,
                            (top.points - o.points) / 10,
                            *o.items,
                        ]
                    )
    write(
        "t1",
        [
            "Classe",
            "Spécialisation",
            "Faction",
            "Plafond artisan",
            "Pièces artisan",
            "Ensemble",
            "Pièces T1",
            "Pièces de donjon",
            "3 pièces de donjon imposées",
            "Bonus cumulés EP",
            "Armure EP",
            "Écart vs 0 T1",
            "Retard sur le meilleur",
            *LABELS,
        ],
        rows,
    )


if __name__ == "__main__":
    main()
