"""Package the current addon and smoke-test the ZIP before putting it in dist/."""
import hashlib
import json
from pathlib import Path
import re
import subprocess
import sys
import tempfile
from zipfile import ZIP_DEFLATED, ZipFile, ZipInfo

from lupa.lua51 import LuaRuntime

BUILD = Path(__file__).resolve().parent
ROOT = BUILD.parent
sys.path.insert(0, str(BUILD))
from phases import CURRENT


def toc_modules(toc):
    return [line.strip().replace("\\", "/") for line in toc.splitlines()
            if line.strip() and not line.startswith("#")]


def release_files():
    settings = (ROOT / ".pkgmeta").read_text(encoding="utf-8")
    package = re.search(r"^package-as:\s*(\S+)", settings, re.M)[1]
    ignored = set(re.findall(r"^\s+- (\S+)\s*$", settings.partition("ignore:")[2], re.M))
    # Package tracked assets and every module explicitly loaded by the current TOC.
    paths = subprocess.check_output(["git", "ls-files", "--cached", "-z"], cwd=ROOT).decode("utf-8").split("\0")
    files = {}
    for name in filter(None, paths):
        path = Path(name)
        if path.parts[0] in ignored or any(part.startswith(".") for part in path.parts):
            continue
        if (ROOT / path).is_file():
            files[name] = (ROOT / path).read_bytes()
    for name in toc_modules(files[f"{package}.toc"].decode("utf-8-sig")):
        if name not in files:
            path = (ROOT / name).resolve()
            if not path.is_relative_to(ROOT) or path.suffix.lower() != ".lua":
                raise ValueError(f"Invalid addon module: {name}")
            files[name] = path.read_bytes()
    # Match the repository's LF-normalized Lua, TOC and licence files on every platform.
    for name in files:
        if Path(name).suffix.lower() in {".lua", ".toc", ".txt"}:
            files[name] = files[name].replace(b"\r\n", b"\n")
    return package, files


def check_zip(path, package, files, version):
    with ZipFile(path) as archive:
        expected = {f"{package}/{name}" for name in files}
        actual = [entry.filename for entry in archive.infolist() if not entry.is_dir()]
        if len(actual) != len(expected) or set(actual) != expected or archive.testzip():
            raise ValueError(f"{path.name}: incomplete or damaged release")
        for name, source in files.items():
            if archive.read(f"{package}/{name}") != source:
                raise ValueError(f"{name} differs from the release source")
        toc = archive.read(f"{package}/{package}.toc").decode("utf-8-sig")
        order = toc_modules(toc)
        raid_items = json.loads((BUILD / "corrections/raid_launch.json").read_text(encoding="utf-8"))["items"]
        for locale in ("enUS", "frFR"):
            lua = LuaRuntime(unpack_returned_tuples=True)
            stub = lua.execute((BUILD / "tests/wowstub.lua").read_text(encoding="utf-8"))
            stub.locale = locale
            ns = lua.table()
            load = lua.eval("function(src, path, addon, ns) assert(loadstring(src, path))(addon, ns) end")
            for name in order:
                load(archive.read(f"{package}/{name}").decode("utf-8-sig"), "@" + name, package, ns)
            stub.fire("ADDON_LOADED", package)
            stub.fire("PLAYER_LOGIN")
            ns.Browser.Open()
            ns.Browser.ShowRaids()
            view = ns.DungeonView.view
            if ns.Browser.state.page != "raids" or not view.raid or view.grid:
                raise ValueError(f"{locale}: the Raids tab did not open in the raid view")
            ns.SetOption(ns, "raidGrid", True)
            if not view.grid:
                raise ValueError(f"{locale}: the Raids tab did not switch to the item grid")
            if ns.Phase() != CURRENT or ns.data.meta.phase != CURRENT:
                raise ValueError(f"{locale}: unexpected default phase {ns.Phase()}")
            missing = [number for number in raid_items if ns.Raids.Drops(int(number)) is None]
            if missing:
                raise ValueError(f"{locale}: missing raid sources for items {missing}")
    print(f"{version}: {len(actual)} files, {len(order)} Lua modules, {len(raid_items)} raid items, enUS/frFR OK")


def main():
    package, files = release_files()
    toc = files[f"{package}.toc"].decode("utf-8-sig")
    version = re.search(r"^## Version:\s*(\S+)", toc, re.M)[1]
    notes = (ROOT / "docs/changelog.md").read_text(encoding="utf-8").partition("\n# Easy BIS ")[0].rstrip() + "\n"
    description = (ROOT / "docs/curseforge.md").read_bytes()
    if notes.splitlines()[0] != f"# Easy BIS {version}":
        raise ValueError("The changelog and TOC have different versions")
    dist = BUILD / "dist"
    dist.mkdir(exist_ok=True)
    target = dist / f"{package}-{version}.zip"
    with tempfile.TemporaryDirectory(dir=dist) as work:
        candidate = Path(work) / target.name
        with ZipFile(candidate, "w", ZIP_DEFLATED) as archive:
            for name, content in sorted(files.items()):
                entry = ZipInfo(f"{package}/{name}")
                entry.create_system = 3
                entry.external_attr = 0o100644 << 16
                archive.writestr(entry, content, compress_type=ZIP_DEFLATED)
        check_zip(candidate, package, files, version)
        candidate.replace(target)
    target.with_name(f"{target.stem}-changelog.md").write_text(notes, encoding="utf-8")
    target.with_name(f"{target.stem}-description.md").write_bytes(description)
    print(f"{target}\nSHA-256 {hashlib.sha256(target.read_bytes()).hexdigest()}")


if __name__ == "__main__":
    main()
