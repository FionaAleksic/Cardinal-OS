# Entwicklungsstatus

**Stand:** 2026-12-07
**Version:** v0.1.0-dev - Foundation
**Phase:** P01/P02/P03 begonnen, keine Releasefreigabe.

| Paket | Status |
|---|---|
| P01 Entwicklungsumgebung | Host und Git geprüft, Linux-VM und Rust fehlen |
| P02 Basissystem | Build-Rezept und Installer-Integration vorbereitet; ISO noch nicht gebaut |
| P03 Netzwerkkern | Offline-Renderer und Link-Discovery implementiert; noch kein aktiver Router |
| P04 Firewall | nftables-Entwurf mit Default-Deny/NAT; Apply und Rollback fehlen |
| P05 Core und WebUI | Offen |
| P06 Konsole | Read-only CLI-Prototyp; weitere Funktionen offen |
| P07 Integration | 3 lokale Unit-Test-Methoden bestanden (inkl. 12 ungültiger Varianten); Bash-Syntax beider Skripte bestanden; keine Linux-/Boot-Tests |

## Naechster Schritt
Linux-Build/CI ausführen, ISO- und Installerfehler beheben, isolierte Hyper-V-Testumgebung anlegen und Boot/Installation prüfen. Danach sichere persistente Apply-Logik, DNS/DHCP und HTTPS-Management.

## Risiken / Blocker
Keine Linux-Distribution in WSL; lokale Debian-VM fehlt. Kein ISO-Artefakt, keine Ventoy-Freigabe. Die erzeugten Konfigurationen werden noch nicht von nftables/Kea im Zielsystem geprüft. Keine produktive Netzwerkkonfiguration verändert. Details: 10-BUILD-DEV.md.

## Lab / Build-Integration
Hyper-V-Labor mit R01, U01, C01 und zwei privaten Switches angelegt. ISO-Build auf GitHub Actions fuer Feature-Branch-Pushes aktiviert. ISO-Ergebnis und Boot-Tests noch offen. Siehe 11-LAB.md.

## NL0442 first boot test - 2026-12-07
- User screenshot confirms ISO boot menu and kernel/userspace startup to custom CARDINAL OS console banner.
- Original boot menu still uses Debian branding; customization pending.
- Live session automatic login for user failed with Authentication failure.
- Likely root cause: live-config recommends user-setup, absent from explicit package list while apt-recommends is disabled. Debian Live Manual confirms user-setup is needed for live user creation: https://live-team.pages.debian.net/live-manual/html/live-manual/customizing-package-installation.en.html
- Fix: explicitly install user-setup and require it in built package manifest before publication. Version 0.1.0-dev.1 is separate from original release. Live credentials are for isolated live mode only, not production authentication.
- CI build and prerelease publication configured; successful login and installation still require retest on NL0442. No changes made to NL0442 VM or production network.
