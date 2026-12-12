"""Project measured Phase 1 DPS transitions only on the exact equipped reference."""
from collections import defaultdict
from dataclasses import dataclass, replace
from functools import lru_cache
import json
from math import isfinite
from pathlib import Path

from raid_sim_profiles import HEALERS, SLOTS, TANKS

FILE = Path(__file__).parent / "corrections/raid_dps_outfits.json"
POSITIONS = {slot: tuple(i for i, value in enumerate(SLOTS) if value == slot) for slot in SLOTS}


@dataclass(frozen=True)
class Outfit:
    side: str
    reference: tuple
    winner: tuple
    positions: tuple
    provisional: tuple = ()


@dataclass(frozen=True)
class Equivalence:
    side: str
    reference: tuple
    position: int
    alternatives: tuple


def _signature(row, key):
    ids, suffixes = row[key], row.get(key + "Suffixes", [0] * len(SLOTS))
    if (len(ids) != len(SLOTS) or len(suffixes) != len(SLOTS)
            or any(type(i) is not int or i < 0 for i in [*ids, *suffixes])
            or any(s and not i for i, s in zip(ids, suffixes))):
        raise ValueError(f"Invalid {key} equipment in {row['profile']}")
    return tuple(zip(ids, suffixes))


@lru_cache(maxsize=2)
def catalog(legacy=False):
    if not FILE.exists():
        return {}
    found = defaultdict(dict)
    rows = json.loads(FILE.read_bytes())["outfits"]
    if FILE.with_name("warrior_outfits_20261212.json").exists():
        from raid_measured import warrior_weapons
        rows.extend(warrior_weapons()[0])
    review = FILE.with_name("phase1_review_20261212.json")
    if not legacy and review.exists():
        report = json.loads(review.read_bytes())
        for row in report["outfits"]:
            profile = row["profile"]
            ref, win = _signature(row, "reference"), _signature(row, "winner")
            delta, error = row["gain"], row["se"]
            if (report["n"] != 8000 or report["seed"] != 121239012 or not isfinite(delta)
                    or not 0 <= error or delta <= max(1, 4 * error) or row["positions"]
                    or row["provisional"] != [i for i in range(17) if ref[i] != win[i] and win[i][0]]):
                raise ValueError(f"Unverified Phase 1 comparison for {profile}")
            # Replace only the previous terminal annotation, keeping the path to this outfit.
            rows = [r for r in rows if not (r["profile"] == profile and
                    _signature(r, "reference") == _signature(r, "winner") == ref)]
            rows.append(row)
    for row in rows:
        token, spec, side = row["profile"].split("-")
        key = token, int(spec)
        if key in HEALERS or key in TANKS:
            raise ValueError(f"Expected DPS profile: {row['profile']}")
        ref, win = _signature(row, "reference"), _signature(row, "winner")
        positions = tuple(sorted(set(row["positions"])))
        provisional = tuple(sorted(set(row.get("provisional", ()))))
        if (side not in ("a", "h") or not (positions or provisional) or set(positions).intersection(provisional)
                or any(type(i) is not int or i not in range(17) for i in positions + provisional)):
            raise ValueError(f"Invalid certified positions for {row['profile']}")
        proof = Outfit(side, ref, win, positions, provisional)
        old = found[key].setdefault((side, ref), proof)
        if old != proof:
            raise ValueError(f"Conflicting transitions for {row['profile']} {ref}")
    for routes in found.values():
        for side, start in routes:
            path, ref = set(), start
            while (side, ref) in routes:
                win = routes[side, ref].winner
                if win == ref:
                    break
                if ref in path:
                    raise ValueError("Cycle in measured DPS equipment transitions")
                path.add(ref)
                ref = win
    return {key: tuple(rows.values()) for key, rows in found.items()}


def encode(signature):
    return ",".join(f"{i}~{s}" if s else str(i) for i, s in signature)


