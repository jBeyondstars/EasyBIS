"""Paired Phase 1 comparisons for the next release. Outputs stay in the build cache."""

# ruff: noqa: E402
import argparse
from copy import deepcopy
from pathlib import Path
from statistics import fmean
import sys
import time

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import aoe_phase1 as old
import aoe_proc_research as research
import simulate_aoe_phase1 as sim

WORK = HERE / "cache/phase1-next-1214"
LEGACY = sim.WORK
AFFECTED = set(research.SPELLS)
ENGINE = research.ENGINE
REVISION = research.REVISION


def setup():
    sim.ENGINE = ENGINE
    sim.WORK = WORK
    sim.REVISION = REVISION
    sim.setup()
    archive, used = old.read(sim.db)
    original = {
        row["id"]: row
        for name in ("leftover_db", "db")
        for row in sim.pack.read(HERE / f"cache/ws9546/assets/database/{name}.json")["items"]
    }
    AFFECTED.update(i for i in used if original.get(i) != sim.native.get(i))
    return archive


def control(key, side, p, rotation, gear, record):
    checks = []
    for slot in ("head", "trinket", "finger"):
        block = record["slots"][slot]
        ids = [r["id"] for r in block["items"] if r["id"] not in AFFECTED]
        checks.extend((slot, iid) for iid in [0, *ids[:2]])
    if AFFECTED.intersection(g.get("id") for g in gear["items"]):
        raise ValueError(f"{key} reference includes a target effect")
    labels, sj, rj = sim.tasks(p, side, rotation, gear, checks)

    def sample(root):
        sim.WORK = root
        return sim.decode_trials(p, labels, iter(sim.cached("batch", sj)), iter(sim.cached("route", rj)))

    try:
        # The old executable and its checkpoints are reused only for identical requests.
        before = sample(LEGACY)
        after = sample(WORK)
    finally:
        sim.WORK = WORK
    rows = []
    for (slot, iid), samples in before.items():
        prev = record["slots"][slot]
        for kind, idx in (("short", 0), ("route", 3)):
            baseline = prev[kind + "Baseline"]
            expected = baseline
            if iid:
                expected += next(r[kind + "Gain"] for r in prev["items"] if r["id"] == iid)
            a, b = samples[idx], after[slot, iid][idx]
            if abs(fmean(a) - expected) > 0.001:
                raise ValueError(f"Original trial did not reproduce: {key} {side} {slot} {iid} {kind}")
            diff, se = sim.pack.difference(b, a)
            paired = [y - x for x, y in zip(a, b, strict=True)]
            if iid:
                reference = [y - x for x, y in zip(before[slot, 0][idx], after[slot, 0][idx], strict=True)]
                delta, noise = sim.pack.difference(paired, reference)
            else:
                delta, noise = diff, se
            rows.append(
                dict(
                    slot=slot,
                    id=iid,
                    scenario=kind,
                    old=expected,
                    deltaPct=100 * diff / expected,
                    sePct=100 * se / expected,
                    shiftPoints=100 * delta / baseline,
                    shiftSE=100 * noise / baseline,
                    identical=a == b,
                    review=abs(diff) > max(3 * se, 0.005 * expected)
                    or abs(delta) > max(3 * noise, 0.001 * baseline),
                )
            )
    return dict(rows=rows, review=any(r["review"] for r in rows))


