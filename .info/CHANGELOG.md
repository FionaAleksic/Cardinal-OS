# Changelog

## Unreleased â€“ 2026-12-07
### Projektinitialisierung
- Projektname CARDINAL OS festgelegt.
- GTA-/AnyPS5-Daten aus A: entfernt; Windows-Systemordner beibehalten; Arbeitsordner A:\CARDINAL-OS angelegt.
- .info als zentrale Markdown-Dokumentation angelegt.
- Anforderungen, Architektur, Roadmap, Foundation-Arbeitspakete, ISO/Installer, Security, Testplan, Design und Entscheidungen dokumentiert.
- Entwicklungsstatus: Planung; noch kein Code, kein ISO-Build und keine ausgefÃ¼hrten Routertests.

### Bekannte EinschrÃ¤nkungen
- Technische Architektur ist ein Entwurf.
- Hardware- und SoftwarekompatibilitÃ¤t muss verifiziert werden.
- Keine produktiven NetzwerkÃ¤nderungen in dieser Phase.

### Versionsverwaltung
- Bestehendes privates GitHub-Repository FionaAleksic/Cardinals-OS mit lokalem Arbeitsordner verbunden.
- Git-Workflow, Root-README und .gitignore ergÃ¤nzt.


## v0.1.0-dev - 2026-12-07
- Host- und Repository-Pruefung; Feature-Branch erstellt.
- Debian-live-build-Rezept mit Installer, Paketliste und Sicherheitsdefaults erstellt.
- Offline-Netzwerk-Renderer mit WAN/LAN-, DHCP-, NAT- und Firewall-Konfiguration implementiert.
- 3 Unit-Test-Methoden und Shell-Syntaxpruefungen lokal erfolgreich.
- GitHub Actions fuer Tests und manuellen ISO-Build vorbereitet. Keine ISO oder produktionsreife Funktionen freigegeben.

- Isoliertes Hyper-V-Labor erstellt; ISO-CI mit SHA256-/Bootkatalogpruefung und separatem Log-Artefakt erweitert.

## v0.1.0-dev.1
- Fix missing user-setup for live login; manifest gate and separate prerelease job. Boot to console confirmed on NL0442 for original dev image; login retest pending.

## v0.1.0-dev.2
- Approved navy/gold boot menu artwork, versioned labels and OS identity, hostname, MOTD; release version now read from artifact VERSION.


## v0.1.3-dev - 2026-12-07
- Sharp navy/gold boot artwork rendered at native resolution, no compressed WebP enlargement.
- Hostname and OS-ID changed to cardinal; product display name CARDINAL OS.
- Numeric patch versioning as requested.
- Boot image dimensions, hostname and version verified by build checks.
- User confirmed previous branded release reached live console; this version requires new boot test.

## v0.1.4-dev - 2026-12-07
- CARDINAL SETUP and CARDINAL CONTROL local console with first-run wizard and draft-only workflow.
- Ethernet NIC discovery, MAC binding, LAN addressing/DHCP pool checks, observed WAN overlap detection.
- Atomic per-user JSON draft, confirmation and cancellation, read-only diagnostics, system info, config preview.
- Automatic start restricted to live user on local tty1; return to shell and manual cardinal-console command.
- No privileged network changes; ISO integration checks and expanded local tests.

## v0.1.5-dev - 2026-12-07
- Enable actual graphical Debian Installer as default install entry.
- CARDINAL OS versioned header, gold accent and dark navy GTK theme; native 800x75 asset rendered with supersampling.
- Preserve upstream partitioning, locale, accessibility, credentials and text fallback.
- Verify embedded installer assets in final ISO; publish banner and verification report.
- Full installation and reboot tests still pending.

## v0.1.6-dev - 2026-12-08
- Installed-system GRUB theme with CARDINAL artwork and gold menu highlight, five-second countdown.
- ASCII CARDINAL console banner and refreshed pre-login management URL; local post-login status.
- CARDINAL CONTROL read-only HTTP dashboard, opt-in NIC selection by name/MAC, service isolation and dynamic IPv4 rebinding.
- No changes to routing, DHCP or firewall policy. Full web configuration/authentication deferred.

## v0.1.7-dev
- Installer management selection and DHCP default; first detected Ethernet interface proposed.
- Live dashboard/setup parity; persistent installed selection and DHCP client support.
- Default hostname cardinal, clear old pre-login display, detailed web status.
- No authenticated web writes, TLS or automatic WAN exposure.

## v0.1.8-dev
- Correct management IPv4 detection in live and installed mode; preserve link metadata while filtering IPv4 in Python.
- Add regression tests for exact iproute2 command and non-Ethernet rejection.

## BASTION F 200 v0.1.9-dev
- First profile UI, dashboard and navigation inspired by reference screenshots.
- Real read-only Linux resource and network inventory, route and cumulative traffic counters.
- Profile branding in boot and installer assets; live/installed payload parity.
- No TLS, login, config mutation, firewall, NAT or VPN functionality added.

## BASTION F 200 v0.1.10-dev
- HTTPS-only management on 8443, per-device self-signed certificate and separate local admin credential, salted PBKDF2-SHA256.
- Login/logout, bounded 30-minute sessions, secure cookies, CSRF and login throttling, authenticated read-only status API.
- Live and installed payload; no bundled credentials. Installed first boot requires local auth-setup.

## BASTION F 200 v0.1.11-dev
- Same-origin referrer policy fixes browser login/logout without weakening CSRF checks.
- OpenSSH management listener on approved NIC and local subnet, default wildcard service masked. Installer/live common password for web admin and Linux root; no factory password. Runtime-generated host keys.

