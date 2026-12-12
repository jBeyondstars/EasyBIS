"""Audit Phase 1 alternatives against the installed character outfits."""

from pathlib import Path
from concurrent.futures import ThreadPoolExecutor, as_completed
from statistics import fmean, stdev
from math import sqrt
import os
import sys
import tempfile
import subprocess
import json
import csv
import fdb
import raid_dps_equiv_nonwar as m
from raid_sim_profiles import SLOTS, gear_problem

BUILD = Path(__file__).resolve().parent
WORK = BUILD / "cache/phase1-review-1212"
WORK.mkdir(exist_ok=True)
sys.path.insert(0, str(BUILD / "tests"))
from test_addon import Game  # noqa: E402


def baseline(ns):
    """Replay the pre-review leaders even when the new outfits are installed."""
    from raid_dps_outfits import encode, _signature

    path = BUILD / "corrections/phase1_review_20261212.json"
    if not path.exists():
        return
    for row in m.batch.read(path)["outfits"]:
        cls, spec, side = row["profile"].split("-")
        prefix = (
            f"O\t{spec}\tpve\t{side}\t"
            + encode(_signature(row, "reference"))
            + " "
            + encode(_signature(row, "winner"))
            + " "
        )
        ns.data.lists[cls] = "\n".join(
            line
            for line in ns.data.lists[cls].split("\n")
            if not line.startswith(prefix)
        )


def prepare(parent):
    db = fdb.load(BUILD / "cache/ForeverDB")
    native = m.batch.read(BUILD / "cache/ws9546/assets/database/db.json")
    items = {x["id"]: x for x in native["items"]}
    effects = m.focus.enchant_lookup(native["enchants"])
    suffixes = {x["id"] for x in native["randomSuffixes"]}
    ns = Game(saved="EasyBISDB={altCount=6}", prepare=baseline).ns
    ns.SetPhase(ns, 1)
    profiles = {}
    for name, meta in sorted(parent["profiles"].items()):
        cls, idx, side = name.split("-")
        idx = int(idx)
        if (cls, idx) in [("HUNTER", 3), ("WARRIOR", 1), ("WARRIOR", 2)]:
            continue
        ns.SetSide(ns, side)
        t = ns.Ladders.For(cls, idx, "pve")
        ench = {}
        missing = []
        for e in ns.Enchants.For(cls, idx, 1).values():
            if e.ids[1]:
                options = effects.get(e.ids[1], ())
                if len(options) == 1:
                    ench[e.key] = next(iter(options))
                else:
                    missing.append([e.key, e.ids[1]])
        best = [m.focus.assigned(i, t) for i in range(17)]
        if meta["role"] == "healer":
            best[14] = next(
                x
                for x in t.main.healingBest.values()
                if x.healingChoice == "throughput"
            )
            best[15] = None

        def piece(p, i):
            return m.focus.item_piece(p, i, db, ench, suffixes)

        gear = [piece(p, i) for i, p in enumerate(best)]
        problem = gear_problem(gear, db, side)
        assert not problem, (name, problem)
        r = profiles[name] = dict(
            role=meta["role"],
            gear=gear,
            missing=missing,
            cases={"base": {}},
            issues={},
            skipped={},
        )
        for i, k in enumerate(SLOTS):

            def choices(slot, limit):
                box = t[slot]
                picks = list(ns.Ladders.DisplayPicks(box, True).values())[:limit]
                if slot in ("main", "off"):
                    picks += list(ns.Ladders.OtherPicks(box).values())[:3]
                return [
                    p
                    for p in picks
                    if not p.option and not p.artisanLimit and "x" not in p.entry.flags
                ]

            def add(swaps):
                trial = gear.copy()
                for pos, p in swaps.items():
                    trial[pos] = piece(p, pos)
                if trial == gear:
                    return
                key = ",".join(
                    str(pos) + "=" + str(trial[pos].get("id", 0)) for pos in swaps
                )
                reason = gear_problem(trial, db, side)
                ids = m.focus.ids(trial)
                if any(v and ids.count(v) > 1 for v in ids):
                    reason = "duplicate"
                if reason:
                    r["skipped"][key] = reason
                    return
                r["cases"][key] = {str(j): trial[j] for j in swaps}

            if i == 15:
                continue
            if i == 14:
                mains = choices("main", 7)
                offs = choices("off", 5)
                for x in mains:
                    if db.gear[x.id]["inv"] == 17:
                        add({14: x, 15: None})
                    else:
                        partners = ([x.partner] if x.partner else []) + offs
                        for y in partners:
                            if y.pairedWith and y.pairedWith != x.id:
                                continue
                            if (
                                x.id != gear[14].get("id")
                                and y.id != gear[15].get("id")
                                and y != partners[0]
                            ):
                                continue
                            add({14: x, 15: y})
            else:
                for p in choices(k, 5 if k in ("ranged", "trinket", "finger") else 3):
                    add({i: p})
        ids = set(m.focus.ids(gear)) | {
            p.get("id", 0) for z in r["cases"].values() for p in z.values()
        }
        for number in ids:
            issues = m.focus.variable_issues(number, parent, items)
            if issues:
                r["issues"][str(number)] = issues
    m.batch.save(WORK / "profiles.json", profiles)
    return profiles


