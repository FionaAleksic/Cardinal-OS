# BASTION F 200: Ventoy and physical hardware acceptance
Status: ready for execution; all physical cases are **not run**.

## Reference build
- Revision 3: 4d3861420fffe4e17597e2b3d7669072e55e30c9.
- ISO: CARDINAL-OS-BASTION-F200-v0.1.30-dev-amd64.iso, 1,543,503,872 bytes.
- SHA-256: 36CC549BFC5CA5C0780595175DB30AF9098F35D2CC4F48897F7DB5D57941AE96.
- FIONA archive checked 2026-12-12; no USB drive visible on that host at check time.
- The [Hyper-V test report](TEST-REPORT.md) is separate evidence. It does not show that Ventoy, Secure Boot, network drivers, or a physical boot disk work.

## Setup and stop conditions
Use an explicitly approved spare x86-64 PC, two physical Ethernet ports minimum, and an identified blank test SSD. Disconnect other disks wherever possible. Use two directly attached offline endpoints, one per data network; no production LAN, Internet, or existing DHCP service. Identify the target SSD by model, size and serial locally before accepting installer partitioning. Stop on any ambiguous disk, interface or uplink. Do not reboot FIONA or write to any of its internal drives.
Use an existing Ventoy USB that the owner identifies. Copy the reference ISO as a new file without overwriting anything, then compare the on-stick SHA-256 to the archive. Installing Ventoy can erase the stick; reinitialization, firmware changes, or enrolling a key are out of scope without separate approval. Record firmware version, boot mode, Secure Boot state, Ventoy version, and NIC PCI IDs/driver names. Do not include serial numbers, credentials or recovery keys in published evidence.

## Acceptance checks
| ID | Procedure | Pass evidence |
| --- | --- | --- |
| V01 | Boot the stick via the one-time x86-64 UEFI boot menu. Select the ISO in Ventoy Normal mode. | Correct CARDINAL menu loads and installer sees its installation media. Record the mode and Secure Boot state; a successful boot with Secure Boot off does not qualify as Secure Boot support. |
| V02 | Boot a fresh Ventoy Live session; connect the two test ports. Inspect link status and verify the link follows the cable at each labeled port. | Both intended interfaces have drivers and link. Record any missing firmware and console errors. |
| H01 | Reboot to the installer and install offline only to the verified blank SSD. Remove the stick after shutdown and start from the SSD. | Installer completes; console reports the right build and the local admin can log in from the SSD without USB. |
| H02 | Select the management interface. If the machine has two ports only, use LAN for management; if a third exists, test separate management too. Confirm DHCP from an isolated lab source first, then assign known static management addressing for traffic tests. | Correct port and address reported on console; HTTPS reaches login from the management side only, authenticated status loads, and a harmless configuration change survives reboot. Record whether DHCP and static both pass. |
| H03 | Configure the two isolated data segments on real ports. From independent LAN and WAN endpoints test a fresh LAN-to-WAN flow before/after a scoped allow rule, and a new unsolicited WAN-to-LAN flow. Retest after a normal reboot. | LAN flow transitions from denied to allowed with rule counters, reverse new flow remains blocked, and the same configured rule/port mapping works after reboot. Use fresh flows rather than existing connection state. |
| H04 | On this isolated WAN, apply and verify scoped outbound NAT for a test flow, and disconnect/reconnect the spare WAN link. | WAN endpoint observes the expected source address and return traffic; link recovers without policy changes. Note static versus DHCP configuration rather than claiming both. |
| H05 | Remove test rules, addresses, tokens and credentials. Retire scratch media as agreed; leave Ventoy, firmware and other machines untouched. | Evidence retained without secrets; no lab connection to production. |

If Normal mode fails, preserve the failure and optionally try GRUB2 mode only if appropriate per the [Ventoy documentation](https://ventoy.net/en/doc_grub2boot.html). A fallback success does not erase the Normal-mode failure. See the [official USB instructions](https://ventoy.net/en/doc_start.html) and [Secure Boot notes](https://ventoy.net/en/doc_secure.html). Note results and explicit omissions per case. v1.0.0 still needs the remaining roadmap, a final candidate retest, and owner release approval.
