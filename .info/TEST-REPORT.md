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
