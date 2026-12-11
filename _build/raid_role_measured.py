"""Export ordinal tank and healing comparisons from the two fixed raid protocols."""
from __future__ import annotations

import argparse
from collections import Counter, defaultdict
from dataclasses import dataclass
import gzip
import hashlib
import itertools
import json
import math
from pathlib import Path
from statistics import NormalDist, fmean
import tempfile

from raid_sim_campaign import BUILD, ENGINE_DIR, ENGINE_REV, WORK, check_result, encode, request_for
from raid_sim_profiles import SLOTS, player


OUTPUT = BUILD / "corrections/raid_measured_support.json"
SWING_RELEASE = "https://swingtimer.com/v/297f1d5be728/"
SWING_RUN = BUILD / "cache/raid-healing-swing-20261210/runs/2000-f99f40edc007"
# For healer hands the campaign omitted the +100 two-hand / +55 one-hand healing enchants.
INDEPENDENT = {*range(10), 16}
PAIRED_POSITIONS = {10: 11, 11: 10, 12: 13, 13: 12, 15: 14}
ROLE_SOURCE = {"tank": "tank", "healer": "grossHps"}
DIRECTIONS = {"dtps": -1, "threat": 1, "tmi": -1, "hps": 1, "dps": 1}


def load(path):
    with (gzip.open(path, "rt", encoding="utf-8") if path.suffix == ".gz" else path.open(encoding="utf-8")) as stream:
        return json.load(stream)


@dataclass
class Trial:
    job: int
    item: int
    kind: str
    samples: dict
    health: tuple
    deaths: float
    context: tuple


def single_swap(job, base, native, role):
    """Compare like-for-like enchants, slot, set companions, and only the recorded target slot."""
    pos = job["pos"]
    if job["mob"] or pos not in INDEPENDENT | PAIRED_POSITIONS.keys() | {14} or job.get("artisanSlots", 1) != 1 or job.get("blocked"):
        return None
    if not set(job["set"]) <= {str(pos)}:
        return None
    piece = job["set"].get(str(pos), base[pos])
    if piece.get("id") != job["item"] or set(piece) - {"id", "enchant"}:
        return None
    row = native.get(job["item"], {})
    props = row.get("scalingOptions", {}).get("0", {})
    if not row or row.get("mobTypes") or props.get("mobTypeStats") or props.get("areaStats") or row.get("areaStats"):
        return None
    if pos == 14 and (role != "dps" or row.get("handType") != 4 or base[15].get("id")):
        return None
    companion = None
    if pos in PAIRED_POSITIONS:
        companion = base[PAIRED_POSITIONS[pos]].get("id")
        if not companion or companion == job["item"]:
            return None
        if pos == 15 and role == "healer":
            return None
        if pos == 15 and role == "tank" and (row.get("weaponType") != 7 or
                                             native.get(base[15].get("id"), {}).get("weaponType") != 7):
            return None
        if pos in (12, 13) and any(e.get("onUse") for e in row.get("itemEffects", [])):
            # Raid APLs can target a specific trinket position or share a cooldown with the fixed one.
            return None
    # A set piece in isolation has no bonus. Where a second piece could activate a threshold,
    # compare only trials wearing the same set at this position.
    set_id = row.get("setId")
    companions = {native.get(other.get("id"), {}).get("setId") for i, other in enumerate(base) if i != pos}
    return piece.get("enchant", 0), set_id if set_id and set_id in companions else None, companion


def paired_interval(a, b, critical):
    if len(a) != len(b) or len(a) < 2:
        raise ValueError("Unpaired role samples")
    deltas = [x - y for x, y in zip(a, b, strict=True)]
    mean = fmean(deltas)
    se = math.sqrt(math.fsum((d - mean) ** 2 for d in deltas) / ((len(deltas) - 1) * len(deltas)))
    return mean, critical * se


def superior(a, b, critical):
    """Require a resolved advantage and no tradeoff on any tank objective."""
    if a.deaths > b.deaths or any(x < y for x, y in zip(a.health, b.health, strict=True)):
        return None
    result = {}
    for metric, samples in a.samples.items():
        mean, radius = paired_interval(samples, b.samples[metric], critical)
        if DIRECTIONS[metric] * mean < radius or (radius and DIRECTIONS[metric] * mean == radius):
            return None
        result[metric] = [round(mean, 6), round(radius, 6)]
    if not any(DIRECTIONS[k] * values[0] > values[1] for k, values in result.items() if k != "tmi"):
        return None
    edge = {"winner": a.item, "loser": b.item, "jobs": [a.job, b.job], "difference": result}
    if a.context and a.context[-1]:
        edge["companion"] = a.context[-1]
    return edge


