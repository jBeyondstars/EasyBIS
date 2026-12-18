"""The raid DPS outfits of tier_final.py as Lua offers and as a report. tier_publish.py writes the file.

Without the PvP rewards an offer compares with the one standard list. With them it holds the gain of every
standard list it was measured against (refs), from which the addon takes its own.
"""

import csv
import hashlib
import json
from pathlib import Path
from zipfile import ZipFile

import tier_campaign as t
import tier_pvp

REPORT = "t1-raid-dps-2026-12-16"
PROFILES = 42
REFRESH = Path(__file__).resolve().parents[1] / "docs/audit-forever/simulations-2026-12-18.zip"
read = t.sim.pack.read


def better(a, b):
    return a["gain"] - b["gain"] > max(1, 3 * (a["se"] + b["se"]))


def choose(rows, start, cap):
    """The best outfit with a set and the best without: the set only when it is the better of the two."""
    usable = [r for r in rows if r["kind"] == "outfit" and r["crafts"] <= cap]
    worn = lambda r: r["tier"] >= 2 or r["dungeon"] >= 3
    # Rates read in combat logs may be wrong: an outfit counts for the lesser of its two measures.
    sure = lambda r: min(r["gain"], r["half"])

    def top(found):
        """The best one, or the best without a crafted set piece when it does as well."""
        best = max(found, key=sure, default=None)
        raid = max((r for r in found if not r["crafts"]), key=sure, default=None)
        return raid if raid and sure(best) - sure(raid) <= 1 else best

    plain, group = top([r for r in usable if not worn(r)]), top([r for r in usable if worn(r)])
    if group and better(group, start) and (not plain or sure(group) > sure(plain) and group["gain"] > plain["gain"]):
        if not plain:
            raise ValueError("a set with no outfit without it to compare")
        return plain, group
    return (plain, None) if plain and better(plain, start) else (None, None)


def fields(plain, group, tiers, dungeon):
    result = ['kind="raid"', f'plain="{plain["sig"]}"', f"plainGain={plain['gain']:.2f}"]
    for key in ("tier", "dungeon"):
        if plain[key]:
            result.append(f"plain{key.title()}={plain[key]}")
    if group:
        ids = t.ids(group["gear"])
        marked = [t.SLOTS[p] + "=true" for p in t.ARMOR
                  if group["tier"] >= 2 and ids[p] in tiers or group["dungeon"] >= 3 and ids[p] in dungeon]
        result += [f'set="{group["sig"]}"', f"tier={group['tier']}", f"dungeon={group['dungeon']}",
                   f"crafts={group['crafts']}", f"gain={group['gain']:.2f}", "marked={" + ",".join(marked) + "}"]
    return result


def measurements(paths):
    """Replay the December 18 duels only over the exact campaign they superseded."""
    if REFRESH.is_file():
        with ZipFile(REFRESH) as archive:
            previous = json.loads(archive.read("manifest.json"))["previous"]
            if previous == {p.name: hashlib.sha256(p.read_bytes()).hexdigest() for p in paths}:
                return [json.loads(archive.read("published/" + p.name)) for p in paths]
    return [read(p) for p in paths]


def offers(tiers, dungeon):
    """{ key: { cap: Lua } } without the rewards, the same with them, and the rows of the report."""
    paths = sorted((tier_pvp.ROOT / "published").glob("*.json"))
    if len(paths) != PROFILES:
        raise ValueError(f"{len(paths)} profiles measured")
    plain_offers, reward_offers, records = {}, {}, []
    for data in measurements(paths):
        name, rows = data["name"], data["rows"]
        standard = rows[0]
        lists = [r for r in rows if r["kind"] == "list"]
        for rewards in (False, True):
            pool = [r for r in rows if rewards or not r["pvp"]]
            refs = lists if rewards else [standard]
            for cap in (1, 2):
                plain, group = choose(pool, refs[0], cap)
                shown = group or plain
                for ref in refs:
                    records.append([
                        name, "oui" if rewards else "non", "/".join(str(c or "sans") for c in ref["caps"]), cap,
                        "set" if group else "hors set" if plain else "standard",
                        *([shown["tier"], shown["dungeon"], shown["crafts"]] if shown else ["", "", ""]),
                        *([round(shown["gain"] - ref["gain"], 2), round(shown["se"] + ref["se"], 2),
                           round(plain["gain"] - ref["gain"], 2), round(shown["half"] - ref["half"], 2)] if shown else [""] * 4),
                        ref["sig"], plain["sig"] if plain else "", group["sig"] if group else ""])
                if not plain:
                    continue
                text = fields(plain, group, tiers, dungeon)
                if rewards:
                    text.append("refs={" + ",".join(f'["{r["sig"]}"]={r["gain"]:.2f}' for r in lists) + "}")
                    reward_offers.setdefault(name.replace("-", ":"), {})[cap] = "{" + ",".join(text) + "}"
                else:
                    text.insert(1, f'ref="{standard["sig"]}"')
                    plain_offers.setdefault("pve:" + name.replace("-", ":"), {})[cap] = "{" + ",".join(text) + "}"
    return plain_offers, reward_offers, records


def report(folder, records):
    with (folder / (REPORT + ".csv")).open("w", encoding="utf-8-sig", newline="") as file:
        writer = csv.writer(file, delimiter=";", lineterminator="\n")
        writer.writerow(["Profil", "Récompenses JcJ", "Rangs JcJ", "Plafond artisan", "Choix", "T1", "Donjon", "Artisan", "Gain",
                         "Erreur type", "Gain hors set", "Gain prudent", "Référence", "Hors set", "Set"])
        writer.writerows(records)
