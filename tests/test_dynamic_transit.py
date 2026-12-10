import tempfile
from pathlib import Path
from types import SimpleNamespace
import unittest
from networking import cardinal_interface as i, cardinal_routing as r, cardinal_firewall as f
from test_dynamic_wan import IDENTITY
from test_interface_runtime import CFG

LAN={k:v for k,v in CFG.items() if k!="action"}
LEASE={"address":"198.51.100.20/24","routers":["198.51.100.1"],"expires":200}
class Routes:
    def __init__(self):self.current=None;self.fail=False
    def reverse_path_ok(self,c):return True
    def check(self,c,complete=False):
        if self.fail or complete and self.current!=c:raise ValueError("Route missing")
    def install(self,c):self.check(c);self.current=c
    def remove(self,c):
        if self.current==c:self.current=None
    def routes(self):return [self.current] if self.current else []
    def rules(self):return []
class Nft:
    def __init__(self):self.on=False;self.indices=[];self.events=[];self.raw=""
    def forward(self,on):self.on=on;self.events.append(("forward",on))
    def refresh(self,indices):self.indices=indices;self.events.append(("refresh",indices))
    def script(self,raw,check=False):self.raw=raw;self.events.append(("script",check))
class Dynamic:
    def __init__(self):
        self.saved=IDENTITY.copy();self.lease=LEASE.copy();self.proc=object()
        self.backend=SimpleNamespace(check=lambda *a:None)
    def clock(self):return 100
class TransitTest(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup)
        root=Path(self.tmp.name);run=root/"run";run.mkdir();state=root/"state";state.mkdir()
        def identity(c):return {"ifindex":2 if c["name"]==LAN["name"] else 3,"flags":["UP","LOWER_UP"],"addr_info":[{}]}
        net=SimpleNamespace(management_ready=lambda:True,identity=identity)
        self.engine=SimpleNamespace(root=run,persistent=state,desired={LAN["name"]:LAN},state={"committed":{LAN["name"]:{"config":LAN}},"pending":None},backend=net,verify=lambda c:None)
        self.d=Dynamic();self.r=Routes();self.n=Nft()
        self.u=r.DynamicTransit(self.engine,i.atomic,self.d,self.r,self.n)
    def enable(self):self.u.change({"action":"uplink-enable","lan":LAN["name"]})
    def test_outbound(self):
        self.enable()
        self.assertTrue(self.u.active);self.assertTrue(self.n.on)
        self.assertEqual(self.r.current["gateway"],"198.51.100.1")
        self.assertEqual(self.n.events[-1],("forward",True))
        self.assertIn("policy drop",self.n.raw);self.assertIn("masquerade",self.n.raw)
        self.assertIn("ct direction reply ct state established,related",self.n.raw)
        self.assertNotIn("dnat",self.n.raw)
        self.u.change({"action":"uplink-disable"})
        self.assertFalse(self.n.on);self.assertIsNone(self.r.current)
    def test_wait_and_loss(self):
        self.d.lease=None;self.enable();self.assertFalse(self.n.on)
        self.d.lease=LEASE.copy();self.u.tick();self.assertTrue(self.n.on)
        self.d.before_change();self.d.lease=None
        self.u.tick();self.assertFalse(self.n.on);self.assertIsNone(self.r.current)
    def test_address_gateway_change(self):
        self.enable();self.d.before_change()
        self.assertFalse(self.n.on);self.assertIsNone(self.r.current)
        self.d.lease={**LEASE,"address":"203.0.113.20/24","routers":["203.0.113.1"]}
        self.u.tick();self.assertTrue(self.n.on)
        self.assertEqual(self.r.current["gateway"],"203.0.113.1")
        self.assertEqual(self.u.saved["wan"],IDENTITY)
    def test_route_failure(self):
        self.enable();self.r.current=None
        self.u.tick();self.assertFalse(self.n.on);self.assertFalse(self.u.active)
        self.u.tick();self.assertFalse(self.n.on)
        self.u.change({"action":"uplink-retry"});self.assertTrue(self.n.on)
    def test_recovery(self):
        self.enable()
        new=r.DynamicTransit(self.engine,i.atomic,self.d,self.r,self.n)
        self.assertFalse(new.active);new.stop()
        self.assertIsNone(self.r.current);self.assertFalse(self.n.on)
        new.tick();self.assertTrue(new.active)
    def test_wrong_interface(self):
        with self.assertRaises(ValueError):self.u.change({"action":"uplink-enable","lan":"eth0"})
        self.assertIsNone(self.u.saved)
    def test_missing_gateway(self):
        self.d.lease={**LEASE,"routers":[]};self.enable()
        self.assertFalse(self.n.on)
    def test_compiler_rejects_bad_names(self):
        c={"lan":{**LAN,"name":"x;drop"},"wan":{**IDENTITY,"address":LEASE["address"]}}
        with self.assertRaises(ValueError):f.compile_dynamic(c)
