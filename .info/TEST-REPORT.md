# Verifizierte Tests und Freigabegrenzen

## v0.1.29-dev – 10.12.2026

Quellstand: `a21a9ad746790edb37feace7c435adcb1a8c0b9a`. [GitHub Actions](https://github.com/FionaAleksic/Cardinal-OS/actions/runs/48568547459) · [Prärelease](https://github.com/FionaAleksic/Cardinal-OS/releases/tag/bastion-f200-v0.1.29-dev)

| Nachweis | Ergebnis |
| --- | --- |
| Automatisierte Tests | 202 bestanden |
| Isolierte Linux-Pakettests | Zonen-Expansion und realer nftables-Pakettest, IPv4-Objektregeln mit TCP-Allow und TCP-Deny, DNS UDP/TCP, NAT und dynamischer DHCP-Uplink bestanden |
| Releasepipeline | Checks, ISO und Prerelease erfolgreich; signiertes CUP wurde zusammengesetzt und verifiziert, ISO/CUP und Prüfsummen veröffentlicht |
| Neuinstallation im Hyper-V-Labor mit exakt diesem ISO | Nicht verifiziert |
| Update von .28 auf .29, Neustart und Rückkehr auf .28 | Nicht verifiziert |
| Ventoy, physische Geräte und Produktionsbetrieb | Nicht aus diesem Lauf ableitbar |

Die Angabe „CI ausstehend“ im historischen Statusblock war vor Veröffentlichung richtig und wird für diesen Release durch den verlinkten Lauf ersetzt.

## Nächster Praxistest

Der vorhandene laufende Gast auf NL0442 hängt an hostverbundenen internen Switches. Sein eingebundenes früheres DVD-Image ist kein Beleg für die installierte Version. Für folgende Laufzeittests wird stattdessen eine getrennte, entbehrliche Test-VM mit privaten virtuellen Netzen benötigt. Bestehende VMs und Netze bleiben unverändert.

1. Kandidat und Prüfsumme festhalten. UEFI-Installation auf leerer Testplatte; Neustart ohne ISO, Management auf der isolierten vorgesehenen Schnittstelle.
2. Ausgangszustand mit frischen TCP-Verbindungen erfassen. Regel erzeugen, ändern, deaktivieren, klonen und umordnen; API-/UI-Daten, gespeicherten Zustand und tatsächliche Paketergebnisse separat prüfen.
3. Invaliden Entwurf und fehlgeschlagene Anwendung prüfen. Vorherigen Zustand bzw. deaktivierte Weiterleitung nachweisen; Management darf durch Transitregeln nicht geöffnet werden.
4. Neustart und persistente Regeln, dann Update-/Rollback im Wegwerf-Gast. Vor Rückkehr Altkonfigurationskompatibilität und Wiederzugriff nachweisen. Nur signierte, für die Quellversion vorgesehene CUPs verwenden.
5. Pro Lauf Version, Commit, ISO-Hash, Topologie, Soll/Ist, Logbelege und Einschränkungen erfassen. Keine Tests an produktiven Routern oder Netzen. Allgemeiner [Testplan](07-TESTPLAN.md).


## v0.1.30-dev: Abnahmebelege nach Kandidat

Die historische FEATURE-MATRIX ist keine Freigabecheckliste und keine
Fortschrittsquote. LAG (N07) und HA (W09) bleiben Teil der Roadmap.
R05 ist keine Anforderung an eine Webshell.

| Gate | Quellstand und Artefakt | Beobachtung | Noch offen |
| --- | --- | --- | --- |
| F01-F03, Offline-Installation | 965082dd65bab5b03efe6803c20814cacca535c3; ISO-SHA256 2598D951D00A7F65EB55F6487769CB4CA1826ED501B0BC6FFB34FF7188B07056 | NL0442 Gen2, zwei private Switches: offline installiert; zwei NICs im Assistenten sichtbar; ohne ISO von VHDX gestartet und lokal angemeldet | Ventoy, physische NICs und BIOS separat testen. |
| F01-F03, F18, I01, Revision 2 | 912c8a3e193580ea1708ab3ca0a36529ef4a1dcb; ISO-SHA256 5EF8E8AA42B794356A1472A9501C29B7664F3BCF6616D00C3808D9A46C337BE1; [GitHub Actions](https://github.com/FionaAleksic/Cardinal-OS/actions/runs/48579764894) | Build, Prüfsummen auf FIONA und NL0442 und automatisierte Regeltests bestanden; NL0442 Gen2 R02: offline installiert, von VHDX ohne ISO gestartet, lokales Admin-Login und HTTPS-Loginseite auf temporärer privater LAN-IP erfolgreich abgerufen. | Web-Login, Zertifikatsprüfung, Regelwirkung und Persistenz nach Neustart separat nachweisen. |
| R01/R02, Update und Rollback | 912c8a3; isolierte Tests mit Vorgänger und simuliertem Dataplane-Backend | Aktive Regeln von deaktivierten Entwürfen getrennt; Kompatibilitätstests grün. Revision 2 ist ISO-only. | Signierter CUP-Rundlauf am echten System. A/B-Recovery bleibt separat. |
| F28, Session Monitor | e638b1840cef93fbc5c7a6cdb905377fc47cb8d1; [GitHub Actions](https://github.com/FionaAleksic/Cardinal-OS/actions/runs/48579871102) | Code und 216 lokale Tests bestanden; nicht Bestandteil der Revision-2-ISO. | Reale Conntrack-Daten, authentifizierte UI und ISO-Integration nachweisen. |


### Revision 2: HTTPS und Persistenz am real installierten System

- Zugriff im isolierten R02-Lab auf die automatisch gebundene Management-Adresse nach temporärer IP-Zuweisung. Bei HTTPS wurden sowohl der vertrauenswürdige lokale Zertifikatanker als auch der Zertifikatname cardinal geprüft. Das ist kein Test einer öffentlich vertrauenswürdigen CA oder der IP-SAN.
- Ohne Login Weiterleitung; Admin-Login, authentifizierte Status-API und Logout mit anschließender erneuter Zugriffssperre bestätigt.
- Ein Test-Adressobjekt via tatsächlichem HTTPS-Formular gespeichert. Der alte Redirect lieferte HTTP 404; das Objekt war auf der kanonischen Seite sichtbar. Nach Neustart mit anderer Linux-Boot-ID war es weiterhin vorhanden. Das Testobjekt wurde anschließend entfernt. Die Management-IP war eine separate temporäre Laboreinrichtung und wurde nach dem Neustart erneut gesetzt.
- [Redirect-Fix 4d38614](https://github.com/FionaAleksic/Cardinal-OS/commit/4d3861420fffe4e17597e2b3d7669072e55e30c9) prüft nun den tatsächlichen Zielpfad und den HTTPS-GET im Regressionstest. [Revision 3](https://github.com/FionaAleksic/Cardinal-OS/actions/runs/48739534724) ist ein neuer Build und übernimmt keine installierte Abnahme ohne erneuten Test.
- Keine Aussagen über einen externen Browser-Test, Weiterleitung nach Firewall-Regeländerung, Ventoy, Hardware oder signiertes CUP/Rollback.


### Revision 3: Installer, Management-Adresse und Adressobjekt-Redirect

- [Build 48739534724](https://github.com/FionaAleksic/Cardinal-OS/actions/runs/48739534724), Quellstand 4d3861420fffe4e17597e2b3d7669072e55e30c9, ISO-SHA256 36CC549BFC5CA5C0780595175DB30AF9098F35D2CC4F48897F7DB5D57941AE96.
- NL0442 Gen2 R03: Offline-Installation auf neuer VHDX, anschließender Start mit leerem DVD-Laufwerk. Die statisch im Installer konfigurierte private Management-Adresse war beim ersten Festplattenstart ohne manuelles Nachsetzen aktiv, keine Default-Route.
- Authentifizierter HTTPS-Lauf mit lokalem Zertifikatanker und DNS-Namen: Speichern und Löschen eines Test-Adressobjekts führten beide per HTTP 303 auf die kanonische Seite; diese antwortete jeweils HTTP 200. Der neue Eintrag war sichtbar und nach Löschen nicht mehr vorhanden. HTTPS-Logout bestätigt.
- Dieser Lauf bestätigt die Weiterleitung und statische Erststart-Konfiguration; separate Datenpfad-/Paketprüfung, signierter CUP und Rollback sowie Hardware/Ventoy für den Zielkandidaten sind offen.

### Revision 3: Weiterleitung im installierten Debian-Kernel

- R03, exakt installierter Build 4d38614; zwei private Hyper-V-Switches ohne weitere Teilnehmer. Ein neuer Netzwerk-Namespace startete mit nur Loopback. Zwei isolierte Client-Namespaces waren per veth mit dem Router-Namespace verbunden; die Management-NIC blieb unberuehrt.
- Das Referenzskript tests/verify_firewall.py aus 4d38614 lief gegen die installierten Python-Module. Nur die Importpfade wurden angepasst: /usr/local/lib/cardinal und die atomare Dateifunktion aus /usr/local/bin/cardinal-interface. Der erste Lauf fand das Quellbaum-Modul nicht; nach dieser Anpassung lief der vollstaendige Test, ohne die Installation zu aendern.
- Bestanden: Standard- und Rueckrichtungssperre, Regelreihenfolge, deaktivierte und erneut aktivierte Regeln, Zeitbegrenzung des Forwarding-Gates, Zonenexpansion, TCP durch Objektregeln (erlaubter und gesperrter Port), SNAT/DNAT/Masquerade und dynamischer Uplink mit synthetischem Lease-Wechsel und Bereinigung. Reale Pakete auf dem Gast-Kernel, aber keine separaten Hyper-V-Netzteilnehmer und kein physischer DHCP-Uplink.
- Offen bleiben der End-to-End-Test mit getrennten Hyper-V-Teilnehmern und WebUI-konfigurierten Regeln, Regelpersistenz nach Neustart fuer diesen Stand sowie signierter CUP-Update/Rollback, Ventoy und physische Hardware. Keine Release-Freigabe.

### Revision 3: Hyper-V-Datenpfad und Regelpersistenz

- Exakter installierter Build 4d38614; drei verifizierte private Switches. Dedizierter Management-Port, separater LAN- und WAN-Datenport. Ein festplattenloser Live-Gast stellte ueber zwei Hyper-V-NICs zwei getrennte Netzwerk-Namespaces bereit; keine Default-Route, keine Bruecke und kein Anschluss an ein fremdes Netz.
- Zwei statische Datenports ueber authentifizierte HTTPS-WebUI-Formulare als Trial eingerichtet und bestaetigt. Eine IPv4-ICMP-Regel fuer die beiden konkreten Test-IP-Adressen ueber das Policy-Formular gespeichert und die Weiterleitung ueber das WebUI aktiviert. TLS-Zertifikat lokal ueberprueft, Management blieb separat; Formulare per HTTP-Testclient, kein Browser-Rendering-Test.
- Beide direkte Daten-Gateways waren erreichbar. Bei deaktivierter Weiterleitung passierten in beiden Richtungen keine Pakete. Nach Aktivierung war LAN nach WAN erfolgreich; eigenstaendige WAN-nach-LAN-Anfragen blieben blockiert. Der zum Regel-ID gehoerende Zaehler stieg.
- Nach normalem Neustart mit neuer Linux-Boot-ID kamen beide Schnittstellen und die aktive Policy ohne erneute Konfiguration zurueck. Dieselbe Regel-ID verarbeitete neue Pakete; LAN nach WAN war wieder moeglich, eigenstaendige Rueckrichtung weiter gesperrt.
- Der Test bestaetigt statisches IPv4-Routing und Regelpersistenz ueber separate virtuelle NICs. Kein Nachweis fuer physische Ports, Ventoy, dynamische Internet-Anbindung oder signierte CUP-Updates beziehungsweise Rollback.

### Signiertes CUP 0.1.29-dev -> 0.1.30-dev -> 0.1.29-dev

- Exakte veroeffentlichte v0.1.29-dev, ISO-SHA256 379d4d9c87bdc1522a26338f8370a258744f67c51046bab4df4a0c835ac59a37, auf eigener Hyper-V-VM installiert und von VHDX ohne Installations-ISO gebootet. Statische Management-IP ohne Default-Route. Signierter System-CUP aus 01b327ad898c3e49d88fab4e119ef11f05106545, SHA256 f3439d42043757b3fface2f7789f6a2a4cd83cca4d7df8d85cea0a9b80362dfa, vor Transfer und Nutzung geprueft.
- Echtes Firmware-Management per authentifiziertem HTTPS-Testclient (lokal gepinntes Serverzertifikat und DNS-Name, erwarteter Host/Origin). Zwei Datenports und eine ICMP-Regel ueber die Oberflaeche konfiguriert. Gegenstelle war ein separater festplattenloser Live-Gast mit zwei getrennten Endpunkten, nur private Switches. Vorher kein Transit; nach Aktivierung LAN -> WAN erlaubt, in Gegenrichtung neue Anfragen gesperrt.
- Upload and Install meldete installed, 0.1.30-dev sichtbar. Nach erneuter Anmeldung blieb das Test-Adressobjekt sichtbar und dieselbe Regel transportierte neue Testpakete. In 0.1.30-dev erzeugte Regelkopie war deaktiviert und hatte keinen aktiven Zaehler.
- Rollback ueber Firmware-Management meldete rolled-back. Auf 0.1.29-dev blieb nur die urspruengliche Regel sichtbar und aktiv, das Adressobjekt blieb vorhanden. Nach einem Neustart mit neuer Linux-Boot-ID waren Anmeldung, Objekt, Rolle/Wirkung der Regel und Rueckrichtungssperre erneut bestaetigt.
- Keine Aussagen ueber Wiederherstellung des Entwurfs bei erneutem Upgrade, erzwungenen Stromausfall, A/B-Recovery, Ventoy, physischen Uplink oder Freigabe zur Veroeffentlichung. Der Lauf testete lokale UI-Formulare per HTTPS, kein Browser-Rendering.