@lru_cache(maxsize=1)
def equivalences():
    """Only publish measured substitutions on the exact signed outfit."""
    groups = defaultdict(list)
    seen = set()
    later_arms = FILE.with_name("raid_dps_equiv_warrior_destiny.json")
    replaced_arms = {r["profile"] for r in json.loads(later_arms.read_bytes())["outfits"]} if later_arms.exists() else set()
    shadow = json.loads(FILE.read_bytes()).get("shadowNecks", {}) if FILE.is_file() else {}
    replaced_shadow = set(shadow.get("changedProfiles", ()))
    fresh_shadow = {(row["profile"], _signature(row, "reference"), row["position"])
                    for row in shadow.get("equivalences", ())}
    for name in ("raid_dps_equiv_warrior.json", "raid_dps_equiv_warrior_destiny.json",
                 "raid_dps_equiv_nonwar.json", "raid_dps_equiv_rogue.json", "raid_shadow_necks.json",
                 "phase1_review_20261212.json"):
        path = FILE.with_name(name)
        if name == "raid_shadow_necks.json" and shadow:
            report = shadow
        elif name == "raid_shadow_necks.json" or not path.exists():
            continue
        else:
            report = json.loads(path.read_bytes())
        if report.get("equivalences") == []:
            continue
        if report.get("margin") != 1 or not 0 < report.get("alpha", 1) <= 0.05 or not report.get("plan"):
            raise ValueError(f"Unverified DPS equivalence protocol in {path.name}")
        for row in report["equivalences"]:
            if name == "raid_dps_equiv_warrior.json" and row["profile"] in replaced_arms:
                continue
            if name == "raid_dps_equiv_nonwar.json" and (
                    row["profile"] in replaced_shadow
                    or (row["profile"], _signature(row, "reference"), row["position"]) in fresh_shadow):
                continue
            token, spec, side = row["profile"].split("-")
            key = token, int(spec)
            ref, pos = _signature(row, "reference"), row["position"]
            primary = row["primary"], row.get("primarySuffix", 0)
            if (key in HEALERS or key in TANKS or side not in ("a", "h") or type(pos) is not int
                    or pos not in range(len(ref)) or primary != ref[pos] or not primary[0]):
                raise ValueError(f"Invalid equivalence reference in {path.name}: {row['profile']}")
            if "companion" in row:
                other = {10: 11, 11: 10, 12: 13, 13: 12, 14: 15, 15: 14}.get(pos)
                if other is None or ref[other] != (row["companion"], row.get("companionSuffix", 0)):
                    raise ValueError(f"Invalid equivalence companion in {path.name}: {row['profile']}")
            alternatives = []
            for rival in row["alternatives"]:
                ident = rival["id"], rival.get("suffix", 0)
                low, delta, high = (rival[k] for k in ("lower", "delta", "upper"))
                if (not all(isfinite(x) for x in (low, delta, high)) or not -1 < low <= delta <= high < 1
                        or rival["n"] < 2 or any(type(i) is not int for i in ident) or ident[0] <= 0 or ident[1] < 0
                        or ident in alternatives or any(ref[p] == ident for p in POSITIONS[SLOTS[pos]])):
                    raise ValueError(f"Invalid equivalence in {path.name}: {ident}")
                alternatives.append(ident)
            signature = key, side, ref, pos
            if not alternatives or signature in seen:
                raise ValueError(f"Empty or repeated equivalence in {path.name}: {signature}")
            seen.add(signature)
            groups[key].append(Equivalence(side, ref, pos, tuple(alternatives)))
    waist = FILE.with_name("warrior_waist_20261212.json")
    if waist.exists():
        from raid_measured import warrior_weapons
        checks = json.loads(waist.read_bytes())
        for trial in warrior_weapons()[0]:
            name = trial["profile"]
            if not name.startswith("WARRIOR-2-"):
                continue
            belt = checks[name]
            if (belt["n"] != 64000 or belt["seed"] != 121276434 or belt["id"] != 279497):
                raise ValueError(f"Unverified belt comparison for {name}")
            if -1 < belt["lower"] <= belt["delta"] <= belt["upper"] < 1:
                # The old tie tested Deepscar. This independent trial uses Persuader.
                proof = Equivalence(name[-1], _signature(trial, "winner"), 7, ((belt["id"], 0),))
                groups["WARRIOR", 2].insert(0, proof)
    return dict(groups)


def identify(entry, side):
    return (entry.shown(side), entry.suffix or 0) if entry else (0, 0)


def equipped(rows, side):
    from ladders import picks, weapon_lists
    worn = dict(rows)
    worn["main"], worn["off"] = weapon_lists(rows["main"], rows["off"])
    equipped = []
    for slot, pos in POSITIONS.items():
        best, _ = picks(slot, worn[slot], 0)
        equipped.extend((best + [None] * len(pos))[:len(pos)])
    return tuple(identify(e, side) for e in equipped), equipped


class WeaponRows(list):
    """Keep the winning weapon style without changing either style's scores."""


def with_equivalences(slots, result, flt, artisan_limit, groups):
    from ladders import _contexts, visible
    side = flt[0]
    ref, equipped_rows = equipped(result, side)
    for group in groups:
        if group.side != side or group.reference != ref:
            continue
        pos = group.position
        slot = SLOTS[pos]
        partner = next((ref[i][0] for i in POSITIONS[slot] if i != pos), ref[14][0] if slot == "off" else 0)
        scoped = (side, partner) in _contexts(slots[slot], 1)
        pool = visible(slots[slot], flt, partner) if scoped else result[slot]
        peers = []
        for desired in group.alternatives:
            entry = next((e for e in pool if identify(e, side) == desired), None)
            if not entry or not replace(entry, artisan_blocked=False).can_be_best or entry.pvp_utility:
                continue
            others = [e for i, e in enumerate(equipped_rows) if i != pos and e]
            cap = artisan_limit if entry.limit == "ArtisansTier" else 1
            if entry.limit and sum(e.limit == entry.limit for e in others) >= cap:
                continue
            if entry.unique and any(e.shown(side) == desired[0] for e in others):
                continue
            peers.append(desired)
        if peers:
            rows = WeaponRows(replace(e, raid_estimate=False, raid_measured=True, model="raid_equivalence")
                              if identify(e, side) == ref[pos] else e for e in result[slot])
            rows.__dict__.update(getattr(result[slot], "__dict__", {}))
            rows.equivalences = {**getattr(rows, "equivalences", {}), ref[pos]: tuple(peers)}
            result = {**result, slot: rows}
    return result


