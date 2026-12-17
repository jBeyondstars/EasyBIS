"""Build and check a local Phase 1 preview. Never write into the installed addon's files."""

# ruff: noqa: E402
from collections import defaultdict
import csv
import hashlib
from pathlib import Path
import sys
from zipfile import ZipFile, ZipInfo, ZIP_DEFLATED

sys.path.insert(0, str(Path(__file__).resolve().parent))
import phase1_next as x
from phase1_next_low import RATES
from phase1_next_review import check, goals, verify
import phase1_next_raid as raid
import luaout
import package_release as release
import test_addon

a = x.old
root = x.WORK
read = x.sim.pack.read
version = "1.13.9-preview.1"
base = "1.13.8"


def change(files, name, source, replacement):
    before = files[name].decode("utf-8")
    check(before.count(source) == 1, (name, source))
    files[name] = before.replace(source, replacement).encode("utf-8")


def dungeon(db, files):
    archive, _ = a.read(db)
    known = a.profiles()
    digest = a.digest_file(a.ARCHIVE)
    used = set()
    trace = {}
    for k, data in archive.items():
        for s in "ah":
            name = k + s + ".json"
            e = read(root / "targeted" / name)
            t = read(root / "control" / name)
            for record in [e, t]:
                check(
                    (record["revision"], record["previous"], record["source"], record["key"], record["side"])
                    == (x.REVISION, a.REVISION, digest, k, s),
                    name,
                )
            check(len(t["rows"]) == 18 and all(row["identical"] for row in t["rows"]), name)
            points = read(root / "points" / name)
            check(points["native"] == points["low"] and points["revision"] == x.REVISION, name)
            r = e["record"]
            used.update(a.validate(db, k, known[k], s, r))
            old = data["sides"][s]
            for slot in old["slots"]:
                if slot not in e["updated"]:
                    check(old["slots"][slot] == r["slots"][slot], (k, slot))
            check(old["outfits"] == r["outfits"] and old["jewelry"]["finger"] == r["jewelry"]["finger"], name)
            for seen, limit in [(False, 1), (False, 2), (True, 1)]:
                verify(db, s, a.rankings(db, known[k], r, seen, limit), seen, limit)
            data["sides"][s] = r
            trace[k + s] = dict(
                updated=e["updated"],
                partners=e["partners"],
                controls=len(t["rows"]),
                digest=a.digest_file(root / "targeted" / name),
            )
    catalog = {
        int(line.split("|")[0])
        for line in files["Data/Items.lua"].decode().splitlines()
        if line.split("|")[0].isdigit()
    }
    check(not used - catalog, used - catalog)
    label = f"{a.REVISION} with targeted weapon and trinket comparisons on {x.REVISION}"
    contents, _ = a.render(db, luaout._header, luaout._aoe_lua, archive, used, label)
    files["Data/AoePhase1.lua"] = contents.encode()
    x.sim.route.save(
        root / "preview-provenance.json",
        dict(version=version, source=digest, previous=a.REVISION, revision=x.REVISION, profiles=trace),
    )
    return archive


def signature(gear):
    return ",".join(
        str(p.get("id", 0)) + ("~" + str(p["randomSuffix"]) if p.get("randomSuffix") else "") for p in gear
    )


