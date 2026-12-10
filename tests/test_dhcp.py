import tempfile
from pathlib import Path
import unittest
from unittest.mock import patch
from networking import cardinal_dhcp as d, cardinal_interface as n
from management import cardinal_management as w
from test_interface_runtime import Backend,CFG

POOL={"action":"dhcp-save","name":"eth1","start":"192.0.2.100","end":"192.0.2.150","lease":3600,"dns":["192.0.2.53"]}
MAC="02:11:22:33:44:55"

class Runner:
    def __init__(self,path):
        self.leasefile=path;self.live=None;self.fail=False
    def validate(self,config): pass
    def start(self,config):
        if self.fail:
            self.fail=False;raise ValueError("injected failure")
        self.live=config
    def stop(self):self.live=None
    def running(self):return self.live is not None

class DHCPTest(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup)
        root=Path(self.tmp.name);self.run=root/"run";self.run.mkdir()
        self.store=root/"state";self.store.mkdir()
        self.engine=n.Engine(self.run,Backend(),persistent=self.store)
        self.engine.act(CFG);self.engine.act({"action":"commit"})
        self.runner=Runner(self.store/"leases4.csv")
        self.d=d.DHCP(self.engine,n.atomic,self.runner)
    def test_pool_and_render(self):
        self.d.change(POOL)
        cfg=self.runner.live["Dhcp4"]
        self.assertEqual(cfg["interfaces-config"]["interfaces"],["eth1"])
        self.assertEqual(cfg["subnet4"][0]["subnet"],"192.0.2.0/24")
        self.assertEqual(cfg["subnet4"][0]["option-data"],[{"name":"domain-name-servers","data":"192.0.2.53"}])
        self.assertTrue(self.d.path.exists())
        self.d.change({"action":"dhcp-remove","name":"eth1"})
        self.assertFalse(self.runner.running())
    def test_optional_gateway_and_old_pool_compatibility(self):
        import json
        self.d.change(POOL)
        before=self.d.path.read_bytes()
        self.d.change({"action":"dhcp-router","name":"eth1","enabled":True})
        self.assertEqual(self.d.path.read_bytes(),before)
        self.assertIn({"name":"routers","data":"192.0.2.1"},self.runner.live["Dhcp4"]["subnet4"][0]["option-data"])
        new=d.DHCP(self.engine,n.atomic,self.runner);new.boot()
        self.assertIn("eth1",new.status()["routers"])
        new.change({"action":"dhcp-router","name":"eth1","enabled":False})
        self.assertNotIn("eth1",new.status()["routers"])
        self.assertEqual(new.path.read_bytes(),before)
        with self.assertRaises(ValueError):new.change({"action":"dhcp-router","name":"eth0","enabled":True})
    def test_invalid_pool(self):
        for changes in ({"start":"192.0.2.1"},{"end":"192.0.3.2"},{"lease":0},{"dns":["not an address"]},{"name":"eth0"},{"start":"192.0.2.150","end":"192.0.2.100"}):
            with self.assertRaises(ValueError):self.d.change({**POOL,**changes})
        self.assertFalse(self.runner.running())
    def test_reservations(self):
        self.d.change(POOL)
        req={"action":"dhcp-reserve","name":"eth1","mac":MAC,"address":"192.0.2.20"}
        self.d.change(req)
        self.assertEqual(self.runner.live["Dhcp4"]["subnet4"][0]["reservations"],[{"hw-address":MAC,"ip-address":"192.0.2.20"}])
        for changes in ({"address":"192.0.2.120"},{"mac":"01:11:22:33:44:55"},{"mac":"02:00:00:00:00:01"}):
            with self.assertRaises(ValueError):self.d.change({**req,**changes})
        with self.assertRaises(ValueError):self.d.change({**POOL,"start":"192.0.2.10"})
        self.d.change({"action":"dhcp-unreserve","name":"eth1","mac":MAC})
        self.assertEqual(self.d.pools["eth1"]["reservations"],{})
    def test_restore_after_failed_change(self):
        self.d.change(POOL)
        old=self.runner.live
        self.runner.fail=True
        with self.assertRaises(ValueError):self.d.change({**POOL,"lease":7200})
        self.assertEqual(old,self.runner.live)
        self.assertEqual(self.d.pools["eth1"]["lease"],3600)
    def test_boot_and_fail_closed(self):
        self.d.change(POOL)
        new=d.DHCP(self.engine,n.atomic,self.runner)
        new.boot();self.assertTrue(self.runner.running())
        self.engine.state["committed"].clear()
        new.tick();self.assertFalse(self.runner.running())
        self.assertEqual(new.status()["active"],[])
    def test_wan_and_pending(self):
        self.engine.state["committed"]["eth1"]["config"]["role"]="WAN"
        with self.assertRaises(ValueError):self.d.change(POOL)
        self.engine.state["pending"]={}
        # A real pending transaction is truthy.
        self.engine.state["pending"]={"config":{}}
        with self.assertRaises(ValueError):self.d.change(POOL)
    def test_csv_last_record_and_expiry(self):
        self.d.change(POOL)
        self.runner.leasefile.write_text("address,hwaddr,valid_lifetime,expire,state\n192.0.2.101,"+MAC+",3600,200,0\n192.0.2.102,"+MAC+",3600,200,0\n192.0.2.101,"+MAC+",0,200,0\n192.0.2.103,"+MAC+",3600,50,0\n")
        rows=d.leases(self.runner.leasefile,self.d.pools,100)
        self.assertEqual([r["address"] for r in rows],["192.0.2.102"])
    def test_panel(self):
        self.d.change(POOL)
        with patch.object(w,"dhcp_state",return_value=self.d.status()),patch.object(w,"network_state",return_value={"committed":[]}):
            self.assertIn("Save pool",w.dhcp_panel("csrf"))
            self.assertIn("Save reservation",w.dhcp_panel("csrf"))
            self.assertIn("DHCP Table",w.dhcp_panel("csrf",True))
