"""Compare T1 on the closest modelled alternatives to partially simulated DPS outfits."""

from copy import deepcopy
from itertools import product
from pathlib import Path
import argparse
import sys

import raid_dps_tier as tier
from raid_sim_profiles import SLOTS, gear_problem


WORK = tier.WORK / "alternatives"
EXPORT = tier.batch.BUILD / "corrections/raid_dps_tier_context.json"


def substitute(name, rec, table, native, parent, suffixes, effects, db):
    fixed = rec["reference"]
    affected = [p for p, item in enumerate(fixed) if str(item.get("id")) in rec["referenceLimits"]]
    menus = []
    for pos in affected:
        if pos in tier.POSITIONS:
            raise ValueError(f"{name}: alternative would replace one of the tested T1 positions")
        box = table[SLOTS[pos]]
        pool = tier.focus.unique_picks(tier.focus.list_rows(box, "alts"))
        menu = []
        for order, pick in enumerate(pool):
            number = pick.id
            if number not in native or tier.issue_index(parent, native, {number}):
                continue
            if pos in (12, 13) and pick.pairedWith and pick.pairedWith != fixed[25 - pos]["id"]:
                continue
            if pos in (14, 15):
                if pick.pairedWith and pick.pairedWith != fixed[29 - pos].get("id"):
                    continue
                if pick.partner and pick.partner.id != fixed[29 - pos].get("id"):
                    continue
                if native[number].get("handType") == 4 and fixed[15].get("id"):
                    continue
                if name.startswith("ROGUE-1-") and native[number].get("weaponType") != 2:
                    continue
            piece = tier.focus.item_piece(pick, pos, db, effects, suffixes)
            menu.append((order, pos, piece))
        if not menu:
            raise ValueError(f"No complete displayed alternative for {name} {SLOTS[pos]}")
        menus.append(menu)
    for combo in sorted(product(*menus), key=lambda c: (sum(v[0] for v in c), tuple(v[0] for v in c))):
        trial = deepcopy(fixed)
        for _, pos, piece in combo:
            trial[pos] = piece
        if gear_problem(trial, db, name[-1]) or any(
            item.get("id")
            and native[item["id"]].get("unique")
            and sum(r.get("id") == item["id"] for r in trial) > 1
            for item in trial
        ):
            continue
        return {
            p: dict(old=fixed[p], new=piece, slot=SLOTS[p], alternative=order + 1) for order, p, piece in combo
        }
    raise ValueError(f"No legal complete alternative combination for {name}")


def prepare(parent, live):
    if tier.batch.digest(tier.batch.BUILD.parent / "Data/Lists.lua") != live["listSha256"]:
        raise ValueError("Phase-one live outfits changed since the primary T1 campaign")
    sys.path.insert(0, str(tier.batch.BUILD / "tests"))
    from test_addon import Game

    game = Game(saved="EasyBISDB={altCount=6}")
    game.ns.SetPhase(game.ns, 1)
    game.ns.SetPvPRewards(game.ns, "pve", False)
    database = tier.batch.read(Path(parent["engine"]).parent / "db.json")
    native = {i["id"]: i for i in database["items"]}
    suffixes = {s["id"] for s in database["randomSuffixes"]}
    enchant_map = tier.focus.enchant_lookup(database["enchants"])
    db = tier.fdb.load(tier.batch.BUILD / "cache/ForeverDB")
    plan = deepcopy(live)
    plan.update(contextOnly=True, livePlan=live["signature"], profiles={})
    for name, old in live["profiles"].items():
        if not old["referenceLimits"]:
            continue
        cls, spec, side = name.split("-")
        game.ns.SetSide(game.ns, side)
        table = game.ns.Ladders.For(cls, int(spec), "pve")
        effects = {
            row.key: one(enchant_map[row.ids[1]])
            for row in game.ns.Enchants.For(cls, int(spec), 1).values()
            if row.ids[1]
        }
        replacements = substitute(name, old, table, native, parent, suffixes, effects, db)
        rec = deepcopy(old)
        rec["replacements"] = {str(k): v for k, v in replacements.items()}
        rec["trials"] = {}
        for key, gear in old["trials"].items():
            trial = deepcopy(gear)
            for pos, entry in replacements.items():
                if trial[pos] != entry["old"]:
                    raise ValueError(f"{name}: replacement is not fixed within this comparison")
                trial[pos] = entry["new"]
            new_key = tier.add_trial(rec["trials"], trial, db, side, native)
            if new_key is None:
                raise ValueError(f"{name}: replacement invalidates a planned comparison")
            if key == old["referenceKey"]:
                rec["reference"], rec["referenceKey"] = trial, new_key
        limits = tier.issue_index(parent, native, {o["id"] for o in rec["reference"] if o})
        if limits:
            raise ValueError(f"{name}: secondary reference still partial: {limits}")
        rec["originalLimits"] = rec["referenceLimits"]
        rec["referenceLimits"] = {}
        plan["profiles"][name] = rec
    plan.pop("signature")
    plan["signature"] = tier.digest(plan)
    return plan


def one(options):
    if len(options) != 1:
        raise ValueError(f"Enchantment key has ambiguous native effects: {options}")
    return next(iter(options))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("command", choices=["prepare", "pilot", "run"])
    parser.add_argument("--workers", type=int, default=6, choices=range(1, 9))
    args = parser.parse_args()
    with tier.batch.locked(WORK):
        parent = tier.read_parent()
        live = tier.batch.read(tier.WORK / "live/plan.json.gz")
        path = WORK / "plan.json.gz"
        if args.command == "prepare":
            plan = prepare(parent, live)
            if path.exists() and tier.batch.read(path)["signature"] != plan["signature"]:
                raise ValueError("A different replacement plan already exists")
            tier.batch.save(path, plan)
            print(len(plan["profiles"]), "alternative DPS profiles", flush=True)
            return
        plan = tier.batch.read(path)
        if (
            tier.digest({k: v for k, v in plan.items() if k != "signature"}) != plan["signature"]
            or plan["parent"] != parent["signature"]
            or plan["livePlan"] != live["signature"]
            or plan["itemModel"] != tier.batch.digest(Path(tier.correction.__file__))
        ):
            raise ValueError("Invalid replacement plan")
        if args.command == "pilot":
            tier.pilot(plan, parent, WORK, args.workers)
        else:
            pilot = tier.batch.read(WORK / "pilot.json.gz")
            if pilot["signature"] != plan["signature"] or any(
                r["active"]["samples"] == r["noSet"]["samples"] for r in pilot["setProof"].values()
            ):
                raise ValueError("Missing pilot evidence of native set activation")
            failed = {k: v for k, v in pilot["profiles"].items() if v.get("rotationLimit")}
            if failed:
                raise ValueError(f"Unsupported specialization rotation: {failed}")
            tier.run(plan, parent, WORK, args.workers, EXPORT)


if __name__ == "__main__":
    main()
