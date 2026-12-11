"""Verify practical DPS equivalence on the exact equipped non-Warrior phase-one outfit."""

from argparse import ArgumentParser
from copy import deepcopy
from itertools import combinations
from math import comb, fsum, isclose, isfinite, sqrt
from statistics import NormalDist, fmean
import sys

import raid_dps_equiv_warrior as equiv
import raid_dps_neutral_caster as caster
import raid_dps_neutral_nonwar as neutral
import raid_dps_neutral_retribution as retribution
import ladders

focus, joint, tier, batch = neutral.focus, neutral.joint, neutral.tier, neutral.batch
WORK = batch.BUILD / "cache/raid-dps-equiv-nonwar-20261211"
EXPORT = batch.BUILD / "corrections/raid_dps_equiv_nonwar.json"
LOOKS = [*neutral.LOOKS, (64000, 202612133)]
BOOTS = {278919, 278930}
CURRENT = batch.BUILD / "cache/raid-proc-logs-20261211/wowsimcli.exe"
CURRENT_REVISION = "9546fde2d6df096cffea0d916c8b8ee0200f15bc"
CURRENT_SHA256 = "97abb0ba8f8fae1e0143288ff92888a48f4c32b3f9821dbba0ddbadd2f9fab38"


def snapshot(parent, db, native_db):
    sys.path.insert(0, str(batch.BUILD / "tests"))
    from test_addon import Game

    game = Game(saved="EasyBISDB={altCount=6}")
    ns = game.ns
    ns.SetPhase(ns, 1)
    ns.SetPvPRewards(ns, "pve", False)
    ns.SetAlternatives(ns, 6)
    suffixes = {r["id"] for r in native_db["randomSuffixes"]}
    effects = focus.enchant_lookup(native_db["enchants"])
    profiles = {}
    for name in sorted(parent["profiles"]):
        cls, idx, side = name.split("-")
        if (
            cls == "WARRIOR"
            or name.startswith("HUNTER-3-")
            or parent["profiles"][name]["role"] != "dps"
        ):
            continue
        ns.SetSide(ns, side)
        grid = ns.Ladders.For(cls, int(idx), "pve")
        enchants = {}
        for ench in ns.Enchants.For(cls, int(idx), 1).values():
            if ench.ids[1]:
                [effect] = effects[ench.ids[1]]
                enchants[ench.key] = effect
        picks = [focus.assigned(i, grid) for i in range(17)]
        gear = [
            focus.item_piece(v, i, db, enchants, suffixes) for i, v in enumerate(picks)
        ]
        slots = {}
        for i, pick in enumerate(picks):
            if not (pick and pick.raidEstimate):
                continue
            box = grid[focus.SLOTS[i]]
            donors = focus.unique_picks([*box.best.values(), *box.alts.values()])
            slots[str(i)] = [
                focus.item_piece(v, i, db, enchants, suffixes) for v in donors
            ]
        profiles[name] = dict(reference=gear, slots=slots)
    plan = dict(
        profiles=profiles,
        revision=parent["revision"],
        parent=parent["signature"],
        ui=batch.digest(batch.BUILD.parent / "Data/Lists.lua"),
        looks=LOOKS,
    )
    plan["signature"] = tier.digest(plan)
    return plan


