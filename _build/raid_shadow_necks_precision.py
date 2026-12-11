"""Simultaneous strict one-DPS equivalence and dominance for the final Shadow Priest necks."""

from concurrent.futures import ThreadPoolExecutor
from copy import deepcopy
from functools import lru_cache
import json
from itertools import combinations
from math import comb, sqrt
from statistics import NormalDist

import numpy as np
import raid_shadow_necks as study

m = study.m
WORK = study.WORK
OUT = WORK / "neck-proof.json"
RELEASE_EXTRA_LOOKS = 2
# The first three looks come from the parent screen. Later blocks are fresh and have disjoint seeds.
BLOCKS = [
    (15_000, 1_000_000_000, 12),
    (20_000, 1_010_000_000, 48),
    (25_000, 1_040_000_000, 100),
]


def sample_file(engine, sha):
    return WORK / (m.tier.digest((engine, sha)) + ".json.gz")


def observations(native_db, db):
    items = {i["id"]: i for i in native_db["items"]}
    stats = {
        str(i): items[i]["scalingOptions"]["0"]["stats"]
        for i in (18404, 22403, 18403, 18406, 19426, 18691, 23125)
    }
    if stats["18404"] != {"1": 7, "2": 8, "17": 10, "18": 14, "33": 10}:
        raise ValueError("Onyxia's neck rating no longer matches the Forever tooltip")
    if stats["22403"] != {"2": 7, "3": 8, "4": 9, "5": 9, "17": 10}:
        raise ValueError(
            "Nacreous Shell Necklace no longer matches its Forever tooltip"
        )
    for item in study.REWARDS:
        if {int(s[1]) for s in db.items[item]["sources"] if s[0] == "q"} != {
            7491,
            7496,
        }:
            raise ValueError(
                "Unexpected alternative to the Onyxia's head quest rewards"
            )
    return dict(
        nativeStats=stats,
        universallyAppliedRatings={
            "17": "Hit Rating, 10 per 1% spell/melee hit",
            "18": "Crit Rating, 14 per 1% spell/melee crit",
        },
        quests={
            "7491": "Horde: For All To See",
            "7496": "Alliance: Celebrating Good Times",
        },
        mutuallyExclusiveRewards=sorted(study.REWARDS),
        rotationRequired={
            "18807": "Mind Flay 6",
            "10947": "Mind Blast 9",
            "10894": "Shadow Word: Pain 8",
        },
        sources=[
            "https://www.wowhead.com/forever/item=18404/onyxia-tooth-pendant",
            "https://www.wowhead.com/forever/item=22403/nacreous-shell-necklace",
            "https://www.wowhead.com/forever/quest=7491/for-all-to-see",
            "https://www.wowhead.com/forever/quest=7496/celebrating-good-times",
            "https://github.com/wowsims/forever/blob/9546fde2d6df096cffea0d916c8b8ee0200f15bc/sim/core/rating_conversions_test.go#L11-L29",
        ],
        limitations=[
            "Combat is stationary, with no fear, silence, or creature-type bonus. The respective effects on 6723, 273457, 281598 and 278504 do not add neutral boss damage. 18205 does not reach four-piece Eskhandar.",
            "Spell 1298517 on the shared Book of the Dead has no quantified passive effect. Its summon is implemented in the pinned engine.",
            "All 18 random native necklaces share one suffix pool without Shadow Wrath. Prismatic Pendant 12048 has the highest budget (16); its 18 offensive, intellect, spirit or mana rolls were screened. Lower-budget necklaces with the same roll are dominated.",
            "All non-neck items, enchants and suffixes are fixed. Any co-BiS group applies to this exact gear set. The separate joint neck/ring controls handle the mutually exclusive quest reward.",
        ],
    )


