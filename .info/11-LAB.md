# Foundation lab / ISO build 2026-12-07

Hyper-V test machines on FIONA (all off, no installed OS):
- CARDINAL-LAB-R01: Gen2, 2 vCPU, 2 GiB RAM, 32 GiB dynamic VHDX, WAN and LAN adapters.
- CARDINAL-LAB-U01: Gen2, 1 vCPU, 1 GiB RAM, 16 GiB dynamic VHDX, WAN only.
- CARDINAL-LAB-C01: Gen2, 1 vCPU, 1 GiB RAM, 16 GiB dynamic VHDX, LAN only.

Both CARDINAL-LAB-WAN and CARDINAL-LAB-LAN are private Hyper-V switches, no host/physical NIC. No DHCP service or real Internet uplink yet. Intended WAN test subnet 10.77.0.0/24, LAN 192.168.1.0/24. VM storage build/lab is local only. Boot from DVD first, Secure Boot disabled for initial lab tests, not a production recommendation. Existing Course-Test and all existing switches untouched.

Initial adapter rename failed because German Windows calls its default adapter Netzwerkkarte, not Network Adapter. Resolved by querying the actual adapter object and verifying its switch before renaming. Verified all three VM states and switch assignments.

The Debian 13 build uses the existing GitHub Actions disposable Linux runner/container rather than installing WSL or altering the Windows host. ISO job now runs on pushes to feature/v0.1.0-foundation and manual dispatch, not on untrusted PRs. SHA256 and BIOS/UEFI boot catalog checks are automatic; they do not prove successful boot. Logs are retained even on failure. Build dependencies are not fully pinned. See Debian trixie lb_config manual: https://manpages.debian.org/trixie/live-build/lb_config.1.en.html.

No installed Debian build VM locally; no ISO or end-to-end test until a successful build and artifact retrieval. Next: verify artifact on FIONA, attach only to new lab VMs, boot and test installer on lab VHDX. Separate client and simulated uplink provisioning still required.
