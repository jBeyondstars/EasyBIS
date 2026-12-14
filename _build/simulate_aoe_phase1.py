"""Reproducible Phase 1 dungeon campaign. Use python -P with Lupa and the two local WoWSims trees."""

# ruff: noqa: E402
from collections import defaultdict
from copy import deepcopy
import argparse
import hashlib
import json
from pathlib import Path
import subprocess
import sys
import time
import traceback

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(HERE / "tests")]
from test_addon import Game
import aoe_phase1_audit as audit
import aoe_eligibility as rules
import aoe_weapons as weapons
import aoe_references as refs
import aoe_jewelry as jewels
import aoe_route_rotation
import aoe_weapon_priority as priority
import simulate_aoe_weapon_priority as points
import simulate_aoe as pack
import simulate_dungeon as route
import fdb
import phases
import aoe_combined as combined
import aoe_dungeon_precision as precision
from statistics import fmean
from raid_dps_focus import enchant_lookup
from raid_sim_profiles import gear_problem

ENGINE = HERE / "cache/ws9546"
PRESETS = HERE / "cache/wowsims-src-9a96feab"
WORK = HERE / "cache/aoe-phase1-1214"
N = 2000
BATCH = 80
REVISION = "9546fde2d6df096cffea0d916c8b8ee0200f15bc"


def build():
    WORK.mkdir(exist_ok=True)
    overlay = WORK / "pack.json"
    overlay.write_text(
        json.dumps(
            {"Replace": {str(ENGINE / "sim/core/easybis_pack.go"): str(pack.PROFILES / "dungeon_target.go")}}
        )
    )
    pack.build_native(ENGINE, overlay, WORK / "pack.exe", "./cmd/wowsimcli")
    pack.build_native(ENGINE, overlay, WORK / "batch.exe", HERE / "aoe/phase1_pack.go")
    pack.build_native(ENGINE, route.route.write_overlay(ENGINE, WORK), WORK / "route.exe", HERE / route.NATIVE)


def setup():
    global db, native, ns, profiles, pool, enchants
    db = fdb.load(HERE / "cache/ForeverDB")
    data = pack.read(ENGINE / "assets/database/db.json")
    native = {i["id"]: i for i in pack.read(ENGINE / "assets/database/leftover_db.json")["items"]}
    native.update({i["id"]: i for i in data["items"]})
    enchants = enchant_lookup(data["enchants"])
    ns = Game(saved="EasyBISDB={altCount=6}").ns
    ns.SetPhase(ns, 1)
    orig = pack.read(HERE / "corrections/aoe.json")
    profiles = {key: pack.read(pack.PROFILES / r["profile"]) for key, r in orig["specs"].items()}
    p1 = {iid for iid in db.items.keys() & db.gear.keys() if phases.item_phase(db.items[iid]) == 1}
    pool = defaultdict(list)
    for r in audit.inventory(db, native, p1, profiles, rules.dungeon_specializations(db)):
        key, slot, iid = r["profile"], r["slot"], r["id"]
        if r["status"] == "screen" or extra(key, slot, iid, r["status"]):
            pool[key, r["side"], slot].append(iid)
    # The current preset stores the same single-target APL inside a SIML build.
    siml = PRESETS / "ui/specs/druid/balance/defaults.siml"
    default = pack.read_preset(PRESETS, WORK / "pack.exe", siml)
    path = WORK / "balance.json"
    route.save(path, default["player"]["rotation"])
    aoe_route_rotation.SINGLE_TARGET["DRUID", 1] = str(path)


