"""Verify ±1 DPS practical equivalence on exact single-slot changes to the installed Warrior outfits."""

from argparse import ArgumentParser
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from copy import deepcopy
from functools import cache
from itertools import combinations
from math import comb, isclose, isfinite, sqrt
from statistics import NormalDist, fmean
import sys

import raid_dps_neutral_warrior as warrior

focus, joint, tier = warrior.focus, warrior.joint, warrior.tier
WORK = focus.batch.BUILD / "cache/raid-dps-equiv-warrior-20261211"
EXPORT = focus.batch.BUILD / "corrections/raid_dps_equiv_warrior.json"
LOOKS = [*joint.LOOKS, (40000, 202612131), (80000, 202612132)]
RANGED_EXTRA = (12000, 202612117)
FINAL_BLOCKS = [(25000, 550000000 + 65537 * i) for i in range(16)]
FURY_ALLIANCE_BLOCKS = [(25000, 730000000 + 65537 * i) for i in range(42)]
FURY_FINALISTS = {278303, 279497, 278616}
FURY_FINAL_ALPHA = 0.005
MARGIN = 1.0
ALPHA = 0.05
FRONTIER_ALPHA = 0.01
FRONTIER_LOOK = (20000, 690000000)
PAIRED_POSITIONS = {10: 11, 11: 10, 12: 13, 13: 12, 14: 15, 15: 14}


def make_plan(parent, native_db, db):
    sys.path.insert(0, str(focus.batch.BUILD / "tests"))
    from test_addon import Game

    game = Game(saved="EasyBISDB={altCount=6}")
    game.ns.SetPhase(game.ns, 1)
    game.ns.SetPvPRewards(game.ns, "pve", False)
    live = focus.batch.read(warrior.EXPORT)
    past = warrior.close.source_plan(warrior.WORK)
    tier_source = warrior.close.source_plan(joint.TIER)
    native = {i["id"]: i for i in native_db["items"]}
    suffixes = {s["id"] for s in native_db["randomSuffixes"]}
    enchant_map = focus.enchant_lookup(native_db["enchants"])
    profiles = {}
    for outfit in live["outfits"]:
        name = outfit["profile"]
        cls, idx, side = name.split("-")
        game.ns.SetSide(game.ns, side)
        grid = game.ns.Ladders.For(cls, int(idx), "pve")
        enchants = {}
        for ench in game.ns.Enchants.For(cls, int(idx), 1).values():
            if ench.ids[1]:
                values = enchant_map.get(ench.ids[1], ())
                if len(values) != 1:
                    raise ValueError(f"{name}: ambiguous enchant {ench.ids[1]}")
                enchants[ench.key] = next(iter(values))

        def part(v, pos):
            return focus.item_piece(v, pos, db, enchants, suffixes)

        ref = [part(focus.assigned(i, grid), i) for i in range(17)]
        if (
            ref != live["profiles"][name]["passes"][-1]["gear"]
            or focus.ids(ref) != outfit["winner"]
        ):
            raise ValueError(
                f"{name}: measured outfit no longer matches the installed one"
            )
        slots = {}
        for pos, slot in enumerate(focus.SLOTS):
            if not ref[pos]:
                continue
            box = grid[slot]
            picks = focus.unique_picks([*box.best.values(), *box.alts.values()])
            choices = [part(v, pos) for v in picks]
            if pos in warrior.TIER_POS:
                # The set challenger can be absent from the six ordinary alternatives.
                ts = tier_source["profiles"][name]
                choices.extend(
                    tier.equip(ref, {pos: v})[pos] for v in tier.menu_for(ts, pos)
                )
            key = "weapons" if slot in ("main", "off") else slot
            old = past["profiles"][name]["slots"].get(key)
            if old:
                # Keep the actual faction's prior higher-ranked alternatives. Each test changes only pos.
                indices = (
                    range(len(old["positions"]))
                    if slot in ("finger", "trinket")
                    else [old["positions"].index(pos)]
                )
                choices.extend(value[i] for value in old["choices"] for i in indices)
            trials = {}
            for value in [ref[pos], *choices]:
                if not value or value == ref[pos] and trials:
                    continue
                if pos in (10, 11, 12, 13) and value.get("id") == ref[
                    PAIRED_POSITIONS[pos]
                ].get("id"):
                    continue
                trial = deepcopy(ref)
                trial[pos] = deepcopy(value)
                if warrior.gear_problem(trial, db, side) or any(
                    native.get(i, {}).get("unique") and focus.ids(trial).count(i) > 1
                    for i in focus.ids(trial)
                    if i
                ):
                    continue
                trials[joint.signature(trial)] = trial
            issues = joint.review.audit_issues(
                tier.issue_index(
                    parent,
                    native,
                    {p["id"] for gear in trials.values() for p in gear if p},
                ),
                native,
            )
            block = {
                k: v
                for gear in trials.values()
                for k, v in warrior.limits(gear, issues, native).items()
            }
            slots[str(pos)] = dict(slot=slot, trials=trials, limits=block)
        profiles[name] = dict(reference=ref, slots=slots)
    plan = dict(
        revision=parent["revision"],
        source=live["plan"],
        neutralProof=tier.digest(live),
        uiFile=focus.batch.digest(focus.batch.BUILD.parent / "Data/Lists.lua"),
        profiles=profiles,
        looks=LOOKS,
        rangeVerification=RANGED_EXTRA,
        alpha=ALPHA,
        margin=MARGIN,
    )
    plan["signature"] = tier.digest(plan)
    return plan


