"""Isolated Phase 1 spell traces. No writes to rankings or production simulation archives."""

# ruff: noqa: E402
import argparse
import csv
import json
import sys
import tempfile
from copy import deepcopy
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import aoe_phase1
import simulate_aoe_phase1 as sim

REVISION = "b493565a7fd2627997bb742643b360eb11ef4d6d"
ENGINE = sim.WORK / ("forever-" + REVISION[:7])
OUTPUT = sim.WORK / "proc-probe"
SPELLS = {278217: (1306622,), 278461: (1307696,), 278229: (1307288,), 278304: (1308131, 1308132)}
CASES = (
    ("WARRIOR 1", (278217, 0)),
    ("PALADIN 3", (278217, 0)),
    ("ROGUE 1", (278461, 14555)),
    ("ROGUE 1", (14555, 278461)),
    ("HUNTER 2", (12783, 278461)),
    ("MAGE 3", (278229, 0)),
    ("WARLOCK 1", (278229, 0)),
    ("PRIEST 3", (278229, 0)),
    ("MAGE 3", 278304),
    ("MAGE 2", 278304),
    ("WARLOCK 1", 278304),
    ("PRIEST 3", 278304),
    ("HUNTER 2", 278304),
    ("WARRIOR 1", 278304),
)


def build():
    OUTPUT.mkdir(exist_ok=True)
    pack = OUTPUT / "pack.json"
    pack.write_text(
        json.dumps(
            {
                "Replace": {
                    str(ENGINE / "sim/core/easybis_pack.go"): str(sim.pack.PROFILES / "dungeon_target.go")
                }
            }
        ),
        encoding="utf-8",
    )
    sim.pack.build_native(ENGINE, pack, OUTPUT / "pack.exe", "./cmd/wowsimcli")
    sim.pack.build_native(
        ENGINE, sim.route.route.write_overlay(ENGINE, OUTPUT), OUTPUT / "route-cli.exe", "./cmd/wowsimcli"
    )


def probe(archive, key, config, side, n, work, channel=None):
    p, rotation, gear, _ = sim.prepare(key, side)
    record = archive[key]["sides"][side]
    if gear != record["gear"]:
        raise ValueError(f"{key}: changed Phase 1 reference")
    if isinstance(config, tuple):
        slot = "main"
        assert any((r["main"], r["off"]) == config for r in record["weapons"]["items"])
        item = next(i for i in config if i in SPELLS)
        position = ("main", "off")[config.index(item)]
    else:
        slot = position = "trinket"
        item = config
        assert any(r["id"] == item for r in record["slots"][slot]["items"])
    _, short, route = sim.tasks(p, side, rotation, gear, [(slot, config)], n)
    for name, request in (("pack", short[0]), ("route-cli", route[0]["Request"])):
        if channel:
            if name != "pack":
                continue
            request = deepcopy(request)
            unit = request["raid"]["parties"][0]["players"][0]
            unit["rotation"] = {
                "type": "TypeAPL",
                "priorityList": [{"action": {"castSpell": {"spellId": {"spellId": channel}}}}],
            }
        result = sim.pack.run_request(OUTPUT / (name + ".exe"), work, request)
        if result.get("error") or result["iterationsDone"] != n:
            raise ValueError("Incomplete simulation")
        targets = [t["unitIndex"] for t in result["encounterMetrics"]["targets"]]
        assert len(targets) == (4 if name == "pack" else 12)
        player = result["raidMetrics"]["parties"][0]["players"][0]
        if channel:
            tick = {10187: 1279949, 11678: 1282385}[channel]
            for action, metric in ((channel, "casts"), (tick, "damage")):
                if not any(
                    a["id"].get("spellId") == action and any(t.get(metric, 0) > 0 for t in a["targets"])
                    for a in player["actions"]
                ):
                    raise ValueError(f"Missing channel {action} {metric}")
        for spell in SPELLS[item]:
            rows = [
                t
                for a in player["actions"]
                if a["id"].get("spellId") == spell
                for t in a["targets"]
                if t["unitIndex"] in targets
            ]
            waves = (targets,) if name == "pack" else (targets[:4], targets[4:5], targets[5:])
            damage = [sum(t.get("damage", 0) for t in rows if t["unitIndex"] in wave) / n for wave in waves]
            yield dict(
                profile=key,
                side=side,
                item=item,
                position=position,
                partner=config[1 - config.index(item)]
                if isinstance(config, tuple)
                else record["slots"][slot]["pairedItem"],
                scenario=f"only-{channel}" if channel else "pack" if name == "pack" else "route",
                iterations=n,
                spell=spell,
                hits=sum(t.get("hits", 0) for t in rows),
                crits=sum(t.get("crits", 0) for t in rows),
                misses=sum(t.get("misses", 0) for t in rows),
                damage_per_run=round(sum(damage), 3),
                **{f"wave{i + 1}": round(v, 3) for i, v in enumerate(damage)},
            )


def validate(rows, sides):
    """Check direct spell damage, independent of changes to the rest of the rotation."""
    for side in sides:
        traces = [r for r in rows if r["side"] == side]
        if len(traces) != 46:
            raise ValueError(f"{side}: incomplete proc traces")
        for r in traces:
            key = r["profile"]
            if r["scenario"].startswith("only-"):
                expected = r["item"] == 278229
            elif key == "HUNTER 2" or (key == "WARRIOR 1" and r["item"] == 278304):
                expected = False
            elif key == "WARLOCK 1":
                expected = r["scenario"] == "route"
                if r["wave1"] or r.get("wave3"):
                    raise ValueError(f"Hellfire triggered an effect: {r}")
            else:
                expected = True
            if (r["damage_per_run"] > 0) != expected:
                raise ValueError(f"Unexpected proc behavior: {r}")
            total = sum(r.get(f"wave{i}", 0) for i in range(1, 4))
            if abs(total - r["damage_per_run"]) > 0.0021:
                raise ValueError(f"Inconsistent wave damage: {r}")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--build", action="store_true")
    parser.add_argument("--iterations", type=int, default=2000)
    parser.add_argument("--sides", choices=("a", "h", "ah"), default="ah")
    args = parser.parse_args()
    if args.build:
        return build()
    if args.iterations < 1000:
        parser.error("Use at least 1,000 trials for positive and negative proc checks.")
    sim.setup()
    archive, _ = aoe_phase1.read(sim.db)
    rows = []
    with tempfile.TemporaryDirectory(dir=OUTPUT) as temp:
        for side in args.sides:
            for key, config in CASES:
                rows.extend(probe(archive, key, config, side, args.iterations, Path(temp)))
            for key, channel in (("MAGE 3", 10187), ("WARLOCK 1", 11678)):
                for config in ((278229, 0), 278304):
                    rows.extend(probe(archive, key, config, side, args.iterations, Path(temp), channel))
    validate(rows, args.sides)
    with (OUTPUT / "traces.csv").open("w", encoding="utf-8", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=rows[1].keys(), lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)


if __name__ == "__main__":
    main()