def raids(db, files):
    replacements = defaultdict(dict)
    expected = {}
    report = []
    for f in sorted((root / "raid-aligned").glob("*.json")):
        data = read(f)
        k = data["name"]
        before = data["rows"][0]["gear"]
        expected[k] = before
        screened = root / "boss" / (k + "-0.json")
        if not screened.exists():
            continue
        import phase1_next_boss as boss

        contenders = boss.confirm(read(screened))
        if not contenders:
            continue
        final = read(root / "confirmation" / (k + "-0.json"))
        check(
            (final["iterations"], final["seed"], final["revision"], final["name"], final["mob"])
            == (8000, 139145, x.REVISION, k, 0),
            k,
        )
        check(final["rates"] == {str(i): p for i, p in RATES.items()}, k)
        check([r["gear"] for r in final["rows"]] == contenders and before == contenders[0], k)
        row = final["rows"][1]
        after = row["gear"]
        check(not raid.gear_problem(after, db, k[-1]), k)
        changed = [i for i in range(17) if before[i] != after[i]]
        check(set(changed) <= {12, 13, 14, 15, 16}, k)
        ok = all(row[model]["gain"] > max(1, 4 * row[model]["se"]) for model in ["native", "low"])

        def display(gear):
            return " + ".join(db.items[gear[i]["id"]]["name"] for i in changed if gear[i])

        report.append(
            [
                k,
                display(before),
                display(after),
                *[round(row[m][v], 3) for m in ["native", "low"] for v in ["gain", "se"]],
                int(ok),
            ]
        )
        if not ok:
            continue
        cls, idx, side = k.split("-")
        expected[k] = after
        prefix = f"O\t{idx}\tpve\t{side}\t{signature(before)} "
        # A later replay starts again from the original ranking in Ladders.lua.
        # Preserve any provisional pieces still worn from the preceding transition.
        provisional = set(changed)
        section = files["Data/Lists.lua"].decode().split(cls + " = [==[", 1)[1].split("]==],", 1)[0]
        for line in section.splitlines():
            if line.startswith(f"O\t{idx}\tpve\t{side}\t"):
                fields = line.split(" ")
                if fields[1] == signature(before) and len(fields) == 4:
                    provisional.update(map(int, fields[3].split(",")))
        positions = ",".join(str(i) for i in sorted(provisional) if after[i])
        replacements[cls][prefix] = f"{prefix}{signature(after)} - {positions}"
    check(len(expected) == 42 and len(report) == 21, "Missing profiles")
    lines = []
    cls = None
    for line in files["Data/Lists.lua"].decode().splitlines():
        if line.endswith(" = [==["):
            cls = line.split()[0]
        if line.startswith("O\t") and line.split(" ")[0] + " " in replacements.get(cls, {}):
            check(line.split(" ")[0].split("\t")[-1] == line.split(" ")[1], f"Competing transition {cls}")
            continue
        if line == "]==],":
            lines.extend(replacements.pop(cls, {}).values())
        lines.append(line)
    check(not replacements, list(replacements))
    files["Data/Lists.lua"] = ("\n".join(lines) + "\n").encode()
    with (root / "raid-final.csv").open("w", encoding="utf-8-sig", newline="") as out:
        writer = csv.writer(out, delimiter=";")
        writer.writerow(
            [
                "Profil",
                "Avant",
                "Test",
                "Gain DPS",
                "Erreur standard",
                "Gain DPS taux bas",
                "Erreur taux bas",
                "Retenu",
            ]
        )
        writer.writerows(report)
    return expected


