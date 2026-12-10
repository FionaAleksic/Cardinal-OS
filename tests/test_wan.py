import tempfile
from pathlib import Path
import unittest
from networking import cardinal_interface as i,cardinal_routing as r
from test_firewall import Interfaces,SECOND
from test_interface_runtime import CFG

WANCFG={**SECOND,"role":"WAN"}
REQ={"action":"wan-save","lan":"eth1","wan":"eth2","gateway":"198.51.100.254"}
class Backend:
    def __init__(self):self.current=None;self.ok=True
    def reverse_path_ok(self,c):return True
    def check(self,c,complete=False):
        if not self.ok or complete and self.current!=c:raise ValueError("Policy missing")
    def install(self,c):self.check(c);self.current=c
    def remove(self,c):
        if self.current==c:self.current=None
class WANTest(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup)
        root=Path(self.tmp.name);run=root/"run";run.mkdir();state=root/"state";state.mkdir()
        self.engine=i.Engine(run,Interfaces(),persistent=state)
        for cfg in (CFG,WANCFG):self.engine.act(cfg);self.engine.act({"action":"commit"})
        self.b=Backend();self.w=r.WAN(self.engine,i.atomic,self.b)
    def test_save_restore_remove(self):
        self.w.change(REQ);self.assertTrue(self.w.active);self.assertTrue(self.w.depends("eth1"))
        self.w.health();self.w.stop()
        self.assertIsNone(self.b.current)
        w=r.WAN(self.engine,i.atomic,self.b);w.boot();w.health()
        w.change({"action":"wan-remove"});self.assertIsNone(w.saved)
    def test_invalid(self):
        for req in ({**REQ,"gateway":"198.51.100.1"},{**REQ,"gateway":"10.0.0.1"},{**REQ,"wan":"eth0"},{**REQ,"lan":"eth2"},{**REQ,"gateway":"198.51.100.255"}):
            with self.assertRaises(ValueError):self.w.change(req)
        self.assertIsNone(self.w.saved)
    def test_failure_and_retry(self):
        self.w.change(REQ);self.b.current=None;self.w.tick()
        self.assertFalse(self.w.active)
        with self.assertRaises(ValueError):self.w.health()
        self.w.change({"action":"wan-retry"});self.w.health()
    def test_foreign_conflict(self):
        self.b.ok=False
        with self.assertRaises(ValueError):self.w.change(REQ)
        self.assertIsNone(self.w.saved)
    def test_pending_trial(self):
        self.engine.state["pending"]={"config":{}}
        with self.assertRaises(ValueError):self.w.change(REQ)
    def test_firewall_fail_closed(self):
        from networking.cardinal_firewall import Firewall
        from test_firewall import Nft,REQ as FWREQ
        self.w.change(REQ)
        backend=Nft();fw=Firewall(self.engine,i.atomic,backend,wan=self.w)
        fw.change(FWREQ);fw.change({"action":"fw-enable"})
        self.assertTrue(fw.active)
        self.b.current=None;fw.last=0;fw.tick()
        self.assertFalse(fw.active);self.assertFalse(backend.enabled)
    def test_static_protocol_unchanged(self):
        self.assertEqual(r.PROTO,"242")
        self.assertEqual(r.WAN_PROTO,"243")
        self.assertTrue(r.exact({"dst":"default","gateway":"198.51.100.254","dev":"eth2","metric":42700,"protocol":"242"},{"destination":"0.0.0.0/0","gateway":"198.51.100.254","identity":{"name":"eth2"},"metric":42700}))
    def test_linux_wan_route_ownership(self):
        c=r.normalize_wan(REQ,self.w.interfaces())
        b=r.LinuxWAN(lambda *args:"[]")
        connected={"dst":"198.51.100.0/24","dev":"eth2","table":"4223","protocol":"243","scope":"253","flags":[]}
        default={"dst":"default","gateway":"198.51.100.254","dev":"eth2","table":"4223","protocol":243,"flags":[]}
        for index,row in enumerate((connected,default)):
            self.assertTrue(b.route_matches(row,c,index))
            self.assertFalse(b.route_matches({**row,"protocol":"242"},c,index))
            self.assertFalse(b.route_matches({**row,"dev":"eth0"},c,index))
