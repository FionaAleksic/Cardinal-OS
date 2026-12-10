# BASTION F 200 – Priorisierter Backlog bis v1.0.0

**Basis:** `v0.1.29-dev` / `a21a9ad746790edb37feace7c435adcb1a8c0b9a`. Die neue Reihenfolge stammt aus dem schriftlichen Projektauftrag; [03-ROADMAP.md](03-ROADMAP.md) bleibt zunächst als frühere Historie erhalten. Funktionsumfang und evidenzbasierter Status: [FEATURE-MATRIX.md](FEATURE-MATRIX.md). Das Releasegate ist keine Prozentzählung: jeder Pflichtumfang braucht einen versionierten Nachweis.

## P0 – v0.1.29 als verlässliche Ausgangsbasis

1. **Freeze:** vorhandenen Branch, Tag und Artefakte nicht umschreiben. Änderungen an dieser Version nur als dokumentierter neuer Entwicklungsstand. CI-Nachweis für genau `a21a9ad`: [Actions 48568547459](https://github.com/FionaAleksic/Cardinal-OS/actions/runs/48568547459), 202 Tests; Linux-Bausteine und CUP-Zusammenbau/Signaturprüfung erfolgreich. Prerelease veröffentlicht. Keine Abnahme von Hyper-V-Boot, Installation, CUP-Update oder Rollback der exakten Version belegt.
2. **Isolierte Evidenz nachholen:** auf NL0442 erst nach bestätigter isolierter Topologie (keine externen oder produktiven Switches). Frische Wegwerf-VM, Start von exakt gehashter ISO, Install/Reboot ohne ISO, HTTPS-Anmeldung, Management erreichbar; statischer LAN/WAN-Fall, dynamischer WAN/DHCP-Fall, DNS, IPv4 Default-Deny und NAT mit eigenem Fixture. Vorab Archiv/Checkpoint. Update auf genau passende Baseline und Rollback separat prüfen; die v29-Objekt-Metadaten vor Downgrade gemäß [40](40-POLICY-OBJECTS.md) bereinigen oder kompatible Konfiguration zurückspielen. Jede Messung mit Version, Testtopologie und Soll/Ist festhalten.
3. **Rollback-Grenzen:** keine Änderung an Produktivroutern, realen DHCP-/AD-/WAN-Netzen oder vorhandenen VMs mit unbekannter Rolle. Echte Hardware, Ventoy und Signierung als getrennte Gates dokumentieren. Eine grüne CI, ein gebootetes Menü oder ein vorhandener Prüfpunkt ersetzt keinen Ende-zu-Ende-Nachweis.

## P1 – v0.1.30-dev: Advanced Security Policy (erste vertikale Scheibe)

**Nachtrag zum Arbeitsstand:** Erste Scheibe `c893c46`, kombinierter technischer Prüfstand `d5820ca`: [Actions 48573520666](https://github.com/FionaAleksic/Cardinal-OS/actions/runs/48573520666) mit grünen Foundation-Checks und isolierten Debian-Pakettests. ISO/CUP und Hyper-V-Abnahme für v0.1.30 bleiben offen.

**Scope:** ausschließlich bestätigte statische IPv4-Transitregeln im vorhandenen Backend. Keine allgemeine INPUT/OUTPUT-Policy, kein IPv6-Öffnen, keine Vendor-Vollmigration, kein dynamischer WAN-Regelausbau und keine UTM. Ohne Root-Netzänderung am Entwickler-PC; Dataplane-Tests nur im isolierten Linux-Namespace oder auf einer wegwerfbaren Lab-VM.

| Gate | Arbeit und abprüfbare Kriterien |
| --- | --- |
| 1. Schema und identische Rückwärtslesbarkeit | Bestehende Regeln ohne neues Aktiv-Attribut behalten ihr bisheriges Verhalten. IDs, Quell-/Zielrichtung, Objekt-/Zonenherkunft und Reihenfolge dürfen bei der Migration nicht still verloren gehen. Neue Entwürfe können inaktiv sein. Schalter wirkt auf Dataplane, nicht bloß auf Anzeige. Rückwärtskompatibilität mit älterem Validator konkret prüfen, sonst ISO/Restore-/Downgradeweg dokumentieren. |
| 2. Aktionen bis Backend | Editieren aktualisiert vorhandenen Eintrag ohne unbeabsichtigtes Neuordnen. Klonen erhält den Ursprungsdatensatz unverändert, bekommt eine neue ID, explizite stabile Position und startet inaktiv. Ein-/Ausschalten bleibt explizit. Für bereits expandierte Zonen- oder Objektregeln wird Herkunft nicht still abgestreift; wenn ein sicherer Edit nicht passt, blockiert die Oberfläche und erklärt den zulässigen Weg. |
| 3. Sichere Validierung und Transaktion | Authentifizierung, Origin/CSRF und unabhängige Worker-Validierung beibehalten; unveränderter Managementpfad und keine Neuanlage außerhalb bestätigter Dateninterfaces. Kandidat vor Mutationen vollständig prüfen. Regelbudget, ungültige Zonen/CIDRs/Ports/IDs und veraltete Referenzen vorher ablehnen. Inaktive Allow-Regeln dürfen weder Forwarding freigeben noch aktive NAT-Abhängigkeiten erfüllen. Ein Fehler produziert keinen Teilzustand und keinen Fail-open-Fallback. |
| 4. WebUI / Bedienung | Im bestehenden Policy-Control-Panel sind Edit, Clone, Enable, Disable, Position, eindeutige States und Fehlermeldungen sichtbar. Wahl und Wirkung sind auch mit Tastatur nachvollziehbar. Backend-Fehler werden sichtbar; kein grüner Status für eine abgelehnte Änderung. Erweiterte Suche/Filter kann nach dem ersten Ende-zu-Ende-Slice fertiggestellt werden. |
| 5. Nachweis der Wirkung | Unit-/API-/Web-Regression, danach isolierter Linux-Realtest mit neuen Verbindungen: inaktive Regel lässt nichts zusätzlich durch, Aktivieren ändert nur den gewünschten Flow, Reihenfolge zweier überlappender Regeln ändert dessen Ergebnis, standardmäßige Umkehrrichtung bleibt gesperrt und Managementpfad bleibt erreichbar. Bestehende Conntrack-Sitzungen separat prüfen und Aussagegrenze dokumentieren; kein Versprechen sofortiger Revokation. |
| 6. Neustart, Fehler und Update | Persistierter Zustand plus echter Neustart, fehlgeschlagene Kandidatenprüfung und Fehler während Apply mit beobachteter Rückkehr oder sicher abgeschaltetem Forwarding. Update/Abbruch/Rollback aus exakt unterstützter Version im Labor. Signierung nur für den fixierten, technisch geprüften Kandidaten anfragen. Die signierten Artefakte vor Veröffentlichung für Upgrade/Rollback im Labor nachweisen; ein vorbereiteter Branch ist kein veröffentlichter Release. |

**Abhängigkeiten:** [30-CUP-V2.md](30-CUP-V2.md), [32-FIREWALL.md](32-FIREWALL.md), [33-NAT.md](33-NAT.md), [39-NETWORK-ZONES.md](39-NETWORK-ZONES.md), [40-POLICY-OBJECTS.md](40-POLICY-OBJECTS.md). Die in v0.1.29 dokumentierte bewusste Trennung von Importentwurf und Runtime bleibt erhalten. Der Release darf funktional schmaler sein als F18, solange Teilleistungen und offene Gates als solche benannt werden.

## P2 – v0.1.x Foundation schließen

| Reihenfolge | Arbeitspaket | Abnahme |
| --- | --- | --- |
| 1 | NAT-Abdeckung, klaren Systemverkehrsvertrag und Referenzschutz modellieren | Standardpfade und gesicherte Managementausnahme; IPv4 INPUT/OUTPUT/FORWARD getrennt abnehmen; deterministische Reihenfolge und Status, keine implizite Portöffnung. |
| 2 | Deklarative Zonen-/Objektpolicy, zentrale Kandidaten-/Running-/Startup-Transaktion | Vorschau/Referenzen/Delta/atomarer Commit, keine laufende Synchronisation privilegierter Quellen, sicherer Neustart und dokumentierte Last-Known-Good-Strategie. |
| 3 | Advanced NAT und Hairpin | Positiv/negativ je expliziter Verbindung; gleiche/verschiedene Segmente, korrekter Original-/Antwortpfad, Filterwirkung trotz Übersetzung; keine fremden Tabellen überschreiben. |
| 4 | FQDN- und Zeitplan-Objekte, Session-Monitor | TTL/Resolve-Failure, Zeitzone/DST, Reboot, kontrollierte Anzeige von Tuple/Zeit/Regel; Daten als Nachweis, kein UI-Mock. |
| 5 | Basisroute, DHCP/DNS, Management, NAT und Policy integrieren | Statisch und dynamisch, Power-Cycle, Upgrade, kaputtes Input/Route-Setup, Management-/Dataplane-Trennung, reproduzierbarer Rückfall und Benutzerhandbuch. |

## P3 – Erweiterungen in abhängiger Reihenfolge

| Meilenstein | Priorität und Abhängigkeit | Mindestabnahme vor Weitergabe |
| --- | --- | --- |
| v0.2.x – Advanced Networking | IPv6-Sperrgrenze zuerst in echte Policy überführen; RA/DHCPv6/Relay/PD, Bridge/PPPoE, WAN-Failover/LB; danach FRR (RIP/OSPF/BGP), IGMP/Multicast/DDNS; LAG als eigenes Ziel. Kea/Unbound/FRR-Kompatibilität bewerten. | Zwei voneinander getrennte IPv4/v6-Labore; kein Policy-Bypass; Lease/Route/Failover mit Neustart und Persistenz. |
| v0.3.x – Identity & Access | RBAC und Audit als Fundament, dann AD/LDAP/RADIUS/SSO, Benutzerregeln, Captive Portal, 2FA und Zertifikate; nur Labordomäne. | Unterschiedliche Rollen sehen/ändern nur Erlaubtes; Ein-/Ausloggen aktualisiert Benutzerpolicy; Lockout-Recovery, Backup und Zertifikatsablauf funktionieren. |
| v0.4.x – VPN | IKEv2/IPsec S2S und Remote-Zugriff zuerst; dann WireGuard, SSL VPN, L2TP/IPsec, Monitoring und Wizard. | Interop mit benannten Gegenstellen, Reconnect/Rekey, Routenauswahl, MTU und Negativtest ohne VPN-Bypass. |
| v0.5.x – UTM | IDS/IPS und Signaturupdates, Anomalie/DoS und DNS-/IP-Filtering zuerst; danach App-/Content-/Malware-/GeoIP, Mail und Sandboxing. SSL-Inspection nur explizit opt-in; Quellen, Datenschutz und Last getrennt. | Eigener autorisierter Labverkehr, ungefährliche synthetische Fixtures; Monitor-/Block-Modus, Fehler bei Feed-/Dienst-Ausfall, dokumentierte Leistung. Keine Exploits, kein Hochladen unbekannter Kundendateien. |
| v0.6.x – Monitoring | Session/Device Insight, Traffic/Trend, Login, Bindings/LLDP und Schnittstellenstatus; danach SNMP/Syslog/Berichte, Diagnostic/Capture/Packet Flow. | Zähler/Nachweise korrelieren mit eigenen Labläufen; Berechtigung, Redaktions-/Lösch- und Retentionsregeln dokumentiert. |
| v0.7.x – Advanced Services | QoS/BWM, Hotspot, AP/SSID/WLAN und Mesh/Rogue-AP; danach zentraler Manager und HA; offene Alternativen und kompatible Geräte benennen. | Lastausgleich und Failover messbar, Kontrollpfad erreichbar, kein DHCP-Konflikt. Mehrere isolierte Systeme, echte APs nur mit Berechtigung. |
| v0.8.x – Configuration & Migration | Vollständiger nativer Startup/Running-Vertrag und Backup/Restore; dann semantischer Zyxel-Import/Export, Migrationsbericht und Onboarding-Wizard. | Verifizierte Einzel-Familienmatrix, unbekannte Blöcke erhalten/ausgewiesen, nie ausführen; redigierte Fixtures, Wiederanlauf und Reimport. |
| v0.9.x – Release Preparation | A/B- oder vergleichbar überprüfbare Recovery-Strategie, OS-Updates, Factory Reset, Accessibility/i18n, Performance, Hardware-Matrix und vollständige Nutzer-/Admin-Doku. | Reproduzierbar installierte ISO und Upgrade/Rollback; kritische/blockierende Fehler geschlossen; eindeutige Hardware- und Funktionsliste. |
| v1.0.0 – Stable | Keine ungeklärten Pflichtabweichungen, feste Gates und abschließende Nutzerfreigabe. | Vollständiger Nachweis der vereinbarten Pflichtfunktionen, Update/Restore/Reboot, überwachte Sicherheitswartung und bestätigte Freigabe vor Veröffentlichung. |

## Arbeits- und Release-Regeln

- Feature-Branches klein halten. Beim Ermitteln des Status Release-Commit und Artefakthash nennen; auf bereitgestellten Nutzersystemen nur den freigegebenen Pfad verwenden. `main` bleibt gemeinsame Basis, die Variante bleibt getrennt.
- Bei jeder Tranche Code, Unit-/API-/UI-Test, isolierten Paket-/Reboot-Test, Dokumentation und Abweichungen aktualisieren. Nicht getestete Stufen klar ausweisen. Ein funktionierendes Menü ist kein funktionierendes Backend.
- Signaturbedarf am vorbereiteten unveränderlichen Stand melden. Nur kompatible CUP erzeugen, exact-base-Abgleich und freigegebenes PowerShell-Skript beibehalten; keine privaten Schlüssel kopieren oder in Git/Tickets/Logs übernehmen. Unabhängige Arbeit in separatem Branch fortsetzen.
- Freigaben nur anfordern, wenn Release/Hardware/Signatur/Scope tatsächlich daran hängen; kein Fail-open als Workaround. Bekannte Fehler aus CI reproduzierbar beheben, unveränderlichen veröffentlichten Stand nicht neu beschreiben.
- Täglicher Kurzbericht mit Version/Commit, implementierten bzw. verifizierten Änderungen, CI-Status, offenen Praxisgates und nächstem Arbeitspaket. Gesamtfortschritt nur mit transparentem Nenner (z. B. verifizierte Pflichtpunkte / vereinbarte Pflichtpunkte), nicht aus Versionsnummer ableiten.
