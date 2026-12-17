"""Translate the December 14 budgets for an isolated, reversible ranking comparison."""

from collections import defaultdict
from copy import deepcopy
import json

from raid_fix_engine import HERE, ENGINE, WORK, SOURCE, changed, sim
from raid_sim_items import STATS, MOB_TYPES
import phases
from raid_budgets import saved as saved

# These five target-only bonuses are missing in WoWSims. Never give them to a neutral boss.
TARGETS = {
    278614: (130, 42),
    278668: (139, 19),
    278961: (131, 60),
    278659: (139, 28),
    291869: (139, 53),
}
CLIENT = HERE / "cache/raid-watch-20261215/hotfix-71427-server-rows.json"
DOC = HERE.parent / "docs/audit-forever"


def plain(gear):
    result = defaultdict(int)
    for k, v in gear["stats"].items():
        for dest in STATS.get(k, ()):
            result[str(dest)] += v
    if gear["armor"]:
        result["27"] += gear["armor"]
    return dict(result)


def translated(i, original, item):
    gear = deepcopy(original)
    budget = item["scalingOptions"]["0"]
    values = {int(k): v for k, v in budget.get("stats", {}).items()}
    reverse = {v[0]: k for k, v in STATS.items() if len(v) == 1}
    gear["armor"] = values.pop(27, 0)
    stats = {k: v for k, v in original["stats"].items() if k not in STATS and k < 125}
    if 14 in values:
        stats[38] = values.pop(14)
        values[15] = values.get(15, 0) - stats[38]
    if 124 in original["stats"]:
        all_res = {values.pop(k) for k in range(32, 37)}
        if len(all_res) != 1:
            raise ValueError(f"{i}: changed all-resistance model")
        stats[124] = all_res.pop()
    if 4 in values and values[4] == values.get(5) and 41 not in original["stats"]:
        stats[45] = values.pop(4)
        values.pop(5)
    for k, v in values.items():
        if v:
            stats[reverse[k]] = v
    for target in budget.get("mobTypeStats", []):
        for mob in target["mobTypes"]:
            key = next(k for k, v in MOB_TYPES.items() if v == mob)
            for s, amount in target["stats"].items():
                if s in ("14", "5"):
                    stats[key + (8 if s == "5" else 0)] = amount
    if i in TARGETS:
        k, v = TARGETS[i]
        stats[k] = v
    gear["stats"] = stats
    if "weaponDamageMin" in budget:
        lo, hi, delay = (
            budget["weaponDamageMin"],
            budget["weaponDamageMax"],
            item["weaponSpeed"],
        )
        gear["weapon_hit"] = [lo, hi, delay]
        gear["dps"] = round((lo + hi) / (2 * delay), 2)
    if plain(gear) != budget.get("stats", {}):
        raise ValueError(f"{i}: stat round-trip failed")
    return gear


def snapshot(db):
    records = changed()
    previous = {
        x["id"]: x for x in sim.pack.read(ENGINE / "assets/database/db.json")["items"]
    }
    client = sim.pack.read(CLIENT)["ItemSparse"]
    changes = {}
    for i, rec in sorted(records.items()):
        row = client[str(i)]
        if row["ItemLevel"] != rec["scalingOptions"]["0"]["ilvl"] or row[
            "ItemDelay"
        ] != round(1000 * rec.get("weaponSpeed", 0)):
            raise ValueError(f"{i}: server level or delay differs")
        if i not in db.gear:
            continue
        gear = db.gear[i]
        if phases.item_phase(db.items[i]) != 1 or plain(gear) != previous[i][
            "scalingOptions"
        ]["0"].get("stats", {}):
            raise ValueError(
                f"{i}: unexpected baseline, check other work before reapplying"
            )
        changes[i] = {"before": gear, "after": translated(i, gear, rec)}
    if len(changes) != 330:
        raise ValueError("Check catalogue changes since 1.13.8")
    return changes


def apply(db, changes):
    for i, row in changes.items():
        if db.gear[i] not in (row["before"], row["after"]):
            raise ValueError(f"Unrecognized data for {i}")
    for i, row in changes.items():
        db.gear[i] = deepcopy(row["after"])


if __name__ == "__main__":
    db = sim.fdb.load(HERE / "cache/ForeverDB")
    delta = snapshot(db)
    apply(db, delta)
    print(len(delta), sum(x["before"] != x["after"] for x in delta.values()))
    (WORK / "equipment.json").write_text(
        json.dumps({"source": SOURCE, "changes": delta}, sort_keys=True),
        encoding="utf-8",
    )