class Bench(warrior.Bench):
    def __init__(self, parent, workers):
        super().__init__(parent, workers)
        self.pending = {}

    def queue(self, name, gear, look):
        n, seed = look
        req = joint.challengers.make_request(self.parent, name, gear, 0, 0, 0, n, seed)
        key = tier.digest(req)
        if key not in self.cache:
            self.pending[key] = (name, req)
        return key

    def point(self, args):
        key, (name, req) = args
        directory = WORK / "samples"
        file = directory / (key + ".json.gz")
        older = (
            warrior.WORK / "samples",
            joint.WORK / "samples",
            joint.TIER / "samples",
            joint.TIER / "precision",
            joint.challengers.WORK / "samples",
        )
        if key in self.lookup or any((d / file.name).is_file() for d in older):
            return super().point(args)
        if not file.exists():
            focus.batch.save(
                file, tier.simulate(req, self.parent, name, WORK, warrior_rotation=True)
            )
        row = focus.batch.read(file)
        n = req["simOptions"]["iterations"]
        if (
            row["requestSha256"] != key
            or len(row["samples"]) != n
            or row["iterations"] != n
            or not all(isfinite(v) for v in row["samples"])
            or not isclose(fmean(row["samples"]), row["mean"], rel_tol=1e-10)
            or row["actions"].get(
                str(tier.warrior.SIGNATURE_SPELL[name.rsplit("-", 1)[0]]), 0
            )
            <= 0
        ):
            raise ValueError("Invalid Warrior measurement")
        return key, (row["samples"], "equivalence")

    def flush(self):
        with ThreadPoolExecutor(max_workers=self.workers) as pool:
            for key, (samples, source) in pool.map(self.point, self.pending.items()):
                self.cache[key] = samples
                self.origins[source] += 1
        self.pending.clear()


def comparison(reference, candidate, requests, bench, critical):
    shared = requests[reference].keys() & requests[candidate].keys()
    # WoWSims sim/core/sim.go reseedRands uses RandomSeed + iteration. Different
    # request hashes can therefore share part of their random sequence.
    a, b, ranges = [], [], []
    end = 0
    for seed in sorted(shared):
        x, y = (
            bench.cache[requests[candidate][seed]],
            bench.cache[requests[reference][seed]],
        )
        if len(x) != len(y):
            raise ValueError("Mismatched paired seed blocks")
        start = max(end, seed)
        stop = seed + len(x)
        if start < stop:
            a.extend(x[start - seed :])
            b.extend(y[start - seed :])
            ranges.append([start, stop])
            end = stop
    diff = joint.review.paired(a, b, critical)
    return dict(
        delta=diff["delta"],
        lower=diff["lower"],
        upper=diff["delta"] + critical * diff["pairedSE"],
        n=len(a),
        seeds=sorted(shared),
        seedRanges=ranges,
    )


def equivalence(v):
    return v["lower"] > -MARGIN and v["upper"] < MARGIN


def previous_confirmations(name, ids, suffixes):
    source = focus.batch.read(warrior.EXPORT)
    inherited = [
        row
        for row in source["outfits"]
        if row["profile"] == name
        and row["winner"] == ids
        and row.get("winnerSuffixes", [0] * len(ids)) == suffixes
    ]
    if len(inherited) != 1:
        raise ValueError(f"{name}: no unique prior proof for this exact reference")
    return set(inherited[0]["positions"])


