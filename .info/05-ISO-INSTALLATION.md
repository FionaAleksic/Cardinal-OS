# ISO, Build und Installation

## Artefakte pro Release
- releases/CARDINAL-OS-vX.Y.Z-amd64.iso
- SHA256SUMS; später signierte Prüfsummen mit getrennt verwaltetem Release-Key
- Paket-/Versionsmanifest, Build-Logs, Release Notes, Testbericht
- Build aus versionierten Quellen; Paketversionen/Snapshot festlegen, reproduzierbare Builds anstreben.

## Build-Entwurf
Debian 13 amd64 als Basis; Debian live-build für Hybrid-ISO. Installer zunächst Debian-Installer-Integration oder geeigneter eigener Wrapper; Auswahl in P02 anhand praktischer Tests. Kein selbstgeschriebener Kernel oder Partitionierer erforderlich.
Build nativ in einer isolierten Linux-VM; Windows FIONA ist Entwicklungs-/Host-System. Keine unbeabsichtigte Änderung an Host-Netzwerk oder Host-Disks.

## Boot und Installation
1. ISO auf Ventoy kopieren oder alternativ als USB-Image schreiben.
2. Ziel-PC über UEFI/Legacy starten und CARDINAL OS auswählen.
3. Hardware, Netzwerkports und Datenträger anzeigen.
4. Zielfestplatte mit Modell/Größe/Seriennummer auswählen und Löschvorgang ausdrücklich bestätigen.
5. Bootloader, Root-Dateisystem und persistente Konfiguration installieren.
6. WAN und LAN zuweisen, LAN-IP setzen, Adminpasswort vergeben.
7. Neustart; USB entfernen; Routerdienste starten automatisch.
8. Client mit LAN verbinden; IP via DHCP beziehen; HTTPS-Management öffnen.

## Sichere Defaults
Keine voreingestellten öffentlichen Zugangsdaten. Kein offenes Management am WAN. LAN-IP 192.168.1.1/24 als änderbarer Vorschlag; Konflikte erkennen. WAN DHCP als Standard. Installationspasswort nicht in Logs oder ISO speichern.

## Recovery
Lokale Konsole; Rückkehr zur letzten funktionierenden Konfiguration; Backup-Restore; Factory Reset nur mit ausdrücklicher Bestätigung. Update-/System-Recovery später ausbauen.

## Kompatibilität
Ventoy, UEFI, Legacy, Hyper-V und Proxmox sind Ziele und müssen getestet werden. iVentoy/PXE und Secure Boot separat prüfen; keine ungeprüfte Zusage. Installer muss Datenträgerwahl und Bootfähigkeit in den unterstützten Modi korrekt behandeln.
