"""Recheck the Horde Beast Mastery ranged weapon and its coupled equipped slots."""

from copy import deepcopy
from collections import Counter
from itertools import permutations
import sys
from math import isclose, isfinite
from statistics import NormalDist, fmean

import raid_dps_neutral_nonwar as m
import raid_wowsims_models as models


NAME = "HUNTER-1-h"
WORK = m.WORK / "hunter-bow"
MENU = (278666, 278219, 13023, 279273, 11628, 12653, 2099)
PROC_ROWS = {278219: (1306765, 2), 2099: (29639, 4)}
ENGINE = m.batch.BUILD / "cache/wowsims-ranged-9a96feab/wowsimcli.exe"
HASH = "988b204284efa0d8a77f780ab81af0ddab57489a9668010e18e50ea34cc0f2c5"
ALIASES = {
    901278219: (278219, 2.16),
    902278219: (278219, 2.385),
    903278219: (278219, 2.61),
    904002099: (2099, 4.1),
}


class HunterBench(m.Bench):
    def model_issues(self, name, gear):
        issues = super().model_issues(name, gear)
        i = gear[16]["id"]
        if name == NAME and i in PROC_ROWS:
            spell, ppm = PROC_ROWS[i]
            (row,) = self.native[i]["itemEffects"]
            if row["buffId"] != spell or row["proc"]["ppm"] != ppm:
                raise ValueError(f"{i}: native ranged proc changed")
            issues.pop(str(i), None)
        return issues


def ui_choices(base):
    stored = WORK / "ui-menu.json"
    if stored.is_file():
        old = m.batch.read(stored)
        if old["reference"] != base or set(old["visible"]) != set(MENU):
            raise ValueError("Invalid frozen Horde ranged weapons")
        return old["visible"]
    sys.path.insert(0, str(m.batch.BUILD / "tests"))
    from test_addon import Game

    game = Game(saved="EasyBISDB={altCount=6}")
    ns = game.ns
    ns.SetPhase(ns, 1)
    ns.SetSide(ns, "h")
    ns.SetPvPRewards(ns, "pve", False)
    ns.SetAlternatives(ns, 6)
    item = ns.Ladders.For("HUNTER", 1, "pve")["ranged"]
    displayed = [
        r for r in ns.Ladders.DisplayPicks(item, True).values() if m.focus.eligible(r)
    ]
    if {r.id for r in displayed} != set(MENU) or any(r.suffix for r in displayed):
        raise ValueError("The live Horde weapon menu changed")
    # Scope/enchant 664 applies to these bows and guns. The class rotation uses
    # the same ammunition damage for either weapon kind in this revision.
    if base[16].get("enchant") != 664:
        raise ValueError("Unexpected ranged scope on the frozen outfit")
    m.batch.save(
        stored,
        dict(
            reference=base,
            visible=list(MENU),
            lists=m.batch.digest(m.batch.BUILD.parent / "Data/Lists.lua"),
        ),
    )
    return list(MENU)


def with_weapons(base, menu):
    trials = {}
    for i in menu:
        gear = deepcopy(base)
        gear[16]["id"] = i
        trials[m.joint.signature(gear)] = gear
    return trials


