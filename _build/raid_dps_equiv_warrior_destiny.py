"""Dry neutral Arms checks after equipping Destiny and the measured ranged weapon."""

from argparse import ArgumentParser
from concurrent.futures import ThreadPoolExecutor
from copy import deepcopy
from itertools import combinations
from math import comb
from statistics import NormalDist

import raid_dps_equiv_warrior as eq
import raid_dps_equiv_warrior_recheck as armor

ROOT = eq.WORK / "destiny"
EXPORT = eq.EXPORT.with_name("raid_dps_equiv_warrior_destiny.json")
NAMES = ("WARRIOR-1-a", "WARRIOR-1-h")
WRIST_LOOKS = (
    [(15000, 911000000)],
    [(15000, 912000000 + 20000 * i) for i in range(5)],
    [(20000, 915000000 + 25000 * i) for i in range(16)],
)
RANGE_SEED = 906190000


def equipment(original):
    gear = deepcopy(original)
    if (
        gear[14] != {"id": 278477, "enchant": 8215}
        or gear[15]
        or gear[16] != {"id": 18323}
    ):
        raise ValueError("Unexpected prior main-hand, offhand or ranged weapon")
    gear[14]["id"] = 647
    gear[16] = {"id": 278666}
    return gear


def wrist_trials(frozen, frontier, name, reference):
    slot = frozen["profiles"][name]["slots"]["5"]
    outside = frontier["profiles"][name]
    if (
        slot["limits"]
        or outside["position"] != 5
        or any(row["limits"] for row in outside["challengers"].values())
    ):
        raise ValueError("Wrist models are incomplete")
    trials = {}
    for source in [
        *slot["trials"].values(),
        *(v["gear"] for v in outside["challengers"].values()),
    ]:
        gear = deepcopy(reference)
        gear[5] = deepcopy(source[5])
        key = str(gear[5]["id"])
        if key in trials and trials[key] != gear:
            raise ValueError("Distinct versions of the same bracer ID")
        trials[key] = gear
    return trials


def wrist(parent, native_parent, current, frozen, frontier, name, workers):
    reference = equipment(frozen["profiles"][name]["reference"])
    trials = wrist_trials(frozen, frontier, name, reference)
    primary = str(reference[5]["id"])
    z = NormalDist().inv_cdf(1 - 0.05 / (2 * comb(len(trials), 2) * len(WRIST_LOOKS)))
    folder = ROOT / (name + "-wrist")
    folder.mkdir(exist_ok=True, parents=True)
    records = {key: {} for key in trials}
    bench = type("Measurements", (), {"cache": {}})()
    pending = set(trials)

    def simulate(job):
        item, (n, seed) = job
        req = eq.joint.challengers.make_request(
            parent, name, trials[item], 0, 0, 0, n, seed
        )
        sha = eq.tier.digest(req)
        path = folder / (sha + ".json.gz")
        if not path.exists():
            row = eq.tier.simulate(
                req, native_parent, name, folder, warrior_rotation=True
            )
            eq.focus.batch.save(path, dict(engine=current["engineSha256"], result=row))
        record = eq.focus.batch.read(path)
        row = record["result"]
        if (
            record["engine"] != current["engineSha256"]
            or row["requestSha256"] != sha
            or len(row["samples"]) != n
            or row["actions"].get("21553", 0) <= 0
        ):
            raise ValueError("Invalid wrist measurement")
        return item, seed, sha, row["samples"]

    for i, stage in enumerate(WRIST_LOOKS):
        with ThreadPoolExecutor(max_workers=workers) as pool:
            for item, seed, sha, values in pool.map(
                simulate, [(k, block) for k in sorted(pending) for block in stage]
            ):
                records[item][seed] = sha
                bench.cache[sha] = values

        def compare(a, b):
            return eq.comparison(a, b, records, bench, z)

        against = {k: compare(primary, k) for k in trials if k != primary}
        credible = {primary} | {
            k for k, point in against.items() if point["upper"] > -1
        }
        pairs = {
            a + "/" + b: compare(a, b) for a, b in combinations(sorted(credible), 2)
        }
        unknown = set()
        for key, v in pairs.items():
            if not eq.equivalence(v) and v["lower"] <= 1 and v["upper"] >= -1:
                unknown.update(key.split("/"))
        pending = credible if unknown else set()
        proof = dict(
            profile=name,
            gear=reference,
            primary=int(primary),
            trials=trials,
            critical=z,
            pairs=pairs,
            against=against,
            requests=records,
            looksCompleted=i + 1,
            revision=current["revision"],
            engine=current["engineSha256"],
        )
        eq.focus.batch.save(folder / "review.json", proof)
        print(
            name,
            "wrist",
            i + 1,
            {k: round(v["delta"], 3) for k, v in against.items()},
            "continuing",
            sorted(pending),
            flush=True,
        )
        if not pending:
            break
    return proof


