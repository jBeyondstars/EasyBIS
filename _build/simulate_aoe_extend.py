"""Extend the AoE archives after their first campaign, without re-measuring what they hold.

    python -I _build/simulate_aoe_extend.py replay  --wowsims CHECKOUT --work DIR
    python -I _build/simulate_aoe_extend.py measure --wowsims CHECKOUT --work DIR --plan PLAN.json
    python -I _build/simulate_aoe_extend.py apply   --wowsims CHECKOUT --work DIR --plan PLAN.json

The first campaign (simulate_aoe.py, simulate_dungeon.py, simulate_aoe_weapon_priority.py) measures every
profile at once. This tool reuses their own functions, unchanged, for two kinds of later work a PLAN names:

* "add": candidates that were never measured, per spec and slot (weapons: per hand; the new weapon pairs follow
  aoe_weapons.complete_melee_sets). They are measured on the archived reference set with their own reference run,
  at the plan's count, in both scenarios, and their weapon pairs get priority points at
  aoe_weapon_priority.ITERATIONS. Archived rows are kept as they are; each new row carries its own count, and its
  slot an "extension" record with the baseline it is paired with.
* "remeasure": specs whose reference set changes (a fixed companion that left the pre-raid phase): every slot,
  both scenarios, both factions and the weapon priority points are measured again, at the plan's count.

"item-measure" / "item-apply" measure again, without one item's simulated effect, every weapon pair a later campaign
measured with that item ("item" and "dropEffects" in the PLAN; Lord Sakrasis' Scepter, 5028, whose proc WoWSims
fires on every cast while it waits for its rate). The native programs are built without the effects the plan drops,
as the single-target driver's EASYBIS_DROP_EFFECTS does. Each pair keeps its count and the reference run it is
paired with, which must come back identical, as must one control pair without the item per spec and faction.

"replay" re-runs archived measurements with the same seeds and counts and requires identical results: every
dungeon block, and the reference with the first row of every short-pack slot, and every priority calibration. The
dungeon archive is tied to the short archive's digest; "apply" moves that tie to the extended short archive only
after a complete, identical replay. Every step is saved under --work as soon as it ends, so a restart loses at
most the step in progress.
"""
import argparse
import copy
import hashlib
import json
import re
import statistics
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import aoe_combined  # noqa: E402
import aoe_eligibility as rules  # noqa: E402
import aoe_references as references  # noqa: E402
import aoe_weapon_priority as priority  # noqa: E402
import aoe_weapons as weapons  # noqa: E402
import simulate_aoe as short  # noqa: E402
import simulate_aoe_weapon_priority as priority_sim  # noqa: E402
import simulate_dungeon as dungeon  # noqa: E402

CORRECTIONS = HERE / "corrections"
SHORT, ROUTE, PRIORITY = (CORRECTIONS / name for name in ("aoe.json", "aoe_dungeon.json", "aoe_weapon_priority.json"))
# Gap fields compare a row with the one before it in the run that measured both.
GAP_FIELDS = ("gap", "gapSE")


# --------------------------------------------------------------------------- setup


class Tools:
    """The native programs and inputs of the first campaign, built from the same checkout."""

    def __init__(self, root, work, drop_effects=()):
        self.root, self.work = Path(root), Path(work)
        self.work.mkdir(parents=True, exist_ok=True)
        self.revision = short.revision(self.root)
        self.client = short.fdb.load(HERE / "cache" / "ForeverDB")
        self.items = {item["id"]: item for name in ("leftover_db.json", "db.json")
                      for item in short.read(self.root / "assets" / "database" / name)["items"]}
        native = self.work / "native"
        native.mkdir(exist_ok=True)
        dropped = drop_overlay(self.root, native, drop_effects)
        overlay = native / "overlay.json"
        overlay.write_text(json.dumps({"Replace": {str(self.root / "sim/core/easybis_pack.go"):
                                                   str(short.PROFILES / "dungeon_target.go"), **dropped}}),
                           encoding="utf-8")
        self.cli = native / "wowsimcli.exe"
        short.build_native(self.root, overlay, self.cli, "./cmd/wowsimcli")
        route_overlay = dungeon.route.write_overlay(self.root, native)
        if dropped:
            spec = json.loads(route_overlay.read_text(encoding="utf8"))
            spec["Replace"].update(dropped)
            route_overlay.write_text(json.dumps(spec), encoding="utf8")
        self.runner, self.route_cli = native / "route-batch.exe", native / "route-cli.exe"
        self.effects = native / "route-effects.exe"
        for out, source in ((self.runner, HERE / dungeon.NATIVE), (self.route_cli, "./cmd/wowsimcli"),
                            (self.effects, HERE / dungeon.EFFECT_REPLAY)):
            short.build_native(self.root, route_overlay, out, source)
        hashes = dungeon.source_hashes()
        self.signature = [self.revision, dungeon.schedule(), {f: hashes[f] for f in dungeon.SCENARIO_FILES},
                          hashes["simulate_dungeon.py"]]
        if drop_effects:
            # A route checkpoint measured with every effect must not be read back by a build without some.
            self.signature.append({"droppedEffects": sorted(drop_effects)})

    def inputs(self, profile):
        rot_path = (short.PROFILES / profile["dungeonRotation"] if "dungeonRotation" in profile
                    else self.root / profile["rotation"])
        return short.read_preset(self.root, self.cli, rot_path), short.reference_equipment(self.root, self.cli, profile)


