"""Compare the displayed non-tier DPS leaders on their real phase-one outfit, with paired seeds."""
import argparse
from collections import Counter
from concurrent.futures import ThreadPoolExecutor, as_completed
from copy import deepcopy
import hashlib
import itertools
import os
from pathlib import Path
import statistics
import subprocess
import sys
import tempfile

import fdb
import raid_dps_item_model as correction
import raid_dps_tier_warrior as warrior_rotation
import raid_sim_campaign as batch
import raid_sim_update as update
import raid_tier_quests
from raid_sim_profiles import SLOTS, gear_problem, player


WORK = batch.BUILD / "cache/raid-dps-focus-20261211"
RESULT = batch.BUILD / "corrections/raid_dps_focus.json"
GROUPS = {"finger": (10, 11), "trinket": (12, 13), "weapons": (14, 15)}
ITERATIONS = 2000
# These survival effects have no offensive component in the recorded stationary boss protocol.
DEFENSIVE = {"Charm avoidance", "Fear avoidance", "Knockback avoidance cooldown", "Lockpicking use",
             "Terrain movement speed", "Target dummy use"}
# Active registrations in sim/common/forever, sim/common/shared and the class item files at 9a96feab.
# The effects must still be the same ones in the native DB. Survival-only buttons can be inactive here.
CHECKED_EFFECTS = {13965: (1318944, 1318945), 11815: (15601,), 13968: (1287840,), 272438: (1291101,),
                   12590: (16551,), 14555: (18833,), 13937: (18264,), 14152: (18385,), 23203: (28852,),
                   272430: (1291061,), 280060: (1315844,), 220606: (446212,), 226881: (27206,),
                   272437: (1291097,), 2801: (1325509,), 23199: (28857,), 13385: (1293068,),
                   13213: (1308917,), 14153: (18386,)}
# The mob is set along with its family. Other family/type combinations remain unproven.
FAMILY_MOBS = {1: 6, 2: 2, 4: 4, 5: 4, 6: 5, 7: 1, 9: 6, 10: 6, 11: 6,
               12: 1, 13: 6, 14: 6, 15: 6, 16: 6, 17: 1}


def sha(obj):
    return hashlib.sha256(batch.encode(obj)).hexdigest()


def ids(gear):
    return [p.get("id", 0) for p in gear]


def list_rows(table, key):
    return list(table[key].values()) if table[key] is not None else []


def eligible(pick):
    return not (pick.option or pick.artisanLimit or any(c in pick.entry.flags for c in "xgbcj"))


def unique_picks(picks):
    by_id = {}
    for pick in picks:
        if pick and eligible(pick):
            by_id.setdefault((pick.id, pick.suffix or 0), pick)
    return list(by_id.values())


def enchant_lookup(rows):
    indexed = {}
    for row in rows:
        for key in ["s" + str(s) for s in [row.get("spellId"), *row.get("applySpellIds", ())] if s]:
            indexed.setdefault(key, set()).add(row["effectId"])
        if row.get("itemId"):
            indexed.setdefault("i" + str(row["itemId"]), set()).add(row["effectId"])
    return indexed


def item_piece(pick, pos, db, enchants, suffixes):
    if not pick:
        return {}
    i = pick.id
    meta = db.gear[i]
    key = SLOTS[pos]
    if pos in (14, 15, 16):
        key = {13: "w1h", 21: "w1h", 22: "w1h", 17: "w2h", 14: "shield", 23: "held",
               15: "rng", 26: "rng"}.get(meta["inv"])
        if meta["wand"]:
            key = None
    piece = {"id": i}
    if pick.suffix:
        if pick.suffix not in suffixes:
            raise ValueError(f"No native variant for suffix {pick.suffix} of {i}")
        piece["randomSuffix"] = pick.suffix
    if key in enchants:
        piece["enchant"] = enchants[key]
    return piece


