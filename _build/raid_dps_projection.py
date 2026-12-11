"""Collect certified Phase 1 DPS outfits from the finished targeted trial reports."""
import argparse
from collections import defaultdict
from hashlib import sha256
import json
from pathlib import Path

from raid_measured import UPDATE_REVISION
from raid_sim_campaign import encode, save
from raid_sim_profiles import SLOTS
from raid_dps_outfits import _signature


DEST = Path(__file__).parent / "corrections/raid_dps_outfits.json"


def equipment(row, key):
    return tuple(zip(row[key], row.get(key + "Suffixes", [0] * len(SLOTS)), strict=True))


def add_final_checks(outfits, checked, new_profiles=False):
    """Apply follow-up duels only at the end of a previously certified outfit path."""
    routes = {(r["profile"], equipment(r, "reference")): dict(r) for r in outfits}
    pending = defaultdict(list)
    for row in checked:
        pending[row["profile"], equipment(row, "reference")].append(row)
    for (profile, reference), rows in pending.items():
        incoming = [r for r in outfits if r["profile"] == profile and equipment(r, "winner") == reference]
        old = routes.get((profile, reference))
        first_proof = new_profiles and not any(r["profile"] == profile for r in outfits)
        if (not incoming and not first_proof) or (old and equipment(old, "winner") != reference):
            raise ValueError(f"{profile}: final duel did not use the installed outfit")
        winners = {equipment(r, "winner") for r in rows}
        if len(winners) != 1:
            raise ValueError(f"{profile}: final duels need a measured combined winner")
        prior = {i for r in incoming for i in r["positions"]}
        positions = {i for r in rows for i in r["positions"]}
        provisional = {i for r in rows for i in r.get("provisional", ())}
        if positions & provisional:
            raise ValueError(f"{profile}: overlapping measured and provisional positions")
        if winners == {reference}:
            prior_provisional = {i for r in incoming for i in r.get("provisional", ())}
            provisional.update(prior_provisional - positions)
            positions.update(prior - provisional)
        elif not prior <= positions | provisional:
            raise ValueError(f"{profile}: earlier positions need rechecking on the changed outfit")
        route = dict(rows[0], positions=sorted(positions))
        if provisional:
            route["provisional"] = sorted(provisional)
        routes[profile, reference] = route
    return [routes[k] for k in sorted(routes)]


def shadow_necks(outfits, report):
    """Apply neck results only to the final Shadow Priest outfit of each faction."""
    if report["baseRoutes"] != sha256(encode(outfits)).hexdigest():
        raise ValueError("Shadow necks were compared on different outfit routes")
    checked = {}
    for row in report["outfits"]:
        profile = row["profile"]
        if profile not in ("PRIEST-3-a", "PRIEST-3-h") or profile in checked:
            raise ValueError(f"Unexpected Shadow neck profile: {profile}")
        ref, win = _signature(row, "reference"), _signature(row, "winner")
        marked = set(row["positions"]) | set(row.get("provisional", ()))
        changes = {i for i in range(len(SLOTS)) if ref[i] != win[i]}
        if 1 not in marked or not changes <= marked or not changes <= {0, 1, 2, 4, 9, 10, 11}:
            raise ValueError(f"{profile}: incomplete neck or outfit validation")
        checked[profile] = row
    result = add_final_checks(outfits, checked.values())
    for eq in report["equivalences"]:
        final = checked.get(eq["profile"])
        if (not final or _signature(eq, "reference") != equipment(final, "winner")
                or eq["position"] not in final["positions"]):
            raise ValueError("Shadow equivalence does not match the final measured outfit")
    if report["equivalences"] and (report.get("margin") != 1 or not 0 < report.get("alpha", 1) <= 0.05):
        raise ValueError("Unverified Shadow neck equivalence protocol")
    return result, {
        "changedProfiles": [profile for profile, row in sorted(checked.items())
                            if equipment(row, "winner") != equipment(row, "reference")],
        "equivalences": report["equivalences"],
        "plan": report["plan"], "alpha": report.get("alpha"), "margin": report.get("margin"),
    }


def collect(paths):
    by_reference = defaultdict(list)
    evidence = {}
    jointly_checked = set()
    final_checks = []
    expected_routes = None
    neutral = []
    revised = []
    necks = None
    for path in paths:
        raw = path.read_bytes()
        data = json.loads(raw)
        identity = data.get("plan") or data.get("signature")
        if data.get("revision") != UPDATE_REVISION or not identity:
            raise ValueError(f"Trial report lacks the expected simulator and plan: {path}")
        evidence[path.name] = {"plan": identity, "sha256": sha256(raw).hexdigest()}
        if path.name == "raid_shadow_necks.json":
            necks = data
            continue
        if path.name in ("raid_bm_trinkets.json", "raid_dps_equiv_nonwar.json",
                         "raid_dps_equiv_warrior.json", "raid_dps_equiv_warrior_destiny.json",
                         "raid_dps_equiv_rogue.json"):
            revised.extend(data.get("outfits", ()))
            continue
        if path.name.startswith("raid_dps_neutral_"):
            neutral.extend(data["outfits"])
            continue
        if path.name == "raid_dps_close.json":
            expected_routes = data["aggregateRoutes"]
            final_checks.extend(data["outfits"])
            continue
        if path.name == "raid_dps_joint.json":
            jointly_checked.update((r["profile"], equipment(r, "reference")) for r in data["checkedReferences"])
        for row in data["outfits"]:
            by_reference[row["profile"], equipment(row, "reference")].append((path.name, row))
    outfits = []
    for (profile, _), records in sorted(by_reference.items()):
        group = [r for _, r in records]
        targets = {equipment(row, "winner") for row in group}
        if len(targets) > 1:
            # A and B have both been worn. Follow A -> B first; any T1 additions must
            # have won on B as well to continue the path in the addon.
            first = [r for name, r in records if name == "raid_dps_focus.json"
                     and (profile, equipment(r, "winner")) in jointly_checked]
            if len(first) != 1:
                raise ValueError(f"{profile}: overlapping trials still need a joint outfit comparison")
            group = [r for r in group if equipment(r, "winner") == equipment(first[0], "winner")]
        row = dict(group[0])
        row["positions"] = sorted({i for g in group for i in g["positions"]})
        outfits.append(row)
    if expected_routes is not None and sha256(encode(outfits)).hexdigest() != expected_routes:
        raise ValueError("Final duels were planned on different outfit routes")
    original = add_final_checks(outfits, final_checks)
    checked = add_final_checks(original, neutral, new_profiles=True)
    result = {"revision": UPDATE_REVISION, "sources": evidence, "outfits": add_final_checks(checked, revised)}
    if necks is not None:
        result["outfits"], result["shadowNecks"] = shadow_necks(result["outfits"], necks)
    return result


if __name__ == "__main__":
    args = argparse.ArgumentParser(description=__doc__)
    args.add_argument("reports", nargs="+", type=Path)
    args.add_argument("--out", type=Path, default=DEST)
    opt = args.parse_args()
    report = collect(opt.reports)
    save(opt.out, report)
    print(f"{len(report['outfits'])} certified outfit transitions from {len(report['sources'])} reports")