def simulate(parent, name, gear, n, seed):
    req = m.focus.make_request(parent, name, gear, ("generic", 0), n, seed)
    key = m.tier.digest(req)
    path = WORK / (m.tier.digest([parent["engineSha256"], key]) + ".json.gz")
    if not path.exists():
        with tempfile.TemporaryDirectory(dir=WORK) as tmp:
            src, dest = Path(tmp) / "in.json", Path(tmp) / "out.json"
            src.write_bytes(m.batch.encode(req))
            p = subprocess.run(
                [parent["engine"], "sim", "--infile", str(src), "--outfile", str(dest)],
                capture_output=True,
                timeout=600,
                env={**os.environ, "GOMAXPROCS": "1"},
                creationflags=subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0,
            )
            if p.returncode:
                raise ValueError(p.stderr[-300:])
            raw = m.batch.read(dest)
        meta = parent["profiles"][name]
        values = m.batch.check_result(raw, meta, n)
        unit = raw["raidMetrics"]["parties"][0]["players"][0]
        if meta["role"] == "tank":
            values["tmi"] = unit["tmi"]["allValues"]
        actions = {
            a["id"].get("spellId"): sum(t.get("damage", 0) for t in a["targets"])
            for a in unit["actions"]
            if a["id"].get("spellId")
        }
        row = dict(
            request=key,
            values=values,
            deaths=unit.get("chanceOfDeath", 0),
            actions=actions,
        )
        m.batch.save(path, row)
    return m.batch.read(path)


def run(stage):
    parent = dict(
        m.tier.read_parent(),
        engine=str(m.CURRENT),
        engineSha256=m.batch.digest(m.CURRENT),
    )
    profiles = (
        prepare(parent) if stage == "screen" else m.batch.read(WORK / "profiles.json")
    )
    if parent["engineSha256"] != m.CURRENT_SHA256:
        raise ValueError("Simulator revision mismatch")
    if stage == "plan":
        for name, r in profiles.items():
            if name.endswith("a"):
                print(
                    name,
                    len(r["cases"]),
                    r["missing"],
                    [
                        v
                        for v in r["issues"]
                        if "absent from native database" in r["issues"][v]
                    ],
                )
        return
    n, seed = {
        "screen": (384, 121239010),
        "confirm": (4000, 121239011),
        "final": (8000, 121239012),
    }[stage]
    jobs = []
    select = (
        None if stage != "confirm" else m.batch.read(WORK / (stage + "-select.json"))
    )
    if stage == "final":
        select = combinations(profiles)
    for name, r in profiles.items():
        if name.startswith(("DRUID-3-", "SHAMAN-3-")):
            continue
        for case, swaps in r["cases"].items():
            if select is not None and (
                name not in select or case != "base" and case not in select[name]
            ):
                continue
            gear = r["gear"].copy()
            for pos, piece in swaps.items():
                gear[int(pos)] = piece
            jobs.append((name, case, gear))
    jobs.sort(key=lambda t: (t[1] != "base", not t[1].startswith(("14=", "16="))))
    print(stage, len(jobs), flush=True)
    results = {}
    failures = {}
    with ThreadPoolExecutor(max_workers=10) as pool:
        futures = {
            pool.submit(simulate, parent, name, gear, n, seed): (name, case)
            for name, case, gear in jobs
        }
        for j, f in enumerate(as_completed(futures)):
            k = futures[f]
            try:
                results[k] = f.result()
            except Exception as e:
                failures["/".join(k)] = str(e)
                if len(failures) < 15:
                    print(k, str(e)[:200], flush=True)
            if j % 100 == 0:
                print(j, len(failures), flush=True)
    report = dict(
        engine=parent["engineSha256"],
        revision=m.CURRENT_REVISION,
        n=n,
        seed=seed,
        failures=failures,
        profiles={},
    )
    for name, case, gear in jobs:
        if (name, case) not in results or (name, "base") not in results:
            continue
        row = results[name, case]
        out = report["profiles"].setdefault(name, {})
        trial = out[case] = dict(request=row["request"], deaths=row["deaths"])
        for metric, vals in row["values"].items():
            delta = [
                a - b
                for a, b in zip(
                    vals, results[name, "base"]["values"][metric], strict=True
                )
            ]
            trial[metric] = [
                round(v, 5) for v in (fmean(vals), fmean(delta), stdev(delta) / sqrt(n))
            ]
    m.batch.save(WORK / (stage + ".json"), report)
    print(len(results), len(failures), flush=True)