def targeted(key, side, p, rotation, gear, record):
    test = sim.pack.read(WORK / "control" / (key + side + ".json"))
    if test["review"] or test["source"] != old.digest_file(old.ARCHIVE) or test["revision"] != REVISION:
        raise ValueError(f"{key} {side}: review controls first")
    if any(piece.get("id") in AFFECTED for piece in gear["items"]):
        raise ValueError("Reference outfit needs a complete rerun")
    candidate = deepcopy(record)
    hands, ranged = old.weapon_ratings(p, record)
    # Repeat the leaders as positive controls, then cross the top weapons again.
    ordered = sorted(hands, key=lambda ids: -hands[ids]["weaponPriority"])
    pairs = [ids for ids in ordered if AFFECTED.intersection(ids) or ids in ordered[:3]]
    missiles = sorted(ranged, key=lambda ids: -ranged[ids]["weaponPriority"])
    ranged_trials = [ids for ids in missiles if ids[0] in AFFECTED]
    if ranged_trials:
        ranged_trials = list(dict.fromkeys(ranged_trials + missiles[:2]))
    for step in range(3):
        evidence, ratings = sim.proof(p, side, rotation, gear, pairs + ranged_trials)
        if abs(evidence["controlGain"] - record["priority"]["controlGain"]) > 0.00001:
            raise ValueError(f"{key} {side}: weapon calibration changed")
        if step == 2:
            break
        merged = {**hands, **{ids: row for ids, row in ratings.items() if len(ids) == 2}}
        onehand = sorted(
            (pair for pair in merged if pair[1]), key=lambda pair: -merged[pair]["weaponPriority"]
        )
        mains, offs = [list(dict.fromkeys(pair[i] for pair in onehand))[:5] for i in (0, 1)]
        more = [(m, o) for m in mains for o in offs if sim.legal(p, m, o) and (m, o) not in merged]
        if not more:
            break
        pairs.extend(more)
    for group, fields in (("sets", ("main", "off")), ("ranged", ("id",))):
        rows = {tuple(r[f] for f in fields): r for r in record["priority"][group]}
        rows.update({tuple(r[f] for f in fields): r for r in evidence[group]})
        candidate["priority"][group] = list(rows.values())
    touched = {}
    configs = {"main": pairs, "trinket": [(278304,)]}
    if ranged_trials:
        configs["ranged"] = ranged_trials
    for slot, ids in configs.items():
        src = record["weapons"] if slot == "main" else record["slots"][slot]
        dest = candidate["weapons"] if slot == "main" else candidate["slots"][slot]
        ref = tuple(p["referenceWeapons"]) if slot == "main" else 0
        if slot != "main":
            ids = list(dict.fromkeys([pair[0] for pair in ids] + [r["id"] for r in src["items"][:2]]))
        samples = sim.trials(p, side, rotation, gear, [(slot, i) for i in dict.fromkeys([ref, *ids])], False)
        updated = sim.block(samples, slot, ids, ref)
        for label in ("shortBaseline", "routeBaseline"):
            if abs(updated[label] - src[label]) > 0.00001:
                raise ValueError(f"{key} {side}: {slot} {label} needs all candidates")

        def identity(row):
            return (row["main"], row["off"]) if slot == "main" else row["id"]

        rows = {identity(r): r for r in src["items"]}
        rows.update({identity(r): r for r in updated["items"]})
        dest["items"] = sorted(rows.values(), key=lambda row: -row["score"])
        touched[slot] = ids
    # Repeat all pairs of finalists on the new engine, including a forced Prism
    # comparison when it falls below the short list.
    block = candidate["slots"]["trinket"]
    ranked = [r["id"] for r in block["items"]]
    fixed = block["pairedItem"]
    finalists = list(dict.fromkeys([*ranked[:4], *[i for i in ranked if sim.seen(i)][:3], fixed, 278304]))
    candidate["jewelry"]["trinket"] = []
    for partner in finalists:
        if partner == fixed:
            continue
        choices = [i for i in finalists if sim.can_pair("trinket", i, partner)]
        if not choices:
            continue
        alt = deepcopy(gear)
        alt["items"][13] = {"id": partner}
        samples = sim.trials(p, side, rotation, alt, [("trinket", i) for i in [0, *choices]], False)
        result = sim.block(samples, "trinket", choices)
        result["pairedItem"] = partner
        candidate["jewelry"]["trinket"].append(result)
    old.validate(sim.db, key, sim.profiles[key], side, candidate)
    return dict(
        record=candidate,
        updated=touched,
        partners=finalists,
        affected=sorted(AFFECTED),
        calibration=sim.priority.ITERATIONS,
    )


def run(stage, keys):
    archive = setup()
    for key in keys or sorted(archive):
        for side in "ah":
            record = archive[key]["sides"][side]
            p, rotation, gear, slots = sim.prepare(key, side)
            sim.profile = p
            if gear != record["gear"]:
                raise ValueError(f"{key} {side}: changed reference")
            target = WORK / stage / (key + side + ".json")
            result = globals()[stage](key, side, p, rotation, gear, record)
            result.update(
                revision=REVISION,
                previous=old.REVISION,
                key=key,
                side=side,
                iterations=sim.N,
                source=old.digest_file(old.ARCHIVE),
            )
            sim.route.save(target, result)
            print(time.strftime("%H:%M:%S"), stage, key, side, result.get("review", ""), flush=True)


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("stage", choices=("build", "control", "targeted"))
    cli.add_argument("keys", nargs="*")
    args = cli.parse_args()
    if args.stage == "build":
        sim.ENGINE = ENGINE
        sim.WORK = WORK
        sim.build()
        sim.pack.build_native(ENGINE, WORK / "pack.json", WORK / "raid.exe", "./cmd/wowsimcli")
    else:
        run(args.stage, args.keys)
