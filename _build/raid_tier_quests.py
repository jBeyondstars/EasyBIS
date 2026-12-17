"""Level-60 raid tier obtained by purifying a corrupted token at Loren Ravenlock."""
from functools import lru_cache
import json
from pathlib import Path


@lru_cache(maxsize=1)
def read():
    return json.loads((Path(__file__).parent / "corrections/raid_tier_quests.json").read_text(encoding="utf-8"))


def reference(token, quest):
    """What stands for the quest in a source: its id, or "t<token>" while no source gives one."""
    return str(quest["id"] or f"t{token}")


SLOTS = {1: "head", 3: "shoulder", 5: "chest", 20: "chest", 10: "hands", 7: "legs", 8: "feet"}


def apply(db):
    data = read()
    for key, row in data["rewards"].items():
        number = int(key)
        owner = row["owner"]
        quest = data["quests"][str(row["token"])]
        item = db.items.setdefault(number, dict(name=row["name"], groups=frozenset(), flags="n", side="",
                                                twin=None, limit=None, sources=[]))
        item["groups"] = (item["groups"] - {"u"}) | {"q"}
        item.pop("phase", None)  # replace the phase of a previously unsourced item with its quest's
        number_or_token = reference(row["token"], quest)
        if not any(s[:2] == ["q", number_or_token] for s in item["sources"]):
            item["sources"].insert(0, ["q", number_or_token, quest["name"], "60", "", "f" if quest["id"] else "c"])
        if number not in db.gear or db.meta["version"][:10] < data["date"]:
            db.gear[number] = dict(inv=row["inv"], kind=row["kind"], req=60, dps=0.0, wand=False,
                                   armor=row["armor"], stats={int(k): v for k, v in row["stats"].items()})
        # ForeverDB prorates the set thresholds over its pieces. A single substitution
        # in these estimates does not establish that the character reaches a threshold.
        db.extra.get(number, {}).pop("set", None)
        db.game_classes[number] = frozenset((owner,))
        entries = db.classes[owner]["pools"][SLOTS[row["inv"]]]
        if not any(item_id == number for item_id, level in entries):
            entries.append((number, 60))
    return frozenset(map(int, data["rewards"]))
