"""Reproduce the DPS of the displayed Phase 1 T1 outfits on a neutral level-63 boss."""
import argparse
from collections import Counter, defaultdict
from concurrent.futures import ThreadPoolExecutor, as_completed
from copy import deepcopy
from hashlib import sha256
from itertools import product
import math
import os
from pathlib import Path
from statistics import NormalDist, fmean, stdev
import subprocess
import sys
import tempfile

import raid_sim_campaign as batch
import raid_dps_focus as focus
import raid_dps_item_model as correction
import raid_dps_tier_warrior as warrior
from raid_measured import UPDATE_CLI, UPDATE_DB, UPDATE_PLAN, UPDATE_REVISION
from raid_sim_items import simulation_item
from raid_sim_profiles import SLOTS, gear_problem, player
from raid_sim_update import WORK as PARENT
import fdb
import raid_tier_quests

WORK = batch.BUILD / "cache/raid-dps-tier-20261211-9a96feab"
EXPORT = batch.BUILD / "corrections/raid_dps_tier.json"
POSITIONS = (0, 2, 4, 9)
SET_FILES = {2098: "sim/mage/items.go", 2099: "sim/common/forever/item_sets_auto_gen.go",
             2100: "sim/warlock/item_sets.go", 2101: "sim/hunter/item_sets.go", 2102: "sim/warrior/items.go",
             2105: "sim/priest/item_sets.go", 2106: "sim/paladin/item_sets.go",
             2109: "sim/common/forever/item_sets_auto_gen.go", 2111: "sim/shaman/item_sets.go",
             2114: "sim/druid/item_sets.go", 2115: "sim/druid/item_sets.go"}
# These third bonuses are absent from this engine. None changes damage on this
# encounter: no Banish, Shackle Undead, Nature's Grasp, stun or totem movement.
INACTIVE_THREE = {2100: "Banish cast time", 2105: "Shackle Undead duration",
                  2106: "Hammer of Justice cooldown", 2109: "beneficial totem radius",
                  2114: "Nature's Grasp cooldown", 2115: "Hibernate in Cat Form"}

# Neutral stationary encounter with no diseases, roots, chase, stealth phase, or water.
INACTIVE_GENERIC = {"Reduced disease duration", "Additional critical strike chance in Water",
                    "Terrain stealth bonus", "Root and snare avoidance", "Increased melee range"}
# The two Darkmantle effects improve stealth; 11726 resists fear. On Behemoth Bones
# native spells 1315849 and the triggered 1315854 heal, with no damage component.
DEFENSIVE_EFFECTS = {226829: (27037,), 226831: (1293068,), 11726: (1292574,), 280065: (1315849,)}


def digest(value):
    return sha256(batch.encode(value)).hexdigest()


def read_parent():
    plan = batch.read(PARENT / "plan.json.gz")
    engine = Path(plan["engine"])
    if (digest({k: v for k, v in plan.items() if k != "signature"}) != UPDATE_PLAN
            or plan["signature"] != UPDATE_PLAN or plan["revision"] != UPDATE_REVISION
            or batch.digest(engine) != UPDATE_CLI or batch.digest(engine.parent / "db.json") != UPDATE_DB):
        raise ValueError("Unexpected parent plan, engine or native database")
    return plan


def variants(items):
    return tuple((x.get("id", 0), x.get("randomSuffix", 0)) for x in items)