def extra(key, slot, iid, reason):
    cls = key.split()[0]
    if reason == "stats" and iid == 278611:
        # The native record encodes 1% critical strike on all three attack tables.
        return all(native[iid]["pseudoStats"][i] == 1 for i in (14, 15, 25))
    if reason != "selection":
        return False
    if slot == "ranged":
        return (
            iid == 278278
            and cls == "PALADIN"
            or iid == 278440
            and key == "SHAMAN 2"
            or iid == 278963
            and cls == "SHAMAN"
        )
    stats = rules.client_stats(db.gear[iid]["stats"])
    if slot in ("main", "off"):
        if key == "SHAMAN 2" and slot == "off":
            return False
        return (cls in {"ROGUE", "WARRIOR"} or key == "DRUID 4") and bool(
            stats.keys() & {"strength", "agility", "ap", "physical", "expertise"}
        )
    if cls in {"ROGUE", "WARRIOR", "HUNTER"} or key == "DRUID 4":
        useful = {"agility", "rap"} if cls == "HUNTER" else {"agility", "strength", "ap"}
        return bool(stats.keys() & useful) or len(stats.keys() & rules.SHARED_RATINGS) >= 2
    if key in rules.HYBRID_MELEE:
        return bool(stats.keys() & {"spell", "ap", "agility", "strength", "crit", "haste", "hit"})
    return len(stats.keys() & rules.SHARED_RATINGS) >= 2 or bool(
        stats.keys() & rules.SECONDARY_SCHOOLS.get(key, set())
    )


def prepare(key, side):
    p = deepcopy(profiles[key])
    cls = p["class"]
    if cls == "PALADIN":
        # 20924 now records its damage under the triggered pulse.
        p["damageChecks"]["1280349"] = p["damageChecks"].pop("20924")
    idx = rules.dungeon_specializations(db)[key]
    ns.SetSide(ns, side)
    current = ns.data.aoe.lists[f"{cls}:{idx}:{side}"]
    raid = ns.Ladders.For(cls, idx, "pve")
    rot = pack.read_preset(
        PRESETS,
        WORK / "pack.exe",
        pack.PROFILES / p["dungeonRotation"] if "dungeonRotation" in p else PRESETS / p["rotation"],
    )
    slots = {}
    for slot, block in current.items():
        ids = [block[i][1] for i in range(1, len(block) + 1)]
        ids += sorted(pool[key, side, slot])
        if key == "SHAMAN 2" and slot == "main":
            ids = [i for i in ids if db.gear[i]["inv"] == 17]
        slots[slot] = list(dict.fromkeys(ids))
    # Fix the second jewel and both hands explicitly, independently of upstream preset changes.
    gear = []
    effects = {}
    for enc in ns.Enchants.For(cls, idx, 1).values():
        matches = enchants.get(enc.ids[1], ())
        if len(matches) == 1:
            effects[enc.key] = next(iter(matches))
    for slot in pack.ARMOR_SLOTS:
        pick = raid[slot].best[1]
        iid = pick.id if pick and not pick.suffix and pick.id in slots[slot] else slots[slot][0]
        if db.items[iid]["limit"] == "ArtisansTier":
            iid = next(i for i in slots[slot] if not db.items[i]["limit"])
        piece = {"id": iid}
        if slot in effects:
            piece["enchant"] = effects[slot]
        gear.append(piece)
    for slot in ("finger", "trinket"):
        partner = refs.paired_item(p, side, slot)

        def allowed(i):
            try:
                jewels.validate_pair_ids(slot, i, partner, db.items[i]["limit"], db.items[partner]["limit"])
                return True
            except ValueError:
                return False

        slots[slot] = [i for i in slots[slot] if allowed(i)]
        gear.extend([{"id": slots[slot][0]}, {"id": partner}])
    p.pop("factionReferenceItems", None)
    p["pairedItems"] = {"finger": gear[11]["id"], "trinket": gear[13]["id"]}
    gear.extend({"id": i} if i else {} for i in p["referenceWeapons"])
    gear.append({"id": slots["ranged"][0]})
    for piece in gear:
        i = piece.get("id")
        if i and (
            i not in native
            or phases.item_phase(db.items[i]) > 1
            or not refs.allows_side(i, side, native[i], db.items[i])
        ):
            raise ValueError((key, side, piece))
    problem = gear_problem(gear, db, side)
    if problem:
        raise ValueError(problem)
    return p, rot, {"items": gear}, slots


