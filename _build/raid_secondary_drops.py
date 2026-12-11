"""Observed raid alternatives for items already obtainable in the pre-raid catalogue."""
from functools import lru_cache
import json
from pathlib import Path

import phases
import raid_launch


@lru_cache(maxsize=1)
def read():
    return json.loads((Path(__file__).parent / "corrections/raid_secondary_drops.json").read_text(encoding="utf-8"))


def apply(db):
    primary = {(int(key), source["instance"], source["encounter"])
               for key, row in raid_launch.read()["items"].items() for source in row["sources"]}
    included = set()
    for encounter in read()["encounters"]:
        instance, name = encounter["instance"], encounter["encounter"]
        route = ["d", str(instance), name]
        for key in encounter["items"]:
            number = int(key)
            item = db.items.get(number)
            if not item or (number, instance, name) in primary or phases.item_phase(item) != phases.PRE_RAID:
                continue
            sources = item["sources"]
            if not any(s[0] != "u" and phases.source_phase(s, item["name"]) == phases.PRE_RAID for s in sources):
                continue
            # Keep all independent acquisition routes. Replace a historical record
            # for this very encounter, including an old Classic percentage.
            item["sources"] = [s for s in sources if s[:3] != route] + [[*route, "", "1", "w"]]
            included.add(number)
    return included
