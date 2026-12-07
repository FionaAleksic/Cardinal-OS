# Entwicklungsroadmap

Status aller Releases: geplant. Reihenfolge kann anhand von Testbefunden angepasst werden; jedes Release ab v0.1.0 muss als ISO installierbar sein.

| Version | Schwerpunkt | Inhalt |
|---|---|---|
| v0.1.0 | Foundation | Debian-Basis, ISO, Installer, Hardwareerkennung, WAN/LAN, IPv4, Firewall/NAT, DHCP, WebUI, CLI, Autostart, Basissicherheit |
| v0.2.0 | Network Management | VLAN/Trunks, Bridges, Zonen, statische Routen, DNS, IPv6, DHCP-Relay |
| v0.3.0 | Firewall Engine | Regelverwaltung, Adress-/Dienstobjekte, Gruppen, Portweiterleitung, Logging, Zeitpläne |
| v0.4.0 | Enterprise Integration | AD, LDAP, RADIUS, SSO, Benutzerregeln, rollenbasierte Administration |
| v0.5.0 | VPN | IPsec, WireGuard, SSL VPN, Site-to-Site, Client-to-Site |
| v0.6.0 | Advanced Security | IDS/IPS, Application Control, Content Filtering, Traffic-Analyse |
| v0.7.0 | High Availability | Multi-WAN, Load Balancing, Failover, Konfigurationssync |
| v0.8.0 | System Management | Vollständiges Update-/Backup-/Recovery-System, Export, Factory Reset |
| v0.9.0 | Release Candidate | Hardening, Performance, Kompatibilität, Dokumentation, Regressionstests |
| v1.0.0 | Stable | Freigabe aller nachweislich stabilen Funktionen |

## Qualitäts-Gates
- Build und Installer erfolgreich; keine manuelle Debian-Vorinstallation erforderlich.
- Reboot, lokaler Zugriff, Basissicherheit und Konfigurationspersistenz getestet.
- Keine bekannten kritischen Sicherheitsfehler.
- Release Notes, Prüfsummen, Testbericht und bekannte Einschränkungen vorhanden.
- Recovery- und Rollback-Basis bereits in Foundation; spätere Releases erweitern sie.
- Kein Release nur aufgrund erreichter Versionsnummer als produktionsreif bezeichnen.