def run(mode, requests):
    if mode == "route":
        payload = {
            "Trials": requests,
            "Packs": [4, 1, 7],
            "Pet": profile.get("requiredPet", ""),
            "Mana": profile["class"] not in ("WARRIOR", "ROGUE"),
        }
    else:
        payload = requests
    result = subprocess.run([WORK / (mode + ".exe")], input=json.dumps(payload), text=True, capture_output=True)
    if result.returncode:
        raise RuntimeError(result.stderr[:1600])
    rows = json.loads(result.stdout)
    for i, row in enumerate(rows):
        if row.get("Error"):
            raise ValueError((i, row["Error"][:900]))
    return rows


def smoke(key, side):
    global profile
    profile, rot, gear, slots = prepare(key, side)
    race = profile["races"][side]
    req = pack.make_request(profile, race, rot, gear, None, 0, 100)
    single = run("batch", [req])[0]
    checks = {s: n for s, n in profile["damageChecks"].items() if single["Hits"].get(s.split(":")[0], 0) < n}
    if checks:
        raise ValueError(checks)
    route.bind_request(req, profile, PRESETS, [], 0, route.SEED)
    route_obs = run("route", [{"Request": req}])[0]
    print(
        key,
        side,
        sum(len(v) for v in slots.values()),
        round(sum(single["Damage"]) / 100),
        round(sum(route_obs["Damage"]) / 100),
        checks,
        flush=True,
    )


def cached(mode, jobs, read_only=False):
    # A checkpoint belongs only to its exact request, including seeds, setup and executable.
    digest = hashlib.sha256((WORK / (mode + ".exe")).read_bytes()).hexdigest()[:16]
    folder = WORK / "samples" / digest
    folder.mkdir(parents=True, exist_ok=True)
    hashes = [route.digest(request) for request in jobs]
    by_hash = dict(zip(hashes, jobs))
    remaining = [h for h in by_hash if not (folder / h).exists()]
    if read_only and remaining:
        raise ValueError(f"{mode}: {len(remaining)} missing measurements")
    for pos in range(0, len(remaining), BATCH):
        batch = remaining[pos : pos + BATCH]
        obs = run(mode, [by_hash[h] for h in batch])
        for h, row in zip(batch, obs, strict=True):
            route.save(folder / h, row)
    return [pack.read(folder / h) for h in hashes]


def tasks(p, side, rot, gear, configs, n=N):
    race = p["races"][side]
    short_jobs, long_jobs, labels = [], [], []
    for slot, iid in configs:
        variants = list(route.variants(PRESETS, p, race, rot, gear, slot, iid, n, native, route.SEED))
        options = [opt for opt, _ in variants]
        long_jobs.extend(job for _, job in variants)
        short_options = []
        for opt, job in variants:
            if opt["usePack"]:
                continue
            short_options.append(opt)
            active, held = opt["activation"], set(job["Watch"]) - set(opt["activation"])
            if isinstance(iid, tuple):
                req = weapons.request(p, race, rot, gear, iid, n, active, sorted(held))
            else:
                req = pack.make_request(
                    p, race, rot, gear, slot, iid, n, bool(job["Watch"]), bool(held), opt["useAfterSeconds"]
                )
            short_jobs.append(req)
        labels.append(((slot, iid), short_options, options))
    return labels, short_jobs, long_jobs


def armor(key, side):
    global profile
    profile, rot, gear, slots = prepare(key, side)
    configs = [(slot, i) for slot, ids in slots.items() if slot not in ("main", "off") for i in [0, *ids]]
    labels, short_jobs, long_jobs = tasks(profile, side, rot, gear, configs)
    start = time.monotonic()
    for mode, jobs in (("batch", short_jobs), ("route", long_jobs)):
        print(time.strftime("%H:%M:%S"), key, side, mode, len(jobs), flush=True)
        cached(mode, jobs)
    print("done", key, side, round(time.monotonic() - start, 1), flush=True)