def swing_plan():
    parent = m.tier.read_parent()
    profiles = m.batch.read(WORK / "profiles.json")
    raid = m.batch.read(BUILD / "corrections/raid_launch.json")["items"]
    plan = dict(
        signature=parent["signature"], revision=parent["revision"], profiles={}, jobs=[]
    )
    all_ids = set()

    def strip(p, i):
        if not p:
            return {}
        all_ids.add(p["id"])
        piece = {"id": p["id"]}
        if i == 14:
            piece["enchant"] = 8212 if p.get("enchant") == 8212 else 8216
        return piece

    for name, r in profiles.items():
        if not name.startswith(("DRUID-3-", "SHAMAN-3-")):
            continue
        info = plan["profiles"][name] = parent["profiles"][name]
        info["request"]["raid"]["parties"][0]["players"][0]["equipment"]["items"] = [
            strip(p, i) for i, p in enumerate(r["gear"])
        ]
        for label, swaps in r["cases"].items():
            if label == "base":
                continue
            i = int(label.split("=")[0])
            plan["jobs"].append(
                dict(
                    profile=name,
                    kind="swap",
                    id=len(plan["jobs"]),
                    pos=i,
                    item=swaps[str(i)]["id"],
                    issues=[],
                    set={k: strip(p, int(k)) for k, p in swaps.items()},
                )
            )
    plan["direct"] = sorted(i for i in all_ids if "gear" in raid.get(str(i), {}))
    m.batch.save(WORK / "swing.json.gz", plan)
    plan["jobs"] = [
        j
        for j in plan["jobs"]
        if j["item"] in (249398, 22345, 278942, 278914, 280976, 278420)
    ]
    m.batch.save(WORK / "healcheck.json.gz", plan)


def select():
    raw = m.batch.read(WORK / "screen.json")
    profiles = m.batch.read(WORK / "profiles.json")
    selected = {}
    for name, cases in raw["profiles"].items():
        role = profiles[name]["role"]
        metric = {"tank": "threat", "dps": "dps", "healer": "hps"}[role]
        hands = [
            k
            for k in cases
            if k.startswith("14=") or name.startswith("HUNTER") and k.startswith("16=")
        ]
        chosen = sorted(hands, key=lambda k: -cases[k][metric][1])[:1]
        for k, r in cases.items():
            _, gain, se = r[metric]
            if role == "dps" and (gain > max(2, 2 * se) or k in hands and gain > 3):
                chosen.append(k)
            if (
                role == "tank"
                and gain >= 0
                and r["dtps"][1] <= 0
                and r["tmi"][1] <= 0
                and k != "base"
            ):
                chosen.append(k)
            if role == "healer" and gain > max(1, 3 * se):
                chosen.append(k)
        selected[name] = sorted(set(chosen))
    m.batch.save(WORK / "confirm-select.json", selected)
    print(sum(map(len, selected.values())))


