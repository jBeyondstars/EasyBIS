"""Screen the Soulrip Staff damage proc on the actual dry, neutral caster outfits."""
from argparse import ArgumentParser
from concurrent.futures import ThreadPoolExecutor
from copy import deepcopy
import os
from statistics import NormalDist

import raid_dps_weapon_sensitivity as ws

m = ws.m
ENGINE = ws.WORK / "wowsim-soulrip-sensitivity.exe"
EXPORT = m.batch.BUILD / "corrections/raid_soulrip_sensitivity.json"
RATES = (0, .025, .0537, .103)


def run(final):
    parent = m.tier.read_parent()
    initial = m.neutral.close.source_plan(m.focus.WORK)
    plan = m.batch.read(m.WORK / "plan.json.gz")
    changes = {r["profile"]: r for r in m.batch.read(m.EXPORT)["outfits"]} if final else {}
    jobs = {}
    for group in initial["groups"]:
        name = group["profile"]
        if group["condition"] != ["generic", 0] or group["slot"] != "weapons" or name not in plan["profiles"]:
            continue
        staffs = [initial["cases"][r["case"]]["gear"][14:] for r in group["rows"]
                  if initial["cases"][r["case"]]["gear"][14]["id"] == 278229]
        if not staffs or (not final and name.startswith(("PRIEST-3-a", "WARLOCK-2-", "WARLOCK-3-"))):
            continue
        if len(staffs) != 1 or staffs[0][1] or not staffs[0][0].get("enchant"):
            raise ValueError(f"{name}: ambiguous staff comparison")
        base = deepcopy(plan["profiles"][name]["reference"])
        if name in changes:
            row = changes[name]
            if m.focus.ids(base) != row["reference"]:
                raise ValueError(f"{name}: unexpected gear transition")
            for idx, item in enumerate(row["winner"]):
                if item:
                    base[idx]["id"] = item
                    base[idx].pop("randomSuffix", None)
                    if suffix := row.get("winnerSuffixes", [0] * 17)[idx]:
                        base[idx]["randomSuffix"] = suffix
        alt = deepcopy(base)
        alt[14:16] = staffs[0][:2]
        jobs[name] = (base, alt)
    folder = ws.WORK / "soulrip"
    folder.mkdir(exist_ok=True)
    result = dict(revision=m.CURRENT_REVISION, engine=m.batch.digest(ENGINE),
                  measured="raid_soulrip_casts.json", rates=RATES, n=2400, seed=681951031, profiles={},
                  scope="Damage component only. The 1 s internal cooldown and harmful-cast listener come from spell 1307315. "
                        "The eligible-cast rate is conditional on the Shadow Priest/Warlock sample. The server mana drain "
                        "and unmodelled effects on competing gear remain sources of uncertainty.")
    z = NormalDist().inv_cdf(1 - .05 / (2 * 18 * len(RATES)))
    for rate in RATES:
        if rate:
            os.environ["EASYBIS_SOULRIP_CHANCE"] = str(rate)
        else:
            os.environ.pop("EASYBIS_SOULRIP_CHANCE", None)
        def duel(name):
            base, alt = jobs[name]
            rows = []
            for gear in (base, alt):
                req = m.focus.make_request(parent, name, gear, ("generic", 0), result["n"], result["seed"])
                key = m.tier.digest([result["engine"], rate if gear == alt else 0, req])
                path = folder / (key + ".json.gz")
                if not path.exists():
                    m.batch.save(path, m.tier.simulate(req, dict(parent, engine=str(ENGINE)), name, folder))
                row = m.batch.read(path)
                if row["requestSha256"] != m.tier.digest(req) or len(row["samples"]) != result["n"]:
                    raise ValueError("Invalid Soulrip checkpoint")
                rows.append(row)
            orig, staff = rows
            damage = staff["actions"].get("1307288", 0)
            if bool(damage) != bool(rate) or orig["actions"].get("1307288", 0):
                raise ValueError(f"{name}: inactive or contaminated Soulrip scenario")
            cmp = m.joint.review.paired(staff["samples"], orig["samples"], z)
            return dict(chance=rate, delta=cmp["delta"], lower=cmp["lower"],
                        upper=cmp["delta"] + z * cmp["pairedSE"], procDamage=damage)
        with ThreadPoolExecutor(max_workers=4) as pool:
            for name, row in zip(jobs, pool.map(duel, jobs), strict=True):
                base, alt = jobs[name]
                result["profiles"].setdefault(name, dict(reference=base, alternative=alt,
                                                         comparisons=[]))["comparisons"].append(row)
        print(rate, len(jobs), flush=True)
    m.batch.save(EXPORT if final else folder / "unchanged-profiles.json", result)


if __name__ == "__main__":
    cli = ArgumentParser(description=__doc__)
    cli.add_argument("--final", action="store_true")
    run(cli.parse_args().final)
