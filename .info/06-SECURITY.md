# Sicherheitsarchitektur

## Bedrohungsmodell
Router ist exponierte Infrastruktur. Risiken: WAN-Angriffe, kompromittierte LAN-Clients, Admin-Konto-Diebstahl, Fehlkonfiguration, Paket-/Update-Manipulation, Dienstabsturz, Stromausfall und physischer Zugriff.

## Grundprinzipien
- Default-Deny auf WAN, Forwarding nur nach expliziten Regeln; established/related kontrolliert zulassen.
- IPv4 und IPv6 gleichermaßen berücksichtigen. Keine ungewollte IPv6-Umgehung.
- Management nur an freigegebene Interfaces/Quellen binden; SSH standardmäßig aus.
- HTTPS, sichere Cookies, CSRF-Schutz, Eingabevalidierung, Rate Limits und keine Klartextpasswörter.
- Passwort-Hash mit Argon2id oder vergleichbar; initiales Adminpasswort individuell.
- Unprivilegierter API-/UI-Dienst, kleiner privilegierter Apply-Dienst, eng definierte Schnittstelle.
- Keine Shell-Injection: strukturierte Konfiguration, feste Argumente, keine freie Kommandoschnittstelle.
- systemd-Hardening, minimale Pakete, zeitnahe Sicherheitsupdates.
- Geheimnisse mit restriktiven Dateirechten; keine Secrets in Git oder Logs.
- Audit von Login, Regeländerungen, Apply, Rollback und Updates; Logs rotieren.
- Signierte Paketquellen; Release-Signaturen und Update-Rollback vor produktiver Freigabe.

## Konfigurationssicherheit
Änderungen validieren; nftables dry-run und atomare Regelübernahme. Vor Netzwerk-/Dienständerungen Snapshot; Commit-Confirm mit beispielsweise 120 Sekunden als vorläufiger Default. Bei fehlender Bestätigung oder Healthcheck-Fehler vorherige Konfiguration wiederherstellen. Nach Neustart unbestätigte Änderungen verwerfen. Lokale Recovery bleibt erreichbar.

## Verfügbarkeit
Dienstausfälle dürfen keine offene Firewall erzeugen. Firewall vor Aktivierung des Forwardings laden. Fehler beim Booten eindeutig anzeigen. Backups verschlüsseln, wenn sie Secrets enthalten; Restore testen.

## Release-Gates
Abhängigkeiten und Lizenzen prüfen, Schwachstellenscan, negative API-Tests, Firewall- und Rollback-Tests. Kritische Befunde blockieren Release. IDS/IPS und SSO erfordern zusätzliche Datenschutz-, Identitäts- und Performanceprüfungen. Nicht getestete Funktionen als experimentell kennzeichnen.