def confirm_interval(first, fresh, critical):
    """Equal-weight inverse-normal combination; the second sample size can depend on the first result."""
    earlier = (first["upper"] - first["delta"]) / critical
    later = (fresh["upper"] - fresh["delta"]) / critical
    if (
        min(earlier, later) <= 0
        or first["seedRanges"][-1][1] > fresh["seedRanges"][0][0]
    ):
        raise ValueError("Two variable, independently seeded batches are required")
    total = first["n"] + fresh["n"]
    precision = 1 / earlier + 1 / later
    delta = (first["delta"] / earlier + fresh["delta"] / later) / precision
    half = critical * sqrt(2) / precision
    return dict(
        delta=delta,
        lower=delta - half,
        upper=delta + half,
        n=total,
        pooledDelta=(first["delta"] * first["n"] + fresh["delta"] * fresh["n"]) / total,
        stages=[first, fresh],
        seedRanges=first["seedRanges"] + fresh["seedRanges"],
    )


def confirm_fury_alliance(report, group, bench, frontier):
    """Establish the maximum separately from practical equivalence to the displayed belt."""
    _, requests, trials, ref, core_critical, data = group
    name = "WARRIOR-2-a"
    finalists = [k for k, gear in trials.items() if gear[7]["id"] in FURY_FINALISTS]
    if len(finalists) != 3 or ref not in finalists:
        raise ValueError("Alliance Fury belt finalists are different")
    for k in finalists:
        for block in FURY_ALLIANCE_BLOCKS:
            requests[k][block[1]] = bench.queue(name, trials[k], block)
    bench.flush()
    # Allow for any of the original C(7, 2) pairs to reach this additional fixed look.
    critical = NormalDist().inv_cdf(1 - FURY_FINAL_ALPHA / (2 * comb(len(trials), 2)))
    fresh_seeds = {seed for _, seed in FURY_ALLIANCE_BLOCKS}
    historic = {
        k: {s: h for s, h in requests[k].items() if s not in fresh_seeds}
        for k in finalists
    }
    fresh = {k: {s: requests[k][s] for s in fresh_seeds} for k in finalists}

    @cache
    def confirmation(a, b):
        return confirm_interval(
            comparison(a, b, historic, bench, critical),
            comparison(a, b, fresh, bench, critical),
            critical,
        )

    scores = {k: confirmation(ref, k)["delta"] if k != ref else 0 for k in finalists}
    best = max(finalists, key=scores.get)
    against = {
        k: confirmation(best, k)
        if k in finalists
        else comparison(best, k, requests, bench, core_critical)
        for k in trials
        if k != best
    }
    core_exclusions = {}
    for k, interval in against.items():
        if interval["upper"] < 0:
            core_exclusions[k] = "direct"
        elif (
            best != ref
            and k not in finalists
            and data["comparisons"][k]["upper"] < 0
            and against[ref]["upper"] < 0
        ):
            # Two simultaneous bounds place the rival below the incumbent and the incumbent below the winner.
            core_exclusions[k] = "viaIncumbent"
    outside = frontier["profiles"][name]
    threats = [
        row["piece"]["id"]
        for row in outside.values()
        if row["limits"] or row["against"][best]["upper"] >= 0
    ]
    pairs = [
        dict(a=a, b=b, **confirmation(a, b)) for a, b in combinations(finalists, 2)
    ]
    proof = dict(
        primary=trials[best][7]["id"],
        critical=critical,
        alpha=FURY_FINAL_ALPHA,
        freshBlocks=FURY_ALLIANCE_BLOCKS,
        comparisons=against,
        finalistPairs=pairs,
        coreExclusions=core_exclusions,
        outsideThreats=threats,
        pairedSeeds="Each effective native iteration seed counted once, including partially overlapping old runs.",
        combination="Equal-weight inverse-normal combination of the initial fixed final look and the independent "
        "extension. Each of the two stages contributes half of the squared Z weight even though its size differs.",
    )
    data["winnerVerification"] = proof
    if len(core_exclusions) != len(against) or threats:
        proof["state"] = "unresolved"
        return
    proof["state"] = "winner"
    data["incumbentScreenState"] = data["state"]
    data["state"] = "winnerEstablished"
    if best != ref:
        reference, winner = trials[ref], trials[best]
        report["outfits"].append(
            dict(
                profile=name,
                reference=focus.ids(reference),
                winner=focus.ids(winner),
                referenceSuffixes=[p.get("randomSuffix", 0) for p in reference],
                winnerSuffixes=[p.get("randomSuffix", 0) for p in winner],
                positions=[7],
                provisional=sorted(
                    previous_confirmations(
                        name,
                        focus.ids(reference),
                        [p.get("randomSuffix", 0) for p in reference],
                    )
                    - {7}
                ),
            )
        )
    # This winner is strictly above EVERY contender. A piece within 1 DPS of it is also within 1 DPS
    # of any higher-ranked outsider, even if the outsider's own equivalence is still inconclusive.
    # Require direct equivalence for every pair we actually label together.
    members = [k for k in finalists if k != best and equivalence(against[k])]
    proof["uncertainMembership"] = [
        trials[k][7]["id"]
        for k, v in against.items()
        if not equivalence(v) and v["upper"] >= -MARGIN
    ]
    if not members:
        return
    if not all(equivalence(confirmation(a, b)) for a, b in combinations(members, 2)):
        return
    gear = trials[best]
    report["equivalences"].append(
        dict(
            profile=name,
            position=7,
            primary=gear[7]["id"],
            primarySuffix=0,
            reference=focus.ids(gear),
            referenceSuffixes=[p.get("randomSuffix", 0) for p in gear],
            alternatives=[
                dict(
                    id=trials[k][7]["id"],
                    suffix=0,
                    **{
                        field: against[k][field]
                        for field in ("delta", "lower", "upper", "n")
                    },
                )
                for k in members
            ],
        )
    )
    proof["equivalentMembers"] = [trials[k][7]["id"] for k in members]
    data["state"] = "winnerWithEquivalences"