def UI_candidates(parent, spec_data, db, native_db, challengers=None):
    # Read the actual installed Lua ordering, including outfit arbitration and faction twins.
    # The fixture supplies the game's APIs; the addon supplies all decisions.
    sys.path.insert(0, str(batch.BUILD / "tests"))
    from test_addon import Game
    game = Game()
    ns = game.ns
    ns.SetPhase(ns, 1)
    ns.SetPvPRewards(ns, "pve", False)
    ns.SetAlternatives(ns, 6)
    suffixes = {r["id"] for r in native_db["randomSuffixes"]}
    enchant_map = focus.enchant_lookup(native_db["enchants"])
    profiles = {}
    for profile, detail in sorted(parent["profiles"].items()):
        cls, spec, side = profile.split("-")
        if detail["role"] != "dps" or (cls, spec) == ("HUNTER", "3"):
            continue
        if challengers is not None and profile not in challengers:
            continue
        ns.SetSide(ns, side)
        picks = ns.Ladders.For(cls, int(spec), "pve")
        effects = {}
        for ench in ns.Enchants.For(cls, int(spec), 1).values():
            if ench.ids[1]:
                values = enchant_map.get(ench.ids[1], ())
                if len(values) != 1:
                    raise ValueError(f"{profile}: ambiguous phase-one enchant {ench.ids[1]}")
                effects[ench.key] = next(iter(values))
        gear, menus, targets = [], {}, []
        for pos, slot in enumerate(SLOTS):
            best = picks[slot].best[2 if pos in (11, 13) else 1]
            row = focus.item_piece(best, pos, db, effects, suffixes)
            gear.append(row)
            if pos not in POSITIONS:
                continue
            if challengers is None and best and best.raidEstimate and str(best.id) in spec_data:
                targets.append(pos)
            choices = []
            for pick in ns.Ladders.DisplayPicks(picks[slot], True).values():
                if not focus.eligible(pick):
                    continue
                item = {"id": pick.id}
                if pick.suffix:
                    item["randomSuffix"] = pick.suffix
                if item not in choices:
                    choices.append(item)
            menus[str(pos)] = choices
            if challengers is not None and pos in challengers[profile]:
                if challengers[profile][pos] not in {v["id"] for v in choices}:
                    raise ValueError(f"{profile}: the designated T1 rival is absent from {slot}")
                targets.append(pos)
        if targets:
            profiles[profile] = dict(reference=gear, menus=menus, targets=targets)
    return profiles


def issue_index(parent, native, items):
    problems = {}
    for item in sorted(items):
        issues = [v for v in focus.variable_issues(item, parent, native) if v not in INACTIVE_GENERIC]
        effects = tuple(e["buffId"] for e in native.get(item, {}).get("itemEffects", ()))
        if item in DEFENSIVE_EFFECTS and effects == DEFENSIVE_EFFECTS[item]:
            issues = []
        if issues:
            problems[str(item)] = issues
    return problems


def model_limits(gear, issues):
    return {str(p["id"]): issues[str(p["id"])] for p in gear if str(p.get("id")) in issues}


def equip(base, changes):
    result = deepcopy(base)
    for pos, item in changes.items():
        existing = result[pos].get("enchant")
        result[pos] = dict(item)
        if existing:
            result[pos]["enchant"] = existing
    return result


def add_trial(trials, gear, db, side, native):
    if gear_problem(gear, db, side) or any(row.get("id") and row["id"] not in native for row in gear):
        return None
    key = digest(gear)[:24]
    if key in trials and trials[key] != gear:
        raise ValueError("Outfit digest collision")
    trials[key] = gear
    return key


