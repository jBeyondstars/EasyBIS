"""Stat-based Phase 1 recommendations pending simulation on the recorded raid profiles."""
from collections import defaultdict
from dataclasses import replace
from statistics import median

import simulated


def _family(slot, gear):
    # A dagger, a staff and a held caster item can have very different measured
    # contributions at the same stat weight. Use the same hand and weapon type.
    if slot in ("main", "off", "ranged"):
        return gear["kind"], gear["inv"] == 17
    return slot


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

    def project(rows, contextual=False):
        anchors = defaultdict(list)
        if ranking:
            for entry in rows:
                weight = weights.get(entry.item_id, 0)
                if (entry.phase == 0 and entry.can_be_best and not entry.unscored and not entry.unsourced
                        and entry.score > 0 and weight > 0):
                    gear = db.gear[entry.item_id]
                    speed = gear.get("weapon_hit", (0, 0, 0))[2] if use_speed else 0
                    anchors[_family(slot, gear)].append((weight, entry.score, speed))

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
                distances = [(abs(points - weight) / weight + abs(period - speed) / speed, gain / points)
                             for points, gain, period in known_speeds]
            else:
                distances = [(abs(points - weight), gain / points) for points, gain, _ in family]
            distances.sort()
            if len(distances) < 3:
                others.append(entry)
                continue
            # Include all controls at the boundary, so tied gear budgets don't bias the sample by list order.
            radius = distances[min(6, len(distances) - 1)][0]
            estimate = simulated.rounded(weight * median(ratio for distance, ratio in distances if distance <= radius))
            if estimate > 0:
                updates.append(replace(entry, score=estimate, estimated=False, alternative_only=False, raid_estimate=True))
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