# Joint challengers on a new seed, including controls for interactions.
GROUPS = {
    "DRUID-4": ["12=278939"],
    "ROGUE-1": ["3=278259"],
    "ROGUE-2": ["1=278271"],
    "ROGUE-3": ["7=278308"],
    "DRUID-1": ["14=228166,15=0", "4=281000"],
    "HUNTER-2": ["16=278666", "3=278259"],
    "HUNTER-4": ["16=278219", "4=280896", "14=278614,15=0"],
    "MAGE-1": ["14=228166,15=0", "4=280450", "2=280454"],
    "MAGE-2": ["14=944,15=0", "0=280455"],
    "MAGE-3": ["14=944,15=0", "8=278389"],
    "PALADIN-4": ["11=278921", "5=279494", "9=280926"],
    "PRIEST-3": ["14=228166,15=0", "8=279495"],
    "SHAMAN-1": ["14=228166,15=0"],
    "SHAMAN-2": ["14=280206,15=0", "12=13965", "7=279497"],
    "WARLOCK-1": ["14=228166,15=0"],
    "WARLOCK-2": ["14=944,15=0"],
    "WARLOCK-3": ["14=228166,15=0"],
}


def combinations(profiles):
    db = fdb.load(BUILD / "cache/ForeverDB")
    selected = {}
    for name, r in profiles.items():
        spec = name[:-2]
        if spec not in GROUPS:
            continue
        cases = r["cases"]
        choices = [k for k in GROUPS[spec] if k in cases]
        tests = [choices] + [[k for k in choices if k != x] for x in choices]
        if spec.startswith("ROGUE"):
            tests.extend([[k] for k in ("12=22321", "13=22321")])
        if spec == "WARLOCK-3":
            tests.extend([*choices, "11=" + str(i)] for i in [20682, 278395])
        if spec in ("WARLOCK-2", "MAGE-2"):
            tests.append(["14=228166,15=0", *choices[1:]])
        if spec == "HUNTER-2":
            tests.append(["16=278219", *choices[1:]])
        if spec == "HUNTER-4":
            tests.extend([choices[:1], choices[1:2], choices[:2] + ["0=280898"]])
        if spec == "SHAMAN-2":
            tests.extend([choices[:1], ["14=278427,15=0", *choices[1:]]])
        if spec == "MAGE-1":
            tests.extend([choices[:1], choices[1:2], choices[2:]])
        selected[name] = []
        for group in tests:
            if not group:
                continue
            key = ";".join(group)
            swaps = {i: v for k in group for i, v in cases[k].items()}
            gear = r["gear"].copy()
            for i, v in swaps.items():
                gear[int(i)] = v
            if gear_problem(gear, db, name[-1]):
                continue
            cases[key] = swaps
            selected[name].append(key)
    return selected


def check_lists():
    from test_addon import WITH_PVP, UNKNOWN_TOO

    db = fdb.load(BUILD / "cache/ForeverDB")
    count = 0
    for saved in ("", WITH_PVP, UNKNOWN_TOO, "EasyBISDB={seenOnly=true}"):
        ns = Game(saved=saved).ns
        ns.SetPhase(ns, 1)
        for name in m.tier.read_parent()["profiles"]:
            cls, spec, side = name.split("-")
            spec = int(spec)
            if (cls, spec) in [("HUNTER", 3), ("WARRIOR", 1), ("WARRIOR", 2)]:
                continue
            ns.SetSide(ns, side)
            for mode in ("pve", "pvp"):
                t = ns.Ladders.For(cls, spec, mode)
                gear = [
                    {"id": pick.id} if (pick := m.focus.assigned(i, t)) else {}
                    for i in range(17)
                ]
                error = gear_problem(gear, db, side)
                if error:
                    raise ValueError((saved, name, mode, error))
                if (cls, spec) in [("PALADIN", 2), ("WARRIOR", 3)]:
                    assert db.gear[gear[15]["id"]]["inv"] == 14, (saved, name, mode)
                if cls == "ROGUE" and spec == 1:
                    for slot in ("main", "off"):
                        for pick in ns.Ladders.DisplayPicks(t[slot], True).values():
                            assert db.gear[pick.id]["kind"] == "2.15", (
                                name,
                                mode,
                                pick.id,
                            )
                if cls == "HUNTER":
                    assert db.gear[gear[16]["id"]]["kind"] in ("2.2", "2.3", "2.18")
                if mode == "pve" and t.main.healingBest:
                    staff, weapon = t.main.healingBest[1], t.main.healingBest[2]
                    off = t.off.healingBest[1]
                    assert (
                        db.gear[staff.id]["inv"] == 17
                        and weapon.healingPartner == off.id
                        and off.healingPartner == weapon.id
                    )
                count += 1
    print(count, "lists checked")


