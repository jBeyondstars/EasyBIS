"""Run a small Phase 1 dungeon comparison without changing the publication archives."""
# ruff: noqa: E402
import argparse
import csv
import json
from pathlib import Path
import statistics
import subprocess
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import simulate_aoe as short
import simulate_dungeon as route
import aoe_jewelry
import phases
from raid_sim_profiles import gear_problem

ENGINE = HERE / "cache/ws9546"
PRESETS = HERE / "cache/wowsims-src-9a96feab"
WORK = HERE / "cache/aoe-phase1-1214"
N = 4000
# First ID is the installed AoE leader for the slot in both factions.
CASES = {
    "mage-fire": {"finger": [22433, 278395, 275982, 275977]},
    "warrior-fury": {"finger": [260219, 278433, 278311, 278426], "waist": [19044, 278616, 279497, 278303]},
    "hunter-marksmanship": {"waist": [18393, 278308, 278256], "back": [13340, 278259, 278412]},
    "rogue-combat": {"back": [13340, 278259, 278412], "finger": [13098, 278433, 278311, 278426]},
}


def build():
    WORK.mkdir(exist_ok=True)
    overlay = WORK / "pack.json"
    overlay.write_text(json.dumps({"Replace": {
        str(ENGINE / "sim/core/easybis_pack.go"): str(short.PROFILES / "dungeon_target.go")}}))
    short.build_native(ENGINE, overlay, WORK / "pack.exe", "./cmd/wowsimcli")
    short.build_native(ENGINE, route.route.write_overlay(ENGINE, WORK), WORK / "route.exe", HERE / route.NATIVE)


def compare(profile, side, rot, gear, slot, ids, items, db):
    race = profile["races"][side]
    packs, requests = [], []
    for iid in [0, *ids]:
        if iid:
            stats = short.eligibility.native_stats(items[iid])
            if iid in (279497, 278308):
                # Challenge the pre-raid caster exclusion with two hybrid belts.
                assert stats == short.eligibility.client_stats(db.gear[iid]["stats"])
                assert stats["agility"] >= 12 and (stats.get("strength") or stats.get("crit"))
            else:
                short.eligibility.validate_sources(profile, iid, stats, db.gear[iid]["stats"], slot)
            if slot == "finger":
                other = short.references.paired_item(profile, side, slot)
                aoe_jewelry.validate_pair(profile, slot, items[iid], items[other], side)
                assert gear["items"][short.EQUIPMENT_SLOTS.index("finger2")]["id"] == other
        req = short.make_request(profile, race, rot, gear, slot, iid, N)
        result = short.run_request(WORK / "pack.exe", WORK, req)
        packs.append(short.samples(result, N, profile["damageChecks"], profile.get("requiredPet"))[0])
        # Only passive swaps. Reject a case if it would need an activation trial.
        [(_, request)] = route.variants(PRESETS, profile, race, rot, gear, slot, iid, N, items, route.SEED)
        requests.append(request)
    payload = {"Trials": requests, "Mana": profile["class"] not in ("ROGUE", "WARRIOR"),
               "Packs": [len(p) for p in route.route.PACKS], "Pet": profile.get("requiredPet", "")}
    observations = json.loads(subprocess.check_output([WORK / "route.exe"], input=json.dumps(payload), encoding="utf-8"))
    routes = [route.measure_options([{"activation": []}], [o])[0] for o in observations]
    assert len(routes) == len(packs) and all(len(r) == N for r in routes)
    rows = []
    for index, iid in enumerate(ids[1:], 2):
        row = dict(side=side, slot=slot, leader=ids[0], candidate=iid, name=db.items[iid]["name"], n=N)
        for label, samples in (("pack", packs), ("route", routes)):
            baseline = statistics.mean(samples[0])
            gain, se = short.difference(samples[index], samples[1])
            row[label] = 100 * gain / baseline
            row[label + "_se"] = 100 * se / baseline
        row["points"] = (row["pack"] + row["route"]) / 2
        row["se_bound"] = (row["pack_se"] + row["route_se"]) / 2
        rows.append({k: round(v, 5) if isinstance(v, float) else v for k, v in row.items()})
    return rows


def change_armor(profile, gear, side, db, items, ns):
    """Replace only the Phase 1 picks in the first ten slots. Preserve all enchants."""
    ns.SetSide(ns, side)
    ladder = ns.Ladders.For(profile["class"], profile["spec"], "pve")
    for pos, slot in enumerate(short.EQUIPMENT_SLOTS[:10]):
        iid = ladder[slot].best[1].id
        if phases.item_phase(db.items[iid]) == 1:
            assert short.eligibility.native_stats(items[iid]) == short.eligibility.client_stats(db.gear[iid]["stats"])
            gear["items"][pos]["id"] = iid
    assert not gear_problem(gear["items"], db, side)
    return gear


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--phase1", action="store_true", help="Repeat the comparisons with Phase 1 armor")
    phase1 = parser.parse_args().phase1
    if phase1:
        sys.path.insert(0, str(HERE / "tests"))
        from test_addon import Game
        ns = Game().ns
        ns.SetPhase(ns, 1)
    build()
    items = {it["id"]: it for it in short.read(ENGINE / "assets/database/db.json")["items"]}
    db = short.fdb.load(HERE / "cache/ForeverDB")
    rows = []
    for name, slots in CASES.items():
        p = short.read(short.PROFILES / (name + ".json"))
        rot = short.read_preset(PRESETS, WORK / "pack.exe", short.PROFILES / p["dungeonRotation"]
                                if "dungeonRotation" in p else PRESETS / p["rotation"])
        for slot, ids in slots.items():
            for side in "ah":
                gear = short.reference_equipment(PRESETS, WORK / "pack.exe", p)
                if phase1:
                    change_armor(p, gear, side, db, items, ns)
                print(name, slot, side, flush=True)
                for row in compare(p, side, rot, gear, slot, ids, items, db):
                    rows.append(dict(profile=name, **row))
                    print(row["candidate"], row["points"], row["se_bound"], flush=True)
    filename = "pilot-armor.csv" if phase1 else "pilot.csv"
    with (WORK / filename).open("w", encoding="utf-8", newline="") as out:
        writer = csv.DictWriter(out, fieldnames=rows[0], lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)


if __name__ == "__main__":
    main()
