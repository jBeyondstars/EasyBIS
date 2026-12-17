"""Validate and rank the independent, cumulative Phase 1 dungeon campaign."""

import hashlib
import math
from pathlib import Path

import aoe_combined as combined
import aoe_eligibility as rules
import aoe_jewelry
import aoe_references
import aoe_weapon_priority as priority
import aoe_weapons
import ladders
import phases
import simulate_aoe as short
import simulate_dungeon as route
from raid_sim_profiles import gear_problem

HERE = Path(__file__).resolve().parent
ARCHIVE = HERE / "corrections/aoe_phase1.json"
REVISION = "9546fde2d6df096cffea0d916c8b8ee0200f15bc"
N = 2000
CAPS = [sum(wave) for wave in route.route.PACKS]


def digest_file(path):
    return hashlib.sha256(path.read_text(encoding="utf-8").encode()).hexdigest()


def protocol():
    return dict(
        revision=REVISION,
        iterations=N,
        shortSeed=short.SEED,
        routeSeed=route.SEED,
        prioritySeed=priority.SEED,
        priorityIterations=priority.ITERATIONS,
        route=route.schedule(),
        encounter=short.encounter(),
        sources={
            **route.source_hashes(),
            **{
                file: digest_file(HERE / file)
                for file in (
                    "aoe/phase1_pack.go",
                    "aoe/dungeon_target.go",
                    "simulate_aoe_weapon_priority.py",
                    "aoe_weapon_priority.py",
                    "simulate_aoe_phase1.py",
                )
            },
        },
    )


def fingerprint(db, iid):
    item, gear = db.items[iid], db.gear[iid]
    return route.digest(
        [
            iid,
            gear["inv"],
            gear["kind"],
            gear["stats"],
            gear.get("weapon_hit"),
            gear["dps"],
            item["limit"],
            item["side"],
            phases.item_phase(item),
        ]
    )


def profiles():
    archive = short.read(HERE / "corrections/aoe.json")
    return {key: short.read(short.PROFILES / record["profile"]) for key, record in archive["specs"].items()}


def validate_item(db, p, side, i, slot):
    item = db.items.get(i)
    if (
        not item
        or i not in db.gear
        or phases.item_phase(item) > 1
        or i in ladders.DISQUALIFIED_ITEMS
        or ladders.pvp_reward(item)
        or "r" in item["flags"]
        or db.gear[i]["req"] > 60
        or p["class"] not in db.class_only.get(i, (p["class"],))
        or not aoe_references.allows_side(i, side, {}, item)
    ):
        raise ValueError(f"{p['class']} {side}: unavailable Phase 1 item {i}")
    if slot in ("main", "off") and not aoe_weapons.fits(p, slot, *aoe_weapons.client_types(db, i)):
        raise ValueError(f"Invalid {slot} weapon {i}")
    if slot not in ("main", "off"):
        inventory = {
            "head": (1,),
            "neck": (2,),
            "shoulder": (3,),
            "back": (16,),
            "chest": (5, 20),
            "wrist": (9,),
            "hands": (10,),
            "waist": (6,),
            "legs": (7,),
            "feet": (8,),
            "finger": (11,),
            "trinket": (12,),
            "ranged": (15, 25, 26, 28),
        }
        if db.gear[i]["inv"] not in inventory[slot]:
            raise ValueError(f"Unexpected {i} for {slot}")