def variants(group, table, db, profile, tier=()):
    """Keep the live style and its ranked alternatives plus the best alternate weapon style."""
    def choices(rows):
        return [p for p in unique_picks(rows) if p.id not in tier]
    if group not in GROUPS:
        pool = choices(list_rows(table[group], "best") + list_rows(table[group], "alts"))
        chosen = pool[:3]
        if group == "ranged" and profile.startswith("WARRIOR-2-"):
            chosen = unique_picks(chosen + [p for p in pool if p.id in (278260, 278666)])
        return [(p,) for p in chosen]
    if group in ("finger", "trinket"):
        box = table[group]
        pool = choices(list_rows(box, "best") + list_rows(box, "alts"))[:4]
        # APLs can explicitly refer to trinket 1/2. Keep the two real orders.
        return list(itertools.permutations(pool, 2) if group == "trinket" else itertools.combinations(pool, 2))
    main, off = table.main, table.off
    result = []
    for kind in ("best", "other"):
        mains = list_rows(main, kind)
        offs = list_rows(off, kind)
        if kind == "best":
            mains += list_rows(main, "alts")
            offs += list_rows(off, "alts")
        for weapon in choices(mains)[:3 if kind == "best" else 2]:
            if db.gear[weapon.id]["inv"] == 17:
                result.append((weapon, None))
                continue
            partners = ([weapon.partner] if weapon.partner else []) + offs
            for partner in choices(partners)[:3 if kind == "best" else 2]:
                if not partner.pairedWith or partner.pairedWith == weapon.id:
                    result.append((weapon, partner))
    return result


def conditions(number, native):
    row = native.get(number, {})
    props = row.get("scalingOptions", {}).get("0", {})
    mobs = batch.creature_types(row, row) | ({correction.WEAPON_MOBS[number]} if number in correction.WEAPON_MOBS else set())
    return ({("mob", m) for m in mobs} | {("family", f) for f in row.get("creatureFamilies", ()) if f in FAMILY_MOBS} |
            {("area", a) for a in row.get("areaTypes", ())} |
            {("area", r["areaType"]) for r in props.get("areaStats", ())})


def variable_issues(number, parent, native):
    if not number:
        return []
    if number not in native:
        return ["absent from native database"]
    row = native[number]
    proof = parent["hydration"].get(str(number))
    if proof:
        if number == correction.GRIPS and correction.correctable_grips(parent):
            return []
        if number in correction.WEAPON_MOBS and correction.correctable_weapon(parent, number):
            return []
        return [v for v in proof[1] if v not in DEFENSIVE]
    if number in CHECKED_EFFECTS and tuple(e["buffId"] for e in row.get("itemEffects", ())) == CHECKED_EFFECTS[number]:
        return []
    if row.get("itemEffects"):
        return ["non-raid item's native proc or on-use lacks an audited implementation in this comparison"]
    return []


def make_request(parent, profile, gear, condition, n, seed=None, warrior=False):
    job = {"profile": profile, "set": {str(p): deepcopy(piece) for p, piece in enumerate(gear)},
           "mob": condition[1] if condition[0] == "mob" else 0}
    req = batch.request_for(parent, job, n)
    if condition[0] == "area":
        req["encounter"]["areaTypes"] = [condition[1]]
    if condition[0] == "family":
        req["encounter"]["targets"][0].update(creatureFamily=condition[1], mobType=FAMILY_MOBS[condition[1]])
    correction.correct_request(req, parent)
    if warrior:
        warrior_rotation.correct_rotation(req, profile)
    if seed is not None:
        req["simOptions"]["randomSeed"] = str(seed)
    return req


def assigned(pos, table):
    return table[SLOTS[pos]].best[2 if pos in (11, 13) else 1]


