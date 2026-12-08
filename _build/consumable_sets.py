"""Choose compatible lasting personal buffs from the full, phase-eligible catalogue.

An exclusive group limits which items can coexist. For an effect shared across several
elixirs and scrolls, only the largest contribution counts. Try the compatible choices
together so a hybrid elixir can displace two single-stat items. At equal benefit prefer
the smaller shopping list. Potions and other on-demand effects stay in their categories.
"""
from __future__ import annotations

from dataclasses import dataclass
from functools import lru_cache
from typing import NamedTuple

import consumable_lists as lists
import consumable_stacking as stacking
import consumables
import phases


@dataclass(frozen=True)
class Choice:
    item: int
    groups: frozenset
    shared: tuple          # (stat, weighted points) subject to the strongest-only rule
    points: int            # additive points, in millionths to make ties deterministic
    utility: int = 0       # confirmed independent benefit without a numeric weight
    standalone: int = 0    # tie-break: useful stats if a buff wears off


def choose(choices: list[Choice]) -> tuple:
    # Items in the same bucket already exclude one another. Once the last bucket using
    # a group or shared stat is past, that detail can be dropped from the search state.
    by_group = {}
    for choice in choices:
        key = min(choice.groups) if choice.groups else choice.item
        by_group.setdefault(key, []).append(choice)
    buckets = list(by_group.values())
    later_groups, later_stats = set(), set()
    needed = {}
    for index in reversed(range(len(buckets))):
        needed[index] = (later_groups.copy(), later_stats.copy())
        for choice in buckets[index]:
            later_groups.update(choice.groups)
            later_stats.update(stat for stat, _ in choice.shared)

    @lru_cache(maxsize=None)
    def best(index, used, maxima):
        if index == len(buckets):
            return (0, 0, 0, 0), ()
        keep_groups, keep_stats = needed[index]
        previous = dict(maxima)
        next_maxima = tuple(pair for pair in maxima if pair[0] in keep_stats)
        value, picks = best(index + 1, used & keep_groups, next_maxima)
        for choice in buckets[index]:
            if used & choice.groups:
                continue
            gain = choice.points
            updated = previous.copy()
            for stat, points in choice.shared:
                extra = max(0, points - previous.get(stat, 0))
                gain += extra
                updated[stat] = previous.get(stat, 0) + extra
            if gain == 0 and not choice.utility:
                continue
            remain = tuple(sorted((stat, p) for stat, p in updated.items() if stat in keep_stats))
            tail, other = best(index + 1, (used | choice.groups) & keep_groups, remain)
            score = (gain + tail[0], choice.utility + tail[1], tail[2] - 1, choice.standalone + tail[3])
            ids = (choice.item, *other)
            if score > value or (score == value and ids < picks):
                value, picks = score, ids
        return value, picks

    return best(0, frozenset(), ())[1]


def _choices(records, cls, role, weights, mode, raid_buffs):
    choices = []
    # These level-60 buffs exceed the captured elixir/scroll bonuses for the same stat.
    # A flask, meal, alcohol, familiar or Blasted Lands buff remains additive.
    buffed = {"5", "6", "7"} if raid_buffs else {"MAGE": {"5"}, "PRIEST": {"6", "7"}}.get(cls, set())
    for item, record in records.items():
        if not lists._usable(record, mode, cls):
            continue
        groups = stacking.groups(item, record)
        if groups is None:
            continue
        shared = stacking.shared_stats(item, record)
        parts = {k: round(v * 1_000_000) for k, v in lists.score_parts(record, weights, role).items() if v}
        standalone = sum(parts.values())
        for stat in shared & buffed:
            parts.pop(stat, None)
        # A proc on receiving a melee hit benefits a tank; Chili procs on outgoing melee hits.
        # Titans is a defensive fallback for a DPS profile with no weighted flask at all.
        # WoWSims' single-target Rogue presets use Instant VI main / Deadly IV off.
        # PvP poisons depend on the target; short dungeon packs can use double Instant.
        utility = int((item in (8928, 8985) and cls == "ROGUE" and mode == "pve")
                      or (item == 9088 and role == "Tank") or (item == 12217 and role in lists.MELEE)
                      or (item == 13510 and role != "Healer"))
        if parts or utility:
            choices.append(Choice(item, groups, tuple((s, p) for s, p in parts.items() if s in shared),
                                  sum(p for s, p in parts.items() if s not in shared), utility, standalone))
    return choices


