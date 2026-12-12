"""Local and Nix builds use the same verified, data-only extraction rules."""
import argparse
import hashlib
import json
from pathlib import Path
import shutil
import subprocess
import tarfile
import tempfile


def wanted(name, path):
    if name == "utf8":
        return path in {"lutf8lib.c", "unidata.h", "LICENSE"}
    if path in {"LICENSE.md", "manifest.xml", "src/Launch.lua",
                "src/GameVersions.lua", "src/HeadlessWrapper.lua", "src/_SimpleGraphic.def.lua"}:
        return True
    if path == "runtime/lua/socket.lua":
        return False
    return path.startswith(("src/Modules/", "src/Data/", "src/Classes/",
                            "src/TreeData/", "runtime/lua/")) and path.endswith((".lua", ".json"))


def prepare(name, source, archive):
    if not archive.exists():
        archive.parent.mkdir(parents=True, exist_ok=True)
        with tempfile.TemporaryDirectory(dir=archive.parent) as tmp:
            download = Path(tmp) / "download"
            subprocess.run(["curl", "-q", "--proto", "=https", "-fsSL", "--retry", "2",
                            "--max-time", "600", "-o", download, source["url"]], check=True)
            download.replace(archive)
    with archive.open("rb") as f:
        if hashlib.file_digest(f, "sha256").hexdigest() != source["sha256"]:
            raise SystemExit(f"Wrong SHA-256 for {name}. Discard the cached archive and verify the pin.")
        f.seek(0)
        target = Path("build", name)
        with tempfile.TemporaryDirectory(dir="build") as tmp, tarfile.open(fileobj=f, mode="r|gz") as tar:
            for entry in tar:
                path = entry.name.partition("/")[2]
                if not entry.isfile() or ".." in Path(path).parts or not wanted(name, path):
                    continue
                dst = Path(tmp) / path
                dst.parent.mkdir(parents=True, exist_ok=True)
                with tar.extractfile(entry) as src, dst.open("xb") as out:
                    shutil.copyfileobj(src, out)
            if target.exists():
                shutil.rmtree(target)
            Path(tmp).replace(target)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("name", choices=["engine", "utf8"])
    parser.add_argument("archive", type=Path)
    args = parser.parse_args()
    prepare(args.name, json.loads(Path("sources.json").read_text())[args.name], args.archive)
