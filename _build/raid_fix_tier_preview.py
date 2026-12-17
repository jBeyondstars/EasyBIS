"""Build the static healer T1 preview and compare real Lua picks to the full-pool solver."""

from unittest.mock import patch

import raid_fix_healers as heal
from raid_fix_stats import WORK
import audited_gear as ag
import ladders
import luaout
import test_addon

PREVIEW = WORK / "tier" / "Lists.lua"


def preview(db, ids):
    # Rebuild just the healer armor through the usual retention and serialization paths.
    tiers = {k: heal.STATIC for k in heal.SETS.values()}
    tables = {}
    targets = set()
    with patch.dict(ag.SET_OF, ids), patch.dict(ag.BONUSES, tiers):
        for cls in heal.SETS:
            tables[cls] = {}
            for spec, info in db.classes[cls]["specs"].items():
                modes = {m: {s: [] for s, _ in ladders.SLOTS} for m in ladders.MODES}
                tables[cls][spec] = modes
                if info["role"] != "Healer":
                    continue
                targets.add((cls, str(spec)))
                for slot in ag.ARMOR:
                    modes["pve"][slot] = ladders.kept_ladder(
                        slot, ladders.full_ladder(db, cls, spec, "pve", slot)
                    )
        source = luaout.lists_file(db, tables)
    raw = (WORK / "Lists.lua").read_text(encoding="utf-8")
    for cls, spec in sorted(targets):
        start = cls + " = [==[\n"
        first, rest = raw.split(start)
        block, last = rest.split("]==],", 1)
        updates = source.split(start)[1].split("]==],")[0].splitlines()
        for row in updates:
            kind, n, mode, key, *_ = row.split("\t")
            if n != spec or mode != "pve":
                continue
            if kind == "G" and int(key) == heal.SETS[cls]:
                if row in block:
                    continue
                block = block.rstrip("\n") + "\n" + row + "\n"
            if kind == "L" and key in ag.ARMOR:
                prefix = "\t".join((kind, n, mode, key, ""))
                (old,) = (x for x in block.splitlines() if x.startswith(prefix))
                delta = set(old.split("\t")[-1].split()) ^ set(
                    row.split("\t")[-1].split()
                )
                if any(ids.get(int(e.split(":")[0])) != heal.SETS[cls] for e in delta):
                    raise ValueError((cls, spec, key, delta))
                block = block.replace(old, row)
        raw = first + start + block + "]==]," + last
    PREVIEW.parent.mkdir(parents=True, exist_ok=True)
    PREVIEW.write_text(raw, encoding="utf-8")


def verify(db, ids):
    total = 0
    for locale in ("frFR", "enUS"):
        paths = [
            PREVIEW
            if p.name == "Lists.lua" and p.parent.name == "Data"
            else WORK / p.name
            if p.name == "Items.lua" and p.parent.name == "Data"
            else p
            for p in test_addon.toc_files()
        ]
        with patch.object(test_addon, "toc_files", return_value=paths):
            game = test_addon.Game(locale=locale, saved="EasyBISDB={altCount=6}")
        game.lua.execute(
            "C_QuestLog={IsQuestFlaggedCompleted=function(q) return q==96411 and unlock end}"
        )
        ns = game.ns
        ns.SetPvPRewards(ns, "pve", False)
        for cls, spec, side, outfits in heal.profiles(db):
            ns.SetSide(ns, side)
            for phase, seen in [(1, False), (1, True), (0, False)]:
                ns.SetPhase(ns, phase)
                ns.SetOption(ns, "seenOnly", seen)
                choices = (
                    outfits
                    if phase and not seen
                    else heal.solve(db, ids, cls, spec, side, seen=seen, phase=phase)
                )
                for limit in (1, 2):
                    game.lua.globals().unlock = limit == 2
                    table = ns.Ladders.For(cls, spec, "pve")
                    best = heal.best(choices, limit)
                    actual = tuple(table[s].best[1].id for s in ag.ARMOR)
                    if actual != best.items or ns.Ladders.ArtisanLimit() != limit:
                        raise ValueError(
                            (locale, cls, spec, side, phase, seen, limit, actual, best)
                        )
                    if phase and not seen:
                        single = heal.best(choices, limit, 0)
                        for s, i, j in zip(
                            ag.ARMOR, best.items, single.items, strict=True
                        ):
                            if i != j and (
                                not table[s].standalone or table[s].standalone.id != j
                            ):
                                raise ValueError((cls, spec, s, i, j))
                    total += 1
    print(total, "Lua outfits match the independent solver")


if __name__ == "__main__":
    db = heal.database()
    ids = heal.members(db)
    preview(db, ids)
    verify(db, ids)
