EAPI=8
inherit systemd

DESCRIPTION="Woodpecker CI cli (binary)"
HOMEPAGE="https://woodpecker-ci.org"
SRC_URI="amd64? ( https://github.com/woodpecker-ci/woodpecker/releases/download/v${PV}/woodpecker-cli_linux_amd64.tar.gz ) arm? ( https://github.com/woodpecker-ci/woodpecker/releases/download/v${PV}/woodpecker-cli_linux_arm.tar.gz ) arm64? ( https://github.com/woodpecker-ci/woodpecker/releases/download/v${PV}/woodpecker-cli_linux_arm64.tar.gz ) riscv? ( https://github.com/woodpecker-ci/woodpecker/releases/download/v${PV}/woodpecker-cli_linux_riscv64.tar.gz )"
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
"

src_install() {
	dobin "woodpecker-cli"
}