def drop_overlay(root, native, ids):
    """Overlay entries that leave the given items' effects out of WoWSims: not applied, not reported."""
    if not ids:
        return {}
    core = Path(root) / "sim/core"
    source = (core / "item_effects.go").read_text(encoding="utf8")
    hooks = (("if applyItemEffect, ok := itemEffects[eq.ID]; ok && ",
              "if applyItemEffect, ok := itemEffects[eq.ID]; ok && !easybisDroppedItemEffects[eq.ID] && "),
             ("\t_, ok := itemEffects[id]\n\treturn ok\n", "\t_, ok := itemEffects[id]\n\treturn ok && !easybisDroppedItemEffects[id]\n"))
    for old, new in hooks:
        if source.count(old) != 1:
            raise ValueError("WoWSims item effects changed; verify the dropped-effect hook")
        source = source.replace(old, new)
    patched, table = native / "item_effects.go", native / "easybis_drop.go"
    patched.write_text(source, encoding="utf8")
    table.write_text("package core\n\n// Items whose simulated effect EasyBIS leaves out of this build.\n"
                     "var easybisDroppedItemEffects = map[int32]bool{"
                     + ", ".join(f"{int(i)}: true" for i in sorted(ids)) + "}\n", encoding="utf8")
    return {str(core / "item_effects.go"): str(patched), str(core / "easybis_drop.go"): str(table)}


def measured(active, record):
    """The profile the archive measured. Retired weapons would need aoe_combined.measured_profile's history."""
    if rules.profile_digest(active, short.PROFILES) != record["profileSha256"]:
        raise ValueError(f"{active['class']} {active['spec']}: the profile differs from the one the archive measured")
    return active


def profiles_by_key():
    found = {}
    for path in sorted(short.PROFILES.glob("*.json")):
        profile = short.read(path)
        found[f"{profile['class']} {profile['spec']}"] = (path, profile)
    return found


def done(path):
    return json.loads(path.read_text(encoding="utf-8")) if path.exists() else None


def keep(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(data, ensure_ascii=False, separators=(",", ":"), allow_nan=False), encoding="utf-8")
    tmp.replace(path)
    return data


def checked_clients(tools, plan):
    """The client data the campaign's start-up checks see. A reference piece the plan accepts as archived keeps
    its place although the new data no longer counts it before the raids: the profile was measured with it."""
    accepted = {i for ids in plan.get("acceptedReferences", {}).values() for i in ids}
    if not accepted:
        return tools.client.items
    items = dict(tools.client.items)
    for item_id in accepted:
        items[item_id] = {k: v for k, v in items[item_id].items() if k != "sources"}
    return items


# --------------------------------------------------------------------------- planned profiles


def new_pairs(profile, items, client, added):
    """Weapon pairs a profile gains: every legal partner of each added weapon, as the first campaign paired them."""
    pairs = set(map(tuple, profile["weaponSets"]))
    candidates = weapons.complete_melee_sets(profile, items, client)
    fresh = {p for p in candidates - pairs if set(p) & added}
    legal = set()
    for pair in fresh:
        try:
            weapons.validate_pair_client(client, profile, *pair)
        except ValueError:
            continue
        legal.add(pair)
    return legal


def planned_profile(key, profile, plan, items, client):
    profile = copy.deepcopy(profile)
    change = plan.get("remeasure", {}).get(key)
    if change:
        profile.setdefault("referenceItems", {}).update(change["referenceItems"])
        profile["pairedItems"].update(change["pairedItems"])
        for slot, ids in change.get("removeCandidates", {}).items():
            profile["slots"][slot] = [i for i in profile["slots"][slot] if i not in ids]
        for slot, ids in change.get("retire", {}).items():
            profile["slots"][slot] = [i for i in profile["slots"][slot] if i not in ids]
    added = plan.get("add", {}).get(key, {})
    weapon_ids = set()
    for slot, ids in added.items():
        held = profile["slots"].setdefault(slot, [])
        fresh = [i for i in ids if i not in held]
        if slot in ("main", "off"):
            profile["slots"][slot] = sorted(set(held) | set(fresh))
            weapon_ids.update(fresh)
        else:
            profile["slots"][slot] = held + fresh
    if weapon_ids:
        profile["weaponSets"] = [list(p) for p in sorted(set(map(tuple, profile["weaponSets"]))
                                                          | new_pairs(profile, items, client, weapon_ids))]
    return profile


def validate_planned(key, profile, gear, tools, plan, old):
    """simulate_aoe.campaign's start-up checks, on the planned profile and the current data.

    A spec measured again whole is checked whole. Otherwise the pre-raid pool and source checks apply to the
    added candidates: an archived row keeps the measurement it had, and the lists show it from the phase the
    current data gives it (The Watchers' rings, now a raid's, are archived finger candidates of most specs)."""
    client_items = checked_clients(tools, plan)
    rules.validate_profile_selection(profile)
    whole = key in plan.get("remeasure", {})
    fresh = {slot: [i for i in ids if whole or i not in old["slots"].get(slot, [])]
             for slot, ids in profile["slots"].items()}
    # Historical candidates can since have acquired a faction restriction. Validate the
    # actual reference outfit and all newly measured candidates on both factions.
    check_slots = {slot: ids for slot, ids in fresh.items() if ids}
    short.validate_equipment(profile if whole else dict(profile, slots=check_slots), gear,
                             tools.items, client_items, tools.client.gear)
    if "weaponSets" in profile:
        checked = dict(profile, slots={**profile["slots"], **{h: fresh[h] for h in ("main", "off") if h in fresh}})
        weapons.validate_availability(tools.client, checked)
        # The rest of aoe_weapons.validate_profile (hash-locked) on every pair: legality, damage, block value.
        original = weapons.validate_availability
        weapons.validate_availability = lambda db, p: None
        try:
            weapons.validate_profile(profile, gear, tools.items, tools.client)
        finally:
            weapons.validate_availability = original
    for slot, candidates in fresh.items():
        if slot in ("main", "off"):
            for item_id in candidates:
                weapons.validate_client(tools.client, profile, slot, item_id, rules.native_stats(tools.items[item_id]))
            continue
        for side in profile["races"]:
            excluded = set(candidates) - rules.candidates_for_slot(tools.client, profile, slot, side)
            if excluded:
                raise ValueError(f"{key} {side} {slot}: {sorted(excluded)} outside the pre-raid comparison")
        for item_id in candidates:
            rules.validate_sources(profile, item_id, rules.native_stats(tools.items[item_id]),
                                   tools.client.gear[item_id]["stats"], slot)


