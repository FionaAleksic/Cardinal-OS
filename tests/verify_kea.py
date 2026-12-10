#!/usr/bin/env python3
"""Check the real Debian Kea parser without starting a DHCP listener."""
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from networking.cardinal_dhcp import normalize,render,reservation

with tempfile.TemporaryDirectory() as tmp:
    root=Path(tmp)
    # This is a parser test only, never start Kea in the build network.
    cfg={"name":"eth0","mac":"02:00:00:00:00:01","role":"LAN","address":"192.0.2.1/24","mtu":1500}
    p=normalize({"action":"dhcp-save","name":"eth0","start":"192.0.2.100","end":"192.0.2.150","lease":3600,"dns":["192.0.2.53"]},cfg)
    p["reservations"]["02:00:00:00:00:02"]=reservation(p,"02:00:00:00:00:02","192.0.2.20")
    config=root/"check.json"
    config.write_text(json.dumps(render({"eth0":p},root/"leases4.csv",{"eth0":cfg})),encoding="utf-8")
    env={**os.environ,"KEA_DHCP_DATA_DIR":tmp,"KEA_PIDFILE_DIR":tmp,"KEA_LOCKFILE_DIR":tmp}
    subprocess.run(["/usr/sbin/kea-dhcp4","-t",str(config)],env=env,check=True,timeout=30)
