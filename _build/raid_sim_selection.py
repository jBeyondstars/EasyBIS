"""Select the newly observed gear and comparable incumbents from a signed campaign."""
from collections import defaultdict
import hashlib
from statistics import median

import fdb
import ladders
import raid_sim_campaign as batch
from raid_sim_profiles import SLOTS, player


def anchors(targets, others, order, base):
    """Choose the best eligible incumbent and a neighbor near the targeted items' estimated ranks."""
    ranks = {item: n for n, item in enumerate(order)}
    by_id = {j["item"]: j for j in others if not j.get("blocked") and j.get("artisanSlots", 1) == 1
             and j["item"] != base.get("id")}
    if not by_id:
        return []
    clean = {i: j for i, j in by_id.items() if not j["issues"]}
    candidates = clean or by_id
    by_rank = sorted(candidates, key=lambda i: (ranks.get(i, len(ranks)), i))
    top = by_rank[0]
    target_ranks = [ranks[j["item"]] for j in targets if j["item"] in ranks]
    if len(by_rank) == 1 or not target_ranks:
        return [candidates[i] for i in by_rank[:2]]
    middle = median(target_ranks)
    nearby = min(by_rank[1:], key=lambda i: (abs(ranks.get(i, len(ranks)) - middle), i))
    return [candidates[top], candidates[nearby]]


def select(work, plan):
    path = work / "selection.json"
    if path.exists():
        raise ValueError(f"Selection already exists: {path}")
    db = fdb.load(batch.BUILD / "cache/ForeverDB")
    targets = set(plan["targets"])
    groups = defaultdict(list)
    bases = {}
    for j in plan["jobs"]:
        if j["kind"] == "baseline":
            bases[j["profile"], j["mob"]] = j["id"]
        else:
            groups[j["profile"], j["pos"], j["mob"]].append(j)
    required = set()
    extra = set()
    finished = {int(p.name.split(".")[0]) for p in (work / "results").glob("*/*.json.gz")}
    orders = {}
    for (profile, pos, mob), jobs in groups.items():
        new = [j for j in jobs if j["item"] in targets]
        if not new:
            continue
        token, spec, side = profile.split("-")
        key = token, spec, SLOTS[pos]
        if key not in orders:
            orders[key] = ladders.full_ladder(db, token, int(spec), "pve", SLOTS[pos])
        gear = player(plan["profiles"][profile]["request"])["equipment"]["items"]
        partner = {10: 11, 11: 10, 12: 13, 13: 12, 14: 15, 15: 14}.get(pos)
        companion = gear[partner].get("id") if partner is not None else None
        flt = (side, False, False, 1, False, None)
        order = ladders.visible(orders[key], flt, companion) or ladders.visible(orders[key], flt)
        controls = [j for j in jobs if j["item"] not in targets]
        # A weapon or unique pair can change multiple slots. Compare only equal companion
        # equipment and the same enchant at the candidate position.
        def context(j):
            change = j["set"].get(str(pos), gear[pos])
            return (change.get("enchant"), tuple(sorted((k, batch.encode(v)) for k, v in j["set"].items()
                                                        if int(k) != pos)))
        for outfit in {context(j) for j in new}:
            selected = anchors([j for j in new if context(j) == outfit],
                               [j for j in controls if context(j) == outfit],
                               [e.shown(side) for e in order], gear[pos])
            required.update(j["id"] for j in selected)
        required.update(j["id"] for j in new)
        required.update((bases[profile, 0], bases[profile, mob]))
        extra.update(j["id"] for j in controls if j["id"] in finished)
    data = {"parentPlan": plan["signature"], "targets": sorted(targets), "jobs": sorted(required),
            "extraCompleted": sorted(extra - required), "alreadyComplete": sorted(required & finished)}
    data["signature"] = hashlib.sha256(batch.encode(data)).hexdigest()
    batch.save(path, data)
    print(f"{len(required)} required, {len(required & finished)} already complete, "
          f"{len(extra - required)} additional completed controls. {data['signature']}")


def load(work, plan):
    data = batch.read(work / "selection.json")
    signature = hashlib.sha256(batch.encode({k: v for k, v in data.items() if k != "signature"})).hexdigest()
    if (signature != data["signature"] or data["parentPlan"] != plan["signature"] or
            data["targets"] != plan["targets"]):
        raise ValueError("Selection does not match the signed campaign")
    return data