def validate_block(db, p, side, slot, block, used):
    sb, rb = block["shortBaseline"], block["routeBaseline"]
    if not (math.isfinite(sb) and math.isfinite(rb) and min(sb, rb) > 0 and block["items"]):
        raise ValueError("Missing Phase 1 measurements")
    combined._wave_damage(block["routeBaselinePackDamage"], rb, CAPS)
    paired = block.get("pairedItem")
    if slot in short.PAIRED_SLOTS:
        validate_item(db, p, side, paired, slot)
        used.add(paired)
    keys = set()
    for row in block["items"]:
        if slot == "main":
            key = (row["main"], row["off"])
            aoe_weapons.validate_pair_client(db, p, *key)
            for hand, i in zip(("main", "off"), key):
                if i:
                    validate_item(db, p, side, i, hand)
                    used.add(i)
        else:
            key = row["id"]
            validate_item(db, p, side, key, slot)
            used.add(key)
            if paired:
                aoe_jewelry.validate_pair_ids(
                    slot, key, paired, db.items[key]["limit"], db.items[paired]["limit"]
                )
        if key in keys:
            raise ValueError(f"Duplicate AoE candidate {key}")
        keys.add(key)
        for label, base in (("short", sb), ("route", rb)):
            combined._measurement({"gain": row[label + "Gain"], "se": row[label + "SE"]}, base)
        combined._wave_damage(row["routePackDamage"], rb + row["routeGain"], CAPS)
        if p.get("requiredPet") and not 0 < row.get("shortPetPct", 0) <= 100:
            raise ValueError("Missing pet contribution")
        helm = key == short.HELM_OF_FIRE
        sg, rg = (row[s + "AverageGain" if helm else s + "Gain"] for s in ("short", "route"))
        if (
            not math.isclose(row["score"], 50 * (sg / sb + rg / rb), abs_tol=1e-7)
            or not math.isfinite(row["scoreSE"])
            or row["scoreSE"] < 0
            or not helm
            and not math.isclose(
                row["scoreSE"], 50 * (row["shortSE"] / sb + row["routeSE"] / rb), abs_tol=1e-7
            )
        ):
            raise ValueError(f"Incorrect Phase 1 score for {key}")


def weapon_ratings(p, record):
    block = record["weapons"]
    ranged = record["slots"]["ranged"]
    profile = dict(
        p,
        weaponSets=[(r["main"], r["off"]) for r in block["items"]],
        slots={"ranged": [r["id"] for r in ranged["items"]]},
        referenceItems={"ranged": record["gear"]["items"][16]["id"]},
    )
    if block["referenceWeapons"] != p["referenceWeapons"]:
        raise ValueError("Phase 1 weapon reference changed")
    return priority.ratings(profile, record["priority"])


def validate(db, key, p, side, record):
    slots = record["slots"]
    used = set()
    if set(slots) != set(short.ARMOR_SLOTS) | {"finger", "trinket", "ranged"}:
        raise ValueError("Incomplete AoE armor, jewelry or ranged measurements")
    gear = record["gear"]["items"]
    if len(gear) != 17 or gear_problem(gear, db, side):
        raise ValueError("Incompatible reference outfit")
    for slot, piece in zip(short.EQUIPMENT_SLOTS, gear):
        if piece.get("id"):
            validate_item(db, p, side, piece["id"], slot.rstrip("12"))
            used.add(piece["id"])
    for slot, block in slots.items():
        validate_block(db, p, side, slot, block, used)
    for slot in short.PAIRED_SLOTS:
        if slots[slot]["pairedItem"] != aoe_references.paired_item(p, side, slot):
            raise ValueError(f"Wrong fixed partner for {slot}")
        for trial in record["jewelry"][slot]:
            validate_block(db, p, side, slot, trial, used)
    validate_block(db, p, side, "main", record["weapons"], used)
    weapon_ratings(p, record)
    if key in {"PALADIN 3", "WARRIOR 1", "SHAMAN 2"} and any(r["off"] for r in record["weapons"]["items"]):
        raise ValueError("A two-handed profile cannot wear an off hand")
    outfits = record["outfits"]
    if not outfits["items"] or min(outfits["shortBaseline"], outfits["routeBaseline"]) <= 0:
        raise ValueError("Missing Phase 1 outfit comparison")
    for row in outfits["items"]:
        if len(row["ids"]) != len(short.ARMOR_SLOTS):
            raise ValueError("Incomplete Phase 1 armor set")
        for slot, i in zip(short.ARMOR_SLOTS, row["ids"]):
            if not any(r["id"] == i for r in slots[slot]["items"]):
                raise ValueError("Outfit contains unmeasured armor")
        pieces = [{"id": i} for i in row["ids"]] + gear[len(short.ARMOR_SLOTS) :]
        if gear_problem(pieces, db, side, artisan_limit=2):
            raise ValueError("Incompatible Phase 1 armor set")
        for field, score in (("Gain", "score"), ("SE", "scoreSE")):
            predicted = 50 * sum(row[k + field] / outfits[k + "Baseline"] for k in ("short", "route"))
            if not math.isclose(predicted, row[score], abs_tol=1e-7) or row["scoreSE"] < 0:
                raise ValueError("Incorrect outfit score")
    return used