class Bench(caster.Bench):
    def __init__(self, parent, names, workers):
        super().__init__(parent, names, workers)
        self.pending = {}

    def queue(self, name, gear, look):
        n, seed = look
        request = neutral.challengers.make_request(
            self.parent, name, deepcopy(gear), 0, 0, 0, n, seed
        )
        key = tier.digest(request)
        if key not in self.cache:
            self.pending[key] = (name, request)
        return key

    def point(self, args):
        key, (name, req) = args
        n = req["simOptions"]["iterations"]
        dirs = (
            WORK / "samples",
            caster.WORK / "samples",
            neutral.WORK / "samples",
            neutral.close.WORK / "samples",
            neutral.challengers.WORK / "samples",
            tier.WORK / "live/samples",
            tier.WORK / "live/precision",
        )
        for folder in dirs:
            file = folder / (key + ".json.gz")
            if file.is_file():
                row = batch.read(file)
                break
        else:
            if key in self.lookup:
                return super().point(args)
            row = tier.simulate(req, self.parent, name, WORK)
            folder = dirs[0]
            batch.save(folder / (key + ".json.gz"), row)
        vals = row["samples"]
        if (
            row["requestSha256"] != key
            or n != row["iterations"]
            or len(vals) != n
            or not all(map(isfinite, vals))
            or not isclose(fmean(vals), row["mean"], rel_tol=1e-10)
        ):
            raise ValueError(f"{name}: invalid sample {key}")
        return key, (vals, folder.relative_to(batch.BUILD / "cache").as_posix())

    flush = equiv.Bench.flush


class CurrentBench(Bench):
    def __init__(self, parent, names, workers):
        from collections import Counter

        if batch.digest(CURRENT) != CURRENT_SHA256:
            raise ValueError(
                "Current neutral-combat WoWSims executable differs from the verified build"
            )
        self.parent = {
            **parent,
            "engine": str(CURRENT),
            "engineSha256": CURRENT_SHA256,
        }
        self.cache, self.pending, self.origins = {}, {}, Counter()
        self.workers = workers
        self.folder = WORK / CURRENT_REVISION[:8]
        self.folder.mkdir(exist_ok=True)

    def point(self, args):
        key, (name, req) = args
        path = self.folder / (key + ".json.gz")
        n = req["simOptions"]["iterations"]
        if not path.is_file():
            row = tier.simulate(req, self.parent, name, self.folder)
            row["engine"] = self.parent["engineSha256"]
            batch.save(path, row)
        row = batch.read(path)
        if (
            row["requestSha256"] != key
            or row["engine"] != self.parent["engineSha256"]
            or len(row["samples"]) != n
            or row["iterations"] != n
            or not all(map(isfinite, row["samples"]))
            or not isclose(fmean(row["samples"]), row["mean"], rel_tol=1e-10)
        ):
            raise ValueError(f"{name}: current engine checkpoint mismatch")
        return key, (row["samples"], CURRENT_REVISION)


def valid_gear(gear, db, native, side):
    ids = focus.ids(gear)
    return (
        not joint.gear_problem(gear, db, side)
        and all(i in native for i in ids if i)
        and not any(native[i].get("unique") and ids.count(i) > 1 for i in ids if i)
    )


def classify(name, pos, cfg, db, native, parent, prior):
    ref = cfg["reference"]
    trials = {joint.signature(ref): ref}
    for piece in cfg["slots"][str(pos)]:
        if pos in (10, 11, 12, 13) and piece["id"] == ref[
            equiv.PAIRED_POSITIONS[pos]
        ].get("id"):
            continue
        if pos in (14, 15) and db.gear[piece["id"]]["inv"] == 17 and ref[15]:
            continue
        gear = deepcopy(ref)
        gear[pos] = piece
        if valid_gear(gear, db, native, name[-1]):
            trials[joint.signature(gear)] = gear
    # Other orders/thresholds are challengers; never label a two-slot substitution as equivalent.
    context = {}
    if name.startswith(("WARLOCK-2-", "WARLOCK-3-")) and pos in (10, 11):
        pieces = cfg["slots"][str(pos)]
        for a, b in combinations(pieces, 2):
            for first, second in [(a, b), (b, a)]:
                alt = deepcopy(ref)
                alt[10:12] = [first, second]
                k = joint.signature(alt)
                if valid_gear(alt, db, native, name[-1]) and k not in trials:
                    context[k] = alt
    if name.startswith(("HUNTER-2-", "HUNTER-4-")) and pos == 9:
        for row in prior["cohorts"]:
            if row["profile"] == name and not any(
                (row["mob"], row["area"], row["water"], row["replacements"])
            ):
                for donor in row["gear"].values():
                    alt = joint.transplant(ref, donor, tier.POSITIONS)
                    k = joint.signature(alt)
                    if valid_gear(alt, db, native, name[-1]) and k not in trials:
                        context[k] = alt
    all_items = {
        p["id"] for gear in [*trials.values(), *context.values()] for p in gear if p
    }
    limits = joint.review.audit_issues(
        tier.issue_index(parent, native, all_items), native
    )
    return trials, context, limits


