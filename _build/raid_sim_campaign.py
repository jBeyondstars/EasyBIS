"""Prepare, pilot, run, resume, and inspect a fixed Phase 1 single-boss campaign."""
import argparse
from collections import Counter
from contextlib import contextmanager
from copy import deepcopy
import gzip
import hashlib
from itertools import zip_longest
import json
import math
import os
from pathlib import Path
import statistics
import subprocess
import sys
import tempfile
import time
import zipfile

import fdb
import ladders
import phases
import raid_launch
from raid_sim_items import simulation_item
from raid_sim_profiles import ARCHIVE, BUILD, SLOTS, change_item, gear_problem, get_presets, make_profile, player


VERSION = 2
ENGINE_REV = "362ce26ac4fd1389f65feac5bfdb630131fbfbd9"
VERIFIED_CLI_SHA = "2a657b9d14a8be5df215310549d42d96aec29302aa380064056a6d4dc5016e59"
# SHA-256 of the Git blob contents, in the LF form committed by WoWSims.
NATIVE_SHA = "fbfc9c8e0bc01be84a5d32e4d5c3bde9d8aebe7d60f8ee34ea50e674e0b1e1a4"
WORK = BUILD / f"cache/raid-phase1-20261210-{ENGINE_REV[:8]}"
ENGINE_DIR = BUILD / f"cache/wowsims-{ENGINE_REV[:8]}"
SEED = 19841210
PRIORITY_WEAPONS = {"WARRIOR-2": "off", "PALADIN-3": "main", "SHAMAN-2": "main"}


def encode(value):
    return json.dumps(value, separators=(",", ":"), sort_keys=True, allow_nan=False).encode("utf-8")


