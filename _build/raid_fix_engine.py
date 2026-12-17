"""Build the December 14 item-only experiment without rewriting either WoWSims tree."""

import hashlib
import json
import os
from pathlib import Path

import simulate_aoe_phase1 as sim
from raid_budgets import SOURCE

HERE = Path(__file__).resolve().parent
WORK = HERE / "cache/raid-fix-1215"
ENGINE = HERE / "cache/aoe-phase1-1214/forever-b493565"
DIGEST = "f0c3fbb56720ca66f144abb8e6e1a04f1dc887eb45e93a114b3b69268be92504"


def changed():
    raw = (WORK / "db.json").read_bytes()
    if hashlib.sha256(raw).hexdigest() != DIGEST:
        raise ValueError(f"Expected WoWSims assets/database/db.json at {SOURCE}")
    old = {
        r["id"]: r for r in sim.pack.read(ENGINE / "assets/database/db.json")["items"]
    }
    rows = {}
    for item in json.loads(raw)["items"]:
        i = item["id"]
        if i in old and item["scalingOptions"] != old[i]["scalingOptions"]:
            rows[i] = {
                k: item[k] for k in ("id", "scalingOptions", "weaponSpeed") if k in item
            }
    if len(rows) != 360:
        raise ValueError("Unexpected item delta against b493565")
    return rows


def build():
    os.environ.setdefault("GOCACHE", str(HERE / "cache/wowsims-go-build"))
    os.environ.setdefault("GOTMPDIR", str(HERE / "cache/wowsims-go-tmp"))
    Path(os.environ["GOTMPDIR"]).mkdir(exist_ok=True)
    records = json.dumps({"items": list(changed().values())}, separators=(",", ":"))
    loader = ENGINE / "assets/database/loader.go"
    src = loader.read_text(encoding="utf-8").replace(
        "import (", 'import (\n "google.golang.org/protobuf/encoding/protojson"'
    )
    # Only numerical budgets change. Do not mix in new proc assumptions or unrelated class changes.
    insert = """
    delta := &proto.UIDatabase{}
    if err := protojson.Unmarshal([]byte(__JSON__), delta); err != nil { panic(err) }
    updates := map[int32]*proto.UIItem{}
    for _, x := range delta.Items { updates[x.Id] = x }
    for _, x := range db.Items {
        if row := updates[x.Id]; row != nil {
            x.ScalingOptions = row.ScalingOptions
            x.WeaponSpeed = row.WeaponSpeed
            delete(updates, x.Id)
        }
    }
    if len(updates) != 0 { panic("Missing item in embedded database") }
    """
    if src.count("return db") != 1:
        raise ValueError(loader)
    (WORK / "loader.go").write_text(
        src.replace(
            "return db", insert.replace("__JSON__", json.dumps(records)) + "return db"
        ),
        encoding="utf-8",
    )
    spells = ENGINE / "sim/core/spelldata/spells_auto_gen.go"
    src = spells.read_text(encoding="utf-8")
    shot = "SpellID: 1306765, Type: dbcenums.E_SCHOOL_DAMAGE, BasePoints: "
    if src.count(shot + "105,") != 1:
        raise ValueError(spells)
    (WORK / "shot.go").write_text(
        src.replace(shot + "105,", shot + "112,"), encoding="utf-8"
    )
    route = sim.route.route.write_overlay(ENGINE, WORK)
    for name, file in [
        ("pack", "./cmd/wowsimcli"),
        ("batch", HERE / "aoe/phase1_pack.go"),
        ("route", HERE / sim.route.NATIVE),
        ("raid", HERE / "aoe/raid_fix.go"),
    ]:
        repl = (
            sim.pack.read(route)["Replace"]
            if name == "route"
            else {
                str(ENGINE / "sim/core/easybis_pack.go"): str(
                    sim.pack.PROFILES / "dungeon_target.go"
                )
            }
        )
        repl.update(
            {str(loader): str(WORK / "loader.go"), str(spells): str(WORK / "shot.go")}
        )
        overlay = WORK / (name + "-build.json")
        overlay.write_text(json.dumps({"Replace": repl}))
        sim.pack.build_native(ENGINE, overlay, WORK / (name + ".exe"), file)
        print(name, flush=True)


if __name__ == "__main__":
    build()
