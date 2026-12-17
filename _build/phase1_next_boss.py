"""Independent paired raid validation. The screening seed is never used for confirmation."""

# ruff: noqa: E402
from concurrent.futures import ThreadPoolExecutor
from itertools import product
from pathlib import Path
import sys
import time

sys.path.insert(0, str(Path(__file__).resolve().parent))
import phase1_next_raid as r
from phase1_next_low import LOW, RATES

nxt = r.nxt
ROOT = nxt.WORK
N = 3200
SEED = 139140
ids = r.focus.ids


def finalists(screen, db, mob):
    base = screen["rows"][0]["gear"]
    options = [{str(base[i:j]): base[i:j]} for i, j in [(12, 14), (14, 16), (16, 17)]]
    for row in screen["rows"][1:]:
        gear = row["gear"]
        if mob:
            relevant = {3: {278461}, 8: {278217, 278229}}[mob]
            if not relevant.intersection(ids(gear)[14:16]):
                continue
        elif row["gain"] < -max(1, 1.5 * row["se"]):
            continue
        if (
            row["group"] == "trinket"
            and sorted(ids(gear)[12:14]) == sorted(ids(base)[12:14])
            and row["gain"] <= 0
        ):
            continue
        for group, (i, j) in zip(options, [(12, 14), (14, 16), (16, 17)], strict=True):
            group[str(gear[i:j])] = gear[i:j]
    for jewels, weapons, ranged in product(*(g.values() for g in options)):
        gear = base[:12] + jewels + weapons + ranged
        if not r.gear_problem(gear, db, screen["name"][-1]):
            yield gear


def confirm(screen):
    rows = screen["rows"]

    def value(row):
        return min(row[model]["gain"] for model in ("native", "low"))

    best = max(rows, key=value)
    if best["native"]["gain"] <= max(1, 2 * best["native"]["se"]):
        return []
    base = rows[0]["gear"]
    close = [row for row in rows[1:] if value(row) >= value(best) - 1 and value(row) > 0]
    choice = min(
        close, key=lambda row: (sum(i != j for i, j in zip(base, row["gear"], strict=True)), -value(row))
    )
    return [base, choice["gear"]]


def run(special, final=False):
    parent = r.m.tier.read_parent()
    db = nxt.sim.fdb.load(nxt.HERE / "cache/ForeverDB")
    root = ROOT / ("confirmation" if final else "boss")
    root.mkdir(exist_ok=True)
    jobs = {}
    controls = set()
    with ThreadPoolExecutor(max_workers=7) as pool:
        for path in sorted(
            (ROOT / "boss").glob("*-0.json") if final else (ROOT / "raid-aligned").glob("*.json")
        ):
            screen = nxt.sim.pack.read(path)
            name = screen["name"]
            if screen["revision" if final else "new"] != nxt.REVISION or screen["seed"] == SEED:
                raise ValueError(name)
            for mob in [3, 8] if special else [0]:
                options = confirm(screen) if final else list(finalists(screen, db, mob))
                if len(options) < 2:
                    continue
                rows = []
                for gear in options:
                    req = r.focus.make_request(
                        parent, name, gear, ("mob", mob), N, SEED, warrior=name.startswith("WARRIOR")
                    )
                    changes = r.align(req)
                    if (
                        changes
                        != nxt.sim.pack.read(ROOT / "raid-aligned" / (name + ".json"))["consumableChanges"]
                    ):
                        raise ValueError((name, changes))
                    central = pool.submit(r.simulate, parent, name, req, r.CURRENT)
                    active = bool(set(ids(gear)) & RATES.keys())
                    control = not active and mob not in controls
                    if control:
                        controls.add(mob)
                    low = (
                        pool.submit(r.simulate, parent, name, req, LOW / "raid.exe")
                        if active or control
                        else central
                    )
                    rows.append((gear, central, low, control))
                jobs[name, mob] = rows
        print("Profiles", len(jobs), "outfits", sum(map(len, jobs.values())), flush=True)
        for (name, mob), jobs_for_case in jobs.items():
            results = []
            for gear, central, low, control in jobs_for_case:
                if control and central.result()["samples"] != low.result()["samples"]:
                    raise ValueError("Overlay changed the control")
                row = dict(gear=gear)
                for key, job, pos in [("native", central, 1), ("low", low, 2)]:
                    result = job.result()
                    ref = jobs_for_case[0][pos].result()
                    gain, se = nxt.sim.pack.difference(result["samples"], ref["samples"])
                    damage = {
                        i: sum(result["actions"].get(str(s), 0) for s in spells) / N
                        for i, spells in nxt.research.SPELLS.items()
                        if i in ids(gear)
                    }
                    row[key] = dict(
                        mean=result["mean"], gain=gain, se=se, damage=damage, request=result["requestSha256"]
                    )
                results.append(row)
            for key, pos in [("native", 1), ("low", 2)]:
                best = max(range(len(results)), key=lambda i: results[i][key]["mean"])
                for i, row in enumerate(results):
                    gap, se = nxt.sim.pack.difference(
                        jobs_for_case[best][pos].result()["samples"],
                        jobs_for_case[i][pos].result()["samples"],
                    )
                    row[key].update(gap=gap, gapSE=se)
            nxt.sim.route.save(
                root / f"{name}-{mob}.json",
                dict(
                    name=name,
                    mob=mob,
                    iterations=N,
                    seed=SEED,
                    revision=nxt.REVISION,
                    rates=RATES,
                    rows=results,
                ),
            )
            print(time.strftime("%H:%M:%S"), name, mob, len(results), flush=True)


if __name__ == "__main__":
    final = "--confirm" in sys.argv
    if final:
        N = 8000
        SEED = 139145
    run("--special" in sys.argv, final)
