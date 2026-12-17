"""December raid budgets for reviewed lists. Keep measured inputs for other profiles intact."""

from copy import copy
from functools import lru_cache
import json
from pathlib import Path

SOURCE = "35c457067d324d6dc2e32482d17789246b9835c9"


def saved():
    path = Path(__file__).with_name("corrections") / "raid_fix_20261215.json"
    data = json.loads(path.read_text(encoding="utf-8"))
    if data["source"] != SOURCE or len(data["changes"]) != 330:
        raise ValueError("Check December 15 input")
    changes = {int(i): row for i, row in data["changes"].items()}
    for row in changes.values():
        for gear in row.values():
            gear["stats"] = {int(k): v for k, v in gear["stats"].items()}
    return changes


@lru_cache(maxsize=1)
def _changes():
    return saved()


def reviewed(db):
    result = copy(db)
    result.gear = db.gear.copy()
    for i, row in _changes().items():
        if i not in result.gear:
            continue
        if result.gear[i] not in (row["before"], row["after"]):
            raise ValueError(f"Unrecognized data for {i}")
        result.gear[i] = row["after"]
    return result
