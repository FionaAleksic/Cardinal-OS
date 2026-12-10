# Entwicklungsstatus

**Stand:** 2026-12-07
**Version:** v0.1.0-dev - Foundation
**Phase:** P01/P02/P03 begonnen, keine Releasefreigabe.

| Paket | Status |
|---|---|
| P01 Entwicklungsumgebung | Host und Git geprÃ¼ft, Linux-VM und Rust fehlen |
| P02 Basissystem | Build-Rezept und Installer-Integration vorbereitet; ISO noch nicht gebaut |
| P03 Netzwerkkern | Offline-Renderer und Link-Discovery implementiert; noch kein aktiver Router |
| P04 Firewall | nftables-Entwurf mit Default-Deny/NAT; Apply und Rollback fehlen |
| P05 Core und WebUI | Offen |
| P06 Konsole | Read-only CLI-Prototyp; weitere Funktionen offen |
| P07 Integration | 3 lokale Unit-Test-Methoden bestanden (inkl. 12 ungÃ¼ltiger Varianten); Bash-Syntax beider Skripte bestanden; keine Linux-/Boot-Tests |

## Naechster Schritt
Linux-Build/CI ausfÃ¼hren, ISO- und Installerfehler beheben, isolierte Hyper-V-Testumgebung anlegen und Boot/Installation prÃ¼fen. Danach sichere persistente Apply-Logik, DNS/DHCP und HTTPS-Management.

## Risiken / Blocker
Keine Linux-Distribution in WSL; lokale Debian-VM fehlt. Kein ISO-Artefakt, keine Ventoy-Freigabe. Die erzeugten Konfigurationen werden noch nicht von nftables/Kea im Zielsystem geprÃ¼ft. Keine produktive Netzwerkkonfiguration verÃ¤ndert. Details: 10-BUILD-DEV.md.

## Lab / Build-Integration
Hyper-V-Labor mit R01, U01, C01 und zwei privaten Switches angelegt. ISO-Build auf GitHub Actions fuer Feature-Branch-Pushes aktiviert. ISO-Ergebnis und Boot-Tests noch offen. Siehe 11-LAB.md.

## NL0442 first boot test - 2026-12-07
- User screenshot confirms ISO boot menu and kernel/userspace startup to custom CARDINAL OS console banner.
- Original boot menu still uses Debian branding; customization pending.
- Live session automatic login for user failed with Authentication failure.
- Likely root cause: live-config recommends user-setup, absent from explicit package list while apt-recommends is disabled. Debian Live Manual confirms user-setup is needed for live user creation: https://live-team.pages.debian.net/live-manual/html/live-manual/customizing-package-installation.en.html
- Fix: explicitly install user-setup and require it in built package manifest before publication. Version 0.1.0-dev.1 is separate from original release. Live credentials are for isolated live mode only, not production authentication.
- CI build and prerelease publication configured; successful login and installation still require retest on NL0442. No changes made to NL0442 VM or production network.

## NL0442 - Testbericht 2026-12-07
- Screenshot mit v0.1.0-dev und Authentication failure erneut erhalten. Hyper-V-DVD verweist auf CARDINAL-OS-v0.1.0-dev-amd64.iso; SHA256 EA38F4E6CAA342B36E0D612BBC75AAB48B72EA11355B8EC55DCBBFC43639D501 entspricht eindeutig dem alten GitHub-Release.
- v0.1.0-dev.1 ist veroeffentlicht und hat SHA256 5AF796D0194DC1C670E776730FCFACB2557785F6A69369FF17AA9449F895DF65. Live-Login-Test dieser Version weiterhin offen. Keine Aenderung an der VM vorgenommen.

## Branding preview
NL0442 dev.1 live login confirmed by screenshot. Branding preview dev.2 implemented; CI and runtime retest pending. See 13-BRANDING.md.


## v0.1.3-dev - NL0442 retest 2026-12-07
- Screenshots confirm v0.1.0-dev.2 branded boot menu and successful live automatic login.
- Reported issues: blurry/pixelated boot graphic, hostname cardinals instead of cardinal, old prerelease numbering.
- Root cause of graphic quality: 480x360 WebP expanded to 800x600 in prior recipe.
- New native 1600x1200 GRUB artwork, 640x480 BIOS version, firmware mode fallbacks; geometric reconstruction of approved look, not pixel-identical.
- Hostname/OS-ID cardinal in image, boot arguments and live config. Version 0.1.3-dev.
- CI checks verify actual embedded artwork resolution and filesystem identity. New ISO and runtime testing pending.

