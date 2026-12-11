"""Reconcile the 27 estimated items with the installed French addon on its default PvE lists."""
from argparse import ArgumentParser
from collections import Counter, defaultdict
from pathlib import Path
import sys

from raid_sim_campaign import read, save
from raid_sim_profiles import SLOTS

BUILD = Path(__file__).resolve().parent


def verify_outfits(installed):
    from raid_dps_projection import equipment
    files = ["raid_bm_trinkets", "raid_dps_equiv_nonwar", "raid_dps_equiv_warrior",
             "raid_dps_equiv_warrior_destiny", "raid_dps_equiv_rogue"]
    directory = BUILD / "corrections"
    aggregate = read(directory / "raid_dps_outfits.json")
    routes = {(r["profile"], equipment(r, "reference")): r for r in aggregate["outfits"]}
    if "raid_shadow_necks.json" in aggregate["sources"]:
        files.append("raid_shadow_necks")
    total = 0
    for name in files:
        for outfit in read(directory / (name + ".json"))["outfits"]:
            profile = outfit["profile"]
            # An earlier report remains a checked link in the chain. Compare the
            # installed gear and flags with the last result for that exact outfit.
            ref = equipment(outfit, "winner")
            visited = set()
            while (profile, ref) in routes:
                if ref in visited:
                    raise ValueError(f"{profile}: cycle in the final outfit checks")
                visited.add(ref)
                outfit = routes[profile, ref]
                winner = equipment(outfit, "winner")
                if winner == ref:
                    break
                ref = winner
            suffixes = outfit.get("winnerSuffixes", [0] * len(SLOTS))
            for idx, (item, suffix) in enumerate(zip(outfit["winner"], suffixes, strict=True)):
                entry = installed[profile, idx]
                worn = (entry.id, entry.suffix or 0) if entry else (0, 0)
                if worn != (item, suffix):
                    raise ValueError(f"{profile}/{SLOTS[idx]}: installed gear differs from {name}")
                if entry and idx in outfit["positions"] and not entry.raidMeasured:
                    raise ValueError(f"{profile}/{SLOTS[idx]}: missing measured rank from {name}")
                if entry and idx in outfit.get("provisional", ()) and not entry.raidEstimate:
                    raise ValueError(f"{profile}/{SLOTS[idx]}: missing provisional rank from {name}")
            total += 1
    return total


def audit(before):
    sys.path.insert(0, str(BUILD / "tests"))
    from test_addon import Game

    game = Game(saved="EasyBISDB={altCount=6}", locale="frFR")
    ns = game.ns
    counts, origins, destinations = Counter(), defaultdict(list), defaultdict(list)
    promoted, retracted, changes = [], [], []
    installed = {}
    outside = 0
    for path, old in read(before).items():
        phase, mode, role, profile = path.split("/")
        cls, spec, side = profile.split("-")
        ns.SetPhase(ns, int(phase))
        ns.SetSide(ns, side)
        grid = ns.Ladders.For(cls, int(spec), mode)
        target = (phase, mode) == ("1", "pve") and role.endswith(" DPS")
        if target:
            for idx, slot in enumerate(SLOTS):
                position = SLOTS[:idx].count(slot) + 1
                installed[profile, idx] = grid[slot].best[position]
        for slot in dict.fromkeys(SLOTS):
            picks = list(grid[slot].best.values())
            now = [[e.id, bool(e.raidEstimate), bool(e.raidMeasured)] for e in picks]
            if not target:
                if now != old[slot]:
                    raise ValueError(f"{path}/{slot}: out-of-scope change")
                outside += len(picks)
                continue
            if len(picks) != len(old[slot]):
                raise ValueError(f"{path}/{slot}: number of equipped positions changed")
            for rank, (e, (prior, estimated, measured)) in enumerate(zip(picks, old[slot]), 1):
                position = f"{profile}/{slot}/{rank}"
                status = ("tie" if e.raidTie else "measured" if e.raidMeasured else
                          "estimated" if e.raidEstimate else "ordinary")
                record = dict(position=position, before=prior, after=e.id, status=status)
                counts[status] += 1
                if estimated:
                    origins[prior].append(record)
                    if status in ("tie", "measured"):
                        promoted.append(record)
                if e.raidEstimate:
                    destinations[e.id].append(position)
                    if measured:
                        retracted.append(record)
                if prior != e.id:
                    changes.append(record)
    if len(origins) != 27 or sum(map(len, origins.values())) != 103 or sum(counts.values()) != 698:
        raise ValueError("The audit does not match the previous 27-item, 103-position census")
    return dict(counts=dict(counts), previousEstimated={k: v for k, v in sorted(origins.items())},
                currentEstimated={k: v for k, v in sorted(destinations.items())}, resolvedPositions=promoted,
                retractedPositions=retracted, newTopPicks=changes, unaffectedOutsideScope=outside,
                verifiedOutfits=verify_outfits(installed))


if __name__ == "__main__":
    cli = ArgumentParser(description=__doc__)
    cli.add_argument("before", type=Path)
    cli.add_argument("--out", type=Path, default=BUILD / "corrections/raid_dps_remaining_outcomes.json")
    args = cli.parse_args()
    report = audit(args.before)
    save(args.out, report)
    print(report["counts"], len(report["resolvedPositions"]), len(report["retractedPositions"]),
          len(report["currentEstimated"]), report["unaffectedOutsideScope"], flush=True)
