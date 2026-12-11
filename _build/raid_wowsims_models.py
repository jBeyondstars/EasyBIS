"""Build and use isolated WoWSims executables for explicitly identified effect scenarios."""

import argparse
from copy import deepcopy
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import tempfile

import raid_dps_item_model as model
from raid_sim_profiles import player

BUILD = Path(__file__).resolve().parent
CACHE = BUILD / "cache"
UPSTREAM = "9774cb96397cddfccfc6b421bbf4c022c0110050"
ARCHIVE = "9a96feab5829b3d4a6e62441902de39b2b4b1259"
ENGINES = {
    UPSTREAM: "0c3c1f3954b24726bbd52030585e57a7cba39c22075bc217b7ba813c09cae23a",
    ARCHIVE: "d48b642d149ea564e9c6b7eb5afcea6d7a25b5feb1220f5f806a3086bab603f3",
}
HAMMER = 280206
HAMMER_IDS = {"tooltip": HAMMER, "observed-low": 901280206, "observed": 902280206, "observed-high": 903280206}
RANGED_ENGINE = "988b204284efa0d8a77f780ab81af0ddab57489a9668010e18e50ea34cc0f2c5"


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _stamina(unit):
    stats = unit.get("bonusStats", {}).get("stats", [])
    return stats[model.STAMINA] if len(stats) > model.STAMINA else 0


def native_request(request, plan, profile, revision, scenario="tooltip"):
    """Return a new request. Preserve native enchants, rolls and all unrelated stat bonuses."""
    if revision not in ENGINES or scenario not in HAMMER_IDS:
        raise ValueError("Unknown local WoWSims model")
    result = deepcopy(request)
    unit = player(result)
    items = unit["equipment"]["items"]
    equipped = {piece.get("id", 0) for piece in items[14:16]}
    if items[6].get("id") == model.GRIPS:
        if unit.get("enableItemSwap") or not model.correctable_grips(plan):
            raise ValueError("Grips require an audited fixed outfit")
        signed = _stamina(player(plan["profiles"][profile]["request"]))
        current = _stamina(unit)
        if current == signed - 20:
            unit["bonusStats"]["stats"][model.STAMINA] = signed
        elif current != signed:
            raise ValueError("Ambiguous manual Stamina adjustment on Grips of Fading Life")
    for original in model.WEAPON_MOBS:
        alias = 900000000 + original
        if alias not in equipped:
            continue
        if unit.get("enableItemSwap") or not model.correctable_weapon(plan, original):
            raise ValueError("Unverified creature-specific weapon")
        rows = unit.get("database", {}).get("items", [])
        audited = deepcopy(plan["hydration"][str(original)][0])
        audited["id"] = alias
        audited["scalingOptions"]["0"]["mobTypeStats"] = [
            {"mobTypes": [model.WEAPON_MOBS[original]], "stats": model.WEAPON_STATS[original]}
        ]
        if [r for r in rows if r.get("id") == alias] != [audited]:
            raise ValueError("Unknown creature-specific weapon overlay")
        rows.remove(audited)
        for piece in items[14:16]:
            if piece.get("id") == alias:
                piece["id"] = original
    if revision == UPSTREAM:
        model.correct_request(result, plan)
    if items[14].get("id") in HAMMER_IDS.values():
        items[14]["id"] = HAMMER_IDS[scenario]
    return result