def export(db, work, destination=ARCHIVE):
    results = {}
    used = set()
    for key, p in sorted(profiles().items()):
        entry = results[key] = dict(profile=rules.profile_digest(p, short.PROFILES), sides={})
        for side in "ah":
            record = short.read(work / "complete" / (key + side + ".json"))
            record.pop("signature", None)  # Local executable hashes belong to the checkpoint only.
            used.update(validate(db, key, p, side, record))
            entry["sides"][side] = record
    data = dict(
        protocol=protocol(), profiles=results, items={str(i): fingerprint(db, i) for i in sorted(used)}
    )
    route.save(destination, data)


def read(db):
    data = short.read(ARCHIVE)
    known = profiles()
    if data["protocol"] != protocol() or data["profiles"].keys() != rules.ranked_specs(db):
        raise ValueError("Phase 1 dungeon protocol or profile coverage changed")
    used = set()
    for key, entry in data["profiles"].items():
        p = known[key]
        if entry["profile"] != rules.profile_digest(p, short.PROFILES) or set(entry["sides"]) != {"a", "h"}:
            raise ValueError(f"Stale or incomplete Phase 1 profile {key}")
        for side, record in entry["sides"].items():
            used.update(validate(db, key, p, side, record))
    if data["items"] != {str(i): fingerprint(db, i) for i in used}:
        raise ValueError("The measured Phase 1 catalogue has changed")
    return data["profiles"], used


def finish(block, rows, goals=1, preferred=None):
    """Retain the per-scenario ranks before applying weapon or outfit preferences."""
    result = {k: v for k, v in block.items() if k != "items"}
    result["goals"] = min(goals, len(rows))
    # Jewelry partners vary. Rank by total damage of the pair, keeping the
    # individual marginal gain and its matching baseline for the tooltip.
    ranks = combined._finish(
        [dict(row) for row in rows],
        *(
            {r["id"]: r.get(label + "Baseline", 0) + r[label + "Gain"] for r in rows}
            for label in ("short", "route")
        ),
    )
    if preferred:
        order = {v: n for n, v in enumerate(preferred)}
        ranks.sort(key=lambda r: order.get(r["id"], len(order)))
    result["items"] = ranks[: result["goals"] + 6]
    return result


def armor_choices(db, record, visible, limit, restricted):
    slots = record["slots"]
    order = {}
    savings = []
    for slot in short.ARMOR_SLOTS:
        rows = [r for r in slots[slot]["items"] if visible(r["id"])]
        ordinary = next((r for r in rows if db.items[r["id"]]["limit"] != "ArtisansTier"), None)
        if ordinary:
            order[slot] = ordinary["id"]
        if rows and rows[0] is not ordinary:
            savings.append(
                (rows[0]["score"] - ordinary["score"] if ordinary else math.inf, slot, rows[0]["id"])
            )
    for _, slot, i in sorted(savings, reverse=True)[:limit]:
        order[slot] = i

    # Only prefer a complete measured outfit if its advantage over the non-artisan
    # baseline clears the same three-SE threshold used for on-use effects.
    if not restricted:
        legal = [
            r
            for r in record["outfits"]["items"]
            if sum(db.items[i]["limit"] == "ArtisansTier" for i in r["ids"]) <= limit
        ]
        winner = max(legal, key=lambda r: r["score"])
        if winner["score"] > 3 * winner["scoreSE"]:
            order = dict(zip(short.ARMOR_SLOTS, winner["ids"]))
    return order


def jewelry(record, slot, visible):
    primary = record["slots"][slot]
    groups = [primary, *record["jewelry"][slot]]
    sb, rb = primary["shortBaseline"], primary["routeBaseline"]
    choices = []
    for group in groups:
        partner = group["pairedItem"]
        if not visible(partner):
            continue
        for row in group["items"]:
            i = row["id"]
            if not visible(i):
                continue
            # All pairs share this denominator, even when the companion changes.
            score = 50 * (
                (group["shortBaseline"] + row["shortGain"]) / sb
                + (group["routeBaseline"] + row["routeGain"]) / rb
                - 2
            )
            choices.append((score, i, partner, group, row))
    choices.sort(key=lambda entry: -entry[0])
    if not choices:
        return finish(primary, [], 0)
    _, first, second, _, _ = choices[0]
    reverse = any(i == second and partner == first for _, i, partner, _, _ in choices)
    leaders = [first, second] if reverse else [first]
    best = {}
    for score, i, partner, group, row in choices:
        if i in best or (reverse and i == second and partner != first):
            continue
        best[i] = dict(
            row,
            pairedItem=partner,
            shortBaseline=group["shortBaseline"],
            routeBaseline=group["routeBaseline"],
            routeBaselinePackDamage=group["routeBaselinePackDamage"],
            pairScore=score,
        )
    # Layout prioritizes a valid pair, then the best tested pair for each alternative.
    return finish(
        primary, list(best.values()), len(leaders), [*leaders, *[i for i in best if i not in leaders]]
    )


