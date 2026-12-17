"""Build alternative PPM assumptions without changing the engine checkout or production data."""

# ruff: noqa: E402
import json
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
import phase1_next as nxt

LOW = nxt.WORK / "low"
RATES = {278217: 1.97, 278461: 2.5, 278229: 1.96, 278304: 2.74}


def build():
    LOW.mkdir(exist_ok=True)
    files = {}
    for fname, spell, item in [("items_weapons", 1307315, 278229), ("items_trinkets", 1308128, 278304)]:
        path = nxt.ENGINE / f"sim/common/forever/{fname}.go"
        match = f"row := spelldata.MustFind({spell})"
        files[path] = (
            match,
            f"adjusted := *spelldata.MustFind({spell})\n adjusted.RPPM = {RATES[item]}\n row := &adjusted",
        )
    path = nxt.ENGINE / "sim/common/shared/shared_utils.go"
    match = "dpm := dpmForMask(character, source, ppm, trigger.ProcMask)"
    files[path] = (
        match,
        f"""if !source.isEnchant {{
            switch source.id {{
            case 278217: ppm = {RATES[278217]}
            case 278461: ppm = {RATES[278461]}
            }}
        }}
        {match}""",
    )
    overlay = {}
    for path, (match, replacement) in files.items():
        src = path.read_text(encoding="utf-8")
        if src.count(match) != 1:
            raise ValueError(path)
        out = LOW / path.name
        out.write_text(src.replace(match, replacement), encoding="utf-8")
        overlay[str(path)] = str(out)
    for name, target in [
        ("raid", "./cmd/wowsimcli"),
        ("batch", nxt.HERE / "aoe/phase1_pack.go"),
        ("route", nxt.HERE / nxt.sim.route.NATIVE),
    ]:
        config = nxt.sim.pack.read(nxt.WORK / ("route_overlay.json" if name == "route" else "pack.json"))
        config["Replace"].update(overlay)
        data = LOW / (name + ".json")
        data.write_text(json.dumps(config), encoding="utf-8")
        nxt.sim.pack.build_native(nxt.ENGINE, data, LOW / (name + ".exe"), target)
        print(name, flush=True)


if __name__ == "__main__":
    build()