def text_changes(files):
    change(files, "EasyBIS.toc", "## Version: " + base, "## Version: " + version)
    change(
        files,
        "UI/Browser.lua",
        "-- WoWSims 9546fde2 has no verified proc rate for these four effects.",
        "-- Estimates apply only to the refreshed Phase 1 dungeon campaign.",
    )
    change(
        files,
        "UI/Browser.lua",
        "local unknownAoeProc = { [278217] = true, [278229] = true, [278304] = true, [278461] = true }",
        'local aoeProc = { [278217] = "2.0", [278229] = "2.1", [278304] = "2.8", [278461] = "3.1" }',
    )
    change(
        files,
        "UI/Browser.lua",
        """        local uncertain = unknownAoeProc[data.id] and data.id or (unknownAoeProc[companion] and companion)
        if uncertain then
            GameTooltip:AddLine(L.AOE_UNKNOWN_PROC:format(AoeItemName(uncertain)), 1, 0.82, 0, true)
        end""",
        """        local effect = aoeProc[data.id] and data.id or (aoeProc[companion] and companion)
        if effect and ns.Phase() >= 1 then
            local rate = aoeProc[effect]
            if GetLocale() == "frFR" then rate = rate:gsub("%.", ",") end
            local note = effect == 278461 and L.AOE_PROC_LIMITED or L.AOE_PROC_ESTIMATE
            GameTooltip:AddLine(note:format(AoeItemName(effect), rate), 1, 0.82, 0, true)
        end""",
    )
    change(
        files,
        "Locales.lua",
        '    AOE_UNKNOWN_PROC = "The simulation omits the damage proc on %s because its trigger rate is unknown.",',
        """    AOE_PROC_ESTIMATE = "%s uses an estimated rate of %s PPM. Actual triggers depend on eligible hits.",
    AOE_PROC_LIMITED = "%s uses a provisional rate of %s PPM based on a single player.",""",
    )
    change(
        files,
        "Locales.lua",
        '    AOE_UNKNOWN_PROC = "La simulation exclut les dégâts déclenchés par %s car leur fréquence reste inconnue.",',
        """    AOE_PROC_ESTIMATE = "Pour %s, la simulation utilise un taux estimé de %s PPM. Les déclenchements dépendent des coups ou sorts admissibles.",
    AOE_PROC_LIMITED = "Pour %s, le taux provisoire de %s PPM repose sur les données d’un seul joueur.",""",
    )
    notes = files["Data/Notes.lua"].decode().splitlines()
    for i, line in enumerate(notes):
        if "items = { 278304, 278939 }" in line and "HUNTER1 = true" in line:
            notes[i] = line.replace(
                "The Prism’s trigger rate and the full trinket ranking remain provisional.",
                "The updated model produced no extra Prism damage with this rotation.",
            ).replace(
                "La fréquence du proc et le classement complet des bijoux restent à établir.",
                "Le modèle mis à jour ne produit aucun dégât supplémentaire du Prisme avec cette rotation.",
            )
        if "items = { 278304 }" in line and "MAGE3 = true" in line:
            notes[i] = (
                line.split("enUS = ")[0]
                + """enUS = "The estimated rate is 2.8 PPM on eligible harmful spells. The damage triples against Elves.", frFR = "Le taux estimé est de 2,8 PPM sur les sorts offensifs admissibles. Les dégâts sont triplés contre les elfes." },"""
            )
    notes.insert(
        notes.index("ns.data.notes = {") + 1,
        """    { items = { 278304 }, specs = { MAGE3 = true }, slot = "trinket", list = "aoe", enUS = "In Phase 1, Prism of Duality and Draconic Infused Emblem perform very similarly alongside Weakness Analyzer.", frFR = "En phase 1, Prism of Duality et Draconic Infused Emblem donnent des résultats très proches avec Weakness Analyzer." },""",
    )
    files["Data/Notes.lua"] = ("\n".join(notes) + "\n").encode()


