"""Recheck changed two-craft AoE references against the finalists on the same seeds."""

from tier_campaign import ROOT, SLOTS, rt, sim, equip, ids, gear_problem, save


def main():
    context = rt.setup()
    for key in sorted(context[1]):
        for side in "ah":
            name, p, rot, initial = rt.options(context, key, side, "aoe")
            base = initial[0][1]
            data = sim.pack.read(ROOT / "aoe" / (name + ".json"))
            cls, n, _ = name.split("-")
            phase = sim.ns.data.aoe.phase1[f"{cls}:{n}:{side}"]
            if not phase.unlocked:
                continue
            changes = {}
            for pos, slot in enumerate(SLOTS):
                block = phase.unlocked[slot]
                if block:
                    assert slot in (
                        "head",
                        "shoulder",
                        "chest",
                        "hands",
                        "feet",
                        "legs",
                        "waist",
                        "wrist",
                    )
                    changes[pos] = block[1][1]
            live = equip(base, changes)
            if live == base:
                continue
            assert not gear_problem(live, sim.db, side, 2)
            cases = [("live", live)] + [
                ("final", equip(base, {k: i for k, i in enumerate(r["ids"]) if i}))
                for r in data["final"]
            ]
            result = {"base": live}
            for stage, n, seed in [("confirm", 512, 151523), ("final", 2000, 151524)]:
                rows = rt.compare(context[0], name, "aoe", p, rot, side, cases, n, seed)
                result[stage] = [
                    dict(
                        ids=ids(r["gear"]),
                        gain=r["gain"],
                        se=r["se"],
                        components=r["components"],
                    )
                    for r in rows
                ]
            save(ROOT / "unlocked" / (name + ".json"), result)
            print(name, [r["gain"] for r in result["final"]])


if __name__ == "__main__":
    main()
