"""Compare complete dungeon outfits in independent packs and routes, including lower PPMs."""

# ruff: noqa: E402
from copy import deepcopy
from itertools import product
from pathlib import Path
from statistics import fmean
import sys
import time

sys.path.insert(0, str(Path(__file__).resolve().parent))
import phase1_next as x
from phase1_next_low import LOW, RATES
from phase1_next_review import goals

sim = x.sim
a = x.old
N = 2400
SEEDS = (139141, 139142)


def equip(slots, gear):
    parts = deepcopy(gear["items"])
    for i, slot in enumerate(a.short.EQUIPMENT_SLOTS):
        items = goals(slots, slot.rstrip("12"))
        pos = int(slot.endswith("2"))
        if pos < len(items):
            parts[i]["id"] = items[pos]
        else:
            parts[i] = {}
    return parts


def cases(p, side, gear, old, new, record):
    before = equip(old, gear)
    after = equip(new, gear)
    if before[:12] != after[:12] or before[16] != after[16]:
        raise ValueError("Check non-target slots")

    def ids(parts):
        return tuple(v.get("id", 0) for v in parts)

    hands = [ids(g[14:16]) for g in (before, after)]
    jewels = [ids(g[12:14]) for g in (before, after)]
    points, _ = a.weapon_ratings(p, record)
    order = sorted(points, key=lambda pair: -points[pair]["weaponPriority"])
    if any(RATES.keys() & set(pair) for pair in hands) or hands[0] != hands[1]:
        hands.extend(order[:2])
        hands.extend([i for i in order if not set(i) & RATES.keys()][:1])
    caster = p["class"] in ("MAGE", "WARLOCK", "PRIEST") or (p["class"], p["spec"]) in (
        ("DRUID", 1),
        ("SHAMAN", 1),
    )
    alt = next((i for i in order if set(i) & RATES.keys()), None)
    if alt and (caster or points[alt]["weaponPriority"] >= 0.97 * points[order[0]]["weaponPriority"]):
        hands.append(alt)
    if caster:
        best = new["trinket"]["items"][0]
        if 278304 not in jewels[1]:
            jewels.extend([(278304, i) for i in jewels[1]])
        else:
            jewels.append(jewels[1][::-1])
            jewels.extend([(278304, i) for i in jewels[0] if i != 278304])
        if best["pairedItem"] not in jewels[1]:
            raise ValueError("Inconsistent trinkets")
    out = {}
    for pair, weapon in product(dict.fromkeys(jewels), dict.fromkeys(hands)):
        parts = before[:12] + [{"id": i} if i else {} for i in pair + weapon] + before[16:]
        if sim.gear_problem(parts, sim.db, side):
            continue
        out[ids(parts)] = dict(items=parts)
    if ids(before) not in out or ids(after) not in out:
        raise ValueError("Invalid reference or finalist")
    return out, ids(after)


def samples(p, side, rot, out, root):
    sim.WORK = root
    short = []
    long = []
    for gear in out.values():
        req = sim.pack.make_request(p, p["races"][side], rot, gear, None, 0, N)
        req["simOptions"]["randomSeed"] = str(SEEDS[0])
        short.append(req)
        long.append(
            {"Request": sim.route.bind_request(deepcopy(req), p, sim.PRESETS, [], 0, SEEDS[1]), "Watch": []}
        )
    packs = sim.cached("batch", short)
    routes = sim.cached("route", long)
    results = {}
    for ids, pck, run in zip(out, packs, routes, strict=True):
        if len(pck["Damage"]) != N or len(run["Damage"]) != N:
            raise ValueError("Incomplete samples")
        _, proof = sim.route.measure_options([dict(activation=[], usePack=0, useAfterSeconds=0)], [run])
        sim.combined._route_evidence(
            proof, N, p.get("requiredPet"), uses_mana=p["class"] not in ("ROGUE", "WARRIOR")
        )
        results[ids] = (pck["Damage"], run["Damage"])
    return results


def compare(pair, ref):
    gains = []
    errors = []
    for arr, base in zip(pair, ref, strict=True):
        g, se = sim.pack.difference(arr, base)
        gains.append(100 * g / fmean(base))
        errors.append(100 * se / fmean(base))
    return dict(pack=gains[0], route=gains[1], gain=fmean(gains), se=fmean(errors))


def run(keys):
    archive = x.setup()
    dest = x.WORK / "outfits"
    dest.mkdir(exist_ok=True)
    for k in keys or sorted(archive):
        for s in "ah":
            sim.WORK = x.WORK
            p, rot, gear, _ = sim.prepare(k, s)
            sim.profile = p
            e = sim.pack.read(x.WORK / "targeted" / (k + s + ".json"))
            if e["source"] != a.digest_file(a.ARCHIVE) or e["revision"] != x.REVISION:
                raise ValueError("Stale screening")
            old = a.rankings(sim.db, sim.profiles[k], archive[k]["sides"][s])
            new = a.rankings(sim.db, sim.profiles[k], e["record"])
            out, chosen = cases(p, s, gear, old, new, e["record"])
            if len(out) == 1:
                print("Unchanged", k, s, flush=True)
                continue
            central = samples(p, s, rot, out, x.WORK)
            test = {i: v for i, v in out.items() if set(i) & RATES.keys()}
            if test:
                control = next((i for i in out if i not in test), None)
                if control:
                    test[control] = out[control]
                lower = samples(p, s, rot, test, LOW)
                if control and lower[control] != central[control]:
                    raise ValueError("Low rate control mismatch")
            else:
                lower = {}
            low = {**central, **lower}
            base = next(iter(out))
            rows = []
            for ids in out:
                row = dict(ids=ids, chosen=ids == chosen)
                for label, model in [("native", central), ("low", low)]:
                    row[label] = compare(model[ids], model[base])
                    row[label]["againstChosen"] = compare(model[ids], model[chosen])
                rows.append(row)
            sim.route.save(
                dest / (k + s + ".json"),
                dict(key=k, side=s, revision=x.REVISION, iterations=N, seeds=SEEDS, rates=RATES, rows=rows),
            )
            print(time.strftime("%H:%M:%S"), k, s, len(rows), flush=True)


if __name__ == "__main__":
    run(sys.argv[1:])