def remaining_estimates(plan):
    sys.path.insert(0, str(focus.batch.BUILD / "tests"))
    from test_addon import Game

    game = Game(saved="EasyBISDB={altCount=6}")
    game.ns.SetPhase(game.ns, 1)
    remaining = {}
    for name, cfg in plan["profiles"].items():
        cls, spec, side = name.split("-")
        game.ns.SetSide(game.ns, side)
        grid = game.ns.Ladders.For(cls, int(spec), "pve")
        current = [focus.assigned(i, grid) for i in range(17)]
        if [(p.id, p.suffix or 0) if p else (0, 0) for p in current] != list(
            tier.variants(cfg["reference"])
        ):
            raise ValueError(f"{name}: current outfit differs")
        remaining[name] = [i for i, p in enumerate(current) if p and p.raidEstimate]
    return remaining


def assess(ref, trials, requests, bench, critical):
    others = {
        k: comparison(ref, k, requests, bench, critical) for k in trials if k != ref
    }
    champions = [k for k, v in others.items() if v["lower"] > MARGIN]
    if champions:
        return dict(
            state="incumbentOutperformed", superior=champions, comparisons=others
        ), set()
    close = {k for k, v in others.items() if equivalence(v)}
    unclear = {k for k, v in others.items() if k not in close and v["upper"] >= -MARGIN}
    pairwise = []
    for a, b in combinations(sorted(close), 2):
        ci = comparison(a, b, requests, bench, critical)
        pairwise.append(dict(a=a, b=b, **ci))
        if not equivalence(ci):
            unclear.update((a, b))
    state = "unresolved" if unclear else ("equivalent" if close else "separated")
    return dict(
        state=state, comparisons=others, members=sorted(close), pairwise=pairwise
    ), ({ref, *unclear} if unclear else set())


def guarded(ref, trials, requests, bench, critical):
    row, missing = assess(ref, trials, requests, bench, critical)
    if "members" not in row:
        return row, missing
    ci = row["comparisons"]
    row["excluded"] = [k for k, v in ci.items() if v["upper"] < -MARGIN]
    close = sorted(row["members"], key=lambda k: (-ci[k]["delta"], k))
    for size in range(len(close), 0, -1):
        for selected in combinations(close, size):
            pairwise = []
            for a, b in combinations(selected, 2):
                pairwise.append(
                    dict(a=a, b=b, **comparison(a, b, requests, bench, critical))
                )
            if not all(equivalence(v) for v in pairwise):
                continue
            provisional = {}
            for outsider in ci.keys() - set(selected) - set(row["excluded"]):
                against = {
                    k: comparison(k, outsider, requests, bench, critical)
                    for k in (ref, *selected)
                }
                if any(v["upper"] >= 0 for v in against.values()):
                    break
                provisional[outsider] = against
            else:
                # Every outsider whose practical margin is undecided is demonstrably below every member.
                return dict(
                    row,
                    state="equivalent",
                    members=list(selected),
                    pairwise=pairwise,
                    provisional=provisional,
                ), set()
    return row, missing | (set(close) if missing else set())


