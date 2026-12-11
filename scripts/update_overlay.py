#!/usr/bin/env python3

import json
import hashlib
import os
from pathlib import Path
import subprocess
import tempfile
from urllib.request import Request, urlopen


REPO_ROOT = Path(os.environ.get("WOODPECKER_OVERLAY_ROOT", os.getcwd()))
API_URL = "https://api.github.com/repos/woodpecker-ci/woodpecker/releases"
MAX_VERSIONS = 3
ARCH_MAP = {
    "amd64": "amd64",
    "arm": "arm",
    "arm64": "arm64",
    "riscv": "riscv64",
}
PKGS = ("server", "agent", "cli")
INITIFY_URL = (
    "https://raw.githubusercontent.com/goose121/initify/"
    "fa83de1aa5b5bd2477f0a0b86263c6c0d1339f0d/initify.pl"
)
INITIFY_SHA256 = "6ef7dec4c6a9a921d23fe67b8af15f3541627bd471063d7941def18277d6ebbc"
_INITIFY_SOURCE = None


def setup_accounts() -> None:
    """Create Gentoo account skeleton ebuilds."""
    group_dir = REPO_ROOT / "acct-group" / "woodpecker"
    user_dir = REPO_ROOT / "acct-user" / "woodpecker"
    group_dir.mkdir(parents=True, exist_ok=True)
    user_dir.mkdir(parents=True, exist_ok=True)

    (group_dir / "woodpecker-0.ebuild").write_text(
        'EAPI=8\ninherit acct-group\nACCT_GROUP_ID=404\n'
    )
    (user_dir / "woodpecker-0.ebuild").write_text(
        'EAPI=8\ninherit acct-user\nACCT_USER_ID=404\n'
        'ACCT_USER_GROUPS=( woodpecker )\n'
        'ACCT_USER_HOME="/var/lib/woodpecker"\n'
        'RDEPEND="acct-group/woodpecker"\n'
    )


def setup_service_files(pkg: str) -> None:
    """Create systemd units and initify-based OpenRC skeletons."""
    if pkg == "cli":
        return

    files_dir = REPO_ROOT / "dev-util" / f"woodpecker-{pkg}" / "files"
    files_dir.mkdir(parents=True, exist_ok=True)

    (files_dir / f"woodpecker-{pkg}.confd").write_text(
        f'# Configuration for woodpecker-{pkg}\n'
        'WOODPECKER_CONFIG_FILE="/etc/woodpecker/woodpecker.conf"\n'
    )
    unit = f'''[Unit]
Description=Woodpecker CI {pkg}
After=network-online.target
Wants=network-online.target

[Service]
Type=simple
User=woodpecker
Group=woodpecker
EnvironmentFile=-/etc/woodpecker/woodpecker-{pkg}.conf
ExecStart=/usr/bin/woodpecker-{pkg}
Restart=on-failure
RestartSec=5

[Install]
WantedBy=multi-user.target
'''
    unit_path = files_dir / f"woodpecker-{pkg}.service"
    unit_path.write_text(unit)
    initd_path = files_dir / f"woodpecker-{pkg}.initd"
    initd_path.write_text(convert_unit_to_openrc(unit, f"woodpecker-{pkg}"))


def convert_unit_to_openrc(unit: str, service_name: str) -> str:
    global _INITIFY_SOURCE
    if _INITIFY_SOURCE is None:
        request = Request(INITIFY_URL, headers={"User-Agent": "woodpecker-overlay"})
        with urlopen(request, timeout=30) as response:
            source = response.read()
        if hashlib.sha256(source).hexdigest() != INITIFY_SHA256:
            raise RuntimeError("Downloaded initify source failed its SHA-256 check")
        _INITIFY_SOURCE = source

    with tempfile.TemporaryDirectory(prefix="woodpecker-initify-") as directory:
        temp_dir = Path(directory)
        unit_path = temp_dir / f"{service_name}.service"
        unit_path.write_text(unit)
        converter = temp_dir / "initify.pl"
        converter.write_bytes(_INITIFY_SOURCE)
        subprocess.run(
            ["perl", str(converter), "--name", service_name, str(unit_path)],
            cwd=temp_dir,
            check=True,
            capture_output=True,
            text=True,
        )
        initd_path = temp_dir / service_name
        initd = initd_path.read_text()

    initd = initd.replace("pidfile=\n", "")
    initd = initd.replace(
        "#!/sbin/openrc-run\n",
        "#!/sbin/openrc-run\n"
        "# Converted with goose121/initify (MIT; see scripts/INITIFY-LICENSE).\n",
        1,
    )
    initd += f'''
command_user="woodpecker:woodpecker"
command_background=true
pidfile="/run/${{RC_SVCNAME}}.pid"
output_log="/var/log/{service_name}.log"
error_log="/var/log/{service_name}.log"
extra_started_commands="reload"

depend() {{
\tneed net
\tuse logger
}}

start_pre() {{
\tcheckpath -d -m 0750 -o woodpecker:woodpecker /var/lib/woodpecker
\tcheckpath -d -m 0750 -o woodpecker:woodpecker /var/log
\tcheckpath -f -m 0640 -o woodpecker:woodpecker "${{output_log}}"
}}

reload() {{
\tebegin "Reloading ${{RC_SVCNAME}}"
\tstart-stop-daemon --signal HUP --pidfile "${{pidfile}}"
\teend $?
}}
'''
    return initd


