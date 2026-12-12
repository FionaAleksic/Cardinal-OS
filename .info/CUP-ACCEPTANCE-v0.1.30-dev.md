# BASTION F 200: CUP v0.1.30-dev Labor-Abnahme

Dieses Dokument ist ein Pruefplan, kein bestandener Update-Test.

- Quelle: veroeffentlichte v0.1.29-dev (Tag bastion-f200-v0.1.29-dev, a21a9ad746790edb37feace7c435adcb1a8c0b9a); ISO, Groesse 1543503872 Bytes, SHA-256 379d4d9c87bdc1522a26338f8370a258744f67c51046bab4df4a0c835ac59a37.
- Ziel: kanonischer System-CUP fuer 0.1.29-dev -> 0.1.30-dev. Erwarteter Manifest-SHA-256: 6e399f84ab01f4db99a1182414f808edbadf51d7fd7cdf67b21e5f784df11ce2. Vor dem Test lokale Freigabesignatur mit dem vorhandenen oeffentlichen Schluessel pruefen. Kein privater Schluessel im Labor.
- Nur Wegwerf-Hyper-V-Labor: Management, LAN und WAN auf getrennten privaten Switches. Kein produktives Netz, keine Nutzung eines vorhandenen Gasts. Erfolg und Abbruchpfad vor Start definieren.

| Phase | Aktion und Bestehenskriterium |
|---|---|
| Ausgangszustand | ISO offline installieren, ISO auswerfen, Platte booten. App-Version 0.1.29-dev, gesunde Management-Webseite, keine laufende Schnittstellenprobe. Zwei Test-Datenschnittstellen und eine alte Transitregel ueber die Oberflaeche konfigurieren. Testdaten: Adressobjekt, Regel-ID/Reihenfolge, Netzkonfiguration und Paketwirkung festhalten; Anmeldedaten nicht protokollieren. |
| Update | Im echten Firmware-Management die Funktion Upload and Install verwenden. Lokaler Upload prueft und installiert in einem Vorgang; nur die Online-Suche hat einen separaten Install-Schritt. Auf persistente App-Version 0.1.30-dev und frischen Dienststatus warten, erneut anmelden und alte Regeln, Interface-Rollen, Adresse sowie erlaubte/gesperrte Paketwirkung pruefen. |
| Rueckwaertskompatibilitaet | In v0.1.30-dev eine deaktivierte Kopie einer vorhandenen Testregel anlegen. Sie bleibt bis zum Rollback deaktiviert und darf keine Pakete freigeben. Vorgang protokollieren. |
| Rollback | Ueber Firmware-Management zurueckrollen. 0.1.29-dev, Anmeldbarkeit, alte aktive Regel, Objekt und Netzkonfiguration erneut pruefen. Die deaktivierte Kopie darf im alten Runtime-Regelsatz weder erscheinen noch aktiv werden. Zulassung/Sperre mit neuen Verbindungen und nach einem Neustart kontrollieren. Deaktivierten Entwurf bei erneutem Update nur dann als wiederhergestellt protokollieren, wenn das tatsaechlich separat getestet wurde. |
| Fehler und Abschluss | Abbruch bei unerwarteter Schnittstelle, fehlender Signatur, ungesundem Status, Datenverlust oder Verkehr ausserhalb des Testnetzes. Version, Dienststatus und genaue Pruefschritte dokumentieren; Hardware/Ventoy getrennt testen. Nur eigene VM, exklusive Datentraeger, Pruefmedien und Switches nach der Abnahme entfernen. |

Vor der stabilen Veroeffentlichung sind die weiteren Roadmap-, Hardware- und Freigabe-Gates weiterhin offen.
