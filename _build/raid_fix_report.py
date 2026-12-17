"""Export one review line for every paired trial, including inconclusive profiles."""

import csv
from collections import Counter
import math
from raid_fix_stats import WORK, HERE, DOC, sim
from raid_sim_profiles import gear_problem


def decimal(v):
    return f"{v:.3f}".replace(".", ",")


def report(db):
    summary = Counter()
    expected = {
        f"{k.split()[0]}-{idx}-{s}"
        for k, idx in sim.rules.dungeon_specializations(db).items()
        for s in "ah"
    }
    rows = []
    for mode in ("raid", "aoe"):
        root = WORK / "results" / mode
        if {p.stem for p in root.glob("*.json")} != expected:
            raise ValueError(f"{mode}: incomplete campaign")
        for profile in sorted(expected):
            cls, spec, side = profile.split("-")
            data = sim.pack.read(root / (profile + ".json"))
            if (data["name"], data["mode"], data["iterations"], data["seeds"]) != (
                profile,
                mode,
                [128, 2000, 8000],
                [1512026, 1512040, 1512060],
            ):
                raise ValueError(f"{mode} {profile}: check provenance")
            base = data["screen"][0]["gear"]
            for stage in ("screen", "confirm", "review"):
                batch = data[stage]
                if batch and batch[0]["gear"] != base:
                    raise ValueError("Reference changed")
                for row in batch:
                    if (
                        len(row["gear"]) != 17
                        or gear_problem(row["gear"], db, side)
                        or not math.isfinite(row["gain"])
                        or not math.isfinite(row["se"])
                    ):
                        raise ValueError(f"{mode} {profile}: invalid data")
                summary[mode, stage] += len(batch)

            def display(gear, positions):
                return " + ".join(
                    f"{db.items[i]['name']} ({i})"
                    for j in positions
                    if (i := gear[j].get("id"))
                )

            line = [
                "Raid" if mode == "raid" else "AoE",
                cls,
                db.classes[cls]["specs"][int(spec)]["name"],
                "Alliance" if side == "a" else "Horde",
                len(data["screen"]) - 1,
                max(0, len(data["confirm"]) - 1),
            ]
            review = data["review"]
            if review:
                candidate = review[1]
                prior = next(
                    r for r in data["confirm"] if r["gear"] == candidate["gear"]
                )
                positions = [
                    j
                    for j, (b, c) in enumerate(
                        zip(base, candidate["gear"], strict=True)
                    )
                    if b != c
                ]
                ok = all(
                    r["gain"] > max(1 if mode == "raid" else 0.1, 4 * r["se"])
                    for r in (prior, candidate)
                )
                summary[mode, "retained"] += int(ok)
                summary[mode, "duels"] += 1
                components = (
                    [decimal(x) for x in candidate["components"]]
                    if mode == "aoe"
                    else ["", ""]
                )
                line.extend(
                    [
                        display(base, positions),
                        display(candidate["gear"], positions),
                        decimal(prior["gain"]),
                        decimal(candidate["gain"]),
                        decimal(candidate["se"]),
                        "DPS" if mode == "raid" else "%",
                        *components,
                        "Candidat" if ok else "Indécis",
                    ]
                )
            else:
                line.extend([""] * 8 + ["Aucun finaliste"])
            rows.append(line)
    target = DOC / "correctif-raid-2026-12-15-duels.csv"
    with target.open("w", encoding="utf-8-sig", newline="") as out:
        writer = csv.writer(out, delimiter=";", lineterminator="\n")
        writer.writerow(
            [
                "Liste",
                "Classe",
                "Spécialisation",
                "Faction",
                "Variantes à 128",
                "Variantes à 2 000",
                "Pièces remplacées",
                "Pièces proposées",
                "Gain à 2 000",
                "Gain à 8 000",
                "Erreur standard à 8 000",
                "Unité",
                "Groupe (%)",
                "Parcours (%)",
                "Décision",
            ]
        )
        writer.writerows(rows)
    print(summary)


if __name__ == "__main__":
    report(sim.fdb.load(HERE / "cache/ForeverDB"))
