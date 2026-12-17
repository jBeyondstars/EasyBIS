"""Select phase-one comparisons, export the evidence and the exact slot signatures."""

import csv
import json
from collections import Counter
from zipfile import ZipFile, ZipInfo, ZIP_DEFLATED

import raid_fix_healers as heal
import tier_campaign as t
import tier_publish_raid as raid

ROOT = t.ROOT
REPO = heal.fix.HERE.parent
DOC = REPO / "docs/audit-forever"
REPORT = "t1-classes-2026-12-15"
read = t.sim.pack.read


def signature(base, items):
    return ",".join(
        str(i)
        + (
            f"~{b['randomSuffix']}"
            if b.get("randomSuffix") and i == b.get("id")
            else ""
        )
        for b, i in zip(base, items, strict=True)
    )


def damage(data, cap, mode):
    plain = t.ids(t.equip(data["base"], {int(k): v for k, v in data["solo"].items()}))
    unlocked = ROOT / "unlocked" / (data["name"] + ".json")
    if mode == "aoe" and cap == 2 and unlocked.exists():
        data = read(unlocked)

    def rows(stage):
        return {tuple(r["ids"]): r for r in data[stage]}

    final, confirm = rows("final"), rows("confirm")
    live = t.ids(data["base"])
    kind = "aoe" if mode == "aoe" else "raid"
    return data["base"], live, plain, final, confirm, kind


def role(data):
    base = data["gear"]["live"]
    kind = {
        "DRUID-3": "resto",
        "SHAMAN-3": "resto",
        "PALADIN-1": "holy",
        "HUNTER-3": "melee",
    }.get(data["name"][:-2], "tank")
    study = (
        read(ROOT / (data["name"] + "-heal.json")) if kind == "resto" else data["base"]
    )
    metric = {"tank": "dtps", "melee": "dps"}.get(kind, "hps")

    def rows(stage):
        result = {}
        for label, r in study[stage].items():
            _, gain, se = r[metric]
            if kind == "tank":
                gain = -gain
            result[t.ids(data["gear"][label])] = dict(
                gain=gain, se=se, components=[gain], threat=r.get("threat")
            )
        return result

    return (
        base,
        t.ids(base),
        t.ids(data["gear"]["plain"]),
        rows("review"),
        rows("confirm" if "confirm" in study else "screen"),
        kind,
    )


def select(study, cap, features, raid_pieces):
    base, live, plain, final, confirm, kind = study
    margin = 0.1 if kind == "aoe" else 1

    def better(a, b):
        x, y = final[a], final[b]
        if x["gain"] - y["gain"] <= max(margin, 3 * (x["se"] + y["se"])):
            return False
        if b == live and x["gain"] <= 4 * x["se"]:
            return False
        if kind == "aoe" and any(
            v < w for v, w in zip(x["components"], y["components"], strict=True)
        ):
            return False
        if kind == "tank" and x["threat"][1] < -0.01 * final[live]["threat"][0]:
            return False
        return confirm[a]["gain"] - confirm[b]["gain"] > (
            2 * confirm[a]["se"] if b == live else 0
        )

    # Prefer the cheaper reference until an additional craft has a clear measured gain.
    winner = live
    # The raid piece replaces the crafted one of the same slot on any sure gain: it leaves the craft free.
    raid = raid_pieces(live)
    if raid != live and raid in final and raid in confirm:
        row = final[raid]
        if row["gain"] > 3 * row["se"] and min(row["components"]) > 0 and confirm[raid]["gain"] > 0:
            winner = raid
    for limit in range(1, cap + 1):
        for ids in sorted(final, key=lambda i: -final[i]["gain"]):
            if features(ids)[2] <= limit and better(ids, winner) and better(ids, live):
                winner = ids
                break
    tier, dungeon, _ = features(winner)
    if (tier >= 2 or dungeon >= 3) and better(winner, plain):
        return winner
    if better(plain, live) and not better(winner, plain):
        return plain
    # The current Restoration baseline can already be the off-set winner.
    # Require independent negative controls at both four and five pieces.
    if kind == "resto" and plain == live == winner:
        controls = [
            i for i in final if 4 <= features(i)[0] <= 5 and features(i)[2] <= cap
        ]
        if {features(i)[0] for i in controls} == {4, 5} and all(
            better(plain, i) for i in controls
        ):
            return plain
    return None