def legal(p, main, off):
    try:
        weapons.validate_pair_client(db, p, main, off)
    except ValueError:
        return False
    if not off:
        return True
    cat = native[main].get("limitCategory")
    return not (main == off and native[main].get("unique") or cat and cat == native[off].get("limitCategory"))


def initial_pairs(p, slots):
    # Exercise every weapon, retaining formerly recommended combinations and set partners.
    main, off = slots["main"], slots.get("off", [])
    pairs = {(m, 0) for m in main if legal(p, m, 0)}
    for position, ids in enumerate((main, off)):
        for iid in ids:
            if position == 0 and (iid, 0) in pairs:
                continue
            candidates = [(iid, j) if position == 0 else (j, iid) for j in (main if position else off)]
            options = [pair for pair in candidates if legal(p, *pair)]
            if not options:
                raise ValueError(f"No valid partner for {iid}")
            pairs.add(options[0])
            for m, o in options:
                if native[m].get("setId") and native[m].get("setId") == native[o].get("setId"):
                    pairs.add((m, o))
    idx = rules.dungeon_specializations(db)[f"{p['class']} {p['spec']}"]
    before = ns.data.aoe.lists[f"{p['class']}:{idx}:{ns.PlayerSide()}"]
    for hand in ("main", "off"):
        rows = before[hand]
        for j in range(1, len(rows) + 1 if rows is not None else 1):
            m, o = rows[j][1], rows[j].partner
            if hand == "off":
                m, o = o, m
            if m in main and (not o or o in off) and legal(p, m, o):
                pairs.add((m, o))
    return sorted(pairs)


def priority_requests(p, side, rot, gear, configs):
    race = p["races"][side]
    n = priority.ITERATIONS
    reference = tuple(p["referenceWeapons"])
    ranged = p.get("comparisonItems", {}).get("ranged", gear["items"][16]["id"])
    all_configs = [reference, *configs]
    if p["class"] not in priority.RELIC_CLASSES:
        all_configs.append((ranged,))
    jobs, labels = [], []
    for ids in dict.fromkeys(all_configs):
        hands = len(ids) == 2
        fields = ("main", "off") if hands else ("ranged",)
        if hands:
            held = [i for i in ids if i and points.on_use(native[i])]
            req = weapons.request(p, race, rot, gear, ids, n, (), held)
        else:
            req = pack.make_request(p, race, rot, gear, "ranged", ids[0], n, points.on_use(native[ids[0]]), True)
        req["simOptions"]["randomSeed"] = str(priority.SEED)
        jobs.append(req)
        jobs.append(points.neutral_request(req, fields, native))
        bare = pack.make_request(p, race, rot, gear, None, 0, points.ROTATION_BLOCK_SIZE)
        equipped = bare["raid"]["parties"][0]["players"][0]["equipment"]["items"]
        for field, i in zip(fields, ids):
            equipped[pack.EQUIPMENT_SLOTS.index(field)] = {"id": i} if i else {}
        bare = points.neutral_request(bare, fields, native)
        for block in range(points.ROTATION_BLOCKS):
            trial = deepcopy(bare)
            trial["simOptions"]["randomSeed"] = str(priority.SEED + points.ROTATION_BLOCK_SIZE * block)
            jobs.append(trial)
        labels.append((ids, fields))
    boost = deepcopy(jobs[0])
    player = boost["raid"]["parties"][0]["players"][0]
    index = rules.STAT_IDS[priority.point_stat(p)][0]
    player["bonusStats"] = {"stats": [0] * index + [100]}
    return labels, jobs + [boost], reference, (ranged,)


