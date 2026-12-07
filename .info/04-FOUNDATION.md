# v0.1.0 – Foundation: Arbeitspakete

## P01 – Entwicklungsumgebung
- [ ] FIONA: verfügbare Virtualisierung, CPU, RAM, Speicher, WSL/Hyper-V prüfen.
- [ ] Isolierte Debian-13-amd64-Build-VM und Test-VMs einrichten.
- [ ] Git-Repository, .gitignore, Build-Toolchain, Rust- und Node-Versionen festlegen.
- [ ] Build-Abhängigkeiten dokumentieren und versionieren.

## P02 – Bootfähiges Basissystem
- [ ] Debian live-build konfigurieren; Pakete und eigene Assets integrieren.
- [ ] ISO für UEFI und Legacy erzeugen.
- [ ] Boot-Menü: Install, Live/Test, Recovery, Diagnostics (soweit implementiert).
- [ ] Installer auf Testdisk prüfen; keine automatische Auswahl fremder Datenträger.
- [ ] Installationsmedium entfernen; System startet von Festplatte.

## P03 – Netzwerkkern
- [ ] Schnittstellen anhand MAC/PCI/Name anzeigen, WAN/LAN bewusst zuweisen.
- [ ] WAN per DHCP oder statisch; LAN standardmäßig 192.168.1.1/24 (änderbar).
- [ ] IPv4-Forwarding, Default Route, DNS-Auflösung.
- [ ] Adressüberschneidungen WAN/LAN erkennen.
- [ ] IPv6 bis zur vollständigen Umsetzung kontrolliert deaktivieren oder restriktiv filtern.
- [ ] Kea DHCP nur am LAN; Bereich vorläufig 192.168.1.100–199.

## P04 – Firewall und sichere Konfiguration
- [ ] Stateful nftables-Regeln, Default-Deny eingehend/Forward, LAN->WAN erlaubt.
- [ ] Masquerade IPv4; keine unaufgeforderten WAN->LAN-Verbindungen.
- [ ] Management nur im vorgesehenen LAN, kein WAN-WebUI/SSH.
- [ ] Validierung, persistente Sollkonfiguration, Restore letzter funktionierender Konfiguration.
- [ ] Commit-Confirm mit Timeout; Notfallzugang über lokale Konsole.

## P05 – Core und WebUI
- [ ] Rust-Service, API, Datenmodell, Unix-Socket zum Apply-Dienst.
- [ ] Login mit initialem Adminpasswort, Passwort-Hash und sichere Sitzungen.
- [ ] Dashboard, Interface-Status, DHCP-Leases, Netzwerk-/Firewall-Grundeinstellungen.
- [ ] HTTPS mit initial lokal erzeugtem Zertifikat; Zertifikatstausch.
- [ ] Apply/Confirm/Rollback, sinnvolle Fehlermeldungen, Audit-Log.

## P06 – Konsole und Betriebsfähigkeit
- [ ] Lokale Managementkonsole mit Status, Interface-Zuordnung, IP-Änderung.
- [ ] Authentifizierte Recovery, Passwort-Reset, Neustart/Shutdown.
- [ ] systemd-Units, Dienstabhängigkeiten, automatischer Start ohne Benutzerlogin.
- [ ] Backup/Restore der Basiskonfiguration, Healthchecks.

## P07 – Integration und Release
- [ ] End-to-End: ISO -> Installer -> Reboot -> Client-DHCP -> Internet -> WebUI.
- [ ] Hyper-V, Proxmox/KVM, Ventoy auf Testhardware; UEFI/Legacy.
- [ ] Negativtests, Stromausfall-/Neustarttests, Rollback, Disk-Auswahl.
- [ ] ISO, SHA256, Paketmanifest, Release Notes und Testbericht.
- [ ] Bekannte Einschränkungen und nicht getestete Plattformen kennzeichnen.

## Definition of Done
Alle für den Foundation-Scope erforderlichen Tests bestanden; Abweichungen explizit dokumentiert. Release-Datei: CARDINAL-OS-v0.1.0-amd64.iso. Bis dahin kein Ersatz für die produktive Firewall.