def retest_ties():
    from raid_dps_outfits import equivalences
    from statistics import NormalDist

    parent = dict(
        m.tier.read_parent(),
        engine=str(m.CURRENT),
        engineSha256=m.batch.digest(m.CURRENT),
    )
    profiles = m.batch.read(WORK / "profiles.json")
    combos = combinations(profiles)
    jobs = {}
    links = []
    n, seed = 32000, 121239013
    with ThreadPoolExecutor(max_workers=6) as pool:
        for cls in ("PRIEST", "WARLOCK"):
            for group in equivalences()[cls, 3]:
                name = f"{cls}-3-{group.side}"
                r = profiles[name]
                if group.reference != tuple(
                    (v.get("id", 0), v.get("randomSuffix", 0)) for v in r["gear"]
                ):
                    continue
                gear = r["gear"].copy()
                for pos, v in r["cases"][combos[name][0]].items():
                    gear[int(pos)] = v
                if name not in jobs:
                    jobs[name] = pool.submit(simulate, parent, name, gear, n, seed)
                for ident, suffix in group.alternatives:
                    trial = gear.copy()
                    assert not suffix
                    trial[group.position] = dict(gear[group.position], id=ident)
                    links.append(
                        (
                            name,
                            gear,
                            group.position,
                            ident,
                            pool.submit(simulate, parent, name, trial, n, seed),
                        )
                    )
        out = []
        for name, gear, pos, ident, f in links:
            base = jobs[name].result()
            swap = f.result()
            ds = [
                x - y
                for x, y in zip(
                    swap["values"]["dps"], base["values"]["dps"], strict=True
                )
            ]
            mean = fmean(ds)
            radius = NormalDist().inv_cdf(1 - 0.025 / len(links)) * stdev(ds) / sqrt(n)
            print(name, pos, ident, mean, radius, flush=True)
            out.append(
                dict(
                    profile=name,
                    reference=m.focus.ids(gear),
                    referenceSuffixes=[x.get("randomSuffix", 0) for x in gear],
                    position=pos,
                    id=ident,
                    n=n,
                    seed=seed,
                    delta=mean,
                    lower=mean - radius,
                    upper=mean + radius,
                    requests=[base["request"], swap["request"]],
                )
            )
    m.batch.save(WORK / "ties.json", out)


def comparisons():
    """Keep the other alternatives and the negatives available for independent review."""
    target = BUILD.parent / "docs/audit-forever/phase1-27-comparaisons.csv"
    records = []
    for stage in ("screen", "confirm", "final"):
        run = m.batch.read(WORK / (stage + ".json"))
        for name, cases in run["profiles"].items():
            for case, row in cases.items():
                for metric in ("dps", "dtps", "tmi", "threat", "hps"):
                    if metric in row:
                        mean, gain, se = row[metric]
                        records.append(
                            (
                                name,
                                "WoWSims",
                                run["n"],
                                case,
                                metric,
                                mean,
                                gain,
                                round(1.96 * se, 5),
                            )
                        )
    for folder, n in (("heal", 384), ("healcheck", 2000)):
        files = list((WORK / folder).rglob("reference.json"))
        if len(files) != 4:
            raise ValueError(f"Expected four Swing Timer runs at {n} trials")
        for path in files:
            base = m.batch.read(path)
            name = base["profile"]
            records.append(
                (
                    name,
                    "Swing Timer",
                    n,
                    "base",
                    "hps",
                    round(base["hps"]["mean"], 5),
                    0,
                    0,
                )
            )
            for path2 in (path.parent / "items").glob("*.json"):
                item = m.batch.read(path2)
                case = ",".join(
                    f"{i}={v.get('id', 0)}" for i, v in item["swap"].items()
                )
                diff = item["pairedDeltaHps"]
                records.append(
                    (
                        name,
                        "Swing Timer",
                        n,
                        case,
                        "hps",
                        round(item["hps"]["mean"], 5),
                        round(diff["mean"], 5),
                        round(diff["ci95HalfWidth"], 5),
                    )
                )
    with target.open("w", encoding="utf-8", newline="") as stream:
        writer = csv.writer(stream, lineterminator="\n")
        writer.writerow(
            (
                "profil",
                "moteur",
                "essais",
                "remplacements",
                "mesure",
                "moyenne",
                "écart",
                "demi_intervalle_95",
            )
        )
        writer.writerows(sorted(records))


