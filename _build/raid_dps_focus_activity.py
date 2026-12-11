"""Verify that the character, pet and rotation actually deal their intended damage on each outfit."""
from collections import Counter, defaultdict

import raid_dps_focus as focus


# Spell names group all ranks and both hand/tick tags. Count damaging events for procs and DoTs.
FAMILIES = {
    "DRUID-1": (("Starfire", "Wrath"), ("Moonfire", "Insect Swarm")),
    "DRUID-4": (("Shred",), ("Rip", "Ferocious Bite")),
    "HUNTER-1": (("Aimed Shot", "Arcane Shot"), ("Serpent Sting",)),
    "HUNTER-2": (("Aimed Shot", "Sniper Shot"), ("Arcane Shot", "Serpent Sting")),
    "HUNTER-4": (("Multi-Shot", "Arcane Shot"), ("Serpent Sting",)),
    "MAGE-1": (("Arcane Missiles", "Arcane Wrath"), ("Arcane Blast",)),
    "MAGE-2": (("Fireball", "Scorch"), ("Pyroblast", "Ignite")),
    "MAGE-3": (("Frostbolt",), ("Ice Lance", "Cone of Cold")),
    "PALADIN-3": (("Seal of Command", "Judgement of Command"), ("Holy Strike",)),
    "PALADIN-4": (("Holy Shock",), ("Judgement of Righteousness", "Seal of Righteousness")),
    "PRIEST-3": (("Mind Flay",), ("Mind Blast", "Shadow Word: Pain")),
    "ROGUE-1": (("Mutilate",), ("Eviscerate", "Envenom", "Rupture")),
    "ROGUE-2": (("Sinister Strike",), ("Eviscerate", "Rupture", "Shank")),
    "ROGUE-3": (("Hemorrhage",), ("Death Mark", "Rupture", "Eviscerate")),
    "SHAMAN-1": (("Lightning Bolt",), ("Chain Lightning", "Flame Shock")),
    "SHAMAN-2": (("Stormstrike",), ("Earth Shock", "Lightning Bolt")),
    "WARLOCK-1": (("Wrack",), ("Bane of Agony", "Siphon Life")),
    "WARLOCK-2": (("Searing Pain", "Shadow Bolt"), ("Soul Fire", "Bane of Doom", "Bane of Agony")),
    "WARLOCK-3": (("Incinerate",), ("Shadowburn", "Bane of Doom", "Soul Fire")),
    "WARRIOR-1": (("Mortal Strike",),),
    "WARRIOR-2": (("Bloodthirst",),),
}


def scan(unit, profile, names, n):
    family = profile.rsplit("-", 1)[0]
    damage, activations, white = Counter(), Counter(), 0
    for action in unit["actions"]:
        identity = action["id"]
        effect = names.get(identity.get("spellId"), "")
        dealt = sum(t.get("damage", 0) for t in action["targets"])
        damage[effect] += dealt
        # A spell may show a cast on the parent and damage on its main-hand, off-hand or DoT child.
        activations[effect] += sum(max(t.get("casts", 0), t.get("hits", 0) + t.get("crits", 0),
                                       t.get("ticks", 0)) for t in action["targets"])
        if identity.get("otherId") in ("OtherActionAttack", "OtherActionShoot"):
            white += dealt
    total = sum(damage.values())
    if not total:
        raise ValueError(f"{profile}: player dealt no damage")
    values, issues = {}, []
    for spells in FAMILIES[family]:
        ratio = sum(damage[s] for s in spells) / total
        count = sum(activations[s] for s in spells) / n
        label = " / ".join(spells)
        values[label] = [count, ratio * 100]
        if count < 1 or ratio < .005:
            issues.append(label)
    if family in ("HUNTER-1", "WARLOCK-2"):
        pets = [p for p in unit.get("pets", ()) if p["name"] not in ("Summoned Skeleton", "Battle Chicken")
                and (family != "WARLOCK-2" or p["name"] in ("Imp", "Felhunter", "Succubus", "Voidwalker", "Felguard"))
                and (family != "HUNTER-1" or not p["name"].startswith("Hawk "))]
        pet_dps = sum(p.get("dps", {}).get("avg", 0) for p in pets)
        values["permanentPetDps"] = pet_dps
        if pet_dps <= 0:
            issues.append("permanent pet")
    return {"whitePercent": 100 * white/total, "families":values, "failed":issues}


