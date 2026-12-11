"""Compare the equipped Rogue weapons with every legal pair in the signed menus."""

from concurrent.futures import ThreadPoolExecutor
from copy import deepcopy
from itertools import product
from math import comb, isclose
import os
from statistics import NormalDist, fmean

import raid_dps_skyshatter as sky


m = sky.m
WORK = sky.ws.WORK / "rogue-pairs"
EXPORT = m.batch.BUILD / "corrections/raid_dps_equiv_rogue.json"
LOOKS = [(800, 66110301), (6000, 66120401)]
HOLDOUT = (32000, 69310113)
NAMES = [f"ROGUE-{spec}-{side}" for spec in (2, 3) for side in "ah"]


def gear_key(gear):
    return "-".join(str(gear[pos]["id"]) for pos in (14, 15))


def effective_rate(gear, scenario):
    # Main-hand Skyshatter has no hand-specific calibration. Its raw row is
    # reported separately and is never compared as a calibrated candidate.
    return scenario if gear[15]["id"] == sky.ITEM and gear[14]["id"] != sky.ITEM else 0


def checkpoint(name, gear, parent, engine_hash, rate, look):
    req = m.focus.make_request(parent, name, gear, ("generic", 0), *look)
    identity = [engine_hash, rate, m.tier.digest(req)]
    key = m.tier.digest(identity)
    path = WORK / (key + ".json.gz")
    if not path.is_file():
        row = m.tier.simulate(req, dict(parent, engine=str(sky.ws.ENGINE)), name, WORK)
        m.batch.save(path, dict(row, identity=identity))
    data = m.batch.read(path)
    if (
        data["identity"] != identity
        or data["requestSha256"] != identity[-1]
        or len(data["samples"]) != look[0]
        or not isclose(fmean(data["samples"]), data["mean"], rel_tol=1e-10)
        or bool(data["actions"].get(sky.SPELL, 0)) != bool(rate)
    ):
        raise ValueError(f"{name}, {gear_key(gear)}, {rate}: inconsistent checkpoint")
    return key, data


