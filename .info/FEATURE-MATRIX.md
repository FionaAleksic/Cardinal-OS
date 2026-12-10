# BASTION F 200 – Feature-Matrix

**Erfasster Quellstand:** `a21a9ad746790edb37feace7c435adcb1a8c0b9a` (`v0.1.29-dev`). **Referenz:** USG FLEX 200, ZLD 5.42 Ed. 1, **nicht** USG FLEX 200H/200HP. Die vorhandene private UI-Referenz und synthetisch geprüfte Parser-Fixtures beziehen sich auf ZLD 5.39(ABUI.1), siehe [20](20-BASTION-F200.md) und [24](24-CONFIG-FILES.md). Keine Produktionskonfiguration oder Originalbilder für die Matrix benötigt.

**Referenz:** `CORE` = nativ; `LICENSED` = Dienst bzw. Umfang lizenzabhängig; `VENDOR` = proprietärer Dienst/Client/Protokoll; `HARDWARE` = kompatible Geräte/Peripherie; `ABSENT` = nachweislich beim Modell nicht verfügbar; `EXTENSION` = CARDINAL-Ziel bzw. keine Parität behauptet. Mehrere Merkmale können zutreffen. Ein Eintrag im Familienhandbuch ist kein Modellbeleg. Das Produktziel ist ein vergleichbarer Ablauf, keine Lizenz-/Hardware-/Firmwarekopie.

**CARDINAL-Status:** `NOT STARTED` = Implementierung im erfassten Stand nicht belegt; `IN DEVELOPMENT` = vorhandener Teilumfang reicht für diese Zeile noch nicht; `IMPLEMENTED` = konkret implementiert, geeigneter Laufnachweis fehlt; `TESTING` = Teil-/automatisierte Nachweise vorhanden, wesentliche Abnahme offen; `VERIFIED` = spezifizierter Umfang mit belegtem Ende-zu-Ende-Test in benannter Umgebung und Version; `COMPLETED` = definiertes Release-Gate inklusive Dokumentation und Freigabe erfüllt; `BLOCKED` = nachweisbarer, ausdrücklich benannter Blocker für diese Zeile. Zieldaten sind keine Zusagen. Das archivierte Handbuch ersetzt weder Codeaudit noch Labortest.

## Evidenz zum Ausgangsstand

