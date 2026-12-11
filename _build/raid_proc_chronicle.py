"""Screen cached Chronicle external-API combatant_info streams for equipped items.

The cache contains chronicle-index-1.json and chronicle/<UUID>-combatant_info.bin.
"""

import argparse
from collections import Counter, defaultdict
import gzip
import hashlib
import json
from pathlib import Path


ITEMS = {278217, 278229, 278461, 278304, 17067}
CONTROL = 13353
BASE = "https://forever.chronicleclassic.com/api/external/v1/raidlogs/instances/"


def varint(data, position):
    value = 0
    for shift in range(0, 70, 7):
        if position >= len(data):
            raise ValueError("truncated varint")
        byte = data[position]
        position += 1
        value |= (byte & 127) << shift
        if byte < 128:
            return value, position
    raise ValueError("invalid varint")


def blob(data, position):
    length, position = varint(data, position)
    if position + length > len(data):
        raise ValueError("truncated block")
    return data[position : position + length], position + length


def fields(data):
    result = defaultdict(list)
    pos = 0
    while pos < len(data):
        key, pos = varint(data, pos)
        field, wire = divmod(key, 8)
        if wire == 0:
            val, pos = varint(data, pos)
        elif wire == 2:
            val, pos = blob(data, pos)
        elif wire in (1, 5):
            width = 8 if wire == 1 else 4
            val = data[pos : pos + width]
            if len(val) != width:
                raise ValueError("truncated fixed-width field")
            pos += width
        else:
            raise ValueError(f"unsupported protobuf wire type {wire}")
        result[field].append(val)
    return result


def records(payload):
    data = gzip.decompress(payload) if payload.startswith(b"\x1f\x8b") else payload
    pos = 0
    while pos < len(data):
        encounter, pos = blob(data, pos)
        origin, pos = varint(data, pos)
        count, pos = varint(data, pos)
        body, pos = blob(data, pos)
        offset = 0
        for _ in range(count):
            msg, offset = blob(body, offset)
            info = fields(msg)
            meta = fields(info[1][0])
            # int64 offsets use signed two's complement.
            millis = meta.get(2, [0])[0]
            if millis >= 2**63:
                millis -= 2**64
            gear = {fields(slot).get(1, [0])[0] for slot in info[8]} - {0}
            yield (
                encounter,
                origin + millis,
                info[2][0],
                gear,
                bool(meta.get(4, [0])[0]),
            )
        if offset != len(body):
            raise ValueError("frame length does not match message count")


def audit(cache):
    index = json.loads((cache / "chronicle-index-1.json").read_bytes())
    people, snapshots, seen = set(), set(), set()
    controls, rows = set(), []
    for activity in index["activities"]:
        uuid = activity["id"]
        if uuid in seen:
            continue
        seen.add(uuid)
        payload = (cache / "chronicle" / f"{uuid}-combatant_info.bin").read_bytes()
        counts = Counter()
        frames, actors = set(), set()
        for enc, time, guid, gear, synthetic in records(payload):
            if not gear:
                continue
            player = (activity["realm"]["id"], guid)
            people.add(player)
            snapshots.add((player, time, tuple(sorted(gear))))
            frames.add(enc)
            actors.add(guid)
            counts["equipped"] += 1
            counts["syntheticFlag"] += synthetic
            for item in gear & (ITEMS | {CONTROL}):
                counts[str(item)] += 1
                if item == CONTROL:
                    controls.add(player)
        rows.append(
            dict(
                slug=activity["slug"],
                zone=activity["name"],
                url=BASE + uuid + "/events/combatant_info",
                sha256=hashlib.sha256(payload).hexdigest(),
                framesWithGear=len(frames),
                playersWithGear=len(actors),
                counts=dict(counts),
            )
        )
    return dict(
        reports=rows,
        uniqueRealmPlayers=len(people),
        uniqueRealmPlayerTimeItemSets=len(snapshots),
        positiveControlUniqueRealmPlayers=len(controls),
        itemIDs=sorted(ITEMS),
        controlID=CONTROL,
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("cache", type=Path)
    args = parser.parse_args()
    print(json.dumps(audit(args.cache), indent=2))