# --------------------------------------------------------------------------- measurements


def short_pairs(tools, profile, side, rot, gear, pairs, n):
    """aoe_weapons.compare for chosen pairs, keeping each pair's details (the hands keep a pair's own row)."""
    race = profile["races"][side]
    reference = tuple(profile["referenceWeapons"])
    with tempfile.TemporaryDirectory() as tmp:
        work = Path(tmp)
        samples, alternatives = {}, {}
        for pair in dict.fromkeys([reference, *pairs]):
            samples[pair], alternatives[pair] = weapons._measure_pair(
                tools.cli, work, profile, race, rot, gear, pair, n, tools.items)
    base, hits, details = samples[reference]
    rows = []
    for pair in pairs:
        gain, se = short.difference(samples[pair][0], base)
        info = dict(samples[pair][2])
        if alternatives[pair]:
            name, values = alternatives[pair]
            alt_gain, alt_se = short.difference(values, base)
            info.update({name + "Gain": round(alt_gain, 4), name + "SE": round(alt_se, 4)})
            if name == "active":
                info["passiveGain"] = round(gain, 4)
        rows.append({"main": pair[0], "off": pair[1], "gain": round(gain, 4), "se": round(se, 4), "info": info})
    return {"baseline": round(statistics.mean(base), 4), "baselineSchoolPct": details["schoolPct"],
            "baselineTargetsHitPerPack": hits, "pairs": rows}


def short_unit(tools, profile, side, rot, gear, slot, ids, n):
    trial = copy.deepcopy(profile)
    trial["slots"][slot] = list(ids)
    with tempfile.TemporaryDirectory() as tmp:
        return short.compare(tools.cli, Path(tmp), trial, profile["races"][side], rot, gear, slot, n, tools.items)


def route_unit(tools, profile, side, rot, gear, slot, configs, n, label):
    trial = copy.deepcopy(profile)
    if slot == "main":
        trial["weaponSets"] = [list(p) for p in configs]
        for pos, hand in enumerate(("main", "off")):
            if hand in trial["slots"]:
                trial["slots"][hand] = sorted({p[pos] for p in configs if p[pos]})
    else:
        trial["slots"][slot] = list(configs)
    blocks = dungeon.block(tools.root, tools.runner, tools.work / "route-checkpoints" / label, trial, side, rot, gear,
                           slot, n, tools.items, tools.signature, 16, dungeon.SEED)
    if slot == "trinket" and trial.get("routeOnlyTrinkets"):
        watched = [i for i in trial["routeOnlyTrinkets"] if i in configs]
        if watched:
            trial["routeOnlyTrinkets"] = watched
            dungeon.record_trinket_effects(tools.root, tools.effects, trial, side, rot, gear, tools.items,
                                           dungeon.SEED, blocks[slot])
    return blocks


def priority_unit(tools, profile, side, rot, gear, pairs, ranged):
    trial = copy.deepcopy(profile)
    trial["weaponSets"] = [list(p) for p in pairs]
    if "ranged" in trial["slots"]:
        trial["slots"]["ranged"] = list(ranged)
    with tempfile.TemporaryDirectory() as tmp:
        def simulate(request):
            return short.run_request(tools.cli, Path(tmp), request)
        proof = priority_sim.measure_faction(trial, side, rot, gear, tools.items, simulate)
        priority_sim.add_rotation_measurements(trial, side, rot, gear, tools.items, proof, simulate)
    return proof


def measure(tools, plan):
    n = plan["iterations"]
    archive = short.read(SHORT)
    found = profiles_by_key()
    units = tools.work / "units"
    keys = sorted(set(plan.get("add", {})) | set(plan.get("remeasure", {})))
    for key in keys:
        path, active = found[key]
        old = measured(active, archive["specs"][key])
        profile = planned_profile(key, old, plan, tools.items, tools.client)
        rot, gear = tools.inputs(profile)
        validate_planned(key, profile, gear, tools, plan, old)
        keep(units / key / "inputs.json", {"profile": profile, "rotation": rot, "gear": gear})
        whole = key in plan.get("remeasure", {})
        old_sets = {tuple(p) for p in old.get("weaponSets", [])}
        sets = [tuple(p) for p in profile.get("weaponSets", [])]
        pairs = sets if whole else [p for p in sets if p not in old_sets]
        for side in profile["races"]:
            base = units / key / side
            if whole and not done(base / "controls.json"):
                with tempfile.TemporaryDirectory() as tmp:
                    keep(base / "controls.json", short.scaling_controls(
                        tools.cli, Path(tmp), profile, profile["races"][side], rot, gear, n))
            for slot, ids in profile["slots"].items():
                if slot in ("main", "off"):
                    continue
                fresh = ids if whole else [i for i in ids if i not in old["slots"][slot]]
                if not fresh:
                    continue
                if not done(base / f"short-{slot}.json"):
                    keep(base / f"short-{slot}.json", short_unit(tools, profile, side, rot, gear, slot, fresh, n))
                if not done(base / f"route-{slot}.json"):
                    keep(base / f"route-{slot}.json",
                         route_unit(tools, profile, side, rot, gear, slot, fresh, n, f"{key}/{side}"))
                print(f"{key} {side} {slot}: {len(fresh)}", flush=True)
            if pairs:
                if not done(base / "short-weapons.json"):
                    if whole:
                        with tempfile.TemporaryDirectory() as tmp:
                            result = weapons.compare(tools.cli, Path(tmp), profile, profile["races"][side], rot,
                                                     gear, n, tools.items)
                    else:
                        result = short_pairs(tools, profile, side, rot, gear, pairs, n)
                    keep(base / "short-weapons.json", result)
                if not done(base / "route-weapons.json"):
                    keep(base / "route-weapons.json",
                         route_unit(tools, profile, side, rot, gear, "main", pairs, n, f"{key}/{side}"))
                print(f"{key} {side} weapons: {len(pairs)} pairs", flush=True)
            ranged = [i for i in profile["slots"].get("ranged", [])
                      if whole or i not in old["slots"].get("ranged", [])]
            if profile["class"] in priority.RELIC_CLASSES:
                ranged = []
            if (pairs or ranged) and not done(base / "priority.json"):
                keep(base / "priority.json", priority_unit(tools, profile, side, rot, gear, pairs, ranged))
                print(f"{key} {side} priority: {len(pairs)} pairs, {len(ranged)} ranged", flush=True)


