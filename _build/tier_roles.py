"""Tanks, healing and melee Survival: reuse signed WoWSims role profiles."""

from concurrent.futures import ThreadPoolExecutor
from copy import deepcopy
from hashlib import sha256
from itertools import combinations
import json
from statistics import mean, stdev
import subprocess

from tier_campaign import (
    ARMOR,
    ROOT,
    WORK,
    INV,
    SPECIAL,
    ag,
    catalog,
    equip,
    gear_problem,
    rt,
    sim,
)
import ladders
import raid_fix_stats as fix
from raid_sim_profiles import player

ROLES = [
    ("DRUID", 2),
    ("WARRIOR", 3),
    ("PALADIN", 2),
    ("HUNTER", 3),
    ("PALADIN", 1),
    ("DRUID", 3),
    ("SHAMAN", 3),
]


def variants(ctx, cls, n, side, tiers, db):
    sim.ns.SetSide(sim.ns, side)
    slots = sim.ns.Ladders.For(cls, n, "pve")
    effects = {}
    for e in sim.ns.Enchants.For(cls, n, 1).values():
        matches = sim.enchants.get(e.ids[1], ())
        if len(matches) == 1:
            effects[e.key] = next(iter(matches))
    base = [
        rt.focus.item_piece(rt.focus.assigned(p, slots), p, db, effects, ctx[2])
        for p in range(17)
    ]
    for p in (14, 15):
        if slots[rt.focus.SLOTS[p]].healingBest:
            pick = slots.main.healingBest[1] if p == 14 else None
            base[p] = rt.focus.item_piece(pick, p, db, effects, ctx[2])
    if gear_problem(base, db, side):
        raise ValueError((cls, n, base))
    spec = db.classes[cls]["specs"][n]
    weights = spec["weights"]["raid"]
    target = SPECIAL.get((cls, n), 2101)
    dungeon = {
        i
        for i, g in ag.SET_OF.items()
        if ag.DUNGEON_OWNERS.get(g) == cls and i in db.items
    }

    def score(i):
        return ladders.score(db, i, weights, cls, include_set=False)

    opts = {}
    for pos in ARMOR:
        k = rt.focus.SLOTS[pos]
        pool = ladders.visible(
            ladders.full_ladder(db, cls, n, "pve", k),
            (side, False, False, 1, False, 11),
        )
        other = [
            p.item_id
            for p in pool
            if p.item_id not in tiers
            and p.item_id not in dungeon
            and p.item_id in sim.native
            and db.items[p.item_id].get("side") in ("", None, side)
            and p.can_be_best
            and not p.suffix
            and not p.random
            and not p.limit
        ]
        best = max(other, key=score)
        tier = [
            i for i, g in tiers.items() if g == target and INV[db.gear[i]["inv"]] == pos
        ]
        d = max(
            (i for i in dungeon if INV[db.gear[i]["inv"]] == pos and i in sim.native),
            key=score,
        )
        opts[pos] = (best, max(tier, key=score) if tier else None, d)

    def cost(i):
        return db.items[i]["limit"] == "ArtisansTier"

    plain = equip(base, {pos: row[0] for pos, row in opts.items()})
    cases = {"live": base, "plain": plain}
    for size in range(7):
        arms = []
        for take in combinations([pos for pos, x in opts.items() if x[1]], size):
            g = equip(plain, {pos: opts[pos][1] for pos in take})
            if gear_problem(g, db, side, 2):
                continue
            arms.append((sum(score(g[pos]["id"]) for pos in ARMOR), g))
        for cap in (1, 2):
            allowed = [(v, g) for v, g in arms if not gear_problem(g, db, side, cap)]
            if not allowed:
                continue
            for d in (0, 3, 4, 6, 8):
                if size + d > 8:
                    continue
                choices = []
                for v, g in allowed:
                    options = sorted(
                        (
                            (score(other) - score(g[pos]["id"]), pos, other)
                            for pos, (_, _, other) in opts.items()
                            if g[pos]["id"] not in tiers
                        ),
                        reverse=True,
                    )[:d]
                    mix = equip(g, {pos: i for _, pos, i in options})
                    choices.append((v + sum(x[0] for x in options), mix))
                top = max(choices, key=lambda p: p[0])[1]
                if top not in cases.values():
                    cases[f"{size}/{d}/{cap}"] = top
    return cases


