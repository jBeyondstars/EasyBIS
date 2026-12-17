"""Audit the next release's isolated comparison files without exporting any Lua data."""

# ruff: noqa: E402
import csv
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
import phase1_next as nxt
import phases

root = nxt.WORK
a = nxt.old
read = nxt.sim.pack.read


def check(value, context):
    if not value:
        raise ValueError(context)


def write(name, fields, rows):
    with (root / name).open("w", encoding="utf-8-sig", newline="") as out:
        writer = csv.writer(out, delimiter=";")
        writer.writerow(fields)
        writer.writerows(rows)


def goals(slots, slot):
    block = slots.get(slot, {"items": [], "goals": 0})
    return [r["id"] for r in block["items"][: block["goals"]]]


def verify(db, side, slots, seen, limit):
    gear = []
    for slot in a.short.EQUIPMENT_SLOTS:
        ids = goals(slots, slot.rstrip("12"))
        pos = int(slot.endswith("2"))
        gear.append({"id": ids[pos]} if pos < len(ids) else {})
    issue = a.gear_problem(gear, db, side, artisan_limit=limit)
    check(not issue, issue)
    for slot, block in slots.items():
        ids = [row["id"] for row in block["items"]]
        check(len(ids) == len(set(ids)) <= block["goals"] + 6, slot)
        for row in block["items"]:
            for i in [row["id"], row.get("partner"), row.get("pairedItem")]:
                if i:
                    check(phases.item_phase(db.items[i]) <= 1, i)
                    check(not seen or "s" in db.items[i]["flags"], i)
        if slot in ("finger", "trinket") and block["goals"] == 2:
            x, y = block["items"][:2]
            check((x["pairedItem"], y["pairedItem"]) == (y["id"], x["id"]), slot)
    if goals(slots, "main"):
        check(slots["main"]["items"][0]["partner"] == next(iter(goals(slots, "off")), 0), "off")


def run():
    db = nxt.sim.fdb.load(nxt.HERE / "cache/ForeverDB")
    archive, _ = a.read(db)
    digest = a.digest_file(a.ARCHIVE)
    profiles = a.profiles()
    mapping = a.rules.dungeon_specializations(db)
    aoe, raid = [], []
    controls = 0

    def labels(ids):
        return " + ".join(f"{db.items[i]['name']} ({i})" for i in ids if i)

    for k in sorted(archive):
        for s in "ah":
            name = k + s + ".json"
            test = read(root / "control" / name)
            entry = read(root / "targeted" / name)
            for record in [entry, test]:
                check(
                    (record["revision"], record["previous"], record["source"], record["key"], record["side"])
                    == (nxt.REVISION, a.REVISION, digest, k, s),
                    name,
                )
            check(len(test["rows"]) == 18 and all(r["identical"] for r in test["rows"]), name)
            controls += len(test["rows"])
            a.validate(db, k, profiles[k], s, entry["record"])
            for seen, limit in [(False, 1), (False, 2), (True, 1)]:
                old = a.rankings(db, profiles[k], archive[k]["sides"][s], seen, limit)
                new = a.rankings(db, profiles[k], entry["record"], seen, limit)
                verify(db, s, new, seen, limit)
                for slot in sorted(set(old) | set(new)):
                    before, after = goals(old, slot), goals(new, slot)
                    if sorted(before) != sorted(after):
                        check(slot in ("main", "off", "ranged", "trinket"), (k, s, slot))
                        aoe.append([k, s, int(seen), limit, slot, labels(before), labels(after)])
            key = f"{k.split()[0]}-{mapping[k]}-{s}"
            trial = read(root / "raid-aligned" / (key + ".json"))
            check(
                trial["name"] == key
                and trial["new"] == nxt.REVISION
                and trial["rows"][0]["group"] == "reference",
                key,
            )
            base = trial["rows"][0]["gear"]
            for row in trial["rows"]:
                pairs = [
                    (x.get("id"), y.get("id"))
                    for x, y in zip(base, row["gear"], strict=True)
                    if x.get("id") != y.get("id")
                ]
                gain, se = row["gain"], row["se"]
                raid.append(
                    [
                        k,
                        s,
                        row["group"],
                        labels([x for x, y in pairs]),
                        labels([y for x, y in pairs]),
                        round(gain, 3),
                        round(se, 3),
                        int(gain > max(1, 3 * se)),
                        round(trial["referenceShift"], 3),
                        round(trial["referenceSE"], 3),
                        trial["consumableChanges"],
                        row["effects"],
                    ]
                )
    write(
        "aoe.csv",
        [
            "Profil",
            "Faction",
            "Objets observés uniquement",
            "Limite artisan",
            "Emplacement",
            "1.13.8",
            "Candidat",
        ],
        aoe,
    )
    write(
        "raid.csv",
        [
            "Profil",
            "Faction",
            "Test",
            "Retrait",
            "Ajout",
            "Gain DPS",
            "Erreur standard",
            "À confirmer",
            "Écart référence",
            "Erreur référence",
            "Consommables remplacés",
            "Dégâts moyens des effets par combat (par identifiant)",
        ],
        raid,
    )
    print("Paired controls", controls, "AoE changes", len(aoe), "raid cases", len(raid))
    for row in aoe:
        if row[2:4] == [0, 1] and row[1] == "a":
            print(*row)
    for row in raid:
        if row[7] or (row[2] == "reference" and abs(row[8]) > max(1, 3 * row[9])):
            print(*row[:10])


if __name__ == "__main__":
    run()
