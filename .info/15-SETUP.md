# v0.1.4-dev - CARDINAL SETUP

The live image opens CARDINAL CONTROL after local tty1 login. If no draft exists it runs the first-run wizard; cancel returns to menu. If this automatic start is unavailable, run `cardinal-console`.

## Test procedure on NL0442
1. Boot the correct v0.1.4-dev ISO in an isolated Generation 2 VM (no production uplink), with two Ethernet adapters attached to separate private switches.
2. Compare the interface name/MAC with Hyper-V adapter properties. Select WAN, then a different LAN. Link carrier may be down on private switches.
3. Enter LAN address/prefix and DHCP range. Defaults: 192.168.1.1/24, 192.168.1.100-192.168.1.199. Custom subnet requires explicit pool.
4. Save only after reviewing the JSON summary and typing yes. Option 2 validates and shows the draft; option 5 previews networkd/nftables/Kea text. No files are installed into actual service configuration paths.
5. Option 3 shows observed interfaces/routes (no traffic probes); option 4 shows version/kernel/forwarding flags. Option 0 returns to shell. Run cardinal-console to re-enter.
6. Negative tests: same NIC twice, unknown selection, one NIC only, gateway in DHCP pool, overlapping observed WAN, cancel without saving, changed MAC. No routing/DHCP/SSH is enabled by the console.

Manual commands: cardinal-console interfaces, cardinal-console setup, cardinal-console status, cardinal-console diagnostics, cardinal-console version. Saved draft: ~/.config/cardinal/draft.json; normal live ISO storage is lost at reboot. A future installer/config service must separately implement persistence and authenticated administration.

Scope: only IPv4 draft with WAN DHCP as planned setting. No static WAN, actual DHCP server, route application, DNS, authentication redesign, active firewall, backup/recovery, shutdown/reboot menu or installed-system first-run service in this release. Existing upstream installer is unchanged. Read-only diagnostics use iproute2 and /proc; the existing renderer outputs text only. MAC addresses are not secret but may be local infrastructure identifiers; don't commit actual user drafts.

Build pipeline verifies embedded console, renderer and local live autostart source bytes, syntax and forwarding defaults. Local tests are not proof of actual VM startup. User confirmed v0.1.3-dev boot and branding; v0.1.4-dev runtime needs its own test.
