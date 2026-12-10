import tempfile
from pathlib import Path
import unittest
from unittest.mock import patch
from networking import cardinal_interface as n
from management import cardinal_management as w
from test_interface_runtime import Backend,CFG

VLAN={"action":"vlan","name":"cvlan100","parent":"eth1","vlan_id":100,"mac":CFG["mac"],"role":"DMZ","address":"198.51.100.1/24","mtu":1500}

class PersistentTest(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup)
        root=Path(self.tmp.name);self.run=root/"run";self.run.mkdir()
        self.store=root/"persist";self.store.mkdir()
        self.backend=Backend();self.now=100
        self.e=n.Engine(self.run,self.backend,lambda:self.now,self.store)
    def reboot(self):
        for p in self.run.iterdir():p.unlink()
        self.backend=Backend()
        self.e=n.Engine(self.run,self.backend,lambda:self.now,self.store)
        self.e.recover()
    def commit(self,cfg):
        self.e.act(cfg);self.e.act({"action":"commit"})
    def test_persistent_replay(self):
        self.commit(CFG)
        self.assertIn("eth1",self.e.desired)
        self.reboot()
        self.assertIn("eth1",self.backend.live)
        self.assertIn("eth1",self.e.state["committed"])
        self.e.act({"action":"release","name":"eth1"})
        self.reboot()
        self.assertEqual(self.backend.live,{})
    def test_trial_never_persisted(self):
        self.e.act(CFG);self.reboot()
        self.assertEqual(self.backend.live,{})
        self.assertEqual(self.e.desired,{})
    def test_parent_order_and_release(self):
        with self.assertRaises(ValueError):self.e.act(VLAN)
        self.commit(CFG);self.commit(VLAN)
        with self.assertRaises(ValueError):self.e.act({"action":"release","name":"eth1"})
        self.reboot()
        self.assertEqual(list(self.backend.live),["eth1","cvlan100"])
        self.e.act({"action":"release","name":"cvlan100"})
        self.e.act({"action":"release","name":"eth1"})
        self.assertFalse(self.e.desired)
    def test_missing_nic_preserves_saved_intent(self):
        self.commit(CFG)
        for p in self.run.iterdir():p.unlink()
        b=Backend()
        with patch.object(b,"snapshot",side_effect=ValueError("NIC missing")):
            engine=n.Engine(self.run,b,lambda:self.now,self.store);engine.recover()
            self.assertIn("eth1",engine.desired)
            self.assertIn("not restored",engine.message)
            self.assertEqual(b.live,{})
        engine.act({"action":"retry"})
        self.assertIn("eth1",b.live)
    def test_interrupted_confirmation(self):
        self.e.act(CFG)
        p=self.e.state["pending"]
        self.e.desired["eth1"]=p["config"];self.e.persist()
        restarted=n.Engine(self.run,self.backend,lambda:self.now,self.store)
        restarted.recover()
        self.assertIsNone(restarted.state["pending"])
        self.assertIn("eth1",restarted.state["committed"])
    def test_interrupted_release(self):
        self.commit(CFG)
        self.e.desired.clear();self.e.persist()
        restarted=n.Engine(self.run,self.backend,lambda:self.now,self.store)
        restarted.recover()
        self.assertEqual(self.backend.live,{})
    def test_vlan_validation(self):
        for changes in ({"vlan_id":0},{"vlan_id":4095},{"name":"eth0"},{"parent":"lo"},{"parent":"eth1;bad"},{"mtu":True}):
            with self.assertRaises(ValueError):n.request_config({**VLAN,**changes})
        self.commit(CFG)
        with self.assertRaises(ValueError):self.e.act({**VLAN,"mac":"00:00:00:00:00:01"})
    def test_stable_ports(self):
        a={"physical":True,"mac":"00:11:22:33:44:55","name":"eth1"}
        b={"physical":True,"mac":"00:11:22:33:44:66","name":"eth2"}
        with patch.object(self.backend,"inventory",return_value=[a,b]):self.e.publish()
        mapping=self.e.ports.copy()
        engine=n.Engine(self.run,self.backend,lambda:self.now,self.store)
        with patch.object(self.backend,"inventory",return_value=[b,a]):engine.publish()
        self.assertEqual(mapping,engine.ports)
    def test_vlan_panel(self):
        state={"message":"Ready","pending":None,"committed":[n.request_config(CFG)],"saved":[n.request_config(CFG)],"inventory":[]}
        with patch.object(w,"network_state",return_value=state):
            panel=w.network_panel("csrf")
            self.assertIn("Add 802.1Q VLAN",panel)
            self.assertIn("eth1|",panel)

class LinuxVlanTest(unittest.TestCase):
    def test_verify_vlan_parent_and_alias(self):
        b=n.Linux();cfg=n.request_config(VLAN)
        parent={"ifindex":2,"ifname":"eth1","address":CFG["mac"],"link_type":"ether"}
        vlan={"ifindex":3,"ifname":"cvlan100","address":CFG["mac"],"link_type":"ether","link_index":2,"ifalias":"cardinal-managed-vlan","linkinfo":{"info_kind":"vlan","info_data":{"id":100}}}
        with patch.object(b,"management",return_value=("eth0","00:00:00:00:00:01")),patch.object(b,"physical",side_effect=lambda x:x["ifname"]=="eth1"),patch.object(b,"links",return_value=[parent,vlan]):
            self.assertEqual(b.identity(cfg),vlan)
            self.assertEqual(b.identity(n.request_config(CFG)),parent)
            vlan["ifalias"]="foreign"
            with self.assertRaises(ValueError):b.identity(cfg)
    def test_management_parent_rejected(self):
        b=n.Linux();cfg=n.request_config(VLAN)
        with patch.object(b,"management",return_value=("eth0",CFG["mac"])):
            with self.assertRaises(ValueError):b.identity(cfg)