def run():
    WORK.mkdir(exist_ok=True, parents=True)
    parent = m.tier.read_parent()
    plan = m.neutral.close.source_plan(m.WORK)
    native = {
        i["id"]: i for i in m.batch.read(m.focus.update.ENGINE / "db.json")["items"]
    }
    db = m.tier.fdb.load(m.batch.BUILD / "cache/ForeverDB")
    engine_hash = m.batch.digest(sky.ws.ENGINE)
    menus, signatures = {}, {}
    for name in NAMES:
        cfg = plan["profiles"][name]
        menu = {}
        for main, off in product(cfg["slots"]["14"], cfg["slots"]["15"]):
            gear = m.tier.equip(cfg["reference"], {14: main, 15: off})
            if m.valid_gear(gear, db, native, name[-1]):
                menu[gear_key(gear)] = gear
        menus[name] = menu
        signatures[name] = {k: m.tier.digest(v) for k, v in menu.items()}
    protocol = dict(
        parent=plan["signature"],
        engine=engine_hash,
        gears=signatures,
        scenarios=sky.RATES,
        looks=LOOKS,
    )
    signature = m.tier.digest(protocol)
    m.batch.save(WORK / "plan.json", dict(protocol, signature=signature))
    # All pairs, all looks and every profile/rate covered before selecting leaders.
    comparisons = sum(comb(len(menu), 2) for menu in menus.values())
    z = NormalDist().inv_cdf(1 - 0.05 / (2 * comparisons * len(LOOKS) * len(sky.RATES)))
    raw, survivors, report = {}, {}, {}
    for look_index, look in enumerate(LOOKS):
        requests = {}
        for name, menu in menus.items():
            for scene in sky.RATES:
                active = survivors.get((name, scene), set(menu))
                for k in active:
                    rate = effective_rate(menu[k], scene)
                    requests[name, k, rate] = menu[k]
        # Operate at a fixed environment setting per batch. Rates must never race.
        for rate in (0, *sky.RATES):
            pending = [
                (n, k, gear) for (n, k, r), gear in requests.items() if r == rate
            ]
            os.environ["EASYBIS_SKYSHATTER_PPM"] = str(rate)
            with ThreadPoolExecutor(max_workers=5) as pool:

                def simulate(case):
                    name, k, gear = case
                    return (name, k, rate), checkpoint(
                        name, gear, parent, engine_hash, rate, look
                    )

                for key, row in pool.map(simulate, pending):
                    raw.setdefault(key, []).append(row)
            print(
                "look",
                look_index + 1,
                "ppm",
                rate,
                "requests",
                len(pending),
                flush=True,
            )
        for name, menu in menus.items():
            base = gear_key(plan["profiles"][name]["reference"])
            for scene in sky.RATES:
                active = survivors.get((name, scene), set(menu))
                previous = report.setdefault(name, {}).get(str(scene), {})
                # Only scored candidates with calibrated off-hand scenarios may win.
                calibrated = [k for k in active if menu[k][14]["id"] != sky.ITEM]

                def values(k):
                    return [
                        v
                        for _, row in raw[name, k, effective_rate(menu[k], scene)]
                        for v in row["samples"]
                    ]

                leader = max(calibrated, key=lambda k: fmean(values(k)))
                leader_samples = values(leader)
                bounds = {}
                for k in sorted(menu):
                    if k not in active:
                        continue
                    point = m.joint.review.paired(values(k), leader_samples, z)
                    bounds[k] = dict(
                        delta=point["delta"],
                        lower=point["lower"],
                        upper=point["delta"] + z * point["pairedSE"],
                    )
                survivors[name, scene] = {
                    k for k in active if bounds[k]["upper"] >= -1
                } | {base, leader}
                report[name][str(scene)] = dict(
                    leader=leader,
                    bounds=bounds,
                    firstLook=previous.get("bounds", {}),
                    active=sorted(survivors[name, scene]),
                    n=len(leader_samples),
                    checkpoint={
                        k: [
                            hash_
                            for hash_, _ in raw[name, k, effective_rate(menu[k], scene)]
                        ]
                        for k in sorted(menu)
                    },
                )
        m.batch.save(
            WORK / "progress.json",
            dict(plan=signature, look=look_index + 1, profiles=report),
        )
    ids = {
        gear[pos]["id"]
        for menu in menus.values()
        for gear in menu.values()
        for pos in (14, 15)
    }
    issues = m.joint.review.audit_issues(
        m.tier.issue_index(parent, native, ids), native
    )
    result = dict(
        revision=plan["revision"],
        engineRevision=m.CURRENT_REVISION,
        engine=engine_hash,
        plan=signature,
        parentPlan=plan["signature"],
        profiles=report,
        outfits=[],
        equivalences=[],
        remainingEffects=issues,
        alpha=0.05,
        critical=z,
        scope="Dry neutral stationary level-63 boss. Candidate pairs are the Cartesian product "
        "of both signed 7-item selections after legality checks, current enchants, "
        "full outfit fixed. Main-hand Skyshatter is shown without a proc solely for "
        "diagnosis. Main-hand calibration, incomplete competing effects and old armor/ring "
        "certifications do not transfer to a changed outfit.",
    )
    m.batch.save(WORK / "screen.json", result)
    confirm(result)


