"""Audit the Hunter's real cast sources and test a separate, explosives-free T1 contrast."""

from concurrent.futures import ThreadPoolExecutor
from copy import deepcopy
from math import isfinite
import os
from pathlib import Path
import re
from statistics import NormalDist
import subprocess
from tempfile import TemporaryDirectory

import raid_dps_close as close

focus, tier, batch = close.focus, close.tier, close.focus.batch
WORK = batch.BUILD / "cache/raid-dps-neutral-nonwar-20261211/prism"
SOURCE = batch.BUILD / "cache/wowsims-effects-src-20261211/sim"
DEFENSE = {"0": "none", "1": "magic", "2": "melee", "3": "ranged"}
# Player cooldowns, aspect, mark and Storm Shot (suppresses caster procs).
OTHER_KNOWN = {
    19574: "none",
    20572: "none",
    3045: "none",
    14322: "magic",
    14325: "none",
    1306765: "none",
}
AUDITED_ITEMS = {12662, 13444, 13965, 18588, 250943}
RESOURCES = {"OtherActionManaGain", "OtherActionMove", "OtherActionShoot"}


def spell_rows():
    raw = (SOURCE / "core/spelldata/spells_auto_gen.go").read_text(encoding="utf-8")
    return {int(i): row for i, row in re.findall(r"\{ID: (\d+), Name: ([^\n]+)", raw)}


def sources(unit, dbc):
    seen = {}
    for action in unit["actions"]:
        casts = sum(t.get("casts", 0) for t in action["targets"])
        damage = sum(t.get("damage", 0) for t in action["targets"])
        if not (casts or damage):
            continue
        ident = action["id"]
        if "spellId" in ident:
            i = ident["spellId"]
            s = dbc.get(i, "")
            defense = re.search(r"DefenseType: (\d+)", s)
            dtype = DEFENSE[defense[1]] if defense else "none"
            if dtype != "ranged" and (
                OTHER_KNOWN.get(i) != dtype or (i == 14322 and damage)
            ):
                raise ValueError(f"Unverified Hunter action {i} ({dtype})")
            label = f"spell:{i}:{dtype}"
        elif "itemId" in ident:
            i = ident["itemId"]
            if i not in AUDITED_ITEMS:
                raise ValueError(f"Unverified item use {i}")
            label = f"item:{i}"
        elif ident.get("otherId") in RESOURCES:
            label = ident["otherId"]
        else:
            raise ValueError(f"Unverified Hunter action {ident}")
        seen[label] = seen.get(label, 0) + casts
    return seen


def check_original(parent, plan, dbc):
    reports = {}
    for key, case in plan["cases"].items():
        name = case["profile"]
        if not name.startswith(("HUNTER-1-", "HUNTER-2-", "HUNTER-4-")) or case[
            "condition"
        ] != ["generic", 0]:
            continue
        old = batch.read(focus.WORK / "results" / (key + ".json.gz"))
        req = focus.make_request(
            parent,
            name,
            case["gear"],
            case["condition"],
            plan["iterations"],
            plan.get("seed"),
        )
        if (
            old["plan"] != plan["signature"]
            or old["request"] != tier.digest(req)
            or old["state"] != "measured"
        ):
            raise ValueError("Unsigned Hunter cast sample")
        unit = old["native"]["raidMetrics"]["parties"][0]["players"][0]
        cast = sources(unit, dbc)
        if not cast.get("item:18588"):
            raise ValueError("No direct explosive casts on the signed rotation")
        reports.setdefault(name, {})[key] = dict(request=old["request"], actions=cast)
    return reports


def combat(args):
    name, req, parent, dbc = args
    key = tier.digest(req)
    path = WORK / (key + ".json.gz")
    if path.exists():
        out = batch.read(path)
    else:
        with TemporaryDirectory(dir=WORK) as tmp:
            inf, outf = Path(tmp) / "in.json", Path(tmp) / "out.json"
            batch.save(inf, req)
            proc = subprocess.run(
                [parent["engine"], "sim", "--infile", str(inf), "--outfile", str(outf)],
                env={**os.environ, "GOMAXPROCS": "1"},
                capture_output=True,
                timeout=600,
                creationflags=subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0,
            )
            if proc.returncode:
                raise ValueError(
                    f"Conditional Hunter simulation failed: {proc.stderr[-400:]!r}"
                )
            native = batch.read(outf)
        values = batch.check_result(
            native, parent["profiles"][name], req["simOptions"]["iterations"]
        )["dps"]
        actions = sources(native["raidMetrics"]["parties"][0]["players"][0], dbc)
        out = dict(request=key, samples=values, actions=actions)
        batch.save(path, out)
    if (
        out["request"] != key
        or len(out["samples"]) != req["simOptions"]["iterations"]
        or not all(map(isfinite, out["samples"]))
        or "item:18588" in out["actions"]
    ):
        raise ValueError("Invalid explosives-free control")
    return out


def evidence(parent, plan):
    WORK.mkdir(exist_ok=True, parents=True)
    dbc = spell_rows()
    if (
        "0: 0x10000" not in dbc[1308128]
        or "1308132" not in dbc[1308128]
        or "DefenseType: 1" not in dbc[23000]
        or "3: 0x10000" not in dbc[1306765]
    ):
        raise ValueError("Prism trigger or dynamite damage class changed")
    actual = check_original(parent, plan, dbc)
    notes = {}
    for side in "ah":
        name = "HUNTER-4-" + side
        base = plan["profiles"][name]
        other = deepcopy(base)
        if (
            base[2]["id"] != 280897
            or base[4]["id"] != 252483
            or 278304 not in focus.ids(base)
        ):
            raise ValueError("Expected the equipped one-piece T1 Survival reference")
        other[4]["id"] = 280896
        args = []
        for gear in [base, other]:
            r = focus.make_request(parent, name, gear, ["generic", 0], 2000)
            player = tier.player(r)
            if player["consumables"].pop("explosiveId") != 18588:
                raise ValueError("Expected the original dynamite")
            args.append((name, r, parent, dbc))
        with ThreadPoolExecutor(max_workers=2) as pool:
            a, b = pool.map(combat, args)
        diff = close.previous.paired(
            b["samples"], a["samples"], NormalDist().inv_cdf(1 - 0.01 / 4)
        )
        notes[name] = dict(
            reference=base,
            variant=other,
            requests=[a["request"], b["request"]],
            sampleDigests=[tier.digest(a["samples"]), tier.digest(b["samples"])],
            iterations=2000,
            difference=diff,
            measuredActions=[a["actions"], b["actions"]],
            portable=False,
        )
    return dict(
        dynamiteItem=18588,
        dynamiteSpell=23000,
        prismItem=278304,
        prismSpell=1308128,
        procType=65536,
        spellTableSha256=batch.digest(SOURCE / "core/spelldata/spells_auto_gen.go"),
        original=actual,
        noDynamiteSurvival=notes,
        interpretation="The on-use explosive is a harmful magic-class direct spell in client data. WoWSims uses an empty proc mask for that on-use; observed Forever server eligibility is unknown. The supplementary test removes only the explosive, retains the actual Prism and rotation, and never enters the general outfit rankings.",
    )


if __name__ == "__main__":
    parent = tier.read_parent()
    plan = close.source_plan(focus.WORK)
    data = evidence(parent, plan)
    batch.save(WORK / "audit.json", data)
    print({k: r["difference"] for k, r in data["noDynamiteSurvival"].items()})
