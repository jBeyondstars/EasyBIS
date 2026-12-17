"""Package the compared priest gear in the same JSON layout as the local Virtuous example."""

import csv
import json
from zipfile import ZipFile, ZipInfo, ZIP_DEFLATED

import raid_fix_healers as heal
from raid_fix_stats import DOC

SLOTS = "HEAD NECK SHOULDERS BACK CHEST WRISTS HANDS WAIST LEGS FEET FINGER_1 FINGER_2 TRINKET_1 TRINKET_2 MAIN_HAND OFF_HAND RANGED".split()
LABELS = {
    "4": "4-t1",
    "5 gants": "5-t1-gants",
    "5 jambes": "5-t1-jambes",
    "5 jambes + 3 Vertueux": "5-t1-3-vertueux",
    "2 + 6 Vertueux": "2-t1-6-vertueux",
    "0 + 6 Vertueux": "6-vertueux",
    "6": "6-t1",
}
ARCHIVE = DOC / "pretre-t1-2026-12-15.zip"


def main():
    db = heal.database()
    output = {}
    with (DOC / "correctif-raid-2026-12-15-pretre.csv").open(
        encoding="utf-8-sig"
    ) as file:
        for row in csv.DictReader(file, delimiter=";"):
            label = row["Tenue"]
            if label not in LABELS or row["Combat"] != "soutenu":
                continue
            spec, weapon = row["Spécialisation"], row["Armes"]
            name = f"{'sacre' if spec == 'Sacré' else 'discipline'}/{'baton' if weapon == 'Bâton' else 'clairvoyance'}/{LABELS[label]}.json"
            ids = map(int, row["ID en ordre WoWSims"].split())
            items = [
                dict(slot=s, id=i, name=db.items[i]["name"])
                for s, i in zip(SLOTS, ids, strict=True)
                if i
            ]
            record = dict(name=f"Prêtre {spec} - {label} - {weapon}", items=items)
            if output.setdefault(name, record) != record:
                raise ValueError("Check faction-specific gear")
    if len(output) != 28:
        raise ValueError(len(output))
    with ZipFile(ARCHIVE, "w") as stream:
        for name, record in sorted(output.items()):
            stream.writestr(
                ZipInfo(name, (2026, 12, 15, 0, 0, 0)),
                json.dumps(record, ensure_ascii=False, indent=2) + "\n",
                compress_type=ZIP_DEFLATED,
            )
    with ZipFile(ARCHIVE) as stream:
        if stream.testzip() or any(
            json.loads(stream.read(k)) != v for k, v in output.items()
        ):
            raise ValueError(ARCHIVE)


if __name__ == "__main__":
    main()
