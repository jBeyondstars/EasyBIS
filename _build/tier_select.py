"""The outfit each raid profile should show, without and with the PvP rewards, out of tier_trim.py. Cache only."""

import tier_campaign as t
import tier_pvp
from raid_fix_stats import sim

import raid_fix_trials as rt

ROOT = tier_pvp.ROOT


def rewards_listed(ns, cap=7):
    """The PvP rewards: the flag is on the list entries, not on the items."""
    found = set()
    ns.SetOption(ns, "availableNow", True)
    ns.RankCap = lambda *_: cap
    ns.SetPvPRewards(ns, "pve", True)
    for side in "ah":
        ns.SetSide(ns, side)
        for cls in ns.CLASSES.values():
            for spec in ns.Index.SpecOrder(cls).values():
                slots = ns.Ladders.For(cls, spec, "pve")
                for slot in ns.SLOTS.values():
                    for group in (slots[slot].best, slots[slot].alts, slots[slot].other):
                        found |= {pick.id for pick in (group.values() if group else ()) if "p" in pick.entry.flags}
    if not found:
        raise ValueError("no PvP reward in the lists: the flag has moved")
    return found


def main():
    rt.setup()
    item = lambda i: sim.ns.Items.Name(i)
    flagged = rewards_listed(sim.ns)
    pvp = lambda gear: [i for i in t.ids(gear) if i in flagged]
    cases = {}
    for row in sim.pack.read(ROOT / "trimmed.json"):
        cases.setdefault(row["name"], []).append(row)
    result = {}
    for name, rows in sorted(cases.items()):
        if len({t.ids(r["old"]) for r in rows}) > 1:
            raise ValueError((name, "two different outfits to replace"))
        sure = [r for r in rows if r["gain"] > max(1, 3 * r["se"]) and r["half"][0] > 3 * r["half"][1]]
        plain = max((r for r in sure if not pvp(r["gear"])), key=lambda r: r["gain"], default=None)
        rewards = max(sure, key=lambda r: r["gain"], default=None)
        # A PvP piece is asked for only when it clearly beats doing without.
        if plain and rewards["gain"] - plain["gain"] <= max(1, 3 * (rewards["se"] + plain["se"])):
            rewards = plain
        result[name] = {"plain": plain, "rewards": rewards}
        show = lambda r: r and f"{r['gain']:+.1f} half {r['half'][0]:+.1f} from {r['mode'][:3]} worst {min((round(v[0], 1), k) for k, v in r['mobs'].items())}"
        print(name, "| plain", show(plain), "| rewards", "same" if rewards is plain else (show(rewards), [item(i) for i in pvp(rewards["gear"])]))
    t.save(ROOT / "selected.json", result)
    print(len(result), "profiles;", sum(bool(r["plain"]) for r in result.values()), "plain;",
          sum(r["rewards"] is not r["plain"] for r in result.values()), "with PvP pieces")


if __name__ == "__main__":
    main()
