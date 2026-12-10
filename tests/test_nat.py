import tempfile
from pathlib import Path
import unittest
from networking import cardinal_nat as n,cardinal_firewall as f,cardinal_interface as i
from test_firewall import Interfaces,Nft,REQ,SECOND
from test_interface_runtime import CFG

WAN={**SECOND,"role":"WAN"}
OUT={"action":"nat-add","mode":"masquerade","lan":"eth1","wan":"eth2","network":"192.0.2.0/24"}
IN={"action":"nat-add","mode":"dnat","lan":"eth1","wan":"eth2","network":"198.51.100.0/24","protocol":"tcp","external":8443,"target":"192.0.2.20","internal":443}
ALLOW_IN={**REQ,"source":"eth2","destination":"eth1","src":"198.51.100.0/24","dst":"192.0.2.20/32","port":"443"}
class Backend(Interfaces):
    def links(self):return []
class NATBackend(Nft):
    def install(self,r,nat_lines=()):
        super().install(r);self.nat_lines=nat_lines
    def counters(self,prefix="cfw_"):return {}
class NATTest(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup)
        root=Path(self.tmp.name);run=root/"run";run.mkdir();state=root/"state";state.mkdir()
        self.engine=i.Engine(run,Backend(),persistent=state)
        for cfg in (CFG,WAN):self.engine.act(cfg);self.engine.act({"action":"commit"})
        self.nat=n.NAT(self.engine,i.atomic)
        self.nft=NATBackend();self.f=f.Firewall(self.engine,i.atomic,self.nft,nat=self.nat)
    def change(self,req):self.nat.change(req,self.f.saved)
    def test_outbound(self):
        self.change(OUT);self.f.change(REQ)
        self.f.change({"action":"fw-enable"})
        self.assertTrue(self.f.active)
        self.assertIn("masquerade","\n".join(self.nft.nat_lines))
        self.assertTrue(self.nat.depends("eth1"))
        with self.assertRaises(ValueError):self.change({"action":"nat-remove","id":self.nat.rules[0]["id"]})
        self.f.change({"action":"fw-disable"})
        self.assertFalse(self.nft.enabled)
        self.change({"action":"nat-remove","id":self.nat.rules[0]["id"]})
        self.assertFalse(self.nat.depends("eth1"))
    def test_dnat_requires_allow(self):
        self.change(IN)
        self.f.change(REQ)
        with self.assertRaises(ValueError):self.f.change({"action":"fw-enable"})
        self.assertFalse(self.f.active)
        self.f.change(ALLOW_IN);self.f.change({"action":"fw-enable"})
        raw="\n".join(self.nft.nat_lines)
        self.assertIn("dnat to 192.0.2.20:443",raw)
        self.assertIn("ct original ip daddr 198.51.100.1",raw)
        self.assertIn("hook input",raw)
        with self.assertRaises(ValueError):self.f.change({"action":"fw-remove","id":self.f.saved["rules"][1]["id"]})
        self.assertTrue(self.f.active)
    def test_disabled_rule_cannot_authorize_active_nat(self):
        self.change(IN)
        self.f.change(REQ)
        self.f.change(ALLOW_IN)
        id=self.f.saved["rules"][1]["id"]
        self.f.change({"action":"fw-enable"})
        before=self.f.path.read_bytes()
        with self.assertRaisesRegex(ValueError,"NAT requires"):
            self.f.change({"action":"fw-rule-disable","id":id})
        self.assertEqual(self.f.path.read_bytes(),before)
        self.assertTrue(self.f.active)
        self.f.change({"action":"fw-disable"})
        self.f.change({"action":"fw-rule-disable","id":id})
        with self.assertRaisesRegex(ValueError,"NAT requires"):
            self.f.change({"action":"fw-enable"})
        self.assertFalse(self.f.active)
    def test_validation(self):
        for req in ({**OUT,"network":"0.0.0.0/0"},{**OUT,"wan":"eth0"},{**IN,"target":"192.0.2.1"},{**IN,"target":"192.0.2.255"},{**IN,"external":0},{**IN,"protocol":"icmp"},{**IN,"target":"192.0.2.20;drop"}):
            with self.assertRaises(ValueError):self.change(req)
        self.change(IN)
        with self.assertRaises(ValueError):self.change({**IN,"target":"192.0.2.21"})
    def test_local_target(self):
        self.engine.backend.links=lambda:[{"addr_info":[{"family":"inet","local":"192.0.2.20"}]}]
        with self.assertRaises(ValueError):self.change(IN)
    def test_snat_restore(self):
        self.change({**OUT,"mode":"snat"})
        self.f.change(REQ);self.f.change({"action":"fw-enable"})
        self.assertIn("snat to 198.51.100.1","\n".join(self.nft.nat_lines))
        new=n.NAT(self.engine,i.atomic)
        self.assertEqual(new.rules,self.nat.rules)
    def test_pending(self):
        self.engine.state["pending"]={"config":{}}
        with self.assertRaises(ValueError):self.change(OUT)
