#!/usr/bin/env python3
"""Fetch an official scrcpy release bundle and verify its GitHub SHA-256 digest."""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import platform
import shutil
import sys
import tarfile
import tempfile
import urllib.error
import urllib.request
import zipfile
from pathlib import Path, PurePosixPath

REPOSITORY = "Genymobile/scrcpy"
API = f"https://api.github.com/repos/{REPOSITORY}/releases"


def asset_for(system: str, machine: str, version: str) -> str:
    arch = machine.lower()
    if system == "Windows":
        suffix = {"amd64": "win64", "x86_64": "win64", "arm64": "winarm64", "aarch64": "winarm64", "x86": "win32"}.get(arch)
        extension = "zip"
    elif system == "Darwin":
        suffix = {"amd64": "macos-x86_64", "x86_64": "macos-x86_64", "arm64": "macos-aarch64", "aarch64": "macos-aarch64"}.get(arch)
        extension = "tar.gz"
    elif system == "Linux":
        suffix = {"amd64": "linux-x86_64", "x86_64": "linux-x86_64"}.get(arch)
        extension = "tar.gz"
    else:
        suffix, extension = None, ""
    if not suffix:
        raise RuntimeError(f"No official scrcpy binary bundle is configured for {system}/{machine}.")
    return f"scrcpy-{suffix}-{version}.{extension}"


def request_json(url: str) -> dict:
    request = urllib.request.Request(
        url,
        headers={"Accept": "application/vnd.github+json", "User-Agent": "PANDA-MIRROR-build"},
    )
    with urllib.request.urlopen(request, timeout=30) as response:
        return json.load(response)


def download(url: str, destination: Path) -> None:
    request = urllib.request.Request(url, headers={"User-Agent": "PANDA-MIRROR-build"})
    with urllib.request.urlopen(request, timeout=90) as response, destination.open("wb") as target:
        shutil.copyfileobj(response, target)


def safe_member_path(root: Path, member_name: str) -> Path:
    relative = PurePosixPath(member_name)
    if relative.is_absolute() or any(part in ("", ".", "..") for part in relative.parts):
        raise RuntimeError(f"Unsafe archive path: {member_name}")
    destination = root.joinpath(*relative.parts)
    if root.resolve() not in destination.resolve().parents and destination.resolve() != root.resolve():
        raise RuntimeError(f"Archive entry escapes the destination: {member_name}")
    return destination


def extract_zip(archive: Path, destination: Path) -> None:
    with zipfile.ZipFile(archive) as source:
        for item in source.infolist():
            path = safe_member_path(destination, item.filename)
            if item.is_dir():
                path.mkdir(parents=True, exist_ok=True)
            else:
                path.parent.mkdir(parents=True, exist_ok=True)
                with source.open(item) as source_file, path.open("wb") as target:
                    shutil.copyfileobj(source_file, target)


def extract_tar(archive: Path, destination: Path) -> None:
    with tarfile.open(archive, "r:gz") as source:
        for item in source.getmembers():
            path = safe_member_path(destination, item.name)
            if item.isdir():
                path.mkdir(parents=True, exist_ok=True)
            elif item.isfile():
                path.parent.mkdir(parents=True, exist_ok=True)
                stream = source.extractfile(item)
                if stream is None:
                    raise RuntimeError(f"Could not read archive entry: {item.name}")
                with stream, path.open("wb") as target:
                    shutil.copyfileobj(stream, target)
                if item.mode & 0o111:
                    path.chmod(path.stat().st_mode | 0o111)
            else:
                raise RuntimeError(f"Unsupported special archive entry: {item.name}")


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--version", default="v5.2", help="scrcpy release tag to bundle")
    parser.add_argument("--output", type=Path, default=Path("panda_mirror/vendor/runtime"))
    args = parser.parse_args()
    name = asset_for(platform.system(), platform.machine(), args.version)
    release = request_json(f"{API}/tags/{args.version}")
    asset = next((item for item in release.get("assets", []) if item.get("name") == name), None)
    if not asset or not asset.get("browser_download_url"):
        raise RuntimeError(f"Release {args.version} does not contain {name}.")
    digest = asset.get("digest", "")
    if not digest.startswith("sha256:"):
        raise RuntimeError(f"GitHub did not publish a SHA-256 digest for {name}; refusing it.")

    args.output.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="panda-mirror-runtime-") as temp_name:
        temp = Path(temp_name)
        archive = temp / name
        download(asset["browser_download_url"], archive)
        actual = hashlib.sha256(archive.read_bytes()).hexdigest()
        if actual.lower() != digest.removeprefix("sha256:").lower():
            raise RuntimeError(f"SHA-256 mismatch for {name}; refusing the downloaded runtime.")

        extracted = temp / "extracted"
        extracted.mkdir()
        if name.endswith(".zip"):
            extract_zip(archive, extracted)
        else:
            extract_tar(archive, extracted)
        scrcpy_name = "scrcpy.exe" if platform.system() == "Windows" else "scrcpy"
        adb_name = "adb.exe" if platform.system() == "Windows" else "adb"
        files = list(extracted.rglob(scrcpy_name)), list(extracted.rglob(adb_name))
        if not files[0] or not files[1]:
            raise RuntimeError(
                "The verified upstream archive did not include both scrcpy and ADB; "
                "no partial runtime was staged."
            )
        staged = temp / "runtime"
        shutil.copytree(extracted, staged)
        license_files = [
            item for item in extracted.rglob("*")
            if item.is_file() and item.name.lower() in {"license", "license.txt", "copying", "notice", "notice.txt"}
        ]
        if license_files:
            (staged / "UPSTREAM_LICENSES.txt").write_text(
                "\n\n".join(
                    f"--- {item.relative_to(extracted)} ---\n{item.read_text(encoding='utf-8', errors='replace')}"
                    for item in license_files
                ),
                encoding="utf-8",
            )
        if args.output.exists():
            shutil.rmtree(args.output)
        shutil.copytree(staged, args.output)
        (args.output / "source.json").write_text(
            json.dumps(
                {
                    "repository": f"https://github.com/{REPOSITORY}",
                    "tag": args.version,
                    "asset": name,
                    "sha256": actual,
                },
                indent=2,
            ),
            encoding="utf-8",
        )
    print(f"Verified and staged {name} (sha256:{actual}) at {args.output}")
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except (OSError, urllib.error.URLError, zipfile.BadZipFile, tarfile.TarError, RuntimeError) as error:
        print(f"Runtime staging failed: {error}", file=sys.stderr)
        raise SystemExit(1)