# --------------------------------------------------------------------------- one item's effect dropped


def item_pairs(profile, item, rows):
    """The pairs holding the item, and one control per weapon held with it: its best other pair on the short pack
    (rows: the archived setMeasurements), the only one that can become its best pair. The controls must come back
    identical; they also give such a new best pair the details the archive kept only for best pairs."""
    pairs = [tuple(p) for p in profile.get("weaponSets", [])]
    held = [p for p in pairs if item in p]
    gains = {(r["main"], r["off"]): r["gain"] for r in rows}
    controls = []
    for pos, weapon in sorted({(pos, p[pos]) for p in held for pos in (0, 1) if p[pos] and p[pos] != item}):
        others = [p for p in pairs if p[pos] == weapon and item not in p]
        if others:
            best = max(others, key=lambda p: (gains[p], p))
            if best not in controls:
                controls.append(best)
    return held, controls


def item_sides(archive, key, profile, item):
    """{faction: (pairs with the item, controls)} for one spec."""
    factions = archive["specs"][key]["factions"]
    return {side: item_pairs(profile, item, factions[side]["main"]["setMeasurements"])
            for side in profile["races"] if "main" in factions[side]}


def item_counts(archive, route, key, side, pairs):
    """{count: pairs} per scenario: each pair is measured again at the count it was measured at."""
    record = archive["specs"][key]
    short_rows = {(r["main"], r["off"]): r for r in record["factions"][side]["main"]["setMeasurements"]}
    block = route["specs"][key]["factions"][side]["main"]
    route_rows = {(r["main"], r["off"]): r for r in block["setMeasurements"]}
    groups = ({}, {})
    for pair in pairs:
        groups[0].setdefault(short_rows[pair].get("iterations", aoe_combined.spec_count(archive, record)), []).append(pair)
        groups[1].setdefault(route_rows[pair].get("iterations", block["iterations"]), []).append(pair)
    return groups


def item_measure(tools, plan):
    n, item = plan["iterations"], plan["item"]
    archive, route = short.read(SHORT), short.read(ROUTE)
    found = profiles_by_key()
    units = tools.work / "item-units"
    for key, record in sorted(archive["specs"].items()):
        path, active = found[key]
        profile = measured(active, record)
        sides = item_sides(archive, key, profile, item)
        if not any(held for held, _ in sides.values()):
            continue
        if item in references.comparison_ids(profile) or item in profile["referenceWeapons"]:
            raise ValueError(f"{key}: {item} is in the reference set; the whole spec would be measured again")
        rot, gear = tools.inputs(profile)
        if hashlib.sha256(json.dumps([profile, rot, gear], sort_keys=True).encode()).hexdigest() != record["inputsSha256"]:
            raise ValueError(f"{key}: simulation inputs differ from the archive's")
        for side, (held, controls) in sides.items():
            base = units / key / side
            short_groups, route_groups = item_counts(archive, route, key, side, held + controls)
            if any(n not in g or not set(held) <= set(g[n]) for g in (short_groups, route_groups)):
                raise ValueError(f"{key} {side}: pairs with {item} measured at another count than {n}")
            for count, pairs in sorted(short_groups.items()):
                if not done(base / f"short-weapons-{count}.json"):
                    keep(base / f"short-weapons-{count}.json",
                         short_pairs(tools, profile, side, rot, gear, pairs, count))
            for count, pairs in sorted(route_groups.items()):
                if not done(base / f"route-weapons-{count}.json"):
                    keep(base / f"route-weapons-{count}.json",
                         route_unit(tools, profile, side, rot, gear, "main", pairs, count, f"item/{key}/{side}/{count}"))
            if not done(base / "priority.json"):
                keep(base / "priority.json", priority_unit(tools, profile, side, rot, gear, held + controls, []))
            print(f"{key} {side}: {len(held)} pairs with {item}, {len(controls)} controls "
                  f"(short {sorted(short_groups)}, route {sorted(route_groups)})", flush=True)


def _reference_of(block):
    """The reference run a weapon block's later rows are paired with: its extension's, or the block's own."""
    return block.get("extension", block)


def _same(new, old, fields):
    return all(new.get(f) == old.get(f) for f in fields)


def _redo_hands(kept, sets, held, details, route_rows=False):
    """Hand rows after some pairs changed: a weapon of a changed pair gets its best pair again; others keep theirs."""
    changed = {(pos, p[pos]) for p in held for pos in (0, 1) if p[pos]}
    for pos, slot in enumerate(("main", "off")):
        if slot not in kept:
            continue
        old_rows = {r["id"]: r for r in kept[slot]["items"]}
        if route_rows:
            best = {}
            for row in sets:
                iid = row[slot]
                if iid and (iid not in best or row["gain"] > best[iid]["gain"]):
                    best[iid] = row
            fresh = {iid: {"id": iid, "partner": row["off" if pos == 0 else "main"],
                           **{k: v for k, v in row.items() if k not in ("main", "off")}} for iid, row in best.items()}
        else:
            fresh = {r["id"]: r for r in _hand_rows(sets, details, pos)}
        rows = []
        for iid, row in fresh.items():
            if (pos, iid) in changed:
                rows.append(row)
            elif old_rows[iid]["partner"] != row["partner"] or old_rows[iid]["gain"] != row["gain"]:
                raise ValueError(f"Weapon {iid}: best pair moved although none of its pairs changed")
            else:
                rows.append(old_rows[iid])
        kept[slot]["items"] = sorted(rows, key=lambda r: (-r["gain"], r["id"]))


