"""Paired screening of live 1.13.8 loadouts after the raid-item hotfix. No release writes."""

import argparse
from copy import deepcopy
from statistics import fmean
import os

from raid_fix_engine import ENGINE, WORK, changed, sim
import aoe_phase1
import raid_dps_focus as focus
import raid_dps_tier as tier


def setup():
    os.environ.setdefault("GOMAXPROCS", "14")
    sim.ENGINE, sim.WORK = ENGINE, WORK
    sim.setup()
    sim.ns.SetPvPRewards(sim.ns, "pve", False)
    native = sim.pack.read(ENGINE / "assets/database/db.json")
    return (
        tier.read_parent(),
        aoe_phase1.read(sim.db)[0],
        {s["id"] for s in native["randomSuffixes"]},
        set(changed()),
    )


def options(context, key, side, mode):
    parent, archive, suffixes, changed_ids = context
    cls = key.split()[0]
    idx = sim.rules.dungeon_specializations(sim.db)[key]
    name = f"{cls}-{idx}-{side}"
    sim.ns.SetSide(sim.ns, side)
    p, rotation, gear, _ = sim.prepare(key, side)
    sim.profile = p
    if mode == "raid":
        slots = sim.ns.Ladders.For(cls, idx, "pve")
        effects = {}
        for e in sim.ns.Enchants.For(cls, idx, 1).values():
            options = sim.enchants.get(e.ids[1], ())
            if len(options) == 1:
                effects[e.key] = next(iter(options))

        def piece(pick, pos):
            return focus.item_piece(pick, pos, sim.db, effects, suffixes)

        base = [piece(focus.assigned(pos, slots), pos) for pos in range(17)]
    else:
        slots = aoe_phase1.rankings(sim.db, p, archive[key]["sides"][side])
        base = deepcopy(gear["items"])
        for pos, slot in enumerate(focus.SLOTS):
            block = slots.get(slot, {"goals": 0})
            n = int(pos in (11, 13))
            if n < block["goals"]:
                base[pos]["id"] = block["items"][n]["id"]
            else:
                base[pos] = {}
    if focus.gear_problem(base, sim.db, side) or any(
        t and t["id"] not in sim.native for t in base
    ):
        raise ValueError(f"{name} incompatible reference")
    cases = {}

    def add(group, trial):
        if focus.gear_problem(trial, sim.db, side) or any(
            t and t["id"] not in sim.native for t in trial
        ):
            return
        ids = tuple(t.get("id", 0) for t in trial)
        if ids[10] == ids[11] or ids[12] == ids[13]:
            return
        if group != "base" and not any(
            x != y and changed_ids.intersection([x.get("id"), y.get("id")])
            for x, y in zip(base, trial, strict=True)
        ):
            return
        cases.setdefault(tier.variants(trial), (group, trial))

    add("base", base)
    for group in (*focus.SLOTS[:10], "finger", "trinket", "weapons", "ranged"):
        positions = (
            focus.GROUPS[group]
            if group in focus.GROUPS
            else (focus.SLOTS.index(group),)
        )
        if mode == "raid":
            for choices in focus.variants(group, slots, sim.db, name):
                trial = base.copy()
                for pos, pick in zip(positions, choices, strict=True):
                    trial[pos] = piece(pick, pos)
                add(group, trial)
        else:
            for row in slots.get("main" if group == "weapons" else group, {}).get(
                "items", []
            )[:7]:
                ids = [row["id"]]
                if group == "weapons":
                    ids.append(row["partner"])
                if group in ("finger", "trinket"):
                    ids.append(row["pairedItem"])
                trial = base.copy()
                for pos, i in zip(positions, ids, strict=True):
                    trial[pos] = dict(base[pos], id=i) if i else {}
                add(group, trial)
    return name, p, rotation, list(cases.values())