def scan_folder(work, names):
    plan = focus.batch.read(work / "plan.json.gz")
    cases, profiles = {}, defaultdict(list)
    for key, case in plan["cases"].items():
        path = work / "results" / (key + ".json.gz")
        proof = focus.batch.read(path)
        if proof["plan"] != plan["signature"] or proof["state"] != "measured":
            raise ValueError(f"Unverified activity result {key}")
        unit = proof["native"]["raidMetrics"]["parties"][0]["players"][0]
        record = scan(unit, case["profile"], names, plan["iterations"])
        cases[key] = record
        profiles[case["profile"]].append(record)
    summary = {}
    for profile, group in profiles.items():
        keys = group[0]["families"]
        ranges = {}
        for key in keys:
            values = [row["families"][key] for row in group]
            if isinstance(values[0], list):
                ranges[key] = [[min(column), max(column)] for column in zip(*values, strict=True)]
            else:
                ranges[key] = [min(values), max(values)]
        summary[profile] = dict(cases=len(group), failures=sum(bool(row["failed"]) for row in group), families=ranges,
                                whitePercent=[min(r["whitePercent"] for r in group),max(r["whitePercent"] for r in group)])
    return dict(plan=plan["signature"], summary=summary, failed={k:v["failed"] for k,v in cases.items() if v["failed"]})


def run(work):
    native = focus.batch.read(focus.update.ENGINE / "db.json")
    names = {r["id"]:r["name"] for r in native["spellIcons"]}
    report = {}
    for stage in (".", "extra", "confirmation"):
        path = work / stage
        if (path / "plan.json.gz").is_file():
            report[stage] = scan_folder(path, names)
    original = focus.batch.read(work / "plan.json.gz")
    parent = focus.update.load_plan(focus.update.WORK)
    missing = set(original["profiles"]) - report["."]["summary"].keys()
    controls = {}
    for profile in sorted(missing):
        req = focus.make_request(parent, profile, original["profiles"][profile], ["generic",0], 64,
                                 warrior=bool(original.get("warriorRotation")))
        sha = focus.sha(req)
        path = work / "activity-controls" / (sha + ".json.gz")
        if not path.exists():
            path.parent.mkdir(exist_ok=True)
            # Keep raw output for action, pet and white damage checks just as for real comparisons.
            case = dict(profile=profile, gear=original["profiles"][profile], condition=["generic",0])
            key = focus.sha(case)
            plan = {**original, "iterations":64, "cases":{key:case}, "reuse":{}}
            plan["signature"] = focus.sha({k:v for k,v in plan.items() if k != "signature"})
            (path.parent / "results").mkdir(exist_ok=True)
            focus.run_case(path.parent, parent, plan, key)
            proof = focus.batch.read(path.parent / "results" / (key+".json.gz"))
            if proof["request"] != sha:
                raise ValueError(f"{profile}: activity control protocol mismatch")
            focus.batch.save(path, proof)
        proof = focus.batch.read(path)
        if proof["request"] != sha or proof["state"] != "measured":
            raise ValueError("Invalid activity control")
        unit = proof["native"]["raidMetrics"]["parties"][0]["players"][0]
        controls[profile] = dict(request=sha, iterations=64, **scan(unit, profile, names, 64))
    report["nonTargeted"] = controls
    focus.batch.save(work / "activity.json.gz", report)
    for stage, record in report.items():
        if "summary" in record:
            print(stage, {p:r["failures"] for p,r in record["summary"].items() if r["failures"]}, flush=True)
    return report


if __name__ == "__main__":
    run(focus.WORK)
