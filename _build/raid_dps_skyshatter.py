"""Test the off-hand Skyshatter measurement on Combat and Subtlety Rogue weapon pairs."""
from concurrent.futures import ThreadPoolExecutor
from copy import deepcopy
import os
from statistics import NormalDist

import raid_dps_weapon_sensitivity as ws

m = ws.m
ITEM, SPELL = 278461, "1307696"
RATES = (2.054, 3.048, 4.462)
EXPORT = m.batch.BUILD / "corrections/raid_skyshatter_sensitivity.json"


def run():
    plan = m.batch.read(m.WORK / "plan.json.gz")
    parent = m.tier.read_parent()
    n, seed = 6000, 459031111
    data = dict(revision=m.CURRENT_REVISION, engine=m.batch.digest(ws.ENGINE), rates=RATES,
                reference="Dry neutral single target. Off-hand only, constant main hand. "
                          "Conditional legacy PPM estimated from separated swings and Shank on one Rogue.",
                iterations=n, seed=seed, profiles={})
    folder = ws.WORK / "skyshatter"
    folder.mkdir(exist_ok=True)
    z = NormalDist().inv_cdf(1 - 0.05 / (2 * 4 * len(RATES)))
    for spec in (2, 3):
        for side in "ah":
            name = f"ROGUE-{spec}-{side}"
            cfg = plan["profiles"][name]
            base = cfg["reference"]
            alt = deepcopy(base)
            alt[15]["id"] = ITEM
            if ITEM not in [p["id"] for p in cfg["slots"]["15"]] or ITEM in m.focus.ids(base):
                raise ValueError(f"{name}: unexpected off-hand menu")
            requests = [m.focus.make_request(parent, name, g, ("generic", 0), n, seed) for g in (base, alt)]
            saved = []
            for rate in (0, *RATES):
                os.environ["EASYBIS_SKYSHATTER_PPM"] = str(rate)
                def simulate(req):
                    key = m.tier.digest([rate, req, data["engine"]])
                    path = folder / (key + ".json.gz")
                    if not path.exists():
                        m.batch.save(path, m.tier.simulate(req, dict(parent, engine=str(ws.ENGINE)), name, folder))
                    row = m.batch.read(path)
                    if row["requestSha256"] != m.tier.digest(req) or len(row["samples"]) != n:
                        raise ValueError("Invalid Skyshatter checkpoint")
                    return row
                with ThreadPoolExecutor(max_workers=2) as pool:
                    old, new = pool.map(simulate, requests)
                if saved and old["samples"] != control:
                    raise ValueError("Reference outfit changed with the proc rate")
                control = old["samples"]
                damage = new["actions"].get(SPELL, 0)
                if old["actions"].get(SPELL) or bool(damage) != bool(rate):
                    raise ValueError("Off-hand proc failed its activation control")
                edge = m.joint.review.paired(new["samples"], control, z)
                saved.append(dict(rate=rate, delta=edge["delta"], lower=edge["lower"],
                                  upper=edge["delta"] + z * edge["pairedSE"], procDamage=damage))
            data["profiles"][name] = dict(reference=base, alternative=alt, comparisons=saved)
            m.batch.save(EXPORT, data)
            print(name, [(r["rate"], round(r["delta"], 2)) for r in saved], flush=True)


if __name__ == "__main__":
    run()
