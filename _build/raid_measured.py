"""Use significant same-outfit comparisons without translating DPS, HPS or threat into EP."""
from collections import defaultdict
from dataclasses import replace
from functools import lru_cache
import gzip
import hashlib
import json
import math
from pathlib import Path

from raid_sim_profiles import SLOTS, player


DIRECTORY = Path(__file__).parent / "corrections"
# Immutable identities of the two raid campaigns. The active simulator may change.
VERIFIED_REVISION = "362ce26ac4fd1389f65feac5bfdb630131fbfbd9"
PLAN = "e8d94e266f3cb090caab9843d052792611cef47de01fd4dbcd30272c8405ed3e"
ARCHIVE_CLI = "2a657b9d14a8be5df215310549d42d96aec29302aa380064056a6d4dc5016e59"
ARCHIVE_DB = "fbfc9c8e0bc01be84a5d32e4d5c3bde9d8aebe7d60f8ee34ea50e674e0b1e1a4"
ARCHIVE_FILENAME = "raid_measured_dps_paired_20261210.json"
ARCHIVE_PROTOCOL = "paired DPS, simultaneous 95% confidence intervals within each equipped setup"
UPDATE_REVISION = "9a96feab5829b3d4a6e62441902de39b2b4b1259"
UPDATE_PLAN = "e14914a668104bdf3c86b88a28030434730b909c75043d78b915ad3d7f582476"
UPDATE_SELECTION = "bda1b43236d8b82711768d54d1ee634e46ba7cf0d22486c4c9bab38c6d73e326"
UPDATE_CLI = "58cea8c4f628224ae5830ee26b88018d8c63ffba45aa137d1224b4c837e8d56b"
UPDATE_DB = "11631521dcb5fb2dff8b3e910459eef170fb9b96f9bfe566162cdfdf7e77f843"
UPDATE_SWING = "e939a248dfbfd71fcf6e478e7bda8f14cf2d2e41e036166536b54ead42583336"
UPDATE_FILENAME = "raid_measured_20261211.json"

# Both signed reference suits use the same malfunctioning warrior APL. Across
# every completed generic swap it casts no Mortal Strike (21553) or Bloodthirst
# (23894); the raid already supplies the debuff that the APL repeatedly refreshes.
# A different signed campaign, including a corrected APL, is independently eligible.
INACTIVE_WARRIORS = {f"WARRIOR-{spec}-{side}" for spec in (1, 2) for side in "ah"}
INACTIVE_ROTATIONS = {PLAN: INACTIVE_WARRIORS, UPDATE_PLAN: INACTIVE_WARRIORS}


def verified_profiles(data):
    excluded = INACTIVE_ROTATIONS.get(data.get("plan"), ())
    return ((profile, slots) for profile, slots in data["profiles"].items() if profile not in excluded)


def dps_edges(samples, launches):
    """The sum of paired SEs bounds the SE of their difference at any covariance."""
    for high, (winner, win, win_se, _) in enumerate(samples):
        for loser, loss, loss_se, _ in samples[high + 1:]:
            if winner not in launches and loser not in launches:
                continue
            gap = win - loss
            if abs(gap) > 2 * (win_se + loss_se):
                yield (winner, loser) if gap > 0 else (loser, winner)


def reachable_pairs(pairs):
    successors = defaultdict(set)
    for winner, loser in pairs:
        successors[winner].add(loser)
    closure = set()
    for start in list(successors):
        reached = set()
        queue = list(successors[start])
        while queue:
            item = queue.pop()
            if item not in reached:
                reached.add(item)
                queue.extend(successors.get(item, ()))
        closure.update((start, item) for item in reached)
    return closure


