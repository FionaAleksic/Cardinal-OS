import json
import tempfile
from pathlib import Path
from types import SimpleNamespace
import unittest
from unittest.mock import patch
from networking import cardinal_interface as n,cardinal_firewall as f
from management import cardinal_management as w

LAN={"name":"eth1","mac":"02:00:00:00:00:01","role":"LAN","address":"192.0.2.1/24","mtu":1500}
LAN2={"name":"eth2","mac":"02:00:00:00:00:02","role":"LAN","address":"198.51.100.1/24","mtu":1500}
DMZ={"name":"eth3","mac":"02:00:00:00:00:03","role":"DMZ","address":"203.0.113.1/24","mtu":1500}
REQ={"action":"zone-rule-add","source":"LAN","destination":"DMZ","src":"0.0.0.0/0","dst":"0.0.0.0/0","protocol":"tcp","port":"443","verdict":"allow","log":False}
class ZoneTest(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup)
        root=Path(self.tmp.name)
        cfgs={x["name"]:x.copy() for x in (LAN,LAN2,DMZ)}
        self.engine=SimpleNamespace(persistent=root,desired=cfgs,state={"committed":{k:{"config":v.copy()} for k,v in cfgs.items()},"pending":None},verify=lambda c:None)
        self.z=f.Zones(self.engine,n.atomic)
        self.f=f.Firewall(self.engine,n.atomic,backend=SimpleNamespace())
    def change(self,op,zone,**kw):self.z.change({"action":"zone-"+op,"zone":zone,**kw})
    def test_defaults(self):
        groups=self.z.groups()
        self.assertEqual(list(groups),["LAN","WAN","DMZ","OPT"])
        self.assertEqual([x["config"]["name"] for x in groups["LAN"]],["eth1","eth2"])
        self.assertNotIn("eth0",str(groups))
    def test_custom_and_reload(self):
        self.change("add","Office");self.change("assign","Office",name="eth1")
        other=f.Zones(self.engine,n.atomic)
        self.assertEqual(other.groups()["Office"][0]["config"],LAN)
        self.assertEqual(len(other.groups()["LAN"]),1)
        self.assertTrue(other.depends("eth1"))
        with self.assertRaises(ValueError):self.change("remove","Office")
        self.change("unassign","Office",name="eth1");self.change("remove","Office")
        self.assertFalse(self.z.depends("eth1"))
        self.assertEqual(len(self.z.groups()["LAN"]),2)
    def test_invalid_assignments(self):
        for name in ("lan","bad name","<script>","1test"):
            with self.assertRaises(ValueError):self.change("add",name)
        self.change("add","Office");self.change("add","Guest")
        with self.assertRaises(ValueError):self.change("add","OFFICE")
        with self.assertRaises(ValueError):self.change("assign","Office",name="eth0")
        self.change("assign","Office",name="eth1")
        with self.assertRaises(ValueError):self.change("assign","Guest",name="eth1")
    def test_stale_membership(self):
        self.change("add","Office");self.change("assign","Office",name="eth1")
        self.engine.desired.pop("eth1")
        self.assertFalse(self.z.groups()["Office"][0]["valid"])
        with self.assertRaises(ValueError):self.z.expand({**REQ,"source":"Office"})
        self.change("unassign","Office",name="eth1")
    def test_expand_snapshot(self):
        self.f.append_zone_rules(REQ,self.z)
        self.assertFalse(self.f.saved["enabled"])
        rules=json.loads(self.f.path.read_text())["rules"]
        self.assertEqual(len(rules),2)
        self.assertEqual([r["source"]["name"] for r in rules],["eth1","eth2"])
        self.assertEqual(len({r["id"] for r in rules}),2)
        self.change("add","Office");self.change("assign","Office",name="eth1")
        self.assertEqual(self.f.saved["rules"],rules)
        self.assertEqual(len(self.z.expand(REQ)),1)
        raw=f.compile_rules(rules)
        self.assertIn('iifname "eth1" oifname "eth3"',raw)
        self.assertIn('iifname "eth2" oifname "eth3"',raw)
    def test_atomic_limit(self):
        for _ in range(16):self.f.append_zone_rules(REQ,self.z)
        before=self.f.path.read_bytes()
        with self.assertRaises(ValueError):self.f.append_zone_rules(REQ,self.z)
        self.assertEqual(self.f.path.read_bytes(),before)
        self.assertEqual(len(self.f.saved["rules"]),32)
    def test_expansion_restrictions(self):
        for r in ({**REQ,"destination":"LAN"},{**REQ,"destination":"OPT"},{**REQ,"port":"443;drop"}):
            with self.assertRaises(ValueError):self.z.expand(r)
        self.z.dynamic=SimpleNamespace(saved={"name":"eth4","mac":"02:00:00:00:00:04"},lease={"address":"10.0.0.2/24"})
        self.assertTrue(self.z.groups()["WAN"][0]["dynamic"])
        with self.assertRaises(ValueError):self.z.expand({**REQ,"destination":"WAN"})
        self.f.saved["enabled"]=True
        with self.assertRaises(ValueError):self.f.append_zone_rules(REQ,self.z)
    def test_zone_panel(self):
        import time
        status={"updated":time.time(),**self.f.status(),"zones":self.z.status()}
        with patch.object(w.FIREWALL_STATE.__class__,"read_text",return_value=json.dumps(status)),patch.object(w,"network_state",return_value={"pending":None}):
            self.assertIn("Add zone",w.zone_panel("token"))
            self.assertIn("Append interface rules",w.zone_panel("token",True))
