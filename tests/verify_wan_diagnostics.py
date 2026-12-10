#!/usr/bin/env python3
"""Real DHCP offer and gateway probe; only in an empty network namespace."""
import json
import os
from pathlib import Path
import subprocess as sp
import sys
import tempfile
import time
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from networking.cardinal_routing import WANDiagnostics
from networking.cardinal_dhcp import Kea,render,normalize
def cmd(*args):return sp.check_output(args,text=True,timeout=5)
assert [x["ifname"] for x in json.loads(cmd("ip","-j","link","show"))]==["lo"],"Not isolated"
parent=os.readlink("/proc/self/ns/net")
client=sp.Popen(["unshare","--net","sleep","60"])
try:
    for _ in range(50):
        assert client.poll() is None
        if os.readlink(f"/proc/{client.pid}/ns/net")!=parent:break
        time.sleep(.05)
    else:raise RuntimeError("Client namespace not ready")
    cmd("ip","link","add","wanserver","type","veth","peer","name","wanclient")
    cmd("ip","link","set","wanclient","netns",str(client.pid))
    cmd("ip","addr","add","192.0.2.1/24","dev","wanserver")
    cmd("ip","link","set","wanserver","up")
    pre=("nsenter","-t",str(client.pid),"-n")
    cmd(*pre,"ip","addr","add","192.0.2.10/24","dev","wanclient")
    cmd(*pre,"ip","link","set","wanclient","up")
    before=cmd(*pre,"ip","-j","-4","address","show","dev","wanclient")
    routes=cmd(*pre,"ip","-j","-4","route","show","table","all")
    resolv=Path("/etc/resolv.conf").read_bytes()
    with tempfile.TemporaryDirectory() as tmp:
        root=Path(tmp)
        cfg={"name":"wanserver","role":"LAN","address":"192.0.2.1/24"}
        pool=normalize({"action":"dhcp-save","name":"wanserver","start":"192.0.2.100","end":"192.0.2.150","lease":3600,"dns":["192.0.2.53"]},cfg)
        k=Kea(root,root)
        try:
            k.start(render({"wanserver":pool},k.leasefile,{"wanserver":cfg}))
            class WAN:
                saved={"lan":{"name":"unused"},"wan":{"name":"wanclient"},"gateway":"192.0.2.1"}
                def health(self):pass
            d=WANDiagnostics(WAN(),root,lambda args,out:sp.Popen([*pre,*args],stdout=out,stderr=sp.STDOUT))
            try:
                d.start({"action":"wan-probe"})
                while d.proc is not None:d.tick();time.sleep(.1)
                assert d.result and d.result["reachable"],d.message
                d.last=-60
                d.start({"action":"wan-discover"})
                while d.proc is not None:d.tick();time.sleep(.1)
                assert d.result and d.result["address"].startswith("192.0.2."),d.message
                assert d.result["routers"]==["192.0.2.1"],d.result
                assert d.result["dns"]==["192.0.2.53"],d.result
            finally:d.stop()
        finally:k.stop()
    # Ignore dynamic address lifetimes, but assert addresses and routing unchanged.
    def addresses(raw):return [(a["local"],a["prefixlen"]) for x in json.loads(raw) for a in x["addr_info"]]
    assert addresses(before)==addresses(cmd(*pre,"ip","-j","-4","address","show","dev","wanclient"))
    assert json.loads(routes)==json.loads(cmd(*pre,"ip","-j","-4","route","show","table","all"))
    assert resolv==Path("/etc/resolv.conf").read_bytes()
    print("Isolated WAN gateway and DHCP offer tests passed; configuration unchanged")
finally:
    client.terminate();client.wait(timeout=5)