def ordinary(parent, focus_plan):
    WORK.mkdir(exist_ok=True, parents=True)
    close = m.batch.read(m.close.EXPORT)
    base = close["groups"][NAME]["finger"]["reference"]
    menu = ui_choices(base)
    bench = HunterBench(parent, 5)
    evidence = {}
    proposed = base
    for attempt in range(3):
        old = proposed
        bow = m.duel(NAME, with_weapons(old, menu), bench)
        proposed, marks = m.choose(bow, old, [16])
        evidence[f"ranged{attempt}"] = bow
        print("BM ranged", attempt, proposed[16]["id"], marks, flush=True)
        if not marks:
            return dict(
                reference=base,
                equipment=proposed,
                status="rangedUnresolved",
                tests=evidence,
            )
        slot_groups = (("finger", [10, 11]), ("back", [3]), ("legs", [8]))
        for slot, pos in slot_groups:
            controls = m.focus_menu(focus_plan, NAME, slot, proposed)
            comparison = m.duel(NAME, controls, bench)
            selected, marks = m.choose(comparison, proposed, pos, pair=slot == "finger")
            evidence[f"{slot}{attempt}"] = comparison
            print(
                "BM", slot, attempt, [selected[i]["id"] for i in pos], marks, flush=True
            )
            if set(marks) != set(pos):
                return dict(
                    reference=base,
                    equipment=proposed,
                    status="priorUnresolved",
                    tests=evidence,
                )
            proposed = selected
        if m.joint.signature(proposed) in bow["trials"]:
            # Only the ranged item changed during this pass. Every preceding
            # cloak/leg/ring check was made on this very same full outfit.
            return dict(
                reference=base,
                equipment=proposed,
                status="awaitingSensitivity",
                tests=evidence,
                positions=[3, 8, 10, 11, 16],
                menu=menu,
                requests=len(bench.cache),
                origins=dict(bench.origins),
            )
    return dict(
        reference=base, equipment=proposed, status="nonConvergent", tests=evidence
    )


class RateBench(m.joint.Bench):
    def __init__(self, parent):
        if m.batch.digest(ENGINE) != HASH:
            raise ValueError("Unexpected audited Hunter rate executable")
        self.parent = parent
        self.fork = {**parent, "engine": str(ENGINE)}
        self.workers, self.cache, self.origins = 6, {}, Counter()

    def key(self, name, gear, scene, look):
        i = gear[16]["id"]
        canonical = deepcopy(gear)
        canonical[16]["id"] = ALIASES.get(i, (i, None))[0]
        n, seed = m.LOOKS[look]
        req = m.challengers.make_request(self.parent, name, canonical, *scene, n, seed)
        req = models.native_request(req, self.parent, name, models.ARCHIVE)
        m.tier.player(req)["equipment"]["items"][16]["id"] = i
        return m.tier.digest([HASH, req]), req

    def point(self, args):
        key, (name, req) = args
        path = WORK / "rates" / (key + ".json.gz")
        if path.exists():
            row = m.batch.read(path)
        else:
            row = m.tier.simulate(req, self.fork, name, WORK)
            m.batch.save(path, row)
        values = row["samples"]
        i = m.tier.player(req)["equipment"]["items"][16]["id"]
        real = ALIASES.get(i, (i, None))[0]
        if (
            row["requestSha256"] != m.tier.digest(req)
            or len(values) != req["simOptions"]["iterations"]
            or not all(map(isfinite, values))
            or not isclose(fmean(values), row["mean"], rel_tol=1e-10)
            or (
                real in PROC_ROWS
                and row["actions"].get(str(PROC_ROWS[real][0]), 0) <= 0
            )
        ):
            raise ValueError(f"{key}: inactive shot or invalid rate result")
        return key, (values, "rangedSensitivity")


def rate_check(parent, ordinary_result):
    if ordinary_result["status"] != "awaitingSensitivity":
        return dict(status="failedOrdinaryControls")
    base = ordinary_result["equipment"]
    bench = RateBench(parent)
    if base[16]["id"] in PROC_ROWS:
        raise ValueError(
            "A variable-rate bow is first; check both bounds against every weapon"
        )
    menu = [base[16]["id"], *ALIASES]
    tests = m.duel(NAME, with_weapons(base, menu), bench)
    winner = m.joint.signature(base)
    marks = m.proven(tests, [16]).get(winner, [])
    # Match the entire first seed of the winner across the two engines.
    stock = HunterBench(parent, 1)
    key, req = stock.key(NAME, base, m.SCENE, 0)
    _, (values, _) = stock.point((key, (NAME, req)))
    if values != bench.cache[tests["requests"][winner][0]]:
        raise ValueError("The ranged control changed between engines")
    return dict(
        status="verified" if marks == [16] else "rateUnresolved",
        tests=tests,
        rateDefinitions=ALIASES,
        engine=HASH,
        pilot=m.batch.digest(ENGINE.parent / "activation.json.gz"),
        crossEngineControl=key,
        requests=len(bench.cache),
        origins=dict(bench.origins),
    )