def proof(p, side, rot, gear, configs):
    import statistics

    labels, jobs, reference, ranged = priority_requests(p, side, rot, gear, configs)
    rows = cached("batch", jobs)
    cg, se = pack.difference(rows[-1]["Damage"], rows[0]["Damage"])
    evidence = dict(pointStat=priority.point_stat(p), controlGain=cg, controlSE=se, sets=[], ranged=[])
    samples = iter(rows[:-1])
    blocks = {}
    for ids, fields in labels:
        real, bare = next(samples), next(samples)
        values = []
        for _ in range(points.ROTATION_BLOCKS):
            obs = next(samples)
            values.append(statistics.fmean(obs["Damage"]) - sum(obs["White"].get(f, 0) for f in fields))
        blocks[ids] = values
        if ids in configs:
            gain, error = pack.difference(real["Damage"], bare["Damage"])
            setup = dict(zip(fields, ids))
            base = points.base_dps(p, native, setup, real["White"])
            entry = setup if len(ids) == 2 else dict(id=ids[0])
            evidence["sets" if len(ids) == 2 else "ranged"].append(
                dict(**entry, baseDps=base, gain=gain, se=error)
            )
    for group, ref in (("sets", reference), ("ranged", ranged)):
        for row in evidence[group]:
            ids = (row["main"], row["off"]) if group == "sets" else (row["id"],)
            row["rotationGain"], row["rotationSE"] = pack.difference(blocks[ids], blocks[ref])
    trial = dict(
        p,
        weaponSets=[c for c in configs if len(c) == 2],
        slots={"ranged": [c[0] for c in configs if len(c) == 1]},
        referenceItems={"ranged": ranged[0]},
    )
    hands, missiles = priority.ratings(trial, evidence)
    return evidence, {**hands, **missiles}


def hands(key, side):
    global profile
    profile, rot, gear, slots = prepare(key, side)
    configs = initial_pairs(profile, slots)
    if profile["class"] not in priority.RELIC_CLASSES:
        configs.extend((i,) for i in slots["ranged"])
    print(time.strftime("%H:%M:%S"), key, side, "priority", len(configs), flush=True)
    evidence, ratings = proof(profile, side, rot, gear, configs)
    for _ in range(2):
        pairs = sorted(
            [p for p in ratings if len(p) == 2 and p[1]], key=lambda pair: -ratings[pair]["weaponPriority"]
        )
        # Test all legal crosses of the leading one-handed weapons.
        mains, offs = (list(dict.fromkeys(pair[i] for pair in pairs))[:5] for i in (0, 1))
        more = [(m, o) for m in mains for o in offs if legal(profile, m, o) and (m, o) not in ratings]
        if not more:
            break
        configs.extend(more)
        print(key, side, "cross", len(more), flush=True)
        evidence, ratings = proof(profile, side, rot, gear, configs)
    pairs = [tuple(profile["referenceWeapons"]), *(pair for pair in configs if len(pair) == 2)]
    trials_list = [("main", pair) for pair in dict.fromkeys(pairs)]
    labels, sjobs, rjobs = tasks(profile, side, rot, gear, trials_list)
    print(time.strftime("%H:%M:%S"), key, side, "hands", len(sjobs), len(rjobs), flush=True)
    samples = trials(profile, side, rot, gear, trials_list, False)
    result = block(samples, "main", [c for c in configs if len(c) == 2], tuple(profile["referenceWeapons"]))
    result["referenceWeapons"] = profile["referenceWeapons"]
    route.save(WORK / "pairs" / (key + side + ".json"), result)
    route.save(WORK / "priority" / (key + side + ".json"), evidence)
    print(time.strftime("%H:%M:%S"), "done", key, side, flush=True)