def paired(ref, candidate, requests, bench, critical):
    """The native simulation seeds iteration i with seed+i. Count each seed once."""
    seeds = sorted(requests[ref].keys() & requests[candidate].keys())
    differences, intervals = [], []
    end = -1
    for seed in seeds:
        a = bench.cache[requests[ref][seed]]
        b = bench.cache[requests[candidate][seed]]
        if len(a) != len(b):
            raise ValueError("Mismatched paired sample lengths")
        offset = min(len(a), max(0, end - seed))
        if offset < len(a):
            differences.extend(b[i] - a[i] for i in range(offset, len(a)))
            intervals.append([seed + offset, seed + len(a)])
        end = max(end, seed + len(a))
    n = len(differences)
    if n < 2:
        raise ValueError(
            "A paired interval needs at least two distinct common iteration seeds"
        )
    mean = fmean(differences)
    half_width = critical * sqrt(
        fsum((value - mean) ** 2 for value in differences) / (n * (n - 1))
    )
    return dict(
        delta=mean,
        lower=mean - half_width,
        upper=mean + half_width,
        n=n,
        seedIntervals=intervals,
    )


def assess(ref, singles, trials, requests, bench, critical):
    results = {k: paired(ref, k, requests, bench, critical) for k in trials if k != ref}
    better = [k for k, ci in results.items() if ci["lower"] > 1]
    members = {k for k, ci in results.items() if equiv.equivalence(ci)}
    unclear = {k for k, ci in results.items() if k not in members and ci["upper"] >= -1}
    need = {k for k in (members | unclear) if k in singles}
    out = dict(
        comparisons=results, pairwise=[], members=sorted(members & singles.keys())
    )
    if better:
        return dict(**out, state="superiorOutfit", superior=better), set()
    if not need:
        return dict(**out, state="separated"), set()
    for a, b in combinations(sorted(members), 2):
        diff = paired(a, b, requests, bench, critical)
        out["pairwise"].append(dict(a=a, b=b, **diff))
        if not equiv.equivalence(diff):
            unclear.update((a, b))
    omitted = []
    if members & singles.keys():
        for rival in sorted(unclear - members):
            if results[rival]["upper"] >= 0:
                continue
            checks = {k: paired(k, rival, requests, bench, critical) for k in members}
            if all(ci["upper"] < 0 for ci in checks.values()):
                omitted.append(
                    dict(
                        rival=rival,
                        against=checks,
                        status="inferiorEquivalenceUnresolved",
                    )
                )
                unclear.remove(rival)
    if omitted:
        out["unclassifiedInferior"] = omitted
    if unclear:
        return dict(**out, state="undecided"), {ref, *unclear}
    return dict(**out, state="equivalent"), set()