def prepare(work, pilot=False, warrior=False):
    sys.path.insert(0, str(batch.BUILD / "tests"))
    from test_addon import Game

    parent = update.load_plan(update.WORK)
    if hashlib.sha256((update.ENGINE / "db.json").read_bytes().replace(b"\r\n", b"\n")).hexdigest() != update.DATABASE:
        raise ValueError("Native DB differs from the signed engine revision")
    native_db = batch.read(update.ENGINE / "db.json")
    native = {i["id"]: i for i in native_db["items"]}
    suffixes = {s["id"] for s in native_db["randomSuffixes"]}
    enchants = enchant_lookup(native_db["enchants"])
    tier = set(map(int, raid_tier_quests.read()["rewards"]))
    db = fdb.load(batch.BUILD / "cache/ForeverDB")
    game = Game(saved="EasyBISDB={altCount=6}")
    game.ns.SetPhase(game.ns, 1)
    groups, profiles, cases, skipped = [], {}, {}, []
    for profile, detail in sorted(parent["profiles"].items()):
        if detail["role"] != "dps" or (pilot and profile != "WARRIOR-2-a"):
            continue
        cls, index, side = profile.split("-")
        if warrior and cls != "WARRIOR":
            continue
        if (cls, index) == ("HUNTER", "3"):
            skipped.append(dict(profile=profile, reason="Archived Survival specialization"))
            continue
        game.ns.SetSide(game.ns, side)
        table = game.ns.Ladders.For(cls, int(index), "pve")
        effects = {}
        for ench in game.ns.Enchants.For(cls, int(index), 1).values():
            if ench.ids[1]:
                matches = enchants.get(ench.ids[1], ())
                if len(matches) != 1:
                    raise ValueError(f"{profile}: ambiguous or absent enchant {ench.ids[1]}: {matches}")
                effects[ench.key] = next(iter(matches))
        best = [assigned(pos, table) for pos in range(len(SLOTS))]
        gear = [item_piece(p, pos, db, effects, suffixes) for pos, p in enumerate(best)]
        issue = gear_problem(gear, db, side)
        if issue:
            skipped.append(dict(profile=profile, reason="Invalid live reference: " + issue))
            continue
        profiles[profile] = gear
        for key in dict.fromkeys("weapons" if s in ("main", "off") else s for s in SLOTS):
            positions = GROUPS.get(key) or (SLOTS.index(key),)
            targets = [best[p].id for p in positions if best[p] and best[p].raidEstimate and best[p].id not in tier]
            # Archive estimates can change to "measured" for the neutral target while the Undead
            # duel still needs this exact comparison on both real outfits.
            if key == "ranged" and profile.startswith("WARRIOR-2-"):
                targets = sorted(set(targets) | {278260, 278666})
            if pilot and key == "finger":
                targets = [best[p].id for p in positions if best[p]]
            if not targets or (pilot and key != "finger"):
                continue
            candidates = {tuple(gear[p].get("id", 0) for p in positions): [gear[p] for p in positions]}
            # The frozen initial plan excluded T1 after its shortlist. Its Feral footwear
            # comparison is completed separately; the corrected Warrior plan filters before sizing the pool.
            for variant in variants(key, table, db, profile, tier if warrior else ()):
                if any(p and p.id in tier for p in variant):
                    continue
                trial = list(gear)
                for pos, pick in zip(positions, variant, strict=True):
                    trial[pos] = item_piece(pick, pos, db, effects, suffixes)
                if not gear_problem(trial, db, side) and all(
                        not native.get(piece.get("id"), {}).get("unique") or ids(trial).count(piece["id"]) == 1
                        for piece in trial):
                    candidates.setdefault(tuple(ids(trial)[p] for p in positions), [trial[p] for p in positions])
            if len(candidates) < 2:
                skipped.append(dict(profile=profile, group=key, targets=targets, reason="No legal non-tier comparator"))
                continue
            envs = {("generic", 0)}
            numbers = {i for combo in candidates for i in combo if i}
            envs.update(e for number in numbers for e in conditions(number, native))
            problems = {str(i): v for i in sorted(numbers) if (v := variable_issues(i, parent, native))}
            for number in numbers:
                unsupported = set(native.get(number, {}).get("creatureFamilies", ())) - FAMILY_MOBS.keys()
                if unsupported:
                    problems.setdefault(str(number), []).append("Unverified family/type pairing: " + str(sorted(unsupported)))
            context_issues = {str(i): v for j, i in enumerate(ids(gear)) if i and j not in positions
                              and (v := variable_issues(i, parent, native))}
            if pilot:
                envs = {("generic", 0)}
                candidates = dict(list(candidates.items())[:2])
            for condition in sorted(envs):
                rows = []
                for combo, pieces in candidates.items():
                    trial = list(gear)
                    for pos, piece in zip(positions, pieces, strict=True):
                        trial[pos] = piece
                    case = dict(profile=profile, gear=trial, condition=condition)
                    job = sha(case)
                    cases[job] = case
                    rows.append({"items": combo, "case": job})
                groups.append(dict(profile=profile, slot=key, positions=positions, targets=targets,
                                   condition=condition, rows=rows, issues=problems, sharedIssues=context_issues))
    source_files = ("Data/Lists.lua", "Data/Enchants.lua")
    manifest = dict(parent=parent["signature"], revision=parent["revision"], engine=parent["engineSha256"],
                    native=parent["nativeSha256"], iterations=8 if pilot else ITERATIONS,
                    model=batch.digest(Path(correction.__file__)),
                    display={name: batch.digest(batch.BUILD.parent/name) for name in source_files},
                    profiles=profiles, cases=cases, groups=groups, skipped=skipped)
    if warrior:
        manifest["warriorRotation"] = batch.digest(Path(warrior_rotation.__file__))
    manifest["reuse"] = {} if pilot or warrior else archive_matches(parent, cases, manifest["iterations"])
    manifest["signature"] = sha(manifest)
    path = work / "plan.json.gz"
    if path.exists() and batch.read(path)["signature"] != manifest["signature"]:
        raise ValueError("Existing plan differs. Choose a new work directory.")
    batch.save(path, manifest)
    print(f"{len(profiles)} DPS profiles, {len(groups)} cohorts, {len(cases)} distinct outfits/scenarios, "
          f"{len(skipped)} unavailable; {manifest['signature']}", flush=True)
    return manifest


