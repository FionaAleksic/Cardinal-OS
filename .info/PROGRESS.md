# CARDINAL OS – BASTION F 200: Fortschritt

Stand: 10.12.2026. Grundlage: veröffentlichte Entwicklungsversion **v0.1.29-dev**. Für den verifizierten Testumfang siehe [TEST-REPORT.md](TEST-REPORT.md). Für historische Änderungen siehe [CHANGELOG.md](CHANGELOG.md) und [STATUS.md](STATUS.md).

## Aktuelles Arbeitspaket

- v0.1.30-dev: Regellebenszyklus der statischen IPv4-Transit-Firewall. Änderung, Klonen und Aktivierung sind getrennte Operationen. Die bestehenden Fail-closed-Grenzen, Verwaltungszugriff und die Freigabe zur Weiterleitung bleiben erhalten.
- Deployment und Signierung erst, wenn der konkrete Kandidat gebaut und geprüft ist. Eine Git-Änderung oder eine grüne Prüfstufe allein ist kein freigegebenes ISO/CUP.
- Gesamtfortschritt erst nach Bewertung der [Feature-Matrix](FEATURE-MATRIX.md) beziffern. Ein DEV-Versionszähler ist kein Prozentsatz.

## Zugehörige Dokumente

- [02-ARCHITEKTUR.md](02-ARCHITEKTUR.md), [25-CONFIG-ENGINE.md](25-CONFIG-ENGINE.md): Architekturentwurf und aktuelles Konfigurationsmodell getrennt lesen.
- [06-SECURITY.md](06-SECURITY.md), [32-FIREWALL.md](32-FIREWALL.md), [39-NETWORK-ZONES.md](39-NETWORK-ZONES.md), [40-POLICY-OBJECTS.md](40-POLICY-OBJECTS.md): Sicherheitsmodell und bisherige Implementierung.
- [BACKLOG.md](BACKLOG.md), [FEATURE-MATRIX.md](FEATURE-MATRIX.md): aktueller Arbeitsvorrat und Referenzabdeckung; der frühe Entwurf [03-ROADMAP.md](03-ROADMAP.md) bleibt historischer Stand.

- Die erste .30-Teilfunktion ist im Feature-Branch umgesetzt. Basisnachweis: 206 lokale Tests sowie erfolgreiche [Foundation Checks](https://github.com/FionaAleksic/Cardinal-OS/actions/runs/48573520367) und [isolierte Debian-Pakettests](https://github.com/FionaAleksic/Cardinal-OS/actions/runs/48573520666) für d5820ca. Details: [41-ADVANCED-SECURITY-POLICY.md](41-ADVANCED-SECURITY-POLICY.md).
- Offen: Kandidaten-ISO, Hyper-V-Installation und Neustart; CUP-Rückrollweg für Konfigurationen mit deaktivierten Regelentwürfen. Noch keine Signieranforderung.
