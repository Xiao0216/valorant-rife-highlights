"""Fetch and verify the upstream Windows release. No admin or pip needed."""
from pathlib import Path
import argparse
import hashlib
import os
import shutil
import subprocess
import tempfile
import zipfile

RELEASE = "rife-ncnn-vulkan-20221029-windows"
URL = f"https://github.com/nihui/rife-ncnn-vulkan/releases/download/20221029/{RELEASE}.zip"
DIGEST = "d8e4d772d26cd8006ef0ad0bc82eb191b53c68677d1ae2f42506d74cbbbea606"
DEFAULT = Path(os.getenv("LOCALAPPDATA", Path.home())) / "valorant-rife" / RELEASE
FILES = ["rife-ncnn-vulkan.exe", "vcomp140.dll", "rife-v4.6/flownet.bin",
         "rife-v4.6/flownet.param", "LICENSE", "README.md"]


def install(target, archive=None):
    if target.exists():
        raise ValueError(f"{target} already exists. Use --rife-dir with the renderer or choose a fresh --dest.")
    target.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=target.parent) as tmp:
        if not archive:
            archive = Path(tmp) / "release.zip"
            subprocess.run(["curl.exe", "-fL", "--retry", "2", "--proto", "=https",
                            "--max-time", "600", "-o", str(archive), URL], check=True)
        sha = hashlib.sha256()
        with archive.open("rb") as f:
            for buf in iter(lambda: f.read(1024 * 1024), b""):
                sha.update(buf)
        if sha.hexdigest() != DIGEST:
            raise ValueError("Unexpected RIFE ZIP hash. Nothing installed.")
        stage = Path(tmp) / "runtime"
        with zipfile.ZipFile(archive) as z:
            for name in FILES:
                path = stage / name
                path.parent.mkdir(exist_ok=True, parents=True)
                with z.open(f"{RELEASE}/{name}") as src, path.open("xb") as out:
                    shutil.copyfileobj(src, out)
        stage.rename(target)
    print(target)


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--dest", type=Path, default=DEFAULT)
    cli.add_argument("--archive", type=Path, help="Use a local upstream ZIP without downloading.")
    opts = cli.parse_args()
    try:
        install(opts.dest.resolve(), opts.archive)
    except (ValueError, OSError, zipfile.BadZipFile, subprocess.CalledProcessError) as error:
        cli.error(str(error))
