"""Dry single-boss checks on the live 1.13.8 DPS outfits, independent of production exports."""

# ruff: noqa: E402
from concurrent.futures import ThreadPoolExecutor
from copy import deepcopy
from functools import lru_cache
from pathlib import Path
import sys
import time
from types import SimpleNamespace

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import phase1_next as nxt
import raid_dps_weapon_sensitivity as ws
from raid_sim_profiles import gear_problem

m = ws.m
focus = m.focus
WORK = nxt.WORK / "raid"
CURRENT = nxt.WORK / "raid.exe"
N = 1200
SEED = 138139


@lru_cache
def engine_hash(path):
    return m.batch.digest(path)


def simulate(parent, name, request, engine):
    key = m.tier.digest([engine_hash(engine), request])
    dest = WORK / "samples" / (key + ".json.gz")
    if not dest.exists():
        row = m.tier.simulate(request, dict(parent, engine=str(engine)), name, WORK)
        m.batch.save(dest, row)
    row = m.batch.read(dest)
    if (
        row["requestSha256"] != m.tier.digest(request)
        or len(row["samples"]) != request["simOptions"]["iterations"]
    ):
        raise ValueError(f"{name} sample mismatch")
    return row


def menu(db, ns, profile, enchants, suffixes, native):
    cls, idx, side = profile.split("-")
    ns.SetSide(ns, side)
    table = ns.Ladders.For(cls, int(idx), "pve")
    effects = {}
    for enc in ns.Enchants.For(cls, int(idx), 1).values():
        if enc.ids[1]:
            options = enchants.get(enc.ids[1], ())
            if len(options) != 1:
                raise ValueError(f"{profile} ambiguous enchant {enc.ids[1]}")
            effects[enc.key] = next(iter(options))

    def piece(pick, pos):
        return focus.item_piece(pick, pos, db, effects, suffixes)

    base = [piece(focus.assigned(pos, table), pos) for pos in range(17)]
    if gear_problem(base, db, side):
        raise ValueError(f"{profile}: incompatible reference")
    cases = {}

    def add(group, changes):
        trial = deepcopy(base)
        for pos, pick in changes.items():
            trial[pos] = piece(pick, pos)
        if gear_problem(trial, db, side) or any(t and t["id"] not in native for t in trial):
            return
        if trial[12]["id"] == trial[13]["id"]:
            return
        cases.setdefault(m.tier.digest(trial), (group, trial))

    add("reference", {})
    if not cases:
        raise ValueError(f"{profile}: native data missing")

    def choices(slot):
        return focus.unique_picks(
            [p for kind in ("best", "alts", "other") for p in focus.list_rows(table[slot], kind)]
        )

    def item(i):
        return SimpleNamespace(id=i, suffix=None)

    # The trinket is usable by every profile. Compare both orders with each live partner.
    add("trinket", {12: focus.assigned(13, table), 13: focus.assigned(12, table)})
    for pos in (12, 13):
        add("trinket", {pos: item(278304)})
        if base[pos]["id"] == 278304:
            for other in choices("trinket")[:4]:
                add("trinket", {pos: other})
    # Explicitly include compatible contenders even when the previous winner
    # pushed the proc item out of the visible alternatives.
    twohands = {
        "DRUID-1": 278229,
        "SHAMAN-1": 278229,
        "PRIEST-3": 278229,
        "PALADIN-3": 278217,
        "SHAMAN-2": 278217,
        "WARRIOR-1": 278217,
    }
    target = 278229 if cls in ("MAGE", "WARLOCK") else twohands.get(cls + "-" + idx)
    if target:
        add("weapons", {14: item(target), 15: None})
    for main in choices("main"):
        if main.id not in nxt.AFFECTED:
            continue
        if db.gear[main.id]["inv"] == 17:
            add("weapons", {14: main, 15: None})
        elif base[15]:
            add("weapons", {14: main})
        elif main.partner:
            add("weapons", {14: main, 15: main.partner})
    if base[15]:
        for off in choices("off"):
            if off.id in nxt.AFFECTED:
                add("weapons", {15: off})
    if cls == "ROGUE":
        add("weapons", {15: item(278461)})
        if idx == "1":
            add("weapons", {14: item(278461)})
    if cls == "HUNTER":
        for bow in choices("ranged")[:3] + [item(278219)]:
            add("ranged", {16: bow})
    return list(cases.values())