- [STATUS.md](STATUS.md) ist eine fortgeschriebene historische Chronik, kein unveränderter aktueller Laborbericht. Der letzte Abschnitt nennt 202 bestandene lokale Tests, lokal verifizierte CUP-Signatur und Paketprüfung. [40](40-POLICY-OBJECTS.md) beschreibt die Grenzen der Runtime-Objekte. Spätere CI-Evidenz für genau diesen Commit supersediert die offenen Build-Angaben bei Vorbereitung: [Actions 48568547459](https://github.com/FionaAleksic/Cardinal-OS/actions/runs/48568547459), Prüfjob 149229939038 (202 Tests) und ISO-Job 149230097043 (isolierte Object-Allow/Deny-, Zone-, NAT-, DNS- und DHCP-Uplink-Tests sowie Zusammenbau und Prüfung des signierten CUP). Der Prerelease ist veröffentlicht. Keine Hyper-V-Boot-, Update- oder Rollback-Abnahme für exakt diesen Stand belegt.
- Die Vorläuferläufe #26/#31/#32/#34–#38 werden in [31](31-ROUTING.md), [34](34-WAN-POLICY.md), [36](36-DYNAMIC-WAN.md), [37](37-DYNAMIC-UPLINK.md), [38](38-DNS-SERVICES.md), [39](39-NETWORK-ZONES.md) und [STATUS](STATUS.md) dokumentiert. Das sind isolierte Bausteinnachweise (u. a. Routing, DHCP, nftables/NAT, DNS und Zonen), keine Prüfung der gesamten signierten ISO/CUP auf NL0442. Kein Nachweis für Produktiv-/Internetbetrieb oder vollständige Zyxel-Kompatibilität.
- [07](07-TESTPLAN.md) listet die ISO-, Netzwerk-, Firewall-, Management- und Rollbackgates. Die Matrix ersetzt die einzelnen technischen Berichte nicht. Für die Prioritäten und die genaue Grenze der ersten v0.1.30-Arbeit siehe [BACKLOG.md](BACKLOG.md); der jüngere schriftliche Entwicklungsauftrag ordnet die Meilensteine anders als die historische [03-ROADMAP.md](03-ROADMAP.md).

### Nachtrag: v0.1.30-Arbeitsstand (außerhalb der Matrix-Basis)

Erste Policy-Vertikalscheibe in `c893c46`; kombinierter technischer Prüfstand `d5820ca`, [Actions 48573520666](https://github.com/FionaAleksic/Cardinal-OS/actions/runs/48573520666): Foundation-Checks und isolierte Debian-Netzwerk-/Pakettests erfolgreich. Die lokale Testserie umfasste 206 Tests. F18 bleibt in dieser Ausgangsmatrix auf dem v0.1.29-Stand; die neue Scheibe ist separat **TESTING**, denn für v0.1.30 liegen keine freigegebene ISO/CUP und keine Hyper-V-Abnahme vor. Such-/Filtervollständigkeit und weitere Advanced-Policy-Funktionen daraus nicht ableiten.

## Matrix

| ID | Fähigkeit | Referenz | Ziel | CARDINAL a21a9ad | Evidenz / Abgrenzung |
| --- | --- | --- | --- | --- | --- |
| F01 | x86-64 Debian-ISO, grafischer Installer, Live-Setup, Branding | EXTENSION | 0.1 | TESTING | Frühere NL0442-Installations-/Boot-Beobachtung in STATUS; v0.1.29-Endtest nicht ersetzt. |
| F02 | Ventoy, UEFI/BIOS, Hyper-V und physische NICs | EXTENSION | 0.9 | TESTING | Historische Hyper-V-Evidenz, Ventoy/Hardware-Praxistest offen; [05](05-ISO-INSTALLATION.md), [07](07-TESTPLAN.md). |
| F03 | Erststart und lokaler Management-Interface-Wizard | CORE (Konzept) | 0.1 | TESTING | Management-IP/Zuordnung dokumentiert; Zielstand upgraden und rebooten; [18](18-MANAGEMENT-SETUP.md). |
| F04 | Dashboard: Identität, CPU/RAM/Disk/Uptime, Interface-Status | CORE ZM | 0.1/0.6 | TESTING | Livewerte dokumentiert; keine Vollparität konfigurierbarer Widgets. |
| F05 | Port-Inventar, Port-Rollen WAN/LAN/DMZ/OPT | CORE ZM ZH | 0.1 | TESTING | Vorhanden, physische und virtuelle Identitäten unterscheiden; [27](27-NETWORK-INTERFACE.md). |
| F06 | Statisches IPv4-Ethernet, unabhängige sichere Aktivierung und Replay | CORE ZM | 0.1 | TESTING | Gesperrtes Management; keine generalisierte Reconfiguration; [27](27-NETWORK-INTERFACE.md), [28](28-ADVANCED-NETWORK.md). |
| F07 | VLAN 802.1Q, Subinterfaces und Persistenz | CORE ZM | 0.1/0.2 | TESTING | Statischer Umfang/1 VLAN-ID je Gerät; echte Hardware- und Replay-Matrix offen; [28](28-ADVANCED-NETWORK.md). |
| F08 | IPv4-DHCP-Server, Pools, Reservierungen und DHCP Table | CORE ZM | 0.1 | TESTING | Kea und Parser geprüft; nur bestätigtes LAN/DMZ; DORA-/Reboot-Endtest offen; [29](29-DHCP.md). |
| F09 | DHCP Router-/DNS-Optionen | CORE ZM | 0.1 | TESTING | Gateway nur explizites Opt-in; DNS-Option allein ist kein Resolver; [29](29-DHCP.md), [33](33-NAT.md). |
| F10 | Statische IPv4-Routen (inkl. priorisierte Default-Fallbackroute) | CORE ZM | 0.1 | TESTING | Isolierter Linux-Test #26, begrenzte Route/Metric/Overlap-Regeln; [31](31-ROUTING.md). |
| F11 | IPv4 WAN-Quellpolicy, statische Uplink-Auswahl | CORE ZM | 0.1 | TESTING | Genau ein statischer WAN-Pfad; #31 belegt Teilumfang; [34](34-WAN-POLICY.md). |
| F12 | WAN-DHCP Discovery und Lease/Renew | CORE ZM | 0.1 | TESTING | Isolierte #32/#34; nur ein WAN, kein Multi-WAN; [35](35-WAN-DIAGNOSTICS.md), [36](36-DYNAMIC-WAN.md). |
| F13 | Dynamischer WAN-Uplink, IPv4-Outbound + Masquerade | CORE ZM | 0.1 | TESTING | Isolierte #35; eigener fester Outbound-Pfad für ein LAN/DMZ, kein allgemeines Regelwerk; [37](37-DYNAMIC-UPLINK.md). |
| F14 | DNS-Weiterleitung und WAN-gebundene Diagnose | CORE ZM ZS | 0.1 | TESTING | Isolierte #36; begrenzte On-Link-DNS-Auswahl im dynamischen Pfad; [38](38-DNS-SERVICES.md). |
| F15 | DNS Resolver/Cache, lokale Namen/Records und DNSSEC | CORE ZS (DNS-Konfiguration); EXTENSION (DNSSEC) | 0.2 | NOT STARTED | Experimenteller Forwarder aus F14 ersetzt den geplanten Resolver nicht. |
| F16 | IPv4-Transit-Firewall, Default-Deny, Conntrack, Allow/Drop/Reject | CORE ZP | 0.1 | TESTING | Isolierte nftables-Tests; Daten-NICs statt Management; etablierte Sitzungen können weiterlaufen; [32](32-FIREWALL.md). |
| F17 | Regel anlegen, entfernen, verschieben, zählen und protokollieren | CORE ZP | 0.1 | TESTING | Terminale Reihenfolge, Rate-Limit, Zähler-Neustart nach Apply; [32](32-FIREWALL.md). |
| F18 | Regel editieren, klonen, aktivieren/deaktivieren, filtern | CORE ZP | 0.1.30 / 0.1 | NOT STARTED | Vorhandener Stand: Änderung durch Löschen/Neuanlage; fokussierte Mutationen und UI-/Dataplane-Tests siehe Backlog. |
| F19 | Zonen und isolierte konkrete Regel-Expansion | CORE ZM ZP | 0.1 | TESTING | Statische Momentaufnahme, keine dynamisch nachgeführte Mitgliedschaft; [39](39-NETWORK-ZONES.md). |
| F20 | IPv4 Host/Netz/Range, TCP/UDP-Port/-Bereich und flache Runtime-Gruppen | CORE ZM ZP | 0.1 | TESTING | Runtime-Objekte getrennt von Zyxel-Draft; lokale v29-Tests und isolierter Linux-Objekt-Test im exakten Release; [40](40-POLICY-OBJECTS.md). |
| F21 | Dynamische Zonen-/Objektreferenzen, verschachtelte Gruppen und Referenzschutz | CORE ZM ZP | 0.1 | IN DEVELOPMENT | Vorhanden: Referenzschutz für stabile, explizit expandierte Zeilen. Laufende automatische Neubildung und Verschachtelung nicht nachgewiesen. |
| F22 | FQDN-Adressobjekte/-Gruppen, DNS-Cache und TTL-/Ausfallverhalten | CORE ZM ZP | 0.1 | IN DEVELOPMENT | Teilsyntax im ZLD-Import, kein Runtime-FQDN-Matching belegt; [25](25-CONFIG-ENGINE.md). |
| F23 | Zeitplan-Objekte/Gruppen, einmalig/wiederkehrend, TZ/DST | CORE ZM ZP | 0.1 | NOT STARTED | Zeitplan muss den Dataplane-Entscheid nachvollziehbar verändern. |
| F24 | Firewall des Routers: INPUT/OUTPUT, sicherer Management-Pfad | CORE (To Device) ZP; EXTENSION (eigene OUTPUT-Abnahme) | 0.1 | IN DEVELOPMENT | HTTPS-Bindung und schmaler NAT-Input-Guard sind keine allgemeine Systemfirewall; [32](32-FIREWALL.md), [33](33-NAT.md). |
| F25 | Statisches SNAT/Masquerade, DNAT/Virtual Server | CORE ZN | 0.1 | TESTING | Begrenzte IPv4-Mappings; explizite passende Transitfreigabe; #38 als Vorläufer, [33](33-NAT.md). |
| F26 | Advanced NAT: 1:1, Viele 1:1, Bereiche, Dienstgruppen, IP-/Port-Pools | CORE (Referenztypen) ZN; EXTENSION (generische Pools) | 0.1 | NOT STARTED | Nicht aus einem einzelnen DNAT-Port ableiten; Dienste gegen post-DNAT-Regel prüfen. |
| F27 | NAT Loopback/Hairpin, auch Client und Ziel im selben Segment | CORE ZN | 0.1 | NOT STARTED | Isolation und Rückweg/conntrack getrennt nachweisen. Nur explizit ausgewählte Regeln. |
| F28 | Basis-Session-Monitor: Original-/Antwort-Tupel und Timeouts | CORE ZM | 0.1/0.6 | NOT STARTED | Conntrack-Benutzung/Zähler sind noch keine Session-Liste. |
| F29 | Session Control, Host-/Regel-Limits | CORE ZP | 0.6 | NOT STARTED | Eigenes Abnahmegate; kein Ersatz durch globale Prozesslimits. |
| F30 | Zentrales laufendes Inventar und atomare Startup-Aktivierung | CORE (Startup-Konfiguration) ZM ZF | 0.1/0.8 | IN DEVELOPMENT | Getrennte Runtime-Dateien und Replay vorhanden; keine gemeinsame Kandidaten-/Running-/Startup-Transaktion belegt; [25](25-CONFIG-ENGINE.md), [28](28-ADVANCED-NETWORK.md). |
| F31 | Sprach-, Datums-/TZ-/NTP-, Hostname- und Domain-Administration | CORE ZS | 0.8/0.9 | IN DEVELOPMENT | Hostname beim Installieren und Oberfläche vorhanden; kein vollständiger WebUI-Workflow belegt. |
| N01 | IPv6: Adressen, Präfixe, Routen, erlaubte ICMPv6-Typen und Filter | CORE ZM ZP | 0.2 | NOT STARTED | IPv6 bewusst geschlossen bis Policy-Parität. |
| N02 | IPv6 Router Advertisements, DHCPv6 Request/Lease, Prefix Delegation, Relay | CORE ZM ZI; EXTENSION (Breite je nach Betriebsart) | 0.2 | NOT STARTED | Modus/Upstream und Dataplane-Lab separat. |
| N03 | IPv4 DHCP Relay | CORE ZI | 0.2 | NOT STARTED | Weiterleitung und Interface-/Server-Allowlist testen. |
| N04 | PPPoE, Zugangskonten und WAN-MTU | CORE ZM ZI | 0.2 | NOT STARTED | Keine Übernahme unsicherer Legacy-Defaults. |
| N05 | Legacy-PPTP und IPv4/v6-Tunnelmodi | CORE ZM ZI | 0.2/0.4 | NOT STARTED | PPTP als Referenz dokumentieren, keine Standardfreigabe; Scope-Entscheidung. |
| N06 | Bridge, VLAN-Mitgliedschaft, L2-Isolation/Allowlist | CORE ZM | 0.2 | NOT STARTED | Klar von L3-Firewall unterscheiden. |
| N07 | Link Aggregation (Bond/LACP) | ABSENT ZI; EXTENSION | 0.2 | NOT STARTED | Kein Defizit gegenüber USG FLEX 200. |
| N08 | Multi-WAN Trunk, gewichtete Pfade, Gesundheitsprüfung und Failover | CORE ZM | 0.2 | NOT STARTED | Einzel-Uplink F11–F13 reicht nicht; Session-Stickiness und Rückwechsel testen. |
| N09 | Virtueller Server-Load-Balancer + Betriebsstatus | CORE ZN | 0.2 | NOT STARTED | Nicht WAN-Lastausgleich. Referenz: zehn IPv4-Regeln, bis vier Realserver pro Regel beim 200. |
| N10 | DNS Inbound Load Balancing | CORE ZM | 0.2/0.8 | NOT STARTED | Explizit eigene Funktion, nicht allgemeiner DNS-Resolver. |
| N11 | RIP, OSPF (Bereiche/virtuelle Links), BGP | CORE ZM | 0.2 | NOT STARTED | ZLD-Menü nennt BGP über IPSec; allgemeines FRR-Peering geht darüber hinaus. |
| N12 | IGMP/Multicast mit beobachtbarer Gruppenstatistik | CORE ZM | 0.2 | NOT STARTED | L3-Weiterleitung und IGMP-Snooping separat bewerten. |
| N13 | DDNS-Providerkonfiguration und Updatezustand | CORE ZM | 0.2 | NOT STARTED | Providerabhängig; Token weder loggen noch exportieren. |
| N14 | IP/MAC Binding und Ausnahmen (Konfiguration + Monitor) | CORE ZM | 0.2/0.6 | NOT STARTED | DHCP-Reservation allein ist keine Durchsetzung. |
| N15 | ALG (SIP/H.323/FTP) und Redirect-Dienst (HTTP/SMTP) | CORE ZM | 0.2 | NOT STARTED | Optionale, sicherheitsgeprüfte Kompatibilitätsfunktionen; kein Zwang zur Aktivierung. |
| N16 | UPnP/NAT-PMP, Anzeige automatisch geöffneter Weiterleitungen | CORE ZM | 0.2/0.6 | NOT STARTED | Erst bei explizitem Projekt-Scope; niemals still aktivieren. |
| N17 | Mobilfunk-Interface und Status | HARDWARE ZM ZH | 0.2/0.6 | NOT STARTED | Optionale kompatible Hardware; physischer Test erforderlich. |
| N18 | Feste Zyxel-Port-Gruppen und SD-WAN Mode | ABSENT ZI | — | NOT STARTED | Familienmenü oder Softwarealternative ist kein Nachweis beim 200. |
| I01 | HTTPS-Adminlogin, Session, CSRF/Origin und Management-Bindung | CORE ZS | 0.1/0.3 | TESTING | Frühere UI/SSH-Bestätigung in STATUS; keine Rollen-/Produktionsabnahme, [21](21-WEB-AUTH.md). |
| I02 | SSH auf Management, HTTPS/SSH-Dienstkontrolle je Zone und Host | CORE ZS | 0.3 | IN DEVELOPMENT | Management-Bindung vorhanden; vollständiger Dienstkontroll-Workflow nicht belegt; [22](22-SSH.md). |
| I03 | Admin-Benutzer, Gruppen/Rollen/Rechte, auditierte Änderungen | CORE (Benutzer/Gruppen) ZM; EXTENSION (granulare Rollen) | 0.3 | NOT STARTED | Einzelner lokaler Admin ist kein RBAC. |
| I04 | Benutzer-/Gruppenobjekte, Sessiondefaults, MAC-Auth | CORE ZM | 0.3 | NOT STARTED | Mehrere Identitäten, Ein-/Ausschalten und Defaultregeln testen. |
| I05 | Active Directory, LDAP, RADIUS als AAA-Quellen | CORE ZM | 0.3 | NOT STARTED | Nur Labordomäne/Tests mit Einwilligung; kein Produktiv-AD. |
| I06 | RADIUS-Server, Authentifizierungsmethoden/Priorität | CORE ZS ZM | 0.3 | NOT STARTED | Authentifizierung und Autorisierung getrennt dokumentieren. |
| I07 | SSO-Agent/Integration und benutzerbasierte Security Policy | CORE ZP ZM; VENDOR (Zyxel-Agent) | 0.3 | NOT STARTED | Offene Schnittstelle/geeignete Integration; keine Zyxel-Agent-Kompatibilität behauptet. |
| I08 | Webauth/Captive Portal: Zustimmung, Freistellungen, Gäste, temporäre Anmeldung | CORE ZM | 0.3 | NOT STARTED | Isolation, Ablauf und Barrierefreiheit prüfen. |
| I09 | 2FA, Wiederherstellung und Widerruf | CORE (VPN-OTP per Mail/SMS) ZM; EXTENSION (TOTP/weitere) | 0.3 | NOT STARTED | Kein unbestätigter E-Mail-/SMS-Versand; Recovery benötigt eigene Abnahme. |
| I10 | Lokale und vertrauenswürdige Zertifikate, Ablauf/Erneuerung | CORE ZM | 0.3 | IN DEVELOPMENT | Selbstsignierte Management-Zertifikate vorhanden; kein allgemeines Trust Store/Rotation/Lifecycle, [21](21-WEB-AUTH.md). |
| I11 | Telnet und FTP als Legacy-Management | CORE ZS | — | NOT STARTED | Bewusste Abweichung: keine unsicheren Managementdienste als Standard. |
| V01 | IPsec/IKEv2 S2S: Gateways, Verbindungen und VTI | CORE ZM | 0.4 | NOT STARTED | Beidseitig isolierte Interop, rekey und Wiederanlauf. |
| V02 | IPsec/IKEv2 Fernzugriff, Verbindungsmonitor, Konzentrator und Konfigurationsprofil | CORE ZM; VENDOR (Zyxel-Client-Provisioning) | 0.4 | NOT STARTED | Veraltete Cipher nicht als Standard. |
| V03 | L2TP/IPsec und VPN-Setup-Wizard | CORE ZM | 0.4 | NOT STARTED | VPN-Assistent muss das konkrete Backend vollständig abbilden. |
| V04 | SSL VPN, Zugang je Gruppe, Portal und Sitzungen | CORE ZM; VENDOR (Client/Kompatibilität) | 0.4 | NOT STARTED | Offene SSL-VPN-Implementierung statt Zyxel-Protokoll zusagen. |
| V05 | WireGuard mit Peerverwaltung und Status | EXTENSION | 0.4 | NOT STARTED | Eigenes Format; keine Zyxel-Profilparität. |
| V06 | Remote AP VPN, Azure und AWS VPC | HARDWARE/VENDOR ZI ZM | 0.4 | NOT STARTED | AWS laut Matrix CLI; eigene Cloudprofile brauchen separate Freigabe/Tests. |
| S01 | IDS/IPS: Profile, Signaturen, Ausnahmen und Statistiken | LICENSED ZM ZL; CORE (eigene Signaturen) ZI | 0.5 | NOT STARTED | Suricata-Eignung/Lizenz/Medium und fail-closed Szenarien prüfen; keine Zyxel-Feeds. |
| S02 | Application Control / App Patrol | LICENSED ZM ZL | 0.5 | NOT STARTED | Offener Klassifikator auf Abdeckung/Falschpositive prüfen; kein Namensklon. |
| S03 | Web- und DNS-Content-Filter: Profile, allow/block, Blockseite | LICENSED ZM ZL; CORE (begrenzte Listen) ZI | 0.5 | NOT STARTED | Profile, Cache/TTL und Ausschlüsse operational testen. |
| S04 | IP-/DNS-/URL-Reputation, Feeds/External Block List | LICENSED ZM ZL | 0.5 | NOT STARTED | Quelle, Aktualität und automatischen Rückfall dokumentieren. |
| S05 | GeoIP-Adressobjekte, Update und Ausnahmen | CORE ZM ZS | 0.5 | NOT STARTED | Lizenz und Zuordnungsfehler des alternativen Datensatzes getrennt behandeln. |
| S06 | Anti-Malware, Archive, allow/block und IP-Ausnahmen | LICENSED ZM ZL; CORE (begrenzte Listen) ZI | 0.5 | NOT STARTED | Separates Backend/Dateiscanning; keine verschlüsselten Inhalte still abfangen. |
| S07 | E-Mail-Sicherheit: Anti-Spam, DNSBL, Listen und Zähler | LICENSED ZM ZL; CORE (begrenzte Listen) ZI | 0.5 | NOT STARTED | Produkt-/Backendgrenze dokumentieren; keine legitimen E-Mails als Testverkehr nutzen. |
| S08 | Anomaly Detection & Prevention, Flood-Regeln und Ausnahmen | CORE ZI ZP | 0.5 | NOT STARTED | Erst Monitoring, dann nach expliziter Freigabe Blockpfad validieren. |
| S09 | TLS-Inspection, Profile, Bypass und Zertifikatsstatus | CORE ZM ZI | 0.5 | NOT STARTED | Nur bewusst freigegebene isolierte Testclients; standardmäßig aus. |
| S10 | Sandboxing unbekannter Dateien | LICENSED/VENDOR ZI ZL | 0.5 | NOT STARTED | Offline-/isolierter Ersatz nur nach rechtlicher und technischer Klärung; kein automatischer Upload. |
| S11 | CDR-Korrelation, Quarantäne, Verlauf und Ausnahmen | LICENSED/VENDOR ZM ZL | 0.5 | NOT STARTED | Eigenständige Workflows mit Abbruch und Audit; keine Proprietärprotokolle kopieren. |
| S12 | Signatur-/Feed-Updates, Status und Ablaufwarnung | LICENSED ZM ZL | 0.5 | NOT STARTED | Vom CARDINAL-CUP-Vertrauen getrennt; Feedintegrität, Lizenz und Verfügbarkeit dokumentieren. |
| M01 | Live-Port-/Interface-/Traffic-Ansicht und historische Nutzung | CORE ZM | 0.6 | IN DEVELOPMENT | Livewerte vorhanden; Visualisierung und historischer Speicher fehlen. |
| M02 | DHCP-/Login-/Gast-/DDNS-/IGMP-/USB-/Cellular-/UPnP-Status | CORE/HARDWARE ZM | 0.6 | IN DEVELOPMENT | DHCP und optionaler Lease-Status vorhanden, die restlichen Ansichten nicht als funktionsfähig belegt. |
| M03 | Device Insight, Ethernet-Nachbarn/LLDP und IP/MAC-Überwachung | CORE ZM; VENDOR (ZDP/ZON) | 0.6 | NOT STARTED | LLDP-Standard statt ZON-/ZDP-Abhängigkeit, fehlende Herstellererkennung offen ausweisen. |
| M04 | Session-Monitor und Betriebsstatus für FQDN-/LB-/VPN-Regeln | CORE ZM | 0.6 | NOT STARTED | UI mit echten Backend-Befunden, nicht nur Platzhalter. |
| M05 | SNMP, Syslog, Mailbericht, System-/AP-/Gastlogviewer | CORE ZM ZS | 0.6 | NOT STARTED | Zugangsdaten im gesicherten Store; für Test Dummy-Ziel nutzen; SNMPv3 primär prüfen. |
| M06 | Sicherheitsstatistiken je UTM-Profil, TLS-Cache und Containment | CORE (Ansichten) / LICENSED (Backend) ZM ZL | 0.6 | NOT STARTED | Abhängig von 0.5-Modulen und kontrollierter Datenerfassung. |
| M07 | Ping/Traceroute, Routing Traces sowie Paketfluss-/SNAT-Plan | CORE ZM | 0.6 | IN DEVELOPMENT | Beschränkter lokaler Upstream-ICMP-Check vorhanden; keine generelle Diagnose/Paketflussansicht, [35](35-WAN-DIAGNOSTICS.md). |
| M08 | Packet Capture: lokal, AP, remote; Dateimanagement | CORE/HARDWARE ZM | 0.6 | NOT STARTED | Nur autorisiertes Labornetz; Zugriff, Filter, Größenlimits, Laufzeit und Löschung. |
| M09 | Diagnosesammlung, Systemlogexport und Support Bundle | CORE ZM | 0.6 | NOT STARTED | Secrets redigieren und Download bewusst steuern. |
| W01 | BWM/QoS, Bandbreitenregeln mit Messwerten | CORE ZM | 0.7 | NOT STARTED | Linux tc-Kandidat; Fairness und Reihenfolge nachweisen. |
| W02 | Externer AP-Controller: Discovery, Gruppen, Firmware-/AP-Policy | CORE/HARDWARE ZM ZL | 0.7 | NOT STARTED | Nur unterstützte APs; keine Zyxel-Firmware verteilen. |
| W03 | AP-Radio, SSID, Access-Security, VLAN/Port und Load Balancing | CORE/HARDWARE ZM | 0.7 | NOT STARTED | Kompatibilitätsmatrix je AP; kein integrierter Funk vorausgesetzt. |
| W04 | Station-/SSID-/AP-Status, Wireless Health, Auto Healing und Rogue/Friendly-AP | CORE/HARDWARE ZM | 0.7 | NOT STARTED | Passive Beobachtung; kein Eingriff in fremde APs. |
| W05 | Mesh/ZyMesh, Secure WiFi und RTLS | VENDOR/HARDWARE/teilweise LICENSED ZM ZL | 0.7 | NOT STARTED | Offene Alternative nur für benannte Testgeräte; Ekahau-RTLS nicht voraussetzen. |
| W06 | Hotspot: Gutscheine/Gastzeit, Walled Garden, IPnP und Sponsoring | LICENSED ZM ZL | 0.7 | NOT STARTED | Standard-Captive-Portal aus I08 unabhängig. |
| W07 | Hotspot-Billing/Rabatte, Internetzahlung und Bondrucker | LICENSED/HARDWARE ZM ZL | 0.7 | NOT STARTED | Sensible Zahlungsintegration und physische Peripherie gesondert entscheiden; kein Kauf/Transfer. |
| W08 | Zentrale Verwaltung: On-Prem/Cloud, Monitor-only, Analytics | VENDOR/LICENSED ZI ZM ZL | 0.7 | NOT STARTED | Nebula, SecuManager und SecuReporter nicht als API-kompatibel voraussetzen; offene Verwaltung/Reports. |
| W09 | HA active/passive: Zustand, Sync und Failover | ABSENT (Device HA Pro) ZI; EXTENSION | 0.7 | NOT STARTED | Keepalived-Kandidat; Konfigurations-/Session-Sync getrennt, zwei Testgeräte erforderlich. |
| W10 | Integriertes WLAN, Concurrent Device Upgrade | ABSENT ZI | — | NOT STARTED | W-/größere Modelle nicht mit dem 200 gleichsetzen. |
| C01 | Konfigurations-Dateimanager: Upload, Draft-Restore und Original-Download | CORE ZM ZF | 0.8 | TESTING | Byte-treues Archiv, kein Cross-Device-Import; [24](24-CONFIG-FILES.md). |
| C02 | Teilweiser Zyxel-Parser/Editor mit erhaltenen unbekannten Blöcken | EXTENSION | 0.8 | TESTING | Synthetische Fälle und klar als Draft; [25](25-CONFIG-ENGINE.md), [26](26-OBJECT-MANAGEMENT.md). |
| C03 | Native validierte Running-/Startup-Config (vollständig) | CORE (vergleichbarer Workflow) ZF | 0.8 | IN DEVELOPMENT | F30 ist Grundlage; Import-Draft wird niemals automatisch aktiviert. |
| C04 | Atomisches Backup, Restore, Fehlerjournal und Last-Known-Good | CORE ZF | 0.8 | IN DEVELOPMENT | CUP-Backup und Teil-Replay sind kein Vollsystem-Restore; Gate [07](07-TESTPLAN.md). |
| C05 | Zyxel semantischer Import/Export und Konfigurationsmigration | EXTENSION | 0.8 | IN DEVELOPMENT | Teilsyntax und Bytes vorhanden, kein vollständiger semantischer Rundlauf; verschlüsselte Secrets nicht entschlüsseln. |
| C06 | Vollständiger webbasierter Setup-Wizard WAN/LAN/VPN | CORE ZM | 0.8 | IN DEVELOPMENT | Lokaler Wizard vorhanden; kein vollständiger Web-Workflow. |
| R01 | Signierte CUP-v2-Anwendungs/Systemupdates mit exact-base-Abgleich | EXTENSION | 0.1/0.9 | TESTING | Lokale Signatur/Tests; kein NL0442-Onlineupdate belegt; [30](30-CUP-V2.md). |
| R02 | Verifiziertes Onlineupdate, Rollback/Abbruch, A/B-OS und Recovery | CORE (Firmwareauswahl/Recovery-Konzept) ZF; EXTENSION (A/B) | 0.9 | IN DEVELOPMENT | CUP-Transaktion/Recovery-Journal vorhanden; nicht vollständige Appliance-Recovery. |
| R03 | Factory Reset, sicheres Reboot/Shutdown, erneutes Setup und Wiedergewinnung Management | CORE ZM ZF | 0.9 | IN DEVELOPMENT | Systemfunktionen vorhanden; Abnahme/Bedienung aus sauberer Installation offen. |
| R04 | Automatische Betriebssystem-Sicherheitsupdates | EXTENSION | 0.9 | NOT STARTED | Nicht mit Signaturfeeds oder CUP gleichsetzen. |
| R05 | Debug-/Shell-Dateiverwaltung der Referenz | CORE ZF | — | NOT STARTED | Bewusste Abweichung: kein allgemeines WebUI-Shell- oder Rootskript-Frontend. |
| R06 | Authentifizierte, barrierefreie, mehrsprachige vollständige WebUI | CORE ZM ZS | 0.9 | IN DEVELOPMENT | Navigationsansicht ≠ Workflow; Tastatur, Screenreader, Sprachen und Backend prüfen. |
| R07 | CI-Artefakte, Hashes, unveränderliche Releases, Dokumentationsgates | EXTENSION | 0.1/0.9 | TESTING | Versionsgates/Build-Rezepte vorhanden. Reproduzierbare Release- und Hardware-Abnahme ausstehend; [10](10-BUILD-DEV.md), [12](12-PRERELEASE.md). |
| R08 | Leistungs-, Boot-, Fail-closed-, Hardware- und Langzeittests, Nutzerfreigabe | EXTENSION | 0.9/1.0 | TESTING | Vorläufer-Tests aus [07](07-TESTPLAN.md) und [STATUS](STATUS.md); explizite Freigabe vor Stable. |
| R09 | Portanordnung, SFP, USB/Log-Datenträger, serielle Konsole und LEDs | HARDWARE ZH | 0.9 | NOT STARTED | Appliance-Portlayout nicht kopieren; 200 hat zwei WAN-/vier LAN/DMZ-RJ45, zwei USB und DB9; SFP laut Hardwarehinweis revisionsabhängig. Physische CARDINAL-Kompatibilität abhängig von Treiber/NIC. |

## Abhängigkeiten und bewusste Abweichungen

- **Kommerzielle Dienste:** Nebula/NCC, SecuReporter, SecuManager, Secure WiFi, ZyMesh, Zyxel-Agent/Client, ZDP/ZON, Cloud-Sandbox, CDR, proprietäre Filterlisten und Fachperipherie getrennt markieren. Funktionen ohne geeigneten offenen Ersatz bleiben als offene Scope-Entscheidung sichtbar; keine Aktivierung eines Kundenkontos und keine Herstellerkompatibilität ohne konkreten Nachweis.
- **Nicht als Hardwareziel kopieren:** Anzahl/Art der Ports, PHY/ASIC-Durchsatz, Funkmodul, AP-/Session-Limits und Lizenzpakete unterscheiden sich je Modell und Hardware. Reproduzierbare CARDINAL-Messwerte mit Systemdaten anstelle der beworbenen Zyxel-Laborwerte veröffentlichen.
- **Erweiterungen:** LAG, HA, WireGuard, x86-64/ISO/Ventoy, signiertes CUP, A/B-OS-Strategie sind CARDINAL-Scope. Die nativen Zyxel-Dateiformate und Firmware werden nicht als austauschbar bezeichnet.
- **Sichere Defaults:** Management nicht aus WAN freigeben, kein Legacy-Telnet/FTP oder Web-Shell standardmäßig; SaaS, Lizenz- und Hardware-Abhängigkeiten nicht automatisch aktivieren. Kein produktiver oder fremder Netztest.

## Offizielle Referenzen

- ZI – [Zyxel Modellvergleich und Betriebsarten, USG FLEX 200 ZLD 5.42](https://download.zyxel.com/USG_FLEX_200/user_guide_web/FLEX5.42/h_Intro.html)
- ZM – [Zyxel Web Configurator und Menüübersicht](https://download.zyxel.com/USG_FLEX_200/user_guide_web/FLEX5.42/h_WebConfigurator.html)
- ZP – [Zyxel Security Policy, Anomaly Detection und Session Control](https://download.zyxel.com/USG_FLEX_200/user_guide_web/FLEX5.42/h_SecurityPolicy.html)
- ZN – [Zyxel NAT, Loopback und Virtual Server Load Balancing](https://download.zyxel.com/USG_FLEX_200/user_guide_web/FLEX5.42/h_NAT.html)
- ZS – [Zyxel System- und Managementdienst-Einstellungen](https://download.zyxel.com/USG_FLEX_200/user_guide_web/FLEX5.42/h_System.html)
- ZH – [Zyxel Hardware, Interfaces und Zonen](https://download.zyxel.com/USG_FLEX_200/user_guide_web/FLEX5.42/h_HW.html), [Interfaces](https://download.zyxel.com/USG_FLEX_200/user_guide_web/FLEX5.42/h_Interface.html)
- ZF – [Zyxel Konfigurations- und Firmware-Dateimanager](https://download.zyxel.com/USG_FLEX_200/user_guide_web/FLEX5.42/h_FileManager.html)
- ZL – [Zyxel Lizenzübersicht](https://info.zyxel.com/usgflex), [USG FLEX 200 technische Daten und Lizenzhinweise](https://dev.zyxel.com/us/en-us/products/firewall-ngfw/usg-flex-200/license-and-spec)
- [Zyxel vollständiges Modellhandbuch als PDF](https://download.zyxel.com/USG_FLEX_200/user_guide/USG%20FLEX%20200-UG.pdf)
