#!/usr/bin/env python3
"""Fetch configured RPM release assets into public/<arch>/ without repackaging."""
from __future__ import annotations

import hashlib
import json
import os
import re
import sys
import urllib.error
import urllib.request
from pathlib import Path
from urllib.parse import urlparse

import yaml

ROOT = Path(__file__).resolve().parents[1]
CONFIG_DIR = ROOT / "packages"
PUBLIC_DIR = ROOT / "public"
API_HEADERS = {
    "Accept": "application/vnd.github+json",
    "X-GitHub-Api-Version": "2022-11-28",
    "User-Agent": "peroxide9146-rpm-repository",
}


def request(url: str, token: str | None = None) -> bytes:
    headers = dict(API_HEADERS)
    if token:
        headers["Authorization"] = f"Bearer {token}"
    req = urllib.request.Request(url, headers=headers)
    with urllib.request.urlopen(req, timeout=90) as response:
        return response.read()


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def download(url: str, destination: Path, token: str | None = None) -> None:
    if urlparse(url).scheme != "https":
        raise ValueError(f"Refusing non-HTTPS download URL: {url}")
    headers = {"User-Agent": API_HEADERS["User-Agent"]}
    # GitHub release asset URLs are public; no token is needed for browser_download_url.
    req = urllib.request.Request(url, headers=headers)
    with urllib.request.urlopen(req, timeout=180) as response, destination.open("wb") as out:
        while True:
            chunk = response.read(1024 * 1024)
            if not chunk:
                break
            out.write(chunk)


def load_configs() -> list[dict]:
    configs = []
    for path in sorted(CONFIG_DIR.glob("*.yml")) + sorted(CONFIG_DIR.glob("*.yaml")):
        data = yaml.safe_load(path.read_text(encoding="utf-8"))
        if not isinstance(data, dict):
            raise ValueError(f"{path}: expected a YAML mapping")
        data["_config_path"] = str(path)
        configs.append(data)
    return configs


def github_release(repo: str, token: str | None) -> dict:
    url = f"https://api.github.com/repos/{repo}/releases/latest"
    return json.loads(request(url, token))


def process_package(config: dict, token: str | None) -> None:
    name = config["name"]
    source = config["source"]
    source_type = source["type"]
    verification = config.get("verification", {})
    method = verification.get("method", "github-digest")
    required = verification.get("required", True)
    asset_rules = config.get("assets", {})

    if not config.get("enabled", True):
        print(f"SKIP {name}: disabled")
        return

    if source_type == "github-release":
        repo = source["repository"]
        channel = source.get("channel", "stable")
        if channel != "stable":
            raise ValueError(f"{name}: only stable channel is currently supported")
        release = github_release(repo, token)
        assets = release.get("assets", [])
        for arch, pattern in asset_rules.items():
            matches = [a for a in assets if re.search(pattern, a["name"])]
            if len(matches) != 1:
                names = ", ".join(a["name"] for a in assets)
                raise ValueError(
                    f"{name}/{arch}: expected exactly one asset matching {pattern!r}; "
                    f"found {len(matches)}. Release assets: {names}"
                )
            asset = matches[0]
            digest = asset.get("digest") or ""
            if method == "github-digest":
                if not digest.startswith("sha256:"):
                    if required:
                        raise ValueError(f"{name}/{arch}: GitHub asset has no SHA-256 digest")
                    print(f"WARN {name}/{arch}: no GitHub SHA-256 digest")
                    expected = None
                else:
                    expected = digest.removeprefix("sha256:")
            else:
                raise ValueError(f"{name}: unsupported verification method {method!r}")
            destination_dir = PUBLIC_DIR / arch
            destination_dir.mkdir(parents=True, exist_ok=True)
            filename = Path(asset["name"]).name
            destination = destination_dir / filename
            download(asset["browser_download_url"], destination)
            actual = sha256_file(destination)
            if expected and actual.lower() != expected.lower():
                destination.unlink(missing_ok=True)
                raise ValueError(f"{name}/{arch}: SHA-256 mismatch for {filename}")
            (destination_dir / f".{name}.release.json").write_text(
                json.dumps({
                    "package": name,
                    "repository": repo,
                    "tag": release.get("tag_name"),
                    "asset": filename,
                    "sha256": actual,
                    "release_url": release.get("html_url"),
                }, indent=2) + "\n",
                encoding="utf-8",
            )
            print(f"OK {name}/{arch}: {release.get('tag_name')} -> {filename}")

    elif source_type == "direct-url":
        for arch, item in source["assets"].items():
            url = item["url"]
            expected = item["sha256"].lower()
            if not re.fullmatch(r"[0-9a-f]{64}", expected):
                raise ValueError(f"{name}/{arch}: direct-url requires a 64-character SHA-256")
            filename = Path(urlparse(url).path).name
            if not filename.endswith(".rpm"):
                raise ValueError(f"{name}/{arch}: URL must end in an RPM filename")
            destination_dir = PUBLIC_DIR / arch
            destination_dir.mkdir(parents=True, exist_ok=True)
            destination = destination_dir / filename
            download(url, destination)
            actual = sha256_file(destination)
            if actual.lower() != expected:
                destination.unlink(missing_ok=True)
                raise ValueError(f"{name}/{arch}: SHA-256 mismatch for {filename}")
            print(f"OK {name}/{arch}: {filename}")
    else:
        raise ValueError(f"{name}: unsupported source type {source_type!r}")


def main() -> int:
    token = os.environ.get("GITHUB_TOKEN")
    configs = load_configs()
    if not configs:
        raise SystemExit("No package definitions found in packages/")
    for config in configs:
        process_package(config, token)
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except (KeyError, TypeError, ValueError, urllib.error.URLError) as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        raise SystemExit(1)
