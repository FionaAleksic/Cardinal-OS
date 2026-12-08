# Entscheidungen und offene Fragen

## Bestätigt durch Fiona
- Projektname: CARDINAL OS.
- Funktionsziel: Router/Firewall ähnlich Zyxel USG FLEX 200 auf kleinem Standard-PC.
- Installierbare ISO, beispielsweise per Ventoy, anschließend selbstständig lauffähig.
- Arbeitsverzeichnis auf FIONA: A:\CARDINAL-OS.
- Zentrale Markdown-Dokumentation: A:\CARDINAL-OS\.info.

## Architekturvorschläge aus bisheriger Planung
- Debian 13 / Linux amd64 statt neuem Kernel.
- Rust / Axum, React / TypeScript, SQLite, nftables, Kea und Open-Source-Netzwerkdienste.
- ISO schon ab v0.1.0; gestufte Roadmap.
- UI/Logo/Farben, Modulnamen, Standard-LAN-IP und DHCP-Pool sind Entwürfe.
- Linux-Build-VM und isolierte Test-VMs; genauer Hypervisor noch zu bestimmen.
- Installer-Technik nach Prototyp auswählen.

## Offen / vor Umsetzung prüfen
- Hardware und verfügbare Virtualisierung auf FIONA.
- Konkrete Versionspins, Lizenzmodell, Drittanbieter-Lizenzen und Paketquellen.
- Installer/Partitionierung, Secure Boot, Ventoy/iVentoy und Hardware-Treiber.
- Zielhardware, Mindestanforderungen und gewünschter Durchsatz.
- AD-SSO-Design, Update-Signaturen, Backup-Schlüssel, HA-Failover.
- Namens-/Markenverfügbarkeit, öffentliche Veröffentlichung und Website.
- Git-Repository (lokal/remote), CI/CD, Release-Signaturschlüssel.
- Produktive Nutzung erst nach Tests und expliziter Freigabe.

Keine dieser offenen Fragen blockiert die Erstellung der Planung. Implementierungsentscheidungen bei Bedarf mit Begründung hier ergänzen.

## Git-Integration – 2026-12-07
- Vorhandenes privates Repository FionaAleksic/Cardinals-OS wird verwendet; Schreibweise des Repository-Namens bleibt unverändert, Produktname bleibt CARDINAL OS.
- Lokaler Arbeitsordner mit origin/main verbunden; bestehender Initial-Commit erhalten.
- Git-Workflow und Ausschlussregeln für Build-Artefakte/Secrets dokumentiert.


## Foundation-Prototyp - 2026-12-07
- Debian live-build mit live-installer statt eigenem Partitionierer als erster Ansatz.
- Vorlaeufiger Python-Renderer zur plattformunabhaengigen Validierung; Rust/Axum bleibt Produktionsziel.
- GitHub Actions als zusaetzliche isolierte Build-Option; Linux-VM bleibt fuer Integrationstests vorgesehen.
- Keine automatische Aktivierung von Forwarding/DHCP oder Schreibzugriffe auf Host-Netzwerk.

## Verbindliche Release-Versionierung (Fiona, 2026-12-07)
- Jeder neu veroeffentlichte Build erhaelt eine neue, eindeutige SemVer-Version, auch bei reinen Bugfixes. Ab v0.1.3-dev wird die numerische Patch-Version bei jedem Entwicklungsrelease erhoeht: 0.1.3-dev, 0.1.4-dev usw. Alte Tags bleiben unveraendert. Stabile Bugfixes erhoehen ebenfalls die Patch-Version.
- Vor einem neuen Release VERSION, Konsolenbanner (/etc/issue), /etc/cardinal/version, ISO-Dateiname, Git-Tag und Release-Titel auf dieselbe neue Version abstimmen. Bootmenue, Installer und WebUI muessen nach ihrer Branding-Implementierung ebenfalls dieselbe Version anzeigen.
- Bestehende veroeffentlichte Tags und ISO-Dateien niemals durch andere Builds ersetzen. SHA256SUMS pro Release bereitstellen.
- Vor Publikation Version im Build und in den Release-Artefakten pruefen; bei Testfehlern die tatsaechlich eingebundene ISO anhand der SHA256-Pruefsumme identifizieren.


## Versionierung und Branding - Fiona 2026-12-07
- Hostname und OS-ID: cardinal (singular).
- ISO-Dateinamen: CARDINAL-OS-v0.1.3-dev-amd64.iso, danach CARDINAL-OS-v0.1.4-dev-amd64.iso usw.
- Version im Banner, Bootmenue, ISO und Git-Tag aus VERSION.
- Navy/Gold-Bootgrafik aus skalierbarer Geometrie und Text statt 480x360-WebP; Legacy BIOS bleibt kompatibel.

## Setup preview
- The setup console runs unprivileged in Python using existing renderer. No system config application or privileged service yet.
- Only local live tty1 autostarts setup. No automatic console or live login newly enabled on installed system by this script.
- WAN/LAN assigned by current interface name and observed MAC. WAN DHCP is planned; overlap checks only cover currently observed WAN IPv4. No guarantee against a future DHCP lease conflict.
- Draft stored per-user (atomic JSON, mode 0600 on Linux). Not a persistent installed appliance config. No automatic partitioning or production changes.

## Graphical installer preview
- Retain Debian Installer live backend, enable upstream graphical GTK frontend and brand its initrd via live-build includes.installer. No new disk partitioner.
- Keep upstream dark accessibility theme; use navy/gold replacement for the standard Clearlooks palette. Header is original CARDINAL artwork with dynamic version, not a fake screenshot.
- Preserve all normal destructive-operation confirmation and account/password prompts; no unattended installation. No installed-system validation claim until actual reboot test.

## Git branch strategy
See [19-BRANCH-STRATEGY.md](19-BRANCH-STRATEGY.md). main is the common foundation; model branches are variants/<profile-id>. Shared security fixes propagate from main. Preserve immutable release tags; namespace variant releases.