def item_apply(tools, plan):
    n, item = plan["iterations"], plan["item"]
    archive, route, points = short.read(SHORT), short.read(ROUTE), short.read(PRIORITY)
    before = aoe_combined.digest(archive)
    found = profiles_by_key()
    units = tools.work / "item-units"
    redone = {}
    for key, record in sorted(archive["specs"].items()):
        path, active = found[key]
        profile = measured(active, record)
        sides = item_sides(archive, key, profile, item)
        if not any(held for held, _ in sides.values()):
            continue
        for side, (held, controls) in sides.items():
            base = units / key / side
            label = f"{key} {side}"
            short_groups, route_groups = item_counts(archive, route, key, side, held + controls)
            proof = done(base / "priority.json")
            # Short pack: the reference run each count's rows are paired with, controls identical, pairs with the
            # item replaced in place.
            kept = record["factions"][side]
            whole = aoe_combined.spec_count(archive, record)
            sets = {(r["main"], r["off"]): r for r in kept["main"]["setMeasurements"]}
            details = {}
            for pos, slot in enumerate(("main", "off")):
                for row in kept.get(slot, {}).get("items", []):
                    pair = (row["id"], row["partner"]) if pos == 0 else (row["partner"], row["id"])
                    details[pair] = {k: v for k, v in row.items()
                                     if k not in ("id", "partner", "gain", "se", "iterations", *GAP_FIELDS)}
            for count in short_groups:
                got = done(base / f"short-weapons-{count}.json")
                ref = kept["main"] if count == whole else kept["main"]["extension"]
                if got is None or (ref is not kept["main"] and ref["iterations"] != count):
                    raise ValueError(f"{label}: short pack not measured at {count}, or no reference run at that count")
                if not _same(got, ref, ("baseline", "baselineSchoolPct", "baselineTargetsHitPerPack")):
                    raise ValueError(f"{label}: short reference run at {count} differs from the archived one")
                for row in got["pairs"]:
                    pair = (row["main"], row["off"])
                    old = sets[pair]
                    if pair in controls:
                        if ((row["gain"], row["se"]) != (old["gain"], old["se"])
                                or details.get(pair, row["info"]) != row["info"]):
                            raise ValueError(f"{label} {pair}: control pair differs from the archive")
                    else:
                        old["gain"], old["se"] = row["gain"], row["se"]
                    details[pair] = row["info"]
            _redo_hands(kept, kept["main"]["setMeasurements"], held, details)
            # Dungeon route: same checks; a changed pair's row is replaced whole, keeping its count.
            kept_route = route["specs"][key]["factions"][side]
            route_sets = kept_route["main"]["setMeasurements"]
            index = {(r["main"], r["off"]): i for i, r in enumerate(route_sets)}
            for count in route_groups:
                got = done(base / f"route-weapons-{count}.json")
                block = kept_route["main"]
                ref = block if count == block["iterations"] else block["extension"]
                if got is None or (ref is not block and ref["iterations"] != count):
                    raise ValueError(f"{label}: dungeon not measured at {count}, or no reference run at that count")
                new_main = got["main"]
                if _baseline_fields(new_main) != {k: ref.get(k) for k in _baseline_fields(new_main)}:
                    raise ValueError(f"{label}: dungeon reference run at {count} differs from the archived one")
                for row in new_main["setMeasurements"]:
                    pair = (row["main"], row["off"])
                    if pair == tuple(profile["referenceWeapons"]):
                        continue
                    old = route_sets[index[pair]]
                    if pair in controls:
                        if {k: v for k, v in old.items() if k != "iterations"} != row:
                            raise ValueError(f"{label} {pair}: control pair differs from the dungeon archive")
                    else:
                        route_sets[index[pair]] = {**row, **({"iterations": old["iterations"]} if "iterations" in old else {})}
            _redo_hands(kept_route, route_sets, held, None, route_rows=True)
            if proof is None:
                raise ValueError(f"{label}: priority points not measured")
            # Weapon priority: same calibration; controls identical; the item's pairs replaced.
            side_points = points["specs"][key]["factions"][side]
            if (proof["controlGain"], proof["controlSE"]) != (side_points["controlGain"], side_points["controlSE"]):
                raise ValueError(f"{label}: priority calibration differs from the archive")
            at = {(r["main"], r["off"]): i for i, r in enumerate(side_points["sets"])}
            for row in proof["sets"]:
                pair = (row["main"], row["off"])
                if pair in controls:
                    if side_points["sets"][at[pair]] != row:
                        raise ValueError(f"{label} {pair}: control pair differs from the priority archive")
                else:
                    side_points["sets"][at[pair]] = row
        redone[key] = {side: sorted(list(p) for p in held) for side, (held, _) in sides.items()}
    entry = {"campaign": plan["campaign"], "iterations": n, "droppedEffects": sorted(plan["dropEffects"]),
             "remeasuredPairs": redone, "tool": "simulate_aoe_extend.py",
             "toolSha256": hashlib.sha256((HERE / "simulate_aoe_extend.py").read_text(encoding="utf-8").encode()).hexdigest()}
    archive.setdefault("extensions", []).append(entry)
    route.setdefault("extensions", []).append({**entry, "shortArchiveSha256Before": before})
    route["shortArchiveSha256"] = aoe_combined.digest(archive)
    points.setdefault("extensions", []).append({**entry, "iterations": priority.ITERATIONS})
    with tempfile.NamedTemporaryFile("w", dir=CORRECTIONS, encoding="utf-8", newline="\n", delete=False) as fh:
        json.dump(archive, fh, indent=2)
        fh.write("\n")
    Path(fh.name).replace(SHORT)
    dungeon.save(ROUTE, route)
    dungeon.save(PRIORITY, points)