def matching_engine_control(plan):
    source = EXPORT.with_name("raid_equiv_engine_check.json")
    if not source.exists():
        return None
    proof = focus.batch.read(source)
    if proof["previous"] != plan["revision"]:
        return None
    records = {(r["profile"], tuple(r["equipment"])): r for r in proof["profiles"]}
    wanted = {
        (name, tuple(focus.ids(gear)))
        for name, cfg in plan["profiles"].items()
        for gear in cfg["slots"]["5" if name.startswith("WARRIOR-1-") else "7"][
            "trials"
        ].values()
    }
    if not all(
        key in records
        and records[key]["identical"]
        and records[key]["identicalDamageActions"]
        and records[key]["samples"] >= 128
        and records[key]["archivedRequest"] == records[key]["newRequest"]
        for key in wanted
    ):
        raise ValueError(
            "Current-engine control does not cover the claimed wrist/waist comparisons"
        )
    return dict(
        revision=proof["revision"],
        engine=proof["engineSha256"],
        seed=proof["seed"],
        outfits=len(wanted),
        samples=sum(records[k]["samples"] for k in wanted),
        sourceSha256=tier.digest(proof),
    )


def outside_menu(plan, parent):
    """Keep the next six distinct legal pieces in the uncompacted EP pool, including cutoff ties."""
    import ladders

    source = focus.batch.read(focus.update.ENGINE / "db.json")
    native = {i["id"]: i for i in source["items"]}
    db = joint.fdb.load(focus.batch.BUILD / "cache/ForeverDB")
    menu = {}
    for name, cfg in plan["profiles"].items():
        cls, spec, side = name.split("-")
        pos = 5 if spec == "1" else 7
        ref = cfg["reference"]
        core = cfg["slots"][str(pos)]["trials"]
        seen = {tier.variants(g)[pos] for g in core.values()}
        full = ladders.full_ladder(db, cls, int(spec), "pve", focus.SLOTS[pos])
        challengers = {}
        cutoff = None
        for entry in ladders.visible(full, (side, False, False, 1, False)):
            if cutoff is not None and entry.score < cutoff:
                break
            piece = (entry.shown(side), entry.suffix or 0)
            if piece in seen:
                continue
            trial = deepcopy(ref)
            trial[pos] = dict(id=piece[0])
            if ref[pos].get("enchant"):
                trial[pos]["enchant"] = ref[pos]["enchant"]
            if piece[1]:
                trial[pos]["randomSuffix"] = piece[1]
            if warrior.gear_problem(trial, db, side):
                continue
            seen.add(piece)
            challengers[joint.signature(trial)] = dict(gear=trial, score=entry.score)
            if len(challengers) == 6:
                cutoff = entry.score
        ids = {p["id"] for r in challengers.values() for p in r["gear"] if p}
        issues = joint.review.audit_issues(
            tier.issue_index(parent, native, ids), native
        )
        for row in challengers.values():
            row["limits"] = warrior.limits(row["gear"], issues, native)
        menu[name] = dict(position=pos, challengers=challengers)
    return menu


def check_outside_engine(menu, parent, workers):
    verification = focus.batch.read(EXPORT.with_name("raid_equiv_engine_check.json"))
    output = WORK / "frontier-engine.json"
    if output.exists():
        existing = focus.batch.read(output)
        if (
            existing["menu"] == menu["signature"]
            and existing["revision"] == verification["revision"]
        ):
            return existing
    engine = focus.batch.BUILD / "cache/raid-proc-logs-20261211/wowsimcli.exe"
    if (
        verification["previous"] != parent["revision"]
        or focus.batch.digest(engine) != verification["engineSha256"]
    ):
        raise ValueError("Current engine validation fingerprint mismatch")
    current = dict(parent, engine=str(engine))

    def check(case):
        name, key, gear = case
        req = joint.challengers.make_request(
            parent, name, gear, 0, 0, 0, 128, verification["seed"]
        )
        baseline = tier.simulate(req, parent, name, WORK, warrior_rotation=True)
        repeat = tier.simulate(req, current, name, WORK, warrior_rotation=True)
        if baseline != repeat:
            raise ValueError(
                f"{name}: actual current engine differs for additional challenger {key}"
            )
        return dict(
            profile=name,
            gear=key,
            request=baseline["requestSha256"],
            result=tier.digest(baseline),
            n=128,
        )

    cases = [
        (name, key, row["gear"])
        for name, cfg in menu["profiles"].items()
        for key, row in cfg["challengers"].items()
    ]
    with ThreadPoolExecutor(max_workers=workers) as pool:
        controls = list(pool.map(check, cases))
    control = dict(
        menu=menu["signature"],
        revision=verification["revision"],
        seed=verification["seed"],
        checks=controls,
    )
    focus.batch.save(output, control)
    return control