def run_ranged(workers):
    frozen = eq.warrior.close.source_plan(eq.WORK)
    parent = eq.tier.read_parent()
    current = eq.focus.batch.read(eq.EXPORT.with_name("raid_equiv_engine_check.json"))
    engine = eq.focus.batch.BUILD / "cache/raid-proc-logs-20261211/wowsimcli.exe"
    if eq.focus.batch.digest(engine) != current["engineSha256"]:
        raise ValueError("Invalid WoWSims release")
    native = dict(parent, engine=str(engine))
    n = 20000
    output = {}
    ROOT.mkdir(exist_ok=True, parents=True)
    for name in NAMES:
        menu = frozen["profiles"][name]["slots"]["16"]
        gear = equipment(frozen["profiles"][name]["reference"])
        trials = {g[16]["id"]: deepcopy(gear) for g in menu["trials"].values()}
        for k, g in trials.items():
            g[16]["id"] = k
        if len(trials) != 7 or menu["limits"]:
            raise ValueError("Ranged menu is incomplete")

        def measure(item):
            req = eq.joint.challengers.make_request(
                parent, name, trials[item], 0, 0, 0, n, RANGE_SEED
            )
            sha = eq.tier.digest(req)
            path = ROOT / (sha + ".json.gz")
            if not path.exists():
                eq.focus.batch.save(
                    path,
                    eq.tier.simulate(req, native, name, ROOT, warrior_rotation=True),
                )
            row = eq.focus.batch.read(path)
            if (
                row["requestSha256"] != sha
                or row["iterations"] != n
                or len(row["samples"]) != n
                or row["actions"].get("21553", 0) <= 0
            ):
                raise ValueError("Ranged control failed validation")
            return item, row

        with ThreadPoolExecutor(max_workers=workers) as pool:
            measurements = dict(pool.map(measure, trials))
        chosen = max(measurements, key=lambda k: measurements[k]["mean"])
        z = NormalDist().inv_cdf(1 - 0.01 / (2 * comb(len(trials), 2)))
        comparisons = {}
        for k, r in measurements.items():
            v = eq.joint.review.paired(measurements[chosen]["samples"], r["samples"], z)
            comparisons[k] = dict(
                delta=v["delta"],
                lower=v["lower"],
                pairedSE=v["pairedSE"],
                request=r["requestSha256"],
            )
        output[name] = dict(rows=comparisons, winner=chosen)
    eq.focus.batch.save(ROOT / "ranged.json", output)