## v0.1.4-dev - CARDINAL Setup
- User confirmed v0.1.3-dev boot artwork looks good, hostname cardinal, automatic login and console start successful on NL0442.
- Implemented local interactive console and first-run wizard: Ethernet interface inventory (name, MAC, carrier, observed IPv4), distinct WAN/LAN assignment, LAN IPv4 and DHCP pool validation, overlap detection against observed WAN, draft save with explicit confirmation, draft validation, read-only route/system diagnostics and rendered config preview.
- No network activation, no forwarding or DHCP enabled. Draft lives at ~/.config/cardinal/draft.json and is volatile in ordinary live mode. No root privileges required; installer and persistent system config planned for next work.
- Local tests cover invalid/missing/changed NICs, pool validation, overlap, save/cancel and discovery. Actual boot and interactive live setup in v0.1.4-dev pending.
- No changes on NL0442 or existing networks. CI builds versioned prerelease.

## v0.1.5-dev - Graphical installer
- NL0442 screenshot shows the previous text Debian Installer language screen. User requests a graphical installer consistent with CARDINAL.
- Primary installer entry now uses the real graphical GTK Debian Installer, branded navy/gold with a versioned 800x75 native banner. Custom Clearlooks GTK 2 palette; existing dark accessibility theme and text fallback retained.
- Uses upstream Debian Installer disk/partition and user account workflow. No automatic disk selection, formatting, password preseeding or routing changes. Live console remains unchanged.
- Actual final ISO graphical initrd is inspected by CI for assets, graphical kernel and boot menu entry. Runtime GUI, installation to disk, installed-system account and reboot remain to be tested.

## v0.1.5-dev build #8 correction
ISO construction succeeded; post-build installer menu check failed due to split GRUB configuration. Corrected verification and added regression tests. No release published in failed run. New CI result pending.

## v0.1.6-dev - CARDINAL CONTROL preview
- User confirmed v0.1.5-dev installed boot/login on NL0442. User-selected installed hostname CardinalRouter is retained, not overridden.
- Implemented installed GRUB navy/gold theme with existing native artwork, ASCII pre/post-login branding, dynamic management status in issue.d and read-only dashboard.
- Explicit local management NIC selection required; persists name/MAC. No listener by default or on live system. HTTP only, isolated trusted LAN, no authentication or configuration controls; selected interface IPv4 only and same-subnet peer checks. No forwarding, DHCP or firewall activation.
- New ISO and installed-system runtime validation pending.

## v0.1.7-dev
- User requested management setup during installer and feature parity in live mode, first non-loopback Ethernet interface and DHCP as defaults.
- Installer adds explicit management interface/mode/isolated LAN confirmation at finish-install, preseed hostname cardinal (DHCP-provided hostname may override), preserves existing installer IP settings. Live first local login prompts same management selection, manual retry cardinal-management setup.
- DHCP via ifupdown/dhcpcd-base; no duplicate DHCP client; existing configured interfaces retain their settings. Static IPv4 possible in native installer or live wizard for new interfaces. Console clears previous screen on issue refresh; detailed web failure status.
- HTTP dashboard remains read-only, no TLS/auth; no WAN auto-exposure. No routing/DHCP server activation. Live data volatile. Runtime tests pending.

## v0.1.8-dev - management IPv4 detection
- NL0442 v0.1.7-dev screenshot confirms eth0 UP with dynamic 10.1.1.15/8 but browser connection refused and banner says waiting for DHCP. DHCP succeeded.
- Reproduced iproute2 JSON behavior on Linux: ip -j -4 address omits link_type, while ip -j address includes it. Existing addresses() discarded every such record. Fixed command; keep Ethernet and IPv4 filtering.
- Previous mocked test incorrectly supplied link_type for the -4 command. Added command-level regression and non-Ethernet rejection tests.
- No changes to user VM or DHCP configuration. Published v0.1.7-dev remains immutable. Runtime service and browser connectivity require retest.

## Branch transition (2026-12-08)
User confirmed web access on v0.1.7-dev after the IPv4 hotfix; v0.1.8-dev is published. Preserve the v0.1.8-dev baseline. Move common foundation to main and branch BASTION F 200 from main. Profile-specific UI development has not yet started.

## BASTION F 200 v0.1.9-dev
First profile-specific read-only web workspace based on visual review of selected screenshots in the 236-image private reference archive (observed ZLD 5.39 ABUI.1). Five navigation sections, expandable categories, tabs, original navy/gold styling, NIC diagram and live CPU/RAM/root filesystem/uptime/network counters and observed routes. Unimplemented pages explicitly marked; no fake statistics, no writable configuration. No copied screenshots or production data in Git. UI runtime and full ISO build pending.

## v0.1.10-dev
Authentication helpers isolated for future upstream integration. No default password, no plaintext listener, no writable network API. First boot certificate uses current management IP, DHCP changes can require a new certificate; browser trust is manual. Actual Hyper-V runtime test pending.

## v0.1.11-dev
Login origin fix and management-bound SSH. User requested root SSH using setup web password. Require at least 12 characters, no fixed friend password. Installer prompts after LAN selection; live first-run existing auth wizard. Changes to Linux root password by design. Actual installation, SSH and browser runtime tests pending. Update system deferred.