def make_plan(parent, focus_work=focus.WORK, challengers=None):
    native_db = batch.read(Path(parent["engine"]).parent / "db.json")
    native = {i["id"]: i for i in native_db["items"]}
    suffixes = {r["id"] for r in native_db["randomSuffixes"]}
    rewards = raid_tier_quests.read()["rewards"]
    pieces = defaultdict(dict)
    for key, row in rewards.items():
        item = int(key)
        _, issues = simulation_item(item, native[item], {"name": row["name"], "gear": row, "simulation": {"ilvl": 65}},
                                    parent["revision"])
        if issues or row["set"] != native[item].get("setId"):
            raise ValueError(f"T1 tooltip or set mismatch: {item}")
        pos = {1: 0, 3: 2, 5: 4, 20: 4, 8: 9}[row["inv"]]
        pieces[row["set"]][pos] = item
    db = fdb.load(batch.BUILD / "cache/ForeverDB")
    profiles = UI_candidates(parent, rewards, db, native_db, challengers)
    focus_plan = batch.read(focus_work / "plan.json.gz")
    if (digest({k: v for k, v in focus_plan.items() if k != "signature"}) != focus_plan["signature"]
            or focus_plan["parent"] != parent["signature"] or focus_plan["engine"] != UPDATE_CLI
            or focus_plan["native"] != UPDATE_DB or focus_plan["iterations"] != 2000):
        raise ValueError("The related focus campaign uses a different engine or protocol")
    all_ids = {item["id"] for r in profiles.values() for menu in [r["reference"], *r["menus"].values()]
               for item in menu if item} | set(map(int, rewards))
    issues = issue_index(parent, native, all_ids)
    same_display = all(batch.digest(batch.BUILD.parent / k) == v for k, v in focus_plan["display"].items())
    for profile, rec in profiles.items():
        side = profile[-1]
        gear = rec["reference"]
        if same_display and profile in focus_plan["profiles"] and gear != focus_plan["profiles"][profile]:
            raise ValueError(f"{profile}: live items/suffixes/enchants differ on the same focus snapshot")
        for item in gear:
            if not item:
                continue
            if item.get("randomSuffix") and (item["randomSuffix"] not in suffixes or
                                             item["randomSuffix"] not in native[item["id"]].get("randomSuffixOptions", [])):
                raise ValueError(f"Native suffix unavailable for {profile} {item}")
        ids = [challengers[profile][pos] if challengers is not None else gear[pos]["id"] for pos in rec["targets"]]
        sets = sorted({rewards[str(i)]["set"] for i in ids})
        if profile.startswith("SHAMAN-1") and 2111 not in sets:
            sets.append(2111)  # Caster competitor to the restoration helm on the elemental list.
        trials = {}
        ref = add_trial(trials, gear, db, side, native)
        if ref is None:
            raise ValueError(f"Illegal displayed outfit: {profile}")
        for set_id in sets:
            menu = []
            for pos in POSITIONS:
                set_piece = pieces[set_id][pos]
                other = next((v for v in rec["menus"][str(pos)] if v["id"] != set_piece), None)
                if other is None:
                    raise ValueError(f"No non-set comparator: {profile} {pos}")
                menu.append((other, {"id": set_piece}))
            for combination in product(*menu):
                add_trial(trials, equip(gear, dict(zip(POSITIONS, combination, strict=True))), db, side, native)
        for pos in rec["targets"]:
            for item in rec["menus"][str(pos)]:
                add_trial(trials, equip(gear, {pos: item}), db, side, native)
        rec.update(sets=sets, trials=trials, referenceKey=ref, referenceLimits=model_limits(gear, issues))
    plan = dict(parent=parent["signature"], engine=parent["engineSha256"], database=parent["nativeSha256"],
                seed=batch.SEED, iterations=2000, profiles=profiles, sourceSets=SET_FILES,
                inactiveThirdBonuses=INACTIVE_THREE, focusPlan=focus_plan["signature"], issues=issues,
                itemModel=batch.digest(Path(correction.__file__)), listSha256=batch.digest(batch.BUILD.parent / "Data/Lists.lua"))
    # JSON object signatures always use text keys after reload.
    import json
    plan = json.loads(batch.encode(plan))
    plan["signature"] = digest(plan)
    return plan


def request(parent, profile, gear, n, warrior_rotation=False):
    base = player(parent["profiles"][profile]["request"])["equipment"]["items"]
    job = {"profile": profile, "mob": 0, "set": {str(i): piece for i, piece in enumerate(gear) if piece != base[i]}}
    req = batch.request_for(parent, job, n)
    if req["encounter"].get("areaTypes") or len(req["encounter"]["targets"]) != 1 or req["encounter"]["targets"][0].get("mobType"):
        raise ValueError(f"{profile} is not the neutral single-boss encounter")
    correction.correct_request(req, parent)
    if warrior_rotation:
        warrior.correct_rotation(req, profile)
    return req