def archive_matches(parent, cases, n):
    """Only reuse the same native binary, complete final request and paired seed/iteration count."""
    wanted = {}
    found = {}
    for key, case in cases.items():
        wanted.setdefault((case["profile"], tuple(ids(case["gear"]))), []).append(key)
    for job in parent["jobs"]:
        base = player(parent["profiles"][job["profile"]]["request"])["equipment"]["items"]
        gear = [job["set"].get(str(pos), item) for pos, item in enumerate(base)]
        keys = wanted.get((job["profile"], tuple(ids(gear))))
        if not keys:
            continue
        path = batch.job_path(update.WORK, "results", job)
        if not path.is_file():
            continue
        old = batch.read(path)
        if old.get("state") != "measured" or old.get("signature") != parent["signature"] or old.get("iterations") != n:
            continue
        for key in keys:
            case = cases[key]
            full = make_request(parent, case["profile"], case["gear"], case["condition"], n)
            if old.get("requestSha256") == sha(full):
                found[key] = job["id"]
    return found


def run_case(work, parent, plan, job):
    case = plan["cases"][job]
    n = plan["iterations"]
    req = make_request(parent, case["profile"], case["gear"], case["condition"], n, plan.get("seed"),
                       bool(plan.get("warriorRotation")))
    request_hash = sha(req)
    path = work / "results" / (job + ".json.gz")
    if path.is_file():
        old = batch.read(path)
        if old.get("request") != request_hash or old.get("plan") != plan["signature"]:
            raise ValueError(f"Stale result {job}")
        return old["state"]
    if job in plan.get("reuseFocus", []):
        old = batch.read(work.parent / "results" / (job + ".json.gz"))
        if old["plan"] != plan["prior"] or old["request"] != request_hash:
            raise ValueError("Prior focus measurement differs from this final request")
        if old["state"] == "measured":
            batch.check_result(old["native"], parent["profiles"][case["profile"]], n)
        batch.save(path, {**old, "plan": plan["signature"], "priorFocus": plan["prior"]})
        return old["state"]
    if job in plan.get("reuse", {}):
        source = parent["jobs"][plan["reuse"][job]]
        old = batch.read(batch.job_path(update.WORK, "results", source))
        if old["signature"] != parent["signature"] or old["requestSha256"] != request_hash:
            raise ValueError("Archived measurement differs from the final request")
        samples = batch.check_result(old["native"], parent["profiles"][case["profile"]], n)["dps"]
        batch.save(path, dict(plan=plan["signature"], request=request_hash, native=old["native"],
                              state="measured", mean=statistics.mean(samples), reused=source["id"]))
        return "measured"
    flags = (subprocess.BELOW_NORMAL_PRIORITY_CLASS | subprocess.CREATE_NO_WINDOW) if os.name == "nt" else 0
    with tempfile.TemporaryDirectory(dir=work) as folder:
        src, dst = Path(folder) / "in.json", Path(folder) / "out.json"
        src.write_bytes(batch.encode(req))
        process = subprocess.run([parent["engine"], "sim", "--infile", str(src), "--outfile", str(dst)],
                                 capture_output=True, timeout=600, creationflags=flags,
                                 env={**os.environ, "GOMAXPROCS": "1"})
        if process.returncode or not dst.exists():
            raise RuntimeError(f"Native CLI failed for {job}: {process.stderr[-800:]}")
        out = batch.read(dst)
    row = dict(plan=plan["signature"], request=request_hash, native=out)
    try:
        samples = batch.check_result(out, parent["profiles"][case["profile"]], n)["dps"]
        if plan.get("warriorRotation") and not warrior_rotation.active_rotation(case["profile"], out):
            raise ValueError(f"{case['profile']}: required primary strike was inactive")
        row.update(state="measured", mean=statistics.mean(samples))
    except (ValueError, KeyError) as err:
        row.update(state="unavailable", reason=str(err))
    batch.save(path, row)
    return row["state"]