## v0.1.12-dev
User confirmed v0.1.11-dev web login and SSH. Added firmware management for signed application updates. No A/B partitions, OS package/kernel upgrades or installer migrations. ISO required once to bootstrap updater and trust anchor; subsequent compatible application packages use exact base versions. Live changes temporary. Runtime Hyper-V tests pending.

## v0.1.13-dev
Configuration file manager implemented for USG FLEX 200 text archives. Full semantic conversion and actual network activation are not implemented. Original private config excluded from Git. Signed application update from v0.1.12-dev; installed systems need one-time config-storage-setup for persistent storage. Hyper-V tests pending.

## v0.1.14-dev
Partial Zyxel parser and central draft model with editable IPv4 addresses and TCP/UDP/IP protocol services. Unsupported commands preserved, no runtime apply. Signed compatible application update from v0.1.13-dev. Practical tests pending.

## v0.1.15-dev
Object CRUD for supported IPv4/service types, group and zone membership, dependency checks and blank object draft. Unsupported blocks remain read-only. Signed update from v0.1.14-dev; real device acceptance pending.

## v0.1.16-dev
First restricted live interface transactions. No forwarding, DHCP, gateway or persistent boot configuration. New ISO required; Hyper-V runtime tests pending.

## v0.1.17-dev
Persistent static IPv4 and 802.1Q VLAN trials on confirmed non-management parents. Linux/Hyper-V practical testing pending. New ISO required; no CUP.

## v0.1.18-dev
Kea DHCPv4 pool and reservation management implemented for isolated LAN/DMZ. No forwarding or gateway option. ISO-only migration, practical DHCP testing pending.

## v0.1.19-dev
CUP v2 baseline implemented; v0.1.18 workflow #24 failed after ISO creation due to premature Kea mask verification. Corrected in this version. 128 local tests passed. Real Hyper-V update/rollback and DHCP tests pending. New ISO required for updater migration; future compatible signed system CUP packages can be built from this baseline.

## v0.1.20-dev
Restricted static host routes implemented, 138 local tests passed. v0.1.19 workflow #25 succeeded. Signed system CUP from 0.1.19-dev; CI real iproute2 test pending, actual Hyper-V update/rollback and WAN DHCP pending. No IP forwarding.

## v0.1.21-dev
IPv4 transit firewall implemented; 146 local tests passed. v0.1.20 workflow #27 succeeded. Signed CUP v2 from v0.1.20-dev. Actual nftables CI and Hyper-V update/packet tests pending. No INPUT/OUTPUT firewall, IPv6, NAT or automatic Zyxel rule import.

## v0.1.22-dev
NAT and DHCP gateway advertisement implemented; 153 local tests passed. v0.1.21 workflow #28 succeeded. Signed system CUP from 0.1.21-dev. Real NAT CI and Hyper-V tests pending; general Internet connectivity not established.

## v0.1.23-dev
Static WAN policy routing implemented; 160 local tests passed. v0.1.22 workflow #29 succeeded. Signed system CUP from 0.1.22-dev. Actual Linux policy routing CI and Hyper-V Internet tests pending.

## v0.1.24-dev
WAN diagnostics implemented; 168 local tests passed. v0.1.23 workflow #31 succeeded. Signed system CUP from v0.1.23-dev. Real Linux DHCP discovery CI pending, full dynamic WAN configuration, DNS resolver and Hyper-V testing pending.

## v0.1.25-dev
Dynamic DHCP WAN preview implemented; 174 local tests passed. v0.1.24 workflow #32 succeeded. Signed system CUP from 0.1.24-dev. Real Linux lease/renewal test pending; dynamic WAN forwarding and NAT not implemented.

## v0.1.26-dev
Dynamic outbound uplink implemented; 182 local tests passed. v0.1.25 workflow #34 succeeded. New Linux packet test pending; no public Internet or Hyper-V deployment proven. Signed system CUP from 0.1.25-dev.

## v0.1.27-dev
DNS forwarding and WAN diagnostics implemented; 187 local tests passed. v0.1.26 workflow #35 succeeded. New Linux DNS packet test pending; no public Internet or Hyper-V deployment proven. Signed system CUP from 0.1.26-dev.

## v0.1.28-dev
Zone management and explicit static rule expansion implemented; 195 local tests passed. v0.1.27 workflow #36 succeeded. New Linux zone packet test pending. CUP base 0.1.27-dev; signing/release pending at preparation.

## v0.1.29-dev
Runtime IPv4 address/service objects and flat groups, reference validation, bounded explicit static rule expansion and WebUI implemented. 202 local tests passed. CUP v2 base 0.1.28-dev; signing, CI and Hyper-V testing pending. Remove object-generated rules before rollback.

Release preparation: v0.1.28-dev workflow #38 succeeded. v0.1.29-dev CUP signature and package verified locally; Linux integration and release CI pending.