def simulate(req, parent, profile, work, warrior_rotation=False):
    with tempfile.TemporaryDirectory(dir=work) as tmp:
        infile, outfile = Path(tmp) / "in.json", Path(tmp) / "out.json"
        infile.write_bytes(batch.encode(req))
        flags = (subprocess.BELOW_NORMAL_PRIORITY_CLASS | subprocess.CREATE_NO_WINDOW) if os.name == "nt" else 0
        outcome = subprocess.run([parent["engine"], "sim", "--infile", str(infile), "--outfile", str(outfile)],
                                 capture_output=True, timeout=600, creationflags=flags,
                                 env={**os.environ, "GOMAXPROCS": "1"})
        if outcome.returncode:
            raise RuntimeError(f"Native CLI failed for {profile}: {outcome.stderr[-800:]!r}")
        report = batch.read(outfile)
    n = req["simOptions"]["iterations"]
    if warrior_rotation and not warrior.active_rotation(profile, report):
        raise ValueError(f"{profile}: no effective specialization ability on the corrected armor-debuff protocol")
    samples = batch.check_result(report, parent["profiles"][profile], n)["dps"]
    unit = report["raidMetrics"]["parties"][0]["players"][0]
    actions = Counter()
    for action in unit["actions"]:
        spell = action["id"].get("spellId")
        if spell:
            actions[str(spell)] += sum(t.get("damage", 0) for t in action["targets"])
    return {"requestSha256": digest(req), "iterations": n, "samples": samples,
            "actions": dict(actions), "mean": fmean(samples)}


def focus_sample(parent, profile, gear, req_hash, focus_plan, warrior_rotation=False):
    case = dict(profile=profile, gear=gear, condition=["generic", 0])
    key = digest(case)
    if not focus_plan or key not in focus_plan["cases"]:
        return None
    focus_work = focus.WORK / "warrior" if focus_plan.get("warriorRotation") else focus.WORK
    path = focus_work / "results" / (key + ".json.gz")
    if not path.is_file():
        return None
    outcome = batch.read(path)
    if outcome["plan"] != focus_plan["signature"]:
        raise ValueError(f"Stale focus result for {key}")
    if outcome["request"] != req_hash and warrior_rotation:
        return None  # The same outfit with the old Sunder rotation is a different experiment.
    if outcome["request"] != req_hash:
        raise ValueError(f"Different focus request for the same outfit: {key}")
    if outcome["state"] != "measured":
        raise ValueError(f"Focus rejected the shared outfit {key}")
    if warrior_rotation and not warrior.active_rotation(profile, outcome["native"]):
        raise ValueError(f"{profile}: focus does not show the expected specialization attack")
    values = batch.check_result(outcome["native"], parent["profiles"][profile], focus_plan["iterations"])["dps"]
    return dict(requestSha256=req_hash, iterations=focus_plan["iterations"], samples=values,
                mean=fmean(values), reusedFocus=key)


def measure(parent, profile, gear, n, work, reuse=None, focus_plan=None, warrior_rotation=False):
    req = request(parent, profile, gear, n, warrior_rotation)
    key = digest(req)
    path = work / "samples" / f"{key}.json.gz"
    if path.exists():
        row = batch.read(path)
    elif (row := focus_sample(parent, profile, gear, key, focus_plan, warrior_rotation)) is not None:
        batch.save(path, row)
    else:
        prior = (reuse or {}).get((profile, variants(gear)), ())
        for job in prior:
            if digest(batch.request_for(parent, job, n)) != key:
                continue
            existing = batch.job_path(PARENT, "results", job)
            if not existing.is_file():
                continue
            old = batch.read(existing)
            if (old.get("state") == "measured" and old["signature"] == UPDATE_PLAN
                    and old.get("requestSha256") == key and old.get("iterations") == n):
                if warrior_rotation and not warrior.active_rotation(profile, old["native"]):
                    raise ValueError(f"{profile}: archive lacks the expected specialization attack")
                values = batch.check_result(old["native"], parent["profiles"][profile], n)["dps"]
                row = {"requestSha256": key, "iterations": n, "samples": values, "mean": fmean(values),
                       "reusedParentJob": job["id"]}
                break
        else:
            row = simulate(req, parent, profile, work, warrior_rotation)
        batch.save(path, row)
    if (row["requestSha256"] != key or row["iterations"] != n or len(row["samples"]) != n
            or not all(map(math.isfinite, row["samples"])) or not math.isclose(fmean(row["samples"]), row["mean"], rel_tol=1e-10)):
        raise ValueError(f"Invalid DPS checkpoint: {path}")
    return row