def comparable_pairs(trials):
    pairs = [(a, b) for a, b in itertools.combinations(trials, 2)
             if a.item != b.item and a.context == b.context and (a.kind != "control" or b.kind != "control")]
    if not pairs:
        return []
    axes = len(pairs[0][0].samples)
    # Simultaneous two-sided normal intervals within a spec/faction/slot; each trial has 2,000 draws.
    critical = NormalDist().inv_cdf(1 - .05 / (2 * axes * len(pairs)))
    edges = []
    for a, b in pairs:
        edge = superior(a, b, critical) or superior(b, a, critical)
        if edge:
            edges.append(edge)
    return sorted(edges, key=lambda e: (e["winner"], e["loser"], e.get("companion", 0)))


def validate_samples(samples, n):
    if len(samples) != n or not all(math.isfinite(x) for x in samples):
        raise ValueError("Invalid raid trial samples")


def native_trial(plan, job, work, proof, native, *, as_item=None):
    if proof["state"] != "measured" or proof["requiresReview"]:
        return None
    profile, item = job["profile"], as_item or job["item"]
    path = work / "results" / profile / f"{job['id']}.json.gz"
    row = load(path)
    n = plan["iterations"]
    if ((row["signature"], row["job"], row["profile"], row["iterations"]) != (plan["signature"], job["id"], profile, n)
            or row["requestSha256"] != hashlib.sha256(encode(request_for(plan, job, n))).hexdigest()
            or row.get("state") != "measured" or row["native"]["iterationsDone"] != n or row["native"]["error"] or row["issues"]):
        raise ValueError(f"{path}: trial differs from its scheduled request")
    unit = row["native"]["raidMetrics"]["parties"][0]["players"][0]
    detail = plan["profiles"][profile]
    samples = check_result(row["native"], detail, n)
    if detail["role"] == "tank":
        samples["tmi"] = unit["tmi"]["allValues"]
    for key, values in samples.items():
        validate_samples(values, n)
        if not math.isclose(fmean(values), unit[key]["avg"], rel_tol=1e-8, abs_tol=1e-8):
            raise ValueError(f"{path}: inconsistent {key} samples")
    stats = native[item]["scalingOptions"]["0"].get("stats", {})
    health = (stats.get("2", 0), stats.get("29", 0)) if "dtps" in samples else ()
    deaths = unit["chanceOfDeath"] if health else 0
    if health and not (all(math.isfinite(x) for x in health) and 0 <= deaths <= 1):
        raise ValueError(f"{path}: invalid health or death probability")
    return Trial(job["id"], item, "control" if as_item else job["kind"], samples, health, deaths, ())


def unresolved(model):
    effects = sorted((r["item"], r["effect"]) for r in model["effects"].get("unresolved", []))
    sets = sorted((r["set"], r["required"], r["description"]) for r in model["sets"].get("unresolved", []))
    return tuple(effects), tuple(sets)


def swing_result(job, folder):
    row = load(folder / "items" / f"{job['id']}.json")
    if (row["profile"], row["job"], row["item"], row["position"], row["swap"]) != (
            job["profile"], job["id"], job["item"], job["pos"], job["set"]):
        raise ValueError(f"Swing Timer result differs from the scheduled job {job['id']}")
    return row


def swing_trial(job, folder, reference, native, *, row=None):
    if row is None:
        row = swing_result(job, folder)
    if row.get("skipped") or row["issues"] or unresolved(row["model"]) != unresolved(reference["model"]):
        return None
    if "weaponEnchant" in reference and row["weaponEnchant"] != reference["weaponEnchant"]:
        return None
    if native.get("itemEffects") and not any(e["item"] == row["name"] for e in row["model"]["effects"]["applied"]):
        return None
    if not row["model"]["activeSpells"] or not row["healBySpell"]:
        raise ValueError(f"Inactive Swing Timer healing trial {job['id']}")
    samples = row["samples"]
    validate_samples(samples, 2000)
    mean = fmean(samples)
    if mean <= 0 or not math.isclose(mean, math.fsum(row["healBySpell"].values()), rel_tol=1e-8):
        raise ValueError(f"Healing spell totals differ from the effective HPS for job {job['id']}")
    if not math.isclose(mean, row["hps"]["mean"], rel_tol=1e-9) or not math.isclose(
            mean - fmean(reference["samples"]), row["pairedDeltaHps"]["mean"], abs_tol=1e-8):
        raise ValueError(f"Inconsistent Swing Timer trial {job['id']}")
    return Trial(job["id"], job["item"], job["kind"], {"hps": samples}, (), 0, ())