def measure(report, groups, parent, workers, current=False, label=None, bench=None):
    bench_type = CurrentBench if current else Bench
    if bench is None:
        bench = bench_type(parent, {k[0] for k in groups}, workers)
    tasks = {}
    for k, (gear, singles, trials, info) in groups.items():
        tasks[k] = [set(trials), {t: {} for t in trials}]
    for look, _ in enumerate(LOOKS):
        active = {k for k, (subset, _) in tasks.items() if subset}
        if not active:
            break
        for k in active:
            name, _ = k
            subset, requests = tasks[k]
            trials = groups[k][2]
            for t in subset:
                for block in LOOKS[: look + 1]:
                    if block[1] not in requests[t]:
                        requests[t][block[1]] = bench.queue(name, trials[t], block)
        print(
            "Look",
            look + 1,
            "groups",
            len(active),
            "requests",
            len(bench.pending),
            flush=True,
        )
        bench.flush()
        for k in sorted(active):
            ref, singles, trials, info = groups[k]
            requests = tasks[k][1]
            result, tasks[k][0] = assess(
                joint.signature(ref), singles, trials, requests, bench, info["critical"]
            )
            info.update(result, requests=requests)
        batch.save(
            WORK / (f"progress-{label}.json" if label else "progress.json"), report
        )
    for (name, pos), (ref, singles, trials, info) in groups.items():
        if info["state"] != "equivalent":
            continue
        if info["hunterBoot"]:
            info["state"] = "structuralTiePendingRivalModel"
            continue
        primary = ref[pos]
        alternatives = []
        for k in sorted(info["members"]):
            alt = singles[k][pos]
            ci = info["comparisons"][k]
            alternatives.append(
                dict(
                    id=alt["id"],
                    suffix=alt.get("randomSuffix", 0),
                    **{field: ci[field] for field in ("delta", "lower", "upper", "n")},
                )
            )
        row = dict(
            profile=name,
            reference=focus.ids(ref),
            referenceSuffixes=[p.get("randomSuffix", 0) for p in ref],
            position=pos,
            primary=primary["id"],
            primarySuffix=primary.get("randomSuffix", 0),
            alternatives=alternatives,
        )
        if pos in equiv.PAIRED_POSITIONS:
            companion = ref[equiv.PAIRED_POSITIONS[pos]]
            row.update(
                companion=companion.get("id", 0),
                companionSuffix=companion.get("randomSuffix", 0),
            )
        report["equivalences"].append(row)
    report["origins"] = dict(bench.origins)
    if current:
        report["engine"] = bench.parent["engineSha256"]
        report["engineRevision"] = CURRENT_REVISION
    batch.save(WORK / f"{label}.json" if label else EXPORT, report)
    print("Final equivalences", len(report["equivalences"]), flush=True)


class HammerBench(CurrentBench):
    def __init__(self, parent, workers, rate):
        super().__init__(parent, [], workers)
        if batch.digest(retribution.CLI) != retribution.ENGINE:
            raise ValueError("Invalid hammer sensitivity executable")
        self.rate = rate
        self.parent = {
            **parent,
            "engine": str(retribution.CLI),
            "engineSha256": retribution.ENGINE,
        }
        self.folder = WORK / "hammer"
        self.folder.mkdir(exist_ok=True)

    def queue(self, name, gear, look):
        n, seed = look
        raw = focus.make_request(self.parent, name, gear, ("generic", 0), n, seed)
        req = retribution.models.native_request(
            raw, self.parent, name, retribution.VERSION, retribution.RATES[self.rate]
        )
        key = tier.digest(req)
        if key not in self.cache:
            self.pending[key] = (name, req)
        return key

    def point(self, args):
        key, (name, req) = args
        old = (
            retribution.WORK / retribution.ENGINE[:12] / "samples" / (key + ".json.gz")
        )
        if not old.is_file():
            return super().point(args)
        row = batch.read(old)
        vals = row["samples"]
        if (
            row["requestSha256"] != key
            or len(vals) != req["simOptions"]["iterations"]
            or not all(map(isfinite, vals))
            or not isclose(fmean(vals), row["mean"])
            or row["actions"].get("1307940", 0) <= 0
        ):
            raise ValueError("Archived hammer sample is inconsistent or inactive")
        return key, (vals, "hammer-archive")


