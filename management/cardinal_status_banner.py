#!/usr/bin/env python3
"""Refresh local pre-login and post-login management status; do not restart getty."""
import ipaddress
import json
from pathlib import Path
import re
import subprocess
import time

OUT=Path("/run/cardinal-console/status.issue")
STATE=Path("/run/cardinal-web/status.json")

def status(state, now):
    if not isinstance(state,dict):
        return "Web interface: unavailable."
    if state.get("reason")=="listening" and 0 <= now-state["updated"] < 15:
        addr=ipaddress.IPv4Address(state["ip"])
        iface=state["interface"]
        if re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,14}",iface) and state["port"]==8443:
            return f"Web interface: https://{addr}:8443  ({iface})\nAuthenticated HTTPS preview - trusted isolated LAN only."
    if state.get("reason")=="select-management-interface":
        return "Web interface: disabled until management interface is selected.\nAfter login: sudo cardinal-management setup"
    reason=state.get("reason")
    return {
        "no-ipv4":"Web interface: waiting for DHCP or configured IPv4 address.",
        "interface-unavailable":"Web interface: selected interface unavailable or MAC changed.",
        "bind-failed":"Web interface: IPv4 found, but HTTPS bind failed. Check cardinal-web.service.",
        "auth-required":"Web interface: set web password locally: sudo cardinal-management auth-setup",
    }.get(reason,"Web interface: waiting for a management IPv4 address or service.")

def ssh_status(state, now):
    if state.get("ip") and 0<=now-state["updated"]<15:
        addr=ipaddress.IPv4Address(state["ip"])
        return f"SSH: ssh root@{addr}"
    return "SSH: waiting for management and administrator setup."

def main():
    try:
        data=json.loads(STATE.read_text())
        message=status(data,time.time())
    except (OSError,ValueError,TypeError,KeyError):
        message="Web interface: unavailable.\nAfter login: sudo cardinal-management setup"
    try:
        message+="\n"+ssh_status(json.loads(Path("/run/cardinal-ssh/status.json").read_text()),time.time())
    except (OSError,ValueError,TypeError,KeyError,AttributeError):
        message+="\nSSH: unavailable."
    value=message+"\n\n"
    try:
        if OUT.read_text()==value:
            return
    except FileNotFoundError:
        pass
    OUT.parent.mkdir(mode=0o755,parents=True,exist_ok=True)
    tmp=OUT.with_suffix(".tmp")
    tmp.write_text(value,encoding="ascii")
    tmp.chmod(0o644)
    tmp.replace(OUT)
    subprocess.run(["agetty","--reload"],check=False)

if __name__=="__main__":
    main()
