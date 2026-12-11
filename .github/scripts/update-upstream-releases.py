#!/usr/bin/env python3
"""Prepare Woodpecker release candidate ebuilds."""

import hashlib
import importlib.util
import json
import os
import re
from pathlib import Path
from urllib.error import HTTPError
from urllib.request import Request, urlopen


ROOT = Path(__file__).resolve().parents[2]
STATE_FILE = ROOT / ".github" / "woodpecker-release-state.json"
REPOSITORY = "woodpecker-ci/woodpecker"
VERSION_RE = re.compile(r"v(?P<version>[0-9]+(?:\.[0-9]+)+)\Z")
EBUILD_RE = re.compile(
    r"(?P<package>woodpecker-(?:server|agent|cli))-(?P<version>[0-9]+(?:\.[0-9]+)+)\.ebuild\Z"
)
ARCH_MAP = {
    "amd64": "amd64",
    "arm": "arm",
    "arm64": "arm64",
    "riscv64": "riscv64",
}


def fetch_json(url: str) -> dict:
    headers = {
        "Accept": "application/vnd.github+json",
        "User-Agent": "woodpecker-overlay-release-tracker",
    }
    if token := os.environ.get("GITHUB_TOKEN"):
        headers["Authorization"] = f"Bearer {token}"
    request = Request(url, headers=headers)
    try:
        with urlopen(request, timeout=120) as response:
            return json.loads(response.read())
    except HTTPError as error:
        raise RuntimeError(f"Unable to read {url}: {error}") from error


def release_for(repository: str = REPOSITORY) -> tuple[str, str, dict[str, dict]]:
    release = fetch_json(
        f"https://api.github.com/repos/{repository}/releases/latest"
    )
    tag = release.get("tag_name", "")
    match = VERSION_RE.fullmatch(tag)
    if not match:
        raise ValueError(f"{repository} has an unsupported release tag: {tag!r}")
    assets = {
        asset["name"]: asset
        for asset in release.get("assets", [])
        if asset.get("name")
    }
    return tag, match.group("version"), assets


def load_overlay_templates():
    script = ROOT / "scripts" / "update_overlay.py"
    spec = importlib.util.spec_from_file_location("update_overlay", script)
    if spec is None or spec.loader is None:
        raise RuntimeError(f"Unable to load {script}")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    module.REPO_ROOT = ROOT
    return module


def package_ebuilds(package_dir: Path, package: str) -> list[tuple[tuple[int, ...], Path]]:
    result = []
    for path in package_dir.glob(f"{package}-*.ebuild"):
        match = EBUILD_RE.fullmatch(path.name)
        if match and match.group("package") == package:
            result.append(
                (
                    tuple(int(part) for part in match.group("version").split(".")),
                    path,
                )
            )
    return sorted(result)


def manifest_line(filename: str, contents: bytes) -> str:
    return (
        f"DIST {filename} {len(contents)} BLAKE2B "
        f"{hashlib.blake2b(contents, digest_size=64).hexdigest()} "
        f"SHA512 {hashlib.sha512(contents).hexdigest()}"
    )


def fetch_asset(asset: dict) -> bytes:
    request = Request(
        asset["browser_download_url"],
        headers={"User-Agent": "woodpecker-overlay-release-tracker"},
    )
    with urlopen(request, timeout=240) as response:
        return response.read()


def write_github_outputs(changed: bool, atoms: list[str]) -> None:
    output = os.environ.get("GITHUB_OUTPUT")
    if output:
        with Path(output).open("a") as stream:
            stream.write(f"changed={'true' if changed else 'false'}\n")
            stream.write(f"atoms={' '.join(atoms)}\n")


def write_summary(rows: list[tuple[str, str, str]]) -> None:
    summary = os.environ.get("GITHUB_STEP_SUMMARY")
    if not summary:
        return
    lines = [
        "## Woodpecker upstream release check",
        "",
        "| Package | Latest release | Handling |",
        "| --- | --- | --- |",
    ]
    lines.extend(f"| `{package}` | `{tag}` | {handling} |" for package, tag, handling in rows)
    with Path(summary).open("a") as stream:
        stream.write("\n".join(lines) + "\n")


def main() -> None:
    tag, version, assets = release_for()
    previous = json.loads(STATE_FILE.read_text()) if STATE_FILE.exists() else {}
    current = {REPOSITORY: tag}
    templates = load_overlay_templates()
    templates.setup_accounts()
    atoms = []
    rows = []

    for package_name in ("server", "agent", "cli"):
        package = f"woodpecker-{package_name}"
        package_dir = ROOT / "dev-util" / package
        package_dir.mkdir(parents=True, exist_ok=True)
        templates.setup_service_files(package_name)

        existing = package_ebuilds(package_dir, package)
        latest_version = existing[-1][0] if existing else (0,)
        candidate_version = tuple(int(part) for part in version.split("."))
        if candidate_version <= latest_version:
            rows.append((package, tag, "already packaged"))
            continue

        src_uri_parts = []
        manifest_records = {}
        for gentoo_arch, release_arch in ARCH_MAP.items():
            filename = f"{package}_linux_{release_arch}.tar.gz"
            asset = assets.get(filename)
            if asset is None:
                continue
            src_uri_parts.append(
                f"{gentoo_arch}? ( "
                f"https://github.com/{REPOSITORY}/releases/download/"
                f"v${{PV}}/{filename} )"
            )
            manifest_records[filename] = manifest_line(
                filename, fetch_asset(asset)
            )
        if not src_uri_parts:
            raise RuntimeError(f"{tag} publishes no Linux assets for {package}")
        src_uri = " ".join(src_uri_parts)
        ebuild_path = package_dir / f"{package}-{version}.ebuild"
        ebuild_path.write_text(
            templates.get_ebuild_template(package_name, src_uri)
        )

        manifest_path = package_dir / "Manifest"
        manifest_path.write_text(
            "\n".join(manifest_records[name] for name in sorted(manifest_records)) + "\n"
        )

        atoms.append(f"dev-util/{package}")
        rows.append((package, tag, f"candidate ebuild `{ebuild_path.relative_to(ROOT)}`"))
        print(f"Prepared {ebuild_path.relative_to(ROOT)} from {tag}")

    state_changed = current != previous
    if state_changed:
        STATE_FILE.write_text(json.dumps(current, indent=2, sort_keys=True) + "\n")
    write_summary(rows)
    write_github_outputs(state_changed or bool(atoms), sorted(set(atoms)))


if __name__ == "__main__":
    main()