def project(slots, original, flt, artisan_limit, standalone):
    from ladders import _contexts, visible
    trials = getattr(slots.get("head"), "dps_outfits", ())
    ties = getattr(slots.get("head"), "dps_equivalences", ())
    if (not (trials or ties) or flt[3] != 1 or flt[1] or len(flt) < 5 or flt[4] is not False
            or not POSITIONS.keys() <= original.keys()):
        return original
    table = {t.reference: t for t in trials if t.side == flt[0]}
    side = flt[0]
    start, before = equipped(original, side)
    if any(e and e.random and not e.suffix for e in before):
        return original
    current, result, visited, marks = start, original, set(), set()
    while current in table and current not in visited:
        visited.add(current)
        trial = table[current]
        win = trial.winner
        if win in visited and win != current:
            break
        flags = set(trial.positions) | (marks if current == win else set())
        affected = {SLOTS[i] for i in range(17) if start[i] != win[i] or i in flags or i in trial.provisional}
        if affected & {"main", "off"}:
            affected.update(("main", "off"))
        projected = dict(original)
        for slot in affected:
            pos = POSITIONS[slot]
            rows = original[slot]
            held = win[14][0] if slot == "off" else win[pos[0]][0] if len(pos) == 2 else None
            if held:
                context = _contexts(slots[slot], 1)
                others = visible(slots[slot], flt, held) if (side, held) in context else visible(slots[slot], flt)
                rows = others if slot == "off" else [*visible(slots[slot], flt), *others]
            else:
                others = rows
            chosen = []
            for n, i in enumerate(pos):
                if not win[i][0]:
                    continue
                pool = others if n == 1 else rows
                entry = next((e for e in pool if identify(e, side) == win[i]), None)
                if entry is None:
                    break
                entry = replace(entry, artisan_blocked=False)
                if i in trial.provisional and entry.raid_estimate and entry.alternative_only:
                    # The exact outfit replay supersedes the pending-replay guard only here.
                    entry = replace(entry, alternative_only=False)
                if (not entry.can_be_best or entry.pvp_utility or (entry.random and not win[i][1])
                        or any(identify(e, side) == win[i] for e in chosen)):
                    break
                if i in flags:
                    entry = replace(entry, raid_measured=True, raid_estimate=False, model="raid_comparison")
                elif i in trial.provisional:
                    entry = replace(entry, raid_measured=False, raid_estimate=True, model="raid_estimate")
                if len(pos) == 2:
                    entry = replace(entry, paired_with=held if n else None)
                chosen.append(entry)
            if len(chosen) != sum(bool(win[i][0]) for i in pos):
                break
            chosen_ids = {identify(e, side) for e in chosen}
            remainder = [e for e in others if identify(e, side) not in chosen_ids]
            if len(pos) == 2 and (side, held) in _contexts(slots[slot], 1):
                remainder = [replace(e, paired_with=held) for e in remainder]
            projected[slot] = chosen + remainder
            if slot == "main" and chosen:
                projected[slot] = WeaponRows(projected[slot])
                projected[slot].outfit_two_hand = chosen[0].two_hand
        else:
            actual, worn = equipped(projected, side)
            limits = defaultdict(int)
            unique = set()
            for e in worn:
                if e and e.limit:
                    limits[e.limit] += 1
                if e and e.unique:
                    unique.add(e.shown(side))
            if (actual != win or len(unique) != sum(bool(e and e.unique) for e in worn)
                    or any(n > (artisan_limit if k == "ArtisansTier" else 1) for k, n in limits.items())):
                break
            result, current, marks = projected, win, flags
            if win == trial.reference:
                break
            continue
        break
    if result is not original and standalone is not None:
        _, after = equipped(result, side)
        changed_sets = {e.set_id for i, (a, b) in enumerate(zip(before, after)) if start[i] != current[i]
                        for e in (a, b) if e and e.set_id}
        for slot in POSITIONS:
            if result[slot] is not original[slot] or any(before[i] and before[i].set_id in changed_sets for i in POSITIONS[slot]):
                standalone.pop(slot, None)
    return with_equivalences(slots, result, flt, artisan_limit, ties) if ties else result
