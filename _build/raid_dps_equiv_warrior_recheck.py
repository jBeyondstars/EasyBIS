"""Recheck the eight previously certified Fury slots with Winterhide equipped, on the validated current engine."""

from concurrent.futures import ThreadPoolExecutor
from copy import deepcopy
from math import comb
from statistics import NormalDist

import raid_dps_equiv_warrior as eq

NAME = "WARRIOR-2-a"
ROOT = eq.WORK / "winterhide"
LOOKS = [(3000, 800000000), (18000, 850000000)]


def displaced(trial, reference, pos):
    if pos in (10, 11):
        return reference[pos] not in trial[10:12]
    return trial[pos] != reference[pos]


def run(workers=12, *, name=NAME, root=ROOT, reference=None):
    parent = eq.tier.read_parent()
    current = eq.focus.batch.read(eq.EXPORT.with_name("raid_equiv_engine_check.json"))
    engine = eq.focus.batch.BUILD / "cache/raid-proc-logs-20261211/wowsimcli.exe"
    if (
        eq.focus.batch.digest(engine) != current["engineSha256"]
        or current["previous"] != parent["revision"]
    ):
        raise ValueError("Current engine validation fingerprint mismatch")
    current_parent = dict(parent, engine=str(engine))
    frozen = eq.warrior.close.source_plan(eq.WORK)
    historical = eq.warrior.close.source_plan(eq.warrior.WORK)
    db = eq.joint.fdb.load(eq.focus.batch.BUILD / "cache/ForeverDB")
    native = {
        i["id"]: i
        for i in eq.focus.batch.read(eq.focus.update.ENGINE / "db.json")["items"]
    }
    slot = frozen["profiles"][name]
    if reference is None:
        (reference,) = [g for g in slot["slots"]["7"]["trials"].values() if g[7]["id"] == 278616]
    anchor = eq.joint.signature(reference)
    previous = eq.previous_confirmations(
        name,
        eq.focus.ids(slot["reference"]),
        [p.get("randomSuffix", 0) for p in slot["reference"]],
    )
    groups = {}
    for label, positions, trials, issues in eq.warrior.groups(
        name, historical["profiles"][name], reference, db, native, historical["issues"]
    ):
        positions = sorted(set(positions) & previous)
        if positions and not issues:
            if label == "finger":
                # The historical pair menu canonicalizes ring order. Reproduce each one-at-a-time
                # replacement with the other ring kept in its exact slot on this new outfit.
                pool = {
                    tuple(sorted(piece.items()))
                    for trial in trials.values()
                    for piece in trial[10:12]
                }
                for pos in positions:
                    for entry in pool:
                        piece = dict(entry)
                        if piece["id"] == reference[21 - pos]["id"]:
                            continue
                        gear = deepcopy(reference)
                        gear[pos] = piece
                        if not eq.warrior.gear_problem(gear, db, name[-1]):
                            trials[eq.joint.signature(gear)] = gear
            groups[label] = dict(trials=trials, positions=positions)
    if {p for group in groups.values() for p in group["positions"]} != previous:
        raise ValueError("Missing or incomplete control menu for an inherited slot")
    controls = {
        k: gear for group in groups.values() for k, gear in group["trials"].items()
    }
    config = dict(
        parent=frozen["signature"],
        source=historical["signature"],
        revision=current["revision"],
        engine=current["engineSha256"],
        profile=name,
        gear=reference,
        looks=LOOKS,
        groups=groups,
    )
    config["signature"] = eq.tier.digest(config)
    export = root / "review.json"
    if export.exists():
        old = eq.focus.batch.read(export)
        if old["plan"] == config["signature"] and all("trials" in group for group in old["groups"].values()):
            return old
    eq.focus.batch.save(root / "plan.json.gz", config)
    requests = {k: {} for k in controls}
    samples = {}
    bench = type("Measurements", (), {"cache": samples})()
    pending = set(controls)

    def measure(case):
        key, n, seed = case
        req = eq.joint.challengers.make_request(
            parent, name, controls[key], 0, 0, 0, n, seed
        )
        sha = eq.tier.digest(req)
        path = root / (sha + ".json.gz")
        if not path.exists():
            native_result = eq.tier.simulate(
                req, current_parent, name, root, warrior_rotation=True
            )
            eq.focus.batch.save(
                path, dict(engine=current["engineSha256"], result=native_result)
            )
        record = eq.focus.batch.read(path)
        result = record["result"]
        if (
            record["engine"] != current["engineSha256"]
            or result["requestSha256"] != sha
            or len(result["samples"]) != n
        ):
            raise ValueError("Invalid changed-outfit checkpoint")
        return key, seed, sha, result["samples"]

    result = {}
    for look, (n, seed) in enumerate(LOOKS):
        if not pending:
            break
        with ThreadPoolExecutor(max_workers=workers) as pool:
            for key, observed_seed, sha, values in pool.map(
                measure, [(k, n, seed) for k in sorted(pending)]
            ):
                requests[key][observed_seed] = sha
                samples[sha] = values
        pending = set()
        for label, group in groups.items():
            trials = group["trials"]
            # Every pair and every look was included, even though the retained outfit is our fixed reference.
            z = NormalDist().inv_cdf(1 - 0.01 / (2 * len(LOOKS) * comb(len(trials), 2)))
            comparisons = {
                k: eq.comparison(anchor, k, requests, bench, z)
                for k in trials
                if k != anchor
            }
            positions = {}
            for pos in group["positions"]:
                contenders = [
                    k for k, gear in trials.items() if displaced(gear, reference, pos)
                ]
                isolated = any(
                    [j for j in range(17) if gear[j] != reference[j]] == [pos]
                    for gear in trials.values()
                )
                positions[pos] = bool(
                    contenders
                    and isolated
                    and all(comparisons[k]["upper"] < 0 for k in contenders)
                )
                if not positions[pos] and isolated and look == 0:
                    pending.update(
                        k for k in contenders if comparisons[k]["upper"] >= 0
                    )
                    pending.add(anchor)
            result[label] = dict(
                positions=positions,
                comparisons=comparisons,
                critical=z,
                trials={
                    k: [trial[p] for p in group["positions"]]
                    for k, trial in trials.items()
                },
            )
        print(
            f"{name} changed outfit look {look + 1}, {len(pending)} continuing, {[(g, v['positions']) for g, v in result.items()]}",
            flush=True,
        )
    checked = sorted(
        i
        for group in result.values()
        for i, decision in group["positions"].items()
        if decision
    )
    proof = dict(
        plan=config["signature"],
        revision=current["revision"],
        engine=current["engineSha256"],
        source=frozen["signature"],
        profile=name,
        winner=eq.focus.ids(reference),
        winnerSuffixes=[p.get("randomSuffix", 0) for p in reference],
        checked=checked,
        provisional=sorted(previous - set(checked)),
        groups=result,
        requests=requests,
    )
    eq.focus.batch.save(export, proof)
    return proof


def apply(report):
    with eq.focus.batch.locked(ROOT):
        proof = run()
    (route,) = [r for r in report["outfits"] if r["profile"] == NAME]
    inherited = eq.previous_confirmations(
        NAME, route["reference"], route["referenceSuffixes"]
    )
    if (
        proof["source"] != report["plan"]
        or route["winner"] != proof["winner"]
        or route["winnerSuffixes"] != proof["winnerSuffixes"]
        or set(proof["checked"]) | set(proof["provisional"]) != inherited
    ):
        raise ValueError(
            "A changed-outfit recheck must cover exactly the prior positions on its final gear"
        )
    report["winterhideRecheck"] = proof
    route["positions"] = sorted({7, *proof["checked"]})
    route["provisional"] = proof["provisional"]


if __name__ == "__main__":
    with eq.focus.batch.locked(ROOT):
        run()
