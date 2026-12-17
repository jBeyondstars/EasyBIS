"""The raid engine with the second item hotfix (client 1.60.1.71427, push 115048). Builds only in the cache.

raid_fix_engine.py stops at the first one. The second raised 26 pieces: the T1 helmets, the T1 cloth robes and
the exalted Watchers signets. The half-procs engine also halves every rate that was read in combat logs.
"""

import json
import os
import re
from pathlib import Path

from raid_fix_engine import ENGINE, HERE, WORK, sim

DELTA = HERE / "cache/raid-watch-20261216/raid-and-watchers-budget-delta.json"
LIVE = WORK / "wave2"
HALF = WORK / "wave2-half-procs"
SPELLS = (1307315, 1308128, 27656)            # Soulrip, Prism of Duality, Heart of Wyrmthalak
WEAPONS = (278461, 278217, 278219, 18202)     # the rate stands on the item


def changes():
    rows = json.loads(DELTA.read_text(encoding="utf-8"))
    current = {i["id"]: i for i in json.loads((WORK / "db.json").read_bytes())["items"]}
    if rows["push"] != 115048 or len(rows["changes"]) != 26:
        raise ValueError(DELTA)
    for i, row in rows["changes"].items():
        if current[int(i)]["scalingOptions"] != {"0": row["before"]}:
            raise ValueError(f"{i} does not start from the first hotfix")
    return {int(i): row["after"] for i, row in rows["changes"].items()}


def compile_engine(folder, loader, spells):
    folder.mkdir(exist_ok=True)
    (folder / "loader.go").write_text(loader, encoding="utf-8")
    (folder / "spells.go").write_text(spells, encoding="utf-8")
    overlay = json.loads((WORK / "raid-build.json").read_text())
    for path in overlay["Replace"]:
        file = {"loader.go": "loader.go", "spells_auto_gen.go": "spells.go"}.get(Path(path).name)
        if file:
            overlay["Replace"][path] = str(folder / file)
    (folder / "raid-build.json").write_text(json.dumps(overlay))
    sim.pack.build_native(ENGINE, folder / "raid-build.json", folder / "raid.exe", HERE / "aoe/raid_fix.go")


def build():
    os.environ.setdefault("GOCACHE", str(HERE / "cache/wowsims-go-build"))
    os.environ.setdefault("GOTMPDIR", str(HERE / "cache/wowsims-go-tmp"))
    loader = (WORK / "loader.go").read_text(encoding="utf-8")
    spells = (WORK / "shot.go").read_text(encoding="utf-8")
    records = {"items": [{"id": i, "scalingOptions": {"0": row}} for i, row in changes().items()]}
    second = """second := &proto.UIDatabase{}
    if err := protojson.Unmarshal([]byte(__JSON__), second); err != nil { panic(err) }
    raised := map[int32]*proto.UIItem{}
    for _, x := range second.Items { raised[x.Id] = x }
    for _, x := range db.Items {
        if row := raised[x.Id]; row != nil {
            x.ScalingOptions = row.ScalingOptions
            delete(raised, x.Id)
        }
    }
    if len(raised) != 0 { panic("Missing item of the second hotfix") }
    """.replace("__JSON__", json.dumps(json.dumps(records, separators=(",", ":"))))
    if loader.count("return db") != 1:
        raise ValueError("loader.go")
    compile_engine(LIVE, loader.replace("return db", second + "return db"), spells)
    for spell in SPELLS:
        spells, n = re.subn(rf"(\{{ID: {spell}, Name: .*?RPPM: )([\d.]+)", lambda m: m[1] + str(float(m[2]) / 2), spells)
        if n != 1:
            raise ValueError(spell)
    cut = """halved := 0
    for _, x := range db.Items {
        switch x.Id {
        case __IDS__:
            for _, e := range x.ItemEffects {
                if p := e.GetProc(); p.GetPpm() > 0 {
                    p.ProcRate = &proto.ProcEffect_Ppm{Ppm: p.GetPpm() / 2}
                    halved++
                }
            }
        }
    }
    if halved != __N__ { panic("Missing weapon rate") }
    """.replace("__IDS__", ", ".join(map(str, WEAPONS))).replace("__N__", str(len(WEAPONS)))
    compile_engine(HALF, loader.replace("return db", second + cut + "return db"), spells)


if __name__ == "__main__":
    build()
