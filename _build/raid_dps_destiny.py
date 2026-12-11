"""Use Destiny's measured weapon rate to check the leading two-handers."""
from argparse import ArgumentParser
from copy import deepcopy
import os
from statistics import NormalDist

import raid_dps_weapon_sensitivity as ws

m = ws.m
ENGINE = ws.WORK / "wowsim-destiny-sensitivity.exe"
RATES = (.96, 1.05, 1.12)
DEST = m.batch.BUILD / "corrections/raid_destiny_sensitivity.json"


def simulate(req, parent, name, rate):
    folder = ws.WORK / "destiny"
    folder.mkdir(exist_ok=True)
    key = m.tier.digest([m.batch.digest(ENGINE), rate, req])
    path = folder / (key + ".json.gz")
    if not path.exists():
        m.batch.save(path, m.tier.simulate(req, dict(parent, engine=str(ENGINE)), name, folder))
    result = m.batch.read(path)
    if result["requestSha256"] != m.tier.digest(req) or len(result["samples"]) != ws.LOOK[0]:
        raise ValueError("Invalid Destiny checkpoint")
    return result


def run(arms_outfits=False):
    parent = m.tier.read_parent()
    pal = m.batch.read(m.WORK / "plan.json.gz")
    warrior = m.batch.read(ws.warrior.WORK / "plan.json.gz")
    data = dict(revision=m.CURRENT_REVISION, engine=m.batch.digest(ENGINE), rates=RATES,
                evidence="EV-0132, 867 recorded procs on 13701 landed attacks by warriors",
                iterations=ws.LOOK[0], seed=ws.LOOK[1], profiles={})
    for spec in ("PALADIN-3", "WARRIOR-1"):
        for side in "ah":
            name = spec + "-" + side
            arms = name.startswith("WARRIOR")
            base = deepcopy((warrior if arms else pal)["profiles"][name]["reference"])
            if name == "PALADIN-3-h":
                base = m.batch.read(m.WORK / "hammer-guard-progress.json")["winner"]
            if arms and arms_outfits:
                ranged = m.batch.read(ws.warrior.WORK / "destiny/ranged.json")[name]["winner"]
                if ranged != 278666 or base[5]["id"] != 278549 or base[15]:
                    raise ValueError("Unexpected final Arms outfit")
                base[14]["id"], base[16]["id"] = 647, ranged
            choices = (647, 12592, 278477) if arms else (647, ws.HAMMER)
            reqs = {}
            for item in choices:
                g = deepcopy(base)
                g[14]["id"] = item
                reqs[item] = m.focus.make_request(parent, name, g, ("generic", 0), *ws.LOOK, warrior=arms)
            controls = {}
            if arms:
                for item in choices[1:]:
                    controls[item] = ws.simulate(reqs[item], parent, name, ws.OFFICIAL, 0)
            else:
                for rate, scenario in m.retribution.RATES.items():
                    req = m.retribution.models.native_request(reqs[ws.HAMMER], parent, name, m.retribution.VERSION, scenario)
                    controls[rate / 100] = ws.simulate(req, parent, name, m.retribution.CLI, 0)
            native = ws.simulate(reqs[647], parent, name, ws.OFFICIAL, 0)
            z = NormalDist().inv_cdf(1 - .05 / (2 * 4 * len(RATES) * len(controls)))
            rows = []
            for rate in RATES:
                os.environ["EASYBIS_DESTINY_PPM"] = str(rate)
                result = simulate(reqs[647], parent, name, rate)
                if rate == 1.05 and (native["samples"] != result["samples"] or native["actions"] != result["actions"]):
                    raise ValueError("Destiny at 1.05 PPM differs from the native engine")
                for against, other in controls.items():
                    cmp = m.joint.review.paired(result["samples"], other["samples"], z)
                    rows.append(dict(destinyPpm=rate, against=against, delta=cmp["delta"], lower=cmp["lower"],
                                     upper=cmp["delta"] + z * cmp["pairedSE"]))
            data["profiles"][name] = dict(reference=base, comparisons=rows)
            print(name, [(r["against"], round(r["delta"], 2)) for r in rows if r["destinyPpm"] == 1.05], flush=True)
    m.batch.save(DEST, data)


if __name__ == "__main__":
    cli = ArgumentParser(description=__doc__)
    cli.add_argument("--final-arms", action="store_true")
    run(cli.parse_args().final_arms)
