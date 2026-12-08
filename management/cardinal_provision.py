#!/usr/bin/env python3
"""Management provisioning via ifupdown, with explicit LAN approval."""
import ipaddress
import json
from pathlib import Path
import re
import subprocess
import sys

CONFIG = Path("/etc/cardinal/management-interface")
NETWORK = Path("/etc/network/interfaces.d/90-cardinal-management")
MAIN = Path("/etc/network/interfaces")
NAME = re.compile(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,14}\Z")
MAC = re.compile(r"[0-9a-f]{2}(:[0-9a-f]{2}){5}\Z")

def inventory(root=Path("/sys/class/net")):
    found=[]
    for p in root.iterdir():
        try:
            if p.name=="lo" or not NAME.fullmatch(p.name) or (p/"type").read_text().strip()!="1":
                continue
            mac=(p/"address").read_text().strip().lower()
            if MAC.fullmatch(mac):
                found.append((int((p/"ifindex").read_text()),p.name,mac))
        except (OSError,ValueError):
            continue
    return sorted(found)

def write_atomic(path, data):
    path.parent.mkdir(parents=True,exist_ok=True)
    tmp=path.with_name(path.name+".tmp")
    tmp.write_text(data,encoding="ascii")
    tmp.chmod(0o644)
    tmp.replace(path)

def stanza(name, mode, address=None):
    if not NAME.fullmatch(name) or name=="lo":
        raise ValueError("Invalid interface")
    if mode=="dhcp":
        return f"iface {name} inet dhcp\n"
    if mode=="static":
        addr=ipaddress.IPv4Interface(address)
        if addr.ip in (addr.network.network_address,addr.network.broadcast_address) and addr.network.prefixlen<31:
            raise ValueError("Use a host address")
        if addr.ip.is_loopback or addr.ip.is_multicast or addr.ip.is_unspecified or addr.ip.is_link_local:
            raise ValueError("Invalid management address")
        return f"iface {name} inet static\n    address {addr}\n"
    raise ValueError("Invalid addressing mode")

def configured(name):
    result=subprocess.run(["ifquery",name],capture_output=True,text=True,timeout=10)
    if result.returncode not in (0,1):
        raise ValueError("Unable to query existing network configuration")
    return result.returncode==0

def provision(name,mac,mode="dhcp",address=None,offline=False):
    if not NAME.fullmatch(name) or name=="lo" or not MAC.fullmatch(mac):
        raise ValueError("Invalid interface identity")
    if mode not in ("dhcp","static","existing"):
        raise ValueError("Invalid IPv4 mode")
    if not offline and not any(n==name and m==mac for _,n,m in inventory()):
        raise ValueError("Interface missing or MAC changed")
    old=json.loads(CONFIG.read_text()) if CONFIG.exists() else {}
    if NETWORK.exists():
        if old.get("interface",name if NETWORK.read_text().startswith(f"iface {name} inet ") else None)!=name:
            raise ValueError("Existing CARDINAL network configuration; remove it locally before changing NIC")
        if mode!="existing" and NETWORK.read_text()!=stanza(name,mode,address):
            raise ValueError("Existing CARDINAL network configuration; use existing settings or change it locally")
    elif not configured(name):
        if mode=="existing":
            raise ValueError("No existing interface configuration; select DHCP or static")
        content=MAIN.read_text() if MAIN.exists() else "auto lo\niface lo inet loopback\n"
        if not any(line.strip() in ("source /etc/network/interfaces.d/*","source-directory /etc/network/interfaces.d") for line in content.splitlines()):
            write_atomic(MAIN,content.rstrip()+"\n\nsource /etc/network/interfaces.d/*\n")
        write_atomic(NETWORK,stanza(name,mode,address))
    else:
        mode="existing"
    write_atomic(CONFIG,json.dumps({"interface":name,"mac":mac,"mode":mode})+"\n")

def setup():
    links=inventory()
    if not links:
        print("No Ethernet interfaces detected.")
        return False
    print("\nCARDINAL MANAGEMENT SETUP")
    for i,(_,name,mac) in enumerate(links,1):
        print(f" {i}) {name}  {mac}")
    choice=input("Management interface [1] (cancel to exit): ").strip() or "1"
    if choice.lower()=="cancel":
        return False
    if not choice.isdigit() or not 1<=int(choice)<=len(links):
        raise ValueError("Invalid interface number")
    _,name,mac=links[int(choice)-1]
    mode=input("IPv4 mode [dhcp] / static / existing: ").strip().lower() or "dhcp"
    address=input("IPv4 address/prefix: ").strip() if mode=="static" else None
    if mode not in ("dhcp","static","existing"):
        raise ValueError("Invalid IPv4 mode")
    print(f"Management: {name} / {mode}. Existing OS network settings are preserved.")
    if input("Confirm trusted isolated LAN, enable read-only HTTPS? [y/N]: ").strip().lower()!="y":
        return False
    provision(name,mac,mode,address)
    return True

def start_network():
    try:
        cfg=json.loads(CONFIG.read_text())
    except FileNotFoundError:
        return
    name,mac=cfg["interface"],cfg["mac"]
    if not any(n==name and m==mac for _,n,m in inventory()):
        raise ValueError("Management interface missing or MAC changed")
    subprocess.run(["ifup",name],check=True,timeout=60)

if __name__=="__main__":
    try:
        if sys.argv[1:] == ["start"]:
            start_network()
        elif len(sys.argv)==5 and sys.argv[1]=="installer":
            provision(sys.argv[2],sys.argv[3],sys.argv[4],offline=True)
        else:
            raise ValueError("Invalid provisioning command")
    except (ValueError,OSError,KeyError,subprocess.SubprocessError) as exc:
        sys.exit(f"CARDINAL management: {exc}")
