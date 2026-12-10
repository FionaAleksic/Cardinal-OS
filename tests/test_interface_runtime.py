import tempfile
from pathlib import Path
import unittest
from unittest.mock import patch,MagicMock
from networking import cardinal_interface as n
from management import cardinal_management as w

CFG={"action":"apply","name":"eth1","mac":"00:11:22:33:44:55","role":"LAN","address":"192.0.2.1/24","mtu":1500}

class Backend:
    def __init__(self):
        self.live={};self.fail=False;self.restored=[]
    def snapshot(self,c):
        if c["name"]=="eth0":raise ValueError("Management interface")
        return {"mtu":1400,"ipv6":"0"}
    def apply(self,c,s):
        self.live[c["name"]]=c
        if self.fail:raise ValueError("Injected failure")
    def restore(self,c,s):
        self.live.pop(c["name"],None);self.restored.append((c,s))
    def identity(self,c):
        return {"flags":["UP"],"mtu":c["mtu"],"addr_info":[{"family":"inet","local":c["address"].split("/")[0],"prefixlen":int(c["address"].split("/")[1])}]}
    def inventory(self):return []

class TransactionTest(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup)
        self.root=Path(self.tmp.name);self.backend=Backend();self.now=100
        self.e=n.Engine(self.root,self.backend,lambda:self.now)
    def test_trial_and_timeout(self):
        self.e.act(CFG);self.assertIn("eth1",self.backend.live)
        self.now+=91;self.e.tick()
        self.assertNotIn("eth1",self.backend.live);self.assertIsNone(self.e.state["pending"])
    def test_commit_release(self):
        self.e.act(CFG);self.e.act({"action":"commit"})
        self.now+=100;self.e.tick()
        self.assertIn("eth1",self.e.state["committed"])
        self.e.act({"action":"release","name":"eth1"})
        self.assertEqual(self.backend.live,{})
    def test_failure_rollback(self):
        self.backend.fail=True
        with self.assertRaises(ValueError):self.e.act(CFG)
        self.assertEqual(self.backend.live,{})
        self.assertIsNone(self.e.state["pending"])
    def test_restart_recovery(self):
        self.e.act(CFG)
        other=n.Engine(self.root,self.backend,lambda:self.now)
        other.recover()
        self.assertEqual(self.backend.live,{})
        self.assertIsNone(other.state["pending"])
    def test_manual_rollback(self):
        self.e.act(CFG);self.e.act({"action":"rollback"})
        self.assertEqual(self.backend.live,{})
    def test_management_and_second_trial(self):
        with self.assertRaises(ValueError):self.e.act({**CFG,"name":"eth0"})
        self.e.act(CFG)
        with self.assertRaises(ValueError):self.e.act({**CFG,"name":"eth2"})
    def test_validation(self):
        for change in ({"name":"lo"},{"name":"eth1;bad"},{"mac":"bad"},{"address":"192.0.2.0/24"},{"address":"127.0.0.1/24"},{"mtu":99999},{"mtu":True},{"role":"bad"},{"address":"192.0.2.1/0"}):
            with self.assertRaises(ValueError):n.request_config({**CFG,**change})
    def test_panel(self):
        data={"message":"Ready","pending":None,"committed":[],"inventory":[{"name":"eth0","mac":"00:11:22:33:44:00","mtu":1500,"protected":True,"physical":True,"up":True,"carrier":True,"addresses":["10.0.0.1/24"]},{"name":"eth1","mac":CFG["mac"],"mtu":1500,"protected":False,"physical":True,"up":False,"carrier":False,"addresses":[]}]}
        with patch.object(w,"network_state",return_value=data):
            p=w.network_panel("csrf")
            self.assertIn("Management (protected)",p);self.assertIn("eth1|",p)
            self.assertNotIn('value="eth0|',p);self.assertIn("Apply trial",p)

class LinuxValidationTest(unittest.TestCase):
    def test_protect_management_mac(self):
        b=n.Linux()
        with patch.object(b,"management",return_value=("eth0",CFG["mac"])):
            with self.assertRaises(ValueError):b.identity(CFG)
    def test_reject_overlap(self):
        b=n.Linux()
        target={"ifname":"eth1","flags":[],"addr_info":[],"mtu":1500}
        other={"ifname":"eth0","addr_info":[{"family":"inet","local":"192.0.2.20","prefixlen":24,"scope":"global"}]}
        with patch.object(b,"management",return_value=("eth0","00:11:22:33:44:00")),patch.object(b,"identity",return_value=target),patch.object(b,"links",return_value=[other,target]),patch.object(b,"routes",return_value=[]),patch.object(n.subprocess,"run",side_effect=[MagicMock(returncode=3),MagicMock(returncode=4),MagicMock(returncode=3),MagicMock(returncode=1)]):
            with self.assertRaisesRegex(ValueError,"overlaps"):b.snapshot(CFG)
    def test_restore_no_foreign_address(self):
        b=n.Linux()
        with patch.object(b,"identity",return_value={"addr_info":[{"family":"inet","local":"198.51.100.1","prefixlen":24}]}),patch.object(n,"command") as cmd:
            with self.assertRaises(ValueError):b.restore(CFG,{"mtu":1400,"ipv6":"0"})
            cmd.assert_not_called()
