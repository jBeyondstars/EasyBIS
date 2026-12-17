"""Check the dungeon weapon priority rule under lower proc assumptions."""

# ruff: noqa: E402
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
import phase1_next as x
from phase1_next_low import LOW, RATES


def run():
    x.setup()
    sim = x.sim
    dest = x.WORK / "points"
    dest.mkdir(exist_ok=True)
    for f in sorted((x.WORK / "targeted").glob("*.json")):
        e = sim.pack.read(f)
        k, s = e["key"], e["side"]
        sim.WORK = x.WORK
        p, rot, gear, _ = sim.prepare(k, s)
        sim.profile = p
        base, _ = x.old.weapon_ratings(p, e["record"])
        pairs = [pair for pair in base if set(pair) & RATES.keys()]
        if not pairs:
            continue
        sim.WORK = LOW
        evidence, ratings = sim.proof(p, s, rot, gear, pairs)
        if abs(evidence["controlGain"] - e["record"]["priority"]["controlGain"]) > 1e-5:
            raise ValueError(f"{k} {s} calibration")

        def ordered(data):
            return sorted(data, key=lambda ids: -data[ids]["weaponPriority"])

        low = {**base, **ratings}
        first, second = ordered(base)[0], ordered(low)[0]
        rows = [
            dict(ids=pair, native=base[pair]["weaponPriority"], low=low[pair]["weaponPriority"])
            for pair in dict.fromkeys([first, second, *pairs])
        ]
        sim.route.save(
            dest / f.name,
            dict(
                key=k,
                side=s,
                native=first,
                low=second,
                rows=rows,
                revision=x.REVISION,
                rates=RATES,
                iterations=sim.priority.ITERATIONS,
            ),
        )
        print(k, s, len(pairs), first, second, flush=True)


if __name__ == "__main__":
    run()