def align(req):
    changes = {}
    buffs = req["raid"]["parties"][0]["players"][0].get("consumables", {})
    for field in ("mhImbueId", "ohImbueId"):
        prior = buffs.get(field)
        if prior in (20748, 20749):
            buffs[field] = {20748: 20747, 20749: 20750}[prior]
            changes[str(prior)] = buffs[field]
    elixirs = buffs.get("elixirIds", [])
    if 20007 in elixirs:
        buffs["elixirIds"] = list(dict.fromkeys(250341 if i == 20007 else i for i in elixirs))
        changes["20007"] = 250341
    return changes


def run():
    archive = nxt.setup()
    db, ns = nxt.sim.db, nxt.sim.ns
    parent = m.tier.read_parent()
    ns.SetPvPRewards(ns, "pve", False)
    ns.SetAlternatives(ns, 6)
    if engine_hash(m.CURRENT) != m.CURRENT_SHA256:
        raise ValueError("Check old raid engine")
    (WORK / "samples").mkdir(parents=True, exist_ok=True)
    aligned = WORK.parent / "raid-aligned"
    aligned.mkdir(exist_ok=True)
    data = nxt.sim.pack.read(nxt.ENGINE / "assets/database/db.json")
    enchants = focus.enchant_lookup(data["enchants"])
    suffixes = {r["id"] for r in data["randomSuffixes"]}
    mapping = nxt.old.rules.dungeon_specializations(db)
    errors = []
    with ThreadPoolExecutor(max_workers=3) as pool:
        for key in sorted(archive):
            for side in "ah":
                name = f"{key.split()[0]}-{mapping[key]}-{side}"
                try:
                    cases = menu(db, ns, name, enchants, suffixes, nxt.sim.native)
                    requests = [
                        focus.make_request(
                            parent, name, gear, ("generic", 0), N, SEED, warrior=name.startswith("WARRIOR")
                        )
                        for _, gear in cases
                    ]
                    changes = {}
                    for req in requests:
                        changes.update(align(req))
                    old = pool.submit(simulate, parent, name, requests[0], m.CURRENT)
                    tasks = [pool.submit(simulate, parent, name, q, CURRENT) for q in requests]
                    base = tasks[0].result()
                    delta, se = nxt.sim.pack.difference(base["samples"], old.result()["samples"])
                    rows = []
                    for (group, gear), job in zip(cases, tasks, strict=True):
                        trial = job.result()
                        gain, error = nxt.sim.pack.difference(trial["samples"], base["samples"])
                        procs = {
                            str(i): sum(trial["actions"].get(str(spell), 0) for spell in spells) / N
                            for i, spells in nxt.research.SPELLS.items()
                            if i in focus.ids(gear)
                        }
                        rows.append(
                            dict(
                                group=group, gear=gear, dps=trial["mean"], gain=gain, se=error, effects=procs
                            )
                        )
                    result = dict(
                        name=name,
                        old=m.CURRENT_REVISION,
                        new=nxt.REVISION,
                        iterations=N,
                        seed=SEED,
                        oldDps=old.result()["mean"],
                        referenceShift=delta,
                        referenceSE=se,
                        consumableChanges=changes,
                        rows=rows,
                    )
                    nxt.sim.route.save(aligned / (name + ".json"), result)
                    print(time.strftime("%H:%M:%S"), name, len(rows), flush=True)
                except Exception as e:
                    errors.append(name)
                    print("ERROR", name, repr(e)[:320], flush=True)
    if errors:
        raise SystemExit("Failed: " + str(errors))


if __name__ == "__main__":
    run()