def run_wrist(workers):
    parent = eq.tier.read_parent()
    current = eq.focus.batch.read(eq.EXPORT.with_name("raid_equiv_engine_check.json"))
    engine = eq.focus.batch.BUILD / "cache/raid-proc-logs-20261211/wowsimcli.exe"
    if eq.focus.batch.digest(engine) != current["engineSha256"]:
        raise ValueError("Invalid WoWSims release")
    frozen = eq.warrior.close.source_plan(eq.WORK)
    frontier = eq.focus.batch.read(eq.WORK / "frontier-plan.json")
    with ThreadPoolExecutor(max_workers=2) as pool:
        list(
            pool.map(
                lambda name: wrist(
                    parent,
                    dict(parent, engine=str(engine)),
                    current,
                    frozen,
                    frontier,
                    name,
                    max(1, workers // 2),
                ),
                NAMES,
            )
        )


def run_armor(workers):
    frozen = eq.warrior.close.source_plan(eq.WORK)
    for name in NAMES:
        gear = equipment(frozen["profiles"][name]["reference"])
        with eq.focus.batch.locked(ROOT / (name + "-armor")):
            armor.run(
                workers=workers,
                name=name,
                root=ROOT / (name + "-armor"),
                reference=gear,
            )


def proc_guards():
    """Compare the low observed Destiny rate to the high measured axe and hammer rates."""
    import os
    import raid_dps_destiny as destiny

    ws = destiny.ws
    parent = eq.tier.read_parent()
    frozen = eq.warrior.close.source_plan(eq.WORK)
    axe_report = eq.focus.batch.read(ws.EXPORT)
    result = {}
    z = NormalDist().inv_cdf(1 - 0.01 / (2 * 4))
    for name in NAMES:
        reference = equipment(frozen["profiles"][name]["reference"])

        def request(item):
            trial = deepcopy(reference)
            trial[14]["id"] = item
            return ws.m.focus.make_request(
                parent, name, trial, ("generic", 0), *ws.LOOK, warrior=True
            )

        os.environ["EASYBIS_DESTINY_PPM"] = str(min(destiny.RATES))
        low = destiny.simulate(request(647), parent, name, min(destiny.RATES))
        hammer = request(ws.HAMMER)
        official = ws.simulate(hammer, parent, name, ws.OFFICIAL, 0)

        def at(rate):
            req = ws.m.retribution.models.native_request(
                hammer,
                parent,
                name,
                ws.m.retribution.VERSION,
                ws.m.retribution.RATES[rate],
            )
            return ws.simulate(req, parent, name, ws.m.retribution.CLI, 0)

        central = at(170)
        if (
            central["samples"] != official["samples"]
            or central["actions"] != official["actions"]
        ):
            raise ValueError(
                "The hammer scenario changes the official central run on this exact outfit"
            )
        upper_axe = max(axe_report["rates"])
        arms = {
            ws.AXE: ws.simulate(request(ws.AXE), parent, name, ws.ENGINE, upper_axe),
            ws.HAMMER: at(max(ws.m.retribution.RATES)),
        }
        rows = {}
        for item, other in arms.items():
            proc = "1306622" if item == ws.AXE else "1307940"
            if (
                other["actions"].get(proc, 0) <= 0
                or min(r["actions"].get("21553", 0) for r in (low, other)) <= 0
            ):
                raise ValueError(
                    "Missing melee rotation or effect on the sensitivity case"
                )
            point = eq.joint.review.paired(low["samples"], other["samples"], z)
            rows[item] = dict(
                delta=point["delta"],
                lower=point["lower"],
                upper=point["delta"] + z * point["pairedSE"],
                request=other["requestSha256"],
                ppm=upper_axe if item == ws.AXE else max(ws.m.retribution.RATES) / 100,
            )
        result[name] = dict(
            reference=reference,
            primary=647,
            request=low["requestSha256"],
            ppm=min(destiny.RATES),
            rows=rows,
            n=ws.LOOK[0],
            seed=ws.LOOK[1],
            critical=z,
        )
    eq.focus.batch.save(ROOT / "proc-guards.json", result)


def certify_wrist(proof):
    name = proof["profile"]
    primary = str(proof["primary"])
    trials = proof["trials"]
    records = {
        k: {int(seed): sha for seed, sha in by_seed.items()}
        for k, by_seed in proof["requests"].items()
    }
    cache = {}
    folder = ROOT / (name + "-wrist")
    for hashes in records.values():
        for sha in hashes.values():
            record = eq.focus.batch.read(folder / (sha + ".json.gz"))
            if (
                record["engine"] != proof["engine"]
                or record["result"]["requestSha256"] != sha
            ):
                raise ValueError("A pairwise control has a different engine or request")
            cache[sha] = record["result"]["samples"]
    bench = type("Measurements", (), {"cache": cache})()

    def pair(a, b):
        return eq.comparison(a, b, records, bench, proof["critical"])

    rivals = {k: pair(primary, k) for k in trials if k != primary}
    members = sorted(k for k, v in rivals.items() if eq.equivalence(v))
    outside = sorted(set(rivals) - set(members))
    family = [primary, *members]
    internal = {f"{a}/{b}": pair(a, b) for a, b in combinations(family, 2)}
    guards = {k: {a: pair(a, k) for a in family} for k in outside}
    if not members or not all(eq.equivalence(v) for v in internal.values()):
        raise ValueError("The complete set of co-BiS items must be mutually equivalent")
    if any(v["upper"] >= 0 for group in guards.values() for v in group.values()):
        raise ValueError("An outside candidate can still defeat a published member")
    gear = proof["gear"]
    group = dict(
        profile=name,
        position=5,
        reference=eq.focus.ids(gear),
        referenceSuffixes=suffixes(gear),
        primary=int(primary),
        primarySuffix=gear[5].get("randomSuffix", 0),
        alternatives=[],
    )
    for k in members:
        v = rivals[k]
        group["alternatives"].append(
            dict(
                id=int(k),
                suffix=trials[k][5].get("randomSuffix", 0),
                **{field: v[field] for field in ("delta", "lower", "upper", "n")},
            )
        )
    return group, dict(
        critical=proof["critical"],
        checked=len(trials),
        members=internal,
        outside=guards,
        unresolvedMargin=[int(k) for k in outside if rivals[k]["upper"] >= -1],
        requests=proof["requests"],
        looksCompleted=proof["looksCompleted"],
    )


def suffixes(gear):
    return [p.get("randomSuffix", 0) for p in gear]


def export():
    frozen = eq.warrior.close.source_plan(eq.WORK)
    current = eq.focus.batch.read(eq.EXPORT.with_name("raid_equiv_engine_check.json"))
    parent = eq.tier.read_parent()
    ranged = eq.focus.batch.read(ROOT / "ranged.json")
    proc = eq.focus.batch.read(ROOT / "proc-guards.json")
    weapons = eq.focus.batch.read(eq.EXPORT.with_name("raid_arms_weapons.json"))
    rate = eq.focus.batch.read(eq.EXPORT.with_name("raid_destiny_sensitivity.json"))
    data = dict(
        revision=parent["revision"],
        nativeRevision=current["revision"],
        alpha=0.05,
        margin=1,
        neutralDry=True,
        engine=current["engineSha256"],
        source=frozen["signature"],
        wristLooks=WRIST_LOOKS,
        outfits=[],
        equivalences=[],
        profiles={},
        scope="Neutral dry single target, raid armor debuffs, corrected Mortal Strike rotation; non-PvP PvE gear. Each group fixes the other 16 equipment pieces and their enchants. The wrist intervals control all pairwise comparisons and all planned looks at 95% within each faction. Rated at the observed central Destiny proc rate of 1.05 PPM.",
        weaponsEvidence={
            "file": "raid_arms_weapons.json",
            "sha256": eq.tier.digest(weapons),
            "sensitivity": "raid_destiny_sensitivity.json",
            "sensitivitySha256": eq.tier.digest(rate),
            "measuredProcs": {
                "647": "EV-0132",
                "1263": "EV-0132",
                "12583": "EV-0178",
                "12592": "EV-0125",
                "13285": "EV-0159",
                "13348": "EV-0003",
                "13982": "EV-0164",
            },
            "scope": "Two-handed contenders in the single-target Arms ladder. Some low-level weapons are absent from WoWSims. Dispel utility and secondary targets are outside this comparison.",
        },
    )
    db = eq.joint.fdb.load(eq.focus.batch.BUILD / "cache/ForeverDB")
    for name in NAMES:
        original = frozen["profiles"][name]["reference"]
        gear = equipment(original)
        wrist_proof = eq.focus.batch.read(ROOT / (name + "-wrist") / "review.json")
        armor_proof = eq.focus.batch.read(ROOT / (name + "-armor") / "review.json")
        equipped = eq.focus.ids(gear)
        if (
            wrist_proof["gear"] != gear
            or armor_proof["winner"] != equipped
            or armor_proof["winnerSuffixes"] != suffixes(gear)
            or any(
                row["engine"] != current["engineSha256"]
                for row in (wrist_proof, armor_proof)
            )
        ):
            raise ValueError("Wrist or armor evidence uses another final outfit")
        group, wrist_checks = certify_wrist(wrist_proof)
        data["equivalences"].append(group)
        ranged_group = ranged[name]
        if ranged_group["winner"] != gear[16]["id"] or any(
            row["lower"] <= 0
            for k, row in ranged_group["rows"].items()
            if int(k) != gear[16]["id"]
        ):
            raise ValueError("Ranged replacement did not win")
        for k, r in ranged_group["rows"].items():
            trial = deepcopy(gear)
            trial[16]["id"] = int(k)
            req = eq.joint.challengers.make_request(
                parent, name, trial, 0, 0, 0, 20000, RANGE_SEED
            )
            if r["request"] != eq.tier.digest(req):
                raise ValueError("Ranged sample does not match the final outfit")
        main = weapons["profiles"][name]
        rs = rate["profiles"][name]
        if (
            any(rec["reference"] != gear for rec in (main, rs, proc[name]))
            or current["revision"] != rate["revision"]
            or current["revision"] != weapons["revision"]
        ):
            raise ValueError(
                "Weapon tests were performed on a different outfit or game revision"
            )
        unavailable = main["unavailable"]
        high_dps = max(db.gear[k]["dps"] for k in unavailable)
        certified = (
            main["winner"] == 647
            and equipped[14] == 647
            and high_dps < 32
            and all(
                row["upper"] < 0 for k, row in main["rows"].items() if int(k) != 647
            )
            and all(row["lower"] > 0 for row in rs["comparisons"])
            and all(row["lower"] > 0 for row in proc[name]["rows"].values())
        )
        inherited = eq.previous_confirmations(
            name, eq.focus.ids(original), suffixes(original)
        )
        checked, provisional = (
            set(armor_proof["checked"]),
            set(armor_proof["provisional"]),
        )
        if checked | provisional != inherited or checked & provisional:
            raise ValueError("The status of a previously measured position is missing")
        checked.update({5, 16})
        (checked if certified else provisional).add(14)
        data["outfits"].append(
            dict(
                profile=name,
                reference=eq.focus.ids(original),
                referenceSuffixes=suffixes(original),
                winner=equipped,
                winnerSuffixes=suffixes(gear),
                positions=sorted(checked),
                provisional=sorted(provisional),
            )
        )
        data["profiles"][name] = dict(
            wrist=wrist_checks,
            armor=armor_proof,
            ranged=ranged_group,
            weapon=dict(
                screened=len(main["screened"]),
                finalists=len(main["rows"]),
                unavailable=len(unavailable),
                maxUnavailableBaseDps=high_dps,
                certified=certified,
                procGuards=proc[name],
                issues=main["issues"],
            ),
        )
    data["plan"] = eq.tier.digest(data)
    eq.focus.batch.save(EXPORT, data)
    print(
        "Final Arms transitions",
        [(r["profile"], r["positions"], r["provisional"]) for r in data["outfits"]],
        flush=True,
    )


if __name__ == "__main__":
    parser = ArgumentParser()
    parser.add_argument(
        "command", choices=["wrist", "armor", "proc-guards", "ranged", "export"]
    )
    parser.add_argument("--workers", type=int, default=10)
    args = parser.parse_args()
    if args.command == "wrist":
        with eq.focus.batch.locked(ROOT / "wrists"):
            run_wrist(args.workers)
    elif args.command == "armor":
        run_armor(args.workers)
    elif args.command == "ranged":
        run_ranged(args.workers)
    elif args.command == "proc-guards":
        proc_guards()
    else:
        export()