## BASTION F 200 v0.1.12-dev
- Signed application update packages, version/profile checks, online discovery, local upload, rollback and interrupted-update recovery.
- Root worker with fixed command protocol, authenticated CSRF-protected web controls; existing management configuration and credentials preserved.

## BASTION F 200 v0.1.13-dev
- Zyxel-format configuration archive, upload/download, backup, restore as draft, delete, category summary. Byte-preserving import/export; no network activation.
- Persistent storage in ISO, optional local migration after signed CUP update from v0.1.12-dev.

## BASTION F 200 v0.1.14-dev
- Structured ZLD draft projection, authenticated JSON API, per-tab imported configuration views and local dependency warnings.
- Validated existing address/service value edits as separate .conf revisions; unchanged source lines preserved; draft rollback by selecting earlier file. No network activation.

## BASTION F 200 v0.1.15-dev
- Add/remove supported address and service objects, address/service group and zone membership management, conservative reference counts and dependency protection, synthetic empty object draft.
- Draft-only revision editing and export; no activation.

## BASTION F 200 v0.1.16-dev
- Runtime Ethernet inventory, role labels, static IPv4 and MTU trials on spare NICs; timed rollback, confirmation and release.
- Protected management NIC, dedicated root service; ISO-only migration, no CUP.

## BASTION F 200 v0.1.17-dev
- Persistent confirmed Ethernet and VLAN settings, boot replay with validation, stable MAC port numbers, VLAN parent dependency and retry/remove saved configuration.
- ISO-only migration; DHCP WAN, gateway, bridge and trunk deferred.

## BASTION F 200 v0.1.18-dev
- Explicit Kea DHCPv4 scopes, DNS options, lease duration, MAC reservations and DHCP table on confirmed LAN/DMZ Ethernet/VLAN interfaces.
- Persistent settings, safe stop/retry, protected interface release. ISO-only; WAN DHCP, gateway and relay deferred.

## BASTION F 200 v0.1.19-dev
- CUP v2 signed system scope, restricted module and unit catalog, service maintenance gate, network health checks, multi-service rollback and boot recovery.
- Fix v0.1.18 ISO verification ordering (Kea mask check after filesystem listing).
- ISO-only baseline; no arbitrary migrations or Debian package/kernel changes.

## BASTION F 200 v0.1.20-dev
- Persistent restricted IPv4 host static routes and WAN fallback gateway, route monitor, dependency protection and owned-route cleanup.
- First signed CUP v2 system package from 0.1.19-dev. Add Linux namespace routing smoke test and CUP checksum to release manifest.
- Forwarding, WAN DHCP and firewall remain disabled/unimplemented.

## BASTION F 200 v0.1.21-dev
- Ordered IPv4 transit security policy with nftables, default deny, allow/drop/reject, stateful return traffic, CIDR and TCP/UDP/ICMP rules, logging/counters and explicit forwarding enable.
- Interface dependency checks, expiring kernel gate, persistent policy, signed system CUP from 0.1.20-dev and isolated nftables CI packet test.

## BASTION F 200 v0.1.22-dev
- Persistent IPv4 NAT, masquerade/SNAT, scoped TCP/UDP virtual servers, firewall allow dependencies, translation counters and optional DHCP router option.
- Signed CUP v2 from v0.1.21-dev, isolated NAT packet tests. WAN policy routing and DHCP client deferred.

## BASTION F 200 v0.1.23-dev
- Persistent static WAN policy for one LAN/DMZ ingress, separate table 4223 and management default preservation, firewall health guard and explicit retry/removal.
- Signed CUP v2 from v0.1.22-dev. WAN DHCP, DNS resolver and real Internet probe deferred.

## BASTION F 200 v0.1.24-dev
- Bounded WAN gateway ICMP check and read-only DHCP offer discovery, with offered IPv4, router, DNS and lease metadata. No automatic DHCP configuration.
- Signed system CUP from 0.1.23-dev; isolated real DHCP offer test.

## BASTION F 200 v0.1.25-dev
- Active IPv4 DHCP WAN preview on one unused port: persistent name/MAC, validated lease address application, client renewal/rebind, expiry cleanup, reconnect and status.
- Signed system CUP from 0.1.24-dev. No dynamic forwarding/NAT or default route activation yet.

## BASTION F 200 v0.1.26-dev
- Explicit one-LAN dynamic DHCP outbound uplink with dedicated routing table, default-deny stateful IPv4 policy, source-restricted masquerade and lease-change cleanup/rebuild.
- Persistent dynamic uplink identity, retry/disable controls, signed system CUP from 0.1.25-dev. DNS and general dynamic policy editor deferred.

## BASTION F 200 v0.1.27-dev
- LAN-only experimental UDP/TCP DNS forwarder with automatic DHCP or manual on-link WAN servers, privilege drop, bounded requests and heartbeat expiry.
- WAN gateway diagnostics, dashboard dynamic WAN/DNS status and cumulative traffic counters. Signed system CUP from 0.1.26-dev; no DNS cache or off-link resolver support.

## BASTION F 200 v0.1.28-dev
- Persistent standard/custom network zones, exclusive static interface membership, dynamic WAN status, explicit static zone rule expansion with atomic limit checks.
- Existing firewall format retained. Zone changes do not modify generated rules; live zone policy and object integration deferred.

## v0.1.29-dev
- Persistent runtime IPv4 host/subnet/range, TCP/UDP service and group management.
- Object-based static firewall rule expansion with dependency checks and reference display.
- 202 local tests passed; new isolated TCP packet test added to CI.
- CUP v2 system update from 0.1.28-dev; signing and release pending.