def reusable(parent):
    result = defaultdict(list)
    for job in parent["jobs"]:
        if job["mob"] or job.get("blocked"):
            continue
        base = list(player(parent["profiles"][job["profile"]]["request"])["equipment"]["items"])
        for pos, part in job["set"].items():
            base[int(pos)] = part
        result[job["profile"], variants(base)].append(job)
    return result


def paired(x, y, critical):
    delta = [a - b for a, b in zip(x, y, strict=True)]
    return fmean(delta), critical * stdev(delta) / math.sqrt(len(delta))


def pilot(plan, parent, work, workers):
    native = {i["id"]: i for i in batch.read(Path(parent["engine"]).parent / "db.json")["items"]}
    selected = {}
    for profile, data in plan["profiles"].items():
        for set_id in data["sets"]:
            if set_id not in selected:
                selected[set_id] = (profile, data)
    proof = {}
    source = batch.BUILD / "cache/wowsims-src-9a96feab"
    for set_id, (profile, data) in selected.items():
        # All four real pieces have been earned. The four surrogate IDs differ only by
        # set membership, which isolates the native bonuses from the per-piece stats.
        gear = next(items for items in data["trials"].values()
                    if sum(native.get(x.get("id"), {}).get("setId") == set_id for x in items) == 4)
        warrior_rotation = bool(plan.get("warriorRotation"))
        req = request(parent, profile, gear, 64, warrior_rotation)
        base = simulate(req, parent, profile, work, warrior_rotation)
        neutral = deepcopy(req)
        unit = player(neutral)
        for piece in unit["equipment"]["items"]:
            item = native.get(piece.get("id"), {})
            if item.get("setId") != set_id:
                continue
            if item.get("itemEffects") or item.get("pseudoStats"):
                raise ValueError(f"Cannot isolate set membership: {piece}")
            clone = {k: deepcopy(item[k]) for k in ("name", "type", "armorType", "classAllowlist", "scalingOptions") if k in item}
            clone["id"] = 90000000 + piece["id"]
            if clone["id"] in native:
                raise ValueError("Surrogate ID collision")
            unit.setdefault("database", {}).setdefault("items", []).append(clone)
            piece["id"] = clone["id"]
        no_set = simulate(neutral, parent, profile, work, warrior_rotation)
        difference, width = paired(base["samples"], no_set["samples"], 1.96)
        proof[str(set_id)] = {"profile": profile, "source": SET_FILES[set_id],
                              "sourceSha256": batch.digest(source / SET_FILES[set_id]),
                              "active": base, "noSet": no_set, "dpsDelta": difference, "halfWidth": width,
                              "inactive3p": INACTIVE_THREE.get(set_id)}
    status = {}
    with ThreadPoolExecutor(max_workers=workers) as pool:
        pending = {pool.submit(measure, parent, name, rec["reference"], 16, work,
                               warrior_rotation=bool(plan.get("warriorRotation"))): name
                   for name, rec in plan["profiles"].items()}
        for future in as_completed(pending):
            name = pending[future]
            row = future.result()
            status[name] = {"requestSha256": row["requestSha256"], "dps": row["mean"]}
            if name.startswith("ROGUE-1-") and not any(row["actions"].get(str(s), 0) > 0 for s in (399956, 1241582, 1241584)):
                status[name]["rotationLimit"] = "No Mutilate damage in the scheduled Assassination outfit"
    result = {"signature": plan["signature"], "setProof": proof, "profiles": status}
    batch.save(work / "pilot.json.gz", result)
    return result


