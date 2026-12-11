"""Compare Rotcleaver and the native hammer on the signed, dry Retribution outfits."""
from argparse import ArgumentParser
from copy import deepcopy
from math import isclose, isfinite
import os
from statistics import NormalDist

import raid_dps_equiv_nonwar as m
import raid_dps_equiv_warrior as warrior


WORK = m.batch.BUILD / "cache/raid-proc-logs-20261211"
ENGINE = WORK / "wowsim-weapon-sensitivity.exe"
OFFICIAL = m.CURRENT
EXPORT = m.batch.BUILD / "corrections/raid_rotcleaver_sensitivity.json"
AXE, HAMMER = 278217, 280206
LOOK = 8000, 488615031


def simulate(req, parent, name, engine, ppm):
    profile = dict(parent, engine=str(engine))
    sample_dir = WORK / "weapon-samples"
    sample_dir.mkdir(exist_ok=True)
    identity = dict(request=m.tier.digest(req), engine=m.batch.digest(engine), ppm=ppm)
    file = sample_dir / (m.tier.digest(identity) + ".json.gz")
    if not file.exists():
        # The sandbox CLI reads this variable at startup. The independent job is sequential.
        old = os.environ.get("EASYBIS_ROTCLEAVER_PPM")
        try:
            os.environ["EASYBIS_ROTCLEAVER_PPM"] = str(ppm)
            row = m.tier.simulate(req, profile, name, sample_dir)
        finally:
            if old is None:
                del os.environ["EASYBIS_ROTCLEAVER_PPM"]
            else:
                os.environ["EASYBIS_ROTCLEAVER_PPM"] = old
        m.batch.save(file, dict(row, identity=identity))
    row = m.batch.read(file)
    if row["identity"] != identity or row["requestSha256"] != identity["request"] or len(row["samples"]) != LOOK[0]:
        raise ValueError(f"{name}: mismatching checkpoint")
    return row


def run(rates):
    if len(rates) != 3 or not all(isfinite(x) and x > 0 for x in rates) or rates != sorted(set(rates)):
        raise ValueError("Supply the lower, central and upper observed rates in ascending order")
    parent = m.tier.read_parent()
    plan = m.batch.read(m.WORK / "plan.json.gz")
    horde = m.batch.read(m.WORK / "hammer-guard-progress.json")["winner"]
    out = dict(revision=m.CURRENT_REVISION, engine=m.batch.digest(ENGINE), plan=plan["signature"],
               rates=rates, iterations=LOOK[0], seed=LOOK[1], profiles={},
               measurements="raid_proc_log_evidence.json",
               model="Legacy PPM on eligible landed weapon attacks, single dry neutral target, 180 seconds. "
                     "Rate inferred from isolated white swings using the 3.40 s weapon speed. "
                     "Intervals below measure simulation precision conditional on the specified models.")
    z = NormalDist().inv_cdf(1 - 0.05 / (2 * 2 * len(rates) * len(m.retribution.RATES)))
    for side in "ah":
        name = "PALADIN-3-" + side
        base = plan["profiles"][name]["reference"] if side == "a" else horde
        if base[14]["id"] != HAMMER or (side == "h" and base[9]["id"] != 14616):
            raise ValueError("Unexpected Retribution equipment")
        req = m.focus.make_request(parent, name, base, ("generic", 0), *LOOK)
        native = simulate(req, parent, name, OFFICIAL, 0)
        control = simulate(req, parent, name, ENGINE, 0)
        if native["samples"] != control["samples"] or native["actions"] != control["actions"]:
            raise ValueError("Sensitivity overlay changed the native control")
        hammers = {}
        for rate, scenario in m.retribution.RATES.items():
            trial = m.retribution.models.native_request(req, parent, name, m.retribution.VERSION, scenario)
            hammers[rate] = simulate(trial, parent, name, m.retribution.CLI, 0)
        if native["samples"] != hammers[170]["samples"] or native["actions"] != hammers[170]["actions"]:
            raise ValueError("Official WoWSims differs from the central hammer control")
        alternate = deepcopy(base)
        alternate[14]["id"] = AXE
        axe_request = m.focus.make_request(parent, name, alternate, ("generic", 0), *LOOK)
        zero = simulate(axe_request, parent, name, OFFICIAL, 0)
        results = []
        for axe_rate in rates:
            axe = simulate(axe_request, parent, name, ENGINE, axe_rate)
            damage = axe["actions"].get("1306622", 0)
            if damage <= 0 or zero["actions"].get("1306622", 0) > 0 or not isclose(
                    native["mean"], control["mean"]):
                raise ValueError("Inactive or contaminated weapon scenario")
            for hammer_rate, hammer in hammers.items():
                du = m.joint.review.paired(axe["samples"], hammer["samples"], z)
                results.append(dict(rotcleaverPpm=axe_rate, abysswalkerPpm=hammer_rate / 100,
                                    delta=du["delta"], lower=du["lower"], upper=du["delta"] + z * du["pairedSE"],
                                    procDamage=damage, request=axe["requestSha256"], hammerRequest=hammer["requestSha256"]))
        out["profiles"][name] = dict(reference=base, alternative=alternate, zeroProcDps=zero["mean"],
                                     nativeHammerDps=native["mean"], comparisons=results)
    arms = m.batch.read(warrior.WORK / "plan.json.gz")
    out["arms"] = {}
    critical = NormalDist().inv_cdf(1 - 0.05 / (2 * 2 * len(rates)))
    for side in "ah":
        name = "WARRIOR-1-" + side
        base = arms["profiles"][name]["reference"]
        if base[14]["id"] != 278477:
            raise ValueError("Unexpected Arms weapon reference")
        alt = deepcopy(base)
        alt[14]["id"] = AXE
        reference = m.focus.make_request(parent, name, base, ("generic", 0), *LOOK, warrior=True)
        request = m.focus.make_request(parent, name, alt, ("generic", 0), *LOOK, warrior=True)
        control = simulate(reference, parent, name, OFFICIAL, 0)
        if not control["actions"].get("21553") or simulate(reference, parent, name, ENGINE, 0)["samples"] != control["samples"]:
            raise ValueError("Arms rotation or native control failed")
        rows = []
        for rate in rates:
            axe = simulate(request, parent, name, ENGINE, rate)
            if axe["actions"].get("1306622", 0) <= 0 or axe["actions"].get("21553", 0) <= 0:
                raise ValueError("Arms weapon scenario inactive")
            cmp = m.joint.review.paired(axe["samples"], control["samples"], critical)
            rows.append(dict(rotcleaverPpm=rate, delta=cmp["delta"], lower=cmp["lower"],
                             upper=cmp["delta"] + critical * cmp["pairedSE"]))
        out["arms"][name] = dict(reference=base, alternative=alt, request=m.tier.digest(request), comparisons=rows)
    m.batch.save(EXPORT, out)
    for name, cfg in out["profiles"].items():
        rows = cfg["comparisons"]
        print(name, min(r["lower"] for r in rows), max(r["upper"] for r in rows), flush=True)


if __name__ == "__main__":
    cli = ArgumentParser(description=__doc__)
    cli.add_argument("rates", nargs=3, type=float, metavar="PPM")
    run(cli.parse_args().rates)
