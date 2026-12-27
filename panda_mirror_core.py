from __future__ import annotations

import re
from urllib.parse import urlparse


def parse_devices(output: str) -> list[tuple[str, str]]:
    devices = []
    for line in output.splitlines():
        fields = line.split()
        if len(fields) >= 2 and fields[1] in {"device", "unauthorized", "offline"}:
            devices.append((fields[0], fields[1]))
    return devices


def valid_endpoint(host: str, port: str) -> str:
    host = host.strip()
    port = port.strip()
    if not re.fullmatch(r"[A-Za-z0-9.-]+|\[[0-9A-Fa-f:]+\]", host):
        raise ValueError("Enter a valid device IP address or host name.")
    if not port.isdecimal() or not 1 <= int(port) <= 65535:
        raise ValueError("Enter a port between 1 and 65535.")
    return f"{host}:{int(port)}"


def is_valid_saved_endpoint(endpoint: str) -> bool:
    match = re.fullmatch(r"(.+):(\d{1,5})", endpoint)
    if not match:
        return False
    try:
        valid_endpoint(match.group(1), match.group(2))
    except ValueError:
        return False
    return True


def version_key(version: str) -> tuple[int, ...]:
    match = re.search(r"\d+(?:\.\d+)*", version)
    return tuple(int(part) for part in match.group(0).split(".")) if match else (0,)


def release_asset_for(assets: list, system: str, machine: str) -> dict | None:
    arch = machine.lower()
    if system == "Windows" and arch in {"amd64", "x86_64"}:
        ending = "-win-x64.exe"
    elif system == "Darwin" and arch in {"arm64", "aarch64"}:
        ending = "-macos-ARM64.dmg"
    elif system == "Darwin" and arch in {"amd64", "x86_64"}:
        ending = "-macos-X64.dmg"
    elif system == "Linux" and arch in {"amd64", "x86_64"}:
        ending = "-linux-X64.tar.gz"
    else:
        return None
    return next(
        (
            item
            for item in assets
            if isinstance(item, dict)
            and isinstance(item.get("name"), str)
            and item["name"].endswith(ending)
        ),
        None,
    )


def is_verified_release_asset(asset: dict) -> bool:
    name = asset.get("name")
    download_url = asset.get("browser_download_url")
    digest = asset.get("digest")
    size = asset.get("size")
    return (
        isinstance(name, str)
        and re.fullmatch(r"[A-Za-z0-9._-]+", name) is not None
        and isinstance(download_url, str)
        and urlparse(download_url).scheme == "https"
        and urlparse(download_url).hostname == "github.com"
        and isinstance(digest, str)
        and re.fullmatch(r"sha256:[0-9a-fA-F]{64}", digest) is not None
        and isinstance(size, int)
        and 1 <= size <= 250 * 1024 * 1024
    )
