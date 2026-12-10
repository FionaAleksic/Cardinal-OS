# v0.1.30-dev – Advanced Security Policy: Regellebenszyklus

Entwicklungskandidat, keine Releasefreigabe. Bisherige Produktversion: v0.1.29-dev.

## Bedienung

Unter Configuration / Security Policy / Policy Control lassen sich bestehende statische IPv4-Transitregeln ändern, klonen, aktivieren, deaktivieren und weiterhin verschieben/löschen. Beim Ändern bleiben Regel-ID und Position erhalten. Ein Klon liegt unter dem Original, hat eine eigene ID und ist zunächst deaktiviert. Bei aus Objekten erzeugten Regeln bleiben die Referenzen erhalten; Selektoränderungen erfordern eine neue Expansion.

## Laufzeit und Grenzen

- Deaktivierte Regeln werden nicht in die aktiven nftables-Regeln übernommen. Sie zählen nicht als erlaubende NAT-Abhängigkeit, nicht für die Laufzeit-Schnittstellenprüfung und nicht als Grundlage für eine etablierte Schnittstellenpaar-Freigabe.
- Das Bearbeiten einer rein inaktiven Regel soll den aktiven Regelsatz und dessen Zähler nicht neu laden. Die Gesamtregelgrenze schließt inaktive Entwürfe ein.
- Bei aktiver Weiterleitung muss mindestens eine wirksame Allow-Regel vorhanden bleiben und NAT muss weiterhin abgedeckt sein. Eine gespeicherte Regel ist keine globale Aktivierung. Bereits bestehende Conntrack-Sessions können unter Umständen fortbestehen. Hinzu kommen weiterhin keine INPUT/OUTPUT-Regeln, IPv6-Policy, FQDN- oder Zeitplanobjekte oder automatische dynamische Zonenregeln.
- Alle neuen Aktionen nutzen die bestehende Authentifizierungs-, CSRF- und Validierungskette. Isoliert testen; kein Einsatz auf produktiven Netzen.

## Abwärtskompatibilität und Nachweis

Ohne inaktive Regeln bleibt das bisherige Zeilenformat erhalten. Ein expliziter Eintrag für eine deaktivierte Regel ist in .29 unbekannt. Die alte Firewall wurde mit solch einem Zustand getestet und ließ Forwarding aus; sie aktivierte den Klon nicht. Die CUP-Gesundheitsprüfung allein kann den Ausfall der Firewall dabei nicht zuverlässig erkennen. Vor einem für .30 angebotenen CUP sind deshalb Konfigurationssicherung, kompatibler Wiederherstellungsweg und echter Upgrade-/Downgrade-Test im getrennten Gast Pflicht. Niemals einfach das Deaktivierungsmerkmal entfernen: Damit kann der Entwurf aktiv werden.

206 lokale Python-Tests bestanden. Der [isolierte GitHub-Linux-Lauf](https://github.com/FionaAleksic/Cardinal-OS/actions/runs/48573520666) für d5820ca ist bestanden. Er prüft zusätzlich neue Verbindungen mit deaktivierter Allow-/Deny-Regel und Wiederaktivierung in einer separaten Netzwerk-Namespace. Hyper-V-Persistenz, Installation und Rollback sind separat nachzuweisen. Siehe [TEST-REPORT.md](TEST-REPORT.md).