def hammer_proof(plan, parent, workers):
    name = "PALADIN-3-h"
    cfg = plan["profiles"][name]
    ref = cfg["reference"]
    prior = batch.read(retribution.EXPORT)
    report = dict(
        revision=retribution.VERSION,
        engine=retribution.ENGINE,
        plan=plan["signature"],
        archive=tier.digest(prior),
        profiles={},
        equivalences=[],
    )
    trials = {}
    for item in cfg["slots"]["9"]:
        g = deepcopy(ref)
        g[9] = item
        trials[joint.signature(g)] = g
    for rate in retribution.RATES:
        check = next(
            c
            for c in prior["profiles"][name]["checks"]
            if c["slot"] == "tier" and c["rate"] == rate
        )
        if check["reference"] != focus.ids(ref):
            raise ValueError("Paladin clothes changed")
        if any(focus.ids(g) != check["gears"].get(k) for k, g in trials.items()):
            raise ValueError(
                "Expected all seven actual boot substitutions in the independent campaign"
            )
        merged = {**report, "profiles": {}, "equivalences": []}
        info = dict(
            hunterBoot=False,
            critical=NormalDist().inv_cdf(
                1
                - 0.05
                / (2 * len(LOOKS) * len(retribution.RATES) * comb(len(trials), 2))
            ),
        )
        merged["profiles"][name] = {"9": info}
        measure(
            merged,
            {(name, 9): (ref, trials, trials, info)},
            parent,
            workers,
            label=f"hammer-{rate}",
            bench=HammerBench(parent, workers, rate),
        )
        winner = check["gears"][check["result"]["winner"]]
        info["jointBest"] = {
            str(i): item for i, item in enumerate(winner) if focus.ids(ref)[i] != item
        }
        report["profiles"][str(rate)] = info
    batch.save(WORK / "hammer.json", report)


def compare_engine_samples(plan, parent, workers):
    """Recheck each displayed caster substitution with the current official CLI and the archival seed."""
    previous = Bench(parent, set(plan["profiles"]), workers)
    latest = CurrentBench(parent, [], workers)
    records = []
    for name in sorted(plan["profiles"]):
        if not (name.startswith(("WARLOCK-2-", "WARLOCK-3-")) or name == "PRIEST-3-a"):
            continue
        cfg = plan["profiles"][name]
        pos = 4 if name.startswith("PRIEST") else 10
        ref = cfg["reference"]
        for piece in cfg["slots"][str(pos)]:
            if pos == 10 and piece["id"] == ref[11]["id"]:
                continue
            gear = deepcopy(ref)
            gear[pos] = piece
            a = previous.queue(name, gear, LOOKS[0])
            b = latest.queue(name, gear, LOOKS[0])
            if a != b:
                raise ValueError("Engines did not receive the exact same request")
            records.append(
                dict(profile=name, gear=focus.ids(gear), item=piece["id"], request=a)
            )
    previous.flush()
    latest.flush()
    for row in records:
        key = row["request"]
        a, b = previous.cache[key], latest.cache[key]
        row.update(
            identical=a == b,
            n=len(a),
            maximumChange=max(abs(x - y) for x, y in zip(a, b)),
            oldSamples=tier.digest(a),
            currentSamples=tier.digest(b),
        )
    batch.save(
        WORK / "caster-engine-comparison.json",
        dict(
            old=parent["engineSha256"],
            current=latest.parent["engineSha256"],
            revision=CURRENT_REVISION,
            records=records,
        ),
    )
    print(
        "Current/previous exact samples",
        sum(r["identical"] for r in records),
        "/",
        len(records),
        flush=True,
    )


