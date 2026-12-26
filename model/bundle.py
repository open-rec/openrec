#!/usr/bin/env python3
"""Package or install the distribution's optional bootstrap artifacts."""
import argparse
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile
import zipfile

MODEL = Path(__file__).resolve().parent
ROOT = MODEL.parent
MANIFEST = "default.manifest.json"
VERSION = (ROOT / "VERSION").read_text().strip()
NAME = f"openrec-model-{VERSION}.zip"

sys.path.insert(0, str(ROOT.parent / "rec-algorithm"))
from tool.check_default_artifacts import OPTIONAL, REQUIRED, sha256, valid


def validate(directory):
    if not valid(ROOT / "data/test", directory):
        raise ValueError("bundle does not match the sample data, feature catalog or output hashes")
    record = json.loads((directory / MANIFEST).read_text())
    expected = json.loads((ROOT / "release/openrec.json").read_text())["contracts"]["bootstrap_artifacts"]
    if record["build_version"] != expected:
        raise ValueError("bundle build version differs from the distribution contract")
    subprocess.run([sys.executable, str(MODEL / "feature/catalog/validate_catalog.py"),
                    "--model-root", str(directory)], check=True)
    return [MANIFEST, *sorted(record["outputs"])]


def pack(directory, output):
    names = validate(directory)
    output.mkdir(parents=True, exist_ok=True)
    archive = output / NAME
    with tempfile.TemporaryDirectory(dir=output) as tmp:
        staged = Path(tmp) / NAME
        with zipfile.ZipFile(staged, "w", zipfile.ZIP_DEFLATED, compresslevel=3) as bundle:
            for name in names:
                bundle.write(directory / name, name)
        digest = sha256(staged)
        staged.replace(archive)
    archive.with_suffix(".sha256").write_text(f"{digest}  {NAME}\n")
    print(f"Packaged {len(names) - 1} artifacts in {archive}")


def install(archive, directory):
    expected = archive.with_suffix(".sha256").read_text().split()
    if expected != [sha256(archive), archive.name]:
        raise ValueError("model archive checksum or filename mismatch")
    directory.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=directory, prefix=".bundle-") as tmp:
        stage = Path(tmp)
        with zipfile.ZipFile(archive) as bundle:
            names = bundle.namelist()
            allowed = {MANIFEST, *REQUIRED, *OPTIONAL}
            if (len(set(names)) != len(names) or set(names) - allowed
                    or not {MANIFEST, *REQUIRED}.issubset(names)):
                raise ValueError("unexpected, duplicate or missing model archive entries")
            for name in names:
                path = stage / name
                path.parent.mkdir(parents=True, exist_ok=True)
                with bundle.open(name) as src, path.open("xb") as dest:
                    shutil.copyfileobj(src, dest)
        if set(names) != set(validate(stage)):
            raise ValueError("archive and manifest disagree")
        current = directory / MANIFEST
        if (current.is_file() and current.read_bytes() == (stage / MANIFEST).read_bytes()
                and valid(ROOT / "data/test", directory)):
            print("Identical model bundle already installed")
            return
        # Keep existing training runs, custom datasets and local edits intact.
        targets = ["rank", "recall", MANIFEST]
        for name in targets:
            if os.path.lexists(directory / name):
                raise ValueError(f"{directory / name} exists. Select an empty --model-root")
        for name in targets:
            (stage / name).rename(directory / name)
    print(f"Installed {archive.name} in {directory}")


def download(directory):
    if not re.fullmatch(r"\d+\.\d+\.\d+", VERSION):
        raise ValueError("download requires a stable distribution. Use install or build locally")
    url = f"https://github.com/open-rec/openrec/releases/download/v{VERSION}"
    with tempfile.TemporaryDirectory() as tmp:
        archive = Path(tmp) / NAME
        for path in (archive.with_suffix(".sha256"), archive):
            subprocess.run(["curl", "-fsSL", "--proto", "=https", "--retry", "2",
                            "-o", str(path), f"{url}/{path.name}"], check=True)
        install(archive, directory)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--model-root", type=Path, default=os.getenv("OPENREC_MODEL_ROOT") or MODEL)
    commands = parser.add_subparsers(required=True, dest="command")
    commands.add_parser("pack").add_argument("--output", type=Path, default=ROOT / "dist")
    commands.add_parser("install").add_argument("archive", type=Path)
    commands.add_parser("download")
    args = parser.parse_args()
    subprocess.run([sys.executable, str(MODEL / "feature/catalog/publish_catalog.py"), "--check"],
                   check=True)
    if args.command == "pack":
        pack(args.model_root, args.output)
    elif args.command == "install":
        install(args.archive, args.model_root)
    else:
        download(args.model_root)


if __name__ == "__main__":
    try:
        main()
    except (ValueError, OSError, zipfile.BadZipFile, subprocess.CalledProcessError) as error:
        sys.exit(f"model bundle: {error}")
