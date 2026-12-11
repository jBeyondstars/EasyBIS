"""Verify the current Shadow Priest neck and ring studies and prepare their final projection."""
import argparse
from copy import deepcopy
from hashlib import sha256

import raid_dps_equiv_nonwar as m
import raid_dps_projection as projection


DIRECTORY = projection.DEST.parent
EXPORT = DIRECTORY / "raid_shadow_necks.json"
NECK = m.batch.BUILD / "cache/raid-shadow-necks-20261211/neck-proof.json"
QUEST = m.WORK / "joint-shadow-necks/report.json"
BASE_ROUTES = "34349e0a150a00b207abc3d99c5b95e9aba3b872674d3f2b89ca98cdc688f85a"


def verify_signature(data, field):
    observed = m.tier.digest({k: v for k, v in data.items() if k != field})
    if data[field] != observed:
        raise ValueError(f"Unverified Shadow evidence {field}")


def prepare(necks, rings, base):
    verify_signature(necks, "plan")
    verify_signature(rings, "signature")
    if (necks["engine"] != rings["engine"] or rings["engine"] != m.CURRENT_SHA256
            or necks["nativeRevision"] != rings["revision"] or rings["revision"] != m.CURRENT_REVISION):
        raise ValueError("Shadow studies used different engines")
    if (necks["revision"] != projection.UPDATE_REVISION or necks["alpha"] != 0.05 or necks["margin"] != 1
            or necks["sourcePlan"] != m.batch.read(m.WORK / "plan.json.gz")["signature"]):
        raise ValueError("Unrecognized Shadow plan or equivalence protocol")
    if sha256(m.batch.encode(base["outfits"])).hexdigest() != BASE_ROUTES:
        raise ValueError("The installed Shadow studies no longer match their starting routes")
    if {r["profile"] for r in necks["outfits"]} != {"PRIEST-3-a", "PRIEST-3-h"}:
        raise ValueError("Missing one Shadow faction")
    out = deepcopy(necks)
    for row in necks["outfits"]:
        name = row["profile"]
        gear = necks["profiles"][name]["reference"]
        ring = rings["profiles"][name]
        if (gear != ring["referenceEquipment"] or m.focus.ids(gear) != ring["reference"]
                or [p.get("randomSuffix", 0) for p in gear] != ring["referenceSuffixes"]
                or projection.equipment(row, "reference") != projection.equipment(ring, "reference")
                or projection.equipment(row, "winner") != projection.equipment(row, "reference")
                or row["reference"][1] != 18404 or row["positions"] != [1]):
            raise ValueError(f"{name}: retaining earlier ranks requires the exact same equipment")
        if not ring["dismissed"] or not ring["equippedNeckRingsBest"]:
            raise ValueError(f"{name}: quest-compatible ring pairs remain unresolved")
        peers = [a for e in necks["equivalences"] if e["profile"] == name for a in e["alternatives"]]
        if not ring["equivalenceBandDismissed"] and peers:
            raise ValueError(f"{name}: new quest competitors must be separated from all tied necks")
    out["baseRoutes"] = BASE_ROUTES
    out["questCheck"] = rings
    out["sources"] = {p.name: m.batch.digest(p) for p in (NECK, QUEST)}
    out["neckPlan"] = out.pop("plan")
    out["plan"] = m.tier.digest(out)
    projection.shadow_necks(base["outfits"], out)
    return out


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--project", action="store_true", help="Also rebuild the combined outfit projection.")
    opt = cli.parse_args()
    existing = m.batch.read(projection.DEST)
    paths = [DIRECTORY / name for name in existing["sources"] if name != EXPORT.name]
    original = projection.collect(paths)
    report = prepare(m.batch.read(NECK), m.batch.read(QUEST), original)
    m.batch.save(EXPORT, report)
    combined = projection.collect([*paths, EXPORT])
    if opt.project:
        m.batch.save(projection.DEST, combined)
    print(f"{len(report['outfits'])} Shadow outfits, {len(report['equivalences'])} neck groups, "
          f"{len(combined['outfits'])} aggregate routes; SHA-256 {m.batch.digest(EXPORT)}")


if __name__ == "__main__":
    main()
