# Entwicklungsroadmap – BASTION F 200

Stand: 10.12.2026. Dieser Plan ersetzt die frühe Meilenstein-Reihenfolge. Für den verifizierten Stand pro Funktion siehe [FEATURE-MATRIX.md](FEATURE-MATRIX.md), für die Arbeitsreihenfolge [BACKLOG.md](BACKLOG.md).

| Meilenstein | Ergebnis |
| --- | --- |
| v0.1.x · Router und Firewall | Statische Transit-Regelverwaltung, Zonen und Objekte, Systemfirewall für lokalen und weitergeleiteten Verkehr, NAT/Hairpin, FQDN-/Zeitplanobjekte, Session-Monitor und Startup-Aktivierung. |
| v0.2.x · Advanced Networking | IPv6, DHCPv6/Relay, PPPoE, Bridges/LAG, Multi-WAN mit Failover und Lastverteilung, RIP/OSPF/BGP, Multicast/IGMP, DDNS. |
| v0.3.x · Identity & Access | Benutzer und Gruppen, RBAC, AD/LDAP/RADIUS/SSO, 2FA, benutzerbezogene Regeln, Captive Portal, Zertifikate. |
| v0.4.x · VPN | IPsec/IKEv2 Site-to-Site und Remote Access, SSL-VPN, L2TP/IPsec sowie WireGuard, Monitoring und Einrichtungshilfe. |
| v0.5.x · Threat Management | IDS/IPS, Anwendungs-/Inhaltsfilter, Anti-Malware, IP-/DNS-Reputation, Geo-IP, DoS-Schutz, Anomalien, TLS-Inspection, Sandboxing, Mail-Sicherheit und Signaturupdates. |
| v0.6.x · Betrieb und Diagnose | Dashboard, Sessions, Verkehr, historische Daten, Geräte, SNMP/Syslog, Reports, Paketmitschnitt, Flow-Diagnose und Support-Bundle. |
| v0.7.x · Netzwerkdienste | QoS, Bandbreite, Hotspot, WLAN/AP/SSID/Mesh, Erkennung fremder APs, zentrale Verwaltung und HA. |
| v0.8.x · Konfiguration und Migration | Einheitlicher Entwurf/Running/Startup, Backup, Restore, Validierung, Import/Export und nachvollziehbare Zyxel-Migration; Web-Setup. |
| v0.9.x · Release Candidate | System-, Sicherheits-, Leistungs- und Hardwaretests, Recovery/Factory Reset, validierte Updates und Rollback, A/B, Sicherheitsupdates, Barrierefreiheit, Sprachen und Dokumentation. |
| v1.0.0 · Stable | Release erst nach vollständiger Abnahme und Fionas Freigabe. |

## Für jede Entwicklungsstufe

- UI, API und tatsächliche Systemwirkung separat prüfen. Reproduzierbare Tests, bekannte Einschränkungen und Version im Testbericht festhalten.
- Signierte CUPs nur auf dem vorgesehenen Versionspfad. Ungeprüfte Änderungen nicht auf produktive Netze anwenden.
- Open-Source-Ersatz für proprietäre Dienste suchen und verbleibende Referenzunterschiede benennen, statt mit Menünamen Vollständigkeit zu suggerieren.

## Abnahme vor v1.0.0

- Unterstützte reguläre Konfigurationen funktionieren aus der Weboberfläche; keine Pflichtfunktionen nur als Platzhalter.
- ISO-Installation und Neustart auf den vereinbarten Plattformen, persistente Einstellungen, funktionierendes Routing, Firewall, NAT, VPN und Sicherheitsdienste.
- Erfolgreiche Updates und vollständige Wiederherstellung; keine bekannten kritischen Sicherheitslücken oder blockierenden Fehler.
- Automatisierte und praktische Tests, Benutzer- und Administratordokumentation, transparente Abweichungen zur USG FLEX 200, abschließende Freigabe.
