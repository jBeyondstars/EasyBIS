"""Inventory the incremental Phase 1 pool and check the installed Lua views."""
# ruff: noqa: E402
import csv
from collections import Counter, defaultdict
from pathlib import Path
import sys
from types import SimpleNamespace
from unittest.mock import patch

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(HERE / "tests")]
import aoe_combined
import aoe_eligibility as rules
import aoe_jewelry
import aoe_ranged
import aoe_references
import aoe_weapons
import fdb
import phases
from simulate_aoe import read, PROFILES
from test_addon import Game

WORK = HERE / "cache/aoe-phase1-1214"


def check(db, native, profile, slot, side, iid):
    if iid not in native:
        return "missing"
    raw, item = db.gear[iid], native[iid]
    stats = rules.native_stats(item)
    if stats != rules.client_stats(raw["stats"]):
        return "stats"
    if not aoe_references.allows_side(iid, side, item, db.items[iid]):
        return "faction"
    try:
        if slot in ("main", "off"):
            aoe_weapons.validate_client(db, profile, slot, iid, stats)
        else:
            rules.validate_slot_candidate(profile, slot, iid, stats)
    except ValueError:
        return "selection"
    try:
        if slot in ("main", "off"):
            if aoe_weapons.client_types(db, iid) != (item.get("weaponType"), item.get("handType")):
                return "weapon"
            aoe_weapons._check_weapon_damage(item, raw)
        elif slot == "ranged":
            aoe_ranged.validate_native(profile, item, raw)
        elif slot in ("finger", "trinket"):
            partner = aoe_references.paired_item(profile, side, slot)
            aoe_jewelry.validate_pair_ids(slot, iid, partner, db.items[iid]["limit"], db.items[partner]["limit"])
            aoe_jewelry.validate_pair(profile, slot, item, native[partner], side)
    except ValueError:
        return "equipment"
    return "screen"


def inventory(db, native, p1, profiles, mapping):
    # Only the phase predicate changes for this dry run. Keep the archived generator intact.
    scope = SimpleNamespace(item_phase=lambda item: 0 if phases.item_phase(item) == 1 else 9)
    with patch.object(rules, "phases", scope):
        for key, display in sorted(mapping.items()):
            profile = profiles[key]
            for side in "ah":
                for slot in profile["slots"]:
                    source = aoe_weapons if slot in ("main", "off") else rules
                    for iid in sorted(source.candidates_for_slot(db, profile, slot, side) & p1):
                        item = db.items[iid]
                        yield dict(profile=key, display=display, side=side, slot=slot, id=iid,
                                   name=item["name"], category=item["limit"] or "",
                                   status=check(db, native, profile, slot, side, iid),
                                   archived=int(iid in profile["slots"][slot]))


def views(mapping, p1):
    game = Game(saved="EasyBISDB={altCount=6}")
    ns = game.ns
    picks = game.lua.eval("""function(rows, samples)
        local result = {}
        for i,s in rows.AoePicks(samples, true) do result[i] = s[1] end
        return result
    end""")
    snapshots, raid = {}, set()
    for phase in (0, 1):
        ns.SetPhase(ns, phase)
        assert ns.Phase() == phase
        current = snapshots[phase] = {}
        for side in "ah":
            ns.SetSide(ns, side)
            for key, spec in sorted(mapping.items()):
                cls = key.split()[0]
                aoe = ns.Rows.AoeList(cls, spec)
                assert aoe is not None
                ladder = ns.Ladders.For(cls, spec, "pve")
                for slot, block in aoe.items():
                    shown = picks(ns.Rows, block)
                    current[key, side, slot] = tuple(shown[i] for i in range(1, len(shown) + 1))
                if phase == 1:
                    for slot in ns.SLOTS.values():
                        for pick in ladder[slot].best.values():
                            if pick.id in p1:
                                raid.add((key, side, slot, pick.id))
    for phase, snapshot in snapshots.items():
        ids = [i for entries in snapshot.values() for i in entries]
        print("Phase, AoE blocks, visible entries, distinct IDs, P1 IDs:",
              phase, len(snapshot), len(ids), len(set(ids)), len(set(ids) & p1))
    print("Changed placements:",sum(ids != snapshots[1].get(k) for k, ids in snapshots[0].items()))
    return raid


