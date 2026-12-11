"""Publish the compact, outfit-bound non-Warrior equivalence evidence from signed checkpoints."""

from math import isclose

import raid_dps_equiv_nonwar as m


def transition(name, ref, win, confirmed, inherited):
    changed = {i for i in range(17) if ref[i] != win[i]}
    provisional = sorted((set(inherited) | changed) - set(confirmed))
    if not confirmed and not provisional:
        return None
    result = m.tier.projection(name, ref, win, sorted(confirmed))
    if provisional:
        result["provisional"] = provisional
    return result


def confirmed(slots):
    return {i for s in slots.values() for i in s["confirmed"]}


def effect_proof(guard):
    native = {
        x["id"]: x for x in m.batch.read(m.focus.update.ENGINE / "db.json")["items"]
    }
    row = native[867]
    spell = m.neutral.prism.spell_rows()
    if (
        row["procRate"] != {"kind": 2, "rate": 15, "status": 2}
        or "ProcChance: 15" not in spell[1330855]
        or "ICDMs: 20000" not in spell[1330855]
        or row["itemEffects"][0]["buffId"] != 1325229
    ):
        raise ValueError("Gloves of Holy Might lost their effect/rate evidence")
    seen = {}
    for r, groups in guard["rates"].items():
        g = groups["hands"]
        keys = [key for key, ids in g["trials"].items() if ids[6] == 867]
        [k] = keys
        h = g["requests"][k][str(m.LOOKS[0][1])]
        path = m.WORK / "hammer" / (h + ".json.gz")
        if not path.is_file():
            path = (
                m.retribution.WORK
                / m.retribution.ENGINE[:12]
                / "samples"
                / (h + ".json.gz")
            )
        record = m.batch.read(path)
        if record["requestSha256"] != h or record["actions"].get("1325229", 0) <= 0:
            raise ValueError("Missing Holy Might damage on neutral target")
        seen[r] = dict(
            request=h,
            damage=record["actions"]["1325229"],
            iterations=record["iterations"],
        )
    return dict(
        item=867,
        trigger=1330855,
        damageSpell=1325229,
        chance=0.15,
        icdSeconds=20,
        rateSource="client game files",
        neutralActivation=seen,
    )


def invert(v):
    return dict(delta=-v["delta"], lower=-v["upper"], upper=-v["lower"], n=v["n"])


def warlock_rows(proof, guard, plan):
    outfits, detail = [], {}
    for name, p in proof["profiles"].items():
        ig = guard[name]
        original = plan["profiles"][name]["reference"]
        ref = ig["reference"]
        win = ig["winner"]
        lead = p["winner"]
        kref = m.joint.signature(ref)
        if (
            ref != original
            or win[10:12] != p["trials"][lead]
            or (win[:10] + win[12:]) != (ref[:10] + ref[12:])
        ):
            raise ValueError("Ring comparison/armor guard mismatch")
        if lead == kref:
            raise ValueError("Expected new quest contender to beat the installed pair")
        gain = invert(p["comparisons"][kref])
        if gain["lower"] <= 0:
            raise ValueError(f"{name}: new estimated pair failed to beat the worn one")
        marks = confirmed(ig["checks"])
        # A wearable selected winner may still have an uncertain tie. Check each single item
        # against all outfits that omit it before giving that specific position a measured mark.
        for i in (10, 11):
            external = [
                ci for k, ci in p["comparisons"].items() if win[i] not in p["trials"][k]
            ]
            if external and all(ci["upper"] < 0 for ci in external):
                marks.add(i)
        outfits.append(transition(name, ref, win, marks, m.tier.POSITIONS))
        detail[name] = dict(
            initial=m.focus.ids(ref)[10:12],
            chosen=win[10:12],
            factionQuest=dict(quest=4363, ring=12543, otherReward=12548)
            if name.endswith("-a")
            else dict(quest=4004, ring=12545, otherReward=12544),
            gain=gain,
            candidateItems=len(p["pool"]),
            legalPairs=len(p["trials"]),
            candidateRule="Both applicable full-generator ring lists through rank 16 and its tied cutoff; all eligible rings with spell penetration, the equipped rings, and legal duplicates. Spells and activated effects are absent on the selected rings.",
            unchangedArmor=sorted(marks.intersection(m.tier.POSITIONS)),
            jointFinalists=[p["trials"][x] for x in p["finalists"]],
        )
    return outfits, detail