def export():
    profiles = m.batch.read(WORK / "profiles.json")
    combos = combinations(profiles)
    results = m.batch.read(WORK / "final.json")
    assert not results["failures"] and results["engine"] == m.CURRENT_SHA256
    report = {k: results[k] for k in ("revision", "engine", "seed", "n")}
    report.update(
        outfits=[], alpha=0.05, margin=1, plan="phase1_review.py ties", equivalences=[]
    )
    for name, cases in combos.items():
        r = profiles[name]
        rows = results["profiles"][name]
        # Heart of Wyrmthalak is a manual placement with an unverified proc rate.
        eligible = [
            k
            for k in cases
            if all(v.get("id") != 22321 for v in r["cases"][k].values())
        ]
        if not eligible:
            continue
        choice = max(eligible, key=lambda c: rows[c]["dps"][1])
        _, gain, se = rows[choice]["dps"]
        if gain <= max(1, 4 * se):
            continue
        base = r["gear"]
        win = base.copy()
        for i, v in r["cases"][choice].items():
            win[int(i)] = v

        def suffix(g):
            return [v.get("randomSuffix", 0) for v in g]

        changes = [i for i in range(17) if win[i] and win[i] != base[i]]
        if not changes:
            continue
        report["outfits"].append(
            dict(
                profile=name,
                reference=m.focus.ids(base),
                winner=m.focus.ids(win),
                referenceSuffixes=suffix(base),
                winnerSuffixes=suffix(win),
                positions=[],
                provisional=changes,
                gain=gain,
                se=se,
                choice=choice,
                requests=[rows[k]["request"] for k in ("base", choice)],
            )
        )
    ties = m.batch.read(WORK / "ties.json")
    for row in ties:
        if not -1 < row["lower"] <= row["delta"] <= row["upper"] < 1:
            continue
        pos = row["position"]
        assert any(
            w["profile"] == row["profile"]
            and w["winner"] == row["reference"]
            and w["winnerSuffixes"] == row["referenceSuffixes"]
            for w in report["outfits"]
        )
        group = next(
            (
                x
                for x in report["equivalences"]
                if x["profile"] == row["profile"] and x["position"] == pos
            ),
            None,
        )
        if not group:
            group = {
                k: row[k]
                for k in ("profile", "reference", "referenceSuffixes", "position")
            }
            group.update(primary=row["reference"][pos], alternatives=[])
            report["equivalences"].append(group)
        group["alternatives"].append(
            {
                k: row[k]
                for k in ("id", "n", "seed", "delta", "lower", "upper", "requests")
            }
        )
    print(len(report["outfits"]), len(report["equivalences"]))
    (BUILD / "corrections/phase1_review_20261212.json").write_text(
        json.dumps(report, indent=2) + "\n", encoding="utf-8"
    )


if __name__ == "__main__":
    if sys.argv[1] == "comparisons":
        comparisons()
    elif sys.argv[1] == "export":
        export()
    elif sys.argv[1] == "ties":
        retest_ties()
    elif sys.argv[1] == "check":
        check_lists()
    elif sys.argv[1] == "swing":
        swing_plan()
    else:
        if sys.argv[1] == "confirm":
            select()
        run(sys.argv[1])
