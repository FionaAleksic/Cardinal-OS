# CARDINAL OS – Projektinformationen

**Stand:** 2026-12-07 | **Phase:** Planung | **Zielversion:** v0.1.0 – Foundation

CARDINAL OS ist eine eigenständige, lokal administrierbare Router- und Network-Security-Distribution für x86-64-PCs. Der Zyxel USG FLEX 200 ist die funktionale Referenz, nicht die Codebasis. Die Inspiration für den Projektnamen stammt aus Sword Art Online.

## Verbindliches Produktziel
Eine bootfähige ISO, die beispielsweise über Ventoy gestartet und auf eine lokale Festplatte installiert werden kann. Nach dem Neustart startet der Router selbstständig; eine vorausgehende Debian-Installation, Cloud-Anbindung oder Benutzeranmeldung am PC ist nicht erforderlich.

## Dokumentenindex
| Datei | Inhalt |
|---|---|
| 01-PROJEKT.md | Vision, Anforderungen, Abgrenzung |
| 02-ARCHITEKTUR.md | Technische Architektur, Komponenten und Repository |
| 03-ROADMAP.md | Entwicklungsphasen v0.1.0 bis v1.0.0 |
| 04-FOUNDATION.md | Konkreter Entwicklungsplan v0.1.0 |
| 05-ISO-INSTALLATION.md | Build, Boot, Installer, Recovery |
| 06-SECURITY.md | Sicherheitsarchitektur und Qualitätsanforderungen |
| 07-TESTPLAN.md | Testmatrix, Lab und Freigabekriterien |
| 08-DESIGN.md | Produktidentität, WebUI und Konsole |
| 09-ENTSCHEIDUNGEN.md | Entscheidungen und offene Fragen |
| CHANGELOG.md | Änderungen an Projekt und Dokumentation |
| STATUS.md | Aktueller Stand und nächste Arbeitsschritte |

## Arbeitsregeln
- Alle Planungs-, Status- und Dokumentationsdateien im Ordner .info pflegen.
- Status erst nach nachvollziehbarer Implementierung bzw. Prüfung auf erledigt setzen.
- Nach jedem Entwicklungspaket STATUS.md, CHANGELOG.md und gegebenenfalls betroffene Dokumente aktualisieren.
- Keine produktiven Netzwerke ohne gesonderte Freigabe verändern.
- Keine Zugangsdaten, privaten Schlüssel, produktiven Konfigurationen oder Tokens in Git ablegen.
- Jede freigegebene Version ab v0.1.0 soll eine installierbare ISO bereitstellen.
- Dokumentierte Architekturvorschläge sind keine bereits implementierten Funktionen.

## Git-Workflow
- Privates Repository: https://github.com/FionaAleksic/Cardinals-OS
- Lokaler Arbeitsordner: A:\CARDINAL-OS; origin/main als Upstream.
- Vor Arbeitsbeginn Status und Remote-Änderungen prüfen; bei sauberem Arbeitsbaum Fast-forward-Pull verwenden.
- Umfangreiche Änderungen auf feature/*-Branches entwickeln, testen und ohne Force-Push integrieren.
- Quellcode, Build-Rezepte, Tests und .info versionieren; ISO/VM-Dateien, Secrets und Build-Caches ausschließen.
- Nach jedem abgeschlossenen Paket relevante Dateien gezielt stagen, Diff prüfen, aussagekräftig committen und pushen. Release-Tags erst nach bestandenem Release-Gate setzen; ISO und Prüfsummen als Release-Artefakte verwalten (bei Größenlimits geeigneten Artefaktspeicher nutzen).
- Keine ungeprüften Branches oder fremden Änderungen überschreiben; Konflikte nachvollziehbar lösen.


## Foundation-Implementierung
Siehe [10-BUILD-DEV.md](10-BUILD-DEV.md) fuer Build-Rezept, Testkommandos und Einschraenkungen. Aktueller Stand: v0.1.0-dev.

## Current branch strategy
See [19-BRANCH-STRATEGY.md](19-BRANCH-STRATEGY.md). Canonical repository: https://github.com/FionaAleksic/Cardinal-OS. Current common baseline v0.1.8-dev. This section supersedes earlier historical branch and repository instructions.

## Aktueller Arbeitseinstieg

- [Entwicklungsroadmap](03-ROADMAP.md), [Feature-Matrix](FEATURE-MATRIX.md) und [priorisierter Backlog](BACKLOG.md).
- [Fortschritt](PROGRESS.md), [Testnachweise](TEST-REPORT.md), [bekannte Einschränkungen](KNOWN-ISSUES.md).
- [Architektur](02-ARCHITEKTUR.md), [Sicherheitsanforderungen](06-SECURITY.md) und [Entscheidungen](09-ENTSCHEIDUNGEN.md) bleiben in den bestehenden Kapiteln.
- [Statusverlauf](STATUS.md) und [Changelog](CHANGELOG.md) dokumentieren auch frühere, überholte Stände.