class TrinketBench(m.Bench):
    def model_issues(self, name, gear):
        issues = super().model_issues(name, gear)
        if name.startswith("HUNTER-2-"):
            # The displayed Prism is deliberately evaluated at zero additional
            # damage; every alternative being compared here is Prism-free.
            if [p["id"] for p in gear[12:14]] == [13965, 278304]:
                issues.pop("278304", None)
            # Magnetize disarms a melee attacker (1302356 -> 1302357). It cannot
            # increase ranged damage on this neutral single boss; its native
            # mob-specific stats are already in the engine.
            effects = self.native[18537]["itemEffects"]
            if [r["buffId"] for r in effects] == [1302356]:
                issues.pop("18537", None)
        return issues


def prism_floor(parent, focus_plan):
    sys.path.insert(0, str(m.batch.BUILD / "tests"))
    from test_addon import Game

    game = Game(saved="EasyBISDB={altCount=6}")
    ns = game.ns
    ns.SetPhase(ns, 1)
    ns.SetAlternatives(ns, 6)
    ns.SetPvPRewards(ns, "pve", False)
    results = {}
    bench = TrinketBench(parent, 5)
    for side in "ah":
        name = "HUNTER-2-" + side
        ns.SetSide(ns, side)
        visible = ns.Ladders.For("HUNTER", 2, "pve")["trinket"]
        visible_ids = [
            r.id
            for r in ns.Ladders.DisplayPicks(visible, True).values()
            if m.focus.eligible(r)
        ]
        base = focus_plan["profiles"][name]
        req = m.focus.make_request(parent, name, base, ["generic", 0], 2000)
        encounter = req["encounter"]
        allowed_debuffs = {
            "curseOfElements",
            "curseOfRecklessness",
            "exposeArmor",
            "faerieFire",
            "giftOfArthas",
            "insectSwarm",
            "judgementOfLight",
            "judgementOfWisdom",
            "sunderArmor",
        }
        if (
            encounter["duration"] != 180
            or encounter.get("durationVariation", 0)
            or encounter.get("useHealth")
            or set(req["raid"]["debuffs"]) != allowed_debuffs
            or len(encounter["targets"]) != 1
        ):
            raise ValueError(
                f"{name}: unknown target charges or health-based termination"
            )
        stored = WORK / (name + "-trinkets.json")
        if stored.exists():
            saved = m.batch.read(stored)
            if saved["reference"] != base:
                raise ValueError(f"{name}: outdated frozen trinket menu")
            menu = saved["visible"]
        else:
            menu = visible_ids
            m.batch.save(
                stored,
                dict(
                    reference=base,
                    visible=menu,
                    lists=m.batch.digest(m.batch.BUILD.parent / "Data/Lists.lua"),
                ),
            )
        if [p["id"] for p in base[12:14]] != [13965, 278304] or len(menu) != len(
            set(menu)
        ):
            raise ValueError("The equipped Prism reference or menu changed")
        key = m.joint.signature(base)
        trials = {key: base}
        for pair in permutations([i for i in menu if i != 278304], 2):
            gear = deepcopy(base)
            gear[12:14] = [{"id": i} for i in pair]
            trials[m.joint.signature(gear)] = gear
        pending = set(trials) - {key}
        critical = NormalDist().inv_cdf(1 - 0.01 / (2 * len(m.LOOKS) * len(pending)))
        requests = {k: [] for k in trials}
        comparisons = {}
        for look in range(len(m.LOOKS)):
            subs = sorted(pending | {key})
            observed = bench.measure(name, trials, [m.SCENE], look, {m.SCENE: subs})
            for k in subs:
                requests[k].append(observed[m.SCENE, k])
            ref = [v for k in requests[key] for v in bench.cache[k]]
            for k in pending:
                rival = [v for h in requests[k] for v in bench.cache[h]]
                comparisons[k] = dict(
                    **m.close.previous.paired(ref, rival, critical), n=len(ref)
                )
            if any(
                d["delta"] + critical * d["pairedSE"] < 0 for d in comparisons.values()
            ):
                break
            pending = {k for k in pending if comparisons[k]["lower"] <= 0}
            if not pending:
                break
        safe = all(d["lower"] > 0 for d in comparisons.values())
        results[name] = dict(
            confirmed=safe,
            position=13,
            reference=base,
            trials=trials,
            requests=requests,
            comparisons=comparisons,
            menu=menu,
            critical=critical,
        )
        print(
            name,
            "Prism floor",
            safe,
            min((d["delta"], d["lower"]) for d in comparisons.values()),
            flush=True,
        )
    return dict(
        profiles=results,
        origins=dict(bench.origins),
        requests=len(bench.cache),
        scope="One-sided proof according to the item tooltip and client spells 1308128/1308132. Prism adds a triggered damage event without a player cast, resource cost, GCD, category cooldown or consumed vulnerability charge. Its 100 ms ICD belongs to its own aura. The neutral fight lasts exactly 180 seconds independently of health; the listed raid debuffs do not spend a charge on Nature or Arcane damage. A hidden server-side interaction contrary to this description was not measured.",
        rivalEffects={
            "13965": "Native on-use crit debuff and native versus-family stats.",
            "270275/19120": "Static stats on the faction item.",
            "13213": "Native stats; Mother's Watch dispels a mechanic absent on this target.",
            "280065": "Native stats and self-heal; the missing ally heal does not deal damage.",
            "249469": "Native active stat buff; the separate mountain multiplier is inactive here.",
            "18537": "Native stats; Magnetize triggers a disarm only (1302356/1302357).",
        },
        coverage="Every ordered pair of the six other trinkets shown, retaining on-use ordering and the full equipped outfit.",
    )


