# v0.1.6-dev - CARDINAL CONTROL

Previous v0.1.5-dev installed boot and login reported successful by Fiona on NL0442. This release adds installed GRUB and the first status-only management dashboard.

## Test on installed system
Install the new ISO onto a dedicated lab VHDX, preserving individual credentials and chosen hostname. Eject ISO and boot from disk. GRUB should load the navy/gold artwork and menu with gold selected text. GRUB fallback remains the upstream menu if graphical theme cannot be loaded (e.g. unsupported firmware, inaccessible encrypted root). Existing generated entries and recovery are preserved.

At console before login, ASCII branding and management availability appear. After login use:
- cardinal-management interfaces
- sudo cardinal-management select INTERFACE
Choose only a dedicated isolated trusted LAN NIC, never WAN; no IP assignment is performed. DHCP or static IPv4 must already be configured on that NIC by the installer/OS. Name and MAC are saved in /etc/cardinal/management-interface. With root, omit sudo. The service detects address changes, binds one IPv4 on the selected NIC using Linux SO_BINDTODEVICE, and rejects off-subnet peers. If binding is unavailable, no listener is opened. No wildcard or IPv6 listener. If multiple addresses exist, lowest usable IPv4 is selected. HTTP 8080, no TLS or authentication: do not expose to untrusted networks. Dashboard displays actual host/version, selected interface/address, uptime; no write operations.
- sudo cardinal-management disable disables remote listener.
- systemctl status cardinal-web.service cardinal-banner.timer
- agetty --show-issue

A systemd timer checks runtime status every five seconds, updates /run/cardinal-console/status.issue when changed, and calls agetty --reload (without restarting login sessions). /etc/issue.d/90-cardinal.issue points to this status file. Web service is skipped in live mode; installed system login credentials and hostname are unchanged. Service runs as DynamicUser without capabilities. No automatic DHCP/NAT/firewall activation. No guarantee of reachability until Hyper-V connectivity is tested.

Future architecture: web UI is primary configuration frontend, local console recovery/status; separate authenticated API and privileged configuration worker, validated draft/apply/rollback, TLS, LAN-only enforcement, backup and audit. Do not expose configuration changes before those controls exist.
