# Projektdefinition

## Vision
CARDINAL OS soll aus einem handelsüblichen kleinen PC eine eigenständige Netzwerk-Appliance machen. Verwaltung erfolgt über eine eigene HTTPS-Weboberfläche und optional eine lokale Management-CLI. Betrieb ohne Monitor, Cloud oder angemeldeten Benutzer.

## Anforderungen
- Eigenständige bootfähige amd64-ISO, installierbar auf lokaler SSD.
- Ventoy-Kompatibilität; UEFI und Legacy-BIOS als Ziel.
- Hyper-V, Proxmox/KVM und physische PCs; iVentoy/PXE angestrebt.
- Automatischer Start, Hardwareerkennung und Zuordnung der Schnittstellen.
- WAN/LAN, IPv4/IPv6, Routing, VLAN, Bridges, Zonen.
- Stateful Firewall, NAT, Portweiterleitung, Adress-/Dienstobjekte und Gruppen.
- DHCP-Server/Relay, DNS, statische und später dynamische Routen.
- AD/LDAP/RADIUS, SSO und benutzerbasierte Regeln.
- IPsec, WireGuard, OpenVPN; Site-to-Site und Remote Access.
- IDS/IPS, Application Control, Content Filtering und Monitoring.
- Multi-WAN, Failover, Load Balancing und HA.
- Updates, Backup/Restore, Factory Reset, Recovery und Konfigurationsrollback.
- Lokal administrierbar; keine erzwungene Cloud-Abhängigkeit.

## Hardware (vorläufig)
x86-64, mindestens zwei Netzwerkkarten, idealerweise vier; 4–8 GB RAM und 64–128 GB SSD als Planungsrichtwert, kein validiertes Minimum. IPS/VPN-Durchsatz muss gemessen werden. Ein einzelner VLAN-Trunk ist später optional.

## Referenz
Zyxel USG FLEX 200: Funktionsumfang und Bedienkonzept dienen als Orientierung. Kein Anspruch auf identische Performance, proprietäre APIs, Cloud-Dienste, Signaturen, Lizenzdienste oder herstellerspezifische Hardwarebeschleunigung. Eigene Implementierung und Open-Source-Komponenten. Marken-, Lizenz- und Namensprüfung vor öffentlicher Veröffentlichung.

## Erfolg
Ein Anwender bootet die ISO, installiert auf einer ausgewählten Disk, ordnet WAN/LAN zu, setzt ein Adminpasswort und verwaltet nach Neustart den Router über HTTPS. Die ISO wird pro Release reproduzierbar gebaut und die freigegebenen Funktionen werden durch Tests belegt.
