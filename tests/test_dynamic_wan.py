import json
import tempfile
from pathlib import Path
from types import SimpleNamespace
import unittest
from unittest.mock import Mock
from networking import cardinal_interface as i, cardinal_routing as r

IDENTITY={"name":"eth2","mac":"02:00:00:00:00:02"}
FIELDS={"new_ip_address":"198.51.100.20","new_subnet_cidr":"24","new_routers":"198.51.100.1","new_domain_name_servers":"192.0.2.53","new_dhcp_lease_time":"60"}
class Backend:
    def __init__(self):self.addr=None;self.active=False;self.conflict=False
    def snapshot(self,c):
        if self.active:raise ValueError("Port not free")
        return {"ipv6":"0"}
    def up(self,c):self.active=True
    def check(self,c,owned):
        if not self.active or self.addr!=owned:raise ValueError("Address mismatch")
    def validate_address(self,c,a):
        if self.conflict:raise ValueError("Subnet conflict")
    def replace(self,c,old,new):
        self.check(c,old);self.addr=new
    def restore(self,c,snap,owned):
        if self.addr and self.addr not in owned:raise ValueError("Foreign address")
        self.addr=None;self.active=False
class DynamicTest(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup)
        root=Path(self.tmp.name);run=root/"run";run.mkdir();state=root/"state";state.mkdir()
        self.engine=SimpleNamespace(root=run,persistent=state)
        self.backend=Backend();self.now=100
        self.proc=Mock();self.proc.poll.return_value=None
        self.args=[]
        def runner(args):self.args=args;return self.proc
        self.d=r.DynamicWAN(self.engine,i.atomic,self.backend,runner,lambda:self.now)
        self.addCleanup(self.d.cleanup)
    def start(self):self.d.change({"action":"dynamic-save",**IDENTITY})
    def event(self,reason="BOUND",fields=None):
        self.d.event.write_text(json.dumps({"reason":reason,"interface":"eth2","time":self.now,"fields":FIELDS if fields is None else fields}))
        self.d.tick()
    def test_acquire_and_renew(self):
        self.start();self.assertIn("--noconfigure",self.args)
        self.assertNotIn("-T",self.args);self.assertEqual(self.args[-1],"eth2")
        self.event();self.assertEqual(self.backend.addr,"198.51.100.20/24")
        self.now+=30
        self.event("RENEW",{**FIELDS,"new_ip_address":"198.51.100.21"})
        self.assertEqual(self.backend.addr,"198.51.100.21/24")
        self.assertEqual(self.d.status()["lease"]["remaining"],60)
        self.assertEqual(self.d.saved,IDENTITY)
        self.now+=61;self.d.tick();self.assertIsNone(self.backend.addr)
    def test_loss_and_reconnect(self):
        self.start();self.event();self.event("NAK",{})
        self.assertIsNone(self.backend.addr);self.assertTrue(self.d.status()["running"])
        self.event();self.d.change({"action":"dynamic-reconnect"})
        self.assertIsNone(self.backend.addr)
        self.event();self.d.change({"action":"dynamic-remove"})
        self.assertFalse(self.backend.active);self.assertIsNone(self.d.saved)
    def test_reject_overlap(self):
        self.start();self.backend.conflict=True;self.event()
        self.assertIsNone(self.backend.addr);self.assertFalse(self.backend.active)
        self.assertIn("Subnet conflict",self.d.message)
    def test_invalid_lease(self):
        for fields in ({**FIELDS,"new_routers":"203.0.113.1"},{**FIELDS,"new_dhcp_lease_time":"0"},{**FIELDS,"new_subnet_cidr":"32"},{**FIELDS,"new_ip_address":"127.0.0.1"}):
            with self.assertRaises((ValueError,KeyError)):r.lease_event({"reason":"BOUND","interface":"eth2","time":100,"fields":fields},"eth2",100)
        with self.assertRaises(ValueError):r.lease_event({"reason":"BOUND","interface":"eth0","time":100,"fields":FIELDS},"eth2",100)
    def test_crash_recovery(self):
        self.start();self.event()
        d=r.DynamicWAN(self.engine,i.atomic,self.backend,lambda args:self.proc,lambda:self.now)
        d.boot()
        self.assertEqual(d.saved,IDENTITY);self.assertIsNone(self.backend.addr)
        d.cleanup()
    def test_foreign_address_preserved(self):
        self.start();self.backend.addr="203.0.113.22/24"
        self.d.tick()
        self.assertIn("Local WAN recovery",self.d.message)
        self.assertEqual(self.backend.addr,"203.0.113.22/24")
        self.backend.addr=None