def main():
    plan = m.neutral.close.source_plan(m.WORK)
    native = {
        x["id"]: x for x in m.batch.read(m.focus.update.ENGINE / "db.json")["items"]
    }
    operands = {i: native[i]["scalingOptions"]["0"] for i in m.BOOTS}
    for i, armor in ((278919, 286), (278930, 136)):
        if (
            operands[i]["stats"] != {"1": 24, "2": 16, "18": 14, "27": armor}
            or native[i].get("itemEffects")
            or native[i].get("setId")
        ):
            raise ValueError("The two boots no longer share all dry offensive stats")
    if operands[278919]["mobTypeStats"] != [
        {"mobTypes": [4], "stats": {"14": 18, "15": 18}}
    ]:
        raise ValueError("Unverified Pulsewalker creature bonus")
    paths = {
        n: m.WORK / (n + ".json")
        for n in (
            "groups",
            "current",
            "current-fixed",
            "neighbors",
            "caster-engine-comparison",
            "hammer",
            "hammer-guard",
            "hammer-boot-confirmation",
            "hammer-matching",
            "warlock-pairs",
            "warlock-guard",
            "priest-guard",
            "priest-final",
            "priest-equivalent",
            "warlock-equivalent",
        )
    }
    files = {k: m.batch.read(v) for k, v in paths.items()}
    rows = {
        n: {
            p: dict(state=i["state"], primary=i["primary"], limits=i["limits"])
            for p, i in g.items()
        }
        for n, g in files["groups"]["profiles"].items()
    }
    evidence = {}
    current_sha = m.batch.digest(m.CURRENT)
    for k in ("current", "current-fixed", "neighbors", "warlock-pairs"):
        if files[k]["engine"] != current_sha or files[k]["plan"] != plan["signature"]:
            raise ValueError(f"Stale calculation: {k}")
    if not all(
        x["identical"] and x["n"] == 2000
        for x in files["caster-engine-comparison"]["records"]
    ):
        raise ValueError("Archived and current direct caster simulations differ")
    base = m.batch.read(m.focus.RESULT)
    for n, g in rows.items():
        for pos, r in g.items():
            group = "weapons" if pos in ("14", "15") else m.focus.SLOTS[int(pos)]
            src = next(
                (
                    x
                    for x in base["decisions"].get(n, {}).get(group, ())
                    if x["condition"] == ["generic", 0]
                ),
                None,
            )
            if src and src.get("issues"):
                r["previousCampaignEffects"] = src["issues"]
    for n in ["HUNTER-2-a", "HUNTER-2-h", "HUNTER-4-a", "HUNTER-4-h"]:
        fixed = files["current-fixed"]["profiles"][n]["9"]
        sets = files["current"]["profiles"][n]["9"]
        ref = plan["profiles"][n]["reference"]
        alternatives = {}
        for item in fixed["candidates"]:
            if item != ref[9]:
                key = m.joint.signature([*ref[:9], item, *ref[10:]])
                alternatives[str(item["id"])] = fixed["comparisons"][key]
        tie = alternatives["278930"]
        if (
            any(tie[k] != 0 for k in ("delta", "lower", "upper"))
            or len(alternatives) != 6
        ):
            raise ValueError("Dry physical identity or the six boot controls changed")
        rows[n]["9"].update(
            state="identicalDryPairUnprovenBest", reference=278919, alternative=278930
        )
        evidence[n] = dict(
            dryStats={"agility": 24, "stamina": 16, "critRating": 14},
            conditionalStats={
                "278919": "18 melee/ranged attack power vs Elementals",
                "278930": "additional crit in water",
            },
            fixedBoots=alternatives,
            jointAlternatives=[
                dict(gear=sets["contexts"][k], ci=sets["comparisons"][k])
                for k in sets["superior"]
                if k in sets["contexts"]
            ],
            limitation="Fixed Prism, 3 dynamite casts. The two dry boots have identical offensive inputs. Rival hit, crit and tier thresholds can change the server proc's contribution.",
        )
    eq = []
    outfits, detail = warlock_rows(files["warlock-pairs"], files["warlock-guard"], plan)
    for kind in ("priest-equivalent", "warlock-equivalent"):
        for name, grp in files[kind].items():
            for entry in grp["records"]:
                eq = [
                    r
                    for r in eq
                    if (r["profile"], r["position"]) != (name, entry["position"])
                ]
                eq.append(entry)
    for n, v in detail.items():
        rows[n]["10"].update(state="factionQuestReplacesOldPair", chosen=v["chosen"])
        evidence[n] = v
    hp = files["hammer-guard"]
    if hp["reference"] != plan["profiles"]["PALADIN-3-h"]["reference"]:
        raise ValueError("Wrong Paladin reference")
    effect = effect_proof(hp)
    if not all(
        x["old"] == x["new"] and x["n"] == 2000 and isclose(x["newProc"], x["oldProc"])
        for x in files["hammer-matching"]["records"]
    ):
        raise ValueError("Sensitivity fork differs from current neutral Paladin model")
    h = confirmed(next(iter(hp["rates"].values())))
    for v in hp["rates"].values():
        h.intersection_update(confirmed(v))
    independent = files["hammer-boot-confirmation"]
    if independent["winner"] != hp["winner"] or set(independent["rates"]) != set(
        hp["rates"]
    ):
        raise ValueError(
            "Wrong validation rate or outfit in the independent boot trial"
        )
    boot_ok = True
    for rate, guard in hp["rates"].items():
        armor = guard["armor"]
        for key, ids in armor["trials"].items():
            if ids[9] == hp["winner"][9]["id"]:
                continue
            ci = armor["comparisons"][key]
            if ids == m.focus.ids(independent["control"]):
                ci = independent["rates"][rate]["comparison"]
            if ci["upper"] >= 0:
                boot_ok = False
    if boot_ok:
        h.add(9)
    historical = m.batch.read(m.retribution.EXPORT)
    gains = {}
    for arm in historical["profiles"]["PALADIN-3-h"]["checks"]:
        if arm["slot"] != "tier":
            continue
        lead = arm["result"]["winner"]
        if arm["gears"][lead] != m.focus.ids(hp["winner"]) or arm[
            "reference"
        ] != m.focus.ids(hp["reference"]):
            raise ValueError("Historical Paladin direct outfit comparison changed")
        key = m.joint.signature(hp["reference"])
        z = arm["result"]["critical"]
        ci = arm["result"]["rivals"][key]
        if ci["lower"] <= 0:
            raise ValueError(
                "The complete Paladin outfit did not improve at each proc rate"
            )
        gains[str(arm["rate"])] = dict(
            delta=ci["delta"],
            lower=ci["lower"],
            upper=ci["delta"] + z * ci["pairedSE"],
            n=ci["n"],
            winnerRequests=arm["result"]["requests"][lead],
            referenceRequests=arm["result"]["requests"][key],
        )
    outfits.append(
        transition("PALADIN-3-h", hp["reference"], hp["winner"], h, [6, 10, 11])
    )
    rows["PALADIN-3-h"]["9"].update(
        state="tierAndBootOutfitImproves", chosen=hp["winner"][9]["id"]
    )
    evidence["PALADIN-3-h"] = dict(
        holyMight=effect,
        directOutfitGainByRate=gains,
        confirmedAtAllRates=sorted(h),
        independentBootCheck={
            rate: r["comparison"] for rate, r in independent["rates"].items()
        },
    )
    priest = files["priest-final"]
    before_ring = files["priest-guard"]
    p = files["neighbors"]["profiles"]["PRIEST-3-a"]
    key = m.joint.signature(before_ring["winner"])
    helmet_gain = p["contrasts"][p["reference"]][key]
    gain = invert(
        priest["checks"]["transition"]["comparisons"][
            m.joint.signature(priest["reference"])
        ]
    )
    if (
        min(gain["lower"], helmet_gain["lower"]) <= 0
        or priest["reference"] != plan["profiles"]["PRIEST-3-a"]["reference"]
    ):
        raise ValueError("Unverified Shadow Priest head/tier transition")
    marks = confirmed({k: v for k, v in priest["checks"].items() if k != "transition"})
    outfits.append(
        transition("PRIEST-3-a", priest["reference"], priest["winner"], marks, [10, 11])
    )
    rows["PRIEST-3-a"]["4"].update(
        state="betterTierOutfit", chosen=priest["winner"][4]["id"]
    )
    evidence["PRIEST-3-a"] = dict(
        gain=gain,
        helmetGainAtOldRings=helmet_gain,
        confirmed=sorted(marks),
        note="The other competitive tier outfit changes shoulders instead of head; these are not single-slot alternatives.",
    )
    for kind in ("priest-equivalent", "warlock-equivalent"):
        for name, family in files[kind].items():
            outfit = next(r for r in outfits if r["profile"] == name)
            for pos in (10, 11):
                if pos not in outfit["positions"]:
                    continue
                wanted = outfit["winner"][pos]
                # The final UI's companion-specific menu can expose rivals absent from
                # the original menu. Every pair omitting the item must lose or fit
                # inside the simultaneous equivalence margin to retain that mark.
                rivals = [
                    ci
                    for k, ci in family["comparisons"].items()
                    if wanted not in [p["id"] for p in family["pairs"][k]]
                ]
                if any(
                    ci["upper"] >= 0 and not m.equiv.equivalence(ci) for ci in rivals
                ):
                    outfit["positions"].remove(pos)
                    outfit["provisional"] = sorted(
                        set(outfit.get("provisional", [])) | {pos}
                    )
            evidence[name]["finalPairControlCount"] = family["compared"]
    for entry in eq:
        outfit = next(r for r in outfits if r["profile"] == entry["profile"])
        if entry["reference"] != outfit["winner"] or entry[
            "referenceSuffixes"
        ] != outfit.get("winnerSuffixes", [0] * 17):
            raise ValueError("An equivalence does not match the final outfit")
        pos = entry["position"]
        outfit["positions"] = sorted({*outfit["positions"], pos})
        if pos in outfit.get("provisional", []):
            outfit["provisional"].remove(pos)
    for route in outfits:
        if route.get("provisional") == []:
            route.pop("provisional")
    result = dict(
        plan=plan["signature"],
        revision=plan["revision"],
        engineRevision=m.CURRENT_REVISION,
        engine=current_sha,
        alpha=0.05,
        margin=1,
        scope="Dry neutral stationary level-63 boss, PvE phase one, faction actual outfit and enchants. Alternative minus primary. Simultaneous paired intervals within profile/slot, all pairs and looks. Seed+i ranges deduplicated.",
        ui=plan["ui"],
        profiles=rows,
        evidence=evidence,
        equivalences=eq,
        outfits=outfits,
        proofFiles={
            str(v.relative_to(m.batch.BUILD)): m.batch.digest(v) for v in paths.values()
        },
    )
    result["proof"] = m.tier.digest(result)
    m.batch.save(m.EXPORT, result)
    print(
        "Validated",
        len(outfits),
        "outfit transitions and",
        len(eq),
        "equivalence groups",
        result["proof"],
    )


if __name__ == "__main__":
    main()
