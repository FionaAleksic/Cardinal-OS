#!/usr/bin/env python3
"""CARDINAL OS local setup and read-only management console."""
import argparse
import ipaddress
import json
import os
from pathlib import Path
import platform
import subprocess
import sys
import tempfile

if Path("/usr/local/lib/cardinal/cardinal_network.py").is_file():
    sys.path.insert(0, "/usr/local/lib/cardinal")
    from cardinal_network import render
else:
    from networking.cardinal_network import render

SCHEMA = 1
DEFAULT_PATH = Path.home() / ".config/cardinal/draft.json"

def version():
    path = Path("/etc/cardinal/version")
    if not path.is_file():
        path = Path(__file__).resolve().parents[1] / "VERSION"
    return path.read_text(encoding="utf-8").strip()

def ip_json(*args):
    return json.loads(subprocess.check_output(
        ["ip", "-j", *args], text=True, timeout=5))

def discover():
    # Physical/virtual Ethernet interfaces only; exclude loopback and non-Ethernet tunnels.
    result = []
    for item in ip_json("address", "show"):
        if item.get("link_type") != "ether" or item.get("ifname") == "lo":
            continue
        result.append({
            "name": item["ifname"], "mac": item.get("address", "").lower(),
            "state": item.get("operstate", "UNKNOWN"),
            "carrier": "LOWER_UP" in item.get("flags", []),
            "ipv4": [f"{a['local']}/{a['prefixlen']}" for a in item.get("addr_info", [])
                     if a.get("family") == "inet"],
        })
    return sorted(result, key=lambda x: x["name"])

def validate(config, links):
    if not isinstance(config, dict) or set(config) != {
        "schema", "mode", "network", "interfaces"
    } or config["schema"] != SCHEMA or config["mode"] != "draft":
        raise ValueError("Unsupported draft format")
    net = config["network"]
    if not isinstance(net, dict):
        raise ValueError("Invalid network config")
    render(net)
    by_name = {i["name"]: i for i in links}
    identities = config["interfaces"]
    if not isinstance(identities, dict) or set(identities) != {"wan", "lan"}:
        raise ValueError("Missing interface identities")
    for role in ("wan", "lan"):
        name = net[role]
        found = by_name.get(name)
        if found is None:
            raise ValueError(f"{role.upper()} interface {name} is no longer available")
        expected = identities[role]
        if not isinstance(expected, str) or not expected or expected != found["mac"]:
            raise ValueError(f"{role.upper()} interface MAC changed; reassign interfaces")
    lan_net = ipaddress.IPv4Interface(net["lan_address"]).network
    for observed in by_name[net["wan"]]["ipv4"]:
        if lan_net.overlaps(ipaddress.IPv4Interface(observed).network):
            raise ValueError(f"LAN overlaps observed WAN network {observed}")
    return config

def make_draft(wan, lan, address, start, end, links):
    by_name = {i["name"]: i for i in links}
    if wan not in by_name or lan not in by_name:
        raise ValueError("Select two discovered interfaces")
    config = {
        "schema": SCHEMA, "mode": "draft",
        "interfaces": {"wan": by_name[wan]["mac"], "lan": by_name[lan]["mac"]},
        "network": {"wan": wan, "lan": lan, "lan_address": address,
                    "dhcp_start": start, "dhcp_end": end},
    }
    return validate(config, links)

def load(path):
    if not path.exists():
        return None
    if path.stat().st_size > 65536:
        raise ValueError("Draft exceeds size limit")
    return json.loads(path.read_text(encoding="utf-8"))

def save(path, config):
    # Atomic replacement; only a per-user draft, never applied to the OS.
    path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    fd, temp = tempfile.mkstemp(prefix=".draft-", dir=path.parent)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            if hasattr(os, "fchmod"):
                os.fchmod(f.fileno(), 0o600)
            json.dump(config, f, indent=2)
            f.write("\n")
            f.flush()
            os.fsync(f.fileno())
        os.replace(temp, path)
    finally:
        if os.path.exists(temp):
            os.unlink(temp)

def ask(prompt, default=None):
    text = input(prompt + (f" [{default}]" if default is not None else "") + ": ").strip()
    if text.lower() == "cancel":
        raise InterruptedError("Cancelled")
    return text if text else default if default is not None else ""

def show_links(links):
    print("  No.  Interface        MAC                Link       Observed IPv4")
    for i, link in enumerate(links, 1):
        state = "up" if link["carrier"] else "no carrier"
        print(f"  {i:>3}  {link['name']:<15}  {link['mac']:<17}  {state:<10} " +
              (", ".join(link["ipv4"]) or "-"))

def choose(links, role, exclude=None):
    while True:
        selection = ask(f"{role} interface number (or cancel)")
        if selection.isascii() and selection.isdigit() and len(selection) <= 5:
            idx = int(selection) - 1
            if 0 <= idx < len(links):
                name = links[idx]["name"]
                if name != exclude:
                    return name
        print("Invalid selection. WAN and LAN must use different interfaces.")