def supplement(parent, focus_plan, outfits, profiles):
    normal = ordinary(parent, focus_plan)
    rate = rate_check(parent, normal)
    floor = prism_floor(parent, focus_plan)
    for row in outfits:
        if row["profile"] == NAME and rate["status"] == "verified":
            base, winner = normal["reference"], normal["equipment"]
            if m.focus.ids(base) != row["winner"] or not set(row["positions"]) <= set(
                normal["positions"]
            ):
                raise ValueError("The ranged recheck used a different terminal outfit")
            row.update(m.tier.projection(NAME, base, winner, normal["positions"]))
            profiles[NAME]["proposed"] = winner
            profiles[NAME]["beforeWeaponChecks"] = profiles[NAME]["checks"]
            profiles[NAME]["checks"] = normal["tests"]
    for name, result in floor["profiles"].items():
        if result["confirmed"]:
            base = result["reference"]
            if any(r["profile"] == name for r in outfits):
                raise ValueError(
                    f"{name}: unexpected prior route when certifying the worn Prism"
                )
            outfits.append(m.tier.projection(name, base, base, [13]))
            profiles[name] = dict(
                reference=base,
                proposed=base,
                prior=[],
                checks={},
                status="verified",
                prismMinimum="The worn on-use companion was held fixed with Prism's secondary damage set to zero; all permitted pairs without Prism were directly beaten. Only the Prism is certified.",
            )
    outfits.sort(key=lambda r: r["profile"])
    return dict(ordinary=normal, sensitivity=rate, prismFloor=floor)


def main():
    parent = m.tier.read_parent()
    result = ordinary(parent, m.close.source_plan(m.focus.WORK))
    m.batch.save(WORK / "ordinary.json", result)
    check = rate_check(parent, result)
    m.batch.save(
        WORK / "assessment.json",
        dict(parent=parent["signature"], ordinary=result, sensitivity=check),
    )
    print(result["status"], check["status"], m.focus.ids(result["equipment"]))


if __name__ == "__main__":
    main()