def validate(staged, archive, expected, db):
    test_addon.ADDON = staged
    known = a.profiles()
    mapping = a.rules.dungeon_specializations(db)
    for locale in ("enUS", "frFR"):
        game = test_addon.Game(locale=locale, saved="EasyBISDB={altCount=6}")
        ns = game.ns
        ns.SetPvPRewards(ns, "pve", False)
        ns.SetPhase(ns, 1)
        for k, idx in mapping.items():
            cls = k.split()[0]
            for s in "ah":
                ns.SetSide(ns, s)
                name = f"{cls}-{idx}-{s}"
                table = ns.Ladders.For(cls, idx, "pve")
                gear = [raid.focus.assigned(i, table) for i in range(17)]
                live = [(i.id, i.suffix or 0) if i else (0, 0) for i in gear]
                target = [(i.get("id", 0), i.get("randomSuffix", 0)) for i in expected[name]]
                check(
                    live == target,
                    (name, [(i, v, w) for i, (v, w) in enumerate(zip(live, target, strict=True)) if v != w]),
                )
                rows = ns.Rows.AoeList(cls, idx)
                for slot, block in a.rankings(db, known[k], archive[k]["sides"][s]).items():
                    check(
                        [rows[slot][i][1] for i in range(1, rows[slot].goals + 1)]
                        == goals({slot: block}, slot),
                        (name, slot),
                    )
        ns.SetAlternatives(ns, 0)
        game.lua.execute(
            "C_QuestLog = { IsQuestFlaggedCompleted = function(q) return q == 96411 and unlock end }"
        )
        for s in "ah":
            ns.SetSide(ns, s)
            for seen, unlock in [(False, False), (False, True), (True, False), (True, True)]:
                game.lua.globals().unlock = unlock
                ns.SetOption(ns, "seenOnly", seen)
                for k, idx in mapping.items():
                    cls = k.split()[0]
                    rows = ns.Rows.AoeList(cls, idx)
                    for slot, block in a.rankings(
                        db, known[k], archive[k]["sides"][s], seen, 2 if unlock else 1
                    ).items():
                        check(
                            [rows[slot][i][1] for i in range(1, rows[slot].goals + 1)]
                            == goals({slot: block}, slot),
                            (k, s, slot, seen, unlock),
                        )
                    if not seen and not unlock:
                        table = ns.Ladders.For(cls, idx, "pve")
                        actual = [raid.focus.assigned(i, table) for i in range(17)]
                        check(
                            [p.id if p else 0 for p in actual]
                            == raid.focus.ids(expected[f"{cls}-{idx}-{s}"]),
                            (k, s, "alts off"),
                        )
        game = test_addon.Game(
            locale=locale,
            cls="PALADIN",
            spec=("PALADIN", 3),
            saved="EasyBISCharDB={aoe=true, phase=1} EasyBISDB={altCount=6, listAlts=true}",
        )
        ns = game.ns
        ns.Browser.Open()
        ns.Browser.ShowSlot("main", "aoe")
        window = ns.Browser.window
        index = next(k for k, row in window.rowData.items() if row.id == 278217)
        game.stub.run(window.rows[index], "OnEnter")
        lines = [line[1] for line in game.lua.globals().GameTooltip.lines.values()]
        check(any(("2,0 PPM" if locale == "frFR" else "2.0 PPM") in line for line in lines), lines)
        check("Weakness Analyzer" in ns.Notes.For(278304, "MAGE", 3, "aoe", "trinket"), locale)
        game = test_addon.Game(
            locale=locale,
            cls="ROGUE",
            spec=("ROGUE", 1),
            saved="EasyBISCharDB={aoe=true, phase=1} EasyBISDB={altCount=6, listAlts=true}",
        )
        ns = game.ns
        ns.Browser.Open()
        ns.Browser.ShowSlot("main", "aoe")
        window = ns.Browser.window
        index = next(k for k, row in window.rowData.items() if row.id == 278461)
        game.stub.run(window.rows[index], "OnEnter")
        lines = [line[1] for line in game.lua.globals().GameTooltip.lines.values()]
        check(
            any(("un seul joueur" if locale == "frFR" else "single player") in line for line in lines), lines
        )


def run():
    db = x.sim.fdb.load(x.HERE / "cache/ForeverDB")
    package, files = release.release_files()
    original = x.HERE / "dist" / f"{package}-{base}.zip"
    check(
        hashlib.sha256(original.read_bytes()).hexdigest()
        == "3695d5da70ccb2bf743536c6d559530b593d3e1a7d6ba42bbca8589163cf9eca",
        "Unexpected release ZIP",
    )
    with ZipFile(original) as z:
        check(
            all(z.read(f"{package}/{name}") == value for name, value in files.items()),
            "Installed files changed",
        )
    archive = dungeon(db, files)
    expected = raids(db, files)
    text_changes(files)
    staged = root / "preview" / package
    for name, value in files.items():
        path = staged / name
        path.parent.mkdir(exist_ok=True, parents=True)
        path.write_bytes(value)
    validate(staged, archive, expected, db)
    candidate = root / f"{package}-{version}.zip"
    with ZipFile(candidate, "w", ZIP_DEFLATED) as z:
        for name, value in sorted(files.items()):
            entry = ZipInfo(f"{package}/{name}")
            entry.external_attr = 0o100644 << 16
            z.writestr(entry, value, compress_type=ZIP_DEFLATED)
    release.check_zip(candidate, package, files, version)
    print(candidate, hashlib.sha256(candidate.read_bytes()).hexdigest())


if __name__ == "__main__":
    run()