def _weapon_alternatives(item, available, records):
    record = records[item]
    edge = lists._edge(record)
    if edge:
        opposite = "blunt" if edge == "sharp" else "sharp"
        for choice in available:
            other = records[choice.item]
            if (lists._edge(other) == opposite and other.get("extras") == record.get("extras")
                    and other.get("stats") == record.get("stats")):
                return (item, choice.item) if edge == "sharp" else (choice.item, item)
    return (item,)


class BlastedLandsChoice(NamedTuple):
    profile: int
    alternative: int


class DefensiveBuff(NamedTuple):
    item: int


def _hunter_defenses(picked, records, item_phases, phase, raid_buffs):
    """Append compatible survival buffs after the hunter's damage and mana choices."""
    used = set()
    stamina = str(consumables.STAMINA)
    defensive_stats = {stamina, consumables.ARMOR, consumables.MAX_HEALTH}
    covered = {stamina: float("inf")} if raid_buffs else {}
    supplements = []
    for item in (*picked, 250329, 21151, 13453):
        record = records.get(item)
        if not record or item_phases[item] > phase or not lists._usable(record, "pve", "HUNTER"):
            continue
        groups = stacking.groups(item, record)
        if groups is None:
            continue
        shared = stacking.shared_stats(item, record)
        amounts = {**record.get("stats", {}), **record.get("extras", {})}
        defensive = {stat: amounts[stat] for stat in defensive_stats & amounts.keys()}
        if item not in picked:
            adds_defense = any(amount > (covered.get(stat, 0) if stat in shared else 0)
                               for stat, amount in defensive.items())
            if groups & used or not adds_defense:
                continue
            supplements.append(DefensiveBuff(item))
        used.update(groups)
        for stat in shared & defensive.keys():
            covered[stat] = max(covered.get(stat, 0), defensive[stat])
    return tuple(supplements)


def _holy_priest_options(available, records, mode):
    """Two independent decisions: weapon oil and the single Blasted Lands buff."""
    eligible = {c.item for c in available}
    options = {}
    oils = lists.healing_oils(sorted(eligible), records)
    if oils:
        options.update(dict.fromkeys(oils, oils))
    rewards = BlastedLandsChoice(*lists.holy_priest_rewards(mode))
    if set(rewards) <= eligible:
        options.update(dict.fromkeys(rewards, rewards))
    return options


def build(db, raid_buffs=False) -> dict:
    """{class: [(spec, mode, first phase, [(primary id, optional alternative id), ...])]}."""
    _, records, item_phases = lists._kept_readings(db)
    output = {}
    for cls, definition in db.classes.items():
        rows = output[cls] = []
        for spec, spec_def in definition["specs"].items():
            for mode in lists.MODES:
                weights = lists.consumable_weights(cls, spec_def, mode)
                hunter_defenses = (mode == "pve" and cls == "HUNTER"
                                   and spec_def["slug"] in ("beast-mastery", "survival-ranged"))
                if hunter_defenses:
                    weights = {key: value for key, value in weights.items()
                               if key not in (consumables.STAMINA, consumables.ARMOR)}
                choices = _choices(records, cls, spec_def["role"], weights, mode, raid_buffs)
                preferred = lists.preferred_weapon(cls, spec_def["slug"], mode)
                has_preference = preferred in records and lists._usable(records[preferred], mode, cls)
                previous = ()
                for phase in phases.PHASES:
                    available = [c for c in choices if item_phases[c.item] <= phase]
                    if has_preference and item_phases[preferred] <= phase:
                        picked = (*choose([c for c in available if "weapon" not in c.groups]), preferred)
                    else:
                        picked = choose(available)
                    ordered = sorted(picked, key=lambda item: (lists.CATEGORIES.index(records[item]["category"]), item))
                    options = (_holy_priest_options(available, records, mode)
                               if (cls, spec_def["slug"]) == ("PRIEST", "holy") else {})
                    slots = tuple(options.get(item) or _weapon_alternatives(item, available, records) for item in ordered)
                    if hunter_defenses:
                        slots += _hunter_defenses(picked, records, item_phases, phase, raid_buffs)
                    if slots != previous:
                        rows.append((spec, mode, phase, slots))
                        previous = slots
    return output