def select_pack(options, observations):
    passive = observations[0]["Damage"]
    best, high = 0, 0
    for pos, (opt, obs) in enumerate(zip(options, observations, strict=True)):
        casts = {int(k) for k, v in obs["Casts"].items() if v}
        gain, se = pack.difference(obs["Damage"], passive)
        if opt["activation"] and set(opt["activation"]) <= casts and gain > max(high, 3 * se):
            best, high = pos, gain
    result = observations[best]
    total = sum(result["Schools"].values())
    schools = {}
    for mask, damage in result["Schools"].items():
        name = "+".join(s for i, s in enumerate(pack.SCHOOLS) if int(mask) & (1 << i))
        schools[name] = round(100 * damage / total, 3)
    info = {"schoolPct": schools}
    if profile.get("requiredPet"):
        if result["Pet"] <= 0:
            raise ValueError("Missing pet damage")
        info["petPct"] = round(100 * result["Pet"] / total, 3)
    if len(options) > 1:
        active = options[best]["activation"]
        info.update(
            usesPerRun=sum(result["Casts"].get(str(i), 0) for i in active),
            useAfterSeconds=options[best]["useAfterSeconds"],
        )
        if active:
            info["activatedWeapons"] = active
    return result["Damage"], info, passive


def trials(p, side, rot, gear, configs, read_only=True):
    labels, sjobs, rjobs = tasks(p, side, rot, gear, configs)
    short = iter(cached("batch", sjobs, read_only))
    long = iter(cached("route", rjobs, read_only))
    return decode_trials(p, labels, short, long)


def decode_trials(p, labels, short, long):
    output = {}
    for name, so, ro in labels:
        a, ai, passive = select_pack(so, [next(short) for _ in so])
        b, bi = route.measure_options(ro, [next(long) for _ in ro])
        if len(a) != N or len(b) != N:
            raise ValueError("Incomplete paired samples")
        combined._route_evidence(bi, N, p.get("requiredPet"), uses_mana=p["class"] not in {"ROGUE", "WARRIOR"})
        output[name] = (a, ai, passive, b, bi)
    return output


def block(samples, slot, ids, reference=0):
    a0, _, _, b0, ref = samples[slot, reference]
    sb, rb = fmean(a0), fmean(b0)
    result = dict(shortBaseline=sb, routeBaseline=rb, routeBaselinePackDamage=ref["packDamage"], items=[])
    caps = [sum(h) for h in route.route.PACKS]
    for iid in ids:
        a, ai, passive, b, bi = samples[slot, iid]
        gain, se = pack.difference(a, a0)
        first = dict(ai, gain=gain, se=se)
        if "usesPerRun" in ai:
            first["passiveGain"], first["passiveSE"] = pack.difference(passive, a0)
            if slot != "main":
                first.pop("activatedWeapons", None)
        gain, se = pack.difference(b, b0)
        second = dict(bi, gain=gain, se=se)
        equipment = set(iid) - {0} if slot == "main" else {iid}
        row = combined._score(first, second, sb, rb, caps, equipment)
        row.update(combined._short_details(first))
        if iid == pack.HELM_OF_FIRE:
            sg, ss, rg, rs = precision.helm_gains(first, second, ref["avgSeconds"])
            row.update(
                score=50 * (sg / sb + rg / rb),
                scoreSE=50 * (ss / sb + rs / rb),
                shortAverageGain=sg,
                routeAverageGain=rg,
                cooldownSeconds=pack.HELM_OF_FIRE_COOLDOWN,
            )
        if slot == "main":
            row.update(main=iid[0], off=iid[1])
        else:
            row.update(id=iid)
        result["items"].append(row)
    result["items"].sort(key=lambda row: -row["score"])
    return result


def singles(p, side, rot, gear, slots, read_only=True):
    configs = [(slot, i) for slot, ids in slots.items() if slot not in ("main", "off") for i in [0, *ids]]
    samples = trials(p, side, rot, gear, configs, read_only)
    blocks = {}
    for slot, ids in slots.items():
        if slot in ("main", "off"):
            continue
        result = block(samples, slot, ids)
        if slot in p["pairedItems"]:
            result["pairedItem"] = p["pairedItems"][slot]
        if slot in p.get("comparisonItems", {}):
            result["comparisonItem"] = p["comparisonItems"][slot]
        blocks[slot] = result
    return blocks