def menu_for(rec, pos):
    # Include set competitors absent from the first six ordinary alternatives.
    by_variant = {}
    for row in [*rec["menus"][str(pos)], *(g[pos] for g in rec["trials"].values())]:
        clean = {k: v for k, v in row.items() if k != "enchant"}
        by_variant[variants([clean])] = clean
    return list(by_variant.values())


def neighbours(winner, rec, db, side, native):
    trials = {}
    positions = set(rec["targets"]) | {i for i in POSITIONS if winner[i] != rec["reference"][i]}
    for pos in sorted(positions):
        for item in menu_for(rec, pos):
            add_trial(trials, equip(winner, {pos: item}), db, side, native)
    return trials


def run(plan, parent, work, workers, export_path=EXPORT):
    maximum = 8 if plan.get("contextOnly") or plan.get("warriorRotation") else 4
    if not 1 <= workers <= maximum:
        raise ValueError(f"Choose one to {maximum} single-threaded workers")
    focus_work = focus.WORK / "warrior" if plan.get("warriorRotation") else focus.WORK
    focus_plan = batch.read(focus_work / "plan.json.gz")
    if (digest({k: v for k, v in focus_plan.items() if k != "signature"}) != plan["focusPlan"]
            or focus_plan["signature"] != plan["focusPlan"]):
        raise ValueError("Focus evidence has moved to another plan")
    reuse = reusable(parent)
    db = fdb.load(batch.BUILD / "cache/ForeverDB")
    native = {i["id"]: i for i in batch.read(Path(parent["engine"]).parent / "db.json")["items"]}
    trials = {name: dict(rec["trials"]) for name, rec in plan["profiles"].items() if not rec["referenceLimits"]
              and not (name.startswith(("WARRIOR-1-", "WARRIOR-2-")) and not plan.get("warriorRotation"))}
    measured = {name: {} for name in trials}
    for generation in range(1, 25):
        todo = [(name, key, gear) for name, choices in trials.items()
                for key, gear in choices.items() if key not in measured[name]]
        if not todo:
            break
        # Give the concurrent focus campaign time to complete exactly shared cases.
        todo.sort(key=lambda t: digest(dict(profile=t[0], gear=t[2], condition=["generic", 0])) in focus_plan["cases"])
        print(f"Stage {generation}: {len(todo)} requested outfits", flush=True)
        with ThreadPoolExecutor(max_workers=workers) as pool:
            tasks = {pool.submit(measure, parent, name, gear, plan["iterations"], work, reuse, focus_plan,
                                 bool(plan.get("warriorRotation"))):
                     (name, key) for name, key, gear in todo}
            for idx, future in enumerate(as_completed(tasks), 1):
                name, key = tasks[future]
                measured[name][key] = future.result()
                if idx % 20 == 0 or idx == len(todo):
                    count = sum(map(len, measured.values()))
                    batch.save(work / "status.json", {"signature": plan["signature"], "stage": generation,
                               "stageComplete": idx, "stageTotal": len(todo), "completed": count})
                    print(f"Stage {generation}: {idx}/{len(todo)} ({count} total)", flush=True)
        for name, rows in measured.items():
            rec = plan["profiles"][name]
            best = max(rows, key=lambda k: (rows[k]["mean"], k))
            trials[name].update(neighbours(trials[name][best], rec, db, name[-1], native))
    else:
        raise ValueError("Single-slot neighbours did not stabilize")
    inactive = {}
    for name in trials:
        if not name.startswith("HUNTER-4-"):
            continue
        opts = player(parent["profiles"][name]["request"])["hunter"]["options"]["classOptions"]
        if opts.get("petType", 0) not in (0, "PetNone"):
            continue
        # PetNone=0 in hunter.proto. The two reissue effects affect only pet armor/health.
        inactive[name] = {str(item) for item, spell in ((226886, 27225), (226887, 27038))
                          if [e["buffId"] for e in native[item].get("itemEffects", [])] == [spell]}
    return review(plan, work, trials, measured, native, export_path, inactive)