def add_update(result, data):
    """Preserve historical orders except where significant new results contradict them."""
    for profile, slots in verified_profiles(data):
        for slot, groups in slots.items():
            fresh = defaultdict(set)
            for group in groups:
                tested = set(group["items"])
                for edge in group["edges"]:
                    pair = (edge["winner"], edge["loser"])
                    if pair[0] == pair[1] or not tested.issuperset(pair):
                        raise ValueError(f"Invalid measured comparison for {profile} {slot}")
                    fresh[group.get("companion")].add(pair)
            for companion, current in fresh.items():
                proof = result[profile, slot][companion]
                new_paths = reachable_pairs(current)
                if any(a == b for a, b in new_paths):
                    raise ValueError(f"Contradictory new comparisons for {profile} {slot}")
                historic = {(a, b) for a, b in proof - current if (b, a) not in new_paths}
                paths = reachable_pairs(current | historic)
                # If an old chain collectively opposes a new result, none of its
                # disputed links can be chosen over the others on the evidence.
                proof.intersection_update((a, b) for a, b in historic if (b, a) not in paths)
                proof.update(current)


@lru_cache(maxsize=1)
def edges():
    result = defaultdict(lambda: defaultdict(set))
    for name in ("dps", "support"):
        path = DIRECTORY / f"raid_measured_{name}.json"
        if not path.is_file():
            raise FileNotFoundError(f"Missing Phase 1 raid measurements: {path}")
        data = json.loads(path.read_text(encoding="utf-8"))
        if data["plan"] != PLAN or data["revision"] != VERIFIED_REVISION:
            raise ValueError(f"Unverified raid measurements: {path}")
        for profile, slots in verified_profiles(data):
            for slot, records in slots.items():
                by_companion = result[profile, slot]
                for record in records:
                    partner = record.get("companion")
                    if name == "dps":
                        by_companion[partner].update(dps_edges(record["samples"], set(data["launch"])))
                    else:
                        by_companion[partner].add((record["winner"], record["loser"]))
    update = DIRECTORY / UPDATE_FILENAME
    if not update.is_file():
        raise FileNotFoundError(f"Missing Phase 1 raid measurements: {update}")
    data = json.loads(update.read_text(encoding="utf-8"))
    if ((data["plan"], data["revision"], data["iterations"], data["engineSha256"], data["nativeSha256"],
         data["selection"], data["swingManifest"])
            != (UPDATE_PLAN, UPDATE_REVISION, 2000, UPDATE_CLI, UPDATE_DB, UPDATE_SELECTION, UPDATE_SWING)):
        raise ValueError(f"Unverified raid measurements: {update}")
    path = DIRECTORY / ARCHIVE_FILENAME
    if not path.is_file():
        raise FileNotFoundError(f"Missing Phase 1 raid measurements: {path}")
    archived = json.loads(path.read_text(encoding="utf-8"))
    if ((archived["plan"], archived["revision"], archived["iterations"], archived["engineSha256"],
         archived["nativeSha256"], archived["seed"], archived["protocol"])
            != (PLAN, VERIFIED_REVISION, 2000, ARCHIVE_CLI, ARCHIVE_DB, 19841210, ARCHIVE_PROTOCOL)):
        raise ValueError(f"Unverified paired DPS measurements: {path}")
    # These are fresh comparisons of the older fights. Apply the newer
    # December 11 trials afterwards so an actual later contradiction prevails.
    add_update(result, archived)
    add_update(result, data)
    return result


def ordered(rows, side, proof, legacy_partial=()):
    """Reorder only trial participants, preserving every other item's position and scale."""
    def eligible(entry):
        return (not any((entry.placed, entry.level, entry.recommended, entry.random, entry.pvp,
                         entry.pvp_utility, entry.situational_only, entry.artisan_blocked))
                and not (entry.alternative_only and entry.model != "unmeasured")
                and entry.item_id not in legacy_partial and entry.shown(side) not in legacy_partial
                and entry.model in (None, "unmeasured", "measured"))

    positions = {e.shown(side): n for n, e in enumerate(rows) if e.shown(side) and eligible(e)}
    before = defaultdict(set)
    neighbors = defaultdict(set)
    for winner, loser in proof:
        if winner in positions and loser in positions and winner != loser:
            before[loser].add(winner)
            neighbors[winner].add(loser)
            neighbors[loser].add(winner)
    adjusted = rows
    while neighbors:
        component = set()
        queue = [next(iter(neighbors))]
        while queue:
            item = queue.pop()
            if item not in component:
                component.add(item)
                queue.extend(neighbors.pop(item) - component)
        if not any(rows[positions[i]].phase == 1 for i in component):
            continue
        if adjusted is rows:
            adjusted = list(rows)
        # Each connected group may use only its own original positions. Pareto
        # comparisons for tanks in particular can have several disjoint groups.
        remaining = set(component)
        for place in sorted(component, key=positions.get):
            available = [item for item in remaining if before[item].isdisjoint(remaining)]
            if not available:
                raise ValueError("Contradictory raid comparisons for the same outfit")
            first = min(available, key=positions.get)
            remaining.remove(first)
            dest, src = positions[place], rows[positions[first]]
            # Retain the position's old score for list mechanics such as 1H vs 2H.
            # The ordinal flag suppresses percentages, numeric ties and score-based set swaps.
            adjusted[dest] = replace(src, score=rows[dest].score, raid_measured=True, raid_estimate=False,
                                     estimated=False, alternative_only=False, model="raid_comparison")
    return adjusted