def nearby(plan, parent, workers):
    """Include the next ten slots from the complete generator and every tied boundary item."""
    db = tier.fdb.load(batch.BUILD / "cache/ForeverDB")
    native = {x["id"]: x for x in batch.read(focus.update.ENGINE / "db.json")["items"]}
    initial = neutral.close.source_plan(focus.WORK)
    prior = batch.read(caster.EXPORT)
    bench = CurrentBench(parent, [], workers)
    families = {}
    report = {
        "profiles": {},
        "engine": bench.parent["engineSha256"],
        "revision": CURRENT_REVISION,
        "plan": plan["signature"],
    }
    for name, cfg in plan["profiles"].items():
        if not (name.startswith(("WARLOCK-2-", "WARLOCK-3-")) or name == "PRIEST-3-a"):
            continue
        cls, spec, side = name.split("-")
        pos = 4 if cls == "PRIEST" else 10
        ref = cfg["reference"]
        rows = ladders.full_ladder(db, cls, int(spec), "pve", focus.SLOTS[pos])
        filt = (side, False, False, 1, False, None)
        companion = ref[11]["id"] if pos == 10 else None
        ordered = ladders.visible(rows, filt, companion) or ladders.visible(rows, filt)
        by_item = {}
        for e in ordered:
            if not e.can_be_best:
                continue
            coords = (e.shown(side), e.suffix or 0)
            by_item.setdefault(coords, e.score)
        rows = list(by_item.items())
        boundary = rows[min(len(rows), 16) - 1][1]
        pool = {k: v for k, v in rows if v >= boundary}
        trials = {}
        for i, suffix in pool:
            if i == companion:
                continue
            gear = deepcopy(ref)
            gear[pos] = {
                "id": i,
                **({"randomSuffix": suffix} if suffix else {}),
                **({"enchant": ref[pos]["enchant"]} if "enchant" in ref[pos] else {}),
            }
            if valid_gear(gear, db, native, side):
                trials[joint.signature(gear)] = gear
        if pos == 4:
            archive = neutral.close.source_plan(tier.WORK / "live")["profiles"][name]
            for donor in archive["trials"].values():
                gear = joint.transplant(ref, donor, tier.POSITIONS)
                if valid_gear(gear, db, native, side):
                    trials[joint.signature(gear)] = gear
        limits = joint.review.audit_issues(
            tier.issue_index(
                parent, native, {x["id"] for g in trials.values() for x in g if x}
            ),
            native,
        )
        if set(limits) != {str(caster.BOOK)}:
            raise ValueError(
                f"{name}: new guard needed for additional challengers: {limits}"
            )
        proof = caster.book_proof(parent, native, initial, name)
        # Split alpha=.05 between the ordered ring/tier family and this independent extension.
        critical = NormalDist().inv_cdf(
            1 - 0.025 / (2 * len(LOOKS) * comb(len(trials), 2))
        )
        info = report["profiles"][name] = dict(
            threshold=boundary,
            reviewed=len(trials),
            book=proof,
            critical=critical,
            sourceTier=tier.digest(prior),
            gears={k: focus.ids(g) for k, g in trials.items()},
        )
        ref_key = joint.signature(ref)
        finalist_id = 14136 if pos == 4 else 20682
        finalist = next(
            k
            for k, g in trials.items()
            if g[pos]["id"] == finalist_id
            and g[:pos] + g[pos + 1 :] == ref[:pos] + ref[pos + 1 :]
        )
        families[name] = (
            trials,
            {k: {} for k in trials},
            set(trials),
            [ref_key, finalist],
            info,
        )
    for look, block in enumerate(LOOKS):
        any_active = False
        for n, (trials, requests, todo, picks, _) in families.items():
            if not todo:
                continue
            any_active = True
            for k in todo:
                requests[k][block[1]] = bench.queue(n, trials[k], block)
        if not any_active:
            break
        print(
            "Current outside-six look",
            look + 1,
            "requests",
            len(bench.pending),
            flush=True,
        )
        bench.flush()
        for n, (trials, requests, todo, picks, info) in families.items():
            if not todo:
                continue
            critical = info["critical"]
            contrasts = {
                a: {
                    b: paired(a, b, requests, bench, critical) for b in trials if b != a
                }
                for a in picks
            }
            info.update(
                requests=requests,
                contrasts=contrasts,
                reference=picks[0],
                alternative=picks[1],
            )
            # The retained co-BiS pair must be close, and every other candidate either inferior
            # to both, or itself equivalent to both. A superior joint configuration stops the claim.
            if any(ci["lower"] > 1 for ci in contrasts[picks[0]].values()):
                todo.clear()
                continue
            keep = {
                b
                for a, items in contrasts.items()
                for b, ci in items.items()
                if ci["upper"] >= 0 and not equiv.equivalence(ci)
            }
            if picks[1] in keep and contrasts[picks[0]][picks[1]]["upper"] < -1:
                keep.remove(picks[1])
            todo.intersection_update(keep | set(picks) if keep else set())
        batch.save(WORK / "neighbors-progress.json", report)
    batch.save(WORK / "neighbors.json", report)