# --------------------------------------------------------------------------- replay


def replay(tools):
    """Re-run archived measurements; every figure must come back identical."""
    archive, route, points = short.read(SHORT), short.read(ROUTE), short.read(PRIORITY)
    found = profiles_by_key()
    out = tools.work / "replay"
    for key, record in sorted(archive["specs"].items()):
        path, active = found[key]
        profile = measured(active, record)
        rot, gear = tools.inputs(profile)
        if hashlib.sha256(json.dumps([profile, rot, gear], sort_keys=True).encode()).hexdigest() != record["inputsSha256"]:
            raise ValueError(f"{key}: archived inputs differ")
        n = archive["iterations"]
        for side in profile["races"]:
            target = out / key / f"{side}.json"
            if done(target):
                continue
            result = {"route": {}, "short": {}, "priority": None}
            factions = route["specs"][key]["factions"][side]
            for slot in profile["slots"]:
                if slot == "off":
                    continue
                configs = ([tuple(p) for p in profile["weaponSets"]] if slot == "main" else profile["slots"][slot])
                blocks = route_unit(tools, profile, side, rot, gear, slot, configs, factions[slot]["iterations"],
                                    f"replay/{key}/{side}")
                for name, block in blocks.items():
                    result["route"][name] = block == factions[name]
                kept = record["factions"][side][slot]
                if slot == "main":
                    top = max(kept["setMeasurements"], key=lambda r: r["gain"])
                    got = short_pairs(tools, profile, side, rot, gear, [(top["main"], top["off"])], n)
                    row = got["pairs"][0]
                    result["short"][slot] = (got["baseline"] == kept["baseline"]
                                             and (row["gain"], row["se"]) == (top["gain"], top["se"]))
                else:
                    first = kept["items"][0]
                    got = short_unit(tools, profile, side, rot, gear, slot, [first["id"]], n)
                    result["short"][slot] = (got["baseline"] == kept["baseline"]
                                             and (got["items"][0]["gain"], got["items"][0]["se"])
                                             == (first["gain"], first["se"]))
            proof = priority_unit(tools, profile, side, rot, gear, [], [])
            side_points = points["specs"][key]["factions"][side]
            result["priority"] = (proof["controlGain"], proof["controlSE"]) == (side_points["controlGain"],
                                                                                 side_points["controlSE"])
            keep(target, result)
            bad = [s for s, ok in [*result["route"].items(), *result["short"].items()] if not ok]
            print(f"replay {key} {side}: {'identical' if not bad and result['priority'] else bad}", flush=True)


def replay_summary(work, archive):
    total, failed = 0, []
    for key, record in archive["specs"].items():
        for side in record["factions"]:
            result = done(work / "replay" / key / f"{side}.json")
            if result is None:
                raise ValueError(f"Replay missing for {key} {side}")
            for scenario in ("route", "short"):
                for slot, ok in result[scenario].items():
                    total += 1
                    if not ok:
                        failed.append(f"{key}/{side}/{scenario}/{slot}")
            total += 1
            if not result["priority"]:
                failed.append(f"{key}/{side}/priority")
    if failed:
        raise ValueError(f"Replays differ from the archives: {failed}")
    return total


# --------------------------------------------------------------------------- apply


def _row(row, n):
    row = {k: v for k, v in row.items() if k not in GAP_FIELDS}
    row["iterations"] = n
    return row


def _merge(block, rows, n, extension):
    ids = {r["id"] for r in block["items"]}
    if ids & {r["id"] for r in rows}:
        raise ValueError("An extension row repeats an archived candidate")
    merged = block["items"] + [_row(r, n) for r in rows]
    prior = block.get("extension")
    ids = {r["id"] for r in rows}
    if prior:
        # A slot has one extension denominator. Reuse it only when the independent
        # reference run reproduces the earlier baseline and its full evidence.
        if (prior["iterations"] != n or prior["seed"] != extension["seed"]
                or _baseline_fields(prior) != _baseline_fields(extension)):
            raise ValueError("Additional candidates require the same measured reference as earlier extension rows")
        ids.update(prior["items"])
    block["items"] = sorted(merged, key=lambda r: (-r["gain"], r["id"]))
    block["extension"] = {**extension, "iterations": n, "items": sorted(ids)}


def _baseline_fields(block):
    return {k: v for k, v in block.items() if k.startswith("baseline")}


def _hand_rows(sets, details, pos):
    best = {}
    for row in sets:
        iid = row["main" if pos == 0 else "off"]
        if iid and (iid not in best or (row["gain"], -row.get("iterations", 0)) > (best[iid]["gain"],
                                                                                    -best[iid].get("iterations", 0))):
            best[iid] = row
    result = []
    for iid, row in best.items():
        pair = (row["main"], row["off"])
        entry = {"id": iid, "partner": pair[1 - pos], "gain": row["gain"], "se": row["se"], **details[pair]}
        if "iterations" in row:
            entry["iterations"] = row["iterations"]
        result.append(entry)
    return sorted(result, key=lambda r: (-r["gain"], r["id"]))


