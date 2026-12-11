"""Build a separate WoWSims executable with the selected local sensitivity model."""
from argparse import ArgumentParser
import json
import os
from pathlib import Path
import subprocess

BUILD = Path(__file__).resolve().parent


def build(go, checkout, model):
    dest = BUILD / "cache/raid-proc-logs-20261211"
    dest.mkdir(parents=True, exist_ok=True)
    overlay = dest / (model + "-sensitivity-overlay.json")
    file = "wowsims_" + model + "_sensitivity.go"
    mount = checkout / "sim/common/forever" / ("easybis_" + model + "_sensitivity.go")
    overlay.write_text(json.dumps({"Replace": {str(mount): str(BUILD / "tests" / file)}}), encoding="utf-8")
    temp = BUILD / "cache/wowsims-go-tmp"
    temp.mkdir(parents=True, exist_ok=True)
    env = dict(os.environ, GOARCH="amd64", GOAMD64="v2", CGO_ENABLED="0", GOTELEMETRY="off",
               GOCACHE=str(BUILD / "cache/wowsims-go-build"), GOTMPDIR=str(temp))
    subprocess.run([go, "-C", checkout, "build", "-tags", "with_db", "-trimpath", "-overlay", overlay,
                    "-o", dest / ("wowsim-" + model + "-sensitivity.exe"), "./cmd/wowsimcli"], env=env, check=True)


if __name__ == "__main__":
    cli = ArgumentParser(description=__doc__)
    cli.add_argument("go", type=Path)
    cli.add_argument("checkout", type=Path)
    cli.add_argument("model", choices=("weapon", "destiny", "soulrip"))
    args = cli.parse_args()
    build(args.go.resolve(), args.checkout.resolve(), args.model)