def run_frontier(workers):
    """One independently seeded screen of the immediately lower EP candidates in the full pool."""
    parent = tier.read_parent()
    plan = warrior.close.source_plan(WORK)
    menu_file = WORK / "frontier-plan.json"
    if menu_file.exists():
        menu = focus.batch.read(menu_file)
    else:
        menu = dict(
            parent=plan["signature"],
            look=FRONTIER_LOOK,
            profiles=outside_menu(plan, parent),
        )
        menu["signature"] = tier.digest(menu)
        focus.batch.save(menu_file, menu)
    if menu["parent"] != plan["signature"] or menu["signature"] != tier.digest(
        {k: v for k, v in menu.items() if k != "signature"}
    ):
        raise ValueError("Invalid additional candidate menu")
    native_db = focus.batch.read(focus.update.ENGINE / "db.json")
    omokk = next(i for i in native_db["items"] if i["id"] == 13959)
    threat_only = [effect.get("buffId") for effect in omokk.get("itemEffects", [])] == [
        1298501
    ]
    bench = Bench(parent, workers)
    engine = check_outside_engine(menu, parent, workers)
    groups = {}
    for name, data in menu["profiles"].items():
        core = plan["profiles"][name]["slots"][str(data["position"])]["trials"]
        extras = data["challengers"]
        for row in extras.values():
            if threat_only and row["gear"][data["position"]]["id"] == 13959:
                # WoWSims 9a96feab, sim/common/forever/stat_bonus_procs_auto_gen.go:76–82.
                # Its permanent -1% threat is registered; the effect adds no direct damage.
                row["limits"].pop("13959", None)
                row["effectAudit"] = dict(
                    spell=1298501,
                    source="sim/common/forever/stat_bonus_procs_auto_gen.go:76",
                    tooltip="https://foreverdb.net/item/13959-omokks-girth-restrainer",
                )
        variants = dict(
            core, **{k: row["gear"] for k, row in extras.items() if not row["limits"]}
        )
        requests = {
            k: {FRONTIER_LOOK[1]: bench.queue(name, gear, FRONTIER_LOOK)}
            for k, gear in variants.items()
        }
        groups[name] = core, extras, requests
    print(
        f"Additional candidate control: {len(bench.pending)} native blocks", flush=True
    )
    bench.flush()
    report = {}
    for name, (core, extras, requests) in groups.items():
        critical = NormalDist().inv_cdf(
            1 - FRONTIER_ALPHA / (2 * len(core) * len(extras))
        )
        report[name] = {
            k: dict(
                piece=row["gear"][menu["profiles"][name]["position"]],
                score=row["score"],
                limits=row["limits"],
                effectAudit=row.get("effectAudit"),
                against={a: comparison(a, k, requests, bench, critical) for a in core}
                if not row["limits"]
                else {},
            )
            for k, row in extras.items()
        }
    focus.batch.save(
        WORK / "frontier.json",
        dict(
            plan=plan["signature"],
            menu=menu["signature"],
            engine=engine,
            profiles=report,
        ),
    )