def wizard(path):
    links = discover()
    print("\nCARDINAL SETUP | Configuration draft only")
    print("No changes to IP addresses, routes, DHCP or firewall are applied.")
    show_links(links)
    if len(links) < 2:
        print("At least two Ethernet interfaces are required. Add another NIC and retry.")
        return
    print("Identify WAN/LAN by MAC address in Hyper-V or on the hardware.")
    wan = choose(links, "WAN")
    lan = choose(links, "LAN", exclude=wan)
    while True:
        address = ask("LAN address/prefix", "192.168.1.1/24")
        # Custom subnet has no misleading default DHCP range.
        default_start = "192.168.1.100" if address == "192.168.1.1/24" else None
        default_end = "192.168.1.199" if address == "192.168.1.1/24" else None
        start = ask("DHCP pool start", default_start)
        end = ask("DHCP pool end", default_end)
        try:
            draft = make_draft(wan, lan, address, start, end, links)
            break
        except (ValueError, KeyError, TypeError) as exc:
            print(f"Invalid draft: {exc}")
            print("Enter addresses again or type cancel to return.")
    print(json.dumps(draft, indent=2))
    if ask("Save draft? (yes/no)", "no").lower() != "yes":
        print("Not saved.")
        return
    # Recheck hardware immediately before save.
    validate(draft, discover())
    save(path, draft)
    print(f"Draft saved: {path}")
    print("Live session storage is temporary and normally lost on reboot.")

def status(path):
    draft = load(path)
    if draft is None:
        print("No saved draft. Run setup first.")
        return
    validate(draft, discover())
    print(json.dumps(draft, indent=2))
    print("Validated draft; NOT applied. WAN DHCP and LAN DHCP are planned settings.")

def diagnostics():
    print("\nDetected Ethernet interfaces")
    show_links(discover())
    print("\nObserved IPv4 routes:")
    for route in ip_json("-4", "route", "show"):
        print(json.dumps(route, sort_keys=True))
    print("\nNo probes sent; no network settings changed.")

def system_info():
    print(f"CARDINAL OS v{version()} | {platform.node()}")
    print(f"Kernel: {platform.release()} | {platform.machine()}")
    for path in ("/proc/sys/net/ipv4/ip_forward", "/proc/sys/net/ipv6/conf/all/forwarding"):
        p = Path(path)
        if p.is_file():
            print(f"{p.name}: {p.read_text().strip()}")
    print("Setup preview: network activation and installation workflow not implemented.")

def console(path):
    print(f"\nCARDINAL OS v{version()} | CARDINAL SETUP")
    print("Control. Protect. Maintain.")
    print("DRAFT ONLY - routing, DHCP and firewall activation are unavailable.")
    if not path.exists():
        try:
            wizard(path)
        except (InterruptedError, KeyboardInterrupt):
            print("\nSetup cancelled.")
        except (ValueError, OSError, subprocess.SubprocessError, TypeError, KeyError) as exc:
            print(f"Setup failed: {exc}")
    while True:
        print("\n--- CARDINAL CONTROL ---")
        print("1) Assign interfaces and configure IPv4 draft")
        print("2) View and validate saved draft")
        print("3) Network diagnostics (read-only)")
        print("4) System information")
        print("5) Preview generated service configuration")
        print("0) Return to shell")
        try:
            choice = ask("Select an option")
            if choice == "0":
                return
            if choice == "1":
                wizard(path)
            elif choice == "2":
                status(path)
            elif choice == "3":
                diagnostics()
            elif choice == "4":
                system_info()
            elif choice == "5":
                draft = load(path)
                if draft is None:
                    print("No saved draft.")
                else:
                    validate(draft, discover())
                    print(json.dumps(render(draft["network"]), indent=2))
                    print("Preview only. Nothing applied.")
            else:
                print("Unknown option.")
        except (InterruptedError, KeyboardInterrupt):
            print("\nCancelled.")
        except (ValueError, OSError, subprocess.SubprocessError, TypeError, KeyError) as exc:
            print(f"ERROR: {exc}")

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--draft", type=Path, default=DEFAULT_PATH)
    parser.add_argument("command", nargs="?", default="menu",
                        choices=["menu", "setup", "status", "interfaces", "diagnostics", "version"])
    args = parser.parse_args()
    try:
        if args.command in ("menu", "setup") and not sys.stdin.isatty():
            parser.error("Interactive terminal required")
        if args.command == "menu":
            console(args.draft)
        elif args.command == "setup":
            wizard(args.draft)
        elif args.command == "status":
            status(args.draft)
        elif args.command == "interfaces":
            show_links(discover())
        elif args.command == "diagnostics":
            diagnostics()
        elif args.command == "version":
            print(version())
    except (EOFError, InterruptedError, KeyboardInterrupt):
        print("\nReturning to shell.")
    except (ValueError, OSError, subprocess.SubprocessError, TypeError, KeyError) as exc:
        parser.exit(2, f"ERROR: {exc}\n")

if __name__ == "__main__":
    main()