def run(work, workers):
    parent = update.load_plan(update.WORK)
    plan = batch.read(work / "plan.json.gz")
    if (sha({k:v for k,v in plan.items() if k != "signature"}) != plan["signature"]
            or plan["parent"] != parent["signature"] or batch.digest(Path(parent["engine"])) != plan["engine"]
            or batch.digest(Path(correction.__file__)) != plan["model"]
            or plan.get("warriorRotation", batch.digest(Path(warrior_rotation.__file__))) != batch.digest(Path(warrior_rotation.__file__))):
        raise ValueError("Unexpected focus plan or simulator")
    (work / "results").mkdir(exist_ok=True)
    counts = Counter()
    priority = {row["case"] for group in plan["groups"] if group["profile"].startswith("WARRIOR-2-")
                and group["slot"] == "ranged" for row in group["rows"]}
    with ThreadPoolExecutor(max_workers=workers) as pool:
        tasks = [pool.submit(run_case, work, parent, plan, job)
                 for job in sorted(plan["cases"], key=lambda j: j not in priority)]
        for task in as_completed(tasks):
            counts[task.result()] += 1
            n = sum(counts.values())
            if n % 25 == 0 or n == len(tasks):
                batch.save(work / "status.json", dict(complete=n, total=len(tasks), counts=dict(counts), pid=os.getpid()))
                print(f"{n}/{len(tasks)} {dict(counts)}", flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("command", choices=["pilot", "prepare", "run"])
    parser.add_argument("--workers", type=int, default=8)
    parser.add_argument("--work", type=Path, default=WORK)
    parser.add_argument("--warrior", action="store_true", help="Use the audited raid-debuff rotation for Arms and Fury")
    args = parser.parse_args()
    work = args.work / "pilot" if args.command == "pilot" else args.work
    with batch.locked(work):
        if args.command in ("prepare", "pilot"):
            prepare(work, args.command == "pilot", args.warrior)
        if args.command in ("pilot", "run"):
            run(work, args.workers)


if __name__ == "__main__":
    main()