def build(checkout, protobuf_source, destination, go, test=False, ranged=False):
    """Use a separate clone and the generated protobufs of the matching frozen game schemas."""
    checkout, protobuf_source, destination = [Path(p).resolve() for p in (checkout, protobuf_source, destination)]
    revision = subprocess.check_output(["git", "-C", checkout, "rev-parse", "HEAD"], text=True).strip()
    if revision not in ENGINES or checkout == protobuf_source or destination.exists():
        raise ValueError("Use a supported separate checkout and an unused output path")
    if ranged and revision != ARCHIVE:
        raise ValueError("The ranged sensitivity fork is pinned to the original December 11 engine")
    if subprocess.check_output(["git", "-C", checkout, "status", "--porcelain", "--untracked-files=no"]).strip():
        raise ValueError("The build requires a clean checkout before applying the pinned patches")
    a = {p.name: p.read_bytes().replace(b"\r\n", b"\n") for p in (checkout / "proto").glob("*.proto")}
    b = {p.name: p.read_bytes().replace(b"\r\n", b"\n") for p in (protobuf_source / "proto").glob("*.proto")}
    generated = sorted((protobuf_source / "sim/core/proto").glob("*.pb.go"))
    if not a or a != b or not generated:
        raise ValueError("Missing generated bindings or incompatible protobuf schemas")
    for path in generated:
        shutil.copyfile(path, checkout / "sim/core/proto" / path.name)
    patches = ["wowsims_abysswalker.patch"]
    if revision == ARCHIVE:
        patches.append("wowsims_raid_gear.patch")
    if ranged:
        patches.append("wowsims_stormshot.patch")
    for patch in patches:
        subprocess.run(["git", "-C", checkout, "apply", "--ignore-space-change", BUILD / patch], check=True)
    env = dict(
        os.environ,
        GOARCH="amd64",
        GOAMD64="v2",
        CGO_ENABLED="0",
        GOCACHE=str(CACHE / "wowsims-go-build"),
        GOTMPDIR=str(CACHE / "wowsims-go-tmp"),
        GOTELEMETRY="off",
    )
    for path in (env["GOCACHE"], env["GOTMPDIR"]):
        Path(path).mkdir(exist_ok=True, parents=True)
    destination.parent.mkdir(exist_ok=True, parents=True)
    subprocess.run(
        [go, "-C", checkout, "build", "-tags", "with_db", "-trimpath", "-o", destination, "./cmd/wowsimcli"],
        env=env,
        check=True,
    )
    print(revision, digest(destination), destination)
    if os.name == "nt" and digest(destination) != (RANGED_ENGINE if ranged else ENGINES[revision]):
        raise ValueError("The rebuilt executable differs from the verified Windows amd64 Go 1.27.3 binary")
    if test:
        check_native(checkout, revision, go, env, ranged=ranged)


def check_native(checkout, revision, go, env, ranged=False):
    """Mount external Go regression tests in the patched checkout without editing it."""
    checkout = Path(checkout).resolve()
    overlay = {
        "Replace": {str(checkout / "sim/core/easybis_effects_test.go"): str(BUILD / "tests/wowsims_fork_test.go")}
    }
    tests = [
        "TestEasyBISLightInTheDarkRatesKeepTheWeapon",
        "TestFeralCombatSkillOnGearRaisesTheFormsSkill",
        "TestProcSpellsDealTheirVersusFactor",
    ]
    if revision == ARCHIVE:
        tests.append("TestEasyBISNativeRaidGearMatchesTheTooltips")
    if ranged:
        tests.append("TestEasyBISRangedRateVariantsKeepTheWeapons")
    with tempfile.TemporaryDirectory(dir=env["GOTMPDIR"]) as tmp:
        path = Path(tmp) / "tests-overlay.json"
        path.write_text(json.dumps(overlay), encoding="utf-8")
        subprocess.run(
            [
                go,
                "-C",
                checkout,
                "test",
                "-count=1",
                "-tags",
                "with_db",
                "-overlay",
                path,
                "./sim/core",
                "./sim/common/forever",
                "-run",
                "^(" + "|".join(tests) + ")$",
                "-v",
            ],
            env=env,
            check=True,
        )


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("checkout", type=Path)
    cli.add_argument("protobuf_source", type=Path)
    cli.add_argument("destination", type=Path)
    cli.add_argument("--go", default="go")
    cli.add_argument("--test", action="store_true", help="Run the fork regressions on the rebuilt native source")
    cli.add_argument("--ranged", action="store_true", help="Include the EV-0289 and EV-0136 ranged rate scenarios")
    opts = cli.parse_args()
    build(opts.checkout, opts.protobuf_source, opts.destination, opts.go, test=opts.test, ranged=opts.ranged)