def weapons(record, points, unit, visible):
    options = []
    block = record["weapons"]
    for row in block["items"]:
        pair = (row["main"], row["off"])
        if all(not i or visible(i) for i in pair):
            options.append(dict(row, **points[pair]))
    options.sort(key=lambda r: (-r["weaponPriority"], -r["score"], r["main"], r["off"]))
    result = {}
    for hand, other in (("main", "off"), ("off", "main")):
        if hand == "off" and not any(r["off"] for r in block["items"]):
            continue
        best = {}
        for row in options:
            if row[hand]:
                best.setdefault(row[hand], dict(row, id=row[hand], partner=row[other]))
        goals = int(bool(options and options[0][hand]))
        result[hand] = dict(finish(block, list(best.values()), goals, list(best)), pointStat=unit)
    return result


def rankings(db, p, record, only_seen=False, limit=1):
    def visible(i):
        return not only_seen or "s" in db.items[i]["flags"]

    order = armor_choices(db, record, visible, limit, only_seen)
    hands, ranged = weapon_ratings(p, record)
    unit = priority.point_stat(p)
    result = weapons(record, hands, unit, visible)
    for slot, block in record["slots"].items():
        if slot in short.PAIRED_SLOTS:
            result[slot] = jewelry(record, slot, visible)
        else:
            rows = [row for row in block["items"] if visible(row["id"])]
            if slot == "ranged" and ranged:
                rows = [dict(row, **ranged[row["id"],]) for row in rows]
            result[slot] = finish(block, rows, preferred=[order[slot]] if slot in order else None)
            if slot == "ranged" and ranged:
                result[slot]["pointStat"] = unit
    return result


def lua_file(db, header, encode):
    entries, used = read(db)
    return render(db, header, encode, entries, used, REVISION)


def render(db, header, encode, entries, used, revision):
    """Render a validated campaign, including isolated comparisons with a different engine."""
    known = profiles()
    display = rules.dungeon_specializations(db)
    lines = header(
        db,
        "Phase 1 AoE and dungeon rankings. WoWSims Forever " + revision + ".",
        ("2000 packs and 2000 dungeon routes per configuration. 2048 trials for weapon points.",),
    )
    lines.append("ns.data.aoe.phase1 = {}")
    for key, entry in sorted(entries.items()):
        for side, record in sorted(entry["sides"].items()):
            label = f"{key.split()[0]}:{display[key]}:{side}"
            lines.append(f'ns.data.aoe.phase1["{label}"] = {{')
            normal = rankings(db, known[key], record)
            for mode, slots in (
                ("lists", normal),
                ("seen", rankings(db, known[key], record, True)),
                ("unlocked", rankings(db, known[key], record, limit=2)),
            ):
                lines.append(f"    {mode} = {{")
                for slot, block in sorted(slots.items()):
                    if mode != "lists" and block == normal[slot]:
                        continue
                    if (
                        mode == "seen"
                        and slot not in ("main", "off", "finger", "trinket")
                        and not any(
                            db.items[r["id"]]["limit"] == "ArtisansTier"
                            for r in record["slots"][slot]["items"]
                        )
                    ):
                        default = [r for r in normal[slot]["items"] if "s" in db.items[r["id"]]["flags"]]
                        if default == block["items"]:
                            continue
                    lines.append(f"        {slot} = {{")
                    for k, v in block.items():
                        if k != "items":
                            lines.append(f"            {k} = {encode(v)},")
                    for row in block["items"]:
                        pos = ("id", "score", "scoreSE")
                        fields = [encode(row[k]) for k in pos]
                        fields.extend(
                            f"{k} = {encode(v)}" for k, v in row.items() if k not in (*pos, "main", "off")
                        )
                        lines.append("            {" + ", ".join(fields) + "},")
                    lines.append("        },")
                lines.append("    },")
            lines.append("}")
    return "\n".join(lines) + "\n", used
