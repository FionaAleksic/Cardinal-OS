# Bekannte Grenzen der Entwicklungsfassung

Stand: v0.1.29-dev. Dies ist ein Prärelease für isolierte Tests.

| Bereich | Konkrete Grenze |
| --- | --- |
| Security Policy | IPv4-Transit; kein allgemeiner INPUT-/OUTPUT-Regelsatz, keine IPv6-Policy. Verbindungen im Conntrack können unter Umständen trotz Regeländerung fortbestehen. Daher Test mit neuen Verbindungen von etablierten Sessions trennen. |
| Zonen und Objekte | Expansion in feste Regeln; Änderungen an der Zugehörigkeit aktualisieren bereits erzeugte Regeln nicht automatisch. Dynamischer Uplink ist ein separater Pfad. |
| NAT | Begrenztes IPv4-SNAT/DNAT. Hairpin, freier Adresspool und Lastverteilung sind kein Teil des bisherigen Nachweises. |
| Update und Rollback | CUP ist versionsgebunden. Vor .29-zu-.28-Rollback objektgenerierte Regeln entfernen und Weiterleitung deaktivieren; siehe [40-POLICY-OBJECTS.md](40-POLICY-OBJECTS.md). A/B-Systemupdate bleibt ein eigenständiges Vorhaben. |
| Zyxel-Migration | Teilparser und Entwurf; kein Nachweis vollständiger Konfigurationsübernahme oder Kompatibilität proprietärer Dienste. |
| Releaseevidenz | Bestandene CI weist weder aktuelle Installation auf Hardware noch komplette Hyper-V- oder Rollback-Abnahme nach; siehe [TEST-REPORT.md](TEST-REPORT.md). |