def run(workers):
    parent = tier.read_parent()
    file = WORK / "plan.json.gz"
    if file.exists():
        plan = warrior.close.source_plan(WORK)
        if plan["revision"] != parent["revision"] or plan[
            "neutralProof"
        ] != tier.digest(focus.batch.read(warrior.EXPORT)):
            raise ValueError("Invalid source for the frozen reference")
    else:
        native_db = focus.batch.read(focus.update.ENGINE / "db.json")
        db = joint.fdb.load(focus.batch.BUILD / "cache/ForeverDB")
        plan = make_plan(parent, native_db, db)
        focus.batch.save(file, plan)
    (WORK / "samples").mkdir(exist_ok=True)
    if not (WORK / "frontier.json").exists():
        run_frontier(workers)
    bench = Bench(parent, workers)
    scope_file = WORK / "remaining-estimates.json"
    if scope_file.is_file():
        scope = focus.batch.read(scope_file)
        if (
            scope["plan"] != plan["signature"]
            or tier.digest(scope["positions"]) != scope["sha256"]
        ):
            raise ValueError("Invalid frozen estimated-slot filter")
        remaining = scope["positions"]
    else:
        if (
            focus.batch.digest(focus.batch.BUILD.parent / "Data/Lists.lua")
            != plan["uiFile"]
        ):
            raise ValueError(
                "The estimated-slot filter must be recorded before changing the live lists"
            )
        remaining = remaining_estimates(plan)
        focus.batch.save(
            scope_file,
            dict(
                plan=plan["signature"],
                positions=remaining,
                sha256=tier.digest(remaining),
            ),
        )
    groups = {}
    report = dict(
        plan=plan["signature"],
        revision=plan["revision"],
        margin=MARGIN,
        alpha=ALPHA,
        confidence="95% simultaneous per character/slot over every pair and sequential look, paired by seed.",
        refinement=FINAL_BLOCKS,
        evidenceScope="Five screening looks and one fixed final look. Effective iteration "
        "seeds are unique, including where historical request seed ranges overlap. Provisional outsiders are "
        "strictly below every published member but their distance from 1 DPS remains uncertain. "
        "For target slots, 4% error is budgeted over the main comparisons, 1% over the lower-ranked full-pool "
        "controls (the next six plus cutoff ties; 20,000 fresh common seeds). For the Alliance Fury belt, 0.5% "
        "of the 4% is reserved for one additional fixed look at the closely ranked finalists.",
        scope="Stationary dry neutral boss; compare one item with all other slots, enchants and suffixes fixed.",
        remainingEstimates=remaining,
        currentEngineControl=matching_engine_control(plan),
        consumables={
            name: parent["profiles"][name]["request"]["raid"]["parties"][0]["players"][
                0
            ].get("consumables", {})
            for name in remaining
        },
        profiles={},
        outfits=[],
        equivalences=[],
        supplementaryRanged={},
    )
    for name, cfg in plan["profiles"].items():
        report["profiles"][name] = {}
        ref = joint.signature(cfg["reference"])
        for pos, slot in cfg["slots"].items():
            trials = slot["trials"]
            if ref not in trials:
                raise ValueError("Missing installed reference")
            data = dict(
                limits=slot["limits"],
                pieces={k: g[int(pos)] for k, g in trials.items()},
                remainingEstimate=int(pos) in remaining[name],
            )
            report["profiles"][name][pos] = data
            if len(trials) < 2 or slot["limits"]:
                data["state"] = "unmodelled" if slot["limits"] else "noLegalChallenger"
                continue
            alpha = ALPHA - FRONTIER_ALPHA if data["remainingEstimate"] else ALPHA
            if (name, pos) == ("WARRIOR-2-a", "7"):
                alpha -= FURY_FINAL_ALPHA
            critical = NormalDist().inv_cdf(
                1 - alpha / (2 * (len(LOOKS) + 1) * comb(len(trials), 2))
            )
            requests = {k: {} for k in trials}
            groups[name, pos] = [set(trials), requests, trials, ref, critical, data]
    for look, protocol in enumerate(LOOKS):
        active = [(k, v) for k, v in groups.items() if v[0]]
        if not active:
            break
        for (name, pos), (subset, requests, trials, ref, critical, data) in active:
            for k in subset:
                # If a rival reenters to resolve a newly relevant pair, complete all earlier seed
                # blocks as well. Every paired confidence interval then uses a prespecified prefix.
                for block in LOOKS[: look + 1]:
                    if block[1] not in requests[k]:
                        requests[k][block[1]] = bench.queue(name, trials[k], block)
                if pos == "16" and name.startswith("WARRIOR-2-") and look == 0:
                    requests[k][RANGED_EXTRA[1]] = bench.queue(
                        name, trials[k], RANGED_EXTRA
                    )
        bench.flush()
        for k, (subset, requests, trials, ref, critical, data) in active:
            assessment, next_subset = assess(ref, trials, requests, bench, critical)
            data.update(assessment, requests=requests, critical=critical)
            groups[k][0] = next_subset if data["remainingEstimate"] else set()
        status = Counter(v[-1]["state"] for v in groups.values())
        print(f"Look {look + 1}, {status}; {dict(bench.origins)}", flush=True)
        focus.batch.save(
            WORK / "progress.json",
            dict(look=look + 1, status=status, origins=bench.origins),
        )
    final = []
    for (name, pos), (_, requests, trials, ref, critical, data) in groups.items():
        if not data["remainingEstimate"]:
            continue
        outcome, unresolved = guarded(ref, trials, requests, bench, critical)
        data.update(outcome)
        if not unresolved:
            continue
        # Backfill earlier seed blocks for returning rivals, then sample the prespecified fresh range
        # as one look. Chunking the native jobs changes neither the confidence budget nor the seed universe.
        for k in unresolved:
            for block in (*LOOKS, *FINAL_BLOCKS):
                if block[1] not in requests[k]:
                    requests[k][block[1]] = bench.queue(name, trials[k], block)
        final.append((name, pos))
    print(f"Final look for {final}, {len(bench.pending)} native blocks", flush=True)
    bench.flush()
    for name, pos in final:
        _, requests, trials, ref, critical, data = groups[name, pos]
        outcome, _ = guarded(ref, trials, requests, bench, critical)
        data.update(outcome)
    for (name, pos), (_, requests, trials, ref, critical, data) in groups.items():
        if pos == "16" and name.startswith("WARRIOR-1-"):
            observed = max(
                trials, key=lambda k: fmean(bench.cache[requests[k][LOOKS[0][1]]])
            )
            extra, _ = assess(observed, trials, requests, bench, critical)
            report["supplementaryRanged"][name] = dict(
                incumbent=trials[ref][16]["id"],
                comparedPrimary=trials[observed][16]["id"],
                apply=False,
                pieces=data["pieces"],
                **extra,
            )
        if not data["remainingEstimate"]:
            continue
        frontier = focus.batch.read(WORK / "frontier.json")
        if frontier["plan"] != plan["signature"]:
            raise ValueError(
                "Additional contenders were not measured on this frozen plan"
            )
        data["outsideMenu"] = frontier["profiles"][name]
        data["outsideMenuPlan"] = frontier["menu"]
        report["outsideMenuEngine"] = frontier["engine"]
        data["outsideThreats"] = [
            v["piece"]["id"]
            for v in data["outsideMenu"].values()
            if v["limits"]
            or any(
                v["against"][k]["upper"] >= 0 for k in (ref, *data.get("members", ()))
            )
        ]
        if (name, pos) == ("WARRIOR-2-a", "7"):
            confirm_fury_alliance(report, groups[name, pos], bench, frontier)
            continue
        if data["state"] != "equivalent":
            continue
        if data["outsideThreats"]:
            data["state"] = "additionalContenderUnresolved"
            continue
        i = int(pos)
        gear = trials[ref]
        alternatives = []
        for k in data["members"]:
            alt = trials[k][i]
            interval = data["comparisons"][k]
            alternatives.append(
                dict(
                    id=alt["id"],
                    suffix=alt.get("randomSuffix", 0),
                    **{key: interval[key] for key in ("delta", "lower", "upper", "n")},
                )
            )
        record = dict(
            profile=name,
            reference=focus.ids(gear),
            referenceSuffixes=[p.get("randomSuffix", 0) for p in gear],
            position=i,
            primary=gear[i]["id"],
            primarySuffix=gear[i].get("randomSuffix", 0),
            alternatives=sorted(alternatives, key=lambda x: (x["id"], x["suffix"])),
        )
        if i in PAIRED_POSITIONS:
            companion = gear[PAIRED_POSITIONS[i]]
            record.update(
                companion=companion.get("id", 0),
                companionSuffix=companion.get("randomSuffix", 0),
            )
        report["equivalences"].append(record)
    report["origins"] = dict(bench.origins)
    if report["outfits"]:
        import raid_dps_equiv_warrior_recheck as changed_outfit

        changed_outfit.apply(report)
    focus.batch.save(EXPORT, report)
    print(f"{len(report['equivalences'])} equivalence groups", flush=True)


if __name__ == "__main__":
    cli = ArgumentParser(description=__doc__)
    cli.add_argument("--workers", type=int, choices=range(1, 17), default=10)
    cli.add_argument(
        "--outside-menu",
        action="store_true",
        help="Measure the additional full-pool candidates first",
    )
    args = cli.parse_args()
    if args.outside_menu:
        lock = WORK / "outside-menu"
        lock.mkdir(exist_ok=True)
        with focus.batch.locked(lock):
            run_frontier(args.workers)
    else:
        with focus.batch.locked(WORK):
            run(args.workers)
