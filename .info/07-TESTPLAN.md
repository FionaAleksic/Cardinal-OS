# Testplan

## Lab-Topologie
Isolierte Hyper-V- oder KVM/Proxmox-Umgebung, keine produktiven DHCP-/AD-/VLAN-Änderungen.
```text
Test-Uplink/NAT ─ WAN [CARDINAL VM] LAN ─ isolierter virtueller Switch
                                        ├─ Testclient
                                        └─ später Test-AD/DNS
```
Beispiel: WAN 10.77.0.0/24, LAN 192.168.1.0/24. Vor Start auf Konflikte prüfen. Die bestehende AD-Testdomäne nl0442.fiona kann später nach gesonderter Freigabe für Enterprise-Tests genutzt werden.

## Testmatrix Foundation
| ID | Test | Erwartung | Status |
|---|---|---|---|
| ISO-01 | ISO in Hyper-V UEFI booten | Installer erreichbar | Offen |
| ISO-02 | Legacy-BIOS booten | Installer erreichbar | Offen |
| ISO-03 | Ventoy auf Test-PC | Boot und Installation | Offen |
| ISO-04 | Proxmox/KVM | Installation und Reboot | Offen |
| INS-01 | Mehrere Disks | Nur bestätigte Disk wird verändert | Offen |
| INS-02 | USB/ISO entfernen | Boot von lokaler Disk | Offen |
| NET-01 | WAN DHCP | Lease und Default Route | Offen |
| NET-02 | LAN DHCP | Client erhält korrekte IP/Gateway/DNS | Offen |
| NET-03 | LAN->WAN | IPv4-Internet via NAT | Offen |
| NET-04 | WAN/LAN-Subnetzkonflikt | Änderung abgelehnt/erkannt | Offen |
| FW-01 | WAN->LAN unaufgefordert | Blockiert | Offen |
| FW-02 | WAN->Management | Blockiert | Offen |
| FW-03 | IPv6-Negativtest | Kein Policy-Bypass | Offen |
| UI-01 | HTTPS/Login | Sichere Authentifizierung | Offen |
| UI-02 | Unautorisierter API-Zugriff | Abgelehnt | Offen |
| CFG-01 | Ungültige Konfiguration | Keine Änderung am Istzustand | Offen |
| CFG-02 | Management-IP falsch | Automatischer Rollback | Offen |
| CFG-03 | Reboot | Bestätigte Konfiguration persistent | Offen |
| CFG-04 | Backup/Restore | Wiederherstellung erfolgreich | Offen |
| SYS-01 | Dienstfehler | Kein Fail-open | Offen |
| SYS-02 | Start ohne Login | Dienste betriebsbereit | Offen |
| SYS-03 | Unterbrochener Apply | Sicherer Wiederanlauf | Offen |

## Dokumentation der Tests
Je Test: Version/Commit, ISO-Hash, Hardware/VM, Datum, Schritte, Soll/Ist, Logbelege, Ergebnis und offene Fehler. Ein nicht ausgeführter Test ist kein bestandener Test. Durchsatz/Latenz/CPU/RAM später mit reproduzierbarer Last messen.
