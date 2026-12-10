#!/usr/bin/env python3
"""Real DHCP ACK/renewal and address application in isolated network namespaces."""
import json
import os
from pathlib import Path
import subprocess as sp
import sys
import tempfile
import time
from types import SimpleNamespace
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from networking.cardinal_routing import DynamicWAN,DynamicLinux
from networking.cardinal_interface import atomic
from networking.cardinal_dhcp import Kea,render,normalize
def cmd(*args):return sp.check_output(args,text=True,timeout=5)
def links():return json.loads(cmd("ip","-j","-d","address","show"))
def client(ready):
    # Override physical-hardware and systemd prerequisites only; all DHCP,
    # address/route operations and lease validation use production code.
    assert sorted(x["ifname"] for x in links())==["dynclient","lo"],"Not isolated"
    class Net:
        def management_ready(self):return True
        def links(self):return links()
        def routes(self):return json.loads(cmd("ip","-j","-4","route","show","table","all"))
        def physical(self,l):return True
        def identity(self,c):
            l=next(x for x in links() if x["ifname"]==c["name"])
            assert l["address"]==c["mac"]
            return l
    class TestLinux(DynamicLinux):
        def snapshot(self,c):
            l=self.identity(c)
            assert "UP" not in l["flags"] and not l["addr_info"]
            return {"ipv6":self.ipv6_path(c).read_text().strip()}
        def up(self,c):
            super().up(c)
            # Keep the real port-start sequence, but wait for the test server
            # to bind after both veth ends have carrier.
            deadline=time.monotonic()+15
            while not ready.exists():
                if time.monotonic()>=deadline:raise RuntimeError("DHCP server readiness timeout")
                time.sleep(.05)

    with tempfile.TemporaryDirectory() as tmp:
        root=Path(tmp);run=root/"run";run.mkdir();state=root/"state";state.mkdir()
        engine=SimpleNamespace(root=run,persistent=state,desired={},state={"committed":{},"pending":None},backend=Net())
        b=TestLinux(engine,cmd)
        mac=next(x["address"] for x in links() if x["ifname"]=="dynclient")
        d=DynamicWAN(engine,atomic,b)
        dns=Path("/etc/resolv.conf").read_bytes()
        try:
            d.change({"action":"dynamic-save","name":"dynclient","mac":mac})
            end=time.monotonic()+25
            while not d.lease and time.monotonic()<end:
                d.tick();time.sleep(.2)
            assert d.lease,d.message
            assert d.lease["routers"]==["192.0.2.1"],d.lease
            assert d.lease["dns"]==["192.0.2.53"],d.lease
            b.check(d.saved,d.lease["address"])
            assert not any(x.get("dst","default")=="default" for x in b.engine.backend.routes())
            assert dns==Path("/etc/resolv.conf").read_bytes()
            # DHCP server offers a 60-second lease; observe a real renew event.
            first=d.lease["expires"];end=time.monotonic()+50
            while d.lease and d.lease["expires"]<=first and time.monotonic()<end:
                d.tick();time.sleep(.3)
            assert d.lease and d.lease["expires"]>first,d.message
            b.check(d.saved,d.lease["address"])
            d.change({"action":"dynamic-remove"})
            l=next(x for x in links() if x["ifname"]=="dynclient")
            assert "UP" not in l["flags"] and not l["addr_info"],l
            assert dns==Path("/etc/resolv.conf").read_bytes()
        finally:d.cleanup()
    print("Dynamic DHCP lease, renewal, protected routes/DNS and cleanup passed")
if len(sys.argv)>1 and sys.argv[1]=="--client":
    client(Path(sys.argv[2]));sys.exit(0)
assert [x["ifname"] for x in links()]==["lo"],"Not isolated"
parent=os.readlink("/proc/self/ns/net")
p=sp.Popen(["unshare","--net","sleep","120"])
try:
    for _ in range(50):
        assert p.poll() is None
        if os.readlink(f"/proc/{p.pid}/ns/net")!=parent:break
        time.sleep(.05)
    else:raise RuntimeError("Client namespace not ready")
    cmd("ip","link","add","dynserver","type","veth","peer","name","dynclient")
    cmd("ip","link","set","dynclient","netns",str(p.pid))
    cmd("ip","addr","add","192.0.2.1/24","dev","dynserver")
    cmd("ip","link","set","dynserver","up")
    with tempfile.TemporaryDirectory() as tmp:
        root=Path(tmp)
        cfg={"name":"dynserver","role":"LAN","address":"192.0.2.1/24"}
        pool=normalize({"action":"dhcp-save","name":"dynserver","start":"192.0.2.100","end":"192.0.2.150","lease":60,"dns":["192.0.2.53"]},cfg)
        k=Kea(root,root)
        ready=root/"server-ready"
        child=sp.Popen(["nsenter","-t",str(p.pid),"-n","python3",__file__,"--client",str(ready)])
        try:
            deadline=time.monotonic()+10
            while "LOWER_UP" not in next(x for x in links() if x["ifname"]=="dynserver")["flags"]:
                if child.poll() is not None:raise RuntimeError("WAN client exited before link became ready")
                if time.monotonic()>=deadline:raise RuntimeError("WAN test link carrier timeout")
                time.sleep(.05)
            k.start(render({"dynserver":pool},k.leasefile,{"dynserver":cfg}))
            ready.touch()
            if child.wait(timeout=90)!=0:raise RuntimeError("Dynamic WAN client integration test failed")
        finally:
            if child.poll() is None:
                child.terminate()
                try:child.wait(timeout=5)
                except sp.TimeoutExpired:child.kill();child.wait(timeout=5)
            k.stop()
finally:p.terminate();p.wait(timeout=5)