def run(workers, snapshot_only=False, current=False, fixed=False):
    parent = tier.read_parent()
    native_db = batch.read(focus.update.ENGINE / "db.json")
    native = {i["id"]: i for i in native_db["items"]}
    db = tier.fdb.load(batch.BUILD / "cache/ForeverDB")
    path = WORK / "plan.json.gz"
    if path.exists():
        plan = neutral.close.source_plan(WORK)
        if plan["parent"] != parent["signature"]:
            raise ValueError("Frozen snapshot uses a different engine or parent")
    else:
        plan = snapshot(parent, db, native_db)
        batch.save(path, plan)
    (WORK / "samples").mkdir(exist_ok=True)
    prior = batch.read(neutral.challengers.WORK / "requests.json.gz")
    groups = {}
    report = dict(
        revision=parent["revision"],
        plan=plan["signature"],
        engine=parent["engineSha256"],
        alpha=0.05,
        margin=1,
        looks=LOOKS,
        profiles={},
        equivalences=[],
    )
    initial = neutral.close.source_plan(focus.WORK)
    for name, cfg in plan["profiles"].items():
        slots = report["profiles"][name] = {}
        for pos in map(int, cfg["slots"]):
            trials, context, limits = classify(
                name, pos, cfg, db, native, parent, prior
            )
            info = slots[str(pos)] = dict(
                primary=cfg["reference"][pos]["id"],
                limits=limits,
                candidates=[g[pos] for g in trials.values()],
            )
            if (
                str(caster.BOOK) in limits
                and name.rsplit("-", 1)[0] in caster.BOOK_PROFILES
            ):
                info["book"] = caster.book_proof(parent, native, initial, name)
                limits = {k: v for k, v in limits.items() if int(k) != caster.BOOK}
            hunter_boot = (
                name.startswith(("HUNTER-2-", "HUNTER-4-"))
                and pos == 9
                and set(limits) == {"278304"}
            )
            if (limits and not hunter_boot) or pos in (14, 15):
                info["state"] = (
                    "unmodelled" if limits else "weaponPairRequiresJointComparison"
                )
                continue
            all_trials = {**trials, **context}
            if len(all_trials) < 2:
                info["state"] = "noChallenger"
                continue
            critical = NormalDist().inv_cdf(
                1 - 0.05 / (2 * len(LOOKS) * comb(len(all_trials), 2))
            )
            info.update(
                state="pending",
                critical=critical,
                hunterBoot=hunter_boot,
                contexts={k: focus.ids(v) for k, v in context.items()},
            )
            groups[name, pos] = (cfg["reference"], trials, all_trials, info)
    batch.save(WORK / "groups.json", report)
    if snapshot_only:
        return
    if current:
        groups = {k: v for k, v in groups.items() if v[3]["hunterBoot"]}
    label = "current" if current else "archived-screen"
    if fixed:
        groups = {
            k: (ref, singles, singles, info)
            for k, (ref, singles, trials, info) in groups.items()
        }
        label = "current-fixed"
    measure(report, groups, parent, workers, current, label)