def main():
    db = heal.database()
    tiers = t.catalog(db)
    crafts = {i for i in tiers if db.items[i]["limit"] == "ArtisansTier"}
    dungeon = {i for i, g in t.ag.SET_OF.items() if g in t.ag.DUNGEON_OWNERS}
    client = read(heal.fix.HERE / "cache/raid-watch-20261215/hotfix-71427-rows.json")[
        "ItemSparse"
    ]
    if any(client[str(i)]["ItemSet"] != group for i, group in tiers.items()):
        raise ValueError("Client and simulator tier families differ")
    if Counter(tiers[i] for i in crafts) != Counter(
        {g: 4 for g in set(tiers.values())}
    ):
        raise ValueError("Expected four crafts for each T1 family")

    def features(ids):
        return tuple(sum(i in group for i in ids) for group in [tiers, dungeon, crafts])

    def raid_pieces(ids):
        return t.ids(t.with_raid_pieces(db, tiers, [{"id": i} for i in ids]))

    files = []
    records = []
    offers = {}
    for mode, n in [("raid", 42), ("aoe", 42), ("roles", 14)]:
        paths = sorted((ROOT / mode).glob("*.json"))
        assert len(paths) == n
        for path in paths:
            files.append(path)
            data = read(path)
            cls, num, side = path.stem.split("-")
            assert data["name"] == path.stem
            key = (
                ("aoe" if mode == "aoe" else "pve") + ":" + path.stem.replace("-", ":")
            )
            for cap in (1, 2):
                info = role(data) if mode == "roles" else damage(data, cap, mode)
                base, live, plain, final, confirm, kind = info
                win = select(info, cap, features, raid_pieces)
                shown = win or live
                tier, d, used = features(shown)
                assert used <= cap and features(plain) == (0, 0, 0)
                for ids in (shown, plain, live):
                    assert len(ids) == 17 and not t.gear_problem(
                        [{"id": i} for i in ids], db, side, cap
                    )
                    for pos, i in enumerate(ids):
                        if pos not in t.ARMOR:
                            assert i == live[pos]
                        else:
                            assert t.INV[db.gear[i]["inv"]] == pos
                            if ids != live:
                                assert i not in tiers or tiers[i] == t.SPECIAL.get(
                                    (cls, int(num)), t.SETS[cls]
                                )
                            assert (
                                i not in dungeon
                                or t.ag.DUNGEON_OWNERS[t.ag.SET_OF[i]] == cls
                            )
                            assert not set("up") & set(db.items[i]["flags"])
                result = final[shown]
                status = (
                    "standard" if not win else "hors set" if win == plain else "set"
                )
                values = [signature(base, k) for k in (live, plain, shown)]
                gain = result["gain"]
                threat = result.get("threat")
                records.append(
                    [
                        path.stem,
                        kind,
                        cap,
                        status,
                        tier,
                        d,
                        used,
                        round(gain, 4),
                        round(result["se"], 4),
                        round(final[plain]["gain"], 4),
                        round(final[plain]["se"], 4),
                        round(threat[1], 3) if threat else "",
                        round(final[plain]["threat"][1], 3) if threat else "",
                        *(
                            [round(x, 4) for x in result["components"]]
                            if kind == "aoe"
                            else ["", ""]
                        ),
                        *values,
                    ]
                )
                # Legacy melee Survival remains in the audit. Weave is a distinct pre-raid list.
                if not win or kind == "melee":
                    continue
                fields = [
                    f'kind="{kind}"',
                    f'ref="{values[0]}"',
                    f'plain="{values[1]}"',
                    f"plainGain={final[plain]['gain']:.2f}",
                ]
                if win != plain:
                    positions = [
                        t.SLOTS[p] + "=true"
                        for p in t.ARMOR
                        if (tier >= 2 and win[p] in tiers)
                        or (d >= 3 and win[p] in dungeon)
                    ]
                    fields.extend(
                        [
                            f'set="{values[2]}"',
                            f"tier={tier}",
                            f"dungeon={d}",
                            f"crafts={used}",
                            f"gain={gain:.2f}",
                            "marked={" + ",".join(positions) + "}",
                        ]
                    )
                if threat:
                    fields.extend(
                        [
                            f"threat={threat[1]:.1f}",
                            f"plainThreat={final[plain]['threat'][1]:.1f}",
                        ]
                    )
                offers.setdefault(key, {})[cap] = "{" + ",".join(fields) + "}"
    # The raid DPS outfits were searched again on December 16, weapons and jewelry included.
    searched = {"pve:" + p.stem.replace("-", ":") for p in (ROOT / "raid").glob("*.json")}
    offers = {k: v for k, v in offers.items() if k not in searched}
    with_sets, rewards, measured = raid.offers(tiers, dungeon)
    offers.update(with_sets)
    raid.report(DOC, measured)

    def entry(key, limits):
        if limits.get(1) == limits.get(2):
            entries = "both=" + limits[1]
        else:
            entries = ",".join(f"[{k}]={v}" for k, v in limits.items())
        return f'    ["{key}"]={{' + entries + "},"

    lines = [
        "-- Generated by _build/tier_publish.py. Each signature uses the 17 native slots.",
        "local _, ns = ...",
        "ns.data.tierCrafts = {"
        + ",".join(f"[{i}]=true" for i in sorted(crafts))
        + "}",
        "ns.data.tierOutfits = {",
    ]
    lines += [entry(key, limits) for key, limits in sorted(offers.items())]
    lines += ["}", "-- With the PvP rewards. refs: each standard list these outfits were measured against, and its own gain."]
    lines += ["ns.data.tierRewards = {", *(entry(key, limits) for key, limits in sorted(rewards.items())), "}"]
    (REPO / "Data/SetOutfits.lua").write_text(
        "\n".join(lines) + "\n", encoding="utf-8", newline="\n"
    )
    with (DOC / (REPORT + ".csv")).open("w", encoding="utf-8-sig", newline="") as f:
        writer = csv.writer(f, delimiter=";", lineterminator="\n")
        writer.writerow(
            [
                "Profil",
                "Scénario",
                "Plafond artisan",
                "Choix",
                "T1",
                "Donjon",
                "Artisan",
                "Gain",
                "Erreur type",
                "Gain hors set",
                "Erreur type hors set",
                "Menace",
                "Menace hors set",
                "Groupe court",
                "Parcours",
                "Référence",
                "Hors set",
                "Tenue",
            ]
        )
        writer.writerows(records)
    with ZipFile(DOC / (REPORT + ".zip"), "w") as archive:
        catalog = {
            "tier": tiers,
            "crafts": sorted(crafts),
            "dungeon": {i: t.ag.SET_OF[i] for i in dungeon},
        }
        archive.writestr(
            ZipInfo("catalog.json"),
            json.dumps(catalog, sort_keys=True),
            compress_type=ZIP_DEFLATED,
        )
        for path in sorted(
            files
            + list(ROOT.glob("*-heal.json"))
            + list(ROOT.glob("unlocked/*.json"))
            + [ROOT / "restoration.json"]
        ):
            archive.writestr(
                ZipInfo(path.relative_to(ROOT).as_posix()),
                path.read_bytes(),
                compress_type=ZIP_DEFLATED,
            )
    print(Counter((r[1], r[3]) for r in records))


if __name__ == "__main__":
    main()
