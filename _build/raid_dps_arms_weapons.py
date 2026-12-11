"""Screen the full-ladder leading Arms weapons after calibrating Rotcleaver."""
from concurrent.futures import ThreadPoolExecutor
from copy import deepcopy
import os
from statistics import NormalDist

import fdb
import ladders
import raid_dps_weapon_sensitivity as ws

m = ws.m
EXPORT = m.batch.BUILD / "corrections/raid_arms_weapons.json"


def run():
    parent = m.tier.read_parent()
    plan = m.batch.read(ws.warrior.WORK / "plan.json.gz")
    db = fdb.load(m.batch.BUILD / "cache/ForeverDB")
    native = {i["id"]: i for i in m.batch.read(m.focus.update.ENGINE / "db.json")["items"]}
    out = dict(revision=m.CURRENT_REVISION, engine=m.batch.digest(ws.OFFICIAL), profiles={})
    for side in "ah":
        name = "WARRIOR-1-" + side
        cfg = plan["profiles"][name]
        base = deepcopy(cfg["reference"])
        ranged = m.batch.read(ws.warrior.WORK / "destiny/ranged.json")[name]["winner"]
        if ranged != 278666 or base[5]["id"] != 278549 or base[15]:
            raise ValueError("Unexpected final Arms outfit")
        base[14]["id"] = 647
        base[16]["id"] = ranged
        items = set(g[14]["id"] for g in cfg["slots"]["14"]["trials"].values())
        ranked = [e for e in ladders.visible(ladders.full_ladder(db, "WARRIOR", 1, "pve", "main"),
                                             (side, False, False, 1, False, None))
                  if db.gear[e.shown(side)]["inv"] == 17 and e.can_be_best and not e.random]
        floor = ranked[min(15, len(ranked) - 1)].score
        items.update(e.shown(side) for e in ranked if e.score >= floor)
        items.add(base[14]["id"])
        if not items <= native.keys():
            raise ValueError("An Arms contender is missing from WoWSims")
        # A fresh native run for each competitor. Rate applies only to Rotcleaver.
        os.environ["EASYBIS_ROTCLEAVER_PPM"] = "1.846"
        cache = ws.WORK / "arms-weapons"
        cache.mkdir(exist_ok=True)
        def sim(item, n, seed):
            gear = deepcopy(base)
            gear[14]["id"] = item
            request = m.focus.make_request(parent, name, gear, ("generic", 0), n, seed, warrior=True)
            key = m.tier.digest([out["screenEngine"], "1.846", request])
            path = cache / (key + ".json.gz")
            if not path.exists():
                row = m.tier.simulate(request, dict(parent, engine=str(ws.ENGINE)), name, ws.WORK)
                m.batch.save(path, row)
            row = m.batch.read(path)
            if row["requestSha256"] != m.tier.digest(request) or len(row["samples"]) != n:
                raise ValueError(f"{name} {item} invalid checkpoint")
            if not row["actions"].get("21553") or (item == ws.AXE and not row["actions"].get("1306622")):
                raise ValueError(f"{name} {item} missing rotation or axe proc")
            return row
        out["screenEngine"] = m.batch.digest(ws.ENGINE)
        all_ids = {e.shown(side) for e in ranked}
        supported = sorted(all_ids & native.keys())
        with ThreadPoolExecutor(max_workers=5) as pool:
            pilot = dict(zip(supported, pool.map(lambda i: sim(i, 256, 713201031), supported), strict=True))
        zpilot = NormalDist().inv_cdf(1 - 0.05 / (2 * 2 * len(supported)))
        for item, trial in pilot.items():
            edge = m.joint.review.paired(trial["samples"], pilot[647]["samples"], zpilot)
            if edge["delta"] + zpilot * edge["pairedSE"] > -10:
                items.add(item)
        n, seed = 4000, 713291031
        ordered = sorted(items)
        with ThreadPoolExecutor(max_workers=5) as pool:
            samples = dict(zip(ordered, pool.map(lambda i: sim(i, n, seed), ordered), strict=True))
        winner = max(samples, key=lambda i: samples[i]["mean"])
        z = NormalDist().inv_cdf(1 - 0.05 / (2 * 2 * len(items) * (len(items) - 1)))
        rows = {}
        for item, row in samples.items():
            edge = m.joint.review.paired(row["samples"], samples[winner]["samples"], z)
            rows[item] = dict(mean=row["mean"], delta=edge["delta"], lower=edge["lower"],
                              upper=edge["delta"] + z * edge["pairedSE"], request=row["requestSha256"])
        issues = m.joint.review.audit_issues(m.tier.issue_index(parent, native, items), native)
        out["profiles"][name] = dict(reference=base, winner=winner, rows=rows, issues=issues, n=n, seed=seed,
                                     screened={i: r["mean"] for i, r in pilot.items()}, unavailable=sorted(all_ids-native.keys()))
        m.batch.save(EXPORT, out)
        print(name, [(i, round(rows[i]["delta"], 2)) for i in sorted(rows, key=lambda i: -rows[i]["mean"])[:8]], flush=True)


if __name__ == "__main__":
    run()