def match_hammer(plan, parent):
    name = "PALADIN-3-h"
    original = plan["profiles"][name]["reference"]
    old = {**parent, "engine": str(retribution.CLI)}
    new = {**parent, "engine": str(CURRENT)}
    results = []
    for changed in ({}, {2: 280929, 4: 280928, 9: 14616}, {2: 280929, 4: 280928}):
        gear = deepcopy(original)
        for i, k in changed.items():
            gear[i]["id"] = k
        req = focus.make_request(parent, name, gear, ("generic", 0), *LOOKS[0])
        a = retribution.models.native_request(
            req, parent, name, retribution.VERSION, "observed"
        )
        b = retribution.models.native_request(
            req, parent, name, retribution.VERSION, "tooltip"
        )
        x = tier.simulate(a, old, name, WORK)
        y = tier.simulate(b, new, name, WORK)
        results.append(
            dict(
                gear=focus.ids(gear),
                oldRequest=tier.digest(a),
                newRequest=tier.digest(b),
                old=tier.digest(x["samples"]),
                new=tier.digest(y["samples"]),
                a=x["mean"],
                b=y["mean"],
                newProc=y["actions"].get("1307940"),
                oldProc=x["actions"].get("1307940"),
                n=LOOKS[0][0],
            )
        )
    batch.save(
        WORK / "hammer-matching.json",
        dict(records=results, old=retribution.ENGINE, new=batch.digest(CURRENT)),
    )


def complete(workers):
    import raid_dps_equiv_nonwar_guards as guards
    import raid_dps_equiv_nonwar_finalists as finalists
    import raid_dps_equiv_nonwar_rings as rings
    import raid_dps_equiv_nonwar_report as report

    run(workers, snapshot_only=True)
    plan = neutral.close.source_plan(WORK)
    parent = tier.read_parent()
    db = tier.fdb.load(batch.BUILD / "cache/ForeverDB")
    native = {x["id"]: x for x in batch.read(focus.update.ENGINE / "db.json")["items"]}
    run(workers, current=True)
    run(workers, current=True, fixed=True)
    compare_engine_samples(plan, parent, workers)
    nearby(plan, parent, workers)
    hammer_proof(plan, parent, workers)
    match_hammer(plan, parent)
    guards.paladin(plan, parent, db, native, workers)
    guards.extra_boot(parent, min(3, workers))
    rings.run(workers)
    guards.warlocks(plan, parent, db, native, workers)
    finalists.run("warlock", workers)
    guards.priest(plan, parent, db, native, workers)
    guards.priest(plan, parent, db, native, workers, True)
    finalists.run("priest", workers)
    report.main()


if __name__ == "__main__":
    cli = ArgumentParser(description=__doc__)
    cli.add_argument("--workers", type=int, default=8, choices=range(1, 17))
    cli.add_argument("--snapshot", action="store_true")
    cli.add_argument(
        "--report",
        action="store_true",
        help="Rebuild the portable report from completed local comparisons",
    )
    cli.add_argument("--current", action="store_true")
    cli.add_argument(
        "--fixed",
        action="store_true",
        help="Compare the Hunter boots on the other sixteen fixed items",
    )
    cli.add_argument(
        "--hammer",
        action="store_true",
        help="Verify actual Horde Retribution boots across empirical proc rates",
    )
    cli.add_argument(
        "--engines",
        action="store_true",
        help="Check caster trials against the current official CLI",
    )
    cli.add_argument(
        "--neighbors",
        action="store_true",
        help="Check the next ten full-rank candidates on the latest engine",
    )
    args = cli.parse_args()
    with batch.locked(
        WORK / "neighbors-work"
        if args.neighbors
        else WORK / "engine-verification"
        if args.engines
        else WORK / "hammer-work"
        if args.hammer
        else WORK / "current"
        if args.current
        else WORK
    ):
        if args.hammer:
            hammer_proof(
                neutral.close.source_plan(WORK), tier.read_parent(), args.workers
            )
        elif args.engines:
            compare_engine_samples(
                neutral.close.source_plan(WORK), tier.read_parent(), args.workers
            )
        elif args.neighbors:
            nearby(neutral.close.source_plan(WORK), tier.read_parent(), args.workers)
        elif args.report:
            import raid_dps_equiv_nonwar_report as report

            report.main()
        elif not (args.current or args.snapshot or args.fixed):
            complete(args.workers)
        else:
            run(args.workers, args.snapshot, args.current, args.fixed)
