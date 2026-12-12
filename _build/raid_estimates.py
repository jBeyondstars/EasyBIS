"""Stat-based Phase 1 recommendations pending simulation on the recorded raid profiles."""
from collections import defaultdict
from dataclasses import replace
from statistics import median

import raid_dps_outfits
import simulated
import specs


# Newly catalogued challengers that would bypass an entire measured outfit
# (including unrelated slots). Keep visible as alternatives pending a replay.
# A direct measurement supersedes this guard before the projection step.
PENDING_REPLAY = {
    ("WARRIOR", 1, "wrist"): {278322},  # Bearclaw Bracers
    ("ROGUE", 2, "off"): {280207, 278447},  # Amalgamation Splitter, Sacred Glade Talwar
    ("PRIEST", 3, "legs"): {279495},  # Leggings of Overwhelming Power
    ("WARLOCK", 2, "legs"): {279495},
}


def _family(slot, gear):
    # A dagger, a staff and a held caster item can have very different measured
    # contributions at the same stat weight. Use the same hand and weapon type.
    if slot in ("main", "off", "ranged"):
        return gear["kind"], gear["inv"] == 17
    return slot


def _weapon_score(weight, controls):
    # A weapon's gain over an empty hand includes a base contribution. Scaling
    # that intercept with the stat budget greatly overvalues expensive weapons.
    slopes = [(y2 - y1) / (x2 - x1) for i, (x1, y1) in enumerate(controls)
              for x2, y2 in controls[i + 1:] if x2 != x1]
    slope = max(0, median(slopes)) if slopes else 0
    return median(y + slope * (weight - x) for x, y in controls)


def apply(db, cls, spec, slot, entries, weights, ranking):
    raid_items = set(getattr(db, "raid_launch_items", ())).union(getattr(db, "raid_tier_rewards", ()))
    candidates = {e.item_id for e in entries if e.phase == 1 and e.item_id in raid_items
                  and weights.get(e.item_id, 0) > 0 and not (e.random or e.placed or e.level or e.recommended)}
    if not candidates:
        return
    # The Assassination raid rotation needs two daggers for Mutilate.
    if (cls, spec) == ("ROGUE", 1) and slot in ("main", "off"):
        candidates = {i for i in candidates if db.gear[i]["kind"] == "2.15"}
    # Feral forms and caster weapons are stat sticks. Weapon speed distinguishes
    # physical weapon controls when the client has recorded it for enough of them.
    use_speed = (slot in ("main", "off") and cls != "DRUID"
                 and db.classes[cls]["specs"][spec]["role"] == "Melee DPS")
    # Changing the initial weapon can invalidate an entire chain of exact
    # 17-slot trials. Keep their calibration until those profiles are replayed.
    recalibrate = (cls, spec) not in raid_dps_outfits.catalog(legacy=True)
    profile = db.classes[cls]["specs"][spec]["weights"]["raid"]

    def project(rows, contextual=False):
        anchors = defaultdict(list)
        rings = []
        if ranking:
            for entry in rows:
                weight = weights.get(entry.item_id, 0)
                if (entry.phase == 0 and entry.can_be_best and not entry.unscored and not entry.unsourced
                        and entry.score > 0 and weight > 0):
                    gear = db.gear[entry.item_id]
                    speed = gear.get("weapon_hit", (0, 0, 0))[2] if use_speed else 0
                    anchors[_family(slot, gear)].append((weight, entry.score, speed))
                    if (recalibrate and slot == "finger" and profile.get(specs.SPELL_POWER, 0) > 0
                            and gear["stats"].get(specs.SPELL_POWER, 0) > 0 and not entry.random
                            and not db.extra.get(entry.item_id) and not db.effects.get(entry.item_id)):
                        rings.append((gear["stats"], entry.score))

        updates = []
        others = []
        for entry in rows:
            item = entry.item_id
            if item not in candidates or entry.placed or entry.level or entry.pvp_utility:
                others.append(entry)
                continue
            if not ranking:
                # Tanks, healers and stat-ranked slots already use their own EP scale.
                updates.append(replace(entry, raid_estimate=True))
                continue
            if ((contextual and entry.model != "unmeasured")
                    or (not contextual and item in ranking.scores)):
                # Published measurements and explicit incomplete/excluded simulations keep their status.
                others.append(entry)
                continue
            weight = weights[item]
            gear = db.gear[item]
            family = anchors[_family(slot, gear)]
            # Fit only to this slot/profile and, for contextual rows, its faction and companion.
            # Nearby gear limits extrapolation across different budgets. The median resists an isolated proc.
            speed = gear.get("weapon_hit", (0, 0, 0))[2] if use_speed else 0
            known_speeds = [anchor for anchor in family if anchor[2]] if speed else []
            if len(known_speeds) >= 7:
                distances = [(abs(points - weight) / weight + abs(period - speed) / speed, points, gain)
                             for points, gain, period in known_speeds]
            else:
                distances = [(abs(points - weight), points, gain) for points, gain, _ in family]
            distances.sort()
            if len(distances) < 3:
                others.append(entry)
                continue
            # Include all controls at the boundary, so tied gear budgets don't bias the sample by list order.
            radius = distances[min(6, len(distances) - 1)][0]
            controls = [(x, y) for distance, x, y in distances if distance <= radius]
            if recalibrate and slot in ("main", "off") and gear["kind"].startswith("2."):
                estimate = simulated.rounded(_weapon_score(weight, controls))
            else:
                estimate = simulated.rounded(weight * median(y / x for x, y in controls))
            # More spell power with no loss of any weighted stat is an upgrade
            # even at the hit cap. Keep it an estimate, one rank step at minimum.
            for stats, score in rings:
                if (gear["stats"].get(specs.SPELL_POWER, 0) > stats[specs.SPELL_POWER]
                        and all(gear["stats"].get(k, 0) >= stats.get(k, 0) for k, v in profile.items() if v > 0)):
                    estimate = max(estimate, score + simulated.STEP)
            if estimate > 0:
                pending = not recalibrate and item in PENDING_REPLAY.get((cls, spec, slot), ())
                updates.append(replace(entry, score=estimate, estimated=False, alternative_only=pending,
                                       raid_estimate=True))
            else:
                others.append(entry)

        # Preserve the order of the measured rows, including explicitly placed recommendations.
        # A measured item precedes an estimate at the same encoded score.
        updates.sort(key=lambda e: -e.stored)
        rows.clear()
        index = 0
        for entry in others:
            while index < len(updates) and updates[index].stored > entry.stored:
                rows.append(updates[index])
                index += 1
            rows.append(entry)
        rows.extend(updates[index:])

    project(entries)
    for rows in getattr(entries, "contexts", {}).values():
        project(rows, contextual=True)