def summarize(rows, profiles):
    grouped = defaultdict(list)
    for row in rows:
        grouped[row["id"]].append(row)
    with (WORK / "catalogue.csv").open("w", encoding="utf-8", newline="") as out:
        writer = csv.writer(out, lineterminator="\n")
        writer.writerow(["id", "objet", "limite", "emplacements", "profils_admis", "profils_archives",
                         "premiers_choix_raid_ecartes", "ecart_stats"])
        for iid, entries in sorted(grouped.items()):
            def names(matches):
                return " ".join(sorted({Path(profiles[r["profile"]]["profile"]).stem for r in matches}))

            writer.writerow([iid, entries[0]["name"], entries[0]["category"],
                             " ".join(sorted({r["slot"] for r in entries})),
                             names(r for r in entries if r["status"] == "screen"),
                             names(r for r in entries if r["archived"]),
                             names(r for r in entries if r["raid_best"] and r["status"] != "screen"),
                             int(any(r["status"] == "stats" for r in entries))])


def compare_lists(db, profiles, mapping, destination):
    """Compare the original first pick with all Phase 1 goals, before and after quest 96411."""
    import aoe_phase1

    entries, _ = aoe_phase1.read(db)
    names = read(HERE / "corrections/aoe.json")["specs"]
    before = Game().ns.data.aoe.lists
    counts = Counter()
    with destination.open("w", encoding="utf-8", newline="") as out:
        writer = csv.writer(out, lineterminator="\n")
        writer.writerow(["profil", "faction", "emplacement", "premier_pre_raid", "objectifs_phase_1",
                         "objectifs_phase_1_apres_quete_96411", "nombre_objets_phase_1_avant_quete"])

        def display(ids):
            return " + ".join(f"{db.items[i]['name']} ({i})" for i in ids) or "Deux mains"

        def goals(block):
            return [r["id"] for r in block["items"][:block["goals"]]]

        for key, entry in entries.items():
            for side, record in entry["sides"].items():
                label = f"{key.split()[0]}:{mapping[key]}:{side}"
                slots = aoe_phase1.rankings(db, profiles[key], record)
                unlocked = aoe_phase1.rankings(db, profiles[key], record, limit=2)
                for slot in (*aoe_phase1.short.ARMOR_SLOTS, "finger", "trinket", "main", "off", "ranged"):
                    if slot not in slots:
                        continue
                    old = before[label][slot][1][1]
                    ids = goals(slots[slot])
                    after = goals(unlocked[slot])
                    new = sum(phases.item_phase(db.items[i]) == 1 for i in ids)
                    counts.update(slots=1, replaced=int(old not in ids), p1slots=int(new > 0),
                                  p1goals=new, goals=len(ids), unlocked=int(ids != after))
                    writer.writerow([Path(names[key]["profile"]).stem, "Alliance" if side == "a" else "Horde",
                                     slot, display([old]), display(ids), display(after), new])
    print("Phase 1 goals:", counts)


def main():
    db = fdb.load(HERE / "cache/ForeverDB")
    native = {i["id"]: i for i in read(HERE / "cache/ws9546/assets/database/db.json")["items"]}
    p1 = {iid for iid in db.items.keys() & db.gear.keys() if phases.item_phase(db.items[iid]) == 1}
    mapping = rules.dungeon_specializations(db)
    short = read(HERE / "corrections/aoe.json")
    profiles = {key: read(PROFILES / value["profile"]) for key, value in short["specs"].items()}
    assert profiles.keys() == mapping.keys()
    print("P1 gear, archived exclusions, other exclusions:", len(p1), len(aoe_combined.ARCHIVED_ONLY_ITEMS & p1),
          len(aoe_combined.ARCHIVED_ONLY_ITEMS - p1))
    raid = views(mapping, p1)
    rows = list(inventory(db, native, p1, profiles, mapping))
    for row in rows:
        key = (row["profile"], row["side"], row["slot"], row["id"])
        row["raid_best"] = int(key in raid)
        raid.discard(key)
    print("Raid P1 picks outside pool:", len(raid), sorted({i[-1] for i in raid}))
    for label, grouped in (("pool", rows), ("screen", [r for r in rows if r["status"] == "screen"]),
                           ("archived", [r for r in rows if r["archived"]]),
                           ("raid", [r for r in rows if r["raid_best"]])):
        print(label, len(grouped), len({r["id"] for r in grouped}), Counter(r["status"] for r in grouped))
        print(Counter(r["slot"] for r in grouped))
        print(Counter(r["category"] for r in grouped))
    for key in sorted(mapping):
        subset = [r for r in rows if r["profile"] == key and r["status"] == "screen"]
        print(key, len({r["id"] for r in subset}), len(subset), len({r["slot"] for r in subset}))
    WORK.mkdir(exist_ok=True)
    if "--compare" in sys.argv:
        compare_lists(db, profiles, mapping, WORK / "comparaisons.csv")
    summarize(rows, short["specs"])
    with (WORK / "inventory.csv").open("w", encoding="utf-8", newline="") as out:
        writer = csv.DictWriter(out, fieldnames=rows[0], lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)


if __name__ == "__main__":
    main()
