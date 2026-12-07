# Architektur (Entwurf)

## Systemschichten
```mermaid
flowchart TD
 UI[React / TypeScript WebUI] --> API[Rust / Axum API]
 CLI[Management CLI] --> API
 API --> CORE[Router Core / Config Controller]
 CORE --> DB[(SQLite: Sollkonfiguration)]
 CORE --> APPLY[Privilegierter Apply-Dienst]
 APPLY --> NET[Linux Netzwerk / systemd-networkd]
 APPLY --> FW[nftables]
 APPLY --> DHCP[Kea]
 APPLY --> DNS[Unbound]
 APPLY --> VPN[VPN / Security Dienste]
 NET --> K[Linux-Kernel / Debian 13]
 FW --> K
 K --> HW[x86-64 Hardware / VM]
```

## Komponenten
| Funktion | Vorgesehene Basis |
|---|---|
| Netzwerk, VLAN, Bridge | Linux, Netlink, systemd-networkd |
| Routing und NAT | Linux-Kernel, nftables |
| Dynamisches Routing | FRRouting |
| DHCP | Kea DHCP, geeigneter DHCP-Relay |
| DNS | Unbound |
| VPN | strongSwan, WireGuard, OpenVPN |
| IDS/IPS | Suricata |
| Application Control | nDPI (Integration zu prüfen) |
| Content Filtering | DNS-/Proxy-basierte Verfahren |
| Identity | LDAP/Kerberos/RADIUS, optional eigener Windows-SSO-Agent (C#/.NET) |
| HA | Keepalived und eigener Konfigurationsabgleich |
| Monitoring | Netlink, Systemmetriken, später NetFlow |
| Core/API/CLI | Rust, Axum, Unix-Sockets |
| UI | React, TypeScript |
| Konfiguration | SQLite, versioniertes Schema |
| ISO | Debian live-build und Installer (Auswahl siehe 05) |

## Konfigurationsmodell
Einheitliche Objekte: interfaces, zones, addresses, services, routes, firewall_rules, nat_rules, dhcp_scopes, users, settings. Stabile IDs, Referenzprüfung, Schema-Migrationen, Audit.
Sollkonfiguration getrennt von beobachtetem Istzustand. Ablauf: Draft -> Validieren -> Rendern -> Apply -> Healthcheck -> Bestätigen oder Rollback. Firewall-Batches atomar per nftables; Netzwerk-/Dienständerungen sind nicht global atomar und brauchen Kompensationsschritte. Keine beliebigen Shell-Kommandos aus der API.

## Repository-Zielstruktur
```text
CARDINAL-OS/
├── .info/
├── build/iso-builder/
├── installer/
├── core/
├── networking/
├── firewall/
├── security/
├── authentication/
├── vpn/
├── services/
├── webui/
├── cli/
├── updater/
├── recovery/
├── tests/
└── releases/
```
Quellcode-Module bedarfsgerecht anlegen. Generierte ISOs und Build-Caches nicht in Git einchecken. Versionsnummer nach SemVer. Konfigurationsschema unabhängig versionieren. Linux-Build-VM auf FIONA bevorzugt; verfügbare Virtualisierung und Build-Tools noch nicht geprüft.
