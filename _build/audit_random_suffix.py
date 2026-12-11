"""Compare EasyBIS's suffix catalogue with its published PvE lists and WoWSims' item budgets."""
import argparse
from collections import Counter, defaultdict
import hashlib
import json
from pathlib import Path
import re
import subprocess


ROOT = Path(__file__).resolve().parents[1]
SLOTS = {
    1: "head", 2: "neck", 3: "shoulder", 4: "back", 5: "chest", 6: "wrist",
    7: "hands", 8: "waist", 9: "legs", 10: "feet", 11: "finger", 12: "trinket",
    13: "weapon", 14: "ranged",
}
FOCUS = (("PRIEST", "Shadow"), ("WARLOCK", "Affliction"), ("WARLOCK", "Demonology"), ("WARLOCK", "Destruction"))
FOCUS_IDS = ("PRIEST 3", "WARLOCK 1", "WARLOCK 2", "WARLOCK 3")


def read_repo(path, revision):
    if revision:
        return subprocess.check_output(["git", "show", f"{revision}:{path}"], cwd=ROOT).decode("utf-8")
    return (ROOT / path).read_text(encoding="utf-8")


def read_lists(text):
    items = defaultdict(set)
    variants = defaultdict(set)
    spec_names = {}
    for line in text.splitlines():
        section = re.fullmatch(r"([A-Z]+) = \[==\[", line)
        if section:
            cls = section[1]
            spec_names = {}
            continue
        fields = line.split("\t")
        if fields[0] == "S":
            spec_names[fields[1]] = fields[2]
        if fields[0] not in {"L", "F"} or fields[2] != "pve":
            continue
        key = (cls, spec_names[fields[1]])
        for token in fields[-1].split():
            values = token.split(":")
            item = int(values[0])
            items[key].add(item)
            if len(values) > 3 and values[3]:
                items[key].add(int(values[3]))
            if len(values) > 6 and values[6]:
                variants[key].add((item, int(values[6])))
    return items, variants


def cloth_caster(item):
    # Both classes can wear cloth, jewelry, off-hands and wands.
    # The catalogue has no Shadow Wrath roll on a main-hand weapon in this snapshot.
    if item.get("classAllowlist") or item.get("classDenylist"):
        raise ValueError(f"Check class restrictions of {item['id']}")
    if item["type"] == 13:
        return item.get("weaponType") == 5
    if item["type"] == 14:
        return item.get("rangedWeaponType") == 5
    return item.get("armorType", 0) <= 1


def report(database_path, revision):
    catalogue = json.loads(read_repo("_build/corrections/random_rolls.json", revision))
    lists, variants = read_lists(read_repo("Data/Lists.lua", revision))
    options = {item: row["bonuses"] for row in catalogue["rolls"] for item in row["items"]}
    listed = set.union(*lists.values())
    explicit = set().union(*variants.values())
    print("PvE specs:", len(lists), "catalogue items:", len(options), "item/bonus pairs:", sum(map(len, options.values())))
    print("Listed item IDs:", len(listed & options.keys()), "absent IDs:", len(options.keys() - listed))
    print("Explicit catalogue variants:", sum(bonus in options.get(item, ()) for item, bonus in explicit))

    raw = database_path.read_bytes()
    print("WoWSims db.json SHA-256:", hashlib.sha256(raw).hexdigest())
    sim = json.loads(raw)
    items = {item["id"]: item for item in sim["items"]}
    suffixes = {bonus["id"]: bonus for bonus in sim["randomSuffixes"]}
    shadow = []
    rolls_by_name = defaultdict(set)
    for item_id, bonuses in options.items():
        item = items[item_id]
        for bonus in bonuses:
            name = catalogue["names"][str(bonus)]
            if name != suffixes[bonus]["name"] or bonus not in item.get("randomSuffixOptions", ()):
                raise ValueError(f"Catalogue mismatch for {item_id}/{bonus}")
            rolls_by_name[name].add((item_id, bonus))
            if name != "of Shadow Wrath" or not cloth_caster(item):
                continue
            points = item["scalingOptions"]["0"]["randPropPoints"]
            allocation = suffixes[bonus]["stats"][11]  # WoWSims StatShadowDamage
            damage = (points * allocation + 5000) // 10000
            shadow.append((item_id, bonus, int(damage), item))

    print("Suffix families:", len(rolls_by_name))
    for name, rolls in sorted(rolls_by_name.items()):
        eligible = {item for item, _ in rolls}
        print(name, "eligible:", len(eligible), "absent IDs:", len(eligible - listed),
              "explicit rolls:", len(rolls & explicit), "/", len(rolls))
    focus_ids = {row[0] for row in shadow}
    print("Cloth caster Shadow Wrath IDs:", len(focus_ids), "slots:", dict(sorted(Counter(
        SLOTS[item["type"]] for _, _, _, item in shadow).items())))
    for key in FOCUS:
        print(*key, "listed IDs:", len(focus_ids & lists[key]), "absent IDs:", len(focus_ids - lists[key]),
              "explicit Shadow Wrath:", sum((i, b) in variants[key] for i, b, _, _ in shadow))

    print("Other catalogue IDs appearing in PvE:", sorted((listed & options.keys()) - focus_ids))
    historical = json.loads(read_repo("_build/corrections/simulated.json", revision))["specs"]
    faction = json.loads(read_repo("_build/corrections/dps_by_faction.json", revision))["profiles"]
    for spec in FOCUS_IDS:
        base_scores = [(slot, item, score) for slot, data in historical[spec]["slots"].items()
                       for item, score in data["scores"].items() if int(item) in focus_ids]
        models = {(item, row[3]) for data in faction[spec]["slots"].values() for context in data.values()
                  for item, row in context.items() if item.isdigit() and int(item) in focus_ids}
        print(spec, "base-ID historical scores:", base_scores, "faction models:", sorted(models))

    print("slot | ID | bonus | Shadow Power | name | specs listing the ID | specs listing the roll")
    for item_id, bonus, damage, item in sorted(shadow, key=lambda row: (row[3]["type"], -row[2], row[0])):
        names = [name for cls, name in FOCUS if item_id in lists[cls, name]]
        rolled = [name for cls, name in FOCUS if (item_id, bonus) in variants[cls, name]]
        print(SLOTS[item["type"]], item_id, bonus, damage, item["name"], ",".join(names) or "-", ",".join(rolled) or "-",
              sep=" | ")
    print("Selected base stats before the suffix (WoWSims stat and mob IDs):")
    for item_id in (862, 10787, 10796, 11766, 11934, 13386, 13409):
        scale = items[item_id]["scalingOptions"]["0"]
        print(item_id, scale.get("stats", {}), "target-specific:", scale.get("mobTypeStats", []))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("database", type=Path, help="WoWSims Forever assets/database/db.json")
    parser.add_argument("--revision", help="Read the EasyBIS catalogue and lists from this Git revision")
    args = parser.parse_args()
    report(args.database, args.revision)