def merge_short_weapons(kept, new, n, extension):
    """New pairs join setMeasurements; each hand keeps, per weapon, its best measured pair."""
    details = {}
    for pos, slot in enumerate(("main", "off")):
        for row in kept.get(slot, {}).get("items", []):
            pair = (row["id"], row["partner"]) if pos == 0 else (row["partner"], row["id"])
            details[pair] = {k: v for k, v in row.items()
                             if k not in ("id", "partner", "gain", "se", "iterations", *GAP_FIELDS)}
    sets = kept["main"]["setMeasurements"]
    have = {(r["main"], r["off"]) for r in sets}
    for row in new["pairs"]:
        pair = (row["main"], row["off"])
        if pair in have:
            raise ValueError(f"Pair {pair} already measured")
        sets.append({"main": row["main"], "off": row["off"], "gain": row["gain"], "se": row["se"], "iterations": n})
        details[pair] = row["info"]
    ext = {**extension, "iterations": n, "baseline": new["baseline"], "baselineSchoolPct": new["baselineSchoolPct"],
           "baselineTargetsHitPerPack": new["baselineTargetsHitPerPack"],
           "pairs": sorted([r["main"], r["off"]] for r in new["pairs"])}
    for pos, slot in enumerate(("main", "off")):
        if slot in kept:
            old_rows = {r["id"]: r for r in kept[slot]["items"]}
            # An unchanged best pair keeps its archived row, gap fields included.
            rows = [old_rows[r["id"]] if (r["id"] in old_rows and "iterations" not in r
                                          and old_rows[r["id"]]["partner"] == r["partner"]) else r
                    for r in _hand_rows(sets, details, pos)]
            kept[slot]["items"] = sorted(rows, key=lambda r: (-r["gain"], r["id"]))
            kept[slot]["extension"] = ext


def merge_route_weapons(kept, new, n, extension):
    sets = kept["main"]["setMeasurements"]
    have = {(r["main"], r["off"]) for r in sets}
    fresh = [r for r in new["main"]["setMeasurements"] if (r["main"], r["off"]) != tuple(kept["main"]["referenceWeapons"])]
    for row in fresh:
        if (row["main"], row["off"]) in have:
            raise ValueError("Dungeon pair already measured")
        sets.append({**row, "iterations": n})
    ext = {**extension, "iterations": n, **_baseline_fields(new["main"]),
           "pairs": sorted([r["main"], r["off"]] for r in fresh)}
    for pos, slot in enumerate(("main", "off")):
        if slot not in kept:
            continue
        old_rows = {r["id"]: r for r in kept[slot]["items"]}
        best = {}
        for row in sets:
            iid = row[slot]
            if iid and (iid not in best or row["gain"] > best[iid]["gain"]):
                best[iid] = row
        rows = []
        for iid, row in best.items():
            if "iterations" not in row and iid in old_rows and old_rows[iid].get("partner") == row["off" if pos == 0 else "main"]:
                rows.append(old_rows[iid])
                continue
            entry = {"id": iid, "partner": row["off" if pos == 0 else "main"],
                     **{k: v for k, v in row.items() if k not in ("main", "off")}}
            rows.append(entry)
        kept[slot]["items"] = sorted(rows, key=lambda r: (-r["gain"], r["id"]))
        kept[slot]["extension"] = ext


def write_profile(path, profile):
    """Rewrite only the changed lines of a profile, in its own layout."""
    text = path.read_text(encoding="utf-8")
    for slot, ids in profile["slots"].items():
        text, count = re.subn(rf'(\n    "{slot}": )\[[^\]]*\]', lambda m: m.group(1) + json.dumps(ids), text, count=1)
        if not count:
            raise ValueError(f"{path.name}: no line for slot {slot}")
    if "weaponSets" in profile:
        body = ",\n".join("    " + json.dumps(p) for p in profile["weaponSets"])
        text, count = re.subn(r'("weaponSets": \[\n)(?:    \[[^\]]*\],?\n)+(  \])',
                              lambda m: m.group(1) + body + "\n" + m.group(2), text, count=1)
        if not count:
            raise ValueError(f"{path.name}: no weapon sets")
    for field in ("referenceItems", "pairedItems"):
        if field in profile:
            text, count = re.subn(rf'("{field}": )\{{[^}}]*\}}', lambda m: m.group(1) + json.dumps(profile[field]),
                                  text, count=1)
            if not count:
                raise ValueError(f"{path.name}: no {field}")
    path.write_text(text, encoding="utf-8", newline="\n")
    if json.loads(text) != profile:
        raise ValueError(f"{path.name}: rewritten profile differs from the plan")