@lru_cache(maxsize=1)
def warrior_weapons():
    """Neutral boss, corrected Arms/Fury rotations, same gear except main hand."""
    def read(name, n, seed):
        data = json.loads((DIRECTORY / f"warrior_{name}_20261212.json").read_bytes())
        if (data["engine"] != "97abb0ba8f8fae1e0143288ff92888a48f4c32b3f9821dbba0ddbadd2f9fab38"
                or data["revision"] != "9546fde2d6df096cffea0d916c8b8ee0200f15bc"
                or (data["n"], data["seed"]) != (n, seed)):
            raise ValueError(f"Unverified Warrior comparison: {name}")
        return data

    screen = read("main", 4000, 121276431)["profiles"]
    confirm = read("fury_confirm", 16000, 121276432)["profiles"]
    trials = read("outfits", 6000, 121276433)["outfits"]
    orders = {}
    for trial in trials:
        name = trial["profile"]
        base = screen[name]
        gear = [item.get("id", 0) for item in base["gear"]]
        rows = dict(base["rows"])
        if name.startswith("WARRIOR-2-"):
            check = confirm[name]
            if base["gear"] != check["gear"] or gear[15] != 278220:
                raise ValueError(f"Inconsistent Fury companion: {name}")
            rows.update(check["rows"])
        # Both runs use the same control. Compare paired differences, never
        # absolute means across seeds. Retain the old order for close results.
        gear[14] = int(max(rows, key=lambda i: rows[i]["delta"]))
        if (gear != trial["winner"] or trial["reference"][14] != gear[14]
                or not trial["delta"] > trial["width"] > 0):
            raise ValueError(f"Unverified Warrior outfit: {name}")
        orders[name] = {(int(i), int(j)) for i, a in rows.items() for j, b in rows.items()
                        if a["delta"] - a["width"] > b["delta"] + b["width"]}
    return trials, orders


def apply(db, cls, spec, slot, entries):
    from ladders import _annotatable, slot_ranking

    if not getattr(db, "raid_launch_items", None):
        return entries
    original = getattr(entries, "contexts", {})
    contexts = {}
    changed = False
    ranking = slot_ranking(db, cls, spec, "pve", slot)
    legacy_partial = ranking.estimated if ranking else ()
    for side in ("a", "h"):
        trials = edges().get((f"{cls}-{spec}-{side}", slot), {})
        if cls == "WARRIOR" and spec in (1, 2) and slot == "main":
            trials = {None: warrior_weapons()[1][f"WARRIOR-{spec}-{side}"]}
        for companion, proof in trials.items():
            base = original.get((side, companion))
            if base is None:
                base = original.get((side, None), getattr(entries, "raid", entries) if not original else None)
            if base is None:
                continue
            rows = [e for e in base if e.shown(side) != companion] if companion else base
            updated = ordered(rows, side, proof, legacy_partial)
            if updated is not rows:
                contexts[side, companion] = updated
                changed = True
    if not changed:
        return entries
    if not original:
        for side in ("a", "h"):
            contexts.setdefault((side, None), getattr(entries, "raid", entries))
    result = _annotatable(entries)
    result.raid_contexts = contexts
    return result