def confirm(screen):
    parent = m.tier.read_parent()
    plan = m.neutral.close.source_plan(m.WORK)
    old_outfits = m.batch.read(m.neutral.EXPORT)["outfits"]
    if (
        m.batch.digest(sky.ws.ENGINE) != screen["engine"]
        or screen["parentPlan"] != plan["signature"]
    ):
        raise ValueError("The engine or the reference changed after screening")
    trials = {}
    pools = {}
    for name, scenes in screen["profiles"].items():
        base = plan["profiles"][name]["reference"]
        keys = sorted(
            {
                k
                for scene in scenes.values()
                for k, v in scene["bounds"].items()
                if v["upper"] >= 0 and not k.startswith(str(sky.ITEM) + "-")
            }
        )
        if not keys:
            raise ValueError("The screening set has no finalists")
        # If several pairs remain indistinguishable, also test the common
        # substitution alone with the other weapon unchanged.
        digits = [tuple(map(int, key.split("-"))) for key in keys]
        shared = deepcopy(base)
        for i in [0, 1]:
            items = {v[i] for v in digits}
            if len(items) == 1:
                shared[14 + i]["id"] = items.pop()
        common = gear_key(shared)
        pools[name] = dict(finalists=keys, reference=gear_key(base), shared=common)
        for key in set(keys) | {gear_key(base), common}:
            gear = deepcopy(base)
            gear[14]["id"], gear[15]["id"] = map(int, key.split("-"))
            if sky.ITEM in [gear[14]["id"], gear[15]["id"]]:
                raise ValueError("The final duel still depends on the Skyshatter rate")
            trials[name, key] = gear
    contrasts = sum(comb(len([n for n, _ in trials if n == name]), 2) for name in NAMES)
    z = NormalDist().inv_cdf(1 - 0.05 / (2 * contrasts))
    os.environ["EASYBIS_SKYSHATTER_PPM"] = "0"

    def measure(job):
        (name, key), gear = job
        return (name, key), checkpoint(name, gear, parent, screen["engine"], 0, HOLDOUT)

    with ThreadPoolExecutor(max_workers=5) as pool:
        rows = dict(pool.map(measure, trials.items()))
    outfits = []
    for name, review in pools.items():
        ref = review["reference"]
        finalists = review["finalists"]

        def duel(first, second):
            point = m.joint.review.paired(
                rows[name, first][1]["samples"], rows[name, second][1]["samples"], z
            )
            return dict(
                delta=point["delta"],
                lower=point["lower"],
                upper=point["delta"] + z * point["pairedSE"],
            )

        lead = max(finalists, key=lambda k: rows[name, k][1]["mean"])
        review["versusHoldoutLeader"] = {
            k: duel(k, lead) for n, k in trials if n == name
        }
        alive = [k for k in finalists if review["versusHoldoutLeader"][k]["upper"] >= 0]
        if len(alive) == 1:
            choice = alive[0]
        else:
            minimal = [
                k
                for k in alive
                if k.split("-")[0] == ref.split("-")[0]
                or k.split("-")[1] == ref.split("-")[1]
            ]
            choice = minimal[0] if len(minimal) == 1 else review["shared"]
        review.update(
            remaining=alive,
            chosen=choice,
            versusEquipped=duel(choice, ref),
            requests={k: rows[n, k][0] for n, k in trials if n == name},
        )
        if choice != ref and review["versusEquipped"]["lower"] > 0:
            route = m.tier.projection(name, trials[name, ref], trials[name, choice], [])
            old = next(r for r in old_outfits if r["profile"] == name)
            route["provisional"] = sorted(set(old["positions"]) | {14, 15})
            outfits.append(route)
    result = dict(
        screen,
        holdout=dict(look=HOLDOUT, critical=z, profiles=pools),
        outfits=outfits,
        proof=m.tier.digest([screen["plan"], HOLDOUT, pools]),
    )
    result["modelEvidence"] = {
        "offHandLog": "_build/corrections/raid_proc_log_evidence.json",
        "offHandSubstitution": "_build/corrections/raid_skyshatter_sensitivity.json",
        "incompleteWinnerEffect": "Rumination rerolls misses with the equipped hand. "
        "The native model allows missed special abilities and subsequent weapon procs. "
        "These two rules still need in-game confirmation.",
        "conditionalInference": "The screen controls all candidate pairs, rates and looks together. "
        "The independent holdout controls every pair in the selected pools across all four profiles. "
        "Intervals are conditional on the specified models and do not bound omitted game mechanics.",
    }
    m.batch.save(EXPORT, result)
    print("routes", [(r["profile"], r["winner"][14:16]) for r in outfits], flush=True)


if __name__ == "__main__":
    run()