def apply(tools, plan):
    n = plan["iterations"]
    extension = {"campaign": plan["campaign"], "seed": None, "wideIterations": plan["wideIterations"]}
    archive, route, points = short.read(SHORT), short.read(ROUTE), short.read(PRIORITY)
    before = aoe_combined.digest(archive)
    # A plan may rely on the replay a former work folder of the same campaign already holds.
    armor_additions = plan.get("verifyArmorBaselines", False)
    if armor_additions:
        if plan.get("remeasure") or not plan.get("add") or any(
                slot not in short.ARMOR_SLOTS for slots in plan["add"].values() for slot in slots):
            raise ValueError("Only additive armor measurements can use archived armor controls")
    replayed = 0 if armor_additions else replay_summary(Path(plan.get("replayWork", tools.work)), archive)
    matched_baselines = 0
    found = profiles_by_key()
    staged_profiles = {}
    units = tools.work / "units"
    remeasured_blocks = []
    keys = sorted(set(plan.get("add", {})) | set(plan.get("remeasure", {})))
    for key in keys:
        path, active = found[key]
        record, route_record, point_record = archive["specs"][key], route["specs"][key], points["specs"][key]
        old = measured(active, record)
        inputs = done(units / key / "inputs.json")
        profile = inputs["profile"]
        if profile != planned_profile(key, old, plan, tools.items, tools.client):
            raise ValueError(f"{key}: measured profile differs from the plan")
        whole = key in plan.get("remeasure", {})
        if whole:
            record["iterations"] = n
            record["campaign"] = plan["campaign"]
            route_record["campaign"] = plan["campaign"]
            point_record["campaign"] = plan["campaign"]
        for side in profile["races"]:
            base = units / key / side
            factions, route_side = record["factions"][side], route_record["factions"][side]
            matching = 0
            if whole:
                record["scalingControls"][side] = done(base / "controls.json")
            for slot in profile["slots"]:
                if slot in ("main", "off"):
                    continue
                got_short, got_route = done(base / f"short-{slot}.json"), done(base / f"route-{slot}.json")
                if got_short is None or got_route is None:
                    if whole or slot in plan.get("add", {}).get(key, {}):
                        raise ValueError(f"{key} {side} {slot}: not measured")
                    continue
                if whole:
                    factions[slot] = got_short
                    route_side[slot] = got_route[slot]
                    remeasured_blocks.append(f"{key}/{side}/{slot}")
                else:
                    if factions[slot].get("extension") and route_side[slot].get("extension"):
                        matching += 1
                    _merge(factions[slot], got_short["items"], n,
                           {**extension, "seed": short.SEED, "baseline": got_short["baseline"],
                            "baselineSchoolPct": got_short["baselineSchoolPct"],
                            "baselineTargetsHitPerPack": got_short["baselineTargetsHitPerPack"]})
                    _merge(route_side[slot], got_route[slot]["items"], n,
                           {**extension, "seed": dungeon.SEED, **_baseline_fields(got_route[slot])})
            if armor_additions:
                if not matching:
                    raise ValueError(f"{key} {side}: no prior short and route armor baseline independently reproduced")
                matched_baselines += matching * 2
            got_short, got_route = done(base / "short-weapons.json"), done(base / "route-weapons.json")
            if got_short is not None:
                if whole:
                    for hand in ("main", "off"):
                        if hand in got_short:
                            factions[hand] = got_short[hand]
                            route_side[hand] = got_route[hand]
                            remeasured_blocks.append(f"{key}/{side}/{hand}")
                else:
                    merge_short_weapons(factions, got_short, n, {**extension, "seed": short.SEED})
                    merge_route_weapons(route_side, got_route, n, {**extension, "seed": dungeon.SEED})
            proof = done(base / "priority.json")
            if proof is not None:
                side_points = point_record["factions"][side]
                if whole:
                    point_record["factions"][side] = proof
                else:
                    if (proof["controlGain"], proof["controlSE"]) != (side_points["controlGain"], side_points["controlSE"]):
                        raise ValueError(f"{key} {side}: priority calibration differs from the archive")
                    side_points["sets"] += proof["sets"]
                    side_points["ranged"] += proof["ranged"]
        rot, gear = inputs["rotation"], inputs["gear"]
        staged_profiles[key] = (path, profile)
        digest = rules.profile_digest(profile, short.PROFILES)
        record["profileSha256"] = route_record["profileSha256"] = point_record["profileSha256"] = digest
        record["inputsSha256"] = hashlib.sha256(json.dumps([profile, rot, gear], sort_keys=True).encode()).hexdigest()
        for slot, ids in profile["slots"].items():
            for item_id in ids:
                archive["itemStats"][str(item_id)] = rules.native_stats(tools.items[item_id])
    ranked = [staged_profiles.get(k, found[k])[1] for k in archive["specs"]]
    archive["comparisonNames"] = short.comparison_names(ranked, tools.items)
    archive.setdefault("extensions", []).append({
        "campaign": plan["campaign"], "iterations": n, "wideIterations": plan["wideIterations"],
        "tool": "simulate_aoe_extend.py",
        "toolSha256": hashlib.sha256((HERE / "simulate_aoe_extend.py").read_text(encoding="utf-8").encode()).hexdigest(),
        "added": plan.get("add", {}), "remeasured": sorted(plan.get("remeasure", {})),
        **({"droppedEffects": sorted(plan["dropEffects"])} if plan.get("dropEffects") else {})})
    refined = [b for b in route["refinedBlocks"] if b not in remeasured_blocks]
    route["refinedBlocks"] = refined
    route.setdefault("extensions", []).append({
        "campaign": plan["campaign"], "iterations": n, "remeasuredBlocks": sorted(remeasured_blocks),
        "shortArchiveSha256Before": before, "replayedIdentical": replayed,
        **({"matchedArmorBaselines": matched_baselines} if armor_additions else {})})
    route["shortArchiveSha256"] = aoe_combined.digest(archive)
    if not armor_additions:
        points.setdefault("extensions", []).append({"campaign": plan["campaign"], "iterations": priority.ITERATIONS})
    # Validate all factions, slots and controls before replacing an active profile.
    for path, profile in staged_profiles.values():
        write_profile(path, profile)
    with tempfile.NamedTemporaryFile("w", dir=CORRECTIONS, encoding="utf-8", newline="\n", delete=False) as fh:
        json.dump(archive, fh, indent=2)
        fh.write("\n")
    Path(fh.name).replace(SHORT)
    dungeon.save(ROUTE, route)
    dungeon.save(PRIORITY, points)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("step", choices=("replay", "measure", "apply", "item-measure", "item-apply"))
    parser.add_argument("--wowsims", type=Path, required=True)
    parser.add_argument("--work", type=Path, required=True)
    parser.add_argument("--plan", type=Path)
    args = parser.parse_args()
    if args.step == "replay":
        replay(Tools(args.wowsims, args.work))
        return
    plan = json.loads(args.plan.read_text(encoding="utf-8"))
    item_step = args.step.startswith("item-")
    if item_step != ("item" in plan) or (item_step and plan["item"] not in plan.get("dropEffects", [])):
        raise ValueError("An item step needs a plan naming the item and dropping its effect, and only it")
    tools = Tools(args.wowsims, args.work, plan.get("dropEffects", ()))
    if plan["iterations"] < 2 or tools.revision != short.read(SHORT)["wowsims"]:
        raise ValueError("Use the archive's WoWSims revision and a real fight count")
    {"measure": measure, "apply": apply, "item-measure": item_measure, "item-apply": item_apply}[args.step](tools, plan)


if __name__ == "__main__":
    main()
