"""Summarize public ForeverDB replays, using spell fields rather than text matches."""
import argparse
from collections import Counter
from hashlib import sha256
from itertools import pairwise
import json
from pathlib import Path


SPELLS = {
    "Rotcleaver": (1306622,), "Soulrip": (1307315, 1307288), "Skyshatter": (1307696,),
    "Prism of Duality": (1308128, 1308131, 1308132), "Ancient Cornerstone Grimoire": (1305405, 17490),
}
RAIDS = {"The Barrow Deeps", "Hyjal Summit", "Onyxia's Lair"}


def audit(folder, report_id):
    base = "https://foreverdb.net"
    index = json.loads((folder / "foreverdb-reports.json").read_bytes())["reports"]
    report = json.loads((folder / f"foreverdb-{report_id}.json").read_bytes())
    if report["report"]["visibility"] != "public":
        raise ValueError("Expected a published ForeverDB replay")
    spells = {spell for ids in SPELLS.values() for spell in ids}
    players, bands, pulls = set(), [], []
    counts = Counter()
    player_gear = False
    for row in report["fights"]:
        raw = (folder / f"foreverdb-pull-{row['idx']}.json").read_bytes()
        fight = json.loads(raw)
        if fight["start"] != row["start"] or fight["zone"] != row["zone"]:
            raise ValueError("Summary and fight details disagree")
        for unit in fight["units"]:
            if unit["kind"] == "player":
                players.add(unit["guid"])
                player_gear |= bool(unit.get("items") or unit.get("gear") or unit.get("equipment"))
        for event in fight["events"]:
            if event[0] in ("c", "d", "m", "h", "a", "r", "u", "v", "z", "x"):
                if event[4] in spells:
                    counts[event[4]] += 1
                if event[0] == "x" and event[5] in spells:
                    counts[event[5]] += 1
            elif event[0] == "s" and event[3] in spells:
                counts[event[3]] += 1
            elif event[0] not in ("s", "b", "k"):
                raise ValueError(f"Unknown replay event type {event[0]}")
        bands.append((fight["start"], fight["end"]))
        pulls.append(dict(index=row["idx"], zone=fight["zone"], events=len(fight["events"]),
                          url=f"{base}/api/reports/{report_id}/fights/{row['idx']}", sha256=sha256(raw).hexdigest()))
    if any(b[0] < a[1] for a, b in pairwise(sorted(bands))):
        raise ValueError("Overlapping pulls require event deduplication")
    return dict(report=f"{base}/report/{report_id}", index=f"{base}/api/reports",
                publicIndexSize=len(index), postLaunchReports=sum(r["created"] >= "2026-12-09" for r in index),
                playersInReport=len(players), raidZonePulls=sum(p["zone"] in RAIDS for p in pulls),
                raidZoneEvents=sum(p["events"] for p in pulls if p["zone"] in RAIDS),
                reportEvents=sum(p["events"] for p in pulls), playerEquipmentAvailable=player_gear,
                matchingSpellRecords={k: {i: counts[i] for i in ids} for k, ids in SPELLS.items()},
                interpretation="No wearer denominator can be established from a replay without per-pull player equipment.",
                pulls=pulls)


if __name__ == "__main__":
    args = argparse.ArgumentParser(description=__doc__)
    args.add_argument("folder", type=Path)
    args.add_argument("report_id")
    args.add_argument("--out", type=Path, required=True)
    opt = args.parse_args()
    result = audit(opt.folder, opt.report_id)
    opt.out.write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
    print(result["raidZonePulls"], result["raidZoneEvents"], result["reportEvents"], result["matchingSpellRecords"])