def report():
    parent = m.tier.read_parent()
    supp = m.batch.read(m.EXPORT)
    original = m.batch.read(m.WORK / "plan.json.gz")
    native_db = m.batch.read(m.focus.update.ENGINE / "db.json")
    natives = {x["id"]: x for x in native_db["items"]}
    db = m.focus.fdb.load(m.batch.BUILD / "cache/ForeverDB")
    fingerprint = m.batch.digest(m.CURRENT)
    engine = dict(parent, engine=str(m.CURRENT))
    summary = dict(
        revision=parent["revision"],
        nativeRevision=m.CURRENT_REVISION,
        engine=fingerprint,
        alpha=0.05,
        margin=1,
        sourcePlan=original["signature"],
        outfits=[],
        equivalences=[],
        profiles={},
        itemAudit=observations(native_db, db),
        parentOutfitsDigest=m.tier.digest(supp["outfits"]),
        additionalBlocksPlanned=BLOCKS,
        releaseMaximumAdditionalLooks=RELEASE_EXTRA_LOOKS,
        familywiseLooksBudgeted=len(study.STAGES) + len(BLOCKS),
        baseLooks=study.STAGES,
        scope="Single stationary neutral and dry level 63 boss, 180 seconds; current fixed Shadow outfits, a single changed necklace, phase 1 with PvP rewards disabled.",
    )
    for name in study.NAMES:
        base = study.gear_for(original, supp, name)
        source = m.batch.read(WORK / (name + ".json"))
        if source["reference"] != base:
            raise ValueError("Final Shadow reference mismatch")
        options, missing, shadow = study.menu(db, natives, native_db, name)
        if missing:
            raise ValueError("An eligible item has no native record")
        primary = "18404~0"
        if source["best"] != primary:
            raise ValueError("Screening leader changed")
        queries = {
            k: {study.STAGES[int(i)][1]: sha for i, sha in v.items()}
            for k, v in source["requests"].items()
        }
        if len(queries) != source["nTrials"] or len(options) != len(queries):
            raise ValueError("Incomplete screening scope")
        z = NormalDist().inv_cdf(
            1 - 0.05 / (2 * (len(study.STAGES) + len(BLOCKS)) * comb(len(options), 2))
        )

        @lru_cache(maxsize=240)
        def values(sha):
            result = m.batch.read(sample_file(fingerprint, sha))
            if (
                result["requestSha256"] != sha
                or len(result["samples"]) != result["iterations"]
            ):
                raise ValueError("Invalid paired observation")
            if any(result["actions"].get(str(k), 0) <= 0 for k in study.SIGNATURES):
                raise ValueError("A required Shadow damage spell is inactive")
            return np.asarray(result["samples"])

        def pair(a, b):
            n = 0
            d1 = 0.0
            d2 = 0.0
            prev = 0
            for seed in sorted(queries[a].keys() & queries[b].keys()):
                first, second = values(queries[a][seed]), values(queries[b][seed])
                if len(first) != len(second) or seed < prev:
                    raise ValueError("Overlapping or incomparable combat block")
                diff = second - first
                d1 += float(diff.sum())
                d2 += float(np.sum(diff * diff))
                n += len(first)
                prev = seed + len(first)
            mean = d1 / n
            se = sqrt(max(0.0, d2 - d1 * d1 / n) / (n - 1) / n)
            return dict(delta=mean, lower=mean - z * se, upper=mean + z * se, n=n)

        def inside(row):
            return -1 < row["lower"] <= row["upper"] < 1

        def state():
            against = {k: pair(primary, k) for k in queries if k != primary}
            possible = sorted(
                [primary] + [k for k, v in against.items() if v["upper"] > -1]
            )
            between = {a + "/" + b: pair(a, b) for a, b in combinations(possible, 2)}
            confirmed = [k for k in possible if k != primary and inside(against[k])]
            if any(
                not inside(pair(a, b))
                for a, b in combinations([primary, *confirmed], 2)
            ):
                raise ValueError(
                    "Conflict: potential members are not mutually equivalent"
                )
            guards = {
                k: {a: pair(a, k) for a in (primary, *confirmed)}
                for k in against
                if k not in confirmed
            }
            pending = {
                k
                for k in possible
                if k != primary
                and not inside(against[k])
                and against[k]["lower"] <= 1
                and against[k]["upper"] >= -1
            }
            for k, group in guards.items():
                if any(v["upper"] >= 0 for v in group.values()):
                    pending.add(k)
            if pending:
                pending.update(possible)
            return against, between, confirmed, guards, pending

        def checkpoint(job):
            k, n, seed = job
            ident, suffix = map(int, k.split("~"))
            trial = deepcopy(base)
            trial[1]["id"] = ident
            if suffix:
                trial[1]["randomSuffix"] = suffix
            req = m.focus.make_request(parent, name, trial, ("generic", 0), n, seed)
            sha = m.tier.digest(req)
            path = sample_file(fingerprint, sha)
            if not path.exists():
                m.batch.save(path, m.tier.simulate(req, engine, name, WORK))
            return k, seed, sha

        for n, start, count in BLOCKS[:RELEASE_EXTRA_LOOKS]:
            against, between, members, guards, pending = state()
            if not pending:
                break
            print(name, "refine", count * n, sorted(pending), flush=True)
            jobs = [
                (k, n, start + i * (n + 3))
                for i in range(count)
                for k in sorted(pending)
            ]
            with ThreadPoolExecutor(max_workers=12) as pool:
                for k, seed, sha in pool.map(checkpoint, jobs):
                    queries[k][seed] = sha
        against, between, members, guards, pending = state()
        # A third piece can be strictly dominated but too near the 1 DPS boundary to classify.
        official = all(v["upper"] < 0 for v in against.values())
        if not official or any(
            v["upper"] >= 0 for g in guards.values() for v in g.values()
        ):
            raise ValueError("An outside candidate can still defeat the displayed neck")
        ids = m.focus.ids(base)
        suffixes = [p.get("randomSuffix", 0) for p in base]
        eqrow = dict(
            profile=name,
            reference=ids,
            referenceSuffixes=suffixes,
            position=1,
            primary=18404,
            primarySuffix=0,
            alternatives=[
                dict(id=int(k.split("~")[0]), suffix=int(k.split("~")[1]), **against[k])
                for k in members
            ],
        )
        if members:
            summary["equivalences"].append(eqrow)
        summary["outfits"].append(
            dict(
                profile=name,
                reference=ids,
                referenceSuffixes=suffixes,
                winner=ids,
                winnerSuffixes=suffixes,
                positions=[1],
                provisional=[],
            )
        )
        summary["profiles"][name] = dict(
            reference=base,
            primary=18404,
            screened=len(queries),
            actualIterationSeeds=sorted(
                {seed for blocks in queries.values() for seed in blocks}
            ),
            actualLookCount=sum(
                any(seed in blocks for blocks in queries.values())
                for _, seed in study.STAGES
            )
            + sum(
                any(start in blocks for blocks in queries.values())
                for _, start, _ in BLOCKS
            ),
            requests=queries,
            critical=z,
            against=against,
            guards=guards,
            pairwise=between,
            unresolvedMargin=sorted(k for k in pending if k not in [primary, *members]),
            suffixesAbsentFromAllNecks=shadow,
            shadowSpellDamage=source["actions"],
        )
        print(
            name,
            "confirmed",
            members,
            "tbd",
            summary["profiles"][name]["unresolvedMargin"],
            flush=True,
        )
        m.batch.save(WORK / "precise-progress.json", summary)
        values.cache_clear()
    # Reload JSON first so integer iteration keys have their portable string representation.
    summary = json.loads(m.batch.encode(summary))
    summary["plan"] = m.tier.digest(summary)
    m.batch.save(OUT, summary)


if __name__ == "__main__":
    report()
