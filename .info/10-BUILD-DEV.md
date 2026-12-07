# Foundation development build

Status: prototype, not a release. Debian 13 amd64 live-build with Debian live installer; no unattended disk selection. See https://manpages.debian.org/trixie/live-build/lb_config.1.en.html and https://live-team.pages.debian.net/live-manual/html/live-manual/customizing-installer.en.html.

On an isolated Debian 13 VM, install live-build, debootstrap, xorriso, ca-certificates and debian-archive-keyring using apt. Clone the repository inside a Linux filesystem and run sudo bash build/iso-builder/build.sh. GitHub Actions also provides a manual development ISO job in an isolated disposable runner. The job uses a privileged Debian container solely for image construction; it is not a router runtime. Output: build/output, SHA256SUMS, boot report and package manifest if emitted. The suite is fixed to trixie; exact package versions and container digest are not pinned yet.

Live/installed image initially has no active DHCP server, no enabled forwarding, and no SSH service. The network renderer only outputs proposed networkd, nftables and Kea files, never applies them. DNS distribution, dynamic WAN conflict detection, actual apply, rollback, management access, live user security and installation tests remain open. A development live image is not suitable for an untrusted network. Do not manually enable forwarding or DHCP on a production network.

Local tests: python -m unittest discover -s tests -v. Preview: python networking/cardinal_network.py render networking/example.json. On Linux, cardinal-network interfaces lists links. The Python prototype is deliberately dependency-free for initial tests; Rust/Axum remains the intended production core.

Host FIONA: Ryzen 9 7950X, 32 GB RAM, about 1 TB free on A:, Hyper-V available, WSL has no installed distro, Rust absent, Python 3.12 and Node present. Existing Course-Test VM is untouched. No host routing, DHCP, firewall or disk changes. Linux build/test VM still to be created. Build recipe and CI are unverified until Linux build actually succeeds.
