EAPI=8
inherit systemd

DESCRIPTION="Woodpecker CI agent (binary)"
HOMEPAGE="https://woodpecker-ci.org"
SRC_URI="amd64? ( https://github.com/woodpecker-ci/woodpecker/releases/download/v${PV}/woodpecker-agent_linux_amd64.tar.gz ) arm? ( https://github.com/woodpecker-ci/woodpecker/releases/download/v${PV}/woodpecker-agent_linux_arm.tar.gz ) arm64? ( https://github.com/woodpecker-ci/woodpecker/releases/download/v${PV}/woodpecker-agent_linux_arm64.tar.gz ) riscv? ( https://github.com/woodpecker-ci/woodpecker/releases/download/v${PV}/woodpecker-agent_linux_riscv64.tar.gz )"
S="${WORKDIR}"

LICENSE="Apache-2.0"
SLOT="0"
KEYWORDS="~amd64 ~arm ~arm64 ~riscv64"
IUSE=""
RESTRICT="strip"

RDEPEND="
	acct-group/woodpecker
	acct-user/woodpecker
	app-misc/ca-certificates
	app-containers/podman[rootless,seccomp,wrapper]
	app-containers/podman-compose[wrapper]
"

src_install() {
	dobin "woodpecker-agent"

	newinitd "${FILESDIR}/woodpecker-agent.initd" "woodpecker-agent"
	newconfd "${FILESDIR}/woodpecker-agent.confd" "woodpecker-agent"
	systemd_dounit "${FILESDIR}/woodpecker-agent.service"
	dodir /etc/woodpecker
	keepdir /var/lib/woodpecker
}

pkg_postinst() {
	elog "For rootless Podman, ensure /etc/subuid and /etc/subgid include:"
	elog "woodpecker:100000:65536"
	elog "Set DOCKER_HOST='unix:///run/user/$(id -u woodpecker)/podman/podman.sock'"
}