def assess(rec, trials, rows, issues):
    best = max(rows, key=lambda k: (rows[k]["mean"], k))
    winner = trials[best]
    reference = rec["reference"]
    changed = {i for i in POSITIONS if winner[i] != reference[i]}
    targets = set(rec["targets"]) | changed
    # Allows every possible post-selection contrast in the underlying four-slot menu.
    # This includes the adaptive choice of the best observed outfit and its neighbours.
    max_outfits = math.prod(len(menu_for(rec, pos)) for pos in POSITIONS)
    critical = NormalDist().inv_cdf(1 - 0.05 / max(2, max_outfits * (max_outfits - 1)))
    alternatives = {}
    for k, row in rows.items():
        if k == best:
            continue
        delta, width = paired(rows[best]["samples"], row["samples"], critical)
        alternatives[k] = dict(delta=round(delta, 8), halfWidth=round(width, 8), resolved=delta > width,
                               positions=[i for i in POSITIONS if trials[k][i] != winner[i]])
    valid = {pos for pos in targets if any(pos in x["positions"] for x in alternatives.values()) and
             all(x["resolved"] for x in alternatives.values() if pos in x["positions"])}
    problems = {}
    for gear in trials.values():
        problems.update(model_limits(gear, issues))
    # Apply a changed ensemble atomically. An overlapping changed position must
    # never hitch a ride on a different position's conclusive comparison.
    export = sorted(valid) if changed <= valid and not problems else []
    return dict(referenceKey=rec["referenceKey"], winner=best, changed=sorted(changed), validated=export,
                alternatives=alternatives, modelLimits=problems, critical=critical)


def direct_competitors(rec, trials, rows, critical):
    baseline = rows[rec["referenceKey"]]
    reference = rec["reference"]
    result = {}
    for pos in rec["targets"]:
        rivals = []
        for key, gear in trials.items():
            if gear[pos] == reference[pos] or any(a != b for i, (a, b) in enumerate(zip(gear, reference, strict=True))
                                                   if i != pos):
                continue
            delta, width = paired(baseline["samples"], rows[key]["samples"], critical)
            rivals.append(dict(item=gear[pos]["id"], suffix=gear[pos].get("randomSuffix", 0), case=key,
                               dps=round(rows[key]["mean"], 4), tierMinusRival=round(delta, 4),
                               halfWidth=round(width, 4), result="ahead" if delta > width else
                               "behind" if delta < -width else "unresolved"))
        result[str(pos)] = dict(tier=reference[pos]["id"], dps=round(baseline["mean"], 4),
                                rivals=sorted(rivals, key=lambda x: -x["dps"]))
    return result


def review(plan, work, trials, measured, native, export_path=EXPORT, inactive=None):
    audit, outfits, states = {}, [], Counter()
    for name, rec in plan["profiles"].items():
        if name not in trials:
            reason = rec["referenceLimits"] or {"rotation": ["External armor debuff blocked the specialization attack"]}
            audit[name] = dict(referenceLimits=reason, targets=rec["targets"])
            continue
        rows = measured[name]
        ignored = (inactive or {}).get(name, set())
        result = assess(rec, trials[name], rows, {k: v for k, v in plan["issues"].items() if k not in ignored})
        if ignored:
            result["inactivePetDefenses"] = sorted(ignored)
        result["evidence"] = {key: dict(gear=trials[name][key], request=row["requestSha256"], mean=row["mean"],
                                        reusedFocus=row.get("reusedFocus"), reusedParentJob=row.get("reusedParentJob"))
                              for key, row in rows.items()}
        for row in rows.values():
            states["focus" if row.get("reusedFocus") else "parent" if "reusedParentJob" in row else "new"] += 1
        audit[name] = result
        if result["validated"] and not plan.get("contextOnly"):
            outfits.append(projection(name, rec["reference"], trials[name][result["winner"]], result["validated"]))
    detail = dict(plan=plan["signature"], profiles=audit, counts=dict(states))
    batch.save(work / "comparisons.json.gz", detail)
    result = dict(revision=UPDATE_REVISION, plan=plan["signature"], iterations=plan["iterations"], seed=plan["seed"],
                  protocol="Paired DPS on neutral level-63 boss; four Tier 1 slots; six displayed alternatives and all set thresholds.",
                  modelLimits={k: v["referenceLimits"] for k, v in audit.items() if "referenceLimits" in v},
                  evidence=digest(detail), counts=dict(states), outfits=outfits)
    if plan.get("contextOnly"):
        result["contexts"] = []
        for name, rec in plan["profiles"].items():
            if name not in trials:
                continue
            summary = audit[name]
            winner = trials[name][summary["winner"]]
            rows = measured[name]
            partial = bool(summary["modelLimits"])
            result["contexts"].append(dict(
                profile=name, replacements=rec["replacements"], reference=rec["reference"], winner=winner,
                targets=rec["targets"], referenceDps=rows[rec["referenceKey"]]["mean"],
                winnerDps=rows[summary["winner"]]["mean"], coveredComparisons=len(rows)-1,
                positions=summary["validated"], modelLimits=summary["modelLimits"], conditional=True,
                inactivePetDefenses=summary.get("inactivePetDefenses", []),
                directCompetitors=direct_competitors(rec, trials[name], rows, summary["critical"]),
                overlaps=sum(not v["resolved"] for v in summary["alternatives"].values()),
                coverage="partial" if partial else "measured"))
    batch.save(export_path, result)
    print(f"{dict(states)}; {len(outfits)} eligible outfit projections", flush=True)
    return result