def digest(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def verify_engine(path, revision=ENGINE_REV):
    """Accept an unmodified official CLI for the pinned commit, across platforms and compiler versions."""
    sha = digest(path)
    if revision == ENGINE_REV and sha == VERIFIED_CLI_SHA:
        return sha
    meta = subprocess.run(["go", "version", "-m", str(path.resolve())], capture_output=True,
                          text=True, check=True, timeout=30)
    rows = [line.strip().split("\t") for line in meta.stdout.splitlines()[1:]]
    settings = dict(row[1].split("=", 1) for row in rows
                    if len(row) == 2 and row[0] == "build" and "=" in row[1])
    if (["path", "github.com/wowsims/forever/cmd/wowsimcli"] not in rows
            or settings.get("vcs.revision") != revision or settings.get("vcs.modified") != "false"
            or "with_db" not in settings.get("-tags", "").split(",")):
        raise ValueError(f"Expected clean official WoWSims CLI {revision}, built with the with_db tag")
    return sha


def save(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    raw = encode(data)
    if path.suffix == ".gz":
        raw = gzip.compress(raw, 4, mtime=0)
    with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as out:
        tmp = Path(out.name)
        out.write(raw)
        out.flush()
        os.fsync(out.fileno())
    # A status reader can briefly hold the destination without Windows delete sharing.
    for attempt in range(8):
        try:
            os.replace(tmp, path)
            break
        except PermissionError:
            if os.name != "nt" or attempt == 7:
                tmp.unlink(missing_ok=True)
                raise
            time.sleep(0.02 * (attempt + 1))


def read(path):
    raw = path.read_bytes()
    return json.loads(gzip.decompress(raw) if path.suffix == ".gz" else raw)


@contextmanager
def locked(work):
    work.mkdir(parents=True, exist_ok=True)
    with (work / "writer.lock").open("a+b") as lock:
        lock.seek(0)
        if os.name == "nt":
            import msvcrt
            msvcrt.locking(lock.fileno(), msvcrt.LK_NBLCK, 1)
        else:
            import fcntl
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        try:
            yield
        finally:
            lock.seek(0)
            if os.name == "nt":
                msvcrt.locking(lock.fileno(), msvcrt.LK_UNLCK, 1)
            else:
                fcntl.flock(lock, fcntl.LOCK_UN)


def select_entries(slots, side, phase):
    flt = (side, False, False, phase, False, None)
    rows = ladders.visible_slots(slots, flt)
    return {slot: list(dict.fromkeys(e.shown(side) for e in entries if e.shown(side)))
            for slot, entries in rows.items()}


def reference(request, role, db, side, native, pre):
    """Keep archived gear, correcting faction twins. Fill empty slots with eligible pre-raid gear."""
    gear = player(request)["equipment"]["items"]
    gear.extend({} for _ in range(len(SLOTS) - len(gear)))
    changes = []
    original = deepcopy(gear)
    for pos, piece in enumerate(original):
        item = db.items.get(piece.get("id"), {})
        if (piece.get("id") not in native or item.get("side", "") not in ("", side)
                or (item and phases.item_phase(item) > 0)):
            gear[pos] = {}
    for pos, slot in enumerate(SLOTS):
        old = original[pos].get("id", 0)
        meta = db.items.get(old, {})
        if slot == "off" and db.gear.get(gear[14].get("id"), {}).get("inv") == 17:
            gear[pos] = {}
            continue
        if gear[pos].get("id"):
            continue
        gear[pos] = {}
        choices = ([meta["twin"]] if meta.get("twin") else []) + pre.get(slot, [])
        for item in choices:
            if item not in native or item in (gear[i].get("id") for i, s in enumerate(SLOTS) if s == slot):
                continue
            trial, issue = change_item(gear, pos, item, db, side, pre)
            if not issue:
                gear[pos] = trial[pos]
                if pos in (14, 15):
                    gear[14:16] = trial[14:16]
                break
        if old != gear[pos].get("id", 0):
            changes.append([pos, old, gear[pos].get("id", 0)])
    issue = gear_problem(gear, db, side)
    if issue:
        raise ValueError(f"{side}: reference outfit: {issue}")
    return changes


def item_pool(slots, side, current, universe, include_raid_contexts=False):
    by_slot = {}
    flt = (side, False, False, 1, False, None)
    for slot, ladder in slots.items():
        sources = [ladder, getattr(ladder, "options", ()), *getattr(ladder, "contexts", {}).values()]
        if include_raid_contexts:
            sources += [getattr(ladder, "raid", ()), *getattr(ladder, "raid_contexts", {}).values()]
        eligible = {entry.shown(side) for group in sources for entry in group if entry.passes(flt)}
        by_slot[slot] = sorted(eligible & universe | set(current[slot][:3]))
    return by_slot


def creature_types(ui_item, sim_item):
    """UIItem lists the targets of effects; SimItem also has target-specific stat buckets."""
    conditional = set(ui_item.get("mobTypes", ()))
    for row in sim_item.get("scalingOptions", {}).get("0", {}).get("mobTypeStats", ()):
        conditional.update(row["mobTypes"])
    return conditional - {0}


def healer_weapon_enchant(gear, db):
    main = gear[14]
    inv = db.gear.get(main.get("id"), {}).get("inv")
    if inv in (13, 21, 17):
        main["enchant"] = 8212 if inv == 17 else 8216


def schedule_jobs(plan):
    priority = {spec: n for n, spec in enumerate(PRIORITY_WEAPONS)}
    by_profile = {k: [] for k in sorted(plan["profiles"], key=lambda k: (priority.get(k.rsplit("-", 1)[0], 3), k))}
    baselines = {}
    for job in plan["jobs"]:
        if job["kind"] == "baseline":
            baselines[job["profile"], job["mob"]] = job
        else:
            by_profile[job["profile"]].append(job)

    ordered = []

    def enqueue(job):
        baseline = baselines.pop((job["profile"], job["mob"]), None)
        if baseline:
            ordered.append(baseline)
        ordered.append(job)

    weapons, remaining = [], []
    for profile, rows in by_profile.items():
        rows.sort(key=lambda j: (bool(j.get("blocked")), j["kind"] != "launch", bool(j["issues"]),
                                 j["mob"] != 0, j["pos"] not in (14, 15), j["pos"], j["item"]))
        if rows:
            enqueue(rows[0])
        weapon_slot = PRIORITY_WEAPONS.get(profile.rsplit("-", 1)[0])
        focused, other = [], []
        for job in rows[1:]:
            if weapon_slot == SLOTS[job["pos"]] and job["mob"] == 0:
                focused.append(job)
            else:
                other.append(job)
        weapons.append(focused)
        remaining.append(other)
    for queues in (weapons, remaining):
        for batch in zip_longest(*queues):
            for job in batch:
                if job is not None:
                    enqueue(job)
        if queues is weapons:
            plan["firstWeaponReview"] = {"through": len(ordered), "slots": PRIORITY_WEAPONS}
    ordered.extend(baselines.values())
    plan["jobs"] = ordered
    for index, job in enumerate(ordered):
        job["id"] = index


def prepare(work, args, *, revision=ENGINE_REV, native_sha=NATIVE_SHA, added_on=None):
    target = work / "plan.json.gz"
    if target.exists():
        raise ValueError("This directory already has an immutable campaign plan. Use run to resume it.")
    if args.iterations < 2:
        raise ValueError("At least two iterations required")
    engine_sha = verify_engine(args.engine, revision)
    if hashlib.sha256(args.native_db.read_bytes().replace(b"\r\n", b"\n")).hexdigest() != native_sha:
        raise ValueError("The UI database does not match the pinned native simulator")
    native = {i["id"]: i for i in read(args.native_db)["items"]}
    db = fdb.load(args.forever_db)
    snap = raid_launch.read()["items"]
    direct = {int(i) for i, row in snap.items() if "gear" in row}
    targets = {i for i in direct if snap[str(i)].get("asOf") == added_on} if added_on else direct
    if not targets:
        raise ValueError("No direct equipment matches the requested audit date")
    universe = direct | {i for i in db.gear if i in db.items and phases.item_phase(db.items[i]) == 1}
    presets = get_presets()
    hydration = {str(i): simulation_item(i, native.get(i), snap[str(i)], revision) for i in sorted(direct)}
    plan = {"version": VERSION, "engine": str(args.engine.resolve()), "engineSha256": engine_sha,
            "revision": revision, "nativeSha256": digest(args.native_db), "iterations": args.iterations,
            "archiveSha256": digest(ARCHIVE), "hydration": hydration, "profiles": {}, "jobs": [],
            "universe": sorted(universe), "direct": sorted(direct), "inputs": {}}
    if added_on:
        plan.update(targets=sorted(targets), auditDate=added_on)
    provenance = [*args.forever_db.glob("*.lua"), *(BUILD / "corrections").glob("*.json"),
                  *(BUILD / "aoe").glob("*.json"), *(BUILD / "aoe/rotations").glob("*.json"),
                  *BUILD.glob("*.py")]
    for path in sorted(provenance):
        plan["inputs"][str(path.relative_to(BUILD) if path.is_relative_to(BUILD) else path)] = digest(path)
    seen = set()
    with zipfile.ZipFile(ARCHIVE) as archive:
        for cls, data in sorted(db.classes.items()):
            for index in sorted(data["specs"]):
                slots = {s: ladders.full_ladder(db, cls, index, "pve", s) for s, _ in ladders.SLOTS}
                for side in ("a", "h"):
                    profile = f"{cls}-{index}-{side}"
                    request, meta = make_profile(archive, cls, index, side, presets[cls, index])
                    pre = select_entries(slots, side, 0)
                    current = select_entries(slots, side, 1)
                    meta["referenceChanges"] = reference(request, meta["role"], db, side, native, pre)
                    if added_on and meta["role"] == "healer":
                        healer_weapon_enchant(player(request)["equipment"]["items"], db)
                    meta["request"] = request
                    plan["profiles"][profile] = meta
                    base = player(request)["equipment"]["items"]
                    choices = item_pool(slots, side, current, universe, include_raid_contexts=bool(added_on))
                    weapon_slot = PRIORITY_WEAPONS.get(f"{cls}-{index}")
                    if weapon_slot:
                        choices[weapon_slot] = sorted(set(choices[weapon_slot]) | set(pre[weapon_slot][:3]))
                    # The ordinary ladder has no generic damage score for the Eye's elemental-only bonus.
                    if data["specs"][index]["role"] in ("Ranged DPS", "Caster DPS", "Healer") or cls in ("PALADIN", "SHAMAN", "WARLOCK", "MAGE", "PRIEST", "DRUID"):
                        choices["trinket"] = sorted(set(choices["trinket"]) | {278419})
                    relics = {"PALADIN": (279247, 279248), "SHAMAN": (279249,), "DRUID": (279250, 279251)}
                    if cls in relics:
                        choices["ranged"] = sorted(set(choices["ranged"]) | set(relics[cls]))
                    if added_on:
                        # Neither the Undead-only necklace nor the Beast-only libram has a generic EP score.
                        if 278504 in targets:
                            choices["neck"] = sorted(set(choices["neck"]) | {278504})
                        if cls == "PALADIN" and 278278 in targets:
                            choices["ranged"] = sorted(set(choices["ranged"]) | {278278})
                        choices = {slot: sorted(set(ids) | set(pre[slot][:3]))
                                   for slot, ids in choices.items() if targets.intersection(ids)}
                    jobs = []
                    mobs = {0}
                    for slot, ids in choices.items():
                        positions = [pos for pos, name in enumerate(SLOTS) if name == slot]
                        target_mobs = set()
                        if added_on:
                            for item in targets.intersection(ids):
                                target_mobs.update(creature_types(native.get(item, {}), hydration[str(item)][0]))
                        for item in ids:
                            seen.add(item)
                            problems = []
                            if str(item) in hydration:
                                rec, problems = hydration[str(item)]
                            else:
                                rec = native.get(item, {})
                                if item not in native:
                                    problems = ["No simulator item or audited tooltip"]
                                elif native[item].get("itemEffects") or native[item].get("setId"):
                                    problems = ["Native item effect or set bonus requires verification"]
                            condition = creature_types(native.get(item, {}), rec)
                            if added_on and item not in targets:
                                condition = target_mobs if item in current[slot][:3] + pre[slot][:3] else set()
                            for pos in positions:
                                gear, problem = change_item(base, pos, item, db, side, pre)
                                limit = 1
                                if problem == "unique-equipped category: ArtisansTier":
                                    gear, problem = change_item(base, pos, item, db, side, pre, 2)
                                    limit = 2
                                if added_on and meta["role"] == "healer":
                                    healer_weapon_enchant(gear, db)
                                for mob in sorted({0, *condition}):
                                    mobs.add(mob)
                                    job = {"profile": profile, "pos": pos, "item": item, "mob": mob,
                                           "artisanSlots": limit, "issues": problems,
                                           "kind": "launch" if item in direct else "phase1" if item in universe else "control",
                                           "set": {str(p): rec for p, rec in enumerate(gear) if rec != base[p]}}
                                    if problem or (item not in native and str(item) not in hydration):
                                        job["blocked"] = problem or problems[0]
                                    jobs.append(job)
                    for mob in sorted(mobs):
                        plan["jobs"].append({"profile": profile, "pos": -1, "item": 0, "mob": mob,
                                             "kind": "baseline", "set": {}, "issues": []})
                    plan["jobs"].extend(jobs)
    plan["outsideAllPools"] = sorted(universe - seen)
    if added_on:
        plan["unmatchedTargets"] = sorted(targets - seen)
    schedule_jobs(plan)
    plan["signature"] = hashlib.sha256(encode(plan)).hexdigest()
    (work / ".gitignore").write_text("*\n", encoding="ascii")
    save(target, plan)
    print(f"{len(plan['profiles'])} profiles, {len(plan['jobs'])} comparisons; {len(universe)} items in scope", flush=True)


def supplement(source, native):
    """Select only missing contexts for jobs already admitted to the immutable parent plan."""
    present = {(j["profile"], j["pos"], j["item"], j["mob"]) for j in source["jobs"]}
    original_bases = {(j["profile"], j["mob"]): j for j in source["jobs"] if j["kind"] == "baseline"}
    scenarios, missing, external = set(), [], {}
    for job in source["jobs"]:
        if job["kind"] == "baseline" or job["mob"]:
            continue
        ui = native.get(job["item"], {})
        model = source["hydration"].get(str(job["item"]), [ui])[0]
        for mob in sorted(creature_types(ui, model)):
            profile = job["profile"]
            if (profile, job["pos"], job["item"], mob) in present:
                continue
            if (profile, mob) not in scenarios:
                scenarios.add((profile, mob))
                if (profile, mob) in original_bases:
                    external.setdefault(profile, {})[str(mob)] = original_bases[profile, mob]
                else:
                    template = original_bases[profile, 0]
                    missing.append({**template, "mob": mob, "parentTemplate": template["id"]})
            missing.append({**job, "mob": mob, "parentTemplate": job["id"]})
    for index, job in enumerate(missing):
        job["id"] = index
    plan = {key: value for key, value in source.items()
            if key not in ("signature", "profiles", "jobs", "firstWeaponReview", "outsideAllPools")}
    plan.update(parentSignature=source["signature"], externalBaselines=external, jobs=missing,
                profiles={key: source["profiles"][key] for key in sorted({s[0] for s in scenarios})})
    return plan


def prepare_supplement(work, args):
    if (work / "plan.json.gz").exists():
        raise ValueError("This output directory already has an immutable campaign plan")
    source = read(args.parent / "plan.json.gz")
    if source.get("parentSignature") or source["revision"] != ENGINE_REV or source["version"] != VERSION:
        raise ValueError("Expected the primary plan for the pinned engine")
    if hashlib.sha256(encode({k: v for k, v in source.items() if k != "signature"})).hexdigest() != source["signature"]:
        raise ValueError("The parent plan no longer matches its signature")
    if (digest(Path(source["engine"])) != source["engineSha256"] or
            hashlib.sha256(args.native_db.read_bytes().replace(b"\r\n", b"\n")).hexdigest() != NATIVE_SHA):
        raise ValueError("Supplement requires the same pinned engine and native database")
    plan = supplement(source, {i["id"]: i for i in read(args.native_db)["items"]})
    if not plan["jobs"]:
        raise ValueError("The parent already includes all creature-specific comparisons")
    plan.update(parentDirectory=str(args.parent.resolve()), supplementCodeSha256=digest(Path(__file__)))
    plan["signature"] = hashlib.sha256(encode(plan)).hexdigest()
    (work / ".gitignore").write_text("*\n", encoding="ascii")
    save(work / "plan.json.gz", plan)
    print(f"{len(plan['jobs'])} supplemental jobs, {sum(map(len, plan['externalBaselines'].values()))} reused baselines")


def request_for(plan, job, iterations):
    req = deepcopy(plan["profiles"][job["profile"]]["request"])
    gear = player(req)["equipment"]["items"]
    for pos, piece in job["set"].items():
        gear[int(pos)] = piece
    records = {p["id"]: plan["hydration"][str(p["id"])][0] for p in gear if str(p.get("id")) in plan["hydration"]}
    if records:
        database = player(req).setdefault("database", {})
        old = {row["id"]: row for row in database.get("items", ())}
        database["items"] = list((old | records).values())
    req["simOptions"] = {"iterations": iterations, "randomSeed": str(SEED), "saveAllValues": True}
    if job["mob"]:
        req["encounter"]["targets"][0]["mobType"] = job["mob"]
    return req


def check_result(out, meta, n):
    if out.get("error") or out.get("iterationsDone") != n:
        raise ValueError(f"Native simulator returned {out.get('error')} after {out.get('iterationsDone')}/{n} iterations")
    unit = out["raidMetrics"]["parties"][0]["players"][0]
    metrics = {"dps": ("dps",), "tank": ("dtps", "threat"), "healer": ("hps",)}[meta["role"]]
    result = {}
    for metric in metrics:
        values = unit[metric]["allValues"]
        if len(values) != n or not all(math.isfinite(x) for x in values) or statistics.mean(values) <= 0:
            raise ValueError(f"No valid positive {metric} measurement")
        result[metric] = values
    if meta["petRequired"] and not any(p.get("dps", {}).get("avg", 0) > 0 for p in unit["pets"]):
        raise ValueError("Beast Mastery pet did not deal damage")
    if meta["healSpell"]:
        if not any(a["id"].get("spellId") == meta["healSpell"] and any(t.get("healing", 0) > 0 for t in a["targets"])
                   for a in unit["actions"]):
            raise ValueError(f"Assigned healing spell {meta['healSpell']} did not heal the tank")
    if meta["survivalRanged"]:
        if not any(a["id"].get("spellId") in (14287, 14295, 2643, 13555) and any(t.get("damage", 0) > 0 for t in a["targets"])
                   for a in unit["actions"]):
            raise ValueError("Ranged Survival shot did not deal damage")
    return result


def comparisons(values, base):
    result = {}
    for metric, samples in values.items():
        delta = [v - b for v, b in zip(samples, base[metric], strict=True)]
        result[metric] = {"mean": statistics.mean(samples), "delta": statistics.mean(delta),
                          "pairedSE": statistics.stdev(delta) / math.sqrt(len(delta))}
    return result


class InvalidMeasurement(ValueError):
    """Keep the CLI response when a profile fails an activity or completeness check."""

    def __init__(self, reason, evidence):
        super().__init__(str(reason))
        self.evidence = evidence


def execute(work, plan, job, n):
    req = request_for(plan, job, n)
    with tempfile.TemporaryDirectory(dir=work) as tmp:
        source, dest = Path(tmp) / "in.json", Path(tmp) / "out.json"
        source.write_bytes(encode(req))
        flags = (subprocess.BELOW_NORMAL_PRIORITY_CLASS | subprocess.CREATE_NO_WINDOW) if os.name == "nt" else 0
        cmd = [plan["engine"], "sim", "--infile", str(source), "--outfile", str(dest)]
        process = subprocess.run(cmd, capture_output=True, timeout=600, creationflags=flags,
                                 env={**os.environ, "GOMAXPROCS": "1"})
        if process.returncode or not dest.exists():
            raise RuntimeError(f"CLI exit {process.returncode}: {(process.stderr + process.stdout)[-1400:].decode(errors='replace')}")
        out = read(dest)
    evidence = {"native": out, "requestSha256": hashlib.sha256(encode(req)).hexdigest()}
    try:
        evidence["samples"] = check_result(out, plan["profiles"][job["profile"]], n)
    except (ValueError, KeyError) as err:
        raise InvalidMeasurement(err, evidence) from err
    return evidence


def job_path(work, stage, job):
    return work / stage / job["profile"] / f"{job['id']}.json.gz"


def report(work, plan, stage, counts, current, state, total=None):
    result = {"stage": stage, "state": state, "pid": os.getpid(), "updated": time.time(),
              "signature": plan["signature"], "total": total if total is not None else (
                  len(plan["jobs"]) if stage == "results" else len(plan["profiles"])),
              "counts": dict(counts), "current": current}
    save(work / (stage + "-status.json"), result)
    return result


def review(work, plan, source):
    """Export the available deltas with eligibility notes; never install a ranking."""
    catalog = fdb.load(source)
    rows = []
    for job in plan["jobs"]:
        path = job_path(work, "results", job)
        if not path.exists():
            continue
        checkpoint = read(path)
        if checkpoint["signature"] != plan["signature"]:
            raise ValueError(f"Stale evidence {path}")
        flags = list(job["issues"])
        reference_gear = player(plan["profiles"][job["profile"]]["request"])["equipment"]["items"]
        for position, replacement in job["set"].items():
            pos = int(position)
            if pos not in (14, 15, 16) or not replacement.get("id"):
                continue
            enchant = reference_gear[pos].get("enchant")
            if enchant and enchant != replacement.get("enchant"):
                flags.append(f"Weapon enchant {enchant} changed in {SLOTS[pos]} slot; verify comparable enchants")
        if "r" in catalog.items.get(job["item"], {}).get("flags", ""):
            flags.append("Specific random suffix must be verified before ranking")
        if (job["profile"].startswith("ROGUE-1-") and job["pos"] in (14, 15)
                and catalog.gear.get(job["item"], {}).get("kind") != "2.15"):
            flags.append("Assassination's Mutilate rotation requires daggers in both hands")
        if job["mob"]:
            flags.append("Applies only to the recorded creature type")
        if job.get("artisanSlots") == 2:
            flags.append("Requires the second Artisan's Tier slot")
        metrics = checkpoint.get("metrics", {})
        record = {"job": job["id"], "profile": job["profile"], "kind": job["kind"], "slotIndex": job["pos"],
                  "item": job["item"], "mob": job["mob"], "appliedGearChanges": job["set"],
                  "state": checkpoint["state"], "metrics": metrics,
                  "requiresReview": bool(flags) or checkpoint["state"] != "measured",
                  "notes": flags, "file": str(path.relative_to(work))}
        if checkpoint.get("reason"):
            record["reason"] = checkpoint["reason"]
        rows.append(record)
    target = work / "evidence.json.gz"
    save(target, {"plan": plan["signature"], "engine": plan["engineSha256"], "iterations": plan["iterations"],
                  "checkedJobs": len(rows), "total": len(plan["jobs"]), "rows": rows})
    print(f"{len(rows)} checkpoints available for review: {target}", flush=True)


def run(work, plan, pilot, pause, limit, retry_errors=False):
    if plan["revision"] != ENGINE_REV or plan["version"] != VERSION:
        raise ValueError("Archived simulator campaign. Prepare a fresh plan in a separate directory for the current engine.")
    if digest(Path(plan["engine"])) != plan["engineSha256"]:
        raise ValueError("The simulation binary has changed since preparation")
    if "parentSignature" in plan:
        return run_supplement(work, plan, pilot, pause, limit, retry_errors)
    stage = "pilot" if pilot else "results"
    jobs = [j for j in plan["jobs"] if j["kind"] == "baseline" and not j["mob"]] if pilot else plan["jobs"]
    counts = Counter()
    bases = {}
    pilots = {}
    baseline_jobs = {j["profile"]: j for j in plan["jobs"] if j["kind"] == "baseline" and not j["mob"]}
    if not pilot:
        for key, job in baseline_jobs.items():
            path = job_path(work, "pilot", job)
            if not path.exists():
                raise ValueError("Pilot all profiles before the campaign")
            pilots[key] = read(path)
    n = 8 if pilot else plan["iterations"]
    new = 0
    for job in jobs:
        profile = job["profile"]
        base_key = profile, job["mob"]
        path = job_path(work, stage, job)
        row = read(path) if path.exists() else None
        if row:
            if row["signature"] != plan["signature"] or row["iterations"] != n:
                raise ValueError(f"Stale checkpoint {path}")
            if retry_errors and (row["state"] == "error" or (
                    row["state"] == "blocked" and row.get("reason", "").startswith(("Matching baseline", "Profile pilot:")))):
                row = None
        if row is None:
            if limit is not None and new >= limit:
                break
            report(work, plan, stage, counts, job["id"], "running")
            row = {"signature": plan["signature"], "iterations": n, "job": job["id"], "profile": profile}
            why = job.get("blocked")
            if not pilot and pilots[profile]["state"] != "measured":
                why = f"Profile pilot: {pilots[profile].get('reason', 'failed')}"
            if not why and job["kind"] != "baseline" and not bases.get(base_key):
                why = "Matching baseline unavailable"
            if why:
                row.update(state="blocked", reason=why)
            else:
                try:
                    evidence = execute(work, plan, job, n)
                    samples = evidence.pop("samples")
                    row.update(evidence)
                    row.update(state="partial" if job["issues"] else "measured", issues=job["issues"],
                               metrics=comparisons(samples, bases.get(base_key) or samples))
                except InvalidMeasurement as err:
                    row.update(err.evidence)
                    row.update(state="error", reason=str(err)[:2000])
                except (ValueError, KeyError, OSError, RuntimeError, subprocess.SubprocessError) as err:
                    row.update(state="error", reason=str(err)[:2000])
            save(path, row)
            new += 1
            if row["state"] in ("partial", "measured"):
                time.sleep(pause)
        if job["kind"] == "baseline" and row["state"] == "measured":
            bases[base_key] = check_result(row["native"], plan["profiles"][profile], n)
        counts[row["state"]] += 1
    state = "processed" if sum(counts.values()) == len(jobs) else "paused"
    print(json.dumps(report(work, plan, stage, counts, None, state), indent=2), flush=True)


def run_supplement(work, plan, pilot, pause, limit, retry_errors):
    parent = Path(plan["parentDirectory"])
    origin = read(parent / "plan.json.gz")
    if origin["signature"] != plan["parentSignature"]:
        raise ValueError("Parent comparison manifest has changed")
    stage, n = ("pilot", 8) if pilot else ("results", plan["iterations"])
    jobs = [j for j in plan["jobs"] if j["kind"] != "baseline"] if pilot else plan["jobs"]
    counts, pending = Counter(), []
    bases, pilots = {}, {}
    if not pilot:
        for job in jobs:
            if job["kind"] == "baseline":
                continue
            path = job_path(work, "pilot", job)
            if not path.exists():
                raise ValueError("Pilot all supplemental item-target variants first")
            proof = read(path)
            if proof["signature"] != plan["signature"] or proof["iterations"] != 8:
                raise ValueError(f"Stale pilot checkpoint {path}")
            pilots[job["id"]] = proof

    def finish(row, job):
        key = job["profile"], job["mob"]
        if key not in bases:
            ext = plan["externalBaselines"].get(job["profile"], {}).get(str(job["mob"]))
            if not ext:
                return False
            path = job_path(parent, "results", ext)
            if not path.exists():
                return False
            proof = read(path)
            if (proof["signature"] != origin["signature"] or proof["iterations"] != n or
                    proof["job"] != ext["id"] or proof["profile"] != job["profile"]):
                raise ValueError(f"Invalid parent baseline {path}")
            if proof["state"] == "measured":
                expected = hashlib.sha256(encode(request_for(origin, ext, n))).hexdigest()
                if proof["requestSha256"] != expected:
                    raise ValueError(f"Different baseline input in {path}")
                bases[key] = check_result(proof["native"], plan["profiles"][job["profile"]], n)
            else:
                bases[key] = None
        if bases[key] is None:
            row.update(state="blocked", reason="Matching baseline unavailable")
        else:
            samples = check_result(row["native"], plan["profiles"][job["profile"]], n)
            row.update(state="partial" if job["issues"] else "measured", metrics=comparisons(samples, bases[key]))
        return True

    new = 0
    for job in jobs:
        key = job["profile"], job["mob"]
        path = job_path(work, stage, job)
        row = read(path) if path.exists() else None
        if row and (row["signature"] != plan["signature"] or row["iterations"] != n):
            raise ValueError(f"Stale checkpoint {path}")
        if not row or (retry_errors and row["state"] == "error"):
            if limit is not None and new >= limit:
                break
            report(work, plan, stage, counts, job["id"], "running", len(jobs))
            row = {"signature": plan["signature"], "iterations": n, "job": job["id"],
                   "profile": job["profile"], "issues": job["issues"]}
            why = job.get("blocked")
            proof = pilots.get(job["id"])
            if proof and proof["state"] not in ("measured", "partial"):
                why = f"Target-specific pilot: {proof.get('reason', 'failed')}"
            if why:
                row.update(state="blocked", reason=why)
            else:
                try:
                    ev = execute(work, plan, job, n)
                    samples = ev.pop("samples")
                    row.update(ev)
                    if pilot or job["kind"] == "baseline":
                        row.update(state="partial" if job["issues"] else "measured",
                                   means={k: statistics.mean(v) for k, v in samples.items()})
                    else:
                        row["state"] = "awaiting-reference"
                        finish(row, job)
                except InvalidMeasurement as err:
                    row.update(err.evidence)
                    row.update(state="error", reason=str(err)[:2000])
                except (OSError, RuntimeError, subprocess.SubprocessError) as err:
                    row.update(state="error", reason=str(err)[:2000])
            save(path, row)
            new += 1
            if "native" in row:
                time.sleep(pause)
        if job["kind"] == "baseline":
            bases[key] = check_result(row["native"], plan["profiles"][job["profile"]], n) if row["state"] == "measured" else None
        if row["state"] == "awaiting-reference":
            pending.append(job)
        counts[row["state"]] += 1
    while pending and limit is None:
        report(work, plan, stage, counts, None, "waiting-for-parent-baselines", len(jobs))
        keep = []
        for job in pending:
            ext = plan["externalBaselines"].get(job["profile"], {}).get(str(job["mob"]))
            if ext and not job_path(parent, "results", ext).exists():
                keep.append(job)
                continue
            path = job_path(work, stage, job)
            row = read(path)
            if not finish(row, job):
                raise ValueError(f"No baseline scheduled for {job['profile']} against {job['mob']}")
            save(path, row)
            counts["awaiting-reference"] -= 1
            counts[row["state"]] += 1
        pending = keep
        if pending:
            time.sleep(45)
    state = "processed" if not pending and sum(counts.values()) == len(jobs) else "paused"
    print(json.dumps(report(work, plan, stage, counts, None, state, len(jobs)), indent=2), flush=True)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("command", choices=("prepare", "prepare-supplement", "pilot", "run", "status", "review"))
    parser.add_argument("--work", type=Path)
    parser.add_argument("--parent", type=Path, default=WORK, help="Primary campaign used by prepare-supplement")
    parser.add_argument("--engine", type=Path, default=ENGINE_DIR / ("wowsimcli.exe" if os.name == "nt" else "wowsimcli"))
    parser.add_argument("--native-db", type=Path, default=ENGINE_DIR / "db.json")
    parser.add_argument("--forever-db", type=Path, default=BUILD / "cache/ForeverDB")
    parser.add_argument("--iterations", type=int, default=2000)
    parser.add_argument("--pause", type=float, default=0.25)
    parser.add_argument("--limit", type=int)
    parser.add_argument("--retry-errors", action="store_true", help="Retry failed executions and their dependent checkpoints")
    args = parser.parse_args(argv)
    default = args.parent.with_name(args.parent.name + "-creatures") if args.command == "prepare-supplement" else WORK
    work = (args.work or default).resolve()
    if args.command == "review":
        review(work, read(work / "plan.json.gz"), args.forever_db)
        return
    if args.command == "status":
        plan = read(work / "plan.json.gz")
        for stage in ("pilot", "results"):
            path = work / (stage + "-status.json")
            if path.exists():
                snapshot = read(path)
                if snapshot["current"] is not None:
                    job = plan["jobs"][snapshot["current"]]
                    snapshot["currentComparison"] = {k: job[k] for k in ("profile", "kind", "pos", "item", "mob")}
                done = sum(snapshot["counts"].values())
                snapshot["percentProcessed"] = round(100 * done / snapshot["total"], 2)
                print(json.dumps(snapshot, indent=2))
        return
    with locked(work):
        if args.command == "prepare-supplement":
            prepare_supplement(work, args)
        elif args.command == "prepare":
            if not (args.engine and args.native_db):
                parser.error("prepare requires --engine and --native-db")
            prepare(work, args)
        else:
            run(work, read(work / "plan.json.gz"), args.command == "pilot", max(0, args.pause), args.limit, args.retry_errors)


if __name__ == "__main__":
    main()
