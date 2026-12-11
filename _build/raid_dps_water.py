"""Compare Stillwater Striders on land and in water in the focused DPS trial outfits."""
from concurrent.futures import ThreadPoolExecutor
from copy import deepcopy
from hashlib import sha256
from itertools import combinations
from math import comb
from statistics import NormalDist

import raid_dps_focus as focus
import raid_sim_campaign as batch
from raid_dps_tier import read_parent, simulate
from raid_role_measured import paired_interval
from raid_sim_profiles import player


WORK = batch.BUILD / "cache/raid-dps-water-20261211"
STRIDERS = 278930
CRIT = 18


def wet_request(request, rating):
    """Only these boots gain the second 1% critical strike in this stationary encounter."""
    wet = deepcopy(request)
    unit = player(wet)
    if unit["equipment"]["items"][9]["id"] != STRIDERS or unit.get("enableItemSwap"):
        raise ValueError("The water bonus requires the equipped Stillwater Striders")
    values = unit.setdefault("bonusStats", {}).setdefault("stats", [])
    values.extend([0] * max(0, 40 - len(values)))
    values[CRIT] += rating
    return wet


def run():
    parent = read_parent()
    native = batch.read(focus.update.ENGINE / "db.json")
    piece = next(row for row in native["items"] if row["id"] == STRIDERS)
    rating = piece["scalingOptions"]["0"]["stats"][str(CRIT)]
    if rating != 14 or piece.get("itemEffects") or piece["scalingOptions"]["0"].get("areaStats"):
        raise ValueError("Recheck the native model before applying the additional critical strike")
    p = batch.read(focus.WORK / "plan.json.gz")
    if focus.sha({k: v for k, v in p.items() if k != "signature"}) != p["signature"]:
        raise ValueError("Invalid source plan")
    groups = [g for g in p["groups"] if g["slot"] == "feet" and any(r["items"] == [STRIDERS] for r in g["rows"])]
    WORK.mkdir(exist_ok=True)

    def measure(case_id):
        case = p["cases"][case_id]
        req = focus.make_request(parent, case["profile"], case["gear"], case["condition"], p["iterations"])
        record = {}
        # 14 rating is one percent in the pinned level-60 engine. 15 is a sensitivity
        # control for the raw value on the separate water buff 1308817.
        for extra in (rating, 15):
            wet = wet_request(req, extra)
            signature = sha256(batch.encode(wet)).hexdigest()
            path = WORK / (signature + ".json.gz")
            if not path.exists():
                batch.save(path, simulate(wet, parent, case["profile"], WORK))
            result = batch.read(path)
            if result["requestSha256"] != signature or len(result["samples"]) != p["iterations"]:
                raise ValueError(f"Stale water trial for {case_id}")
            record[extra] = result
        return case_id, record

    required = {r["case"] for g in groups for r in g["rows"] if r["items"] == [STRIDERS]}
    with ThreadPoolExecutor(max_workers=3) as pool:
        wet = dict(pool.map(measure, sorted(required)))
    print(f"{len(wet)} water requests and {len(wet)} sensitivity controls available", flush=True)
    checks = []
    for g in groups:
        cases = {}
        for row in g["rows"]:
            key = row["case"]
            original = batch.read(focus.WORK / "results" / (key + ".json.gz"))
            case = p["cases"][key]
            req = focus.make_request(parent, case["profile"], case["gear"], case["condition"], p["iterations"])
            if (original["plan"] != p["signature"] or original["state"] != "measured"
                    or original["request"] != focus.sha(req)):
                raise ValueError(f"Invalid source measurement {key}")
            samples = batch.check_result(original["native"], parent["profiles"][g["profile"]], p["iterations"])["dps"]
            cases[row["items"][0]] = (key, samples)
        pairs = sum(comb(len(c["rows"]), 2) for c in groups if c["profile"] == g["profile"])
        critical = NormalDist().inv_cdf(1 - .05 / (2 * 3 * pairs))
        for extra in (0, rating, 15):
            samples = {i: (wet[k][extra]["samples"] if i == STRIDERS and extra else values)
                       for i, (k, values) in cases.items()}
            checks.append({"profile": g["profile"], "condition": g["condition"], "waterCrit": extra,
                           "cases": {i: k for i, (k, _) in cases.items()},
                           "wetRequest": wet[cases[STRIDERS][0]][extra]["requestSha256"] if extra else None,
                           "comparisons": [[a, b, *paired_interval(samples[a], samples[b], critical)]
                                           for a, b in combinations(samples, 2)]})
    batch.save(WORK / "report.json", dict(parent=p["signature"], revision=parent["revision"],
               iterations=p["iterations"], wetTrials=len(wet), sensitivityTrials=len(wet), groups=checks,
               tooltip="https://www.wowhead.com/forever/item=278930/stillwater-striders",
               waterBuff="https://www.wowhead.com/forever/spell=1308817/stillwater-striders"))


if __name__ == "__main__":
    run()