def review(key, side):
    global profile
    profile, rot, gear, slots = prepare(key, side)
    blocks = singles(profile, side, rot, gear, slots)
    print(
        key,
        side,
        [(s, b["items"][0]["id"], round(b["items"][0]["score"], 2)) for s, b in blocks.items()],
        flush=True,
    )
    route.save(WORK / "blocks" / (key + side + ".json"), blocks)


def seen(iid):
    return "s" in db.items[iid]["flags"]


def can_pair(slot, i, j):
    try:
        jewels.validate_pair_ids(slot, i, j, db.items[i]["limit"], db.items[j]["limit"])
    except ValueError:
        return False
    return True


def joint_jewelry(p, side, rot, gear, blocks):
    # Re-test the leading jewels together, including the fixed control and seen-only contenders.
    groups = []
    short_jobs, long_jobs = [], []
    for slot in ("finger", "trinket"):
        original = blocks[slot]
        fixed = original["pairedItem"]
        ranked = [row["id"] for row in original["items"]]
        finalists = list(dict.fromkeys([*ranked[:4], *[i for i in ranked if seen(i)][:3], fixed]))
        for partner in finalists:
            if partner == fixed:
                continue
            candidates = [i for i in finalists if can_pair(slot, i, partner)]
            if not candidates:
                continue
            alt = deepcopy(gear)
            alt["items"][pack.EQUIPMENT_SLOTS.index(slot + "2")] = {"id": partner}
            configs = [(slot, i) for i in [0, *candidates]]
            labels, sj, rj = tasks(p, side, rot, alt, configs)
            groups.append((slot, partner, candidates, labels))
            short_jobs.extend(sj)
            long_jobs.extend(rj)
    short = iter(cached("batch", short_jobs))
    long = iter(cached("route", long_jobs))
    results = {"finger": [], "trinket": []}
    for slot, partner, candidates, labels in groups:
        samples = decode_trials(p, labels, short, long)
        entry = block(samples, slot, candidates)
        entry["pairedItem"] = partner
        results[slot].append(entry)
    return results


def armor_options(blocks, gear):
    # Compare complete pieces of a set together so a two/four-piece threshold
    # can survive even if individual swaps on the fixed reference look weak.
    base = {}
    sets = defaultdict(dict)
    artisans = {}
    slots = pack.ARMOR_SLOTS
    for slot in slots:
        for row in blocks[slot]["items"]:
            i = row["id"]
            if db.items[i]["limit"] == "ArtisansTier":
                artisans.setdefault(slot, i)
            else:
                base.setdefault(slot, i)
            sid = native[i].get("setId")
            if sid and db.items[i]["limit"] != "ArtisansTier":
                sets[sid].setdefault(slot, i)
    outfits = [base, dict(zip(slots, [piece["id"] for piece in gear["items"][: len(slots)]]))]
    for sid, parts in sorted(sets.items()):
        if len(parts) < 2:
            continue

        def penalty(slot):
            gain = {row["id"]: row["score"] for row in blocks[slot]["items"]}
            return gain[base[slot]] - gain[parts[slot]]

        order = sorted(parts, key=penalty)
        for n in (2, 4, 6, 8):
            if n <= len(order):
                outfits.append(base | {slot: parts[slot] for slot in order[:n]})
    for slot, i in artisans.items():
        outfits.append(base | {slot: i})
        for other, j in artisans.items():
            if slot < other:
                outfits.append(base | {slot: i, other: j})
    return list(dict.fromkeys(tuple(obj[slot] for slot in slots) for obj in outfits))