def raid_request(parent, name, gear, n, seed):
    req = focus.make_request(
        parent, name, gear, ("generic", 0), n, seed, warrior=name.startswith("WARRIOR")
    )
    buffs = req["raid"]["parties"][0]["players"][0].get("consumables", {})
    for field in ("mhImbueId", "ohImbueId"):
        prior = buffs.get(field)
        if prior in (20748, 20749):
            buffs[field] = {20748: 20747, 20749: 20750}[prior]
    if 20007 in buffs.get("elixirIds", []):
        buffs["elixirIds"] = list(
            dict.fromkeys(250341 if x == 20007 else x for x in buffs["elixirIds"])
        )
    return req


def compare(parent, name, mode, p, rot, side, cases, n, seed):
    if mode == "raid":
        requests = [raid_request(parent, name, g, n, seed) for _, g in cases]
        batches = [sim.cached("raid", requests)]
    else:
        requests = [
            sim.pack.make_request(p, p["races"][side], rot, {"items": g}, None, 0, n)
            for _, g in cases
        ]
        for req in requests:
            req["simOptions"]["randomSeed"] = str(seed)
        route = [
            {
                "Request": sim.route.bind_request(
                    deepcopy(req), p, sim.PRESETS, [], 0, seed + 1
                ),
                "Watch": [],
            }
            for req in requests
        ]
        batches = [sim.cached("batch", requests), sim.cached("route", route)]
    results = []
    for pos, (group, trial) in enumerate(cases):
        gains, errors = [], []
        for batch in batches:
            ref, arr = batch[0]["Damage"], batch[pos]["Damage"]
            if len(arr) != n or len(ref) != n or min(fmean(arr), fmean(ref)) <= 0:
                raise ValueError("Invalid trial")
            gain, se = sim.pack.difference(arr, ref)
            scale = 1 if mode == "raid" else 100 / fmean(ref)
            gains.append(scale * gain)
            errors.append(scale * se)
        # For two independently seeded scenarios the mean SE is a conservative upper bound.
        results.append(
            dict(
                group=group,
                gear=trial,
                gain=fmean(gains),
                se=fmean(errors),
                components=gains,
            )
        )
    return results


def run(mode, context, keys, n, final):
    for key in keys or sorted(context[1]):
        for side in "ah":
            name, p, rot, cases = options(context, key, side, mode)
            dest = WORK / "results" / mode / (name + ".json")
            screen = compare(context[0], name, mode, p, rot, side, cases, n, 1512026)
            best = {}
            for row in screen[1:]:
                score = row["gain"]
                if score > max(
                    1 if mode == "raid" else 0.1,
                    2 * row["se"],
                    best.get(row["group"], {}).get("gain", 0),
                ):
                    best[row["group"]] = row
            finalists = [cases[0]] + [(r["group"], r["gear"]) for r in best.values()]
            if len(best) >= 2:
                joint = cases[0][1].copy()
                for r in best.values():
                    for pos, (x, y) in enumerate(
                        zip(cases[0][1], r["gear"], strict=True)
                    ):
                        if x != y:
                            joint[pos] = y
                if not focus.gear_problem(joint, sim.db, side):
                    finalists.append(("joint", joint))
            confirm = (
                compare(context[0], name, mode, p, rot, side, finalists, final, 1512040)
                if best
                else []
            )
            eligible = [
                r
                for r in confirm
                if r["gain"] > max(1 if mode == "raid" else 0.1, 4 * r["se"])
            ]
            review = []
            if eligible:
                winner = max(eligible, key=lambda row: row["gain"])
                duel = [cases[0], (winner["group"], winner["gear"])]
                review = compare(
                    context[0], name, mode, p, rot, side, duel, 8000, 1512060
                )
            sim.route.save(
                dest,
                dict(
                    name=name,
                    mode=mode,
                    screen=screen,
                    confirm=confirm,
                    review=review,
                    iterations=[n, final, 8000],
                    seeds=[1512026, 1512040, 1512060],
                ),
            )
            print(mode, name, len(cases), len(confirm), flush=True)


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("mode", choices=["raid", "aoe", "both"])
    cli.add_argument("keys", nargs="*")
    cli.add_argument("--screen", type=int, default=128)
    cli.add_argument("--final", type=int, default=2000)
    args = cli.parse_args()
    state = setup()
    for mode in ["raid", "aoe"] if args.mode == "both" else [args.mode]:
        run(mode, state, args.keys, args.screen, args.final)