def export(work, swing, native_file):
    p = load(work / "plan.json.gz")
    ev = load(work / "evidence.json.gz")
    assert (ev["plan"], ev["engine"], ev["iterations"], ev["checkedJobs"]) == (
        p["signature"], p["engineSha256"], 2000, len(p["jobs"]))
    assert p["revision"] == ENGINE_REV and p["iterations"] == 2000
    manifest = load(swing / "manifest.json")
    assert (manifest["nativePlan"], manifest["nativeRevision"], manifest["release"], manifest["iterations"],
            manifest["duration"], manifest["planSha256"]) == (
        p["signature"], ENGINE_REV, SWING_RELEASE, 2000, 120,
        hashlib.sha256(gzip.decompress((work / "plan.json.gz").read_bytes())).hexdigest())
    assert hashlib.sha256(native_file.read_bytes()).hexdigest() == p["nativeSha256"]
    native = {i["id"]: i for i in load(native_file)["items"]}
    proofs = {r["job"]: r for r in ev["rows"]}
    results, profiles, refs = {}, {}, {}
    stats = Counter()
    for key, detail in sorted(p["profiles"].items()):
        if detail["role"] not in ROLE_SOURCE:
            continue
        source = ROLE_SOURCE[detail["role"]]
        base = player(detail["request"])["equipment"]["items"]
        if (swing / key / "reference.json").exists():
            ref = load(swing / key / "reference.json")
            assert key.split("-")[:2] in (["DRUID", "3"], ["SHAMAN", "3"])
            assert ref["request"]["gear"] == [x.get("id", 0) for x in base] and ref["request"]["enchants"] == []
            validate_samples(ref["samples"], 2000)
            assert ref["controlPlus100Healing"]["after"]["hps"] > ref["controlPlus100Healing"]["before"]["hps"]
            refs[key] = ref
            source = "effectiveHps"
        by_slot = defaultdict(list)
        for job in p["jobs"]:
            if job["profile"] != key:
                continue
            context = single_swap(job, base, native, detail["role"])
            if context is None:
                continue
            if source == "effectiveHps":
                trial = swing_trial(job, swing / key, refs[key], native[job["item"]])
            else:
                trial = native_trial(p, job, work, proofs[job["id"]], native)
            if trial:
                trial.context = context
                by_slot[SLOTS[job["pos"]]].append(trial)
                stats[source, "acceptedTrials"] += 1
        baseline_job = next(j for j in p["jobs"] if j["profile"] == key and j["kind"] == "baseline" and not j["mob"])
        for pos, piece in enumerate(base):
            item = piece.get("id")
            slot = SLOTS[pos]
            row = native.get(item, {})
            if not row or row.get("itemEffects") or row.get("setId") or row.get("randomSuffixOptions"):
                continue
            context = single_swap({**baseline_job, "pos": pos, "item": item}, base, native, detail["role"])
            if context is None or any(t.item == item and t.context == context for t in by_slot[slot]):
                continue
            if source == "effectiveHps":
                ref = refs[key]
                if row["name"] in {name for name, effect in unresolved(ref["model"])[0]}:
                    continue
                trial = Trial(baseline_job["id"], item, "control", {"hps": ref["samples"]}, (), 0, context)
            else:
                trial = native_trial(p, baseline_job, work, proofs[baseline_job["id"]], native, as_item=item)
                trial.context = context
            by_slot[slot].append(trial)
            stats[source, "referenceControls"] += 1
        edges = {slot: comparable_pairs(rows) for slot, rows in by_slot.items()}
        results[key] = {slot: rows for slot, rows in edges.items() if rows}
        profiles[key] = source
        stats[source, "comparisons"] += sum(map(len, edges.values()))
    return {"revision": ENGINE_REV, "plan": p["signature"], "engineSha256": p["engineSha256"],
            "swingManifest": manifest["signature"], "swingRelease": SWING_RELEASE, "iterations": 2000,
            "protocols": profiles, "differenceFormat": "winner minus loser, simultaneous 95% CI half-width",
            "counts": {s: {k: v for (t, k), v in stats.items() if t == s} for s in sorted(set(profiles.values()))},
            "profiles": results}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--work", type=Path, default=WORK)
    parser.add_argument("--swing", type=Path, default=SWING_RUN)
    parser.add_argument("--native-db", type=Path, default=ENGINE_DIR / "db.json")
    parser.add_argument("--out", type=Path, default=OUTPUT)
    args = parser.parse_args()
    data = export(args.work, args.swing, args.native_db)
    raw = json.dumps({k: v for k, v in data.items() if k != "profiles"}, separators=(",", ":"), sort_keys=True)[:-1]
    # A single comparison per line keeps the provenance readable in diffs.
    with tempfile.NamedTemporaryFile("w", dir=args.out.parent, delete=False, encoding="utf-8", newline="\n") as out:
        temp = Path(out.name)
        out.write(raw + ',"profiles":{\n')
        for i, (profile, slots) in enumerate(data["profiles"].items()):
            if i:
                out.write(",\n")
            out.write(json.dumps(profile) + ":{")
            for n, (slot, rows) in enumerate(slots.items()):
                out.write(("," if n else "") + "\n" + json.dumps(slot) + ":[\n")
                out.write(",\n".join(json.dumps(r, separators=(",", ":")) for r in rows) + "]")
            out.write("}")
        out.write("\n}}\n")
    temp.replace(args.out)
    print(json.dumps(data["counts"], indent=2))


if __name__ == "__main__":
    main()