def outfit_tests(p, side, rot, gear, blocks):
    outfits = armor_options(blocks, gear)
    sj, rj = [], []
    for ids in outfits:
        alt = deepcopy(gear)
        for pos, iid in enumerate(ids):
            alt["items"][pos]["id"] = iid
        problem = gear_problem(alt["items"], db, side, artisan_limit=2)
        if problem:
            raise ValueError(problem)
        # Compare passive armor together. On-use policies are measured separately in each slot.
        req = pack.make_request(p, p["races"][side], rot, alt, None, 0, N)
        apl = req["raid"]["parties"][0]["players"][0]["rotation"]
        for iid in ids:
            if points.on_use(native[iid]):
                apl["priorityList"].insert(
                    0,
                    {
                        "action": {
                            "castSpell": {"spellId": {"itemId": iid}},
                            "condition": {"const": {"val": "false"}},
                        }
                    },
                )
        sj.append(req)
        rj.append({"Request": route.bind_request(deepcopy(req), p, PRESETS, [], 0, route.SEED)})
    a = cached("batch", sj)
    b = cached("route", rj)
    sb, rb = fmean(a[0]["Damage"]), fmean(b[0]["Damage"])
    out = []
    for ids, x, y in zip(outfits, a, b, strict=True):
        sg, ss = pack.difference(x["Damage"], a[0]["Damage"])
        rg, rs = pack.difference(y["Damage"], b[0]["Damage"])
        out.append(
            dict(
                ids=ids,
                shortGain=sg,
                routeGain=rg,
                shortSE=ss,
                routeSE=rs,
                score=50 * (sg / sb + rg / rb),
                scoreSE=50 * (ss / sb + rs / rb),
            )
        )
    return dict(shortBaseline=sb, routeBaseline=rb, items=out)


def complete(key, side):
    global profile
    profile, rot, gear, slots = prepare(key, side)
    path = key + side + ".json"
    signature = route.digest(
        [
            REVISION,
            N,
            profile,
            side,
            rot,
            gear,
            slots,
            route.source_hashes(),
            hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
            *[hashlib.sha256((WORK / f).read_bytes()).hexdigest() for f in ("batch.exe", "route.exe")],
        ]
    )
    if (WORK / "complete" / path).exists() and pack.read(WORK / "complete" / path).get("signature") == signature:
        print("Already completed", key, side, flush=True)
        return
    print(time.strftime("%H:%M:%S"), key, side, "armor", flush=True)
    blocks = singles(profile, side, rot, gear, slots, False)
    route.save(WORK / "blocks" / path, blocks)
    print(time.strftime("%H:%M:%S"), key, side, "jewelry and sets", flush=True)
    jewelry = joint_jewelry(profile, side, rot, gear, blocks)
    outfits = outfit_tests(profile, side, rot, gear, blocks)
    hands(key, side)
    record = dict(
        gear=gear,
        slots=blocks,
        jewelry=jewelry,
        outfits=outfits,
        signature=signature,
        weapons=pack.read(WORK / "pairs" / path),
        priority=pack.read(WORK / "priority" / path),
    )
    route.save(WORK / "complete" / path, record)
    print(time.strftime("%H:%M:%S"), "completed", key, side, flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("stage", choices=("build", "smoke", "armor", "review", "hands", "complete", "export"))
    parser.add_argument("keys", nargs="*")
    args = parser.parse_args()
    if args.stage == "build":
        return build()
    if args.stage == "export":
        import aoe_phase1

        return aoe_phase1.export(fdb.load(HERE / "cache/ForeverDB"), WORK)
    setup()
    errors = []
    for key in args.keys or sorted(profiles):
        for side in "ah":
            try:
                globals()[args.stage](key, side)
            except Exception:
                print("ERROR", key, side, flush=True)
                errors.append(key + side)
                traceback.print_exc()
    if errors:
        raise SystemExit("Failed: " + ", ".join(errors))


if __name__ == "__main__":
    main()