def sample(job):
    req, role = job
    raw = json.dumps(req, sort_keys=True)
    file = ROOT / "native" / sha256(raw.encode()).hexdigest()
    file.parent.mkdir(exist_ok=True, parents=True)
    inp = file.with_suffix(".in")
    if not file.exists():
        inp.write_text(raw, encoding="utf-8")
        subprocess.run(
            [
                str(WORK / "pack.exe"),
                "sim",
                "--infile",
                str(inp),
                "--outfile",
                str(file),
            ],
            capture_output=True,
            check=True,
        )
    out = json.loads(file.read_bytes())
    if out.get("error") or out["iterationsDone"] != req["simOptions"]["iterations"]:
        raise ValueError(str(out.get("error"))[:350])
    u = out["raidMetrics"]["parties"][0]["players"][0]
    metrics = {"tank": ["dtps", "threat"], "healer": ["hps"], "dps": ["dps"]}[role]
    result = {k: u[k]["allValues"] for k in metrics}
    if role == "healer":
        result["casts"] = [
            sum(
                t["casts"]
                for a in u["actions"]
                if a["id"].get("spellId") == 25914
                for t in a["targets"]
            )
        ]
    return result


def compare(parent, name, cases, pool, count, seed, shock=False):
    role = parent["profiles"][name]["role"]
    jobs = []
    for gear in cases.values():
        req = rt.raid_request(parent, name, gear, count, seed)
        if shock:
            spells = player(req)["rotation"]["priorityList"]
            action = deepcopy(spells[0])
            action["action"]["castSpell"]["spellId"] = {"spellId": 25914}
            spells.insert(0, action)
        jobs.append((req, role))
    raw = dict(zip(cases, pool.map(sample, jobs), strict=True))
    results = {}
    for k, data in raw.items():
        row = {}
        for metric, arr in data.items():
            if metric == "casts":
                row[metric] = arr[0] / count
                continue
            if len(arr) != count or mean(arr) <= 0:
                raise ValueError((name, metric, k))
            delta = [a - b for a, b in zip(arr, raw["live"][metric], strict=True)]
            row[metric] = [mean(arr), mean(delta), stdev(delta) / count**0.5]
        results[k] = row
    return results


def main():
    ctx = rt.setup()
    db = sim.fdb.load(fix.HERE / "cache/ForeverDB")
    fix.apply(db, fix.saved())
    tiers = catalog(db)
    with ThreadPoolExecutor(max_workers=3) as pool:
        for cls, n in ROLES:
            for side in "ah":
                name = f"{cls}-{n}-{side}"
                cases = variants(ctx, cls, n, side, tiers, db)
                for gear in cases.values():
                    if problem := gear_problem(gear, db, side, 2):
                        raise ValueError((name, problem))
                payload = {"name": name, "gear": cases}
                path = ROOT / "roles" / (name + ".json")
                sim.route.save(path, payload)
                if cls in ("DRUID", "SHAMAN") and n == 3:
                    continue
                for protocol in ["base", "shock"] if n == 1 else ["base"]:
                    screen = compare(
                        ctx[0], name, cases, pool, 256, 151531, protocol == "shock"
                    )
                    finalists = {"live", "plain"}
                    for metric in ("dtps", "threat", "dps", "hps"):
                        if metric not in screen["live"]:
                            continue
                        for limit in (1, 2):
                            eligible = [
                                k
                                for k, g in cases.items()
                                if not gear_problem(g, db, side, limit)
                            ]
                            finalists.add(
                                max(
                                    eligible,
                                    key=lambda k: screen[k][metric][0]
                                    * (-1 if metric == "dtps" else 1),
                                )
                            )
                    # The screen is too short to confirm a gain: the finalists fight twice more, on two seeds.
                    review, confirm = (
                        compare(
                            ctx[0],
                            name,
                            {k: g for k, g in cases.items() if k in finalists},
                            pool,
                            2000,
                            seed,
                            protocol == "shock",
                        )
                        for seed in (151532, 151533)
                    )
                    payload[protocol] = dict(
                        screen=screen, review=review, confirm=confirm
                    )
                    print(
                        name,
                        protocol,
                        len(cases),
                        list(review),
                        review["live"],
                        flush=True,
                    )
                    sim.route.save(path, payload)


if __name__ == "__main__":
    (ROOT / "roles").mkdir(exist_ok=True, parents=True)
    main()