def projection(name, reference, winner, positions):
    row = dict(profile=name, reference=focus.ids(reference), winner=focus.ids(winner), positions=positions)
    if any(p.get("randomSuffix") for gear in (winner, reference) for p in gear):
        row["referenceSuffixes"] = [p.get("randomSuffix", 0) for p in reference]
        row["winnerSuffixes"] = [p.get("randomSuffix", 0) for p in winner]
    return row


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("command", choices=["prepare", "pilot", "run"])
    parser.add_argument("--workers", type=int, default=4, choices=range(1, 9))
    parser.add_argument("--warriors", action="store_true", help="Only the corrected Arms/Fury APL on the current addon snapshot")
    parser.add_argument("--work", type=Path, default=WORK)
    args = parser.parse_args()
    work = args.work
    with batch.locked(work):
        parent = read_parent()
        if args.command == "prepare":
            plan = make_plan(parent, focus.WORK / "warrior" if args.warriors else focus.WORK)
            if args.warriors:
                plan["profiles"] = {k: v for k, v in plan["profiles"].items()
                                    if k.startswith(("WARRIOR-1-", "WARRIOR-2-"))}
                plan["warriorRotation"] = batch.digest(Path(warrior.__file__))
                plan.pop("signature")
                plan["signature"] = digest(plan)
            path = work / "plan.json.gz"
            if path.exists() and batch.read(path)["signature"] != plan["signature"]:
                raise ValueError("The live inventory differs from the signed plan; select another directory")
            batch.save(path, plan)
        else:
            plan = batch.read(work / "plan.json.gz")
            if (plan["signature"] != digest({k: v for k, v in plan.items() if k != "signature"})
                    or plan["parent"] != parent["signature"] or plan["itemModel"] != batch.digest(Path(correction.__file__))
                    or (plan.get("warriorRotation") and plan["warriorRotation"] != batch.digest(Path(warrior.__file__)))):
                raise ValueError("Invalid signed plan or item reconciliation")
            if args.command == "pilot":
                pilot(plan, parent, work, args.workers)
            else:
                activation = batch.read(work / "pilot.json.gz")
                if activation["signature"] != plan["signature"] or any(
                        proof["active"]["samples"] == proof["noSet"]["samples"] for proof in activation["setProof"].values()):
                    raise ValueError("Set activation was not demonstrated with the signed equipment")
                target = EXPORT.with_name("raid_dps_tier_warrior.json") if plan.get("warriorRotation") else EXPORT
                run(plan, parent, work, args.workers, target)


if __name__ == "__main__":
    main()
