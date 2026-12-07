# Entscheidungen und offene Fragen

## Bestätigt durch Fiona
- Projektname: CARDINAL OS.
- Funktionsziel: Router/Firewall ähnlich Zyxel USG FLEX 200 auf kleinem Standard-PC.
- Installierbare ISO, beispielsweise per Ventoy, anschließend selbstständig lauffähig.
- Arbeitsverzeichnis auf FIONA: A:\CARDINAL-OS.
- Zentrale Markdown-Dokumentation: A:\CARDINAL-OS\.info.

## Architekturvorschläge aus bisheriger Planung
- Debian 13 / Linux amd64 statt neuem Kernel.
- Rust / Axum, React / TypeScript, SQLite, nftables, Kea und Open-Source-Netzwerkdienste.
- ISO schon ab v0.1.0; gestufte Roadmap.
- UI/Logo/Farben, Modulnamen, Standard-LAN-IP und DHCP-Pool sind Entwürfe.
- Linux-Build-VM und isolierte Test-VMs; genauer Hypervisor noch zu bestimmen.
- Installer-Technik nach Prototyp auswählen.

## Offen / vor Umsetzung prüfen
- Hardware und verfügbare Virtualisierung auf FIONA.
- Konkrete Versionspins, Lizenzmodell, Drittanbieter-Lizenzen und Paketquellen.
- Installer/Partitionierung, Secure Boot, Ventoy/iVentoy und Hardware-Treiber.
- Zielhardware, Mindestanforderungen und gewünschter Durchsatz.
- AD-SSO-Design, Update-Signaturen, Backup-Schlüssel, HA-Failover.
- Namens-/Markenverfügbarkeit, öffentliche Veröffentlichung und Website.
- Git-Repository (lokal/remote), CI/CD, Release-Signaturschlüssel.
- Produktive Nutzung erst nach Tests und expliziter Freigabe.

Keine dieser offenen Fragen blockiert die Erstellung der Planung. Implementierungsentscheidungen bei Bedarf mit Begründung hier ergänzen.

## Git-Integration – 2026-12-07
- Vorhandenes privates Repository FionaAleksic/Cardinals-OS wird verwendet; Schreibweise des Repository-Namens bleibt unverändert, Produktname bleibt CARDINAL OS.
- Lokaler Arbeitsordner mit origin/main verbunden; bestehender Initial-Commit erhalten.
- Git-Workflow und Ausschlussregeln für Build-Artefakte/Secrets dokumentiert.


## Foundation-Prototyp - 2026-12-07
- Debian live-build mit live-installer statt eigenem Partitionierer als erster Ansatz.
- Vorlaeufiger Python-Renderer zur plattformunabhaengigen Validierung; Rust/Axum bleibt Produktionsziel.
- GitHub Actions als zusaetzliche isolierte Build-Option; Linux-VM bleibt fuer Integrationstests vorgesehen.
- Keine automatische Aktivierung von Forwarding/DHCP oder Schreibzugriffe auf Host-Netzwerk.
