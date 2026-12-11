EAPI=8
inherit systemd

DESCRIPTION="Woodpecker CI server (binary)"
HOMEPAGE="https://woodpecker-ci.org"
SRC_URI="amd64? ( https://github.com/woodpecker-ci/woodpecker/releases/download/v${PV}/woodpecker-server_linux_amd64.tar.gz ) arm64? ( https://github.com/woodpecker-ci/woodpecker/releases/download/v${PV}/woodpecker-server_linux_arm64.tar.gz ) riscv? ( https://github.com/woodpecker-ci/woodpecker/releases/download/v${PV}/woodpecker-server_linux_riscv64.tar.gz )"
S="${WORKDIR}"

LICENSE="Apache-2.0"
SLOT="0"
KEYWORDS="~amd64 ~arm64 ~riscv64"
IUSE="sqlite mysql postgresql nginx apache"
RESTRICT="strip"

RDEPEND="
	acct-group/woodpecker
	acct-user/woodpecker
	app-misc/ca-certificates
	|| ( www-apps/forgejo www-apps/gitea )
	sqlite? ( dev-db/sqlite:3 )
	mysql? ( dev-db/mysql )
	postgresql? ( dev-db/postgresql )
"

src_install() {
	dobin "woodpecker-server"

	newinitd "${FILESDIR}/woodpecker-server.initd" "woodpecker-server"
	newconfd "${FILESDIR}/woodpecker-server.confd" "woodpecker-server"
	systemd_dounit "${FILESDIR}/woodpecker-server.service"
	dodir /etc/woodpecker
	keepdir /var/lib/woodpecker
}