def export_dps(work, native_path, output):
    """Build the portable trial input from the completed main plan and its audited evidence."""
    plan = json.loads(gzip.decompress((work / "plan.json.gz").read_bytes()))
    audit = json.loads(gzip.decompress((work / "evidence.json.gz").read_bytes()))
    signature = dict(plan)
    signature.pop("signature")
    actual = hashlib.sha256(json.dumps(signature, sort_keys=True, separators=(",", ":"), allow_nan=False).encode()).hexdigest()
    if (actual != PLAN or plan["signature"] != PLAN or audit["plan"] != PLAN or plan["revision"] != VERIFIED_REVISION
            or audit["engine"] != plan["engineSha256"] or audit["iterations"] != plan["iterations"]
            or len(audit["rows"]) != len(plan["jobs"]) or audit["checkedJobs"] != len(plan["jobs"])):
        raise ValueError("The raid evidence does not cover the verified plan")
    native_bytes = native_path.read_bytes()
    if hashlib.sha256(native_bytes.replace(b"\r\n", b"\n")).hexdigest() != plan["nativeSha256"]:
        raise ValueError("Unexpected WoWSims item database")
    native = {i["id"]: i for i in json.loads(native_bytes)["items"]}
    groups = defaultdict(list)
    for row, job in zip(audit["rows"], plan["jobs"]):
        if (row["job"], row["profile"], row["item"], row["slotIndex"], row["mob"], row["appliedGearChanges"]) != (
                job["id"], job["profile"], job["item"], job["pos"], job["mob"], job["set"]):
            raise ValueError("Raid evidence differs from its scheduled job")
        profile, pos, item = job["profile"], job["pos"], job["item"]
        if (plan["profiles"][profile]["role"] != "dps" or job["kind"] == "baseline" or job["mob"]
                or job["issues"] or job.get("blocked") or row["state"] != "measured" or row["requiresReview"]
                or row["notes"] or job.get("artisanSlots") != 1):
            continue
        ref = player(plan["profiles"][profile]["request"])["equipment"]["items"]
        slot = SLOTS[pos]
        other_changes = set(job["set"]) - {str(pos)}
        if other_changes:
            continue
        companion = None
        if slot in ("finger", "trinket"):
            companion = ref[pos ^ 1].get("id")
            if not companion:
                continue
        elif slot == "main":
            # The addon chooses the main hand before it knows the off-hand partner.
            if native[item].get("handType") != 4 or ref[15].get("id"):
                continue
        elif slot == "off":
            companion = ref[14].get("id")
            if not companion:
                continue
        metric = row["metrics"]["dps"]
        dps, error = metric["delta"], metric["pairedSE"]
        if not math.isfinite(dps) or not math.isfinite(error) or error < 0:
            raise ValueError(f"Invalid DPS evidence for job {job['id']}")
        groups[profile, slot, companion, pos].append([item, dps, error, job["id"]])
    launches = set(plan["direct"])
    profiles = {}
    for (profile, slot, companion, pos), samples in sorted(groups.items()):
        if not any(dps_edges(samples, launches)):
            continue
        record = {"position": pos, "samples": sorted(samples)}
        if companion:
            record["companion"] = companion
        profiles.setdefault(profile, {}).setdefault(slot, []).append(record)
    meta = {"plan": PLAN, "revision": VERIFIED_REVISION, "iterations": plan["iterations"],
            "columns": ["item", "deltaAgainstEquippedReference", "pairedSE", "job"], "launch": sorted(launches)}
    lines = ["{", *(f'  "{key}": {json.dumps(value)},' for key, value in meta.items()), '  "profiles": {']
    for profile, slots in sorted(profiles.items()):
        lines.append(f'    "{profile}": {{')
        for slot, records in sorted(slots.items()):
            lines.append(f'      "{slot}": [')
            lines.extend("        " + json.dumps(group) + "," for group in records)
            lines[-1] = lines[-1][:-1]
            lines.append("      ],")
        lines[-1] = lines[-1][:-1]
        lines.append("    },")
    if profiles:
        lines[-1] = lines[-1][:-1]
    output.write_text("\n".join([*lines, "  }", "}", ""]), encoding="utf-8")


if __name__ == "__main__":
    import argparse
    parser = argparse.ArgumentParser(description=export_dps.__doc__)
    parser.add_argument("work", type=Path)
    parser.add_argument("native_db", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    export_dps(args.work, args.native_db, args.output)
