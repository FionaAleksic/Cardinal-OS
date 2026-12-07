#!/usr/bin/env python3
"""Read-only discovery and offline IPv4 configuration rendering."""
import argparse
import ipaddress as ip
import json
import re
import subprocess
from pathlib import Path

def interface_name(value):
    if not isinstance(value, str) or not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,14}", value) or value == "lo":
        raise ValueError("Invalid interface name")
    return value

def render(c):
    if not isinstance(c, dict):
        raise ValueError("Configuration must be an object")
    required = {"wan", "lan", "lan_address", "dhcp_start", "dhcp_end"}
    if not required <= c.keys() or c.keys() - (required | {"wan_network"}):
        raise ValueError("Missing or unknown configuration fields")
    wan, lan = interface_name(c["wan"]), interface_name(c["lan"])
    if wan == lan:
        raise ValueError("WAN and LAN must differ")
    addr = ip.IPv4Interface(c["lan_address"])
    net = addr.network
    if net.prefixlen < 8 or net.prefixlen > 30 or addr.ip in (net.network_address, net.broadcast_address) or addr.ip.is_loopback or addr.ip.is_multicast or addr.ip.is_unspecified or addr.ip.is_link_local or addr.ip.is_reserved:
        raise ValueError("Invalid LAN address")
    start, end = ip.IPv4Address(c["dhcp_start"]), ip.IPv4Address(c["dhcp_end"])
    if not (net.network_address < start <= end < net.broadcast_address) or start <= addr.ip <= end:
        raise ValueError("Invalid DHCP pool or gateway inside pool")
    if c.get("wan_network") and net.overlaps(ip.IPv4Network(c["wan_network"], strict=False)):
        raise ValueError("WAN and LAN overlap")
    fw = f"""table inet cardinal_filter {{
 chain input {{
  type filter hook input priority filter; policy drop;
  iifname "lo" accept
  ct state invalid drop
  ct state established,related accept
  iifname "{wan}" udp sport 67 udp dport 68 accept
  iifname "{lan}" udp sport 68 udp dport 67 accept
  iifname "{lan}" ip saddr {net} ip protocol icmp accept
 }}
 chain forward {{
  type filter hook forward priority filter; policy drop;
  ct state invalid drop
  iifname "{lan}" oifname "{wan}" ip saddr {net} ct state new,established,related accept
  iifname "{wan}" oifname "{lan}" ip daddr {net} ct state established,related accept
 }}
}}
table ip cardinal_nat {{
 chain postrouting {{
  type nat hook postrouting priority srcnat; policy accept;
  oifname "{wan}" ip saddr {net} masquerade
 }}
}}
"""
    kea = {"Dhcp4": {"interfaces-config": {"interfaces": [lan]},
           "lease-database": {"type": "memfile", "persist": True},
           "valid-lifetime": 3600, "subnet4": [{"id": 1, "subnet": str(net),
           "pools": [{"pool": f"{start} - {end}"}],
           "option-data": [{"name": "routers", "data": str(addr.ip)}]}]}}
    return {
        "10-cardinal-wan.network": f"[Match]\nName={wan}\n[Network]\nDHCP=ipv4\nIPv6AcceptRA=no\nLinkLocalAddressing=no\n",
        "10-cardinal-lan.network": f"[Match]\nName={lan}\n[Network]\nAddress={addr}\nIPv6AcceptRA=no\nLinkLocalAddressing=no\n",
        "cardinal.nft": fw,
        "kea-dhcp4.conf": json.dumps(kea, indent=2) + "\n",
    }

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    sub.add_parser("interfaces")
    r = sub.add_parser("render")
    r.add_argument("config", type=Path)
    try:
        args = parser.parse_args()
        if args.command == "interfaces":
            print(subprocess.check_output(["ip", "-j", "link", "show"], text=True).strip())
        else:
            print(json.dumps(render(json.loads(args.config.read_text(encoding="utf-8"))), indent=2))
    except (ValueError, OSError, subprocess.SubprocessError, TypeError) as exc:
        parser.exit(2, f"ERROR: {exc}\n")

if __name__ == "__main__":
    main()