def gentoo_version(tag: str) -> str:
    if not tag.startswith("v"):
        raise ValueError(f"Unexpected Woodpecker release tag: {tag}")
    version = tag[1:]
    if not version or any(part in version for part in ("-", "+")):
        return version.replace("-", "_").replace("+", "_")
    return version


def get_ebuild_template(pkg: str, src_uri: str) -> str:
    iuse = "sqlite mysql postgresql nginx apache" if pkg == "server" else ""
    keywords = "~amd64 ~arm64 ~riscv64" if pkg == "server" else "~amd64 ~arm ~arm64 ~riscv64"
    content = f'''EAPI=8
inherit systemd

DESCRIPTION="Woodpecker CI {pkg} (binary)"
HOMEPAGE="https://woodpecker-ci.org"
SRC_URI="{src_uri}"
S="${{WORKDIR}}"

LICENSE="Apache-2.0"
SLOT="0"
KEYWORDS="{keywords}"
IUSE="{iuse}"
RESTRICT="strip"

RDEPEND="
\tacct-group/woodpecker
\tacct-user/woodpecker
\tapp-misc/ca-certificates
'''
    if pkg == "server":
        content += '\t|| ( www-apps/forgejo www-apps/gitea )\n'
        content += '\tsqlite? ( dev-db/sqlite:3 )\n'
        content += '\tmysql? ( dev-db/mysql )\n'
        content += '\tpostgresql? ( dev-db/postgresql )\n'
    elif pkg == "agent":
        content += '\tapp-containers/podman[rootless,seccomp,wrapper]\n'
        content += '\tapp-containers/podman-compose[wrapper]\n'

    content += '"\n\nsrc_install() {\n'
    content += f'\tdobin "woodpecker-{pkg}"\n'
    if pkg != "cli":
        content += f'''
\tnewinitd "${{FILESDIR}}/woodpecker-{pkg}.initd" "woodpecker-{pkg}"
\tnewconfd "${{FILESDIR}}/woodpecker-{pkg}.confd" "woodpecker-{pkg}"
\tsystemd_dounit "${{FILESDIR}}/woodpecker-{pkg}.service"
\tdodir /etc/woodpecker
\tkeepdir /var/lib/woodpecker
'''
    content += '}\n'

    if pkg == "agent":
        content += '''
pkg_postinst() {
\telog "For rootless Podman, ensure /etc/subuid and /etc/subgid include:"
\telog "woodpecker:100000:65536"
\telog "Set DOCKER_HOST='unix:///run/user/$(id -u woodpecker)/podman/podman.sock'"
}
'''
    return content


def update_ebuilds() -> None:
    headers = {
        "Accept": "application/vnd.github+json",
        "User-Agent": "woodpecker-gentoo-overlay",
    }
    if token := os.environ.get("GITHUB_TOKEN"):
        headers["Authorization"] = f"Bearer {token}"

    request = Request(API_URL, headers=headers)
    with urlopen(request, timeout=30) as response:
        releases = json.loads(response.read().decode())

    versions = []
    for release in releases:
        if release.get("draft") or release.get("prerelease"):
            continue
        tag = release["tag_name"]
        if tag.startswith("v") and "-" not in tag[1:] and "+" not in tag[1:]:
            versions.append(tag)
        if len(versions) == MAX_VERSIONS:
            break

    if not versions:
        raise RuntimeError("No stable Woodpecker releases found")

    for pkg in PKGS:
        setup_service_files(pkg)
        package_dir = REPO_ROOT / "dev-util" / f"woodpecker-{pkg}"
        package_dir.mkdir(parents=True, exist_ok=True)
        expected = set()

        for tag in versions:
            gentoo_ver = gentoo_version(tag)
            ebuild_name = f"woodpecker-{pkg}-{gentoo_ver}.ebuild"
            expected.add(ebuild_name)
            src_uri = " ".join(
                f"{gentoo_arch}? ( "
                f"https://github.com/woodpecker-ci/woodpecker/releases/download/"
                f"{tag}/woodpecker-{pkg}_linux_{release_arch}.tar.gz )"
                for gentoo_arch, release_arch in ARCH_MAP.items()
            )
            (package_dir / ebuild_name).write_text(
                get_ebuild_template(pkg, src_uri)
            )

        for path in package_dir.glob("woodpecker-*.ebuild"):
            if path.name not in expected:
                path.unlink()


if __name__ == "__main__":
    print("Initializing overlay account skeletons...")
    setup_accounts()
    print("Updating Woodpecker package ebuild templates...")
    update_ebuilds()
    print("Done.")
